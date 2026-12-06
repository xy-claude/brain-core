"""``brain init`` — scaffold a whole agent from the template pack.

The pack lives in ``brain_core/templates/agent/``: brain.yaml, CLAUDE.md, five generic rule
files, three skills, the bash guard hook, ``.mcp.json`` pointing at ``brain serve``, and a vault
skeleton. ``$name``, ``$bank``, ``$owner``, ``$user`` and ``$today`` are substituted in text
files. An optional ``--profile DIR`` is copied over the result last, so a user's own doctrine
(their rules, skills, user profile) overrides the generic default without living in this repo.
"""

from __future__ import annotations

import json
import re
import shutil
from datetime import date
from pathlib import Path
from string import Template

import typer

PACK = Path(__file__).resolve().parent.parent / "templates" / "agent"
_TEXT = {".md", ".yaml", ".yml", ".json", ".txt"}
# presence of these means "already an agent"
_CORE = ("brain/brain.yaml", "brain.yaml", "CLAUDE.md", ".mcp.json")
# the memory part of the pack goes in <target>/brain/, the Claude Code part in <target>/
_MEMORY = {"brain.yaml", "traits.yaml", "data", "vault", "_gitignore"}


def _place(rel: Path) -> Path:
    return Path("brain") / rel if rel.parts[0] in _MEMORY else rel


def _elsewhere(target: Path) -> str:
    """Why --force must not rewrite brain/brain.yaml here: the memory the existing config reads
    is not in brain/vault and brain/data, so the new one would open an empty memory."""
    from brain_core.agent import _resolve_dir
    from brain_core.config import BrainConfig, find_config

    cfg = find_config(target)
    if cfg is None:
        return ""
    try:
        c = BrainConfig.from_yaml(cfg)
    except (OSError, ValueError) as e:
        return f"{cfg} cannot be read ({type(e).__name__}); fix it before --force"
    here = [_resolve_dir(cfg.parent, c.workspace.data_dir)]
    here += [_resolve_dir(cfg.parent, c.stores.vault.expanduser())] if c.stores.vault else []
    pack = {(target / "brain" / d).resolve() for d in ("data", "vault")}
    if all(p in pack for p in here):
        return ""
    hint = "run `brain move` first" if cfg == target / "brain.yaml" else "edit brain.yaml by hand"
    return (
        f"{cfg} reads its memory from {', '.join(map(str, here))}; --force writes "
        f"brain/vault and brain/data and would open an empty memory: {hint}"
    )


def init_agent(
    name: str,
    path: Path,
    force: bool,
    *,
    user: str = "the user",
    profile: Path | None = None,
    lite: bool = False,
) -> list[Path]:
    """Write the pack into ``path``; return the files written. ``typer.Exit(1)`` on error."""
    name = name.strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        # it becomes a folder, a launchd label, a crontab tag and a Hindsight bank id
        typer.echo("Error: name must be letters, digits, '-' or '_' only.", err=True)
        raise typer.Exit(code=1)
    target = path.resolve()
    if not force and any((target / f).exists() for f in _CORE):
        typer.echo(
            f"Error: an agent already exists at {target} ({', '.join(_CORE)}). Use --force.",
            err=True,
        )
        raise typer.Exit(code=1)
    if force and (why := _elsewhere(target)):
        typer.echo(f"Error: {why}", err=True)
        raise typer.Exit(code=1)
    if profile is not None and not profile.is_dir():
        typer.echo(f"Error: profile {profile} is not a directory.", err=True)
        raise typer.Exit(code=1)

    subs = {
        "name": name,
        "bank": f"{name.lower()}-brain",
        "owner": name.lower(),
        "user": user,
        "today": date.today().isoformat(),
    }
    written: list[Path] = []
    kept: list[str] = []
    for src in sorted(p for p in PACK.rglob("*") if p.is_file()):
        rel = src.relative_to(PACK)
        # stored as _gitignore so the pack's own ignore rules do not apply inside this repo
        dest = target / _place(rel)
        dest = dest.with_name(".gitignore") if rel.name == "_gitignore" else dest
        if rel.parts[0] == "vault" and dest.exists():
            continue  # --force refreshes rules and skills, never the user's memory
        if dest.exists() and not force:
            # a repo's own .claude/settings.json, rules or hooks: never replaced unasked
            kept.append(dest.relative_to(target).as_posix())  # one form on every OS
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix in _TEXT:
            dest.write_text(
                Template(src.read_text(encoding="utf-8")).safe_substitute(subs), encoding="utf-8"
            )
        else:
            shutil.copyfile(src, dest)
        if src.suffix == ".sh":
            dest.chmod(0o755)
        written.append(dest)
    if kept:
        typer.echo(f"Kept {len(kept)} existing file(s), not replaced: {', '.join(kept)}")
        typer.echo("Merge brain-core's version by hand, or run again with --force.")
    if (
        lite
    ):  # vault + SQLite only; the Hindsight block stays in the file, commented, for the upgrade
        y = target / "brain" / "brain.yaml"
        text = y.read_text(encoding="utf-8")
        text = re.sub(
            r"^(  hindsight:.*\n(?:    .*\n)+)",
            lambda m: "".join("  # " + ln[2:] + "\n" for ln in m.group(1).splitlines()),
            text,
            count=1,
            flags=re.M,
        )
        text = re.sub(
            r"^  # hindsight:.*$",
            "  # hindsight:  # lite: `brain hindsight install`, then uncomment these lines",
            text,
            count=1,
            flags=re.M,
        )
        text = re.sub(
            r"^  mental_models: \[.*$",
            "  mental_models: []  # Hindsight only; set [active-priorities] after upgrading",
            text,
            count=1,
            flags=re.M,
        )
        y.write_text(text, encoding="utf-8")
        # nor its MCP server: whatever listens on that port would be offered to the agent as
        # tools, by an install that said it has no Hindsight (0.18.3)
        mcp = target / ".mcp.json"
        servers = json.loads(mcp.read_text(encoding="utf-8"))
        servers.get("mcpServers", {}).pop("hindsight", None)
        mcp.write_text(json.dumps(servers, indent=2) + "\n", encoding="utf-8")
    if profile is not None:
        for src in sorted(p for p in profile.rglob("*") if p.is_file()):
            dest = target / _place(src.relative_to(profile))
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            written.append(dest)

    typer.echo(f"Agent '{name}' written to {target}: {len(written)} files")
    typer.echo(
        "  memory: brain/vault/ · brain/data/brain.db (lite, no Hindsight; "
        "`brain hindsight install` later)"
        if lite
        else f"  memory: brain/vault/ · brain/data/brain.db · Hindsight bank {subs['bank']}"
    )
    typer.echo("  next: `brain doctor` here, then open Claude Code in this folder")
    return written
