"""A correction saved without a theme has none (0.18.3): three unrelated ones are no pattern."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from brain_core import Agent, cron
from brain_core.traits import _corrections


def test_untagged_corrections_make_no_pattern_and_no_draft_rule(tmp_path: Path) -> None:
    (tmp_path / "vault").mkdir()
    (tmp_path / "brain.yaml").write_text("name: T\nstores:\n  vault: ./vault\n")
    with Agent.from_config(tmp_path / "brain.yaml") as agent:
        for said in ("Used the staging key in prod", "Wrote dates as US", "Skipped the lint"):
            agent.brain_remember(said, "correction", correction="do it right")
        agent.brain_remember("Pushed early", "correction", theme="authority")
    root = tmp_path / "vault"
    themes = [
        f.get("theme", "") for _d, _t, f in _corrections((root / "corrections.md").read_text())
    ]
    assert sorted(themes) == ["", "", "", "authority"]
    assert cron._correction_patterns(root, date.today()) == ""
    assert cron.rule_drafts(root, date.today()) == []
