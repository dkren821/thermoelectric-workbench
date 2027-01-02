"""Pure readers for plot tables. Curves retain the exact source order and discontinuities."""

from __future__ import annotations

import csv
import math
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from .phonon import numbers, CM1_PER_THZ
from .sources import safe_text
from .parameters import qe

HARTREE_EV = 27.211386245988


def finite(v):
    if isinstance(v, bool):
        raise ValueError("数值不能是布尔值")
    x = float(str(v).strip().replace("d", "e").replace("D", "E"))
    if not math.isfinite(x):
        raise ValueError("曲线含非有限数")
    return x


def curve(title, kind, x, lines, x_label, y_label, **attrs):
    x = [finite(v) for v in x]
    if kind not in {"scatter", "kappa"} and len(x) < 2:
        raise ValueError("曲线至少需要两个点")
    if not x or (
        kind != "scatter" and (any(a > b for a, b in zip(x, x[1:])) or (len(x) > 1 and x[-1] <= x[0]))
    ):
        raise ValueError("横坐标缺失或顺序异常")
    cuts = attrs.get("breaks", [])
    if sorted(set(cuts)) != cuts or any(type(i) is not int or i < 1 or i >= len(x) for i in cuts):
        raise ValueError("曲线断点无效")
    for i, label in attrs.get("ticks", []):
        if type(i) is not int or not 0 <= i < len(x) or not isinstance(label, str):
            raise ValueError("坐标标签无效")
    series = []
    for name, ys in lines:
        vals = [finite(v) for v in ys]
        if len(vals) != len(x):
            raise ValueError("曲线长度与横坐标不符")
        series.append({"name": str(name), "y": vals})
        if kind == "scatter":
            series[-1].update(scatter=True, size=2.4)
    if not series:
        raise ValueError("未找到可绘制序列")
    return {
        "title": title,
        "kind": kind,
        "x": x,
        "series": series,
        "xlabel": x_label,
        "ylabel": y_label,
        **attrs,
    }


def dispersion(text):
    points, ticks, branches = [], [], []
    last = None
    for row in csv.DictReader(text.splitlines()):
        idx, branch = int(row["point_index"]), int(row["branch"])
        q = [finite(row["q_" + axis + "_rlu"]) for axis in "xyz"]
        x = finite(row["x_native_2pi_over_a"])
        f = finite(row["signed_freq_THz"])
        if abs(f * CM1_PER_THZ - finite(row["signed_freq_cm1"])) > 0.0003:
            raise ValueError("频率单位冲突")
        segment = [s.strip() for s in row["segment"].replace("Gamma", "Γ").split("-")]
        if len(segment) != 2 or not all(segment):
            raise ValueError("需要分段标签")
        if idx == len(points):
            if last is None:
                ticks.append([0, segment[0]])
            elif last != segment:
                if last[-1] != segment[0]:
                    raise ValueError("不连续的路径需要分图")
                ticks.append([idx, segment[0]])
            last = segment
            points.append((q, x))
            branches.append([])
        elif segment != last:
            raise ValueError("同一路径点的各支分段标签不一致")
        if idx != len(points) - 1 or points[-1] != (q, x) or branch != len(branches[-1]) + 1:
            raise ValueError("路径点或支号有缺失、错序或重复")
        branches[-1].append(f)
    if not points or len(set(map(len, branches))) != 1 or len(branches[0]) % 3:
        raise ValueError("各路径点的支数不完整")
    ticks.append([len(points) - 1, last[-1]])
    return curve(
        "声子色散 · " + "–".join(t[1] for t in ticks),
        "phonon",
        [x for _, x in points],
        [(f"ν {i + 1}", col) for i, col in enumerate(zip(*branches))],
        "路径距离 (2π/a)",
        "频率 (THz)",
        ticks=ticks,
        coords=[q for q, _ in points],
        note="插值频率，负值保留。未绑定同批路径位移，不能据邻近网格点生成动画。",
    )


def bands_gnu(text, zero, ticks=None, breaks=None, reference="absolute"):
    """bands.x two-column blocks. Indices in this module are zero-based."""
    if not reference or (reference == "absolute" and zero != 0):
        raise ValueError("能量参考与零点不符")
    x, lines = [], []
    for block in re.split(r"\r?\n[ \t]*\r?\n", text.strip()):
        rows = [numbers(s, 2) for s in block.splitlines() if s.strip() and not s.strip().startswith("#")]
        if not rows:
            continue
        axis, values = zip(*rows)
        if x and x != list(axis):
            raise ValueError("各带路径不一致")
        x = list(axis)
        lines.append(("带 " + str(len(lines) + 1), [v - zero for v in values]))
    return curve(
        "电子能带",
        "bands",
        x,
        lines,
        "波矢路径",
        energy_axis(reference),
        ticks=ticks or [],
        breaks=breaks or [],
        zero=zero,
        reference=reference,
        note="路径采样不证明全布里渊区的带边极值。",
    )


