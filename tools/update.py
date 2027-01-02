"""Consent-based side-by-side updates. No network during launch, status or rollback."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REPO = "dkren821/thermoelectric-workbench"
GITHUB = "https://github.com/" + REPO
API = "https://api.github.com/repos/" + REPO + "/releases/latest"
CAP = 64 * 1024 * 1024


def require(ok, message):
    if not ok:
        raise ValueError(message)


def semver(value):
    require(isinstance(value, str) and re.fullmatch(r"(?:0|[1-9]\d{0,5})(?:\.(?:0|[1-9]\d{0,5})){2}", value),
            "Expected a stable X.Y.Z version")
    return tuple(map(int, value.split(".")))


def version(root):
    s = (root / "VERSION").read_text(encoding="ascii").strip()
    semver(s)
    return s


def sha(data):
    return hashlib.sha256(data).hexdigest()


class HTTPSOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        from urllib.parse import urlsplit
        url = urlsplit(newurl)
        require(url.scheme == "https" and url.netloc in (
            "github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"),
            "Unexpected download redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": "Thermoelectric-Workbench"})
    with urllib.request.build_opener(HTTPSOnly()).open(req, timeout=25) as response:
        data = response.read(limit + 1)
        require(response.status == 200 and len(data) <= limit, "Incomplete or oversized download")
        return data


def latest():
    data = json.loads(download(API, 2 * 1024 * 1024))
    tag = data["tag_name"]
    require(tag.startswith("v") and not data["draft"] and not data["prerelease"]
            and data["html_url"] == GITHUB + "/releases/tag/" + tag, "Unexpected release")
    semver(tag[1:])
    return tag[1:], data["assets"]


def archive(v, assets):
    name = f"thermoelectric-workbench-v{v}.zip"
    def asset(filename, size):
        url = GITHUB + f"/releases/download/v{v}/" + filename
        found = [i for i in assets if i["name"] == filename]
        require(len(found) == 1 and found[0]["browser_download_url"] == url, "Missing official asset")
        payload = download(url, size)
        item = found[0]
        require(len(payload) == item["size"] and item.get("digest") == "sha256:" + sha(payload),
                "GitHub asset SHA-256 mismatch")
        return payload
    sums = asset("SHA256SUMS.txt", 16384).decode("ascii")
    expected = re.findall(r"^([0-9a-f]{64})  " + re.escape(name) + r"\r?$", sums, re.M)
    payload = asset(name, CAP)
    require(expected == [sha(payload)], "Checksum mismatch")
    return payload


def unpack(payload, v):
    """Read a bounded, data-only map. Never call extractall or run a downloaded hook."""
    files, keys, total = {}, set(), 0
    prefix = f"thermoelectric-workbench-v{v}/"
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        require(len(z.infolist()) <= 4096, "Too many archive entries")
        for item in z.infolist():
            raw = item.filename
            mode = stat.S_IFMT(item.external_attr >> 16)
            require(raw.startswith(prefix) and raw == item.orig_filename and
                    mode in (0, stat.S_IFREG, stat.S_IFDIR), "Unexpected entry type or root")
            rel = raw[len(prefix):].removesuffix("/") if item.is_dir() else raw[len(prefix):]
            if not rel and item.is_dir():
                continue
            parts = rel.split("/")
            require(all(x and x not in (".", "..") and x == x.rstrip(". ") and x.lower() != ".git"
                        and not re.search(r'[\x00-\x1f\\:*?"<>|]', x)
                        and not re.fullmatch(r"(?i)(?:prn|aux|nul|con|com\d|lpt\d)(?:\..*)?", x)
                        for x in parts), "Unsafe archive path")
            require(rel.casefold() not in keys and not PurePosixPath(rel).is_absolute(), "Duplicate path")
            keys.add(rel.casefold())
            if item.is_dir():
                continue
            total += item.file_size
            require(total <= CAP * 3 and item.file_size <= CAP, "Unpacked size limit")
            files[rel] = z.read(item)
    require(files.get("VERSION", b"").strip() == v.encode("ascii") and
            {"tools/flow.py", "tools/update.py", "tools/research.py"} <= files.keys(),
            "Inconsistent package version or missing entry")
    return files


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))


class Installation:
    def __init__(self, root=ROOT, state=None):
        self.origin = root.resolve(strict=True)
        self.folder = state or Path.home() / ".te-workbench" / "installs" / sha(
            os.path.normcase(str(self.origin)).encode())[:20]
        self.selector = self.folder / "active.json"
        self.settings = json.loads(self.selector.read_text(encoding="utf-8")) if self.selector.exists() else {}
        self.current = self.resolve(self.settings.get("current", "source"))
        self.v = version(self.current)
        self.method = "Git" if (self.origin / ".git").exists() else "ZIP"

    def resolve(self, key):
        if key == "source":
            return self.origin
        require(re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+-[a-z0-9_]+", key), "Invalid selector")
        root = self.folder / key
        require(root.is_dir() and root.resolve() == root and "v" + version(root) == key.split("-")[0],
                "Selected installation unavailable; use the retained directory")
        return root

    def commit(self, **changes):
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        old = json.loads(self.selector.read_text(encoding="utf-8")) if self.selector.exists() else {}
        require(old == self.settings, "Another launcher changed the selection. Retry.")
        data = self.settings | changes
        with tempfile.NamedTemporaryFile(dir=self.folder, delete=False) as f:
            f.write(json.dumps(data).encode())
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name, self.selector)
        self.settings = data

    def install(self, v, payload):
        require(semver(v) > semver(self.v), "No newer stable release")
        files = unpack(payload, v)
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        target = Path(tempfile.mkdtemp(prefix="v" + v + "-", dir=self.folder))
        if self.method == "Git":
            ref = "refs/tags/v" + v
            # Do not touch main, the index, remotes, branches or the user's existing tags.
            git(self.origin, "fetch", "--no-tags", "--no-recurse-submodules", GITHUB + ".git", ref)
            rev = git(self.origin, "rev-parse", "--verify", "FETCH_HEAD^{commit}").decode().strip()
            tree = git(self.origin, "ls-tree", "-rz", rev)
            seen = set()
            for entry in tree.rstrip(b"\0").split(b"\0"):
                head, path = entry.split(b"\t", 1)
                mode, kind, oid = head.split()
                name = path.decode("utf8")
                require(mode in (b"100644", b"100755") and kind == b"blob" and name in files,
                        "Tag differs from release package")
                body = files[name]
                digest = hashlib.new("sha1" if len(oid) == 40 else "sha256",
                                     b"blob %d\0" % len(body) + body).hexdigest()
                require(digest.encode() == oid, "Tag content mismatch")
                seen.add(name)
            require(seen == files.keys(), "Incomplete tag")
            git(self.origin, "worktree", "add", "--detach", str(target), rev)
        else:
            for name, body in files.items():
                dest = target / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as f:
                    f.write(body)
        require(version(target) == v and all((target / k).resolve() == target / k and
                (target / k).read_bytes() == b for k, b in files.items()), "Installed contents differ")
        self.commit(current=target.name, previous=self.settings.get("current", "source"), latest=v)

    def rollback(self):
        prior = self.settings.get("previous")
        require(prior, "No previous selection")
        version(self.resolve(prior))
        self.commit(current=prior, previous=self.settings["current"])

    def status(self):
        print(f"Thermoelectric Workbench v{self.v} ({self.method}) · {self.current}", flush=True)
        cached = self.settings.get("latest")
        if cached and semver(cached) > semver(self.v):
            print(f"Update available / 可更新至 v{cached} · Update-Workbench.cmd", flush=True)


def consent(action, yes):
    text = f"{action} · Only continue when calculations are idle. 确认计算空闲并切换版本？[y/N] "
    return yes or input(text).strip().lower() == "y"


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] in (["flow"], ["desktop"]):
        target = Installation().current / "tools" / (argv[0] + ".py")
        require(target.is_file(), "Selected version lacks this entry. Use the original offline launcher.")
        return subprocess.call([sys.executable, "-B", "-X", "utf8",
                                target, *argv[1:]])
    ap = argparse.ArgumentParser(description=__doc__, epilog="flow ... runs the selected flow CLI.")
    ap.add_argument("action", choices=("status", "launch", "check", "install", "rollback", "menu"),
                    nargs="?", default="status")
    ap.add_argument("--confirm-idle", action="store_true", help="I confirmed no ongoing runs and approve the switch")
    a = ap.parse_args(argv)
    app = Installation()
    app.status()
    action = a.action
    if action == "menu":
        choice = input("[Enter] Check and offer update / 检查更新    [R] Roll back / 回退    [Q] Exit · ").lower()
        action = {"": "install", "r": "rollback"}.get(choice, "status")
    if action == "launch":
        if not app.settings.get("latest"):
            print("Check for updates / 手动检查更新 · Update-Workbench.cmd")
        return subprocess.call([sys.executable, "-B", "-X", "utf8", app.current / "tools/research.py",
                                "--standalone", "--open"])
    if action == "rollback":
        if consent("Restore previous version", a.confirm_idle):
            app.rollback()
            Installation().status()
    elif action in ("install", "check"):
        v, assets = latest()
        app.commit(latest=v)
        print("Latest stable / 最新正式版 · v" + v, GITHUB + "/releases/tag/v" + v)
        if semver(v) <= semver(app.v):
            print("No newer stable version.")
        elif action == "install" and consent(f"v{app.v} → v{v}", a.confirm_idle):
            app.install(v, archive(v, assets))
            Installation().status()
            print("Reopen via the original launcher. 保留原目录，请从原启动器重新打开。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, TypeError, AttributeError, KeyError, EOFError,
            zipfile.BadZipFile, subprocess.SubprocessError) as exc:
        sys.exit(f"Update stopped / 更新中止 · {exc}\nOffline: python tools/research.py --standalone --open")
