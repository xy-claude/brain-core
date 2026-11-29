"""0.20.0: an episode records a piece of work and how it ended; failed ones reach the brief; a
failed tool call keeps its error mark; a miss a later recall answered is proposed as a key."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from brain_core import Agent, cron
from brain_core.storage import Database, migrate
from brain_core.stores.transcripts import index, project_dir


def _agent(tmp_path: Path) -> Agent:
    (tmp_path / "vault").mkdir(exist_ok=True)
    (tmp_path / "brain.yaml").write_text("name: T\nstores:\n  vault: ./vault\n")
    return Agent.from_config(tmp_path / "brain.yaml")


def test_an_episode_is_written_found_and_failed_ones_reach_the_brief(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        out = agent.brain_remember(
            "Fix the flaky login test in CI", "episode", title="Flaky login test",
            outcome="failure", judged_by="test", actions="raised the timeout",
            errors="still fails one run in five", lesson="the clock is mocked wrong",
            evidence="ci run 4411",
        )  # fmt: skip
        assert out["status"] == "written", out
        text = (tmp_path / "vault" / "episodes.md").read_text()
        assert "**Outcome:** failure" in text and "**Judged by:** test" in text
        hit = agent.brain_recall("why does the login test fail", scope="episode")["results"]
        assert hit and "mocked wrong" in hit[0]["text"]
        brief = cron._failed_episodes(cron._vault(agent), date.today())
    assert "Flaky login test: failure (judged by test)" in brief


@pytest.mark.parametrize(
    ("extra", "why"),
    [({"outcome": "great"}, "outcome is one of"), ({"judged_by": "luck"}, "judged_by is one of")],
)
def test_an_episode_says_how_it_ended_in_known_words(
    tmp_path: Path, extra: dict[str, str], why: str
) -> None:
    with _agent(tmp_path) as agent, pytest.raises(ValueError, match=why):
        agent.brain_remember("Ship the release", "episode", **extra)  # type: ignore[arg-type]


def test_a_failed_tool_call_keeps_its_error_mark(tmp_path: Path) -> None:
    root, cwd = tmp_path / "projects", tmp_path / "ws"
    cwd.mkdir()
    folder = project_dir(root, cwd)
    folder.mkdir(parents=True)
    line = {"type": "user", "uuid": "u1", "sessionId": "s", "timestamp": "t", "message": {
        "content": [{"type": "tool_result", "tool_use_id": "t1", "is_error": True,
                     "content": "ModuleNotFoundError: no module named yaml"}]}}  # fmt: skip
    (folder / "s.jsonl").write_text(json.dumps(line) + "\n")
    with Database.connect(tmp_path / "brain.db") as db:
        migrate(db)
        index(db, root, cwd)
        texts = [r[0] for r in db.fetchall("SELECT text FROM transcripts")]
    assert texts == ["→ [error] ModuleNotFoundError: no module named yaml"]


def test_a_miss_answered_next_is_proposed_as_a_key_and_never_applied(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        agent.brain_remember("The billing export runs at 02:00 UTC every night", "fact")
        agent.start_session("s-1")
        missed = agent.brain_recall("when does the invoice dump happen")
        assert "weak_match" in missed
        found = agent.brain_recall("when does the billing export run")
        assert "weak_match" not in found
        events = agent.recent_events(event_type="repair_candidate")
        assert (
            len(events) == 1 and events[0].payload["query"] == "when does the invoice dump happen"
        )
        vault = cron._vault(agent)
        section = cron._repairs(agent, vault, date.today())
        assert "1 question(s)" in section
        cron._repairs(agent, vault, date.today())  # a second run stages nothing twice
    inbox = (tmp_path / "vault" / "inbox_staged.md").read_text()
    assert inbox.count("key proposal") == 1 and "kind='key'" in inbox
    meta = tmp_path / "vault" / "record_meta.md"
    assert not meta.exists() or "invoice" not in meta.read_text(), "nothing was taught by code"
