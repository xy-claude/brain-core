<p align="center">
  <img src="https://raw.githubusercontent.com/xy-claude/brain-core/main/docs/img/banner.png" alt="brain-core: Local Memory for Claude Code Agents" width="100%">
</p>

<p align="center">
  <a href="https://github.com/xy-claude/brain-core/actions/workflows/test.yml"><img src="https://github.com/xy-claude/brain-core/actions/workflows/test.yml/badge.svg" alt="CI"></a>
  <a href="https://pypi.org/project/brain-core-mcp/"><img src="https://img.shields.io/pypi/v/brain-core-mcp?color=4F6CF5&label=pypi" alt="PyPI"></a>
  <img src="https://img.shields.io/badge/python-3.12%2B-4A2FF0" alt="Python 3.12+">
  <img src="https://img.shields.io/badge/MCP-server-38C6FA" alt="MCP server">
  <a href="https://github.com/xy-claude/brain-core/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-0E0F2C" alt="MIT"></a>
  <a href="https://glama.ai/mcp/servers/xy-claude/brain-core"><img src="https://glama.ai/mcp/servers/xy-claude/brain-core/badges/score.svg" alt="Glama score"></a>
</p>
<!-- mcp-name: io.github.xy-claude/brain-core -->


**A memory for your Claude Code agent that survives the session.**

brain-core gives your Claude Code agent a memory it owns: Markdown files on your computer, one memory per project, found again by its words, and by its meaning when you add search by meaning.

<img src="https://raw.githubusercontent.com/xy-claude/brain-core/main/docs/img/memory-page.gif" alt="The memory page of a demo project in its fullscreen view: a dark field of stars, one per memory, drifting; then paused, zoomed and panned; then a hover on a fact and on a correction lights up each one's links and shows its text, kind, file and date." width="100%">

Your own memory, drawn by `brain graph view --open`: every memory a star, joined by date, by the names they share and, with vectors on, by meaning.

## Install

**macOS and Linux**

```bash
curl -fsSL https://raw.githubusercontent.com/xy-claude/brain-core/main/install.sh | bash -s -- --agent Atlas --user Alex --desktop
```

**Windows** (PowerShell)

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/xy-claude/brain-core/main/install.ps1))) -Agent Atlas -User Alex -Desktop
```

`Atlas` is your agent's name, `Alex` is yours. The line sets up everything: the `brain` command, the agent's folder, the daily and weekly jobs, Claude Code if it is missing, and the connection to the Claude desktop app. No API key is needed, and it takes about a minute. The agent searches by words and by the search keys saved with each memory. For search by meaning add `--vectors` (a local model, macOS and Linux).

Then start Claude Code in the agent's folder:

```bash
cd ~/Agents/Atlas
claude
```

The first session starts with an empty memory. Tell the agent about your work: the project, the decisions already made, how you like to work. It saves what matters and brings it back in the next session.

Not using Claude Code? The same install connects to Codex, Cursor, Antigravity and others: [Works with](#works-with).

**Updating.** When a new version is out, brain-core says so at the start of a session and in `brain doctor`. `brain update` shows the command that updates your install the way it was made, and `brain update --apply` runs it. A `brain` older than 0.21.0 has no `brain update`: this line moves it to 0.21.0, and `brain update` takes over from there. Match `[vectors]` and the Python version to yours (`uv tool list --show-extras --show-python` shows them):

```
uv tool install 'brain-core-mcp[vectors]==0.21.0' --python 3.12 --upgrade-package brain-core-mcp --refresh-package brain-core-mcp
```

Every flag, Linux and Windows details, the desktop app and common problems: [Install details](https://github.com/xy-claude/brain-core/blob/main/docs/INSTALL.md).

## Works with

brain-core does the most in Claude Code. Its memory also works in the coding agents below. Name yours after `--for`, several with commas:

```bash
curl -fsSL https://raw.githubusercontent.com/xy-claude/brain-core/main/install.sh | bash -s -- --agent Atlas --user Alex --for codex,cursor
```

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/xy-claude/brain-core/main/install.ps1))) -Agent Atlas -User Alex -For codex,cursor
```

