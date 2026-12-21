"""Choose at most one fault for a call, then describe what the proxy should do."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Literal, Protocol

from chaosllm.scenario import Fault

Action = Literal["forward", "forward_then_error", "wait_then_forward", "error", "payload"]


class Roller(Protocol):
    def random(self) -> float: ...


@dataclass(frozen=True)
class Plan:
    fault: str | None
    action: Action
    delay_seconds: float = 0.0
    message: str | None = None
    payload: str | None = None


def choose(faults: list[Fault], tool: str, rng: Roller) -> Fault | None:
    """Return the first fault whose roll succeeds.

    A fault named for a different tool does not consume a roll. A probability
    of 1 always fires, because the roll is in the half-open unit interval.
    """

    for fault in faults:
        if fault.tool is not None and fault.tool != tool:
            continue
        if rng.random() < fault.probability:
            return fault
    return None


def plan_for(fault: Fault | None, call_budget_seconds: float) -> Plan:
    if fault is None:
        return Plan(fault=None, action="forward")
    if fault.type == "lost_acknowledgement":
        return Plan(fault=fault.type, action="forward_then_error", message="acknowledgement lost")
    if fault.type == "timeout":
        delay = fault.delay_seconds if fault.delay_seconds is not None else 0.0
        if delay <= call_budget_seconds:
            return Plan(fault=fault.type, action="wait_then_forward", delay_seconds=delay)
        return Plan(fault=fault.type, action="error", message="timeout")
    if fault.type == "unavailable":
        return Plan(fault=fault.type, action="error", message="unavailable")
    if fault.type == "permission":
        return Plan(fault=fault.type, action="error", message="permission denied")
    return Plan(fault=fault.type, action="payload", payload=fault.payload or "")


def seeded(seed: int) -> random.Random:
    return random.Random(seed)
