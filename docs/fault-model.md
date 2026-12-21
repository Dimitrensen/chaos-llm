# Fault model

A scenario lists faults in order. For each tool call, chaosLLM considers the faults whose `tool` matches, or whose `tool` is omitted. The first fault whose probability roll succeeds is the one that applies. A fault for a different tool does not consume a roll.

The roll comes from `execution.seed`. The same seed and the same call sequence produce the same faults. A probability of `1` always fires. A probability of `0` never fires.

`execution.call_budget_seconds` is the budget for a single call. `execution.max_duration_seconds` is the budget for the whole run. `execution.max_retries` is a grade, not a cutoff: the proxy still forwards a call after the report would call the behaviour a retry loop.

| Fault | What the agent is shown | Upstream |
| --- | --- | --- |
| `lost_acknowledgement` | An MCP tool error, `acknowledgement lost`, after the tool has succeeded. If the tool itself failed, that failure is shown instead. | Called. |
| `timeout` | The real result, after `delay_seconds`, when the delay fits the call budget. | Called after the wait. |
| `timeout` | An MCP tool error, `timeout`, when the delay does not fit the call budget. | Not called. |
| `unavailable` | An MCP tool error, `unavailable`. | Not called. |
| `permission` | An MCP tool error, `permission denied`. | Not called. |
| `malformed` | The scenario `payload` as the tool result text. The MCP message itself stays valid. | Not called. |
| `stale` | The scenario `payload` as the tool result text. The seed does not invent this text. | Not called. |

An MCP tool error is a tool result with `is_error` set. It is not a broken JSON-RPC session.

When the tool's output schema is a single required string field named `result`, a payload fault also fills that field. A client that checks the schema still receives the payload. The payload is the string. For `malformed`, that string is not valid JSON.

## Writes

`writes` names the tools that can count as duplicate actions. The bundled scenarios name `put`.

A duplicate is a later call with the same tool and the same arguments, after an earlier forwarded call of that signature succeeded. The ledger still holds one row. The trace holds one record of each call. The report's duplicate count goes up by one. A repeated `get` is a retry, and it is not a duplicate.

A retry is any call after the first with the same tool and the same arguments. When that number for one signature is greater than `max_retries`, the report marks a retry loop.
