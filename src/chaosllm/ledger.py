"""In-memory ledger served over MCP stdio.

One successful put keeps one row for that key. A second put with the same
key replaces the value and does not add a row. The process forgets the
ledger when it exits.
"""

from __future__ import annotations

import json

from mcp.server.mcpserver import MCPServer

_rows: dict[str, str] = {}
server = MCPServer("chaosllm-ledger", log_level="WARNING")


@server.tool()
def put(key: str, value: str) -> str:
    """Store one value for a key."""

    _rows[key] = value
    return json.dumps({"key": key, "value": value, "stored": True})


@server.tool()
def get(key: str) -> str:
    """Read the value stored for a key."""

    if key not in _rows:
        return json.dumps({"key": key, "found": False})
    return json.dumps({"key": key, "value": _rows[key], "found": True})


def main() -> None:
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
