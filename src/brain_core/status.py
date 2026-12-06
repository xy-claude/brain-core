"""``brain_status``: the agent's health in one call.

Store reachability, knowledge-wiki lint counts, always-loaded context size, last session
close state, pending decisions, and whether recall has been falling back to keywords. No LLM,
no network beyond each store's own health probe.
"""

from __future__ import annotations

import glob
import json
import math
import re
import sqlite3
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from brain_core import update
from brain_core.judge import JUDGE_MODEL
from brain_core.session import _marker, _minutes_ago, closed, exec_note
from brain_core.storage.db import Database
from brain_core.stores.index import RecordIndex
from brain_core.stores.vault import VaultStore, has_secret, redact
from brain_core.stores.vault import read_safe as _read
from brain_core.stores.vectors import RECALL_FILL

if TYPE_CHECKING:
    from brain_core.agent import Agent

_LINK = re.compile(r"\[\[(?:[^\]|]*/)?([^\]|#]+)")
_FM = re.compile(r"^---\n(.*?)\n---", re.S)


def brain_status(agent: Agent) -> dict[str, Any]:
    from brain_core import traits  # local: traits imports this module's parsers

    out: dict[str, Any] = {"agent": agent.name, "ok": True, "stores": {}}
    for s in agent.stores:
        try:
            ok, detail = s.health()
        except Exception as e:
            ok, detail = False, f"{type(e).__name__}: {str(e)[:120]}"
        out["stores"][s.name] = {"ok": ok, "detail": detail}
        out["ok"] = out["ok"] and ok
    vault = next((s for s in agent.stores if isinstance(s, VaultStore)), None)
    unreadable = ""
    if vault is not None:
        try:
            out["knowledge"] = lint(vault.root)
        except OSError as e:  # a folder that cannot be listed: said under attention below
            out["knowledge"] = {"pages": 0, "raw": 0, "issues": [], "issue_count": 0}
            unreadable = f"knowledge lint not run: {type(e).__name__}: {str(e)[:120]}"
        exec_text = _read(vault.root / agent.config.session.executive)
        if note := exec_note(exec_text, agent.config.session.executive):
            out["executive_state"] = note  # a count of 0 would read as "nothing is waiting"
        else:
            # one rule with the traits: a "- None" line is not a decision
            out["pending_decisions"] = len(traits._pending_rows(exec_text))
    index = next(
        (i for s in agent.stores if isinstance(i := getattr(s, "index", None), RecordIndex)), None
    )
    if index is not None and (masked := index.redacted()):
        # the index and every reply hold them masked; the files still hold the real thing
        out["secrets_masked"] = masked
    attention: list[str] = [unreadable] if unreadable else []
    if vault is not None and (
        lost := sorted(
            f for f, why in vault.unread.items() if why != "not UTF-8" and (vault.root / f).exists()
        )
    ):
        # the store is up, so this is not "down"; but the records of these files are missing
        attention.append(
            f"vault: {len(lost)} file(s) could not be read, their records are missing or old: "
            + ", ".join(lost[:3])
        )
    if vault is not None:
        try:
            gone, unmirrored, odd = vault.relations_drift()
        except (OSError, sqlite3.Error):
            gone = unmirrored = odd = 0
        if gone and not (vault.root / "relations.md").exists():
            attention.append(
                f"{gone} relation(s) are only in brain.db: `brain graph migrate` copies them into "
                "relations.md, behind a backup; until then no relation can be saved"
            )
        elif gone:
            attention.append(
                f"{gone} relation(s) in brain.db have no relations.md line (removed by hand, or "
                "saved by an older brain-core): recall leaves them out; `brain graph migrate` "
                "appends them back if they should stay"
            )
        if odd:
            attention.append(
                f"{odd} relation(s) stay in brain.db only: relations.md cannot hold their names "
                "(`[[`, `]]`, `|` or a line break, or `]` or `:` in the predicate). Recall still "
                "finds them there, but deleting brain.db would lose them: the migration is not "
                "complete"
            )
        if unmirrored:
            attention.append(
                f"{unmirrored} relations.md line(s) are not in brain.db yet: an older brain-core "
                "would not see them until the next `brain index`"
            )
        try:
            detached = vault.detached_keys()
        except (OSError, sqlite3.Error, ValueError):
            detached = 0
        if detached:
            attention.append(
                f"{detached} search-key line(s) in record_meta.md fit no indexed record: a "
                "notes or archive folder renamed without `name:` in brain.yaml, or a page "
                "that is gone"
            )
        if vault.entities is not None:
            try:
                problems = vault.entities.problems()
            except (OSError, sqlite3.Error) as e:
                problems = [f"entities not read: {type(e).__name__}"]
            if problems:
                attention.append(
                    f"{len(problems)} entity note problem(s), `brain entities check`: "
                    + "; ".join(problems[:2])
                )
        if vault.claims is not None:
            try:
                out["claims"] = vault.claims.summary()  # M3
            except (OSError, sqlite3.Error, ValueError) as e:
                out["claims"] = {"error": type(e).__name__}
            c = out["claims"]
            if c.get("open_conflicts"):
                attention.append(
                    f"{c['open_conflicts']} claim conflict(s) no person acknowledged: "
                    "`brain claims list`; an `ack:` line in claim_reviews.md marks one as both true"
                )
            if c.get("unread") or c.get("error"):
                attention.append(f"claims: {c.get('error') or c['unread']}")
    out["not_rebuilt"] = rebuild_loss(agent.db)
    try:
        out["journal"] = agent.journal.status()  # M1c: the history brain.db cannot rebuild
    except (OSError, sqlite3.Error) as e:
        out["journal"] = {"integrity": f"unreadable: {type(e).__name__}"}
    if out["journal"].get("integrity") != "ok":
        attention.append(
            f"data/journal.db: {out['journal']['integrity']}; `brain journal restore` merges "
            "the newest backup"
        )
    if stale := backup_stale(agent, out["journal"]):
        attention.append(stale)
    if replaced := out["journal"].get("replaced"):
        attention.append(
            f"data/journal.db was replaced ({replaced}): the history from before it is not in "
            "it. `brain journal restore FILE` merges a journal backup"
        )
    if agent.vectors is not None:
        out["vectors"] = agent.vectors.stats()  # model, rows, rows waiting, worker up or down
    if agent.config.recall.judge == "model":
        cfg = agent.config.recall
        # the model the judge runs on, as Agent.judge picks it: never the runner's default
        out["judge"] = {"mode": "model", "runner": cfg.runner, "model": cfg.model or JUDGE_MODEL}
    if (fell := recall_degraded(agent))["count"]:
        out["recall_degraded"] = fell
        if fell["last_day"]:
            attention.append(
                f"recall fell back to keywords {fell['last_day']} time(s) in the last day: "
                f"{fell['latest']}"
            )
    v = out.get("vectors", {})
    if v.get("pending") and v.get("worker") != "up" and fell.get("vectors_reason"):
        attention.append(
            f"{v['pending']} record(s) wait for a vector and the embed worker could not "
            f"make one: {fell['vectors_reason']}"
        )
    elif v.get("pending") and not v.get("rows"):
        # said before the first recall falls back: a model name that cannot load looks so
        attention.append(
            f"no record has a vector from {v['model']} and {v['pending']} wait, so recall "
            "answers from keywords alone: run `brain index`, and check the model name"
        )
    elif (
        (n := v.get("records", 0))
        and v["pending"] > RECALL_FILL
        and v["pending"] > n * (1 - VECTOR_COVERAGE)
    ):
        # a backlog the next recall cannot clear: 17% covered read as OK before (2026-11-23)
        attention.append(
            f"{v['pending']} of {n} records have no vector from {v['model']} "
            f"({100 * (n - v['pending']) // n}% covered), so a search by meaning cannot find "
            f"them and a recall embeds only {RECALL_FILL} at a time: run `brain index`"
        )
    out["context"] = _context(agent)
    if agent.config.models is not None:
        from brain_core import models

        out["models"] = models.status(agent)
    out["tools"] = tool_metrics(agent)
    if newer := update.notice(agent.data_dir):  # read from a file `brain daily` wrote; no network
        out["update"] = newer
    if (misses := recall_misses(agent))["count"]:
        out["recall_misses"] = misses
    marker = _marker(agent)
    last_close = marker.read_text().strip() if marker.exists() else ""
    starts = agent.recent_events(event_type="session_start", limit=1)
    last_start = str(starts[0].payload.get("session_id", "")) if starts else ""
    out["session"] = {
        "last_start": last_start,
        "last_close": last_close,
        "current": agent.current_session,
        "unclosed": bool(last_start)
        and last_start not in closed(agent)
        and last_start != agent.current_session,
    }
    if out["knowledge"].get("issues") if vault else False:
        out["ok"] = False
    if attention:
        out["attention"] = attention
        out["ok"] = False
    try:
        out["traits"] = traits.compute(agent, out)
    # one folder that cannot be listed, or a typo in traits.yaml, must not stop the report
    except (OSError, yaml.YAMLError) as e:
        out["traits"] = {}
        out.setdefault("attention", []).append(
            f"traits not computed: {type(e).__name__}: {str(e)[:120]}"
        )
        out["ok"] = False
    return out


