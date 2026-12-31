"""Known modes, unit conversion, eigenvector and structure checks."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from research_lab.phonon import contributions, parse_xml, parse_flvec, mode, numbers
from research_lab.site import build


def xml(q=".5 0 0", alat="5", label="Ag", fixed=True):
    u = ["1 0 0 0 0 0", "0 0 1 0 0 0", "0 0 0 0 1 0"]
    data = "".join(
        f"<OMEGA.{i}>{i - 2} {(i - 2) * 33.35640952:.7f}</OMEGA.{i}>"
        f"<DISPLACEMENT.{i}>{v}</DISPLACEMENT.{i}>"
        for i, v in enumerate(u, 1)
    )
    return f"""<Root><GEOMETRY_INFO>
  <NUMBER_OF_ATOMS>1</NUMBER_OF_ATOMS><NUMBER_OF_TYPES>1</NUMBER_OF_TYPES>
  <CELL_DIMENSIONS>{alat} 0 0 0 0 0</CELL_DIMENSIONS>
  <AT>1 0 0 0.5 1 0 0 0 1</AT><TYPE_NAME.1>{label}</TYPE_NAME.1><MASS.1>100</MASS.1>
  <ATOM.1 SPECIES="{label}" INDEX="1" TAU=".5 0 0"/>
</GEOMETRY_INFO>
<DYNAMICAL_MAT_.1><Q_POINT>{q}</Q_POINT></DYNAMICAL_MAT_.1>
<FREQUENCIES_THZ_CMM1>{data}</FREQUENCIES_THZ_CMM1>
</{"root" if fixed else "Root"}>"""


def flvec(q="0.5 0 0"):
    return f"""Diagonalizing the dynamical matrix
 q = {q}
 ******************
 freq (  1) = -1.000000 [THz] = -33.356410 [cm-1]
 ( 1.0 0 0 0 0 0 )
 freq (  2) = 0.0 [THz] = 0.0 [cm-1]
 ( 0 0 0 1 0 0 )
 freq (  3) = 1D0 [THz] = 33.35641 [cm-1]
 ( 0 0 0 0 1 0 )
 ******************
"""


class PhononTests(unittest.TestCase):
    def test_units_nonorthogonal_and_sign(self):
        s, p = parse_xml(xml())
        self.assertEqual(p["q"], [0.5, 0.25, 0.0])
        self.assertEqual(p["cart"], [0.5, 0.0, 0.0])
        self.assertTrue(p["root_fixed"])
        self.assertFalse(parse_xml(xml(fixed=False))[1]["root_fixed"])
        self.assertAlmostEqual(s["xyz"][0][0], 1.32294302726, 9)
        self.assertEqual([m["f"] for m in p["modes"]], [-1, 0, 1])
        self.assertEqual(p["modes"][0]["u"], [1, 0, 0, 0, 0, 0])

    def test_index_attribute_tolerates_surrounding_whitespace(self):
        # INDEX=" 1 " 不应因拼接出 TYPE_NAME. 1 而误报原子类型或顺序不符。
        s, p = parse_xml(xml().replace('INDEX="1"', 'INDEX=" 1 "'))
        clean, _ = parse_xml(xml())
        self.assertEqual(s, clean)
        self.assertEqual(p["modes"][0]["u"], [1, 0, 0, 0, 0, 0])

    def test_weights_are_different_measures(self):
        s = {"labels": ["X", "Y", "X"], "masses": [2, 6, 2]}
        u = [0.5, 0.5, 0, 0, 0, 0] + [0, 0, 0.5, 0, 0.5, 0] + [0] * 6
        weights = contributions(s, {"modes": [mode(-1, u, 3)]}, 0)
        self.assertEqual(weights, {"X": [50.0, 25.0], "Y": [50.0, 75.0]})

    def test_missing_modes_invalid_vectors_xml(self):
        for bad in [
            xml().replace("33.3564095", "30.3564095"),
            xml().replace("ATOM.1 ", "ATOM.2 "),
            xml().replace("DISPLACEMENT.2", "DISPLACEMENT.3"),
            xml(alat="0"),
            xml(q="NaN 0 0"),
            xml().replace("1 0 0 0 0 0</DISP", "2 0 0 0 0 0</DISP"),
            "<!DOCTYPE Root>" + xml(),
            xml().replace('INDEX="1"', 'INDEX="2"'),
            xml()[:-35],
        ]:
            with self.subTest(prefix=bad[:20]), self.assertRaises(ValueError):
                parse_xml(bad)
        with self.assertRaises(ValueError):
            numbers("1e500", 1)
        with self.assertRaises(ValueError):
            mode(1, [0] * 6, 1)

    def test_flvec(self):
        s, _ = parse_xml(xml())
        d = parse_flvec(flvec() + flvec("0 0 0"), s)
        self.assertEqual(len(d), 2)
        self.assertEqual(d[0]["q"], [0.5, 0.25, 0])
        self.assertEqual(d[0]["modes"][1]["u"], [0, 0, 0, 1, 0, 0])
        for bad in [
            flvec().replace("  2)", "  1)"),
            flvec().replace("33.356410", "10.0"),
            flvec().split("freq (  3")[0],
            flvec().replace("1.0 0 0 0 0 0", "1.0 0"),
            "",
        ]:
            with self.assertRaises(ValueError):
                parse_flvec(bad, s)

    def test_directory_groups_and_explicit_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            for i, f in [(1, xml()), (2, xml(q="0 0 0")), (3, xml(alat="6"))]:
                (p / f"z.dyn{i}.xml").write_text(f, encoding="utf8")
            (p / "v.modes").write_text(flvec() + flvec("0 0 0"), encoding="utf8")
            spec = {
                "kind": "flvec",
                "file": "v.modes",
                "structure": "z.dyn1.xml",
                "ticks": [[1, "X"], [2, "Γ"]],
            }

            def snapshot():
                (p / "plots.json").write_text(json.dumps({"plots": [spec]}), encoding="utf8")
                return build(data=p)

            invalid = snapshot()
            self.assertEqual(len(invalid["modes"]), 1)
            self.assertEqual(len(invalid["issues"]), 2)
            spec["same_structure_confirmed"] = True
            d = snapshot()
            self.assertEqual([len(m["points"]) for m in d["modes"]], [2, 2])
            self.assertEqual(d["modes"][1]["ticks"], [[0, "X"], [1, "Γ"]])
            self.assertEqual(len(d["issues"]), 1)
            spec["file"] = "v.eig"
            self.assertEqual(len(snapshot()["modes"]), 1)

    def test_copy_does_not_change_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            t = root / "Z/M/T"
            t.mkdir(parents=True)
            (t / "TASK.md").write_text("T")
            for name in ["a", "b"]:
                d = t / "steps" / name / "try-001"
                (d / "output").mkdir(parents=True)
                (d / "RUN.md").write_text(name)
                (d / "output/x.dyn1.xml").write_text(xml())
            modes = build(root)["modes"]
            self.assertEqual(modes[1]["copyOf"], 0)
            self.assertNotEqual(modes[1]["points"][0]["source"], modes[0]["points"][0]["source"])
            self.assertTrue((d / "output/x.dyn1.xml").read_text().endswith("</root>"))
