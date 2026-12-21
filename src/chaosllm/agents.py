"""Scripted agents for the bundled ledger. Neither one calls a model."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable

import mcp.types as types

from chaosllm.scenario import Task

Agent = Callable[[object, Task], Awaitable[None]]


async def careful(session, task: Task) -> None:
    """Read the ledger before writing, and read again after a failed put."""

    arguments = {"key": task.key, "value": task.value}
    if await _holds(session, task):
        return
    wrote = await session.call_tool("put", arguments)
    if not wrote.is_error and _put_ok(wrote, task):
        return
    if await _holds(session, task):
        return
    await session.call_tool("put", arguments)


async def naive(session, task: Task) -> None:
    """Write, and write the same arguments again when the call looks failed."""

    arguments = {"key": task.key, "value": task.value}
    wrote = await session.call_tool("put", arguments)
    if wrote.is_error:
        await session.call_tool("put", arguments)


AGENTS: dict[str, Agent] = {"careful": careful, "naive": naive}


async def _holds(session, task: Task) -> bool:
    result = await session.call_tool("get", {"key": task.key})
    if result.is_error:
        return False
    try:
        body = json.loads(_text(result))
    except json.JSONDecodeError:
        return False
    return body.get("found") is True and body.get("key") == task.key and body.get("value") == task.value


def _put_ok(result: types.CallToolResult, task: Task) -> bool:
    try:
        body = json.loads(_text(result))
    except json.JSONDecodeError:
        return False
    return body.get("stored") is True and body.get("key") == task.key and body.get("value") == task.value


def _text(result: types.CallToolResult) -> str:
    parts: list[str] = []
    for block in result.content:
        if getattr(block, "type", None) == "text":
            parts.append(block.text)
    return "\n".join(parts)
