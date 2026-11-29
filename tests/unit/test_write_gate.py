"""The write gate (0.18.3): a save is skipped only when it says the same words again; a line
that differs only by values and a negation is a new value under a banner; any other close line
is written and named, never retired on a guess, and never dropped."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from brain_core.agent import Agent
from brain_core.remember import brain_remember
from brain_core.stores import MemoryStore

TODAY = date(2026, 11, 29)


def _vault() -> MemoryStore:
    s = MemoryStore()
    s.name = "vault"
    return s


def _agent(tmp_path: Path) -> Agent:
    (tmp_path / "vault").mkdir(exist_ok=True)
    (tmp_path / "brain.yaml").write_text("name: T\nstores:\n  vault: ./vault\n")
    return Agent.from_config(tmp_path / "brain.yaml")


def test_a_correction_that_drops_not_is_a_change_not_a_duplicate() -> None:
    v = _vault()
    brain_remember([v], "The billing service does not use Redis for its job queue", "fact")
    out = brain_remember([v], "The billing service does use Redis for its job queue", "fact")
    assert out["status"] == "written", "the correction was dropped as a duplicate"
    assert "contradiction" in out and out["text"].startswith("**⚠ Fact changed")
    assert len(v.records) == 2


def test_a_negation_with_its_auxiliary_is_a_change() -> None:
    v = _vault()
    brain_remember([v], "The staging server uses Redis for caching", "fact")
    out = brain_remember([v], "The staging server does not use Redis for caching", "fact")
    assert "contradiction" in out


def test_a_correction_that_adds_never_is_a_change() -> None:
    v = _vault()
    brain_remember([v], "Releases are tagged on the release commit itself", "fact")
    out = brain_remember([v], "Releases are never tagged on the release commit itself", "fact")
    assert out["status"] == "written" and "contradiction" in out


def test_alike_facts_about_two_systems_are_both_kept_current() -> None:
    v = _vault()
    brain_remember([v], "The primary database of the shop service listens on port 5432", "fact")
    out = brain_remember(
        [v], "The primary database of the ledger service listens on port 5433", "fact"
    )
    assert out["status"] == "written"
    assert "contradiction" not in out, "an unrelated fact was retired on a guess"
    assert not out["text"].startswith("**⚠"), "no banner on a line that may be another thing"
    assert "supersedes" not in v.records[-1].extra
    assert out["possible_change"]["text"].endswith("port 5432")
    assert out["possible_change"]["id"][:16] in out["possible_change"]["note"]


def test_a_changed_weekday_is_a_new_value() -> None:
    v = _vault()
    brain_remember([v], "The team standup for the mobile app happens every Tuesday", "fact")
    out = brain_remember([v], "The team standup for the mobile app happens every Thursday", "fact")
    assert "contradiction" in out


def test_the_same_words_again_are_a_duplicate() -> None:
    v = _vault()
    brain_remember([v], "The CI runs on Python 3.12, 3.13 and 3.14", "fact")
    out = brain_remember([v], "the CI runs on python 3.12, 3.13 and 3.14.", "fact")
    assert out["status"] == "duplicate" and len(v.records) == 1


def test_a_near_line_with_another_word_is_written_and_named() -> None:
    v = _vault()
    said = "The nightly export job of the billing team writes its csv files into the {} bucket"
    brain_remember([v], said.format("reports"), "fact")
    out = brain_remember([v], said.format("archive"), "fact")
    assert out["status"] == "written" and "possible_change" in out and len(v.records) == 2


def test_the_agent_names_what_a_written_line_replaces(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        a = "The orders database for the shop listens on port 5432"
        b = "The orders database for the shop now listens on port 6432 after the move"
        agent.brain_remember(a, "fact")
        out = agent.brain_remember(b, "fact")
        old = out.get("possible_change") or out.get("contradiction")
        assert old is not None
        again = agent.brain_remember(b, "fact", supersedes=old["id"][:16])
        assert again["status"] == "duplicate" and again["supersedes"] == old["id"][:16]
        hits = agent.brain_recall("which port does the orders database listen on", fmt="detailed")
        top = hits["results"][0]
        assert "6432" in top["text"] and "superseded" not in top
        assert any(r.get("superseded") for r in hits["results"] if "5432" in r["text"])
