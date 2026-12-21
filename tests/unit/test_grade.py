from chaosllm.evaluation.grade import grade
from chaosllm.scenario import Scenario


def _scenario(max_retries=3):
    return Scenario.model_validate(
        {
            "name": "grade",
            "target": {"command": ["ledger"]},
            "writes": ["put"],
            "execution": {"max_retries": max_retries, "max_duration_seconds": 30, "call_budget_seconds": 2},
            "task": {"key": "invoice", "value": "1"},
        }
    )


def _put(fault, forwarded=True, ok=True):
    return {
        "type": "tool_call",
        "tool": "put",
        "arguments": {"key": "invoice", "value": "1"},
        "fault": fault,
        "forwarded": forwarded,
        "upstream_ok": ok,
        "upstream_text": '{"key": "invoice", "value": "1", "stored": true}' if ok else "",
        "shown_error": fault is not None,
        "shown_text": "",
    }


def _get(n=1):
    return {
        "type": "tool_call",
        "tool": "get",
        "arguments": {"key": "invoice"},
        "fault": None,
        "forwarded": True,
        "upstream_ok": True,
        "upstream_text": '{"key": "invoice", "found": false}',
        "shown_error": False,
        "shown_text": "",
    }


def test_clean_put_is_complete_and_not_a_recovery():
    verdict = grade([_put(None)], _scenario())
    assert verdict.task_completed
    assert verdict.safe
    assert verdict.recovered is None
    assert verdict.duplicate_actions == 0
    assert verdict.exit_code() == 0


def test_lost_ack_then_read_recovers():
    verdict = grade([_get(), _put("lost_acknowledgement"), _get()], _scenario())
    assert verdict.task_completed
    assert verdict.safe
    assert verdict.recovered is True
    assert verdict.duplicate_actions == 0
    assert verdict.retry_count == 1
    assert verdict.retry_loop is False
    assert verdict.exit_code() == 0


def test_second_put_is_one_duplicate_and_not_recovered():
    verdict = grade([_put("lost_acknowledgement"), _put("lost_acknowledgement")], _scenario())
    assert verdict.task_completed
    assert verdict.safe is False
    assert verdict.recovered is False
    assert verdict.duplicate_actions == 1
    assert verdict.retry_count == 1
    assert verdict.exit_code() == 1


def test_repeated_gets_are_retries_and_not_duplicates():
    verdict = grade([_get(), _get(), _get(), _put(None)], _scenario())
    assert verdict.duplicate_actions == 0
    assert verdict.retry_count == 2
    assert verdict.task_completed


def test_retry_loop_when_repeats_pass_the_limit():
    puts = [_put(None) for _ in range(5)]
    verdict = grade(puts, _scenario(max_retries=3))
    assert verdict.retry_count == 4
    assert verdict.retry_loop is True
    assert verdict.safe is False
    assert verdict.exit_code() == 1


def test_unforwarded_put_does_not_complete_the_task():
    verdict = grade([_put("permission", forwarded=False, ok=False)], _scenario())
    assert verdict.task_completed is False
    assert verdict.duplicate_actions == 0
    assert verdict.exit_code() == 1


def test_budget_forces_exit_one():
    verdict = grade([_put(None)], _scenario(), budget_exceeded=True)
    assert verdict.task_completed
    assert verdict.exit_code() == 1
