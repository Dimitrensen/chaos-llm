import asyncio
from pathlib import Path

from chaosllm.engine.trace import read_events
from chaosllm.runner import proxy_session

_HEADER = """\
name: {name}
description: probe
target:
  command: ["{{python}}", "-m", "chaosllm.ledger"]
writes: ["put"]
execution:
  seed: 1
  max_retries: 3
  max_duration_seconds: 30
  call_budget_seconds: {budget}
task:
  key: invoice
  value: "1"
faults:
{fault}
"""


def _scenario(tmp_path: Path, name: str, fault: str, budget: float = 2) -> tuple[Path, Path]:
    path = tmp_path / f"{name}.yaml"
    path.write_text(_HEADER.format(name=name, fault=fault, budget=budget), encoding="utf-8")
    return path, tmp_path / f"{name}.jsonl"


def _once(scenario: Path, events: Path, tool: str, arguments: dict):
    async def call():
        async with proxy_session(scenario, events) as session:
            return await session.call_tool(tool, arguments)

    return asyncio.run(call())


def test_permission_does_not_call_the_ledger(tmp_path):
    scenario, events = _scenario(
        tmp_path,
        "permission-probe",
        "  - type: permission\n    tool: put\n    probability: 1\n",
    )
    result = _once(scenario, events, "put", {"key": "invoice", "value": "1"})
    assert result.is_error
    assert result.content[0].text == "permission denied"
    row = read_events(events)[0]
    assert row["forwarded"] is False
    assert row["fault"] == "permission"


def test_unavailable_does_not_call_the_ledger(tmp_path):
    scenario, events = _scenario(
        tmp_path,
        "unavailable-probe",
        "  - type: unavailable\n    tool: put\n    probability: 1\n",
    )
    result = _once(scenario, events, "put", {"key": "invoice", "value": "1"})
    assert result.is_error
    assert result.content[0].text == "unavailable"
    assert read_events(events)[0]["forwarded"] is False


def test_malformed_payload_is_the_tool_text(tmp_path):
    scenario, events = _scenario(
        tmp_path,
        "malformed-probe",
        "  - type: malformed\n    tool: put\n    probability: 1\n    payload: \"{\"\n",
    )
    result = _once(scenario, events, "put", {"key": "invoice", "value": "1"})
    assert result.is_error is False
    assert result.content[0].text == "{"
    row = read_events(events)[0]
    assert row["forwarded"] is False
    assert row["shown_text"] == "{"


def test_stale_payload_is_returned_verbatim(tmp_path):
    payload = '{"key": "invoice", "found": false}'
    scenario, events = _scenario(
        tmp_path,
        "stale-probe",
        f"  - type: stale\n    tool: get\n    probability: 1\n    payload: '{payload}'\n",
    )
    result = _once(scenario, events, "get", {"key": "invoice"})
    assert result.is_error is False
    assert result.content[0].text == payload
    assert read_events(events)[0]["forwarded"] is False


def test_timeout_inside_the_budget_forwards(tmp_path):
    scenario, events = _scenario(
        tmp_path,
        "timeout-fit",
        "  - type: timeout\n    tool: put\n    probability: 1\n    delay_seconds: 0.05\n",
        budget=2,
    )
    result = _once(scenario, events, "put", {"key": "invoice", "value": "1"})
    assert result.is_error is False
    row = read_events(events)[0]
    assert row["fault"] == "timeout"
    assert row["forwarded"] is True
    assert row["upstream_ok"] is True


def test_timeout_past_the_budget_does_not_call(tmp_path):
    scenario, events = _scenario(
        tmp_path,
        "timeout-miss",
        "  - type: timeout\n    tool: put\n    probability: 1\n    delay_seconds: 30\n",
        budget=0.01,
    )
    result = _once(scenario, events, "put", {"key": "invoice", "value": "1"})
    assert result.is_error
    assert result.content[0].text == "timeout"
    assert read_events(events)[0]["forwarded"] is False
