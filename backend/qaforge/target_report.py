"""Strict minimized static exploration envelope; never a finding or coverage claim."""
from collections import deque
from hashlib import sha256
import json

MAX_REPORT_BYTES = 1024 * 1024
VERSION = "static-observations-v1"


def normalize_report(payload, *, paths, start_path, max_pages, requests_used):
    """Validate the bounded BFS prefix against trusted launch/ledger metadata.

    Structural validity is not proof of authenticity: the trusted supervisor
    must collect the result from its own isolated browser after successful exit.
    No arbitrary attributes, raw content or claimed findings survive ingestion.
    """
    def reject():
        raise ValueError("Invalid static observation report")

    if (type(paths) is not tuple or not 1 <= len(paths) <= 100
            or type(start_path) is not str or start_path not in paths
            or type(max_pages) is not int or not 1 <= max_pages <= 100
            or type(requests_used) is not int or not 0 <= requests_used <= 100
            or type(payload) is not dict or set(payload) != {"states", "observed_links", "stop_reason"}):
        reject()
    states, edges, reason = (payload[k] for k in ("states", "observed_links", "stop_reason"))
    if (type(states) is not list or len(states) > max_pages or type(edges) is not list
            or len(edges) > len(paths)**2 or type(reason) is not str
            or reason not in ("frontier_exhausted", "page_limit", "deadline")):
        reject()
    allowed = set(paths)
    observed = {}
    for state in states:
        if type(state) is not dict or set(state) != {"path", "http_status", "outcome", "links_truncated"}:
            reject()
        path, status, outcome, truncated = (state[k] for k in ("path", "http_status", "outcome", "links_truncated"))
        if (type(path) is not str or path not in allowed or path in observed
                or type(outcome) is not str or type(truncated) is not bool):
            reject()
        if outcome == "observed":
            if type(status) is not int or status not in (200, 404, 500):
                reject()
        elif outcome != "unavailable" or status is not None or truncated:
            reject()
        observed[path] = state
    if sum(s["outcome"] == "observed" for s in states) > requests_used:
        reject()
    links = {path: [] for path in observed}
    for edge in edges:
        if (type(edge) is not list or len(edge) != 2 or any(type(p) is not str for p in edge)
                or edge[0] not in observed or observed[edge[0]]["outcome"] != "observed"
                or edge[1] not in allowed):
            reject()
        links[edge[0]].append(edge[1])
    if any(v != sorted(set(v)) for v in links.values()):
        reject()
    if edges != [[p, q] for p in observed for q in links[p]]:
        reject()
    queue, seen = deque([start_path]), {start_path}
    for path in observed:
        if not queue or queue.popleft() != path:
            reject()
        for dest in links[path]:
            if dest not in seen:
                seen.add(dest)
                queue.append(dest)
    if ((reason == "frontier_exhausted" and queue)
            or (reason == "page_limit" and (not queue or len(states) != max_pages))):
        reject()
    return {"version": VERSION, "states": [dict(s) for s in states],
            "observed_links": [list(e) for e in edges], "stop_reason": reason,
            "requests_used": requests_used, "observed_count": sum(s["outcome"] == "observed" for s in states),
            "unavailable_count": sum(s["outcome"] == "unavailable" for s in states),
            "classification": "observations_only"}


def report_digest(report):
    raw = json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")
    if len(raw) > MAX_REPORT_BYTES:
        raise ValueError("Static observation report too large")
    return sha256(raw).hexdigest()
