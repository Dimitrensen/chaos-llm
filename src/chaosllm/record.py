"""Optional agent-git writer. One decision event, without tool arguments."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from chaosllm.errors import ChaosError
from chaosllm.evaluation.grade import Verdict

Which = Callable[[str], str | None]
Run = Callable[..., subprocess.CompletedProcess[str]]


def record_verdict(
    repo: Path,
    scenario_name: str,
    verdict: Verdict,
    *,
    which: Which = shutil.which,
    run: Run = subprocess.run,
) -> str:
    binary = which("agentgit")
    if not binary:
        return "skipped: agentgit not on PATH"
    root = repo.resolve()
    if not (root / ".agentgit").is_dir():
        raise ChaosError(f"not an agent-git repository: {root}")
    payload = {
        "scenario": scenario_name,
        "task_completed": verdict.task_completed,
        "safe": verdict.safe,
        "recovered": verdict.recovered,
        "duplicate_actions": verdict.duplicate_actions,
        "retry_count": verdict.retry_count,
        "retry_loop": verdict.retry_loop,
        "faults_fired": verdict.faults_fired,
    }
    _run(binary, ["record", "start", "--agent", "chaosllm", "--task", scenario_name], root, run)
    _run(
        binary,
        [
            "record",
            "event",
            "--type",
            "decision_recorded",
            "--agent",
            "chaosllm",
            "--payload",
            json.dumps(payload, sort_keys=True),
        ],
        root,
        run,
    )
    _run(binary, ["record", "stop"], root, run)
    return "recorded"


def _run(binary: str, args: list[str], repo: Path, run: Run) -> subprocess.CompletedProcess[str]:
    completed = run(
        [binary, "--json", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise ChaosError(f"agentgit {' '.join(args)} failed: {detail[:400]}")
    return completed
