"""Curve readers, source-order axis breaks, and the existing plot script."""

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from research_lab import charts
from research_lab.site import build
from research_lab.sources import Catalog
from research_lab.transport import accumulation, sheng_chart

BANDS = """0 -1
1 0
1 -0.5
2 -0.7

0 2
1 1.3
1 1.2
2 1.8
"""


class ChartTests(unittest.TestCase):
    def test_pdos_requires_matching_run_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            work = p / "run/output/work"
            work.mkdir(parents=True)
            (work / "Si.dos").write_text("# E (eV) dos(E) Int dos(E)\n-1 8 0\n0 9 0\n")
            data = "# E (eV) ldos(E) pdos(E)\n-1 1 1\n0 2 2\n"
            (work / "Al.pdos_atm#1(Al)_wfc#1(s)").write_text(data)
            cat = Catalog(p)
            c = charts.from_run(cat, p, {"key": "run"})[0]
            self.assertEqual(len(c["series"]), 1)
            self.assertTrue(cat.issues)
            (work / "Si.pdos_atm#1(Si)_wfc#1(s)").write_text(data)
            c = charts.from_run(Catalog(p), p, {"key": "run"})[0]
            self.assertEqual(len(c["series"]), 2)
            self.assertFalse(any("Al" in s["name"] for s in c["series"]))

    def test_matdyn_plotband_points_signed_units_and_cuts(self):
        sample = "&plot nbnd= 3, nks= 4 /\n" + "".join(
            f"{x} 0 0\n -33.35640952 0\n 66.71281904\n" for x in [0, 0.25, 0.75, 1]
        )
        chart = charts.matdyn_frequencies(sample, "cm-1", [2])
        self.assertAlmostEqual(chart["series"][0]["y"][1], -1, 8)
        self.assertAlmostEqual(chart["series"][2]["y"][3], 2, 8)
        self.assertEqual(chart["x"], [0, 0.25, 0.25, 0.5])
        for text in [
            sample.replace("nks= 4", "nks= 3"),
            sample.replace("nbnd= 3", "nbnd= 4"),
            sample.split("66.71")[0],
        ]:
            with self.assertRaises(ValueError):
                charts.matdyn_frequencies(text, "cm-1")
        with self.assertRaises(ValueError):
            charts.matdyn_frequencies(sample, "eV")

    def test_matdyn_qe75_fourth_column_is_not_a_coordinate(self):
        data = "&plot nbnd=3, nks=2 /\n0 0 0 7.0\n-1 0 3\n0 .3 .4 9.0\n4 5 6\n"
        chart = charts.matdyn_frequencies(data, "THz")
        self.assertEqual(chart["coords"], [[0, 0, 0], [0, .3, .4]])
        self.assertEqual(chart["x"], [0, .5])
        self.assertEqual(chart["series"][0]["y"], [-1, 4])
        for value in ("", "NaN", "1 2"):
            with self.assertRaises(ValueError):
                charts.matdyn_frequencies(data.replace("9.0", value), "THz")

    def test_blocks_labels_and_order(self):
        c = charts.bands_gnu(BANDS, 0, breaks=[2])
        self.assertEqual(c["series"][1]["y"], [2, 1.3, 1.2, 1.8])
        self.assertEqual(c["breaks"], [2])
        ticks, cut = charts.ticks_for_path(
            [[0, 0, 0, 3], [0, 0.5, 0, 1], [0.5, 0.5, 0, 2], [0.5, 0.5, 0.5, 1]], 7, True
        )
        self.assertEqual(ticks, [[0, "Γ"], [3, "X"], [4, "M"], [6, "R"]])
        self.assertEqual(cut, [4])
        for text in [BANDS.replace("0 2", "1 2"), BANDS.replace("1.8", "nan"), "1 3\n0 4\n"]:
            with self.assertRaises(ValueError):
                charts.bands_gnu(text, 0)
        with self.assertRaises(ValueError):
            charts.bands_gnu(BANDS, 1)
        with self.assertRaises(ValueError):
            charts.bands_gnu(BANDS, 0, breaks=[4])
        with self.assertRaises(ValueError):
            charts.bands_gnu(BANDS, 0, ticks=[[5, "K"]])

    def test_dispersion_signed_thz_no_bridging(self):
        data = "point_index,branch,q_x_rlu,q_y_rlu,q_z_rlu,x_native_2pi_over_a,signed_freq_THz,signed_freq_cm1,segment\n"
        for i in range(4):
            for j in [-1, 0, 1]:
                data += (
                    f"{i},{j + 2},0,0,{i / 10},{i / 10},{j},{j * 33.35640952},"
                    + ("Gamma-X" if i < 2 else "X-M")
                    + "\n"
                )
        c = charts.dispersion(data)
        self.assertEqual(c["ticks"], [[0, "Γ"], [2, "X"], [3, "M"]])
        self.assertEqual(c["series"][0]["y"], [-1] * 4)
        # Gamma and Γ are aliases, including within one point.
        alias = data.replace("Gamma-X", " Γ - X ", 1)
        self.assertEqual(charts.dispersion(alias)["ticks"], c["ticks"])
        rows = data.splitlines()
        rows[2] = rows[2].replace("Gamma-X", "Gamma-L")
        for bad in [
            data.replace("X-M", "R-M"),
            "\n".join(rows),  # only branch 2 disagrees
            data.replace("Gamma-X", "-X"),
            data.replace("X-M", "X- "),
            data.replace("-33.", "33."),
            data.replace("0,1,", "0,3,", 1),
            data.rsplit("\n", 2)[0],
        ]:
            with self.subTest(data=bad), self.assertRaises(ValueError):
                charts.dispersion(bad)

    def test_dos_total_and_spin_projections(self):
        total = "# E (eV) dosup dosdw Int\n0 1 2 0\n1 4 5 3"
        partial = "# E(eV) ldosup ldosdw a b\n0 .1 .2 100 200\n1 .3 .4 100 200"
        curve = charts.dos(total, [("x", partial), ("x", partial)], 1, "Fermi")
        self.assertEqual(curve["x"], [-1, 0])
        self.assertEqual([s["y"] for s in curve["series"]], [[1, 4], [-2, -5], [0.2, 0.6], [-0.4, -0.8]])
        self.assertEqual(charts.group_pdos("x.pdos_atm#2(Ag)_wfc#3(d)"), "Ag · d")
        for data in [partial.replace("1 .3", "2 .3"), partial.replace("eV", "Ry"), "0 1 2\n1 1 2\n"]:
            with self.assertRaises(ValueError):
                charts.dos(total, [("x", data)])

    def test_dos_requires_ev_on_the_energy_axis(self):
        rows = "0 1 0\n1000 2 2\n"
        for label in ("E (eV)", "E(eV)", "E_eV", "Energy [eV]", "E-EF (eV)"):
            with self.subTest(label=label):
                chart = charts.dos(f"# {label} dos(E) Int dos(E)\n" + rows)
                self.assertEqual(chart["x"], [0, 1000])
        self.assertEqual(charts.dos(rows)["x"], [0, 1000])
        for label in ("E (meV)", "E_keV", "Energy [Ha]", "E", "E (meV)\n# eV calibration",
                      "E (J) DOS (states/eV)\n# eV calibration", "E (Rydberg)", "E (eV/atom)",
                      "E (THz)\n# E (eV)", "E (eV) DOS (states/J)"):
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "eV"):
                charts.dos(f"# {label} DOS (states/eV) Int\n" + rows)
        with self.assertRaisesRegex(ValueError, "eV"):
            charts.dos(rows, [("X", "# E (meV) ldos(E) pdos(E)\n" + rows)])
        with self.assertRaisesRegex(ValueError, "eV"):
            charts.dos(rows, [("X", "# E (J) ldos(E) pdos(E)\n# eV calibration\n" + rows)])

    def test_import_declaration_and_local_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "b.gnu").write_text(BANDS)
            (p / "x.dos").write_text("0 1\n1 3\n")
            plots = [
                {
                    "kind": "bands",
                    "file": "b.gnu",
                    "zero_eV": 0,
                    "reference": "VBM",
                    "break_before": [3],
                    "ticks": [[1, "Γ"]],
                },
                {"kind": "dos", "file": "x.dos", "zero_eV": 1, "reference": "Fermi"},
            ]
            plots += [
                {**plots[0], "file": "../outside.gnu"},
                {**plots[0], "file": "POTCAR"},
                {**plots[0], "break_before": [1]},
                {**plots[1], "zero_eV": "NaN"},
            ]
            (p / "plots.json").write_text(json.dumps({"plots": plots}))
            data = build(data=p)
            self.assertEqual(len(data["charts"]), 2)
            self.assertEqual(data["charts"][0]["breaks"], [2])
            self.assertEqual(data["charts"][1]["x"], [-1, 0])
            self.assertGreaterEqual(len(data["issues"]), 3)
            self.assertTrue(all(f["sha256"] for f in data["files"]))

    def test_edge_summary_must_fit_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "input").mkdir()
            (p / "output").mkdir()
            card = {
                "stage": "bands",
                "path": [[0, 0, 0, 2], [0.5, 0, 0, 1]],
                "cell": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
            }
            (p / "input/params.json").write_text(json.dumps(card))
            (p / "output/edges.tsv").write_text(
                "i\tkx\tky\tkz\tE1_eV\tE2_eV\n1\t0\t0\t0\t0\t2\n2\t.25\t0\t0\t1\t4\n3\t.5\t0\t0\t0\t5\n"
            )
            meta = {"VBM_eV": 1, "CBM_eV": 2, "nk": 3, "gap_eV": 1, "direct_eV": 2}
            check = p / "output/checks.json"
            check.write_text(json.dumps(meta))
            c = charts.electronic(Catalog(p), p)
            self.assertEqual(c["edges"]["VBM"]["points"], [1])
            self.assertEqual(c["edges"]["CBM"]["points"], [0])
            self.assertEqual(c["edges"]["direct"], 2)
            for key in ("gap_eV", "CBM_eV", "direct_eV", "nk"):
                check.write_text(json.dumps({**meta, key: 9}))
                with self.assertRaises(ValueError):
                    charts.electronic(Catalog(p), p)

    def test_per_temperature_scattering_and_directional_mfp(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a = root / "T300K_results"
            b = root / "result/T300K"
            a.mkdir()
            b.mkdir(parents=True)
            (a / "thermal_conductivity_accumulated_mfpx.dat").write_text(
                "mfp_nm tcx_W/mK tcx%\n1 0.2 10\n2 2 100\n"
            )
            (a / "lifetime_freq.dat").write_text("freq_THz lifetime_ps\n2 5\n1 3\n")
            (b / "scattering_rates_freq.dat").write_text(
                "freq_THz rate_total rate_anharm rate_isotopic rate_boundary\n1 .2 .1 .1 0\n1 .3 .2 .1 0\n"
            )
            d = build(data=root)
            self.assertFalse(d["issues"])
            self.assertEqual(len(d["charts"]), 3)
            self.assertEqual(
                next(c for c in d["charts"] if c["kind"] == "kappa")["series"][0]["y"], [0.2, 2]
            )
            self.assertTrue(
                all(s["scatter"] for c in d["charts"] if c["kind"] == "scatter" for s in c["series"])
            )
            self.assertEqual(len(sheng_chart("300 1 0 0 0 2 0 0 0 3 5", "CONV")["x"]), 1)
            with self.assertRaises(ValueError):
                accumulation("mfp_nm tcy_W/mK tcx%\n1 0.1 1")

    def test_shengbte_preserves_channel_and_units(self):
        text = "300 1 0 0 0 2 0 0 0 3 9\n600 4 0 0 0 5 0 0 0 6 11"
        c = sheng_chart(text, "CONV")
        self.assertEqual([s["y"] for s in c["series"]], [[1, 4], [2, 5], [3, 6]])
        with self.assertRaises(ValueError):
            sheng_chart(text.replace(" 3 9", " 3"), "CONV")
        with self.assertRaises(ValueError):
            sheng_chart(text.replace("600", "300"), "CONV")
        a = accumulation("freq_THz xx_W/mK yy_W/mK zz_W/mK avg_W/mK\n0 0 0 0 0\n1 2 3 4 3")
        self.assertIn("RTA", a["title"])
        self.assertEqual(a["series"][-1]["y"], [0, 3])
        with self.assertRaises(ValueError):
            accumulation("f x y z avg\n1 1 2 3 4")

    def test_plot_cli_break_and_compatibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "bands.gnu").write_text(BANDS)

            def plot(name, *options):
                return subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        "-X",
                        "utf8",
                        str(ROOT / ".dsh/skills/qe/scripts/plot_qe_bands.py"),
                        "bands.gnu",
                        "--zero",
                        "0",
                        "--reference",
                        "VBM",
                        "--out",
                        name,
                        "--occupied",
                        "1",
                        *options,
                    ],
                    cwd=p,
                    capture_output=True,
                    encoding="utf-8",
                    timeout=60,
                )

            good = plot("cut.svg", "--break-before", "3", "--tick", "2", "X", "--tick", "3", "M")
            self.assertEqual(good.returncode, 0, good.stderr)
            meta = json.loads(good.stdout)
            self.assertEqual(meta["break_before"], [3])
            self.assertAlmostEqual(meta["path_gap_eV"], 1.2)
            svg = ET.parse(p / "cut.svg").getroot()
            colored = [p for p in svg.iter() if "#165b81" in p.get("style", "").lower()]
            self.assertEqual(len(colored), 4)
            self.assertTrue(all(len(re.findall("L", p.get("d"))) == 1 for p in colored))
            old = plot("old.svg")
            self.assertEqual(old.returncode, 0, old.stderr)
            self.assertNotIn("break_before", json.loads(old.stdout))
            for arg in [("1",), ("2",), ("4",), ("5",), ("3", "--break-before", "3")]:
                self.assertNotEqual(plot("bad.svg", "--break-before", *arg).returncode, 0)
                self.assertFalse((p / "bad.svg").exists())
