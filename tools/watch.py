"""Explicit, read-only fleet monitoring. A private cache is evidence, never a scheduler ledger."""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
import tempfile

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "tools"
from .teflow import config, monitor

FORMAT = "teflow/fleet-1"
STATES = ("queued", "running", "completed", "failed", "cancelled", "unknown")
FINAL = ("completed", "failed", "cancelled")
LABEL = re.compile(r"[\w.-]{1,48}")
DEFAULT = Path.home() / ".te-workbench" / "monitor"
PROBLEMS = (ValueError, OSError, TypeError, KeyError, AttributeError, monitor.QueryError, subprocess.SubprocessError)


def atomic(path, obj):
    payload = json.dumps(obj, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(payload) > 32 * 1024 * 1024:
        raise ValueError("Cache too large. Split the monitored sites.")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fp:
        fp.write(payload)
        fp.flush()
        os.fsync(fp.fileno())
    try:
        os.replace(fp.name, path)
    finally:
        Path(fp.name).unlink(missing_ok=True)


def read(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError("Invalid or oversized snapshot")
    return config.read_json(path)


def load(folder):
    path = folder / "fleet.json"
    if not path.exists():
        return {"format": FORMAT, "sites": {}, "events": [], "phase": "empty"}
    data = read(path)
    if data.get("format") != FORMAT:
        raise ValueError("Unexpected cache format")
    return data


def public_view(packet):
    """Only the local display fields, never the watcher's control token."""
    if packet.get("format") != FORMAT or not isinstance(packet.get("sites"), dict):
        raise ValueError("Unexpected monitor cache")
    return {k: packet[k] for k in ("format", "sites", "phase", "sampled", "events", "synthetic") if k in packet}


@contextlib.contextmanager
def exclusive(folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = folder / "writer.lock"
    if lock.is_symlink():
        raise ValueError("Indirect lock")
    with lock.open("a+b") as f:
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("Monitor already running for this cache") from exc
        yield


def inspect(folder):
    d = load(folder)
    if d.get("phase") == "watching":
        try:
            # A reader may run from a read-only client. Never create lock files here.
            lock = folder / "writer.lock"
            if lock.is_symlink() or not lock.is_file():
                d["phase"] = "interrupted"
            else:
                with lock.open("rb") as f:
                    if os.name == "nt":
                        import msvcrt
                        msvcrt.locking(f.fileno(), msvcrt.LK_NBRLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
                    d["phase"] = "interrupted"
        except OSError:
            if time.time() - d.get("pulse", 0) > d["interval"] * 2 + 60:
                d["phase"] = "stale"
    d["live"] = False  # A status command only reads local evidence.
    return d


def parse_sources(group, private=None):
    result = {}
    for kind, items in group:
        for arg in items:
            name, sep, src = arg.partition("=")
            if not sep or not src or not LABEL.fullmatch(name) or name in result:
                raise ValueError("Use unique site=path entries")
            path = Path(src).expanduser().resolve(strict=True)
            if kind == "profile":
                p = config.load(path)
                if p["ssh_host"] and not private:
                    raise ValueError("SSH needs explicit --authorized-remote")
                # Capture the approved profile, do not silently follow later edits.
                result[name] = kind, path, p
            else:
                result[name] = kind, path, None
    return result


def fetch(name, src, adapter=None):
    kind, path, p = src
    if kind == "profile":
        packet = adapter(path, p) if adapter else monitor.snapshot(p)
    elif kind == "dsh" and adapter:
        packet = adapter(path, None)
    else:
        packet = read(path)
    if packet.get("format") != "teflow/jobs-1" or not isinstance(packet["jobs"], list):
        raise ValueError("Not a queue snapshot")
    if len(packet["jobs"]) > 1000:
        raise ValueError("Too many jobs in one snapshot")
    jobs = {}
    for item in packet["jobs"]:
        ident = item["id"]
        if not isinstance(ident, str) or not ident or len(ident) > 160 or ident in jobs:
            raise ValueError("Missing or ambiguous job id")
        row = {k: item.get(k, "") for k in ("id", "name", "state", "elapsed", "submitted",
               "workdir", "resources", "exit_code", "stage", "raw", "detail")}
        log = item.get("log") or {}
        row["log"] = {k: log.get(k) for k in ("engine", "progress", "last_step", "errors", "tail",
                                            "end_marker", "convergence")}
        if row["state"] == "canceled":
            row["state"] = "cancelled"
        if row["state"] not in STATES:
            row["state"] = "unknown"
        row["scientific_release"] = False
        row["checked"] = item.get("checked") or packet.get("created", "")
        jobs[ident] = row
    return dict(source=kind, scheduler=packet["scheduler"], checked=packet.get("created", ""),
                synthetic=bool(packet.get("synthetic")),
                jobs=jobs, notes=packet.get("notes") or [], stale=False)


def signal(row):
    log = row.get("log") or {}
    if row.get("missing"):
        return "unconfirmed"
    if log.get("errors") or log.get("convergence") == "check-error":
        return "log-error"
    if row["state"] == "completed" and str(row.get("exit_code", "")) not in ("", "0", "0:0", "None"):
        return "exit-review"
    return row["state"]


def sample(cache, sources, adapter=None):
    previous = cache["sites"]
    sites, updates = {}, []
    def notice(site, ident, kind):
        updates.append(dict(at=monitor.now(), site=site, id=ident, event=kind))
    for name, src in sources.items():
        old = previous.get(name, {})
        try:
            current = fetch(name, src, adapter)
        except PROBLEMS:
            current = dict(old or {"jobs": {}, "checked": "", "source": src[0]},
                           stale=True, notes=["Query failed. Verify before continuing."])
            if not old.get("stale"):
                notice(name, "", "interrupted")
            sites[name] = current
            continue
        if old.get("stale"):
            notice(name, "", "restored")
        if bool(current["notes"]) != bool(old.get("notes") and not old.get("stale")):
            notice(name, "", "check-source" if current["notes"] else "source-ok")
        jobs = current["jobs"]
        for ident, last in old.get("jobs", {}).items():
            if ident not in jobs:
                if last["state"] in FINAL:
                    jobs[ident] = dict(last, historical=True)
                else:
                    jobs[ident] = dict(last, state="unknown", missing=True)
        for ident, row in jobs.items():
            last = old.get("jobs", {}).get(ident)
            state = signal(row)
            if state != (signal(last) if last else None) and state != "queued":
                notice(name, ident, state)
        sites[name] = current
    cache.update(sites=sites, events=(cache["events"] + updates)[-150:],
                 sampled=monitor.now(), pulse=time.time(), scientific_release=False)
    return updates


def notify(events, desktop=False):
    for e in events:
        print(e["at"], e["site"], e["id"], e["event"], flush=True)
    if not desktop or not events:
        return
    # Never send a job id, host, log or path to a notification service.
    text = "Workbench · " + str(len(events)) + " · " + events[-1]["event"]
    try:
        if os.name == "nt":
            code = ("Add-Type -AssemblyName System.Windows.Forms;"
                    "$i=New-Object System.Windows.Forms.NotifyIcon;"
                    "try{$i.Icon=[Drawing.SystemIcons]::Information;$i.Visible=$true;"
                    "$i.ShowBalloonTip(3500,'TE Workbench',$env:TE_NOTICE,1);Start-Sleep -Seconds 4}"
                    "finally{$i.Dispose()}")
            subprocess.Popen(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", code],
                             env=dict(os.environ, TE_NOTICE=text), creationflags=subprocess.CREATE_NO_WINDOW,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.run(["notify-send", "TE Workbench", text], timeout=4, check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass  # The same events are already durable in the local inbox.

def main(argv=None, *, adapter=None, default=DEFAULT):
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("action", choices=("once", "run", "start", "show", "stop"), nargs="?", default="show")
    p.add_argument("--state", type=Path, default=default)
    p.add_argument("--profile", action="append", default=[], metavar="SITE=CONFIG")
    p.add_argument("--snapshot", action="append", default=[], metavar="SITE=JOBS.JSON")
    if adapter:
        p.add_argument("--dsh", action="append", default=[], metavar="SITE=EXPORT.JSON")
    p.add_argument("--interval", type=int, default=300)
    p.add_argument("--notify", action="store_true", help="local desktop notices (best effort)")
    p.add_argument("--authorized-remote", action="store_true", help="explicit read-only SSH grant for this run")
    a = p.parse_args(argv)
    folder = a.state.expanduser().absolute()
    if a.action == "show":
        view = inspect(folder)
        view.pop("token", None)
        print(json.dumps(view, ensure_ascii=False, indent=2))
        return 0
    if a.action == "stop":
        status = inspect(folder)
        if status["phase"] not in ("watching", "stale"):
            print("No active watcher")
            return 0
        atomic(folder / "stop.json", {"token": status["token"]})
        print("Local stop requested. Remote jobs are unaffected.")
        return 0
    if not 60 <= a.interval <= 86400:
        raise ValueError("Interval must be 60..86400 s")
    sources = parse_sources([("profile", a.profile), ("snapshot", a.snapshot),
                             ("dsh", getattr(a, "dsh", []))], a.authorized_remote)
    if not 1 <= len(sources) <= 32:
        raise ValueError("Specify 1..32 named sources")
    token = secrets.token_hex(16)
    if a.action == "start":
        with exclusive(folder):
            load(folder)
        child = list(sys.argv)
        index = 2 if child[1:2] in (["watch"], ["monitor"]) else 1
        if child[index] != "start":
            raise ValueError("Use start from a launcher")
        child[index] = "run"
        opts = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
        proc = subprocess.Popen([sys.executable, "-I", "-B", "-X", "utf8", *child],
                                env=dict(os.environ, TE_WATCH_TOKEN=token), stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **opts)
        for _ in range(100):
            if load(folder).get("token") == token:
                print(f"Local watcher started (PID {proc.pid}). Use show or stop.")
                return 0
            if proc.poll() is not None:
                raise ValueError("Watcher exited; use run to diagnose")
            time.sleep(.1)
        raise ValueError("Startup unconfirmed. Check show before retrying.")
    token = os.environ.pop("TE_WATCH_TOKEN", token)
    with exclusive(folder):
        cache = load(folder)
        output = folder / "fleet.json"
        cache.update(token=token, interval=a.interval, phase="watching", pulse=time.time())
        atomic(output, cache)
        try:
            while True:
                changes = sample(cache, sources, adapter)
                atomic(output, cache)
                notify(changes, a.notify)
                if a.action == "once":
                    break
                deadline = time.monotonic() + a.interval
                while time.monotonic() < deadline:
                    stop = folder / "stop.json"
                    if stop.exists() and read(stop).get("token") == token:
                        return 0
                    time.sleep(1)
        except KeyboardInterrupt:
            return 0
        finally:
            cache.update(phase="stopped", pulse=time.time())
            atomic(output, cache)
        return 1 if any(v.get("stale") for v in cache["sites"].values()) else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except PROBLEMS as exc:
        sys.exit("Monitor: " + str(exc))
