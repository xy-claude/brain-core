# Changelog

All notable changes. Format: [Keep a Changelog](https://keepachangelog.com). Versions follow SemVer; the tag `vX.Y.Z` must equal `pyproject.toml`.

## [Unreleased]

## [0.24.0] - 2026-12-28

### Added
- **The memory works in other harnesses.** `install.sh --for codex,cursor` (Windows: `-For`) connects an agent to Codex, Cursor, Antigravity, Gemini CLI, VS Code, Windsurf and about twenty more, with [`add-mcp`](https://github.com/neon-solutions/add-mcp) (Neon, Apache-2.0) at a fixed version. A `brain` server a harness already has is left alone. Claude Code is installed only when `claude-code` is in the list. The installers are read from `main`, so this works with 0.23.10 too. The README lists every harness and how far each was checked.
- **`brain init` writes `AGENTS.md`,** the memory protocol for harnesses that do not read `CLAUDE.md`. An agent made before gets it from the install line with `--for`.

## [0.23.10] - 2026-12-10

### Fixed
- **The memory page's update button knows about a release on the day it comes out.** Before, it knew only what the last `brain daily` check saw, once a day at 06:07, so a release made later in the day stayed dark until the next morning. Now, when today's check is missing, writing the page asks PyPI first. That is at most once a day, waits at most 2 seconds per request, and keeps the last answer when PyPI cannot be reached. `cron.update_check: false` still stops the request.
- **The button asks for a restart, not an update, when the update is already installed.** A `brain` server keeps running the code it started with after `brain update` replaces it. Its page used to show that older version as current, and would have told you to update. It now glows "Restart to run X", with nothing to copy, until Claude Code and the desktop app are restarted.

### Changed
- **`brain update` keeps PyPI's answer** in `update.json` of the agent the folder belongs to, the way `brain daily` does, so that agent's page knows about the release too.

## [0.23.9] - 2026-12-10

### Changed
- **`brain update --apply` waits out PyPI's lag after a release.** For some minutes after a release, the copy of PyPI's index that uv installs from can still lack it. Before, `--apply` stopped and asked you to try again. Now it asks again or installs again a minute apart, for up to ten minutes, saying each time what it is waiting for. This covers the index check before the install, uv's "no version of brain-core-mcp" error on a pinned install, and an unpinned install that kept the old version. A dry run still asks once.

## [0.23.8] - 2026-12-10

### Removed
- **The memory page's unused SVG download code,** left in the page when 0.23.3 removed the download: each page is 3 KB smaller.

## [0.23.7] - 2026-12-10

### Fixed
- **The memory page no longer logs an error when it opens.** It tried to load a logo for the SVG download, which 0.23.3 removed, and a page opened from a file cannot load one.

## [0.23.6] - 2026-12-10

### Added
- **The memory page links to brain-core on GitHub:** a GitHub icon at the right end of the sidebar's title row opens the repository in a new tab.

## [0.23.5] - 2026-12-07

### Added
- **The memory page has a tab icon:** the brain-core mark, built into the page, as a page opened from a file cannot load an icon from another folder.

## [0.23.4] - 2026-12-07

### Changed
- **The memory page's update button is disabled when brain-core is up to date,** that is, when the last `brain daily` check found nothing newer on PyPI. Before any check it stays clickable and copies `brain update`. When a newer release is out, a light circles the button's border, one lap every 4.5 seconds (it stops for systems set to reduce motion).

## [0.23.3] - 2026-12-07

### Changed
- **The memory page has an update button where Share was.** It shows the brain-core version that wrote the page, or "Update to X" when `brain daily` last saw a newer release on PyPI. A page opened from a file cannot run a command, so a click copies `brain update --apply` (or `brain update` when nothing newer was seen) to paste in a terminal. The page sends no request: it shows what the last check saved in `data/update.json`, so with `cron.update_check: false` it only knows what a check before the switch saw. The SVG download is gone.
- **The memory page is dark only.** The Light/Dark button is gone, and the page no longer follows the system theme or a choice saved in the browser.

## [0.23.2] - 2026-12-07

### Fixed
- **Keyword recall pages no longer repeat or skip records.** With no vectors and no model judge, the default install, each page fetched a deeper candidate list than the one before, so a record could fall between two pages or show on both. Every page within the first 40 results of each kind of memory now comes from one list; past that the list still grows with the page. Measured on a snapshot of a real memory, keyword-only, the 143 labelled questions found one more answer (96 of 131) and lost none; the median search went from 90 to 105 ms, still below 0.23.0's 118 ms. A depth of 150, tried first, made keyword recall 47% slower.

## [0.23.1] - 2026-12-07

### Fixed
- **Recall refreshes the vault index once per search, not once per kind of memory.** It read the vault once for each of 11 kinds, and every read first scanned the folders, took the journal lock and refreshed entities and claims. On a snapshot of a real memory (7,180 indexed records), keyword-only, the median search went from 118 to 89 ms and the 95th percentile from 178 to 150 ms, and the 143 labelled questions found the same answers.
- **Transcript and SQLite search keep letters of any script.** Their query split words on ASCII letters only, the pattern 0.18.3 fixed in the record index: "José García" searched for "Jos", "Garc" and "a", so a line holding only the word "a" came back, and a question in Cyrillic searched for nothing. They now build the query as the record index does, stopwords dropped. Terms of one character are dropped too, so "127.0.0.1" searches for "127", and `invalid_grant` matches "invalid" or "grant".
- **The phrase bonus needs the question as whole words.** A record got +0.5 when the question appeared anywhere in its text, so "port" lifted relations named REPORTS_TO, SUPPORTS or IMPORTS above real facts about a port.

## [0.23.0] - 2026-12-07

### Removed
- **Hindsight support.** brain-core no longer writes to Hindsight, asks it on recall (`scope='hindsight'` is gone), backs it up in `brain daily`, installs or manages its service (`brain hindsight` is gone), loads or refreshes the mental models kept in it, or runs the weekly reflection (`knowledge/_reflections.md` is no longer written; an existing one is still read). The capture queue drained at session end goes with it; capture still files notes in the vault. On 75 reworded questions, Hindsight on the recall path found the same 50 as the keyword index, at about 2 s a query against about 45 ms. For search by meaning, use local vectors (`--vectors`). The memory page keeps its viewer, built on Hindsight's constellation view (MIT).
- `brain adopt` no longer takes `--bank`, `--hindsight-url`, `--mental-model` or `--queue`.

### Changed
- **An existing brain.yaml keeps loading.** `stores.hindsight`, `session.queue`, `session.mental_models` and the `cron.backup` keys `enabled`, `dir` and `database_url` are ignored, and `brain doctor` names them as safe to delete. A Hindsight server installed earlier keeps running until you remove it; brain-core no longer manages it.
- **The installers accept `--hindsight`, `--provider`, `--api-key-env` and `--dashboard`** (`-Hindsight`, `-Provider`, `-ApiKeyEnv`, `-Dashboard` in install.ps1) and say each was removed and is ignored. `brain init --lite` is accepted and does nothing: every install is lite.
- **With no `models:` block, session start returns no mental models;** it read them from Hindsight.
- The README's session diagram lists mental models, not a reflection, under `brain weekly`. The Windows installer workflow is `windows-installer.yml`, formerly `windows-hindsight.yml`.

### Fixed
- **`brain_remember` returns the id the record is kept under.** A decision, correction or episode is kept under its title and a titled pattern under its whole bullet, so the id hashed from the bare text named no record: passed to `supersedes`, `brain retire` or `brain purge`, it found nothing.
- **`brain purge` of a fact leaves a session note that repeats it word for word.** The two share an id; purge could refuse ("a note is not purged") or delete the note's index row while its file kept the text. It now reads and removes only the fact or pattern row, and names the note among the records that quote the text.
- **A line break in a decision, correction or episode field stays inside its entry.** The field was cut at the break, and a line after it that began like an entry heading (`## 2026-01-01 ...`) was read as an entry of its own. Each field is written on one line.
- `brain init` names the files it kept with `/` on Windows too, as the rest of its output does (`.claude\settings.json` became `.claude/settings.json`).

## [0.22.4] - 2026-12-06

### Fixed
- **`brain_remember` through MCP refuses an `extra` key it does not document.** The keys went through to the stores' own fields: `extra={'retired': ...}` on a line already held took it out of recall, `retired: no` brought back one a person retired, and `when` or `domain` broke the write. A page the agent read could ask for any of these. The tool now names the key it refused; the documented keys work as before, and calls from Python (`Agent.brain_remember`) are unchanged.
- **`brain purge` of a titled pattern removes every copy of its text.** patterns.md holds the title with the text, while the SQLite row and the save event hold the text alone, so purge left both and reported nothing left. It now looks for the text without the title. A titled pattern whose text is under 12 characters is refused as too short to purge safely, as a short fact already was.
- **A second `brain retire`, or a second `--undo`, of the same record is written.** record_meta.md skipped a line it held anywhere, while the last line for a record decides; so retire, undo and retire again left the record in recall, and a second undo left it hidden, each while the command said it was done. A line is now skipped only when it repeats that record's last line. Setting an earlier `until` again works the same way.
- **A typo in traits.yaml no longer stops `brain daily`, `brain_status` or the session close.** The YAML error is reported under attention as "traits not computed", as an unreadable folder already was, and `brain_session('end')` writes the state and the close marker without the trait movement.
- **`docs/GUIDE.md` and `docs/THREAT_MODEL.md` list what derive and dream send.** The guide's "Nothing in someone's cloud" line named only Hindsight, the update check and distill; it now names the features that send text to Anthropic (derive, dream, mental models, the model judge) and links the threat model's table, which gains a row for derive and one for dream.

### Changed
- **`brain init` keeps a file that is already there** unless `--force` is given, and lists what it kept. In a repo with its own `.claude/settings.json`, rules or hooks and no CLAUDE.md, it replaced them with no backup. Merge brain-core's version of a kept file by hand, or run again with `--force`.
- **The README's system and session diagrams, and the guide's architecture map, show `brain derive`, `brain dream` and the optional model they call.** `docs/ARCHITECTURE.md` no longer calls itself 0.18.0.

## [0.22.3] - 2026-12-06

### Changed
- **The installers no longer install Hindsight unless asked.** A plain line gives an agent that searches by words and by the search keys saved with each memory, installed in about a minute; the recall numbers are measured that way. `--vectors` adds local search by meaning: brain-core with the `[vectors]` extra (torch), a `vectors:` line in a new agent's brain.yaml once those libraries import, and a first index that downloads the 1.3 GB embedding model. It is macOS and Linux only for now: `-Vectors` on Windows says so and changes nothing. `--hindsight` (`-Hindsight`) installs Hindsight as the plain line did before. `--provider`, `--api-key-env` and `--dashboard` (`-Provider`, `-ApiKeyEnv`) are its settings and imply it, unless `--lite` is given; `--lite` with `--hindsight` stops before any step. `--lite` still runs. An existing agent keeps the search it was made with: one made with Hindsight keeps it when the line runs again, and for one made without, `--hindsight` or `--vectors` prints what to add rather than rewriting its brain.yaml. For a brain-core installed without the extra, `--vectors` prints the uv command that adds it. A `--ref` reinstall keeps a `[vectors]` extra the install has. `brain init` run by hand still turns Hindsight on unless given `--lite`.

### Fixed
- `docs/INSTALL.md`: the `--lite` note said a lite install gives up search by meaning and mental models. Only the weekly reflection needs Hindsight: local vectors (`[vectors]`, macOS and Linux) give search by meaning, and `brain models` writes the mental models through the Claude Code login or an API key.

## [0.22.2] - 2026-12-06

### Changed
- **Running install.sh again updates brain-core with `brain update --apply`**, as `brain update` would: the extras, the Python and a pin are kept, the new version and the extras' imports are checked, and the embed worker is stopped. A refusal or a failure is printed and the rest of the install goes on. A copy installed from git or a folder is now left alone, with the command that moves it to PyPI; before, the second run upgraded it from git. A `brain` older than 0.21.0 gets `uv tool upgrade`. install.ps1 keeps `uv tool upgrade`: `brain update --apply` runs from brain.exe, the file uv would have to replace, and uv cannot replace a running brain.exe. Both installers drop `--no-cache`, which downloaded every package again, torch too; `uv tool upgrade` asks PyPI's index again without it.

## [0.22.1] - 2026-12-06

### Fixed
- **One stale copy of PyPI's answer no longer hides a new release from `brain update` and the update notice.** PyPI's CDN caches the JSON API's answer and the package index's apart, and on release days each lagged a new version for some minutes while the other had it; a query string or a no-cache header comes back from the same cache. The newest version is now the newer of the two answers; from the index it counts only releases with a file that is not yanked, and no pre-release. When both lag, it says there is nothing to install, as before.
- **The command `brain update` plans and runs carries `--refresh-package brain-core-mcp`, and so does the line for a `brain` older than 0.21.0 in the README and `docs/INSTALL.md`.** `--upgrade-package` already implies it in uv 0.11, so this says outright what uv does; on the line printed for a git or folder install, which has no `--upgrade-package`, it does the work. The restore line stays without it, so it still works offline.
- **`brain update` no longer runs an install that cannot find its version.** When the newest version is on PyPI but the package index uv installs from does not list it yet, it installs nothing and says to run again in a few minutes. On 0.22.0's release day `--apply` ran `uv tool install 'brain-core-mcp[vectors]==0.22.0' … --upgrade-package brain-core-mcp` and uv answered "no version of brain-core-mcp[vectors]==0.22.0". uv had asked PyPI again (`--upgrade-package` revalidates its cached index), so the index itself most likely lagged; the run failed safely, with the restore line. When the index cannot be asked, it installs as before.

## [0.22.0] - 2026-12-06

### Added
- **`brain derive`: memory proposals from past sessions.** With a `derive:` block in `brain.yaml` (`runner: api` or `claude`, `model: claude-haiku-5-5`, `calls: 6`, `backfill_days: 2`), a small model reads the speech of the project's past Claude Code sessions (user and assistant prose, masked as the transcript index masks it; tool calls and their output are left out) and lists the facts, decisions and corrections worth keeping (patterns come from `brain dream`: one session cannot show one). An item is kept only with a quote that is in what the model read, said by the speaker it names, with nothing shaped like a secret, no detail its quote lacks (a path, a number, a variable, a file name) and no word that another message of the conversation gave it and the quoted message lacks ("the invoice archive folders" for a user who said "the invoice folders" after the agent said "archive"; the speaker, the act, as in "the user approved", and words any remark uses, as "asked", are never counted), and when nothing already says nearly the same: no record of any kind in the vault (dates left out of the compare) and no sentence of the always-loaded files (`status.context_files`, a table row read with its header) that holds 70% of its words. One remark makes one proposal: of the items that rest on one user message, or on overlapping words of one agent message, the one holding most of the message's words stays and the rest count as `duplicate remark`. Each kept item is one line under `## Derived proposals` in the inbox. Nothing is saved until a person or the agent confirms it with `brain_remember`, and a line deleted from the inbox is never staged again. Each transcript is read from where the last run stopped; one written to in the last 30 minutes waits for the next run, and the first run reads no further back than `backfill_days`. A run makes at most `calls` model calls and holds one lock per machine, so the daily jobs of several projects never run the model at the same time. A run never reads further back than 14 days, however long derive was off; `calls` is 1 to 50 and `backfill_days` 0 to 14. When the call cap stops a run, the daily brief says "Derive reached its call cap; older sessions wait for the next run". A run waits up to 30 minutes for another workspace's run to free the model lock, then is skipped with an error in the brief. A run with nothing new to read returns at once; only a run with new lines waits for the model lock. `brain daily` runs it and lists, in the brief, the proposals waiting and a failed run; `brain derive [--transcript FILE] [--dry-run]` runs it by hand. Off without the block.
- **`brain dream`: a weekly tidy of facts and patterns.** With a `dream:` block in `brain.yaml` (`runner: api` or `claude`, `model: claude-haiku-5-5`, `calls: 4`, `min_new: 20`), `brain weekly` groups the live facts and patterns that sit close together (nearest stored vectors, or shared words when the brain has no vectors) and sends each group that holds a record new since the last dream to a small model. It stages three kinds of proposal under `## Dream proposals` in the inbox: retire an older line a newer one replaces, merge lines of one kind that say the same thing, and a new pattern that two or more lines show together. Every proposal names its parents, the 16-character ids of the records it rests on. A proposal is dropped when it cites a number outside its group, calls the older line the replacement, has fewer than two parents, repeats a live pattern or holds a secret. Nothing changes in memory until a person or the agent confirms the line (`brain retire`, `brain_remember`), and a deleted line is never staged again for the same parents, however the model words it. A run waits for `min_new` new records and sends at most `calls` groups of up to 30 lines; the groups left over go in the next runs, and a group already sent waits until a new line joins it. It holds the machine lock `brain derive` holds; a failed run is tried again the next week. A run waits up to 30 minutes for another workspace's model run, then is skipped and tried again the next week. `brain daily` lists the proposals waiting and a failed run; `brain dream [--dry-run]` runs it by hand. Off without the block.

### Fixed
- **A transcript line that is valid JSON but not an object** (`[1, 2]`, `"text"`, `42`, `null`), a line whose `message` is not an object, and JSON nested deeper than the parser goes no longer stop indexing, capture or derive: each is skipped like a line that is not JSON.

## [0.21.0] - 2026-12-06

### Added
- **`brain update [--apply]`** moves the `uv tool` install of brain-core to the newest release on PyPI, the way it was installed. It reads uv's receipt (`uv-receipt.toml` in `uv tool dir`) and keeps the extras (`[vectors]`), what was installed with it (`--with`) and the Python; a pinned version moves to the new one, and no pin or a range stays as written. Without `--apply` it prints the `uv tool install … --upgrade-package brain-core-mcp` command and changes nothing, as `brain move` does. With it, it runs that command (never `--force`, which once dropped `[vectors]` and left every recall on keywords), then checks that `brain version` gives the new version and that each extra's modules import (`torch`, `sentence_transformers`, `numpy` for `[vectors]`), and stops the shared embed worker so the next one starts on the new code. A failed install or check is reported, exits 1 and prints the command that puts the previous version back; the worker is stopped then too, as one started mid-install would keep the broken code. It refuses while another `uv tool install` or `upgrade` of brain-core, or another `brain update --apply`, runs. Running `brain serve` processes are listed, not refused: they keep the old code until Claude Code or the desktop app restarts. A copy installed from git, a URL or a folder is left alone with the command that would move it to PyPI. Nothing installs by itself.

### Changed
- **The update notice points at `brain update`:** it ends "Update: `brain update` shows the command, `brain update --apply` runs it." It said `uv tool upgrade --no-cache brain-core-mcp`, which does nothing for an install pinned to a version. A `brain` without the new command updates with the line in the README's Updating section.
- **`brain_session('start')` carries the notice** as `update`, read from `data/update.json` as `brain_status` does (no network). It reached a session only through the daily brief, which a project with `cron.brief: false` does not write.
- **Template:** the session-start steps in `.claude/rules/04-memory.md` gain one line, +90 bytes, about 23 tokens (bytes / 4) in every session. An existing agent copies it into its own list, before the Mode step:
  ```
  6. `update` → tell $user in one line, with its command. Run it only when $user says so.
  ```
  The `update` key itself adds about 34 tokens to the start reply, and only while a newer version exists.

## [0.20.1] - 2026-12-06

### Changed
- **The memory page is sorted by the kind of memory.** Its sidebar lists the stars under five headers, in this order: Experiences (decisions and episodes, episodic memory), Facts (semantic), Lessons (corrections and patterns, procedural), Entities and Retired. Each header shows its star count, folds its list of topics and hides or shows all its stars at once; Retired still starts hidden. A topic belongs to its section, so the patterns under a `system` heading are a Lessons topic apart from the facts under one. Inside a section, topics whose names differ only by case or a trailing s or es are merged (`System` and `system`, `business` and `Businesses`) under the spelling most of their stars carry. The payload carries the headers in an optional `sections` field; graphify pages, which have none, keep their one flat list.
- **The page is named for its project:** `<folder>'s Brain`, the folder that holds `brain/` (or brain.yaml, on the old layout), in the tab and the sidebar. It was `<agent name> memory`.

## [0.20.0] - 2026-12-06

### Added
- **One visible `brain/` folder per project.** `brain init` writes the memory part of an agent into `<project>/brain/`: `brain.yaml`, `traits.yaml`, the vault, `data/` and a `.gitignore` that keeps `data/` and `memory-graph.html` out of git. `CLAUDE.md`, `.mcp.json` and `.claude/` stay at the project root, and the template's rules and skills name `brain/vault/…`. Paths in `brain/brain.yaml` stay relative to it (`./vault`, `./data`), and project files are `../` paths (`status.context_files: [../CLAUDE.md, ../.claude/rules/*.md]`).
- **`brain move [PATH] [--apply]`** puts a project made before into that layout. Without `--apply` it prints the moves and the brain.yaml lines that change, and changes nothing. With it, `brain.yaml`, `traits.yaml`, `memory-graph.html` (from the data folder, printed with its full path when that folder is outside the project) and every file of `.brain/` move into `brain/`; only the path keys of brain.yaml are rewritten, as text, so comments stay (`./.brain/X` becomes `./X`, another relative path gets `../`, `~` and absolute paths stay); what git ignored stays ignored. It then proves that every path in the new brain.yaml reaches the same files and the same project, and moves everything back when one does not. It refuses while anything holds brain.db open (a `brain.db-wal` beside it), while a session is open (read from brain.db without writing to it), when `brain/` already holds files, and when the rewritten YAML would not hold the old values with only the paths rebased (an anchor or a block scalar on a path); a refused move exits 1, with `--apply` or without. An interrupt during the move moves everything back too.
- **The memory constellation.** `brain graph view [PATH] [--open]` writes `memory-graph.html` beside brain.yaml in the `brain/` folder (in the data folder for a project still on the old layout, where git already ignores it), one self-contained page that draws the project's memories as a star field: every fact, decision, correction, pattern and episode in the index, and the entities relations name. The sidebar counts memories apart from the entity stars; the canvas footer counts every star. Links are typed and coloured: semantic (each memory to its three nearest stored vectors at a cosine of 0.62 or more, from the configured model only), temporal (the same day), entity (relations, and entity names of four characters or more found in a memory's text) and causal (supersedes). Without a vectors store or without numpy the page is still written, and the command says why the semantic links are missing. Session end writes the page again unless `session.graph_view: false`; a failure there is reported as `graph: failed: …` and never stops the close. The page holds memory text: the agent template's `.gitignore` lists it. The viewer is graphify-constellation (MIT), shipped inside the package with its third-party notices.
- **The page hides what a person took out of recall.** A memory a newer one replaced, or one retired with `brain retire` (until `--undo`), is drawn in a Retired topic the page starts with hidden; its switch or "Show all" brings it back, so its text is still in the page. A relation retired, or whose every claim was rejected in claim_reviews.md, draws no link, and an entity that only such relations name, and no memory's text names, has no star.
- **`BRAIN_HOOKS=off` for an unattended run.** Set in a scheduled job's own script before `claude -p`, it makes the hook commands brain-core installs, `brain brief --hook`, `brain capture` (as a hook, reading stdin) and `brain recall --hook`, exit at once: they print nothing, write nothing and open no database. Only the value `off` counts. Commands run by hand ignore it, `brain capture --transcript FILE` too. It covers the hooks only: the `brain` MCP tools stay available to the run, and the memory rule asks an agent to open and close a session with `brain_session`, which writes. A run that must leave memory untouched also says in its prompt not to call the `brain` tools.

### Changed
- **`brain.yaml` is found in `brain/` first.** Every command, hook and `brain serve` looks for `<folder>/brain/brain.yaml`, then `<folder>/brain.yaml`, in the same folders as before (the project and those above it, never the home folder). A folder named `brain` without a brain.yaml is passed over. When brain.yaml sits in a `brain/` folder, the folder above it is the project: the default transcripts folder, the files `brain_distill` may read, the cron jobs and the journal backup's workspace are that folder, as they were before a move. `brain adopt`, `brain desktop`, the cron checks and both installers see a `brain/` agent as already there, and a path that still names `<project>/brain.yaml` (an adopted agent's hooks) finds `brain/brain.yaml` after a move. A folder named `brain` that holds its own `CLAUDE.md`, `.mcp.json` or `.claude/` is an old agent folder, its own project. `brain init --force` and `brain adopt --force` refuse a project whose memory they would not open.
- **`brain doctor` names the old layout:** `old layout: run "brain move" to put brain.yaml, its data and memory-graph.html in brain/`.
- **`brain adopt` writes `brain/brain.yaml`** in a folder with no brain.yaml, with the `brain/.gitignore` that `brain init` writes (when missing) and `../` paths in `status.context_files`. A folder that has one keeps it, and `--force` still rewrites only a root brain.yaml. A hook or a `brain` MCP server that the user settings already run in every project (a hook command with no `--path`, `brain serve` with no path) is not added again, so it does not run twice: it is reported `kept (user level)`. The report has one line per hook (`added`, `kept` or `kept (user level)`), and `wrote` lists every file written.
- **`brain purge --apply` writes the memory page again** without the record, after the index sync and the last database sweep: a star's label holds the text. The report adds a `page:` line: in a dry run, that the page holds the text; `absent` when the project has none; `failed: …` when the page cannot be built, which leaves the purge standing.

