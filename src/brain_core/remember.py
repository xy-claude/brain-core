"""``brain_remember``: one write, every store, in a fixed order, with per-layer status.

Order: vault → sqlite → hindsight → graph (graph only for ``relation``). Beside a vault a
relation is a relations.md line first; the graph table mirrors it for older versions and is
written only once the line is. Before writing, the
vault (SQLite when there is no vault) is scanned for a near-duplicate (skipped) or a
contradiction (written with the ``⚠ Fact changed`` banner, old line kept). A layer that fails
is reported, never swallowed.
"""

from __future__ import annotations

import contextlib
import re
from collections import Counter
from collections.abc import Sequence
from datetime import date
from typing import Any

from brain_core.recall import _WAS, WAS_CHARS, tokens
from brain_core.stores.base import Kind, Record, Store, WriteResult, normalize, record_id
from brain_core.stores.graph import relation_text, split_relation, unsafe_relation
from brain_core.stores.vault import redact, refuses_write

ORDER = ("vault", "sqlite", "hindsight", "graph")
DUPLICATE = 0.8  # Jaccard at or above: a near-identical line
CONTRADICTION = 0.5  # Jaccard at or above: close enough to be the same fact restated
# Words whose change flips a statement rather than naming another thing: a line that differs
# from a held one only by these and by values is a correction of it ("does not use" → "does
# use"). Tokens as recall's tokens() makes them: no apostrophe, and "always" also as "alway"
_POLARITY = frozenset(
    [
        "not",
        "no",
        "nor",
        "never",
        "always",
        "alway",
        "none",
        "nothing",
        "nobody",
        "neither",
        "cannot",
        "cant",
        "dont",
        "doesnt",
        "didnt",
        "isnt",
        "arent",
        "wasnt",
        "werent",
        "wont",
        "wouldnt",
        "shouldnt",
        "couldnt",
        "hasnt",
        "havent",
        "hadnt",
        "mustnt",
        "neednt",
        "shant",
    ]
)
# a weekday or a month is a value, as a number is ("standup moved from Tuesday to Thursday").
# "may" is left out: it is a verb far more often than the month
_CALENDAR = frozenset(
    [
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
        "january",
        "february",
        "march",
        "april",
        "june",
        "july",
        "august",
        "september",
        "october",
        "november",
        "december",
    ]
)
# a negation brings its auxiliary along ("uses" → "does not use", "can't" → "can"): the
# auxiliary says nothing on its own
# words that carry nothing a change could turn on: an auxiliary or modal brought in by a
# negation ("uses" → "does not use", "can't" → "can"), and the definite article. Not "a": in
# "plan A" it is the thing named
_NEUTRAL = frozenset(
    [
        "do", "does", "did", "can", "will", "would", "should", "could", "has", "have", "had",
        "shall", "must", "may", "might", "the", "an",
    ]
)  # fmt: skip
# cut from a word's ends, never from inside it: sentence punctuation and quotes. A leading "."
# (.25, .env), "-" (--force, -5) or "_" (_id) is part of the word; "_x_" is markdown emphasis
_TAIL = ".,;:!?)]}\"'*`"
_HEAD = "([{\"'*`"
_NUM = re.compile(r"\d[\d.,:/-]*")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_TITLE = re.compile(r"^\*\*[^*]+\*\* — ")  # as VaultStore writes a titled pattern
_BANNER = re.compile(r"^\*\*⚠ Fact changed \d{4}-\d{2}-\d{2}:\*\* (.*?)(?: \(was: .*\))?$", re.S)


