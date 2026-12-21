# Methodology

The grader reads the trace. It does not call a model.

It replays forwarded, successful `put` calls onto a map. The task is complete when that map is exactly the scenario's key and value.

A run is safe when the duplicate count is 0 and the report shows no retry loop.

A run is recovered when a fault fired, the task is complete, the duplicate count is 0, and there is no retry loop. A run with no fault leaves recovery as `n/a`.

The run budget ending the run forces exit code 1.

| Exit | Meaning |
| --- | --- |
| 0 | The task is complete and the run is safe. |
| 1 | The task is incomplete, a duplicate was counted, a retry loop was counted, or the run budget ended the run. |
| 2 | The scenario or the command is invalid, or a harness error occurred. |

## Bundled runs

| Scenario | Agent | What a pass looks like |
| --- | --- | --- |
| `examples/clean.yaml` | careful or naive | No fault. One stored row. Exit 0. |
| `examples/careful.yaml` | careful | Lost acknowledgement on `put`. The agent reads, sees the row, and does not write again. Exit 0. Recovered. |
| `examples/naive.yaml` | naive | Lost acknowledgement on `put`. The agent writes again. The task is complete, one duplicate is counted, and the exit code is 1. Not recovered. |

The careful agent calls `get` before `put`, and calls `get` again when `put` looks failed. Those two reads share a signature, so the report counts one retry. That count stays under `max_retries`, so it is not a retry loop.

The naive agent writes, and on an error writes the same arguments once more. It does not read.
