"""``brain move``: put a project's root brain.yaml and its hidden .brain/ folder into one visible
brain/ folder. brain.yaml is rewritten as text, so its comments survive, and only on the keys
that hold paths relative to it. The move proves that every such path still reaches the same
files, and moves everything back when one does not."""

from __future__ import annotations

import difflib
import glob
import json
import os
import sqlite3
import subprocess
from dataclasses import dataclass
from pathlib import Path

import yaml

from brain_core.agent import _resolve_dir
from brain_core.config import BrainConfig, RootConfig, project_of

# the keys whose values are paths relative to brain.yaml (list items and {path: …} included)
_PATH_KEYS = {
    ("workspace", "data_dir"),
    ("stores", "vault"),
    ("stores", "transcripts_cwd"),
    ("stores", "graph", "script"),
    ("stores", "notes"),
    ("stores", "notes", "path"),
    ("stores", "archive"),
    ("stores", "archive", "path"),
    ("session", "marker"),
    ("session", "queue"),
    ("status", "context_files"),
}
# relative defaults a moved brain.yaml spells out, or they would point into brain/
_DEFAULTS = {
    "workspace": "workspace:\n  data_dir: ../data  # brain move: the default ./data, kept\n",
    "status": "status:\n  context_files: [../CLAUDE.md, ../.claude/rules/*.md]"
    "  # brain move: the default, kept\n",
}


class MoveFailed(RuntimeError):
    """The new layout did not prove the same as the old one; everything was moved back."""


@dataclass
class MovePlan:
    project: Path
    moves: list[tuple[Path, Path]]
    yaml_text: str
    ignored: list[str]
    refusal: str | None


def plan_move(project: Path) -> MovePlan:
    """What ``brain move`` would do, read without writing anything; a refusal says why not."""
    project = project.resolve()
    brain, old = project / "brain", project / "brain.yaml"

    def refuse(why: str) -> MovePlan:
        return MovePlan(project, [], "", [], why)

    if (brain / "brain.yaml").exists():
        return refuse(f"{project} already has brain/brain.yaml: nothing to move")
    if not old.is_file():
        return refuse(f"no brain.yaml at {project}")
    if brain.exists() and (not brain.is_dir() or any(brain.iterdir())):
        return refuse(f"{brain} already holds files: rename it, then move")
    try:
        text = old.read_text(encoding="utf-8")
        cfg = BrainConfig.from_yaml(old)
        yaml_text = _rewrite(text)
        faithful = _faithful(text, yaml_text)
        data = _resolve_dir(project, cfg.workspace.data_dir)
        wal = data / "brain.db-wal"
        sid = None if wal.exists() else _open_session(old, cfg)
    except (OSError, ValueError, yaml.YAMLError, sqlite3.Error) as e:
        return refuse(f"{old} cannot be read: {type(e).__name__}: {e}")
    if not faithful:
        return refuse(
            f"{old} uses YAML the move cannot rewrite safely (an anchor, alias or block "
            "scalar on a path): edit its paths by hand"
        )
    if wal.exists():  # a server or a hook holds brain.db: it would keep writing to .brain/
        return refuse(
            f"brain.db is open ({wal.name} exists): quit Claude Code in this project, then "
            f"move; if nothing runs there, `brain doctor {project}` closes it cleanly"
        )
    if sid:
        return refuse(f"session {sid} is open: close it with brain_session('end'), then move")
    hidden = project / ".brain"
    children = sorted(hidden.iterdir()) if hidden.is_dir() else []
    moves = [(old, brain / "brain.yaml")]
    # read beside brain.yaml: traits.yaml (its trait definitions) and the memory page, which the
    # old layout writes in data_dir; one beside brain.yaml (an older build) moves when it has none
    page = data / "memory-graph.html"
    moves += [(project / "traits.yaml", brain / "traits.yaml")]
    moves += [(page if page.is_file() else project / page.name, brain / page.name)]
    moves = [(s, d) for s, d in moves if s.is_file()] + [(c, brain / c.name) for c in children]
    targets = [d for _, d in moves] + [brain / ".gitignore"]
    if clash := next((d for d in targets if targets.count(d) > 1), None):
        return refuse(f"two files would go to {clash}")
    return MovePlan(project, moves, yaml_text, _ignored(project, children), None)


def describe(plan: MovePlan) -> list[str]:
    """The dry run's lines: the moves, the changed lines of brain.yaml, the ignore file."""
    p = plan.project
    old = (p / "brain.yaml").read_text(encoding="utf-8").splitlines()
    diff = difflib.unified_diff(old, plan.yaml_text.splitlines(), lineterm="", n=0)
    changed = [d for d in diff if d[:1] in "+-" and d[:3] not in ("---", "+++")]
    return [
        f"brain move {p} (dry run: nothing changed)",
        *(f"  move {_shown(s, p)} -> {d.relative_to(p)}" for s, d in plan.moves),
        "  brain/brain.yaml, the lines that change:",
        *(f"    {d}" for d in changed),
        f"  brain/.gitignore: {' '.join(plan.ignored)}",
        *(["  remove .brain/ once empty"] if (p / ".brain").is_dir() else []),
        "Run again with --apply to move (no session of this project open).",
    ]


