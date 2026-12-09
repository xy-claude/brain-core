"""The memory constellation: core records as stars, four link types between them."""

from __future__ import annotations

import base64
import html
import json
import re
import struct
import sys
from collections import Counter
from datetime import date
from importlib.resources import files
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from brain_core import Agent, __version__, update
from brain_core.cli.main import app
from brain_core.embed import FakeEmbedder
from brain_core.graph_view import (
    MemoryGraph,
    MemoryLink,
    MemoryNode,
    build_memory_graph,
    render_memory_page,
    update_button,
    write_memory_page,
)
from brain_core.remember import brain_remember
from brain_core.storage import Database
from brain_core.stores import VaultStore
from brain_core.stores.index import RecordIndex
from brain_core.stores.vectors import VectorIndex


def add(
    db: Database,
    rid: str,
    kind: str,
    text: str,
    *,
    date: str = "2026-01-02",
    domain: str = "",
    path: str = "facts.md",
) -> None:
    record = {"id": rid, "kind": kind, "text": text, "date": date, "domain": domain, "path": path}
    db.execute(
        "INSERT INTO records_fts (body, keys, store, kind, path, rid, record) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (text, "", "vault", kind, path, rid, json.dumps(record)),
    )


def vec(db: Database, rid: str, v: tuple[float, ...], model: str = "m") -> None:
    db.execute(
        "INSERT INTO record_vectors (record_id, model, dim, text_hash, vec) VALUES (?, ?, ?, ?, ?)",
        (rid, model, len(v), "h", struct.pack(f"<{len(v)}f", *v)),
    )


def relation(db: Database, s: str, p: str, o: str) -> None:
    db.execute(
        "INSERT INTO relations (id, subject, predicate, object) VALUES (?, ?, ?, ?)",
        (f"{s}{p}{o}", s, p, o),
    )


def pairs(g: MemoryGraph, kind: str) -> set[tuple[str, str]]:
    out: set[tuple[str, str]] = set()
    for link in g.links:
        if link.type == kind:
            a, b = sorted((link.source, link.target))
            out.add((a, b))
    return out


def test_core_kinds_only(db: Database) -> None:
    add(db, "r1", "fact", "Project Atlas uses SQLite")
    add(db, "r2", "note", "Reviewed the export")
    add(db, "r3", "knowledge", "SQLite has WAL mode")
    g = build_memory_graph(db, vectors=None)
    assert [(n.id, n.kind) for n in g.nodes] == [("r1", "fact")]


def test_groups_and_labels(db: Database) -> None:
    add(db, "d1", "decision", "Keep one database per tenant", path="decisions_log.md")
    add(db, "f1", "fact", "Atlas stores rows in SQLite", domain="storage")
    add(db, "f2", "fact", "Atlas ships weekly", domain="YYYY-MM-DD — Title")
    add(db, "f3", "fact", "x" * 150)
    add(db, "f4", "fact", "**bold** and [[Atlas]] use `code`")
    nodes = {n.id: n for n in build_memory_graph(db, vectors=None).nodes}
    assert nodes["d1"].group == "Decisions"
    assert nodes["f1"].group == "storage"
    assert nodes["f2"].group == "Facts"
    assert len(nodes["f3"].label) == 111 and nodes["f3"].label.endswith("…")
    assert nodes["f4"].label == "bold and Atlas use code"
    assert (nodes["d1"].kind, nodes["d1"].file, nodes["d1"].date) == (
        "decision",
        "decisions_log.md",
        "2026-01-02",
    )


