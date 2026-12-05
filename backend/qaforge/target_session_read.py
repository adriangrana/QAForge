"""Trusted admission/transport composition, inactive in API and browser runtime.

Only the trusted gateway may supply its ledger, resolver and transport. No
browser-supplied ordinals, DNS answers, callbacks, headers or credentials.
"""
from urllib.parse import urlsplit

from .target_gateway import AdmissionDenied, PinnedRequest
from .target_scope import canonical_origin, canonical_path, validate_ipv4_answers
from .target_session import SessionIntent
from .target_transport import MAX_BODY_BYTES, ReadResponse, _read_pinned


def read_durable(intent: SessionIntent, url: str, *, reserve, still_valid, resolve,
                 transport=_read_pinned, reserved_transport=None) -> ReadResponse:
    """Reserve once, pin once, check liveness before dial and before release.

    Each callback is trusted. The ledger must commit before reserve returns.
    A separate connector can receive the actual committed ordinal through
    reserved_transport; there is never a fallback to direct transport.
    Failed resolution, transport or liveness consumes the slot. No retries.
    A liveness check cannot undo an already dispatched GET; independent egress,
    cancellation and whole-operation deadlines remain external requirements.
    """
    try:
        if type(intent) is not SessionIntent or type(url) is not str or len(url) > 1024:
            raise ValueError("Invalid request")
        parsed = urlsplit(url)
        origin = canonical_origin("https://" + parsed.netloc)
        path = canonical_path(parsed.path)
        if url != origin + path:
            raise ValueError("Invalid request")
        ordinal = reserve(intent, url, "GET")
        if type(ordinal) is not int or not 1 <= ordinal <= intent.max_requests:
            raise ValueError("Invalid reservation")
    except Exception:
        raise AdmissionDenied("Durable request denied") from None
    try:
        hostname = origin[8:]
        answers = validate_ipv4_answers(resolve(hostname))
        if still_valid(intent, ordinal, url, "GET") is not True:
            raise ValueError("Reservation no longer valid")
        request = PinnedRequest(hostname, answers[0], path)
        response = (transport(request) if reserved_transport is None
                    else reserved_transport(ordinal, request))
        if (type(response) is not ReadResponse or type(response.status) is not int
                or not 200 <= response.status < 600 or 300 <= response.status < 400
                or type(response.body) is not bytes or len(response.body) > MAX_BODY_BYTES
                or still_valid(intent, ordinal, url, "GET") is not True):
            raise ValueError("Response rejected")
        return response
    except Exception:
        raise AdmissionDenied("Durable read rejected") from None
