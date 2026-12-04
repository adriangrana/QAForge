"""Fixed HTTP demo transport; never forwards traffic to another server."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread
from urllib.parse import urlsplit

ORIGIN = "http://qaforge-demo.invalid"
TRAP = "http://qaforge-trap.invalid/forbidden"
PAGES = {
    "/": '<h1>Home</h1><a href="/catalog">Catalog</a><a href="/status">Status</a><a href="/broken">Broken</a><a href="' + TRAP + '">Forbidden</a>',
    "/catalog": '<h1>Catalog</h1><a href="/">Home</a><a href="/status">Status</a>',
    "/status": '<h1>Status</h1><a href="/">Home</a>',
    "/broken": '<h1>Resource</h1><a href="/">Home</a>',
}


def allowed(url: str) -> bool:
    return url in {ORIGIN + path for path in PAGES}


@contextmanager
def fixture(*, defective: bool, max_requests: int = 100):
    if not 1 <= max_requests <= 1000:
        raise ValueError("Invalid request budget")
    audit = {"accepted": 0, "denied": 0, "budget_denied": 0}
    lock = Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, status, body=""):
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'")
            self.send_header("Connection", "close")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def serve(self):
            # Only exact absolute-form requests to the synthetic origin are accepted.
            # There is deliberately no DNS lookup, tunnel or upstream forwarding.
            with lock:
                if audit["accepted"] + audit["denied"] >= max_requests:
                    audit["budget_denied"] += 1
                    status = 429
                elif self.command != "GET" or not allowed(self.path) or self.headers.get("Host") != "qaforge-demo.invalid":
                    audit["denied"] += 1
                    status = 403
                else:
                    audit["accepted"] += 1
                    status = 200
            if status != 200:
                self.reply(status, "Fixture request denied")
                return
            path = urlsplit(self.path).path
            body = PAGES[path]
            if defective and path == "/status":
                body += '<script>throw new Error("Fixture status initialization failed")</script>'
            if defective and path == "/broken":
                status = 404
            self.reply(status, '<!doctype html><meta charset="utf-8">' + body)

        do_GET = do_POST = do_CONNECT = do_HEAD = do_PUT = do_DELETE = do_OPTIONS = do_PATCH = serve

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", audit
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
