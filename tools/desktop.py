"""V3 desktop host. Serve the existing workbench to one local, read-only window."""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import webbrowser

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "tools"

from . import watch
from .research_lab.site import build
from .teflow import monitor, server

ROOT = Path(__file__).resolve().parents[1]
SHELL = ROOT / "tools" / "Desktop.cs"


def check_address(address):
    """Check that an expected local VPN address is assigned. No packets or login."""
    ip = ipaddress.ip_address(address)
    if ip.is_unspecified or ip.is_multicast or ip.is_loopback:
        raise ValueError("Expected a specific local VPN address")
    with socket.socket(socket.AF_INET6 if ip.version == 6 else socket.AF_INET) as sock:
        sock.bind((str(ip), 0))


def viewer(args):
    profiles = ["station=" + str(args.config)] if args.config else args.profile
    sources = watch.parse_sources([("profile", profiles)], private=args.authorized_remote)
    if args.require_local_ip and not any(p["ssh_host"] for _, _, p in sources.values()):
        raise ValueError("--require-local-ip requires an SSH profile")
    state = {"format": watch.FORMAT, "sites": {}, "events": [], "phase": "manual"}

    def sample(_):
        if args.require_local_ip:
            check_address(args.require_local_ip)
        watch.sample(state, sources)
        return state

    def cached():
        return watch.public_view(watch.inspect(args.cache))

    data = build(args.root, args.data)
    data["desktop"] = (ROOT / "VERSION").read_text(encoding="ascii").strip()
    if args.check:
        def synthetic(_):
            return {"format": "teflow/jobs-1", "scheduler": "pbs", "created": monitor.now(),
                    "synthetic": True, "notes": [], "jobs": [monitor.job("18", "fixture", "queued")]}
        return server.create({"scheduler": "pbs", "refresh_seconds": 0}, collect=synthetic, data=data)
    data["stations"] = [{"label": label, "scheduler": p["scheduler"]} for label, (_, _, p) in sources.items()]
    profile = None
    if sources:
        profile = {"scheduler": data["stations"][0]["scheduler"] if len(sources) == 1 else "multi",
                   "refresh_seconds": 0}
    return server.create(profile, collect=sample, data=data, cache=cached if args.cache else None)


def native_path():
    if os.name == "nt":
        key = hashlib.sha256(SHELL.read_bytes()).hexdigest()[:16]
        return Path(os.environ["LOCALAPPDATA"]) / "TEWorkbench" / "V3" / key / "Desktop.exe"


def options(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, help="authorized project tree, as for research.py")
    parser.add_argument("--data", type=Path, help="optional local analysis data directory")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--config", type=Path, help="one fixed scheduler profile")
    source.add_argument("--profile", action="append", default=[], metavar="SITE=PROFILE",
                        help="repeat for multiple sites, queried together")
    parser.add_argument("--authorized-remote", action="store_true", help="permit SSH on explicit query")
    parser.add_argument("--require-local-ip", help="require a specified local VPN IP before querying")
    parser.add_argument("--cache", type=Path, help="read a watch --state directory only on request")
    parser.add_argument("--jobs", action="store_true", help="start on the jobs page without querying")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--browser", action="store_true", help="use the local browser even with a native build")
    mode.add_argument("--check", action="store_true", help="test native rendering and a synthetic queue read")
    args = parser.parse_args(argv)
    if args.check and any((args.config, args.profile, args.cache, args.data, args.root, args.require_local_ip)):
        parser.error("--check accepts no data or site options")
    return args


def main(argv=None):
    args = options(argv)
    shell = native_path()
    native = not args.browser and shell and shell.is_file()
    if args.check and not native:
        raise ValueError("Build the Windows shell first with tools/Build-Desktop.ps1")
    httpd, url = viewer(args)
    with httpd:
        target = url + ("#jobs" if args.jobs or args.check else "#home")
        if native:
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                # Keep the private URL out of process arguments and command histories.
                cmd = [str(shell)] + (["--check"] if args.check else [])
                return subprocess.run(cmd, input=(target + "\n").encode("ascii"),
                                      cwd=shell.parent, timeout=45 if args.check else None).returncode
            finally:
                httpd.shutdown()
                thread.join()
        print("Desktop V3 · 本机浏览器模式 · Keep URL private. Ctrl+C stops the viewer.", flush=True)
        print(target, flush=True)
        webbrowser.open(target)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(f"Desktop stopped / 未启动工作台 · {exc}")
