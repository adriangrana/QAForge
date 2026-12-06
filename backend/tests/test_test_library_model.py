from copy import deepcopy
from uuid import UUID

import pytest

from qaforge.test_library_model import describe, digest, source_refs, verified_worker, verify_saved

REF = "a"*64
FORM = "form:required"
WORKER = {"fixture": "http-demo-v1", "status": "completed",
          "findings": [{"state_id": REF, "classification": "confirmed"},
                       {"state_id": "b"*64, "classification": "diverged"}],
          "form_suite": {"cases": [{"id": "required", "classification": "confirmed"},
                                  {"id": "at-min", "classification": "passed"}]}}
REPORT = {"worker": WORKER}
ROW = {"id": UUID(int=1), "project_id": UUID(int=2), "environment_id": UUID(int=3),
       "report_sha256": digest(REPORT), "report": REPORT}


def navigation(worker, ref):
    assert worker == WORKER and ref == REF
    return {"url": "http://qaforge-demo.invalid/broken", "path": ["http://qaforge-demo.invalid/broken"]}


def form(worker, case):
    assert worker == WORKER and case == "required"
    return {"id": case, "expected": 400, "name": "", "email": ""}


def item(ref):
    return describe(verified_worker(ROW), ref, navigation_plan=navigation, form_plan=form)


def saved(ref):
    return {"source_run_id": ROW["id"], "project_id": ROW["project_id"],
            "environment_id": ROW["environment_id"], "source_ref": ref,
            "source_report_sha256": ROW["report_sha256"], "plan_sha256": item(ref)["plan_sha256"]}


def test_only_confirmed_sources_and_canonical_digest():
    assert source_refs(WORKER) == [REF, FORM]
    assert digest(REPORT) == digest({"worker": dict(reversed(list(WORKER.items())))})
    assert item(REF)["kind"] == "navigation" and item(FORM)["expected"] == "HTTP 400"
    assert item(REF)["plan_sha256"] != item(FORM)["plan_sha256"]


@pytest.mark.parametrize("ref", ["b"*64, "form:at-min", "form:../../", "A"*64, None, ""])
def test_unconfirmed_or_invalid_refs_rejected(ref):
    with pytest.raises(ValueError):
        item(ref)


def test_tampered_source_refused():
    row = deepcopy(ROW)
    row["report"]["worker"]["status"] = "failed"
    with pytest.raises(ValueError):
        verified_worker(row)
    row["report_sha256"] = digest(row["report"])
    with pytest.raises(ValueError):
        verified_worker(row)


def test_duplicate_confirmed_refs_refused():
    worker = deepcopy(WORKER)
    worker["findings"].append(worker["findings"][0])
    with pytest.raises(ValueError):
        source_refs(worker)


@pytest.mark.parametrize("field,value", [
    ("source_run_id", UUID(int=5)), ("project_id", UUID(int=5)), ("environment_id", UUID(int=5)),
    ("source_ref", FORM), ("source_report_sha256", "0"*64), ("plan_sha256", "0"*64)])
def test_saved_identity_mismatch_refused(field, value):
    with pytest.raises(ValueError):
        verify_saved({**saved(REF), field: value}, ROW, item(REF))


def test_exact_saved_identity_accepted():
    assert verify_saved(saved(REF), ROW, item(REF)) is None
