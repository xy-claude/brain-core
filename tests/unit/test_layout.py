"""`brain move`: a project's root brain.yaml and hidden .brain/ become one visible brain/ folder,
with every path in brain.yaml still reaching the same files, or nothing changes."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from brain_core import layout
from brain_core.agent import Agent
from brain_core.cli.main import app
from brain_core.layout import MoveFailed, apply_move, plan_move

YAML = """\
# Acme's memory. Every comment here must survive the move.
name: Acme  # the agent's name
workspace:
  data_dir: ./.brain/data   # brain.db, journal.db, logs
stores:
  vault: ./.brain/notes     # the markdown memory
  transcripts: {transcripts}
  notes: [~/shared-notes]   # read-only, outside the project
session:
  marker: ./.brain/data/last_close.txt
  queue: ./.brain/data/hindsight_queue.jsonl
status:
  # what counts as always-loaded context
  context_files: [CLAUDE.md, .claude/rules/*.md]
"""


def git(project: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(project), *args], capture_output=True, text=True)


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    (home / "shared-notes").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    p = tmp_path / "acme"
    (p / ".claude" / "rules").mkdir(parents=True)
    (p / ".brain" / "notes").mkdir(parents=True)
    (tmp_path / "claude-projects").mkdir()
    (p / "brain.yaml").write_text(YAML.format(transcripts=tmp_path / "claude-projects"))
    (p / "CLAUDE.md").write_text("# Acme\n")
    (p / ".claude" / "rules" / "01-identity.md").write_text("# rule\n")
    (p / "traits.yaml").write_text("traits: []\n")
    (p / "memory-graph.html").write_text("<html>old page</html>\n")
    (p / ".gitignore").write_text(".brain/\n")
    assert git(p, "init", "-q").returncode == 0
    with Agent.from_config(p / "brain.yaml") as agent:
        agent.brain_remember("Project Atlas uses SQLite", "fact")
    return p.resolve()


def snapshot(root: Path) -> dict[str, bytes | None]:
    """Every file's bytes and every folder, by path; git's own folder left out."""
    return {
        p.relative_to(root).as_posix(): (p.read_bytes() if p.is_file() else None)
        for p in sorted(root.rglob("*"))
        if ".git" not in p.relative_to(root).parts
    }


def records(cfg: Path) -> list[tuple[str, str]]:
    with Agent.from_config(cfg) as agent:
        rows = agent.db.execute("SELECT rid, body FROM records_fts ORDER BY rid").fetchall()
    return [(r[0], r[1]) for r in rows]


def test_dry_run_changes_nothing(project: Path) -> None:
    before = snapshot(project)
    plan = plan_move(project)
    assert plan.refusal is None
    assert (project / ".brain" / "data", project / "brain" / "data") in plan.moves
    assert snapshot(project) == before


def test_apply_moves_and_keeps_comments(project: Path) -> None:
    old = (project / "brain.yaml").read_text()
    apply_move(plan_move(project))
    new = (project / "brain" / "brain.yaml").read_text()
    for line in old.splitlines():
        if "#" in line:
            assert line[line.index("#") :] in new
    data = yaml.safe_load(new)
    assert data["workspace"]["data_dir"] == "./data"
    assert data["stores"]["vault"] == "./notes"
    assert data["stores"]["notes"] == ["~/shared-notes"]  # a ~ path stays
    assert data["stores"]["transcripts"] == str(project.parent / "claude-projects")  # absolute
    assert data["session"]["marker"] == "./data/last_close.txt"
    assert data["status"]["context_files"] == ["../CLAUDE.md", "../.claude/rules/*.md"]
    assert not (project / "brain.yaml").exists() and not (project / ".brain").exists()
    assert (project / "brain" / "traits.yaml").read_text() == "traits: []\n"
    assert (project / "brain" / "memory-graph.html").exists()
    assert not (project / "memory-graph.html").exists()


def test_apply_agent_reads_same_memory(project: Path) -> None:
    before = records(project / "brain.yaml")
    assert before
    apply_move(plan_move(project))
    cfg = project / "brain" / "brain.yaml"
    with Agent.from_config(cfg) as agent:
        assert agent.data_dir == project / "brain" / "data"
        assert agent.project_dir == project
    assert records(cfg) == before


def test_ignored_stays_ignored(project: Path) -> None:
    apply_move(plan_move(project))
    for f in ("brain/data/x", "brain/notes/x", "brain/memory-graph.html"):
        assert git(project, "check-ignore", "-q", f).returncode == 0, f
    assert git(project, "check-ignore", "-q", "brain/brain.yaml").returncode == 1
    assert git(project, "check-ignore", "-q", "brain/traits.yaml").returncode == 1


def test_outside_git_ignores_data_notes_and_the_page(tmp_path: Path) -> None:
    p = tmp_path / "plain"
    (p / ".brain" / "data").mkdir(parents=True)
    (p / "brain.yaml").write_text("name: Plain\nworkspace:\n  data_dir: ./.brain/data\n")
    plan = plan_move(p)
    assert plan.refusal is None, plan.refusal
    assert plan.ignored == ["data/", "notes/", "memory-graph.html"]


def test_old_init_layout_keeps_its_root_vault_and_data(tmp_path: Path) -> None:
    p = tmp_path / "atlas"
    (p / "vault").mkdir(parents=True)
    (p / "brain.yaml").write_text("name: Atlas\nstores:\n  vault: ./vault\n")
    with Agent.from_config(p / "brain.yaml") as agent:
        agent.brain_remember("Release notes go out on Fridays", "fact")
    before = records(p / "brain.yaml")
    apply_move(plan_move(p))
    data = yaml.safe_load((p / "brain" / "brain.yaml").read_text())
    assert data["stores"]["vault"] == "../vault"
    assert data["workspace"]["data_dir"] == "../data"  # was the default ./data, kept in place
    assert data["status"]["context_files"] == ["../CLAUDE.md", "../.claude/rules/*.md"]
    assert records(p / "brain" / "brain.yaml") == before


def test_refuses_open_session(project: Path) -> None:
    with Agent.from_config(project / "brain.yaml") as agent:
        agent.brain_session("start", "s-open")
    before = snapshot(project)
    plan = plan_move(project)
    assert plan.refusal is not None and "s-open" in plan.refusal
    assert plan.moves == []
    assert snapshot(project) == before


def test_refuses_while_a_server_holds_brain_db(project: Path) -> None:
    with Agent.from_config(project / "brain.yaml") as agent:  # a server, session closed or not
        agent.brain_session("start", "s-live")
        agent.brain_session("end")
        assert (project / ".brain" / "data" / "brain.db-wal").exists()
        before = snapshot(project)
        assert "brain.db is open" in (plan_move(project).refusal or "")
        assert snapshot(project) == before


def test_a_stray_wal_is_refused_until_a_clean_close(project: Path) -> None:
    (project / ".brain" / "data" / "brain.db-wal").write_bytes(b"")  # left by another sqlite
    assert "brain doctor" in (plan_move(project).refusal or "")
    with Agent.from_config(project / "brain.yaml"):
        pass
    assert not (project / ".brain" / "data" / "brain.db-wal").exists()
    assert plan_move(project).refusal is None


def test_refuses_yaml_it_cannot_rewrite_faithfully(project: Path) -> None:
    text = (
        (project / "brain.yaml")
        .read_text()
        .replace(
            "  notes: [~/shared-notes]   # read-only, outside the project\n",
            "  notes: &shared [./.brain/notes]\n",
        )
        .replace("session:\n", "session:\n  peers: *shared\n")
    )
    (project / "brain.yaml").write_text(text)  # an anchor a path key shares with peers
    before = snapshot(project)
    plan = plan_move(project)
    assert plan.refusal is not None and "by hand" in plan.refusal
    assert snapshot(project) == before


def test_rolls_back_on_an_interrupt(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def stop(*_args: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(layout, "_prove", stop)
    before = snapshot(project)
    plan = plan_move(project)
    with pytest.raises(KeyboardInterrupt):
        apply_move(plan)
    assert snapshot(project) == before


def test_data_stays_ignored_when_git_ignored_only_its_files(project: Path) -> None:
    (project / ".gitignore").write_text(".brain/data/*\n.brain/notes/*\n")
    apply_move(plan_move(project))
    for f in ("brain/data/brain.db", "brain/notes/facts.md", "brain/memory-graph.html"):
        assert git(project, "check-ignore", "-q", f).returncode == 0, f


def test_closed_session_is_not_refused(project: Path) -> None:
    with Agent.from_config(project / "brain.yaml") as agent:
        agent.brain_session("start", "s-done")
        agent.brain_session("end")
    assert plan_move(project).refusal is None


def test_refuses_existing_brain_folder(project: Path, tmp_path: Path) -> None:
    (project / "brain").mkdir()
    (project / "brain" / "notes.txt").write_text("a code folder\n")
    assert "brain" in (plan_move(project).refusal or "")
    moved = tmp_path / "moved"
    (moved / "brain").mkdir(parents=True)
    (moved / "brain" / "brain.yaml").write_text("name: Moved\n")
    (moved / "brain.yaml").write_text("name: Moved\n")
    assert "already" in (plan_move(moved).refusal or "")
    assert "no brain.yaml" in (plan_move(tmp_path / "nothing").refusal or "")


def test_rolls_back_on_failed_proof(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rebase = layout._rebase

    def drop_up(value: str) -> str:  # the bug the proof is for: a project file read in brain/
        return rebase(value).removeprefix("../") if value.endswith(".md") else rebase(value)

    monkeypatch.setattr(layout, "_rebase", drop_up)
    before = snapshot(project)
    plan = plan_move(project)
    with pytest.raises(MoveFailed, match="context_files"):
        apply_move(plan)
    assert snapshot(project) == before


def test_cli_move_refusal_exits_1(project: Path) -> None:
    cfg = project / "brain.yaml"
    old = "  data_dir: ./.brain/data   # brain.db, journal.db, logs\n"
    cfg.write_text(cfg.read_text().replace(old, "  data_dir: |-\n    ./.brain/data\n"))
    before = snapshot(project)
    for args in (["move", str(project)], ["move", str(project), "--apply"]):
        r = CliRunner().invoke(app, args)
        assert r.exit_code == 1 and "refused" in r.output, r.output
    assert snapshot(project) == before


def test_move_puts_the_data_dir_page_in_brain(project: Path) -> None:
    page = project / ".brain" / "data" / "memory-graph.html"  # where the old layout writes it
    page.write_text("<html>page</html>\n")  # beside the fixture's page from an older build
    apply_move(plan_move(project))
    assert (project / "brain" / "memory-graph.html").read_text() == "<html>page</html>\n"
    assert not (project / "brain" / "data" / "memory-graph.html").exists()
    assert (project / "memory-graph.html").read_text() == "<html>old page</html>\n"  # left as is


def test_move_takes_the_page_from_a_data_dir_outside_the_project(tmp_path: Path) -> None:
    p, data = tmp_path / "acme", tmp_path / "elsewhere" / "data"
    p.mkdir()
    data.mkdir(parents=True)
    (p / "brain.yaml").write_text(f"name: Acme\nworkspace:\n  data_dir: {data}\n")
    (data / "memory-graph.html").write_text("<html>page</html>\n")
    dry = CliRunner().invoke(app, ["move", str(p)])
    assert dry.exit_code == 0 and "memory-graph.html" in dry.output, dry.output
    done = CliRunner().invoke(app, ["move", str(p), "--apply"])
    assert done.exit_code == 0, done.output
    assert (p / "brain" / "memory-graph.html").read_text() == "<html>page</html>\n"


def test_cli_move_dry_run_and_apply(project: Path) -> None:
    runner = CliRunner()
    before = snapshot(project)
    dry = runner.invoke(app, ["move", str(project)])
    assert dry.exit_code == 0, dry.output
    assert "--apply" in dry.output and "./.brain/data" in dry.output
    assert snapshot(project) == before
    done = runner.invoke(app, ["move", str(project), "--apply"])
    assert done.exit_code == 0, done.output
    assert (project / "brain" / "brain.yaml").is_file()
    again = runner.invoke(app, ["move", str(project)])
    assert again.exit_code == 1 and "already" in again.output
