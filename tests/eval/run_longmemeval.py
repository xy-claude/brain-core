"""LongMemEval-S, retrieval only: does recall bring back the sessions that hold the answer?

    .venv/bin/python tests/eval/run_longmemeval.py --data longmemeval_s_cleaned.json \
        --work /tmp/lme [--sample 20] [--arms grep,transcripts,pages,vectors,judge] \
        [--out r.jsonl] [--reply]

The public set (github.com/xiaowu0162/LongMemEval, MIT): 500 questions, each with its own ~48 chat
sessions, some of which (``answer_session_ids``) hold the answer. No model answers or grades; only
the ``judge`` arm calls one, through your Claude Code login (public data only).

Every question gets a new, empty agent in ``--work``. Arms:

* grep: distinct words of the question found in a session; no brain-core. The instrument check: on
  all 500 it must give the 339/470 agentmemory published for the same file and rule
* transcripts: the sessions as Claude Code transcripts, the store brain-core reads chats from
* pages: each session one markdown page in a ``notes`` folder, one ``##`` section per turn; keywords
* vectors: pages, with the local embeddings joined in
* judge: vectors, then the Haiku judge over the first 50 candidates

Scored on the first five distinct sessions, over the answerable questions: ``all@5`` (every gold
session is there), ``any@5`` (one is). ``all@reply``: every gold session is in the ten records one
recall returns. ``flagged``: recall said it is not in memory, which is right only for the
unanswerable (``_abs``) questions. The labels never reach the agent: sessions get neutral names.

Those scores rank a longer list than an agent reads: the reply's limits are lifted for them.
``--reply`` asks pages and vectors again as an agent does, with recall's own limits, in both
formats: is every gold session in the reply, is every message the set marks as holding the answer
(``has_answer``) in it, and is that message whole. A message is found when its first 50 letters
and digits are in a result from its own session.

A row whose arm failed and fell back to another search is never scored: a rerun with the same
``--out`` asks it again. ``longmemeval_rows.py`` turns the file into the published rows.

Embeddings are cached by text in ``--work``, since questions share sessions. The embed worker runs
apart from the one your agents use when BRAIN_EMBED_HOME is set to another folder.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import shutil
import sqlite3
import time
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

from brain_core import Agent, recall
from brain_core.embed import Role, WorkerEmbedder
from brain_core.judge import JUDGE_MODEL
from brain_core.models import run_claude
from brain_core.stores.vectors import VectorIndex

ARMS = ("grep", "transcripts", "pages", "vectors", "judge")
MODEL = "Qwen/Qwen3-Embedding-0.6B"
K = 5  # distinct sessions
REPLY = 10  # records one recall returns
REPLY_ARMS = ("pages", "vectors")  # the arms --reply measures
FOUND = 50  # letters and digits of a message that must come back for it to count as found

Row = dict[str, Any]

Session = tuple[datetime, list[dict[str, str]], str, str]  # time, turns, the set's id, its date


class CachedEmbedder(WorkerEmbedder):
    """The production worker, asked once per text over all questions."""

    def __init__(self, path: Path) -> None:
        super().__init__(MODEL, timeout=600.0, start_timeout=60.0)
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS vec (text TEXT PRIMARY KEY, v BLOB)")
        self.made = 0

    def embed(self, texts: Sequence[str], role: Role = "document") -> list[bytes]:
        if role == "query":
            return super().embed(texts, role)
        have: dict[str, bytes] = {}
        for t in texts:
            if row := self.db.execute("SELECT v FROM vec WHERE text = ?", (t,)).fetchone():
                have[t] = row[0]
        new = [t for t in dict.fromkeys(texts) if t not in have]
        for t, v in zip(new, super().embed(new, role), strict=True):
            have[t] = v
            self.db.execute("INSERT OR REPLACE INTO vec VALUES (?, ?)", (t, v))
        self.db.commit()
        self.made += len(new)
        return [have[t] for t in texts]


def when(stamp: str) -> datetime:
    return datetime.strptime(re.sub(r" \(\w+\)", "", stamp), "%Y/%m/%d %H:%M")


def sessions(q: dict[str, Any]) -> dict[str, Session]:
    """neutral name -> session. A repeated session id counts once."""
    out: dict[str, Session] = {}
    seen: set[str] = set()
    for sid, stamp, turns in zip(
        q["haystack_session_ids"], q["haystack_dates"], q["haystack_sessions"], strict=True
    ):
        if sid not in seen:
            seen.add(sid)
            out[f"s{len(out):07d}"] = (when(stamp), turns, sid, stamp)
    return out


def build(root: Path, held: dict[str, Any]) -> None:
    """The sessions on disk, both as transcripts and as pages, and a config for each."""
    shutil.rmtree(root, ignore_errors=True)
    (root / "chats").mkdir(parents=True)
    cwd = root / "agent"
    cwd.mkdir()
    logs = root / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(cwd.resolve()))
    logs.mkdir(parents=True)
    for name, (t, turns, _sid, _stamp) in held.items():
        page = [f"---\nupdated: {t:%Y-%m-%d}\n---\n# Chat\n"]
        log = []
        for i, turn in enumerate(turns, 1):
            page.append(f"## {i} {turn['role']}\n{' '.join(turn['content'].split())}\n")
            log.append(
                json.dumps(
                    {
                        "type": turn["role"],
                        "uuid": f"{name}-{i}",
                        "sessionId": name,
                        "timestamp": f"{t:%Y-%m-%dT%H:%M:%S}.000Z",
                        "message": {"content": turn["content"]},
                    }
                )
            )
        (root / "chats" / f"{name}.md").write_text("\n".join(page), encoding="utf-8")
        (logs / f"{name}.jsonl").write_text("\n".join(log) + "\n", encoding="utf-8")
    (root / "pages.yaml").write_text(
        "name: lme\nworkspace: {data_dir: ./data-pages}\nstores: {notes: [./chats]}\n"
    )
    (root / "transcripts.yaml").write_text(
        "name: lme\nworkspace: {data_dir: ./data-transcripts}\n"
        f"stores: {{transcripts: {json.dumps(str(logs.parent))}, transcripts_cwd: ./agent}}\n"
    )


def grep(q: str, held: dict[str, Any]) -> list[str]:
    """agentmemory's baseline, same rule: words over two letters, one point each, ties by order."""
    words = [w for w in re.sub(r"[^a-z0-9_]+", " ", q.lower()).split() if len(w) > 2]
    scored = []
    for name, (_t, turns, _sid, stamp) in held.items():
        body = f"[Source session date: {stamp}]\n" + "\n\n".join(
            f"[{t['role']}] {t['content']}" for t in turns
        )
        body = body.lower()
        if n := sum(w in body for w in words):
            scored.append((-n, name))
    return [name for _n, name in sorted(scored, key=lambda x: x[0])]


