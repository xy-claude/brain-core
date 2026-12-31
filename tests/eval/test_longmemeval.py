"""run_longmemeval.py on two invented questions: no network, no model, no dataset."""

import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from brain_core import recall
from brain_core.embed import EmbedUnavailable, FakeEmbedder, Role
from tests.eval import longmemeval_rows as rows_file
from tests.eval import run_longmemeval as lme

LONG = "The lighthouse key hangs behind the blue boiler. " + "It has a brass tag. " * 60


def _question(qid: str, text: str, answers: list[str]) -> dict[str, Any]:
    chats = {
        "answer_key": [
            {"role": "user", "content": "Where did I put the lighthouse key?"},
            {"role": "assistant", "content": LONG, "has_answer": True},
        ],
        "answer_boat": [
            {
                "role": "user",
                "content": "My boat is called Marigold and is green.",
                "has_answer": True,
            },
            {"role": "assistant", "content": "A fine name for a boat."},
        ],
        "other": [{"role": "user", "content": "How long do I boil an egg?"}],
    }
    return {
        "question_id": qid,
        "question_type": "single-session-assistant",
        "question": text,
        "question_date": "2023/05/30 (Tue) 10:00",
        "answer_session_ids": answers,
        "haystack_session_ids": list(chats),
        "haystack_dates": ["2023/05/20 (Sat) 02:21"] * len(chats),
        "haystack_sessions": list(chats.values()),
    }


KEY = _question("q1", "Where does the lighthouse key hang?", ["answer_key"])
BOTH = _question("q2", "lighthouse key and boat Marigold", ["answer_key", "answer_boat"])


def test_strict_needs_every_gold_session_in_the_first_five_soft_needs_one() -> None:
    held = lme.sessions(BOTH)
    key, boat, other = held  # neutral names, in the set's order
    assert lme.score(BOTH, held, [key, key, other, boat]) == {
        "gold": 2,
        "all@5": True,
        "any@5": True,
        "all@reply": True,
    }
    # sessions are counted, not records: five records of one leave room for four more
    assert lme.score(BOTH, held, [key] * 5 + [boat])["all@5"]
    # five other sessions are not invented here: any name that is not gold will do
    late = lme.score(BOTH, held, [key, "a", "b", "c", "d", boat])
    assert (late["all@5"], late["any@5"], late["all@reply"]) == (False, True, True)
    none = lme.score(BOTH, held, [other])
    assert (none["all@5"], none["any@5"], none["all@reply"]) == (False, False, False)


def test_a_message_in_the_reply_is_whole_cut_or_missing() -> None:
    held = lme.sessions(KEY)
    key, _boat, other = held

    def reply(source: str, text: str) -> dict[str, Any]:
        out = {"results": [{"source": f"chats/{source}.md:5", "text": text}]}
        got = lme.score_reply(KEY, held, out)
        assert got["marks"] == 1 and got["tokens"] > 0
        return {k: got[k] for k in ("sessions", "found", "whole")}

    assert reply(key, f"2 assistant: {LONG}") == {"sessions": True, "found": 1, "whole": 1}
    assert reply(key, LONG[:600] + "…") == {"sessions": True, "found": 1, "whole": 0}
    # the same words in another session are not the message
    assert reply(other, LONG) == {"sessions": False, "found": 0, "whole": 0}


def test_labels_stay_out(tmp_path: Path) -> None:
    """The pages and transcripts are the same whether or not a message is marked."""
    held = lme.sessions(KEY)
    bare = {
        name: (t, [{k: v for k, v in x.items() if k != "has_answer"} for x in turns], sid, stamp)
        for name, (t, turns, sid, stamp) in held.items()
    }

    def files(sessions: dict[str, Any]) -> dict[Path, bytes]:
        lme.build(tmp_path / "w", sessions)
        return {p: p.read_bytes() for p in (tmp_path / "w").rglob("*") if p.is_file()}

    marked = files(held)
    assert len(marked) == 8 and marked == files(bare)
    assert not any(b"answer_" in text for text in marked.values())


def _run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *args: str) -> list[dict[str, Any]]:
    data, out = tmp_path / "set.json", tmp_path / "r.jsonl"
    data.write_text(json.dumps([KEY, BOTH]), encoding="utf-8")
    argv = ["x", "--data", str(data), "--work", str(tmp_path / "w"), "--out", str(out), *args]
    monkeypatch.setattr(sys, "argv", argv)
    assert lme.main() == 0
    return [json.loads(ln) for ln in out.read_text(encoding="utf-8").splitlines()]


