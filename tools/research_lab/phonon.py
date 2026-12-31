"""QE 7 XML displacements and matched matdyn flvec (not fleig). No diagonalization."""

from __future__ import annotations

import math
import re
from xml.etree import ElementTree as ET

from .sources import safe_text

BOHR_ANGSTROM = 0.529177210903
CM1_PER_THZ = 1 / 0.0299792458
MAX_ATOMS = 128
NUM = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eEdD][-+]?\d+)?"


def numbers(s, n):
    values = (s or "").split()
    if len(values) != n or not all(re.fullmatch(NUM, x) for x in values):
        raise ValueError("字段数量或数字无效")
    a = [float(x.replace("D", "E").replace("d", "e")) for x in values]
    if not all(math.isfinite(v) for v in a):
        raise ValueError("声子字段含非有限值")
    return a


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def geometry(root):
    data = root.find("GEOMETRY_INFO")
    if data is None:
        raise ValueError("缺少几何信息")
    atoms, types = int(data.findtext("NUMBER_OF_ATOMS", "0")), int(data.findtext("NUMBER_OF_TYPES", "0"))
    if not 1 <= types <= atoms <= MAX_ATOMS:
        raise ValueError("原子数或元素类型数超出范围")
    alat = numbers(data.findtext("CELL_DIMENSIONS"), 6)[0] * BOHR_ANGSTROM
    at = numbers(data.findtext("AT"), 9)
    axes = [at[i : i + 3] for i in range(0, 9, 3)]
    if not 0 < alat < 1e5 or abs(dot(axes[0], cross(axes[1], axes[2]))) < 1e-10:
        raise ValueError("缺少有效原胞")
    labels, masses, xyz = [], [], []
    for n in range(1, atoms + 1):
        item = data.find("ATOM." + str(n))
        if item is None:
            raise ValueError("原子序号不完整")
        # QE XML 属性可能带前导/尾随空格（如 INDEX=" 1"），拼接查找前先去除。
        index = item.get("INDEX", "").strip()
        name = data.findtext("TYPE_NAME." + index, "").strip()
        if (
            not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,11}", name)
            or item.get("SPECIES", "").strip() != name
        ):
            raise ValueError("原子类型或顺序不符")
        mass = numbers(data.findtext("MASS." + index), 1)[0]
        if mass <= 0 or not 1 <= int(index) <= types:
            raise ValueError("无效原子质量或索引")
        labels.append(name)
        masses.append(mass)
        xyz.append([v * alat for v in numbers(item.get("TAU"), 3)])
    return {
        "cell": [[x * alat for x in row] for row in axes],
        "labels": labels,
        "masses": masses,
        "xyz": xyz,
        "alat": alat,
    }


def mode(freq, flat, atoms):
    if len(flat) != 6 * atoms or not all(math.isfinite(v) for v in flat):
        raise ValueError("位移长度或格式错误")
    norm = math.sqrt(dot(flat, flat))
    if abs(norm - 1) > 0.002:
        raise ValueError("位移未按 QE flvec 归一化或被截断")
    if not math.isfinite(freq) or abs(freq) > 1e6:
        raise ValueError("无效频率")
    return {"f": freq, "u": [round(v / norm, 12) for v in flat]}


def qpoint(structure, cart, modes):
    if len(modes) != len(structure["xyz"]) * 3:
        raise ValueError("需要每个 q 点完整的 3N 个模式")
    q = [dot(cart, row) / structure["alat"] for row in structure["cell"]]
    if not all(math.isfinite(x) for x in q):
        raise ValueError("无效 q 坐标")
    return {"q": q, "cart": cart, "modes": modes}


def parse_xml(text):
    if re.search(r"<!DOCTYPE|<!ENTITY", text, re.I):
        raise ValueError("不支持 XML 外部定义")
    # QE 7.0 can close <Root> with a lowercase tag. Repair only that final spelling in memory.
    repaired = bool("<Root>" in text and re.search(r"</root>\s*$", text))
    if repaired:
        text = re.sub(r"</root>\s*$", "</Root>", text)
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError("XML 结构不完整") from exc
    struct = geometry(root)
    cart = numbers(root.findtext("./DYNAMICAL_MAT_.1/Q_POINT"), 3)
    data = root.find("FREQUENCIES_THZ_CMM1")
    if data is None:
        raise ValueError("没有原始频率与位移")
    modes = []
    n = len(struct["labels"])
    names = {prefix + str(i) for i in range(1, 3 * n + 1) for prefix in ("OMEGA.", "DISPLACEMENT.")}
    if len(data) != 6 * n or {tag.tag for tag in data} != names:
        raise ValueError("缺失或重复的模式")
    for i in range(1, 3 * n + 1):
        f, cm = numbers(data.findtext("OMEGA." + str(i)), 2)
        if not math.isclose(f * CM1_PER_THZ, cm, abs_tol=2e-4, rel_tol=5e-6):
            raise ValueError("THz 与 cm⁻¹ 不一致")
        modes.append(mode(f, numbers(data.findtext("DISPLACEMENT." + str(i)), 6 * n), n))
    return struct, {**qpoint(struct, cart, modes), "root_fixed": repaired}