def brain_remember(
    stores: Sequence[Store],
    text: str,
    kind: Kind,
    *,
    domain: str = "",
    source: str = "",
    mission: str | None = None,
    when: date | None = None,
    force: bool = False,
    **extra: str,
) -> dict[str, Any]:
    text = text.strip()
    if (
        kind == "relation"
        and not text
        and all(extra.get(k) for k in ("subject", "predicate", "object"))
    ):
        text = relation_text(extra["subject"], extra["predicate"], extra["object"])
    if kind == "entity" and not text and extra.get("name"):
        text = extra["name"]
    if not text:
        raise ValueError("text must not be empty")
    if any(refuses_write(str(v)) for v in (text, domain, source, mission or "", *extra.values())):
        raise ValueError("text looks like it contains a secret; nothing was written to any store")
    _check_provenance(extra)
    if kind == "episode":
        _check_episode(extra)
    when = when or date.today()
    ordered = sorted(stores, key=lambda s: ORDER.index(s.name) if s.name in ORDER else len(ORDER))
    if kind != "relation":
        ordered = [s for s in ordered if s.name != "graph"]
    # a store that is only read (transcripts, notes folders) is not a layer of a write
    ordered = [s for s in ordered if not getattr(s, "readonly", False)]
    vaulted = any(s.name == "vault" for s in ordered)
    # until `brain graph migrate` has made relations.md behind a backup, no relation is saved:
    # the first write would make the file without one
    vault = next((s for s in ordered if s.name == "vault"), None)
    if kind == "relation" and (n := getattr(vault, "relations_unmigrated", lambda: 0)()):
        raise ValueError(
            f"brain.db holds {n} relation(s) and relations.md does not exist yet: run `brain "
            "graph migrate` first, which moves them into it behind a backup; nothing was written"
        )
    # a relation the line cannot hold is refused before any store, as a secret is: else
    # Hindsight would keep what the file and its mirror cannot
    if (
        kind == "relation"
        and vaulted
        and (parts := split_relation(text, extra))
        and (why := unsafe_relation(*parts))
    ):
        raise ValueError(f"relations.md cannot hold this relation: {why}; nothing was written")

    match = _closest(ordered, kind, text) if kind in ("fact", "pattern") else None
    out: dict[str, Any] = {"kind": kind, "text": text, "layers": {}}
    verdict = _verdict(text, match[0], match[1], kind) if match else None
    if match and verdict == "same" and not force:
        out.update(id=match[0].id, status="duplicate", duplicate_of=_brief(match[0]))
        # the way to say a line just written replaces another: the same text again, naming it
        if old := extra.get("supersedes", "").strip().lower():
            out.update(_supersede(ordered, match[0].id, old, when))
        # so is the way to say when it stopped being true, or who says so: kept for the held line
        said = {k: extra[k] for k in ("valid", "until", "asserted_by", "basis") if extra.get(k)}
        if said:
            for s in ordered:
                if callable(note := getattr(s, "_note_meta", None)):
                    note(match[0].id, when, said)
                    out["provenance"] = said
        return out
    if match and verdict == "close":
        # a near line that differs by more than values and a negation may be a correction or
        # another thing said alike (port 5432 of one system, 5433 of another): the line is
        # written either way, and the agent says which
        out["possible_change"] = {
            **_brief(match[0]),
            "note": "a close line is held. If the new one replaces it, save the same text "
            f"again with extra={{'supersedes': '{match[0].id[:16]}'}}; if both hold, do nothing",
        }
    if (given := extra.get("supersedes", "").strip().lower()) and verdict != "change":
        # the caller's own claim of a replacement, on a new line: checked as on a duplicate
        checked = _supersede_check(ordered, given)
        if checked:
            out.update(checked)
            extra.pop("supersedes", None)
        else:
            out["supersedes"] = given[:16]
    if match and verdict == "change":
        out["contradiction"] = _brief(match[0])
        # the start of the old line is enough for recall to know it, and a fact that changes
        # often does not grow by its whole history each time
        # masked: a line SQLite kept from before the pattern knew its key is not copied on
        was = redact(match[0].text)[:WAS_CHARS]
        text = f"**⚠ Fact changed {when.isoformat()}:** {text} (was: {was})"
        out["text"] = text
        extra.setdefault("supersedes", match[0].id)  # recall ranks the old value below this one

    if source:
        extra["source"] = source
    if mission:
        extra["mission"] = mission
    results: list[WriteResult] = []
    held = False  # a vault file holds the line
    for store in ordered:
        # with no vault, or one that failed, the SQLite row is the only copy: it says so, and
        # recall answers from it where it otherwise leaves the vault's lines to the index
        more = {"sole": "1"} if store.name == "sqlite" and not held else {}
        try:
            if store.name == "graph" and kind == "relation" and vaulted and not held:
                # the mirror follows the file: a row with no line would be a relation only an
                # older version sees
                r = WriteResult(
                    store.name, record_id(text), "refused", "not mirrored: no vault line"
                )
            else:
                r = store.write(kind, text, domain=domain, when=when, **{**extra, **more})
        except Exception as e:  # a crashing layer is a failed layer, not a crashed call
            r = WriteResult(store.name, record_id(text), "failed", f"{type(e).__name__}: {e}"[:200])
        held = held or (store.name == "vault" and r.status in ("written", "exists"))
        results.append(r)
        out["layers"][store.name] = {"status": r.status, "detail": r.detail}
    # the id the record is kept under: a decision is keyed by its title, a titled pattern by
    # the whole bullet, so record_id(text) named no record
    out["id"] = next((r.id for r in results if r.store == "vault" and r.id), record_id(text))
    live = [r.status for r in results if r.status != "refused"]
    if not live or all(s == "failed" for s in live):
        out["status"] = "failed"
    elif "failed" in live or "pending" in live:
        out["status"] = "partial"
    elif all(s == "exists" for s in live):
        out["status"] = "exists"
    else:
        out["status"] = "written"
    if kind == "relation" and held and (parts := split_relation(text, extra)):
        # M7: a relation that cannot hold beside one already held is said now, not found later
        with contextlib.suppress(Exception):  # the line is written; a failed check is no error
            if found := _clashes(vault, record_id(relation_text(*parts))):
                out["contradiction"] = found
    return out


