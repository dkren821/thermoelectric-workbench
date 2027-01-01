"""Local conversions for explicit file formats. See docs/analysis.md before using on real data."""
import argparse
import csv
import io
import json
from pathlib import Path
import re

import numpy as np


def require(condition, message):
    if not condition:
        raise ValueError(message)


def numbers(line, count):
    fields = line.split()
    require(len(fields) == count, f"expected {count} fields")
    data = np.array([float(s.replace("D", "E").replace("d", "e")) for s in fields])
    require(np.isfinite(data).all(), "non-finite values")
    return data


def poscar(path, *, allow_zero_velocities=False):
    """Read a deliberately small VASP 5 Direct subset. Coordinates stay fractional."""
    lines = path.read_text(encoding="utf-8-sig").strip().splitlines()
    require(len(lines) >= 9 and lines[7].strip().lower() == "direct", "expected VASP 5 Direct coordinates")
    scale = numbers(lines[1], 1)[0]
    lattice = np.array([numbers(line, 3) for line in lines[2:5]]) * scale
    require(scale > 0 and np.linalg.det(lattice) > 0, "use a positive scale and a right-handed cell")
    species = lines[5].split()
    counts = [int(x) for x in lines[6].split()]
    require(len(species) == len(counts) > 0 and min(counts) > 0 and
            all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", s) for s in species), "check species and counts")
    end = sum(counts) + 8
    if allow_zero_velocities and len(lines) == end + 1 + sum(counts) and not lines[end].strip():
        require(all(not numbers(line, 3).any() for line in lines[end + 1:]),
                "nonzero velocities require a separate trajectory workflow")
        lines = lines[:end]
    require(len(lines) == sum(counts) + 8, "atom count mismatch or unsupported extra data")
    for line in lines[8:]:
        numbers(line, 3)
    return lattice, lines[5:]


def matrix_lines(matrix):
    return [" ".join(format(x, ".16g") for x in row) for row in matrix]


def strain(args):
    lattice, tail = poscar(args.source)
    require(0 < args.step < 0.1 and 1 + args.step > 1, "step must be a resolvable strain fraction below 0.1")
    maps = {}
    if args.axis == "elastic":
        for i, (x, y) in enumerate(((0, 0), (1, 1), (2, 2), (1, 2), (2, 0), (0, 1)), 1):
            for sign, suffix in ((1, "p"), (-1, "m")):
                delta = np.zeros((3, 3))
                delta[x, y] = sign * args.step
                maps[f"e{i}{suffix}"] = np.eye(3) + (delta + delta.T) / 2
    else:
        axis = "xyz".index(args.axis)
        for offset in range(-3, 4):
            transform = np.eye(3)
            transform[axis, axis] += offset * args.step
            maps[f"point-{offset+3}"] = transform
    candidates = {name: lattice @ f.T for name, f in maps.items()}
    require(all(np.isfinite(a).all() and np.linalg.det(a) > 0 for a in candidates.values()),
            "check strain and lattice values")
    require(len({tuple(matrix_lines(a)) for a in candidates.values()}) == len(maps), "duplicate strains")
    args.output.mkdir()
    for name, cell in candidates.items():
        folder = args.output / name
        folder.mkdir()
        text = [f"Candidate {name}", "1.0", *matrix_lines(cell), *tail]
        write_new(folder / "POSCAR", "\n".join(text) + "\n")
    write_new(args.output / "deformation.json", json.dumps(
        {k: v.tolist() for k, v in maps.items()}, indent=2, allow_nan=False) + "\n")


def elastic(source):
    """Engineering-strain Voigt convention, GPa, axes xx yy zz yz zx xy."""
    c = np.loadtxt(source, delimiter=",", encoding="utf-8-sig")
    require(c.shape == (6, 6) and np.isfinite(c).all(), "expected six rows by six columns in GPa")
    require(np.allclose(c, c.T, atol=1e-9, rtol=1e-8), "elastic matrix must be symmetric")
    c = (c + c.T) / 2
    eigen = np.linalg.eigvalsh(c)
    require(eigen[0] > 1e-10 * eigen[-1] and eigen[0] > 0, "unstable or ill-conditioned elastic matrix")
    s = np.linalg.inv(c)

    def sums(tensor):
        normal = tensor[:3, :3]
        return (np.trace(normal), np.triu(normal, 1).sum(), np.trace(tensor[3:, 3:]))

    a, b, d = sums(c)
    x, y, z = sums(s)
    kv, gv = (a + 2*b) / 9, (a - b + 3*d) / 15
    kr, gr = 1 / (x + 2*y), 15 / (4*(x-y) + 3*z)
    k, g = (kv + kr) / 2, (gv + gr) / 2
    return dict(K_V_GPa=kv, K_R_GPa=kr, K_H_GPa=k, G_V_GPa=gv, G_R_GPa=gr, G_H_GPa=g,
                E_H_GPa=9*k*g/(3*k+g), nu_H=(3*k-2*g)/(6*k+2*g), scientific_release=False)


def born(source, atoms, order):
    lines = [s.strip() for s in source.read_text(encoding="utf-8-sig").splitlines()
             if s.strip() and set(s.strip()) != {"-"}]

    def locate(heading, *, exclude=None):
        indices = [i for i, s in enumerate(lines) if s.upper().startswith(heading)
                   and (exclude is None or exclude not in s.upper())]
        require(len(indices) == 1, f"expected one {heading} block")
        return indices[0] + 1

    start = locate("MACROSCOPIC STATIC DIELECTRIC TENSOR", exclude="IONIC")
    eps = np.array([numbers(lines[start+i], 3) for i in range(3)])
    require(np.allclose(eps, eps.T, atol=1e-5) and min(np.linalg.eigvalsh(eps)) > 0,
            "check electronic dielectric tensor")
    i = locate("BORN EFFECTIVE CHARGES")
    charges = []
    require(atoms >= 1 and i + 4*atoms <= len(lines), "check atom count")
    for ion in range(1, atoms + 1):
        require(lines[i].lower().split() == ["ion", str(ion)], "check ion ordering")
        block = np.array([numbers(lines[i+j], 4) for j in (1, 2, 3)])
        require(list(block[:, 0]) == [1, 2, 3], "check tensor row ordering")
        tensor = block[:, 1:]
        charges.append(tensor if order == "raw" else tensor.T)
        i += 4
    require(i == len(lines) or not re.fullmatch(r"ion\s+\d+", lines[i], re.I), "extra ions")
    residual = float(np.max(abs(np.sum(charges, axis=0))))
    print(f"Max component of summed charges: {residual:.6g} e. Check neutrality and axis convention.")
    return "\n".join(["default", *matrix_lines([m.ravel() for m in (eps, *charges)])]) + "\n"


def band(args):
    """Select one straight path from a static, one-spin EIGENVAL."""
    lattice, _ = poscar(args.cell)
    lines = args.source.read_text(encoding="utf-8-sig").splitlines()
    require(len(lines) >= 7 and lines[0].split()[-1] == "1", "expected one spin channel")
    _, nk, nb = map(int, lines[5].split())
    require(1 <= args.band <= nb and 1 <= args.first < args.center < args.last <= nk,
            "use 1-based band and start < center < end within the mesh")
    rows = [line for line in lines[6:] if line.strip()]
    require(len(rows) == nk*(nb+1), "unexpected EIGENVAL dimensions")
    points, energy = [], []
    for k in range(args.first - 1, args.last):
        line = k * (nb + 1)
        points.append(numbers(rows[line], 4)[:3])
        index, value, _ = numbers(rows[line+args.band], 3)
        require(index == args.band, "missing or inconsistent band number")
        energy.append(value)
    coords = np.array(points) @ (2*np.pi * np.linalg.inv(lattice).T)
    offsets = coords - coords[args.center-args.first]
    axis = coords[-1] - coords[0]
    norm = np.linalg.norm(axis)
    require(norm > 0 and np.isfinite(norm), "zero-length path")
    distances = offsets @ (axis / norm)
    require(np.all(np.diff(distances) > 0) and
            np.allclose(offsets, np.outer(distances, axis/norm), atol=1e-7, rtol=1e-6),
            "select one straight, ordered path without wrapped or repeated points")
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["k_invA", "energy_eV"])
    writer.writerows(zip(distances, energy))
    return out.getvalue()