def test_sections_by_kind(db: Database) -> None:
    add(db, "d1", "decision", "Keep one database per tenant")
    add(db, "e1", "episode", "Moved the shop to Postgres")
    add(db, "f1", "fact", "The shop runs on Postgres", domain="system")
    add(db, "c1", "correction", "Check the port before a move")
    add(db, "p1", "pattern", "Measure before claiming", domain="system")
    add(db, "f2", "fact", "The shop listened on port 5432", domain="storage")
    relation(db, "[[Shop]]", "uses", "[[Postgres]]")
    p = payload(render_memory_page(build_memory_graph(db, vectors=None, retired={"f2"}), "t"))
    listed = [(sec, sorted(p["names"][str(i)] for i in ix)) for sec, ix in p["sections"]]
    # the patterns' "system" is a Lessons topic of its own, apart from the facts' "system"
    assert listed == [
        ("Experiences", ["Decisions", "Episodes"]),
        ("Facts", ["system"]),
        ("Lessons", ["Corrections", "system"]),
        ("Entities", ["Entities"]),
        ("Retired", ["Retired"]),
    ]
    assert sorted(i for _sec, ix in p["sections"] for i in ix) == list(range(len(p["names"])))


def test_case_twins_merge_within_a_section(db: Database) -> None:
    domains = ["system", "System", "system", "business", "Businesses", "business"]
    domains += ["cases", "case", "processing", "process"]
    for i, domain in enumerate(domains):
        add(db, f"f{i}", "fact", f"fact {i}", domain=domain)
    add(db, "p1", "pattern", "Measure before claiming", domain="System")
    stars = build_memory_graph(db, vectors=None).nodes
    assert Counter(n.group for n in stars if n.kind == "fact") == {
        "system": 3,  # the spelling most stars carry
        "business": 3,
        "cases": 2,  # a tie: the first written
        "processing": 1,  # not a plural of "process"
        "process": 1,
    }
    assert [n.group for n in stars if n.kind == "pattern"] == ["System"]  # another section


def test_semantic_links(db: Database) -> None:
    for rid, v in [
        ("r1", (1.0, 0.0)),
        ("r2", (0.99, 0.1)),
        ("r3", (0.0, 1.0)),
        ("r4", (0.1, 0.99)),
    ]:
        add(db, rid, "fact", f"memory {rid}", date=f"2026-01-0{rid[1]}")
        vec(db, rid, v)
    # a session note nearer to r1 and r2 than they are to each other: not a star, not a neighbour
    add(db, "n1", "note", "a session note", date="2026-02-01")
    vec(db, "n1", (1.0, 0.05))
    g = build_memory_graph(db, vectors=VectorIndex(db, FakeEmbedder("m")).matrix(), k=1)
    assert pairs(g, "semantic") == {("r1", "r2"), ("r3", "r4")}
    assert g.notes == []


def test_other_model_vectors_ignored(db: Database) -> None:
    add(db, "r1", "fact", "one")
    add(db, "r2", "fact", "two")
    vec(db, "r1", (1.0, 0.0), model="m")
    vec(db, "r2", (1.0, 0.0), model="other")
    ids, matrix = VectorIndex(db, FakeEmbedder("m")).matrix()
    assert ids == ["r1"]
    assert matrix is not None and matrix.shape == (1, 2)


def test_no_vectors_store_skips_semantic(db: Database) -> None:
    add(db, "r1", "fact", "one")
    add(db, "r2", "fact", "two")
    g = build_memory_graph(db, vectors=None)
    assert pairs(g, "semantic") == set()
    assert g.notes == ["semantic: skipped, no vectors store"]


def test_numpy_missing_skips_semantic(db: Database, monkeypatch: pytest.MonkeyPatch) -> None:
    add(db, "r1", "fact", "Atlas moved to SQLite")
    add(db, "r2", "fact", "Atlas moved again")
    vec(db, "r1", (1.0, 0.0))
    vec(db, "r2", (1.0, 0.0))
    relation(db, "[[Atlas]]", "uses", "[[SQLite]]")
    vectors = VectorIndex(db, FakeEmbedder("m")).matrix()
    monkeypatch.setitem(sys.modules, "numpy", None)
    g = build_memory_graph(db, vectors=vectors)
    assert pairs(g, "semantic") == set()
    assert len(g.notes) == 1 and "brain-core-mcp[vectors]" in g.notes[0]
    assert pairs(g, "temporal") == {("r1", "r2")}
    assert ("ent:Atlas", "ent:SQLite") in pairs(g, "entity")


