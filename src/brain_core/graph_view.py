"""A project's memories as a constellation: its core records as stars, four kinds of link.

Read from the project's own index (brain.db). Every fact, decision, correction, pattern and
episode is a star, and so is every entity the relations name. Links carry the four types the
viewer colours: ``semantic`` (nearest stored vectors), ``temporal`` (written the same day),
``entity`` (relations, and entity names in a record's text) and ``causal`` (supersedes).
numpy is needed only for the semantic links; without it the rest is still drawn.
"""

from __future__ import annotations

import base64
import html
import json
import re
from collections import Counter, defaultdict
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field, replace
from datetime import date
from importlib.resources import files
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING, Literal, get_args

from brain_core import update
from brain_core.storage.db import Database
from brain_core.stores.vault import VaultStore

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray

    from brain_core.agent import Agent

CORE_KINDS: tuple[str, ...] = ("fact", "decision", "correction", "pattern", "episode")
LinkType = Literal["semantic", "temporal", "entity", "causal"]
Vectors = tuple[list[str], "NDArray[np.float32] | None"]

# the viewer's words for this page; graphify pages keep "Nodes" and "Communities"
TERMS = {
    "nodes": "Memories",
    "groups": "Topics",
    "search": "Search memories, files, topics",
    "stars": "stars",  # the canvas footer counts every star, entities too
}

_GROUPS = {"decision": "Decisions", "correction": "Corrections", "episode": "Episodes"}
RETIRED = "Retired"  # a group the page starts with hidden
# the sidebar's sections, each holding its own topics: what happened (episodic memory), what is
# true (semantic), how to work (procedural), then the entities relations name
SECTIONS = {
    "decision": "Experiences",
    "episode": "Experiences",
    "fact": "Facts",
    "correction": "Lessons",
    "pattern": "Lessons",
    "entity": "Entities",
}
_ORDER = ("Experiences", "Facts", "Lessons", "Entities", RETIRED)
# relations.md lines whose every claim a person rejected, as recall reads them
_REJECTED = (
    "SELECT ce.record_id FROM claim_evidence ce JOIN claims c ON c.id = ce.claim_id "
    "WHERE ce.source_id = 'vault:relations.md' "
    "GROUP BY ce.record_id HAVING SUM(c.lifecycle <> 'rejected') = 0"
)
_MARKS = re.compile(r"\*\*|`|\[\[|\]\]")
_LABEL = 110  # characters of a star's text shown as its label
_SHORT = 16  # the short record id record_links holds (see models.py)


@dataclass(frozen=True)
class MemoryNode:
    id: str
    label: str
    kind: str
    group: str
    date: str
    file: str


@dataclass(frozen=True)
class MemoryLink:
    source: str
    target: str
    type: LinkType


@dataclass
class MemoryGraph:
    nodes: list[MemoryNode]
    links: list[MemoryLink]
    notes: list[str] = field(default_factory=list)  # why a link type is missing


