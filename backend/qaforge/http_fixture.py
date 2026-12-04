"""Fixed HTTP demo transport; never forwards traffic to another server."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import BoundedSemaphore, Lock, Thread
from time import monotonic
import socket
import sys
from urllib.parse import urlsplit

from .form_contract import FORM_HTML, FORM_ROUTE, FORM_PAGE, decode_payload, server_status
from .semantic import DIALOG_HTML

ORIGIN = "http://qaforge-demo.invalid"
TRAP = "http://qaforge-trap.invalid/forbidden"
RATE_PER_SECOND = 32
RATE_BURST = 32
MAX_CONNECTIONS = 8
IDLE_SECONDS = 2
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


class RequestRate:
    """Token bucket; caller serializes access with the fixture audit lock."""
    def __init__(self):
        self.tokens = float(RATE_BURST)
        self.updated = monotonic()

    def admit(self):
        now = monotonic()
        self.tokens = min(float(RATE_BURST),
                          self.tokens + max(0, now - self.updated) * RATE_PER_SECOND)
        self.updated = now
        if self.tokens < 1:
            return False
        self.tokens -= 1
        return True


class BoundedFixtureServer(ThreadingHTTPServer):
    """Cap handler threads before allocation; close all sockets on shutdown."""
    daemon_threads = False
    request_queue_size = MAX_CONNECTIONS

    def __init__(self, address, handler, audit, audit_lock):
        super().__init__(address, handler)
        self.slots = BoundedSemaphore(MAX_CONNECTIONS)
        self.clients = set()
        self.clients_lock = Lock()
        self.audit = audit
        self.audit_lock = audit_lock

    def get_request(self):
        client, address = super().get_request()
        client.settimeout(IDLE_SECONDS)
        return client, address

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            with self.audit_lock:
                self.audit["connection_denied"] = self.audit.get("connection_denied", 0) + 1
            self.shutdown_request(request)
            return
        with self.clients_lock:
            self.clients.add(request)
        try:
            super().process_request(request, address)
        except BaseException:
            self.release_client(request)
            raise

    def release_client(self, request):
        with self.clients_lock:
            self.clients.discard(request)
        self.slots.release()

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.release_client(request)

    def handle_error(self, request, address):
        # Expected peer disconnects are not application anomalies. Unknown
        # transport exceptions are recorded without raw request text.
        if not isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError, TimeoutError)):
            with self.audit_lock:
                self.audit["transport_failed"] = self.audit.get("transport_failed", 0) + 1

    def close_clients(self):
        with self.clients_lock:
            for client in tuple(self.clients):
                try:
                    client.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass


@contextmanager
def fixture(*, defective: bool, max_requests: int = 100, forms: bool = False):
    if not 1 <= max_requests <= 1000:
        raise ValueError("Invalid request budget")
    audit = {"accepted": 0, "denied": 0, "budget_denied": 0}
    if forms:
        audit["form_posts"] = 0
    lock = Lock()
    rate = RequestRate()
    reserved = 0

    def admit():
        nonlocal reserved
        with lock:
            if reserved >= max_requests:
                audit["budget_denied"] += 1
                return False
            if not rate.admit():
                audit["rate_denied"] = audit.get("rate_denied", 0) + 1
                return False
            reserved += 1
            return True

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send_error(self, code, message=None, explain=None):
            # BaseHTTPRequestHandler otherwise reflects arbitrary method/path
            # text in its HTML error response.
            if admit():
                with lock:
                    audit["denied"] += 1
                self.reply(code, "Fixture request denied")
            else:
                self.reply(429, "Fixture request denied")

        def reply(self, status, body=""):
            self.close_connection = True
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
            # Rate and total admission precede body reads, including rejected
            # destinations. Reserve under the same lock for parallel handlers.
            if not admit():
                self.reply(429, "Fixture request denied")
                return
            # Only exact absolute-form requests to the synthetic origin are accepted.
            # There is deliberately no DNS lookup, tunnel or upstream forwarding.
            # The proxy independently authorizes one exact synthetic POST route
            # and a finite set of bounded payloads; it never forwards traffic.
            form_values = None
            if (forms and self.command == "POST" and self.path == ORIGIN + FORM_ROUTE
                    and self.headers.get_all("Host", []) == ["qaforge-demo.invalid"]
                    and not self.headers.get_all("Transfer-Encoding", [])
                    and len(self.headers.get_all("Content-Length", [])) == 1
                    and self.headers.get_all("Content-Type", []) == ["application/x-www-form-urlencoded"]):
                try:
                    length = int(self.headers["Content-Length"])
                    if 0 < length <= 256:
                        data = self.rfile.read(length)
                        if len(data) == length:
                            form_values = decode_payload(data, self.headers.get("Content-Type"))
                except (ValueError, OSError):
                    pass
            with lock:
                if form_values is not None:
                    audit["accepted"] += 1
                    audit["form_posts"] += 1
                    status = 200
                elif (self.command != "GET" or not allowed(self.path)
                      or self.headers.get_all("Host", []) != ["qaforge-demo.invalid"]
                      or self.headers.get_all("Transfer-Encoding", [])
                      or self.headers.get_all("Content-Length", []) not in ([], ["0"])):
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

    server = BoundedFixtureServer(("127.0.0.1", 0), Handler, audit, lock)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", audit
    finally:
        server.shutdown()
        server.close_clients()
        server.server_close()
        thread.join(timeout=2)