def apply_move(plan: MovePlan) -> list[str]:
    """Move, write brain/brain.yaml and brain/.gitignore, prove, return the lines to print.
    A failed proof moves everything back and raises MoveFailed."""
    if plan.refusal:
        raise MoveFailed(plan.refusal)
    p, brain = plan.project, plan.project / "brain"
    old_cfg = p / "brain.yaml"
    old_bytes = old_cfg.read_bytes()
    rules = [*plan.moves, (p / ".brain", brain)]
    old = _paths(BrainConfig.from_yaml(old_cfg), p)
    before = {k: sorted(_moved(Path(f), rules) for f in glob.glob(str(v))) for k, v in old.items()}
    made = not brain.exists()
    brain.mkdir(exist_ok=True)
    done: list[tuple[Path, Path]] = []
    try:
        for src, dst in plan.moves:
            src.rename(dst)
            done.append((src, dst))
        (brain / "brain.yaml").write_text(plan.yaml_text, encoding="utf-8")
        (brain / ".gitignore").write_text("".join(f"{x}\n" for x in plan.ignored), "utf-8")
        new = _paths(BrainConfig.from_yaml(brain / "brain.yaml"), brain)
        _prove(old, new, before, rules)
        if project_of(brain / "brain.yaml") != project_of(old_cfg):
            raise MoveFailed(f"the project would become {brain}, not {p}")
    except BaseException as e:  # an interrupt too: never leave half a move
        (brain / ".gitignore").unlink(missing_ok=True)
        if done and done[0][0] == old_cfg:
            (brain / "brain.yaml").write_bytes(old_bytes)
        for src, dst in reversed(done):
            dst.rename(src)
        if made:
            brain.rmdir()
        if isinstance(e, Exception):
            raise MoveFailed(f"{e}; everything was moved back") from e
        raise
    if (p / ".brain").is_dir():
        (p / ".brain").rmdir()
    return [
        *(f"moved {_shown(s, p)} -> {d.relative_to(p)}" for s, d in plan.moves),
        f"wrote brain/brain.yaml and brain/.gitignore ({' '.join(plan.ignored)})",
        f"proof: the {len(old)} paths in brain.yaml reach the same files",
    ]


def _shown(path: Path, project: Path) -> str:
    """A moved file as the plan prints it: from the project, or whole when it is outside (the
    memory page in a data_dir elsewhere)."""
    return str(path.relative_to(project)) if path.is_relative_to(project) else str(path)


def _rebase(value: str) -> str:
    """A path relative to <project>/brain.yaml, made relative to <project>/brain/brain.yaml."""
    if value.startswith("~") or os.path.isabs(value):
        return value
    rel = value.removeprefix("./")
    head, _, rest = rel.partition("/")
    if head == ".brain":
        return f"./{rest}" if rest else "."
    return f"../{rel}"


def _rewrite(text: str) -> str:
    """brain.yaml with each path value rebased in place, comments and layout kept."""
    root = yaml.compose(text)
    edits: list[tuple[int, int, str]] = []

    def walk(node: yaml.Node, keys: tuple[str, ...]) -> None:
        if isinstance(node, yaml.MappingNode):
            for k, v in node.value:
                walk(v, (*keys, str(k.value)))
        elif isinstance(node, yaml.SequenceNode):
            for item in node.value:
                walk(item, keys)
        elif isinstance(node, yaml.ScalarNode) and keys in _PATH_KEYS and node.tag.endswith(":str"):
            new = _rebase(node.value)
            if new != node.value:
                if node.style is None:
                    quoted = new
                elif node.style == "'":
                    quoted = "'" + new.replace("'", "''") + "'"
                else:
                    quoted = json.dumps(new)  # a JSON string is a YAML double-quoted one
                edits.append((node.start_mark.index, node.end_mark.index, quoted))
                # an alias reaches the same node twice: one edit per span

    if root is not None:
        walk(root, ())
    for a, b, s in sorted(set(edits), reverse=True):
        text = text[:a] + s + text[b:]
    top = {str(k.value) for k, _ in root.value} if isinstance(root, yaml.MappingNode) else set()
    for key, block in _DEFAULTS.items():
        if key not in top:
            text += ("" if text.endswith("\n") else "\n") + block
    return text