def ask(
    root: Path, arm: str, q: dict[str, Any], cache: Path, reply: bool = False
) -> tuple[dict[str, Any], int, int]:
    """(recall's long list, records indexed, texts embedded). With ``reply`` the list also
    carries, under ``reply``, what an agent gets for the question in each format."""
    made = 0
    with Agent.from_config(
        root / ("transcripts.yaml" if arm == "transcripts" else "pages.yaml")
    ) as a:
        vectors = None
        if arm in ("vectors", "judge"):
            embedder = CachedEmbedder(cache)
            vectors = VectorIndex(a.db, embedder)
            for s in a.stores:  # index the pages, so that fill sees them
                s.read("knowledge", "x", 1)
            # texts of one length together: a mixed batch is padded to its longest
            texts = sorted((t for _id, t, _h in vectors.pending()), key=len)
            for i in range(0, len(texts), 64):
                embedder.embed(texts[i : i + 64])
            vectors.fill()
            made = embedder.made
        stage: dict[str, float] = {}
        # the long list is for counting, never for a reader; the limit is back after it
        with patch.object(recall, "MAX_TOKENS", 10**9):
            out = recall.brain_recall(
                a.stores,
                q["question"],
                fmt="detailed",
                limit=1000,
                max_tokens=10**9,
                today=when(q["question_date"]).date(),
                vectors=vectors,
                judge=(lambda s, p: run_claude(s, p, JUDGE_MODEL, 120.0))
                if arm == "judge"
                else None,
                timings=stage,
            )
        out["ms"] = round(stage["total"])
        if reply:
            day = when(q["question_date"]).date()
            out["reply"] = {
                fmt: recall.brain_recall(
                    a.stores, q["question"], fmt=fmt, today=day, vectors=vectors
                )
                for fmt in ("concise", "detailed")
            }
        table = "transcripts" if arm == "transcripts" else "records_fts"
        n = a.db.fetchone(f"SELECT count(*) AS n FROM {table}")
        assert n and n["n"], f"{arm}: nothing was indexed"
        return out, int(n["n"]), made