def test_written_through_remember(tmp_path: Path, db: Database) -> None:
    vault = VaultStore(tmp_path / "vault", owner="atlas", index=RecordIndex(db))
    brain_remember([vault], "Project Atlas uses SQLite", "fact")
    vault.read("fact", "atlas")  # a search brings the index in line with the files
    g = build_memory_graph(db, vectors=None)
    assert [n.label for n in g.nodes if n.kind == "fact"] == ["Project Atlas uses SQLite"]


def test_knn_crosses_block_boundaries(db: Database) -> None:
    for i, v in enumerate([(1.0, 0.0), (0.98, 0.2), (0.9, 0.44), (0.2, 0.98), (0.0, 1.0)]):
        add(db, f"r{i}", "fact", f"memory {i}", date=f"2026-01-0{i + 1}")
        vec(db, f"r{i}", v)
    vectors = VectorIndex(db, FakeEmbedder("m")).matrix()
    small = build_memory_graph(db, vectors=vectors, block=2)
    whole = build_memory_graph(db, vectors=vectors, block=512)
    assert pairs(small, "semantic") == pairs(whole, "semantic") != set()


def test_temporal_chain(db: Database) -> None:
    add(db, "r1", "fact", "one", date="2026-01-02")
    add(db, "r2", "fact", "two", date="2026-01-02")
    add(db, "r3", "decision", "three", date="2026-01-02")
    add(db, "r4", "fact", "four", date="2026-01-03")
    assert pairs(build_memory_graph(db, vectors=None), "temporal") == {("r1", "r2"), ("r2", "r3")}


def test_entity_links(db: Database) -> None:
    relation(db, "[[Atlas]]", "uses", "[[SQLite]]")
    relation(db, "[[API]]", "serves", "[[Atlas]]")
    add(db, "f1", "fact", "Atlas moved to SQLite behind the API")
    add(db, "f2", "fact", "Deploy atlas-v2 on Friday", date="2026-01-03")
    g = build_memory_graph(db, vectors=None)
    stars = {n.id: n for n in g.nodes}
    assert {"ent:Atlas", "ent:SQLite", "ent:API"} <= stars.keys()
    assert stars["ent:Atlas"].group == "Entities" and stars["ent:Atlas"].label == "Atlas"
    assert pairs(g, "entity") == {
        ("ent:Atlas", "ent:SQLite"),
        ("ent:API", "ent:Atlas"),
        ("ent:Atlas", "f1"),
        ("ent:SQLite", "f1"),
    }


def test_causal_links_resolve_only(db: Database) -> None:
    new, old = "a" * 16 + "1111", "b" * 16 + "2222"
    add(db, new, "fact", "Atlas uses Postgres", date="2026-01-03")
    add(db, old, "fact", "Atlas uses SQLite")
    for n, o, kind in [(new[:16], old[:16], "supersedes"), (new[:16], "c" * 16, "was")]:
        db.execute(
            "INSERT INTO record_links (new_rid, old_rid, kind, line_occ) VALUES (?, ?, ?, ?)",
            (n, o, kind, "x"),
        )
    assert pairs(build_memory_graph(db, vectors=None), "causal") == {(new, old)}


def test_empty_brain(db: Database) -> None:
    g = build_memory_graph(db, vectors=None)
    assert (g.nodes, g.links) == ([], [])
    # a vectors store with nothing in it yet is not "no vectors store"
    g = build_memory_graph(db, vectors=([], None))
    assert (g.nodes, g.links) == ([], [])
    assert g.notes == ["semantic: skipped, no stored vectors"]


def payload(page: str) -> Any:
    head = '<script id="graphify-data" type="application/json">'
    return json.loads(page.split(head, 1)[1].split("</script>", 1)[0])


