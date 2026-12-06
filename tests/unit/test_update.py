"""The update notice: brain daily asks PyPI once, everything else reads what it wrote."""

from __future__ import annotations

import json
import urllib.error
from datetime import date
from pathlib import Path

import pytest
from typer.testing import CliRunner

from brain_core import __version__, cron, update
from brain_core.agent import Agent
from brain_core.cli.init import init_agent
from brain_core.cli.main import app

TODAY = date(2026, 11, 9)
NEWER = "99.0.0"


def agent_at(tmp_path: Path) -> Agent:
    init_agent("Atlas", tmp_path / "atlas", False, user="Ada", lite=True)
    return Agent.from_config(tmp_path / "atlas" / "brain" / "brain.yaml")


def test_notice_only_for_a_newer_version(tmp_path: Path) -> None:
    assert update.notice(tmp_path) == "", "no file yet"
    for found, expected in ((NEWER, True), (__version__, False), ("0.0.1", False), ("soon", False)):
        (tmp_path / update.FILE).write_text(json.dumps({"latest": found}))
        said = update.notice(tmp_path)
        assert bool(said) is expected, found
    (tmp_path / update.FILE).write_text(json.dumps({"latest": NEWER}))
    said = update.notice(tmp_path)
    assert NEWER in said and __version__ in said and update.UPGRADE in said
    (tmp_path / update.FILE).write_text("{broken")
    assert update.notice(tmp_path) == "", "a damaged file is no notice, not an error"


def test_daily_asks_once_and_the_brief_status_and_doctor_say_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cron, "_admin", lambda: None)
    asked: list[float] = []

    def pypi(timeout: float = 5.0) -> str:
        asked.append(timeout)
        return NEWER

    monkeypatch.setattr(update, "latest", pypi)
    with agent_at(tmp_path) as agent:
        out = cron.daily(agent, TODAY)
        assert len(asked) == 1 and NEWER in out["update"]
        brief = Path(out["brief"]).read_text(encoding="utf-8")
        assert "## Update available" in brief and update.UPGRADE in brief
        assert NEWER in agent.brain_status()["update"]
        saved = json.loads((agent.data_dir / update.FILE).read_text())
        assert saved == {"checked": "2026-11-09", "latest": NEWER}
    r = CliRunner().invoke(app, ["doctor", str(tmp_path / "atlas")])
    assert f"update     brain-core {NEWER} is available" in r.output
    assert len(asked) == 1, "status and doctor read the file; they never ask PyPI"


def test_no_notice_when_current_offline_or_switched_off(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cron, "_admin", lambda: None)
    with agent_at(tmp_path) as agent:
        monkeypatch.setattr(update, "latest", lambda timeout=5.0: __version__)
        out = cron.daily(agent, TODAY)
        assert out["update"] == "up to date"
        assert "Update available" not in Path(out["brief"]).read_text(encoding="utf-8")
        assert "update" not in agent.brain_status()

        (agent.data_dir / update.FILE).unlink()
        monkeypatch.setattr(update, "latest", lambda timeout=5.0: None)  # offline
        assert cron.daily(agent, TODAY)["update"] == "up to date"
        assert not (agent.data_dir / update.FILE).exists(), "nothing learned, nothing written"

        agent.config.cron.update_check = False
        monkeypatch.setattr(update, "latest", lambda timeout=5.0: pytest.fail("asked PyPI"))
        assert cron.daily(agent, TODAY)["update"].startswith("check disabled")


def test_latest_survives_an_unreachable_pypi(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()  # the real function, not the conftest stand-in
    monkeypatch.setattr(update, "PYPI", "http://127.0.0.1:1/nothing")
    monkeypatch.setattr(update, "SIMPLE", "http://127.0.0.1:1/nothing")
    assert update.latest(timeout=1) is None


def pypi(summary: str | None, files: list[dict[str, object]] | None) -> object:
    """A stand-in for ``update._get``: the JSON API's answer and the simple index's files; None
    is a source that cannot be reached."""

    def get(url: str, timeout: float, accept: str = "application/json") -> object:
        if url == update.PYPI and summary is not None:
            return {"info": {"version": summary}}
        if url == update.SIMPLE and files is not None:
            assert accept == "application/vnd.pypi.simple.v1+json"
            return {"files": files}
        raise urllib.error.URLError("unreachable")

    return get


def files(*versions: str, yanked: str = "") -> list[dict[str, object]]:
    return [
        {"filename": f"brain_core_mcp-{v}{end}", "yanked": v == yanked and "broken build"}
        for v in versions
        for end in ("-py3-none-any.whl", ".tar.gz")
    ]


def test_a_stale_source_does_not_hide_a_newer_release(monkeypatch: pytest.MonkeyPatch) -> None:
    # each copy is cached apart and can lag a release by minutes (seen 2026-12-06)
    monkeypatch.undo()
    monkeypatch.setattr(update, "_get", pypi("0.21.0", files("0.20.1", "0.21.0", "0.22.0")))
    assert update.latest() == "0.22.0"
    monkeypatch.setattr(update, "_get", pypi("0.22.0", files("0.20.1", "0.21.0")))
    assert update.latest() == "0.22.0"
    monkeypatch.setattr(update, "_get", pypi(None, files("0.21.0", "0.22.0")))
    assert update.latest() == "0.22.0"  # one source down: the other answers
    monkeypatch.setattr(update, "_get", pypi("0.22.0", None))
    assert update.latest() == "0.22.0"
    monkeypatch.setattr(update, "_get", pypi(None, None))
    assert update.latest() is None


def test_the_index_counts_only_releases_with_a_file_to_install(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.undo()
    index = files("0.21.0", "0.22.0", yanked="0.22.0") + files("0.23.0rc1") + [{"filename": "x"}]
    monkeypatch.setattr(update, "_get", pypi("0.20.0", index))
    assert update.latest() == "0.21.0"  # 0.22.0 was yanked, 0.23.0rc1 is a pre-release


def test_session_start_carries_the_notice_and_the_rule_passes_it_on(tmp_path: Path) -> None:
    from importlib.resources import files

    from brain_core.session import session_start

    with agent_at(tmp_path) as agent:
        assert "update" not in session_start(agent)
        (agent.data_dir / update.FILE).write_text(json.dumps({"latest": NEWER}))
        said = session_start(agent)[
            "update"
        ]  # a brain with cron.brief: false has no brief to say it
    assert NEWER in said and "`brain update --apply` runs it" in said
    rule = files("brain_core").joinpath("templates/agent/.claude/rules/04-memory.md").read_text()
    assert "`update` → tell $user in one line, with its command." in rule
