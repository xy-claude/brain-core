"""Smaller 0.18.3 fixes: session files stay in the vault, words of any script count, the CI
abstention check reads the miss flag; and `brain init --lite`, a no-op since 0.23.0, still runs."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from brain_core.agent import Agent
from brain_core.cli.main import app
from brain_core.config import BrainConfig
from brain_core.recall import tokens
from tests.eval.run_recall import judge

runner = CliRunner()


def test_a_session_file_named_outside_the_vault_is_refused(tmp_path: Path) -> None:
    (tmp_path / "vault").mkdir()
    (tmp_path / "brain.yaml").write_text(
        "name: T\nstores:\n  vault: ./vault\nsession:\n  critique: ../escaped.md\n"
    )
    with Agent.from_config(tmp_path / "brain.yaml") as agent:
        agent.brain_session("start")
        out = agent.brain_session("end", critique="## What Went Well\n- x\n")
    assert not (tmp_path / "escaped.md").exists()
    assert "refused" in json.dumps(out) and "not inside the vault" in json.dumps(out)


def test_init_lite_is_still_accepted_and_writes_what_a_plain_init_does(tmp_path: Path) -> None:
    lite, plain = tmp_path / "l", tmp_path / "p"
    assert runner.invoke(app, ["init", "bot", "--path", str(lite), "--lite"]).exit_code == 0
    assert runner.invoke(app, ["init", "bot", "--path", str(plain)]).exit_code == 0
    for f in (".mcp.json", "brain/brain.yaml"):
        assert (lite / f).read_text() == (plain / f).read_text(), f
    assert list(json.loads((lite / ".mcp.json").read_text())["mcpServers"]) == ["brain"]
    assert BrainConfig.from_yaml(lite / "brain" / "brain.yaml")._removed == []


def test_words_of_any_script_are_words() -> None:
    greek = "Ποια θύρα ακούει ο διακομιστής"  # noqa: RUF001 - Greek on purpose
    assert tokens(greek) >= {"ποια", "θύρα", "διακομιστής"}
    assert "café" in tokens("the café opens at nine") and "naïve" in tokens("a naïve parser")
    assert tokens("the gateway listens on port 7001") == {
        "gateway",
        "listens",
        "listen",
        "port",
        "7001",
    }


def test_the_abstention_check_reads_the_miss_flag() -> None:
    task = {"type": "abstention"}
    near = [{"text": "something near", "kind": "fact", "date": ""}]
    assert judge(task, near, {"results": near, "weak_match": "no record holds most"}) == 1
    assert judge(task, near, {"results": near, "judged": "not_in_memory"}) == 1
    assert judge(task, near, {"results": near}) is None, "an unflagged answer is a false answer"
    assert judge(task, [], {"results": []}) == 1