def test_page_payload_round_trip() -> None:
    graph = MemoryGraph(
        [
            MemoryNode("r1", "Atlas uses SQLite", "fact", "storage", "2026-01-02", "facts.md"),
            MemoryNode("d1", "Keep one database", "decision", "Decisions", "2026-01-02", "d.md"),
            MemoryNode("ent:Atlas", "Atlas", "entity", "Entities", "", "relations.md"),
        ],
        [MemoryLink("d1", "r1", "temporal"), MemoryLink("ent:Atlas", "r1", "entity")],
    )
    page = render_memory_page(graph, "Atlas memory")
    p = payload(page)
    assert p["v"] == 2 and p["title"] == "Atlas memory"
    assert len(p["nodes"]) == 3
    assert [p["names"][str(n[1])] for n in p["nodes"]] == ["storage", "Decisions", "Entities"]
    assert p["terms"]["groups"] == "Topics" and p["terms"]["nodes"] == "Memories"
    assert p["sections"] == [["Experiences", [1]], ["Facts", [0]], ["Entities", [2]]]
    label, _group, file, day, kind = p["nodes"][0]
    assert (label, p["files"][file], day, p["types"][kind]) == (
        "Atlas uses SQLite",
        "facts.md",
        "2026-01-02",
        "fact",
    )
    ls = p["links"]
    assert [
        (p["nodes"][ls[i]][0], p["nodes"][ls[i + 1]][0], p["rels"][ls[i + 2]])
        for i in range(0, len(ls), 3)
    ] == [
        ("Keep one database", "Atlas uses SQLite", "temporal"),
        ("Atlas", "Atlas uses SQLite", "entity"),
    ]
    assert '<meta name="generator" content="brain-core memory-constellation">' in page


def test_payload_counts_memories() -> None:
    graph = MemoryGraph(
        [
            MemoryNode("r1", "Atlas uses SQLite", "fact", "storage", "2026-01-02", "facts.md"),
            MemoryNode("r2", "Atlas ships weekly", "fact", "Facts", "2026-01-02", "facts.md"),
            MemoryNode("d1", "Keep one database", "decision", "Decisions", "2026-01-02", "d.md"),
            MemoryNode("ent:Atlas", "Atlas", "entity", "Entities", "", "relations.md"),
            MemoryNode("ent:SQLite", "SQLite", "entity", "Entities", "", "relations.md"),
        ],
        [],
    )
    p = payload(render_memory_page(graph, "t"))
    assert p["counts"] == {"nodes": 3}
    assert p["terms"]["stars"] == "stars"


def test_script_breakout_escaped() -> None:
    label = '</script><!--"x"'
    graph = MemoryGraph([MemoryNode("r1", label, "fact", "Facts", "2026-01-02", "facts.md")], [])
    page = render_memory_page(graph, "t")
    assert page.count("</script>") == 2
    assert "\\u003c/script>\\u003c!--" in page
    assert payload(page)["nodes"][0][0] == label


def test_title_escaped() -> None:
    page = render_memory_page(MemoryGraph([], []), "A & <B>")
    assert "<title>A &amp; &lt;B&gt;</title>" in page


def test_viewer_asset_inlined() -> None:
    js = files("brain_core.viewer").joinpath("constellation.js").read_text(encoding="utf-8")
    assert len(js) > 1000
    page = render_memory_page(MemoryGraph([], []), "t")
    assert re.sub(r"</script", r"<\\/script", js, flags=re.IGNORECASE) in page


def test_viewer_has_update_button_not_share() -> None:
    js = files("brain_core.viewer").joinpath("constellation.js").read_text(encoding="utf-8")
    assert 'Ne.update&&(0,yt.jsxs)("button",{id:"brain-update"' in js  # a viewer re-sync drops it
    assert 'className:Ne.update.newer?"glow":void 0,disabled:!Ne.update.command,' in js
    assert 'Ne.update.newer&&(0,yt.jsx)("span",{className:"orbit","aria-hidden":"true"})' in js
    assert "@keyframes orbit" in render_memory_page(MemoryGraph([], []), "t")
    assert 'title:x("exportSvgTitle")' not in js
    assert "update" not in payload(render_memory_page(MemoryGraph([], []), "t"))


def test_sidebar_links_the_repo() -> None:
    js = files("brain_core.viewer").joinpath("constellation.js").read_text(encoding="utf-8")
    # beside the title, at the right end of the sidebar's top row; a viewer re-sync drops it
    assert (
        'children:Xe.title}),(0,O.jsx)("a",{className:"gc-repo",'
        'href:"https://github.com/xy-claude/brain-core",target:"_blank",rel:"noopener noreferrer",'
    ) in js
    assert ".gc-repo { display:flex;" in js


