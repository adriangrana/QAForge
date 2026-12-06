"""Inactive, private control-plane to HTTPS connector protocol.

One fresh connector per durable session, with a separate private Unix socket.
The browser must never mount this socket. The trusted launcher owns the plan,
peer isolation, kernel egress, deadline and connector lifetime. No DB or DNS
access here. Plan hashes bind configuration; they are not authentication tokens.
"""
from dataclasses import dataclass
from hashlib import sha256
from ipaddress import IPv4Address
import json
import math
import re
import socket
import struct
from threading import Lock
from uuid import UUID

from .target_bridge import BridgeDenied, Document, MAX_HTML, _read, _remaining, _write
from .target_scope import ProposedReadScope, validate_ipv4_answers
from .api_json_contract import MAX_BYTES as MAX_JSON_BYTES

_HEADER = struct.Struct("!32sH4sH")
_RESULT = struct.Struct("!HI")
MAX_PATH = 512


class ConnectorDenied(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ConnectorPlan:
    session_id: UUID
    egress_sha256: str
    scope: ProposedReadScope
    addresses: tuple[str, ...]
    max_requests: int
    json_binding_sha256: str | None = None

    def __post_init__(self):
        if (type(self.session_id) is not UUID or not self.session_id.int
                or type(self.egress_sha256) is not str
                or not re.fullmatch(r"[0-9a-f]{64}", self.egress_sha256)
                or type(self.scope) is not ProposedReadScope
                or type(self.max_requests) is not int or not 1 <= self.max_requests <= 100):
            raise ConnectorDenied("Invalid connector plan")
        if self.json_binding_sha256 is not None and (
                type(self.json_binding_sha256) is not str
                or not re.fullmatch(r"[a-f0-9]{64}", self.json_binding_sha256)):
            raise ConnectorDenied("Invalid JSON connector binding")
        object.__setattr__(self, "addresses", validate_ipv4_answers(self.addresses))

    @property
    def digest(self):
        payload = {"version": "connector-v1", "session": str(self.session_id),
                   "egress": self.egress_sha256, "origin": self.scope.origin,
                   "paths": sorted(self.scope.paths), "addresses": self.addresses,
                   "max_requests": self.max_requests}
        if self.json_binding_sha256 is not None:
            payload["version"] = "connector-json-v1"
            payload["json_binding_sha256"] = self.json_binding_sha256
        return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii")).digest()

    def check(self, ordinal, address, path):
        if (type(ordinal) is not int or not 1 <= ordinal <= self.max_requests
                or type(address) is not str or address not in self.addresses
                or type(path) is not str or path not in self.scope.paths):
            raise ConnectorDenied("Connector request outside plan")


def _deadline(deadline):
    if type(deadline) not in (int, float) or not math.isfinite(deadline):
        raise ConnectorDenied("Invalid connector deadline")
    _remaining(deadline)


def _https(hostname, address, path):
    # Lazy import: protocol has no dependency on the database/resolver.
    from .target_gateway import PinnedRequest
    from .target_transport import _read_pinned
    response = _read_pinned(PinnedRequest(hostname, address, path), require_html=True)
    return Document(response.status, response.body)


@dataclass(frozen=True, slots=True)
class JsonDocument:
    """Bounded raw bytes, released only to the trusted assertion process."""
    status: int
    body: bytes

    def __post_init__(self):
        if (type(self.status) is not int or not 200 <= self.status < 600
                or 300 <= self.status < 400 or type(self.body) is not bytes
                or len(self.body) > MAX_JSON_BYTES):
            raise ConnectorDenied("Invalid JSON document")


def _https_json(hostname, address, path):
    from .target_gateway import PinnedRequest
    from .target_transport import _read_pinned
    response = _read_pinned(PinnedRequest(hostname, address, path), require_json=True)
    return JsonDocument(response.status, response.body)


class Connector:
    """One process-local ordered attempt stream. Never restart within a session.

    A gap is valid: durable reservations may fail before reaching this socket.
    Once admitted here, even a failed transport consumes the ordinal. The DB
    remains authoritative for authorization. No reusable permission is issued.
    """
    def __init__(self, plan, *, deadline, fetch=None):
        if type(plan) is not ConnectorPlan or (fetch is not None and not callable(fetch)):
            raise ConnectorDenied("Invalid connector configuration")
        _deadline(deadline)
        self._plan = plan
        self._deadline = deadline
        self._fetch = fetch if fetch is not None else (
            _https_json if plan.json_binding_sha256 is not None else _https)
        self._last = 0
        self._lock = Lock()

    def serve(self, sock):
        try:
            digest, ordinal, raw_address, size = _HEADER.unpack(_read(sock, _HEADER.size, self._deadline))
            if digest != self._plan.digest or not 1 <= size <= MAX_PATH:
                raise ConnectorDenied("Invalid connector frame")
            address = str(IPv4Address(raw_address))
            path = _read(sock, size, self._deadline).decode("ascii")
            sock.settimeout(_remaining(self._deadline))
            if sock.recv(1):
                raise ConnectorDenied("Trailing connector data")
            self._plan.check(ordinal, address, path)
            with self._lock:
                _deadline(self._deadline)
                if ordinal <= self._last:
                    raise ConnectorDenied("Connector attempt already spent")
                self._last = ordinal
                doc = self._fetch(self._plan.scope.origin[8:], address, path)
                if self._plan.json_binding_sha256 is None and type(doc) is Document:
                    body = doc.html
                elif self._plan.json_binding_sha256 is not None and type(doc) is JsonDocument:
                    body = doc.body
                else:
                    raise ConnectorDenied("Invalid connector response profile")
                _write(sock, _RESULT.pack(doc.status, len(body)) + body, self._deadline)
        except Exception:
            try:
                _write(sock, _RESULT.pack(0, 0), self._deadline)
            except (OSError, BridgeDenied):
                pass


def request_pinned(socket_path, plan, ordinal, address, path, *, deadline):
    """Trusted control-plane client. No caller-supplied hostname or method on wire."""
    if type(plan) is not ConnectorPlan:
        raise ConnectorDenied("Invalid connector plan")
    plan.check(ordinal, address, path)
    raw_path = path.encode("ascii")
    try:
        _deadline(deadline)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(_remaining(deadline))
            sock.connect(socket_path)
            _write(sock, _HEADER.pack(plan.digest, ordinal, IPv4Address(address).packed, len(raw_path)) + raw_path, deadline)
            sock.shutdown(socket.SHUT_WR)
            status, size = _RESULT.unpack(_read(sock, _RESULT.size, deadline))
            if plan.json_binding_sha256 is None:
                if status not in (200, 404, 500) or size > MAX_HTML:
                    raise ConnectorDenied("Connector request denied")
            elif not 200 <= status < 600 or 300 <= status < 400 or size > MAX_JSON_BYTES:
                raise ConnectorDenied("JSON connector request denied")
            body = _read(sock, size, deadline)
            sock.settimeout(_remaining(deadline))
            if sock.recv(1):
                raise ConnectorDenied("Trailing connector response")
            return Document(status, body) if plan.json_binding_sha256 is None else JsonDocument(status, body)
    except (OSError, BridgeDenied):
        raise ConnectorDenied("Connector unavailable") from None