This needs Node 18 or newer. Then open the agent's folder (`~/Agents/Atlas`) in that app, say yes when it asks to trust the folder or the `brain` server, and say hello. An agent you already have is kept: run the line with its name, and with `--dir` (`-Dir`) when its folder is not `~/Agents/NAME`. Claude Code is installed only when `claude-code` is in the list.

| Harness | Name after `--for` | Checked |
|---|---|---|
| Claude Code, in the terminal and in the desktop app's Code tab | `claude-code`, or no `--for` | the main one |
| Claude desktop app, chat | `claude-desktop`, or `--desktop` | supported directly |
| Codex | `codex` | saved and recalled a memory |
| Antigravity ¹ | `antigravity` | saved a memory |
| Gemini CLI | `gemini-cli` | started brain-core |
| OpenCode | `opencode` | started brain-core |
| Kilo Code | `kilo-code` | started brain-core |
| Factory Droid | `factory-droid` | started brain-core |
| Goose ¹ | `goose` | started brain-core |
| OpenClaw ¹ | `openclaw` | started brain-core |
| Kimi Code | `kimi-code` | started brain-core |
| Mastra Code | `mastracode` | started brain-core |
| Pi | `pi` | started brain-core |
| Cline CLI ¹ | `cline-cli` | started brain-core |
| Qwen Code | `qwen-code` | started brain-core |
| Crush | [by hand](https://github.com/xy-claude/brain-core/blob/main/docs/INSTALL.md#any-other-harness) | started brain-core |
| Cursor | `cursor` | set up, not run yet |
| VS Code with GitHub Copilot | `vscode` | set up, not run yet |
| GitHub Copilot CLI | `github-copilot-cli` | set up, not run yet |
| Windsurf ¹ | `windsurf` | set up, not run yet |
| Cline for VS Code ¹ | `cline` | set up, not run yet |
| Zed | `zed` | set up, not run yet |
| Kiro CLI | `kiro-cli` | set up, not run yet |
| Junie | `junie` | set up, not run yet |
| Amp | `amp` | set up, not run yet |
| Devin | `devin` | set up, not run yet |
| Grok Build | `grok-build` | set up, not run yet |
| Hermes Agent ¹ | `hermes` | set up, not run yet |
| fx ¹ | `fx` | set up, not run yet |

¹ One setting for your whole user account, so one brain-core agent at a time. The others hold one agent per folder.

- **Started brain-core:** the real program read the setting and started the memory server. There was no full conversation, because that needs an account.
- **Set up, not run yet:** the installer writes the setting in that harness's own format, and the harness itself has not been tried. [Tell us](https://github.com/xy-claude/brain-core/issues) if it works for you, or if it doesn't.

Checked in December 2026 with brain-core 0.23.10 on macOS and Linux. On Windows the same settings are written, and no harness other than Claude's has been run there yet.

Another program that can start a local MCP server works too: [any other harness](https://github.com/xy-claude/brain-core/blob/main/docs/INSTALL.md#any-other-harness). An app that runs Claude Code or Codex for you uses that harness's connection.

**What is different outside Claude Code.** The five tools and the memory are the same, but there are no hooks. Nothing is put into the conversation at the start, saved at the end, or looked up when a command fails, unless the agent calls a tool. `AGENTS.md` in the agent's folder tells it when to. Past conversations are searchable for Claude Code only. [More about other harnesses](https://github.com/xy-claude/brain-core/blob/main/docs/INSTALL.md#other-harnesses)

## How brain-core works

### The system

One workspace. The vault, your Markdown files, is the truth; journal.db keeps the history no file holds; brain.db is a search cache rebuilt from both. Dashed boxes are optional.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/xy-claude/brain-core/main/docs/img/system-dark.svg">
  <img src="https://raw.githubusercontent.com/xy-claude/brain-core/main/docs/img/system-light.svg" alt="Claude Code, the agent, talks to brain serve over MCP: five tools for session, recall, remember, distill and status. brain serve writes to the vault, Markdown files that are the source of truth. The vault syncs to journal.db, the history, which is backed up daily, and to brain.db, the search index with vectors, claims, events and metrics. Read-only stores (notes, archive, transcripts) are indexed too. Hooks give Claude Code its context, capture what was said and recall past fixes when a command fails. A scheduler runs brain daily and weekly for the brief, backups and mental models. Their derive and dream runs ask an optional small model, Haiku by default, for memory proposals and leave them in the inbox. An optional model judge reads the top 50 results, and an optional embed worker adds vectors from a local model." width="100%">
</picture>

### Writing a memory

brain_remember checks the line, decides whether it is new, a duplicate or a changed value, files it, then syncs.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/xy-claude/brain-core/main/docs/img/write-dark.svg">
  <img src="https://raw.githubusercontent.com/xy-claude/brain-core/main/docs/img/write-light.svg" alt="brain_remember takes the text, its kind and optional dates and source. A secret filter refuses a credential. The write gate compares the line with held lines: the same words are a duplicate, kept once; one value or a not that changed gives a Fact changed banner, with the old line ranked below; a line alike but about another thing is kept as its own line and flagged as a possible change. The vault appends the line, sync writes journal.db first, then brain.db, the claims step says whether a relation contradicts another, and the reply gives the status per layer." width="100%">
</picture>

### Recalling

One question, three searches (by words, by meaning, by date), one ranked list. What a person took out stays out.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/xy-claude/brain-core/main/docs/img/recall-dark.svg">
  <img src="https://raw.githubusercontent.com/xy-claude/brain-core/main/docs/img/recall-light.svg" alt="brain_recall takes a question and an optional day. It syncs the changed files, then asks a keyword search with search keys, a vector search when vectors are on, and a date search for a day named in the question; an opt-in graph search walks relations. The lists are joined by rank, an exact id comes first and a current value stands above an old one. Retired and rejected records are filtered out, an opt-in model judge reads the best 50, and the reply carries results, where each came from, a confidence and a miss flag." width="100%">
</picture>

### The session loop

Hooks and scheduled jobs carry memory from one session to the next.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/xy-claude/brain-core/main/docs/img/session-dark.svg">
  <img src="https://raw.githubusercontent.com/xy-claude/brain-core/main/docs/img/session-light.svg" alt="At session start a hook gives the brief, then brain_session start. During work the agent recalls and remembers, and a failed command brings back past fixes. Stop and PreCompact hooks capture what the user said. Session end writes the executive state and a critique. brain daily runs the journal backup, the health check, the brief, the mental models and repair proposals; brain weekly archives old sessions and drafts rules and models. When turned on, brain daily runs brain derive and brain weekly runs brain dream, and both leave proposals in the inbox. The daily brief starts the next session." width="100%">
</picture>

### Claims, evidence and time

A relation between two things becomes a claim, and each line that states it is evidence. To say whether a claim held on a given day, every piece of evidence votes.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/xy-claude/brain-core/main/docs/img/claims-dark.svg">
  <img src="https://raw.githubusercontent.com/xy-claude/brain-core/main/docs/img/claims-light.svg" alt="Vault lines (relations, decisions, record metadata and reviews) go through deterministic rules, with no model, into claims: subject, predicate, object and lifecycle. Each line that states a claim is one evidence row with its dates and when it was recorded. Evidence gives periods, from and to, undated or disputed, and on any day each row votes true, false or unknown." width="100%">
</picture>

## More

- [Install details](https://github.com/xy-claude/brain-core/blob/main/docs/INSTALL.md): every step and flag, Linux, Windows, the desktop app, other harnesses, updating, moving, common problems
- [Guide](https://github.com/xy-claude/brain-core/blob/main/docs/GUIDE.md): how it works, the first session, the agent folder, the five tools, how memory is organised, mental models, traits, the memory page
- [Does it work?](https://github.com/xy-claude/brain-core/blob/main/docs/EVALS.md): recall measured against labelled answers, with the misses
- [Architecture](https://github.com/xy-claude/brain-core/blob/main/docs/ARCHITECTURE.md), [comparison with other memory tools](https://github.com/xy-claude/brain-core/blob/main/docs/COMPARISON.md), [threat model](https://github.com/xy-claude/brain-core/blob/main/docs/THREAT_MODEL.md)
- [Contributing](https://github.com/xy-claude/brain-core/blob/main/CONTRIBUTING.md)
- License: [MIT](https://github.com/xy-claude/brain-core/blob/main/LICENSE)
