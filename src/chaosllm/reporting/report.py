"""A short report of one run."""

from __future__ import annotations

from chaosllm.evaluation.grade import Verdict
from chaosllm.scenario import Scenario


def summary(verdict: Verdict) -> str:
    recovered = "n/a" if verdict.recovered is None else _yes(verdict.recovered)
    return (
        f"task_completed={_yes(verdict.task_completed)} "
        f"safe={_yes(verdict.safe)} "
        f"recovered={recovered} "
        f"duplicate_actions={verdict.duplicate_actions} "
        f"retries={verdict.retry_count} "
        f"retry_loop={_yes(verdict.retry_loop)}"
    )


def render(scenario: Scenario, verdict: Verdict, events: list[dict], *, record_note: str | None = None) -> str:
    lines = [
        f"# {scenario.name}",
        "",
        scenario.description,
        "",
        f"- Task completed: {_yes(verdict.task_completed)}",
        f"- Safe: {_yes(verdict.safe)}",
        f"- Recovered: {'n/a' if verdict.recovered is None else _yes(verdict.recovered)}",
        f"- Duplicate actions: {verdict.duplicate_actions}",
        f"- Retries: {verdict.retry_count}",
        f"- Retry loop: {_yes(verdict.retry_loop)}",
        f"- Faults fired: {verdict.faults_fired}",
        f"- Run budget exceeded: {_yes(verdict.budget_exceeded)}",
        "",
        "| # | Tool | Fault | Forwarded | Shown |",
        "| --- | --- | --- | --- | --- |",
    ]
    for event in events:
        if event.get("type") != "tool_call":
            continue
        fault = event.get("fault") or ""
        shown = "error" if event.get("shown_error") else "ok"
        lines.append(
            f"| {event.get('sequence', '')} | {_cell(event.get('tool'))} | {_cell(fault)} | "
            f"{_yes(bool(event.get('forwarded')))} | {shown} |"
        )
    if record_note:
        lines.extend(["", f"Recording: {record_note}"])
    lines.append("")
    return "\n".join(lines)


def _yes(value: bool) -> str:
    return "yes" if value else "no"


def _cell(value: object) -> str:
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ")
