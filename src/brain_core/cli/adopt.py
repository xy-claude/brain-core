"""``brain adopt``: put an existing Claude Code agent folder on brain-core without touching
its CLAUDE.md, skills or vault. Writes brain/brain.yaml and brain/.gitignore, adds the ``brain``
MCP server, merges the four hooks, renders the memory rule, then backfills the SQLite index. A
hook or server the user settings already run in every project is not added again. Idempotent:
every step reports written | added | kept | kept (user level), and ``wrote`` lists the files."""

from __future__ import annotations

import contextlib
import json
import sys
from datetime import date
from pathlib import Path
from string import Template
from typing import Any

from brain_core.cli.init import PACK
from brain_core.config import find_config

HOOKS: dict[str, str] = {
    "SessionStart": "brief --hook",
    "Stop": "capture",
    "PreCompact": "capture",
    "PostToolUseFailure": "recall --hook",
}
# every hook is silent on failure, so SessionStart says so when the program itself is gone
_MISSING = (
    "brain-core: the brain program these hooks call was not found, so the brief, capture and "
    "recall hooks are not running. Tell the user. Fix: install brain-core again, or correct "
    "the path in the .claude settings of this folder."
)


def adopt_agent(
    path: Path,
    *,
    name: str,
    user: str,
    vault: Path,
    bank: str | None,
    hindsight_url: str = "http://127.0.0.1:8888",
    mental_models: list[str] | None = None,
    peers: str | None = None,
    queue: str | None = None,
    marker: str | None = None,
    transcripts: str = "~/.claude/projects",
    rules: list[str] | None = None,
    brain_bin: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    path = path.resolve()
    out: dict[str, Any] = {}
    wrote: list[Path] = []
    found = find_config(path)  # brain/brain.yaml or brain.yaml: an agent already
    if force and found and found != path / "brain.yaml":
        # --force rewrites a root brain.yaml in place; a second config beside one in brain/
        # would get the MCP entry and the hooks, with its own data
        raise ValueError(f"{found} exists: --force rewrites only a root brain.yaml; edit it there")
    cfg = found or path / "brain" / "brain.yaml"  # a new agent's memory goes in brain/
    if found and not force:
        out["brain.yaml"] = "kept"
    else:
        cfg.parent.mkdir(exist_ok=True)
        cfg.write_text(
            _yaml(
                name,
                vault,
                bank,
                hindsight_url,
                mental_models or [],
                peers,
                queue,
                marker,
                transcripts,
                path,
                cfg.parent != path,
            ),
            encoding="utf-8",
        )
        out["brain.yaml"] = "written"
        wrote.append(cfg)
    if cfg.parent != path:  # data/ and the memory page hold memory text, as brain init keeps them
        ignore = cfg.parent / ".gitignore"
        out["brain/.gitignore"] = "kept" if ignore.exists() else "written"
        if not ignore.exists():
            ignore.write_text((PACK / "_gitignore").read_text(encoding="utf-8"), encoding="utf-8")
            wrote.append(ignore)

    home = Path.home()
    user_hooks = _json(home / ".claude" / "settings.json").get("hooks") or {}
    binary = brain_bin or _this_brain()
    mcp = path / ".mcp.json"
    servers = json.loads(mcp.read_text()) if mcp.exists() else {"mcpServers": {}}
    if "brain" in servers.setdefault("mcpServers", {}) and not force:
        out[".mcp.json"] = "kept"
    elif _serves_any((_json(home / ".claude.json").get("mcpServers") or {}).get("brain")):
        out[".mcp.json"] = "kept (user level)"
    else:
        servers["mcpServers"]["brain"] = {"command": binary, "args": ["serve", str(cfg)]}
        mcp.write_text(json.dumps(servers, indent=2) + "\n", encoding="utf-8")
        out[".mcp.json"] = "written"
        wrote.append(mcp)

    local = path / ".claude" / "settings.local.json"
    target = local if local.exists() else path / ".claude" / "settings.json"
    settings = json.loads(target.read_text()) if target.exists() else {}
    hooks = settings.setdefault("hooks", {})
    added = []
    for event, sub in HOOKS.items():
        if _runs(user_hooks.get(event), sub, anywhere=True):
            out[f"hook {event}"] = "kept (user level)"  # twice per event otherwise
            continue
        tail = (
            f"command -v \"{binary}\" >/dev/null || echo '{_MISSING}'"
            if event == "SessionStart"
            else "true"
        )
        cmd = f'"{binary}" {sub} --path "{cfg}" 2>/dev/null || {tail}'
        groups = hooks.setdefault(event, [])
        if _runs(groups, sub):
            out[f"hook {event}"] = "kept"
            continue
        groups.append({"hooks": [{"type": "command", "command": cmd}]})
        out[f"hook {event}"] = "added"
        added.append(event)
    if added:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        wrote.append(target)

    subs = {"name": name, "user": user, "bank": bank or "", "today": date.today().isoformat()}
    rendered = []
    for rule in rules if rules is not None else ["04-memory.md"]:
        src = PACK / ".claude" / "rules" / rule
        dest = path / ".claude" / "rules" / rule
        if dest.exists() and not force:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(
            Template(src.read_text(encoding="utf-8")).safe_substitute(subs), encoding="utf-8"
        )
        rendered.append(rule)
        wrote.append(dest)
    out["rules"] = f"rendered: {', '.join(rendered)}" if rendered else "kept"
    out["wrote"] = [f.relative_to(path).as_posix() for f in wrote]  # e.g. to keep out of git
    return out


def _json(path: Path) -> dict[str, Any]:
    """A JSON settings file, or {} when it is missing or unreadable."""
    with contextlib.suppress(OSError, ValueError):
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    return {}


def _runs(groups: Any, sub: str, *, anywhere: bool = False) -> bool:
    """One event's hook groups already run ``brain <sub>``. At user level (``anywhere``) only a
    command without --path counts: it finds each project's own brain.yaml."""
    for g in groups if isinstance(groups, list) else []:
        for h in g.get("hooks", []) if isinstance(g, dict) else []:
            c = f"{h.get('command', '')} "
            bound = " --path" in c or " -p " in c
            if f" {sub} " in c and "brain" in c and not (anywhere and bound):
                return True
    return False


def _serves_any(server: Any) -> bool:
    """A user-level ``brain`` server started as ``brain serve`` with no path finds each
    project's own brain.yaml."""
    args = server.get("args", []) if isinstance(server, dict) else []
    return args[:1] == ["serve"] and all(a == "." or a.startswith("-") for a in args[1:])


def _this_brain() -> str:
    exe = Path(sys.argv[0]).resolve()
    if exe.name == "brain":
        return str(exe)
    sibling = Path(sys.executable).resolve().parent / "brain"
    return str(sibling) if sibling.exists() else "brain"


def _yaml(
    name: str,
    vault: Path,
    bank: str | None,
    url: str,
    models: list[str],
    peers: str | None,
    queue: str | None,
    marker: str | None,
    transcripts: str,
    path: Path,
    inside: bool = False,
) -> str:
    lines = [
        f"# {name} — written by `brain adopt` on {date.today().isoformat()}. "
        "Edit freely; `brain doctor` validates it.",
        f"name: {name}",
        "workspace:",
        "  data_dir: ./data",
        "stores:",
        f"  vault: {vault}",
    ]
    if bank:
        lines += ["  hindsight:", f"    url: {url}", f"    bank: {bank}"]
    lines += [
        f"  transcripts: {transcripts}",
        f"  transcripts_cwd: {path}",
        "session:",
        f"  mental_models: [{', '.join(models)}]",
    ]
    if peers:
        lines.append(f"  peers: ['{peers}']")
    lines.append(f"  queue: {queue or './data/hindsight_queue.jsonl'}")
    lines.append(f"  marker: {marker or './data/last_close.txt'}")
    up = "../" if inside else ""  # in brain/, project files are one folder up
    lines += ["status:", f"  context_files: [{up}CLAUDE.md, {up}.claude/rules/*.md]"]
    return "\n".join(lines) + "\n"
