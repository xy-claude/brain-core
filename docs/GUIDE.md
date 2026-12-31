# Guide

How brain-core works, the first session, what is in the agent folder, and how memory is kept. Installing is in [Install details](INSTALL.md); the measurements are in [Does it work?](EVALS.md).

- [What it does for you](#what-it-does-for-you), [The problem](#the-problem), [What you get](#what-you-get), [How it works](#how-it-works), [First session](#first-session), [What is in the agent folder](#what-is-in-the-agent-folder), [The five tools](#the-five-tools), [Is it an MCP server or a tool?](#is-it-an-mcp-server-or-a-tool), [Is it RAG? Yes: keyword RAG, built for an agent's brain](#is-it-rag-yes-keyword-rag-built-for-an-agents-brain), [Mental models](#mental-models), [Derive](#derive), [Dream](#dream), [How memory is organised](#how-memory-is-organised), [Twelve traits, innate and grown](#twelve-traits-innate-and-grown), [Memory constellation](#memory-constellation), [Roadmap](#roadmap)

## What it does for you

brain-core gives your Claude Code agent a memory it owns. What you tell it is kept as Markdown files on your computer, one memory per project, and found again by its words, and by its meaning when search by meaning is installed. It plugs into Claude Code through MCP (the standard way to give Claude Code new tools) with five tools: a session start and end, remember, recall, distill a source, and a health check. Other coding agents can use the same memory: [Works with](../README.md#works-with).

- **Remembers across sessions.** Each session starts with a short brief: recent decisions, facts that changed, corrections you gave.
- **Finds things by words, and by meaning when you add it** (`--vectors` at install). Every answer names the file and date it came from, and a weak match is reported as weak instead of passed off as an answer.
- **Keeps the old value when a fact changes.** The new value comes first, and the old line stays in the file.
- **Captures what you said.** Hooks save the session as it goes, and a failed command brings back what earlier sessions did about it.
- **One memory per project.** Each project has a `brain/` folder you can open, read and edit like any other notes.
- **Backs itself up.** A daily job writes the next brief and backs up the memory's history.
- **Shows you its memory** as a page of stars: [Memory constellation](#memory-constellation).
- **Tells you when it is out of date,** and `brain update` updates it.
- **Suggests what to remember (opt-in).** `brain derive` reads your past sessions and stages the facts, decisions and corrections worth keeping, each with the words you said; nothing is saved until you confirm. [More](#derive)
- **Tidies itself (opt-in).** `brain dream` proposes retiring lines a newer one replaced, merging lines that say the same thing, and the patterns several lines show; you confirm each. [More](#dream)
- **Short briefings and sources.** Optional mental models summarise what matters, each line citing its record; distill files a web page, PDF or video for the agent to learn from.

## The problem

Every session with a coding agent starts from zero. You explain the project again, the decision you made last week again, the thing it got wrong on Tuesday again. Memory add-ons exist, but they put your notes in someone's cloud, or expose 30 tools the agent cannot choose between.

brain-core is the opposite: local, five tools, markdown files you own, and an eval with labelled answers whose numbers are published in [Does it work?](EVALS.md).

## What you get

- **Sessions that start where the last one ended.** Each one opens with yesterday's brief, your decisions, the facts that changed and the corrections you gave.
- **Five tools, not thirty.** One local MCP server the agent uses by itself.
- **Files you can read.** Memory is markdown in a folder on your disk, indexed by SQLite, with optional local vectors for search by meaning.
- **Nothing in someone's cloud.** Memory stays on your disk. What does go out: one version check a day to PyPI, the pages you ask it to distill, and the text that the features using a model send to Anthropic: derive, dream, mental models and the model judge. [What leaves the machine](THREAT_MODEL.md#what-leaves-the-machine) lists each one and how to turn it off.
- **Search you can check.** Every result names its file and date, a weak match is reported as weak, and recall is scored against labelled answers (on our own vault the labels were written by a model and have not yet been checked by a person). The numbers, including the ones that are not flattering, are in [Does it work?](EVALS.md)

It is for one person running one or more agents on their own computer. It is not a hosted service and not a team product.

## How it works

1. **`brain init` scaffolds an agent folder.** It writes a `CLAUDE.md` with the agent's name and yours, five rule files (identity, doctrine, authority, memory, system), three skills, four hooks (a safety block, the brief at session start, capture of what you said, recall of past fixes when a command fails), an `.mcp.json`, and a visible `brain/` folder that holds `brain.yaml`, an empty vault and the data. Claude Code reads that folder as a project, so the agent knows how to use its memory from the first message.
2. **`brain serve` runs as an MCP server inside Claude Code.** It exposes exactly five tools. The agent calls them the way it calls any other tool; you never run them by hand.
3. **Every session has a shape.** The agent opens with `brain_session('start')`, which returns one block: today's brief, the executive state, the mental models, a recall for each of the top two missions, the inbox count, and a flag if the previous session crashed. In Claude Code a hook has already put the brief in context (at most 3,000 tokens of it), so the block does not repeat it. It closes with `brain_session('end')`, which files the day's archive and rewrites state for tomorrow.
4. **Memory is written, not inferred.** When you say something worth keeping, the agent calls `brain_remember(text, kind)`. The text goes to the vault first, then SQLite, and a relation also goes to the relations table; the reply says what each layer did. The agent can pass `keys`, the other words you might ask for that memory by, and they are saved in the vault and indexed beside the text. A duplicate is skipped. A fact whose value changed gets a `⚠ Fact changed` banner, the old line stays, and recall ranks the old value below the new one.
5. **Recall is one query, answered from a keyword index.** `brain_recall(query)` searches one SQLite FTS5 index built from every record in the vault and your notes folders. It matches words, word forms, dates written in words, and the search keys saved with each memory, and ranks by bm25 and recency. Each result names its file and date, a replaced value is marked `superseded`, and the reply is capped at 6k tokens. When nothing holds most of what was asked, the reply says `weak_match`, so the agent searches again in other words and then teaches the memory the question that missed.
6. **Two cron jobs do the housekeeping.** `brain daily` writes the next morning's brief and backs up the journal. `brain weekly` archives sessions older than 30 days into a monthly summary, refreshes the mental models, and drafts a rule when the same kind of correction keeps coming back.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="img/architecture-dark.png">
  <img src="img/architecture-light.png" alt="Brain-Core sits between your AI agent and its memory. The agent uses five tools. Every memory is saved to the vault of text files first, then indexed by SQLite FTS5 with bm25 ranking, and, when vector search is on, also searched by meaning on every recall, through one worker shared by every agent. Mental models, short cited briefings, are written into the vault. An optional read-only archive holds memory imported from another tool and ranks below the originals. Searches run on the index and come back with their source. Hooks and scheduled jobs feed it, and a weak-match and miss-repair loop improves it with use. Opt-in, brain derive and brain dream have a small model at Anthropic, Haiku by default, suggest memories, merges and retirements, which wait in the inbox until confirmed." width="900">
</picture>

The picture shows the core. The full architecture, with the journal, entities, claims and the graph net, is in [`ARCHITECTURE.md`](ARCHITECTURE.md).

## First session

<img src="img/demo.gif" alt="brain init and brain doctor on a new agent, then a real session: a memory saved with search keys, a changed fact with its banner, a recall in the same words, a recall in other words, and a question that was never saved coming back as a weak match" width="900">

<img src="img/session.svg" alt="first session transcript: session start, a memory saved with search keys, a changed fact, three recalls" width="820">

```bash
cd ~/Agents/Atlas && claude
```

The agent's `CLAUDE.md` tells it to open with `brain_session('start')`. What comes back:

```json
{
  "session_id": "s-20261102-a1b2c3",
  "date": "2026-11-02",
  "recovery": null,
  "brief": "# Daily Brief — 2026-11-02 ...",
  "executive_state": "## Primary Objective ... ## Top Missions ... ## Pending Decisions ...",
  "inbox": 0,
  "peers": [],
  "mental_models": {"active-priorities": "..."},
  "missions": {"M-001 first mission": [ ...3 recall hits... ]}
}
```

On day one the brief is empty and the executive state is the template. That is expected. Spend the first session telling the agent what you are working on: the project, the stack, the decisions already made, how you like to work. Each statement that matters becomes a `brain_remember` call, and the reply shows what every layer did:

```json
{"status": "written", "id": "9f2c…", "layers": {"vault": {"status": "written", "detail": "facts.md › System"},
                                 "sqlite": {"status": "written"}}}
```

Things to try in that first session:

- **State a fact, then change it.** "The API listens on 8887." Later: "Correction, it is 8888." The second write returns a `⚠ Fact changed` banner and `vault/facts.md` keeps both lines.
- **Give it a source.** Paste a URL or a GitHub repo and ask it to distill it. The page lands in `vault/raw/` untouched, and the agent compiles a page in `vault/knowledge/`.
- **Ask about something from earlier.** "What did we decide about the database?" is one `brain_recall` call, and each hit names the file it came from. Ask for something that was never said and the reply carries `weak_match` instead of a confident near miss.
- **Open the vault in your editor.** Every write you just saw is a line in a markdown file. Edit it if the agent got it wrong.

Say "thanks, we're done" and it runs `brain_session('end')`. Tomorrow at 06:07 `brain daily` writes the next brief from what you did today, and the next `claude` session opens with it.

## What is in the agent folder

```
~/Agents/Atlas
├── CLAUDE.md                 identity and the five-tool protocol (with the rules: about 3k tokens always loaded)
├── .claude/
│   ├── rules/                01-identity 02-doctrine 03-authority 04-memory 05-system
│   ├── skills/               distill, session-end, brain-check
│   ├── hooks/                block-dangerous-bash.sh (rm -rf, force-push, curl|sh …)
│   └── settings.json         wires the hooks: brief at start, capture at stop and before
│                             compaction, recall of past sessions when a command fails
├── .mcp.json                 brain serve .
├── AGENTS.md                 the memory protocol for other harnesses; the installer adds it with --for
└── brain/                    the memory, in one folder you can open
    ├── brain.yaml            stores, session files, cron schedule
    ├── memory-graph.html     the memory constellation: brain graph view, refreshed at session end
    ├── .gitignore            keeps data/ and memory-graph.html out of git
    ├── traits.yaml           the twelve traits brain_status() scores
    ├── vault/                facts.md patterns.md decisions_log.md corrections.md relations.md
    │   ├── entities/         one note per entity: a stable id, its type, its aliases
    │   ├── record_meta.md    search keys, source, replaced values and valid dates, by record id
    │   ├── claim_reviews.md  a person's verdicts on claims: reject, retract, restore, ack
    │   ├── sessions/         one file per day (HSAM)
    │   ├── knowledge/ raw/   the LLM-wiki: immutable sources, compiled pages
    │   └── executive_state.md  objective, missions, pending decisions
    ├── data/brain.db         SQLite: the FTS5 index of every record, transcript index, event log, relations mirror, claims
    └── data/journal.db       SQLite: when the vault held each version of each record and claim row; backed up daily, never rebuilt
```

Paths in `brain/brain.yaml` are relative to it: `./vault`, `./data`, and `../CLAUDE.md` for a project file.

Everything is markdown or SQLite. Open the vault in Obsidian, grep it, commit it, delete a line. The agent will not mind.

## The five tools

| Tool | One call does |
|---|---|
| `brain_session('start')` | the whole start block: daily brief, executive state, mental models, a recall per mission, inbox count, and a flag if the last session crashed |
| `brain_recall(query, scope, as_of)` | one query over the keyword index of the vault, any `stores.notes` folders and any `stores.archive` folders (each a path, or `{path, name}`: record ids use the name, so a moved folder keeps them) (older memory exported from another tool, ranked below your own records), plus the Claude Code transcripts of this folder. Deduplicated, ranked by bm25 and recency, capped at 6k tokens. Each result carries its source; `weak_match` says when nothing really fits; `scope='transcript'` is what past sessions said and ran, useful on day one. With `recall: {graph: true}` (off by default since 0.18.0), a question that names an entity also walks the relations around it, two steps out: they join the ranking with their `path`, and a `claims` block says whether each was true on the day asked (`as_of`, default today) |
| `brain_remember(text, kind, keys)` | writes vault → SQLite (→ relations table for a relation) and reports each layer. `keys` are extra words to find it by. Only the same words again are skipped as a duplicate. A line that differs from a held one only by values (numbers, dates, weekdays) or a negation gets a `⚠ Fact changed` banner, and the old line stays. Any other close line is written and named as `possible_change`; the same text again with `extra={'supersedes': id}` marks it as the replacement. `kind='key'` teaches an existing memory a question that missed it |
| `brain_distill(source)` | captures a URL, GitHub repo, YouTube video, PDF, file or pasted text into an immutable `raw/` folder for the agent to compile. A local file only below the workspace, the vault or a folder in `capture.allow` (default `~/Downloads`, `~/Documents`, `~/Desktop`), never a hidden one; a URL only on a public host unless `capture.private_urls: true` |
| `brain_session('end')` | closes the day's session file, rewrites state and critique, writes the clean-close marker |

The fifth tool is `brain_status()`, health in one call: which stores are up, how many tokens the always-loaded context costs, whether a session is open, which decisions are waiting on you, the questions memory could not answer in the last 30 days, and the twelve traits with their evidence.

## Is it an MCP server or a tool?

Both. One Python package, three ways in:

| Piece | What it is | Who uses it |
|---|---|---|
| `brain serve` | an MCP server that Claude Code starts from the agent's `.mcp.json` and that exposes five tools | the agent, every session, without you touching it |
| `brain` command | a CLI: `brain init`, `brain adopt`, `brain move`, `brain update`, `brain doctor` (`--usage` for latency, reply size and misses against repairs), `brain version`, `brain index`, `brain models`, `brain graph`, `brain cron install`, `brain desktop`, `brain daily`, `brain weekly`, `brain retire` (a record out of plain recall, reversibly), `brain purge` (a fact's text gone for good, backed up first); and `brain brief`, `brain capture`, `brain recall`, which the hooks call (`brain lessons` is an optional fourth) | you, once at setup, then cron and the hooks |
| `brain_core.Agent` | the Python library both of the above sit on | the eval runner, the demo script, your own scripts |

## Is it RAG? Yes: keyword RAG, built for an agent's brain

RAG means retrieval-augmented generation: find the relevant text first, then let the model answer from it. brain-core does that on every `brain_recall`. It finds the matching records in your files and hands them to the agent with their sources, and the agent answers from those.

What it is not, by default, is vector RAG. The plain install has no embedding model and no vector database. Retrieval runs on a keyword index (SQLite FTS5, ranked by bm25), and that is on purpose: it is built for an agent's own memory, and it is built to get better the longer the agent is used.

**Why this shape fits an agent's brain.** Most RAG is built for a pile of documents nobody wrote for search: manuals, tickets, a wiki. An agent's memory is different. It is short records the agent writes on purpose, one fact, decision or correction at a time, so the work of making a record findable can be done once, at the moment it is saved, by the model that understands it.

**How it gets smarter with use.**

| Step | What happens | What it leaves behind |
|---|---|---|
| Saving | The agent saves a memory with `keys`: the other words you might ask for it by | A record that answers questions phrased differently from the text |
| A weak search | `brain_recall` says `weak_match` when nothing holds most of what was asked | No guess passed off as an answer |
| Repair | The agent searches again in other words, then calls `brain_remember(kind='key')` with the question that missed | That question finds the record next time, for every later session |
| Review | `brain_status` lists the questions memory could not answer in the last 30 days | A list of gaps to fill |
| Measurement | `tests/eval/from_repairs.py` turns repaired misses into labelled eval questions | A test that grows from real use |
| Briefing | Mental models are rewritten when one new record matches their question | A summary that stays current |

Every miss that gets repaired is a miss that does not happen again, and the repair is a line in a markdown file you can read. In CI, the fixture brain after thirty days of sessions scores higher than the same brain on day one.

**Keyword index or vector database.**

| | Keyword index (brain-core) | Vector database |
|---|---|---|
| How it matches | The words in the question against the words in the record; rare words count more | Text becomes a list of numbers; the closest numbers win |
| Exact things: names, ports, versions, error text | Strong: `port 5432` finds the record that says 5432 | Weaker: returns anything about ports or databases |
| Different wording with no shared words | Misses unless the record has search keys | Strong: "car" finds "vehicle" with nothing extra saved |
| A value that changed | The new value ranks first and the old one is marked `superseded` | Old and new look almost identical, so the old one can come back first |
| Speed | About 105 ms a search on a 7,200-record vault | About 2 s on the self-hosted store measured here |
| What you run | One SQLite file, rebuilt from the vault | An embedding model and a vector store (about 2 GB for the self-hosted one measured here) |
| Why a result came back | You can see it: these words matched | Hard to say: the numbers were close |
| Large piles of text nobody wrote keys for | Weaker: it only knows the words on the page | Strong: the job it was built for |

**Why vectors are off by default.** A first test, on 143 labelled questions from a real seven-month vault, used an earlier setup and did not show a gain worth its cost. Today's optional vectors (`--vectors`) use a stronger model as a second search, and on [LongMemEval-S](EVALS.md#longmemeval-s-a-public-set) they found 33 more of the 470 and lost none. What the first test showed:

- A small static embedding model blended into the ranking found 113 of 143 against 110 for keywords alone: seven questions fixed and four broken, a tie. That is one small model and one way of combining the two, not a verdict on vector search.
- That blend returned a changed value ahead of its replacement. For a memory, serving the old value is the worst kind of error.
- Search keys closed the wording gap instead: reworded questions went from 13 of 75 found to 51 of 75, at no cost at query time.
- Hindsight, a self-hosted vector memory, found the same 50 of 75 on the recall path at about 2 s a query against about 45 ms for keywords then (about 105 ms today, on a vault grown to 7,200 records). brain-core dropped it in 0.23.0.
- A keyword index needs nothing installed or kept alive, so the plain install takes about a minute and the index can be deleted and rebuilt from the files (the event log and tool metrics, which only `brain.db` keeps, are lost; `brain doctor` counts them).

The limit is real: about a third of reworded questions still miss, and a vector database is the better tool for a large body of documents nobody has written keys for. Local vectors (`--vectors`) add an optional second search by meaning beside the keyword index for anyone who wants one. The full table and method are in [Does it work?](EVALS.md)

## Mental models

Search answers a question. A mental model answers a standing one before it is asked: what the priorities are, how you like to work, what was decided and why. Add a `models:` block to `brain.yaml` and `brain models` writes each as a short markdown file in `vault/models/`:

```
- No git push unless told. He is sole commit author, one short subject line. [patterns.md:120][corrections.md:149]
- Do only what was asked; never bundle "while I'm at it" edits. [patterns.md:94][patterns.md:112]
```

Every claim names the file and line it rests on, and a claim that cites nothing is dropped before the file is written. A model is marked stale only when a record it cited changes or disappears, or when new records match its question. The session start loads them; `brain daily` rewrites the stale ones. The writing is done by the Anthropic API with your key (`runner: api`, the default; `uv tool install 'brain-core-mcp[api]'`), or by your own Claude Code login if you opt in (`runner: claude`, personal use on your own machine). They are briefings, not memory: recall never returns them, and the cited line is the source.

## Derive

Memory should not depend on the agent remembering to call `brain_remember`. Add a `derive:` block to `brain.yaml` and `brain daily` has a small model read the sessions since its last run and stage the facts, decisions and corrections worth keeping in the inbox (patterns come from `brain dream`, which reads two or more records):

```yaml
derive:
  runner: claude        # your own Claude Code login; or api, with an Anthropic API key (the default)
  # model: claude-haiku-5-5
  # calls: 6            # model calls per run, at most
  # backfill_days: 2    # how far back the first run reads
```

```
- derive proposal (2026-12-01, transcript c1a27877, said by the user): [decision] Releases ship on Fridays. Quote: "we ship on Fridays". Confirm with brain_remember(kind='decision'), or delete this line
```

Each proposal carries a quote that must appear word for word in what the model read, from the speaker it names; an item without one is dropped, so the model cannot invent what was said. A proposal whose text names a detail its quote lacks (a path, a number, a variable, a file name), or a word another message gave it, is dropped too, and so is one that a record or a sentence of the always-loaded files (`status.context_files`) already says. One remark makes one proposal. A page pasted into a session is part of what was said, though, and can be quoted: that is why nothing is saved until you or the agent confirm the line with `brain_remember`. A deleted line does not come back. What leaves the machine: the user and assistant prose of this project's past sessions, masked for secrets as the transcript index is, goes to Anthropic through the runner the block names. Tool calls and their output are not sent. `brain derive --dry-run` prints what a run would stage.

A run never reads further back than 14 days, however long derive was off. `calls` is 1 to 50 and `backfill_days` 0 to 14. When the call cap stops a run, the daily brief says "Derive reached its call cap; older sessions wait for the next run". The model runs for one workspace at a time: a run waits up to 30 minutes for another workspace's run to free the model lock, then is skipped with an error in the brief. A run with nothing new to read returns at once; only a run with new lines waits for the model lock.

## Dream

Memory also needs tidying: a fact a newer one replaced still sits in the vault, two lines say the same thing, a habit shows across several lines that none of them states. Add a `dream:` block to `brain.yaml` and `brain weekly` has a small model read groups of related facts and patterns and stage three kinds of proposal in the inbox:

```yaml
dream:
  runner: claude        # your own Claude Code login; or api, with an Anthropic API key (the default)
  # model: claude-haiku-5-5
  # calls: 4            # groups sent per run, at most
  # min_new: 20         # new records since the last dream before a run calls the model
```

```
- dream proposal (2026-12-06): retire 3f2a9c0e1b7d4a55 "The deploy window is Friday afternoon" (2026-11-01), replaced by 8c1e4b2a9f0d3e77 "The deploy window is Thursday afternoon" (2026-12-01). Confirm with brain retire 3f2a9c0e1b7d4a55 --reason "replaced by 8c1e4b2a9f0d3e77", or delete this line
- dream proposal (2026-12-06): [pattern] Moves the deploy window often. (parents: 3f2a9c0e1b7d4a55, 8c1e4b2a9f0d3e77). Confirm with brain_remember(kind='pattern', source='dream: parents 3f2a9c0e1b7d4a55, 8c1e4b2a9f0d3e77'), or delete this line
```

Lines are grouped by their nearest stored vectors, or by shared words when the brain has no vectors. Every proposal names the record ids it rests on (its parents), and one that cites a line outside its group, calls the older line the replacement or repeats a pattern already held is dropped. A merge is the third kind: one sentence for lines that say the same thing. Nothing changes in memory until you or the agent confirm a line as it says, and a deleted line does not come back, in other words either, while it names the same parents. A run waits until `min_new` records were written since the last one and sends at most `calls` groups, largest first; the groups left over go in the next runs, and a group already sent waits until a new line joins it. A failed run is tried again the next week, and `brain daily` lists the proposals waiting and a failed run. Dream and derive share one model lock per machine: a run waits up to 30 minutes for another workspace's model run, then is skipped and tried again the next week. What leaves the machine: the text of the grouped facts and patterns (up to 30 lines a group, `calls` groups a run) goes to Anthropic through the runner the block names. `brain dream --dry-run` prints what a run would stage.

## How memory is organised

| Kind | Lives in | Written as |
|---|---|---|
| fact | `vault/facts.md` under `## Domain` | `- text (date)` |
| pattern | `vault/patterns.md` | `- **title** — text (date)` |
| decision | `vault/decisions_log.md` | `## date — title` + Decision / Reason / Classification / Confidence |
| correction | `vault/corrections.md` | `### [date] title` + Error / Correction / Implied rule / Theme |
| note | `vault/sessions/YYYY-MM-DD.md` | a bullet under an HSAM section |
| relation | `vault/relations.md` (mirrored in `data/brain.db` for older versions) | `- [[subject]] —[predicate]→ [[object]] (recorded: date)`; a role, `—[USES: graph-database]→`, a literal object, and a stated date `(YYYY-MM-DD)` are claims' (M3) |
| raw | `vault/raw/` | immutable source with sha256; the agent compiles `vault/knowledge/` |
| key | `vault/record_meta.md` | `- <record id> \| keys: … \| source: … \| supersedes: …`, one append-only line per record |

**Claims.** brain-core reads every relation as a claim: who, what, the role and the object. The claim keeps each line that supports it as evidence, with the day the text gives and the day brain-core first held that line. `brain claims list --as-of 2026-06-01` says which claims were true on that day: true, false or unknown, and never true by default. `brain claims list --known-at 2026-11-24` gives the evidence brain-core held then, read with today's entity notes (a later merge applies to it). Two claims that cannot both hold (`USES: graph-database` Neo4j and Kuzu, on the same days) are a conflict, raised by `brain doctor` until a person acknowledges it in `claim_reviews.md`. `brain index --check` rebuilds the claims from the files and compares. Details in [`VAULT_SCHEMA.md`](VAULT_SCHEMA.md).

Rules: idempotent by content hash, append-only, nothing deleted. Text that looks like a common secret (API tokens, private keys, JWTs) is refused before any store sees it; the filter knows formats, so an unusual key can pass and is yours to keep out. The SQLite index is a cache: delete it and it is rebuilt from the files, except the event log and tool metrics, which only `brain.db` keeps (`brain doctor` counts them). `data/journal.db` is not a cache: it holds when the vault held each record, which no file can give back. Never delete it to rebuild; `brain daily` backs it up and `brain journal restore` merges a backup. An agent whose relations are still only in `brain.db` (0.9.1 and before) moves them into `relations.md` with `brain graph migrate`, behind a checked backup; until then recall reads them where they are, and a new relation is refused with that instruction. Details in [`VAULT_SCHEMA.md`](VAULT_SCHEMA.md).

## Twelve traits, innate and grown

A brain-core agent is born with twelve traits and grows them with experience. Innate is what `brain init` ships and what survives a cold start with the vault wiped; grown is what accumulates in the vault. `brain_status()` scores each from evidence on disk, and `brain daily` logs one line a day so the curve shows over weeks.

| Memory | Control | Social |
|---|---|---|
| Working memory | Learning | User model |
| Episodic memory | Reasoning and planning | Authority |
| Semantic memory | Decision | |
| Procedural memory | Metacognition | |
| | Execution | |
| | Goal management | |

A trait never gets one number. It gets signals, each with a sample size and a verdict: defensible when the answer key comes from a file the agent did not write that session, cost when it is a size or an age, pending when the evidence does not exist yet. Artefact counts and self-written scores are not signals. The two memory traits read the last recall eval you ran with `--out data/eval.json`. The list and the research behind it: [`TRAITS.md`](TRAITS.md).

## Memory constellation

`brain graph view` draws the project's memories as a star field in one page, `brain/memory-graph.html` beside brain.yaml, and prints where it wrote it with the counts: memories, entities and links by type. A project still on the old layout (brain.yaml at its root) gets the page in its data folder, which git already ignores there; `brain move` puts it in `brain/`. `--open` opens it in the system browser. Every session end writes it again; `session: {graph_view: false}` in brain.yaml turns that off. A failure there never stops the close: the reply says `graph: failed: …` and the close marker is still written.

Every fact, decision, correction, pattern and episode is a star, and so is every entity a relation names. The page is named for the folder that holds `brain/`: `atlas's Brain` for a project in `atlas/`. The sidebar lists the stars in sections, each split into topics:

| Section | Stars | Topics |
|---|---|---|
| Experiences (episodic memory) | decisions, episodes | Decisions, Episodes |
| Facts (semantic memory) | facts | a fact's heading in `facts.md` |
| Lessons (procedural memory) | corrections, patterns | Corrections, and a pattern's heading in `patterns.md` |
| Entities | the entities relations name | Entities |
| Retired | what a person took out of recall | Retired, hidden when the page opens |

A topic belongs to its section: a `system` heading in `patterns.md` is a Lessons topic apart from the `system` of the facts. Inside a section, headings that differ only by case or a trailing s or es are one topic (`System` and `system`, `business` and `Businesses`), under the spelling most of its stars carry. A section's header folds its list, and its Hide or Show takes all its stars off the canvas or back. Four kinds of link join them, each in its own colour:

| Link | Colour | Joins |
|---|---|---|
| semantic | blue | each memory to its three nearest in meaning, at a cosine of 0.62 or more |
| temporal | teal | memories of the same day, in the order they were written |
| entity | amber | the two entities of a relation, and a memory to each entity it names (names of four characters or more) |
| causal | violet | a memory to the one it supersedes |

Meaning links need the stored vectors: install `brain-core-mcp[vectors]`, set `stores.vectors` in brain.yaml and run `brain index`. Without them the page is still drawn with the other three kinds, and the command says why the meaning links are missing.

The page holds your memory text in plain form. It is written only beside brain.yaml, `brain/.gitignore` keeps it out of git, and brain-core sends it nowhere. It needs no server: open the file. The viewer is [graphify-constellation](https://github.com/xy-claude/graphify-constellation) (MIT), built on Hindsight's constellation view; its licences are in `src/brain_core/viewer/THIRD_PARTY_NOTICES`.

## Roadmap

- a command that writes search keys for memories saved before 0.5
- an `import` for existing notes folders

How it compares to claude-mem, mem0 OpenMemory and a plain CLAUDE.md: [`COMPARISON.md`](COMPARISON.md). Shipped milestones: [`MILESTONES.md`](MILESTONES.md). Design: [`SPEC_v0.2.md`](SPEC_v0.2.md). Threat model for a memory that reads untrusted text: [`THREAT_MODEL.md`](THREAT_MODEL.md).
