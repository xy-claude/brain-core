"""``brain purge``: text that must be gone for good (0.19.0).

`brain retire` takes a record out of recall and keeps it; purge removes it. It works on a fact or
pattern line of the vault (one line, one record) and every copy brain-core keeps of its text:
its own line, its record_meta.md lines (a tombstone with no text stays), the SQLite copy, the
index row and its vector, transcript index rows and journal events that quote it, and the
derivation journal. Deletes run with SQLite's secure_delete, the full-text indexes are optimized
and the databases vacuumed, so the bytes leave the files, not only the rows.

It is a dry run unless `apply`. Applied, it first copies what it changes into
data/backups/purge-<stamp>/ (that copy holds the text: delete it once you are sure); then sweeps
the databases, and only then edits the vault, so a run that fails part-way can be run again. Other
records that quote the text (a banner's "(was: ...)", a session note) are named, never deleted: they
are records of their own. So are the backups that still hold it, and a Hindsight store, which
brain-core cannot reach into. Claude Code's own transcript files are not brain-core's to edit.
The memory page (memory-graph.html), when there is one, is written again without the record.
"""

from __future__ import annotations

import contextlib
import json
import os
import sqlite3
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any

from brain_core import graph_view
from brain_core.backup import backup_db, private_file, stamp
from brain_core.remember import _TITLE
from brain_core.stores.base import Kind, normalize
from brain_core.stores.hindsight import HindsightStore
from brain_core.stores.index import stored
from brain_core.stores.vault import META, VaultStore

if TYPE_CHECKING:
    from brain_core.agent import Agent

PURGEABLE = ("fact", "pattern")
_OWN = "kind IN ('fact', 'pattern')"  # the purged line's own index row, not a note's
_MIN_CHARS = 12  # a shorter text would match inside unrelated rows
_EVENT_CHARS = 200  # a brain_remember event keeps the first 200 characters of what was saved


def purge(agent: Agent, rid: str, apply: bool = False) -> dict[str, Any]:
    vault = next((s for s in agent.stores if isinstance(s, VaultStore)), None)
    if vault is None or vault.index is None:
        raise ValueError("brain purge needs stores.vault in brain.yaml")
    row = agent.db.fetchone(
        # a session note that repeats a fact word for word has its id: the fact comes first
        "SELECT record FROM records_fts WHERE rid = ? AND store = 'vault' "
        "ORDER BY kind NOT IN ('fact', 'pattern')",
        (rid,),
    )
    if row is None:
        raise ValueError(f"{rid[:16]} is not a vault record")
    r = stored(row["record"])
    if r.kind not in PURGEABLE:
        raise ValueError(
            f"a {r.kind} is not purged by brain purge (only {', '.join(PURGEABLE)} lines): "
            "retire it with brain retire, or edit its file by hand"
        )
    # a titled pattern's line puts its title first; its SQLite row and save event hold the text
    needle = _TITLE.sub("", r.text.strip())
    if len(needle) < _MIN_CHARS:
        raise ValueError(f"the text is under {_MIN_CHARS} characters: too short to purge safely")
    path = vault.root / r.path
    out: dict[str, Any] = {
        "id": rid[:16],
        "kind": r.kind,
        "file": r.path,
        "found": _count(agent, vault, r.kind, path, rid, needle),
    }
    if not apply:
        out["note"] = "dry run: nothing was changed. Run again with --apply to purge."
        out["quoted_by"] = _quoting(agent, vault, rid, needle)
        out["page"] = _page(agent, apply)
        return out
    taken = stamp()
    keep = agent.data_dir / "backups" / f"purge-{taken}"
    keep.mkdir(parents=True)
    os.chmod(keep, 0o700)
    backup_db(agent.db, keep, taken)  # checked; raises, and nothing is changed, if it is not sound
    _copy_db(agent.data_dir / "journal.db", keep / "journal.db")
    for f in (path, vault.root / META):
        if f.is_file():
            private_file(keep / f.name, f.read_bytes())
    # the databases first: a sweep that fails (a lock held too long) leaves the line, so the
    # record is still there to purge again
    _sweep(agent.data_dir / "journal.db", needle, rid, brain=False)
    _sweep(agent.data_dir / "brain.db", needle, rid, brain=True)
    today = date.today()
    with vault._locked(path):
        # read again under the lock: a line another server appended since is kept
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        own = [x.line for x in vault._records(r.kind, text, r.path, today) if x.id == rid]
        lines = text.splitlines(keepends=True)
        vault._save(path, "".join(ln for n, ln in enumerate(lines, 1) if n not in own), today)
    meta = vault.root / META
    if meta.is_file():
        with vault._locked(meta):
            kept = [
                ln
                for ln in meta.read_text(encoding="utf-8").splitlines(keepends=True)
                if not ln.startswith(f"- {rid[:16]} ")
            ]
            kept.append(f"- {rid[:16]} | purged: {today.isoformat()}\n")  # no text in it
            vault._save(meta, "".join(kept), today)
    vault.read(r.kind, "sync", 1)  # the index drops the row the file no longer holds
    _sweep(agent.data_dir / "brain.db", needle, rid, brain=True)  # and anything the sync saw
    agent.log_event("record_purged", {"id": rid[:16], "kind": r.kind})  # no text
    out["page"] = _page(agent, apply)  # after the sync and the last sweep: built without it
    out["backup"] = str(keep)
    out["left"] = _count(agent, vault, r.kind, path, rid, needle)
    out["quoted_by"] = _quoting(agent, vault, rid, needle)
    out["still_holding"] = _holders(agent, needle, keep)
    return out


