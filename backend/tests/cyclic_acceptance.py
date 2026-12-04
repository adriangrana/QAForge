"""Test-only larger HTTP fixture; not a new persisted project scope.

The actual navigation runner, independent proxy, observation policy and activity
validation execute unchanged. Only pytest's fixed synthetic page/heading tables
are extended for this gate, and restored afterwards.
"""
import json
import socket
import time

import pytest

from qaforge import http_fixture, observation_policy
from qaforge.http_demo import run_http_demo
from qaforge.frontier import validate_worker_frontier
from isolated_acceptance import assert_browser_gone, observe_browser

ORIGIN = http_fixture.ORIGIN
NODES = tuple(f"/cycle-{i:02d}" for i in range(8))
ADJACENCY = {
    "/": ("/broken", "/catalog", "/status", *NODES[::2]),
    "/catalog": ("/", "/status"),
    "/status": ("/",),
    "/broken": ("/",),
    **{node: ("/", NODES[(index + 1) % len(NODES)])
       for index, node in enumerate(NODES)},
}
EXPECTED_EDGES = {(ORIGIN + source, ORIGIN + target)
                  for source, links in ADJACENCY.items() for target in links}


@pytest.fixture
def cyclic_pages(monkeypatch):
    assert set(name for _, name in socket.if_nameindex()) == {"lo"}
    assert len(ADJACENCY) == 12 and len(EXPECTED_EDGES) == 27
    # Retain the original four pages and their original defects, semantic
    # control and forbidden link. Add a ring with alternate entry points.
    root = http_fixture.PAGES["/"]
    root += "".join(f'<a href="{node}">Cycle entry</a>' for node in NODES[::2])
    monkeypatch.setitem(http_fixture.PAGES, "/", root)
    for index, node in enumerate(NODES):
        heading = f"Cycle {index:02d}"
        body = f"<h1>{heading}</h1>" + "".join(
            f'<a href="{target}">Next</a>' for target in ADJACENCY[node])
        monkeypatch.setitem(http_fixture.PAGES, node, body)
        monkeypatch.setitem(observation_policy.HEADINGS, ORIGIN + node, heading)


def run(cyclic_pages, *, defective, **limits):
    events = []
    started = time.monotonic()
    with observe_browser() as (seen, _):
        result = run_http_demo(defective=defective, activity_sink=events.append,
                               max_actions=limits.get("max_actions", 100),
                               max_states=limits.get("max_states", 20),
                               max_requests=limits.get("max_requests", 100))
    assert_browser_gone(seen)
    assert events and events[-1]["kind"] == "run_finished"
    assert events[-1]["status"] == result["status"]
    assert [event["sequence"] for event in events] == list(range(1, len(events) + 1))
    assert sum(e["kind"] in {"navigation_started", "semantic_action_started"} for e in events) == result["actions"]
    print("Cyclic fixture: " + json.dumps({
        "mode": "defective" if defective else "clean", "status": result["status"],
        "limits": limits, "elapsed_seconds": round(time.monotonic() - started, 3),
        "states": len(result["states"]), "transitions": len(result["transitions"]),
        "actions": result["actions"], "requests": result["requests"],
        "pending": len(result["frontier"]["pending"]),
    }, sort_keys=True))
    return result, events


