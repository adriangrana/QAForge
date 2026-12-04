import json
import os
import sys
import threading
import time
from pathlib import Path

import pytest

from qaforge import supervisor
from qaforge.supervisor import atomic_json, run_supervised, supervise

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX process group gate")


def command(code):
    return [sys.executable, "-S", "-c", code]


def test_exit_status():
    assert supervise(command("pass"), seconds=3).status == "completed"
    result = supervise(command("raise SystemExit(7)"), seconds=3)
    assert (result.status, result.returncode) == ("worker_failed", 7)


def test_launch_failure(tmp_path):
    assert supervise([str(tmp_path / "missing")], seconds=3).status == "launch_failed"


def test_deadline_kills_uncooperative_worker(tmp_path):
    ready = tmp_path / "ready"
    code = f"import signal,time; from pathlib import Path; signal.signal(signal.SIGTERM,signal.SIG_IGN); Path({str(ready)!r}).touch(); time.sleep(30)"
    result = supervise(command(code), seconds=2, grace=0.1)
    assert ready.exists(), "worker did not initialize before its deadline"
    assert result.status == "budget_exhausted"
    assert result.returncode == -9
    assert result.elapsed_seconds < 5


def test_cancel_running_worker(tmp_path):
    flag = tmp_path / "stop"
    timer = threading.Timer(0.3, flag.touch)
    timer.start()
    try:
        result = supervise(command("import time; time.sleep(30)"), seconds=5,
                           cancel_file=flag, grace=0.1)
    finally:
        timer.cancel()
        timer.join()
    assert result.status == "cancelled"
    assert result.returncode is not None
    assert result.elapsed_seconds < 3


def test_group_cleanup(tmp_path):
    marker = tmp_path / "escaped"
    ready = tmp_path / "child-ready"
    grandchild = f"import time; from pathlib import Path; Path({str(ready)!r}).touch(); time.sleep(3); Path({str(marker)!r}).touch()"
    parent = f"import subprocess,sys,time; subprocess.Popen([sys.executable,'-S','-c',{grandchild!r}]); time.sleep(30)"
    result = supervise(command(parent), seconds=2, grace=0.1)
    assert ready.exists(), "descendant did not initialize before its deadline"
    assert result.status == "budget_exhausted"
    time.sleep(3.1)
    assert not marker.exists()


def test_cancel_before_start_writes_fresh_report(tmp_path):
    flag = tmp_path / "stop"
    flag.touch()
    output = tmp_path / "report.json"
    atomic_json(output, {"stale": True})
    result = run_supervised(output=output, cancel_file=flag)
    assert result["supervisor"]["status"] == "cancelled"
    assert result["worker"] is None
    assert json.loads(output.read_text()) == result
    assert set(tmp_path.iterdir()) == {flag, output}


def test_invalid_deadlines():
    for seconds in (0, -1, 301, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            supervise(command("pass"), seconds=seconds)


def test_worker_import_independent_of_cwd_and_parent_pythonpath(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PYTHONPATH", raising=False)
    package_root = Path(supervisor.__file__).resolve().parents[1]

    def probe(argv, *, seconds, cancel_file, env):
        assert argv[:3] == [sys.executable, "-m", "qaforge.http_demo"]
        assert env["PYTHONPATH"] == str(package_root)
        result = supervise(
            [sys.executable, "-c",
             "import qaforge; from pathlib import Path; "
             "assert Path(qaforge.__file__).resolve() == Path(" +
             repr(str(package_root / "qaforge" / "__init__.py")) + ")"],
            seconds=seconds, env=env)
        assert result.status == "completed", result
        return result

    monkeypatch.setattr(supervisor, "supervise", probe)
    result = run_supervised(output=tmp_path / "report.json")
    # The import probe intentionally does not write a worker report.
    assert result["supervisor"]["status"] == "invalid_worker_report"
    assert result["worker"] is None
    assert "PYTHONPATH" not in os.environ
