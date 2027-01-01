"""Check engineering strains, elasticity, reciprocal units and explicit tensor ordering."""
import argparse
import contextlib
import csv
import io
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import materials as m

CELL = ROOT / "examples/cubic.vasp"


class MaterialTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def test_hill_and_units(self):
        result = m.elastic(ROOT / "examples/elastic.csv")
        for k, expected in dict(K_V_GPa=100, K_R_GPa=100, G_H_GPa=60, E_H_GPa=150, nu_H=.25).items():
            self.assertAlmostEqual(result[k], expected)
        self.assertFalse(result["scientific_release"])
        for matrix in [np.eye(3), np.zeros((6, 6)), -np.eye(6), np.triu(np.ones((6, 6)))]:
            file = self.work / "invalid.csv"
            np.savetxt(file, matrix, delimiter=",")
            with self.assertRaises(ValueError):
                m.elastic(file)

    def test_seven_strains_are_fractional_and_preserve_atoms(self):
        dest = self.work / "strain"
        args = ["strain", str(CELL), str(dest), "--axis", "y", "--step", ".005"]
        m.main(args)
        cells = sorted(dest.glob("*/POSCAR"))
        self.assertEqual(len(cells), 7)
        np.testing.assert_allclose([m.poscar(c)[0][1, 1] for c in cells], np.arange(394, 407, 2)*.01)
        self.assertTrue(all(m.poscar(c)[1] == m.poscar(CELL)[1] for c in cells))
        self.assertEqual(len([p for p in dest.rglob("*") if p.is_file()]), 8)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            m.main(args)

    def test_symmetric_engineering_shear(self):
        dest = self.work / "shear"
        m.main(["strain", str(CELL), str(dest), "--axis", "elastic", "--step", ".01"])
        maps = json.loads((dest / "deformation.json").read_text(encoding="utf-8"))
        self.assertEqual(len(maps), 12)
        for i, (a, b) in enumerate(((1, 2), (2, 0), (0, 1)), 4):
            plus, minus = np.array(maps[f"e{i}p"]), np.array(maps[f"e{i}m"])
            self.assertEqual(plus[a, b] + plus[b, a], .01)
            np.testing.assert_allclose(plus+minus, np.eye(3)*2)

    def test_reject_unsupported_cell(self):
        for find, replace in (("Direct", "Cartesian"), ("\n1.0\n", "\n-1\n"), ("1 1\n", "1 2\n")):
            source = self.work / "cell"
            source.write_text(CELL.read_text(encoding="utf-8").replace(find, replace), encoding="utf-8")
            with self.assertRaises(ValueError):
                m.poscar(source)

    def test_born_layout_and_atom_count(self):
        source = self.work / "response"
        block = ("MACROSCOPIC STATIC DIELECTRIC TENSOR (electronic)\n----\n2 0 0\n0 3 0\n0 0 4\n"
                 "BORN EFFECTIVE CHARGES (in e)\n---\nion 1\n1 1 2 0\n2 0 1 0\n3 0 0 1\n"
                 "ion 2\n1 -1 -2 0\n2 0 -1 0\n3 0 0 -1\n")
        source.write_text(block, encoding="utf-8")
        for order, prefix in (("raw", "1 2 0 0"), ("transpose", "1 0 0 2")):
            rows = m.born(source, 2, order).splitlines()
            self.assertEqual(len(rows), 4)
            self.assertTrue(rows[2].startswith(prefix))
        for count in (1, 3):
            with self.assertRaises(ValueError):
                m.born(source, count, "raw")
        source.write_text(block*2, encoding="utf-8")
        with self.assertRaises(ValueError):
            m.born(source, 2, "raw")

    def test_born_selects_electronic_not_ionic_contribution(self):
        electronic = ("MACROSCOPIC STATIC DIELECTRIC TENSOR (including local field effects in DFT)\n"
                      "2 0 0\n0 3 0\n0 0 4\n")
        ionic = ("MACROSCOPIC STATIC DIELECTRIC TENSOR IONIC CONTRIBUTION\n"
                 "8 0 0\n0 7 0\n0 0 6\n")
        charges = ("BORN EFFECTIVE CHARGES (including local field effects)\n"
                   "ion 1\n1 0 0 0\n2 0 0 0\n3 0 0 0\n")
        source = self.work / "OUTCAR"
        for name, blocks, ok in (
            ("after", electronic + charges + ionic, True),
            ("before", ionic + electronic + charges, True),
            ("ionic-only", ionic + charges, False),
            ("ambiguous", electronic + ionic + electronic + charges, False),
        ):
            with self.subTest(name=name):
                source.write_text(blocks, encoding="utf-8")
                dest = self.work / name
                run = subprocess.run([sys.executable, "-B", str(ROOT / "tools/materials.py"),
                                      "born", str(source), str(dest), "--atoms", "1", "--order", "raw"],
                                     capture_output=True, text=True, timeout=30)
                self.assertEqual(run.returncode, 0 if ok else 2, run.stderr)
                if ok:
                    self.assertEqual(dest.read_text(encoding="utf-8").splitlines(),
                                     ["default", "2 0 0 0 3 0 0 0 4", "0 0 0 0 0 0 0 0 0"])
                else:
                    self.assertFalse(dest.exists())

    def test_straight_k_line(self):
        source = self.work / "bands"
        args = argparse.Namespace(source=source, cell=CELL, band=2, first=1, center=3, last=5)
        header = "2 2 1 1\nfixture\n0\n0\nfixture\n4 5 2\n"
        points = "\n".join(f"{i/100} 0 0 1\n1 -1 1\n2 {i*i/100} 0" for i in range(-2, 3))
        source.write_text(header + points, encoding="utf-8")
        rows = list(csv.DictReader(io.StringIO(m.band(args))))
        self.assertAlmostEqual(float(rows[0]["k_invA"]), -math.pi*.01)
        self.assertEqual(float(rows[2]["k_invA"]), 0)
        self.assertEqual(float(rows[4]["energy_eV"]), .04)
        for changed in ((header+points).replace("0.01 0 0 1", "0.01 0.1 0 1"),
                        (header+points).replace("2 2 1 1", "2 2 1 2"), header+points.splitlines()[0]):
            source.write_text(changed, encoding="utf-8")
            with self.assertRaises(ValueError):
                m.band(args)


