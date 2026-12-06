"""Strict minimized controlled JSON evidence, not an independent TLS attestation."""
from collections import Counter
from hashlib import sha256
import json

from .api_json_contract import compile_contract
from .target_json_launch import JsonLaunchPlan

MAX_REPORT_BYTES = 16384
OUTCOMES = frozenset(("matched","undeclared_status","invalid_json","schema_mismatch","value_mismatch"))


def encode_report(report):
    raw = json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                     allow_nan=False).encode("ascii")
    if len(raw) > MAX_REPORT_BYTES:
        raise ValueError("JSON observation report too large")
    return raw


def report_digest(report):
    return sha256(encode_report(report)).hexdigest()


def validate_report(plan, report, requests_used):
    def deny():
        raise ValueError("Invalid controlled JSON observation report")
    if type(plan) is not JsonLaunchPlan or type(requests_used) is not int:
        deny()
    digest, operations = compile_contract(plan.probe.contract)
    if (type(report) is not dict or set(report) != {
        "schema","source_kind","session_id","launch_manifest_sha256","contract_sha256",
        "items","counts","complete","all_matched"}
        or report["schema"] != "controlled-json-batch-v1"
        or report["source_kind"] != "controlled_tls_fixture"
        or report["session_id"] != str(plan.intent.id)
        or report["launch_manifest_sha256"] != plan.digest or report["contract_sha256"] != digest
        or report["complete"] is not True or type(report["all_matched"]) is not bool
        or type(report["items"]) is not list
        or len(report["items"]) != len(operations) or requests_used != len(operations)):
        deny()
    for item,(path,responses) in zip(report["items"],operations):
        if (type(item) is not dict or set(item) != {"schema","source_kind","probe_sha256",
            "contract_sha256","path","method","observed_status","outcome"}
            or item["schema"] != "controlled-json-observation-v1"
            or item["source_kind"] != "controlled_tls_fixture"
            or item["probe_sha256"] != plan.probe.digest or item["contract_sha256"] != digest
            or item["path"] != path or item["method"] != "GET"
            or type(item["observed_status"]) is not int or not 200 <= item["observed_status"] < 600
            or 300 <= item["observed_status"] < 400
            or type(item["outcome"]) is not str or item["outcome"] not in OUTCOMES
            or (item["observed_status"] not in responses) != (item["outcome"] == "undeclared_status")):
            deny()
    counts = dict(Counter(item["outcome"] for item in report["items"]))
    if (type(report["counts"]) is not dict or any(type(v) is not int for v in report["counts"].values())
        or report["counts"] != counts or report["all_matched"] is not (counts.get("matched",0)==len(operations))):
        deny()
    encode_report(report)
    return report
