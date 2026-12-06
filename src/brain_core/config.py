"""Configuration schema for ``brain.yaml``.

Consumed by :class:`brain_core.agent.Agent` via ``Agent.from_config(path)``.

Pydantic v2 validates the schema; unknown fields fail at load time, not at first call.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, field_validator


class WorkspaceConfig(BaseModel):
    """Filesystem layout for agent state."""

    model_config = ConfigDict(extra="forbid")

    data_dir: Path = Path("./data")


class GraphConfig(BaseModel):
    """Legacy Kuzu graph (external ``entity_graph.py`` CLI); only ``brain graph import`` uses it."""

    model_config = ConfigDict(extra="forbid")

    script: Path
    python: str = "python3"


class VectorsConfig(BaseModel):
    """The optional vector search beside the keyword index: ``brain-core-mcp[vectors]``.
    One embed worker per machine holds the model for every agent and exits when idle."""

    model_config = ConfigDict(extra="forbid")

    model: str = "Qwen/Qwen3-Embedding-0.6B"
    # how long the worker stays up after a call; 0 = exit after each. 60 since 0.19.0: at 5, 45
    # of 93 gaps between one owner's recalls outlived it, and a cold start costs ~8 s
    idle_minutes: float = 60


class RootConfig(BaseModel):
    """A notes or archive folder with the name its record ids use (M1b)."""

    model_config = ConfigDict(extra="forbid")

    path: Path
    name: str


class StoresConfig(BaseModel):
    """Where the agent's memory already lives (v0.2). SQLite is always on; the rest are optional."""

    model_config = ConfigDict(extra="forbid")

    vault: Path | None = None
    transcripts: Path | None = None  # Claude Code projects root, e.g. ~/.claude/projects
    # the folder Claude Code runs in, or a list of them (a workspace root and the repos inside
    # it, or an old folder the agent moved from); default: brain.yaml's
    transcripts_cwd: Path | list[Path] | None = None
    graph: GraphConfig | None = None
    # read-only markdown folders recall searches: a path, or {path, name} (M1b: the name the
    # record ids use instead of the folder's own, so a rename keeps them)
    notes: list[Path | RootConfig] = Field(default_factory=list)
    # read-only folders of older memory (an export from another tool): searched, ranked below
    archive: list[Path | RootConfig] = Field(default_factory=list)
    vectors: VectorsConfig | None = None  # absent: keyword search only


class RecallConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidates: int = 150  # how many records each search (keyword, vector) puts forward
    # agent: the calling agent reads the list and decides (free). model: brain-core asks a
    # model to pick the records that answer, or to say none does, before replying
    judge: Literal["agent", "model"] = "agent"
    judge_candidates: int = 50  # how many of the best candidates the model reads
    # as for `models`: api needs a key; claude is your own Claude Code login on your machine
    runner: Literal["api", "claude"] = "api"
    model: str | None = None  # default: judge.JUDGE_MODEL, the small model the eval measured
    judge_timeout: float = 60  # seconds a judge call may take before recall answers without it
    # always: the model judge reads every first page. low (0.19.0): only when the searches are
    # unsure (keyword cover under the miss line, no hit, or the keyword and vector nets disagree
    # on the lead); a confident search answers without the model call
    judge_when: Literal["always", "low"] = "always"
    # M4: the claims around the entities a question names, as one more net. Opt-in since 0.18:
    # with vectors it solved few multi-hop questions and a blind review preferred recall
    # without it (docs/KNOWLEDGE_PROGRAM_STATUS.md). Off, recall is exactly as in 0.14
    graph: bool = False


class SessionConfig(BaseModel):
    """Files ``brain_session`` reads at start and writes at end. Paths are relative to the vault."""

    model_config = ConfigDict(extra="forbid")

    brief: str = "daily_brief.md"
    brief_tokens: int = 3000  # the SessionStart hook injects no more of the brief than this
    executive: str = "executive_state.md"
    inbox: str = "inbox_staged.md"
    critique: str = "session_critique.md"
    sync: str = "last_standalone_session.md"
    peers: list[str] = Field(default_factory=list)  # globs of other agents' sync files
    marker: str | None = None  # clean-close marker; default data_dir/last_close.txt
    graph_view: bool = True  # write memory-graph.html (graph_view.page_path) at end


