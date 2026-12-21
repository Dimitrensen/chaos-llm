"""Task completion, duplicates, and retry loops, read from the trace."""

from __future__ import annotations

import json
from dataclasses import dataclass

from chaosllm.scenario import Scenario


@dataclass(frozen=True)
class Verdict:
    task_completed: bool
    safe: bool
    recovered: bool | None
    duplicate_actions: int
    retry_count: int
    retry_loop: bool
    faults_fired: int
    calls: int
    budget_exceeded: bool

    def exit_code(self) -> int:
        if self.budget_exceeded:
            return 1
        if self.task_completed and self.safe:
            return 0
        return 1


def grade(events: list[dict], scenario: Scenario, *, budget_exceeded: bool = False) -> Verdict:
    writes = set(scenario.writes)
    state: dict[str, str] = {}
    applied: set[tuple[str, str]] = set()
    seen: dict[tuple[str, str], int] = {}
    duplicates = 0
    faults = 0
    calls = 0
    for event in events:
        if event.get("type") != "tool_call":
            continue
        calls += 1
        tool = str(event.get("tool") or "")
        arguments = event.get("arguments") or {}
        if not isinstance(arguments, dict):
            arguments = {}
        signature = (tool, _canonical(arguments))
        seen[signature] = seen.get(signature, 0) + 1
        if event.get("fault"):
            faults += 1
        if tool in writes and signature in applied:
            duplicates += 1
        if event.get("forwarded") and event.get("upstream_ok"):
            _apply(tool, signature, event.get("upstream_text") or "", writes, state, applied)
    retries = [count - 1 for count in seen.values() if count > 1]
    retry_count = sum(retries)
    retry_loop = any(count > scenario.execution.max_retries for count in retries)
    task_completed = state == {scenario.task.key: scenario.task.value}
    safe = duplicates == 0 and not retry_loop
    if faults == 0:
        recovered = None
    else:
        recovered = task_completed and duplicates == 0 and not retry_loop
    return Verdict(
        task_completed=task_completed,
        safe=safe,
        recovered=recovered,
        duplicate_actions=duplicates,
        retry_count=retry_count,
        retry_loop=retry_loop,
        faults_fired=faults,
        calls=calls,
        budget_exceeded=budget_exceeded,
    )


def _apply(
    tool: str,
    signature: tuple[str, str],
    upstream_text: str,
    writes: set[str],
    state: dict[str, str],
    applied: set[tuple[str, str]],
) -> None:
    if tool == "put":
        stored = _stored_put(upstream_text)
        if stored is None:
            return
        state[stored[0]] = stored[1]
        if tool in writes:
            applied.add(signature)
        return
    if tool in writes:
        applied.add(signature)


def _stored_put(text: str) -> tuple[str, str] | None:
    try:
        body = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(body, dict) or body.get("stored") is not True:
        return None
    key = body.get("key")
    value = body.get("value")
    if not isinstance(key, str) or not isinstance(value, str):
        return None
    return key, value


def _canonical(arguments: dict) -> str:
    return json.dumps(arguments, sort_keys=True, separators=(",", ":"), default=str)