def energy_axis(reference):
    return "E (eV)" if reference == "absolute" else "E − " + reference + " (eV)"


def dos(text, projected=(), zero=0.0, reference="absolute"):
    """Do not add the individual m-components to a column that already sums them."""
    if not reference or (reference == "absolute" and zero != 0):
        raise ValueError("能量参考与零点不符")

    def table(s, partial):
        header = "\n".join(row.lstrip() for row in s.lower().splitlines() if row.lstrip().startswith("#"))
        qe.check_dos_header(header)
        split = bool(re.search(r"dos[_ -]?(up|dw|down)", header))
        values = [
            [finite(v) for v in row.split()]
            for row in s.splitlines()
            if row.strip() and not row.lstrip().startswith("#")
        ]
        if len(values) < 2 or len(set(map(len, values))) != 1:
            raise ValueError("DOS 数据不完整")
        n = len(values[0])
        if partial:
            if n < (5 if split else 3) or (split and n % 2 != 1) or (not split and n > 3 and not header):
                raise ValueError("PDOS 表头或自旋列不明")
        elif n not in ((3, 4) if split else (2, 3)) or "ldos" in header or "pdos" in header:
            raise ValueError("总 DOS 列数或表头不符")
        x = [row[0] for row in values]
        if any(a >= b for a, b in zip(x, x[1:])):
            raise ValueError("DOS 能量轴必须递增")
        return x, [[r[i] for r in values] for i in range(1, 3 if split else 2)]

    x, total = table(text, False)
    sets = {"总 DOS": total}
    for label, part in projected:
        if not label or label == "总 DOS":
            raise ValueError("投影名称无效")
        axis, cols = table(part, True)
        if (
            len(cols) != len(total)
            or len(axis) != len(x)
            or any(abs(a - b) > 1e-7 for a, b in zip(x, axis))
        ):
            raise ValueError("PDOS 与总 DOS 网格或自旋不匹配")
        if label in sets:
            cols = [[a + b for a, b in zip(u, v)] for u, v in zip(cols, sets[label])]
        sets[label] = cols
    lines = []
    for name, cols in sets.items():
        lines.append((name + (" ↑" if len(cols) == 2 else ""), cols[0]))
        if len(cols) == 2:
            lines.append((name + " ↓", [-y for y in cols[1]]))
    return curve(
        "电子态密度",
        "dos",
        [v - zero for v in x],
        lines,
        energy_axis(reference),
        "DOS (states/eV)",
        zero=zero,
        reference=reference,
        note="同网格投影按元素、轨道汇总。自旋向下的曲线作负向镜像。",
    )


def ticks_for_path(knots, count, cubic):
    """A single interval is a discontinuity for these exported paths. Confirm against k coordinates."""
    names = {(0.0, 0.0, 0.0): "Γ", (0.0, 0.0, 0.5): "X", (0.0, 0.5, 0.5): "M", (0.5, 0.5, 0.5): "R"}
    idx, ticks, breaks = 0, [], []
    for n, row in enumerate(knots):
        if len(row) != 4:
            raise ValueError("crystal_b 路径格式错误")
        q = tuple(finite(v) for v in row[:3])
        name = names.get(tuple(sorted(abs(x) for x in q))) if cubic else None
        ticks.append([idx, name or "(" + ",".join(f"{v:g}" for v in q) + ")"])
        if n < len(knots) - 1:
            steps = finite(row[-1])
            if not steps.is_integer() or steps < 0:
                raise ValueError("路径步数无效")
            idx += max(1, int(steps))
            if steps <= 1:
                breaks.append(idx)
    if idx + 1 != count or not knots:
        raise ValueError("路径点数与参数卡不一致")
    return ticks, breaks


