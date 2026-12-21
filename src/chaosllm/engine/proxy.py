"""MCP stdio proxy. The client speaks to chaosLLM. chaosLLM speaks to the upstream server."""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import mcp.types as types
from mcp import ClientSession, StdioServerParameters, stdio_client, stdio_server
from mcp.server.lowlevel import Server

from chaosllm import __version__
from chaosllm.engine.trace import Trace, clip
from chaosllm.errors import ChaosError
from chaosllm.injectors.plan import choose, plan_for, seeded
from chaosllm.scenario import Scenario, load_scenario

_FORWARDS = frozenset({"forward", "forward_then_error", "wait_then_forward"})


def configure_stdio() -> None:
    """Keep diagnostics off the MCP stream."""

    logging.basicConfig(level=logging.WARNING, stream=sys.stderr, force=True)


async def serve(scenario: Scenario, events_path: Path | None) -> None:
    rng = seeded(scenario.execution.seed)
    trace = Trace(events_path)
    lock = asyncio.Lock()
    env = {**os.environ, **scenario.target.env} if scenario.target.env else None
    params = StdioServerParameters(
        command=scenario.target.command[0],
        args=scenario.target.command[1:],
        env=env,
    )
    try:
        with _quiet(scenario.target.quiet) as errlog:
            await _serve_child(params, errlog, scenario, trace, rng, lock)
    except OSError as exc:
        raise ChaosError(f"upstream failed to start: {exc}") from exc


async def _serve_child(params, errlog, scenario: Scenario, trace: Trace, rng, lock) -> None:
    async with stdio_client(params, errlog=errlog) as (upstream_read, upstream_write):
        async with ClientSession(upstream_read, upstream_write) as upstream:
            await upstream.initialize()
            listed = await upstream.list_tools()
            schemas = {tool.name: tool.output_schema for tool in listed.tools}

            async def on_list_tools(_ctx, _params):
                return types.ListToolsResult(tools=list(listed.tools))

            async def on_call_tool(_ctx, call):
                async with lock:
                    return await _handle(upstream, scenario, schemas, rng, trace, call)

            server = Server(
                "chaosllm",
                version=__version__,
                on_list_tools=on_list_tools,
                on_call_tool=on_call_tool,
            )
            async with stdio_server() as (read_stream, write_stream):
                await server.run(
                    read_stream,
                    write_stream,
                    server.create_initialization_options(),
                )


@contextmanager
def _quiet(enabled: bool) -> Iterator[object]:
    if not enabled:
        yield sys.stderr
        return
    handle = open(os.devnull, "w", encoding="utf-8")
    try:
        yield handle
    finally:
        handle.close()


async def _handle(upstream, scenario: Scenario, schemas, rng, trace: Trace, call) -> types.CallToolResult:
    name = call.name
    arguments = dict(call.arguments or {})
    fault = choose(scenario.faults, name, rng)
    plan = plan_for(fault, scenario.execution.call_budget_seconds)
    forwarded = False
    upstream_ok = False
    upstream_text = ""
    if plan.action in _FORWARDS:
        if plan.delay_seconds:
            await asyncio.sleep(plan.delay_seconds)
        result = await upstream.call_tool(name, arguments)
        forwarded = True
        upstream_ok = not result.is_error
        upstream_text = _text(result)
        shown = result
        if plan.action == "forward_then_error" and upstream_ok:
            shown = _error(plan.message or "acknowledgement lost")
    elif plan.action == "error":
        shown = _error(plan.message or "error")
    else:
        shown = _payload(plan.payload or "", schemas.get(name))
    trace.append(
        {
            "type": "tool_call",
            "tool": name,
            "arguments": arguments,
            "fault": plan.fault,
            "forwarded": forwarded,
            "upstream_ok": upstream_ok,
            "upstream_text": clip(upstream_text),
            "shown_error": shown.is_error,
            "shown_text": clip(_text(shown)),
        }
    )
    return shown


def _error(message: str) -> types.CallToolResult:
    return types.CallToolResult(content=[types.TextContent(type="text", text=message)], is_error=True)


def _payload(payload: str, output_schema: dict | None) -> types.CallToolResult:
    if _string_result_schema(output_schema):
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=payload)],
            structured_content={"result": payload},
            is_error=False,
        )
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=payload)],
        is_error=False,
    )


def _string_result_schema(schema: dict | None) -> bool:
    if not schema:
        return False
    properties = schema.get("properties") or {}
    required = schema.get("required") or []
    result = properties.get("result") or {}
    return required == ["result"] and result.get("type") == "string"


def _text(result: types.CallToolResult) -> str:
    parts: list[str] = []
    for block in result.content:
        if getattr(block, "type", None) == "text":
            parts.append(block.text)
    return "\n".join(parts)


def main(scenario_path: Path, events_path: Path | None) -> None:
    configure_stdio()
    scenario = load_scenario(scenario_path)
    try:
        asyncio.run(serve(scenario, events_path))
    except ChaosError:
        raise
    except KeyboardInterrupt:
        raise ChaosError("interrupted", code=2) from None
