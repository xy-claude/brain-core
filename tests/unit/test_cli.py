"""CLI tests via typer's CliRunner."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from brain_core import __version__
from brain_core.agent import Agent
from brain_core.cli.main import app

runner = CliRunner()


# ── version ──────────────────────────────────────────────────────────────────


def test_version_prints_semver() -> None:
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout


# ── init ─────────────────────────────────────────────────────────────────────


def test_init_scaffolds_agent(tmp_path: Path) -> None:
    result = runner.invoke(app, ["init", "test-bot", "--path", str(tmp_path)])
    assert result.exit_code == 0, result.stdout

    assert (tmp_path / "brain" / "brain.yaml").exists()
    assert (tmp_path / "CLAUDE.md").exists()
    assert (tmp_path / ".mcp.json").exists()
    assert (tmp_path / "brain" / ".gitignore").exists()
    assert (tmp_path / "brain" / "data").is_dir()

    yaml_body = (tmp_path / "brain" / "brain.yaml").read_text()
    assert "name: test-bot" in yaml_body

    md_body = (tmp_path / "CLAUDE.md").read_text()
    assert md_body.startswith("# test-bot")


def test_init_writes_brain_folder(tmp_path: Path) -> None:
    assert runner.invoke(app, ["init", "bot", "--path", str(tmp_path)]).exit_code == 0
    brain = tmp_path / "brain"
    for f in ("brain.yaml", "traits.yaml", ".gitignore", "data/.gitkeep", "vault/facts.md"):
        assert (brain / f).is_file(), f
    for f in ("CLAUDE.md", ".mcp.json", ".claude/settings.json", ".claude/rules/04-memory.md"):
        assert (tmp_path / f).is_file(), f
    for f in ("brain.yaml", "traits.yaml", ".gitignore", "data", "vault"):
        assert not (tmp_path / f).exists(), f
    ignored = (brain / ".gitignore").read_text().splitlines()
    assert "data/" in ignored and "memory-graph.html" in ignored


def test_init_agent_resolves(tmp_path: Path) -> None:
    from brain_core.status import _context

    assert runner.invoke(app, ["init", "bot", "--path", str(tmp_path), "--lite"]).exit_code == 0
    with Agent.from_config(tmp_path / "brain" / "brain.yaml") as agent:
        assert agent.data_dir == (tmp_path / "brain" / "data").resolve()
        assert (
            agent.resolve(agent.config.stores.vault or "")
            == (tmp_path / "brain" / "vault").resolve()
        )
        files = _context(agent)["files"]
    assert "../CLAUDE.md" in files
    assert sorted(f for f in files if f.startswith("../.claude/rules/")) == [
        f"../.claude/rules/0{i}-{n}.md"
        for i, n in enumerate(("identity", "doctrine", "authority", "memory", "system"), 1)
    ]


def test_init_profile_memory_files_go_in_the_brain_folder(tmp_path: Path) -> None:
    prof = tmp_path / "profile"
    (prof / "vault").mkdir(parents=True)
    (prof / "vault" / "user_profile.md").write_text("# mine\n")
    out = tmp_path / "agent"
    r = runner.invoke(app, ["init", "bot", "--path", str(out), "--profile", str(prof)])
    assert r.exit_code == 0, r.output
    assert (out / "brain" / "vault" / "user_profile.md").read_text() == "# mine\n"
    assert not (out / "vault").exists()


def test_init_refuses_existing_brain_folder(tmp_path: Path) -> None:
    (tmp_path / "brain").mkdir()
    (tmp_path / "brain" / "brain.yaml").write_text("name: kept\n")
    r = runner.invoke(app, ["init", "two", "--path", str(tmp_path)])
    assert r.exit_code == 1
    assert (tmp_path / "brain" / "brain.yaml").read_text() == "name: kept\n"
    assert not (tmp_path / "CLAUDE.md").exists()


def test_init_force_refuses_memory_it_would_not_open(tmp_path: Path) -> None:
    old = tmp_path / "old"  # the old layout: brain.yaml, vault and data at the root
    (old / "vault").mkdir(parents=True)
    (old / "brain.yaml").write_text("name: old\nstores:\n  vault: ./vault\n")
    r = runner.invoke(app, ["init", "old", "--path", str(old), "--force"])
    assert r.exit_code == 1 and "brain move" in r.output
    assert not (old / "brain").exists()
    moved = tmp_path / "moved"  # an old one after brain move: its vault stays at the root
    (moved / "vault").mkdir(parents=True)
    (moved / "brain").mkdir()
    cfg = "name: m\nworkspace:\n  data_dir: ../data\nstores:\n  vault: ../vault\n"
    (moved / "brain" / "brain.yaml").write_text(cfg)
    r = runner.invoke(app, ["init", "m", "--path", str(moved), "--force"])
    assert r.exit_code == 1, r.output
    assert (moved / "brain" / "brain.yaml").read_text() == cfg


def test_doctor_hints_an_old_agent_folder_named_brain(tmp_path: Path) -> None:
    a = tmp_path / "brain"
    (a / "vault").mkdir(parents=True)
    (a / "CLAUDE.md").write_text("# brain\n")
    (a / "brain.yaml").write_text("name: brain\nstores:\n  vault: ./vault\n")
    r = runner.invoke(app, ["doctor", str(a)])
    assert r.exit_code == 0, r.output
    assert 'old layout: run "brain move"' in r.output


def test_init_refuses_to_overwrite_without_force(tmp_path: Path) -> None:
    # First pass succeeds
    first = runner.invoke(app, ["init", "one", "--path", str(tmp_path)])
    assert first.exit_code == 0

    # Second without --force fails
    second = runner.invoke(app, ["init", "two", "--path", str(tmp_path)])
    assert second.exit_code == 1
    assert "already exist" in second.stdout or "already exist" in (second.stderr or "")


def test_init_force_overwrites_rules_but_keeps_the_vault(tmp_path: Path) -> None:
    runner.invoke(app, ["init", "one", "--path", str(tmp_path)])
    facts = tmp_path / "brain" / "vault" / "facts.md"
    facts.write_text(facts.read_text() + "\n- the one fact that must survive (2026-11-02)\n")
    result = runner.invoke(app, ["init", "two", "--path", str(tmp_path), "--force"])
    assert result.exit_code == 0
    assert "name: two" in (tmp_path / "brain" / "brain.yaml").read_text()
    assert "the one fact that must survive" in facts.read_text()


def test_init_keeps_a_repos_own_claude_files_without_force(tmp_path: Path) -> None:
    # a repo with its own settings and no CLAUDE.md is not an agent yet; its files stay
    settings = tmp_path / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text('{"permissions": {"allow": ["Bash(make test)"]}}')
    result = runner.invoke(app, ["init", "one", "--path", str(tmp_path)])
    assert result.exit_code == 0, result.stdout
    assert "make test" in settings.read_text()
    assert ".claude/settings.json" in result.stdout
    assert (tmp_path / "brain" / "brain.yaml").exists()


def test_init_rejects_empty_name(tmp_path: Path) -> None:
    result = runner.invoke(app, ["init", "   ", "--path", str(tmp_path)])
    assert result.exit_code == 1


# ── doctor ───────────────────────────────────────────────────────────────────


def test_doctor_on_fresh_agent(tmp_path: Path) -> None:
    runner.invoke(app, ["init", "my-bot", "--path", str(tmp_path)])
    result = runner.invoke(app, ["doctor", str(tmp_path)])
    assert result.exit_code == 0, result.stdout
    assert "my-bot" in result.stdout
    assert "store vault" in result.stdout and "Brain:" in result.stdout


def test_doctor_names_the_keys_removed_with_hindsight(tmp_path: Path) -> None:
    runner.invoke(app, ["init", "old-bot", "--path", str(tmp_path)])
    assert "ignored since 0.23.0" not in runner.invoke(app, ["doctor", str(tmp_path)]).output
    cfg = tmp_path / "brain" / "brain.yaml"
    old = (  # what a 0.22 brain.yaml held
        cfg.read_text()
        .replace("stores:\n", "stores:\n  hindsight: {url: http://127.0.0.1:8888, bank: b}\n")
        .replace("session:\n", "session:\n  mental_models: [active-priorities]\n  queue: q.jsonl\n")
    )
    cfg.write_text(old + "  backup: {dir: ~/Backups/hindsight, keep: 14}\n")  # under cron:
    r = runner.invoke(app, ["doctor", str(tmp_path)])
    assert r.exit_code == 0, r.output
    (line,) = [ln for ln in r.output.splitlines() if "ignored since 0.23.0" in ln]
    for key in ("stores.hindsight", "session.queue", "session.mental_models", "cron.backup.dir"):
        assert key in line, key
    assert "can be deleted" in line


def test_doctor_hints_the_old_layout(tmp_path: Path) -> None:
    hint = (
        'old layout: run "brain move" to put brain.yaml, its data and memory-graph.html in brain/'
    )
    old = tmp_path / "old"
    (old / "vault").mkdir(parents=True)
    (old / "brain.yaml").write_text("name: old\nstores:\n  vault: ./vault\n")
    r = runner.invoke(app, ["doctor", str(old)])
    assert r.exit_code == 0, r.output
    assert r.output.count(hint) == 1
    new = tmp_path / "new"
    assert runner.invoke(app, ["init", "new", "--path", str(new), "--lite"]).exit_code == 0
    r = runner.invoke(app, ["doctor", str(new)])
    assert r.exit_code == 0, r.output
    assert "Agent: new" in r.output and hint not in r.output


def test_doctor_missing_config(tmp_path: Path) -> None:
    result = runner.invoke(app, ["doctor", str(tmp_path)])
    assert result.exit_code == 1


def test_doctor_invalid_config(tmp_path: Path) -> None:
    (tmp_path / "brain.yaml").write_text("garbage: ~\n", encoding="utf-8")
    result = runner.invoke(app, ["doctor", str(tmp_path)])
    assert result.exit_code == 1


def test_doctor_reports_hsam_when_enabled(tmp_path: Path) -> None:
    runner.invoke(app, ["init", "my-bot", "--path", str(tmp_path)])
    result = runner.invoke(app, ["doctor", str(tmp_path)])
    assert "Brain:" in result.stdout


def test_doctor_counts_and_remasks_what_the_index_stored_before_the_mask_knew_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    from brain_core import Agent
    from brain_core.stores import transcripts

    out = tmp_path / "agent"
    runner.invoke(app, ["init", "Atlas", "--path", str(out), "--lite"])
    yaml = out / "brain" / "brain.yaml"
    yaml.write_text(
        yaml.read_text().replace("transcripts: ~/.claude/projects", f"transcripts: {tmp_path}/p")
    )
    folder = transcripts.project_dir(tmp_path / "p", out)
    folder.mkdir(parents=True)
    key = "ghp_" + "a1B2" * 9
    said = (f"the deploy key is {key}, keep it", "list the plain folder please")
    source = folder / "old.jsonl"
    source.write_text(
        "".join(
            json.dumps(
                {
                    "type": "user",
                    "uuid": f"u{n}",
                    "sessionId": "old",
                    "timestamp": "2026-10-03T10:00:00Z",
                    "message": {"content": text},
                }
            )
            + "\n"
            for n, text in enumerate(said)
        )
    )
    file_was = source.read_bytes()
    with Agent.from_config(yaml) as agent:
        with monkeypatch.context() as m:
            # indexed as a release whose pattern did not know the shape left it: in clear
            m.setattr(transcripts, "redact", lambda text: text)
            assert transcripts.index(agent.db, tmp_path / "p", out)["added"] == 2
        agent.log_event("recall_miss", {"query": f"what is {key} for", "scope": "all", "best": 0.1})
        agent.log_event("recall_miss", {"query": "an ordinary question", "scope": "all"})
        # the journal's copy of a save and of a miss repair, as a release before the pattern
        agent.log_event("brain_remember", {"kind": "note", "status": "written", "text": f"k {key}"})
        agent.log_event(
            "recall_repair", {"query": f"where is {key} kept", "id": "x", "source": "y"}
        )

    def state() -> tuple[list[str], list[dict[str, object]], int, int]:
        with Agent.from_config(yaml) as agent:
            mirror = "SELECT rowid FROM transcripts_fts WHERE transcripts_fts MATCH ?"
            return (
                [r["text"] for r in agent.db.fetchall("SELECT text FROM transcripts ORDER BY id")],
                [e.payload for e in reversed(agent.recent_events(event_type="recall_miss"))],
                len(agent.db.fetchall(mirror, ('"' + "a1B2" * 9 + '"',))),
                len(agent.db.fetchall(mirror, ("deploy",))),
            )

    before = state()
    assert before[0] == list(said) and before[2:] == (1, 1)
    report = runner.invoke(app, ["doctor", str(out)]).stdout
    assert "  unmasked   1 transcript index row(s), 3 journal event(s) hold text" in report
    assert "`brain doctor --remask` rewrites them in brain.db" in report
    assert state() == before, "a plain doctor run changes nothing"

    fixed = runner.invoke(app, ["doctor", str(out), "--remask"])
    assert fixed.exit_code == 0, fixed.stdout
    assert "  remasked   1 transcript index row(s), 3 journal event(s)" in fixed.stdout
    texts, misses, by_key, by_word = state()
    assert texts == ["the deploy key is [redacted], keep it", "list the plain folder please"]
    assert misses == [
        {"query": "what is [redacted] for", "scope": "all", "best": 0.1},
        {"query": "an ordinary question", "scope": "all"},
    ]
    with Agent.from_config(yaml) as agent:
        saved = agent.recent_events(event_type="brain_remember", limit=1)[0].payload
        repaired = agent.recent_events(event_type="recall_repair", limit=1)[0].payload
    assert saved["text"] == "k [redacted]" and repaired["query"] == "where is [redacted] kept"
    assert (by_key, by_word) == (0, 1), "the search mirror holds the masked line, not the key"
    assert source.read_bytes() == file_was, "the transcript file is not touched"

    again = runner.invoke(app, ["doctor", str(out), "--remask"]).stdout
    assert "  remasked   0 transcript index row(s), 0 journal event(s)" in again
    after = runner.invoke(app, ["doctor", str(out)]).stdout
    assert "  unmasked   0 transcript index row(s), 0 journal event(s) hold text" in after
    assert "--remask" not in after
    with Agent.from_config(yaml) as agent:  # a later index run does not bring the key back
        assert transcripts.index(agent.db, tmp_path / "p", out)["added"] == 0
    assert state()[0] == texts


def test_a_second_remask_finds_nothing_to_change(tmp_path: Path) -> None:
    from brain_core import Agent
    from tests.unit.test_hardening_write import masked_twice_inputs

    runner.invoke(app, ["init", "Atlas", "--path", str(tmp_path), "--lite"])
    said = ["ran pwd: `/Users/alice/Projects/app` in the repo", *masked_twice_inputs()]
    with Agent.from_config(tmp_path / "brain" / "brain.yaml") as agent:
        for n, text in enumerate(said):
            agent.db.execute(
                "INSERT INTO transcripts (id, session, ts, role, text) VALUES (?, ?, ?, ?, ?)",
                (f"u{n}:0", "s", "2026-10-01T00:00:00Z", "user", text),
            )
    first = runner.invoke(app, ["doctor", str(tmp_path), "--remask"]).stdout
    assert "  remasked   0 transcript" not in first, "the fuzz holds credentials to mask"
    for _ in range(2):
        again = runner.invoke(app, ["doctor", str(tmp_path), "--remask"])
        assert again.exit_code == 0 and "  remasked   0 transcript index row(s)" in again.stdout
    with Agent.from_config(tmp_path / "brain" / "brain.yaml") as agent:
        kept = agent.db.fetchone("SELECT text FROM transcripts WHERE id = 'u0:0'")
        assert kept is not None and kept["text"] == said[0], "a path is not a password"


def test_init_writes_the_whole_pack_with_user_and_profile(tmp_path: Path) -> None:
    prof = tmp_path / "profile" / ".claude" / "rules"
    prof.mkdir(parents=True)
    (prof / "06-mine.md").write_text("# my doctrine\n")
    out = tmp_path / "agent"
    result = runner.invoke(
        app,
        [
            "init",
            "Atlas",
            "--path",
            str(out),
            "--user",
            "Ada",
            "--profile",
            str(tmp_path / "profile"),
        ],
    )
    assert result.exit_code == 0, result.stdout
    rules = sorted(p.name for p in (out / ".claude" / "rules").iterdir())
    assert rules == [
        "01-identity.md",
        "02-doctrine.md",
        "03-authority.md",
        "04-memory.md",
        "05-system.md",
        "06-mine.md",
    ]
    assert sorted(p.name for p in (out / ".claude" / "skills").iterdir()) == [
        "brain-check",
        "distill",
        "session-end",
    ]
    hook = out / ".claude" / "hooks" / "block-dangerous-bash.sh"
    assert sys.platform == "win32" or hook.stat().st_mode & 0o111, "hook must be executable"
    assert "$CMD" in hook.read_text(), "shell variables untouched by substitution"
    yaml_body = (out / "brain" / "brain.yaml").read_text()
    assert "name: Atlas\n" in yaml_body and "$" not in yaml_body, "every placeholder substituted"
    md = (out / "CLAUDE.md").read_text()
    assert md.startswith("# Atlas") and "Ada's operating intelligence" in md and "$" not in md
    assert (
        "Address the user as **Ada**" in (out / "brain" / "vault" / "user_profile.md").read_text()
    )
    assert list(json.loads((out / ".mcp.json").read_text())["mcpServers"]) == ["brain"]
    for f in (
        "executive_state.md",
        "facts.md",
        "patterns.md",
        "decisions_log.md",
        "knowledge/_index.md",
    ):
        assert (out / "brain" / "vault" / f).exists(), f
    assert (out / "brain" / "data" / ".gitkeep").exists()


# ── daily / weekly / cron / serve wiring ─────────────────────────────────────


def test_init_rejects_a_name_that_is_not_a_safe_identifier(tmp_path: Path) -> None:
    result = runner.invoke(app, ["init", "a/b", "--path", str(tmp_path)])
    assert result.exit_code == 1 and not (tmp_path / "brain" / "brain.yaml").exists()


def test_daily_and_weekly_print_the_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runner.invoke(app, ["init", "bot", "--path", str(tmp_path)])
    monkeypatch.setattr(
        "brain_core.cron.daily",
        lambda agent: {"brief": "b.md", "brief_tokens": 12, "health": "h"},
    )
    monkeypatch.setattr("brain_core.cron.weekly", lambda agent: {"archived": {}})
    out = runner.invoke(app, ["daily", str(tmp_path)])
    assert out.exit_code == 0 and "brief: b.md (~12 tokens)" in out.stdout
    out = runner.invoke(app, ["weekly", str(tmp_path)])
    assert out.exit_code == 0 and "archived: nothing" in out.stdout


def test_cron_install_status_uninstall_via_cli(tmp_path: Path) -> None:
    runner.invoke(app, ["init", "bot", "--path", str(tmp_path)])
    la = str(tmp_path / "la")
    out = runner.invoke(app, ["cron", "install", str(tmp_path), "--launch-dir", la, "--no-load"])
    assert out.exit_code == 0 and out.stdout.count("wrote") == 2
    out = runner.invoke(app, ["cron", "status", str(tmp_path), "--launch-dir", la])
    assert "daily: installed" in out.stdout
    out = runner.invoke(app, ["cron", "bogus", str(tmp_path)])
    assert out.exit_code == 1


def test_serve_needs_a_config_then_runs_the_server(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert runner.invoke(app, ["serve", str(tmp_path)]).exit_code == 1
    runner.invoke(app, ["init", "bot", "--path", str(tmp_path)])
    seen: list[Path] = []
    monkeypatch.setattr("brain_core.mcp.server.run_server", lambda p: seen.append(p))
    assert runner.invoke(app, ["serve", str(tmp_path)]).exit_code == 0
    assert seen == [tmp_path / "brain" / "brain.yaml"]


# ── recall / failure hook ────────────────────────────────────────────────────


def test_recall_prints_hits_and_the_failure_hook_adds_context(tmp_path: Path) -> None:
    import json

    from brain_core.stores.transcripts import project_dir

    out = tmp_path / "agent"
    assert runner.invoke(app, ["init", "Atlas", "--path", str(out)]).exit_code == 0
    yaml = out / "brain" / "brain.yaml"
    yaml.write_text(
        yaml.read_text().replace("transcripts: ~/.claude/projects", f"transcripts: {tmp_path}/p")
    )
    folder = project_dir(tmp_path / "p", out)
    folder.mkdir(parents=True)
    line = {
        "type": "user",
        "uuid": "u1",
        "sessionId": "old-session",
        "timestamp": "2026-10-03T10:00:00Z",
        "message": {"content": "ModuleNotFoundError: No module named mcp, fixed by uv sync"},
    }
    (folder / "old-session.jsonl").write_text(json.dumps(line) + "\n")

    r = runner.invoke(
        app, ["recall", "ModuleNotFoundError mcp", "--scope", "transcripts", "--path", str(out)]
    )
    assert r.exit_code == 0 and r.stdout.startswith("[transcript] 2026-10-03 transcript://old-")
    assert runner.invoke(app, ["recall", "", "--path", str(out)]).exit_code == 1

    payload = {"session_id": "new-session", "error": "Exit code 1\nModuleNotFoundError: mcp"}
    r = runner.invoke(app, ["recall", "--hook", "--path", str(out)], input=json.dumps(payload))
    assert r.exit_code == 0, r.stdout
    ctx = json.loads(r.stdout)["hookSpecificOutput"]
    assert ctx["hookEventName"] == "PostToolUseFailure"
    assert "fixed by uv sync" in ctx["additionalContext"]
    # the error that just happened is not its own precedent; no history means no output
    payload["session_id"] = "old-session"
    r = runner.invoke(app, ["recall", "--hook", "--path", str(out)], input=json.dumps(payload))
    assert r.exit_code == 0 and r.stdout == ""
    r = runner.invoke(app, ["recall", "--hook", "--path", str(out)], input='{"error": ""}')
    assert r.exit_code == 0 and r.stdout == ""


# ── index ────────────────────────────────────────────────────────────────────


def test_index_loads_vault_facts_into_sqlite_with_their_date(tmp_path: Path) -> None:
    runner.invoke(app, ["init", "bot", "--path", str(tmp_path)])
    facts = tmp_path / "brain" / "vault" / "facts.md"
    facts.write_text(facts.read_text() + "\n- an old fact from the vault (2026-04-01)\n")

    result = runner.invoke(app, ["index", str(tmp_path)])
    assert result.exit_code == 0, result.stdout
    assert "0 already there" in result.stdout

    from brain_core.agent import Agent

    with Agent.from_config(tmp_path / "brain" / "brain.yaml") as agent:
        row = agent.db.fetchone("SELECT created_at FROM facts WHERE content LIKE 'an old fact%'")
        assert row is not None and row["created_at"].startswith("2026-04-01")
        hit = agent.brain_recall("old fact from the vault", scope="sqlite")["results"][0]
        assert hit["source"].startswith("facts.md:")  # cites the vault line, not a row id

    again = runner.invoke(app, ["index", str(tmp_path)])
    assert "0 new" in again.stdout


# ── init --lite ──────────────────────────────────────────────────────────────


def test_init_lite_still_runs(tmp_path: Path) -> None:
    from brain_core.agent import Agent

    r = runner.invoke(app, ["init", "lite-bot", "--path", str(tmp_path), "--lite"])
    assert r.exit_code == 0
    with Agent.from_config(tmp_path / "brain" / "brain.yaml") as agent:
        agent.brain_remember("lite agents remember too", "fact")
        assert agent.brain_recall("lite remember")["results"][0]["text"].startswith("lite agents")
        s = agent.brain_session("start", "s1")
        assert s["mental_models"] == {}
        assert agent.brain_status()["ok"] is True


# ── brief --hook ─────────────────────────────────────────────────────────────


def test_brief_hook_injects_and_logs(tmp_path: Path) -> None:
    import json

    from brain_core.agent import Agent

    runner.invoke(app, ["init", "bot", "--path", str(tmp_path), "--lite"])
    (tmp_path / "brain" / "vault" / "daily_brief.md").write_text(
        "# Daily Brief — 2026-11-03\n\n- x\n"
    )
    r = runner.invoke(
        app, ["brief", "--hook", "--path", str(tmp_path)], input=json.dumps({"session_id": "c1"})
    )
    assert r.exit_code == 0, r.stdout
    out = json.loads(r.stdout)["hookSpecificOutput"]
    assert out["hookEventName"] == "SessionStart"
    assert "Daily Brief — 2026-11-03" in out["additionalContext"]
    with Agent.from_config(tmp_path / "brain" / "brain.yaml") as agent:
        assert agent.recent_events(event_type="brief_injected")[0].payload["session_id"] == "c1"
        assert agent.brain_session("start", "s1")["brief"].startswith("injected at SessionStart")
    plain = runner.invoke(app, ["brief", "--path", str(tmp_path)])
    assert plain.stdout.startswith("# Daily Brief")


def test_brief_hook_caps_what_it_injects(tmp_path: Path) -> None:
    import json

    runner.invoke(app, ["init", "bot", "--path", str(tmp_path), "--lite"])
    brief = tmp_path / "brain" / "vault" / "daily_brief.md"
    brief.write_text("# Daily Brief — 2026-11-03\n\n" + "- a long line of the brief\n" * 2000)
    r = runner.invoke(app, ["brief", "--hook", "--path", str(tmp_path)], input="{}")
    ctx = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
    assert len(ctx) // 4 < 3100 and "brief cut at 3000 tokens" in ctx and str(brief) in ctx
    plain = runner.invoke(app, ["brief", "--path", str(tmp_path)])
    assert len(plain.stdout) > 40_000, "the file and the plain command are never cut"


def test_doctor_names_a_backup_that_holds_text_the_mask_would_hide(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`--remask` rewrote brain.db while the migration backups kept the old rows, and nothing
    said so (audit 2026-11-23, F1). Doctor names each such backup and never edits one."""
    import json

    from brain_core import Agent
    from brain_core.backup import backup_db, stamp
    from brain_core.stores import transcripts

    out = tmp_path / "agent"
    runner.invoke(app, ["init", "Atlas", "--path", str(out), "--lite"])
    yaml = out / "brain" / "brain.yaml"
    yaml.write_text(
        yaml.read_text().replace("transcripts: ~/.claude/projects", f"transcripts: {tmp_path}/p")
    )
    assert "  backups    " not in runner.invoke(app, ["doctor", str(out)]).stdout, "none yet"
    folder = transcripts.project_dir(tmp_path / "p", out)
    folder.mkdir(parents=True)
    key = "ghp_" + "a1B2" * 9
    row = {"type": "user", "uuid": "u1", "sessionId": "old", "timestamp": "2026-10-03T10:00:00Z"}
    said = {**row, "message": {"content": f"key {key}"}}
    (folder / "old.jsonl").write_text(json.dumps(said) + "\n")
    with Agent.from_config(yaml) as agent:
        with monkeypatch.context() as m:
            m.setattr(transcripts, "redact", lambda text: text)
            assert transcripts.index(agent.db, tmp_path / "p", out)["added"] == 1
        kept = backup_db(agent.db, agent.data_dir / "backups", stamp())
    was = kept.read_bytes()
    fixed = runner.invoke(app, ["doctor", str(out), "--remask"]).stdout
    assert "  remasked   1 transcript index row(s)" in fixed, fixed
    report = runner.invoke(app, ["doctor", str(out)]).stdout
    assert "  unmasked   0 transcript index row(s)" in report, report
    line = next(ln for ln in report.splitlines() if ln.startswith("  backups    "))
    assert f"{kept.name} (1)" in line and "never edits a backup" in line, line
    assert kept.read_bytes() == was, "a backup is never rewritten"