def write_new(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as output:
        output.write(data)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    for key, hint in (("strain", "new folder of strained Direct POSCARs"),
                      ("elastic", "Voigt, Reuss and Hill estimates from 6x6 stiffness CSV in GPa"),
                      ("born", "single OUTCAR response to full-cell tensor table"),
                      ("band", "one EIGENVAL segment to workbench mass-fit CSV")):
        p = sub.add_parser(key, help=hint)
        p.add_argument("source", type=Path)
        p.add_argument("output", type=Path)
        if key == "strain":
            p.add_argument("--axis", choices=("x", "y", "z", "elastic"), required=True)
            p.add_argument("--step", type=float, required=True)
        elif key == "born":
            p.add_argument("--atoms", type=int, required=True)
            p.add_argument("--order", choices=("raw", "transpose"), required=True)
        elif key == "band":
            p.add_argument("--cell", type=Path, required=True)
            for name in ("band", "first", "center", "last"):
                p.add_argument("--" + name, type=int, required=True)
    args = cli.parse_args(argv)
    try:
        with np.errstate(all="raise"):
            if args.action == "strain":
                strain(args)
            elif args.action == "elastic":
                write_new(args.output, json.dumps(elastic(args.source), indent=2, allow_nan=False) + "\n")
            elif args.action == "born":
                write_new(args.output, born(args.source, args.atoms, args.order))
            else:
                write_new(args.output, band(args))
    except (ValueError, IndexError, OSError, ArithmeticError, np.linalg.LinAlgError) as error:
        cli.error(str(error))
    print("Local candidate only. Check units, provenance and model assumptions.")


if __name__ == "__main__":
    main()
