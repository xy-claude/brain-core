"""brain adopt: an existing agent folder gets brain.yaml, MCP entry, hooks, rule and index."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from brain_core.agent import Agent
from brain_core.cli.main import app

runner = CliRunner()
EVENTS = {"SessionStart", "Stop", "PreCompact", "PostToolUseFailure"}


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A home of the test's own: the real user settings would decide which hooks adopt adds."""
    h = tmp_path / "home"
    (h / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("USERPROFILE", str(h))
    return h


def user_hooks(home: Path, commands: dict[str, str]) -> None:
    hooks = {e: [{"hooks": [{"type": "command", "command": c}]}] for e, c in commands.items()}
    (home / ".claude" / "settings.json").write_text(json.dumps({"hooks": hooks}))


USER_LEVEL = {
    "SessionStart": '"/opt/bin/brain" brief --hook 2>/dev/null || true',
    "Stop": '"/opt/bin/brain" capture 2>/dev/null || true',
    "PreCompact": '"/opt/bin/brain" capture 2>/dev/null || true',
    "PostToolUseFailure": '"/opt/bin/brain" recall --hook 2>/dev/null || true',
}


def adopt(tmp_path: Path) -> tuple[Path, dict[str, object]]:
    from brain_core.cli.adopt import adopt_agent

    agent_dir = tmp_path / "Atlas"
    (agent_dir / ".claude" / "rules").mkdir(parents=True)
    (agent_dir / "CLAUDE.md").write_text("# Atlas\n")
    (tmp_path / "vault").mkdir()
    out = adopt_agent(
        agent_dir, name="Atlas", user="Alex", vault=tmp_path / "vault", bank=None, brain_bin="b"
    )
    return agent_dir, out


def test_adopt_writes_brain_folder(tmp_path: Path) -> None:
    from brain_core.status import _context

    agent_dir, out = adopt(tmp_path)
    cfg = agent_dir / "brain" / "brain.yaml"
    assert out["brain.yaml"] == "written" and cfg.is_file()
    assert not (agent_dir / "brain.yaml").exists()
    serve = json.loads((agent_dir / ".mcp.json").read_text())["mcpServers"]["brain"]["args"]
    assert serve == ["serve", str(cfg)]
    ignored = (agent_dir / "brain" / ".gitignore").read_text().splitlines()
    assert "data/" in ignored and "memory-graph.html" in ignored
    with Agent.from_config(cfg) as agent:
        assert agent.data_dir == (agent_dir / "brain" / "data").resolve()
        assert agent.project_dir == agent_dir.resolve()
        files = _context(agent)["files"]
    assert "../CLAUDE.md" in files and "../.claude/rules/04-memory.md" in files


def test_adopt_skips_user_level_hooks(tmp_path: Path, home: Path) -> None:
    user_hooks(home, USER_LEVEL)
    agent_dir, out = adopt(tmp_path)
    for event in EVENTS:
        assert out[f"hook {event}"] == "kept (user level)"
    settings = agent_dir / ".claude" / "settings.json"
    assert not settings.exists() or not json.loads(settings.read_text()).get("hooks")


def test_adopt_adds_missing_hooks(tmp_path: Path, home: Path) -> None:
    # a user-level hook bound to another agent's brain.yaml does not run this project's memory
    user_hooks(home, {"Stop": '"/opt/bin/brain" capture --path /elsewhere/brain.yaml'})
    agent_dir, out = adopt(tmp_path)
    hooks = json.loads((agent_dir / ".claude" / "settings.json").read_text())["hooks"]
    assert set(hooks) == EVENTS
    assert {out[f"hook {e}"] for e in EVENTS} == {"added"}


def test_adopt_skips_user_level_mcp(tmp_path: Path, home: Path) -> None:
    servers = {"brain": {"type": "stdio", "command": "/opt/bin/brain", "args": ["serve"]}}
    (home / ".claude.json").write_text(json.dumps({"mcpServers": servers}))
    agent_dir, out = adopt(tmp_path)
    assert out[".mcp.json"] == "kept (user level)"
    assert not (agent_dir / ".mcp.json").exists()


def test_adopt_reports_written_files(tmp_path: Path) -> None:
    agent_dir, out = adopt(tmp_path)
    wrote = out["wrote"]
    assert isinstance(wrote, list)
    assert sorted(wrote) == [
        ".claude/rules/04-memory.md",
        ".claude/settings.json",
        ".mcp.json",
        "brain/.gitignore",
        "brain/brain.yaml",
    ]
    assert all((agent_dir / f).is_file() for f in wrote)
    from brain_core.cli.adopt import adopt_agent

    again = adopt_agent(
        agent_dir, name="Atlas", user="Alex", vault=tmp_path / "vault", bank=None, brain_bin="b"
    )
    assert again["wrote"] == []


def test_adopt_is_additive_and_idempotent(tmp_path: Path) -> None:
    agent_dir = tmp_path / "Atlas"
    (agent_dir / ".claude").mkdir(parents=True)
    (agent_dir / "CLAUDE.md").write_text("# Atlas\n")
    (agent_dir / ".mcp.json").write_text(json.dumps({"mcpServers": {"other": {"url": "x"}}}))
    (agent_dir / ".claude" / "settings.json").write_text(
        json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo bye"}]}]}})
    )
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "facts.md").write_text(
        "# Facts\n\n## Sys\n- one fact (2026-10-01)\n- two fact (2026-10-02)\n"
    )

    args = [
        "adopt",
        str(agent_dir),
        "--vault",
        str(vault),
        "--user",
        "Alex",
        "--peers",
        "../*/sync.md",
    ]
    r = runner.invoke(app, args)
    assert r.exit_code == 0, r.stdout
    assert re.search(r"brain\.yaml\s+written", r.stdout) and re.search(
        r"index\s+2 new rows", r.stdout
    )
    assert re.search(r"wrote\s+brain/brain\.yaml", r.stdout)
    servers = json.loads((agent_dir / ".mcp.json").read_text())["mcpServers"]
    assert set(servers) == {"other", "brain"} and servers["brain"]["args"][0] == "serve"
    hooks = json.loads((agent_dir / ".claude" / "settings.json").read_text())["hooks"]
    assert hooks["Stop"][0]["hooks"][0]["command"] == "echo bye"  # existing hook untouched
    assert set(hooks) == {"Stop", "SessionStart", "PreCompact", "PostToolUseFailure"}
    assert "capture --path" in hooks["Stop"][1]["hooks"][0]["command"]
    rule = (agent_dir / ".claude" / "rules" / "04-memory.md").read_text()
    assert rule.startswith("# Atlas — Memory") and "Alex, N items staged" in rule
    assert not (agent_dir / "CLAUDE.md").read_text().startswith("# brain")  # never touched
    with Agent.from_config(agent_dir / "brain" / "brain.yaml") as agent:
        assert "hindsight" not in {s.name for s in agent.stores}  # no --bank → lite
        assert agent.config.session.peers == ["../*/sync.md"]
        assert agent.brain_recall("two fact")["results"][0]["source"].startswith("facts.md:")

    again = runner.invoke(app, args)
    assert again.exit_code == 0 and "kept" in again.stdout and "0 new rows" in again.stdout
    hooks = json.loads((agent_dir / ".claude" / "settings.json").read_text())["hooks"]
    assert len(hooks["Stop"]) == 2  # no duplicate hook on the second run


