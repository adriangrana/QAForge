"""Immutable M1 project scope; external targets are intentionally unsupported."""
from uuid import UUID

from .http_fixture import ORIGIN, PAGES
from .form_contract import FORM_SCOPE, FORM_ROUTE

DEFAULT_PROJECT = UUID("00000000-0000-4000-8000-000000000001")
SCOPE_VERSION = "http-demo-v1"


SCOPES = {SCOPE_VERSION, FORM_SCOPE}


def scope(version=SCOPE_VERSION):
    if version not in SCOPES:
        raise ValueError("Unsupported fixture scope")
    return {"version": version, "origin": ORIGIN,
            "routes": sorted(PAGES), "methods": ["GET", "POST"] if version == FORM_SCOPE else ["GET"],
            "write_routes": [FORM_ROUTE] if version == FORM_SCOPE else [],
            "external_targets": False}
