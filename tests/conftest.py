"""Shared pytest fixtures."""

from __future__ import annotations

import shutil
import sys
import urllib.error
from collections.abc import Iterator
from pathlib import Path

import pytest

from brain_core.storage import Database, migrate

# On Windows a bare `bash` is the WSL launcher; the hooks and install.sh need Git Bash, which is
# what Claude Code itself uses there.
BASH = (
    r"C:\Program Files\Git\bin\bash.exe"
    if sys.platform == "win32" and Path(r"C:\Program Files\Git\bin\bash.exe").exists()
    else shutil.which("bash") or "bash"
)


@pytest.fixture(autouse=True)
def _locks_in_tmp(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lock files go to a temp folder, not the developer's ~/.cache."""
    locks = tmp_path_factory.getbasetemp() / "locks"
    monkeypatch.setattr("brain_core.stores.vault._lock_dir", lambda: locks)


@pytest.fixture(autouse=True)
def _no_pypi(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test asks PyPI: every request it would make fails as offline. A test that wants an
    answer sets ``update.latest``, ``update.answers`` or ``update._get`` itself."""

    def offline(url: str, timeout: float, accept: str = "") -> None:
        raise urllib.error.URLError("no network in tests")

    monkeypatch.setattr("brain_core.update._get", offline)


@pytest.fixture(autouse=True)
def _no_real_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test reaches a real model through ``brain derive`` or ``brain dream``: `claude` may be
    on PATH. A test passes its own runner, or sets ``runner_for`` of the module itself."""
    for name in ("derive", "dream"):

        def refuse(agent: object, name: str = name) -> None:
            raise AssertionError(f"a test reached {name}.runner_for: pass run= or patch it")

        monkeypatch.setattr(f"brain_core.{name}.runner_for", refuse)


@pytest.fixture(autouse=True)
def _no_real_backup(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test reaches the real ``hindsight-admin``. `brain daily` runs it when it is on PATH:
    that starts the developer's own Hindsight database and writes a dump over the backup file
    of the test's date. A test of the backup sets its own stand-in for ``cron._admin``."""
    monkeypatch.setattr("brain_core.cron._admin", lambda: None)


@pytest.fixture(autouse=True)
def _no_real_journal_backup(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No test writes a journal backup into the developer's ~/Backups (M1c)."""
    # one folder per test: agents of one name in two tests are two workspaces, and the folder
    # a backup claims for its workspace refuses the other
    root = tmp_path_factory.mktemp("journal-backups")
    monkeypatch.setattr("brain_core.cron._journal_root", lambda agent: root / agent.name)


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    """A freshly-migrated Database in a tmp dir. Closes after each test."""
    with Database.connect(tmp_path / "brain.db") as database:
        migrate(database)
        yield database


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    """A fresh workspace dir (for capabilities that touch the filesystem)."""
    ws = tmp_path / "workspace"
    ws.mkdir()
    return ws
