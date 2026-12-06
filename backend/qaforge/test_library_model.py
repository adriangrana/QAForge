"""Pure source/provenance validation for saved fixture tests, no execution."""
import hashlib
import json
import re

MAX_SAVED = 100
WINDOW = 50
REF = re.compile(r"(?:[a-f0-9]{64}|form:[a-z0-9-]{1,32})")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def verified_worker(row):
    report = row["report"]
    if digest(report) != row["report_sha256"]:
        raise ValueError("Source report integrity mismatch")
    worker = report["worker"]
    if worker.get("fixture") != "http-demo-v1" or worker.get("status") != "completed":
        raise ValueError("Unsupported source report")
    return worker


def source_refs(worker):
    refs = [f["state_id"] for f in worker["findings"] if f.get("classification") == "confirmed"]
    suite = worker.get("form_suite")
    if suite is not None:
        refs += ["form:" + c["id"] for c in suite["cases"] if c.get("classification") == "confirmed"]
    if any(type(ref) is not str or not REF.fullmatch(ref) for ref in refs) or len(refs) != len(set(refs)):
        raise ValueError("Invalid source identities")
    return sorted(refs)


def describe(worker, ref, *, navigation_plan, form_plan):
    if type(ref) is not str or not REF.fullmatch(ref) or ref not in source_refs(worker):
        raise ValueError("Confirmed source case not found")
    if ref.startswith("form:"):
        plan = form_plan(worker, ref[5:])
        return {"source_ref": ref, "kind": "form", "label": "Form: " + ref[5:],
                "expected": "HTTP " + str(plan["expected"]), "plan_sha256": digest({"kind": "form", **plan})}
    plan = navigation_plan(worker, ref)
    return {"source_ref": ref, "kind": "navigation", "label": plan["url"],
            "expected": "HTTP 200 and no uncaught page errors", "plan_sha256": digest(plan)}


def verify_saved(saved, source, item):
    if (saved["source_run_id"] != source["id"]
            or saved["project_id"] != source["project_id"]
            or saved["environment_id"] != source["environment_id"]
            or saved["source_ref"] != item["source_ref"]
            or saved["source_report_sha256"] != source["report_sha256"]
            or saved["plan_sha256"] != item["plan_sha256"]):
        raise ValueError("Saved test provenance mismatch")
