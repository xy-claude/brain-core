"""The 0.19.0 review: a retired record stays out after the judge, Hindsight takes an episode, a
deleted repair proposal does not come back, a judged miss can be repaired, a relation can be
retired, and a duplicate save can still say when the fact stopped being true."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from typer.testing import CliRunner

from brain_core import Agent, cron
from brain_core.cli.main import app
from brain_core.recall import brain_recall
from brain_core.stores.hindsight import CONTEXTS

runner = CliRunner()


def _agent(tmp_path: Path) -> Agent:
    (tmp_path / "vault").mkdir(exist_ok=True)
    (tmp_path / "brain.yaml").write_text("name: T\nstores:\n  vault: ./vault\n")
    return Agent.from_config(tmp_path / "brain.yaml")


def test_a_retired_replacement_stays_out_when_the_judge_runs(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        agent.brain_remember("The north depot gate code is 4471 for the night shift", "fact")
        new = agent.brain_remember("The north depot gate code is 4472 for the night shift", "fact")
    runner.invoke(app, ["retire", new["id"][:12], "--path", str(tmp_path)])

    def judge(system: str, prompt: str) -> str:
        return '{"picks": [1], "status": "answered"}'

    with _agent(tmp_path) as agent:
        out = brain_recall(agent.stores, "north depot gate code", fmt="detailed", judge=judge)
    assert all(not r["id"].startswith(new["id"][:16]) for r in out["results"]), out["results"]


def test_hindsight_takes_an_episode() -> None:
    assert "episode" in CONTEXTS


def test_a_deleted_repair_proposal_is_not_staged_again(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        agent.brain_remember("The billing export runs at 02:00 UTC every night", "fact")
        agent.start_session("s-1")
        agent.brain_recall("when does the invoice dump happen")
        agent.brain_recall("when does the billing export run")
        vault = cron._vault(agent)
        assert cron._repairs(agent, vault, date.today())
        inbox = tmp_path / "vault" / agent.config.session.inbox
        inbox.write_text("# Inbox\n")  # the owner deleted the line
        assert cron._repairs(agent, vault, date.today()) == ""
    assert "key proposal" not in inbox.read_text()


def test_a_miss_the_judge_found_can_be_repaired(tmp_path: Path, monkeypatch: Any) -> None:
    calls: list[int] = []

    def run(system: str, prompt: str, model: str | None = None, timeout: float = 60) -> str:
        calls.append(1)
        status = "not_in_memory" if len(calls) == 1 else "answered"
        return '{"picks": [1], "status": "' + status + '"}'

    monkeypatch.setattr("brain_core.agent.run_api", lambda *a, **k: run(*a, **k))
    (tmp_path / "vault").mkdir()
    (tmp_path / "brain.yaml").write_text(
        "name: T\nstores:\n  vault: ./vault\nrecall: {judge: model}\n"
    )
    with Agent.from_config(tmp_path / "brain.yaml") as agent:
        agent.brain_remember("The billing export runs at 02:00 UTC every night", "fact")
        agent.start_session("s-1")
        agent.brain_recall("when is the billing export")
        agent.brain_recall("what time does the billing export run")
        assert agent.recent_events(event_type="repair_candidate")


def test_a_relation_can_be_retired(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        agent.brain_remember(
            "", "relation", subject="Shop App", predicate="USES: queue", object="Kafka"
        )
        rel = next(
            r
            for r in agent.brain_recall("shop app queue", fmt="detailed")["results"]
            if r["kind"] == "relation"
        )
    out = runner.invoke(app, ["retire", rel["id"][:12], "--path", str(tmp_path)])
    assert out.exit_code == 0, out.output
    with _agent(tmp_path) as agent:
        assert all(r["kind"] != "relation" for r in agent.brain_recall("shop app queue")["results"])


def test_a_duplicate_save_can_say_when_it_stopped(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        agent.brain_remember("The old VPN gateway serves the Berlin office", "fact")
        out = agent.brain_remember(
            "The old VPN gateway serves the Berlin office", "fact", until="2026-12-01"
        )
    assert out["status"] == "duplicate" and out["provenance"] == {"until": "2026-12-01"}
    assert "until: 2026-12-01" in (tmp_path / "vault" / "record_meta.md").read_text()
