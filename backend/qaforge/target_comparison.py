"""Compare two immutable controlled observation reports, never infer a defect."""
from .target_report import normalize_report, report_digest

SCHEMA = "static-comparison-v1"


def _checked(row):
    try:
        report = row["report"]
        if (row["source_kind"] != "controlled_fixture" or row["close_reason"] != "completed"
                or report_digest(report) != row["report_sha256"]):
            raise ValueError("Ineligible static report")
        normalized = normalize_report(
            {key: report[key] for key in ("states", "observed_links", "stop_reason")},
            paths=tuple(row["paths"]), start_path=report["start_path"],
            max_pages=report["max_pages"], requests_used=row["requests_used"])
        normalized.update(start_path=report["start_path"], max_pages=report["max_pages"],
                          source_kind="controlled_fixture")
        if normalized != report or not 1 <= report["max_pages"] <= row["max_requests"]:
            raise ValueError("Invalid persisted static report")
        return report
    except (KeyError, TypeError, ValueError, OverflowError):
        raise ValueError("Ineligible static report") from None


def compare_reports(baseline, candidate):
    """Same scope, exact policy and budgets. Absence is not a regression or fix."""
    a, b = _checked(baseline), _checked(candidate)
    if (baseline["session_id"] == candidate["session_id"] or any(
            baseline[key] != candidate[key] for key in (
                "project_id", "environment_id", "policy_sha256", "origin", "paths", "max_requests", "seconds"))
            or any(a[key] != b[key] for key in ("start_path", "max_pages"))):
        raise ValueError("Static reports are not comparable")
    left, right = ({s["path"]: s for s in report["states"]} for report in (a, b))
    left_links, right_links = ({path: set() for path in states} for states in (left, right))
    for report, links in ((a, left_links), (b, right_links)):
        for source, dest in report["observed_links"]:
            links[source].add(dest)
    pages = []
    for path in sorted(left.keys() | right.keys()):
        before, after = left.get(path), right.get(path)
        observed = all(s is not None and s["outcome"] == "observed" for s in (before, after))
        status = "not_comparable"
        if observed:
            status = "same_status" if before["http_status"] == after["http_status"] else "status_changed"
        links_comparable = observed and not before["links_truncated"] and not after["links_truncated"]
        pages.append({"path": path, "baseline": before, "candidate": after, "status_comparison": status,
                      "links_comparable": links_comparable,
                      "baseline_only_links": sorted(left_links[path] - right_links[path]) if links_comparable else [],
                      "candidate_only_links": sorted(right_links[path] - left_links[path]) if links_comparable else []})
    def identity(row, report):
        return {"session_id": str(row["session_id"]), "report_sha256": row["report_sha256"],
                "stop_reason": report["stop_reason"], "requests_used": report["requests_used"]}
    return {"schema": SCHEMA, "classification": "comparison_only", "source_kind": "controlled_fixture",
            "project_id": str(baseline["project_id"]), "environment_id": str(baseline["environment_id"]),
            "origin": baseline["origin"], "baseline": identity(baseline, a), "candidate": identity(candidate, b),
            "pages": pages, "status_changes": sum(p["status_comparison"] == "status_changed" for p in pages),
            "incomparable_pages": sum(p["status_comparison"] == "not_comparable" for p in pages),
            "link_changes": sum(len(p["baseline_only_links"]) + len(p["candidate_only_links"]) for p in pages)}
