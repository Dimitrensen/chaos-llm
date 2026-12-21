# Architecture

chaosLLM is a stdio MCP proxy. An agent connects to `chaosllm proxy`. The proxy starts the upstream server named in the scenario and applies at most one fault to each tool call.

```text
agent
  |  MCP on stdio
chaosllm proxy
  |  MCP on stdio
upstream tool
```

`chaosllm run` uses that same path. It starts the proxy as a child process, connects a scripted agent to it, and the proxy starts the bundled ledger. Three processes, one scenario file.

The ledger keeps one row per key in memory for the life of its process. A second `put` for the same key replaces the value. It does not add a row.

## What the proxy records

Each tool call becomes one line in `events.jsonl`:

- the tool name and the arguments the agent sent
- which fault fired, if any
- whether the call was forwarded
- the upstream text, when the call was forwarded
- the text and error flag the agent was shown

Text fields are capped at 8192 characters. The run directory also gets `report.md`. `runs/` is gitignored.

Diagnostics from the proxy go to stderr. Stdout is the MCP stream.

## Commands

| Command | Role |
| --- | --- |
| `chaosllm validate` | Load a scenario and report the first problem. |
| `chaosllm run` | Scripted agent, proxy, ledger, then a report. |
| `chaosllm proxy` | Serve a scenario on stdio for any MCP client. |
| `chaosllm campaign` | One forwarded call to the ledger, plus sibling checkouts when they are present. |

`target.quiet: true` discards the upstream process's stderr. The campaign uses that for slate-mcp so a tool's own traceback does not take over the terminal. A tool error is still a line in the campaign output.

The campaign looks for `slate-mcp`, `skill-bench`, and `agent-git` next to this repository. `CHAOSLLM_SLATE`, `CHAOSLLM_SKILLBENCH`, and `CHAOSLLM_AGENTGIT` override those paths. A missing checkout is skipped. The campaign does not grade those projects.

`--record` writes one agent-git `decision_recorded` event containing the verdict. It does not write tool arguments. The `agentgit` binary has to be on `PATH`, and the path has to already be an agent-git repository.

## What this version does not do

It does not open a port. It does not call a model. It does not export OpenTelemetry. A fault is chosen per call from the scenario list. It does not follow a clock schedule.
