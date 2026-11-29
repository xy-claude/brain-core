# ruff: noqa: E501  (the cases read best one pair to a line)
"""The write gate (0.18.3): a save is skipped only when it says the same words again; a line
that differs only by values and a negation is a new value under a banner; any other close line
is written and named, never retired on a guess, and never dropped."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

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


def test_a_changed_weekday_is_named_not_retired() -> None:
    # a weekday can be the new value (standup moved) or name another thing (Monday's hours)
    v = _vault()
    brain_remember([v], "The team standup for the mobile app happens every Tuesday", "fact")
    out = brain_remember([v], "The team standup for the mobile app happens every Thursday", "fact")
    assert "possible_change" in out and "contradiction" not in out and len(v.records) == 2
    brain_remember([v], "Office hours on Monday are remote for the whole support team", "fact")
    out = brain_remember(
        [v], "Office hours on Friday are remote for the whole support team", "fact"
    )
    assert "contradiction" not in out, "Monday's line was retired by Friday's"


def test_the_same_words_in_another_order_or_with_short_words_are_not_duplicates() -> None:
    pairs = [
        (
            "The rollout follows plan A for every region",
            "The rollout follows plan B for every region",
        ),
        ("Alice reports to Bob on the platform team", "Bob reports to Alice on the platform team"),
        ("The feature flag for exports is enabled", "The feature flag for exports was enabled"),
        (
            "Data moves from staging to production nightly",
            "Data moves from production to staging nightly",
        ),
        (
            "Port 80 forwards to 8080 on the edge proxy",
            "Port 8080 forwards to 80 on the edge proxy",
        ),
    ]
    for old, new in pairs:
        v = _vault()
        brain_remember([v], old, "fact")
        out = brain_remember([v], new, "fact")
        assert out["status"] == "written", f"dropped as a duplicate: {new}"


def test_two_changed_values_may_name_another_thing() -> None:
    for old, new in [
        (
            "Server 1 of the cluster listens on port 8001",
            "Server 2 of the cluster listens on port 8002",
        ),
        (
            "The 2025 marketing budget is 40000 dollars",
            "The 2026 marketing budget is 52000 dollars",
        ),
    ]:
        v = _vault()
        brain_remember([v], old, "fact")
        out = brain_remember([v], new, "fact")
        assert "contradiction" not in out and "possible_change" in out, new


def test_a_negated_modal_is_a_change() -> None:
    v = _vault()
    brain_remember([v], "Users can't export reports from the dashboard", "fact")
    out = brain_remember([v], "Users can export reports from the dashboard", "fact")
    assert "contradiction" in out
    v = _vault()
    brain_remember([v], "The job won't retry a failed upload", "fact")
    assert "contradiction" in brain_remember([v], "The job will retry a failed upload", "fact")


def test_a_named_replacement_is_checked_and_said_when_not_kept() -> None:
    v = _vault()
    said = "The primary database of the shop service listens on port 5432"
    brain_remember([v], said, "fact")
    bad = brain_remember([v], said, "fact", supersedes="not an id")
    assert bad["status"] == "duplicate" and "supersedes_refused" in bad
    none = brain_remember([v], said, "fact", supersedes="0123456789abcdef")
    assert "no store here keeps replacement links" in none["supersedes_refused"]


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
        old = out["possible_change"]
        again = agent.brain_remember(b, "fact", supersedes=old["id"][:16])
        assert again["status"] == "duplicate" and again["supersedes"] == old["id"][:16]
        hits = agent.brain_recall("which port does the orders database listen on", fmt="detailed")
        top = hits["results"][0]
        assert "6432" in top["text"] and "superseded" not in top
        assert any(r.get("superseded") for r in hits["results"] if "5432" in r["text"])


CHANGES = [
    ("The staging server does not use Redis for caching", "The staging server does use Redis for caching"),
    ("The staging server uses Redis for caching", "The staging server does not use Redis for caching"),
    ("The API is never rate limited for internal callers", "The API is rate limited for internal callers"),
    ("The build agents run Node 18.17.0 for every job", "The build agents run Node 20.10.0 for every job"),
    ("The contract with the vendor ends on 2026-12-01", "The contract with the vendor ends on 2027-01-15"),
    ("The nightly backup of the shop starts at 09:30", "The nightly backup of the shop starts at 10:15"),
    ("The internal gateway of the office is 10.0.0.5", "The internal gateway of the office is 10.0.1.7"),
    ("The monthly hosting bill for the shop is 1,200 euros", "The monthly hosting bill for the shop is 2,500 euros"),
    ("The temperature offset of the lab sensor is -5", "The temperature offset of the lab sensor is 5"),
    ("Users can't export reports from the dashboard", "Users can export reports from the dashboard"),
    ("The upload job won't retry a failed upload", "The upload job will retry a failed upload"),
    ("The staging server doesn\u2019t use Redis for caching", "The staging server uses Redis for caching"),
    ("Contractors mustn't share the vendor credentials", "Contractors must share the vendor credentials"),
]  # fmt: skip

CLOSE = [
    ("Server A of the cluster runs Postgres 16 for billing", "Server B of the cluster runs Postgres 16 for billing"),
    ("Team A owns the billing service and its alerts", "Team B owns the billing service and its alerts"),
    ("The rollout follows plan A for every region", "The rollout follows plan B for every region"),
    ("Alice reports to Bob on the platform team", "Bob reports to Alice on the platform team"),
    ("Data moves from staging to production nightly", "Data moves from production to staging nightly"),
    ("Port 80 forwards to 8080 on the edge proxy", "Port 8080 forwards to 80 on the edge proxy"),
    ("The feature flag for exports is enabled", "The feature flag for exports was enabled"),
    ("Deploys of the shop happen on Tuesday", "Deploys of the shop happen on Thursday"),
    ("Server 1 of the cluster listens on port 8001", "Server 2 of the cluster listens on port 8002"),
    ("The 2025 marketing budget is 40000 dollars", "The 2026 marketing budget is 52000 dollars"),
    ("The primary database of the shop service listens on port 5432", "The primary database of the ledger service listens on port 5433"),
    ("The user prefers dark mode in every editor", "User prefers dark mode in every editor"),
    ("Traffic from eu-west to us-east costs 0.02 per GB", "Traffic from us-east to eu-west costs 0.09 per GB"),
    ("Port 80 forwards to 8080 on the edge proxy", "Port 8080 forwards to 443 on the edge proxy"),
    ("Alice reports to Bob since 2024 on the platform team", "Bob reports to Alice since 2025 on the platform team"),
    ("Staging replicates to production every night", "Production does not replicate to staging every night"),
    ("PR #123 is waiting on review from the platform team", "PR #456 is waiting on review from the platform team"),
    ("Host web1 serves the shop frontend behind the proxy", "Host web2 serves the shop frontend behind the proxy"),
    ("The v1 API of the billing service is deprecated", "The v2 API of the billing service is deprecated"),
    ("The marketing budget for Q3 is 40k for the shop", "The marketing budget for Q4 is 40k for the shop"),
    ("Ticket ENG-1234 tracks the flaky login test", "Ticket ENG-1240 tracks the flaky login test"),
    ("Contractors must sign the NDA before access", "Contractors may sign the NDA before access"),
    ("Agents should run the linter before every commit", "Agents must run the linter before every commit"),
    ("The shop has a CDN in front of the images", "The shop had a CDN in front of the images"),
]  # fmt: skip

KEPT = [
    ("The p99 latency budget for the API is .25 seconds", "The p99 latency budget for the API is 25 seconds"),
    ("The orders collection in Mongo is keyed by id", "The orders collection in Mongo is keyed by _id"),
    ("The config field for the variant is named type_", "The config field for the variant is named type"),
    ("Deploys of the shop must run with --force today", "Deploys of the shop must run with force today"),
]  # fmt: skip


@pytest.mark.parametrize(("old", "new"), KEPT)
def test_a_character_that_carries_meaning_is_not_cut(old: str, new: str) -> None:
    v = _vault()
    brain_remember([v], old, "fact")
    assert brain_remember([v], new, "fact")["status"] == "written"


def test_a_tie_goes_to_the_line_with_the_same_words(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        a = "Server A of the cluster runs Postgres 16 for billing"
        b = "Server B of the cluster runs Postgres 16 for billing"
        agent.brain_remember(a, "fact")
        old = agent.brain_remember(b, "fact")["possible_change"]
        again = agent.brain_remember(b, "fact", supersedes=old["id"][:16])
        assert again["status"] == "duplicate" and again["supersedes"] == old["id"][:16]


def test_a_named_replacement_on_a_new_line_is_checked_too(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        out = agent.brain_remember(
            "The shop runs on Postgres 16", "fact", supersedes="0123456789abcdef"
        )
    assert "names no record" in out["supersedes_refused"]
    meta = tmp_path / "vault" / "record_meta.md"
    assert not meta.exists() or "0123456789abcdef" not in meta.read_text()


@pytest.mark.parametrize(("old", "new"), CHANGES)
def test_one_value_or_a_negation_is_a_new_value(old: str, new: str) -> None:
    v = _vault()
    brain_remember([v], old, "fact")
    out = brain_remember([v], new, "fact")
    assert out["status"] == "written" and "contradiction" in out, out
    assert out["text"].startswith("**⚠ Fact changed")


@pytest.mark.parametrize(("old", "new"), CLOSE)
def test_anything_else_close_is_written_and_named_never_retired(old: str, new: str) -> None:
    v = _vault()
    brain_remember([v], old, "fact")
    out = brain_remember([v], new, "fact")
    assert out["status"] == "written", "dropped as a duplicate"
    assert "contradiction" not in out and not out["text"].startswith("**⚠"), "retired on a guess"
    assert "possible_change" in out
    assert "supersedes" not in v.records[-1].extra
