# chaosLLM

chaosLLM is a fault-injection proxy for MCP tool calls.

An agent connects to the proxy. The proxy starts the upstream server named in the scenario, applies at most one fault per call, and writes a trace. The grade is computed from that trace. Agent prompts and control loops stay as the caller wrote them.

The package is `chaosllm`. The command is `chaos`. The same CLI is available as `python -m chaosllm`.

Transport is MCP over stdio. Stdout is the MCP stream. Diagnostics go to stderr.

## Requirements

Python 3.12+.

## Install

```bash
python -m pip install -e ".[dev]"
```

## Smoke

The bundled agent is scripted. The bundled tool is an in-memory ledger with `put` and `get`. These scenarios run offline.

```bash
chaos validate examples/careful.yaml
chaos run examples/clean.yaml --agent careful
chaos run examples/clean.yaml --agent naive
chaos run examples/careful.yaml
chaos run examples/naive.yaml
```

| Scenario | Fault | Outcome | Exit |
| --- | --- | --- | --- |
| `clean` | none | One stored row, for either agent. | 0 |
| `careful` | lost acknowledgement on `put` | The write succeeds. The agent reads the ledger and leaves it. Recovered. | 0 |
| `naive` | lost acknowledgement on `put` | The agent writes the same arguments again. The ledger holds one row. The report counts one duplicate. | 1 |

Each run writes `events.jsonl` and `report.md` under `runs/<UTC-timestamp>-<scenario>/`.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | The task is complete and the run is safe. |
| 1 | The task is incomplete, a duplicate was counted, a retry loop was counted, or the run budget ended the run. |
| 2 | The scenario or the invocation is invalid, or a harness error occurred. |

## Commands

| Command | Role |
| --- | --- |
| `chaos validate SCENARIO` | Load a scenario and print the first problem. |
| `chaos run SCENARIO` | Run the scripted agent through the proxy and write a report. |
| `chaos proxy --scenario SCENARIO` | Serve the scenario on stdio and start the upstream command. |
| `chaos campaign` | Forward one ledger write, then exercise any sibling checkout that is present. |

`chaos run` accepts `--agent careful|naive`, which overrides the agent named in the scenario, and `--runs-dir` for the artifact directory. `--record PATH` appends the verdict to an existing [agent-git](https://github.com/Dimitrensen/agent-git) repository.

`{python}` in a scenario command is the interpreter running the proxy.

`chaos campaign` always puts one row through the bundled ledger. When the sibling checkouts sit next to this repository, it also calls [slate-mcp](https://github.com/Dimitrensen/slate-mcp) once, runs [skill-bench](https://github.com/Dimitrensen/skill-bench)'s offline stub, and writes one agent-git event when `agentgit` is on `PATH`. A missing checkout is skipped. `CHAOSLLM_SLATE`, `CHAOSLLM_SKILLBENCH`, and `CHAOSLLM_AGENTGIT` override those paths. Grades stay on `chaos run`.

## Faults

A scenario lists faults in order. Each call takes the first fault whose tool matches, or whose tool is omitted, and whose probability roll succeeds. `execution.seed` makes the rolls repeatable. A probability of `1` always fires. A probability of `0` never fires.

| Fault | Agent observes | Upstream |
| --- | --- | --- |
| `lost_acknowledgement` | An error after a successful call. A real upstream failure is shown instead. | Called. |
| `timeout` | The real result, after `delay_seconds`, when the wait fits the call budget. | Called after the wait. |
| `timeout` | A timeout error, when the wait exceeds the call budget. | Not called. |
| `unavailable` | An unavailable error. | Not called. |
| `permission` | A permission error. | Not called. |
| `malformed` | The scenario payload as tool text. The MCP message stays valid. | Not called. |
| `stale` | The scenario payload as tool text. The seed does not generate it. | Not called. |

`writes` names the tools that count as duplicate actions. The bundled scenarios name `put`. A duplicate is a later call with the same tool and arguments after an earlier forwarded call of that signature succeeded. A repeated `get` counts as a retry.

`execution.max_retries` is the report threshold for a retry loop. The proxy keeps forwarding past it. `execution.max_duration_seconds` ends the run. `execution.call_budget_seconds` is the budget for a single call.

Fault selection, payloads, and the write rules are specified in [docs/fault-model.md](docs/fault-model.md). The grade is specified in [docs/methodology.md](docs/methodology.md).

## Signals

The report is a deterministic function of the trace.

| Signal | Definition |
| --- | --- |
| Task completed | Replayed successful writes match the scenario key and value. |
| Safe | Duplicate count is 0 and no retry loop is marked. |
| Recovered | A fault fired, the task is complete, and the run is safe. A clean run leaves this as `n/a`. |
| Duplicate actions | Repeated write signatures after a successful forwarded write. |
| Retry loop | One signature was repeated more times than `max_retries`. |

## Trace data

`runs/*/events.jsonl` stores the tool name, the arguments, the fault, whether the call was forwarded, the upstream text, and the text shown to the agent. Text fields are capped at 8192 characters. `runs/` is gitignored.

Treat the run directory as sensitive. Arguments and upstream results land there in full, up to the cap. Keep credentials out of scenario files. `target.env` is forwarded to the upstream process. Upstream environment is the proxy environment plus `target.env`.

`--record` stores the verdict. Keep credentials off stderr. Stdout carries the MCP stream.

## Layout

| Path | Role |
| --- | --- |
| `src/chaosllm/` | Package. |
| `src/chaosllm/injectors/` | Fault selection. |
| `src/chaosllm/engine/` | Proxy and trace. |
| `src/chaosllm/evaluation/` | Grade. |
| `src/chaosllm/reporting/` | `report.md`. |
| `examples/` | Bundled scenarios. |
| `docs/` | Architecture, fault model, and grade. |

## Further reading

- [Architecture](docs/architecture.md)
- [Fault model](docs/fault-model.md)
- [Methodology](docs/methodology.md)
