"""核对绘图及能谱对比的数值与实际产物。"""
import xml.etree.ElementTree as ET

from test_qe import Sandbox


class Figures(Sandbox):
    def setUp(self):
        super().setUp()
        self.data = self.put("a.gnu", "0 1\n0.4 2\n1 0\n\n0 4\n0.4 5\n1 6\n")
        self.opts = ["--zero", "2", "--reference", "VBM", "--out", "a.svg"]

    def test_extrema_and_source_protection(self):
        labels = self.put("a.labelinfo.dat", "Γ 1 0 0 0 0\nX 3 1 0.5 0 0\n")
        r = self.cli("plot_qe_bands", self.data, *self.opts, "--labels", labels, "--occupied", 1)
        self.assertEqual(r["path_gap_eV"], 2)
        self.assertEqual(r["path_vbm"]["indices"], [2])
        svg = self.work / "a.svg"
        tree = ET.parse(svg)
        self.assertIn("Γ", list(tree.getroot().itertext()))
        initial = svg.read_bytes()
        self.cli("plot_qe_bands", self.data, *self.opts, code=2)
        self.assertEqual(svg.read_bytes(), initial)

    def test_wrong_grid(self):
        self.cli("plot_qe_bands", self.put("b", "0 0\n1 1\n\n0 1\n2 3"), *self.opts, code=2)
        self.cli("plot_qe_bands", self.data, *self.opts, "--tick", 4, "X", code=2)
        self.assertFalse((self.work/"a.svg").exists())

    def test_dos(self):
        dos = self.put("dos", "# rev 2\n# E (eV) dos(E) Int dos(E)\n0 3 0\n1 4 6")
        a = self.put("A", "# E (eV) ldos(E) pdos(E)\n0 1 1\n1 2 2")
        b = self.put("B", "# E (eV) ldos(E) pdos(E)\n0 0 0\n1 1 1")
        r = self.cli("plot_qe_dos", dos, *self.opts, "--pdos", "s", a, "--pdos", "s", b)
        self.assertEqual(r["peaks_states_per_eV"]["s"], [3.0])
        ET.parse(self.work / "a.svg")

    def test_spin(self):
        dos = self.put("dos", "# E dosup(E) dosdw(E) Int dos(E)\n0 3 1 0\n1 4 2 6")
        p = self.put("p", "# E ldosup(E) ldosdw(E) pdosup pdosdw\n0 3 1 3 1\n1 4 2 4 2")
        r = self.cli("plot_qe_dos", dos, *self.opts, "--spin", "--pdos", "s", p)
        self.assertEqual(r["peaks_states_per_eV"]["s"], [4, 2])
        self.cli("plot_qe_dos", dos, *self.opts[:-1], "spin.png", code=2)

    def test_invalid_dos(self):
        dos = self.put("dos", "0 3 0\n1 4 4")
        for bad in ("0 1 1\n2 1 1", "0 nan 0\n1 4 4", "0 1 1\n0 4 4"):
            self.cli("plot_qe_dos", dos, *self.opts, "--pdos", "s", self.put("p", bad), code=2)
        self.assertFalse((self.work / "a.svg").exists())

    def test_dos_rejects_non_ev_units_before_plotting(self):
        rows = "0 1 0\n1000 2 2\n"
        total = self.put("total", "# E (eV) dos(E) Int dos(E)\n" + rows)
        for label in ("E (meV)", "E_keV", "Energy [Ha]"):
            with self.subTest(label=label):
                dos = self.put("dos", f"# {label} DOS (states/eV) Int\n" + rows)
                self.cli("plot_qe_dos", dos, *self.opts, code=2)
        part = self.put("p", "# E (meV) ldos(E) pdos(E)\n" + rows)
        self.cli("plot_qe_dos", total, *self.opts, "--pdos", "s", part, code=2)
        self.assertFalse((self.work / "a.svg").exists())

    def test_wannier(self):
        k = "3\n0 0 0\n0.3 0 0\n0.5 0 0\n"
        args = ["--dft", self.data, "--wannier", self.put("w.dat", "0 2.001\n0.3 3.009\n1 1"),
                "--dft-k", self.put("dk", k), "--wannier-k", self.put("wk", k.replace("0.5", "-0.5")),
                "--first-band", "1", "--dft-zero", "2", "--wannier-zero", "3", "--window", "-2", "1"]
        r = self.cli("compare_wannier", *args)
        self.assertAlmostEqual(r["max_meV"], 9)
        self.assertEqual(r["worst"]["k_index"], 2)
        self.cli("compare_wannier", *args, "--tol-mev", 9, code=1)
        self.cli("compare_wannier", *args[:-1], 4, code=2)
        self.put("wk", k.replace("0.3", "0.4"))
        self.cli("compare_wannier", *args, code=2)

    def test_closed_window_after_energy_shift(self):
        # 两种符号的窗边都要进掩码。偏差恰为 10 meV 时仍须拒绝。
        k = "0 0 0\n0.3 0 0\n0.5 0 0\n"
        for edge, shifted in (("6.7", "6.8"), ("6.5", "6.4"), ("6.8", "6.7")):
            a = self.put("dft", f"0 {edge}\n0.3 6.6\n1 6.6")
            b = self.put("wan", f"0 {shifted}\n0.3 6.6\n1 6.6")
            args = ["--dft", a, "--wannier", b, "--dft-k", self.put("dk", k),
                    "--wannier-k", self.put("wk", k), "--first-band", "1", "--dft-zero", "6.6",
                    "--wannier-zero", "6.6", "--window", "-0.1", "0.1", "--tol-mev", "10"]
            r = self.cli("compare_wannier", *args, code=1)
            self.assertEqual(r["compared_k"], 3)
            self.assertAlmostEqual(r["max_meV"], 100)
        self.put("dft", "0 6.6\n0.3 6.6\n1 6.6")
        self.put("wan", "0 6.61\n0.3 6.6\n1 6.6")
        self.cli("compare_wannier", *args, code=1)
        self.put("dft", "0 6.6\n0.3 6.6\n1 6.6\n\n0 6.7\n0.3 7\n1 7")
        self.cli("compare_wannier", *args, code=2)