def gold_of(q: dict[str, Any], held: dict[str, Any]) -> set[str]:
    gold = {name for name, h in held.items() if h[2] in q["answer_session_ids"]}
    assert len(gold) == len(set(q["answer_session_ids"])), "a gold session is not in the haystack"
    return gold


def score(q: dict[str, Any], held: dict[str, Any], order: list[str]) -> dict[str, Any]:
    """``order``: the session of each record that came back, best first."""
    gold = gold_of(q, held)
    top, reply = set(list(dict.fromkeys(order))[:K]), set(order[:REPLY])
    return {
        "gold": len(gold),
        "all@5": gold <= top,
        "any@5": bool(gold & top),
        "all@reply": gold <= reply,
    }


def letters(text: str) -> str:
    return re.sub(r"[\W_]+", "", text).lower()


def score_reply(q: dict[str, Any], held: dict[str, Any], out: dict[str, Any]) -> dict[str, Any]:
    """What one real reply holds: the gold sessions, and the messages marked as the answer."""
    gold = gold_of(q, held)
    marks = [(n, letters(t["content"])) for n in gold for t in held[n][1] if t.get("has_answer")]
    # by session: chats repeat an opening, and the same words elsewhere are not the message
    texts: dict[str, list[str]] = {}
    for r in out["results"]:
        texts.setdefault(session_of(r["source"]), []).append(letters(r["text"]))
    return {
        "sessions": gold <= set(texts),
        "marks": len(marks),
        "found": sum(any(m[:FOUND] in t for t in texts.get(n, [])) for n, m in marks),
        "whole": sum(any(m in t for t in texts.get(n, [])) for n, m in marks),
        "tokens": len(json.dumps(out)) // 4,
    }


def failed(out: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in out["stores"].items() if str(v).startswith(("err", "una"))}


def fell_back(r: Row) -> bool:
    """The arm named did not answer: a store, the vectors or the judge failed."""
    return bool(r.get("errors")) or (r["arm"] == "judge" and not r.get("judged"))


def load(path: Path) -> dict[tuple[str, str], Row]:
    """The good rows of an ``--out`` file, one per question and arm. The file is only ever added
    to, so a row that fell back is still there after its question was asked again."""
    rows = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines()]
    return {(r["id"], r["arm"]): r for r in rows if not fell_back(r)}


def session_of(source: str) -> str:
    m = re.search(r"s\d{7}", source.rsplit("/", 1)[-1])
    assert m, source
    return m.group(0)