def test_cli_derive_off_says_how_to_turn_it_on(tmp_path: Path) -> None:
    from brain_core.cli.init import init_agent

    init_agent("Atlas", tmp_path / "atlas", False, user="Ada")
    r = runner.invoke(app, ["derive", "--path", str(tmp_path / "atlas")])
    assert r.exit_code == 0, r.output
    assert "derive is off: add a derive: block to brain.yaml" in r.output


def _derive_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake: object) -> Path:
    """An agent with one session to read; returns its inbox."""
    from datetime import UTC, datetime

    from brain_core import derive
    from tests.unit.test_derive import SAID, make, session, vault_of

    agent = make(tmp_path)
    session(tmp_path, agent, SAID, at=datetime.now(UTC))
    monkeypatch.setattr(derive, "runner_for", lambda agent: fake)
    return vault_of(agent).root / agent.config.session.inbox


def test_cli_derive_dry_run_prints_lines(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit.test_derive import ITEM, Fake

    inbox = _derive_cli(tmp_path, monkeypatch, Fake([ITEM]))
    held = inbox.read_bytes() if inbox.exists() else None
    r = runner.invoke(app, ["derive", "--path", str(tmp_path / "atlas"), "--dry-run"])
    assert r.exit_code == 0, r.output
    assert "- derive proposal (" in r.output and "[decision] Releases ship on Fridays." in r.output
    assert "derived: 1 call(s), 1 to stage (dry run), dropped 0 unquoted, 0 wider, " in r.output
    assert (inbox.read_bytes() if inbox.exists() else None) == held


def test_cli_dry_run_says_how_many_it_would_stage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_derive import ITEM, Fake

    wider = ITEM | {"kind": "fact", "text": "Releases ship from ~/work/app on Fridays."}
    inbox = _derive_cli(tmp_path, monkeypatch, Fake([ITEM, wider]))
    held = inbox.read_bytes() if inbox.exists() else None
    r = runner.invoke(app, ["derive", "--path", str(tmp_path / "atlas"), "--dry-run"])
    assert r.exit_code == 0, r.output
    assert "1 to stage (dry run)" in r.output and "0 staged" not in r.output
    assert "1 wider" in r.output
    assert (inbox.read_bytes() if inbox.exists() else None) == held


def test_cli_says_when_the_call_cap_left_a_backlog(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import UTC, datetime

    from brain_core import derive
    from tests.unit.test_derive import Fake, make, session

    agent = make(tmp_path, {"calls": 1})
    rows = [("user", f"row {i} " + "word " * 400) for i in range(30)]  # two chunks
    session(tmp_path, agent, rows, at=datetime.now(UTC))
    monkeypatch.setattr(derive, "runner_for", lambda agent: Fake())
    r = runner.invoke(app, ["derive", "--path", str(tmp_path / "atlas")])
    assert r.exit_code == 0, r.output
    assert "the call cap was reached; older sessions wait for the next run" in r.output


def test_cli_derive_stages_a_proposal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit.test_derive import ITEM, Fake

    inbox = _derive_cli(tmp_path, monkeypatch, Fake([ITEM]))
    r = runner.invoke(app, ["derive", "--path", str(tmp_path / "atlas")])
    assert r.exit_code == 0, r.output
    assert "derived: 1 call(s), 1 staged" in r.output
    lines = inbox.read_text(encoding="utf-8").splitlines()
    assert sum(ln.startswith("- derive proposal (") for ln in lines) == 1


def test_cli_derive_failure_exits_non_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit.test_derive import Fake

    _derive_cli(tmp_path, monkeypatch, Fake(error="no claude"))
    r = runner.invoke(app, ["derive", "--path", str(tmp_path / "atlas")])
    assert r.exit_code == 1
    assert "derive failed: no claude" in r.output


def test_cli_derive_names_an_old_transcript(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import os
    import time

    from tests.unit.test_derive import Fake

    inbox = _derive_cli(tmp_path, monkeypatch, Fake())
    path = next((tmp_path / "projects").rglob("*.jsonl"))
    t = time.time() - 30 * 86400
    os.utime(path, (t, t))
    r = runner.invoke(app, ["derive", "--path", str(tmp_path / "atlas"), "--transcript", str(path)])
    assert r.exit_code == 0, r.output
    assert f"\nskipped: {path.name} is older than the start date 20" in "\n" + r.output
    assert not inbox.exists() or "derive proposal" not in inbox.read_text(encoding="utf-8")


def test_cli_derive_refuses_a_missing_transcript(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_derive import Fake

    _derive_cli(tmp_path, monkeypatch, Fake())
    for bad in (tmp_path / "missing.jsonl", tmp_path):  # mistyped, or a folder
        args = ["derive", "--path", str(tmp_path / "atlas"), "--transcript", str(bad)]
        assert runner.invoke(app, args).exit_code == 2
    with Agent.from_config(tmp_path / "atlas" / "brain" / "brain.yaml") as agent:
        assert agent.recent_events(event_type="derive_error") == []


def test_cli_dream_off_says_how_to_turn_it_on(tmp_path: Path) -> None:
    from brain_core.cli.init import init_agent

    init_agent("Atlas", tmp_path / "atlas", False, user="Ada")
    r = runner.invoke(app, ["dream", "--path", str(tmp_path / "atlas")])
    assert r.exit_code == 0, r.output
    assert "dream is off: add a dream: block to brain.yaml" in r.output


def _dream_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake: object) -> Path:
    """An agent with two related facts; returns its inbox."""
    from brain_core import dream
    from tests.unit.test_dream import make, related, vault_of

    agent = make(tmp_path)
    related(agent)
    monkeypatch.setattr(dream, "runner_for", lambda agent: fake)
    return vault_of(agent).root / agent.config.session.inbox


def test_cli_dream_dry_run_prints_lines(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit.test_dream import PATTERN, Fake

    inbox = _dream_cli(tmp_path, monkeypatch, Fake(PATTERN))
    held = inbox.read_bytes() if inbox.exists() else None
    r = runner.invoke(app, ["dream", "--path", str(tmp_path / "atlas"), "--dry-run"])
    assert r.exit_code == 0, r.output
    assert "- dream proposal (" in r.output and "[pattern] Moves the deploy window" in r.output
    assert "dreamed: 1 group(s), 0 staged, dropped 0 invalid, 0 known, 0 secret" in r.output
    assert (inbox.read_bytes() if inbox.exists() else None) == held


def test_cli_dream_failure_exits_non_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit.test_dream import Fake

    _dream_cli(tmp_path, monkeypatch, Fake(error="no claude"))
    r = runner.invoke(app, ["dream", "--path", str(tmp_path / "atlas")])
    assert r.exit_code == 1
    assert "dream failed: no claude" in r.output


def test_cli_weekly_prints_the_dream(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit.test_dream import PATTERN, Fake

    _dream_cli(tmp_path, monkeypatch, Fake(PATTERN))
    r = runner.invoke(app, ["weekly", str(tmp_path / "atlas")])
    assert r.exit_code == 0, r.output
    assert "dream: 1 group(s), 1 staged\n" in r.output
