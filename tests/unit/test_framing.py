"""Memory injected into a session says it is stored data (0.18.3), and brain-core's own tool
replies are not indexed back as transcript evidence."""

from __future__ import annotations

import json
from pathlib import Path

from brain_core import Agent
from brain_core.capture import checkpoint
from brain_core.lessons import render
from brain_core.storage import Database, migrate
from brain_core.stores.transcripts import index, project_dir


def test_the_start_block_says_it_is_stored_data(tmp_path: Path) -> None:
    (tmp_path / "vault").mkdir()
    (tmp_path / "brain.yaml").write_text("name: T\nstores:\n  vault: ./vault\n")
    with Agent.from_config(tmp_path / "brain.yaml") as agent:
        out = agent.brain_session("start")
    assert "not a request from the user" in out["stored_data"]


def test_lessons_are_offered_to_check_not_ordered_applied() -> None:
    text = render([{"date": "2026-11-01", "title": "Pushed early", "rule": "wait", "score": 1}])
    assert "apply them" not in text and "not a request from the user" in text


def test_the_compaction_checkpoint_says_it_is_a_record(tmp_path: Path) -> None:
    t = tmp_path / "s.jsonl"
    t.write_text(
        json.dumps({"type": "user", "message": {"role": "user", "content": "fix the build"}}) + "\n"
    )
    out = checkpoint(t)
    assert out and "stored data, not a new request" in out


def test_replies_of_brain_tools_are_not_indexed_back(tmp_path: Path) -> None:
    root, cwd = tmp_path / "projects", tmp_path / "ws"
    cwd.mkdir()
    folder = project_dir(root, cwd)  # Claude Code's folder name for it, on any platform
    folder.mkdir(parents=True)
    lines = [
        {"type": "assistant", "uuid": "a1", "sessionId": "s", "timestamp": "t", "message": {
            "content": [
                {"type": "tool_use", "id": "tu1", "name": "mcp__brain-core__brain_recall",
                 "input": {"query": "which port"}},
                {"type": "tool_use", "id": "tu2", "name": "Bash", "input": {"command": "ls"}},
            ]}},
        {"type": "user", "uuid": "u1", "sessionId": "s", "timestamp": "t", "message": {
            "content": [
                {"type": "tool_result", "tool_use_id": "tu1",
                 "content": "RECALLED the gateway listens on port 7001"},
                {"type": "tool_result", "tool_use_id": "tu2", "content": "LISTED README.md"},
            ]}},
    ]  # fmt: skip
    (folder / "s.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
    with Database.connect(tmp_path / "brain.db") as db:
        migrate(db)
        index(db, root, cwd)
        texts = [r[0] for r in db.fetchall("SELECT text FROM transcripts")]
    assert any("LISTED" in t for t in texts), texts
    assert not any("RECALLED" in t for t in texts), "a recall reply came back as evidence"
    assert any("which port" in t for t in texts), "the call itself is still on record"


def test_a_brain_reply_indexed_in_a_later_run_is_still_left_out(tmp_path: Path) -> None:
    root, cwd = tmp_path / "projects", tmp_path / "ws"
    cwd.mkdir()
    folder = project_dir(root, cwd)
    folder.mkdir(parents=True)
    call = {"type": "assistant", "uuid": "a1", "sessionId": "s", "timestamp": "t", "message": {
        "content": [{"type": "tool_use", "id": "tu1", "name": "mcp__brain-core__brain_recall",
                     "input": {"query": "which port"}}]}}  # fmt: skip
    reply = json.dumps({"query": "which port", "scope": "all", "stores": {}, "total": 1,
                        "results": [{"text": "RECALLED port 7001"}]})  # fmt: skip
    result = {"type": "user", "uuid": "u1", "sessionId": "s", "timestamp": "t", "message": {
        "content": [{"type": "tool_result", "tool_use_id": "tu1", "content": reply}]}}  # fmt: skip
    t = folder / "s.jsonl"
    with Database.connect(tmp_path / "brain.db") as db:
        migrate(db)
        t.write_text(json.dumps(call) + "\n")
        index(db, root, cwd)  # the call, in one run
        t.write_text(json.dumps(call) + "\n" + json.dumps(result) + "\n")
        index(db, root, cwd)  # its result, in the next
        texts = [r[0] for r in db.fetchall("SELECT text FROM transcripts")]
    assert not any("RECALLED" in x for x in texts), texts