def pick(qs: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    """``n`` questions, spread evenly over the six types and the unanswerable, seeded."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for q in qs:
        groups.setdefault(kind_of(q), []).append(q)
    rng = random.Random(0)
    for g in groups.values():
        rng.shuffle(g)
    out: list[dict[str, Any]] = []
    while len(out) < min(n, len(qs)):
        out += [g.pop() for g in groups.values() if g]
    return out[:n]


def kind_of(q: dict[str, Any]) -> str:
    return "unanswerable" if q["question_id"].endswith("_abs") else str(q["question_type"])


def summary(rows: list[dict[str, Any]]) -> str:
    lines = [
        f"{'arm':<12} {'all@5':>9} {'any@5':>9} {'all@reply':>9} {'false no':>9} {'right no':>9}"
    ]
    for arm in dict.fromkeys(r["arm"] for r in rows):
        mine = [r for r in rows if r["arm"] == arm]
        yes = [r for r in mine if r["type"] != "unanswerable"]
        no = [r for r in mine if r["type"] == "unanswerable"]
        cells = [f"{sum(r[k] for r in yes)}/{len(yes)}" for k in ("all@5", "any@5", "all@reply")]
        flags = [f"{sum(r['flagged'] for r in g)}/{len(g)}" for g in (yes, no)]
        lines.append(f"{arm:<12} " + " ".join(f"{c:>9}" for c in cells + flags))
    return "\n".join(lines)


def reply_summary(rows: list[Row]) -> str:
    """Answerable questions whose real reply holds all of it, per arm and format."""
    lines = [
        f"{'reply':<18} {'sessions':>9} {'messages':>9} {'uncut':>9} {'tokens':>9}",
    ]
    yes = [r for r in rows if "reply" in r and r["type"] != "unanswerable"]
    for arm in dict.fromkeys(r["arm"] for r in yes):
        for fmt in ("concise", "detailed"):
            got = [r["reply"][fmt] for r in yes if r["arm"] == arm]
            sums = [
                sum(g["sessions"] for g in got),
                sum(g["found"] == g["marks"] for g in got),
                sum(g["whole"] == g["marks"] for g in got),
            ]
            cells = [f"{n}/{len(got)}" for n in sums]
            cells.append(str(round(sum(g["tokens"] for g in got) / len(got))))
            lines.append(f"{arm + ' ' + fmt:<18} " + " ".join(f"{c:>9}" for c in cells))
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--work", required=True, type=Path)
    ap.add_argument("--sample", type=int, default=0, help="only this many questions, stratified")
    ap.add_argument("--arms", default="grep,transcripts,pages,vectors")
    ap.add_argument("--out", type=Path, help="one JSON line per question and arm; a rerun resumes")
    ap.add_argument("--reply", action="store_true", help="also measure what a real reply holds")
    a = ap.parse_args()
    arms = a.arms.split(",")
    assert set(arms) <= set(ARMS), f"arms are {ARMS}"
    qs = json.loads(a.data.read_text(encoding="utf-8"))
    if a.sample:
        qs = pick(qs, a.sample)
    a.work.mkdir(parents=True, exist_ok=True)
    rows = load(a.out) if a.out and a.out.exists() else {}
    broken: list[Row] = []
    measured = REPLY_ARMS if a.reply else ()
    root = a.work / "agent-under-test"
    for q in qs:
        todo = [
            arm
            for arm in arms
            if (had := rows.get((q["question_id"], arm))) is None
            or (arm in measured and "reply" not in had)
        ]
        if not todo:
            continue
        held = sessions(q)
        if set(todo) - {"grep"}:
            build(root, held)
        for arm in todo:
            t0 = time.perf_counter()
            row: dict[str, Any] = {"id": q["question_id"], "type": kind_of(q), "arm": arm}
            extra: dict[str, Any]
            if arm == "grep":
                order, extra = grep(q["question"], held), {"flagged": False}
            else:
                out, records, made = ask(root, arm, q, a.work / "vectors.db", arm in measured)
                order = [session_of(r["source"]) for r in out["results"]]
                bad = failed(out)
                replies = out.get("reply", {})
                for got in replies.values():
                    bad |= failed(got)
                extra = {
                    "flagged": "miss" in out,
                    "judged": out.get("judged"),
                    "ms": out["ms"],
                    "records": records,
                    "turns": sum(len(h[1]) for h in held.values()),
                    "embedded": made,
                    "errors": bad,
                }
                if replies:
                    extra["reply"] = {f: score_reply(q, held, r) for f, r in replies.items()}
            row |= score(q, held, order) | extra | {"s": round(time.perf_counter() - t0, 1)}
            if fell_back(row):  # never in place of a good row asked again for its reply
                broken.append(row)
            else:
                rows[row["id"], arm] = row
            if a.out:
                with a.out.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(row) + "\n")
    want = {q["question_id"] for q in qs}
    good = [r for r in rows.values() if r["id"] in want and r["arm"] in arms]
    print(summary(good))
    if any("reply" in r for r in good):
        print("\n" + reply_summary(good))
    if broken:
        some = [(r["id"], r["arm"], r["errors"]) for r in broken[:3]]
        print(f"\n{len(broken)} fell back and are not counted; run again to ask them: {some}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