def _faithful(old_text: str, new_text: str) -> bool:
    """Whether the rewritten YAML holds the old values with only the path keys rebased and
    the defaults added. An anchor a path shares with another key, an alias or a block scalar
    can make the text edit say something else; then the move is refused."""

    def rebased(v: object, keys: tuple[str, ...]) -> object:
        if isinstance(v, dict):
            return {k: rebased(x, (*keys, str(k))) for k, x in v.items()}
        if isinstance(v, list):
            return [rebased(x, keys) for x in v]
        return _rebase(v) if isinstance(v, str) and keys in _PATH_KEYS else v

    old = yaml.safe_load(old_text) or {}
    want = rebased(old, ())
    assert isinstance(want, dict)
    want |= {k: yaml.safe_load(block)[k] for k, block in _DEFAULTS.items() if k not in old}
    try:
        return bool(yaml.safe_load(new_text) == want)
    except yaml.YAMLError:
        return False


def _paths(cfg: BrainConfig, base: Path) -> dict[str, Path]:
    """Every path brain.yaml anchors at its own folder, as brain-core resolves it, by key."""

    def at(v: Path | str) -> Path:
        return Path(os.path.normpath(base / Path(v).expanduser()))

    s = cfg.stores
    data = Path(os.path.normpath(base / cfg.workspace.data_dir))  # as Agent.from_config: no ~
    out = {"workspace.data_dir": data}
    if s.vault:
        out["stores.vault"] = at(s.vault)
    cwds = s.transcripts_cwd if isinstance(s.transcripts_cwd, list) else [s.transcripts_cwd]
    out |= {f"stores.transcripts_cwd[{i}]": at(c) for i, c in enumerate(cwds) if c}
    if s.graph:
        out["stores.graph.script"] = at(s.graph.script)
    for name, roots in (("notes", s.notes), ("archive", s.archive)):
        for i, r in enumerate(roots):
            out[f"stores.{name}[{i}]"] = at(r.path if isinstance(r, RootConfig) else r)
    marker = cfg.session.marker
    out["session.marker"] = at(marker) if marker else data / "last_close.txt"
    if cfg.session.queue:
        out["session.queue"] = at(cfg.session.queue)
    out |= {f"status.context_files[{i}]": at(g) for i, g in enumerate(cfg.status.context_files)}
    return out


def _moved(path: Path, rules: list[tuple[Path, Path]]) -> Path:
    for src, dst in rules:
        if path == src or src in path.parents:
            return dst / path.relative_to(src)
    return path


def _prove(
    old: dict[str, Path],
    new: dict[str, Path],
    before: dict[str, list[Path]],
    rules: list[tuple[Path, Path]],
) -> None:
    if set(new) != set(old):
        raise MoveFailed(f"brain.yaml's path keys changed: {sorted(set(old) ^ set(new))}")
    for key, was in old.items():
        if new[key] != _moved(was, rules):
            raise MoveFailed(f"{key}: {was} would be read at {new[key]}")
        if sorted(Path(f) for f in glob.glob(str(new[key]))) != before[key]:
            raise MoveFailed(f"{key}: {new[key]} does not hold what {was} held")


def _open_session(cfg_path: Path, cfg: BrainConfig) -> str | None:
    """The id of a session started and not closed, read from brain.db without writing."""
    from brain_core import session
    from brain_core.agent import Agent
    from brain_core.storage import Database

    data_dir = _resolve_dir(cfg_path.parent, cfg.workspace.data_dir)
    db = data_dir / "brain.db"
    if not db.is_file():
        return None
    # called only with no -wal beside it, so the main file holds every write: immutable reads
    # it and leaves no -wal or -shm behind
    uri = f"{db.as_uri()}?immutable=1"
    conn = sqlite3.connect(uri, uri=True, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    try:
        agent = Agent(cfg, Database(conn), data_dir, cfg_path)
        last = agent.recent_events(event_type="session_start", limit=1)
        sid = last[0].payload.get("session_id") if last else None
        return str(sid) if sid and sid not in session.closed(agent) else None
    finally:
        conn.close()


def _ignored(project: Path, children: list[Path]) -> list[str]:
    """brain/.gitignore's lines: what git ignored in .brain/ stays ignored in brain/."""

    def git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", "-C", str(project), *args], capture_output=True, text=True)

    try:
        inside = git("rev-parse", "--is-inside-work-tree").stdout.strip() == "true"
    except OSError:  # no git on this machine
        inside = False
    if not inside:
        return ["data/", "notes/", "memory-graph.html"]
    # a folder counts when git ignored it or the files in it (`.brain/data/*`)
    probe = [c / "x" if c.is_dir() else c for c in children]
    hidden = [
        c
        for c, x in zip(children, probe, strict=True)
        if git("check-ignore", "-q", str(x)).returncode == 0
    ]
    lines = [c.name + ("/" if c.is_dir() else "") for c in hidden]
    return [*dict.fromkeys(["data/", *lines]), "memory-graph.html"]  # data/ never belongs in git
