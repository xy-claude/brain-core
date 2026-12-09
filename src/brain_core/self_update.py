"""``brain update``: move the uv tool install of brain-core to the newest release on PyPI, the
way it was installed. A person runs it; nothing installs by itself (update.py only tells).

What it keeps from ``uv-receipt.toml``: the extras (``--force`` once dropped ``[vectors]``, and
every recall fell back to keywords), what was installed with it (``--with``), the Python, and a
pin, moved to the new version (``uv tool upgrade`` leaves a pin where it is). It never passes
``--force``: a changed requirement replaces the package in place, and ``--upgrade-package``
lets only brain-core move, so torch stays. ``--refresh-package`` says outright what
``--upgrade-package`` already implies (uv 0.11: both revalidate uv's cached copy of the index):
without either, uv trusts that copy as long as the index's ``max-age=600`` allows, and a release
minutes old is not in it. The git/folder line has no ``--upgrade-package``, so there the flag
does the work. The restore line goes without it: the version it puts back is in the cached copy
already, so it works offline.

Prior art: ``uv self update --dry-run`` and ``gh extension upgrade --dry-run`` show before
they act; ``claude update`` leaves an install it did not make to what made it; ``pipx
upgrade`` keeps the spec, extras and Python an app was installed with.
"""

from __future__ import annotations

import contextlib
import os
import re
import shlex
import signal
import subprocess
import sys
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from brain_core import __version__, update
from brain_core.embed import home

PACKAGE = "brain-core-mcp"
# what an extra must import for its feature to work
CHECKS = {"vectors": ("torch", "sentence_transformers", "numpy"), "api": ("anthropic",)}
_SOURCES = (
    "git",
    "url",
    "path",
    "directory",
    "editable",
)  # uv-receipt.toml keys of a non-PyPI source
_UV_TOOL = re.compile(r"\buv(?:\.exe)?\"?\s+tool\s+(?:install|upgrade)\b")
_UPDATE = re.compile(r"\bbrain(?:-core-mcp)?(?:\.exe)?\"?\s+update\b.*\s--apply\b")
_SERVE = re.compile(r"\bbrain(?:-core-mcp)?(?:\.exe)?\"?\s+serve\b")

run = subprocess.run  # every outside command goes through here; the tests replace it
wait = time.sleep  # every wait for PyPI goes through here; the tests replace it
# PyPI serves its index copies with max-age=600: ten asks a minute apart outlast a release's lag
LAG_WAIT, LAG_TRIES = 60, 10


@dataclass
class Receipt:
    main: dict[str, Any]  # the brain-core-mcp requirement
    others: list[dict[str, Any]]  # installed with it (--with)
    python: str | None
    brain: Path | None  # the `brain` command it put on PATH


@dataclass
class Plan:
    old: str
    new: str = ""
    refusal: str = ""
    lines: list[str] = field(default_factory=list)  # what a dry run prints
    command: list[str] = field(default_factory=list)  # empty: nothing to install
    restore: list[str] = field(default_factory=list)
    checks: tuple[str, ...] = ()
    python: Path | None = None  # the tool's own interpreter
    brain: Path | None = None
    lagging: bool = False  # refused only because the index uv installs from lags the release
    waited: int = 0  # LAG_WAITs spent before the plan: the install gets the rest of LAG_TRIES
    seen: str = ""  # the newest version PyPI's answers named, '' when it could not be asked


def read_receipt(path: Path) -> Receipt:
    tool = tomllib.loads(path.read_text(encoding="utf-8"))["tool"]
    reqs = tool["requirements"]
    main = next((r for r in reqs if r["name"] == PACKAGE), None)
    if main is None:
        raise ValueError(f"no {PACKAGE} requirement")
    brain = next(
        (e["install-path"] for e in tool.get("entrypoints", []) if e["name"] == "brain"), None
    )
    return Receipt(
        main, [r for r in reqs if r is not main], tool.get("python"), Path(brain) if brain else None
    )


