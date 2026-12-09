"""brain update: the uv command built from uv's receipt. No test runs uv, ps or PyPI for real."""

from __future__ import annotations

import signal
import subprocess
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pytest
from typer.testing import CliRunner

from brain_core import __version__, self_update, update
from brain_core.cli.main import app

NEWER = "99.0.0"
PS = "Win32_Process" if sys.platform == "win32" else "ps -A"  # how the process list is read
REFRESH = ["--upgrade-package", "brain-core-mcp", "--refresh-package", "brain-core-mcp"]
PINNED = """[tool]
requirements = [{ name = "brain-core-mcp", extras = ["vectors"], specifier = "==0.20.0" }]
python = "3.14"
entrypoints = [
    { name = "brain", install-path = "/home/u/.local/bin/brain", from = "brain-core-mcp" },
    { name = "brain-core-mcp", install-path = "/home/u/.local/bin/brain-core-mcp" },
]
"""
UNPINNED_WITH = """[tool]
requirements = [
    { name = "brain-core-mcp" },
    { name = "anthropic", specifier = ">=1.0" },
]
"""
# the shapes uv 0.11 writes for a git, folder and editable install (taken from real installs)
REPO = "https://github.com/xy-claude/brain-core?rev=v0.20.0"
GIT = f"""[tool]
requirements = [{{ name = "brain-core-mcp", extras = ["vectors"], git = "{REPO}" }}]
python = "3.12"
"""
FOLDER = '[tool]\nrequirements = [{ name = "brain-core-mcp", directory = "/src/brain-core" }]\n'
EDITABLE = '[tool]\nrequirements = [{ name = "brain-core-mcp", editable = "/src/brain-core" }]\n'


