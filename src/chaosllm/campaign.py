"""One smoke pass across this repo and any sibling checkouts that are present."""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from chaosllm.engine.trace import read_events
from chaosllm.errors import ChaosError
from chaosllm.runner import proxy_session

_LEDGER = """\
name: campaign-ledger
description: One put through the proxy, with no fault.
target:
  command: ["{python}", "-m", "chaosllm.ledger"]
writes: ["put"]
execution:
  seed: 1
  max_retries: 3
  max_duration_seconds: 30
  call_budget_seconds: 2
task:
  key: campaign
  value: "1"
faults: []
"""


@dataclass(frozen=True)
class Step:
    name: str
    status: str
    detail: str


def default_roots() -> dict[str, Path]:
    projects = Path.cwd().parent
    return {
        "slate": Path(os.environ.get("CHAOSLLM_SLATE", projects / "slate-mcp")),
        "skillbench": Path(os.environ.get("CHAOSLLM_SKILLBENCH", projects / "skill-bench")),
        "agentgit": Path(os.environ.get("CHAOSLLM_AGENTGIT", projects / "agent-git")),
    }


def run_campaign(roots: dict[str, Path] | None = None) -> tuple[int, list[Step]]:
    chosen = roots or default_roots()
    steps = [
        _ledger(),
        _slate(chosen["slate"]),
        _skillbench(chosen["skillbench"]),
        _agentgit(chosen["agentgit"]),
    ]
    failed = any(step.status == "failed" for step in steps)
    return (1 if failed else 0), steps


def _ledger() -> Step:
    try:
        forwarded = asyncio.run(_ledger_call())
    except (ChaosError, OSError, RuntimeError) as exc:
        return Step("ledger", "failed", str(exc)[:300])
    if not forwarded:
        return Step("ledger", "failed", "put was not forwarded")
    return Step("ledger", "ok", "one put forwarded")


async def _ledger_call() -> bool:
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        scenario = root / "scenario.yaml"
        events = root / "events.jsonl"
        scenario.write_text(_LEDGER, encoding="utf-8")
        async with proxy_session(scenario, events) as session:
            await session.call_tool("put", {"key": "campaign", "value": "1"})
        rows = read_events(events)
    return any(row.get("tool") == "put" and row.get("forwarded") and row.get("upstream_ok") for row in rows)


def _slate(root: Path) -> Step:
    if not root.is_dir():
        return Step("slate-mcp", "skipped", "checkout not present")
    command = _slate_command(root)
    if command is None:
        return Step("slate-mcp", "skipped", "slate is not on PATH and the checkout has no server module")
    try:
        called = asyncio.run(_slate_call(root, command))
    except (ChaosError, OSError, RuntimeError) as exc:
        return Step("slate-mcp", "failed", str(exc)[:300])
    if called == "missed":
        return Step("slate-mcp", "failed", "list was not forwarded")
    if called == "error":
        return Step("slate-mcp", "ok", "one list call forwarded; the tool returned an error")
    return Step("slate-mcp", "ok", "one list call forwarded")


def _slate_command(root: Path) -> list[str] | None:
    binary = shutil.which("slate") or shutil.which("slate-mcp")
    if binary:
        return [binary]
    if (root / "src" / "slate_mcp" / "__main__.py").is_file():
        return [sys.executable, "-m", "slate_mcp"]
    return None


async def _slate_call(root: Path, command: list[str]) -> str:
    with tempfile.TemporaryDirectory() as raw:
        work = Path(raw)
        database = work / "slate.db"
        pythonpath = str(root / "src")
        scenario = work / "scenario.yaml"
        events = work / "events.jsonl"
        scenario.write_text(
            "\n".join(
                [
                    "name: campaign-slate",
                    "description: One list call.",
                    "target:",
                    "  command:",
                    *[f'    - "{_yaml(part)}"' for part in command],
                    "  quiet: true",
                    "  env:",
                    f'    SLATE_DB: "{_yaml(str(database))}"',
                    f'    PYTHONPATH: "{_yaml(pythonpath)}"',
                    "writes: []",
                    "execution:",
                    "  seed: 1",
                    "  max_retries: 3",
                    "  max_duration_seconds: 30",
                    "  call_budget_seconds: 2",
                    "task:",
                    "  key: unused",
                    "  value: unused",
                    "faults: []",
                    "",
                ]
            ),
            encoding="utf-8",
        )
        async with proxy_session(scenario, events) as session:
            await session.call_tool("list", {})
        rows = read_events(events)
    forwarded = [row for row in rows if row.get("tool") == "list" and row.get("forwarded")]
    if not forwarded:
        return "missed"
    if not forwarded[0].get("upstream_ok"):
        return "error"
    return "ok"


def _skillbench(root: Path) -> Step:
    if not root.is_dir():
        return Step("skill-bench", "skipped", "checkout not present")
    suite = root / "suites" / "v0"
    fixtures = root / "tests" / "fixtures"
    if not suite.is_dir() or not fixtures.is_dir():
        return Step("skill-bench", "skipped", "offline suite not present")
    with tempfile.TemporaryDirectory() as raw:
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "skillbench",
                "run",
                "--suite",
                "suites/v0",
                "--model",
                "offline-stub",
                "--offline",
                "--skills-root",
                "tests/fixtures",
                "--reports-dir",
                raw,
            ],
            cwd=root,
            env={**os.environ, "PYTHONPATH": str(root / "src")},
            capture_output=True,
            text=True,
            check=False,
        )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "offline stub failed").strip()
        return Step("skill-bench", "failed", detail[:300])
    return Step("skill-bench", "ok", "offline stub finished")


def _agentgit(root: Path) -> Step:
    if not root.is_dir():
        return Step("agent-git", "skipped", "checkout not present")
    binary = shutil.which("agentgit")
    if not binary:
        return Step("agent-git", "skipped", "agentgit not on PATH")
    with tempfile.TemporaryDirectory() as raw:
        parent = Path(raw)
        init = subprocess.run(
            [binary, "init", "campaign"],
            cwd=parent,
            capture_output=True,
            text=True,
            check=False,
        )
        if init.returncode != 0:
            detail = (init.stderr or init.stdout or "init failed").strip()
            return Step("agent-git", "failed", detail[:300])
        repo = parent / "campaign"
        recorded = subprocess.run(
            [
                binary,
                "--json",
                "record",
                "start",
                "--agent",
                "chaosllm",
                "--task",
                "campaign",
            ],
            cwd=repo,
            capture_output=True,
            text=True,
            check=False,
        )
        if recorded.returncode != 0:
            detail = (recorded.stderr or recorded.stdout or "record start failed").strip()
            return Step("agent-git", "failed", detail[:300])
        event = subprocess.run(
            [
                binary,
                "--json",
                "record",
                "event",
                "--type",
                "decision_recorded",
                "--agent",
                "chaosllm",
                "--payload",
                '{"scenario":"campaign"}',
            ],
            cwd=repo,
            capture_output=True,
            text=True,
            check=False,
        )
        subprocess.run([binary, "record", "stop"], cwd=repo, capture_output=True, text=True, check=False)
    if event.returncode != 0:
        detail = (event.stderr or event.stdout or "record event failed").strip()
        return Step("agent-git", "failed", detail[:300])
    return Step("agent-git", "ok", "one decision event written")


def _yaml(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')
