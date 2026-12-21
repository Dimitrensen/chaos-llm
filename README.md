# chaosLLM

chaosLLM is a fault-injection proxy for MCP tool calls.

An agent connects to chaosLLM instead of connecting to its tool. chaosLLM starts that tool, can change what the agent sees, and writes down what happened. The agent's prompts and loop are not modified.

The command is `chaosllm`. The package is `chaosllm`.

It is a local test harness. It is not a chat UI, not a model, and not a dashboard.

## What it is not

- It does not open a port.
- It does not call a cloud API, and the demo does not read an API key.
- It does not need [agent-git](https://github.com/Dimitrensen/agent-git), [skill-bench](https://github.com/Dimitrensen/skill-bench), or [slate-mcp](https://github.com/Dimitrensen/slate-mcp). Those checkouts are optional and the campaign skips whatever is missing.
- It does not judge a run with a model. The grade comes from the trace.

## Install

Python 3.12+.

```bash
python -m pip install -e ".[dev]"
```

## Demo

No API key. The agent is scripted. The tool is an in-memory ledger with `put` and `get`.

```bash
chaosllm validate examples/careful.yaml
chaosllm run examples/clean.yaml --agent careful
chaosllm run examples/clean.yaml --agent naive
chaosllm run examples/careful.yaml
chaosllm run examples/naive.yaml
```

`clean` forwards every call. Both agents store one row and exit 0.

`careful` injects a lost acknowledgement on `put`. The write succeeds, the agent is shown an error, it reads the ledger, and it does not write again. Exit 0.

`naive` injects the same fault. The agent writes the same arguments again. The ledger still holds one row, the report counts one duplicate action, and the process exits 1. That exit code is the result, not a crash.

Each run writes `events.jsonl` and `report.md` under `runs/`.

## Commands

```text
chaosllm validate examples/careful.yaml
chaosllm run examples/careful.yaml
chaosllm run examples/clean.yaml --agent naive
chaosllm proxy --scenario examples/clean.yaml
chaosllm campaign
```

`proxy` speaks MCP on stdout and starts the upstream command from the scenario. `{python}` in that command is the interpreter running chaosLLM. Diagnostics go to stderr.

`campaign` puts one row through the ledger. If the sibling checkouts are next to this repository, it also calls slate-mcp once, runs skill-bench's offline stub, and writes one agent-git event when `agentgit` is on `PATH`. It does not grade those projects.

`--record PATH` writes the verdict into an existing agent-git repository. It does not write tool arguments.

Exit codes: `0` the task is complete and the run is safe, `1` it is not, `2` the scenario or the command is wrong.

## Faults

A scenario lists faults in order. Each call takes the first fault whose probability roll succeeds. The seed makes the rolls repeatable.

| Fault | Effect |
| --- | --- |
| `lost_acknowledgement` | The tool runs. The agent is shown an error. |
| `timeout` | The proxy waits, then returns the real result, when the wait fits the call budget. Otherwise it returns a timeout and does not call the tool. |
| `unavailable` | An MCP error. The tool is not called. |
| `permission` | A permission error. The tool is not called. |
| `malformed` | The scenario payload is returned as the tool text. The MCP message stays valid. |
| `stale` | The scenario payload is returned as the tool text. The seed does not invent it. |

`put` is the write the demo counts. A second `put` with the same arguments, after the first one succeeded, is one duplicate. A repeated `get` is a retry and is not a duplicate. The proxy keeps forwarding after `max_retries`. That number is what the report uses to mark a retry loop. `max_duration_seconds` is what ends a run.

Details are in [docs/fault-model.md](docs/fault-model.md) and [docs/methodology.md](docs/methodology.md).

## Secrets

The demo has no API key and opens no network connection.

`runs/*/events.jsonl` stores every tool argument and every upstream result. A tool that receives a token will copy that token into the run directory. `runs/` is gitignored. Do not commit a scenario that contains a credential. `target.env` is passed through to the upstream process, so it is a poor place for a secret too.

`--record` stores the verdict, not the arguments. The proxy's stdout is the MCP stream. Keep stderr free of secrets as well. chaosLLM does not read `.env`.

## Layout

`src/chaosllm/` is the package. `injectors/` chooses a fault. `engine/` is the proxy and the trace. `evaluation/` grades the trace. `reporting/` writes the markdown. `examples/` are the three demo scenarios. `docs/` explains the architecture, the faults, and the grade.

## License

MIT. Copyright Dimitrios Alexiou.
