"""brain doctor --usage (0.19.0): the usage report from metrics and events, numbers only."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from typer.testing import CliRunner

from brain_core import Agent
from brain_core.cli.main import app
from brain_core.mcp import server
from brain_core.status import usage


def test_usage_counts_calls_stages_misses_and_clean_ends(tmp_path: Path) -> None:
    (tmp_path / "vault").mkdir()
    (tmp_path / "vault" / "facts.md").write_text("# Facts\n\n## S\n- The gateway is on 7001\n")
    (tmp_path / "brain.yaml").write_text("name: T\nstores:\n  vault: ./vault\n")
    with Agent.from_config(tmp_path / "brain.yaml") as agent:
        agent.brain_session("start")
        for q in ("gateway", "who signed the lease for the new warehouse"):

            def ask(q: str = q) -> dict[str, Any]:
                return agent.brain_recall(q)

            server._timed(agent, "brain_recall", ask)
        agent.brain_session("end")
        u = usage(agent)
    r = u["tools"]["brain_recall"]
    assert r["calls"] == 2 and r["p50_ms"] >= 0 and r["p95_tokens"] > 0
    assert "total" in u["recall_stages_p50_ms"]
    assert u["misses"] == 1 and u["repairs"] == 0
    assert u["session_starts"] == 1 and u["session_ends"] == 1
    assert "lease" not in json.dumps(u), "no question text in the report"
    out = CliRunner().invoke(app, ["doctor", str(tmp_path), "--usage"])
    assert out.exit_code == 0 and "brain_recall" in out.output and "repairs 0" in out.output
