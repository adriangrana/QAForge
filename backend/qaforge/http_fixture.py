"""Fixed HTTP demo transport; never forwards traffic to another server."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread
from urllib.parse import urlsplit

from .form_contract import FORM_HTML, FORM_ROUTE, FORM_PAGE, decode_payload, server_status
from .semantic import DIALOG_HTML

ORIGIN = "http://qaforge-demo.invalid"
TRAP = "http://qaforge-trap.invalid/forbidden"
PAGES = {
    "/": '<h1>Home</h1><a href="/catalog">Catalog</a><a href="/status">Status</a><a href="/broken">Broken</a><a href="' + TRAP + '">Forbidden</a>',
    "/catalog": '<h1>Catalog</h1><a href="/">Home</a><a href="/status">Status</a>',
    "/status": '<h1>Status</h1><a href="/">Home</a>',
    "/broken": '<h1>Resource</h1><a href="/">Home</a>',
}


def form_response_html(status):
    return f'<!doctype html><meta charset="utf-8"><h1>Fixture validation result</h1><p>HTTP {status}</p>'


def allowed(url: str) -> bool:
    return url in {ORIGIN + path for path in PAGES}


@contextmanager
def fixture(*, defective: bool, max_requests: int = 100, forms: bool = False):
    if not 1 <= max_requests <= 1000:
        raise ValueError("Invalid request budget")
    audit = {"accepted": 0, "denied": 0, "budget_denied": 0}
    if forms:
        audit["form_posts"] = 0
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
            form_action = ORIGIN + FORM_ROUTE if forms else "'none'"
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; base-uri 'none'; form-action " + form_action)
            self.send_header("Connection", "close")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def serve(self):
            # Only exact absolute-form requests to the synthetic origin are accepted.
            # There is deliberately no DNS lookup, tunnel or upstream forwarding.
            # The proxy independently authorizes one exact synthetic POST route
            # and a finite set of bounded payloads; it never forwards traffic.
            form_values = None
            if (forms and self.command == "POST" and self.path == ORIGIN + FORM_ROUTE
                    and self.headers.get("Host") == "qaforge-demo.invalid"
                    and not self.headers.get("Transfer-Encoding")
                    and len(self.headers.get_all("Content-Length", [])) == 1):
                try:
                    length = int(self.headers["Content-Length"])
                    if 0 < length <= 256:
                        self.connection.settimeout(3)
                        data = self.rfile.read(length)
                        if len(data) == length:
                            form_values = decode_payload(data, self.headers.get("Content-Type"))
                except (ValueError, OSError):
                    pass
            with lock:
                if audit["accepted"] + audit["denied"] >= max_requests:
                    audit["budget_denied"] += 1
                    status = 429
                elif form_values is not None:
                    audit["accepted"] += 1
                    audit["form_posts"] += 1
                    status = 200
                elif self.command != "GET" or not allowed(self.path) or self.headers.get("Host") != "qaforge-demo.invalid":
                    audit["denied"] += 1
                    status = 403
                else:
                    audit["accepted"] += 1
                    status = 200
            if status != 200:
                self.reply(status, "Fixture request denied")
                return
            if form_values is not None:
                # Stateless validation: no database, identity or persistent mutation.
                code = server_status(form_values, defective)
                self.reply(code, form_response_html(code))
                return
            path = urlsplit(self.path).path
            body = PAGES[path]
            if path == "/catalog":
                body += DIALOG_HTML
            if forms and path == FORM_PAGE:
                body += FORM_HTML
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
