"""The published rows of the LongMemEval run: question ids and results, no text.

    .venv/bin/python -m tests.eval.longmemeval_rows r.jsonl --run 1            # publish a run
    .venv/bin/python -m tests.eval.longmemeval_rows r.jsonl --run 1 --check    # compare with it

``r.jsonl`` is the ``--out`` file of ``run_longmemeval.py``. What a real reply held (``--reply``)
goes to a second file. Publishing replaces the rows of the arms it has in that run number and
leaves the rest alone. ``--check`` compares every row the file has, also of a ``--sample``, on
everything but the time (``ms``).
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from tests.eval.run_longmemeval import load

SCORES = Path(__file__).with_name("longmemeval-0.24.0.csv")
REPLIES = Path(__file__).with_name("longmemeval-0.24.0-reply.csv")
FIELDS = {
    SCORES: [
        "run",
        "arm",
        "id",
        "type",
        "gold",
        "all@5",
        "any@5",
        "all@reply",
        "flagged",
        "judged",
        "ms",
    ],
    # no token count: every result names its file, so it moves with the folder's path
    REPLIES: ["run", "arm", "id", "format", "sessions", "marks", "found", "whole"],
}
QUESTIONS = 500

Cells = dict[str, str]


def cells(row: dict[str, Any], fields: list[str]) -> Cells:
    got = {k: row.get(k) for k in fields}
    return {
        k: "" if v is None else str(int(v)) if isinstance(v, bool) else str(v)
        for k, v in got.items()
    }


def convert(path: Path, run: int) -> dict[Path, list[Cells]]:
    good = load(path)
    raw = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines()]
    if left := {(r["id"], r["arm"]) for r in raw} - set(good):
        raise SystemExit(
            f"{len(left)} rows fell back: run the eval again first: {sorted(left)[:3]}"
        )
    rows = [r | {"run": run} for r in good.values()]
    replies = [r | {"format": f} | got for r in rows for f, got in r.get("reply", {}).items()]
    return {
        SCORES: [cells(r, FIELDS[SCORES]) for r in rows],
        REPLIES: [cells(r, FIELDS[REPLIES]) for r in replies],
    }


def read(path: Path) -> list[Cells]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def publish(rows: list[Cells], path: Path) -> None:
    if not rows:
        return
    new = {(r["run"], r["arm"]) for r in rows}
    rows = [r for r in read(path) if (r["run"], r["arm"]) not in new] + rows
    rows.sort(key=lambda r: (int(r["run"]), r["arm"], r["id"], r.get("format", "")))
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def differ(rows: list[Cells], published: list[Cells]) -> list[tuple[str, str]]:
    """The (question, arm) pairs that are not as published."""
    was = {tuple((r | {"ms": ""}).items()) for r in published}
    return [(r["id"], r["arm"]) for r in rows if tuple((r | {"ms": ""}).items()) not in was]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("rows", type=Path)
    ap.add_argument("--run", type=int, required=True)
    ap.add_argument("--check", action="store_true", help="compare, write nothing")
    a = ap.parse_args()
    tables = convert(a.rows, a.run)
    if a.check:
        wrong = 0
        for path, rows in tables.items():
            bad = differ(rows, read(path))
            print(f"{path.name}: {len(rows) - len(bad)} of {len(rows)} rows as published")
            print(*bad[:20], sep="\n", end="\n" if bad else "")
            wrong += len(bad)
        return int(bool(wrong))
    for rows in tables.values():
        per = Counter((r["arm"], r.get("format", "")) for r in rows)
        if short := {k: n for k, n in per.items() if n != QUESTIONS}:
            raise SystemExit(f"not a whole run, nothing written: {short}")
    for path, rows in tables.items():
        publish(rows, path)
        print(f"{len(rows)} rows of run {a.run} in {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
