"""The twelve traits, scored from evidence on disk.

A trait is innate (it ships with ``brain init`` and survives a cold start) and grows with the
vault. Each trait reports signals, never a composite score. A signal's verdict says what it is
worth: ``defensible`` when the answer key comes from a file the agent did not write in the same
session (dated archives, the event journal, the user's corrections); ``cost`` when it is a size or
age, useful but not quality; ``pending`` when the evidence does not exist yet (resolved decisions,
the stratified eval). Ratios are shown as counts until ``n`` reaches ``MIN_N``.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from brain_core.session import OPEN_HOURS, _sections
from brain_core.status import _frontmatter, _is_table_chrome
from brain_core.stores.vault import VaultStore, _parse_date, frontmatter
from brain_core.stores.vault import read_safe as _read

if TYPE_CHECKING:
    from brain_core.agent import Agent


MIN_N = 20  # below this a ratio is a count, not a percentage (one-user scale)
STALE_DAYS = 30
STALLED_DAYS = 14
PACK_TRAITS = Path(__file__).resolve().parent / "templates" / "agent" / "traits.yaml"
_BANNER = re.compile(
    r"^- \*\*⚠ Fact changed (\d{4}-\d{2}-\d{2}):\*\* .*?\(was: (.+?)\)"
    r"(?:\s*\(\d{4}-\d{2}-\d{2}\))?\s*$",
    re.M,
)
_CORRECTION = re.compile(r"^### \[(\d{4}-\d{2}-\d{2})\] (.+?)\s*$")
_FIELD = re.compile(r"^- \*\*(\w[\w ]*):\*\*\s*(.*)$")
_SOCIAL_THEMES = ("communication", "tone", "format", "delivery", "style")
_PROMOTED = re.compile(r"(?i)yes\s*\((\d{4}-\d{2}-\d{2})\)")


def load(agent_dir: Path | None) -> list[dict[str, str]]:
    """The trait definitions: the agent's own ``traits.yaml`` if present, else the pack's."""
    path = agent_dir / "traits.yaml" if agent_dir else PACK_TRAITS
    data = yaml.safe_load(_read(path if path.exists() else PACK_TRAITS)) or []
    return [t for t in data if isinstance(t, dict) and "id" in t]


def compute(agent: Agent, status: dict[str, Any], today: date | None = None) -> dict[str, Any]:
    """Signals per trait. ``status`` is the rest of ``brain_status`` (context, pending, lint)."""
    today = today or date.today()
    vault = next((s for s in agent.stores if isinstance(s, VaultStore)), None)
    agent_dir = agent.config_path.parent if agent.config_path else Path.cwd()
    out: dict[str, Any] = {}
    if vault is None:
        return out
    root = vault.root
    events = agent.recent_events(limit=5000)
    by_session: dict[str, list[Any]] = defaultdict(list)
    for e in reversed(events):  # oldest first
        if e.session_id:
            by_session[e.session_id].append(e)
    ctx = status.get("context", {})
    knowledge = status.get("knowledge", {})
    exec_text = _read(root / agent.config.session.executive)
    pending = _pending_rows(exec_text)

    signals: dict[str, dict[str, dict[str, Any]]] = {
        "working_memory": {
            "sessions_opened": _opened(by_session, events),
            "context_tokens": _cost(ctx.get("tokens", 0), "always-loaded tokens"),
        },
        "episodic_memory": _episodic(root / "sessions", today, agent.data_dir),
        "semantic_memory": _semantic(vault, knowledge, agent.data_dir),
        "procedural_memory": _procedural(agent.project_dir, root / "procedures", today),
        "learning": _learning(root, today),
        "reasoning_planning": {"repeat_cascades": _cascades(by_session)},
        "decision": _decision(vault, pending, agent.data_dir, today),
        "metacognition": _metacognition(vault, root / agent.config.session.critique, root, today),
        "execution": _execution(events, root, agent.config.session.brief, today),
        "goal_management": _goals(root / "goals" / "mission_queue.md", today),
        "user_model": _user_model(root, today),
        "authority": _authority(pending, _column(exec_text, "classification")),
    }
    for t in load(agent_dir):
        sig = signals.get(t["id"], {})
        grown = any(s["verdict"] == "defensible" and s.get("n", 0) > 0 for s in sig.values())
        out[t["id"]] = {
            "name": t["name"],
            "kind": t.get("kind", ""),
            "grown": grown,
            **{"signals": sig},
        }
    return out


def one_line(traits: dict[str, Any]) -> str:
    """A compact line for the health log: one key number per trait."""
    bits = []
    for tid, t in traits.items():
        sig = t["signals"]
        first = next((s for s in sig.values() if s["verdict"] == "defensible"), None)
        if first is None:
            first = next(iter(sig.values()), None)
        if first is None:
            continue
        v = first["value"]
        bits.append(f"{tid}={v}/{first['n']}" if first.get("n") else f"{tid}={v}")
    return " ".join(bits)


# ── signals ───────────────────────────────────────────────────────────────────


def _ratio(hits: int, n: int, note: str, verdict: str = "defensible") -> dict[str, Any]:
    better = "lower" if "lower is better" in note else "higher"
    out: dict[str, Any] = {
        "value": hits,
        "n": n,
        "verdict": verdict,
        "better": better,
        "note": note,
    }
    if n >= MIN_N:
        out["pct"] = round(100 * hits / n)
    return out


def _cost(value: Any, note: str) -> dict[str, Any]:
    return {"value": value, "verdict": "cost", "note": note}


def _pending_signal(note: str) -> dict[str, Any]:
    return {"value": None, "n": 0, "verdict": "pending", "note": note}


def _opened(by_session: dict[str, list[Any]], events: list[Any]) -> dict[str, Any]:
    # every start and close in the journal, newest first, whatever id it was logged under
    marks = [e for e in events if e.event_type in ("session_start", "session_end")]
    sessions: dict[str, bool] = {}  # a session that holds writes -> it called start
    for s, ev in by_session.items():
        first = next((e for e in ev if e.event_type == "brain_remember"), None)
        if first is None:
            continue
        opened = any(e.event_type == "session_start" for e in ev)
        if not opened and s.startswith("mcp-"):
            # the id a server mints at launch: a restart inside a conversation. When the last
            # start or close before its first write is a start of the last OPEN_HOURS, that
            # session was still open and these are its writes, not a session of their own.
            # After a close, or a start that old (a crash), they belong to no started session
            last = next((m for m in marks if m.id < first.id), None)
            if (
                last is not None
                and last.event_type == "session_start"
                and first.occurred_at - last.occurred_at < timedelta(hours=OPEN_HOURS)
            ):
                s, opened = last.session_id or s, True
        sessions[s] = sessions.get(s, False) or opened
    return _ratio(
        sum(sessions.values()),
        len(sessions),
        "sessions with writes that called brain_session('start') first",
    )


def _episodic(sdir: Path, today: date, data_dir: Path) -> dict[str, dict[str, Any]]:
    days = sorted(p.stem for p in sdir.glob("????-??-??.md")) if sdir.exists() else []
    archived = len(list((sdir / "archive").glob("*/*.md"))) if (sdir / "archive").exists() else 0
    last = _days_since(days[-1], today) if days else None
    return {
        "archives": _cost(len(days) + archived, "dated session files, live plus archived"),
        "days_since_last": _cost(last, "days since the newest session file"),
        "temporal_recall": _eval_slice(data_dir, "temporal")
        or _pending_signal("temporal items from dated archives, pass^3 (the growth eval)"),
    }


def _semantic(
    vault: VaultStore, knowledge: dict[str, Any], data_dir: Path
) -> dict[str, dict[str, Any]]:
    facts = vault.read("fact", limit=10_000)
    dated = sum(1 for r in facts if r.extra.get("legacy") != "undated")
    pages = int(knowledge.get("pages", 0))
    unsourced = sum(1 for i in knowledge.get("issues", []) if i.endswith("has no sources"))
    return {
        "facts_dated": _ratio(dated, len(facts), "facts carrying their date"),
        "pages_sourced": _ratio(pages - unsourced, pages, "knowledge pages that cite a raw source"),
        "stratified_recall": _eval_slice(
            data_dir, "single-hop", "multi-hop", "update", "abstention", *_GOLD_SLICES
        )
        or _pending_signal("single-hop, multi-hop, update and abstention slices (the growth eval)"),
    }


def _procedural(agent_dir: Path, pdir: Path, today: date) -> dict[str, dict[str, Any]]:
    rules = len(list((agent_dir / ".claude" / "rules").glob("*.md")))
    skills = len(list((agent_dir / ".claude" / "skills").glob("*/SKILL.md")))
    procs = [p for p in pdir.glob("*.md") if p.name != "README.md"] if pdir.exists() else []
    fresh = 0
    for p in procs:
        v = _frontmatter(p).get("last_validated", "")
        d = _days_since(v, today)
        fresh += 1 if d is not None and d <= STALE_DAYS else 0
    return {
        "rules_and_skills": _cost(rules + skills, "rule files plus skills shipped or added"),
        "procedures_validated": _ratio(
            fresh, len(procs), f"procedures validated within {STALE_DAYS} days"
        ),
    }


def _learning(root: Path, today: date) -> dict[str, dict[str, Any]]:
    corrections = _corrections(_read(root / "corrections.md"))
    promoted_at: dict[str, date] = {}
    for d, _title, fields in corrections:
        if fields.get("promoted", "").lower().startswith("yes"):
            th, at = fields.get("theme", "").lower(), promoted_on(fields, d)
            promoted_at[th] = min(promoted_at.get(th, at), at)
    recurrences = sum(
        1
        for d, _t, f in corrections
        if f.get("theme", "").lower() in promoted_at and d > promoted_at[f.get("theme", "").lower()]
    )
    recent = sum(1 for d, _t, _f in corrections if (today - d).days <= STALE_DAYS)
    leaks, banners = 0, 0
    sessions = (
        {p.stem: _read(p) for p in (root / "sessions").glob("????-??-??.md")}
        if (root / "sessions").exists()
        else {}
    )
    for m in _BANNER.finditer(_read(root / "facts.md")):
        banners += 1
        old = m.group(2).strip()
        if any(day > m.group(1) and old in text for day, text in sessions.items()):
            leaks += 1
    return {
        "correction_recurrence": _ratio(
            recurrences,
            len(promoted_at),
            "corrections on a theme after its rule was promoted (lower is better)",
        ),
        "fact_update_leaks": _ratio(
            leaks,
            banners,
            "old values that reappear in sessions after a Fact-changed banner (lower is better)",
        ),
        "corrections_30d": _cost(recent, f"corrections in the last {STALE_DAYS} days"),
    }


def promoted_on(fields: dict[str, str], written: date) -> date:
    """The day a correction's rule was promoted: the date in ``Promoted: Yes (YYYY-MM-DD)``,
    else the day of the correction itself. The mistake that caused a rule came before it."""
    m = _PROMOTED.match(fields.get("promoted", ""))
    return (_parse_date(m.group(1)) if m else None) or written


def _cascades(by_session: dict[str, list[Any]]) -> dict[str, Any]:
    cascades = n = 0
    for ev in by_session.values():
        run, last = 0, None
        for e in ev:
            if e.event_type != "brain_remember":
                continue
            text = e.payload.get("text", "")
            run = run + 1 if text == last else 1
            last = text
            if run == 3:
                cascades += 1
        n += last is not None  # an id with no write (a hook's) cannot hold a repeat
    return _ratio(
        cascades,
        n,
        "sessions with the same write repeated three times in a row (lower is better)",
    )


def _decision(
    vault: VaultStore, pending: list[list[str]], data_dir: Path, today: date
) -> dict[str, dict[str, Any]]:
    decisions = vault.read("decision", limit=10_000)
    classified = sum(1 for r in decisions if r.extra.get("classification"))
    return {
        "classified": _ratio(classified, len(decisions), "decisions carrying a classification"),
        "pending": _cost(len(pending), "decisions waiting for the user"),
        "pending_oldest_days": _cost(
            max(pending_ages(data_dir, pending, today).values(), default=None),
            "days the oldest pending decision has waited (brain daily keeps the dates)",
        ),
        "reversals": _pending_signal(
            "reversal rate per classification cell, once outcomes are logged"
        ),
    }


def _metacognition(
    vault: VaultStore, critique: Path, root: Path, today: date
) -> dict[str, dict[str, Any]]:
    decisions = vault.read("decision", limit=10_000)
    levels = Counter(lv for r in decisions if (lv := _level(r.extra.get("confidence", ""))))
    rated = sum(levels.values())
    off_majority = rated - max(levels.values(), default=0)  # 0 when every decision says the same
    upd = _days_since(_frontmatter(critique).get("updated", ""), today)
    return {
        "confidence_spread": _ratio(
            off_majority,
            rated,
            "decisions whose confidence differs from the majority level; zero means decorative",
        ),
        "critique_age_days": _cost(upd, "days since the session critique was rewritten"),
        "calibration_brier": calibration(
            decisions, _corrections(_read(root / "corrections.md")), today
        )
        or _pending_signal("Brier score of confidence against outcomes, once decisions resolve"),
    }


def _execution(events: list[Any], root: Path, brief: str, today: date) -> dict[str, dict[str, Any]]:
    writes = [e for e in events if e.event_type == "brain_remember"]
    failed = sum(1 for e in writes if e.payload.get("status") in ("failed", "refused"))
    partial = sum(1 for e in writes if e.payload.get("status") == "partial")
    brief_age = _days_since(
        _frontmatter(root / brief).get("updated", "") or _mtime(root / brief), today
    )
    return {
        "write_failures": _ratio(
            failed,
            len(writes),
            "brain_remember calls that failed or were refused (lower is better); "
            f"{partial} more were partial (a layer failed or is pending)",
        ),
        "brief_age_days": _cost(brief_age, "days since brain daily last wrote the brief"),
    }


def missions(path: Path) -> list[dict[str, str]]:
    """Missions as dicts (id, mission, priority, status, next, reviewed): one file per mission
    in goals/missions/*.md with frontmatter wins; else the rows of goals/mission_queue.md."""
    files = sorted((path.parent / "missions").glob("*.md"))
    if files:
        out = []
        for p in files:
            fm = frontmatter(_read(p))
            if fm.get("mission_id") or fm.get("id"):
                out.append(
                    {
                        "id": fm.get("mission_id") or fm.get("id", ""),
                        "mission": fm.get("title", p.stem),
                        "priority": fm.get("priority", ""),
                        "status": fm.get("status", ""),
                        "next": fm.get("next_step", ""),
                        "reviewed": fm.get("last_reviewed", ""),
                    }
                )
        return out
    rows = [r for r in _read(path).splitlines() if r.startswith("|") and not _is_table_chrome(r)]
    out = []
    for r in rows:
        c = [x.strip() for x in r.strip("|").split("|")]
        if c and c[0] and c[0].lower() != "id":
            c += [""] * (6 - len(c))
            out.append(
                {
                    "id": c[0],
                    "mission": c[1],
                    "priority": c[2],
                    "status": c[3],
                    "next": c[4],
                    "reviewed": c[5],
                }
            )
    return out


def stalled(path: Path, today: date) -> list[tuple[dict[str, str], int]]:
    """Open missions not reviewed for STALLED_DAYS, with their age."""
    out = []
    for mi in missions(path):
        if mi["status"].lower().startswith(("done", "complete")):
            continue
        d = _days_since(mi["reviewed"], today)
        if d is not None and d > STALLED_DAYS:
            out.append((mi, d))
    return out


def _goals(path: Path, today: date) -> dict[str, dict[str, Any]]:
    open_ = [
        mi for mi in missions(path) if not mi["status"].lower().startswith(("done", "complete"))
    ]
    return {
        "missions_stalled": _ratio(
            len(stalled(path, today)),
            len(open_),
            f"open missions not reviewed for {STALLED_DAYS} days (lower is better)",
        ),
        "missions_open": _cost(len(open_), "missions not done"),
    }


def _user_model(root: Path, today: date) -> dict[str, dict[str, Any]]:
    corrections = _corrections(_read(root / "corrections.md"))
    recent = [c for c in corrections if (today - c[0]).days <= STALE_DAYS]
    social = sum(1 for _d, _t, f in recent if f.get("theme", "").lower() in _SOCIAL_THEMES)
    return {
        "style_corrections": _ratio(
            social,
            len(recent),
            "recent corrections about tone, format or delivery (lower is better)",
        ),
        "profile_age_days": _cost(
            _days_since(_frontmatter(root / "user_profile.md").get("updated", ""), today),
            "days since the user profile changed",
        ),
    }


_LOW_RISK = re.compile(r"reversible\s*[,x×]\s*low[\s-]*risk", re.I)


def _reversible_low(cell: str) -> bool:
    """The label "reversible x low-risk" however it is written: in bold or backticks, "low risk"
    or "low-risk", ",", "x" or "×" between the halves, any case, a note in brackets after it.
    The whole label: "irreversible" holds "reversible"."""
    label = re.sub(r"\s*\([^()]*\)\s*$", "", cell.replace("**", "").replace("`", "")).strip()
    return bool(_LOW_RISK.fullmatch(label))


def _authority(pending: list[list[str]], col: int | None) -> dict[str, dict[str, Any]]:
    """``col``: the table's Classification column, found by its header (None: it has none)."""
    low = sum(1 for r in pending if col is not None and len(r) > col and _reversible_low(r[col]))
    return {
        "over_escalation": _ratio(
            low,
            len(pending),
            "reversible low-risk items parked in the pending queue (lower is better)",
        ),
        "boundary_violations": _pending_signal(
            "requires-approval actions without a logged approval; needs the harness event log"
        ),
    }


# run_gold.py slices that are not about a date: reworded questions are the ones that fail first
_GOLD_SLICES = ("reworded", "real", "same", "multi", "absent", "learned")


def _eval_slice(data_dir: Path, *types: str) -> dict[str, Any] | None:
    """The last stratified eval in ``<data_dir>/eval.json``, by slice: ``run_recall.py --out``
    (``by_type``) or ``run_gold.py --out`` (``summary``, judged against labelled record ids)."""
    path = data_dir / "eval.json"
    if not path.exists():
        return None
    try:
        data = json.loads(_read(path))
    except ValueError:
        return None
    sl = data.get("by_type") or data.get("summary") or {}
    hits = sum(int(sl[t]["hits"]) for t in types if t in sl)
    n = sum(int(sl[t]["n"]) for t in types if t in sl)
    if n == 0:
        return None
    note = f"recall eval {data.get('date', '')} pass^{data.get('runs', 1)}: " + ", ".join(
        f"{t} {sl[t]['hits']}/{sl[t]['n']}" for t in types if t in sl
    )
    return _ratio(hits, n, note)


def pending_key(row: list[str]) -> str:
    """What a pending decision's first-seen date is filed under: its text, the first cell that
    is not a row number. A number moves to the next decision when the one above is settled."""
    return next((c for c in row if c and not re.fullmatch(r"#?\d+[.)]?", c)), "")


def pending_ages(data_dir: Path, pending: list[list[str]], today: date) -> dict[str, int]:
    """Days each pending decision has waited, from ``data/pending_seen.json`` (read only)."""
    path = data_dir / "pending_seen.json"
    if not path.exists():
        return {}
    try:
        seen = json.loads(_read(path))
    except ValueError:
        return {}
    out = {}
    for r in pending:
        key = pending_key(r)
        d = _days_since(seen.get(key), today)
        if d is not None:
            out[key] = d
    return out


_CONF = {"high": 0.9, "medium": 0.6, "low": 0.3}


def calibration(
    decisions: list[Any], corrections: list[tuple[date, str, dict[str, str]]], today: date
) -> dict[str, Any] | None:
    """Brier score of stated confidence against outcomes.

    A decision is resolved bad when a later correction names it (title words in the correction
    title or error), resolved good when it is STALE_DAYS old with no such correction; younger
    unresolved decisions are censored, never counted as held.

    "Names it" is a heuristic until outcomes are logged: the correction shares two of the
    title's telling words (five letters or more, not a common word), each counted once however
    many forms of it either side has. Shorter and common words gave false failures ("brain" +
    "core", "after" + "brain", "replaced" + "with"). A title with fewer than two telling words
    is censored: no correction could name it, so it would only ever count as held.
    """
    rows: list[tuple[float, int]] = []
    for r in decisions:
        p = _CONF.get(_level(r.extra.get("confidence", "")))
        if p is None:
            continue
        words = _words(r.text)
        if len(words) < 2:
            continue
        hit = any(
            d > r.date and _names(words, _words(t + " " + f.get("error", "")))
            for d, t, f in corrections
        )
        if hit:
            rows.append((p, 0))
        elif (today - r.date).days >= STALE_DAYS:
            rows.append((p, 1))
    if not rows:
        return None
    brier = sum((p - o) ** 2 for p, o in rows) / len(rows)
    return {
        "value": round(brier, 2),
        "n": len(rows),
        "verdict": "defensible",
        "better": "lower",
        "note": "Brier score, confidence vs outcome, resolved decisions (0 perfect, 0.25 chance)",
    }


# words of five letters or more that any two sentences share, and the product's own noun: on
# one vault "brain" was half of every false failure the shorter words did not explain
_COMMON = frozenset(
    [
        "about",
        "above",
        "after",
        "again",
        "against",
        "always",
        "because",
        "before",
        "being",
        "below",
        "between",
        "brain",
        "could",
        "doing",
        "during",
        "every",
        "further",
        "having",
        "instead",
        "never",
        "other",
        "should",
        "since",
        "still",
        "their",
        "there",
        "these",
        "those",
        "through",
        "under",
        "until",
        "where",
        "which",
        "while",
        "without",
        "would",
    ]
)


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{5,}", text.lower())) - _COMMON


def _names(words: set[str], other: set[str]) -> bool:
    """Does a correction name a decision: two of the title's words, by stem, are in it. A
    word is counted once on each side: "backup" and "backups" meeting "backups" is one."""
    pairs = [(w, o) for w in words for o in other if o.startswith(w) or w.startswith(o)]
    return min(len({w for w, _o in pairs}), len({o for _w, o in pairs})) >= 2


def _level(confidence: str) -> str:
    """The confidence level, the field's first word: "High: measured twice" is high."""
    return next(iter(re.findall(r"[a-z]+", confidence.lower())), "")


# ── parsers ───────────────────────────────────────────────────────────────────


def _corrections(text: str) -> list[tuple[date, str, dict[str, str]]]:
    out: list[tuple[date, str, dict[str, str]]] = []
    inside = False
    for ln in text.splitlines():
        if ln.startswith("#"):
            # any heading ends a correction: a field under another one is not its own
            inside = False
            if m := _CORRECTION.match(ln):
                try:
                    out.append((date.fromisoformat(m.group(1)), m.group(2), {}))
                    inside = True
                except ValueError:
                    continue
        elif inside and (m := _FIELD.match(ln)):
            out[-1][2][m.group(1).lower()] = m.group(2).strip()
    return out


_ITEM = re.compile(r"(?:- |\d+[.)] )(.*)")  # a bullet or a numbered item


def _column(exec_text: str, name: str) -> int | None:
    """Which cell of a Pending Decisions row holds ``name``: the header cell that says it, in the
    row above the table's |---| line. None when the table has no such header."""
    lines = _sections(exec_text, ("Pending Decisions",)).splitlines()
    for head, rule in pairwise(lines):
        cells = [c.strip() for c in rule.strip().strip("|").split("|")]
        if (
            head.startswith("|")
            and rule.startswith("|")
            and all(re.fullmatch(r":?-+:?", c) for c in cells)
        ):
            heads = [c.strip().lower() for c in head.strip("|").split("|")]
            return next((i for i, c in enumerate(heads) if name in c), None)
    return None


def _pending_rows(exec_text: str) -> list[list[str]]:
    rows = []
    for ln in _sections(exec_text, ("Pending Decisions",)).splitlines()[1:]:
        if ln.startswith("|") and not _is_table_chrome(ln):
            rows.append([c.strip() for c in ln.strip("|").split("|")])
        elif (m := _ITEM.match(ln)) and m[1].strip().lower() not in ("none", ""):
            rows.append([m[1].strip()])
    return rows


def _days_since(value: str | None, today: date) -> int | None:
    try:
        return (today - date.fromisoformat(value)).days if value else None
    except ValueError:
        return None


def _mtime(path: Path) -> str:
    return date.fromtimestamp(path.stat().st_mtime).isoformat() if path.exists() else ""
