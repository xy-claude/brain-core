"""The second review of 0.18.3: a named replacement must name a held record, capture.private_urls
covers redirects, a refused fetch is a note, an owner's linked session file stays linked, only a
brain reply's full shape is left out of the transcript index, and crontab lines are parsed as
the shell does."""

from __future__ import annotations

import json
import sys
import urllib.error
from pathlib import Path
from typing import Any

import pytest

from brain_core import Agent, cron
from brain_core import distill as d
from brain_core.storage import Database, migrate
from brain_core.stores.transcripts import index, project_dir


def _agent(tmp_path: Path, extra: str = "") -> Agent:
    (tmp_path / "vault").mkdir(exist_ok=True)
    (tmp_path / "brain.yaml").write_text(f"name: T\nstores:\n  vault: ./vault\n{extra}")
    return Agent.from_config(tmp_path / "brain.yaml")


def test_a_named_replacement_must_be_a_held_record(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        said = "The primary database of the shop service listens on port 5432"
        agent.brain_remember(said, "fact")
        out = agent.brain_remember(said, "fact", supersedes="0123456789abcdef")
    assert "names no record" in out["supersedes_refused"]
    meta = tmp_path / "vault" / "record_meta.md"
    assert not meta.exists() or "0123456789abcdef" not in meta.read_text()


def test_private_urls_lets_redirects_through_too() -> None:
    assert any(isinstance(h, d._CheckedRedirect) for h in d._OPENER.handlers)  # type: ignore[attr-defined]
    assert not any(isinstance(h, d._CheckedRedirect) for h in d._OPEN.handlers)  # type: ignore[attr-defined]


def test_a_refused_fetch_is_a_note_not_a_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(url: str, **k: Any) -> str:
        raise urllib.error.HTTPError(url, 403, "Forbidden", {}, None)  # type: ignore[arg-type]

    monkeypatch.setattr(d, "_http", forbidden)
    with _agent(tmp_path) as a:
        out = a.brain_distill("https://example.com/post")
    assert out["status"] == "failed" and "403" in out["note"] and "text=" in out["note"]


def test_defuddle_is_told_the_page_address(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    monkeypatch.setattr(d, "_http", lambda url, **k: "<html><a href='/x'>x</a></html>")

    def parse(source: str) -> tuple[str, dict[str, str]]:
        seen.append(Path(source).read_text())
        return "word " * 250, {}

    monkeypatch.setattr(d, "_defuddle", parse)
    with _agent(tmp_path) as a:
        a.brain_distill("https://example.com/post")
    assert seen[0].startswith('<base href="https://example.com/post">')


@pytest.mark.parametrize(
    "url", ["http://\uff11\uff12\uff17.\uff10.\uff10.\uff11/", "http://224.0.0.1/"]
)
def test_fullwidth_and_multicast_hosts_are_not_public(url: str) -> None:
    assert d.private_host(url)


@pytest.mark.parametrize("url", ["http://local\u00adhost:8888/x", "http://127.0.0.\u00ad1/"])
def test_a_soft_hyphen_does_not_hide_a_local_host(url: str) -> None:
    assert d.private_host(url)


def test_an_owner_linked_session_file_stays_a_link(tmp_path: Path) -> None:
    outside = tmp_path / "elsewhere" / "state.md"
    outside.parent.mkdir()
    outside.write_text("old")
    with _agent(tmp_path) as agent:
        link = tmp_path / "vault" / "executive_state.md"
        link.symlink_to(outside)
        agent.brain_session("start")
        agent.brain_session("end", executive_state="## Primary Objective\n- ship\n")
    assert link.is_symlink() and "ship" in outside.read_text()


def test_another_tools_result_with_a_few_of_the_keys_is_kept(tmp_path: Path) -> None:
    root, cwd = tmp_path / "projects", tmp_path / "ws"
    cwd.mkdir()
    folder = project_dir(root, cwd)
    folder.mkdir(parents=True)
    body = json.dumps({"status": "uploaded", "path": "/bucket/a.zip", "sha256": "ab12"})
    line = {"type": "user", "uuid": "u1", "sessionId": "s", "timestamp": "t", "message": {
        "content": [{"type": "tool_result", "tool_use_id": "t9", "content": body}]}}  # fmt: skip
    (folder / "s.jsonl").write_text(json.dumps(line) + "\n")
    with Database.connect(tmp_path / "brain.db") as db:
        migrate(db)
        index(db, root, cwd)
        texts = [r[0] for r in db.fetchall("SELECT text FROM transcripts")]
    assert any("uploaded" in t for t in texts)


@pytest.mark.skipif(
    sys.platform == "win32", reason="crontab is the Linux path; Windows uses Task Scheduler"
)
def test_crontab_lines_are_read_as_the_shell_reads_them(tmp_path: Path) -> None:
    gone = tmp_path / "C#" / "ws"
    assert not cron._crontab_dir_live(
        f"7 6 * * * /bin/brain daily '{gone}' >> /x 2>&1 # brain-core t daily"
    )
    live = tmp_path / "live"
    live.mkdir()
    (live / "brain.yaml").write_text("name: T\n")
    assert cron._crontab_dir_live(f"7 6 * * * /bin/brain daily {live} >> /x # brain-core t daily")
    assert not cron._crontab_dir_live(f"# 7 6 * * * /bin/brain daily {live} # brain-core t daily")
