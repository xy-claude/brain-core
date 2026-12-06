"""What a person takes out of plain recall (0.19.0): a relation whose claims were rejected, a
record retired with `brain retire` (reversible), and the reply says how many were left out."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from brain_core import Agent
from brain_core.cli.main import app

runner = CliRunner()


def _agent(tmp_path: Path) -> Agent:
    (tmp_path / "vault").mkdir(exist_ok=True)
    (tmp_path / "brain.yaml").write_text("name: T\nstores:\n  vault: ./vault\n")
    return Agent.from_config(tmp_path / "brain.yaml")


def _ids(out: dict[str, object]) -> list[str]:
    return [r["id"] for r in out["results"]]  # type: ignore[attr-defined]


def test_retire_takes_a_record_out_and_undo_puts_it_back_exactly(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        for said in (
            "The gateway listens on port 7001 for the staging cluster",
            "The gateway health check runs every 30 seconds",
            "The gateway logs go to the ops bucket",
        ):
            agent.brain_remember(said, "fact")
        q = "what do we know about the gateway"
        before = agent.brain_recall(q, fmt="detailed")
        target = next(r["id"] for r in before["results"] if "7001" in r["text"])
    out = runner.invoke(app, ["retire", target[:12], "--path", str(tmp_path), "--reason", "wrong"])
    assert out.exit_code == 0, out.output
    with _agent(tmp_path) as agent:
        gone = agent.brain_recall(q, fmt="detailed")
        assert target not in _ids(gone) and "1 record(s)" in gone["hidden"]
        shown = agent.brain_recall(q, fmt="detailed", hidden=True)
        assert target in _ids(shown)
    listed = runner.invoke(app, ["retire", "--list", "--path", str(tmp_path)])
    assert target[:16] in listed.output and "wrong" in listed.output
    assert (
        runner.invoke(app, ["retire", target[:12], "--undo", "--path", str(tmp_path)]).exit_code
        == 0
    )
    with _agent(tmp_path) as agent:
        back = agent.brain_recall(q, fmt="detailed")
    assert _ids(back) == _ids(before) and "hidden" not in back


def test_retire_and_undo_still_work_the_second_time(tmp_path: Path) -> None:
    # an id's last meta line wins, so a repeated retire or undo must be written, not skipped
    with _agent(tmp_path) as agent:
        agent.brain_remember("The gateway listens on port 7001 for the staging cluster", "fact")
        q = "gateway port 7001"
        target = agent.brain_recall(q, fmt="detailed")["results"][0]["id"]

    def run(*args: str) -> None:
        out = runner.invoke(app, ["retire", target[:12], *args, "--path", str(tmp_path)])
        assert out.exit_code == 0, out.output

    for args in (("--reason", "wrong"), ("--undo",), ("--reason", "wrong")):
        run(*args)
    with _agent(tmp_path) as agent:
        assert target not in _ids(agent.brain_recall(q, fmt="detailed")), "retired again"
    run("--undo")
    with _agent(tmp_path) as agent:
        assert target in _ids(agent.brain_recall(q, fmt="detailed")), "put back again"


def test_a_rejected_relation_is_left_out_of_plain_recall(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        agent.brain_remember(
            "", "relation", subject="Shop App", predicate="USES: queue", object="Kafka"
        )
        agent.brain_remember(
            "", "relation", subject="Shop App", predicate="USES: cache", object="Redis"
        )
        q = "what does the shop app use"
        rels = [r for r in agent.brain_recall(q)["results"] if r["kind"] == "relation"]
        assert len(rels) == 2
    # the line as relations.md holds it, the form a review names
    held = (tmp_path / "vault" / "relations.md").read_text().splitlines()
    line = next(x for x in held if "Kafka" in x).removeprefix("- ").split(" (")[0]
    (tmp_path / "vault" / "claim_reviews.md").write_text(
        f"# Claim reviews\n\n- reject: {line} | never used\n"
    )
    with _agent(tmp_path) as agent:
        out = agent.brain_recall(q)
        texts = [r["text"] for r in out["results"] if r["kind"] == "relation"]
        assert texts and not any("Kafka" in t for t in texts), texts
        assert "hidden" in out
        assert any("Kafka" in r["text"] for r in agent.brain_recall(q, hidden=True)["results"])


def test_retire_refuses_an_id_it_cannot_place(tmp_path: Path) -> None:
    with _agent(tmp_path) as agent:
        agent.brain_remember("The gateway listens on port 7001", "fact")
    bad = runner.invoke(app, ["retire", "zzzz", "--path", str(tmp_path)])
    assert bad.exit_code == 1 and "8 hex" in bad.output
    none = runner.invoke(app, ["retire", "0123456789ab", "--path", str(tmp_path)])
    assert none.exit_code == 1 and "0 records" in none.output


def test_the_id_a_save_returns_is_the_one_retire_takes(tmp_path: Path) -> None:
    # a decision is kept under its title: an id hashed from the bare text found no record
    with _agent(tmp_path) as agent:
        out = agent.brain_remember(
            "Adopt uv for every Python project", "decision", title="Package manager"
        )
    done = runner.invoke(app, ["retire", out["id"][:12], "--path", str(tmp_path)])
    assert done.exit_code == 0, done.output
