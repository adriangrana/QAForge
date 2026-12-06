from copy import deepcopy
from uuid import UUID

import pytest
from qaforge.target_comparison import compare_reports
from qaforge.target_report import normalize_report, report_digest

PATHS = ("/", "/a", "/b")


def state(path, status=200, truncated=False):
    return {"path": path, "http_status": status, "outcome": "observed" if status else "unavailable",
            "links_truncated": truncated}


def row(session, *, states=None, links=None, reason="frontier_exhausted", used=2):
    payload = {"states": [state("/"), state("/a")] if states is None else states,
               "observed_links": [["/", "/a"]] if links is None else links, "stop_reason": reason}
    report = normalize_report(payload, paths=PATHS, start_path="/", max_pages=2, requests_used=used)
    report.update(start_path="/", max_pages=2, source_kind="controlled_fixture")
    return {"session_id": UUID(int=session), "project_id": UUID(int=4), "environment_id": UUID(int=5),
            "policy_sha256": "a"*64, "origin": "https://example.com", "paths": PATHS,
            "max_requests": 2, "seconds": 30, "requests_used": used, "close_reason": "completed",
            "source_kind": "controlled_fixture", "report": report, "report_sha256": report_digest(report)}


def test_observed_status_change_and_identity():
    a, b = row(1), row(2, states=[state("/"), state("/a", 404)])
    compared = compare_reports(a, b)
    assert compared["classification"] == "comparison_only"
    assert compared["status_changes"] == 1 and compared["incomparable_pages"] == 0
    assert compared["pages"][1]["status_comparison"] == "status_changed"
    assert compared["baseline"]["report_sha256"] == a["report_sha256"]
    assert compared["candidate"]["session_id"] == str(b["session_id"])
    assert compared == compare_reports(a, b)


def test_missing_or_unavailable_is_not_status_change():
    a = row(1)
    for b in (row(2, states=[state("/")], links=[], used=1),
              row(2, states=[state("/"), state("/a", None)], used=1)):
        compared = compare_reports(a, b)
        assert compared["status_changes"] == 0 and compared["incomparable_pages"] == 1
        assert compared["pages"][1]["status_comparison"] == "not_comparable"


def test_links_compared_only_on_observed_untruncated_sources():
    a = row(1)
    b = row(2, states=[state("/"), state("/b")], links=[["/", "/b"]])
    compared = compare_reports(a, b)
    assert compared["link_changes"] == 2
    assert compared["pages"][0]["baseline_only_links"] == ["/a"]
    assert compared["pages"][0]["candidate_only_links"] == ["/b"]
    truncated = row(3, states=[state("/", truncated=True), state("/b")], links=[["/", "/b"]])
    compared = compare_reports(a, truncated)
    assert compared["link_changes"] == 0 and not compared["pages"][0]["links_comparable"]


@pytest.mark.parametrize("patch", [{"project_id": UUID(int=6)}, {"environment_id": UUID(int=6)},
    {"policy_sha256": "b"*64}, {"origin": "https://other.example.com"}, {"paths": ("/", "/a")},
    {"max_requests": 3}, {"seconds": 20}, {"session_id": UUID(int=1)}, {"close_reason": "cancelled"},
    {"source_kind": "untrusted"}, {"requests_used": 1}, {"report_sha256": "0"*64}])
def test_mismatched_or_invalid_report_refused(patch):
    with pytest.raises(ValueError):
        compare_reports(row(1), {**row(2), **patch})


def test_tampered_even_if_rehashed_is_refused():
    b = deepcopy(row(2))
    b["report"]["classification"] = "confirmed"
    b["report_sha256"] = report_digest(b["report"])
    with pytest.raises(ValueError):
        compare_reports(row(1), b)
