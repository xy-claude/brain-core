"""brain derive: past sessions read by a small model, quoted proposals staged in the inbox."""

from __future__ import annotations

import contextlib
import json
import os
import sys
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml

from brain_core import Agent, embed, models
from brain_core.cli.init import init_agent
from brain_core.derive import (
    SYSTEM,
    Chunk,
    Proposal,
    Row,
    check,
    chunks,
    last_error,
    parse,
    prompt,
    run,
    sentences,
    stage,
    waiting,
)
from brain_core.derive import runner_for as real_runner_for
from brain_core.stores.transcripts import project_dir
from brain_core.stores.vault import VaultStore, _Lock

EPOCH = datetime(2026, 11, 1, tzinfo=UTC)
TS = "2026-12-01T10:00:00.000Z"


def _jsonl(rows: Sequence[tuple[Any, ...]], when: str = TS) -> str:
    """Transcript lines: (role, content) or (role, content, timestamp)."""
    out = []
    for i, row in enumerate(rows):
        role, content, ts = row if len(row) == 3 else (*row, when)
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


def _file(tmp_path: Path, rows: Sequence[tuple[Any, ...]]) -> Path:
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


def test_derive_reads_past_a_line_that_is_not_an_object(tmp_path: Path) -> None:
    path = tmp_path / "c1a27877-0000.jsonl"
    valid = _jsonl([("user", "Where do the release notes go?")])
    path.write_text('[1, 2]\n"text"\n42\nnull\n' + valid, encoding="utf-8")
    (chunk,) = chunks(path, 0, EPOCH)
    assert [(r.role, r.text) for r in chunk.rows] == [("user", "Where do the release notes go?")]


def test_derive_reads_past_a_marked_line_of_another_shape(tmp_path: Path) -> None:
    # lines that name brain_remember or isCompactSummary are parsed a second time by derive
    path = tmp_path / "c1a27877-0000.jsonl"
    odd = [
        json.dumps({"type": "assistant", "message": "it called brain_remember"}),
        json.dumps({"type": "user", "isCompactSummary": False, "message": [1, 2]}),
        "[" * 100_000 + '"brain_remember"' + "]" * 100_000,
    ]
    valid = _jsonl([("user", "Where do the release notes go?")])
    path.write_text("\n".join(odd) + "\n" + valid, encoding="utf-8")
    (chunk,) = chunks(path, 0, EPOCH)
    assert [(r.role, r.text) for r in chunk.rows] == [("user", "Where do the release notes go?")]
    assert chunk.saved == []


def test_rows_before_the_epoch_are_not_read(tmp_path: Path) -> None:
    path = _file(tmp_path, [("user", "An old request from January.", "2026-01-01T10:00:00Z")])
    assert [c.rows for c in chunks(path, 0, datetime(2026, 6, 1, tzinfo=UTC))] == [[]]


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


def test_a_record_of_another_kind_is_known(tmp_path: Path) -> None:
    vault = VaultStore(tmp_path)
    vault.write("decision", "Deploys happen on Fridays only")
    chunk = _chunk(("user", "Deploys happen on Fridays only, never midweek."))
    item = _item(kind="fact", text="Deploys happen on Fridays only.", quote="deploys happen")
    kept, why = check([item], chunk, "abc", vault)
    assert kept == [] and why["known"] == 1


def test_a_date_in_the_text_does_not_hide_a_known_record(tmp_path: Path) -> None:
    # the record keeps its date outside its text; 5 shared words of 7 once the date is left out
    vault = VaultStore(tmp_path)
    vault.write("decision", "Billing export stopped, archive kept")
    said = "The billing export was stopped on 2026-10-09; its archive is kept."
    item = _item(
        text="The billing export is stopped and its archive is kept, decided on 2026-10-09.",
        quote="stopped on 2026-10-09",
        speaker="assistant",
    )
    kept, why = check([item], _chunk(("assistant", said)), "abc", vault)
    assert kept == [] and why["known"] == 1


CONTEXT = """# Atlas: identity

## Teams (since 2026-10-02)

Each team owns its own repository. The build runs every night.

| Team | Repository | Budget |
|---|---|---|
| payments (internal) | `~/code/payments` | own |
| search-api (shared) | `~/code/search-api` | none; its costs and invoices are billed to Atlas |
"""


