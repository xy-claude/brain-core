"""``brain dream``: once a week a small model reads groups of related facts and patterns and
stages, in the inbox, three kinds of proposal: retire a line a newer one replaces, merge lines
that say the same thing, and a pattern two or more lines show together. Each names the record
ids it rests on (its parents).

Nothing in memory changes: dream writes only the inbox file and its own events. A proposal is
applied when a person or the agent confirms it (``brain retire``, ``brain_remember``).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from typing import TYPE_CHECKING

from brain_core import graph_view, recall
from brain_core.derive import _jaccard
from brain_core.stores.vault import VaultStore

if TYPE_CHECKING:
    from brain_core.agent import Agent

K = 5  # nearest stored vectors per line
FLOOR = 0.75  # cosine at or above which two lines are linked
BLOCK = 512  # rows compared at a time
WORD_LINK = 0.35  # token overlap that links two lines of one kind when there are no vectors
GROUP_MAX = 30  # newest lines a group keeps
TEXT_CHARS = 300
SHOWN_CHARS = 120  # of a quoted line in the inbox
KNOWN_JACCARD = 0.6  # token overlap with a live pattern: already known
SECTION = "Dream proposals"
KINDS = ("fact", "pattern")


@dataclass(frozen=True)
class Item:
    id: str  # the record id's first 16 characters
    kind: str
    text: str
    day: date | None


def items(agent: Agent, vault: VaultStore) -> list[Item]:
    """The live facts and patterns of the index, in the order they were indexed. A record a
    newer one replaced, or one taken out with ``brain retire``, is left out."""
    retired = vault.retired() | {
        rid[:16]
        for rid, d in vault.meta().items()
        if (v := d.get("retired", "").strip()) and not v.startswith("no")
    }
    out: list[Item] = []
    seen: set[str] = set()
    for row in agent.db.fetchall(
        "SELECT rid, kind, record FROM records_fts WHERE kind IN (?, ?) ORDER BY rowid", KINDS
    ):
        rid = row["rid"]
        if rid in seen:
            continue  # the same record indexed twice
        seen.add(rid)
        if rid[:16] in retired:
            continue
        d = json.loads(row["record"])
        # an undated line carries its file's date, which is not the line's
        undated = not d.get("date") or (d.get("extra") or {}).get("legacy") == "undated"
        day = None if undated else date.fromisoformat(str(d["date"])[:10])
        text = graph_view._MARKS.sub("", d.get("text") or "").strip()
        out.append(Item(rid[:16], row["kind"], text, day))
    return out


def is_new(item: Item, since: datetime | None) -> bool:
    """Dated on or after the day of the last dream (records carry local dates, no time)."""
    return since is None or (item.day is not None and item.day >= since.astimezone().date())


def groups(
    items: list[Item], vectors: graph_view.Vectors | None, since: datetime | None
) -> list[list[Item]]:
    """Related items, largest group first. Linked by nearest stored vectors, or by shared
    words between lines of one kind when there are none. A group lists undated then oldest
    first, keeps its GROUP_MAX newest, and holds 2 or more items, 1 or more new."""
    ids = [i.id for i in items]
    short = None if vectors is None else ([v[:16] for v in vectors[0]], vectors[1])
    links, why = graph_view._nearest(short, ids, K, FLOOR, BLOCK)
    if not links and why:
        words = [recall.tokens(i.text) for i in items]
        # shortcut: every pair is compared, fine for a few thousand lines; index the words first
        # if a brain without vectors outgrows that
        links = [
            (a.id, items[y].id)
            for x, a in enumerate(items)
            for y in range(x + 1, len(items))
            if items[y].kind == a.kind and _jaccard(words[x], words[y]) >= WORD_LINK
        ]
    parent = {i: i for i in ids}

    def root(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in links:
        parent[root(a)] = root(b)
    found: dict[str, list[Item]] = {}
    for it in items:
        found.setdefault(root(it.id), []).append(it)
    out = []
    for members in found.values():
        group = sorted(members, key=lambda i: (i.day is not None, i.day or date.min))[-GROUP_MAX:]
        if len(group) >= 2 and any(is_new(i, since) for i in group):
            out.append(group)
    return sorted(out, key=len, reverse=True)
