"""Agent class — high-level API composing all brain-core capabilities.

Consumers touch this one object. Each method is a thin, typed pass-through
to a capability module; capability checks are enforced at the Agent
boundary so misconfigured agents fail fast with actionable errors.

Lifecycle::

    agent = Agent.from_config("./brain.yaml")
    agent.start_session("sess-1")
    agent.remember("Ada prefers dark mode", kind="preference")
    agent.decide(action="deploy", reversible=True, risk="medium")
    ctx = agent.gather_context()        # uses current session
    summary = agent.template_summary()  # zero-LLM fallback
    agent.save_reflection(what_went_well=summary)
    agent.end_session()
    agent.close()

Or as a context manager::

    with Agent.from_config("./brain.yaml") as agent:
        ...
"""

from __future__ import annotations

import contextlib
import time
from datetime import date as Date
from pathlib import Path
from types import TracebackType
from typing import TYPE_CHECKING, Any, Self, cast, get_args

from brain_core.config import BrainConfig, RootConfig
from brain_core.distill import brain_distill
from brain_core.embed import EmbedUnavailable, WorkerEmbedder
from brain_core.journal import Journal
from brain_core.judge import JUDGE_MODEL, Runner
from brain_core.memory import episodic
from brain_core.memory.episodic import Event
from brain_core.models import run_api, run_claude
from brain_core.recall import brain_recall
from brain_core.remember import brain_remember
from brain_core.session import OPEN_HOURS, _minutes_ago, session_end, session_start
from brain_core.status import brain_status
from brain_core.storage.db import Database
from brain_core.storage.migrator import migrate
from brain_core.stores import (
    ArchiveStore,
    GraphStore,
    HindsightStore,
    NotesStore,
    SqliteStore,
    Store,
    TranscriptStore,
    VaultStore,
)
from brain_core.stores.base import Kind
from brain_core.stores.index import RecordIndex, terms
from brain_core.stores.vault import redact, refuses_write
from brain_core.stores.vectors import RECALL_FILL, VectorIndex

if TYPE_CHECKING:
    from brain_core.knowledge.net import GraphNet

# what the reply says about each part of recall that could not run
_DEGRADED = {
    "vectors": "the search by meaning was unavailable, so these results come from keywords alone",
    "judge": "the model judge was unavailable, so no model read whether these results answer",
}


REPAIR_WINDOW = 600.0  # seconds after a miss in which an answering recall is its repair