def _page(agent: Agent, apply: bool) -> str:
    """The memory page holds the record's text as a star's label: rewritten, or why not. A page
    that fails to build leaves the purge standing."""
    page = graph_view.page_path(agent)
    if not page.is_file():
        return "absent"
    if not apply:
        return f"holds the text; --apply writes it again: {page}"
    try:
        graph_view.write_memory_page(agent)
    except Exception as e:
        return f"failed: {type(e).__name__}: {e}"
    return f"rewritten: {page}"


def _db(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path, timeout=10, isolation_level=None)


def _count(
    agent: Agent, vault: VaultStore, kind: Kind, path: Path, rid: str, needle: str
) -> dict[str, int]:
    esc, head = json.dumps(needle)[1:-1], json.dumps(needle[:_EVENT_CHARS])[1:-1]

    def n(sql: str, *args: Any) -> int:
        try:
            return int(agent.db.fetchone(sql, args)[0])  # type: ignore[index]
        except sqlite3.Error:
            return 0

    jn = 0
    with contextlib.suppress(sqlite3.Error):
        c = sqlite3.connect(f"file:{agent.data_dir / 'journal.db'}?mode=ro", uri=True)
        try:
            jn = c.execute(
                "SELECT count(*) FROM derivation_journal WHERE instr(row_json, ?) > 0", (esc,)
            ).fetchone()[0]
        finally:
            c.close()
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    meta = vault.root / META
    return {
        "own_line": len([x for x in vault._records(kind, text, "", date.today()) if x.id == rid]),
        "index_rows": n(f"SELECT count(*) FROM records_fts WHERE rid = ? AND {_OWN}", rid),
        "vectors": n("SELECT count(*) FROM record_vectors WHERE record_id = ?", rid),
        "sqlite_copies": sum(
            normalize(str(row[1])) == normalize(needle)
            for row in agent.db.fetchall("SELECT id, content FROM facts")
        ),
        "transcript_rows": n("SELECT count(*) FROM transcripts WHERE instr(text, ?) > 0", needle),
        "events": n("SELECT count(*) FROM events WHERE instr(payload, ?) > 0", head),
        "journal_rows": int(jn),
        "meta_lines": sum(
            1
            for ln in (meta.read_text(encoding="utf-8").splitlines() if meta.is_file() else [])
            if ln.startswith(f"- {rid[:16]} ") and "purged:" not in ln
        ),
    }


