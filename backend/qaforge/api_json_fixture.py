"""Fixed in-process loopback HTTP JSON fixture; no forwarding or external input."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
import json

from .api_json_contract import PATHS

CLEAN = {"/api/health": (200, {"ready": True}),
         "/api/inventory": (200, {"stock": 7}),
         "/api/version": (200, {"version": "fixture-v1"})}
DEFECTIVE = {"/api/health": (200, {"ready": False}),
             "/api/inventory": (200, {"stock": "7"}),
             "/api/version": (503, {"version": "fixture-v1"})}


@contextmanager
def fixture(mode, budget):
    if mode not in ("clean", "defective") or type(budget) is not int or not 1 <= budget <= len(PATHS):
        raise ValueError("Invalid fixed fixture configuration")
    audit = {"accepted": 0, "denied": 0, "budget_denied": 0}
    data = CLEAN if mode == "clean" else DEFECTIVE
    used = 0

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(1)
            super().setup()

        def log_message(self, *_):
            pass

        def reply(self, status, value):
            raw = json.dumps(value, separators=(",", ":")).encode("utf-8")
            self.close_connection = True
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Connection", "close")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(raw)

        def serve(self):
            nonlocal used
            if used >= budget:
                audit["budget_denied"] += 1
                self.reply(429, {})
                return
            used += 1
            if (self.command != "GET" or self.path not in PATHS
                    or self.headers.get_all("Host", []) != ["qaforge-api.invalid"]
                    or self.headers.get_all("Transfer-Encoding", [])
                    or self.headers.get_all("Content-Length", []) not in ([], ["0"])):
                audit["denied"] += 1
                self.reply(403, {})
                return
            audit["accepted"] += 1
            self.reply(*data[self.path])

        def send_error(self, code, message=None, explain=None):
            nonlocal used
            if used >= budget:
                audit["budget_denied"] += 1
                self.reply(429, {})
            else:
                used += 1
                audit["denied"] += 1
                self.reply(403, {})

        do_GET = do_POST = do_HEAD = do_CONNECT = do_PUT = do_DELETE = do_OPTIONS = do_PATCH = serve

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .05}, daemon=True)
    thread.start()
    try:
        yield server.server_port, audit
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
