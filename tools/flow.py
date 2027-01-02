"""Portable thermoelectric workflow. Prepare and inspect runs, never submit them."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "tools"
from . import _inputs as core
from .teflow import catalog, config, diagnostics, monitor, prepare, records, results

SCRIPTS = core.ROOT / ".dsh/skills"
POST = {
    "materials": core.ROOT / "tools/materials.py",
    "trace": core.ROOT / "tools/trace.py",
    **{s: SCRIPTS / "qe/scripts" / (s + ".py") for s in
       ("parse_qe", "check_qe_input", "check_qe_epw", "qe_convergence", "check_wannier_windows",
        "compare_wannier", "compare_qe_phonons", "plot_qe_bands", "plot_qe_dos")},
    **{s: SCRIPTS / "thermoelectric/scripts" / (s + ".py") for s in
       ("parse_epw_mobility", "make_control", "collect_kappa", "ngrid_gate", "calc_cij", "calc_mobility")},
}


def parser():
    p = argparse.ArgumentParser(description=__doc__, epilog="watch --help: multi-site cache, notifications and recovery")
    p.add_argument("--version", action="version", version="TE Workbench " + (core.ROOT / "VERSION").read_text(encoding="ascii").strip())
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("catalog", help="export the stage catalog and blank cards as JSON")
    plan = sub.add_parser("plan", help="list dependencies or inspect one stage")
    plan.add_argument("stage", choices=core.STAGES, nargs="?")
    for key in ("card", "example"):
        c = sub.add_parser(key, help="save a blank card" if key == "card" else "save a synthetic stage card")
        c.add_argument("stage", choices=core.STAGES)
        c.add_argument("output", type=Path)
    for action in ("bind", "structure"):
        cmd = sub.add_parser(action, help="attach reviewed asset hashes" if action == "bind" else "attach VASP 5 Direct cell to a QE card")
        cmd.add_argument("card", type=Path)
        cmd.add_argument("source", type=Path)
        cmd.add_argument("output", type=Path)
        if action == "bind":
            cmd.add_argument("--tree", action="append", default=[], help="explicit relative asset folder, e.g. out/si.save")
            cmd.add_argument("--include", action="append", default=[], help="additional asset name relative to source")
    for name in ("prepare", "sweep", "snapshot", "serve", "doctor"):
        cmd = sub.add_parser(name, allow_abbrev=False, help={"prepare": "render one new run directory", "sweep": "single-axis candidate scan",
                                        "snapshot": "query queues read-only and write a NEW private JSON file",
                                        "serve": "start the read-only loopback monitor",
                                        "doctor": "check profile and local command resolution without execution"}[name])
        cmd.add_argument("--config", type=Path, help="local JSON profile")
        if name in ("snapshot", "serve"):
            if name == "snapshot":
                cmd.add_argument("output", type=Path)
            else:
                cmd.add_argument("--port", type=int, default=0)
                cmd.add_argument("--open", action="store_true")
                cmd.add_argument("--interval", type=int, help="0 disables automatic refresh, otherwise 15..86400 s")
        elif name != "doctor":
            cmd.add_argument("card", type=Path)
            cmd.add_argument("--name", required=True, help="fresh run or scan name")
            cmd.add_argument("--root", type=Path, help="override run_root relative to current directory")
            cmd.add_argument("--scheduler", choices=["local", "pbs", "slurm"])
            cmd.add_argument("--queue")
            cmd.add_argument("--ranks", type=int)
            cmd.add_argument("--threads", type=int)
            cmd.add_argument("--memory-mb", type=int)
            cmd.add_argument("--walltime")
            cmd.add_argument("--assets", type=Path, help="verify and copy listed assets into each run")
            if name == "sweep":
                cmd.add_argument("--axis", required=True, choices=["ecutwfc", "ecutrho", "ENCUT", "k", "q", "nkf",
                                                                   "nqf", "ngrid", "scalebroad", "degaussw"])
                cmd.add_argument("--levels", type=float, nargs="+", required=True)
    epw = sub.add_parser("epw-assets", help="stage QE XML and dvscf files in a new private directory")
    for arg in ("scf", "ph", "nscf", "card", "dest"):
        epw.add_argument(arg, type=Path)
    modes = sub.add_parser("kappa-modes", help="sum preweighted modal contributions and compare RTA diagonals")
    modes.add_argument("source", type=Path)
    modes.add_argument("output", type=Path)
    modes.add_argument("--rta", type=Path, required=True)
    modes.add_argument("--temperature", type=float, required=True, help="K, exact match")
    modes.add_argument("--rel-tol", type=float, required=True, help="fraction, e.g. 0.001 for 0.1 percent")
    modes.add_argument("--verified-weights", action="store_true", required=True)
    geometry = sub.add_parser("relaxed", help="extract reviewed QE final coordinates into a new VASP 5 Direct file")
    geometry.add_argument("run", type=Path)
    geometry.add_argument("output", type=Path)
    geometry.add_argument("--verified-geometry", action="store_true", required=True)
    vasp = sub.add_parser("vasp-inputs", help="prepare POSCAR and KPOINTS, supply your own POTCAR")
    vasp.add_argument("source", type=Path)
    vasp.add_argument("dest", type=Path)
    choice = vasp.add_mutually_exclusive_group(required=True)
    choice.add_argument("--mesh", type=int, nargs=3)
    choice.add_argument("--path", type=Path, help="JSON with pairs of reciprocal fractional endpoints")
    vasp.add_argument("--center", choices=["gamma", "mp"])
    vasp.add_argument("--points", type=int, help="points per line segment, including endpoints")
    record = sub.add_parser("record", help="archive frozen input and parsed evidence for workbench comparisons")
    record.add_argument("runs", nargs="+", type=Path)
    record.add_argument("--archive", type=Path, required=True)
    for field in ("material", "method", "task"):
        record.add_argument("--" + field, required=True)
    check = sub.add_parser("inspect", help="read a stable output file and report evidence and omissions")
    check.add_argument("stage", choices=core.STAGES)
    check.add_argument("source", type=Path)
    check.add_argument("--maxiter", type=int, help="from ShengBTE CONTROL")
    check.add_argument("--out", type=Path)
    for action, help_text in (("vasp-dos", "static DOSCAR total block to plot.csv"),
                              ("vasp-bands", "static EIGENVAL path to plot.csv"), ("collect", "static SCF scan to convergence.csv"), ("mass", "EIGENVAL to mass.csv"),
                              ("combine", "scalar .trace + tau(T) + CONV to transport.csv"),
                              ("phonopy-band", "Phonopy band.yaml to plot.csv")):
        cmd = sub.add_parser(action, help=help_text)
        cmd.add_argument("source", type=Path)
        cmd.add_argument("output", type=Path)
        if action == "vasp-dos":
            cmd.add_argument("--reference", choices=["fermi", "absolute"], required=True)
        if action == "vasp-bands":
            cmd.add_argument("--cell", type=Path, required=True)
            cmd.add_argument("--first", type=int, required=True, help="1-based first band")
            cmd.add_argument("--last", type=int, required=True, help="1-based last band")
            cmd.add_argument("--zero-ev", type=float, required=True, help="verified energy reference in eV")
            cmd.add_argument("--break-before", nargs="+", default=[], type=int, help="1-based k-point indices")
        if action == "phonopy-band":
            cmd.add_argument("--frequency-unit", choices=["THz", "cm-1", "meV"], required=True)
            cmd.add_argument("--distance-unit", choices=["1/angstrom", "1/bohr", "relative"], required=True)
        if action in ("mass", "combine"):
            from .trace import label
            cmd.add_argument("--material", type=label, required=True)
            cmd.add_argument("--model", type=label, required=True)
            cmd.add_argument("--carrier", choices=["n", "p"], required=True)
        if action == "mass":
            cmd.add_argument("--direction", type=label, required=True)
            cmd.add_argument("--cell", type=Path, required=True)
            for name in ("first", "center", "last", "band"):
                cmd.add_argument("--" + name, type=int, required=True)
            cmd.add_argument("--verified-band", action="store_true", required=True)
        if action == "combine":
            from .trace import positive
            cmd.add_argument("--volume-a3", type=positive, required=True)
            cmd.add_argument("--positive-means", choices=["n", "p"], required=True)
            cmd.add_argument("--tau", type=Path, required=True)
            cmd.add_argument("--conv", type=Path, required=True)
            cmd.add_argument("--maxiter", type=int, required=True)
            cmd.add_argument("--verified-scalar", required=True, action="store_true",
                             help="verified T, structure, trace units, carrier and suitability of trace/3")
    post = sub.add_parser("post", help="forward arguments to a bundled analysis script")
    post.add_argument("tool", choices=sorted(POST))
    post.add_argument("arguments", nargs=argparse.REMAINDER)
    return p


def execute(a):
    if a.action == "catalog":
        return {"format": "teflow/catalog-1", "workflow": catalog.catalog()}
    if a.action == "plan":
        stages = catalog.catalog()
        if a.stage:
            return {"stage": a.stage, "pathway": catalog.pathway(a.stage), **stages[a.stage]}
        return {k: {"requires": v["needs"], "exe": v["exe"], "output": v["output"]} for k, v in stages.items()}
    if a.action in ("card", "example", "structure", "bind"):
        if a.action == "structure":
            card = results.attach_structure(config.read_json(a.card), a.source)
        elif a.action == "bind":
            card = prepare.bind(config.read_json(a.card), a.source, a.include, a.tree)
        elif a.action == "example":
            from .teflow.examples import model
            card = model(a.stage)
        else:
            card = core.skeleton(a.stage)
        config.write_json(a.output, card)
        return {"stage": card["stage"], "card": str(a.output), "synthetic": a.action == "example"}
    if a.action == "post":
        return subprocess.run([sys.executable, "-B", "-X", "utf8", str(POST[a.tool]), *a.arguments]).returncode
    if a.action == "epw-assets":
        from .teflow.epw_assets import stage
        return stage(a.scf, a.ph, a.nscf, a.card, a.dest)
    if a.action == "kappa-modes":
        from .teflow.kappa_modes import cumulative
        return cumulative(a.source, a.output, a.rta, a.temperature, a.rel_tol)
    if a.action in ("vasp-inputs", "relaxed"):
        from .teflow import structures
        if a.action == "relaxed":
            return structures.relaxed(a.run, a.output)
        return structures.vasp_inputs(a.source, a.dest, a.mesh, a.center, a.path, a.points)
    if a.action == "record":
        return records.record(a.runs, a.archive, a.material, a.method, a.task)
    if a.action == "inspect":
        report = diagnostics.inspect(a.stage, a.source, a.maxiter)
        if a.out:
            config.write_json(a.out, report)
        return report
    if a.action == "collect":
        return results.collect(a.source, a.output)
    if a.action == "vasp-dos":
        return results.vasp_dos(a)
    if a.action == "vasp-bands":
        return results.vasp_bands(a)
    if a.action == "phonopy-band":
        from .teflow.phonopy_band import convert
        return convert(a.source, a.output, a.frequency_unit, a.distance_unit)
    if a.action in ("mass", "combine"):
        return results.mass(a) if a.action == "mass" else results.combine(a)
    if a.action in ("prepare", "sweep"):
        p = config.load(a.config, scheduler=a.scheduler, queue=a.queue, ranks=a.ranks, threads=a.threads,
                        walltime=a.walltime, memory_mb=a.memory_mb,
                        run_root=str(a.root.resolve()) if a.root else None)
        card = config.read_json(a.card)
        if a.action == "sweep":
            return prepare.sweep(card, p, a.name, a.axis, a.levels, a.assets)
        return prepare.prepare(card, p, a.name, a.assets)
    p = config.load(a.config, refresh_seconds=getattr(a, "interval", None))
    if a.action == "doctor":
        import shutil
        names = {key: p["executables"].get(key, key) for key in sorted(config.EXECUTABLES)}
        if p["ssh_host"]:
            names["ssh"] = "ssh"
        elif p["scheduler"] != "local":
            for key in (["squeue", "sacct"] if p["scheduler"] == "slurm" else [p["pbs_discovery"], "qstat"]):
                names[key] = p["commands"].get(key, key)
        names.update({"bash": "bash", "sha256sum": "sha256sum"})
        if p["launcher"]:
            names["launcher"] = p["launcher"][0]
        return {"profile": "valid", "scheduler": p["scheduler"], "ssh_configured": bool(p["ssh_host"]),
                "local_path_only": {k: bool(shutil.which(v)) for k, v in names.items()}, "executed": False}
    if a.action == "snapshot":
        core.need(a.output.suffix.lower() == ".json" and not a.output.exists(), "use a new private .json file")
        data = monitor.snapshot(p)
        config.write_json(a.output, data)
        return {"snapshot": a.output.name, "jobs": len(data["jobs"]), "notes": data["notes"]}
    from .teflow.server import serve
    serve(p, a.port, a.open)
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        if argv[:1] == ["watch"]:
            from . import watch
            return watch.main(argv[1:])
        args = parser().parse_args(argv)
        result = execute(args)
        if isinstance(result, int):
            return result
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 1 if result.get("ok") is False else 0
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, ArithmeticError,
            ImportError, subprocess.CalledProcessError, monitor.QueryError) as exc:
        print(f"Workflow stopped / 操作未完成 · {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