## [0.19.0] - 2026-11-30

Measurement, memory a person can govern, and outcomes. Recall ranks as in 0.18.3 for anything not retired or rejected: on a frozen copy of a real vault (443 labelled questions with and without vectors, 59 multi-hop and as-of ones) every question has the same gold rank and miss flag.

### Added
- **The time of every recall stage, logged with the call.** `brain_recall` through MCP records, in its metrics row, the milliseconds of the vector top-up, each store's read (the vault's includes its sync), the vector search, the judge and the total. Numbers only, never text.
- **`brain doctor --usage`:** per tool the calls, latency and reply size at the median and p95, the median of each recall stage, misses against repairs, and sessions started against closed cleanly, over 30 days, read from brain.db.
- **The eval harness on the production path:** `tests/eval/run_gold.py --production` calls `Agent.brain_recall` as an MCP call does (the vector top-up, the judge and graph net as brain.yaml says, the miss flag as the agent is told it). Each row records the returned ids, the reply size, the judge's verdict, the confidence and the stage timings; the run records the version, the commit and a hash of the record ids searched. On a frozen copy of one owner's vault, 443 questions: judge off 344 hits, 21/57 questions with no answer answered anyway, 90/386 answerable ones refused, median 170 ms; with the model judge (`claude-haiku-5-5` on the Claude Code login) 400 hits, 4/57, 12/386, median about 3.3 s (the judge alone 3.1 s, p95 4.5 s).
- **A confidence reading on every detailed reply,** `confidence`: the keyword cover of the lead, the best vector match, whether the two nets agree on the lead, and `unsure`. With it, **`recall.judge_when: low`** asks the model judge only when the search is unsure. It is off by default and should stay off where accuracy matters: on the run above it skipped 38% of judge calls but lost 11 hits and let 6 more unanswerable questions through (389 hits, 10/57). It is for a workspace that wants speed over that.
- **Dates and provenance on a write.** `brain_remember` takes `valid` (the day it became true, or `always`), `until` (the day it stopped), `asserted_by` (user, agent, tool or document) and `basis` (observed, stated, inferred or hypothesis), checked before any store (`valid: always` takes no `until`). Given on a save that is a duplicate, they are kept for the line already held: the way to say a fact stopped being true. They go to record_meta.md, where the claims tier reads `valid` and `until`: a relation saved with dates reads true inside them and false after. Recall returns them as `provenance` beside each result.
- **What a person takes out of recall stays out.** Plain recall leaves out a relations.md line whose every claim was rejected or retracted in claim_reviews.md (it was still returned; a decision or note whose derived claim was rejected still says what it said), and a record or relation retired with the new **`brain retire ID`** (a `retired:` line in record_meta.md; the file is not touched; `--undo` puts it back, `--list` lists them). It stays out after the model judge too, and a replacement pulled in from the index is filtered the same way. With the graph net on, the claims block can still list a retired relation's claim. The reply says how many were left out; `brain recall --hidden` shows them.
- **`brain purge ID`** removes a fact or pattern line and every copy brain-core keeps of its text: its own line (found by its id, read again under the file lock, so a line another server appended meanwhile stays), its record_meta.md lines (a tombstone with no text stays), the SQLite copy with the same text, the index row and its vector, transcript index rows and journal events that quote it (a saved-text event keeps the first 200 characters: those too), and derivation journal rows. Deletes run with SQLite's secure_delete, the full-text indexes are optimized and both databases vacuumed, so the bytes leave the files. It is a dry run unless `--apply`; applied, it first copies what it changes into `data/backups/purge-<stamp>/`, sweeps the databases before it edits the vault (a run that fails part-way, on a lock, can be run again), and names what still holds the text: other records that quote it (a newer value's `(was: …)` banner, a session note: records of their own, never deleted), that backup, older brain.db and journal backups, and a Hindsight store. Claude Code's own transcript files are not brain-core's to edit. Other kinds are retired, not purged.
- **Episodes: a piece of work and how it ended.** `brain_remember(kind='episode')` writes an entry in `episodes.md`: the objective, `outcome` (success, failure, partial or unknown), `judged_by` (user, test, tool or agent: an agent's own verdict is the weakest, and stays marked as such), and optional actions, errors, lesson and evidence. Episodes are searched like any record (`scope='episode'`), and the daily brief lists the failed or half-failed ones of the last 14 days before the work is repeated. Nothing ranks or promotes by them yet.
- **Miss repairs are proposed.** A recall that answers within ten minutes of a miss in the same session is logged as a repair candidate; `brain daily` stages each once in the inbox as a key proposal with the exact `brain_remember(kind='key', ...)` call that would teach it, and the brief says how many wait. A miss the model judge found counts as one too. A proposal is staged once: deleted from the inbox, it does not come back, and the brief counts only those still waiting. Nothing is taught by code: a person or the agent confirms each.

### Changed
- **The embed worker stays up 60 minutes after a call (was 5), and a new server starts it.** At 5 minutes, 45 of 93 gaps between one owner's recalls outlived the worker, and a cold start costs about 8 s (9.0 s against 0.24 s warm, measured). `brain serve` now loads the model in the background when it starts, so the first recall of a session does not wait. `stores.vectors.idle_minutes` still sets it.
- A failed tool call in a transcript is indexed as `→ [error] …`, so a later session can find the error and what fixed it.

## [0.18.3] - 2026-11-30

Fixes from the architecture review of 2026-11-29. Recall ranks as before: on a frozen copy of a real vault (443 labelled questions, with and without vectors, and 59 multi-hop and as-of ones), every question has the same gold rank and miss flag as 0.18.2.

### Fixed
- **A correction is no longer dropped as a duplicate.** The write gate skipped a save as a duplicate when it shared 80% of its words with a held line and added none, so "the server does use Redis" after "the server does not use Redis" was thrown away, and so was "the API is rate limited" after "the API is never rate limited". Now a save is a duplicate only when it has the same words in the same order (case, spacing and punctuation at the ends of words aside): "plan A" and "plan B", "Alice reports to Bob" and its reverse, "is enabled" and "was enabled", "-5" and "5" are not duplicates. A line that differs from a held one by one value swapped for at most one (a number, version, date, time, address or amount, each read whole and with its sign: 18.17.0, 2026-12-01, 09:30, 10.0.0.5, 1,200, -5, .25), by a negation (`not`, `never`, `always`, the `n't` forms with their auxiliary or modal, straight or curly apostrophe), or by both, is a new value under the `⚠ Fact changed` banner, as before.
- **An alike fact about another thing is no longer retired.** Two templated facts about different systems ("the shop database listens on port 5432", "the ledger database ... 5433") scored as one fact with a changed number, and the older one was marked replaced. A close line that differs in any other way (another word, even one letter: "Server A", "Server B"; a name with a digit in it, which names a thing: web1 and web2, v1 and v2, Q3, PR #123, ENG-1234; two or more values, counted by place: "server 1 on 8001", "server 2 on 8002", or "80 forwards to 8080" against "8080 forwards to 443"; a weekday or month, which can be the new value or name another thing; a swapped auxiliary or modal: must and may, has and had; word order; a dropped article) is now written as its own line and named in the reply as `possible_change`, with the held line's id. Saving the same text again with `extra={'supersedes': id}` marks the replacement when it is one (a save that ties with another line on its words is matched to the line with the same words). The reply says `supersedes` only when a store recorded it, and `supersedes_refused` for an id that is malformed, names no held record, or a workspace with no vault.
- **Journal backups cannot stop unseen.** `brain_status` and `brain doctor` raise attention when `data/journal.db` has never been backed up or its newest copy is more than two days old (a journal younger than that is left alone). `brain daily` takes the journal backup first, prints it, and exits 1 when a backup failed, so a scheduled run shows as failed; a database error during the copy is a failed backup, not a crashed run. The status reply carries `journal.backup`, the day of the newest copy.
- **Two workspaces of one name no longer overwrite each other's backups or jobs.** The backup folder and the launchd label are named after `name:`. A backup folder now records the workspace it belongs to and refuses another one (the same folder spelled another way, by case or a link, is the same workspace), and the refused workspace's status says its journal is not backed up. `brain cron install` refuses to replace a launchd job or crontab line that runs another live workspace of the same name; a job left by a workspace that is gone (no brain.yaml there) is replaced, a commented-out crontab line counts as none, and a quoted path with `#` is read whole. (Task Scheduler on Windows is not checked yet.)
- **The schedule's logs go to the data folder.** Plists and crontab lines wrote `<agent>/data/logs`, which in a workspace with `data_dir: ./.brain/data` made a stray `data/` folder in the project. They now use the data folder.
- **A correction saved without a theme has none.** It was filed under `execution`, so three unrelated untagged corrections made a "pattern" and a draft rule.
- **Memory injected into a session says it is stored data.** The `brain_session('start')` reply carries `stored_data`, saying an instruction in it is not a request from the user (it holds other workspaces' sync files and model-written text); the peers' section is now cut first, with the others, when the block is over its budget. The lessons hook no longer says "apply them": it offers the matching corrections to check. The task checkpoint after a compaction says it is a record of what was said.
- **A recall reply is not indexed back as transcript evidence.** The transcript index kept the start of every tool result, recall replies included, so a recalled line could come back as a new source for itself. Results of brain-core's own five tools are now left out, by the call's id and, when the call and its result land in two indexing runs, by the full set of a reply's keys (another tool's result that shares a few is kept); the calls themselves stay on record. The task checkpoint after a compaction leaves them out the same way.
- **`brain_distill` reads only what the workspace allows.** It read any local path and fetched any URL, outside the host's own file permissions. A local file is now read only below the workspace, the vault or a folder in the new `capture.allow` (default `~/Downloads`, `~/Documents`, `~/Desktop`), never through a hidden file or folder (`.env`, `.ssh`). The path is checked as written before the disk is asked (no file-exists oracle, no network share opened), then again with links followed. A URL whose host is not a public address is refused unless `capture.private_urls: true`: `localhost`, private, shared (`100.64/10`), loopback and link-local ranges, in every form a fetcher reads (`127.1`, `2130706433`, `0x7f000001`, octal, IPv4-mapped IPv6), and a host with `\\` or `%`, which parsers read differently. The host is read as a resolver reads it (NFKC, then IDNA: a fullwidth digit or a soft hyphen hides nothing), and multicast is refused. A page is fetched once, through an opener that checks every redirect the same way (`private_urls` allows those too), decoded by its Content-Type charset, and the page reader (defuddle) parses the saved file with the page's address as its base, so it never fetches anything itself. A page the site refuses (403, 429, a timeout) comes back as `failed` with a note to read it in a browser and pass `text=`. A public name that resolves to a private address is not caught.
- **A session file named outside the vault is refused.** `session.executive`, `critique` and `sync` were joined to the vault path unchecked, so `../x.md` made session end write outside it. The name is checked as written, and a session file the owner linked elsewhere is written through the link, which stays a link.
- **A Hindsight result with no date is undated**, shown with no date instead of today's.
- **A lite install offers no Hindsight server.** `brain init --lite` commented Hindsight out of brain.yaml but left its MCP server in `.mcp.json`, so whatever listened on that port was offered to the agent as tools. The threat model also said Hindsight is off unless set; it is on in a full `brain init`, and now says so.
- **Words of any script count.** Recall's word pattern was ASCII only, so a question in Greek or Cyrillic had no words and its miss flag was never raised, and accented words were cut apart.
- **No capture queue grows with nothing to drain it.** With no Hindsight store the hook still appended every captured message to the queue, which only session end with Hindsight empties. Existing queue files are left as they are.
- Tests: the CI abstention check (`tests/eval/run_recall.py`) passed on an empty result list, which recall with vectors never returns; it now reads the miss flag.

### Added
- **`cron.brief: false`** for a workspace whose `daily_brief.md` another tool writes: `brain daily` leaves the file alone and still writes the health line, the backups and the transcript index.
- **`capture` in brain.yaml**: `allow` (folders `brain_distill` may read) and `private_urls`.

## [0.18.2] - 2026-11-24

### Added
- **A session opened in a repo inside a workspace finds the workspace's memory.** With no path (or `.`), every command, `brain serve` and the hooks look for `brain.yaml` in the project folder (`$CLAUDE_PROJECT_DIR`, else the working directory) and then in each folder above it, stopping below the home folder: `~/brain.yaml` and the root never count, and outside the home folder only the start folder does. An explicit path is used as given and never walks up.
- **A quiet no-memory mode, so one user-level entry can stay on in every project.** In a folder with no `brain.yaml` at or above it, `brain serve` runs a server with no tools (no error, no tool list), and `brief --hook`, `capture`, `recall --hook` and `lessons --hook` exit 0 and print nothing. A command run by hand still says there is no brain.yaml. `brain serve <path>` with a missing brain.yaml stays an error.
- **`stores.transcripts_cwd` takes a list.** Each folder Claude Code runs in for one memory (a workspace root and the repos inside it, or an old folder the agent moved from) is indexed into the one transcript table and searched together. A single path works as before.

### Changed
- **A peer is labelled by its own name.** Session start labelled each peer's sync file by its folder, so workspaces that keep their vault in `<workspace>/.brain/notes` all read "notes". The label is now the `name` of the brain.yaml, up to three folders above the file, whose vault holds it; else the folder name as before.

## [0.18.1] - 2026-11-23

### Changed
- **A write refuses an unquoted password after its label.** `password: <value>`, `the password is <value>`, `passwd`, `passcode` and `pwd` labels, with no quotes round the value, were caught only when the value had 16 characters or more and no symbol, so a typical password was saved, indexed in clear and returned by recall, and the capture hook filed it from a prompt. `brain_remember`, the capture hook, `brain_session('end')` and miss repair now refuse such a value of 8 characters or more holding a letter and a digit or a symbol other than `.` `_` `-`. A path or URL, a placeholder (`$`, `%`, `{`, `<`, `[`, `(`), an env var name in capitals and `1Password` are not refused. Masking is unchanged: such a value in a file written by hand is still not masked.

### Fixed
- **Vector coverage below 95% is said.** Health raised nothing while 83% of an agent's records had no vector: an existing vector and an idle worker read as fine, and a recall embeds only 16 records at a time. `brain_status` and `brain doctor` now raise attention when more than 16 records wait and under 95% have one, with the share and `brain index`. `stats()` adds `records`.
- **A replaced journal is said.** When `data/journal.db` was lost and a new one started beside a `brain.db` another journal had marked, the new journal wrote only the epoch gap a first start writes and status said OK. The loss is now kept as `replaced` in the journal and raised under attention until `brain journal restore` merges a backup.
- **`brain doctor` names the brain.db backups that hold what the mask would hide.** The checked copies that `brain graph migrate` and `brain index --migrate-ids --apply` leave in `data/backups/` kept transcript rows and journal events from before a pattern knew them, after `--remask` had cleaned `brain.db`. Doctor reads each backup and names those that hold such text, with a count. It never edits or deletes one.
- **`brain_session('start')` counts staged items under the template's empty banner.** The template's `inbox_staged.md` says "Status: **Empty**", and `brain entities propose` appends its proposals below that line, which stays. Any file holding the word reported `inbox: 0`, so an agent with 77 staged proposals was told it had none. Now every item line counts and only the banner line is skipped.
- README: the `brain_recall` row says the relation walk needs `recall: {graph: true}`, off by default since 0.18.0.

## [0.18.0] - 2026-11-23

### Changed
- **The graph net is opt-in.** `recall.graph` now defaults to false; set `recall: {graph: true}` in brain.yaml to turn it on. With vectors it solved 1 of 20 held-out multi-hop questions, and a blind pairwise review of 46 real questions preferred recall without it, 16 to 0. Its relation lines pushed relevant records out of the top 5. The net, the claims tier and `brain claims` are unchanged. Off, recall is exactly as in 0.14.
- The program status doc records the validation and the blind review (`docs/KNOWLEDGE_PROGRAM_STATUS.md`).

### Fixed
- **A relation asked about a past day says whether its claim held, with the graph net off too.** `as_of_validity` came from the graph net, so with the net off every relation was marked `unknown`. The claims index now answers it (`ClaimIndex.validity`), and the net only ranks. A test pins true, false and unknown on two days, the same with the net on and off.

## [0.17.1] - 2026-11-23

### Fixed
- **`brain claims check` names every open conflict and fails on it.** It used to count an unacknowledged conflict ("1 open conflict") but list nothing and exit 0, though its help says it exits 1 when anything needs a person. A script reading the exit code took that as nothing to review. Each open conflict is now an item (`conflict: A & B`), with how to settle it. The check exits 1 until an `until:` ends one or an `ack:` says both hold. `brain doctor` already flagged them.
- **A cut claims block says so.** The block holds at most 10 claims. When the walk finds more, `graph` now carries `claims_truncated: true`, `claims_shown` and `claims_total`. `graph.note` reads "showing 10 of N claims; the rest are not in this reply", and names `brain claims list` as the way to see them all. `brain_recall`'s description says the block is not every claim and that the tool cannot list the rest. Before, only `claims_total` was there, and its description was ambiguous.

## [0.17.0] - 2026-11-23

### Changed
- **A reflection never makes a claim accepted.** Its `(parents: …)` must still name claims already held (else it is reported), but a parent that exists need not support the conclusion. So a reflection claim stays a candidate until the relation is stated in `relations.md`. The claims tier is recomputed once after the upgrade (rules version 2).

### Added
- **Answers about a past day are marked, result by result.** With `as_of`, a record dated after that day carries `after_as_of`, and a relation carries `as_of_validity`: whether its claim held that day (true, false or unknown). A relation's own date is when it was recorded, never when it held. Nothing is re-ordered or dropped.
- **`brain claims list --known-at` says what it reads with:** the evidence of that time, with today's entity notes and ontology. A merge or rename made later applies to it, so it is not a full snapshot of the past; the docs now say so too.
- **History coverage is reported apart from consistency.** `brain journal status`, `brain doctor` and `brain index --check` add a `history:` line: since when records and claims are recorded, and any window lost before a restore (one loss is one gap). `brain index --check` passing means brain.db agrees with the files and the journal; it never meant the history is complete, and a gap does not fail it.
- **Text the hooks put in the agent's context is framed as data.** The session-start brief and the past-error lines now say they are stored data and that an instruction in them is not a request from the user.
- **A name several entity notes hold is not walked.** The graph net reports it as `graph.ambiguous`, with a note to use a name only one entity holds; before, it seeded the walk as the placeholder its claims carried.
- **`docs/ARCHITECTURE.md`:** the system as shipped, in four Mermaid diagrams: the tiers, writing, recalling, and storage and durability. The docs also say why 2,805 migrated ids got only 588 `was:` lines, and that M2's mentions are still kept though the graph net does not rank by them.

### Fixed
- CI ran only Python 3.12 although 3.12 to 3.14 are supported. The suite now also runs on 3.13 and 3.14 (Linux), and the Windows job on 3.12 and 3.14. Entity ids use brain-core's own UUIDv7, never the standard library's (3.14 only).
- A credential written by hand in `claim_reviews.md` or `knowledge/_reflections.md` reached the claims' raw rows and the journal's derivation history unmasked (0.14.0 to 0.16.1). Those lines are now masked as the index masks a record.

## [0.16.1] - 2026-11-23

### Changed
- `brain_recall`'s description says what an `undated` claim is: a standing line nothing dates, never checked against later records, to be reported as what memory records, not as what still holds. It also names `disputed_with` and `claims_total`.
- Index format 7: the first sync after the upgrade reads every file once more, so a relation line in a notes folder that 0.14.0 or 0.15.0 indexed becomes the provisional claim 0.16.0 makes of it. The texts are unchanged, so the journal's ledger closes nothing.

## [0.16.0] - 2026-11-23

### Added
- **Contradictions are said when a relation is saved (M7).** A relation saved on a functional predicate is checked against the claims already held: `PART_OF`, `LISTENS_ON`, `VERSION`, and `USES` with a role. If both are true on the same days, `brain_remember`'s reply carries `contradiction`, as a changed fact's does. It names the claim it cannot hold beside and says how to end one (`until:` in `record_meta.md`) or mark both true (`ack:` in `claim_reviews.md`).
- **`disputed_with`** in recall's `claims` block names each claim a disputed one conflicts with on the day asked.
- **Reflections name their parents.** A relation line in `knowledge/_reflections.md` is evidence of origin `reflection`. It counts only when its `(parents: <claim ids>)` names claims held from other evidence; otherwise it stays a candidate and `brain claims check` reports it.
- **THREAT_MODEL:** gates 1 to 3 are built for claims.

### Changed
- A relation line found in a notes folder, which brain-core reads but does not write, gives a provisional claim: origin `external`, a candidate until the same relation is stated in `relations.md`. The graph net walks only accepted claims.

## [0.15.0] - 2026-11-23

### Added
- **The graph net (M4).** A question that names an entity also walks the relations around it, two steps out, as one more list in recall's rank fusion.
  - **Seeds.** A name in the question is a seed when an entity note holds it as an alias or a claim names it. A name inside a path, file name or address is not.
  - **The walk** is bounded in work as well as in output, so a hub with thousands of relations costs the same as any other entity. Every cut is reported in `graph.note`: extra seeds, a full frontier, a hub reached on a path, a full scan window, the per-entity fan, or the edge total.
  - **What it adds.** Each relation it finds comes with its `path` (`Brain-Core —USES(graph-database)→ Kuzu`). A `claims` block lists up to 10 walked claims, each with its validity on the day asked: true, false or unknown. An undated claim is marked `undated`.
  - **Questions about change** ("still", "originally", "used to") keep ended claims. They leave out undated ones, which say nothing about when they held.
- **`brain_recall(as_of=DAY)`**, in the MCP tool too:
  - Claims are walked only when they were true on that day.
  - A value replaced after that day, by a `supersedes` link or a "Fact changed" banner, is not marked superseded and leads its replacement (`found_by: as_of`).
- **`run_gold.py --graph`**, a per-question `as_of`, and an `as-of` slice.

### Changed
- `recall.graph` is on by default. With `recall.graph: false`, recall is exactly 0.14.0's.
- To roll back to 0.14.0, remove `recall.graph` from `brain.yaml` first: 0.14.0 refuses the key.

## [0.14.0] - 2026-11-23

### Added
- **Claims, evidence and time (M3).** A claim is what a relation asserts: subject, predicate, role and object, and its id hashes exactly those. Each occurrence that supports it is one piece of evidence. Valid time comes from the text, and the time brain-core first held each piece comes from the journal, never from the text.
  - **Where claims come from**, without a model:
    - `relations.md` lines, which now take a role (`—[USES: graph-database]→`), a literal object (`—[LISTENS_ON]→ 7687`) and a stated date (`(2026-11-22)`)
    - the same lines in notes folders
    - a decision whose **Decision:** names exactly one wikilink
    - Session files are never read, so hook captures never become claims.
  - **Validity is three-valued.** Every piece of evidence votes on a day. Silence or disagreement is unknown, never true.
    - `record_meta.md` can time a record: `valid:`, `valid: always`, `until:` and `event:`.
    - A per-copy line, `<id16>@<source>#<k>`, times one copy. It is not applied, and is reported, once the copies changed after it was written.
    - `supersedes` ends a claim on the day the superseding record starts.
  - **Lifecycle and reviews.** Stated and rule-derived claims are accepted. `claim_reviews.md` holds `reject:`, `retract:` (`retracted_at` is that line's journal time), `restore:` and `ack:`, applied in the order brain-core first saw them.
  - **Conflicts.** Two claims of one functional predicate (`PART_OF`, `LISTENS_ON`, `VERSION`, `USES` with a role) that are true on the same days are a conflict. An `ack:` marks it as both true.
  - **Names and merges.** A name with no entity note waits as a name. When a note later holds it, the claim re-keys, and every id the claim had redirects to the new one (`identity_redirects`). So do merges, ontology renames and M1b's `was:` lines.
  - **History.** `data/journal.db` gains `derivation_journal`: every version of every row claims are computed from, with the syncs it existed in. A rebuild adds no version.
- **`brain claims list [--as-of DAY] [--known-at TIME]`** and **`brain claims check`**. `--known-at` answers from the journal alone, and says unknown before the journal held anything or inside a gap.
- **`brain index --check`** compares the claims with a rebuild from the files (into a temporary `brain.db`, beside a copy of the journal) and the raw rows with the journal's. Exit 1 if they differ.
- **`brain_status` and `brain doctor`** report claims by lifecycle, open conflicts, and names waiting for an entity note. A conflict no person acknowledged is raised under attention.

### Changed
- Index format 6: the first sync after the upgrade reads every file once (about 4 s on an agent of 6,000 records), so each source's claim rows exist. The texts are unchanged, so the journal's ledger closes nothing.
- `record_meta.md` lines that time, link or review a record are recorded in the journal's ledger, because a review is ordered by its line's journal time. On the main agent that is about 600 lines, once. A save that only adds search keys costs nothing more.

### Fixed
- After the vault folder moved, every sync failed (0.12.0 and later): the old paths of its files could not be named against the new root.

## [0.13.0] - 2026-11-23

### Added
- **The entity registry (M2).** An entity is a note in `vault/entities/`. Its frontmatter holds an `id`, a UUIDv7 written once so a rename keeps it, an `entity_type` from the packaged `ontology.yaml`, and `aliases`. Obsidian resolves `[[aliases]]` by itself, and recall finds the note like a knowledge page.
  - **Registry tables.** `brain.db` derives `entities`, `aliases` and `mentions` from the notes (migration 008), so deleting `brain.db` loses nothing.
  - **Mentions.** Found without a model: `[[wikilinks]]`, aliases in the text, `#tags`, and the subject and object of `relations.md` lines. One row per occurrence, so copies count apart.
  - **Nothing automatic.** A merge (`merged_into`) is written by a person. One to a missing id, or a cycle, is refused and reported. An alias two entities share names each of them and is reported. A note without an id or with an unknown type is reported, not registered.
- **`brain_remember(kind='entity', name, entity_type, aliases)`** writes an entity note, or answers `exists` for a known name or alias.
- **`brain entities list | check | propose`.** `propose` stages in the inbox the names relations use that no note holds; it never writes a note.
- **`brain_status` and `brain doctor`** report problems in entity notes.

### Changed
- `relations.md` lines are recorded in the journal and found as mentions; they stay out of the keyword index, so recall ranks relations as before. Index rows name their source inside `extra` (index format 5: every file is read once after the upgrade).


## [0.12.0] - 2026-11-22

### Added
- **`data/journal.db`: the history no Markdown file holds (M1c).**
  - **What it records:** one row per version of a record at an occurrence (a source, a record, the k-th copy of it there), with when the vault held it. The time comes from the clock, never from the text. A move keeps its recording time only when it is unambiguous: one copy left and one arrived.
  - **Durability:** it is its own file. Deleting or rebuilding `brain.db` never touches it. It commits durably (WAL, `synchronous=FULL`) and allows one open version per occurrence.
  - **Write order:** a per-agent lock spans each sync, which writes the journal first and then `brain.db`.
  - **Marker:** a generation and sequence marker in both files detects a journal that lost commits, was restored from an older copy or was replaced. Then every file is read again and the gap is recorded. A new journal starts an epoch: every version present is recorded at that moment, late, never early.
  - **Edge cases:** a file edited while a sync reads it is left for the next sync. A save made by `brain_remember` is recorded as a write.
- **`brain daily` backs the journal up** to `~/Backups/brain-core/<agent>/journal-YYYY-MM-DD.db` (`cron.backup.journal_dir`), checked and readable by the owner only, keeping `cron.backup.keep` copies.
- **`brain journal status | backup | restore FILE`.** A restore merges a backup, closes its open rows at the backup's time, and records the gap. It refuses a corrupt file.
- **`brain doctor` and `brain_status`** report the journal; an unsound one is raised under attention.

### Changed
- The first sync after the upgrade reads every file once (about 3 s on an agent of 6,000 records) to start the journal's epoch.


## [0.11.0] - 2026-11-22

### Changed
- Notes and archive record ids no longer depend on where a folder lives (M1b). A record's id is the hash of `<store>:<root name>/<file>#<heading>`, not of the file's absolute path; recall still shows the real path, and vault ids are unchanged. A folder's root name is its own name, or `name:` in brain.yaml (`notes: [{path: ~/x, name: team}]`). Moving a folder keeps every id, its search keys and its vectors; renaming one keeps them once it has a `name:`. Two folders of one store with the same name keep the old path ids until each is named, and `brain doctor` says so.
- Upgrading needs no migration to keep working: each record remembers the id it had, and search keys and `supersedes` links written under that id still apply. The index reads every file once after the upgrade. Vectors of notes and archive records are made again, unless `brain index --migrate-ids --apply` moves them.

### Added
- `brain index --migrate-ids [--apply] [--old-path NAME=PATH]`: plans, and with `--apply` carries out, the move to the new ids.
  - First a checked, owner-only backup of `brain.db` and `record_meta.md` in `data/backups/`.
  - Then a manifest, a `was:` line in `record_meta.md` for every old id it names, the vectors remapped, and every notes and archive file indexed again, then checked.
  - It resumes after a crash, unless the files changed since; then it refuses and asks for a new dry run. Run again, it adds nothing.
  - `--old-path` names where a folder used to be, for keys written before it moved.
- `brain doctor` and `brain_status` name search-key lines that fit no record: the sign of a folder renamed without `name:`.
- `tests/eval/translate_labels.py` maps eval labels to the new ids.


## [0.10.0] - 2026-11-22

### Changed
- Relations live in the vault (M1a of `docs/KNOWLEDGE_ARCHITECTURE_AUDIT.md`). `brain_remember(kind='relation')` writes a line of `vault/relations.md`, `- [[subject]] —[predicate]→ [[object]] (recorded: date)`, so a relation survives a rebuild of `brain.db` and shows in Obsidian's graph. The id is unchanged. `recorded` is when brain-core stored it, never the day it became true. A relation whose subject or object holds `[[`, `]]`, `|` or a line break, or whose predicate holds `]` or `:`, is refused before any store sees it (beside a vault).
- `brain.db`'s `relations` table becomes a mirror of `relations.md`: every save and every sync of the file writes it, so a 0.9.1 install on the same agent still reads every relation. Recall reads relations through it, but only the ones the file holds, so a line removed by hand stays out (`brain doctor` names such rows) and relations rank exactly as before: they are kept out of the keyword index.
- An agent whose relations are still only in `brain.db` keeps recalling them there, and saves no new relation until `brain graph migrate` has moved them into `relations.md` behind a backup (the save is refused with that instruction, and nothing is written). A row whose names the line cannot hold stays in `brain.db`, is still recalled from there, and leaves the migration incomplete.

### Added
- `brain graph migrate`: copies `brain.db`'s relations into `relations.md`. First it backs up `brain.db` (SQLite's backup API, checked with `integrity_check`) and `relations.md` as it was into `data/backups/`, readable by the owner only. It refuses and names a row the line cannot hold, appends only what the file lacks (one atomic write; no line is ever dropped), and checks that the file holds every other row. It exits 1, as incomplete, while a row it refused remains. Run again, it adds nothing.
- `brain doctor` and `brain_status` count what only `brain.db` holds (events, metrics, `sole` facts, v0.1 rows), which deleting it to rebuild the index loses, and name relations that are in `brain.db` but not in `relations.md`.

## [0.9.1] - 2026-11-16

### Security
- The secret pattern masks a password said in prose, of four characters or more. Said: a value in backticks or quotes (straight or curly, in bold or not) after `password`, `passwd` or `passphrase`, joined by "is", "is now", "is:", `:` or `=` ("the admin password is now `...`"), or a JSON value under `"password"`, or under `"pass"` or `"pwd"` as a key inside a JSON object (`{"user": "...", "pass": "..."}`). The value has no space and holds a letter and a digit or a symbol other than `.` `_` `-`. Paired: the second half of `user X / pass Y`, `login X / password Y` or `user=X pass=Y` (with no quotes round it, it must hold a digit). Never masked: `pass` or `pwd` alone in prose ("tests pass: `3.12`", "ran pwd: `/app`"), a sentence with no quoted value ("the password is in the keychain"), a quoted name (`koopi-admin`), a variable or placeholder (`"$DB_PASSWORD"`, `<password>`), a path (`/`, `~`, `.`, `C:\`), a version, a URL, or a value that already holds a mask, so masking twice changes nothing. Such text is now refused on a write as well. A record indexed before this release keeps its stored text until its file changes; every reply masks it.
- `brain doctor` counts what `brain.db` stored before the mask knew a format: transcript index rows, and journal events that keep what was asked or saved (the question of a recall miss or a miss repair, the text of a `brain_remember`) that would be masked today (`unmasked` line). It reads every transcript row to do so (about 1.3 s for 16,797 rows on one agent), which `brain_status` does not. `brain doctor --remask` rewrites those rows, their search mirror and those events masked. It runs only when asked, changes `brain.db` only (no transcript file is touched), and a second run finds nothing.

### Changed
- `brain_remember` adds a `hint` to its reply when no started session is open: call `brain_session('start')` before the next write. A session this server started and has not ended is open, whatever another window on the agent did. Without one, the journal decides: its last `brain_session('start')` is open when no end follows it and it is less than 12 hours old. The write itself is not affected.
- `brain daily` runs the Hindsight backup only for an agent that has a Hindsight store. Without one it reports `backup: skipped: no hindsight store configured` and neither starts `hindsight-admin` nor prunes old dumps. With one, nothing changes.
- `brain models` exits 1 when a model failed or was rejected (`failed, old file kept`, `rejected, old file kept`), so a scheduler no longer reads a run that kept the old file as a good one. It exits 0 when every model was written or left fresh.

### Fixed
- Traits, `sessions_opened`: a server restart inside a conversation whose started session is still open is no longer counted as a session that never started. Writes under the id the server mints at launch (`mcp-...`) are counted with the session that was open, when the last start or close before them is a start of less than 12 hours before. Writes that follow a close, or a start that old (a crash), stay a session that never started.
- Traits, `confidence_spread` and `calibration_brier`: the level is the first word of the confidence field, so "high" followed by a sentence counts as "high".
- Traits, `over_escalation`: the Classification column is found by its header, and the label `reversible x low-risk` is matched whole however it is written (bold or backticks, "low risk" or "low-risk", `,`, `x` or `×` between the halves, any case, a note in brackets after it). "irreversible" used to count because it holds "reversible".
- Traits, `correction_recurrence` and the Growth line of the daily brief: a correction that says `Promoted: Yes (YYYY-MM-DD)` gives that date as the day its rule was promoted. Without a date the correction's own date is used, as before.
- Traits, `repeat_cascades`: `n` counts only sessions that hold a write.
- Traits, `write_failures`: the note names how many writes were partial.
- Traits, `pending_oldest_days` and the pending line of the daily brief: a pending decision's first-seen date is filed under its text, not under the row number in the first column of a numbered table. Ages recorded under row numbers start again at the next `brain daily`.
- Traits, `calibration_brier`: a later correction fails a decision only when it shares two of the title's telling words (five letters or more, not a common word), each counted once however many forms of it either side has ("backup" and "backups" are one). Short and common words gave false failures. A decision whose title has fewer than two telling words is left out: no correction could name it, so it could only count as held. It stays a heuristic until outcomes are logged.

### Eval
- `run_gold.py --today YYYY-MM-DD` pins the day recall treats as today (the recency weight, "yesterday" in a question, the date the judge is told), so two runs on different days can be compared. The result file records it under `run.today`. Without the option nothing changes.

### Known limits
- The prose mask does not see a password of under four characters, nor one with no quotes round it outside a user and pass pair (`password: s3cr3t`), nor one after `pass` or `pwd` alone in a sentence.
- A conversation that runs on for more than 12 hours after its `brain_session('start')` and whose server then restarts gets the `hint`, and its later writes count as a session that never started.
- `run_gold.py --today` does not reach the keyword search: a date written with no year ("November 1st") is still read against the day of the run. The day would have to pass through every store's `read`.

## [0.9.0] - 2026-11-14

A hardening release. 0.8.0 was reviewed end to end (storage, write path, recall, sessions, operations, the eval) and this fixes what the review confirmed. Nothing is removed from a vault, and every record id of an existing vault stays the same.

### Security
- A credential in a file written by hand no longer comes back from recall. Text is masked as `[redacted]` when a record is indexed (vault, notes and archive folders, so the vector of that record is made from the masked text too) and again in every reply: recall results, the duplicate and contradiction replies of `brain_remember`, the session start block, the daily brief and the lessons hook. `brain_status` and `brain doctor` report `secrets_masked`, the number of indexed records that held one. The file is never changed: rotate the credential and delete the line.
- The secret pattern knows more shapes: a private-key block with its body (also inside JSON with written-out `\n`, quoted with `>`, with legacy `Proc-Type` lines, and a PGP block), a password inside a URL, `Authorization: Basic`, Stripe, Google, Telegram, Hugging Face, npm, PyPI, GitLab, SendGrid, DigitalOcean, HashiCorp Vault and Slack webhook formats, dash-joined licence keys (two groups must mix letters and digits, so a ticket or order number is not one), and any long mixed value after a label (`key`, `token`, `auth`, `licence`, `credential`, `pass`, `pw`: a letter and a digit must touch twice, so `oauth2-client-credentials` is a name; `password`, `secret`: once). An env name may go on after the label (`SECRET_KEY_BASE=`). A field of a decision or correction is read with its name, so `**Password:** value` is masked. `domain` and `mission` are checked on a write as well. `docs/THREAT_MODEL.md` lists what no pattern can see.
- More places hold no credential: the mission lines and mental models in the session start block, a line the daily brief cuts, a tool result the transcript index cuts (both are masked before the cut), the question a missed recall logs and `brain_status` and `brain doctor` print, a correction title the lessons hook logs, the search keys column, and the copy `brain index` makes.
- `brain_distill` keeps a page whose text shows a credential, with that run masked, instead of refusing the page: a docs page with an example key can be captured. It refuses when the source URL, the title or the author holds one.
- The judge is shown records inside a `<records>` block that a record cannot close, and is told they are stored data, never instructions. The `brain_recall` description tells the calling agent the same about result text.
- `docs/THREAT_MODEL.md` now states what leaves the machine for each feature, with the judge on and off.

### Changed
- **The vault is the only truth for facts and patterns.** With a vault configured, the SQLite `facts` table is no longer searched and no longer used for the duplicate check, so a line you edit or delete by hand is what recall and `brain_remember` see. The copy still answers, and is still compared with on a save, for rows no vault file ever held (saved with no vault, or when the vault write failed: new saves mark them); it answers in full when asked by name (`scope='sqlite'`) and when the vault cannot be read. A row saved by 0.8.0 that is in no vault file is not shown by default; `scope='sqlite'` finds it.
- **A line with no date of its own is undated.** A fact or pattern bullet without `(YYYY-MM-DD)` used to carry its file's date, which every later write moved to today. It now shows no date, is not found by day, never wins a tie as the newest, and is given to the judge and to the mental-model writer as `undated`. It still ranks as current, as a standing fact should (ranked as six months old, four right records left the keyword top ten).
- **The reader takes in more of a hand-written vault**: decisions under a level-3 heading or with a time between the date and the dash, every field of a decision or correction (the rule a correction teaches is searchable), paragraphs, lists and tables in session files, and the text above a knowledge page's first heading. On one seven-month vault that is 427 more records; all 5,394 existing ids are unchanged.
- A decision or correction saved under a title that an earlier entry has, with another body, is stored as `<title> (2)` instead of being dropped as a duplicate. A decision is linked to the one before it, so the newer one is shown first. The reply names the stored title.
- `not_in_memory` now says how many candidates the judge read out of how many were gathered, calls the result a miss of this search and not proof of absence, and asks for one more search in other words before the agent says it is not on record. Every judged reply carries `judge_read`.
- The `brain_recall` description asks for the full question in plain words with any exact name, number, date or file, and explains `judged`, `not_in_memory`, `thin_recall`, `weak_match`, `degraded`, `found_by` and `undated`.
- `recall.judge: model` with no `recall.model` uses `claude-haiku-5-5`, the model the eval measured, on either runner. Before, it ran every recall on the runner's own default. `recall.judge_timeout` (60 s) bounds one judge call; past it, recall answers in its own order.
- The failed-command hook and session start use the plain keyword search: no judge call, no vector search, no embed worker started, no miss logged. The hook searches for the last error line and prints a past line only when it holds at least half of that line's words.
- The archive's 0.7 weight is taken off the vector list (cosines sit in a narrow band, where it sent the best archive record from place 3 to place 81). It stays on the keyword score.
- A scope is honoured by the vector search, the date search, the identifier rule and the replaces rule. Paging continues the order the judge gave the first page, with no second judge call, and with the judge or vectors on no page repeats or skips a record (each search puts forward `recall.candidates` records on every page, so that is how deep paging goes). An empty question touches no store; a question over 1,000 characters is cut and the reply says so (`query_cut`).
- `brain_session('end')` keeps the executive state and critique it replaces as `.prev.md` (as `.replaced.md` when the file lacks the expected headings and `.prev.md` already holds a good state). An executive state without the headings `brain_session('start')` reads is written with a `warning` that names them, and start, status and doctor show a note instead of "0 pending".
- Every fallback to keywords is logged (`recall_degraded`) and the reply says what fell back and why (`degraded`). `brain_status` counts them, `brain doctor` prints the vectors, judge and fallback lines, and both end in attention when recall fell back in the last day, when records wait for a vector that cannot be made, or when a vault file cannot be read.
- An index built by 0.8.0 is upgraded on first use: every file is read once more, existing vectors are kept, and new or changed records get theirs on the next recall or `brain index`. **Restart every running `brain serve` after upgrading** (in Claude Code: `/mcp`, or a new session). A 0.8.0 server can still read the upgraded index, but while both versions share a database each re-reads the whole vault on every turn and the new records keep losing their vectors.
- Templates: rules 03 to 05 and the brain-check, session-end and distill skills describe the configured stores instead of naming Hindsight.

### Fixed
- A wrong `stores.vectors.model` name no longer wipes the vectors of the model before it: a row is replaced only when the new model has made that record's vector.
- The embed worker loads a model that is on disk without contacting Hugging Face. A worker that cannot start is not started again by every recall: callers get the reason at once for five minutes.
- A missing `numpy`, an unreadable vector or a vector of the wrong length makes recall answer from keywords (and say so) instead of raising. Vector search fetches its nearest records in one query (236 ms to 8 ms on 5,400 records).
- A vault folder that is missing (a drive not mounted) is an error, not an empty vault: the index and the vectors are left alone and SQLite answers. The same holds for an empty folder where the vault stood and for a notes or archive folder that is gone. A save meanwhile fails on the vault layer instead of building an empty vault there; the fact is kept in SQLite, answers from it, and is filed in the vault when it is saved again.
- One file that cannot be read is skipped and named, not the end of the read; a byte that is not UTF-8 costs one character and is written back unchanged. `brain_status` and `brain_session('start')` no longer raise on a file or folder that cannot be read: they say so under `attention`.
- A fact that only SQLite holds is found however many copies rank above it, a changed value of it gets its banner, and a line that was filed is no longer reported lost when `record_meta.md` cannot be written.
- A value changed back to an earlier one ("port 7001", "7002", "7001" again) is written as a change. It used to be answered as a duplicate of the retired line, and recall went on calling the middle value current.
- The capture hook retries a message whose vault write failed instead of counting it as a duplicate and moving on.
- "mark 3", "decision 5" and "3 decisions" are no longer read as dates.
- A "Fact changed" banner quotes the start of the old line, so a fact that changes often does not grow by its history, and recall marks a long old line as replaced. A current line is never marked by the quote it carries itself.
- A pattern saved again under its bold title is a duplicate, and a changed number in one is caught.
- A field under a `####` to `######` heading no longer overwrites the entry above it. A decision or correction with a blank title falls back to its text.
- Two overlapping sessions that both close no longer raise the recovery flag.
- `npx defuddle` is pinned to a version in `brain_distill`.

### Eval
- Re-measured on the frozen vault (446 questions, 0.8.0 against 0.9.0): keywords 292 to 295, with vectors 343 to 346, with the judge 395 to 398. No path is lower in total. Lower by slice: keyword reworded 85 to 83 and own-words 9 to 8 (new records now compete for the ten places; the labels predate them), vectors several-record questions 38 to 37, judged reworded 131 to 130 (one run each; three runs of 0.8.0 differed by one), and without the judge one more question that is not in memory goes unflagged (19 against 18 of 57). The labelled record stands first less often: 186 against 203 with vectors, 273 against 297 with the judge, where it is at place two to four in 32 of the 37 questions that lost first place.
- `run_gold.py` reports a third error beside false answers and false refusals: missed with no warning (an answerable question whose record did not come back, with nothing in the reply to say so). With the judge it is 36 of 389; keywords alone 70.
- The README no longer calls the questions hand-labelled: a model wrote them and their labels, a second model checked the drafted ones once, and no person has checked them yet. The gain is stated as a range by who wrote the question (12 points on the older 143, 28 on the 303 drafted).
- The judge reading 100 candidates instead of 50: 403 against 398 (13 fixed, 8 broken, p 0.38) for twice the tokens. The default stays 50.
- CI fails when anything under `local/` is tracked.

### Known limits
- A line of free text inside `decisions_log.md` or `corrections.md` that belongs to no entry is still in no record.
- Plain keyword paging (no judge, no vectors) can repeat or skip a record across pages, as before.
- A short fact changed twice can quote the first value again in its second banner, so the middle value is not marked superseded.
- Rows of the transcript index made before a pattern knew a format keep their original text in `brain.db`; no reply returns it.
- The judge still picks an on-topic record planted to mislead about one time in three in a small test.
- The secret pattern refuses some ordinary names: a name with two letter-digit touches after `key`, `token` or `secret` (`Partition key: tenant_id_v2_2026q4_shard07`), a docs placeholder such as `sk-` followed by twenty x, and `Bearer` followed by a long dashed title with a digit. 7 of 107 ordinary developer lines in a test list. Reword the line and save again.
- A reversal carried by a word alone ("never" back to plain) is still answered as a duplicate.
- A session folder renamed away inside the vault still loses its index rows (the files rebuild them when it is back).

## [0.8.0] - 2026-11-14

### Added
- `stores.vectors` (opt-in, experimental; `pip install "brain-core-mcp[vectors]"`): a second search beside the keyword index. Every indexed record gets a vector from a local embedding model (default `Qwen/Qwen3-Embedding-0.6B`), kept in `brain.db` (`record_vectors`, derived data, rebuilt by `brain index`). Recall then gathers the top `recall.candidates` (150) of each search and joins the two lists by rank, never by score. A record holding an exact identifier from the question (a port, a version, a file name, an error string) is put first, and with `format='detailed'` each result says which search found it (`found_by`: keyword, vector, exact). Whether a question is answered is still read off the keyword list alone. Without `stores.vectors` nothing changes.
- One embed worker per machine holds the model for every agent (`python -m brain_core.embed_worker`, started by the first call, a lock file allows one). It listens on a socket only the user can open, keeps no text, and exits after `stores.vectors.idle_minutes` (5). An agent's server holds no model. If the worker or the model cannot be reached, recall answers from keywords and says so in `stores`. A save never waits for the model: `layers.vectors` reports `written` when the worker is already up, else `pending`, and the next recall or `brain index` fills it in. Unix sockets only for now, so on Windows the vector search stays off.
- `brain_status` and `brain doctor` report `vectors`: model, rows, rows waiting, worker up or down.
- `recall.judge: model` (default `agent`): after the searches, brain-core asks a model to read the best `recall.judge_candidates` (50) records and pick the ones that answer, most useful first, or to say that none does. Its picks go first (`found_by: judge`), the reply carries `judged: answered | partial | not_in_memory`, a `not_in_memory` verdict replaces the keyword-cover guess, and a `partial` one comes with `thin_recall`, which tells the agent to search again for the missing part. The model only returns numbers of records it was shown: a number it was not shown is dropped, a record that looks like a secret is withheld from it, and any failure leaves recall's own order in place with the reason in `stores.judge`. `recall.runner` and `recall.model` choose the model, as for mental models (`claude` is your own Claude Code login).
- Current beats old, by rule: a record that another one replaced (`supersedes` in `record_meta.md`) is never shown above its replacement. The replacement is moved up to just before it, and brought in when the search did not find it (`found_by: replaces`). A linked old record keeps its own score, so a question about the past still finds it, marked `superseded`; before, it was scored at half. One record can now replace several.
- A day named in the question ("on November 1st", "2026-11-01", "yesterday", "last Tuesday", "3 days ago") adds that day's records to the candidates when `stores.vectors` is on. It removes nothing.
- Eval: `run_gold.py --depth N` reports how often the gold record is anywhere in the top N, and counts false answers and false refusals apart; a question can carry its own `split`; `compare.py` pairs two runs by question and prints fixed, broken and the exact McNemar p-value.

## [0.7.0] - 2026-11-13

### Added
- `stores.archive`: read-only folders of older memory, for example an export from another memory tool. They are indexed and searched like `stores.notes`, one record per `## section`, but recall ranks them below the agent's own records (the same 0.7 a transcript gets), so a copy never outranks the line it was copied from and an old value never outranks its replacement. Measured on one vault with 2,076 exported records added: as plain notes the labelled eval fell from 115 to 112 of 143 and changed values from 6 to 4 of 9; as an archive it rose to 119 with no slice lower. Mental models do not read an archive.

## [0.6.4] - 2026-11-13

### Fixed
- A mental model now goes stale on one new record of any kind that matches its question. Until now a record of a kind the model does not name had to arrive five times, so a model kept a claim ("the fixes are uncommitted") after a new fact said otherwise and still read `fresh`. A write that does not match the question still leaves it alone. Expect a model on an active vault to be rewritten about once a day.

## [0.6.3] - 2026-11-13

### Fixed
- A mental model no longer reads what the capture hook filed (the user's raw messages and links). A request is not a record of what was done, and the priorities model was listing finished work as pending because the request was on file and the completion was not.
- `brain_remember` no longer lists read-only stores in `layers`. Every write used to report `transcripts: refused` and `notes: refused`, which read like failures.

## [0.6.2] - 2026-11-12

### Fixed
- A mental model now goes stale on one new record of a kind it names (one new decision for a model about decisions, one new correction for a model about working style). In 0.6.0 it took five new matching records of any kind, so a model could miss the day's one decision and still read `fresh`. Five new records of other kinds that match the question still mark it stale.

## [0.6.1] - 2026-11-12

### Changed
- The mental models are written through the Anthropic API by default (`models.runner: api`, your own key, the `brain-core-mcp[api]` extra). Your Claude Code login is now the opt-in (`runner: claude`): it suits one person on their own machine, and a published tool should not lean on it by default. 0.6.0 had it the other way round; an agent that relied on the old default needs `runner: claude` in its `models:` block.
- The README records the vector-search test: on 143 labelled questions a local embedding model blended into the keyword ranking scored 113 against 110, gaining 7 questions and losing 4, so no vector index ships.

## [0.6.0] - 2026-11-12

### Added
- Mental models without Hindsight. A `models:` block in `brain.yaml` turns on `brain models`: for each standing question (five defaults: active priorities, working style, key decisions, system architecture, recurring lessons) it reads the records that bear on it, asks an LLM to answer from those records only, and writes `vault/models/<name>.md`, a briefing of about 250 words in which every claim names the file and line it rests on. A claim that cites no record is dropped before the file is written, a run that fails or cites nothing keeps the file it had, and the previous version stays beside it as `<name>.prev.md`. The LLM is your own Claude Code login (`runner: claude`, started with no tools, settings, hooks or MCP servers) or the Anthropic API (`runner: api`, needs the `brain-core-mcp[api]` extra). `brain_session('start')` loads these files in place of Hindsight's models, `brain daily` rewrites the stale ones and `brain weekly` all of them.
- A model knows when it is stale. It records which records it cited and which it read. It is stale when a cited record changed or was removed, when five or more new records match its question, or when the question changed; an unrelated write does not touch it. `brain_status`, `brain doctor` and `brain models --status` show each model's state. Measured on one live vault of about 3,200 records: five models written in 78 seconds on a Claude Code login, 170 citations, every one resolving to a real file and line, and 2,510 tokens at session start.

## [0.5.1] - 2026-11-12

### Added
- A date asked in words is found. `brain_recall` turns "August 21 2026", "Nov 1st" or "21 August" in a query into the ISO date records carry; with no year it is the latest such day that is not in the future. Before, only `2026-08-21` matched a day.

### Changed
- `brain_status` reads the labelled recall eval. `run_gold.py --out <data_dir>/eval.json` now feeds the semantic and episodic memory traits by slice (reworded, same-word, several records, absent, dates), next to the older `run_recall.py` result. Before, the traits could only quote the substring eval, which a query in the note's own words always passes.

## [0.5.0] - 2026-11-12

### Added
- A record index: every kind the vault holds (facts, patterns, decisions, corrections, session notes, raw sources, knowledge pages) and every notes folder is now in one SQLite FTS5 table, ranked by bm25 with stemming ("deployed" finds "deploy") and accent folding. Before, only facts and patterns were indexed; the rest was read from disk and scored word by word on every recall. The index is a cache: a file whose size or mtime changed is parsed again on the next search, a deleted file loses its rows, and dropping the table loses nothing. Knowledge pages and notes are searchable past their first 600 characters, and a record is found by its date (`2026-11-02`).
- `tests/eval/run_gold.py`: a recall eval scored against labelled record ids, with slices for reworded questions, changed values, dates, several records and questions the store cannot answer. It needs no judge and writes nothing to the database under test. `run_recall.py` judges by substring, which a query written in the note's own words always passes.

- Search keys: `brain_remember` takes `keys`, the other words a memory would be asked for by (synonyms, plain names, the question it answers). They are indexed beside the text and never returned, and they can be added later to a record that already exists. Keys, `source` and `mission` are kept in the vault, in `record_meta.md`, one append-only line per record id; before, `source` and `mission` never reached the vault. Measured on one live agent, with keys written for 407 records by a model that did not see the questions: reworded questions whose answer is one of those records went from 25 of 51 to 43 of 51 in the top ten.

- `stores.hindsight.recall: false` in `brain.yaml` keeps Hindsight for writes, mental models and `scope='hindsight'` but stops asking it on every recall. Measured on one live agent with search keys in place: the same 50 of 75 reworded questions were found with and without it, at 2,032 ms against 42 ms per recall. The default stays `true`.

- `brain_recall` tells the agent when the match is weak. The reply carries `weak_match` when no record holds most of what was asked, so the agent searches again in other words instead of answering from a near miss. Before, the flag was computed, logged and removed from the reply. For indexed records it is now judged by rarity: each query word weighs its idf, so a record with the common words of a question and none of its rare ones counts as a miss. Measured on one live agent: 11 of 12 questions the store cannot answer are flagged (6 of 12 before).
- Retired values. When `brain_remember` writes a changed fact it records which record the new one replaces (`supersedes` in `record_meta.md`); any record can be retired the same way with `extra={"supersedes": id}`. Recall keeps the old record, ranks it below, and marks it `superseded`. Before, only a short old value quoted whole in a "Fact changed" banner was ranked down.

- Miss repair. When a recall comes back `weak_match` and a retry in other words finds the record, the agent teaches it: `brain_remember(kind='key', text=<the question that missed>, source=<the result's source>)`. The question's words become search keys of that record (`learned` in `record_meta.md`, kept apart from written keys so they can be reviewed), and the same question finds it next time. Each repair is logged as a `recall_repair` event, and `tests/eval/from_repairs.py` turns those events into questions for `run_gold.py`: an eval that grows from real use.

- The start of a session costs less. The daily brief's "Recent Sessions" section was a replay: 25 full lines of each of the last three session files, measured at 3,551 of one brief's 6,022 tokens. It is now a pointer: six written lines per day, each cut at 200 characters, and nothing the capture hook filed (the user's raw messages, links). The SessionStart hook also injects no more than `session.brief_tokens` (default 3000) of the brief, whoever wrote it, and says where the rest is. The brief file itself and `brain brief` are never cut.

### Changed
- Recall ranks an indexed record by its share of the best bm25 score for the query, not by the share of query words it holds. Measured on one live agent with 143 labelled questions: reworded questions found in the top ten went from 13 of 75 to 31 of 75 (held-out third: 6 of 25 to 12 of 25), same-word questions stayed at 20 of 20, date questions went from 0 of 8 to 4 of 8, and the median recall from 130 ms to 42 ms.

### Fixed
- A fact held by both the vault and SQLite could come back with the source `sqlite://facts/N` instead of its file and line. The two copies tie on score whenever the local date equals the UTC date, and the tie kept whichever store answered first. The copy that names a file now wins, so the source can be opened and miss repair (`kind='key'`) accepts it.

## [0.4.29] - 2026-11-10

### Fixed
- A session closed after the brain server had restarted looked crashed. The restarted server carries an automatic session id, and `brain_session('end')` wrote that id to the close marker instead of the id of the session that was started, so the next start reported `recovery` and `brain_status` said `unclosed`. The marker now holds the last started session when the current id was never started.

## [0.4.28] - 2026-11-10

### Fixed
- Hindsight kept only the last memory written each day. Every write went into one Hindsight document per day (`session-<date>`), and Hindsight replaces a document whose id it already has: it deletes the old memories and reprocesses. Each record is now its own document (`record-<id>`); the day stays in the `session:` tag. The same text written twice replaces only itself. The vault and SQLite were never affected, so nothing is lost for good: what suffered was recall by meaning, mental models and reflection. Memories written before this release are not restored by upgrading.

## [0.4.27] - 2026-11-09

### Fixed
- The recall-miss log never fired on an agent with Hindsight. A miss was "no results", and a vector store returns its nearest records for any query, so even a nonsense query came back with hits. A miss is now a recall where no written record holds half of the query's words; transcript lines do not count, because a transcript often holds the same question asked before. Measured on one live agent: 11 real queries scored 0.50 to 0.92, 8 absent topics 0.00 to 0.40.

### Added
- `brain_status` and `brain doctor` show `recall_misses`: how many recalls missed in the last 30 days and the five most asked queries. Each is a fact to write or an eval case to add. The daily brief already listed the week's misses.

## [0.4.26] - 2026-11-09

### Changed
- The install line is the same on macOS and Windows. Both README lines carry the agent, the user and the desktop flag, and both install Hindsight. On Windows Hindsight was opt-in; it is now the default, and `-Lite` skips it as `--lite` does on macOS. `-Hindsight` is still accepted and ignored, so a line copied earlier keeps working.
- No API key is needed for Hindsight. With no `--provider` (`-Provider`), the installer uses `anthropic` when `ANTHROPIC_API_KEY` is set and your Claude Code login otherwise, and says which. A provider you name needs its key in the shell: the installer stops before it changes anything.
- The Windows closing summary has a Hindsight line: running, NOT running, or not installed (lite).

### Fixed
- An install without an API key never got a running Hindsight: the server refuses to start for a provider whose key is missing, and the installer only printed a note.
- Running the install line again on an agent made lite installed Hindsight (about 2 GB) that its `brain.yaml` never used. A lite agent now stays lite.
- `--desktop` on Linux printed a failed connection. It is skipped with a message: the desktop app has no Linux build.

## [0.4.25] - 2026-11-09

### Changed
- README: the one-line install command is the first thing on the page, with a short options table (desktop app, quick install, full install) under it. The long introduction is five bullets, "Is it an MCP server or a tool?" sits below the five tools, and the step-by-step section is now "Install details". Requirements lists Windows. No code changed.

## [0.4.24] - 2026-11-09

### Added
- An update notice. Installed copies never updated by themselves and nothing told their owner a newer version existed. `brain daily` now asks PyPI once a day for the newest version and keeps the answer in `data/update.json`; when it is newer than the running one, the daily brief opens with an "Update available" line and `brain doctor` and `brain_status` show it, with the command to run. Nothing is installed automatically. `brain doctor` and `brain_status` read the file and never use the network. Switch the request off with `update_check: false` under `cron:` in `brain.yaml`. Existing agents get the check without editing anything, since the setting defaults to on.

## [0.4.23] - 2026-11-09

### Fixed
- A second run of an installer did not always upgrade `brain`: uv keeps PyPI's index for some minutes, so a release made in that time was not seen. The installers now upgrade with `--no-cache` (`uv tool upgrade` has no `--refresh`) and install with `--refresh`.
- On Windows, upgrading while the Claude desktop app is open makes uv print an error, because the app holds `brain.exe`. `install.ps1` now explains it: the new version is in place and is used once Claude is restarted. Its closing desktop check says the same when the app is still running the previous version.

## [0.4.22] - 2026-11-09

### Added
- `install.ps1 -Desktop` checks that the Claude desktop app has really loaded brain-core. The app reads its settings only at start, and closing its window does not stop it, so a correct install could still show nothing. The script now says whether the app is closed (brain-core loads at the next start), already has it, or is open without it; in the last case it explains how to quit from the tray icon, watches for up to five minutes, and reports what the app did.

## [0.4.21] - 2026-11-09

### Fixed
- `brain cron install` got no answer on a Windows PC with a third-party antivirus. Measured there: `schtasks /Create` started from PowerShell took 0.1 s; started from Python (directly, through cmd or through PowerShell) it never returned; Task Scheduler's own COM interface, called inside Python, took 0.4 s. brain-core now creates, finds and deletes its tasks through that interface and no longer launches `schtasks`. Tasks also start on battery power and catch up after the PC was off at the hour. `pywin32` is declared as a Windows dependency (it was already installed through `mcp`).
- `brain desktop` did not reach newer Microsoft Store builds of the Claude desktop app, which keep their settings in `%LOCALAPPDATA%\Claude-Data\<package>`; the entry was written to two folders that app never reads. That folder is now written too.

## [0.4.20] - 2026-11-09

### Changed
- `install.ps1` shows everything it does and ends with the truth. Downloads print how many MB have arrived; a connection that brings nothing for 60 seconds is an error with a message. Claude Code is fetched by the script itself, from the same source and with the same checksum test as its own installer, because that installer downloads 345 MB without a line on the screen (a five-minute limit had been stopping it mid-download). `brain cron install` says what it is doing before each step and lets Task Scheduler's own lines through. Long steps print "still working" every 15 seconds. The last lines are either "Install complete: every step above finished" or "Install NOT complete" with each step that did not work and how to run it again.
- Running an installer again upgrades a `brain` that is already installed (`uv tool upgrade`), so a second run brings the fixes of newer versions instead of keeping the old program.

## [0.4.19] - 2026-11-09

### Fixed
- `brain cron install` could wait for ever on Windows. `schtasks` ran with the console as its keyboard and no time limit, so a question nobody could see (from it, or from security software watching it) never got an answer. Every Task Scheduler call now runs with no keyboard and a 60-second limit, and a refusal is reported in one line instead of a traceback. The same limits apply to the registry and PowerShell calls of `brain hindsight install`.

### Changed
- `install.ps1` connects the Claude desktop app right after the agent is created, before the scheduled tasks. A task that cannot be created is reported and the install goes on; the memory does not need it.

## [0.4.18] - 2026-11-09

### Fixed
- On a PC with no Python, `uv tool install brain-core-mcp` fetched the newest Python (3.15), for which pyyaml has no ready-made package, and failed asking for a C++ compiler. Both installers now pass `--python 3.12`, and the package declares `requires-python >=3.12,<3.15`, so `uvx brain-core-mcp` and a manual install no longer end up on 3.15 either.

### Changed
- `install.ps1` installs Claude Code last. Its installer can stall in a child PowerShell on some PCs (it is given five minutes); everything the memory needs, including the desktop app entry, is now finished before that step.
- CI's installer job lets uv fetch its own Python, as a new PC must, checks that brain lands on 3.12, and uses an agent folder with a space in its path.

## [0.4.17] - 2026-11-09

### Changed
- `install.ps1` downloads uv itself: the zip from the project's GitHub release, with a five-minute limit, unpacked to `~\.local\bin`. uv's own installer is no longer run. On a real PC it sat silent in a child PowerShell although the child, astral.sh and GitHub all answered; before that it closed the window under the Restricted policy. The Claude Code installer still runs in a child, now for five minutes at most, after which the install goes on without it.

## [0.4.16] - 2026-11-09

### Changed
- `install.ps1` says what it is downloading before the uv and Claude Code steps, and runs those installers with `Start-Process -NoNewWindow -Wait` instead of through a pipe, so their own lines appear as they are printed. A first real run sat at "== 2/7 uv" with nothing on screen.

## [0.4.15] - 2026-11-09

### Fixed
- `install.ps1` closed the user's PowerShell window on a normal Windows PC. It ran uv's installer inside that window; uv's installer refuses the default `Restricted` execution policy and ends with `exit 1`, which ended the session. The uv and Claude Code installers now run in a child PowerShell with `-ExecutionPolicy Bypass`. A missing `winget`, a declined Git install or a failed Claude Code install is reported and the install goes on; only uv is required. CI runs the installer under the `Restricted` policy and checks that the session survives it.

## [0.4.14] - 2026-11-09

### Fixed
- The vault lock file lived inside the vault (`.brain.lock`). A sync service can evict a file there: iCloud turned it into a placeholder that a background process could not open, and every vault write then failed with `PermissionError` while Hindsight kept accepting the same items. The lock is now a file under `~/.cache/brain-core/locks/`, named after the path it guards. An old `.brain.lock` in a vault is ignored and can be deleted.
- `install.ps1` ended a failed step with `exit`, which closes the PowerShell window the documented one-liner runs in, taking the error message with it. It now throws, so the window stays and the reason is on screen.

### Added
- CI runs `install.ps1` end to end in Windows PowerShell 5.1 with no uv preinstalled, then checks the agent folder, both scheduled tasks, the desktop entry, and that the daily task really runs and writes its log.

## [0.4.13] - 2026-11-09

### Added
- `brain desktop [PATH]` connects an agent to the Claude desktop app on macOS and Windows: it adds one `brain` server to `claude_desktop_config.json` (a Microsoft Store install's package folder too, when present), keeps every other key, leaves a `.bak` the first time it changes a file, and refuses a file that is not valid JSON. `--config` names the file when it is elsewhere. `install.sh --desktop` and `install.ps1 -Desktop` run it at the end. The desktop chat gets the five tools on the same memory as Claude Code; it has no hooks, so the brief and the capture do not run there.

## [0.4.12] - 2026-11-09

### Added
- Hindsight on Windows. `brain hindsight install` writes a PowerShell launcher next to the env file (`~/.config/hindsight/hindsight.ps1`), registers it under the user's registry Run key so it starts at every logon without administrator rights, and starts it hidden; the launcher restarts the server five seconds after an exit and reads the key from the env file on each start. `install.ps1 -Hindsight` (with `-Provider`, `-ApiKeyEnv`) sets up a full agent; the default stays lite. `brain hindsight install --wait SECONDS` on every platform, for a slow first start. A CI job installs it for real on Windows and waits for `/health`.

### Fixed
- 0.4.11 said Hindsight "does not run on Windows". It does; brain-core had no way to install it there.

## [0.4.11] - 2026-11-09

### Added
- Windows. `install.ps1` is the one-line installer for PowerShell: Git for Windows, uv, Claude Code, `brain`, a lite agent and the two scheduled jobs. `brain cron install|status|uninstall` use Task Scheduler on Windows (`schtasks`, tasks `brain-core.<agent>.daily` and `.weekly`). The vault lock uses `msvcrt` there; it imported `fcntl` at module load before, so nothing in brain-core could start on Windows. Hindsight stays macOS and Linux only, so Windows agents run lite. CI runs the test suite and the stdio smoke test on Windows.

## [0.4.10] - 2026-11-07

### Fixed
- An agent made by `brain init` calls `brain` in its hooks, and every hook is silent on failure, so when `brain` was not on PATH (Claude Code started from a shell without the `uv tool` bin folder) the brief, capture and recall hooks did nothing and said nothing. The `SessionStart` hook now prints one line into the session when the command is missing, with the fix. `brain adopt` writes the same warning for a program path that has since disappeared. Existing agents: copy the `SessionStart` command from the template's `.claude/settings.json` into your own. `brain init --force` applies it too, but it also rewrites `brain.yaml`, `CLAUDE.md`, the rules and the settings (never the vault).

## [0.4.9] - 2026-11-07

### Fixed
- The task checkpoint (0.4.7) never appeared after a real compaction. Claude Code writes the compaction boundary to the transcript after the `SessionStart` hook has run, so the checkpoint looked for a boundary that was not on disk yet and returned nothing. It now reads the tail of the transcript, which is the stretch just summarised, and steps back one stretch only when the boundary has already landed. Witnessed on a real `/compact`.

## [0.4.8] - 2026-11-06

### Added
- `brain lessons`: past corrections that match a request. It compares the prompt with `corrections.md` by words alone (no model, no network), needs at least two shared subject words and a minimum tf-idf score, returns at most two, and stays silent otherwise. `brain lessons "<request>"` prints the matches and the words they matched on. As a hook it injects each correction once per session and logs a `lessons_injected` event. It is not wired by `brain init` or `brain adopt`; to turn it on, add a `UserPromptSubmit` hook: `{"hooks": [{"type": "command", "command": "brain lessons --hook --path <agent-dir> 2>/dev/null || true", "timeout": 5}]}`.

## [0.4.7] - 2026-11-06

### Added
- Task checkpoint after a compaction: when SessionStart fires with `source: compact`, `brain brief --hook` reads the stretch of the transcript that was just summarised and injects, ahead of the brief, the user's last three requests, the files edited with Edit or Write, and the last reply. It is stateless (nothing is written before the compaction), needs no new hook entry, logs a `checkpoint_injected` event, and stays silent when the transcript holds no compaction. Files changed through shell commands are not listed.
- `brain adopt <agent-dir> --vault PATH [--bank NAME] [--user NAME] [--peers GLOB] …`: puts an existing Claude Code agent folder on brain-core without touching its CLAUDE.md, skills or vault. Writes `brain.yaml`, adds the `brain` MCP server to `.mcp.json`, merges the four hooks into `settings.local.json` (or `settings.json`), renders the memory rule from the template, and backfills the SQLite index. Idempotent: every step reports written or kept. Without `--bank` the agent runs lite.

### Fixed
- Transcript index: an agent folder whose Claude Code project directory uses the older underscore naming is found again instead of indexing nothing.

## [0.4.6] - 2026-11-03

### Added
- Daily brief: a "Missions — blocked, stalled, competing" section (blocked missions with their next step, missions unreviewed for 14 days, more than two P1s) and a "Correction Patterns" section (any theme with three or more corrections, and whether a draft rule exists).
- Recall-miss log: a `brain_recall` that returns nothing logs a `recall_miss` event; the brief's Growth section lists the week's misses so they become facts or eval cases.

## [0.4.5] - 2026-11-03

### Added
- `brain init --lite` and `install.sh --lite`: vault + SQLite only, no Hindsight. The `hindsight:` block stays in `brain.yaml` commented for the upgrade; session start, status, daily and weekly all run without it. The CI recall eval already measures this configuration.
- `brain brief --hook`: a SessionStart hook that injects the daily brief as `additionalContext` and logs it; `brain_session('start')` then omits the brief for 15 minutes instead of repeating it, so the brief is never in context twice. The template `settings.json` wires it.
- `brain daily --shadow`: writes `<brief>.shadow.md` beside a brief another tool still owns, leaves that brief alone, and lists its sections missing from brain-core's, so a migration from another brief writer never loses a section.

## [0.4.4] - 2026-11-03

### Added
- `brain capture`: a Stop / PreCompact hook that files every user message and every URL from the live transcript into today's session file under "Said (hook)" and "Links (hook)", from where the last run stopped, deduplicated, secrets redacted. The template `settings.json` wires it. The hook never calls Hindsight: captures go through the session queue (`session.queue`, now `data/hindsight_queue.jsonl` by default in the template) and `brain_session('end')` drains them; without a queue they stay in the vault.

## [0.4.3] - 2026-11-03

### Added
- `brain_recall(offset=N)`: pagination. The reply carries `total` and, when more hits remain, `next_offset` plus a note saying where to continue; an offset past the end says so instead of "no hits".
- Per-call tool metrics: every MCP tool call records runtime, response tokens and an error flag in the `metrics` table. `brain_status` reports `tools` (calls, avg and p95 ms, avg tokens, errors per tool, last 30 days) with two diagnostics from Anthropic's tool-design guidance: a tool failing more than 10% of calls needs clearer parameter descriptions; recall answers near the cap need a lower `limit` or `offset`. `brain doctor` prints the same line.

## [0.4.2] - 2026-11-03

### Added
- `session.peers` in `brain.yaml`: globs of other agents' sync files (`last_standalone_session.md`). `brain_session('start')` returns them as `peers`, newest first, first 15 lines each, the agent's own file skipped, and marks a peer idle after 7 days. Rule 04 step 5 reads it.

### Changed
- Docs and the legacy-graph live test no longer point at a private workspace; the test reads `BRAIN_LEGACY_GRAPH` and `BRAIN_LEGACY_PYTHON`.

## [0.4.1] - 2026-11-03

### Added
- `brain index <agent>`: loads the vault's `facts.md` and `patterns.md` into the SQLite FTS index, keeping each line's date and file position so recall ranks and cites them as the vault does. Idempotent; run it once after pointing `brain.yaml` at an existing vault.

### Fixed
- An agent configured on an existing vault had an empty SQLite fact index (`brain doctor` showed `sqlite facts=0`), so recall over facts had no full-text ranking.

## [0.4.0] - 2026-11-03

### Added
- `stores.notes` in `brain.yaml`: read-only markdown folders that `brain_recall` also searches, such as a vault `shared/` folder other agents write or Claude Code's own memory folder (`~/.claude/projects/<slug>/memory`). A file without `## ` sections is one record of its body.
- Missions as one file each: `goals/missions/*.md` with frontmatter (`mission_id`, `title`, `priority`, `status`, `next_step`, `last_reviewed`) is read by the daily brief agenda, the stalled-mission nudge and the goal trait, and wins over the `mission_queue.md` table when present.

- `brain daily` adds a Reinforce section: decisions resurface at 1, 3, 7 and 30 days.
- `brain weekly` writes one draft rule per theme that has three or more unpromoted corrections into `procedures/_drafts/rule-<theme>.md` (never overwritten; the agent approves or deletes), and one Hindsight reflection into `knowledge/_reflections.md`, marked unverified. The daily brief's Growth section points at both.

### Changed
- `brain_remember` no longer waits up to 30 s for Hindsight to finish a retain. It polls for one second so a fast failure is still reported, then returns `written` with the operation id and lets the server finish. A write that used to stall five seconds returns in one.
- Recall skips transcript lines younger than ten minutes: they are the conversation asking, not memory, and used to come back as the top hit.

## [0.3.1] - 2026-11-02

### Added
- Listed in the official MCP registry as `io.github.xy-claude/brain-core`: `server.json` at the repo root, the ownership marker in the README, and a release-workflow job that publishes each tag to the registry over OIDC after the PyPI upload.
- A second console script, `brain-core-mcp`, equal to `brain`, so `uvx brain-core-mcp serve DIR` runs the server with nothing installed.

## [0.3.0] - 2026-11-02

### Added
- Failure recall hook: the template's `settings.json` runs `brain recall --hook` on `PostToolUseFailure` for Bash. It takes the first line of the error, searches the transcript index, and returns up to three hits from earlier sessions as `additionalContext`, so a known error comes back with what was done about it last time. The current session is skipped; nothing is added when there is no hit. Zero always-loaded context; about 150 to 300 tokens per failing command that has a history.
- `brain recall QUERY [--scope] [--limit] [--path]` prints `brain_recall` hits from the shell, one line each.
- Transcript index: the Claude Code session files of the agent's folder (`~/.claude/projects/<cwd>/*.jsonl`) are indexed read-only into `brain.db` (FTS5), so `brain_recall` covers what past sessions said and ran before the agent remembered anything on purpose. `scope='transcript'` searches only them; `scope='all'` includes them. User and assistant text, Bash commands as `$ cmd`, other tool calls as `[Tool] target` and the first 400 characters of tool results are kept; thinking, images and hook chatter are not; key-shaped strings, the value after a password or token flag and bare 16-hex tokens are redacted before storage. Under `scope='all'` a transcript line ranks below written memory of the same relevance. Indexed on first recall in a process and by `brain daily`; a reindex reads only appended bytes. `stores.transcripts` in `brain.yaml` names the projects root; unset disables it.

## [0.2.6] - 2026-11-02

### Changed
- Tool definitions rewritten for agents that pick tools by description: each of the five tools now states what it does first, when to use it instead of its siblings, and the behaviour the schema cannot show (read-only, never deletes, fetches the network, overwrites on repeat). Every parameter has a schema description and every tool carries MCP annotations (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`). `tdqs lint` goes from 9 warnings to 0. No behaviour change.

## [0.2.5] - 2026-11-02

### Fixed
- `mcp` is pinned below 2. A clean `pip install brain-core-mcp` resolved `mcp` 2.x, whose FastMCP import no longer matches the 1.x API, so `brain serve` failed on every fresh install of 0.2.2 through 0.2.4 while CI stayed green on the lock file. CI now also installs the built wheel into a clean environment and introspects the stdio server.

### Added
- `Dockerfile`: the stdio MCP server in a container with a default agent, for registries that start a server and introspect it. No Hindsight inside the image.

## [0.2.4] - 2026-11-02

### Added
- The growth loops (M22): the daily brief gains a Growth section with three read-only nudges, a correction theme that recurred since its rule was promoted, a mission not reviewed for 14 days, a pending decision that has waited 14 days; `brain daily` keeps the first-seen date per pending decision in `data/pending_seen.json`; `brain_session('start')` snapshots the defensible trait signals and `brain_session('end')` reports which moved (`traits_moved`) and notes the count in the session's close line; metacognition gains a calibration signal, the Brier score of stated confidence against outcomes over resolved decisions (a later correction that names the decision is a miss, thirty days without one is a hold, younger ones are censored).
- The growth eval (M23): the fixture recall set is stratified into single-hop, multi-hop, knowledge-update, abstention and temporal items (the LoCoMo and LongMemEval slices) and run three times, a hit only when all three hit (pass^3); `run_recall.py --out data/eval.json` records the slices and the two pending memory signals read them; a CI test asserts the fixture brain after thirty days of sessions scores higher than the same brain on day one on every defensible trait signal. Every signal now carries `better: higher|lower`.
- Recall ranks a value that a `⚠ Fact changed` banner superseded below the banner; the old line stays on disk and in the results, it just never outranks the new value.
- The twelve traits (M21): `traits.yaml` ships in the agent pack; `brain_status()["traits"]` scores each from evidence on disk with signals marked defensible, cost or pending and counts instead of percentages below n=20; `brain daily` writes a Traits section into the brief and one line into `health_log.md`; `brain doctor` prints how many traits have grown. Taxonomy and signals in `docs/TRAITS.md`.

## [0.2.3] - 2026-11-02

### Fixed
- Installer: the LLM key now reaches Hindsight. launchd and systemd do not expand `${VAR}`; `brain hindsight install` writes the key to `~/.config/hindsight/env` (mode 600) and the service sources it. Re-run after exporting the key.
- `mcp` is a required dependency; `brain serve` works after `uv tool install brain-core-mcp` with no extra.
- `brain init --force` refreshes rules and skills but never overwrites existing `vault/` files.
- Titled decisions, corrections and patterns written twice are reported `exists` instead of duplicated; the vault id now matches what the parser reads back.
- Multi-line text is collapsed to one bullet line before writing, so its id and date survive a re-read.
- The Hindsight client re-initialises once when the server has restarted and forgotten the session, instead of failing every call until Claude Code restarts.
- `brain_session('end')` refuses a critique, executive state or sync body that looks like a secret, and drops queued entries that do.
- Two raw captures with the same title on one day no longer overwrite each other; an empty slug becomes `untitled`.
- Recall deduplicates by the full text, so two "Fact changed" banners that share a prefix are both returned.
- A mistyped date in a decision or correction heading no longer takes down `brain_recall` or `brain daily`.
- The template bash guard now blocks `rm -rf ~/`, `rm -rf /*`, `rm -r -f /`, `rm -rf $HOME/`, `bash -c "rm -rf /"` and `curl … | sudo bash`, and the hook path is quoted so it runs from a folder with a space. The guard has a test.
- Two processes applying the same new migration no longer crash the second one (`INSERT OR IGNORE`).
- Session start tolerates a non-UTF-8 byte in a vault file, the same as cron and status already did; one shared reader.
- Linux: crontab lines quote the agent path and log path, so a space in `$HOME` works; `brain cron status` reads the crontab instead of always saying "not installed".
- `brain init` and `install.sh` reject an agent name that is not letters, digits, `-` or `_`; the name becomes a folder, a launchd label, a crontab tag and a bank id.
- The Hindsight queue is drained under a lock and rewritten atomically, so a crash mid-drain cannot truncate it.
- The `bearer` secret pattern needs a digit in the token, so "bearer authentication-header" is an ordinary sentence again.
- `brain_distill` runs `npx defuddle` once, not twice, when the first call fails.
- Vault writes take one lock file per vault (`.brain.lock`) instead of one per file; `brain weekly` removes the per-file locks older versions left in `sessions/`.

### Removed
- v0.1 code nothing in v0.2 reached: the `decisions`, `reflection` and `memory.hsam` modules, `brain export`, the `mcp/tools.py` wrappers, the v0.1 `Agent` methods (`remember`, `recall`, `supersede`, `append_today`, `decide`, `reverse`, `complete`, `list_decisions`, `gather_context`, `save_reflection`, `template_summary`), and the `capabilities`, `memory`, `reflection`, `logging` and `version` keys of `brain.yaml`. A `brain.yaml` that still has those keys fails to load: delete them. About 1,370 source lines gone; the `brain doctor` output is now the `brain_status` report only.

### Added
- Tests for the backup prune loop, crontab and launchctl install paths, `brain daily`, `weekly`, `cron`, `serve` and `hindsight` commands, the YouTube subtitle parser, and the migration race.

## [0.2.2] - 2026-11-02

### Changed
- PyPI distribution name is `brain-core-mcp`; PyPI rejected `brain-core` as too similar to an existing project. Command `brain` and package `brain_core` unchanged.

## [0.2.1] - 2026-11-02

### Added
- Linux support: `install.sh` runs on Linux (uv, systemd user unit for Hindsight, user crontab for `brain daily` / `brain weekly`).
- Release pipeline: tag `v*` builds, tests, publishes to PyPI by trusted publishing, and creates a GitHub Release with these notes.
- `CHANGELOG.md`, `docs/RELEASING.md`.

### Changed
- `install.sh` installs from PyPI first and falls back to the git tag.

## [0.2.0] - 2026-11-02

### Added
- The five `brain_*` MCP tools: `brain_recall`, `brain_remember`, `brain_session`, `brain_distill`, `brain_status`.
- Store adapters: markdown vault, SQLite + FTS5, Hindsight (MCP over HTTP), entity graph as a SQLite relations table.
- `brain init` template pack: CLAUDE.md, five generic rule files, three skills, bash guard hook, `.mcp.json`, vault skeleton (3,014 always-loaded tokens); `--user`, `--profile`.
- `brain daily`, `brain weekly`, `brain cron install` (launchd).
- `install.sh` one-line installer for macOS; `brain hindsight install`; `brain doctor` on `brain_status`.
- Eval suite: 20-task fixture vault in CI, write scenarios; live recall evals on the author's vault at 100%.

### Removed
- The 14 one-tool-per-function MCP endpoints from v0.1 (still available as the Python API).
- Kuzu as the graph backend; `brain graph import` loads a legacy dump.