def test_context_sentences_split_lines_and_carry_a_table_header() -> None:
    got = sentences(CONTEXT)
    assert "Each team owns its own repository." in got
    assert "The build runs every night." in got
    assert (
        "| Team | Repository | Budget | | search-api (shared) | `~/code/search-api` | "
        "none; its costs and invoices are billed to Atlas |"
    ) in got
    assert not any(s.startswith("|---") for s in got)


def test_an_item_the_context_files_already_say_is_known(tmp_path: Path) -> None:
    # 8 of its 11 words are in the table row read with its header, 7 without it
    said = "As agreed on 2026-10-02, search-api's costs now land in the Atlas budget."
    item = _item(
        kind="fact",
        text="As agreed on 2026-10-02, search-api's costs now land in the Atlas budget.",
        quote="search-api's costs now land in the Atlas budget",
        speaker="assistant",
    )
    chunk = _chunk(("assistant", said))
    kept, why = check([item], chunk, "abc", VaultStore(tmp_path), sentences(CONTEXT))
    assert kept == [] and why["known"] == 1
    other = _item(kind="fact", text="The payments app ships on Fridays.", quote="payments app")
    chunk = _chunk(("user", "The payments app ships on Fridays."))
    kept, why = check([other], chunk, "abc", VaultStore(tmp_path), sentences(CONTEXT))
    assert len(kept) == 1 and not why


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


def test_a_detail_the_quote_lacks_drops_the_item(tmp_path: Path) -> None:
    chunk = _chunk(("user", "Yes, the settings live in the config file."))
    item = _item(
        kind="fact",
        text="The settings live in ~/work/app/config.yaml",
        quote="the settings live in the config file",
    )
    kept, why = check([item], chunk, "abc", VaultStore(tmp_path))
    assert kept == [] and why["wider"] == 1
    env = _item(kind="fact", text="The settings need APP_MODE set.", quote="the settings live")
    assert check([env], chunk, "abc", VaultStore(tmp_path))[1]["wider"] == 1


def test_a_number_or_a_windows_path_the_quote_lacks_drops_the_item(tmp_path: Path) -> None:
    chunk = _chunk(("user", "It is 3.6 GB, and 15 runs a day, in the work folder."))
    items = [
        _item(kind="fact", text="The app takes 6 GB.", quote="it is 3.6 GB"),
        _item(kind="fact", text="It runs 5 times a day.", quote="15 runs a day"),
        _item(kind="fact", text="The app lives in C:\\work\\app.", quote="in the work folder"),
    ]
    kept, why = check(items, chunk, "abc", VaultStore(tmp_path))
    assert kept == [] and why["wider"] == 3


def test_a_dotfile_a_variable_or_a_longer_name_the_quote_lacks_drops_the_item(
    tmp_path: Path,
) -> None:
    pairs = [
        ("The key lives in .env", "the key lives in the environment file"),
        ("The editor is set by $EDITOR", "I set my editor in the shell"),
        ("Logs go to /var/log/app", "logs go to /var/log/application"),
        ("The entry point is app.py", "the entry point is webapp.py"),
    ]
    items = [_item(kind="fact", text=t, quote=q) for t, q in pairs]
    chunk = _chunk(*(("user", q) for _t, q in pairs))
    kept, why = check(items, chunk, "abc", VaultStore(tmp_path))
    assert kept == [] and why["wider"] == 4


def test_details_held_by_the_quote_are_kept(tmp_path: Path) -> None:
    # two messages: two items on one message would be one remark
    chunk = _chunk(
        ("user", "Well, it is 3.6 GB for the app, too big."), ("user", "It was 3.6 GB for the app.")
    )
    items = [
        _item(kind="fact", text="The app takes 3.6 GB.", quote="it is 3.6 GB for the app"),
        _item(kind="fact", text="On 2026-12-01 the app took 3.6 GB.", quote="it was 3.6 GB for"),
    ]
    kept, why = check(items, chunk, "abc", VaultStore(tmp_path))
    assert [p.text for p in kept] == [i["text"] for i in items] and why["wider"] == 0
    pairs = [
        ("Settings go in brain.yaml.", "put them in `brain.yaml`"),
        ("The app lives in ~/work/app.", "it reads ~/work/app/config.yaml"),
        ("The key lives in .env.", "the key is in .env, not git"),
        ("The release is 3.6.", "we cut v3.6 today"),
    ]
    items = [_item(kind="fact", text=t, quote=q) for t, q in pairs]
    kept, why = check(items, _chunk(*(("user", q) for _t, q in pairs)), "abc", VaultStore(tmp_path))
    assert len(kept) == 4 and why["wider"] == 0