def build_memory_graph(
    db: Database,
    *,
    vectors: Vectors | None,
    retired: AbstractSet[str] = frozenset(),
    k: int = 3,
    floor: float = 0.62,
    block: int = 512,
) -> MemoryGraph:
    """The constellation of the records in ``db``, the same on every run. ``vectors`` is
    ``VectorIndex.matrix()``, or None when the brain has no vectors store. A star whose short
    id is in ``retired`` goes in the group the page hides; a relation whose id is draws no link."""
    nodes: list[MemoryNode] = []
    texts: dict[str, str] = {}  # record star -> its whole text, marks removed
    days: defaultdict[str, list[str]] = defaultdict(list)
    for row in db.fetchall(
        "SELECT rid, kind, record FROM records_fts "
        f"WHERE kind IN ({','.join('?' * len(CORE_KINDS))}) ORDER BY rowid",
        CORE_KINDS,
    ):
        rid, kind = row["rid"], row["kind"]
        if rid in texts:
            continue  # the same record indexed twice
        d = json.loads(row["record"])
        text = _MARKS.sub("", d.get("text") or "").strip()
        domain = (d.get("domain") or "").strip()
        group = (
            RETIRED
            if rid[:_SHORT] in retired
            else _GROUPS.get(kind)
            or (domain if domain and "YYYY" not in domain else f"{kind.title()}s")
        )
        day = str(d.get("date") or "")
        label = text[:_LABEL] + ("…" if len(text) > _LABEL else "")
        file = str(d.get("path") or "").rsplit("/", 1)[-1]
        nodes.append(MemoryNode(rid, label, kind, group, day, file))
        texts[rid] = text
        if day:
            days[day].append(rid)

    links: set[tuple[str, str, LinkType]] = set()

    def link(a: str, b: str, kind: LinkType) -> None:
        if a != b:
            links.add((min(a, b), max(a, b), kind))

    notes: list[str] = []
    near, why = _nearest(vectors, list(texts), k, floor, block)
    if why:
        notes.append(f"semantic: skipped, {why}")
    for a, b in near:
        link(a, b, "semantic")

    for same_day in days.values():
        for a, b in pairwise(same_day):
            link(a, b, "temporal")

    def clean(name: str) -> str:
        return name.replace("[[", "").replace("]]", "").strip()

    rejected = {str(r[0]) for r in db.fetchall(_REJECTED)}
    rels = [
        (
            clean(r["subject"]),
            clean(r["object"]),
            r["id"] in rejected or r["id"][:_SHORT] in retired,
        )
        for r in db.fetchall("SELECT id, subject, object FROM relations ORDER BY rowid")
    ]
    entities = sorted({e for s, o, _ in rels for e in (s, o) if e})
    for s, o, no in rels:
        if s and o and not no:
            link(f"ent:{s}", f"ent:{o}", "entity")
    # a short name ("API") would match too much text; "atlas-v2" is not "Atlas"
    named = [
        (e, re.compile(rf"(?<![\w-]){re.escape(e)}(?![\w-])", re.IGNORECASE))
        for e in entities
        if len(e) >= 4
    ]
    for rid, text in texts.items():
        for e, pattern in named:
            if pattern.search(text):
                link(rid, f"ent:{e}", "entity")

    short: dict[str, str] = {}
    for rid in texts:
        short.setdefault(rid[:_SHORT], rid)
    for r in db.fetchall("SELECT new_rid, old_rid FROM record_links"):
        new, old = short.get(r["new_rid"]), short.get(r["old_rid"])
        if new and old:  # a row naming no current record is history, not a star
            link(new, old, "causal")

    # an entity only a rejected relation named, and no memory names, has no star
    linked = {x for a, b, _ in links for x in (a, b)}
    nodes += [
        MemoryNode(f"ent:{e}", e, "entity", "Entities", "", "relations.md")
        for e in entities
        if f"ent:{e}" in linked
    ]
    return MemoryGraph(
        _merge_topics(nodes), [MemoryLink(a, b, t) for a, b, t in sorted(links)], notes
    )


def section_of(node: MemoryNode) -> str:
    """The sidebar section a star is listed under: Retired first, else by its kind."""
    return RETIRED if node.group == RETIRED else SECTIONS[node.kind]


def _merge_topics(nodes: list[MemoryNode]) -> list[MemoryNode]:
    """Topics of one section whose names differ only by case or a trailing "s" or "es" become
    one ("System" and "system", "business" and "Businesses"), under the spelling most of its
    stars carry, the first written on a tie. A topic with no such twin keeps its name."""
    root: dict[tuple[str, str], str] = {}  # (section, lowercase name) -> the name it joins
    # shortest first, so "business" is there when "businesses" looks for it
    for sec, low in sorted(
        {(section_of(n), n.group.lower()) for n in nodes}, key=lambda k: len(k[1])
    ):
        root[sec, low] = low
        for end in ("es", "s"):
            if low.endswith(end) and (sec, low[: -len(end)]) in root:
                root[sec, low] = root[sec, low[: -len(end)]]
                break
    keys = [(s, root[s, n.group.lower()]) for n in nodes for s in [section_of(n)]]
    votes: defaultdict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    for key, n in zip(keys, nodes, strict=True):
        votes[key][n.group] += 1
    return [
        replace(n, group=votes[key].most_common(1)[0][0])
        for key, n in zip(keys, nodes, strict=True)
    ]


def _nearest(
    vectors: Vectors | None, stars: list[str], k: int, floor: float, block: int
) -> tuple[list[tuple[str, str]], str]:
    """Each star to its ``k`` nearest stars by cosine, kept at or above ``floor``; or why
    none were looked for. ``block`` rows at a time, so a large brain stays in bounded memory."""
    if vectors is None:
        return [], "no vectors store"
    try:
        import numpy as np
    except ImportError:
        return [], "numpy not installed (brain-core-mcp[vectors])"
    ids, matrix = vectors
    if matrix is None:
        return [], "no stored vectors"
    at = {rid: i for i, rid in enumerate(ids)}
    keep = [s for s in stars if s in at]  # only stars: a note's vector is no one's neighbour
    if not keep:
        return [], ""
    m = matrix[[at[s] for s in keep]].astype(np.float32)
    m /= np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-12)
    out: list[tuple[str, str]] = []
    for start in range(0, len(keep), block):
        sims = m[start : start + block] @ m.T
        rows = np.arange(sims.shape[0])
        sims[rows, rows + start] = -np.inf  # not its own neighbour
        best = np.argsort(-sims, axis=1, kind="stable")[:, :k]
        for r, cols in enumerate(best):
            out += [(keep[start + r], keep[int(j)]) for j in cols if sims[r, j] >= floor]
    return out, ""