def test_page_fetches_no_logo() -> None:
    js = files("brain_core.viewer").joinpath("constellation.js").read_text(encoding="utf-8")
    # the logo was for the SVG export 0.23.3 removed; from file:// its fetch is a console error.
    # The export code went with it: a viewer re-sync brings both back
    assert "logo.png" not in js and "hindsight-constellation.svg" not in js


def test_page_is_dark_only() -> None:
    js = files("brain_core.viewer").joinpath("constellation.js").read_text(encoding="utf-8")
    assert "function rS(){return[!0]}" in js and 't?"Light":"Dark"' not in js  # no toggle
    page = render_memory_page(MemoryGraph([], []), "t")
    assert page.startswith('<!doctype html><html lang="en" class="dark">')  # the canvas reads it


def test_page_has_the_mark_as_tab_icon() -> None:
    page = render_memory_page(MemoryGraph([], []), "t")
    icon = re.search(
        r'<link rel="icon" type="image/svg\+xml" href="data:image/svg\+xml;base64,([^"]+)">', page
    )
    mark = files("brain_core.viewer").joinpath("mark.svg").read_bytes()
    assert icon and base64.b64decode(icon[1]) == mark and mark.startswith(b"<svg")


def test_update_button_from_daily_check(tmp_path: Path) -> None:
    newer = ".".join([*__version__.split(".")[:-1], str(int(__version__.split(".")[-1]) + 1)])
    b = update_button(tmp_path)
    assert (b["newer"], b["label"], b["command"]) == (
        "",
        f"brain-core {__version__}",
        "brain update",
    )
    assert "no PyPI check yet" in b["title"]
    (tmp_path / "update.json").write_text(json.dumps({"checked": "2026-12-07", "latest": newer}))
    b = update_button(tmp_path)
    assert (b["newer"], b["label"], b["command"]) == (
        newer,
        f"Update to {newer}",
        "brain update --apply",
    )
    assert "2026-12-07" in b["title"] and __version__ in b["title"]
    (tmp_path / "update.json").write_text(json.dumps({"latest": __version__}))
    b = update_button(tmp_path)
    assert (b["newer"], b["command"]) == ("", ""), "up to date: nothing to copy, button disabled"
    assert "nothing newer" in b["title"] and "Click" not in b["title"]
    (tmp_path / "update.json").write_text(json.dumps({"latest": "soon"}))
    assert update_button(tmp_path)["command"] == "brain update", "not a version: no claim"
    (tmp_path / "update.json").write_text("[1]")
    assert update_button(tmp_path)["command"] == "brain update", "a damaged file is no update"


def _next(version: str) -> str:
    *head, last = version.split(".")
    return ".".join([*head, str(int(last) + 1)])


def test_restart_button_when_a_newer_install_is_on_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # `brain update` replaced the code under a running server: it needs a restart, not an update
    newer = _next(__version__)
    monkeypatch.setattr(update, "installed", lambda: newer)
    (tmp_path / "update.json").write_text(json.dumps({"checked": "2026-12-10", "latest": newer}))
    b = update_button(tmp_path)
    assert (b["newer"], b["label"], b["command"]) == (newer, f"Restart to run {newer}", "")
    assert f"written by brain-core {__version__}; {newer} is installed" in b["title"]
    assert "Restart Claude Code and the Claude desktop app" in b["title"]
    newest = _next(newer)  # a release newer than the install still asks for the update first
    (tmp_path / "update.json").write_text(json.dumps({"checked": "2026-12-10", "latest": newest}))
    assert update_button(tmp_path)["label"] == f"Update to {newest}"
    monkeypatch.setattr(update, "installed", lambda: "")  # no install found: the running one
    assert update_button(tmp_path)["label"] == f"Update to {newest}"


