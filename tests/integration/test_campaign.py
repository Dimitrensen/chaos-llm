from pathlib import Path

from chaosllm.campaign import run_campaign


def test_missing_siblings_are_skipped_and_the_ledger_is_called(tmp_path):
    missing = tmp_path / "absent"
    code, steps = run_campaign(
        {
            "slate": missing,
            "skillbench": missing,
            "agentgit": missing,
        }
    )
    assert code == 0
    by_name = {step.name: step for step in steps}
    assert by_name["ledger"].status == "ok"
    assert by_name["slate-mcp"].status == "skipped"
    assert by_name["skill-bench"].status == "skipped"
    assert by_name["agent-git"].status == "skipped"


def test_a_present_directory_without_a_suite_is_skipped(tmp_path):
    present = tmp_path / "skill-bench"
    present.mkdir()
    code, steps = run_campaign(
        {
            "slate": tmp_path / "absent",
            "skillbench": present,
            "agentgit": tmp_path / "absent",
        }
    )
    assert code == 0
    skill = next(step for step in steps if step.name == "skill-bench")
    assert skill.status == "skipped"
    assert isinstance(skill.detail, str)
    assert Path(present).is_dir()