PAGE_CHECK_TIMEOUT = 2.0  # seconds per PyPI request when the page refreshes a stale check

# the update button (update_button): dim while disabled, and when a newer release is out a light
# circles its border once in 4.5 s. The blur sits on a child so it runs after the ring's mask
# (filter comes before mask on one box); !important wins over the inline hover opacity and cursor
BUTTON_CSS = (
    '@property --orbit{syntax:"<angle>";inherits:true;initial-value:0deg}'
    "@keyframes orbit{to{--orbit:360deg}}"
    "#brain-update:disabled{opacity:.4!important;cursor:default!important}"
    "#brain-update.glow{position:relative;opacity:1!important;animation:orbit 4.5s linear infinite}"
    "#brain-update .orbit{position:absolute;inset:-1px;border-radius:inherit;filter:blur(6px);"
    "pointer-events:none}"
    # without the mask the gradient would cover the label: no ring at all then
    "@supports (mask-composite:exclude){"
    '#brain-update .orbit::before,#brain-update.glow::after{content:"";position:absolute;inset:0;'
    "border-radius:inherit;padding:2.5px;pointer-events:none;background:conic-gradient("
    "from var(--orbit),#5b6fd94d 0 18%,#8fb8e8 34%,#fff 50%,#8fb8e8 66%,#5b6fd94d 82%);"
    "mask:linear-gradient(#000 0 0) content-box exclude,linear-gradient(#000 0 0)}"
    "#brain-update.glow::after{inset:-1px;padding:1.4px}}"
    "@media (prefers-reduced-motion:reduce){#brain-update.glow{animation:none}}"
)


def render_memory_page(graph: MemoryGraph, title: str, button: dict[str, str] | None = None) -> str:
    """One self-contained HTML page: the viewer bundle and the graph in the compact payload
    graphify-constellation's render.mjs writes. Inline, as a page opened from file:// cannot
    fetch a file beside it. ``button`` is ``update_button``'s; without it the page has none."""
    tables: dict[str, dict[str, int]] = {"files": {}, "rels": {}, "types": {}}
    # a topic is its section's: Facts' "system" is not Lessons'
    groups: dict[tuple[str, str], int] = {}

    def ix(table: str, value: str) -> int:
        return tables[table].setdefault(value, len(tables[table]))

    at = {n.id: i for i, n in enumerate(graph.nodes)}
    nodes = [
        [
            n.label,
            groups.setdefault((section_of(n), n.group), len(groups)),
            ix("files", n.file),
            n.date,
            ix("types", n.kind),
        ]
        for n in graph.nodes
    ]
    by_section: defaultdict[str, list[int]] = defaultdict(list)
    for (sec, _topic), i in groups.items():
        by_section[sec].append(i)
    links = [x for e in graph.links for x in (at[e.source], at[e.target], ix("rels", e.type))]
    payload = {
        "v": 2,
        "title": title,
        "labels": {},
        "names": {str(i): topic for (_sec, topic), i in groups.items()},
        "files": list(tables["files"]),
        "rels": list(tables["rels"]),
        "types": list(tables["types"]),
        "nodes": nodes,
        "links": links,
        "terms": TERMS,
        "counts": {"nodes": sum(n.kind != "entity" for n in graph.nodes)},  # memories only
        "hide": [RETIRED],
        # the sidebar lists topics under these headers, in this order
        "sections": [[s, by_section[s]] for s in _ORDER if s in by_section],
    }
    if button:
        payload["update"] = button
    # memory text may hold "</script>" or "<!--": no "<" reaches the page raw
    data = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    viewer = files("brain_core.viewer")
    js = viewer.joinpath("constellation.js").read_text(encoding="utf-8")
    js = re.sub(r"</script", r"<\\/script", js, flags=re.IGNORECASE)
    mark = base64.b64encode(viewer.joinpath("mark.svg").read_bytes()).decode()  # the tab icon
    return (
        # dark only: the viewer reads this class, and the page has no theme toggle
        '<!doctype html><html lang="en" class="dark"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="generator" content="brain-core memory-constellation">'
        f"<title>{html.escape(title)}</title>"
        f'<link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,{mark}">'
        f"<style>html,body{{margin:0;height:100%;overflow:hidden}}{BUTTON_CSS}</style></head>"
        '<body><div id="root"></div>'
        f'<script id="graphify-data" type="application/json">{data}</script>'
        f"<script>{js}</script></body></html>"
    )