PLAN = (
    "If the user agrees, as you asked, the tidy-up is renaming the invoice archive folders on "
    "the team drive and pausing the nightly sync."
)
GO = "yes, rename the invoice folders and pause the sync"


def test_a_word_taken_from_another_row_drops_the_item(tmp_path: Path) -> None:
    # "archive" and "team drive" are the agent's words, not the remark the quote is from
    chunk = _chunk(("assistant", PLAN), ("user", GO))
    items = [
        _item(text="Rename the invoice archive folders.", quote="rename the invoice folders"),
        _item(
            text="The user approved renaming the invoice archive folders on the team drive.",
            quote=GO,
        ),
    ]
    kept, why = check(items, chunk, "abc", VaultStore(tmp_path))
    assert kept == [] and why["wider"] == 2


def test_rewording_in_words_said_nowhere_else_is_kept(tmp_path: Path) -> None:
    # "the user" and "approved" name the speaker and the act, "asked" is a word of any remark,
    # even when another row has them; an inflection ("renaming" for "rename") is the same word
    items = [
        _item(
            text="The user approved renaming the invoice folders and pausing the sync.", quote=GO
        ),
        _item(text="The user asked for the invoice folders to be renamed.", quote="yes, rename"),
    ]
    for item in items:
        kept, why = check(
            [item], _chunk(("assistant", PLAN), ("user", GO)), "abc", VaultStore(tmp_path)
        )
        assert len(kept) == 1 and not why, item["text"]


def test_in_a_long_conversation_only_borrowed_details_count(tmp_path: Path) -> None:
    # real chunks hold dozens of rows, so the plain words of a rewording are said elsewhere too
    chunk = _chunk(
        ("user", "Can you check why the nightly sync failed again? I asked about it last week."),
        ("assistant", "It ran out of time twice. I want to look at the folders it reads first."),
        ("user", "ok, what do you need from me?"),
        ("assistant", "Nothing yet: I will use the logs and tell you what I find."),
        (
            "assistant",
            "The sync reads every invoice folder, one at a time, and the names are long.",
        ),
        ("user", "then what do we do?"),
        ("assistant", PLAN),
        ("user", GO),
    )
    fair = _item(text="The user wants the invoice folders renamed and the sync paused.", quote=GO)
    wide = _item(text="The user wants the invoice archive folders renamed.", quote=GO)
    assert len(check([fair], chunk, "abc", VaultStore(tmp_path))[0]) == 1
    assert check([wide], chunk, "abc", VaultStore(tmp_path))[1]["wider"] == 1


def test_one_remark_makes_one_proposal(tmp_path: Path) -> None:
    # the item that holds more of the remark stays, whichever the model listed first
    chunk = _chunk(("user", GO))
    items = [
        _item(text="The user agreed.", quote="yes"),
        _item(text="The user decided to rename the invoice folders and pause the sync.", quote=GO),
    ]
    kept, why = check(items, chunk, "abc", VaultStore(tmp_path))
    assert [p.quote for p in kept] == [GO] and why["duplicate remark"] == 1


def test_separate_points_of_one_agent_message_stay_separate(tmp_path: Path) -> None:
    said = "The build runs every night. The cache lives in the build folder."
    chunk = _chunk(("user", "How does the build work?"), ("assistant", said))
    items = [
        _item(kind="fact", text="The build runs nightly.", quote="the build runs every night"),
        _item(kind="fact", text="The cache is in the build folder.", quote="the cache lives in"),
        _item(kind="fact", text="The build runs.", quote="build runs every"),
    ]
    items = [i | {"speaker": "assistant"} for i in items]
    kept, why = check(items, chunk, "abc", VaultStore(tmp_path))
    assert [p.text for p in kept] == [items[0]["text"], items[1]["text"]]
    assert why["duplicate remark"] == 1  # its quote overlaps the first one's


def test_the_prompt_asks_for_one_item_per_remark_in_its_own_words() -> None:
    assert "One item per user message" in SYSTEM and "covering all of it" in SYSTEM
    assert '"the user"' in SYSTEM and "word or reason taken from elsewhere" in SYSTEM


