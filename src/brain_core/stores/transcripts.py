"""Read-only index of the Claude Code session transcripts of this agent's folder.

Claude Code writes every session to ``~/.claude/projects/<cwd with non-alphanumerics as
dashes>/<session>.jsonl``. Those files hold what the agent never wrote down: the commands it
ran, the errors it hit, what the user asked. Indexing them makes recall useful on day one,
before the agent has remembered anything on purpose.

Only text reaches the index: user and assistant text blocks, Bash commands as ``$ cmd``, other
tool calls as ``[Tool] target``, and the first 400 characters of a tool result. Thinking,
images and hook chatter are skipped; anything that looks like a secret is redacted before it
is stored. A reindex reads each file from the byte offset it stopped at last time.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from brain_core.storage.db import Database
from brain_core.stores.base import Kind, Record, WriteResult
from brain_core.stores.sqlite import fts_query
from brain_core.stores.vault import redact

RECENT_MINUTES = 10  # transcript lines younger than this are the running conversation

_RESULT_CHARS = 400
# the five MCP tools (server key `brain-core` or any other: matched on the part after "__")
BRAIN_TOOLS = frozenset(
    ("brain_recall", "brain_remember", "brain_session", "brain_distill", "brain_status")
)
_TEXT_CHARS = 2_000
_MIN_CHARS = 12
_REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
# transcripts carry whole command lines: the value after a password/token flag and any bare
# 16-hex token (recovery codes) go too; over-redacting a session line costs nothing
_CLI_SECRET = re.compile(
    r"(?i)((?:^|\s)(?:-w|-p|--password|--token|--api-key|--secret)|"
    r"\b(?:password|passwd|token|secret|api[_-]?key)\s*[=:])\s*['\"]?[^\s'\"]{4,}"
    r"|\b[0-9a-f]{16}\b"
)
_WS = re.compile(r"\s+")


def project_dir(projects_root: Path, agent_root: Path) -> Path:
    """Claude Code's folder for a cwd: every non-alphanumeric character becomes a dash. Older
    versions kept underscores; that folder is used when it exists and the new one does not."""
    root = projects_root.expanduser()
    full = str(agent_root.resolve())
    new = root / re.sub(r"[^A-Za-z0-9]", "-", full)
    legacy = root / re.sub(r"[^A-Za-z0-9_]", "-", full)
    return legacy if not new.is_dir() and legacy.is_dir() else new


def index(db: Database, projects_root: Path, agent_root: Path) -> dict[str, int]:
    """Index new transcript bytes for the agent's folder. Returns files seen and rows added."""
    folder = project_dir(projects_root, agent_root)
    files, added = 0, 0
    for path in sorted(folder.glob("*.jsonl")) if folder.is_dir() else []:
        files += 1
        st = path.stat()
        row = db.fetchone("SELECT offset, mtime FROM transcript_files WHERE path = ?", (str(path),))
        offset = int(row["offset"]) if row and st.st_size >= int(row["offset"]) else 0
        if row and offset == st.st_size and float(row["mtime"]) == st.st_mtime:
            continue
        own: set[str] = set()  # ids of brain-core's own tool calls in this file
        with path.open("rb") as fh, db.transaction():
            fh.seek(offset)
            for raw in fh:
                if not raw.endswith(b"\n"):
                    break  # a line still being written; pick it up next time
                offset += len(raw)
                for rid, session, ts, role, text in _rows(raw, path.stem, own):
                    cur = db.execute(
                        "INSERT OR IGNORE INTO transcripts (id, session, ts, role, text) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (rid, session, ts, role, text),
                    )
                    added += cur.rowcount
            db.execute(
                "INSERT OR REPLACE INTO transcript_files (path, offset, mtime) VALUES (?, ?, ?)",
                (str(path), offset, st.st_mtime),
            )
    return {"files": files, "added": added}


def _rows(
    raw: bytes, stem: str, own: set[str] | None = None
) -> list[tuple[str, str, str, str, str]]:
    try:
        obj = json.loads(raw)
    except (ValueError, RecursionError):  # not JSON, or nested deeper than the parser goes
        return []
    if not isinstance(obj, dict):
        return []
    role = obj.get("type")
    message = obj.get("message")
    if role not in ("user", "assistant") or obj.get("isMeta") or not isinstance(message, dict):
        return []
    uuid = str(obj.get("uuid") or "")
    session = str(obj.get("sessionId") or stem)
    ts = str(obj.get("timestamp") or "")
    out = []
    for i, text in enumerate(_texts(message.get("content"), own)):
        text = _REMINDER.sub("", text)
        text = _WS.sub(" ", text).strip()
        if len(text) < _MIN_CHARS or text.startswith("<"):
            continue
        text = _CLI_SECRET.sub(r"\1 [redacted]", redact(text))[:_TEXT_CHARS]
        out.append((f"{uuid}:{i}" if uuid else f"{stem}:{ts}:{i}", session, ts, role, text))
    return out