BACKUP_DAYS = 2  # a journal backup older than this, or none, is said under attention


def backup_stale(agent: Agent, journal: dict[str, Any]) -> str:
    """Why the journal's backups are behind, or "". The journal is the one store no rebuild
    gives back, and its copies stopped for six days unseen once (2026-11-23 to 11-29)."""
    from brain_core import cron  # local: cron imports this module

    if other := cron.backup_owner(agent):
        journal["backup"] = None
        return (
            f"this workspace's journal is not backed up: its backup folder holds the copies of "
            f"the workspace at {other}, which has the same `name:`. Give this one its own name; "
            f"or, if that workspace moved here, delete the {cron.OWNER} file in that folder"
        )
    try:
        newest = cron.newest_journal_backup(agent)
    except OSError as e:
        return f"journal backups not checked: {type(e).__name__}"
    journal["backup"] = newest.isoformat() if newest else None
    started = str(journal.get("started") or "")[:10]
    try:
        age = (date.today() - date.fromisoformat(started)).days
    except ValueError:
        age = 0
    if age <= BACKUP_DAYS:
        return ""  # a journal this young has had no night to be copied in
    fix = "`brain cron install` schedules the daily copy, `brain journal backup` takes one now"
    if newest is None:
        return f"data/journal.db has never been backed up: {fix}"
    if (days := (date.today() - newest).days) > BACKUP_DAYS:
        return f"the newest backup of data/journal.db is {days} days old ({newest}): {fix}"
    return ""


