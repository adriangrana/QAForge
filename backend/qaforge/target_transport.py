"""Experimental trusted HTTPS adapter; not connected to the runtime.

No proxy, automatic redirect, retry, cookie jar or browser forwarding. A future
isolated gateway must enforce process/network separation, wall-clock deadlines,
trusted approval storage and redaction before use on an authorized real target.
"""
from dataclasses import dataclass
import http.client
import socket
import ssl

from .target_gateway import ReadAdmission, PinnedRequest
from .api_json_contract import MAX_BYTES as MAX_JSON_BYTES
from .target_scope import canonical_origin, canonical_path, validate_ipv4_answers

MAX_BODY_BYTES = 262144
IO_TIMEOUT = 5.0


class TransportDenied(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ReadResponse:
    status: int
    body: bytes  # Untrusted in-memory content. Never persist or log directly.


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, request: PinnedRequest):
        canonical_origin("https://" + request.hostname)
        canonical_path(request.path)
        validate_ipv4_answers((request.address,))
        if request.port != 443 or request.method != "GET":
            raise ValueError("Invalid transport intent")
        self._address = request.address
        super().__init__(request.hostname, port=443, timeout=IO_TIMEOUT,
                         context=ssl.create_default_context())

    def connect(self):
        # Do not call create_connection or resolve the hostname a second time.
        # The numeric IPv4 socket destination and TLS SNI/identity are distinct.
        if self._tunnel_host is not None:
            raise TransportDenied("Proxy tunnelling disabled")
        raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            raw.settimeout(IO_TIMEOUT)
            raw.connect((self._address, 443))
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def read(admission: ReadAdmission, url: str) -> ReadResponse:
    """Reserve one attempt, then perform at most one exact bounded GET.

    This is trusted-process code only; the admission object is not a capability
    token. Per-I/O timeout is NOT an overall deadline. No credentials, compressed
    bodies, chunked framing, redirects or unbounded response streams supported.
    """
    if type(admission) is not ReadAdmission:
        raise TransportDenied("Invalid admission session")
    request = admission.reserve(url, "GET")
    return _read_pinned(request)


def _read_pinned(request: PinnedRequest, *, require_html: bool = False, require_json: bool = False) -> ReadResponse:
    """Private transport primitive; caller must reserve and validate the attempt."""
    if type(require_html) is not bool or type(require_json) is not bool or (require_html and require_json):
        raise TransportDenied("Conflicting response profile")
    connection = None
    try:
        connection = _PinnedHTTPSConnection(request)
        headers = {"Host": request.hostname, "Accept-Encoding": "identity",
                   "Connection": "close", "User-Agent": "QAForge-ReadPrototype/1"}
        if require_json:
            headers["Accept"] = "application/json"
        connection.request("GET", request.path, headers=headers)
        response = connection.getresponse()
        if response.status not in range(200, 600) or 300 <= response.status < 400:
            raise TransportDenied("Response status not supported")
        if require_html:
            types = response.headers.get_all("Content-Type", [])
            if (response.status not in (200, 404, 500) or len(types) != 1
                    or types[0].strip().lower() != "text/html; charset=utf-8"):
                raise TransportDenied("Static HTML response required")
        if require_json:
            types = response.headers.get_all("Content-Type", [])
            if len(types) != 1 or types[0].strip().lower() != "application/json":
                raise TransportDenied("JSON response required")
        lengths = response.headers.get_all("Content-Length", [])
        encodings = response.headers.get_all("Content-Encoding", [])
        if (response.headers.get_all("Transfer-Encoding", []) or
                encodings not in ([], ["identity"]) or len(lengths) != 1 or
                not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0]) > 6):
            raise TransportDenied("Response framing not supported")
        length = int(lengths[0])
        if length > (MAX_JSON_BYTES if require_json else MAX_BODY_BYTES):
            raise TransportDenied("Response body limit exceeded")
        body = response.read(length)
        if len(body) != length:
            raise TransportDenied("Incomplete response body")
        return ReadResponse(response.status, body)
    except TransportDenied:
        raise
    except (OSError, ValueError, http.client.HTTPException):
        raise TransportDenied("HTTPS transport failed") from None
    finally:
        if connection is not None:
            connection.close()