def electronic(cat, folder):
    path = folder / "output/edges.tsv"
    checks_path, card_path = folder / "output/checks.json", folder / "input/params.json"
    card = cat.optional(card_path, True)
    if not card.get("path") or card.get("stage") != "bands":
        return None
    checks = cat.optional(checks_path, True)
    if not checks or not cat.valid(path):
        return None
    refs = [cat.ref(f) for f in (path, checks_path, card_path)]
    zero = finite(checks["VBM_eV"])
    edges = list(csv.DictReader(cat.text(path).splitlines(), delimiter="\t"))
    if (
        not edges
        or len(edges) != checks["nk"]
        or any(int(row["i"]) != i + 1 for i, row in enumerate(edges))
    ):
        raise ValueError("带边表与路径点号不符")
    names = [k for k in edges[0] if re.fullmatch(r"E\d+_eV", k)]
    coords = [[finite(row["k" + a]) for a in "xyz"] for row in edges]
    cell = card.get("cell", [])
    cubic = len(cell) == 3 and all(
        abs(cell[i][j] - (cell[0][0] if i == j else 0)) < 1e-7 for i in range(3) for j in range(3)
    )
    ticks, breaks = ticks_for_path(card["path"], len(edges), cubic)
    if cubic and any(math.dist(coords[i], k[:3]) > 1e-5 for (i, _), k in zip(ticks, card["path"])):
        raise ValueError("实际端点与参数卡不一致")
    energies = [[finite(row[n]) for n in names] for row in edges]
    band_nums = [int(n[1:-3]) for n in names]
    if not names or 0 in band_nums or len(set(band_nums)) != len(band_nums):
        raise ValueError("带边表的带号无效")
    cb, gap = finite(checks["CBM_eV"]), finite(checks["gap_eV"])
    if abs(cb - zero - gap) > 1e-5:
        raise ValueError("带边能量与带隙不符")
    info = {"gap": gap}
    for name, energy, bound in (("VBM", zero, max), ("CBM", cb, min)):
        matches = [i for i, col in enumerate(zip(*energies)) if abs(bound(col) - energy) < 1e-5]
        if not matches:
            raise ValueError("带边与采样数据不符")
        places = [
            i for i, row in enumerate(energies) if any(abs(row[j] - energy) < 1e-5 for j in matches)
        ]
        info[name] = {"energy": energy, "bands": [band_nums[j] for j in matches], "points": places}
    direct = min(
        min(row[band_nums.index(b)] for b in info["CBM"]["bands"])
        - max(row[band_nums.index(b)] for b in info["VBM"]["bands"])
        for row in energies
    )
    if "direct_eV" in checks and abs(direct - finite(checks["direct_eV"])) > 1e-5:
        raise ValueError("直接带隙与带边表不符")
    info["direct"] = direct
    complete = False
    xmls = cat.glob(folder / "output/work/out", "*.save/data-file-schema.xml")
    if len(xmls) == 1:
        raw = cat.text(xmls[0])
        if "<!DOCTYPE" in raw or "<!ENTITY" in raw:
            raise ValueError("不读取含外部定义的 XML")
        try:
            xml = ET.fromstring(raw)
        except ET.ParseError as exc:
            raise ValueError("电子结构 XML 解析失败") from exc
        rows = xml.findall("./output/band_structure/ks_energies")
        if len(rows) != len(edges):
            raise ValueError("路径和 XML 点数不一致")
        nbnd = int(xml.findtext("./output/band_structure/nbnd", "0"))
        all_e = [[x * HARTREE_EV for x in numbers(row.findtext("eigenvalues"), nbnd)] for row in rows]
        if any(
            abs(ys[n - 1] - v) > 2e-4 for ys, row in zip(all_e, energies) for n, v in zip(band_nums, row)
        ):
            raise ValueError("完整能带与带边表数值不一致")
        full_coords = [numbers(row.findtext("k_point"), 3) for row in rows]
        if any(math.dist(a, b) > 1e-5 for a, b in zip(full_coords, coords)):
            raise ValueError("完整能带与带边表坐标不一致")
        energies, band_nums = all_e, list(range(1, nbnd + 1))
        refs.append(cat.ref(xmls[0]))
        complete = True
    distances = [0.0]
    for i in range(1, len(coords)):
        distances.append(distances[-1] + (0 if i in breaks else math.dist(coords[i - 1], coords[i])))
    return curve(
        "电子能带" if complete else "带边选带",
        "bands",
        distances,
        [(f"带 {n}", [round(y - zero, 8) for y in ys]) for n, ys in zip(band_nums, zip(*energies))],
        "路径距离 (2π/a)",
        energy_axis("VBM"),
        ticks=ticks,
        breaks=breaks,
        refs=refs,
        zero=zero,
        reference="VBM",
        coords=coords,
        window=[-4, 5],
        edges=info,
        note="采用本次 VBM 参考。路径采样带隙 "
        + format(finite(checks["gap_eV"]), ".5g")
        + " eV，限采样点。分离路径间不连线。",
    )


