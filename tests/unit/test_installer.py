"""The one-line installers: install.sh runs on stubs in a temp HOME, install.ps1 is only parsed."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import BASH

ROOT = Path(__file__).resolve().parents[2]
AGENTS_MD = ROOT / "src" / "brain_core" / "templates" / "agent" / "AGENTS.md"


def test_install_sh_parses_and_refuses_without_agent(tmp_path: Path) -> None:
    script = ROOT / "install.sh"
    assert subprocess.run([BASH, "-n", str(script)]).returncode == 0
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}  # never the real home, even here
    r = subprocess.run([BASH, str(script)], env=env, capture_output=True, text=True)
    assert r.returncode == 2 and "usage:" in r.stderr
    if shutil.which("shellcheck"):
        assert subprocess.run(["shellcheck", "-S", "warning", str(script)]).returncode == 0


@pytest.mark.skipif(sys.platform == "win32", reason="install.sh is the macOS and Linux installer")
def test_install_sh_accepts_the_removed_hindsight_flags_and_ignores_them(tmp_path: Path) -> None:
    bin_dir = tmp_path / ".local" / "bin"  # first on PATH: every tool the script runs is a recorder
    bin_dir.mkdir(parents=True)
    for name in ("uv", "node", "claude", "brain"):
        (bin_dir / name).write_text('#!/bin/sh\necho "$(basename "$0") $*" >> "$HOME/calls"\n')
    (bin_dir / "uname").write_text("#!/bin/sh\necho Linux\n")  # the Linux path needs no Homebrew
    for stub in bin_dir.iterdir():
        stub.chmod(0o755)
    calls = tmp_path / "calls"
    removed = ("--hindsight", "--dashboard", "--provider", "--api-key-env")
    args = ("--lite", "--hindsight", "--dashboard", "--provider", "openai", "--api-key-env", "K")
    r = subprocess.run(
        [BASH, str(ROOT / "install.sh"), "--agent", "Atlas", *args],
        env={"HOME": str(tmp_path), "PATH": f"{bin_dir}:/usr/bin:/bin"},
        capture_output=True,
        text=True,
    )
    said = calls.read_text()
    assert r.returncode == 0, r.stderr
    for flag in removed:
        assert f"{flag} was removed in 0.23.0 and is ignored" in r.stderr, flag
    assert "hindsight" not in said.lower() and "brain init Atlas" in said and "cron install" in said
    assert "Search by words and search keys" in r.stdout


@pytest.mark.skipif(sys.platform == "win32", reason="install.sh is the macOS and Linux installer")
def test_install_sh_vectors_go_on_a_fresh_install_and_are_only_shown_for_what_exists(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / ".local" / "bin"
    bin_dir.mkdir(parents=True)
    for name in ("node", "claude"):
        (bin_dir / name).write_text('#!/bin/sh\necho "$(basename "$0") $*" >> "$HOME/calls"\n')
    (bin_dir / "uname").write_text("#!/bin/sh\necho Linux\n")
    # brain, once uv installs it: init writes a brain.yaml as the template does
    brain = (
        '#!/bin/sh\necho "brain $*" >> "$HOME/calls"\n'
        'if [ "$1" = init ]; then mkdir -p "$4/brain"; printf "stores:\\n  vault: ./vault\\n"'
        ' > "$4/brain/brain.yaml"; fi\n'
    )
    (tmp_path / "brain.stub").write_text(brain)
    (bin_dir / "uv").write_text(
        '#!/bin/sh\necho "uv $*" >> "$HOME/calls"\n'
        'case "$*" in\n'
        '  "tool list --show-extras") printf "%s\\n" "${UV_LIST:-}";;\n'
        '  "tool dir") echo "$HOME/uvtools";;\n'
        '  "tool install "*) cp "$HOME/brain.stub" "$HOME/.local/bin/brain";'
        ' chmod +x "$HOME/.local/bin/brain";;\n'
        "esac\n"
    )
    py = tmp_path / "uvtools" / "brain-core-mcp" / "bin" / "python"
    py.parent.mkdir(parents=True)
    py.write_text('#!/bin/sh\nexit "${NO_IMPORT:-0}"\n')  # the tool's Python: the import check
    for stub in (*bin_dir.iterdir(), py):
        stub.chmod(0o755)
    calls, cfg = tmp_path / "calls", tmp_path / "Agents" / "Atlas" / "brain" / "brain.yaml"
    vectors = "  vectors: {model: Qwen/Qwen3-Embedding-0.6B}"

    def run(*args: str, **env: str) -> tuple[subprocess.CompletedProcess[str], str]:
        calls.unlink(missing_ok=True)
        r = subprocess.run(
            [BASH, str(ROOT / "install.sh"), "--agent", "Atlas", *args],
            env={"HOME": str(tmp_path), "PATH": f"{bin_dir}:/usr/bin:/bin", **env},
            capture_output=True,
            text=True,
        )
        assert r.returncode == 0, r.stderr
        return r, calls.read_text() if calls.exists() else ""

    def fresh() -> None:
        (bin_dir / "brain").unlink(missing_ok=True)
        shutil.rmtree(tmp_path / "Agents", ignore_errors=True)

    fresh()
    r, said = run("--vectors")  # a fresh install with a new agent: the extra and the line
    assert "uv tool install --python 3.12 --refresh brain-core-mcp[vectors]" in said
    assert cfg.read_text().splitlines()[:2] == [
        "stores:",
        vectors + "  # local search by meaning (install.sh --vectors)",
    ]
    assert "brain index" in said and "Local vectors (search by meaning)" in r.stdout
    fresh()
    r, said = run("--vectors", NO_IMPORT="1")  # the libraries do not import: no line
    assert "not turned on" in r.stdout and "vectors:" not in cfg.read_text()
    assert "brain index" not in said
    before = cfg.read_text()
    r, said = run("--vectors")  # brain-core already installed without the extra: shown, not run
    assert "installed without local vectors" in r.stdout and "uv tool install" not in said
    assert cfg.read_text() == before and "brain index" not in said
    has = "brain-core-mcp v0.22.2 [extras: vectors] [CPython 3.12.13]"
    r, said = run("--vectors", UV_LIST=has)  # an existing agent: the line is shown, not written
    assert "add this line under stores:" in r.stdout and cfg.read_text() == before
    _, said = run("--ref", "v9.9.9", UV_LIST=has)  # a --ref reinstall keeps the extra it had
    assert "brain-core-mcp[vectors] @ git+https://github.com/xy-claude/brain-core@v9.9.9" in said


@pytest.mark.skipif(sys.platform == "win32", reason="install.sh is the macOS and Linux installer")
def test_a_second_install_sh_run_updates_brain_core_the_way_brain_update_does(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / ".local" / "bin"
    bin_dir.mkdir(parents=True)
    for name in ("uv", "node", "claude"):
        (bin_dir / name).write_text('#!/bin/sh\necho "$(basename "$0") $*" >> "$HOME/calls"\n')
    # a brain already installed: HAS_UPDATE=2 is one older than 0.21.0, APPLY=1 a refusal
    (bin_dir / "brain").write_text(
        '#!/bin/sh\necho "brain $*" >> "$HOME/calls"\n'
        'case "$1 $2" in\n'
        '  "update --help") exit "${HAS_UPDATE:-0}";;\n'
        '  "update --apply") [ "${APPLY:-0}" = 0 ] || echo "refused: another install" >&2;'
        ' exit "${APPLY:-0}";;\n'
        "esac\n"
    )
    (bin_dir / "uname").write_text("#!/bin/sh\necho Linux\n")
    for stub in bin_dir.iterdir():
        stub.chmod(0o755)
    calls = tmp_path / "calls"

    def rerun(**env: str) -> tuple[subprocess.CompletedProcess[str], str]:
        calls.unlink(missing_ok=True)
        r = subprocess.run(
            [BASH, str(ROOT / "install.sh"), "--agent", "Atlas", "--lite"],
            env={"HOME": str(tmp_path), "PATH": f"{bin_dir}:/usr/bin:/bin", **env},
            capture_output=True,
            text=True,
        )
        return r, calls.read_text() if calls.exists() else ""

    r, said = rerun()
    assert r.returncode == 0, r.stderr
    assert "brain update --apply" in said and "uv tool upgrade" not in said
    r, said = rerun(APPLY="1")  # refused or failed: the rest of the install still runs
    assert r.returncode == 0 and "refused: another install" in r.stderr
    assert "brain-core left as it is" in r.stdout and "cron install" in said
    r, said = rerun(HAS_UPDATE="2")  # no `brain update` yet: uv's own upgrade, cache kept
    assert "uv tool upgrade brain-core-mcp" in said and "brain update --apply" not in said


@pytest.mark.skipif(sys.platform == "win32", reason="install.sh is the macOS and Linux installer")
def test_install_sh_for_connects_other_harnesses_and_keeps_an_entry_that_is_there(
    tmp_path: Path,
) -> None:
    bin_dir = tmp_path / ".local" / "bin"
    bin_dir.mkdir(parents=True)
    record = '#!/bin/sh\necho "$(basename "$0") $*" >> "$HOME/calls"\n'
    for name in ("uv", "node", "npm"):
        (bin_dir / name).write_text(record)
    (bin_dir / "brain").write_text(record + '[ "$1" != init ] || mkdir -p "$4"\n')
    (bin_dir / "uname").write_text("#!/bin/sh\necho Linux\n")
    (bin_dir / "curl").write_text(f'#!/bin/sh\ncat "{AGENTS_MD}"\n')  # what GitHub would send
    # add-mcp: Windsurf already has another agent's brain, no harness is called nope
    (bin_dir / "npx").write_text(
        record + 'case "$*" in\n'
        '  *" list -g -a windsurf") echo "  - brain (/x/brain serve /other/agent)";;\n'
        '  *"-a nope") echo "Unknown agent"; exit 1;;\n'
        "esac\n"
    )
    for stub in bin_dir.iterdir():
        stub.chmod(0o755)
    calls, agent = tmp_path / "calls", tmp_path / "Agents" / "Atlas"

    def run(names: str) -> tuple[subprocess.CompletedProcess[str], list[str]]:
        calls.unlink(missing_ok=True)
        r = subprocess.run(
            [BASH, str(ROOT / "install.sh"), "--agent", "Atlas", "--user", "Alex", "--for", names],
            env={"HOME": str(tmp_path), "PATH": f"{bin_dir}:/usr/bin:/bin"},
            capture_output=True,
            text=True,
        )
        return r, calls.read_text().splitlines()

    r, said = run("codex, gemini,antigravity,windsurf,nope")
    assert r.returncode == 0, r.stderr
    adds = [ln for ln in said if ln.startswith("npx") and " list " not in ln]
    entry = f"{bin_dir}/brain --args serve --args {agent} -n brain -y"
    assert [ln.split(" ", 3)[3] for ln in adds] == [
        f"{entry} -a codex",  # one call each: mixed, add-mcp writes them all for the whole user
        f"{entry} -a gemini",
        f"{entry} -g -a antigravity",
        f"{entry} -a nope",
    ]
    assert "windsurf: left alone, it already has a brain server: /x/brain serve" in r.stdout
    assert "NOT connected: nope" in r.stdout and "in: codex gemini antigravity." in r.stdout
    assert not [ln for ln in said if ln.startswith("npm")], "Claude Code was not asked for"
    rules = (agent / "AGENTS.md").read_text()
    assert "You are **Atlas**, working for Alex." in rules and "$" not in rules
    assert (agent / "GEMINI.md").read_text() == "@./AGENTS.md\n"
    (agent / "AGENTS.md").write_text("my own rules\n")
    r, said = run("claude-code,codex")  # Claude Code asked for, and a file of the user's own
    # the installer also looks in /opt/homebrew/bin, where a developer's Mac has the real one
    assert "claude present" in r.stdout or "npm install -g @anthropic-ai/claude-code" in said
    assert (agent / "AGENTS.md").read_text() == "my own rules\n"
    assert "AGENTS.md is yours" in r.stdout
    r, _ = run("nope")  # nothing connected is not a success
    assert r.returncode == 1 and "no harness was connected" in r.stdout


def test_both_installers_know_the_same_harnesses_and_add_mcp() -> None:
    sh, ps1 = ((ROOT / f).read_text() for f in ("install.sh", "install.ps1"))
    sh_user = re.search(r'case "\$h" in ([a-z|-]+)\) SCOPE="-g"', sh)
    ps_user = re.search(r'\$h -in (.+)\) \{ \$scope = @\("-g"\)', ps1)
    assert sh_user and ps_user
    assert sh_user[1].split("|") == re.findall(r'"([a-z-]+)"', ps_user[1])
    assert len(set(re.findall(r"add-mcp@([\d.]+)", sh + ps1))) == 1
    rules = AGENTS_MD.relative_to(ROOT).as_posix()  # fetched from main by this path
    assert rules in sh and rules in ps1
    # the README marks with ¹ the harnesses that hold one agent for the whole user account
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    marked = set(re.findall(r"^\| .+ ¹ \| `([a-z-]+)` \|", readme, re.M))
    aliases = {"cline-vscode", "hermes-agent", "codeium", "cascade"}
    assert marked == set(sh_user[1].split("|")) - aliases


def test_no_installer_upgrades_without_the_cache() -> None:
    # --no-cache downloaded every package again, torch too; uv revalidates the index on upgrade
    for script in ("install.sh", "install.ps1"):
        assert "--no-cache" not in (ROOT / script).read_text(), script


def test_install_ps1_parses_and_never_closes_the_window() -> None:
    pwsh = shutil.which("pwsh") or shutil.which("powershell")
    if pwsh is None:
        pytest.skip("no PowerShell on this host")
    script = ROOT / "install.ps1"
    # parsed, never run: a run would install for real in the developer's own home folder
    parse = (
        "$e = $null; [System.Management.Automation.Language.Parser]::ParseFile("
        f"'{script}', [ref]$null, [ref]$e) | Out-Null; if ($e) {{ $e; exit 1 }}"
    )
    r = subprocess.run([pwsh, "-NoProfile", "-Command", parse], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    code = [ln for ln in script.read_text().splitlines() if not ln.lstrip().startswith("#")]
    assert any("-Agent must be" in ln for ln in code), "a bad agent name is refused"
    exits = [ln for ln in code if re.search(r"\bexit\s+[$\d]", ln)]
    assert not exits, "exit would close the user's PowerShell window"