def test_page_asks_pypi_when_the_check_is_stale(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg, data = two_facts(tmp_path)
    newer, asked = _next(__version__), list[float]()

    def latest(timeout: float = 5.0) -> str:
        asked.append(timeout)
        return newer

    monkeypatch.setattr(update, "latest", latest)
    (data / "update.json").write_text(json.dumps({"checked": "2026-12-01", "latest": __version__}))
    with Agent.from_config(cfg) as agent:
        path, _graph = write_memory_page(agent)
    assert len(asked) == 1 and asked[0] < 5  # a short wait: a session end runs this
    assert payload(path.read_text())["update"]["label"] == f"Update to {newer}"
    assert update.remembered(data) == (newer, date.today().isoformat())
    with Agent.from_config(cfg) as agent:  # checked today: not again
        write_memory_page(agent)
    assert len(asked) == 1
    (data / "update.json").write_text(json.dumps({"checked": "2026-12-01", "latest": __version__}))
    cfg.write_text(cfg.read_text() + "cron: {update_check: false}\n")
    with Agent.from_config(cfg) as agent:  # switched off: never asks
        write_memory_page(agent)
    assert len(asked) == 1 and update.remembered(data)[1] == "2026-12-01"


def two_facts(tmp_path: Path) -> tuple[Path, Path]:
    """A brain.yaml with a vault holding two facts of one day, and its data folder."""
    vault = tmp_path / "vault"
    vault.mkdir()
    cfg = tmp_path / "brain.yaml"
    cfg.write_text(f"name: T\nstores:\n  vault: {vault}\n")
    with Agent.from_config(cfg) as agent:
        agent.brain_remember("Project Atlas uses SQLite", "fact")
        agent.brain_remember("Release notes go out on Fridays", "fact")
        return cfg, agent.data_dir


def test_cli_graph_view(tmp_path: Path) -> None:
    cfg, data = two_facts(tmp_path)
    r = CliRunner().invoke(app, ["graph", "view", str(cfg)])
    assert r.exit_code == 0, r.output
    page = data / "memory-graph.html"  # the old layout, brain.yaml at the root
    assert page.exists()
    assert not (data / "graph.html").exists()
    assert r.output.splitlines() == [
        f"wrote {page}: 2 memories, 0 entities, 1 links (temporal 1)",
        "semantic: skipped, no vectors store",
    ]


def test_cli_graph_view_without_numpy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg, data = two_facts(tmp_path)
    cfg.write_text(cfg.read_text() + "  vectors: {model: m}\n")  # a vectors store, no numpy
    monkeypatch.setitem(sys.modules, "numpy", None)
    r = CliRunner().invoke(app, ["graph", "view", str(cfg)])
    assert r.exit_code == 0, r.output
    assert (data / "memory-graph.html").exists()
    assert "semantic: skipped, numpy not installed (brain-core-mcp[vectors])" in r.output


def test_page_in_data_dir_without_config_path(tmp_path: Path) -> None:
    cfg, data = two_facts(tmp_path)
    with Agent.from_config(cfg) as agent:
        bare = Agent(agent.config, agent.db, data)  # an agent built without a brain.yaml path
        path, _graph = write_memory_page(bare)
    assert path == data / "memory-graph.html"
    assert payload(path.read_text())["title"] == "T's Brain"  # no folder to name: its name
    assert payload(path.read_text())["update"] == update_button(data)


def test_retired_star_grouped_and_hidden(tmp_path: Path) -> None:
    cfg, _data = two_facts(tmp_path)
    with Agent.from_config(cfg) as agent:
        a = "The orders database for the shop listens on port 5432"
        b = "The orders database for the shop now listens on port 6432 after the move"
        agent.brain_remember(a, "fact")
        old = agent.brain_remember(b, "fact")["possible_change"]["id"][:16]
        agent.brain_remember(b, "fact", supersedes=old)
        agent.brain_recall("orders database port")  # the sync reads the supersedes line
        path, graph = write_memory_page(agent)
    stars = {n.id[:16]: n for n in graph.nodes}
    assert stars[old].group == "Retired"
    assert all(n.group != "Retired" for n in graph.nodes if n.id[:16] != old)
    assert any(old in (e.source[:16], e.target[:16]) for e in graph.links if e.type == "causal")
    assert payload(path.read_text())["hide"] == ["Retired"]


def test_brain_retire_hides_a_star_and_its_relation(tmp_path: Path) -> None:
    cfg, _data = two_facts(tmp_path)
    with Agent.from_config(cfg) as agent:
        agent.brain_remember("", "relation", subject="Shop App", predicate="USES", object="Kafka")
        found = agent.brain_recall("release notes fridays shop app kafka", fmt="detailed")
    ids = {r["text"]: r["id"] for r in found["results"]}
    fact = ids["Release notes go out on Fridays"]
    rel = next(i for t, i in ids.items() if "Kafka" in t)
    for rid in (fact, rel):
        r = CliRunner().invoke(app, ["retire", rid[:12], "--path", str(cfg), "--reason", "wrong"])
        assert r.exit_code == 0, r.output
    with Agent.from_config(cfg) as agent:
        _path, graph = write_memory_page(agent)
    assert {n.id: n.group for n in graph.nodes}[fact] == "Retired"
    assert pairs(graph, "entity") == set()  # the retired relation draws no link
    r = CliRunner().invoke(app, ["retire", fact[:12], "--undo", "--path", str(cfg)])
    assert r.exit_code == 0, r.output
    with Agent.from_config(cfg) as agent:
        _path, graph = write_memory_page(agent)
    assert {n.id: n.group for n in graph.nodes}[fact] != "Retired"


def test_rejected_relation_dropped(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    cfg = tmp_path / "brain.yaml"
    cfg.write_text(f"name: T\nstores:\n  vault: {vault}\n")
    with Agent.from_config(cfg) as agent:
        for p, o in (("USES: queue", "Kafka"), ("USES: cache", "Redis")):
            agent.brain_remember("", "relation", subject="Shop App", predicate=p, object=o)
    held = (vault / "relations.md").read_text().splitlines()
    line = next(x for x in held if "Kafka" in x).removeprefix("- ").split(" (")[0]
    (vault / "claim_reviews.md").write_text(f"# Claim reviews\n\n- reject: {line} | never used\n")
    with Agent.from_config(cfg) as agent:
        agent.brain_recall("what does the shop app use")  # the sync reads the review
        g = build_memory_graph(agent.db, vectors=None)
        assert pairs(g, "entity") == {("ent:Redis", "ent:Shop App")}
        assert "ent:Kafka" not in {n.id for n in g.nodes}
        # the rejection takes the relation, not the name: a memory that names it keeps its star
        agent.brain_remember("Kafka was tried for the order queue and dropped", "fact")
        g = build_memory_graph(agent.db, vectors=None)
    fact = next(n.id for n in g.nodes if n.kind == "fact")
    assert pairs(g, "entity") == {
        ("ent:Redis", "ent:Shop App"),
        (min(fact, "ent:Kafka"), max(fact, "ent:Kafka")),
    }


def test_old_layout_page_in_data_dir(tmp_path: Path) -> None:
    cfg, data = two_facts(tmp_path)  # brain.yaml at the project root: nothing ignores a page there
    with Agent.from_config(cfg) as agent:
        path, _graph = write_memory_page(agent)
    assert path == data / "memory-graph.html" and path.exists()
    assert not (cfg.parent / "memory-graph.html").exists()
    assert payload(path.read_text())["title"] == f"{tmp_path.name}'s Brain"


def test_brain_folder_page_beside_yaml(tmp_path: Path) -> None:
    (tmp_path / "brain").mkdir()
    cfg, _data = two_facts(tmp_path / "brain")
    with Agent.from_config(cfg) as agent:
        path, _graph = write_memory_page(agent)
    assert path == cfg.parent / "memory-graph.html" and path.exists()
    title = f"{tmp_path.name}'s Brain"  # the folder that holds brain/, not the agent's name
    page = path.read_text()
    assert payload(page)["title"] == title
    assert f"<title>{html.escape(title)}</title>" in page


def test_template_ignores_memory_graph() -> None:
    lines = files("brain_core").joinpath("templates/agent/_gitignore").read_text().splitlines()
    assert "memory-graph.html" in lines
