"""POSIX deadline supervisor for the fixed HTTP fixture; no arbitrary target input."""
from __future__ import annotations

import argparse
import json
import math
import os
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class Outcome:
    status: str
    returncode: int | None
    elapsed_seconds: float


def supervise(argv: list[str], *, seconds: float, cancel_file: Path | None = None,
              grace: float = 0.5, env: dict[str, str] | None = None,
              deadline: float | None = None, cooperative_stop: Path | None = None) -> Outcome:
    """Stop a dedicated process group on timeout/cancel (POSIX only).

    This is not a cgroup: descendants that leave the group need external containment.
    """
    if os.name != "posix":
        raise NotImplementedError("POSIX process groups required; use Linux or WSL")
    if not math.isfinite(seconds) or not 0 < seconds <= 300 or not 0 < grace <= 2:
        raise ValueError("Invalid supervisor budget")
    started = time.monotonic()
    if deadline is not None and not math.isfinite(deadline):
        raise ValueError("Invalid absolute deadline")
    cutoff = min(started + seconds, deadline) if deadline is not None else started + seconds

    def outcome(status, code=None):
        return Outcome(status, code, round(time.monotonic() - started, 3))

    if cancel_file is not None and cancel_file.exists():
        return outcome("cancelled")
    if time.monotonic() >= cutoff:
        return outcome("budget_exhausted")
    try:
        child = subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL, env=env)
    except OSError:
        return outcome("launch_failed")

    def send(sig):
        try:
            os.killpg(child.pid, sig)
        except ProcessLookupError:
            pass

    def wait_group(until):
        while time.monotonic() < until:
            child.poll()
            try:
                os.killpg(child.pid, 0)
            except ProcessLookupError:
                return
            time.sleep(min(0.02, max(0, until - time.monotonic())))

    status = "worker_failed"
    try:
        while True:
            if cancel_file is not None and cancel_file.exists():
                status = "cancelled"
                break
            if time.monotonic() >= cutoff:
                status = "budget_exhausted"
                break
            code = child.poll()
            if code is not None:
                status = "completed" if code == 0 else "worker_failed"
                break
            time.sleep(0.02)
    except KeyboardInterrupt:
        status = "cancelled"
    finally:
        # The fixed worker can unwind Playwright before tearing down its pipes.
        # This spends part of the existing cleanup grace, never exploration time.
        # Unknown/uncooperative workers still receive group TERM/KILL.
        cleanup_started = time.monotonic()
        if cooperative_stop is not None and status in {"cancelled", "budget_exhausted"}:
            try:
                cooperative_stop.touch()
            except OSError:
                # A failed notification is not grounds to skip forced cleanup.
                pass
            else:
                wait_group(cleanup_started + grace * 0.7)
        send(signal.SIGTERM)
        wait_group(cleanup_started + grace)
        send(signal.SIGKILL)
        try:
            child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            status = "cleanup_failed"
    return outcome(status, child.returncode)


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     delete=False) as handle:
        pending = Path(handle.name)
        try:
            json.dump(value, handle, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            pending.unlink(missing_ok=True)
            raise
    try:
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)


def run_supervised(*, output: Path, seconds: float = 45, clean: bool = False,
                   cancel_file: Path | None = None, replay_path: list[str] | None = None, activity: bool = False,
                   max_actions: int = 60, max_states: int = 10, max_requests: int = 100, forms: bool = False, form_replay: str | None = None) -> dict:
    with tempfile.TemporaryDirectory(prefix="qaforge-run-") as temp:
        child_report = Path(temp) / "worker.json"
        stop = Path(temp) / "stop"
        cutoff = time.monotonic() + seconds
        args = [sys.executable, "-m", "qaforge.http_demo", "--output", str(child_report),
                "--seconds", str(seconds), "--deadline-monotonic", str(cutoff),
                "--cancel-file", str(stop), "--evidence-dir", str(output.parent.resolve()),
                "--max-actions", str(max_actions), "--max-states", str(max_states),
                "--max-requests", str(max_requests)]
        if forms:
            args.append("--forms")
        if form_replay is not None:
            args.extend(["--form-replay", form_replay])
        if activity:
            args.append("--activity")
        if clean:
            args.append("--clean")
        for step in replay_path or []:
            args.extend(["--replay-step", step])
        # pytest's sys.path configuration is not inherited by a fresh interpreter.
        # Resolve the source package independently of the caller's working directory.
        worker_env = dict(os.environ)
        worker_env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
        result = supervise(args, seconds=seconds, cancel_file=cancel_file, env=worker_env,
                           deadline=cutoff, cooperative_stop=stop)
        report = {"supervisor": asdict(result), "worker": None}
        if child_report.is_file():
            try:
                worker = json.loads(child_report.read_text(encoding="utf-8"))
                if isinstance(worker, dict) and worker.get("fixture") == "http-demo-v1":
                    report["worker"] = worker
            except (OSError, ValueError):
                pass
        if result.status == "completed" and (report["worker"] is None or
                report["worker"].get("status") != "completed"):
            report["supervisor"]["status"] = "invalid_worker_report"
        atomic_json(output, report)
        return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=45)
    parser.add_argument("--max-actions", type=int, default=60)
    parser.add_argument("--max-states", type=int, default=10)
    parser.add_argument("--max-requests", type=int, default=100)
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--activity", action="store_true")
    parser.add_argument("--forms", action="store_true")
    parser.add_argument("--form-replay")
    parser.add_argument("--replay-step", action="append")
    parser.add_argument("--cancel-file", type=Path)
    parser.add_argument("--output", type=Path, default=Path("artifacts/supervised.json"))
    args = parser.parse_args()
    report = run_supervised(output=args.output, seconds=args.seconds,
                            clean=args.clean, cancel_file=args.cancel_file, replay_path=args.replay_step, activity=args.activity, max_actions=args.max_actions,
                            max_states=args.max_states, max_requests=args.max_requests, forms=args.forms, form_replay=args.form_replay)
    print(json.dumps(report["supervisor"]))
    return 0 if report["supervisor"]["status"] == "completed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