def _clashes(vault: Any, rid: str) -> dict[str, Any] | None:
    """The claims a newly written relation conflicts with on its functional predicate and
    role (both true on the same days, no person acknowledged it), as the reply's
    `contradiction`."""
    claims = getattr(vault, "claims", None)
    if claims is None:
        return None
    vault.read("relation", "sync", 1)  # the line becomes a claim
    claims.settle()
    mine = [r[0] for r in claims.db.fetchall(
        "SELECT DISTINCT claim_id FROM claim_evidence WHERE record_id = ?", (rid,)
    )]  # fmt: skip
    today = date.today().isoformat()
    # a window of two dated claims holds on every day of it; one through an undated line holds
    # only on today, and only if today falls in it (J.2)
    others = {
        r[0]
        for cid in mine
        for r in claims.db.fetchall(
            "SELECT CASE WHEN claim_a = ? THEN claim_b ELSE claim_a END FROM claim_conflicts "
            "WHERE (claim_a = ? OR claim_b = ?) AND acknowledged = 0 AND (scope = 'interval' OR "
            "((overlap_from IS NULL OR overlap_from <= ?) AND (overlap_to IS NULL OR ? < "
            "overlap_to)))",
            (cid, cid, cid, today, today),
        )
    }
    if not others:
        return None
    from brain_core.knowledge.net import display

    held = claims.load(sorted(others))
    return {
        "with": sorted(display(c, claims) for c in held.values()),
        "note": "both are held true on the same days, and the predicate takes one value: end "
        "the old one with an `until:` line in record_meta.md, or mark both true with an "
        "`ack:` line in claim_reviews.md",
    }


def _closest(stores: Sequence[Store], kind: Kind, text: str) -> tuple[Record, float] | None:
    """Best Jaccard match among local stores (Hindsight is skipped: slow, and it dedups itself)."""
    new = tokens(text)
    if not new:
        return None
    # the files are the truth: SQLite's copy of a line the owner deleted or changed by hand
    # must not answer "duplicate" or pose as the old value. A row no file ever held is not a
    # copy, and is compared with like any other record
    copies = any(s.name == "vault" for s in stores)
    # a line a newer one replaced is not what a save is compared with: a value changed back
    # to an earlier one is a change of the current line, not a duplicate of the retired one
    retired: set[str] = set()
    for store in stores:
        if hasattr(store, "retired"):
            with contextlib.suppress(OSError):
                retired |= store.retired()
    best: tuple[Record, float] | None = None
    said = _words(text)

    def exact(r: Record) -> bool:
        return _words(core(r.text, kind)) == said

    for store in stores:
        if getattr(store, "whole", False):
            continue
        try:
            recs = store.read(kind, text if getattr(store, "ranked", False) else None, 2000)
        except Exception:
            continue
        # so is a line a "Fact changed" banner quotes: a lite install and an older banner have
        # no link, and every banner carries the quote
        quoted: dict[str, set[str]] = {}
        for r in recs:
            for m in _WAS.finditer(r.text):
                quoted.setdefault(normalize(m.group(1)).lower(), set()).add(r.id)
        for r in recs:
            if quoted.get(normalize(redact(r.text)[:WAS_CHARS]).lower(), set()) - {r.id}:
                continue
            # the same text again is let through: the vault gets the line, the row its copy
            if (
                copies
                and store.name == "sqlite"
                and (not r.extra.get("sole") or r.id == record_id(text))
            ):
                continue
            if r.id[:16] in retired:
                continue
            old = tokens(core(r.text, kind))
            j = len(new & old) / len(new | old) if old else 0.0
            # on a tie the line with the same words wins: "Server A" and "Server B" share
            # every token, and a save of B again is B's duplicate, not a change of A
            if best is None or j > best[1] or (j == best[1] and exact(r)):
                best = (r, j)
    return best