def test_derive_proposes_no_patterns(tmp_path: Path) -> None:
    chunk = _chunk(("user", "Remember: we ship on Fridays."))
    kept, why = check([_item(kind="pattern")], chunk, "abc", VaultStore(tmp_path))
    assert kept == [] and why["invalid"] == 1
    assert '"fact|decision|correction"' in SYSTEM and "pattern" not in SYSTEM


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


# ── a run ─────────────────────────────────────────────────────────────────────

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
SAID = [
    ("user", "Remember that we ship on Fridays, always."),
    ("assistant", "Noted: shipping happens on Fridays."),
]
ITEM = {
    "kind": "decision",
    "text": "Releases ship on Fridays.",
    "quote": "we ship on Fridays",
    "speaker": "user",
}


class Fake:
    """A runner that records each prompt and answers ``reply``, or fails with ``error``."""

    def __init__(self, items: list[dict[str, str]] | None = None, error: str = "") -> None:
        self.reply = json.dumps({"items": items or []})
        self.error = error
        self.prompts: list[str] = []

    def __call__(self, system: str, text: str) -> str:
        self.prompts.append(text)
        if self.error:
            raise models.RunnerError(self.error)
        return self.reply


def make(
    tmp_path: Path,
    extra: dict[str, Any] | None = None,
    transcripts: bool = True,
    derive: bool = True,
) -> Agent:
    init_agent("Atlas", tmp_path / "atlas", False, user="Ada", lite=True)
    cfg = tmp_path / "atlas" / "brain" / "brain.yaml"
    data = yaml.safe_load(cfg.read_text(encoding="utf-8"))
    if transcripts:
        data["stores"]["transcripts"] = str(tmp_path / "projects")
    else:
        data["stores"].pop("transcripts", None)
    if derive:
        data["derive"] = {"runner": "claude", **(extra or {})}
    cfg.write_text(yaml.safe_dump(data), encoding="utf-8")
    return Agent.from_config(cfg)


def session(
    tmp_path: Path,
    agent: Agent,
    rows: Sequence[tuple[Any, ...]],
    age: timedelta = timedelta(hours=1),
    at: datetime = NOW,
) -> Path:
    """Append ``rows`` (said two hours before ``at``) to a transcript of the agent's folder,
    last written ``age`` before ``at``."""
    folder = project_dir(tmp_path / "projects", agent.project_dir)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "c1a27877-0000.jsonl"
    with path.open("a", encoding="utf-8") as f:
        f.write(_jsonl(rows, (at - timedelta(hours=2)).isoformat()))
    t = (at - age).timestamp()
    os.utime(path, (t, t))
    return path


def vault_of(agent: Agent) -> VaultStore:
    return next(s for s in agent.stores if isinstance(s, VaultStore))


def test_a_run_stages_quoted_items_in_the_inbox(tmp_path: Path) -> None:
    agent = make(tmp_path)
    session(tmp_path, agent, SAID)
    vault = vault_of(agent)
    files = ("facts.md", "decisions_log.md", "corrections.md", "patterns.md")
    before = {f: (vault.root / f).read_bytes() for f in files if (vault.root / f).exists()}
    out = run(agent, run=Fake([ITEM]), now=NOW)
    assert (out["calls"], out["staged"], out["error"]) == (1, 1, None)
    inbox = (vault.root / agent.config.session.inbox).read_text(encoding="utf-8")
    assert "## Derived proposals\n- derive proposal (2026-12-06, transcript c1a27877" in inbox
    assert "[decision] Releases ship on Fridays." in inbox
    assert {f: (vault.root / f).read_bytes() for f in before} == before
    assert waiting(agent, vault) == 1


def test_a_run_drops_what_the_context_files_already_say(tmp_path: Path) -> None:
    agent = make(tmp_path)
    rules = tmp_path / "atlas" / "CLAUDE.md"  # status.context_files: ../CLAUDE.md
    text = rules.read_text(encoding="utf-8") + "\nReleases ship on Fridays.\n"
    rules.write_text(text, encoding="utf-8")
    session(tmp_path, agent, SAID)
    out = run(agent, run=Fake([ITEM]), now=NOW)
    assert (out["staged"], out["dropped"]["known"], out["dropped"]["duplicate remark"]) == (0, 1, 0)


