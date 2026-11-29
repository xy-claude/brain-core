"""0.19.0 measurement: the time of each recall stage (logged with the call, numbers only), the
production-path harness, the confidence signal and the judge gated on it, and the warm-up."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from brain_core import Agent
from brain_core.config import RecallConfig, VectorsConfig
from brain_core.mcp import server
from brain_core.recall import brain_recall
from tests.eval import run_gold


def _agent(tmp_path: Path, extra: str = "") -> Agent:
    vault = tmp_path / "vault"
    vault.mkdir(exist_ok=True)
    (vault / "facts.md").write_text(
        "# Facts\n\n## System\n- The gateway listens on port 7001 for the staging cluster\n"
        "- Lunch is at noon in the small kitchen\n"
    )
    (tmp_path / "brain.yaml").write_text(f"name: T\nstores:\n  vault: ./vault\n{extra}")
    return Agent.from_config(tmp_path / "brain.yaml")


def test_each_stage_is_timed_and_logged_with_the_call(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        stages: dict[str, float] = {}
        brain_recall(agent.stores, "gateway port", timings=stages)
        assert {"store.vault", "total"} <= set(stages) and all(v >= 0 for v in stages.values())
        server._timed(agent, "brain_recall", lambda: agent.brain_recall("gateway port"))
        row = agent.db.fetchone(
            "SELECT tags FROM metrics WHERE metric_name = 'tool.brain_recall' ORDER BY rowid DESC"
        )
        assert row is not None
        tags = json.loads(row["tags"])
        assert "total" in tags["stages"], tags
        assert not any(isinstance(v, str) for v in tags["stages"].values()), "numbers only"


def _judge(calls: list[str]) -> Any:
    def run(system: str, prompt: str) -> str:
        calls.append(prompt)
        return '{"picks": [1], "status": "answered"}'

    return run


def test_a_confident_search_answers_without_the_judge_when_gated(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        calls: list[str] = []
        sure = brain_recall(
            agent.stores, "which port does the gateway listen on for staging", fmt="detailed",
            judge=_judge(calls), judge_when="low",
        )  # fmt: skip
        assert calls == [] and sure["stores"]["judge"].startswith("skipped")
        assert sure["confidence"]["unsure"] is False and sure["confidence"]["cover"] >= 0.5
        asked = "who approved the gateway budget and the hiring plan next year"
        unsure = brain_recall(
            agent.stores, asked, fmt="detailed", judge=_judge(calls), judge_when="low"
        )
        assert len(calls) == 1 and unsure["confidence"]["unsure"] is True
        always = brain_recall(
            agent.stores, "which port does the gateway listen on for staging",
            judge=_judge(calls),
        )  # fmt: skip
        assert len(calls) == 2 and always["judged"] == "answered", "the default is unchanged"
    assert RecallConfig().judge_when == "always"


def test_the_production_harness_records_ids_size_and_stages(tmp_path: Path) -> None:
    with _agent(tmp_path):
        pass
    q = tmp_path / "q.yaml"
    q.write_text("k: 5\nquestions:\n  - {q: gateway port, s: real, gold: []}\n")
    direct = run_gold.run(str(tmp_path / "brain.yaml"), str(q), today=date(2026, 11, 29))
    prod = run_gold.run(
        str(tmp_path / "brain.yaml"), str(q), today=date(2026, 11, 29), production=True
    )
    assert [r["ids"] for r in prod] == [r["ids"] for r in direct] and prod[0]["ids"]
    assert prod[0]["tokens"] > 0 and "total" in prod[0]["stages"]
    assert run_gold.corpus(str(tmp_path / "brain.yaml"))["records"] == 2


class _Embedder:
    model = "fake"

    def __init__(self) -> None:
        self.asked: list[str] = []

    def embed(self, texts: list[str], role: str = "document") -> list[bytes]:
        self.asked.append(role)
        return [b"\0" * 4 for _ in texts]

    def running(self) -> bool:
        return True


def test_a_new_server_warms_the_embed_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _agent(tmp_path) as agent:
        assert server.warm(agent) is None, "no vectors configured: nothing to warm"

        class Index:
            embedder = _Embedder()

        monkeypatch.setattr(Agent, "vectors", property(lambda self: Index()))
        t = server.warm(agent)
        assert t is not None
        t.join(5)
        assert Index.embedder.asked == ["query"]
    assert VectorsConfig().idle_minutes == 60
