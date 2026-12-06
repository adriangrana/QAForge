"""Offline status assertions against a trusted, manifest-bound observation.

This is not a live API executor or OpenAPI response-schema validation. The
static transport admits only HTML documents with statuses 200, 404 and 500.
"""
from hashlib import sha256
import re

from .openapi_preview import preview_contract
from .target_comparison import _checked
from .target_scope import ProposedReadScope


class EvidenceConflict(ValueError):
    pass


def check_status_contract(row, raw):
    try:
        manifest = row["launch_manifest_sha256"]
        if type(manifest) is not str or not re.fullmatch(r"[a-f0-9]{64}", manifest):
            raise ValueError("Manifest-bound evidence required")
        report = _checked(row)
        scope = ProposedReadScope(row["origin"], tuple(row["paths"]))
    except (ValueError, KeyError, TypeError):
        raise EvidenceConflict("Ineligible controlled observation evidence") from None
    preview = preview_contract(raw, scope)
    observed = {state["path"]: state for state in report["states"]}
    rows = []
    counts = dict.fromkeys(("declared", "undeclared", "unverified"), 0)
    for operation in preview["eligible"]:
        state = observed.get(operation["path"])
        status = state["http_status"] if state and state["outcome"] == "observed" else None
        outcome = ("unverified" if status is None else
                   "declared" if status in operation["declared_statuses"] else "undeclared")
        counts[outcome] += 1
        rows.append({**operation, "observed_status": status, "outcome": outcome,
                     "evidence_state": state["outcome"] if state else "not_visited"})
    return {"schema": "openapi-observed-status-v1", "classification": "status_assertions_only",
            "source_kind": "controlled_fixture", "execution_enabled": False, "persisted": False,
            "project_id": str(row["project_id"]), "environment_id": str(row["environment_id"]),
            "session_id": str(row["session_id"]), "target_id": str(row["target_id"]),
            "origin": scope.origin, "policy_sha256": row["policy_sha256"],
            "report_sha256": row["report_sha256"], "launch_manifest_sha256": manifest,
            "contract_sha256": sha256(raw).hexdigest(),
            "counts": counts, "items": rows, "skipped": preview["skipped"],
            "all_eligible_observed": bool(rows) and counts["unverified"] == 0}
