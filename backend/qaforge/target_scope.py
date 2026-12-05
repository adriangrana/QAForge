"""Pure preflight for a proposed external read-only scope; never enables egress.

Only canonical HTTPS DNS origins, exact ASCII paths and GET are supported.
Actual authorization, DNS resolution, pinned dialing and TLS enforcement belong
at a separate network boundary. A matching policy is not permission to connect.
"""
from __future__ import annotations

from dataclasses import dataclass
from ipaddress import IPv4Address
import re
from urllib.parse import urlsplit

_HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_PATH = re.compile(r"/(?:[A-Za-z0-9._~-]+/)*[A-Za-z0-9._~-]*")
MAX_PATHS = 100


def canonical_origin(origin: str) -> str:
    if not isinstance(origin, str) or not origin.isascii() or len(origin) > 261:
        raise ValueError("Invalid target origin")
    if not origin.startswith("https://"):
        raise ValueError("HTTPS origin required")
    host = origin[8:]
    labels = host.split(".")
    if (len(host) > 253 or len(labels) < 2 or not all(_HOST.fullmatch(s) for s in labels)
            or not re.fullmatch(r"[a-z][a-z0-9-]*[a-z0-9]|[a-z]", labels[-1])
            or labels[-1] in {"localhost", "local", "internal", "invalid", "test", "onion"}
            or any(s.startswith("xn--") for s in labels)):
        raise ValueError("Canonical public DNS hostname required")
    return origin


def canonical_path(path: str) -> str:
    if (not isinstance(path, str) or len(path) > 512 or not _PATH.fullmatch(path)
            or any(part in {".", ".."} for part in path.split("/"))):
        raise ValueError("Canonical exact path required")
    return path


@dataclass(frozen=True, slots=True)
class ProposedReadScope:
    origin: str
    paths: tuple[str, ...]

    def __post_init__(self) -> None:
        canonical_origin(self.origin)
        if (type(self.paths) is not tuple or not 1 <= len(self.paths) <= MAX_PATHS
                or any(canonical_path(p) != p for p in self.paths)
                or len(set(self.paths)) != len(self.paths)):
            raise ValueError("Invalid exact path allowlist")

    def matches(self, url: str, method: str) -> bool:
        if method != "GET" or not isinstance(url, str) or len(url) > 1024 or not url.isascii():
            return False
        try:
            parsed = urlsplit(url)
            origin = canonical_origin("https://" + parsed.netloc)
            path = canonical_path(parsed.path)
        except (ValueError, TypeError):
            return False
        # Exact reconstruction rejects parser normalization, queries/fragments
        # (even empty), controls, backslashes, explicit ports and userinfo.
        return origin == self.origin and url == origin + path and path in self.paths


def validate_ipv4_answers(answers: tuple[str, ...]) -> tuple[str, ...]:
    """Reject the entire supplied DNS answer set if any address is unsafe.

    No DNS lookup or connection occurs here. The future egress adapter must
    dial an approved address without resolving again and verify TLS hostname.
    IPv6 is intentionally unsupported until its egress policy is implemented.
    """
    if type(answers) is not tuple or not 1 <= len(answers) <= 16:
        raise ValueError("Invalid DNS answer set")
    result = set()
    for value in answers:
        if type(value) is not str:
            raise ValueError("Invalid DNS answer")
        address = IPv4Address(value)
        if (str(address) != value or not address.is_global or address.is_multicast
                or address.is_reserved or address.is_loopback or address.is_link_local):
            raise ValueError("Non-public DNS answer")
        result.add(value)
    return tuple(sorted(result))
