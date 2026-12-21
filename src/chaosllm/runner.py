"""Start the proxy, run a scripted agent, and grade the trace."""

from __future__ import annotations

import asyncio
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from mcp import ClientSession, StdioServerParameters, stdio_client

from chaosllm.agents import AGENTS
from chaosllm.engine.trace import read_events
from chaosllm.errors import ChaosError
from chaosllm.evaluation.grade import grade
from chaosllm.record import record_verdict
from chaosllm.reporting.report import render, summary
from chaosllm.scenario import AgentName, load_scenario


@dataclass(frozen=True)
class RunResult:
    code: int
    run_dir: Path
    summary: str


@asynccontextmanager
async def proxy_session(scenario_path: Path, events_path: Path) -> AsyncIterator[ClientSession]:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "chaosllm", "proxy", "--scenario", str(scenario_path), "--events", str(events_path)],
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            await session.list_tools()
            yield session


async def execute(
    scenario_path: Path,
    *,
    agent: str | None,
    runs_dir: Path,
    record_repo: Path | None,
) -> RunResult:
    scenario = load_scenario(scenario_path)
    chosen = _agent(agent, scenario.agent)
    run_dir = _run_dir(runs_dir, scenario.name)
    events_path = run_dir / "events.jsonl"
    budget_exceeded = False
    try:
        async with proxy_session(scenario_path, events_path) as session:
            try:
                await asyncio.wait_for(
                    AGENTS[chosen](session, scenario.task),
                    scenario.execution.max_duration_seconds,
                )
            except TimeoutError:
                budget_exceeded = True
    except OSError as exc:
        raise ChaosError(f"proxy failed to start: {exc}") from exc
    events = read_events(events_path)
    verdict = grade(events, scenario, budget_exceeded=budget_exceeded)
    note = None
    if record_repo is not None:
        note = record_verdict(record_repo, scenario.name, verdict)
    report_path = run_dir / "report.md"
    report_path.write_text(render(scenario, verdict, events, record_note=note), encoding="utf-8")
    return RunResult(code=verdict.exit_code(), run_dir=run_dir, summary=summary(verdict))


def _agent(flag: str | None, declared: AgentName | None) -> AgentName:
    chosen = flag or declared
    if chosen not in AGENTS:
        raise ChaosError("pass --agent careful or --agent naive")
    return chosen  # type: ignore[return-value]


def _run_dir(runs_dir: Path, name: str) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    candidate = runs_dir / f"{stamp}-{name}"
    suffix = 2
    while candidate.exists():
        candidate = runs_dir / f"{stamp}-{name}-{suffix}"
        suffix += 1
    candidate.mkdir(parents=True)
    return candidate