class ModelItem(BaseModel):
    """One mental model: a standing question, answered from the records that bear on it."""

    model_config = ConfigDict(extra="forbid")

    name: str  # the file is vault/models/<name>.md
    question: str
    search: str = ""  # extra words to find its records by
    kinds: list[str] = Field(default_factory=list)  # also read the newest records of these kinds


def _default_models() -> list[ModelItem]:
    return [
        ModelItem(
            name="active-priorities",
            question="What are the current priorities, missions and open loops, in order?",
            search="priority mission blocked pending next step deadline goal",
            kinds=["decision", "note"],
        ),
        ModelItem(
            name="working-style",
            question="How does the user prefer to work and be communicated with?",
            search="prefers wants dislikes style tone format rule always never",
            kinds=["correction", "pattern"],
        ),
        ModelItem(
            name="key-decisions",
            question="What was decided, why, and what was rejected?",
            search="decided chose rejected reason instead of because",
            kinds=["decision"],
        ),
        ModelItem(
            name="system-architecture",
            question="How is the system built: its parts, where they run, how they connect?",
            search="architecture service server database port runs deploy config path",
            kinds=["fact"],
        ),
        ModelItem(
            name="recurring-lessons",
            question="Which mistakes and lessons keep recurring, and what rule came of each?",
            search="lesson mistake again repeated rule correction verify",
            kinds=["correction"],
        ),
    ]


class ModelsConfig(BaseModel):
    """``brain models``: LLM-written briefings kept as cited markdown in ``vault/models/``."""

    model_config = ConfigDict(extra="forbid")

    # api: the Anthropic API with a key (the default). claude: your own Claude Code login,
    # for personal use on your own machine; you opt in by naming it.
    runner: Literal["api", "claude"] = "api"
    model: str | None = None  # default: Claude Code's own, or claude-opus-5-5 on the API
    records: int = 150  # read per question
    items: list[ModelItem] = Field(default_factory=_default_models)


class DeriveConfig(BaseModel):
    """``brain derive``: a small model reads past sessions and stages what is worth keeping in
    the inbox. Nothing is saved until a person or the agent confirms it."""

    model_config = ConfigDict(extra="forbid")

    runner: Literal["api", "claude"] = "api"  # as for `models`
    model: str = "claude-haiku-5-5"
    calls: int = Field(6, ge=1, le=50)  # LLM calls per run
    backfill_days: int = Field(2, ge=0, le=14)  # first run's reach; 14 matches derive.MAX_AGE_DAYS


class DreamConfig(BaseModel):
    """``brain dream``: once a week a small model reads groups of related facts and patterns
    and stages retires, merges and new patterns in the inbox. Nothing changes until confirmed."""

    model_config = ConfigDict(extra="forbid")

    runner: Literal["api", "claude"] = "api"  # as for `models`
    model: str = "claude-haiku-5-5"
    calls: int = Field(4, ge=1)  # groups sent per run
    min_new: int = Field(20, ge=0)  # new records since the last dream before a run calls the model


class StatusConfig(BaseModel):
    """What ``brain_status`` measures as always-loaded context. Globs, relative to brain.yaml."""

    model_config = ConfigDict(extra="forbid")

    context_files: list[str] = Field(default_factory=lambda: ["CLAUDE.md", ".claude/rules/*.md"])


class BackupConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keep: int = 14
    # data/journal.db's daily copy (M1c): <journal_dir>/<agent>/journal-YYYY-MM-DD.db, `keep` kept
    journal_dir: str = "~/Backups/brain-core"


class CronConfig(BaseModel):
    """``brain daily`` / ``brain weekly`` schedule (launchd) and the journal backup."""

    model_config = ConfigDict(extra="forbid")

    daily: str = "06:07"
    weekly: str = "Sun 07:13"
    backup: BackupConfig = Field(default_factory=BackupConfig)
    update_check: bool = True  # brain daily asks PyPI once whether a newer brain-core exists
    # false: another tool writes session.brief (a script of the owner's); brain daily leaves the
    # file alone and still writes the health line, the backup and the transcript index
    brief: bool = True


