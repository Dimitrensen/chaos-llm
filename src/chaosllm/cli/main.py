"""chaosllm validate, run, proxy, and campaign."""

from __future__ import annotations

import asyncio
from pathlib import Path

import typer

from chaosllm.campaign import run_campaign
from chaosllm.engine.proxy import main as serve_proxy
from chaosllm.errors import ChaosError
from chaosllm.runner import execute
from chaosllm.scenario import load_scenario

app = typer.Typer(add_completion=False, no_args_is_help=True, help="Fault-injection proxy for MCP tool calls.")


def main() -> None:
    app()


def _die(exc: ChaosError) -> None:
    typer.echo(f"chaosllm: {exc}", err=True)
    raise typer.Exit(code=exc.code)


@app.command()
def validate(
    scenario: Path = typer.Argument(..., exists=True, dir_okay=False, readable=True),
) -> None:
    """Check a scenario file."""

    try:
        loaded = load_scenario(scenario)
    except ChaosError as exc:
        _die(exc)
    typer.echo(f"{loaded.name} ok")


@app.command()
def run(
    scenario: Path = typer.Argument(..., exists=True, dir_okay=False, readable=True),
    agent: str | None = typer.Option(None, "--agent", help="careful or naive. Overrides the scenario."),
    runs_dir: Path = typer.Option(Path("runs"), "--runs-dir", help="Directory for events.jsonl and report.md."),
    record: Path | None = typer.Option(None, "--record", help="agent-git repository. Writes the verdict only."),
) -> None:
    """Run a scripted agent through the proxy and write a report."""

    try:
        result = asyncio.run(
            execute(scenario, agent=agent, runs_dir=runs_dir, record_repo=record)
        )
    except ChaosError as exc:
        _die(exc)
    typer.echo(result.run_dir)
    typer.echo(result.summary)
    raise typer.Exit(code=result.code)


@app.command()
def proxy(
    scenario: Path = typer.Option(..., "--scenario", exists=True, dir_okay=False, readable=True),
    events: Path | None = typer.Option(None, "--events", help="Append one JSON line per tool call."),
) -> None:
    """Serve the scenario on stdio and start the upstream command."""

    try:
        serve_proxy(scenario, events)
    except ChaosError as exc:
        _die(exc)


@app.command()
def campaign() -> None:
    """Call the local ledger, and any sibling tool that is present, through the proxy."""

    code, steps = run_campaign()
    for step in steps:
        typer.echo(f"{step.name}: {step.status} ({step.detail})")
    raise typer.Exit(code=code)
