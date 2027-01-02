"""Opt-in loopback viewer. All profiles and cache paths are fixed before serving."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import secrets
import threading
import time
import webbrowser

from .monitor import QueryError, snapshot


def create(profile, port=0, collect=snapshot, *, data=None, cache=None):
    from ..research_lab.site import build, render_html
    data = dict(build() if data is None else data)
    if profile is not None:
        data["liveJobs"] = {"interval": profile["refresh_seconds"], "scheduler": profile["scheduler"]}
    if cache is not None:
        data["localCache"] = True
    page = render_html(data, live=profile is not None or cache is not None).encode("utf-8")
    route = "/" + secrets.token_urlsafe(24) + "/"
    gate = threading.Lock()
    last = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # The path grants access to this one read-only view.

        def reply(self, status, body=b"", kind="text/plain"):
            self.send_response(status)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Security-Policy", "frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host") == host and self.path == route:
                return self.reply(200, page, "text/html")
            self.reply(404)

        def do_POST(self):
            local = self.path == route + "cache" and cache is not None
            if (not (local or (self.path == route + "jobs" and profile is not None))
                    or self.headers.get("Host") != host
                    or self.headers.get("Origin") != "http://" + host
                    or self.headers.get("X-Workbench-Read") != "jobs"
                    or self.headers.get("Content-Length", "0") != "0"
                    or "Transfer-Encoding" in self.headers):
                return self.reply(403)
            if not gate.acquire(blocking=False):
                return self.reply(409)
            try:
                if self.path in last and time.monotonic() - last[self.path] < 2:
                    return self.reply(429)
                last[self.path] = time.monotonic()
                try:
                    result = cache() if local else collect(profile)
                    self.reply(200, json.dumps(result, ensure_ascii=False, allow_nan=False).encode(), "application/json")
                except (QueryError, OSError, ValueError, KeyError, TypeError):
                    self.reply(502, b"Read failed. Check the profile or local cache.")
            finally:
                gate.release()

    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    host = "127.0.0.1:" + str(httpd.server_port)
    return httpd, "http://" + host + route


def serve(profile, port=0, launch=False):
    httpd, url = create(profile, port)
    with httpd:
        print("Read-only local workbench. Keep the URL private. Ctrl+C stops the service.", flush=True)
        print(url + "#jobs", flush=True)
        if launch:
            webbrowser.open(url + "#jobs")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