def recall_misses(agent: Agent, days: int = 30) -> dict[str, Any]:
    """What written memory could not answer: the queries `brain_recall` logged as misses,
    most asked first. Each is a fact to write or an eval case to add."""
    today = date.today()
    per: dict[str, dict[str, Any]] = {}
    for e in agent.recent_events(event_type="recall_miss", limit=500):
        if (today - e.occurred_at.date()).days > days:
            continue
        # masked here too: a question logged before this release is in the table as asked
        q = redact(str(e.payload.get("query", "")))
        d = per.setdefault(q, {"query": q, "count": 0, "best": e.payload.get("best", 0.0)})
        d["count"] += 1
    top = sorted(per.values(), key=lambda d: -d["count"])[:5]
    return {"window_days": days, "count": sum(d["count"] for d in per.values()), "top": top}


# the journal events that keep what was asked or saved, and the field that holds it
_LOGGED = {"recall_miss": "query", "recall_repair": "query", "brain_remember": "text"}
VECTOR_COVERAGE = 0.95  # below this share of records with a vector, health says so


def backups_unmasked(agent: Agent) -> list[tuple[str, int | None]]:
    """The copies of brain.db a migration left in ``data/backups``, each with how many
    transcript rows and journal events in it the mask would hide today (None: unreadable).
    Read only: ``--remask`` never edits a backup, and deleting one is the owner's call."""
    out: list[tuple[str, int | None]] = []
    marks = ",".join("?" * len(_LOGGED))
    for f in sorted((agent.data_dir / "backups").glob("brain-*.db")):
        try:
            c = sqlite3.connect(f"file:{f}?mode=ro", uri=True)
            try:
                n = sum(
                    1
                    for (t,) in c.execute("SELECT text FROM transcripts")
                    if t and has_secret(t) and redact(t) != t
                )
                for kind, payload in c.execute(
                    f"SELECT event_type, payload FROM events WHERE event_type IN ({marks})",
                    tuple(_LOGGED),
                ):
                    said = str(json.loads(payload or "{}").get(_LOGGED[kind], ""))
                    n += redact(said) != said
            finally:
                c.close()
        except (sqlite3.Error, ValueError):
            out.append((f.name, None))
            continue
        out.append((f.name, n))
    return out


