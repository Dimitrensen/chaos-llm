# Campaign

`chaosllm campaign` is a smoke test, not a grade of the other repositories.

It always puts one row through the bundled ledger. When a checkout is present it also:

- calls `list` once on slate-mcp, using a temporary `SLATE_DB`
- runs skill-bench's offline stub, writing that stub's report to a temporary directory
- writes one agent-git `decision_recorded` event into a temporary repository, when `agentgit` is on `PATH`

A missing checkout is skipped. The command is meant to be run from this repository, so the sibling directories are the ones next to it.
