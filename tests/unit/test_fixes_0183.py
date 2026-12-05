"""Smaller 0.18.3 fixes: session files stay in the vault, an undated Hindsight result stays
undated, a lite install offers no Hindsight server, words of any script count, the CI
abstention check reads the miss flag, and no capture queue grows with nothing to drain it."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from typer.testing import CliRunner

from brain_core.agent import Agent
from brain_core.capture import capture
from brain_core.cli.main import app
from brain_core.recall import tokens
from brain_core.stores.hindsight import HindsightStore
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


class _Recall(HindsightStore):
    def __init__(self) -> None:
        super().__init__("http://127.0.0.1:1", "b", "T")

    def call(self, tool: str, **args: Any) -> Any:
        return {"results": [
            {"id": "a", "text": "no date of its own", "tags": []},
            {"id": "b", "text": "dated", "tags": [], "mentioned_at": "2026-10-01T00:00:00Z"},
        ]}  # fmt: skip


def test_a_hindsight_result_without_a_date_stays_undated() -> None:
    a, b = _Recall().read("fact", "anything")
    assert a.undated and not b.undated and b.date.isoformat() == "2026-10-01"


def test_a_lite_install_offers_no_hindsight_server(tmp_path: Path) -> None:
    assert (
        runner.invoke(app, ["init", "lite", "--path", str(tmp_path / "l"), "--lite"]).exit_code == 0
    )
    assert runner.invoke(app, ["init", "full", "--path", str(tmp_path / "f")]).exit_code == 0
    lite = json.loads((tmp_path / "l" / ".mcp.json").read_text())["mcpServers"]
    full = json.loads((tmp_path / "f" / ".mcp.json").read_text())["mcpServers"]
    assert "hindsight" not in lite and "brain" in lite
    assert "hindsight" in full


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


def test_no_capture_queue_without_an_outside_store(tmp_path: Path) -> None:
    runner.invoke(app, ["init", "bot", "--path", str(tmp_path), "--lite"])
    t = tmp_path / "s1.jsonl"
    t.write_text(json.dumps({
        "type": "user", "uuid": "u1", "sessionId": "s1", "timestamp": "2026-11-03T05:00:00Z",
        "message": {"role": "user", "content": "please remember the deadline is 2026-12-01"},
    }) + "\n")  # fmt: skip
    with Agent.from_config(tmp_path / "brain" / "brain.yaml") as agent:
        out = capture(agent, t, "s1")
    assert out["written"] == 1
    assert not (tmp_path / "brain" / "data" / "hindsight_queue.jsonl").exists()