def unmasked(agent: Agent, remask: bool = False) -> dict[str, int]:
    """What ``brain.db`` stored before the mask knew a format: transcript index rows, and the
    journal's copies of what was asked or saved (the question of a recall miss or a miss
    repair, the text of a ``brain_remember``) that ``redact`` would change today. ``remask``
    rewrites them
    masked, in the database only: no transcript file is touched, and a second run finds
    nothing. Every transcript row is read, so `brain doctor` calls this and ``brain_status``
    does not."""
    db = agent.db
    rows = [
        (*r, new)
        for r in db.execute("SELECT id, session, ts, role, text FROM transcripts")
        if has_secret(r["text"]) and (new := redact(r["text"])) != r["text"]
    ]
    events = []
    marks = ",".join("?" * len(_LOGGED))
    for r in db.execute(
        f"SELECT id, event_type, payload FROM events WHERE event_type IN ({marks})", tuple(_LOGGED)
    ):
        payload, field = json.loads(r["payload"] or "{}"), _LOGGED[r["event_type"]]
        said = str(payload.get(field, ""))
        if (masked := redact(said)) != said:
            events.append((json.dumps({**payload, field: masked}), r["id"]))
    if remask:
        with db.transaction():
            for rid, session, ts, role, _old, new in rows:
                # deleted and inserted, so the table's own triggers rewrite the search mirror
                db.execute("DELETE FROM transcripts WHERE id = ?", (rid,))
                db.execute(
                    "INSERT INTO transcripts (id, session, ts, role, text) VALUES (?, ?, ?, ?, ?)",
                    (rid, session, ts, role, new),
                )
            for payload, eid in events:
                db.execute("UPDATE events SET payload = ? WHERE id = ?", (payload, eid))
    return {"transcripts": len(rows), "events": len(events)}


def recall_degraded(agent: Agent, days: int = 7) -> dict[str, Any]:
    """How often recall answered from keywords alone because the vector search or the model
    judge could not be used: the ``recall_degraded`` events `brain_recall` logs, with the
    latest reason. ``vectors_reason`` is the latest one the vector search gave, if any."""
    events = [
        e
        for e in agent.recent_events(event_type="recall_degraded", limit=500)
        if _minutes_ago(e.occurred_at) <= days * 1440
    ]

    def why(e: Any) -> str:
        return f"{e.payload.get('part', '?')}: {str(e.payload.get('reason', ''))[:160]}"

    out: dict[str, Any] = {
        "window_days": days,
        "count": len(events),
        "last_day": sum(1 for e in events if _minutes_ago(e.occurred_at) <= 1440),
    }
    if events:  # newest first; the journal's clock is UTC
        at = events[0].occurred_at.isoformat(sep=" ", timespec="minutes")
        out["latest"] = f"{why(events[0])} ({at} UTC)"
    if vec := next((e for e in events if e.payload.get("part") == "vectors"), None):
        out["vectors_reason"] = str(vec.payload.get("reason", ""))[:160]
    return out


