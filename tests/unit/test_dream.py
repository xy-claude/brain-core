"""brain dream: related facts and patterns read by a small model, cited proposals staged."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml

from brain_core import Agent
from brain_core.cli.init import init_agent
from brain_core.dream import Item, groups, items
from brain_core.stores.vault import VaultStore

TODAY = date.today()  # init_agent dates its own seed records today


def ago(days: int) -> date:
    return TODAY - timedelta(days=days)


def make(tmp_path: Path, extra: dict[str, Any] | None = None) -> Agent:
    init_agent("Atlas", tmp_path / "atlas", False, user="Ada", lite=True)
    cfg = tmp_path / "atlas" / "brain" / "brain.yaml"
    data = yaml.safe_load(cfg.read_text(encoding="utf-8"))
    data["stores"]["transcripts"] = str(tmp_path / "projects")
    data["dream"] = {"runner": "claude", "min_new": 1, **(extra or {})}
    cfg.write_text(yaml.safe_dump(data), encoding="utf-8")
    return Agent.from_config(cfg)


def vault_of(agent: Agent) -> VaultStore:
    return next(s for s in agent.stores if isinstance(s, VaultStore))


def fact(agent: Agent, text: str, day: date, kind: str = "fact") -> str:
    """Write a record dated ``day``; returns its id."""
    return str(agent.brain_remember(text, kind, when=day)["id"])


def item(n: int, text: str, day: date | None = None, kind: str = "fact") -> Item:
    return Item(f"{n:016d}", kind, text, day or ago(10))


# ── live records ──────────────────────────────────────────────────────────────


def test_items_are_live_facts_and_patterns_only(tmp_path: Path) -> None:
    agent = make(tmp_path)
    rid = fact(agent, "Deploys run on **Fridays**", ago(30))
    fact(agent, "Prefers short answers", ago(5), "pattern")
    fact(agent, "Chose Postgres for the ledger", ago(5), "decision")
    fact(agent, "Do not guess the port", ago(5), "correction")
    got = items(agent, vault_of(agent))
    texts = {i.text for i in got}
    assert "Deploys run on Fridays" in texts and "Prefers short answers" in texts
    assert not any("Postgres" in t or "port" in t for t in texts)
    assert {i.kind for i in got} == {"fact", "pattern"}
    assert all(len(i.id) == 16 and "**" not in i.text for i in got)
    assert next(i for i in got if i.id == rid[:16]).day == ago(30)


def test_retired_and_replaced_records_are_left_out(tmp_path: Path) -> None:
    agent = make(tmp_path)
    vault = vault_of(agent)
    gone = fact(agent, "The office is in Lisbon", ago(30))
    old = fact(agent, "The team has five people", ago(20))
    new = fact(agent, "The team has six people", ago(2))
    back = fact(agent, "Standups are at nine", ago(10))
    vault._note_meta(gone, TODAY, {"retired": "outdated"})
    vault.supersede(new, old)
    vault._note_meta(back, TODAY, {"retired": "by mistake"})
    vault._note_meta(back, TODAY, {"retired": "no (undone)"})
    ids = {i.id for i in items(agent, vault)}
    assert gone[:16] not in ids and old[:16] not in ids
    assert new[:16] in ids and back[:16] in ids


# ── groups ────────────────────────────────────────────────────────────────────


def test_groups_follow_nearest_vectors() -> None:
    np = pytest.importorskip("numpy")
    its = [item(1, "a"), item(2, "b"), item(3, "c")]
    full = [i.id + "f" * 48 for i in its]  # the index keeps whole record ids
    matrix = np.array([[1.0, 0.0], [0.9, 0.43589], [0.1, -0.99499]], dtype=np.float32)
    assert groups(its, (full, matrix), None) == [[its[0], its[1]]]


def test_groups_fall_back_to_word_overlap_without_vectors() -> None:
    its = [
        item(1, "Deploys run on Fridays"),
        item(2, "Likes tea"),
        item(3, "Deploys run on Fridays only"),
        item(4, "Deploys run on Fridays", kind="pattern"),  # another kind: never linked
    ]
    assert groups(its, None, None) == [[its[0], its[2]]]
    assert groups(its, ([], None), None) == [[its[0], its[2]]]  # numpy missing or no vectors


def test_a_group_lists_undated_then_oldest_first() -> None:
    a = Item(f"{1:016d}", "fact", "Deploys run on Fridays", ago(3))
    b = Item(f"{2:016d}", "fact", "Deploys run on Fridays only", None)
    c = item(3, "Deploys run on Fridays again", ago(9))
    assert groups([a, b, c], None, None) == [[b, c, a]]


def test_a_group_needs_something_new() -> None:
    its = [item(1, "Deploys run on Fridays", ago(9)), item(2, "Deploys run Fridays", ago(8))]
    since = datetime.combine(ago(5), datetime.min.time(), UTC)
    assert groups(its, None, since) == []
    assert len(groups(its, None, since - timedelta(days=30))) == 1


def test_a_single_item_is_no_group() -> None:
    assert groups([item(1, "Deploys run on Fridays")], None, None) == []


def test_a_large_group_keeps_its_newest_thirty() -> None:
    its = [item(n, f"Deploys run on Fridays, note {n}", ago(100 - n)) for n in range(35)]
    out = groups(its, None, None)
    assert out == [its[5:]]


def test_groups_come_largest_first() -> None:
    two = [item(1, "Likes green tea"), item(2, "Likes green tea a lot")]
    three = [
        item(3, "Deploys run on Fridays"),
        item(4, "Deploys run Fridays"),
        item(5, "Deploys on Fridays"),
    ]
    assert [len(g) for g in groups(two + three, None, None)] == [3, 2]
