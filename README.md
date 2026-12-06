[![CI](https://github.com/xy-claude/brain-core/actions/workflows/test.yml/badge.svg)](https://github.com/xy-claude/brain-core/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://github.com/xy-claude/brain-core/blob/main/LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)](https://github.com/xy-claude/brain-core/blob/main/pyproject.toml)
[![Glama score](https://glama.ai/mcp/servers/xy-claude/brain-core/badges/score.svg)](https://glama.ai/mcp/servers/xy-claude/brain-core)
<!-- mcp-name: io.github.xy-claude/brain-core -->


# brain-core

**A memory for your Claude Code agent that survives the session.**

## Install

**macOS and Linux**

```bash
curl -fsSL https://raw.githubusercontent.com/xy-claude/brain-core/main/install.sh | bash -s -- --agent Atlas --user Alex --desktop
```

**Windows** (PowerShell)

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/xy-claude/brain-core/main/install.ps1))) -Agent Atlas -User Alex -Desktop
```

`Atlas` is your agent's name, `Alex` is yours. The line sets up everything: the `brain` command, the agent's folder, the daily and weekly jobs, Claude Code if it is missing, and the connection to the Claude desktop app. No API key is needed, and it takes about a minute. The agent searches by words and by the search keys saved with each memory. For search by meaning add `--vectors` (a local model, macOS and Linux), or `--hindsight` (`-Hindsight` on Windows) for Hindsight, a self-hosted memory service of about 2 GB.

Then start Claude Code in the agent's folder:

```bash
cd ~/Agents/Atlas
claude
```

The first session starts with an empty memory. Tell the agent about your work: the project, the decisions already made, how you like to work. It saves what matters and brings it back in the next session.

**Updating.** When a new version is out, brain-core says so at the start of a session and in `brain doctor`. `brain update` shows the command that updates your install the way it was made, and `brain update --apply` runs it. A `brain` older than 0.21.0 has no `brain update`: this line moves it to 0.21.0, and `brain update` takes over from there. Match `[vectors]` and the Python version to yours (`uv tool list --show-extras --show-python` shows them):

```
uv tool install 'brain-core-mcp[vectors]==0.21.0' --python 3.12 --upgrade-package brain-core-mcp --refresh-package brain-core-mcp
```

Every flag, Linux and Windows details, the desktop app and common problems: [Install details](https://github.com/xy-claude/brain-core/blob/main/docs/INSTALL.md).

## What it is

brain-core gives your Claude Code agent a memory it owns. What you tell it is kept as Markdown files on your computer, one memory per project, and found again by its words, and by its meaning when search by meaning is installed. It plugs into Claude Code through MCP (the standard way to give Claude Code new tools) with five tools: a session start and end, remember, recall, distill a source, and a health check.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/xy-claude/brain-core/main/docs/img/system-dark.svg">
  <img src="https://raw.githubusercontent.com/xy-claude/brain-core/main/docs/img/system-light.svg" alt="How brain-core works. Claude Code, the agent, talks to brain serve over MCP: five tools for session, recall, remember, distill and status. brain serve writes to the vault, Markdown files that are the source of truth. The vault syncs to journal.db, the history, which is backed up daily, and to brain.db, the search index with vectors, claims, events and metrics. Read-only stores (notes, archive, transcripts) are indexed too. Hooks give Claude Code its context at the start, capture what was said and recall past fixes when a command fails. A scheduler runs brain daily and weekly for the brief, backups and mental models. An optional model judge reads the top 50 results, and an optional embed worker adds vectors from a local model." width="900">
</picture>

What it does for you:

- **Remembers across sessions.** Each session starts with a short brief: recent decisions, facts that changed, corrections you gave.
- **Finds things by words and by meaning.** Every answer names the file and date it came from, and a weak match is reported as weak instead of passed off as an answer.
- **Keeps the old value when a fact changes.** The new value comes first, and the old line stays in the file.
- **Captures what you said.** Hooks save the session as it goes, and a failed command brings back what earlier sessions did about it.
- **One memory per project.** Each project has a `brain/` folder you can open, read and edit like any other notes.
- **Backs itself up.** A daily job writes the next brief and backs up the memory's history.
- **Shows you its memory** as a page of stars, below.
- **Tells you when it is out of date,** and `brain update` updates it.
- **Suggests what to remember (opt-in).** `brain derive` reads your past sessions and stages the facts, decisions and corrections worth keeping, each with the words you said; nothing is saved until you confirm. [More](https://github.com/xy-claude/brain-core/blob/main/docs/GUIDE.md#derive)
- **Tidies itself (opt-in).** `brain dream` proposes retiring lines a newer one replaced, merging lines that say the same thing, and the patterns several lines show; you confirm each. [More](https://github.com/xy-claude/brain-core/blob/main/docs/GUIDE.md#dream)
- **Short briefings and sources.** Optional mental models summarise what matters, each line citing its record; distill files a web page, PDF or video for the agent to learn from.

## See your memory

<img src="https://raw.githubusercontent.com/xy-claude/brain-core/main/docs/img/memory-page.gif" alt="The memory page of a demo project: a dark field of stars, one per memory, with the sidebar listing them in sections (Experiences, Facts, Lessons). The Facts section folds and unfolds, the motion is paused, and hovering a star lights up its links and shows the memory, its kind and its date." width="960">

```bash
brain graph view --open
```

draws every memory of the project as a star in `brain/memory-graph.html`: decisions and episodes, facts and lessons in the sidebar, joined by date, by the names they share and, with vectors on, by meaning. Hover a star to read it. The page holds your memory text, so it stays on your computer and out of git.

## More

- [Install details](https://github.com/xy-claude/brain-core/blob/main/docs/INSTALL.md): every step and flag, Linux, Windows, the desktop app, updating, moving, common problems
- [Guide](https://github.com/xy-claude/brain-core/blob/main/docs/GUIDE.md): how it works, the first session, the agent folder, the five tools, how memory is organised, mental models, traits, the memory page
- [Does it work?](https://github.com/xy-claude/brain-core/blob/main/docs/EVALS.md): recall measured against labelled answers, with the misses
- [Architecture](https://github.com/xy-claude/brain-core/blob/main/docs/ARCHITECTURE.md), [comparison with other memory tools](https://github.com/xy-claude/brain-core/blob/main/docs/COMPARISON.md), [threat model](https://github.com/xy-claude/brain-core/blob/main/docs/THREAT_MODEL.md)
- [Contributing](https://github.com/xy-claude/brain-core/blob/main/CONTRIBUTING.md)
- License: [MIT](https://github.com/xy-claude/brain-core/blob/main/LICENSE)
