"""Versioned synthetic JSON job contract and trusted completion validation."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile

from .api_json_contract import ORIGIN, PATHS, MAX_BYTES, compile_contract
from .api_json_saved import canonical_contract

PRESET = "fixture-json-v1"
BUDGET = {"max_actions": 3, "max_states": 1, "max_requests": 3, "seconds": 5}


def preset_bytes():
    def op(name, rule):
        return {"get": {"responses": {"200": {"content": {"application/json": {
            "schema": {"type": "object", "properties": {name: rule}, "required": [name],
                       "additionalProperties": False}}}}}}}
    return json.dumps({"openapi": "3.1.0", "servers": [{"url": ORIGIN}], "paths": {
        "/api/health": op("ready", {"type": "boolean", "const": True}),
        "/api/inventory": op("stock", {"type": "integer"}),
        "/api/version": op("version", {"type": "string", "const": "fixture-v1"})}},
        sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def preset_digest():
    return sha256(preset_bytes()).hexdigest()


def validate_result(report, mode, digest, raw=None):
    """Only minimized completed observations from the trusted stopped worker.

    Structural validation is not independent proof of the HTTP observations.
    """
    def reject():
        raise ValueError("Invalid completed synthetic API report")
    raw = preset_bytes() if raw is None else raw
    actual, operations = compile_contract(raw)
    if (mode not in ("clean", "defective") or digest != actual
            or type(report) is not dict or set(report) != {
                "schema", "source_kind", "contract_sha256", "mode", "items",
                "counts", "audit", "complete", "all_matched"}
            or report["schema"] != "synthetic-json-contract-v1"
            or report["source_kind"] != "synthetic_loopback_fixture"
            or report["contract_sha256"] != digest or report["mode"] != mode
            or report["complete"] is not True or type(report["all_matched"]) is not bool):
        reject()
    audit = report["audit"]
    if (type(audit) is not dict or set(audit) != {"accepted", "denied", "budget_denied"}
            or any(type(v) is not int for v in audit.values())
            or audit != {"accepted": len(operations), "denied": 0, "budget_denied": 0}):
        reject()
    items = report["items"]
    if type(items) is not list or len(items) != len(operations):
        reject()
    for item, (path, responses) in zip(items, operations):
        if (type(item) is not dict or set(item) != {"path", "method", "observed_status", "outcome"}
                or item["path"] != path or item["method"] != "GET"
                or type(item["observed_status"]) is not int or not 100 <= item["observed_status"] <= 599
                or type(item["outcome"]) is not str
                or item["outcome"] not in ("matched", "undeclared_status", "invalid_media_type",
                                          "invalid_json", "schema_mismatch", "value_mismatch")
                or (item["observed_status"] not in responses) != (item["outcome"] == "undeclared_status")):
            reject()
    counts = dict(Counter(item["outcome"] for item in items))
    if (type(report["counts"]) is not dict or any(type(v) is not int for v in report["counts"].values())
            or report["counts"] != counts or report["all_matched"] is not (counts.get("matched", 0) == len(operations))):
        reject()
    return report


def result_digest(report):
    return sha256(json.dumps(report, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=True, allow_nan=False).encode("ascii")).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("clean", "defective"))
    parser.add_argument("--contract-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--child", action="store_true")
    parser.add_argument("--contract-file", type=Path)
    args = parser.parse_args()
    try:
        raw = preset_bytes()
        if args.contract_file is not None:
            with args.contract_file.open("rb") as handle:
                raw = handle.read(MAX_BYTES + 1)
            canonical, _, _ = canonical_contract(raw)
            if canonical != raw:
                return 2
        if compile_contract(raw)[0] != args.contract_sha256:
            return 2
    except (OSError, ValueError, TypeError):
        return 2
    from .supervisor import atomic_json, supervise
    if args.child:
        from .api_json_runner import run
        report = run(raw, args.mode)
        if not report["complete"]:
            return 2
        atomic_json(args.output, validate_result(report, args.mode, args.contract_sha256, raw))
        return 0
    with tempfile.TemporaryDirectory(prefix="qaforge-json-job-") as directory:
        path = Path(directory) / "child.json"
        # Use a private, exact-byte copy for the supervised child.
        argv = [sys.executable, "-m", "qaforge.api_json_job", "--child",
                "--mode", args.mode, "--contract-sha256", args.contract_sha256, "--output", str(path)]
        if args.contract_file is not None:
            contract_path = Path(directory) / "contract.json"
            contract_path.write_bytes(raw)
            argv += ["--contract-file", str(contract_path)]
        result = supervise(argv, seconds=BUDGET["seconds"])
        if result.status != "completed" or result.returncode != 0:
            return 2
        try:
            if path.stat().st_size > 16384:
                return 2
            report = validate_result(json.loads(path.read_text(encoding="utf-8")),
                                     args.mode, args.contract_sha256, raw)
        except (OSError, ValueError, TypeError):
            return 2
        atomic_json(args.output, report)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