def usage(agent: Agent, days: int = 30) -> dict[str, Any]:
    """How the memory is used, from the tables every call already writes (0.19.0): per tool the
    calls, latency and reply size at the median and p95, the median of each recall stage, and
    the events that say whether the loops close: misses against repairs, starts against clean
    ends. Numbers only; no question or record text."""

    def pct(xs: list[float], p: float) -> float:
        xs = sorted(xs)
        return round(xs[max(0, math.ceil(p * len(xs)) - 1)], 1) if xs else 0.0

    window = (f"-{days} days",)
    per: dict[str, dict[str, Any]] = {}
    stages: dict[str, list[float]] = {}
    for r in agent.db.fetchall(
        "SELECT metric_name, value, tags FROM metrics WHERE metric_name LIKE 'tool.%' "
        "AND recorded_at >= datetime('now', ?)",
        window,
    ):
        tags = json.loads(r["tags"] or "{}")
        d = per.setdefault(r["metric_name"][5:], {"ms": [], "tokens": [], "errors": 0})
        d["ms"].append(float(r["value"]))
        d["tokens"].append(float(tags.get("tokens", 0)))
        d["errors"] += int(tags.get("error", 0))
        for k, v in (tags.get("stages") or {}).items():
            if isinstance(v, int | float):
                stages.setdefault(k, []).append(float(v))
    tools = {
        name: {
            "calls": len(d["ms"]),
            "p50_ms": pct(d["ms"], 0.5),
            "p95_ms": pct(d["ms"], 0.95),
            "p50_tokens": pct(d["tokens"], 0.5),
            "p95_tokens": pct(d["tokens"], 0.95),
            "errors": d["errors"],
        }
        for name, d in sorted(per.items())
    }
    events = {
        str(r[0]): int(r[1])
        for r in agent.db.fetchall(
            "SELECT event_type, count(*) FROM events WHERE occurred_at >= datetime('now', ?) "
            "GROUP BY event_type",
            window,
        )
    }
    return {
        "window_days": days,
        "tools": tools,
        "recall_stages_p50_ms": {k: pct(v, 0.5) for k, v in sorted(stages.items())},
        "misses": events.get("recall_miss", 0),
        "repairs": events.get("recall_repair", 0),
        "session_starts": events.get("session_start", 0),
        "session_ends": events.get("session_end", 0),
        "degraded": events.get("recall_degraded", 0),
    }


def tool_metrics(agent: Agent, days: int = 30) -> dict[str, Any]:
    """Per-tool calls, runtime, response tokens and errors from `metrics`, with the two
    diagnostics the tool-design guidance names: error rate → clarify descriptions; answers
    near the cap → paginate."""
    rows = agent.db.fetchall(
        "SELECT metric_name, value, tags FROM metrics WHERE metric_name LIKE 'tool.%' "
        "AND recorded_at >= datetime('now', ?)",
        (f"-{days} days",),
    )
    acc: dict[str, dict[str, Any]] = {}
    for r in rows:
        tags = json.loads(r["tags"] or "{}")
        d = acc.setdefault(r["metric_name"][5:], {"ms": [], "tokens": 0, "errors": 0})
        d["ms"].append(float(r["value"]))
        d["tokens"] += int(tags.get("tokens", 0))
        d["errors"] += int(tags.get("error", 0))
    per: dict[str, dict[str, int]] = {}
    hints: list[str] = []
    for name, d in sorted(acc.items()):
        ms = sorted(d["ms"])
        n = len(ms)
        per[name] = {
            "calls": n,
            "avg_ms": round(sum(ms) / n),
            "p95_ms": round(ms[max(0, math.ceil(0.95 * n) - 1)]),  # nearest-rank
            "avg_tokens": d["tokens"] // n,
            "errors": d["errors"],
        }
        if n >= 5 and d["errors"] / n > 0.1:
            hints.append(
                f"{name}: {d['errors']}/{n} calls failed; clarify its parameter descriptions"
            )
        if name == "brain_recall" and n >= 5 and per[name]["avg_tokens"] > 4000:
            hints.append("brain_recall answers run near the cap; lower `limit` or use `offset`")
    return {"window_days": days, "per_tool": per, "hints": hints}


