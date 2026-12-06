"""brain purge (0.19.0): a planted string is found nowhere brain-core controls after a purge, a
dry run changes nothing, the backup and the remaining holders are named."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from brain_core import Agent
from brain_core.cli.main import app
from brain_core.governance import purge

runner = CliRunner()
PLANT = "the courier code for the north depot is zebra-quartz-7731"


def _agent(tmp_path: Path) -> Agent:
    (tmp_path / "vault").mkdir(exist_ok=True)
    (tmp_path / "brain.yaml").write_text(
        "name: T\nworkspace:\n  data_dir: ./data\nstores:\n  vault: ./vault\n"
    )
    return Agent.from_config(tmp_path / "brain.yaml")


def _holders(tmp_path: Path) -> list[str]:
    raw = b"zebra-quartz-7731"  # the part no other text has
    return sorted(
        str(p.relative_to(tmp_path))
        for p in tmp_path.rglob("*")
        if p.is_file() and "backups" not in p.parts and raw in p.read_bytes()
    )


def test_a_purged_fact_is_found_nowhere_brain_core_controls(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        agent.brain_remember(PLANT.capitalize(), "fact", keys="depot courier", source="user")
        agent.brain_remember("The north depot opens at eight", "fact")
        rid = agent.brain_recall("courier code north depot", fmt="detailed")["results"][0]["id"]
        dry = purge(agent, rid)
        assert dry["found"]["own_line"] == 1 and dry["found"]["index_rows"] >= 1
        assert _holders(tmp_path), "the plant is on disk before"
        out = purge(agent, rid, apply=True)
        assert not any(out["left"].values()), out["left"]
        assert agent.brain_recall("courier code north depot")["results"][0]["text"] != PLANT
    assert _holders(tmp_path) == [], "the text is still in a file brain-core controls"
    assert any("purge-" in f for f in out["still_holding"]), "its own backup is named"
    meta = (tmp_path / "vault" / "record_meta.md").read_text()
    assert f"{rid[:16]} | purged:" in meta and "depot courier" not in meta
    assert "eight" in (tmp_path / "vault" / "facts.md").read_text(), "the other fact stays"


def test_a_dry_run_changes_nothing(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        agent.brain_remember(PLANT.capitalize(), "fact")
        rid = agent.brain_recall("courier code", fmt="detailed")["results"][0]["id"]
    before = (tmp_path / "vault" / "facts.md").read_text()
    out = runner.invoke(app, ["purge", rid[:12], "--path", str(tmp_path)])
    assert out.exit_code == 0 and "dry run" in out.output
    assert (tmp_path / "vault" / "facts.md").read_text() == before


def test_only_fact_and_pattern_lines_are_purged(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        agent.brain_remember("Use the blue deploy key", "decision", title="Deploy key", reason="x")
        rid = agent.brain_recall("deploy key", fmt="detailed")["results"][0]["id"]
    out = runner.invoke(app, ["purge", rid[:12], "--path", str(tmp_path), "--apply"])
    assert out.exit_code == 1 and "brain retire" in out.output


def test_purge_takes_only_its_own_line_and_names_a_line_that_quotes_it(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        agent.brain_remember("The dentist of the team is Dr Lee in Mitte", "fact")
        agent.brain_remember(
            "The dentist of the team is Dr Lee in Mitte since 2024, on Tuesdays", "fact"
        )
        agent.brain_remember("The north depot gate code is 4471 for the night shift", "fact")
        agent.brain_remember("The north depot gate code is 4472 for the night shift", "fact")
        res = agent.brain_recall("dentist of the team", fmt="detailed")["results"]
        short = next(
            r["id"] for r in res if r["text"] == "The dentist of the team is Dr Lee in Mitte"
        )
        purge(agent, short, apply=True)
        res = agent.brain_recall("gate code north depot", fmt="detailed")["results"]
        old = next(
            r["id"] for r in res if r["text"].startswith("The north depot gate code is 4471")
        )
        out = purge(agent, old, apply=True)
    facts = (tmp_path / "vault" / "facts.md").read_text()
    assert "since 2024, on Tuesdays" in facts, "a longer fact that holds the text was deleted"
    assert "4472" in facts, "the current value's banner line was deleted"
    assert out["quoted_by"], "the banner that quotes the old value is named"


def test_valid_always_takes_no_until(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent, pytest.raises(ValueError, match="always takes no until"):
        agent.brain_remember("The VPN gateway is vpn1", "fact", valid="always", until="2026-06-01")


def _paged(tmp_path: Path) -> tuple[Agent, str, Path]:
    """An agent holding the plant, with its memory page written."""
    from brain_core.graph_view import write_memory_page

    agent = _agent(tmp_path)
    agent.brain_remember(PLANT.capitalize(), "fact")
    agent.brain_remember("The north depot opens at eight", "fact")
    rid = agent.brain_recall("courier code north depot", fmt="detailed")["results"][0]["id"]
    page, _graph = write_memory_page(agent)
    assert "zebra-quartz-7731" in page.read_text(), "the page holds the plant before"
    return agent, rid, page


def test_purge_rewrites_page(tmp_path: Path) -> None:
    agent, rid, page = _paged(tmp_path)
    with agent:
        out = purge(agent, rid, apply=True)
    assert out["page"] == f"rewritten: {page}"
    text = page.read_text()
    assert "zebra-quartz-7731" not in text and "The north depot opens at eight" in text


def test_purge_dry_run_names_page(tmp_path: Path) -> None:
    agent, rid, page = _paged(tmp_path)
    agent.close()
    before = page.read_bytes()
    out = runner.invoke(app, ["purge", rid[:12], "--path", str(tmp_path)])
    assert out.exit_code == 0 and "dry run" in out.output
    assert str(page) in out.output
    assert page.read_bytes() == before


def test_purge_page_failure_keeps_purge(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(_agent: Agent) -> None:
        raise RuntimeError("boom")

    agent, rid, _page = _paged(tmp_path)
    monkeypatch.setattr("brain_core.graph_view.write_memory_page", boom)
    with agent:
        out = purge(agent, rid, apply=True)
    assert out["page"] == "failed: RuntimeError: boom"
    assert not any(out["left"].values()), out["left"]
    assert "zebra-quartz-7731" not in (tmp_path / "vault" / "facts.md").read_text()


def test_a_purged_titled_pattern_leaves_no_copy_of_its_text(tmp_path: Path) -> None:
    # the vault line holds the title too; the SQLite row and the save event hold the text alone
    with _agent(tmp_path) as agent:
        agent.brain_remember(PLANT.capitalize(), "pattern", title="Depot codes")
        rid = agent.brain_recall("courier code north depot", fmt="detailed")["results"][0]["id"]
        out = purge(agent, rid, apply=True)
        assert not any(out["left"].values()), out["left"]
    assert _holders(tmp_path) == [], "the text is still in a file brain-core controls"


def test_purge_takes_the_fact_and_leaves_a_session_note_of_the_same_text(tmp_path: Path) -> None:
    # capture files what the user said word for word, so a note often repeats a fact exactly
    with _agent(tmp_path) as agent:
        agent.brain_remember(PLANT.capitalize(), "fact")
        agent.brain_remember(PLANT.capitalize(), "note", section="What We Discussed")
        rid = agent.brain_recall("courier code north depot", fmt="detailed")["results"][0]["id"]
        out = purge(agent, rid, apply=True)
        note = agent.db.fetchall("SELECT rid FROM records_fts WHERE kind = 'note'")
    assert "zebra" not in (tmp_path / "vault" / "facts.md").read_text()
    assert any("sessions/" in q for q in out["quoted_by"]), out["quoted_by"]
    assert [r["rid"][:16] for r in note] == [rid[:16]], "the note keeps its index row"
