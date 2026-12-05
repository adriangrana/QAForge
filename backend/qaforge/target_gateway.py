"""Prototype of a trusted one-run admission boundary; no sockets or DNS built in.

The resolver and dispatcher must run in a trusted process, not in the browser.
Do not expose this object to untrusted callers or use it to enable external runs.
"""
from dataclasses import dataclass
from threading import Lock
from typing import Callable
from datetime import datetime

from .target_authorization import ReadApproval, ReadPolicy, permits
from .target_scope import validate_ipv4_answers


class AdmissionDenied(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class PinnedRequest:
    hostname: str
    address: str
    path: str
    port: int = 443
    method: str = "GET"


class ReadAdmission:
    """In-memory attempt cap for one trusted session, not a durable lease.

    Resolver accepts a canonical hostname and returns the complete supported
    IPv4 answer set. Transport must use the chosen numeric address, verify TLS
    with hostname, and never redirect, retry or re-resolve. Revocation/clock
    callbacks are trusted; failures deny. No request or response body retained.
    """

    def __init__(self, policy: ReadPolicy, approval: ReadApproval | None, *,
                 clock: Callable[[], datetime], revoked: Callable[[], bool],
                 resolve: Callable[[str], tuple[str, ...]]):
        self._policy = policy
        self._approval = approval
        self._clock = clock
        self._revoked = revoked
        self._resolve = resolve
        self._used = 0
        self._lock = Lock()

    @property
    def attempts(self) -> int:
        with self._lock:
            return self._used

    def _allowed(self, url: str, method: str, used: int) -> bool:
        try:
            return permits(self._approval, self._policy, url, method, now=self._clock(),
                           revoked=self._revoked(), requests_used=used)
        except Exception:
            return False

    def reserve(self, url: str, method: str) -> PinnedRequest:
        # Serial admission prevents concurrent calls from spending the same slot.
        # It is deliberately not a cross-process or restart-safe quota.
        with self._lock:
            used = self._used
            if not self._allowed(url, method, used):
                raise AdmissionDenied("Request not authorized")
            self._used += 1
            host = self._policy.scope.origin[8:]
            try:
                answers = validate_ipv4_answers(self._resolve(host))
            except Exception:
                # Even a failed resolution consumes the reserved attempt.
                raise AdmissionDenied("Destination resolution rejected") from None
            if not self._allowed(url, method, used):
                raise AdmissionDenied("Authorization no longer valid")
            return PinnedRequest(host, answers[0], url[len(self._policy.scope.origin):])
