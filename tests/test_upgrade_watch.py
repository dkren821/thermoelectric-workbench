"""Offline regression for the update selector and cache. All jobs/releases are synthetic."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import zipfile
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import update, watch


def package(bad=False):
    data = io.BytesIO()
    items = {"tools/" + k + ".py": b"# synthetic\n" for k in ("flow", "update", "research")}
    items["VERSION"] = b"1.1.0\n"
    if bad:
        items["../outside"] = b"forbidden"
    with zipfile.ZipFile(data, "w") as z:
        for k, b in items.items():
            z.writestr("thermoelectric-workbench-v1.1.0/" + k, b)
    return data.getvalue()


class Local(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.source = self.root / "app"
        self.source.mkdir()
        (self.source / "VERSION").write_bytes(b"1.0.0\n")
        (self.source / "config.local.json").write_bytes(b"private")
        self.state = self.root / "state"

    def app(self):
        return update.Installation(self.source, self.state)

    def test_approved_zip_and_rollback(self):
        payload = package()
        name = "thermoelectric-workbench-v1.1.0.zip"
        by_name = {name:payload, "SHA256SUMS.txt":(update.sha(payload) + "  " + name + "\n").encode()}
        url = update.GITHUB + "/releases/download/v1.1.0/"
        items = [dict(name=k, browser_download_url=url+k, size=len(v), digest="sha256:"+update.sha(v))
                 for k,v in by_name.items()]
        with mock.patch.object(update, "download", side_effect=lambda path,n:by_name[path.rsplit("/",1)[1]]):
            self.app().install("1.1.0", update.archive("1.1.0", items))
            by_name[name] = b"!" + payload[1:]
            with self.assertRaises(ValueError):
                update.archive("1.1.0", items)
        installed = self.app().current
        self.assertEqual(self.app().v, "1.1.0")
        self.assertFalse((installed / "config.local.json").exists())
        self.app().rollback()
        self.assertEqual(self.app().current, self.source)
        self.assertTrue(installed.exists())
        self.assertEqual((self.source / "config.local.json").read_bytes(), b"private")

    def test_rejection_never_selects_a_broken_build(self):
        with self.assertRaises(ValueError):
            self.app().install("1.1.0", package(True))
        self.assertFalse((self.root / "outside").exists())
        with mock.patch.object(update, "download", return_value=json.dumps(dict(
                tag_name="v9.0.0", prerelease=True, draft=False)).encode()):
            with self.assertRaises(ValueError):
                update.latest()
        with mock.patch("builtins.input", return_value="n"):
            self.assertFalse(update.consent("Install", False))
        self.assertEqual(self.app().v, "1.0.0")

    def test_simulated_git_matches_tag_and_preserves_local_files(self):
        (self.source / ".git").mkdir()
        files = update.unpack(package(), "1.1.0")
        def fake_git(root,*args):
            if args[0] == "rev-parse":
                return b"f"*40
            if args[0] == "ls-tree":
                return b"".join(b"100644 blob " + update.hashlib.sha1(b"blob %d\0" % len(b)+b)
                                .hexdigest().encode() + b"\t" + k.encode() + b"\0" for k,b in files.items())
            if args[0] == "worktree":
                self.assertEqual(args[1:3], ("add","--detach"))
                for k,b in files.items():
                    f = Path(args[3]) / k
                    f.parent.mkdir(exist_ok=True, parents=True)
                    f.write_bytes(b)
            else:
                self.assertEqual(args[0], "fetch")
        with mock.patch.object(update, "git", side_effect=fake_git):
            self.app().install("1.1.0", package())
        self.assertEqual(self.app().v, "1.1.0")
        self.app().rollback()
        self.assertEqual((self.source/"config.local.json").read_bytes(),b"private")

    def test_multisite_notice_recovery_and_lock(self):
        files = [self.root / name for name in ("a.json","b.json")]
        sources = {f.stem:("snapshot",f,None) for f in files}
        cache = watch.load(self.state)
        def put(f, scheduler, state):
            watch.atomic(f, dict(format="teflow/jobs-1", scheduler=scheduler, created="now",
                                 jobs=[dict(id="42",state=state,log={"end_marker": True})]))
        put(files[0],"pbs","running")
        put(files[1],"slurm","queued")
        with watch.exclusive(self.state):
            with self.assertRaises(ValueError):
                with watch.exclusive(self.state):
                    self.fail()
            self.assertEqual(len(watch.sample(cache,sources)),1)
            self.assertEqual(watch.sample(cache,sources),[])
            files[0].write_bytes(b"invalid")
            put(files[1],"slurm","failed")
            self.assertEqual({e["event"] for e in watch.sample(cache,sources)},{"interrupted","failed"})
            self.assertTrue(cache["sites"]["a"]["stale"])
            cache.update(phase="watching", interval=60)
            watch.atomic(self.state/"fleet.json",cache)
        resumed = watch.inspect(self.state)
        self.assertEqual(resumed["phase"],"interrupted")
        put(files[0],"pbs","completed")
        self.assertEqual({e["event"] for e in watch.sample(resumed,sources)},{"restored","completed"})
        self.assertFalse(resumed["sites"]["a"]["jobs"]["42"]["scientific_release"])
        self.assertEqual(watch.sample(resumed,sources),[])


if __name__ == "__main__":
    unittest.main()