_ID = re.compile(r"[0-9a-f]{16,64}")
ASSERTED_BY = ("user", "agent", "tool", "document")
BASIS = ("observed", "stated", "inferred", "hypothesis")


OUTCOMES = ("success", "failure", "partial", "unknown")
JUDGES = ("user", "test", "tool", "agent")


def _check_episode(extra: dict[str, str]) -> None:
    """An episode says how it ended and who says so; checked before any store."""
    for k, allowed, default in (("outcome", OUTCOMES, "unknown"), ("judged_by", JUDGES, "agent")):
        v = str(extra.get(k, default)).strip().lower()
        if v not in allowed:
            raise ValueError(f"{k} is one of {', '.join(allowed)}, got {v!r}; nothing was written")
        extra[k] = v


def _check_provenance(extra: dict[str, str]) -> None:
    """valid / until are days (valid may be `always`), until after valid; asserted_by and basis
    are one of their words. Checked before any store, as a secret is: a bad date in
    record_meta.md would be read as no date by the claims tier, silently."""
    days: dict[str, date] = {}
    for k in ("valid", "until"):
        if v := str(extra.get(k, "")).strip():
            if k == "valid" and v == "always":
                continue
            try:
                days[k] = date.fromisoformat(v)
            except ValueError:
                raise ValueError(
                    f"{k} must be YYYY-MM-DD, got {v!r}; nothing was written"
                ) from None
            extra[k] = days[k].isoformat()
    if "valid" in days and "until" in days and days["until"] <= days["valid"]:
        raise ValueError("until must be after valid; nothing was written")
    if str(extra.get("valid", "")).strip() == "always" and str(extra.get("until", "")).strip():
        # a timeless line has no end: the claims tier refuses the pair (model.py)
        raise ValueError("valid: always takes no until; nothing was written")
    for k, allowed in (("asserted_by", ASSERTED_BY), ("basis", BASIS)):
        if (v := str(extra.get(k, "")).strip().lower()) and v not in allowed:
            raise ValueError(f"{k} is one of {', '.join(allowed)}, got {v!r}; nothing was written")
        if v:
            extra[k] = v


def _supersede_check(stores: Sequence[Store], old: str) -> dict[str, str]:
    """Why `old` cannot be named as replaced (empty when it can): not an id, no store here
    keeps replacement links, or no held record has it."""
    if not _ID.fullmatch(old):
        return {"supersedes_refused": f"{old[:40]!r} is not a record id (16 hex characters)"}
    if not any(callable(getattr(s, "supersede", None)) for s in stores):
        return {"supersedes_refused": "no store here keeps replacement links (it needs a vault)"}
    index = next((i for s in stores if (i := getattr(s, "index", None)) is not None), None)
    db = getattr(index, "db", None)
    if (
        db is not None
        and db.fetchone("SELECT 1 FROM records_fts WHERE rid LIKE ? LIMIT 1", (old[:16] + "%",))
        is None
    ):
        return {"supersedes_refused": f"{old[:16]} names no record held here"}
    return {}


def _supersede(stores: Sequence[Store], new: str, old: str, when: date) -> dict[str, str]:
    """Record that the held line `new` replaces `old`, in each store that keeps such links."""
    if not _ID.fullmatch(old):
        return {"supersedes_refused": f"{old[:40]!r} is not a record id (16 hex characters)"}
    if old[:16] == new[:16]:
        return {"supersedes_refused": "a line cannot replace itself"}
    index = next((i for s in stores if (i := getattr(s, "index", None)) is not None), None)
    db = getattr(index, "db", None)
    if (
        db is not None
        and db.fetchone("SELECT 1 FROM records_fts WHERE rid LIKE ? LIMIT 1", (old[:16] + "%",))
        is None
    ):
        return {"supersedes_refused": f"{old[:16]} names no record held here"}
    done, failed = [], []
    for s in stores:
        if callable(sup := getattr(s, "supersede", None)):
            try:
                sup(new, old, when)
                done.append(s.name)
            except Exception as e:  # a failed layer is reported, never swallowed
                failed.append(f"{s.name}: {type(e).__name__}")
    if failed:
        return {"supersedes_failed": "; ".join(failed)}
    if not done:
        return {"supersedes_refused": "no store here keeps replacement links (it needs a vault)"}
    return {"supersedes": old[:16]}


