"""Inactive local IPC for bounded static HTML delivery.

Trusted broker accepts one exact GET URL per connection. The browser never
receives credentials or an upstream response header. This protocol is not a
durable authorization lease, network sandbox or external run mode.
"""
from dataclasses import dataclass
import socket
import struct
import time
from typing import Callable

from .target_scope import ProposedReadScope

MAX_URL = 1024
MAX_HTML = 262144
CSP = "default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'; sandbox"


class BridgeDenied(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Document:
    status: int
    html: bytes

    def __post_init__(self):
        if (type(self.status) is not int or self.status not in (200, 404, 500)
                or type(self.html) is not bytes or len(self.html) > MAX_HTML):
            raise BridgeDenied("Invalid static document")
        try:
            self.html.decode("utf-8", errors="strict")
        except UnicodeError:
            raise BridgeDenied("Invalid static document") from None


def _remaining(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise BridgeDenied("Bridge deadline exceeded")
    return remaining


def _read(sock, size, deadline):
    data = bytearray()
    while len(data) < size:
        sock.settimeout(_remaining(deadline))
        part = sock.recv(size - len(data))
        if not part:
            raise BridgeDenied("Incomplete bridge frame")
        data.extend(part)
    return bytes(data)


def _write(sock, data, deadline):
    sock.settimeout(_remaining(deadline))
    sock.sendall(data)


def _url(value):
    if (type(value) is not str or not value.isascii() or not 1 <= len(value) <= MAX_URL
            or not value.startswith("https://") or any(ord(c) <= 32 or ord(c) >= 127 for c in value)):
        raise BridgeDenied("Invalid bridge request")
    return value.encode("ascii")


def serve_connection(sock: socket.socket, fetch: Callable[[str], Document], *,
                     scope: ProposedReadScope, deadline: float):
    """Serve one frame; caller owns admission, process deadline and socket lifetime.

    Read until the client's write-half closes, so concatenated requests never
    reach the broker. No upstream body or exception is logged on failure.
    """
    try:
        size = struct.unpack("!I", _read(sock, 4, deadline))[0]
        if not 1 <= size <= MAX_URL:
            raise BridgeDenied("Invalid bridge request")
        url = _read(sock, size, deadline).decode("ascii")
        _url(url)
        sock.settimeout(_remaining(deadline))
        if sock.recv(1):
            raise BridgeDenied("Trailing bridge request data")
        if type(scope) is not ProposedReadScope or not scope.matches(url, "GET"):
            raise BridgeDenied("Outside bridge scope")
        doc = fetch(url)
        if type(doc) is not Document:
            raise BridgeDenied("Invalid static document")
        _write(sock, struct.pack("!HI", doc.status, len(doc.html)) + doc.html, deadline)
    except Exception:
        # Fixed failure, never leak upstream content or exception details.
        try:
            _write(sock, struct.pack("!HI", 0, 0), deadline)
        except (OSError, BridgeDenied):
            pass


def request_document(path: str, url: str, *, deadline: float) -> Document:
    raw = _url(url)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(_remaining(deadline))
            sock.connect(path)
            _write(sock, struct.pack("!I", len(raw)) + raw, deadline)
            sock.shutdown(socket.SHUT_WR)
            status, size = struct.unpack("!HI", _read(sock, 6, deadline))
            if status not in (200, 404, 500) or size > MAX_HTML:
                raise BridgeDenied("Bridge request denied")
            body = _read(sock, size, deadline)
            sock.settimeout(_remaining(deadline))
            if sock.recv(1):
                raise BridgeDenied("Trailing bridge response data")
            return Document(status, body)
    except OSError:
        raise BridgeDenied("Bridge unavailable") from None


def attach_static_routes(context, page, fetch: Callable[[str], Document], scope):
    """Install on a fresh no-network, JS-disabled, service-worker-blocked context.

    The OS boundary is mandatory and outside this helper. It never uses
    route.continue_, follows redirects or forwards browser request headers.
    """
    if type(scope) is not ProposedReadScope:
        raise BridgeDenied("Invalid bridge scope")

    def route_handler(route):
        req = route.request
        try:
            allowed = (req.is_navigation_request() and req.resource_type == "document"
                       and req.frame == page.main_frame and scope.matches(req.url, req.method)
                       and req.post_data is None)
            if not allowed:
                route.abort()
                return
            doc = fetch(req.url)
            if type(doc) is not Document:
                raise BridgeDenied("Invalid static document")
            route.fulfill(status=doc.status, body=doc.html, headers={
                "Content-Type": "text/html; charset=utf-8",
                "Content-Security-Policy": CSP,
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
            })
        except Exception:
            route.abort()
    context.route("**/*", route_handler)