@pytest.mark.skipif(sys.platform == "win32", reason="/bin/sh with a fake executable")
def test_adopted_session_start_says_so_when_the_program_is_gone(tmp_path: Path) -> None:
    import subprocess

    from brain_core.cli.adopt import adopt_agent

    agent_dir, exe = tmp_path / "Atlas", tmp_path / "bin" / "brain"
    agent_dir.mkdir()
    (tmp_path / "vault").mkdir()
    adopt_agent(
        agent_dir,
        name="Atlas",
        user="Alex",
        vault=tmp_path / "vault",
        bank=None,
        brain_bin=str(exe),
    )
    hooks = json.loads((agent_dir / ".claude" / "settings.json").read_text())["hooks"]
    assert hooks["Stop"][0]["hooks"][0]["command"].endswith("|| true")  # only SessionStart speaks

    def start() -> subprocess.CompletedProcess[str]:
        cmd = hooks["SessionStart"][0]["hooks"][0]["command"]
        return subprocess.run(["/bin/sh", "-c", cmd], text=True, capture_output=True)

    gone = start()
    assert gone.returncode == 0 and "was not found" in gone.stdout
    exe.parent.mkdir()
    exe.write_text("#!/bin/sh\nexit 1\n")
    exe.chmod(0o755)
    broken = start()  # found, but it failed: stay quiet
    assert broken.returncode == 0 and broken.stdout == ""
