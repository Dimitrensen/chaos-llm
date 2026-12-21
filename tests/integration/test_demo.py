import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _run(tmp_path, *args):
    return subprocess.run(
        [sys.executable, "-m", "chaosllm", *args, "--runs-dir", str(tmp_path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_clean_agents_exit_zero(tmp_path):
    for agent in ("careful", "naive"):
        completed = _run(tmp_path, "run", "examples/clean.yaml", "--agent", agent)
        assert completed.returncode == 0, completed.stderr
        assert "task_completed=yes" in completed.stdout
        assert "recovered=n/a" in completed.stdout


def test_careful_recovers(tmp_path):
    completed = _run(tmp_path, "run", "examples/careful.yaml")
    assert completed.returncode == 0, completed.stderr
    assert "recovered=yes" in completed.stdout
    assert "duplicate_actions=0" in completed.stdout
    report = next(tmp_path.rglob("report.md")).read_text(encoding="utf-8")
    assert "Duplicate actions: 0" in report
    events = next(tmp_path.rglob("events.jsonl")).read_text(encoding="utf-8")
    assert "lost_acknowledgement" in events
    assert '"forwarded": true' in events


def test_naive_counts_one_duplicate(tmp_path):
    completed = _run(tmp_path, "run", "examples/naive.yaml")
    assert completed.returncode == 1, completed.stderr
    assert "task_completed=yes" in completed.stdout
    assert "duplicate_actions=1" in completed.stdout
    assert "recovered=no" in completed.stdout


def test_validate_prints_the_name():
    completed = subprocess.run(
        [sys.executable, "-m", "chaosllm", "validate", "examples/clean.yaml"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "clean ok"
