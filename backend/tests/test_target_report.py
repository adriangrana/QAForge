from copy import deepcopy
import pytest
from qaforge.target_report import normalize_report, report_digest

PATHS = ("/", "/a", "/b", "/unused")
PAYLOAD = {"states": [{"path": "/", "http_status": 200, "outcome": "observed", "links_truncated": False},
                      {"path": "/a", "http_status": 404, "outcome": "observed", "links_truncated": False}],
           "observed_links": [["/", "/a"]], "stop_reason": "frontier_exhausted"}


def run(payload=None, **kw):
    return normalize_report(deepcopy(PAYLOAD) if payload is None else payload,
                            **{"paths": PATHS, "start_path": "/", "max_pages": 2, "requests_used": 2, **kw})


def test_observations_not_findings():
    report = run()
    assert report["classification"] == "observations_only"
    assert report["observed_count"] == 2 and report["unavailable_count"] == 0
    assert report["states"][1]["http_status"] == 404
    assert report_digest(report) == report_digest(dict(reversed(list(report.items()))))


@pytest.mark.parametrize("patch", [{"findings": []}, {"stop_reason": "complete"}, {"states": []},
                                  {"observed_links": []}, {"observed_links": [["/", "/outside"]]},
                                  {"observed_links": [["/", "/a"], ["/", "/a"]]},
                                  {"observed_links": [["/a", "/a"], ["/", "/a"]]},
                                  {"observed_links": [["/", "/b"], ["/", "/a"]]}])
def test_bad_payload(patch):
    with pytest.raises(ValueError):
        run({**deepcopy(PAYLOAD), **patch})


@pytest.mark.parametrize("patch", [{"html": "private"}, {"path": "/b"}, {"path": "/"},
                                  {"http_status": True}, {"http_status": 302}, {"outcome": "confirmed"},
                                  {"links_truncated": 1}, {"outcome": "unavailable"}])
def test_bad_state(patch):
    payload = deepcopy(PAYLOAD)
    payload["states"][1].update(patch)
    with pytest.raises(ValueError):
        run(payload)


def test_budget_and_bfs():
    with pytest.raises(ValueError):
        run(requests_used=1)
    with pytest.raises(ValueError):
        run(max_pages=1)
    with pytest.raises(ValueError):
        run(start_path="/a")


def test_unavailable_and_page_limit():
    payload = deepcopy(PAYLOAD)
    payload["states"][1].update(http_status=None, outcome="unavailable")
    assert run(payload, requests_used=1)["unavailable_count"] == 1
    payload["states"].pop()
    payload["stop_reason"] = "page_limit"
    assert run(payload, max_pages=1)["observed_count"] == 1
    with pytest.raises(ValueError):
        run(payload)


def test_deadline_empty():
    assert run({"states": [], "observed_links": [], "stop_reason": "deadline"}, requests_used=0)["observed_count"] == 0
