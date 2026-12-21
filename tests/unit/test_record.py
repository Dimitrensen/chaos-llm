import json
from pathlib import Path

import pytest

from chaosllm.errors import ChaosError
from chaosllm.evaluation.grade import Verdict
from chaosllm.record import record_verdict


def _verdict():
    return Verdict(
        task_completed=True,
        safe=True,
        recovered=True,
        duplicate_actions=0,
        retry_count=1,
        retry_loop=False,
        faults_fired=1,
        calls=3,
        budget_exceeded=False,
    )


def test_missing_binary_is_a_skip(tmp_path):
    note = record_verdict(tmp_path, "demo", _verdict(), which=lambda _name: None)
    assert note.startswith("skipped")


def test_missing_repository_is_an_error(tmp_path):
    with pytest.raises(ChaosError):
        record_verdict(tmp_path, "demo", _verdict(), which=lambda _name: "agentgit")


def test_one_decision_event_without_tool_arguments(tmp_path):
    repo = tmp_path / "repo"
    (repo / ".agentgit").mkdir(parents=True)
    calls = []

    def run(argv, cwd, capture_output, text, check):
        calls.append(argv)
        class _Done:
            returncode = 0
            stdout = ""
            stderr = ""
        return _Done()

    note = record_verdict(repo, "lost-ack-careful", _verdict(), which=lambda _name: "agentgit", run=run)
    assert note == "recorded"
    assert calls[0][1:] == ["--json", "record", "start", "--agent", "chaosllm", "--task", "lost-ack-careful"]
    event = calls[1]
    assert "--type" in event and event[event.index("--type") + 1] == "decision_recorded"
    payload = json.loads(event[event.index("--payload") + 1])
    assert payload["scenario"] == "lost-ack-careful"
    assert payload["duplicate_actions"] == 0
    assert "arguments" not in payload
    assert calls[2][1:] == ["--json", "record", "stop"]
