"""Dates and provenance on a write (0.20.0): valid / until reach the claims tier, so a relation
saved with them reads true inside its dates and false after; asserted_by / basis come back with
the result; a bad value is refused before any store."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest

from brain_core import Agent


def _agent(tmp_path: Path) -> Agent:
    (tmp_path / "vault").mkdir(exist_ok=True)
    (tmp_path / "brain.yaml").write_text("name: T\nstores:\n  vault: ./vault\n")
    return Agent.from_config(tmp_path / "brain.yaml")


def test_a_relation_saved_with_dates_holds_inside_them_and_not_after(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        out = agent.brain_remember(
            "", "relation", subject="Shop App", predicate="USES: database", object="Postgres",
            valid="2026-01-01", until="2026-06-01", asserted_by="user", basis="stated",
        )  # fmt: skip
        assert out["status"] == "written", out
        q = "which database does the shop app use?"

        def held(day: date) -> list[str]:
            res = agent.brain_recall(q, fmt="detailed", as_of=day)["results"]
            return [r["as_of_validity"] for r in res if r["kind"] == "relation"]

        assert held(date(2026, 3, 1)) == ["true"]
        assert held(date(2026, 7, 1)) == ["false"]
        res = agent.brain_recall(q)["results"]
        rel = next(r for r in res if r["kind"] == "relation")
        assert rel["provenance"] == {
            "asserted_by": "user",
            "basis": "stated",
            "valid": "2026-01-01",
            "until": "2026-06-01",
        }


@pytest.mark.parametrize(
    ("extra", "why"),
    [
        ({"valid": "last spring"}, "valid must be YYYY-MM-DD"),
        ({"valid": "2026-06-01", "until": "2026-01-01"}, "until must be after valid"),
        ({"asserted_by": "the internet"}, "asserted_by is one of"),
        ({"basis": "vibes"}, "basis is one of"),
    ],
)
def test_a_bad_date_or_provenance_is_refused_before_any_store(
    tmp_path: Path, extra: dict[str, Any], why: str
) -> None:
    with _agent(tmp_path) as agent, pytest.raises(ValueError, match=why):
        agent.brain_remember("The shop app uses Postgres", "fact", **extra)
    assert not (tmp_path / "vault" / "facts.md").exists()


def test_a_fact_keeps_its_provenance_in_record_meta(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        agent.brain_remember(
            "The billing job runs at 02:00 UTC", "fact", asserted_by="tool", basis="observed",
            valid="2026-11-01",
        )  # fmt: skip
        hit = agent.brain_recall("when does the billing job run")["results"][0]
    meta = (tmp_path / "vault" / "record_meta.md").read_text()
    assert "asserted_by: tool" in meta and "basis: observed" in meta and "valid: 2026-11-01" in meta
    assert hit["provenance"]["basis"] == "observed"
