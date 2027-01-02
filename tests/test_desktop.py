"""Synthetic V3 sessions. No SSH, scheduler, project tree, installed watcher or solver."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import desktop, watch
from tools.teflow import config, monitor


class Desktop(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.pbs = self.folder / "a.json"
        slurm = self.folder / "b.json"
        config.write_json(self.pbs, {"scheduler":"pbs", "ssh_host":"not-a-public-host",
                                     "jobs":[{"id":"71","stage":"scf","log":"/demo/queue.log"}]})
        config.write_json(slurm, {"scheduler":"slurm", "ssh_host":"demo-b"})
        self.args = ["--profile",f"hydro={self.pbs}", "--profile",f"north={slurm}",
                     "--cache",str(self.folder), "--authorized-remote"]
        watch.atomic(self.folder/"fleet.json", {"format":watch.FORMAT,"token":"NEVER_SHARE_THIS",
            "phase":"watching","sites":{"offline":{"checked":"yesterday","scheduler":"local",
            "jobs":{"42":{"id":"42","name":"archived","state":"completed","exit_code":0}}}}})
        self.commands = []
        self.mode = "ok"
        def ask(p, cmd):
            self.commands.append(cmd[0])
            if cmd[0] == "id":
                return "demo"
            if cmd[0] == "squeue":
                return "" if self.mode=="empty" else "71|electrons|PENDING|0:00|now|/demo/nscf|4"
            if self.mode == "lost":
                raise monitor.QueryError("lost")
            return {"qselect":"71", "qstat":"Job Id: 71\n    Job_Owner = demo@node\n"
                    "    job_state = R\n    Job_Name = phonons\n    resources_used.walltime = 01:23:45\n"
                    "    resources_used.mem = 2gb\n    init_work_dir = /demo/scf\n",
                    "tail":"Program PWSCF v.7\nCompleted 3 of 8 steps\n<em>test</em>\n"}[cmd[0]]
        fake = patch.object(monitor, "query", side_effect=ask)
        fake.start()
        self.addCleanup(fake.stop)

    def start(self, *extra):
        httpd,url = desktop.viewer(desktop.options(self.args + list(extra)))
        self.addCleanup(httpd.server_close)
        thread = Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(httpd.shutdown)
        self.url = url

    def post(self, endpoint):
        req = Request(self.url+endpoint, method="POST", headers={
            "Origin": "http://"+urlsplit(self.url).netloc, "X-Workbench-Read":"jobs"})
        with urlopen(req, timeout=4) as result:
            return json.load(result)

    def test_profile_guard_and_cache_isolation(self):
        with self.assertRaisesRegex(ValueError,"authorized-remote"):
            desktop.viewer(desktop.options(["--config",str(self.pbs)]))
        self.start("--require-local-ip","192.0.2.4")
        with urlopen(self.url, timeout=4) as page:
            body = page.read()
        for value in (b"not-a-public-host",b"demo-b",b"queue.log",b"NEVER_SHARE_THIS"):
            self.assertNotIn(value, body)
        cache = self.post("cache")
        self.assertEqual(cache["phase"], "interrupted")
        self.assertNotIn("token", cache)
        with patch.object(desktop,"check_address",side_effect=OSError("unassigned")):
            from urllib.error import HTTPError
            with self.assertRaises(HTTPError) as error:
                self.post("jobs")
            self.assertEqual(error.exception.code,502)
        self.assertEqual(self.commands, [])
        self.assertEqual(watch.load(self.folder)["token"],"NEVER_SHARE_THIS")

    @unittest.skipUnless(importlib.util.find_spec("playwright"), "optional Playwright")
    def test_v3_interactions(self, capture=None):
        from playwright.sync_api import sync_playwright, expect
        self.start()
        with sync_playwright() as api:
            browser = api.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width":1366, "height":820})
            page.set_default_timeout(4800)
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(self.url) else r.abort())
            page.goto(self.url+"#jobs")
            expect(page.locator("#queue-stamp")).to_have_text("尚未查询")
            self.assertFalse(self.commands)
            query = page.get_by_role("button",name="立即查询服务器")
            query.click()
            table = page.locator("#queue-table")
            expect(table).to_contain_text("已完成 3 / 8")
            expect(table.locator("tbody tr")).to_have_count(2)
            self.assertCountEqual(self.commands,["id","id","qselect","qstat","tail","squeue"])
            if capture:
                page.screenshot(path=str(capture/"desktop.png"))
            page.locator("#queue-location").select_option("hydro")
            table.locator("[data-act=queueDetail]").click()
            expect(page.locator("#dialog")).to_contain_text("mem=2gb")
            self.assertFalse(page.locator("#dialog em").count())
            page.keyboard.press("Escape")
            page.get_by_role("button",name="本地监控").click()
            page.get_by_role("button",name="读取本地缓存").click()
            expect(table).to_contain_text("archived")
            expect(page.locator("#queue-notice")).to_contain_text("中断")
            self.assertEqual(len(self.commands),6)
            page.get_by_role("button",name="服务器队列").click()
            expect(table).to_contain_text("phonons")
            # Only the service's rate limiter needs an elapsed interval.
            page.wait_for_timeout(2050)
            self.mode = "lost"
            query.click()
            expect(page.locator("#queue-notice")).to_contain_text("上次成功查询")
            expect(table).to_contain_text("phonons")
            expect(table).to_contain_text("electrons")
            page.set_viewport_size({"width":390,"height":820})
            rail = page.locator("#rail")
            rail.evaluate("el => Promise.all(el.getAnimations().map(a=>a.finished)).then(()=>true)")
            self.assertLessEqual(rail.bounding_box()["x"] + rail.bounding_box()["width"], 0)
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            self.assertTrue(page.locator(".te-table").evaluate("x => x.scrollWidth <= x.clientWidth"))
            if capture:
                page.screenshot(path=str(capture/"mobile.png"),full_page=True)
            page.wait_for_timeout(2050)
            self.mode = "empty"
            query.click()
            expect(table).to_contain_text("已出队 · 待核实")
            expect(table).to_contain_text("未知")
            expect(page.locator("#queue-notice")).to_be_empty()
            self.assertFalse(errors, errors)
            browser.close()


if __name__ == "__main__":
    unittest.main()