def write_memory_page(agent: Agent) -> tuple[Path, MemoryGraph]:
    """Write ``memory-graph.html`` where ``page_path`` says. The page holds memory text."""
    index = agent.vectors
    try:
        vectors = index.matrix() if index is not None else None
    except ImportError:
        vectors = ([], None)  # the builder checks numpy first and says it is missing
    vault = next((s for s in agent.stores if isinstance(s, VaultStore)), None)
    retired: set[str] = set()
    if vault is not None:  # superseded, or taken out with `brain retire` until `retired: no`
        retired = vault.retired() | {
            rid[:_SHORT]
            for rid, d in vault.meta().items()
            if (v := d.get("retired", "").strip()) and not v.startswith("no")
        }
    graph = build_memory_graph(agent.db, vectors=vectors, retired=retired)
    path = page_path(agent)
    # named for the folder that holds brain/; an agent built without a brain.yaml has only its name
    owner = agent.project_dir.name if agent.config_path is not None else agent.name
    today = date.today()
    if agent.config.cron.update_check and update.remembered(agent.data_dir)[1] != str(today):
        # a session end writes this page: a short wait, and a failed ask keeps the last answer
        update.check(agent.data_dir, today, timeout=PAGE_CHECK_TIMEOUT)
    page = render_memory_page(graph, f"{owner}'s Brain", update_button(agent.data_dir))
    path.write_text(page, encoding="utf-8")
    return path, graph


def update_button(data_dir: Path) -> dict[str, str]:
    """The page's update button, from what PyPI last said (``update.json``) and the version
    installed on disk: the page sends no request. A page opened from a file cannot run a
    command, so a click copies the one to run; an empty ``command`` disables the button, and a
    ``newer`` one makes its border glow. A newer install than the running code (a server that
    `brain update` replaced the code under) glows with nothing to copy: it needs a restart."""
    from brain_core import __version__  # here, not at the top: the package imports this module

    latest, checked = update.remembered(data_dir)
    on = f" on {checked}" if checked else ""
    disk = update.installed()
    have = disk if update._key(disk) > update._key(__version__) else __version__
    if update._key(latest) > update._key(have):
        command = f"{update.UPGRADE} --apply"
        return {
            "newer": latest,
            "label": f"Update to {latest}",
            "command": command,
            "title": f"This page was written by brain-core {__version__}; PyPI had {latest}{on}. "
            f"Click to copy `{command}`, then run it in a terminal.",
        }
    if have != __version__:  # installed already, not yet running: glowing, nothing to copy
        return {
            "newer": have,
            "label": f"Restart to run {have}",
            "command": "",
            "title": f"This page was written by brain-core {__version__}; {have} is installed. "
            "Restart Claude Code and the Claude desktop app to run it.",
        }
    if update._key(latest):  # up to date: nothing to copy, so the page disables the button
        return {
            "newer": "",
            "label": f"brain-core {__version__}",
            "command": "",
            "title": f"This page was written by brain-core {__version__}; "
            f"PyPI had nothing newer{on}.",
        }
    return {
        "newer": "",
        "label": f"brain-core {__version__}",
        "command": update.UPGRADE,
        "title": f"This page was written by brain-core {__version__}; no PyPI check yet. "
        f"Click to copy `{update.UPGRADE}`, which asks PyPI now and shows what it would install.",
    }


def page_path(agent: Agent) -> Path:
    """Where ``write_memory_page`` writes the page: beside brain.yaml in a project's brain/
    folder, whose .gitignore lists it; else in data_dir, which a project still on the old layout
    already keeps out of git (nothing ignores a page at its root)."""
    cfg = agent.config_path
    if cfg is not None and agent.project_dir != cfg.parent:
        return cfg.parent / "memory-graph.html"
    return agent.data_dir / "memory-graph.html"


def summary_line(path: Path, graph: MemoryGraph) -> str:
    entities = sum(n.kind == "entity" for n in graph.nodes)
    count = Counter(e.type for e in graph.links)
    types = ", ".join(f"{t} {count[t]}" for t in get_args(LinkType) if count[t])
    return (
        f"wrote {path}: {len(graph.nodes) - entities} memories, {entities} entities, "
        f"{len(graph.links)} links" + (f" ({types})" if types else "")
    )
