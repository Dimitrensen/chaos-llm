"""YAML scenarios. `{python}` in a command is this interpreter."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from chaosllm.errors import ChaosError

FaultType = Literal[
    "lost_acknowledgement",
    "timeout",
    "unavailable",
    "malformed",
    "stale",
    "permission",
]
AgentName = Literal["careful", "naive"]
_PAYLOAD_FAULTS = frozenset({"malformed", "stale"})


class Fault(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: FaultType
    probability: float = Field(default=1.0, ge=0.0, le=1.0)
    tool: str | None = None
    delay_seconds: float | None = Field(default=None, ge=0)
    payload: str | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Fault:
        if self.type == "timeout" and self.delay_seconds is None:
            raise ValueError("timeout fault requires delay_seconds")
        if self.type != "timeout" and self.delay_seconds is not None:
            raise ValueError("delay_seconds is only valid on a timeout fault")
        if self.type in _PAYLOAD_FAULTS and self.payload is None:
            raise ValueError(f"{self.type} fault requires payload")
        if self.type not in _PAYLOAD_FAULTS and self.payload is not None:
            raise ValueError(f"{self.type} fault does not take a payload")
        return self


class Target(BaseModel):
    model_config = ConfigDict(extra="forbid")

    command: list[str] = Field(min_length=1)
    env: dict[str, str] = Field(default_factory=dict)
    quiet: bool = False


class Execution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seed: int = 0
    max_retries: int = Field(default=3, ge=0)
    max_duration_seconds: float = Field(default=30, gt=0)
    call_budget_seconds: float = Field(default=2, ge=0)


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1)
    value: str = Field(min_length=1)


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    description: str = ""
    target: Target
    writes: list[str] = Field(default_factory=lambda: ["put"])
    execution: Execution = Field(default_factory=Execution)
    task: Task
    agent: AgentName | None = None
    faults: list[Fault] = Field(default_factory=list)


def load_scenario(path: Path) -> Scenario:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ChaosError(f"cannot read {path}: {exc}") from exc
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise ChaosError(f"{path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ChaosError(f"{path}: a scenario is a mapping")
    target = data.get("target")
    if isinstance(target, dict) and isinstance(target.get("command"), list):
        target["command"] = [_python(item) for item in target["command"]]
    try:
        return Scenario.model_validate(data)
    except ValidationError as exc:
        raise ChaosError(f"{path}: {_format(exc)}") from exc


def _python(token: object) -> str:
    if token == "{python}":
        return sys.executable
    if isinstance(token, str):
        return token
    raise ChaosError("target.command entries must be strings")


def _format(exc: ValidationError) -> str:
    parts: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(item) for item in err["loc"])
        parts.append(f"{loc}: {err['msg']}")
    return "; ".join(parts)