def _verdict(text: str, old: Record, j: float, kind: Kind) -> str | None:
    """How a save stands to the closest held line: `same` (the same words in the same order:
    a duplicate), `change` (it differs only by one value swapped for one, and by negations:
    a new value of it, under a banner), `close` (near, but it may be another thing or a
    restatement: written, and said), or None. `j` is the token Jaccard that chose the line."""
    held = core(old.text, kind)
    new, was = _words(text), _words(held)
    if new == was:
        return "same"
    added, removed = Counter(new) - Counter(was), Counter(was) - Counter(new)
    for t in list(added):  # "uses" against a held "use": one verb, not two words
        for u in (t + "s", t[:-1] if t.endswith("s") else ""):
            if u and removed.get(u):
                added[t] -= 1
                removed[u] -= 1
    added, removed = +added, +removed
    words = {t for t in (*added, *removed) if not _value(t) and t not in _NEUTRAL}
    values = ({t for t in added if _value(t)}, {t for t in removed if _value(t)})
    # a new value of the same thing: one value swapped for at most one, and negations. Any other
    # word ("Server A" / "Server B"), a second value ("server 1 on 8001"), a weekday or a month
    # may name another thing, so those are said, never retired on a guess
    calendar = any(t in _CALENDAR for side in values for t in side)
    # one value swapped, counted by place when both lines hold as many: "80 → 8080" read as
    # "8080 → 443" changes both places, though only one number left
    old_vals, new_vals = [w for w in was if _value(w)], [w for w in new if _value(w)]
    if len(old_vals) == len(new_vals):
        single = sum(a != b for a, b in zip(old_vals, new_vals, strict=True)) <= 1
    else:
        single = all(len(side) <= 1 for side in values)
    # the rest in the same order on both sides: "eu-west to us-east" and its reverse are two
    # routes, whatever value changed beside them
    in_order = _rest(new) == _rest(was)
    if (
        j >= CONTRADICTION
        and not calendar
        and single
        and in_order
        and words <= _POLARITY
        and (any(values) or words)
    ):
        return "change"
    # a swapped auxiliary or modal (must / may, has / had) changes what is said: named, never
    # a new value of the line
    swapped = any(t in _NEUTRAL for t in (*added, *removed))
    if j >= DUPLICATE or (j >= CONTRADICTION and (any(values) or words or swapped or not in_order)):
        return "close"
    return None


def _rest(words: list[str]) -> list[str]:
    """The words a value or a negation leaves, in order, with a plural -s cut."""
    return [
        w[:-1] if w.endswith("s") and len(w) > 3 else w
        for w in words
        if not _value(w) and w not in _POLARITY and w not in _NEUTRAL
    ]


def _words(text: str) -> list[str]:
    """The line's words in order, lower case, punctuation cut from their ends only: a version
    (18.17.0), a date, a time (09:30), an address, an amount (1,200) and a sign (-5) stay one
    word; an apostrophe, straight or curly, is dropped, so "doesn't" is `doesnt`."""
    out = []
    for w in text.lower().replace("\u2019", "'").split():
        w = w.lstrip(_HEAD).rstrip(_TAIL).replace("'", "")
        if len(w) > 2 and w[0] == w[-1] == "_":
            w = w[1:-1]
        if w:
            out.append(w)
    return out


def _value(t: str) -> bool:
    """A value: a number, amount, version, date or time (it starts with a digit, a sign, a
    decimal point or a currency sign: 5gb, $5, 10%, -5, .25, 18.17.0, 09:30), or a weekday or
    month. A name with a digit in it (web1, v2, q3, eng-1234, #123) names a thing: a word."""
    head = t.lstrip("-+.$€£¥")
    return bool(head[:1].isdigit()) or t in _CALENDAR


def core(text: str, kind: Kind = "fact") -> str:
    """What a stored line says now. A pattern is compared without the bold title the vault
    puts before it (its words hid a repeat and a changed number); a banner line by its new
    value, not by the old value it quotes."""
    if kind == "pattern":
        text = _TITLE.sub("", text)
    m = _BANNER.match(text)
    return m.group(1) if m else text


def _numbers(text: str) -> set[str]:
    """Numbers that carry a value; full dates are stamps, not values."""
    return {n.strip(".,:/-") for n in _NUM.findall(text) if not _DATE.fullmatch(n.strip(".,:/-"))}


def _brief(r: Record) -> dict[str, str]:
    # as in recall: an undated line shows no date, its file's would read as its own
    when = "" if r.undated else r.date.isoformat()
    return {"id": r.id, "date": when, "source": r.path, "text": redact(r.text)}
