"""Bounded fixture intelligence; logical identity never grants execution permission."""
from __future__ import annotations

import hashlib
import json
from typing import Any

WINDOW_LIMIT = 50
SCHEMA = "fixture-insights-v1"


def _key(*parts: Any) -> str:
    raw = json.dumps(parts, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(raw.encode()).hexdigest()


def build_insights(project_id: str, environment_id: str | None, rows: list[dict]) -> dict:
    """Rows are validated persisted full reports, newest first, at most limit + 1.

    Return observations, not an inferred current application state. A clean run
    cannot close a historical finding. Graph edges retain their actual source runs.
    """
    if len(rows) > WINDOW_LIMIT + 1:
        raise ValueError("Insights window exceeded")
    states: dict[str, dict] = {}
    transitions: dict[str, dict] = {}
    findings: dict[str, dict] = {}
    truncated = len(rows) > WINDOW_LIMIT
    for row in rows:
        if str(row["project_id"]) != project_id or (
            environment_id is not None and str(row["environment_id"]) != environment_id
        ):
            raise ValueError("Report outside requested insights scope")
    for row in rows[:WINDOW_LIMIT]:
        worker = row["report"]["worker"]
        occurrence = {
            "run_id": str(row["id"]), "environment_id": str(row["environment_id"]),
            "imported_at": row["imported_at"],
        }
        state_keys = {}
        for state in worker["states"]:
            logical = _key(SCHEMA, project_id, "state", state["url"], state.get("semantic"))
            state_keys[state["id"]] = logical
            item = states.setdefault(logical, {
                "id": logical, "url": state["url"], "heading": state["heading"],
                "semantic": state.get("semantic"), "observations": [],
            })
            item["observations"].append({**occurrence, "state_id": state["id"],
                                         "http_status": state["status"], "signals": sorted(state["signals"])})
        for edge in worker["transitions"]:
            source, target = state_keys[edge["from"]], state_keys[edge["to"]]
            key = _key(SCHEMA, project_id, "transition", source, target, edge["kind"], edge.get("action"))
            item = transitions.setdefault(key, {
                "id": key, "from": source, "to": target, "kind": edge["kind"],
                "action": edge.get("action"), "observations": [],
            })
            # A run can observe the same logical edge via more than one path.
            if not any(o["run_id"] == occurrence["run_id"] for o in item["observations"]):
                item["observations"].append(occurrence.copy())
        for finding in worker["findings"]:
            if finding["classification"] != "confirmed":
                continue
            actual = sorted(set(finding["actual"]))
            key = _key(SCHEMA, project_id, "navigation", finding["oracle"], finding["url"],
                       finding["http_status"], actual)
            item = findings.setdefault(key, {
                "id": key, "kind": "navigation", "oracle": finding["oracle"],
                "url": finding["url"], "actual": actual, "http_status": finding["http_status"],
                "occurrences": [],
            })
            item["occurrences"].append({**occurrence, "source_id": finding["state_id"]})
        suite = worker.get("form_suite")
        if suite:
            for case in suite["cases"]:
                if case["classification"] != "confirmed":
                    continue
                key = _key(SCHEMA, project_id, "form", suite["contract"], case["id"],
                           case["expected"], case["observed"])
                item = findings.setdefault(key, {
                    "id": key, "kind": "form", "oracle": suite["contract"], "case_id": case["id"],
                    "expected_status": case["expected"], "http_status": case["observed"], "occurrences": [],
                })
                item["occurrences"].append({**occurrence, "source_id": case["id"]})
    return {
        "schema": SCHEMA, "project_id": project_id, "environment_id": environment_id,
        "window_limit": WINDOW_LIMIT, "reports_included": min(len(rows), WINDOW_LIMIT),
        "truncated": truncated, "states": list(states.values()),
        "transitions": list(transitions.values()), "findings": list(findings.values()),
    }
