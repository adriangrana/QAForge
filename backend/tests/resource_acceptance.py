"""Isolated resource acceptance; measured samples, not production telemetry."""
import hashlib
import json
import os
import platform
import threading
import time
from pathlib import Path

from qaforge.supervisor import run_supervised, atomic_json
from isolated_acceptance import browser_processes

MIB = 1024 * 1024
ROOT = Path("/sys/fs/cgroup")


def counters(path):
    return {key: int(value) for key, value in
            (line.split() for line in path.read_text().splitlines())}


def controller():
    """Read the actual container's Linux cgroup limits, not host-wide RSS."""
    if (ROOT / "memory.max").is_file():
        return {
            "version": 2, "memory_limit": ROOT / "memory.max",
            "memory_current": ROOT / "memory.current",
            "memory_peak": ROOT / "memory.peak",
            "memory_events": ROOT / "memory.events",
            "pids_limit": ROOT / "pids.max",
            "pids_current": ROOT / "pids.current",
        }
    return {
        "version": 1, "memory_limit": ROOT / "memory/memory.limit_in_bytes",
        "memory_current": ROOT / "memory/memory.usage_in_bytes",
        "memory_peak": ROOT / "memory/memory.max_usage_in_bytes",
        "memory_events": ROOT / "memory/memory.failcnt",
        "pids_limit": ROOT / "pids/pids.max",
        "pids_current": ROOT / "pids/pids.current",
    }


def read_int(path):
    return int(path.read_text().strip())


def memory_events(cgroup):
    path = cgroup["memory_events"]
    if cgroup["version"] == 2:
        return counters(path)
    return {"failcnt": read_int(path)}


def test_repeated_worker_resource_bounds(tmp_path):
    cgroup = controller()
    memory_limit = read_int(cgroup["memory_limit"])
    pids_limit = read_int(cgroup["pids_limit"])
    assert memory_limit == 2 * 1024 * MIB
    assert pids_limit == 256
    assert os.geteuid() != 0
    assert not browser_processes()
    initial_events = memory_events(cgroup)
    samples = []
    for index, clean in enumerate((True, False, True), 1):
        output = tmp_path / str(index) / "report.json"
        stop = threading.Event()
        measurements = {"count": 0, "memory_max_sampled_bytes": 0, "tasks_max_sampled": 0}
        failures = []

        def monitor():
            try:
                while not stop.is_set():
                    measurements["memory_max_sampled_bytes"] = max(
                        measurements["memory_max_sampled_bytes"], read_int(cgroup["memory_current"]))
                    measurements["tasks_max_sampled"] = max(
                        measurements["tasks_max_sampled"], read_int(cgroup["pids_current"]))
                    measurements["count"] += 1
                    stop.wait(0.05)
            except Exception as exc:
                failures.append(exc)

        thread = threading.Thread(target=monitor, daemon=True)
        started = time.monotonic()
        thread.start()
        try:
            report = run_supervised(output=output, clean=clean, forms=True)
        finally:
            stop.set()
            thread.join(timeout=2)
        elapsed = time.monotonic() - started
        assert not thread.is_alive() and not failures, failures
        assert measurements["count"] > 0
        assert 0 < measurements["memory_max_sampled_bytes"] <= memory_limit
        assert 0 < measurements["tasks_max_sampled"] <= pids_limit
        assert report["supervisor"]["status"] == "completed", report
        worker = report["worker"]
        assert worker["status"] == "completed"
        assert worker["actions"] <= 60 and worker["requests"] <= 100
        assert len(worker["states"]) == 5 and len(worker["transitions"]) == 8
        assert len(worker["findings"]) == (0 if clean else 2)
        cases = worker["form_suite"]["cases"]
        assert len(cases) == 6
        assert sum(c["classification"] == "confirmed" for c in cases) == (0 if clean else 1)
        evidence = [item for f in worker["findings"] + cases for item in f.get("evidence", [])]
        assert len(evidence) == (0 if clean else 3)
        expected = {output, *(output.parent / item["file"] for item in evidence)}
        files = {path for path in output.parent.rglob("*") if path.is_file()}
        assert files == expected
        assert all(not path.is_symlink() and path.resolve().is_relative_to(output.parent.resolve())
                   for path in files)
        assert output.stat().st_size <= 512 * 1024
        for item in evidence:
            data = (output.parent / item["file"]).read_bytes()
            assert 8 <= len(data) == item["bytes"] <= 512 * 1024
            assert hashlib.sha256(data).hexdigest() == item["sha256"]
        total = sum(path.stat().st_size for path in files)
        assert total <= 2 * MIB
        until = time.monotonic() + 2
        while browser_processes() and time.monotonic() < until:
            time.sleep(0.02)
        assert not browser_processes()
        samples.append({
            "sample": index, "mode": "clean" if clean else "defective",
            "elapsed_seconds": round(elapsed, 3), "actions": worker["actions"],
            "requests": worker["requests"], "states": len(worker["states"]),
            "report_bytes": output.stat().st_size, "png_count": len(evidence),
            "artifact_bytes": total, **measurements,
        })
    final_events = memory_events(cgroup)
    event_delta = {key: value - initial_events.get(key, 0)
                   for key, value in final_events.items()}
    for key in ("oom", "oom_kill", "oom_group_kill", "max", "failcnt"):
        assert event_delta.get(key, 0) == 0, event_delta
    peak = read_int(cgroup["memory_peak"]) if cgroup["memory_peak"].is_file() else None
    if peak is not None:
        assert 0 < peak <= memory_limit
    result = {
        "schema": "fixture-resource-profile-v1", "fixture": "http-demo-form-v1",
        "cgroup_version": cgroup["version"], "kernel": platform.release(),
        "logical_cpus_visible": os.cpu_count(),
        "memory_limit_bytes": memory_limit, "tasks_limit": pids_limit,
        "container_memory_peak_bytes": peak, "memory_event_delta": event_delta,
        "sampling_interval_seconds": 0.05, "samples": samples,
        "artifact_bytes_total": sum(sample["artifact_bytes"] for sample in samples),
        "limitations": [
            "Three sequential runs in a single fresh acceptance container.",
            "Memory covers the whole cgroup, including cache and test harness.",
            "Per-run sampled maxima can miss transient peaks; kernel peak is cumulative.",
            "Task count includes threads. Artifact bytes exclude Docker layers and temporary browser storage.",
            "No claim about long-term retention, database usage or external-target scale.",
        ],
    }
    # The test container has no mounted host directory. The host copies this
    # fixed, non-sensitive report only after the test exits successfully.
    atomic_json(Path("/tmp/qaforge-resource-profile.json"), result)
    print("Resource profile: " + json.dumps(result, sort_keys=True))