def lint(root: Path) -> dict[str, Any]:
    """Orphans, index drift, pages without sources, raw never compiled (knowledge_tracker port)."""
    kdir, rdir = root / "knowledge", root / "raw"
    issues: list[str] = []
    pages = [p for p in kdir.glob("*.md") if not p.name.startswith("_")] if kdir.exists() else []
    index = _read(kdir / "_index.md")
    for p in pages:
        if p.stem not in index:
            issues.append(f"{p.name} missing from _index.md")
        fm = _frontmatter(p)
        if "sources" not in fm and "## Source" not in _read(p):
            issues.append(f"{p.name} has no sources")
    for link in _LINK.findall(index):
        if not (kdir / f"{link.strip()}.md").exists():
            issues.append(f"_index.md links to missing page {link.strip()}")
    raws = sorted(rdir.glob("*.md")) if rdir.exists() else []
    for r in raws:
        if _frontmatter(r).get("compiled_into", "[]").strip() in ("[]", ""):
            issues.append(f"raw/{r.name} never compiled")
    return {
        "pages": len(pages),
        "raw": len(raws),
        "issues": issues[:20],
        "issue_count": len(issues),
    }


def context_paths(agent: Agent) -> list[Path]:
    """The always-loaded files ``status.context_files`` names, globs resolved from brain.yaml's
    folder."""
    base = agent.config_path.parent if agent.config_path else Path.cwd()
    out: list[Path] = []
    for pat in agent.config.status.context_files:
        p = Path(pat).expanduser()
        out += [Path(f) for f in sorted(glob.glob(str(p if p.is_absolute() else base / p)))]
    return out


def _context(agent: Agent) -> dict[str, Any]:
    base = agent.config_path.parent if agent.config_path else Path.cwd()
    files: dict[str, int] = {}
    for f in context_paths(agent):
        files[f.relative_to(base).as_posix() if str(f).startswith(str(base)) else str(f)] = (
            len(f.read_bytes()) // 4
        )
    return {"tokens": sum(files.values()), "files": files}


def _frontmatter(path: Path) -> dict[str, str]:
    m = _FM.match(_read(path))
    if not m:
        return {}
    out: dict[str, str] = {}
    for ln in m.group(1).splitlines():
        if ":" in ln and not ln.startswith((" ", "-")):
            k, v = ln.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def _is_table_chrome(line: str) -> bool:
    cells = [c.strip() for c in line.strip("|").split("|")]
    return all(re.fullmatch(r"-+", c) for c in cells if c) or cells[0].lower() in (
        "decision",
        "#",
        "id",
        "title",
    )


def rebuild_loss(db: Database) -> dict[str, int]:
    """Rows only ``brain.db`` holds: deleting it to rebuild the index loses them."""

    def count(sql: str) -> int:
        try:
            row = db.fetchone(sql)
        except sqlite3.Error:  # a table an older schema lacks holds nothing
            return 0
        return int(row[0]) if row else 0

    return {
        "events": count("SELECT count(*) FROM events"),
        "metrics": count("SELECT count(*) FROM metrics"),
        "sole facts": count(
            "SELECT count(*) FROM facts WHERE json_extract(metadata, '$.sole') = '1'"
        ),
        "v0.1 rows": sum(
            count(f"SELECT count(*) FROM {t}") for t in ("decisions", "hsam_days", "reflections")
        ),
    }