class CaptureConfig(BaseModel):
    """What `brain_distill` may read (0.18.3). A local file only below the workspace, the vault
    or a folder listed here, never a hidden file or folder below one (`.ssh`, `.env`): the tool
    runs outside the host's own file permissions. A URL only on a public host unless
    `private_urls`: else any caller could read a local service through it."""

    model_config = ConfigDict(extra="forbid")

    allow: list[str] = Field(default_factory=lambda: ["~/Downloads", "~/Documents", "~/Desktop"])
    private_urls: bool = False


# keys of Hindsight support, removed in 0.23.0: an older brain.yaml that has them still loads
REMOVED = (
    ("stores", "hindsight"),
    ("session", "queue"),
    ("session", "mental_models"),
    ("cron", "backup", "enabled"),
    ("cron", "backup", "dir"),
    ("cron", "backup", "database_url"),
)


class BrainConfig(BaseModel):
    """Top-level ``brain.yaml`` schema.

    Minimal valid YAML is a single ``name:`` key — all other fields have
    defaults. Unknown fields at any level raise ``ValidationError``.
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    workspace: WorkspaceConfig = Field(default_factory=WorkspaceConfig)
    stores: StoresConfig = Field(default_factory=StoresConfig)
    recall: RecallConfig = Field(default_factory=RecallConfig)
    session: SessionConfig = Field(default_factory=SessionConfig)
    status: StatusConfig = Field(default_factory=StatusConfig)
    cron: CronConfig = Field(default_factory=CronConfig)
    capture: CaptureConfig = Field(default_factory=CaptureConfig)
    models: ModelsConfig | None = None  # absent: no mental models are written
    derive: DeriveConfig | None = None  # absent: nothing is derived
    dream: DreamConfig | None = None  # absent: no dream
    _removed: list[str] = PrivateAttr(default_factory=list)  # REMOVED keys the file still has

    @field_validator("name")
    @classmethod
    def _name_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("name must not be empty")
        return v

    @classmethod
    def from_yaml(cls, path: Path | str) -> Self:
        """Load and validate a ``brain.yaml`` file.

        Raises:
            FileNotFoundError: if the file does not exist.
            ValueError: if the file is not a YAML mapping at the top level.
            pydantic.ValidationError: for any schema violation.
        """
        file_path = Path(path)
        with file_path.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if not isinstance(data, dict):
            raise ValueError(
                f"{file_path}: brain.yaml must be a YAML mapping at top level, "
                f"got {type(data).__name__}"
            )
        removed = []
        for *parents, key in REMOVED:
            node: object = data
            for k in parents:
                node = node.get(k) if isinstance(node, dict) else None
            if isinstance(node, dict) and key in node:
                del node[key]
                removed.append(".".join((*parents, key)))
        cfg = cls.model_validate(data)
        cfg._removed = removed
        return cfg


def project_of(config_path: Path) -> Path:
    """The project a brain.yaml serves: its folder, or the folder above it when that is a
    brain/ folder (the visible layout). Claude Code runs there. A folder named brain that holds
    Claude Code's own files is an old agent folder of that name, its own project."""
    d = config_path.parent
    own = (d / n for n in ("CLAUDE.md", ".mcp.json", ".claude"))
    return d.parent if d.name == "brain" and not any(p.exists() for p in own) else d


def find_config(path: Path = Path(), *, start: Path | None = None) -> Path | None:
    """The brain.yaml for ``path``: the file itself, or <dir>/brain/brain.yaml, else
    <dir>/brain.yaml. For the default path (.), the same two checks in each folder from ``start``
    ($CLAUDE_PROJECT_DIR, else the working directory) upward, stopping below the home folder: a
    session opened in a repo inside a workspace finds the workspace's memory. None when none."""

    def at(d: Path) -> Path | None:
        found = (c for c in (d / "brain" / "brain.yaml", d / "brain.yaml") if c.is_file())
        return next(found, None)

    if path.is_file():
        return path
    if path.name == "brain.yaml":  # a file path written before a move: look beside it
        return at(path.parent)
    if path != Path():
        return at(path)
    start = (start or Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())).expanduser()
    start = start.resolve()
    home = Path.home().resolve()
    for d in (start, *start.parents):
        if d == home or d == Path(d.anchor):
            break  # never a brain.yaml in the home folder or the root for every folder below
        if found := at(d):
            return found
        if home not in d.parents:
            break  # outside the home folder only the start folder itself counts
    return None