def _quoting(agent: Agent, vault: VaultStore, rid: str, needle: str) -> list[str]:
    """Other records whose text holds the purged one: named, not touched (a banner quotes the
    old value it replaced; a session note can repeat a fact)."""
    out = []
    for row in agent.db.fetchall(
        f"SELECT rid, record FROM records_fts WHERE rid <> ? OR NOT ({_OWN})", (rid,)
    ):
        other = stored(row["record"])
        if needle in other.text or needle[:120] in other.text:
            out.append(f"{other.path}:{other.line} ({other.kind} {row['rid'][:16]})")
    return sorted(set(out))


def _sweep(db_path: Path, needle: str, rid: str, brain: bool) -> None:
    """Delete or blank every row that holds `needle`, with secure_delete on, then optimize the
    full-text indexes, checkpoint the log and vacuum, so no page of the file keeps the bytes."""
    if not db_path.is_file():
        return
    esc, head = json.dumps(needle)[1:-1], json.dumps(needle[:_EVENT_CHARS])[1:-1]
    conn = _db(db_path)
    try:
        conn.execute("PRAGMA secure_delete = ON")
        conn.execute("BEGIN IMMEDIATE")
        try:
            if brain:
                conn.execute(f"DELETE FROM records_fts WHERE rid = ? AND {_OWN}", (rid,))
                conn.execute("DELETE FROM record_vectors WHERE record_id = ?", (rid,))
                for fid, content in conn.execute("SELECT id, content FROM facts").fetchall():
                    if normalize(str(content)) == normalize(needle):
                        conn.execute("DELETE FROM facts WHERE id = ?", (fid,))
                conn.execute("DELETE FROM transcripts WHERE instr(text, ?) > 0", (needle,))
                for pat in dict.fromkeys((esc, head)):
                    conn.execute(
                        "UPDATE events SET payload = replace(payload, ?, '[purged]') "
                        "WHERE instr(payload, ?) > 0",
                        (pat, pat),
                    )
                for fts in ("records_fts", "transcripts_fts", "facts_fts"):
                    with contextlib.suppress(sqlite3.Error):  # a table this database lacks
                        conn.execute(f"INSERT INTO {fts}({fts}) VALUES ('optimize')")
            else:
                conn.execute(
                    "UPDATE derivation_journal SET row_json = replace(row_json, ?, '[purged]') "
                    "WHERE instr(row_json, ?) > 0",
                    (esc, esc),
                )
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.execute("VACUUM")  # free pages written over and given back
    finally:
        conn.close()


def _holders(agent: Agent, needle: str, keep: Path) -> list[str]:
    """Files and stores beyond the swept ones that still hold the text: brain.db backups,
    journal backups, this purge's own backup, and a Hindsight store if one is configured."""
    from brain_core import cron

    raw = needle.encode("utf-8")
    places = [
        *sorted((agent.data_dir / "backups").rglob("*.db")),
        *sorted(cron._journal_root(agent).glob("journal-*.db")),
        *sorted(keep.iterdir()),
    ]
    out = []
    for f in dict.fromkeys(places):
        try:
            if raw in f.read_bytes():
                out.append(str(f))
        except OSError:
            continue
    if any(isinstance(s, HindsightStore) for s in agent.stores):
        out.append("Hindsight: the text was retained there too; brain-core cannot delete it")
    return out


def _copy_db(src: Path, dst: Path) -> None:
    if not src.is_file():
        return
    private_file(dst)
    s, d = sqlite3.connect(f"file:{src}?mode=ro", uri=True), sqlite3.connect(dst)
    try:
        s.backup(d)
    finally:
        s.close()
        d.close()