def source(req: dict[str, Any]) -> str:
    """'' for a PyPI requirement, else where it installs from: 'git file:///…?rev=v1'."""
    key = next((k for k in _SOURCES if k in req), "")
    return f"{key} {req[key]}" if key else ""


def requirement(req: dict[str, Any], specifier: str | None = None) -> str:
    """A PyPI requirement as uv takes it: 'brain-core-mcp[vectors]==0.20.1'."""
    extras = f"[{','.join(req['extras'])}]" if req.get("extras") else ""
    return (
        str(req["name"])
        + extras
        + str(req.get("specifier", "") if specifier is None else specifier)
    )


def shown(command: list[str]) -> str:
    """A command as the user would type it: [vectors] is a glob to zsh unless quoted."""
    return subprocess.list2cmdline(command) if sys.platform == "win32" else shlex.join(command)


def tool_dir() -> Path | None:
    """Where ``uv tool`` keeps its tools (``uv tool dir``), or None without uv on PATH."""
    try:
        r = run(
            ["uv", "tool", "dir"],
            capture_output=True,
            text=True,
            timeout=30,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None


def processes() -> list[tuple[int, int, str]] | None:
    """Every process as (pid, parent pid, command line); None when the list cannot be read."""
    if sys.platform == "win32":
        each = '"$($_.ProcessId) $($_.ParentProcessId) $($_.CommandLine)"'
        cmd = [
            "powershell",
            "-NoProfile",
            "-Command",
            f"Get-CimInstance Win32_Process | ForEach-Object {{ {each} }}",
        ]
    else:
        cmd = ["ps", "-A", "-ww", "-o", "pid=,ppid=,command="]
    try:
        r = run(cmd, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode:
        return None
    rows = []
    for line in r.stdout.splitlines():
        pid, ppid, command = [*line.strip().split(None, 2), "", ""][:3]
        if pid.isdigit() and ppid.isdigit():
            rows.append((int(pid), int(ppid), command))
    return rows


def _ancestry(procs: list[tuple[int, int, str]], me: int) -> set[int]:
    """This process and those above it: the shell that ran `brain update --apply` names it too."""
    parent = {pid: ppid for pid, ppid, _ in procs}
    own = {me}
    while (me := parent.get(me, 0)) and me not in own:
        own.add(me)
    return own


def plan(
    latest: str | None,
    tools: Path | None,
    prefix: Path,
    procs: list[tuple[int, int, str]] | None,
    me: int,
    listed: str | None = None,
) -> Plan:
    """What `brain update` would do on this machine, from what it read there. Never installs.
    ``listed`` is the newest version PyPI's simple index lists, None when it was not asked."""
    p = Plan(old=__version__)

    def refuse(why: str) -> Plan:
        p.refusal = why
        return p

    if tools is None or not (receipt := tools / PACKAGE / "uv-receipt.toml").is_file():
        return refuse(
            "brain-core is not a `uv tool` install here (or uv is not on PATH): update it the way "
            "it was installed"
        )
    env = tools / PACKAGE
    if prefix.resolve() != env.resolve():
        return refuse(
            f"this `brain` runs from {prefix}, not from the uv tool install at {env}: run the "
            "`brain` on PATH, or update this copy the way it was installed"
        )
    try:
        r = read_receipt(receipt)
    except (OSError, ValueError, KeyError, StopIteration, tomllib.TOMLDecodeError) as e:
        return refuse(f"cannot read {receipt}: {e}")
    if procs is None:
        return refuse("the process list cannot be read, so another install cannot be ruled out")
    own = _ancestry(procs, me)
    text = {pid: cmd for pid, _ppid, cmd in procs}
    for pid, ppid, cmd in procs:
        if ppid in own and cmd == text.get(ppid):
            continue  # our own shell forked for a pipeline: it carries its text until it execs
        # "brain-core", not the package name: the installers install from git+…/brain-core@REF
        installing = _UV_TOOL.search(cmd) and ("brain-core" in cmd or "--all" in cmd)
        if pid not in own and (installing or _UPDATE.search(cmd)):
            return refuse(f"another install is running (pid {pid}: {cmd[:160]}): let it finish")
    if not latest or not update._key(latest):
        return refuse("PyPI could not be asked for the newest version; nothing was installed")
    python = ["--python", r.python] if r.python else []
    with_ = [x for o in r.others if not source(o) for x in ("--with", requirement(o))]
    where = source(r.main) or next((source(o) for o in r.others if source(o)), "")
    if where:
        move = ["uv", "tool", "install", requirement(r.main, f"=={latest}"), *with_, *python]
        move += ["--refresh-package", PACKAGE]
        return refuse(
            f"brain-core is installed from {where}, and `brain update` moves PyPI installs only. "
            f"To move to the {latest} release on PyPI: {shown(move)}"
        )
    if update._key(latest) <= update._key(p.old):
        p.lines = [f"brain-core {p.old} is the newest on PyPI: nothing to install"]
        return p
    if listed is not None and update._key(listed) < update._key(latest):
        # uv installs from the index: it would answer "no version of brain-core-mcp==<latest>"
        p.lagging = True
        return refuse(
            f"brain-core {latest} is on PyPI, but the package index uv installs from lists "
            f"{listed} so far (PyPI's copies lag a release by some minutes): nothing was "
            "installed; run `brain update` again in a few minutes"
        )
    # a pin moves to the new version; no pin, or a range, stays as written
    pinned = r.main.get("specifier", "").startswith("==")
    p.new = latest
    p.command = [
        "uv", "tool", "install", requirement(r.main, f"=={latest}" if pinned else None),
        *with_, *python, "--upgrade-package", PACKAGE, "--refresh-package", PACKAGE,
    ]  # fmt: skip
    p.restore = ["uv", "tool", "install", requirement(r.main, f"=={p.old}"), *with_, *python]
    p.checks = tuple(m for x in r.main.get("extras", []) for m in CHECKS.get(x, ()))
    win = sys.platform == "win32"
    p.python = env / ("Scripts/python.exe" if win else "bin/python")
    p.brain = r.brain or env / ("Scripts/brain.exe" if win else "bin/brain")
    servers = [pid for pid, _ppid, cmd in procs if pid not in own and _SERVE.search(cmd)]
    after = f"check that `brain version` says {latest}"
    if p.checks:
        after += f" and that {', '.join(p.checks)} import"
    p.lines = [
        f"brain-core {p.old} -> {latest} on PyPI",
        f"installed as: {requirement(r.main)}"
        + "".join(f", with {requirement(o)}" for o in r.others)
        + (f", Python {r.python}" if r.python else ""),
        f"would run: {shown(p.command)}",
        f"then: {after}, and stop the embed worker",
    ]
    if servers:
        # shortcut: on Windows a launcher and its python can both match, so a server may count twice
        p.lines.append(
            f"{len(servers)} brain server(s) running (pid {', '.join(map(str, servers))}): "
            f"each keeps {p.old} until Claude Code or the desktop app restarts"
        )
    return p


def plan_here(retry: bool = False) -> Plan:
    """``plan`` from this machine: uv, the process list and PyPI asked now. With ``retry``, a
    release the index uv installs from does not list yet is asked about again, a minute apart,
    up to LAG_TRIES times in all: ``apply`` gets what is left of them."""
    for attempt in range(1, LAG_TRIES + 1):
        summary, listed = update.answers()
        newest = update.newest(summary, listed)
        p = plan(newest, tool_dir(), Path(sys.prefix), processes(), os.getpid(), listed)
        p.waited, p.seen = attempt - 1, newest or ""
        if not (retry and p.lagging) or attempt == LAG_TRIES:
            return p
        _wait_for(f"the index uv installs from to list brain-core {newest}", attempt)
    raise AssertionError("unreachable: the last attempt returns")


def _wait_for(what: str, attempt: int) -> None:
    print(
        f"waiting for {what} (PyPI's copies lag a release by some minutes): asking again in "
        f"{LAG_WAIT} s ({attempt} of {LAG_TRIES - 1})",
        file=sys.stderr,
        flush=True,
    )
    wait(LAG_WAIT)


def _unlisted(err: str, version: str) -> bool:
    """uv's answer for a release its copy of the index does not list yet; uv wraps the text."""
    pattern = rf"no version of {PACKAGE}(?:\[[^\]]*\])?=={re.escape(version)}(?![\w.])"
    return re.search(pattern, " ".join(err.split())) is not None


def _install(p: Plan) -> tuple[str, bool]:
    """Run the install and read the version it left: what went wrong, if anything, and whether
    that was uv not seeing the release yet (pinned: "no version of"; unpinned: the old one)."""
    # uv writes UTF-8 (╰─▶) to a pipe: the locale's codec could fail on it on Windows
    done = run(
        p.command,
        stdin=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    sys.stderr.write(done.stderr or "")  # uv's own report, printed once it is done
    if done.returncode:
        return f"the install exited {done.returncode}", _unlisted(done.stderr or "", p.new)
    said = run([str(p.brain), "version"], capture_output=True, text=True, timeout=120)
    if (got := said.stdout.strip()) != p.new:
        # shortcut: a version range that excludes the new release also keeps the old one and
        # waits out LAG_TRIES before it fails; tell the two apart if such ranges show up
        return f"`brain version` says {got or 'nothing'}, not {p.new}", got == p.old
    return "", False


def apply(p: Plan) -> tuple[list[str], bool]:
    """Install, then check the result from outside this process (it still runs the old code).
    While uv cannot see the release yet, install again a minute apart, up to LAG_TRIES times
    counted with the waits ``plan_here`` spent. Lines to print and whether everything held."""
    # shortcut: on Windows uv must replace a brain.exe that may be running; not witnessed there
    why = ""
    try:
        for attempt in range(p.waited + 1, LAG_TRIES + 1):
            why, lagging = _install(p)
            if not lagging or attempt == LAG_TRIES:
                break
            _wait_for(f"uv to see brain-core {p.new}", attempt)
        if not why and p.checks:
            imports = "import " + ", ".join(p.checks)
            # torch takes seconds to import cold
            found = run([str(p.python), "-c", imports], capture_output=True, text=True, timeout=600)
            if found.returncode:
                err = (found.stderr.strip().splitlines() or ["no error text"])[-1]
                why = f"{', '.join(p.checks)} do not all import: {err}"
    except (OSError, subprocess.SubprocessError) as e:
        why = f"{type(e).__name__}: {e}"
    # also after a failure: a worker that started mid-install runs broken code until it stops
    worker = f"embed worker: {stop_worker()}"
    if why:
        return [f"ERROR: {why}", worker, f"to go back to {p.old}: {shown(p.restore)}"], False
    checked = f" ({', '.join(p.checks)} import)" if p.checks else ""
    return [
        f"installed brain-core {p.new}{checked}",
        worker,
        f"Restart Claude Code and the Claude desktop app: until then they run {p.old}.",
    ], True


def stop_worker() -> str:
    """Stop the shared embed worker, so that the next vector starts one on the new code."""
    lock = home() / "embed.lock"
    if sys.platform == "win32" or not lock.exists():
        return "not running"  # it needs Unix sockets; on Windows none starts
    import fcntl

    with lock.open("a+") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:  # held: a worker is up, and the pid in the file is its own
            f.seek(0)
            pid = f.read().strip()
            if not pid.isdigit():
                return "running, pid unreadable: it stops by itself when idle"
            with contextlib.suppress(ProcessLookupError):
                os.kill(int(pid), signal.SIGTERM)
            return f"stopped (pid {pid}); the next recall starts it on the new code"
        fcntl.flock(f, fcntl.LOCK_UN)
    return "not running"
