"""The v0.1 SQLite/FTS5 fact table as a store adapter (always on)."""

from __future__ import annotations

import sqlite3
from datetime import date

from brain_core.memory import structured
from brain_core.storage.db import Database
from brain_core.stores.base import Kind, Record, WriteResult, record_id
from brain_core.stores.index import match_query

_KINDS: dict[Kind, str] = {"fact": "fact", "pattern": "pattern"}


def fts_query(query: str) -> str:
    """Quote every word so FTS5 syntax characters (``-``, ``:``) cannot break the match."""
    # the index's words: letters of any script, no stopwords (ASCII-only dropped "José" to "Jos")
    return match_query(query)


class SqliteStore:
    name = "sqlite"
    ranked = True  # FTS5 bm25 orders results; recall needs one call per kind

    def __init__(self, db: Database) -> None:
        self.db = db

    def read(self, kind: Kind, query: str | None = None, limit: int = 50) -> list[Record]:
        if kind not in _KINDS:
            return []
        q = fts_query(query) if query else None
        if query and not q:
            return []
        facts = structured.recall(self.db, query=q, kind=_KINDS[kind], limit=limit)
        return [
            Record(
                record_id(f.content),
                kind,
                f.content,
                f.created_at.date(),
                next((t.split(":", 1)[1] for t in f.tags if t.startswith("domain:")), ""),
                f.metadata.get("path", f"sqlite://facts/{f.id}"),
                int(f.metadata.get("line", 0)),
                # `sole`: no vault file held the line when it was saved (see brain_remember)
                {"fact_id": str(f.id), **({"sole": "1"} if f.metadata.get("sole") else {})},
            )
            for f in facts
        ]

    def write(
        self, kind: Kind, text: str, *, domain: str = "", when: date | None = None, **extra: str
    ) -> WriteResult:
        if kind not in _KINDS:
            return WriteResult(self.name, "", "refused", f"sqlite holds fact|pattern, not {kind}")
        rid = record_id(text)
        before = self.db.fetchone("SELECT COUNT(*) AS n FROM facts")
        tags = [f"domain:{domain}"] if domain else []
        fact = structured.remember(self.db, text, kind=_KINDS[kind], tags=tags, metadata=extra)
        after = self.db.fetchone("SELECT COUNT(*) AS n FROM facts")
        grew = bool(before and after and after["n"] > before["n"])
        if not grew and bool(fact.metadata.get("sole")) != bool(extra.get("sole")):
            # saved again: the row is a copy when a vault file holds the line this time, and
            # the only copy when none does (the line was deleted and the vault write failed)
            self.db.execute(
                "UPDATE facts SET metadata = json_set(coalesce(metadata, '{}'), '$.sole', '1') "
                "WHERE id = ?"
                if extra.get("sole")
                else "UPDATE facts SET metadata = json_remove(metadata, '$.sole') WHERE id = ?",
                (fact.id,),
            )
        return WriteResult(self.name, rid, "written" if grew else "exists", f"facts/{fact.id}")

    def health(self) -> tuple[bool, str]:
        try:
            n = self.db.fetchone("SELECT COUNT(*) AS n FROM facts")
        except sqlite3.Error as e:
            return (False, f"sqlite: {e}")
        return (True, f"sqlite facts={n['n'] if n else 0}")
