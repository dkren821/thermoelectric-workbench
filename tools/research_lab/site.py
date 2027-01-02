"""Assemble a portable, network-free snapshot with explicit, bounded file references."""

from __future__ import annotations

from base64 import b64encode
from datetime import datetime
import hashlib
import json
from pathlib import Path

from . import charts, convergence, phonon, project, transport
from .sources import Catalog, digest

BASE = Path(__file__).resolve().parent
WEB = BASE / "web"
SCRIPTS = ("physics.js", "app.js", "imports.js", "charts.js", "modes.js", "analysis.js", "projects.js")


def build(root=None, data=None):
    files, issues = [], []
    result = {
        "format": "research-lab/1",
        "created": datetime.now().astimezone().isoformat(timespec="seconds"),
        "tasks": [],
        "snapshot": "",
        "problems": [],
        "files": files,
        "issues": issues,
        "roots": [],
        "modes": [],
        "charts": [],
        "scans": [],
        "tables": [],
        "release": False,
    }

    def catalog(folder):
        cat = Catalog(folder)
        cat.files, cat.issues = files, issues
        result["roots"].append({"from": len(files), "uri": cat.root.as_uri() + "/"})
        return cat

    if root:
        cat = catalog(root)
        result["snapshot"] = project.snapshot_time(cat.optional(cat.root / "00_科研总览.md"))
        result["problems"] = project.problems(cat)
        for task in project.task_roots(cat):
            t = project.read_task(cat, task, result["snapshot"])
            result["tasks"].append(t)
            result["scans"].extend(convergence.collect(cat, task, t["runs"]))
            for run in t["runs"]:
                result["charts"].extend(charts.from_run(cat, task, run))
                result["modes"].extend(phonon.mode_series(cat, task, run))
                for folder in ("output", "output/work", "outputs"):
                    tables, figures = transport.tables(
                        cat, task / run["key"] / folder, t["key"], run["key"]
                    )
                    result["tables"].extend(tables)
                    result["charts"].extend(figures)
        if not result["tasks"]:
            raise ValueError("未发现 材料/方法/任务号/TASK.md，请核对 --root 或使用 --standalone")
    if data:
        extra = catalog(data)
        tables, figures, modes = transport.import_folder(extra, extra.root)
        result["tables"].extend(tables)
        result["charts"].extend(figures)
        result["modes"].extend(modes)
    # Identical copies retain their separate evidence identities. Keep large data arrays only once.
    known = {}
    for mode_idx, m in enumerate(result["modes"]):
        if m["kind"] != "DFPT 原始网格":
            continue
        key = digest(
            json.dumps(
                [m["structure"], [[p["q"], p["modes"]] for p in m["points"]]],
                allow_nan=False,
                separators=(",", ":"),
            ).encode()
        )
        if key in known:
            for p in m["points"]:
                p.pop("modes")
            m["copyOf"] = known[key]
        else:
            known[key] = mode_idx
    accounted = {}
    for task in result["tasks"]:
        for r in task["runs"]:
            if r["job"] and r["usage"]:
                accounted.setdefault(r["job"], []).append((task, r))
    for records in accounted.values():
        if len({task["key"] for task, r in records}) > 1:
            for task, r in records:
                r["usage"]["problem"] = "跨任务重复作业"
                task["alerts"].append(
                    {"text": "跨任务重复作业号，暂停累计资源", "source": r["source"], "run": r["key"]}
                )
    # Trace explicit invalidations and content mismatches, not missing optional files.
    for task in result["tasks"]:
        changed = {
            r["key"]
            for r in task["runs"]
            if r["state"] == "invalidated"
            or any(c["check"] in ("摘要变化", "长度变化") for c in r["checks"])
        }
        while True:
            downstream = {r["key"] for r in task["runs"] if changed.intersection(r["links"])}
            if not downstream - changed:
                break
            changed |= downstream
        for r in task["runs"]:
            r["stale"] = r["key"] in changed
            r["analysis_block"] = project.analysis_block(r)
            if r["stale"]:
                task["alerts"].append(
                    {
                        "source": r["source"],
                        "run": r["key"],
                        "text": r["key"] + " · 本次或关联记录的来源变化，请回查",
                    }
                )
        blocked = {r["key"]: r["analysis_block"] for r in task["runs"] if r["analysis_block"]}
        for scan in result["scans"]:
            if scan["task"] != task["key"]:
                continue
            reasons = {
                blocked[pt["run"]]
                for pt in scan["points"]
                if pt["run"] in blocked and not pt.get("joint")
            }
            if reasons:
                scan["partial"] = True
                scan["scope"] += " " + "、".join(sorted(reasons)) + "，仅作诊断。"
    return result


def render_html(result, *, live=False):
    scripts = SCRIPTS
    if not result.get("publicDemo"):
        if __package__ == "research_lab":  # legacy stand-alone import from tools/
            import sys
            sys.path.insert(0, str(BASE.parents[1]))
            try:
                from tools.teflow.catalog import catalog
            finally:
                sys.path.pop(0)
        else:
            from ..teflow.catalog import catalog
        result = dict(result, workflow=catalog())
        scripts += ("jobs.js", "workflow.js")
    app = "\n".join((WEB / script).read_text(encoding="utf-8") for script in scripts) + "\nstartLab()"
    if result.get("publicDemo"):
        app = app.removesuffix("startLab()") + (WEB / "demo.js").read_text(encoding="utf-8")
    h = b64encode(hashlib.sha256(app.encode()).digest()).decode()
    result["build"] = digest(
        b"".join(p.read_bytes() for p in sorted(BASE.glob("*.py")) + sorted(WEB.glob("*")) if p.is_file())
    )
    payload = json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    html = (WEB / "index.html").read_text(encoding="utf-8")
    html = html.replace("__SCRIPT_HASH__", h).replace(
        "__CSS__", (WEB / "style.css").read_text(encoding="utf-8")
    )
    if result.get("publicDemo"):
        html = html.replace("</style>", (WEB / "demo.css").read_text(encoding="utf-8") + "</style>")
        html = html.replace("热电研究台 · 本地科研工作台", "热电研究台 · Thermoelectric Workbench Demo")
    else:
        html = html.replace("</style>", (WEB / "flow.css").read_text(encoding="utf-8") + "</style>")
    if live:
        if not (result.get("liveJobs") or result.get("localCache")) or result.get("publicDemo"):
            raise ValueError("live mode requires the loopback viewer")
        html = html.replace("connect-src 'none'", "connect-src 'self'")
    if result.get("desktop"):
        html = html.replace("<title>热电研究台 · 本地科研工作台</title>",
                            "<title>热电研究台 · Desktop V3</title>")
    return html.replace("__APP__", app).replace("__DATA__", payload)


def write_html(dest, result):
    html = render_html(result)
    with Path(dest).open("x", encoding="utf-8", newline="\n") as out:
        out.write(html)
