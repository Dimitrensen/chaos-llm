from pathlib import Path

import pytest

from chaosllm.errors import ChaosError
from chaosllm.scenario import load_scenario


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "scenario.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_python_token_becomes_this_interpreter(tmp_path):
    path = _write(
        tmp_path,
        """
name: demo
target:
  command: ["{python}", "-m", "chaosllm.ledger"]
task:
  key: invoice
  value: "1"
""",
    )
    loaded = load_scenario(path)
    assert loaded.target.command[0] != "{python}"
    assert loaded.target.command[0].endswith("python.exe") or loaded.target.command[0].endswith("python")
    assert loaded.writes == ["put"]


def test_unknown_field_is_rejected(tmp_path):
    path = _write(
        tmp_path,
        """
name: demo
target:
  command: ["ledger"]
task:
  key: invoice
  value: "1"
extra: 1
""",
    )
    with pytest.raises(ChaosError):
        load_scenario(path)


def test_timeout_requires_a_delay(tmp_path):
    path = _write(
        tmp_path,
        """
name: demo
target:
  command: ["ledger"]
task:
  key: invoice
  value: "1"
faults:
  - type: timeout
""",
    )
    with pytest.raises(ChaosError):
        load_scenario(path)


def test_malformed_requires_a_payload(tmp_path):
    path = _write(
        tmp_path,
        """
name: demo
target:
  command: ["ledger"]
task:
  key: invoice
  value: "1"
faults:
  - type: malformed
""",
    )
    with pytest.raises(ChaosError):
        load_scenario(path)


def test_examples_load():
    root = Path(__file__).resolve().parents[2]
    for name in ("clean.yaml", "careful.yaml", "naive.yaml"):
        load_scenario(root / "examples" / name)
