"""Bounded deterministic static link discovery. Not a general SPA explorer.

Requires the caller to install the trusted bridge on a JS-disabled context in
an OS-isolated browser. Only exact approved paths leave the DOM inspection.
No raw HTML, link text, attributes, screenshots or business assertions in result.
"""
from collections import deque
from dataclasses import dataclass
import time
from typing import Literal

from .target_scope import ProposedReadScope

LINK_LIMIT = 1000
_LINKS = """({origin, paths, limit}) => {
    const allowed = new Set(paths);
    const found = new Set();
    const links = document.links;
    const count = links.length;
    for (let i = 0; i < Math.min(count, limit); i++) {
        const node = links[i];
        if (node.tagName !== 'A') continue;
        const raw = node.getAttribute('href');
        if (typeof raw !== 'string' || raw.length > 1024) continue;
        const path = raw.startsWith(origin + '/') ? raw.slice(origin.length) : raw;
        if (allowed.has(path)) found.add(path);
    }
    return {paths: Array.from(found).sort(), truncated: count > limit};
}"""


@dataclass(frozen=True, slots=True)
class StaticState:
    path: str
    http_status: int | None
    outcome: Literal["observed", "unavailable"]
    links_truncated: bool = False


@dataclass(frozen=True, slots=True)
class StaticExploration:
    states: tuple[StaticState, ...]
    observed_links: tuple[tuple[str, str], ...]
    stop_reason: Literal["frontier_exhausted", "page_limit", "deadline"]


def _links(page, scope):
    result = page.evaluate(_LINKS, {"origin": scope.origin, "paths": sorted(scope.paths), "limit": LINK_LIMIT})
    if type(result) is not dict or set(result) != {"paths", "truncated"}:
        raise ValueError("Invalid link observation")
    paths = result["paths"]
    if (type(paths) is not list or len(paths) > len(scope.paths)
            or any(type(p) is not str or p not in scope.paths for p in paths)
            or paths != sorted(set(paths)) or type(result["truncated"]) is not bool):
        raise ValueError("Invalid link observation")
    return paths, result["truncated"]


def explore_static(page, scope: ProposedReadScope, *, start_path: str, max_pages: int, seconds: int) -> StaticExploration:
    """Follow only discovered, exact allowlisted links in deterministic BFS order.

    Edges are observed links, not verified clicks. HTTP statuses are observations,
    not confirmed defects. The local deadline bounds new navigation attempts;
    the caller must supervise the whole browser process for a hard stop.
    """
    if (type(scope) is not ProposedReadScope or type(start_path) is not str or start_path not in scope.paths
            or type(max_pages) is not int or not 1 <= max_pages <= 100
            or type(seconds) is not int or not 1 <= seconds <= 45):
        raise ValueError("Invalid static exploration budget or start")
    deadline = time.monotonic() + seconds
    queue = deque([start_path])
    seen = {start_path}
    states, edges = [], []
    reason = "frontier_exhausted"
    while queue:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            reason = "deadline"
            break
        if len(states) >= max_pages:
            reason = "page_limit"
            break
        path = queue.popleft()
        url = scope.origin + path
        try:
            response = page.goto(url, wait_until="domcontentloaded", timeout=max(1, min(5000, int(remaining*1000))))
            if response is None or page.url != url or type(response.status) is not int or response.status not in (200, 404, 500):
                raise ValueError("Unverified document")
            if time.monotonic() >= deadline:
                raise TimeoutError("Observation deadline")
            links, truncated = _links(page, scope)
            if time.monotonic() >= deadline:
                raise TimeoutError("Observation deadline")
        except Exception:
            states.append(StaticState(path, None, "unavailable"))
            if time.monotonic() >= deadline:
                reason = "deadline"
                break
            continue
        states.append(StaticState(path, response.status, "observed", truncated))
        for link in links:
            edges.append((path, link))
            if link not in seen:
                seen.add(link)
                queue.append(link)
    return StaticExploration(tuple(states), tuple(edges), reason)
