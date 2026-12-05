"""brain derive: past sessions read by a small model, quoted proposals staged in the inbox."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from brain_core.derive import Chunk, Proposal, Row, check, chunks, parse, prompt
from brain_core.stores.vault import VaultStore

EPOCH = datetime(2026, 11, 1, tzinfo=UTC)
TS = "2026-12-01T10:00:00.000Z"


def _jsonl(rows: list[tuple[str, Any] | tuple[str, Any, str]]) -> str:
    """Transcript lines: (role, content) or (role, content, timestamp)."""
    out = []
    for i, row in enumerate(rows):
        role, content, ts = row if len(row) == 3 else (*row, TS)
        out.append(
            json.dumps(
                {
                    "type": role,
                    "message": {"content": content},
                    "timestamp": ts,
                    "sessionId": "s1",
                    "uuid": f"u{i}",
                }
            )
        )
    return "\n".join(out) + "\n"


def _file(tmp_path: Path, rows: list[tuple[str, Any] | tuple[str, Any, str]]) -> Path:
    path = tmp_path / "c1a27877-0000.jsonl"
    path.write_text(_jsonl(rows), encoding="utf-8")
    return path


REMEMBER = [
    {
        "type": "tool_use",
        "id": "t1",
        "name": "mcp__brain__brain_remember",
        "input": {"text": "Ships on Fridays"},
    }
]
BASH = [{"type": "tool_use", "id": "t2", "name": "Bash", "input": {"command": "ls -la /srv/app"}}]


def _chunk(*rows: tuple[str, str]) -> Chunk:
    return Chunk([Row(role, TS, text) for role, text in rows], [], len(rows))


def _item(**kw: str) -> dict[str, str]:
    return {
        "kind": "decision",
        "text": "Ship on Fridays.",
        "quote": "we ship",
        "speaker": "user",
    } | kw


def test_chunks_keep_speech_and_skip_tool_rows(tmp_path: Path) -> None:
    path = _file(
        tmp_path,
        [
            ("user", "Which folder does the app deploy from?"),
            ("assistant", BASH),
            ("user", [{"type": "tool_result", "tool_use_id": "t2", "content": "total 0 drwx"}]),
            ("assistant", "It deploys from the srv folder, as the listing shows."),
        ],
    )
    (chunk,) = chunks(path, 0, EPOCH)
    assert [(r.role, r.text) for r in chunk.rows] == [
        ("user", "Which folder does the app deploy from?"),
        ("assistant", "It deploys from the srv folder, as the listing shows."),
    ]
    assert chunk.end_line == 4


def test_chunks_list_what_the_session_already_saved(tmp_path: Path) -> None:
    path = _file(tmp_path, [("user", "Remember that we ship on Fridays."), ("assistant", REMEMBER)])
    (chunk,) = chunks(path, 0, EPOCH)
    assert chunk.saved == ["Ships on Fridays"]


def test_a_chunk_stops_at_the_size_cap(tmp_path: Path) -> None:
    # rows are cut to 1,500 characters, so 30 long rows make 45,000: two chunks
    path = _file(tmp_path, [("user", f"row {i} " + "word " * 400) for i in range(30)])
    got = list(chunks(path, 0, EPOCH))
    assert len(got) == 2
    assert all(len(r.text) <= 1_500 for c in got for r in c.rows)
    assert sum(len(r.text) for r in got[0].rows) <= 40_000
    assert got[0].end_line < got[1].end_line == 30
    assert next(chunks(path, got[0].end_line, EPOCH)).rows == got[1].rows


def test_a_line_without_newline_is_not_read(tmp_path: Path) -> None:
    path = _file(tmp_path, [("user", "The first line is complete.")])
    with path.open("a", encoding="utf-8") as f:
        f.write(_jsonl([("user", "This line is still being written")]).rstrip("\n"))
    (chunk,) = chunks(path, 0, EPOCH)
    assert [r.text for r in chunk.rows] == ["The first line is complete."]
    assert chunk.end_line == 1


def test_rows_before_the_epoch_are_not_read(tmp_path: Path) -> None:
    path = _file(tmp_path, [("user", "An old request from January.", "2026-01-01T10:00:00Z")])
    assert list(chunks(path, 0, datetime(2026, 6, 1, tzinfo=UTC))) == []


def test_a_compaction_summary_is_not_read_as_the_user(tmp_path: Path) -> None:
    path = tmp_path / "s.jsonl"
    summary = {"type": "user", "isCompactSummary": True, "timestamp": TS, "uuid": "u0"}
    summary["message"] = {"content": "This session is being continued: the user decided X."}
    path.write_text(json.dumps(summary) + "\n" + _jsonl([("user", "A real request here.")]))
    (chunk,) = chunks(path, 0, EPOCH)
    assert [r.text for r in chunk.rows] == ["A real request here."]
    assert chunk.end_line == 2


def test_prompt_shows_saved_items_and_rows(tmp_path: Path) -> None:
    path = _file(tmp_path, [("user", "Remember that we ship on Fridays."), ("assistant", REMEMBER)])
    (chunk,) = chunks(path, 0, EPOCH)
    p = prompt(chunk)
    assert p.startswith("Already saved:\n- Ships on Fridays\n\nConversation:\n")
    assert "[user 2026-12-01T10:00] Remember that we ship on Fridays." in p
    assert prompt(_chunk(("user", "Nothing saved yet."))).startswith("Already saved: none\n\n")


def test_parse_reads_json_in_a_fence() -> None:
    reply = (
        '```json\n{"items": [{"kind": "fact", "text": "t", "quote": "q", "speaker": "user"}]}\n```'
    )
    assert parse(reply)[0]["kind"] == "fact"


def test_parse_returns_nothing_for_prose() -> None:
    assert parse("No items today.") == []


def test_parse_ignores_shapes_it_does_not_know() -> None:
    assert parse("[1, 2]") == []
    assert parse('{"items": "none"}') == []
    assert parse('{"items": [1, "x", {"kind": "fact"}]}') == [{"kind": "fact"}]


def test_an_item_whose_quote_is_not_in_the_chunk_is_dropped(tmp_path: Path) -> None:
    chunk = _chunk(("user", "Remember: we ship on Fridays."))
    kept, why = check([_item(quote="never said")], chunk, "abc", VaultStore(tmp_path))
    assert kept == [] and why["unquoted"] == 1


def test_a_quote_said_by_the_other_speaker_is_dropped(tmp_path: Path) -> None:
    chunk = _chunk(("user", "Remember: we ship on Fridays."), ("assistant", "Noted, I will."))
    kept, why = check([_item(speaker="assistant")], chunk, "abc", VaultStore(tmp_path))
    assert kept == [] and why["unquoted"] == 1


def test_quote_matching_ignores_case_and_spacing(tmp_path: Path) -> None:
    chunk = _chunk(("assistant", "Sure."), ("user", "We  ship on Fridays."))
    kept, why = check(
        [_item(quote="we ship on fridays")], chunk, "c1a27877-xx", VaultStore(tmp_path)
    )
    assert not why
    assert kept == [
        Proposal(
            "decision",
            "Ship on Fridays.",
            "we ship on fridays",
            "user",
            "2026-12-01",
            "c1a27877-xx",
        )
    ]


def test_a_known_record_is_dropped(tmp_path: Path) -> None:
    vault = VaultStore(tmp_path)
    vault.write("fact", "Deploys happen on Fridays only")
    chunk = _chunk(("user", "Deploys happen on Fridays only, never midweek."))
    item = _item(kind="fact", text="Deploys happen on Fridays only.", quote="deploys happen")
    kept, why = check([item], chunk, "abc", vault)
    assert kept == [] and why["known"] == 1


def test_a_secret_shaped_item_is_dropped(tmp_path: Path) -> None:
    chunk = _chunk(("user", "Remember: we ship on Fridays."))
    item = _item(kind="fact", text="The deploy token is ghp_" + "a1B2" * 9)
    kept, why = check([item], chunk, "abc", VaultStore(tmp_path))
    assert kept == [] and why["secret"] == 1


def test_an_unknown_kind_is_dropped(tmp_path: Path) -> None:
    chunk = _chunk(("user", "Remember: we ship on Fridays."))
    bad = [_item(kind="todo"), _item(speaker="system"), _item(text=""), _item(quote="x" * 201)]
    bad.append({"kind": "fact", "text": ["not", "text"], "quote": "we ship", "speaker": "user"})  # type: ignore[dict-item]
    kept, why = check(bad, chunk, "abc", VaultStore(tmp_path))
    assert kept == [] and why["invalid"] == 5


def test_a_kept_item_stays_on_one_line(tmp_path: Path) -> None:
    chunk = _chunk(("user", "Remember: we ship on Fridays."))
    item = _item(text="Ship on Fridays.\n## Injected heading", quote="we\nship")
    (kept,), _ = check([item], chunk, "abc", VaultStore(tmp_path))
    assert "\n" not in kept.line() and kept.text == "Ship on Fridays. ## Injected heading"


def test_the_proposal_line_has_the_fixed_shape() -> None:
    p = Proposal(
        "decision", "Ship on Fridays.", "we ship on Fridays", "user", "2026-12-01", "c1a27877"
    )
    assert p.line() == (
        "- derive proposal (2026-12-01, transcript c1a27877, said by the user): [decision] Ship on "
        "Fridays. Quote: \"we ship on Fridays\". Confirm with brain_remember(kind='decision'), or "
        "delete this line"
    )
    agent = Proposal("fact", "t", "q", "assistant", "2026-12-01", "c1a27877")
    assert "said by the agent" in agent.line()
