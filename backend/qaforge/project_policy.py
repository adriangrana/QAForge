"""Immutable M1 project scope; external targets are intentionally unsupported."""
from uuid import UUID

from .http_fixture import ORIGIN, PAGES

DEFAULT_PROJECT = UUID("00000000-0000-4000-8000-000000000001")
SCOPE_VERSION = "http-demo-v1"


def scope():
    return {"version": SCOPE_VERSION, "origin": ORIGIN,
            "routes": sorted(PAGES), "methods": ["GET"],
            "external_targets": False}
