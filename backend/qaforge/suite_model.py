"""Pure suite validation and conservative aggregate of existing replay evidence."""
from uuid import UUID

MAX_MEMBERS = 10
MAX_SUITES = 20
RUN_WINDOW = 20


def validate_members(name, ids):
    if (type(name) is not str or not 1 <= len(name) <= 80 or name != name.strip()
            or any(not ch.isprintable() for ch in name)
            or type(ids) is not list or not 1 <= len(ids) <= MAX_MEMBERS
            or any(type(i) is not UUID or not i.int for i in ids) or len(set(ids)) != len(ids)):
        raise ValueError("Invalid suite name or membership")


def summarize(items):
    if not 1 <= len(items) <= MAX_MEMBERS:
        raise ValueError("Invalid suite execution membership")
    counts = dict.fromkeys(("queued", "running", "cancelling", "cancelled", "failed",
                           "not_observed", "reproduced", "inconclusive"), 0)
    for item in items:
        status = item["status"]
        if status == "completed":
            result = item.get("replay_result")
            outcome = result.get("outcome") if isinstance(result, dict) else None
            counts[outcome if outcome in ("not_observed", "reproduced") else "inconclusive"] += 1
        elif status in ("queued", "running", "cancelling", "cancelled", "failed"):
            counts[status] += 1
        else:
            raise ValueError("Unknown job status")
    active = counts["queued"] + counts["running"] + counts["cancelling"]
    if active:
        status = "in_progress" if active != len(items) or counts["running"] or counts["cancelling"] else "queued"
        outcome = None
    else:
        status = "terminal"
        if counts["failed"] or counts["cancelled"] or counts["inconclusive"]:
            outcome = "incomplete"
        elif counts["reproduced"]:
            outcome = "reproduced"
        else:
            outcome = "not_observed"
    return {"status": status, "outcome": outcome, "counts": counts, "total": len(items)}