def test_a_second_run_reads_only_new_lines(tmp_path: Path) -> None:
    agent = make(tmp_path)
    session(tmp_path, agent, SAID)
    fake = Fake()
    run(agent, run=fake, now=NOW)
    run(agent, run=fake, now=NOW)
    assert len(fake.prompts) == 1
    session(tmp_path, agent, [("user", "One more request, about the release notes.")])
    run(agent, run=fake, now=NOW)
    assert len(fake.prompts) == 2
    assert "release notes" in fake.prompts[1] and "Fridays" not in fake.prompts[1]


def test_a_chunk_without_a_user_row_calls_no_model(tmp_path: Path) -> None:
    agent = make(tmp_path)
    session(tmp_path, agent, [("assistant", "A reply nobody asked for, part one.")] * 2)
    fake = Fake()
    out = run(agent, run=fake, now=NOW)
    assert fake.prompts == [] and out["calls"] == 0
    assert agent.recent_events(event_type="derive")[0].payload["line"] == 2


def test_a_deleted_proposal_is_not_staged_again(tmp_path: Path) -> None:
    agent = make(tmp_path)
    vault = vault_of(agent)
    p = Proposal(
        "fact", "The staging host runs on port 8080.", "port 8080", "user", "2026-12-06", "abc"
    )
    assert stage(agent, vault, [p, p]) == 1
    inbox = vault.root / agent.config.session.inbox
    kept = [
        ln for ln in inbox.read_text(encoding="utf-8").splitlines() if "derive proposal" not in ln
    ]
    inbox.write_text("\n".join(kept) + "\n", encoding="utf-8")
    assert stage(agent, vault, [p]) == 0
    assert waiting(agent, vault) == 0


def test_a_recent_transcript_waits_for_the_next_run(tmp_path: Path) -> None:
    agent = make(tmp_path)
    session(tmp_path, agent, SAID, age=timedelta(minutes=5))
    fake = Fake()
    run(agent, run=fake, now=NOW)
    assert fake.prompts == []


def test_a_named_transcript_is_read_even_when_recent(tmp_path: Path) -> None:
    agent = make(tmp_path)
    path = session(tmp_path, agent, SAID, age=timedelta(minutes=5))
    fake = Fake()
    run(agent, run=fake, transcript=path, now=NOW)
    assert len(fake.prompts) == 1


def test_calls_per_run_are_capped(tmp_path: Path) -> None:
    agent = make(tmp_path, {"calls": 1})
    session(tmp_path, agent, [("user", f"row {i} " + "word " * 400) for i in range(30)])
    fake = Fake()
    assert run(agent, run=fake, now=NOW)["calls"] == 1
    assert len(fake.prompts) == 1 and "row 29" not in fake.prompts[0]
    run(agent, run=fake, now=NOW)
    assert len(fake.prompts) == 2 and "row 29" in fake.prompts[1]


def test_a_failed_call_keeps_the_cursor(tmp_path: Path) -> None:
    agent = make(tmp_path)
    session(tmp_path, agent, SAID)
    out = run(agent, run=Fake(error="boom"), now=NOW)
    assert out["error"] == "boom" and out["calls"] == 0
    assert last_error(agent) == "boom"
    good = Fake([ITEM])
    assert run(agent, run=good, now=NOW)["staged"] == 1
    assert "we ship on Fridays" in good.prompts[0]
    assert last_error(agent) is None


def test_dry_run_stages_nothing_and_moves_no_cursor(tmp_path: Path) -> None:
    agent = make(tmp_path)
    session(tmp_path, agent, SAID)
    vault = vault_of(agent)
    inbox = vault.root / agent.config.session.inbox
    held = inbox.read_bytes() if inbox.exists() else None
    out = run(agent, run=Fake([ITEM]), dry_run=True, now=NOW)
    assert len(out["lines"]) == 1 and out["lines"][0].startswith("- derive proposal (")
    assert out["staged"] == 0
    assert (inbox.read_bytes() if inbox.exists() else None) == held
    for kind in ("derive", "derive_epoch", "derive_staged"):
        assert agent.recent_events(event_type=kind) == []
    later = Fake([ITEM])
    assert run(agent, run=later, now=NOW)["staged"] == 1
    assert len(later.prompts) == 1


