"""Standalone fixed fixture executor. No API route, job queue or external target."""
import argparse
from collections import Counter
import http.client
import json
import sys
import time

from .api_json_contract import MAX_BYTES, compile_contract, assess
from .api_json_fixture import fixture


def run(raw, mode):
    digest, operations = compile_contract(raw)
    if mode not in ("clean", "defective"):
        raise ValueError("Invalid fixture mode")
    items = []
    deadline = time.monotonic() + 5
    with fixture(mode, len(operations)) as (port, audit):
        for path, responses in operations:
            status = None
            outcome = "unavailable"
            remaining = deadline - time.monotonic()
            if remaining > 0:
                connection = http.client.HTTPConnection("127.0.0.1", port, timeout=min(remaining, 1))
                try:
                    connection.request("GET", path, headers={"Host": "qaforge-api.invalid", "Accept": "application/json"})
                    response = connection.getresponse()
                    body = response.read(MAX_BYTES + 1)
                    if time.monotonic() < deadline:
                        status = response.status
                        outcome = assess(status, response.getheader("Content-Type"), body, responses)
                except (OSError, http.client.HTTPException):
                    pass
                finally:
                    connection.close()
            items.append({"path": path, "method": "GET", "observed_status": status, "outcome": outcome})
    counts = dict(Counter(item["outcome"] for item in items))
    complete = all(item["outcome"] != "unavailable" for item in items) and audit == {
        "accepted": len(operations), "denied": 0, "budget_denied": 0}
    return {"schema": "synthetic-json-contract-v1", "source_kind": "synthetic_loopback_fixture",
            "contract_sha256": digest, "mode": mode, "items": items, "counts": counts,
            "audit": audit, "complete": complete,
            "all_matched": complete and counts.get("matched", 0) == len(operations)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("clean", "defective"), required=True)
    args = parser.parse_args()
    try:
        result = run(sys.stdin.buffer.read(MAX_BYTES + 1), args.mode)
    except ValueError:
        print("Invalid bounded synthetic contract", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0 if result["complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