def parse_flvec(text, struct):
    """Parse matdyn normalized displacement output. The q coordinates here are 2π/alat."""
    points, cart, modes, vector = [], None, [], []
    freq = None
    nat = len(struct["xyz"])

    def close_mode():
        if freq is not None:
            modes.append(mode(freq, vector, nat))

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if re.match(r"^q\s*=", line, re.I):
            close_mode()
            if cart is not None:
                points.append(qpoint(struct, cart, modes))
            cart = numbers(line.split("=", 1)[1], 3)
            modes, freq, vector = [], None, []
        elif re.match(r"^(?:freq|omega)\s*\(", line, re.I):
            close_mode()
            m = re.match(
                r"^(?:freq|omega)\s*\(\s*(\d+)\s*\)\s*=\s*("
                + NUM
                + r")\s*\[THz\]\s*=\s*("
                + NUM
                + r")\s*\[cm-1\]",
                line,
                re.I,
            )
            if not m or cart is None or int(m[1]) != len(modes) + 1:
                raise ValueError("flvec 模式顺序或频率单位不符")
            freq, cm = numbers(m[2] + " " + m[3], 2)
            if not math.isclose(freq * CM1_PER_THZ, cm, abs_tol=0.0003, rel_tol=5e-6):
                raise ValueError("flvec 频率对照不符")
            vector = []
        elif line.startswith("("):
            if freq is None or not line.endswith(")"):
                raise ValueError("flvec 位移未绑定频率")
            vector.extend(numbers(line[1:-1], 6))
    close_mode()
    if cart is not None:
        points.append(qpoint(struct, cart, modes))
    if not points:
        raise ValueError("未找到 flvec")
    return points


def contributions(struct, point, branch):
    """Percent of squared displacement, and separately of the mass metric."""
    u = point["modes"][branch]["u"]
    result = {}
    for i, name in enumerate(struct["labels"]):
        sq = sum(x * x for x in u[6 * i : 6 * i + 6])
        pair = result.setdefault(name, [0.0, 0.0])
        pair[0] += sq
        pair[1] += struct["masses"][i] * sq
    for index in (0, 1):
        total = sum(x[index] for x in result.values())
        for pair in result.values():
            pair[index] *= 100 / total
    return result


def xml_groups(cat, folders, task_key="", run_key=""):
    groups = []
    for base in folders:
        series = {}
        for path in cat.glob(base, "*.xml"):
            hit = re.fullmatch(r"(.*dyn)(\d+)\.xml", path.name, re.I)
            if hit and int(hit[2]) > 0:
                series.setdefault(hit[1], []).append((int(hit[2]), path))
        for prefix, paths in series.items():
            dataset = {}
            indices = set()
            for index, path in sorted(paths):
                try:
                    struct, point = parse_xml(cat.text(path))
                    if dataset and struct != dataset["structure"]:
                        raise ValueError("同组结构不一致")
                    if index in indices:
                        raise ValueError("q 序号重复")
                    if not dataset:
                        dataset = {
                            "task": task_key,
                            "run": run_key,
                            "name": (run_key + " · " if run_key else "") + prefix,
                            "kind": "DFPT 原始网格",
                            "structure": struct,
                            "points": [],
                        }
                    dataset["points"].append({**point, "index": index, "source": cat.ref(path)})
                    indices.add(index)
                except (OSError, ValueError, IndexError, TypeError) as exc:
                    cat.warn(path, "未载入振型 · " + safe_text(exc))
            if dataset:
                groups.append(dataset)
    return groups


def mode_series(cat, task, run):
    folder = task / run["key"]
    return xml_groups(
        cat,
        (
            folder / "remote_transfer/upstream_dyn",
            folder / "output/work",
            folder / "output",
            folder / "input",
        ),
        cat.name(task),
        run["key"],
    )
