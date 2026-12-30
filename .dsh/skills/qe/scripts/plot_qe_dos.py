"""绘制 dos.x 总 DOS 及同网格的 projwfc.x 原子轨道文件，自动合并同名投影。"""
import argparse
from pathlib import Path
import re

import numpy as np

from qe_common import number, read, run
from qe_plot import canvas, options, save


def density(path, spin, projected=False):
    text, src = read(path)
    matrix, headers = [], []
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            headers.append(line.lower())
        elif line.strip():
            matrix.append([number(t) for t in line.split()])
    if len(matrix) < 2 or len(set(map(len, matrix))) != 1:
        raise ValueError(f"{path.name} 行数不足或数据列不齐")
    data = np.array(matrix)
    cols = data.shape[1]
    header = " ".join(headers)
    if not np.all(np.diff(data[:, 0]) > 0):
        raise ValueError("能量列须严格递增")
    # Keep legacy unitless spin headers, but never plot a prefixed eV scale as eV.
    if re.search(r"hartree|\b(?:ry|ha|[fpnuµμmkgt]ev)\b", header.replace("_", " ")):
        raise ValueError("能量必须是 eV")
    split = bool(re.search(r"dos\s*[_-]?(?:up|down|dw)", header))
    if (split and not spin) or (spin and "dos(" in header and not split):
        raise ValueError(f"{path.name} 的自旋表头与 --spin 选择不符")
    if "ik" in header.split():
        raise ValueError("不接受 k 分辨的 DOS 文件")
    if projected:
        if "pdos_tot" in path.name or ("dos" in header and "ldos" not in header):
            raise ValueError("--pdos 需要每个 wfc 的 LDOS 文件，不接受投影总表")
        if cols < (5 if spin else 3) or (spin and cols % 2 != 1):
            raise ValueError("原子投影文件缺少 LDOS 或分量列")
        if not spin and cols > 3 and not header:
            raise ValueError("多列投影缺表头，无法确认自旋口径")
    elif cols not in ((3, 4) if spin else (2, 3)) or "ldos" in header or "pdos" in header:
        raise ValueError("总 DOS 须为 dos.x 输出，末列允许为积分值")
    elif spin and cols == 3 and not split:
        raise ValueError("三列总 DOS 无明确自旋表头，末列可能是积分值")
    # LDOS 已对简并分量求和，不能再叠加后面的 m 分量。
    return data[:, 0], data[:, 1:3 if spin else 2], src


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dos", type=Path)
    p.add_argument("--pdos", action="append", nargs=2, default=[], metavar=("LABEL", "WFC_FILE"))
    p.add_argument("--spin", action="store_true", help="共线双自旋，上正下负镜像显示")
    options(p)
    args = p.parse_args()
    energy, total, source = density(args.dos, args.spin)
    groups, inputs, seen = {}, [], {args.dos.resolve()}
    for label, filename in args.pdos:
        file = Path(filename)
        if not label.strip() or file.resolve() in seen:
            raise ValueError("投影标签为空或数据文件重复")
        seen.add(file.resolve())
        grid, data, src = density(file, args.spin, True)
        if grid.shape != energy.shape or not np.allclose(grid, energy, rtol=0, atol=1e-7):
            raise ValueError(f"{file.name} 与总 DOS 能量网格不一致，未自动插值")
        groups.setdefault(label, np.zeros_like(total))
        groups[label] += data
        inputs.append({"label": label, "source": src})
    fig, ax = canvas(args)
    y = energy - args.zero
    colors = ["#243A49", "#0072B2", "#D55E00", "#00886C", "#9D518D", "#856300", "#5268AE"]
    for i, (label, values) in enumerate([("Total DOS", total), *groups.items()]):
        color = colors[i % len(colors)]
        for j in range(values.shape[1]):
            x = values[:, j] * (-1 if j else 1)
            if not i:
                ax.fill_betweenx(y, 0, x, color=color, alpha=0.09)
            ax.plot(x, y, color=color, lw=1.4, label=label if not j else None)
    if args.spin:
        ax.axvline(0, color="#596B77", lw=0.8)
    ax.set_xlabel("↓    DOS (states/eV)    ↑" if args.spin else "DOS (states/eV)")
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(1.01, 1))
    return {**save(fig, args), "source": source, "projections": inputs, "spin": args.spin,
            "energy_count": len(energy), "range_eV": [float(energy[0]), float(energy[-1])],
            "peaks_states_per_eV": {label: data.max(axis=0).tolist() for label, data in groups.items()}}


if __name__ == "__main__":
    raise SystemExit(run(main))
