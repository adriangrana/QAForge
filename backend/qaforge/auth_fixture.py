"""Synthetic-only auth and deterministic reset using the bounded local proxy.

No external identities, DNS, forwarding, persistent sessions or user secrets.
"""
from contextlib import contextmanager
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler
from secrets import token_urlsafe
from threading import Lock, Thread
from urllib.parse import urlencode

from .http_fixture import BoundedFixtureServer, RequestRate

ORIGIN = "http://qaforge-auth.invalid"
HOST = "qaforge-auth.invalid"
LOGIN = ORIGIN + "/login"
SESSION = ORIGIN + "/session"
ACCOUNT = ORIGIN + "/account"
MARK = ORIGIN + "/mark"
COOKIE = "qaforge_session"
IDENTITY = "synthetic-viewer"
# Existing standalone journey retained; scoped plans only use reader/editor.
IDENTITIES = {"legacy": (IDENTITY, True), "reader": ("synthetic-reader", False),
              "editor": ("synthetic-editor", True)}
MARK_BODY = b"value=checked"
LOGIN_HTML = '<h1>Fixture login</h1><form id="login" method="post" action="/session"><input name="username" required><input type="password" name="password" required><button type="submit">Sign in</button></form>'
MARK_HTML = '<form id="mark" method="post" action="/mark"><input type="hidden" name="value" value="checked"><button type="submit">Mark checked</button></form>'


class AuthFixture:
    def __init__(self, profile="legacy"):
        if type(profile) is not str or profile not in IDENTITIES:
            raise ValueError("Unknown synthetic identity")
        self.identity, self.can_mutate = IDENTITIES[profile]
        self._lock = Lock()
        self._password = token_urlsafe(24)
        self._token = None
        self._attempted = False
        self._checked = False
        self._reset = False

    def credentials(self):
        with self._lock:
            return self.identity, self._password

    def login_body(self):
        username, password = self.credentials()
        return urlencode({"username": username, "password": password}).encode("ascii")

    def reset(self):
        """One trusted in-process reset; never available over HTTP."""
        with self._lock:
            if self._reset:
                raise ValueError("Fixture reset already used")
            self._reset = True
            self._token = None
            self._password = token_urlsafe(24)
            self._attempted = False
            self._checked = False

    def dispatch(self, method, url, body, cookie):
        with self._lock:
            authenticated = (self._token is not None
                             and compare_digest(cookie, COOKIE + "=" + self._token))
            if method == "GET" and url == LOGIN and not body:
                return 200, LOGIN_HTML, None
            if method == "POST" and url == SESSION:
                if self._attempted:
                    return 403, "Fixture request denied", None
                self._attempted = True
                expected = urlencode({"username": self.identity, "password": self._password}).encode("ascii")
                if cookie or not compare_digest(body, expected):
                    return 401, "Fixture authentication denied", None
                self._token = token_urlsafe(32)
                return 200, "<h1>Fixture signed in</h1>", COOKIE + "=" + self._token + "; Path=/; HttpOnly; SameSite=Strict"
            if method == "GET" and url == ACCOUNT and not body:
                if not authenticated:
                    return 401, "Fixture authentication required", None
                state = "checked" if self._checked else "initial"
                return 200, '<h1>Fixture account</h1><p id="state">' + state + "</p>" + (MARK_HTML if self.can_mutate else ""), None
            if method == "POST" and url == MARK and body == MARK_BODY:
                if not authenticated:
                    return 401, "Fixture authentication required", None
                if not self.can_mutate:
                    return 403, "Fixture request denied", None
                if self._checked:
                    return 409, "Fixture already checked", None
                self._checked = True
                return 200, "<h1>Fixture updated</h1>", None
            return 403, "Fixture request denied", None


@contextmanager
def auth_fixture(*, profile="legacy", max_requests=12):
    if type(max_requests) is not int or not 1 <= max_requests <= 12:
        raise ValueError("Invalid auth fixture budget")
    state = AuthFixture(profile)
    audit = {"accepted": 0, "denied": 0, "budget_denied": 0}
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

        def reply(self, status, body, cookie=None):
            data = body.encode("utf-8")
            self.close_connection = True
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action " + SESSION + " " + MARK)
            self.send_header("Connection", "close")
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def send_error(self, code, message=None, explain=None):
            if admit():
                with lock:
                    audit["denied"] += 1
                self.reply(code, "Fixture request denied")
            else:
                self.reply(429, "Fixture request denied")

        def serve(self):
            if not admit():
                self.reply(429, "Fixture request denied")
                return
            status, body, cookie = 403, "Fixture request denied", None
            try:
                cookies = self.headers.get_all("Cookie", [])
                lengths = self.headers.get_all("Content-Length", [])
                if (self.headers.get_all("Host", []) != [HOST]
                        or self.headers.get_all("Transfer-Encoding", [])
                        or self.headers.get_all("Authorization", [])
                        or len(cookies) > 1 or any(len(c) > 128 or not c.isascii() for c in cookies)):
                    raise ValueError("Invalid fixture headers")
                request_body = b""
                if self.command == "POST" and self.path in (SESSION, MARK):
                    if (len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit()
                            or not 1 <= int(lengths[0]) <= 256
                            or self.headers.get_all("Content-Type", []) != ["application/x-www-form-urlencoded"]):
                        raise ValueError("Invalid fixture payload")
                    request_body = self.rfile.read(int(lengths[0]))
                    if len(request_body) != int(lengths[0]):
                        raise ValueError("Incomplete fixture payload")
                elif self.command != "GET" or self.path not in (LOGIN, ACCOUNT) or lengths not in ([], ["0"]):
                    raise ValueError("Invalid fixture route")
                status, body, cookie = state.dispatch(self.command, self.path, request_body, cookies[0] if cookies else "")
            except (ValueError, OSError):
                pass
            with lock:
                audit["accepted" if status in (200, 401, 409) else "denied"] += 1
            self.reply(status, body, cookie)

        do_GET = do_POST = do_CONNECT = do_HEAD = do_PUT = do_DELETE = do_OPTIONS = do_PATCH = serve

    server = BoundedFixtureServer(("127.0.0.1", 0), Handler, audit, lock)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", state, audit
    finally:
        server.shutdown()
        server.close_clients()
        server.server_close()
        thread.join(timeout=2)