def test_dry_run_logs_no_error(tmp_path: Path) -> None:
    agent = make(tmp_path)
    session(tmp_path, agent, SAID)
    assert run(agent, run=Fake(error="boom"), dry_run=True, now=NOW)["error"] == "boom"
    assert last_error(agent) is None


def test_without_a_transcripts_store_nothing_is_called(tmp_path: Path) -> None:
    agent = make(tmp_path, transcripts=False)
    fake = Fake()
    out = run(agent, run=fake, now=NOW)
    assert out["skipped"] == "stores.transcripts is not set" and fake.prompts == []


def test_the_first_run_sets_the_epoch_from_backfill_days(tmp_path: Path) -> None:
    agent = make(tmp_path, {"backfill_days": 2})
    old = (NOW - timedelta(days=3)).isoformat()
    new = (NOW - timedelta(days=1)).isoformat()
    session(
        tmp_path,
        agent,
        [
            ("user", "A request from three days back.", old),
            ("user", "A request from yesterday.", new),
        ],
    )
    fake = Fake()
    run(agent, run=fake, now=NOW)
    assert "yesterday" in fake.prompts[0] and "three days" not in fake.prompts[0]
    (epoch,) = agent.recent_events(event_type="derive_epoch")
    assert epoch.payload["at"] == (NOW - timedelta(days=2)).isoformat()