class MobilityTests(unittest.TestCase):
    """Compare temperature labels, endpoints and rejection paths in real CLI output."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_case(self, output, lo, hi, step, *, ok=True, **overrides):
        dest = self.root / output
        args = dict(C11="100", E1e="2", E1h="-2", me="1", mh="1",
                    Tmin=lo, Tmax=hi, dT=step, outdir=output)
        args.update(overrides)
        script = ROOT / ".dsh/skills/thermoelectric/scripts/calc_mobility.py"
        p = subprocess.run([sys.executable, "-B", "-X", "utf8", script,
                            *(f"--{k}={v}" for k, v in args.items())], cwd=self.root, timeout=45,
                           encoding="utf-8", capture_output=True)
        self.assertEqual(p.returncode, 0 if ok else 2, p.stderr[:400])
        self.assertNotIn("Traceback", p.stderr)
        if not ok:
            self.assertFalse(dest.exists())
            return
        with (dest/"mu_tau_vs_T.csv").open(encoding="utf-8", newline="") as f:
            labels = [row["T_K"] for row in csv.DictReader(f)]
        for text in [p.stdout, (dest/"mobility.txt").read_text(encoding="utf-8")]:
            table = text.split("-"*66+"\n", 1)[1].split("\n\n", 1)[0]
            self.assertEqual([line.split()[0] for line in table.splitlines()], labels)
            self.assertIn(labels[0]+" K 结果", text)
        return labels

    def test_fractional_and_one_point_temperature(self):
        self.assertEqual(self.run_case("half", "300.25", "301.25", "0.5"), ["300.25", "300.75", "301.25"])
        self.assertEqual(self.run_case("single", "400", "400", "1e-10"), ["400"])
        self.assertEqual(self.run_case("short", "300", "300.25", "0.1"), ["300", "300.1", "300.2"])
        self.assertEqual(self.run_case("precise", "400.2001", "400.2002", "1e-4"), ["400.2001", "400.2002"])

    def test_dense_grid_does_not_drop_endpoint(self):
        fine = self.run_case("fine", "300", "900", "0.008")
        self.assertEqual((len(fine), fine[0], fine[1], fine[-2], fine[-1]),
                         (75001, "300", "300.008", "899.992", "900"))
        tenths = self.run_case("tenths", "300", "310", "0.1")
        self.assertEqual((len(tenths), tenths[-1]), (101, "310"))

    def test_nonfinite_or_unresolvable_inputs_leave_no_output(self):
        for values in [dict(C11="1e300"), dict(me="1e-150"), dict(E1h="1e308"),
                       dict(E1e="0"), dict(mh="nan"), dict(dT="0"), dict(dT="1e-8"),
                       dict(Tmax="299"), dict(Tmin="inf"), dict(Tmin="1e-300", Tmax="1e-300"),
                       dict(Tmax="300.0000000000000002", dT="1e-16")]:
            with self.subTest(values=values):
                self.run_case("bad", "300", "301", "1", ok=False, **values)


if __name__ == "__main__":
    unittest.main()