def verify_graph(result):
    states = result["states"]
    by_id = {s["id"]: s for s in states}
    assert len(by_id) == len(states)
    ordinary = [s for s in states if "semantic" not in s]
    assert len({s["url"] for s in ordinary}) == len(ordinary)
    assert all(s["url"].removeprefix(ORIGIN) in ADJACENCY for s in ordinary)
    assert all(s["status"] in {200, 404} for s in ordinary)
    assert len([s for s in states if "semantic" in s]) <= 1

    def path_edges(path):
        prior = ORIGIN + "/"
        for target in path:
            pair = (prior, target)
            assert pair in EXPECTED_EDGES
            yield pair
            prior = target

    for state in ordinary:
        path = state["path"]
        assert (path[-1] if path else ORIGIN + "/") == state["url"]
        list(path_edges(path))
        observed_links = set(state["links"]) - {http_fixture.TRAP}
        assert observed_links == {ORIGIN + link for link in ADJACENCY[state["url"].removeprefix(ORIGIN)]}

    verified = set()
    for edge in result["transitions"]:
        source, target = by_id[edge["from"]], by_id[edge["to"]]
        if edge["kind"] == "verified_semantic_click":
            assert source["url"] == target["url"] == ORIGIN + "/catalog"
            assert "semantic" not in source and "semantic" in target
            continue
        assert edge["kind"] == "verified_click"
        pair = (source["url"], target["url"])
        assert pair in EXPECTED_EDGES and pair not in verified
        verified.add(pair)
        assert list(path_edges(edge["path"]))[-1] == pair
        assert edge["path"] == source["path"] + [target["url"]]

    frontier = result["frontier"]
    assert frontier["states_observed"] == len(states)
    assert frontier["transitions_verified"] == len(result["transitions"])
    pending = set()
    for task in frontier["pending"]:
        assert task["kind"] == "navigation"
        pair = list(path_edges(task["path"]))[-1]
        assert pair not in pending and pair not in verified
        pending.add(pair)
    # Every discovered ordinary state schedules each outgoing edge exactly
    # once. Pending work may point back to an already visited state.
    discovered = {s["url"] for s in ordinary}
    assert verified | pending == {edge for edge in EXPECTED_EDGES if edge[0] in discovered}
    assert frontier["navigation_complete"] == (not pending and not frontier["dialog_pending"])
    return verified


@pytest.mark.parametrize("defective", [False, True])
def test_larger_cyclic_graph(cyclic_pages, defective):
    result, events = run(cyclic_pages, defective=defective)
    assert result["status"] == "completed", result
    assert len(result["states"]) == 13
    assert len(result["transitions"]) == 28
    assert verify_graph(result) == EXPECTED_EDGES
    assert result["frontier"]["navigation_complete"]
    # Independent cost calculation for this fixed graph:
    # root 1; seven root edges 14; four base edges 12;
    # eight depth-1 ring edges 24; eight depth-2 ring edges 32;
    # modal 1. Defect reproductions add eight actual navigations.
    assert result["actions"] == (92 if defective else 84)
    assert result["requests"] == result["actions"] - 1
    assert result["transport_audit"]["accepted"] == result["requests"]
    assert result["transport_audit"]["denied"] == result["transport_audit"]["budget_denied"] == 0
    assert result["denials"] == [{"source": "action", "reason": "outside fixture allowlist"}]
    assert len(result["findings"]) == (2 if defective else 0)
    assert all(f["classification"] == "confirmed" and len(f["replay_details"]) == 2
               and all(r["matches"] for r in f["replay_details"]) for f in result["findings"])
    if defective:
        assert {tuple(f["actual"]) for f in result["findings"]} == {
            ("HTTP 404",), ("Fixture status initialization failed",)}
    else:
        repeated, repeated_events = run(cyclic_pages, defective=False)
        assert repeated == result
        assert repeated_events == events
    # This gate intentionally does not import the expanded graph into the
    # current five-state M1 persistence schema or export new target scopes.
    with pytest.raises(ValueError):
        validate_worker_frontier(result, completed=True)


@pytest.mark.parametrize("limit,value", [("max_actions", 40), ("max_states", 6), ("max_requests", 25)])
def test_larger_cycle_stops_at_budget(cyclic_pages, limit, value):
    result, events = run(cyclic_pages, defective=False, **{limit: value})
    assert result["status"] == "budget_exhausted", result
    assert verify_graph(result) < EXPECTED_EDGES
    assert result["frontier"]["pending"]
    assert not result["frontier"]["navigation_complete"]
    assert not result["findings"]
    assert not any(e["status"] == "completed" for e in events)
    observed = {"max_actions": result["actions"], "max_states": len(result["states"]),
                "max_requests": result["requests"]}
    assert observed[limit] == value
    assert observed["max_actions"] <= 100
    assert observed["max_states"] <= 20
    assert observed["max_requests"] <= 100