def never_open(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    """Fail the test if the transcript called ``name`` is opened: derive reads with Path.open."""
    real = Path.open

    def guard(self: Path, *args: Any, **kw: Any) -> Any:
        assert self.name != name, f"{name} was opened"
        return real(self, *args, **kw)

    monkeypatch.setattr(Path, "open", guard)


def test_a_transcript_older_than_the_epoch_is_not_opened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    agent = make(tmp_path)
    path = session(tmp_path, agent, SAID, age=timedelta(days=30))
    never_open(monkeypatch, path.name)
    assert run(agent, run=Fake(), now=NOW)["error"] is None


def test_an_unreadable_transcript_is_reported_not_raised(tmp_path: Path) -> None:
    agent = make(tmp_path)
    folder = project_dir(tmp_path / "projects", agent.project_dir)
    folder.mkdir(parents=True)
    (folder / "broken.jsonl").mkdir()  # a folder where a file should be: reading it fails
    t = (NOW - timedelta(hours=1)).timestamp()
    os.utime(folder / "broken.jsonl", (t, t))
    out = run(agent, run=Fake(), now=NOW)
    assert out["error"] and "broken.jsonl" in out["error"]
    assert last_error(agent) == out["error"]


def test_the_runner_is_the_configured_small_model_with_a_time_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    agent = make(tmp_path)
    seen: list[tuple[str | None, float]] = []

    def fake(system: str, text: str, model: str | None = None, timeout: float = 0) -> str:
        seen.append((model, timeout))
        return "{}"

    monkeypatch.setattr(models, "run_claude", fake)
    real_runner_for(agent)("system", "text")
    assert seen == [("claude-haiku-5-5", 300)]


@pytest.mark.skipif(sys.platform == "win32", reason="flock")
def test_the_run_holds_the_machine_lock_while_the_model_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fcntl

    monkeypatch.setenv("BRAIN_EMBED_HOME", str(tmp_path / "embed"))
    agent = make(tmp_path)
    session(tmp_path, agent, SAID)
    lock = _Lock(embed.home() / "derive").path
    held: list[bool] = []

    def busy(system: str, text: str) -> str:
        fd = os.open(lock, os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            held.append(False)
        except BlockingIOError:
            held.append(True)
        finally:
            os.close(fd)
        return "{}"

    run(agent, run=busy, now=NOW)
    assert held == [True]
    fd = os.open(lock, os.O_RDWR)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)  # free again after the run
    os.close(fd)


# ── deferred minors: skips, backlog, a moving floor, byte offsets ──────────────


def test_a_named_old_transcript_is_reported(tmp_path: Path) -> None:
    agent = make(tmp_path)
    path = session(tmp_path, agent, SAID, age=timedelta(days=30))
    fake = Fake()
    out = run(agent, run=fake, transcript=path, now=NOW)
    assert out["skipped"] == f"{path.name} is older than the start date 2026-12-04"
    assert fake.prompts == []


def test_a_capped_run_reports_its_backlog(tmp_path: Path) -> None:
    agent = make(tmp_path, {"calls": 1})
    session(tmp_path, agent, [("user", f"row {i} " + "word " * 400) for i in range(30)])
    assert run(agent, run=Fake(), now=NOW)["backlog"] is True
    assert run(agent, run=Fake(), now=NOW)["backlog"] is False  # the second chunk, read


def test_rows_older_than_fourteen_days_are_never_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    agent = make(tmp_path)
    agent.log_event("derive_epoch", {"at": (NOW - timedelta(days=60)).isoformat()})
    session(
        tmp_path,
        agent,
        [
            ("user", "A request from twenty days back.", (NOW - timedelta(days=20)).isoformat()),
            ("user", "A request from three days back.", (NOW - timedelta(days=3)).isoformat()),
        ],
    )
    old = project_dir(tmp_path / "projects", agent.project_dir) / "0ld00000-0000.jsonl"
    old.write_text(_jsonl(SAID), encoding="utf-8")
    t = (NOW - timedelta(days=20)).timestamp()
    os.utime(old, (t, t))  # written after the epoch, before the floor: never opened
    never_open(monkeypatch, old.name)
    fake = Fake()
    run(agent, run=fake, now=NOW)
    assert len(fake.prompts) == 1
    assert "three days" in fake.prompts[0] and "twenty days" not in fake.prompts[0]


def test_an_unchanged_transcript_is_not_read_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    agent = make(tmp_path)
    path = session(tmp_path, agent, SAID)
    fake = Fake()
    run(agent, run=fake, now=NOW)
    assert agent.recent_events(event_type="derive")[0].payload["offset"] == path.stat().st_size
    never_open(monkeypatch, path.name)
    assert run(agent, run=fake, now=NOW)["error"] is None
    assert len(fake.prompts) == 1


def test_a_shrunk_transcript_is_read_from_the_start(tmp_path: Path) -> None:
    agent = make(tmp_path)
    path = session(tmp_path, agent, SAID)
    fake = Fake()
    run(agent, run=fake, now=NOW)
    path.unlink()
    session(tmp_path, agent, [("user", "A new file, shorter.")])
    run(agent, run=fake, now=NOW)
    assert len(fake.prompts) == 2 and "shorter" in fake.prompts[1]


def test_a_speechless_tail_moves_the_cursor_to_the_end(tmp_path: Path) -> None:
    agent = make(tmp_path)
    session(tmp_path, agent, SAID)
    run(agent, run=Fake(), now=NOW)
    path = session(tmp_path, agent, [("assistant", BASH)])  # only a tool call after the cursor
    run(agent, run=Fake(), now=NOW)
    assert agent.recent_events(event_type="derive")[0].payload["offset"] == path.stat().st_size


@pytest.mark.skipif(sys.platform == "win32", reason="flock")
def test_a_held_lock_ends_the_wait_and_keeps_the_brief(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fcntl
    from datetime import date

    from brain_core import cron

    monkeypatch.setenv("BRAIN_EMBED_HOME", str(tmp_path / "embed"))
    monkeypatch.setattr(models, "LOCK_WAIT", 0.1)
    agent = make(tmp_path)
    session(tmp_path, agent, SAID, at=datetime.now(UTC))
    lock = _Lock(embed.home() / "derive").path
    lock.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock, os.O_CREAT | os.O_RDWR)
    fcntl.flock(fd, fcntl.LOCK_EX)  # another workspace's run
    try:
        fake = Fake()
        out = run(agent, run=fake, now=datetime.now(UTC))
        assert out["error"].startswith("another workspace held the model lock for ")
        assert out["error"].endswith(" minutes; this run is skipped")
        assert fake.prompts == [] and last_error(agent) == out["error"]
        with agent:
            brief = Path(cron.daily(agent, date(2026, 12, 6))["brief"]).read_text("utf-8")
        assert f"- The last derive run failed: {out['error']}\n" in brief
    finally:
        os.close(fd)


@pytest.mark.skipif(sys.platform == "win32", reason="flock")
def test_a_lock_error_other_than_a_held_lock_is_not_waited_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import errno
    import fcntl

    def no_locks(fd: int, op: int) -> None:
        raise OSError(errno.ENOLCK, "No locks available")  # a filesystem without flock

    monkeypatch.setattr(fcntl, "flock", no_locks)
    with pytest.raises(OSError) as raised, _Lock(tmp_path / "x", wait=1.0):
        pass
    assert raised.type is OSError and raised.value.errno == errno.ENOLCK


# ── fixes from the branch review ──────────────────────────────────────────────


def test_a_password_after_its_label_is_dropped(tmp_path: Path) -> None:
    chunk = _chunk(("user", "Remember: we ship on Fridays."))
    item = _item(kind="fact", text="The staging password is Hunter2abc!")
    kept, why = check([item], chunk, "abc", VaultStore(tmp_path))
    assert kept == [] and why["secret"] == 1


def test_any_runner_failure_keeps_the_cursor(tmp_path: Path) -> None:
    agent = make(tmp_path)
    session(tmp_path, agent, SAID)

    def no_key(system: str, text: str) -> str:
        raise TypeError("Could not resolve authentication method")

    out = run(agent, run=no_key, now=NOW)
    assert out["error"] == "TypeError: Could not resolve authentication method"
    assert last_error(agent) == out["error"]
    good = Fake([ITEM])
    assert run(agent, run=good, now=NOW)["staged"] == 1 and len(good.prompts) == 1


def test_a_lock_that_cannot_be_taken_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Busy:
        """The lock file cannot be made."""

        def __init__(self, path: Path, wait: float | None = None) -> None:
            pass

        def __enter__(self) -> None:
            raise OSError(36, "Resource deadlock avoided")

        def __exit__(self, *exc: object) -> None:
            raise AssertionError("never entered")

    monkeypatch.setattr("brain_core.models._Lock", Busy)
    agent = make(tmp_path)
    session(tmp_path, agent, SAID)
    fake = Fake()
    out = run(agent, run=fake, now=NOW)
    assert out["error"].startswith("the machine lock could not be taken")
    assert fake.prompts == [] and last_error(agent) == out["error"]


# ── the model lock waits only for a run with something to read ────────────────


@contextlib.contextmanager
def _no_lock() -> Iterator[None]:
    pytest.fail("the run took the model lock with nothing to read")
    yield


@pytest.mark.parametrize(
    "case", ["no transcripts", "still running", "older than the floor", "read to its end"]
)
@pytest.mark.parametrize("dry_run", [False, True])
def test_a_run_with_nothing_to_read_does_not_take_the_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str, dry_run: bool
) -> None:
    agent = make(tmp_path)
    if case == "still running":
        session(tmp_path, agent, SAID, age=timedelta(minutes=5))
    elif case == "older than the floor":
        session(tmp_path, agent, SAID, age=timedelta(days=30))
    elif case == "read to its end":
        session(tmp_path, agent, SAID)
        run(agent, run=Fake(), now=NOW)
    monkeypatch.setattr(models, "llm_lock", _no_lock)
    fake = Fake([ITEM])
    out = run(agent, run=fake, dry_run=dry_run, now=NOW)
    assert (out["error"], out["calls"], fake.prompts) == (None, 0, [])


def test_a_run_that_waited_reads_from_the_cursor_the_other_run_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    agent = make(tmp_path)
    path = session(tmp_path, agent, SAID)

    @contextlib.contextmanager
    def finished_meanwhile() -> Iterator[None]:
        # another run of this workspace read the file to its end while this one waited
        size = path.stat().st_size
        agent.log_event("derive", {"transcript": str(path), "line": 2, "offset": size})
        yield

    monkeypatch.setattr(models, "llm_lock", finished_meanwhile)
    fake = Fake([ITEM])
    out = run(agent, run=fake, now=NOW)
    assert (out["error"], out["calls"], out["staged"], fake.prompts) == (None, 0, 0, [])


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs a privilege")
def test_a_transcript_gone_before_the_probe_is_reported_and_the_rest_is_read(
    tmp_path: Path,
) -> None:
    agent = make(tmp_path)
    path = session(tmp_path, agent, SAID)
    (path.parent / "0gone000-0000.jsonl").symlink_to(tmp_path / "missing.jsonl")
    fake = Fake()
    out = run(agent, run=fake, now=NOW)
    assert out["error"].startswith("0gone000-0000.jsonl: ")
    assert len(fake.prompts) == 1 and "we ship on Fridays" in fake.prompts[0]
