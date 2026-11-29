"""Journal backups that cannot stop unseen (0.18.3): a folder of another workspace of the same
name is refused, a stale or missing backup is said by brain_status, a failed one fails the
scheduled run, jobs of another same-name workspace are not replaced, logs go to the data
folder, and `cron.brief: false` leaves a brief another tool writes alone."""

from __future__ import annotations

import plistlib
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner

from brain_core import Agent, cron
from brain_core.cli.main import app


def _workspace(root: Path, name: str = "Shop", extra: str = "") -> Agent:
    root.mkdir(parents=True, exist_ok=True)
    (root / "vault").mkdir(exist_ok=True)
    (root / "brain.yaml").write_text(
        f"name: {name}\nworkspace:\n  data_dir: ./.brain/data\nstores:\n  vault: ./vault\n{extra}"
    )
    return Agent.from_config(root / "brain.yaml")


def _age(agent: Agent, days: int) -> None:
    """Make the journal look as if it started `days` ago."""
    started = (date.today() - timedelta(days=days)).isoformat() + "T00:00:00Z"
    agent.journal.db.execute(
        "INSERT OR REPLACE INTO journal_meta (key, value) VALUES ('started', ?)", (started,)
    )


def test_a_second_workspace_of_the_same_name_cannot_use_the_first_ones_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = tmp_path / "backups"
    monkeypatch.setattr(cron, "_journal_root", lambda agent: shared / agent.name)
    with _workspace(tmp_path / "one") as a:
        assert cron.journal_backup(a).startswith("ok:")
    with _workspace(tmp_path / "two") as b:
        out = cron.journal_backup(b)
    assert out.startswith("failed:") and str((tmp_path / "one").resolve()) in out
    assert len(list((shared / "Shop").glob("journal-*.db"))) == 1
    with _workspace(tmp_path / "one") as a:
        assert cron.journal_backup(a).startswith("ok:"), "the owner still backs up"


def test_status_says_when_the_journal_was_never_or_long_ago_backed_up(tmp_path: Path) -> None:
    with _workspace(tmp_path / "w") as agent:
        assert not any("backup" in a for a in agent.brain_status().get("attention", []))
        _age(agent, 10)
        said = agent.brain_status().get("attention", [])
        assert any("never been backed up" in a for a in said), said
        cron.journal_backup(agent, today=date.today() - timedelta(days=5))
        said = agent.brain_status().get("attention", [])
        assert any("5 days old" in a for a in said), said
        cron.journal_backup(agent)
        st = agent.brain_status()
        assert not any("backup" in a for a in st.get("attention", []))
        assert st["journal"]["backup"] == date.today().isoformat()


def test_a_failed_journal_backup_fails_the_scheduled_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _workspace(tmp_path / "w").close()
    monkeypatch.setattr(cron, "journal_backup", lambda agent, today=None: "failed: disk full")
    r = CliRunner().invoke(app, ["daily", str(tmp_path / "w")])
    assert r.exit_code == 1, r.output
    assert "journal backup: failed: disk full" in r.output


def test_daily_takes_the_backup_first_so_its_health_line_counts_it(tmp_path: Path) -> None:
    with _workspace(tmp_path / "w") as agent:
        _age(agent, 10)
        out = cron.daily(agent)
    assert out["journal_backup"].startswith("ok:")
    assert " ok=True " in out["health"], out["health"]


def test_brief_false_leaves_the_brief_to_another_tool(tmp_path: Path) -> None:
    with _workspace(tmp_path / "w", extra="cron:\n  brief: false\n") as agent:
        brief = tmp_path / "w" / "vault" / "daily_brief.md"
        brief.write_text("# written by the owner's script\n")
        out = cron.daily(agent)
    assert brief.read_text() == "# written by the owner's script\n"
    assert out["brief"].startswith("left alone") and out["journal_backup"].startswith("ok:")


@pytest.mark.skipif(sys.platform == "win32", reason="launchd plists")
def test_install_refuses_to_replace_the_jobs_of_another_same_name_workspace(
    tmp_path: Path,
) -> None:
    la = tmp_path / "la"
    with _workspace(tmp_path / "one") as a:
        cron.install(a, launch_dir=la, load=False)
    with _workspace(tmp_path / "two") as b, pytest.raises(RuntimeError, match=r"same .name"):
        cron.install(b, launch_dir=la, load=False)
    daily = plistlib.loads((la / "io.brain-core.shop.daily.plist").read_bytes())
    assert daily["ProgramArguments"][2] == str(tmp_path / "one"), "the first one's job is kept"
    with _workspace(tmp_path / "one") as a:
        cron.install(a, launch_dir=la, load=False)  # its own jobs: rewritten, no refusal


@pytest.mark.skipif(sys.platform == "win32", reason="launchd plists")
def test_job_logs_go_to_the_workspace_data_folder(tmp_path: Path) -> None:
    with _workspace(tmp_path / "w") as agent:
        cron.install(agent, launch_dir=tmp_path / "la", load=False)
    daily = plistlib.loads((tmp_path / "la" / "io.brain-core.shop.daily.plist").read_bytes())
    assert daily["StandardOutPath"] == str(
        tmp_path / "w" / ".brain" / "data" / "logs" / "daily.log"
    )
    assert not (tmp_path / "w" / "data").exists(), "no stray data/ folder in the project"


@pytest.mark.skipif(sys.platform == "win32", reason="crontab")
def test_crontab_install_refuses_a_line_of_another_same_name_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("brain_core.cron.sys.platform", "linux")
    live = tmp_path / "elsewhere"
    live.mkdir()
    (live / "brain.yaml").write_text("name: Shop\n")
    other = f"7 6 * * * /bin/brain daily {live} >> /x 2>&1 # brain-core shop daily"

    class Done:
        returncode, stdout = 0, other + "\n"

    monkeypatch.setattr("brain_core.cron.subprocess.run", lambda *a, **k: Done())
    with _workspace(tmp_path / "w") as agent, pytest.raises(RuntimeError, match=r"same .name"):
        cron.install(agent)


@pytest.mark.skipif(sys.platform == "win32", reason="launchd plists")
def test_a_job_left_by_a_workspace_that_is_gone_is_replaced(tmp_path: Path) -> None:
    la = tmp_path / "la"
    with _workspace(tmp_path / "old") as a:
        cron.install(a, launch_dir=la, load=False)
    (tmp_path / "old" / "brain.yaml").unlink()  # the workspace moved away
    with _workspace(tmp_path / "new") as b:
        cron.install(b, launch_dir=la, load=False)
    daily = plistlib.loads((la / "io.brain-core.shop.daily.plist").read_bytes())
    assert daily["ProgramArguments"][2] == str(tmp_path / "new")


def test_status_says_when_another_workspace_holds_the_backup_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = tmp_path / "backups"
    monkeypatch.setattr(cron, "_journal_root", lambda agent: shared / agent.name)
    with _workspace(tmp_path / "one") as a:
        cron.journal_backup(a)
    with _workspace(tmp_path / "two") as b:
        _age(b, 10)
        said = b.brain_status().get("attention", [])
    assert any("same `name:`" in x for x in said), said


def test_a_database_error_is_a_failed_backup_not_a_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sqlite3

    def broken(*a: object, **k: object) -> Path:
        raise sqlite3.OperationalError("database or disk is full")

    with _workspace(tmp_path / "w") as agent:
        monkeypatch.setattr(type(agent.journal), "backup", broken)
        assert cron.journal_backup(agent).startswith("failed: OperationalError")