class Agent:
    """The five brain_* operations over every configured store, plus the session journal."""

    def __init__(
        self, config: BrainConfig, db: Database, data_dir: Path, config_path: Path | None = None
    ) -> None:
        self._config = config
        self._db = db
        self._data_dir = data_dir
        self.config_path = config_path
        self._current_session: str | None = None
        self._stores: list[Store] | None = None
        self._vectors: VectorIndex | None = None
        # (question, scope) -> what the judge said on its first page, for the pages after it
        self._judged: dict[tuple[str, str], dict[str, Any]] = {}
        self.last_stages: dict[str, float] = {}  # ms per stage of the last brain_recall
        # the last miss of this server (query, when, session): a recall soon after it in the same
        # session that answers is what the miss was looking for, a repair to propose (0.19.0)
        self._last_miss: tuple[str, float, str | None] | None = None

    # ── construction ─────────────────────────────────────────────────────────

    @classmethod
    def from_config(cls, config_path: Path | str) -> Self:
        """Load ``brain.yaml``, open SQLite, apply migrations, return Agent.

        Workspace paths in the YAML are resolved relative to the config file
        itself (not the caller's cwd). The ``data_dir`` is created on demand.
        """
        cfg_path = Path(config_path).resolve()
        config = BrainConfig.from_yaml(cfg_path)

        data_dir = _resolve_dir(cfg_path.parent, config.workspace.data_dir)
        data_dir.mkdir(parents=True, exist_ok=True)

        db = Database.connect(data_dir / "brain.db")
        migrate(db)
        return cls(config=config, db=db, data_dir=data_dir, config_path=cfg_path)

    # ── introspection ────────────────────────────────────────────────────────

    @property
    def name(self) -> str:
        return self._config.name

    @property
    def config(self) -> BrainConfig:
        return self._config

    @property
    def db(self) -> Database:
        """Escape hatch for raw SQL. Prefer the typed methods."""
        return self._db

    @property
    def data_dir(self) -> Path:
        return self._data_dir

    @property
    def current_session(self) -> str | None:
        return self._current_session

    @property
    def project_dir(self) -> Path:
        """The project this memory serves: brain.yaml's folder, or the folder above it when that
        is a brain/ folder (the visible layout). Claude Code runs there."""
        if self.config_path is None:
            return Path.cwd()
        d = self.config_path.parent
        return d.parent if d.name == "brain" else d

    def resolve(self, p: Path | str) -> Path:
        """A path from brain.yaml: ``~`` expanded, relative ones anchored at the yaml's folder."""
        base = self.config_path.parent if self.config_path else Path.cwd()
        return _resolve_dir(base, Path(p).expanduser())

    @property
    def journal(self) -> Journal:
        """data/journal.db (M1c), opened with the stores."""
        _ = self.stores
        return self._journal

    def _root(self, p: Path | RootConfig) -> tuple[Path, str | None]:
        """A notes or archive folder from brain.yaml, resolved, with its configured name."""
        if isinstance(p, RootConfig):
            return (self.resolve(p.path), p.name)
        return (self.resolve(p), None)

    @property
    def stores(self) -> list[Store]:
        """Every configured store (v0.2). SQLite first, then vault, Hindsight, graph as set."""
        if self._stores is None:
            s = self._config.stores
            self._stores = [SqliteStore(self._db)]
            # one bm25 scale for every markdown store; the journal keeps their history (M1c)
            self._journal = Journal(self.data_dir / "journal.db")
            index = RecordIndex(self._db, self._journal)
            if s.vault:
                self._stores.append(
                    VaultStore(self.resolve(s.vault), owner=self.name.lower(), index=index)
                )
            if s.hindsight:
                h = HindsightStore(s.hindsight.url, s.hindsight.bank, self.name)
                h.recall = s.hindsight.recall
                self._stores.append(h)
            # relations table in brain.db, always on; beside a vault a mirror of relations.md
            md = self.resolve(s.vault) / "relations.md" if s.vault else None
            self._stores.append(GraphStore(self._db, md))
            if s.transcripts and self.config_path:
                cwds = (
                    s.transcripts_cwd
                    if isinstance(s.transcripts_cwd, list)
                    else [s.transcripts_cwd]
                )
                roots = [self.resolve(c) for c in cwds if c] or [self.project_dir]
                self._stores.append(TranscriptStore(self._db, s.transcripts, roots))
            if s.notes:
                self._stores.append(NotesStore([self._root(p) for p in s.notes], index))
            if s.archive:
                self._stores.append(ArchiveStore([self._root(p) for p in s.archive], index))
        return self._stores

    @property
    def judge(self) -> Runner | None:
        """The model that picks the answering records, when ``recall.judge: model``."""
        cfg = self._config.recall
        if cfg.judge != "model":
            return None
        fn = run_api if cfg.runner == "api" else run_claude
        # no recall.model: the small model the eval measured, never the runner's own default.
        # The judge has its own short limit: recall must not wait ten minutes for a verdict
        return lambda system, prompt: fn(
            system, prompt, cfg.model or JUDGE_MODEL, timeout=cfg.judge_timeout
        )

    @property
    def vectors(self) -> VectorIndex | None:
        """The vector search beside the keyword index, when ``stores.vectors`` is set."""
        v = self._config.stores.vectors
        if v is None:
            return None
        if self._vectors is None:
            self._vectors = VectorIndex(self._db, WorkerEmbedder(v.model, v.idle_minutes))
        return self._vectors

    def graph_net(self) -> GraphNet | None:
        """The graph net (M4) when ``recall.graph`` is on and the vault holds claims."""
        if not self._config.recall.graph:
            return None
        from brain_core.knowledge.net import GraphNet
        from brain_core.stores.vault import VaultStore

        v = next((s for s in self.stores if isinstance(s, VaultStore)), None)
        if v is None or v.claims is None or v.index is None:
            return None
        return GraphNet(v.claims, v.index)

    def brain_recall(
        self,
        query: str,
        scope: str = "all",
        fmt: str = "concise",
        limit: int = 10,
        offset: int = 0,
        judge: bool = True,
        vectors: bool = True,
        as_of: Date | None = None,
        today: Date | None = None,
        hidden: bool = False,
    ) -> dict[str, Any]:
        """One query across every store, deduplicated and ranked. See :mod:`brain_core.recall`.

        ``judge=False`` and ``vectors=False`` switch those parts off for this call whatever the
        config says, for a caller that reads no verdict. (The hooks and session start do not
        come through here: they call :func:`brain_core.recall.brain_recall`, which has neither
        unless it is handed one.) The judge reads the first page only; a later page
        (``offset``) continues the order it gave."""
        key = (query.strip(), scope)
        index = self.vectors if vectors and query.strip() else None
        stages: dict[str, float] = {}
        if index is not None:
            # the worker is about to be asked anyway: give recent saves their vectors first.
            # If it cannot be reached, recall reports that and answers from keywords
            began = time.perf_counter()
            with contextlib.suppress(EmbedUnavailable):
                index.fill(limit=RECALL_FILL)
            stages["fill"] = round((time.perf_counter() - began) * 1000, 1)
        out = brain_recall(
            self.stores,
            query,
            scope=scope,
            fmt=fmt,
            limit=limit,
            offset=offset,
            vectors=index,
            candidates=self._config.recall.candidates,
            judge=self.judge if judge else None,
            judge_candidates=self._config.recall.judge_candidates,
            # a later page continues the order the judge gave the first one, with no new call
            picked=self._judged.get(key) if judge and offset else None,
            graph=self.graph_net(),
            as_of=as_of,
            today=today,
            timings=stages,
            judge_when=self._config.recall.judge_when,
            hidden=hidden,
        )
        # the time of each stage, read by the MCP wrapper into the call's metrics row (0.19.0)
        self.last_stages = stages
        judgement = out.pop("judgement", None)
        if offset == 0:
            self._judged.pop(key, None)
            if judgement is not None:
                self._judged[key] = judgement
                while len(self._judged) > 8:  # the last few questions are all paging needs
                    self._judged.pop(next(iter(self._judged)))
        down = [
            (part, str(state).removeprefix("unavailable: "))
            for part in _DEGRADED
            if str(state := out["stores"].get(part, "")).startswith("unavailable")
        ]
        for part, reason in down:
            # a fallback nobody hears of can last for days: the event is what a health check counts
            self.log_event("recall_degraded", {"part": part, "reason": reason})
        if down:
            out["degraded"] = (
                "Recall fell back: "
                + "; ".join(f"{_DEGRADED[part]} ({reason})" for part, reason in down)
                + ". Say that memory search is degraded, and search again in other words "
                "before saying something is not on record."
            )
        read = out.get("judge_read", {})
        miss = out.pop("miss", None)
        if miss is not None and miss.get("judged"):
            if offset == 0:
                self.log_event(
                    "recall_miss", {"query": redact(query)[:200], "scope": scope, **miss}
                )
                self._last_miss = (query, time.monotonic(), self.current_session)
            # the judge is right about what it read; the miss is usually the search's, so the
            # verdict is reported as what was read and never as an order to deny
            out["not_in_memory"] = (
                f"A model read the {read.get('read')} closest of {read.get('gathered')} candidates "
                "and none answers. That is a miss of this search, not proof of absence: search "
                "once more in other words (a synonym, the name it would be filed under, a date "
                "or a scope). When a retry finds it, teach it: brain_remember(kind='key', "
                "text=<this question>, source=<that result's source>). Only if the retry finds "
                "nothing either, say it is not on record. The results below are the nearest "
                "topics, not answers."
            )
        elif out.get("judged") == "partial":
            out["thin_recall"] = (
                f"The records found hold only part of the answer (a model read "
                f"{read.get('read')} of {read.get('gathered')} candidates). Search again in other "
                "words for the missing part before answering."
            )
        elif miss is not None and offset == 0:
            # a miss is an eval case waiting to be written; brain daily and brain_status list them
            self.log_event("recall_miss", {"query": redact(query)[:200], "scope": scope, **miss})
            self._last_miss = (query, time.monotonic(), self.current_session)
            out["weak_match"] = (
                "No record holds most of what was asked. The memory may use other words: "
                "search again with synonyms or the name it would be filed under. When a retry "
                "finds it, teach it: brain_remember(kind='key', text=<this question>, "
                "source=<that result's source>). If no retry finds it, say it is not on record."
            )
        if miss is None and offset == 0:
            self._repair_candidate(query, out)
        return out

    def _repair_candidate(self, query: str, out: dict[str, Any]) -> None:
        """A recall that answers within REPAIR_WINDOW of a miss in the same session: the miss
        and the record that answered are proposed as a search key (brain daily stages it in the
        inbox). Nothing is taught by code: a person or the agent confirms it."""
        last = self._last_miss
        if last is None or not out.get("results") or out.get("judged") == "partial":
            return  # a partial answer is no repair, and the miss waits for the next one
        missed, at, session = last
        self._last_miss = None
        if session != self.current_session or time.monotonic() - at > REPAIR_WINDOW:
            return
        if missed.strip().lower() == query.strip().lower():
            return
        top = out["results"][0]
        self.log_event(
            "repair_candidate",
            {
                "query": redact(missed)[:200],
                "source": top.get("source", ""),
                "id": top.get("id", ""),
            },
        )

    def _learn(self, missed: str, source: str) -> dict[str, Any]:
        """Miss repair: ``missed`` came back weak, a retry found the record at ``source``."""
        vault = next((s for s in self.stores if isinstance(s, VaultStore)), None)
        words = terms(missed)[:12]
        if not vault or not vault.index:
            raise ValueError("kind='key' needs a vault: the learned words are kept there")
        if not words or refuses_write(missed):
            raise ValueError("text must be the question that missed, in plain words")
        rid = vault.index.find(source)
        if not rid:
            raise ValueError(
                f"no record has source {source!r}; pass the `source` of a brain_recall result"
            )
        vault.learn(rid, " ".join(words))
        # each repair is a labelled eval case: this question must find this record
        self.log_event("recall_repair", {"query": missed[:200], "id": rid, "source": source})
        return {"kind": "key", "id": rid, "status": "written", "learned": " ".join(words)}

    # ── session lifecycle ────────────────────────────────────────────────────

    def start_session(self, session_id: str) -> None:
        """Set the active session id, the default for log_event until :meth:`end_session`."""
        if not session_id.strip():
            raise ValueError("session_id must not be empty")
        self._current_session = session_id

    def end_session(self) -> None:
        self._current_session = None

    # ── memory ───────────────────────────────────────────────────────────────

    def log_event(
        self,
        event_type: str,
        payload: dict[str, Any] | None = None,
        session_id: str | None = None,
    ) -> Event:
        sid = session_id if session_id is not None else self._current_session
        return episodic.log_event(self._db, event_type, payload=payload, session_id=sid)

    def recent_events(
        self,
        session_id: str | None = None,
        event_type: str | None = None,
        limit: int = 50,
    ) -> list[Event]:
        return episodic.recent_events(
            self._db,
            session_id=session_id,
            event_type=event_type,
            limit=limit,
        )

    def brain_remember(
        self,
        text: str,
        kind: str,
        *,
        domain: str = "",
        source: str = "",
        mission: str | None = None,
        when: Date | None = None,
        force: bool = False,
        **extra: str,
    ) -> dict[str, Any]:
        """Write-through to every store with per-layer status. See :mod:`brain_core.remember`.

        ``kind='key'`` is miss repair: ``text`` is a question that came back weak, ``source``
        the ``source`` of the recall result that answered it. The question's words become
        search keys of that record."""
        if kind == "key":
            return self._learn(text, source)
        if kind not in get_args(Kind) or kind == "transcript":
            raise ValueError(
                f"kind must be one of {'|'.join(k for k in get_args(Kind) if k != 'transcript')}"
                "|key"
            )
        out = brain_remember(
            self.stores,
            text,
            cast(Kind, kind),
            domain=domain,
            source=source,
            mission=mission,
            when=when,
            force=force,
            **cast(dict[str, Any], extra),
        )
        if self.vectors is not None and out["status"] in ("written", "partial"):
            out["layers"]["vectors"] = self._vector_layer()
        # the session journal: brain_session('end') reports and summarises these
        episodic.log_event(
            self._db,
            "brain_remember",
            payload={
                "kind": kind,
                "id": out.get("id", ""),
                "status": out["status"],
                "text": out["text"][:200],
                "contradiction": "contradiction" in out,
            },
            session_id=self._current_session,
        )
        # this server's own session first: one it started and has not ended is open, whatever
        # another window on this agent closed since. With none, the rule the sessions_opened
        # trait reads: the journal's last start has no close after it and is younger than
        # OPEN_HOURS (older, that session crashed)
        own = self._current_session is not None and self.recent_events(
            session_id=self._current_session, event_type="session_start", limit=1
        )
        start = self.recent_events(event_type="session_start", limit=1)
        end = self.recent_events(event_type="session_end", limit=1)
        if not own and (
            not start
            or (end and end[0].id > start[0].id)
            or _minutes_ago(start[0].occurred_at) >= OPEN_HOURS * 60
        ):
            out["hint"] = (
                "No started session is open: call brain_session('start') before the next write."
            )
        return out

    def _vector_layer(self) -> dict[str, str]:
        """A save never waits for the model: its vector is made now only if the embed worker
        is already up, else on the next recall or ``brain index``."""
        assert self.vectors is not None
        try:
            self.brain_sync()
            done = self.vectors.fill(limit=RECALL_FILL, start=False)
        except EmbedUnavailable as e:
            return {"status": "pending", "detail": str(e)[:120]}
        left = len(self.vectors.pending())
        if done and not left:
            return {"status": "written", "detail": self.vectors.model}
        return {"status": "pending", "detail": f"{left} records wait for the embed worker"}

    def brain_sync(self) -> None:
        """Bring the record index in line with the files (a store does it when it is searched)."""
        for s in self.stores:
            if getattr(s, "index", None) is not None:
                with contextlib.suppress(OSError):  # a vault that is away keeps its rows
                    s.read("fact", "sync", 1)
                    s.read("knowledge", "sync", 1)  # a notes store answers only this kind

    def brain_session(
        self,
        phase: str,
        session_id: str | None = None,
        *,
        executive_state: str | None = None,
        critique: str | None = None,
        sync: str | None = None,
    ) -> dict[str, Any]:
        """START block or END writes. See :mod:`brain_core.session`."""
        if phase == "start":
            return session_start(self, session_id)
        if phase == "end":
            return session_end(
                self, session_id, executive_state=executive_state, critique=critique, sync=sync
            )
        raise ValueError("phase must be 'start' or 'end'")

    def brain_distill(
        self,
        source: str,
        *,
        text: str | None = None,
        title: str | None = None,
        author: str | None = None,
        published: str | None = None,
    ) -> dict[str, Any]:
        """Capture a source into ``raw/``. See :mod:`brain_core.distill`."""
        return brain_distill(
            self, source, text=text, title=title, author=author, published=published
        )

    def brain_status(self) -> dict[str, Any]:
        """Health in one call. See :mod:`brain_core.status`."""
        return brain_status(self)

    # ── lifecycle ────────────────────────────────────────────────────────────

    def close(self) -> None:
        self._db.close()
        if getattr(self, "_journal", None) is not None:
            self._journal.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()


def _resolve_dir(base: Path, p: Path) -> Path:
    return p if p.is_absolute() else (base / p).resolve()