def test_reply_limits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The reply is asked with recall's own limits, the long list without them."""
    monkeypatch.setattr(recall, "MAX_TOKENS", 10)  # room for no result, were it not lifted
    without = _run(monkeypatch, tmp_path, "--arms", "pages")
    monkeypatch.setattr(recall, "MAX_TOKENS", 500)  # LONG alone is 300: detailed must drop some
    assert all(r["all@5"] and "reply" not in r for r in without)
    # rows that lack the measure are asked again; then nothing is left to ask
    assert len(_run(monkeypatch, tmp_path, "--arms", "pages", "--reply")) == 4
    rows = _run(monkeypatch, tmp_path, "--arms", "pages", "--reply")[2:]
    assert len(rows) == 2 and recall.MAX_TOKENS == 500
    for was, r in zip(without, rows, strict=True):
        assert {k: r[k] for k in ("all@5", "any@5", "all@reply", "flagged")} == {
            k: was[k] for k in ("all@5", "any@5", "all@reply", "flagged")
        }
        assert all(got["tokens"] <= 600 for got in r["reply"].values())
    assert rows[0]["reply"]["concise"]["found"] == 1
    assert rows[0]["reply"]["concise"]["whole"] == 0  # cut at 600 characters
    assert "2/2" in capsys.readouterr().out
    published = rows_file.convert(tmp_path / "r.jsonl", 1)[rows_file.REPLIES]
    assert [(r["id"], r["format"]) for r in published[:2]] == [
        ("q1", "concise"),
        ("q1", "detailed"),
    ]
    assert published[0] | {"found": "1", "whole": "0"} == published[0]
    assert rows_file.differ([published[0] | {"found": "0"}], published) == [("q1", "pages")]


class Embedder(FakeEmbedder):
    made = 0
    queries_left = 10**9  # then the worker is gone

    def __init__(self, path: Path) -> None:
        super().__init__()

    def embed(self, texts: Sequence[str], role: Role = "document") -> list[bytes]:
        if role == "query":
            if Embedder.queries_left < 1:
                raise EmbedUnavailable("no worker")
            Embedder.queries_left -= 1
        return super().embed(texts, role)


def test_failed_reply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A reply that fell back is no measure, and costs no good row its place in the summary."""
    monkeypatch.setattr(lme, "CachedEmbedder", Embedder)
    _run(monkeypatch, tmp_path, "--arms", "vectors")
    scored = capsys.readouterr().out
    assert "2/2" in scored
    monkeypatch.setattr(Embedder, "queries_left", 1)  # the long list of q1 answers, no reply does
    rows = _run(monkeypatch, tmp_path, "--arms", "vectors", "--reply")
    assert [lme.fell_back(r) for r in rows] == [False, False, True, True]
    again = capsys.readouterr().out
    assert again.startswith(scored) and "2 fell back" in again and "concise" not in again


def test_failed_judge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A judge that failed is asked again on a rerun, and counted once."""

    def down(*_: object) -> str:
        raise RuntimeError("no login")

    monkeypatch.setattr(lme, "CachedEmbedder", Embedder)
    monkeypatch.setattr(lme, "run_claude", down)
    assert all(lme.fell_back(r) for r in _run(monkeypatch, tmp_path, "--arms", "judge"))
    printed = capsys.readouterr().out
    assert "2 fell back" in printed and "/2" not in printed
    out = tmp_path / "r.jsonl"
    with pytest.raises(SystemExit, match="fell back"):
        rows_file.convert(out, 1)

    monkeypatch.setattr(lme, "run_claude", lambda *_: '{"picks": [1], "status": "answered"}')
    assert len(_run(monkeypatch, tmp_path, "--arms", "judge")) == 4  # the bad rows stay in the file
    printed = capsys.readouterr().out
    assert "/2 " in printed and "/4" not in printed and "fell back" not in printed
    assert len(_run(monkeypatch, tmp_path, "--arms", "judge")) == 4  # nothing left to ask
    # a judge that answered but said nothing usable has no error and no verdict
    assert lme.fell_back({"arm": "judge", "errors": {}, "judged": None})
    assert lme.fell_back({"arm": "vectors", "errors": {"vectors": "unavailable: no worker"}})

    rows = rows_file.convert(out, 2)[rows_file.SCORES]
    assert [r["id"] for r in rows] == ["q1", "q2"]
    assert list(rows[0]) == rows_file.FIELDS[rows_file.SCORES]
    csv = tmp_path / "rows.csv"
    pages = [r | {"arm": "pages"} for r in rows]
    for part in (rows, pages, rows):  # publishing an arm again replaces it, and only it
        rows_file.publish(part, csv)
    assert rows_file.read(csv) == rows + pages
    assert rows_file.differ([rows[0] | {"ms": "9"}], rows_file.read(csv)) == []
    assert rows_file.differ([rows[0] | {"all@5": "0"}], rows_file.read(csv)) == [("q1", "judge")]
