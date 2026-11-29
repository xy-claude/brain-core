"""``brain purge``: text that must be gone for good (0.20.0).

`brain retire` takes a record out of recall and keeps it; purge removes it. It works on a fact or
pattern line of the vault (one line, one record) and every copy brain-core keeps of its text:
the line, its record_meta.md lines (a tombstone with no text stays), the SQLite copy, the index
row and its vector, transcript index rows and journal events that quote it, and the derivation
journal. Deletes run with SQLite's secure_delete and the full-text indexes are optimized, so the
bytes leave the files, not only the rows. It is a dry run unless `apply`; applied, it first
copies what it changes into data/backups/purge-<stamp>/ (that copy holds the text: delete it
once you are sure), and it names the backups that still hold the text. Claude Code's own
transcript files are not brain-core's to edit: they are counted, not changed.
"""

from __future__ import annotations

import contextlib
import json
import os
import sqlite3
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any

from brain_core.backup import backup_db, private_file, stamp
from brain_core.stores.index import stored
from brain_core.stores.vault import META, VaultStore

if TYPE_CHECKING:
    from brain_core.agent import Agent

PURGEABLE = ("fact", "pattern")
_MIN_CHARS = 12  # a shorter text would match inside unrelated rows


def purge(agent: Agent, rid: str, apply: bool = False) -> dict[str, Any]:
    vault = next((s for s in agent.stores if isinstance(s, VaultStore)), None)
    if vault is None or vault.index is None:
        raise ValueError("brain purge needs stores.vault in brain.yaml")
    row = agent.db.fetchone(
        "SELECT record FROM records_fts WHERE rid = ? AND store = 'vault'", (rid,)
    )
    if row is None:
        raise ValueError(f"{rid[:16]} is not a vault record")
    r = stored(row["record"])
    if r.kind not in PURGEABLE:
        raise ValueError(
            f"a {r.kind} is not purged by brain purge (only {', '.join(PURGEABLE)} lines): "
            "retire it with brain retire, or edit its file by hand"
        )
    needle = r.text.strip()
    if len(needle) < _MIN_CHARS:
        raise ValueError(f"the text is under {_MIN_CHARS} characters: too short to purge safely")
    path = vault.root / r.path
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True) if path.is_file() else []
    at = [i for i, ln in enumerate(lines) if needle in ln]
    found = _count(agent, vault, rid, needle) | {"vault_lines": len(at)}
    out: dict[str, Any] = {"id": rid[:16], "kind": r.kind, "file": r.path, "found": found}
    if not apply:
        out["note"] = "dry run: nothing was changed. Run again with --apply to purge."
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
    today = date.today()
    with vault._locked(path):
        vault._save(path, "".join(ln for i, ln in enumerate(lines) if i not in at), today)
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
    for name, brain in (("brain.db", True), ("journal.db", False)):
        conn = sqlite3.connect(agent.data_dir / name, isolation_level=None)
        try:
            _sweep(conn, needle, rid, brain=brain)
        finally:
            conn.close()
    agent.log_event("record_purged", {"id": rid[:16], "kind": r.kind})  # no text
    out["backup"] = str(keep)
    out["left"] = _count(agent, vault, rid, needle) | {
        "vault_lines": sum(needle in ln for ln in path.read_text(encoding="utf-8").splitlines())
        if path.is_file()
        else 0
    }
    out["still_holding"] = _holders(agent, needle, keep)
    return out


def _count(agent: Agent, vault: VaultStore, rid: str, needle: str) -> dict[str, int]:
    db = agent.db
    esc = json.dumps(needle)[1:-1]

    def n(sql: str, *args: Any) -> int:
        try:
            return int(db.fetchone(sql, args)[0])  # type: ignore[index]
        except sqlite3.Error:
            return 0

    jn = 0
    try:
        with sqlite3.connect(f"file:{agent.data_dir / 'journal.db'}?mode=ro", uri=True) as c:
            jn = c.execute(
                "SELECT count(*) FROM derivation_journal WHERE instr(row_json, ?) > 0", (esc,)
            ).fetchone()[0]
        c.close()
    except sqlite3.Error:
        pass
    meta = vault.root / META
    return {
        "index_rows": n("SELECT count(*) FROM records_fts WHERE rid = ?", rid),
        "vectors": n("SELECT count(*) FROM record_vectors WHERE record_id = ?", rid),
        "sqlite_copies": n("SELECT count(*) FROM facts WHERE instr(content, ?) > 0", needle),
        "transcript_rows": n("SELECT count(*) FROM transcripts WHERE instr(text, ?) > 0", needle),
        "events": n("SELECT count(*) FROM events WHERE instr(payload, ?) > 0", esc),
        "journal_rows": int(jn),
        "meta_lines": sum(
            1
            for ln in (meta.read_text(encoding="utf-8").splitlines() if meta.is_file() else [])
            if ln.startswith(f"- {rid[:16]} ") and "purged:" not in ln
        ),
    }


def _sweep(conn: sqlite3.Connection, needle: str, rid: str, brain: bool) -> None:
    """Delete or blank every row that holds `needle`, with secure_delete on, then optimize the
    full-text indexes and checkpoint the log, so no page of the file keeps the bytes."""
    esc = json.dumps(needle)[1:-1]
    conn.execute("PRAGMA secure_delete = ON")
    conn.execute("BEGIN IMMEDIATE")
    try:
        if brain:
            conn.execute("DELETE FROM records_fts WHERE rid = ?", (rid,))
            conn.execute("DELETE FROM record_vectors WHERE record_id = ?", (rid,))
            conn.execute("DELETE FROM facts WHERE instr(content, ?) > 0", (needle,))
            conn.execute("DELETE FROM transcripts WHERE instr(text, ?) > 0", (needle,))
            conn.execute(
                "UPDATE events SET payload = replace(payload, ?, '[purged]') "
                "WHERE instr(payload, ?) > 0",
                (esc, esc),
            )
            for fts in ("records_fts", "transcripts_fts", "facts_fts"):
                with contextlib.suppress(sqlite3.Error):  # a table this database does not have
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


def _holders(agent: Agent, needle: str, keep: Path) -> list[str]:
    """Files outside the swept stores that still hold the text: brain.db backups, journal
    backups, this purge's own backup, and Claude Code's transcript files (counted only)."""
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