class Fake:
    """Answers the commands a test expects, by a piece of the command line; refuses the rest."""

    def __init__(self, answers: dict[str, tuple[int, str, str]]) -> None:
        self.answers = answers
        self.calls: list[list[str]] = []

    def __call__(self, cmd: Sequence[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        self.calls.append(list(cmd))
        line = " ".join(cmd)
        for key, (rc, out, err) in self.answers.items():
            if key in line:
                return subprocess.CompletedProcess(list(cmd), rc, out, err)
        raise AssertionError(f"a command no test expects: {line}")


class Waits(list[float]):
    """Stands in for ``self_update.wait``: records each wait instead of sleeping."""

    def __call__(self, seconds: float) -> None:
        self.append(seconds)


def _no_wait(seconds: float) -> None:
    raise AssertionError(f"a {seconds} s wait no test expects")


@pytest.fixture(autouse=True)
def _nothing_outside(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BRAIN_EMBED_HOME", str(tmp_path / "embed"))  # never the shared worker
    monkeypatch.setattr(self_update, "run", Fake({}))
    monkeypatch.setattr(self_update, "wait", _no_wait)
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)  # never a real agent's update.json
    monkeypatch.chdir(tmp_path)


def tool(tmp_path: Path, receipt: str) -> tuple[Path, Path]:
    """A uv tool folder holding brain-core-mcp with this receipt: (tools, its env)."""
    env = tmp_path / "tools" / "brain-core-mcp"
    env.mkdir(parents=True)
    (env / "uv-receipt.toml").write_text(receipt)
    return tmp_path / "tools", env


def plan_for(
    tmp_path: Path,
    receipt: str = PINNED,
    latest: str | None = NEWER,
    procs: list[tuple[int, int, str]] | None = None,
) -> self_update.Plan:
    tools, env = tool(tmp_path, receipt)
    return self_update.plan(latest, tools, env, [] if procs is None else procs, 10)


def test_receipt_parsing(tmp_path: Path) -> None:
    _tools, env = tool(tmp_path, PINNED)
    r = self_update.read_receipt(env / "uv-receipt.toml")
    assert (r.main["extras"], r.main["specifier"], r.python) == (["vectors"], "==0.20.0", "3.14")
    assert r.brain == Path("/home/u/.local/bin/brain") and r.others == []
    assert self_update.requirement(r.main) == "brain-core-mcp[vectors]==0.20.0"
    (env / "uv-receipt.toml").write_text(UNPINNED_WITH)
    r = self_update.read_receipt(env / "uv-receipt.toml")
    assert (self_update.requirement(r.main), r.python, r.brain) == ("brain-core-mcp", None, None)
    assert [self_update.requirement(o) for o in r.others] == ["anthropic>=1.0"]
    for text, where in (
        (GIT, "git https://github.com/xy-claude/brain-core?rev=v0.20.0"),
        (FOLDER, "directory /src/brain-core"),
        (EDITABLE, "editable /src/brain-core"),
    ):
        (env / "uv-receipt.toml").write_text(text)
        assert self_update.source(self_update.read_receipt(env / "uv-receipt.toml").main) == where
    assert self_update.source(r.main) == ""


def test_a_pin_moves_and_extras_and_python_stay(tmp_path: Path) -> None:
    p = plan_for(tmp_path)
    assert p.refusal == "" and p.new == NEWER
    assert p.command == [
        "uv", "tool", "install", f"brain-core-mcp[vectors]=={NEWER}",
        "--python", "3.14", "--upgrade-package", "brain-core-mcp",
        "--refresh-package", "brain-core-mcp",
    ]  # fmt: skip
    assert "--force" not in p.command  # --force once dropped [vectors]: recall went to keywords
    assert p.restore == [
        "uv", "tool", "install", f"brain-core-mcp[vectors]=={__version__}", "--python", "3.14",
    ]  # fmt: skip
    assert p.checks == ("torch", "sentence_transformers", "numpy")
    assert p.brain == Path("/home/u/.local/bin/brain")


def test_no_pin_stays_unpinned_and_with_entries_are_kept(tmp_path: Path) -> None:
    p = plan_for(tmp_path, UNPINNED_WITH)
    assert p.command == [
        "uv", "tool", "install", "brain-core-mcp", "--with", "anthropic>=1.0",
        "--upgrade-package", "brain-core-mcp", "--refresh-package", "brain-core-mcp",
    ]  # fmt: skip
    assert p.checks == ()


def test_dry_run_prints_the_command_quoted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tools, env = tool(tmp_path, PINNED)
    ps = (
        f"  10     9 {env}/bin/python /home/u/.local/bin/brain update\n"
        "  21     1 /x/python /home/u/.local/bin/brain serve\n"
    )
    fake = Fake({"tool dir": (0, f"{tools}\n", ""), PS: (0, ps, "")})
    monkeypatch.setattr(self_update, "run", fake)
    monkeypatch.setattr(update, "answers", lambda timeout=5.0: (NEWER, NEWER))
    monkeypatch.setattr(sys, "prefix", str(env))
    r = CliRunner().invoke(app, ["update"])
    assert r.exit_code == 0, r.output
    command = ["uv", "tool", "install", f"brain-core-mcp[vectors]=={NEWER}", "--python", "3.14"]
    assert r.output.splitlines() == [
        f"brain-core {__version__} -> {NEWER} on PyPI",
        "installed as: brain-core-mcp[vectors]==0.20.0, Python 3.14",
        f"would run: {self_update.shown([*command, *REFRESH])}",
        f"then: check that `brain version` says {NEWER} and that torch, sentence_transformers, "
        "numpy import, and stop the embed worker",
        f"1 brain server(s) running (pid 21): each keeps {__version__} until Claude Code or the "
        "desktop app restarts",
        "dry run: nothing installed. Run `brain update --apply` to install.",
    ]
    assert not [c for c in fake.calls if "install" in c]
    if sys.platform != "win32":  # [vectors] is a glob to zsh unquoted
        assert f"would run: uv tool install 'brain-core-mcp[vectors]=={NEWER}'" in r.output


def test_refused_while_another_install_runs(tmp_path: Path) -> None:
    others = [
        (50, 1, "/home/u/.local/bin/uv tool install brain-core-mcp[vectors]==0.20.1"),
        (51, 1, "uv tool upgrade --all"),
        (
            53,
            1,
            "uv tool install --python 3.12 --force git+https://github.com/xy-claude/brain-core@v1",
        ),
        (52, 1, "/x/python /home/u/.local/bin/brain update --apply"),
    ]
    for proc in others:
        p = plan_for(tmp_path / str(proc[0]), procs=[proc])
        assert f"another install is running (pid {proc[0]}" in p.refusal
    # the shell that ran this very command names it too: that is not another install
    shell = "zsh -c brain update --apply | tee log"
    mine = [(9, 1, shell), (10, 9, "/x/python /x/brain update --apply"), (11, 9, shell)]
    harmless = [(60, 1, "uv tool install ruff"), (61, 1, "brain update")]
    assert plan_for(tmp_path / "own", procs=mine + harmless).refusal == ""  # 11: the fork for tee
    # a second run started from the same shell is another install all the same
    twice = [*mine, (12, 9, "/x/python /x/brain update --apply")]
    assert "another install is running (pid 12" in plan_for(tmp_path / "twice", procs=twice).refusal
    unread = self_update.plan(NEWER, *tool(tmp_path / "unread", PINNED), None, 10)
    assert "process list cannot be read" in unread.refusal


def test_refusals_change_nothing(tmp_path: Path) -> None:
    p = plan_for(tmp_path / "git", GIT)
    assert "installed from git https://github.com/xy-claude/brain-core?rev=v0.20.0" in p.refusal
    move = ["uv", "tool", "install", f"brain-core-mcp[vectors]=={NEWER}", "--python", "3.12"]
    move += ["--refresh-package", "brain-core-mcp"]  # a release minutes old is in no cache
    assert self_update.shown(move) in p.refusal  # quoted for the platform's own shell
    assert p.command == []
    assert "PyPI could not be asked" in plan_for(tmp_path / "offline", latest=None).refusal
    assert "PyPI could not be asked" in plan_for(tmp_path / "odd", latest="soon").refusal
    tools, _env = tool(tmp_path / "other", PINNED)
    elsewhere = self_update.plan(NEWER, tools, tmp_path / "venv", [], 10)
    assert "not from the uv tool install" in elsewhere.refusal
    assert "not a `uv tool` install" in self_update.plan(NEWER, None, tmp_path, [], 10).refusal


def test_a_release_the_index_does_not_list_yet_is_not_installed(tmp_path: Path) -> None:
    # PyPI's index lags a release by up to 10 minutes; uv would answer "no version of ..."
    tools, env = tool(tmp_path, PINNED)
    early = self_update.plan(NEWER, tools, env, [], 10, listed=__version__)
    assert early.command == [] and "run `brain update` again in a few minutes" in early.refusal
    assert f"lists {__version__} so far" in early.refusal
    assert self_update.plan(NEWER, tools, env, [], 10, listed=NEWER).command
    assert self_update.plan(NEWER, tools, env, [], 10, listed=None).command  # index not asked


def test_the_cli_plans_from_both_answers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tools, env = tool(tmp_path, PINNED)
    monkeypatch.setattr(
        self_update, "run", Fake({"tool dir": (0, f"{tools}\n", ""), PS: (0, "", "")})
    )
    monkeypatch.setattr(sys, "prefix", str(env))
    monkeypatch.setattr(update, "answers", lambda timeout=5.0: (NEWER, __version__))
    r = CliRunner().invoke(app, ["update"])  # a dry run asks once: no wait
    assert r.exit_code == 1 and "again in a few minutes" in r.output


def test_apply_asks_again_while_the_index_lags(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tools, env = tool(tmp_path, PINNED)
    fake = answers()
    fake.answers |= {"tool dir": (0, f"{tools}\n", ""), PS: (0, "", "")}
    monkeypatch.setattr(self_update, "run", fake)
    monkeypatch.setattr(sys, "prefix", str(env))
    asked = iter([(NEWER, __version__), (NEWER, __version__), (NEWER, NEWER)])
    monkeypatch.setattr(update, "answers", lambda timeout=5.0: next(asked))
    monkeypatch.setattr(self_update, "wait", waits := Waits())
    r = CliRunner().invoke(app, ["update", "--apply"])
    assert r.exit_code == 0, r.output
    assert waits == [self_update.LAG_WAIT] * 2 and f"installed brain-core {NEWER}" in r.output
    assert "asking again in 60 s (1 of 9)" in r.output


def test_apply_gives_up_when_the_index_keeps_lagging(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tools, env = tool(tmp_path, PINNED)
    fake = Fake({"tool dir": (0, f"{tools}\n", ""), PS: (0, "", "")})
    monkeypatch.setattr(self_update, "run", fake)
    monkeypatch.setattr(sys, "prefix", str(env))
    monkeypatch.setattr(update, "answers", lambda timeout=5.0: (NEWER, __version__))
    monkeypatch.setattr(self_update, "wait", waits := Waits())
    r = CliRunner().invoke(app, ["update", "--apply"])
    assert r.exit_code == 1 and "again in a few minutes" in r.output
    assert len(waits) == self_update.LAG_TRIES - 1
    assert not [c for c in fake.calls if c[:3] == ["uv", "tool", "install"]]


class Install:
    """uv tool install that cannot see the release ``lags`` times, then installs it; ``brain
    version`` says what was installed last."""

    def __init__(self, lags: int, pinned: bool = True) -> None:
        self.lags, self.pinned, self.installs, self.version = lags, pinned, 0, __version__

    def __call__(self, cmd: Sequence[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        if list(cmd[:3]) == ["uv", "tool", "install"]:
            self.installs += 1
            if self.installs > self.lags:
                self.version = NEWER
            elif self.pinned:  # wrapped as uv wraps it at the terminal's width
                err = (
                    "  x No solution found when resolving dependencies:\n  ╰─▶ Because there is"
                    f" no version of\n      brain-core-mcp[vectors]=={NEWER} and you require "
                    f"brain-core-mcp[vectors]=={NEWER}, we\n      can conclude that your "
                    "requirements are unsatisfiable.\n"
                )
                return subprocess.CompletedProcess(list(cmd), 1, "", err)
            return subprocess.CompletedProcess(list(cmd), 0, "", "")
        if cmd[-1] == "version":
            return subprocess.CompletedProcess(list(cmd), 0, f"{self.version}\n", "")
        return subprocess.CompletedProcess(list(cmd), 0, "", "")  # the import check


@pytest.mark.parametrize("pinned", [True, False])
def test_apply_installs_again_while_uv_cannot_see_the_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pinned: bool
) -> None:
    # pinned: uv fails with "no version of"; unpinned: uv keeps the old version and exits 0
    monkeypatch.setattr(self_update, "run", fake := Install(lags=2, pinned=pinned))
    monkeypatch.setattr(self_update, "wait", waits := Waits())
    lines, ok = self_update.apply(plan_for(tmp_path, PINNED if pinned else UNPINNED_WITH))
    assert ok, lines
    assert fake.installs == 3 and waits == [self_update.LAG_WAIT] * 2


def test_the_waits_before_and_during_the_install_share_one_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tools, env = tool(tmp_path, PINNED)
    install, rest = Install(lags=99), Fake({"tool dir": (0, f"{tools}\n", ""), PS: (0, "", "")})

    def run(cmd: Sequence[str], **kw: object) -> subprocess.CompletedProcess[str]:
        return (install if list(cmd[:3]) == ["uv", "tool", "install"] else rest)(cmd, **kw)

    monkeypatch.setattr(self_update, "run", run)
    monkeypatch.setattr(sys, "prefix", str(env))
    asked = iter([(NEWER, __version__)] * 3 + [(NEWER, NEWER)] * 99)  # listed at the 4th ask
    monkeypatch.setattr(update, "answers", lambda timeout=5.0: next(asked))
    monkeypatch.setattr(self_update, "wait", waits := Waits())
    r = CliRunner().invoke(app, ["update", "--apply"])
    assert r.exit_code == 1 and "ERROR: the install exited 1" in r.output
    assert len(waits) == self_update.LAG_TRIES - 1  # ten minutes in all, not ten and ten
    assert install.installs == self_update.LAG_TRIES - 3


def test_apply_stops_retrying_after_lag_tries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(self_update, "run", fake := Install(lags=99))
    monkeypatch.setattr(self_update, "wait", waits := Waits())
    lines, ok = self_update.apply(plan_for(tmp_path))
    assert not ok and lines[0] == "ERROR: the install exited 1"
    assert fake.installs == self_update.LAG_TRIES and len(waits) == self_update.LAG_TRIES - 1


def test_update_saves_what_pypi_said_for_the_agent_here(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tools, env = tool(tmp_path, PINNED)
    monkeypatch.setattr(
        self_update, "run", Fake({"tool dir": (0, f"{tools}\n", ""), PS: (0, "", "")})
    )
    monkeypatch.setattr(sys, "prefix", str(env))
    monkeypatch.setattr(update, "answers", lambda timeout=5.0: (NEWER, NEWER))
    project = tmp_path / "project"
    (project / "brain" / "data").mkdir(parents=True)
    (project / "brain" / "brain.yaml").write_text("name: T\n")
    monkeypatch.chdir(project)
    r = CliRunner().invoke(app, ["update"])  # a dry run asks PyPI too: the page learns it
    assert r.exit_code == 0, r.output
    assert update.remembered(project / "brain" / "data") == (NEWER, date.today().isoformat())


def test_up_to_date_installs_nothing(tmp_path: Path) -> None:
    p = plan_for(tmp_path, latest=__version__)
    assert (p.refusal, p.command) == ("", [])
    assert p.lines == [f"brain-core {__version__} is the newest on PyPI: nothing to install"]


def answers(imports: tuple[int, str, str] = (0, "", "")) -> Fake:
    return Fake({
        "tool install": (0, "", ""),
        "brain version": (0, f"{NEWER}\n", ""),
        "-c import": imports,
    })  # fmt: skip


def test_apply_checks_version_and_imports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = answers()
    monkeypatch.setattr(self_update, "run", fake)
    p = plan_for(tmp_path)
    lines, ok = self_update.apply(p)
    assert ok, lines
    assert [c[:3] for c in fake.calls] == [
        ["uv", "tool", "install"],
        [str(Path("/home/u/.local/bin/brain")), "version"],
        [str(p.python), "-c", "import torch, sentence_transformers, numpy"],
    ]  # fmt: skip
    assert p.python is not None and p.python.parent.parent == tmp_path / "tools/brain-core-mcp"
    assert lines == [
        f"installed brain-core {NEWER} (torch, sentence_transformers, numpy import)",
        "embed worker: not running",
        f"Restart Claude Code and the Claude desktop app: until then they run {__version__}.",
    ]


def test_import_check_failing_says_how_to_go_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tools, env = tool(tmp_path, PINNED)
    fake = Fake({
        "tool dir": (0, f"{tools}\n", ""),
        PS: (0, "", ""),
        "tool install": (0, "", ""),
        "brain version": (0, f"{NEWER}\n", ""),
        "-c import": (1, "", "Traceback ...\nModuleNotFoundError: No module named 'torch'\n"),
    })  # fmt: skip
    monkeypatch.setattr(self_update, "run", fake)
    monkeypatch.setattr(update, "answers", lambda timeout=5.0: (NEWER, NEWER))
    monkeypatch.setattr(sys, "prefix", str(env))
    r = CliRunner().invoke(app, ["update", "--apply"])
    assert r.exit_code == 1
    assert (
        "ERROR: torch, sentence_transformers, numpy do not all import: "
        "ModuleNotFoundError: No module named 'torch'"
    ) in r.output
    back = ["uv", "tool", "install", f"brain-core-mcp[vectors]=={__version__}", "--python", "3.14"]
    assert f"to go back to {__version__}: {self_update.shown(back)}" in r.output
    installs = [c for c in fake.calls if c[:3] == ["uv", "tool", "install"]]
    assert len(installs) == 1 and "--force" not in installs[0]


def test_a_failed_install_checks_nothing_more(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = Fake({"tool install": (2, "", "")})
    monkeypatch.setattr(self_update, "run", fake)
    lines, ok = self_update.apply(plan_for(tmp_path))
    assert not ok and lines[0] == "ERROR: the install exited 2" and len(fake.calls) == 1
    fake = answers()
    # a version that is neither: no lag to wait out (still the old one is, below)
    fake.answers["brain version"] = (0, "0.0.1\n", "")
    monkeypatch.setattr(self_update, "run", fake)
    lines, ok = self_update.apply(plan_for(tmp_path / "old"))
    assert not ok and lines[0] == f"ERROR: `brain version` says 0.0.1, not {NEWER}"


@pytest.mark.skipif(sys.platform == "win32", reason="the embed worker needs Unix sockets")
def test_stop_worker_stops_the_lock_holder(tmp_path: Path) -> None:
    from brain_core.embed import home

    assert self_update.stop_worker() == "not running"  # no lock file
    home().mkdir(parents=True)
    lock = home() / "embed.lock"
    lock.write_text("1")  # a lock file no worker holds: pid 1 is never signalled
    assert self_update.stop_worker() == "not running"
    holder = subprocess.Popen(  # stands in for the worker: holds the lock, its pid inside
        [
            sys.executable, "-c",
            "import fcntl, os, sys, time\n"
            "f = open(sys.argv[1], 'a+'); fcntl.flock(f, fcntl.LOCK_EX)\n"
            "f.truncate(0); f.write(str(os.getpid())); f.flush()\n"
            "print('ready', flush=True); time.sleep(60)",
            str(lock),
        ],
        stdout=subprocess.PIPE, text=True,
    )  # fmt: skip
    try:
        assert holder.stdout is not None and holder.stdout.readline().strip() == "ready"
        said = self_update.stop_worker()
        assert said.startswith(f"stopped (pid {holder.pid})")
        assert holder.wait(timeout=10) == -signal.SIGTERM
    finally:
        holder.kill()
