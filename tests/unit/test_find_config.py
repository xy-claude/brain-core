"""Phase 2: brain.yaml in a project's visible brain/ folder, found before the old root one, and
the folder above brain/ is still the project (transcripts, capture, the workspace's identity)."""

from __future__ import annotations

import plistlib
import sys
from pathlib import Path

import pytest

from brain_core import cron
from brain_core.agent import Agent
from brain_core.config import find_config
from brain_core.distill import allowed_file
from brain_core.stores import VaultStore
from brain_core.stores.transcripts import TranscriptStore


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    h = tmp_path / "home"
    h.mkdir()
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("USERPROFILE", str(h))  # Path.home() on Windows
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    return h


def _project(home: Path, *, old: bool = False, new: bool = True) -> Path:
    p = home / "Projects" / "acme"
    (p / "src").mkdir(parents=True)
    if old:
        (p / "brain.yaml").write_text("name: OLD\n")
    if new:
        (p / "brain").mkdir()
        (p / "brain" / "brain.yaml").write_text("name: NEW\n")
    return p


def test_finds_brain_folder_first(home: Path) -> None:
    p = _project(home, old=True)
    assert find_config(start=p / "src") == (p / "brain" / "brain.yaml").resolve()


def test_old_layout_still_found(home: Path) -> None:
    p = _project(home, old=True, new=False)
    assert find_config(start=p / "src") == (p / "brain.yaml").resolve()


def test_found_from_inside_brain_folder(home: Path) -> None:
    p = _project(home)
    assert find_config(start=p / "brain") == (p / "brain" / "brain.yaml").resolve()


def test_brain_folder_without_yaml_ignored(home: Path) -> None:
    p = _project(home, old=True, new=False)
    (p / "brain").mkdir()  # a code folder that happens to be called brain
    assert find_config(start=p / "brain") == (p / "brain.yaml").resolve()
    assert find_config(p) == p / "brain.yaml"


def test_explicit_folder_with_brain_folder(home: Path) -> None:
    p = _project(home, old=True)
    assert find_config(p) == p / "brain" / "brain.yaml"
    assert find_config(p / "brain.yaml") == p / "brain.yaml"  # a file is itself
    assert find_config(p / "src") is None  # an explicit folder is not searched above


def test_stops_below_home(home: Path) -> None:
    (home / "brain").mkdir()
    (home / "brain" / "brain.yaml").write_text("name: EVERYTHING\n")
    (home / "brain.yaml").write_text("name: EVERYTHING\n")
    (home / "Projects" / "plain").mkdir(parents=True)
    assert find_config(start=home / "Projects" / "plain") is None


def test_default_start_is_the_project_dir(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p = _project(home)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(p / "src"))
    assert find_config() == (p / "brain" / "brain.yaml").resolve()


def _agent(home: Path) -> Agent:
    p = _project(home, new=False)
    (p / "brain").mkdir()
    (p / "brain" / "brain.yaml").write_text(
        f"name: NEW\nstores:\n  vault: ./vault\n  transcripts: {home / 'claude'}\n"
    )
    return Agent.from_config(p / "brain" / "brain.yaml")


def test_project_dir_is_above_the_brain_folder(home: Path) -> None:
    with _agent(home) as agent:
        p = home / "Projects" / "acme"
        assert agent.project_dir == p.resolve()
        assert agent.data_dir == (p / "brain" / "data").resolve()  # relative to brain.yaml


def test_transcripts_default_to_the_project(home: Path) -> None:
    with _agent(home) as agent:
        store = next(s for s in agent.stores if isinstance(s, TranscriptStore))
        assert store.agent_roots == [(home / "Projects" / "acme").resolve()]


def test_capture_reads_project_files(home: Path) -> None:
    with _agent(home) as agent:
        doc = home / "Projects" / "acme" / "src" / "notes.md"
        doc.write_text("x")
        vault = next(s for s in agent.stores if isinstance(s, VaultStore))
        assert allowed_file(agent, vault, str(doc)) == doc.resolve()


def test_workspace_identity_is_the_project(home: Path) -> None:
    with _agent(home) as agent:
        p = (home / "Projects" / "acme").resolve()
        assert cron._workspace(agent) == str(p)
        cron.install(agent, launch_dir=home / "la", load=False)
        plist = next((home / "la").glob("*.plist"))
        assert plistlib.loads(plist.read_bytes())["ProgramArguments"][2] == str(p)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX paths in crontab lines")
def test_cron_sees_a_brain_folder_workspace(home: Path) -> None:
    p = _project(home)
    assert cron._crontab_dir_live(f"7 6 * * * brain daily {p} # brain-core:acme")


def test_adopt_keeps_a_brain_folder_config(home: Path) -> None:
    import json

    from brain_core.cli.adopt import adopt_agent

    p = _project(home)
    (home / "vault").mkdir()
    out = adopt_agent(p, name="NEW", user="Alex", vault=home / "vault", bank=None, brain_bin="b")
    assert out["brain.yaml"] == "kept"
    assert not (p / "brain.yaml").exists()  # no second, shadowed config at the root
    serve = json.loads((p / ".mcp.json").read_text())["mcpServers"]["brain"]["args"]
    assert serve == ["serve", str(p / "brain" / "brain.yaml")]


def test_desktop_accepts_a_brain_folder_project(home: Path) -> None:
    from typer.testing import CliRunner

    from brain_core.cli.main import app

    p = _project(home)
    cfg = home / "desktop.json"
    r = CliRunner().invoke(app, ["desktop", str(p), "--config", str(cfg)])
    assert r.exit_code == 0, r.output


def test_a_stale_brain_yaml_path_finds_the_brain_folder(home: Path) -> None:
    p = _project(home)  # an adopted project's hooks name <project>/brain.yaml, then it moved
    assert find_config(p / "brain.yaml") == p / "brain" / "brain.yaml"
    assert find_config(p / "other.yaml") is None


def test_an_agent_folder_named_brain_is_its_own_project(home: Path) -> None:
    from brain_core.config import project_of

    a = home / "Agents" / "brain"
    (a / ".claude").mkdir(parents=True)
    (a / "CLAUDE.md").write_text("# brain\n")
    (a / "brain.yaml").write_text("name: brain\n")
    assert project_of(a / "brain.yaml") == a  # its own CLAUDE.md: not a brain/ folder
    p = _project(home)
    assert project_of(p / "brain" / "brain.yaml") == p


def test_trait_counts_the_project_rules_and_skills(tmp_path: Path) -> None:
    from brain_core import traits
    from brain_core.cli.init import init_agent

    init_agent("Atlas", tmp_path / "atlas", False, user="Ada", lite=True)
    with Agent.from_config(tmp_path / "atlas" / "brain" / "brain.yaml") as agent:
        tr = traits.compute(agent, agent.brain_status())
    assert tr["procedural_memory"]["signals"]["rules_and_skills"]["value"] == 5 + 3


def test_adopt_force_refuses_a_brain_folder_project(home: Path) -> None:
    from brain_core.cli.adopt import adopt_agent

    p = _project(home)
    (home / "vault").mkdir()
    with pytest.raises(ValueError, match=r"brain[/\\]brain\.yaml"):
        adopt_agent(p, name="N", user="A", vault=home / "vault", bank=None, force=True)
    assert not (p / "brain.yaml").exists() and not (p / ".mcp.json").exists()