def matdyn_frequencies(text, unit, breaks=()):
    """Read matdyn flfrq in plotband format. Never infer a displacement from an eigenvalue."""
    lines = iter(line.strip() for line in text.splitlines() if line.strip())
    header = next(lines, "")
    match = re.fullmatch(r"&plot\s+nbnd\s*=\s*(\d+)\s*,\s*nks\s*=\s*(\d+)\s*/", header, re.I)
    if not match or unit not in {"cm-1", "THz"}:
        raise ValueError("matdyn 需要 &plot 头和明确的频率单位")
    branches, count = map(int, match.groups())
    if not 3 <= branches <= 3072 or branches % 3 or not 2 <= count <= 100000:
        raise ValueError("matdyn 支数或点数无效")
    locs, values, axis = [], [], [0.0]
    scale = 1 / CM1_PER_THZ if unit == "cm-1" else 1.0
    width = None
    for i in range(count):
        line = next(lines, "")
        if width is None:
            width = len(line.split())
            if width not in (3, 4):
                raise ValueError("matdyn 需要三个 q 分量和可选的 wq")
        # QE 7.5 also writes wq. Validate it, but compute distance from q only.
        q = numbers(line, width)[:3]
        row = []
        while len(row) < branches:
            line = next(lines, "")
            if not line:
                raise ValueError("matdyn 频率截断")
            row.extend(numbers(line, len(line.split())))
        if len(row) != branches:
            raise ValueError("matdyn 频率数不符")
        if locs:
            axis.append(axis[-1] + (0 if i in breaks else math.dist(locs[-1], q)))
        locs.append(q)
        values.append([v * scale for v in row])
    if next(lines, None) is not None:
        raise ValueError("matdyn 点数多于头部声明")
    return curve(
        "matdyn 声子色散",
        "phonon",
        axis,
        [(f"ν {i + 1}", col) for i, col in enumerate(zip(*values))],
        "路径距离 (2π/a)",
        "频率 (THz)",
        breaks=list(breaks),
        coords=locs,
        coords_unit="2π/a",
        note="原生 flfrq 频率，坐标为 2π/a 下的笛卡尔分量。没有同批位移时只可查值。",
    )


def group_pdos(name):
    match = re.search(r"atm#\d+\(([^)]+)\).*wfc#\d+\(([^)]+)\)", name)
    return " · ".join(match.groups()) if match else Path(name).name


def from_run(cat, task, run):
    folder = task / run["key"]
    result = []
    if cat.valid(folder / "output/edges.tsv"):
        try:
            chart = electronic(cat, folder)
            if chart:
                result.append(chart)
        except (ValueError, OSError, KeyError, IndexError, TypeError) as e:
            cat.warn(folder / "output/edges.tsv", "带边图未生成 · " + safe_text(e))
    for path in cat.glob(folder / "outputs", "dispersion_*.csv"):
        try:
            chart = dispersion(cat.text(path))
            chart.update(refs=[cat.ref(path)], variant=path.stem)
            result.append(chart)
        except (ValueError, KeyError, OSError, TypeError, IndexError):
            cat.warn(path, "色散表不完整或单位不符")
    if not any(chart["kind"] == "bands" for chart in result):
        for path in cat.glob(folder / "output/work", "*.bands.dat.gnu"):
            try:
                chart = bands_gnu(cat.text(path), 0)
                chart.update(
                    refs=[cat.ref(path)],
                    title="电子能带 · " + path.name,
                    note="按 GNU 文件的绝对能量和原始距离绘制，未提供断点。分段路径请用 plots.json 声明。",
                )
                result.append(chart)
            except (ValueError, OSError):
                cat.warn(path, " GNU 能带数据不完整")
    totals = cat.glob(folder / "output/work", "*.dos")
    prefixes = {p.stem for p in totals}
    candidates = cat.glob(folder / "output/work", "*.pdos_atm#*") if totals else []
    unpaired = any(p.name.split(".pdos_atm#", 1)[0] not in prefixes for p in candidates)
    for path in totals:
        files = [p for p in candidates if p.name.split(".pdos_atm#", 1)[0] == path.stem]
        if unpaired:
            cat.warn(path, "有投影与总 DOS 前缀不同，未自动合并，请在 plots.json 中显式匹配")
        try:
            chart = dos(cat.text(path), [(group_pdos(p.name), cat.text(p)) for p in files])
            chart["refs"] = [cat.ref(p) for p in [path, *files]]
            result.append(chart)
        except (ValueError, OSError, TypeError):
            cat.warn(path, "DOS 与投影匹配失败")
    for item in result:
        item.update(task=cat.name(task), run=run["key"])
    return result
