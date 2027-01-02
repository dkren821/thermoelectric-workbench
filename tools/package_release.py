"""Build a private-data-free candidate or an exact tag archive; never publish."""
import argparse
import io
from pathlib import Path
import re
import subprocess
import zipfile

from update import ROOT, require, sha, unpack, semver


def files_for_build(tag):
    def git(*args):
        return subprocess.check_output(["git", "-C", ROOT, *args])
    if tag:
        require(tag.startswith("v"), "Use vX.Y.Z")
        semver(tag[1:])
        ref = "refs/tags/" + tag
        commit = git("rev-parse", "--verify", ref + "^{commit}").decode().strip()
        raw = git("archive", "--format=zip", commit)
        with zipfile.ZipFile(io.BytesIO(raw)) as src:
            files = {i.filename: src.read(i) for i in src.infolist() if not i.is_dir()}
        require(files["VERSION"].decode().strip() == tag[1:], "Tag and version disagree")
    else:
        commit = "candidate-" + git("rev-parse", "--short", "HEAD").decode().strip()
        files = {}
    manifest = "tools/release-files.txt"
    names = (files[manifest] if tag else (ROOT / manifest).read_bytes()).decode().splitlines()
    require(sorted(set(names)) == names and manifest in names, "Review the allowlist")
    if tag:
        require(set(files) == set(names), "Release tree does not match the reviewed allowlist")
    for name in names:
        require(not re.search(r"(?i)(^|/)(?:\.git/|\.env(?:\.|$)|POTCAR|WAVECAR|CHGCAR|OUTCAR|runs/|results/)"
                              r"|(?:\.local|\.private|\.jobs)\.json$|\.(?:upf|key|pem|log|sqlite3?|out|exe)$",
                              name), "Restricted path " + name)
        path = ROOT / name
        if not tag:
            require(not Path(name).is_absolute() and ".." not in Path(name).parts and
                    path.resolve() == path and path.is_file(), "Indirect or missing file " + name)
            files[name] = path.read_bytes()
        require(not re.search(rb"(?i)-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----|(?:[a-z]:[\\/]+Users[\\/]+[^\s\\/<]+[\\/])"
                              rb"|(?:github_pat_|ghp_)[A-Za-z0-9_]{20,}", files[name]),
                "Check potentially sensitive text in " + name)
    return files, commit


def build(dest, tag=None):
    files, commit = files_for_build(tag)
    v = files["VERSION"].decode().strip()
    semver(v)
    stem = "thermoelectric-workbench-v" + v
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in sorted(files.items()):
            z.writestr(zipfile.ZipInfo(stem + "/" + name), data, compress_type=zipfile.ZIP_DEFLATED)
    require(unpack(buf.getvalue(), v) == files, "Archive round-trip failed")
    assets = {stem + ".zip": buf.getvalue(), f"thermoelectric-demo-v{v}.html": files["docs/index.html"]}
    assets["SHA256SUMS.txt"] = "".join(f"{sha(data)}  {name}\n" for name, data in assets.items()).encode()
    require(not dest.resolve().is_relative_to(ROOT), "Choose a fresh destination outside this checkout")
    dest.mkdir(parents=True, exist_ok=False)
    for name, payload in assets.items():
        with (dest / name).open("xb") as f:
            f.write(payload)
    print(commit, len(files), "files ·", dest)
    return files


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--tag", help="exact local tag, with the v prefix")
    mode.add_argument("--candidate", action="store_true", help="preview local files on the explicit allowlist")
    args = parser.parse_args()
    build(args.dest, args.tag)