def _texts(content: Any, own: set[str] | None = None) -> list[str]:
    if isinstance(content, str):
        return [content]
    if not isinstance(content, list):
        return []
    out: list[str] = []
    for block in content:
        if not isinstance(block, dict):
            continue
        kind = block.get("type")
        if kind == "text":
            out.append(str(block.get("text") or ""))
        elif kind == "tool_use":
            name = str(block.get("name") or "tool")
            if own is not None and name.rsplit("__", 1)[-1] in BRAIN_TOOLS:
                own.add(str(block.get("id") or ""))
            inp: dict[str, Any] = block["input"] if isinstance(block.get("input"), dict) else {}
            if name == "Bash" and inp.get("command"):
                out.append(f"$ {inp['command']}")
            else:
                target = next(
                    (
                        str(inp[k])
                        for k in ("description", "file_path", "query", "url")
                        if inp.get(k)
                    ),
                    "",
                )
                out.append(f"[{name}] {target}")
        elif kind == "tool_result":
            if own and str(block.get("tool_use_id") or "") in own:
                # a reply of brain-core's own tools is memory read back: indexed again, a
                # recalled line would become new evidence for itself (0.18.3)
                continue
            body = block.get("content")
            if isinstance(body, list):
                body = " ".join(str(b.get("text") or "") for b in body if isinstance(b, dict))
            if body and _brain_reply(str(body)):
                continue  # the call was indexed in an earlier run, so its id is not known here
            if body:
                # masked before the cut: half a credential is below what a pattern sees
                # (over a window: masking whole tool results made indexing ten times slower)
                # a failed call says so: an error and its fix are what a later session looks for
                mark = "→ [error] " if block.get("is_error") else "→ "
                out.append(mark + redact(str(body)[: _RESULT_CHARS + 8_192])[:_RESULT_CHARS])
    return out


# the top-level keys that mark a reply of each of the five tools
# (every key of a reply, so another tool's result that shares a few is kept)
_REPLY_KEYS = (
    {"query", "scope", "stores", "total", "results"},  # brain_recall
    {"kind", "text", "layers", "id", "status"},  # brain_remember
    {"session_id", "date", "recovery", "brief", "executive_state"},  # brain_session start
    {"agent", "ok", "stores", "context", "session"},  # brain_status
    {"status", "path", "sha256", "words", "source", "title"},  # brain_distill
)


def _brain_reply(body: str) -> bool:
    """Whether a tool result is a reply of brain-core's own tools, by its shape: the call and
    its result can land in two indexing runs, and the call's id is not kept between them."""
    head = body.lstrip()
    if not head.startswith("{"):
        return False
    try:
        obj = json.loads(head)
    except (ValueError, RecursionError):
        return False
    return isinstance(obj, dict) and any(keys <= obj.keys() for keys in _REPLY_KEYS)


class TranscriptStore:
    """Recall over the indexed transcripts. Indexes new bytes once per process, on first read."""

    name = "transcripts"
    ranked = True  # FTS5 bm25 order
    whole = True  # one read covers the only kind it has

    def __init__(
        self, db: Database, projects_root: Path, agent_root: Path | Sequence[Path]
    ) -> None:
        self.db = db
        self.projects_root = projects_root
        # every folder Claude Code runs in for this agent; one table holds them all
        self.agent_roots = [agent_root] if isinstance(agent_root, Path) else list(agent_root)
        self.agent_root = self.agent_roots[0]
        self._indexed = False

    def index(self) -> dict[str, int]:
        self._indexed = True
        out = {"files": 0, "added": 0}
        for root in self.agent_roots:
            for k, v in index(self.db, self.projects_root, root).items():
                out[k] += v
        return out

    def read(self, kind: Kind, query: str | None = None, limit: int = 50) -> list[Record]:
        # `whole`: recall asks once with any kind and drops records whose kind it did not want
        if not self._indexed:
            self.index()
        q = fts_query(query) if query else ""
        if query and not q:
            return []
        # a line younger than this is the conversation asking, not memory: skip it
        cutoff = (datetime.now(UTC) - timedelta(minutes=RECENT_MINUTES)).strftime(
            "%Y-%m-%dT%H:%M:%S"
        )
        if q:
            rows = self.db.fetchall(
                "SELECT t.id, t.session, t.ts, t.role, t.text FROM transcripts_fts f "
                "JOIN transcripts t ON t.rowid = f.rowid WHERE transcripts_fts MATCH ? "
                "AND t.ts < ? ORDER BY bm25(transcripts_fts) LIMIT ?",
                (q, cutoff, limit),
            )
        else:
            rows = self.db.fetchall(
                "SELECT id, session, ts, role, text FROM transcripts WHERE ts < ? "
                "ORDER BY ts DESC LIMIT ?",
                (cutoff, limit),
            )
        return [
            Record(
                r["id"],
                "transcript",
                f"[{r['role']}] {r['text']}",
                _day(r["ts"]),
                "",
                f"transcript://{r['session'][:8]}",
                0,
                {"session": r["session"], "ts": r["ts"]},
            )
            for r in rows
        ]

    readonly = True  # brain_remember never asks it

    def write(
        self, kind: Kind, text: str, *, domain: str = "", when: date | None = None, **extra: str
    ) -> WriteResult:
        return WriteResult(self.name, "", "refused", "transcripts are indexed, never written")

    def health(self) -> tuple[bool, str]:
        try:
            n = self.db.fetchone("SELECT COUNT(*) AS n FROM transcripts")
            f = self.db.fetchone("SELECT COUNT(*) AS n FROM transcript_files")
        except sqlite3.Error as e:
            return (False, f"transcripts: {e}")
        folders = [project_dir(self.projects_root, r) for r in self.agent_roots]
        if not any(f.is_dir() for f in folders):
            return (True, f"transcripts: no sessions yet at {folders[0]}")
        return (True, f"transcripts rows={n['n'] if n else 0} files={f['n'] if f else 0}")


def _day(ts: str) -> date:
    try:
        return date.fromisoformat(ts[:10])
    except ValueError:
        return date.today()
