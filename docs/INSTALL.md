# Install details

Every step, every flag and the common problems. The short version is in the [README](../README.md#install).

Both lines install the same things, in about a minute: the `brain` command, the agent, the daily and weekly jobs, Claude Code, and the connection to the Claude desktop app. No API key is needed. The agent searches by words and by the search keys saved with each memory; search by meaning is one flag more.

| You want | macOS and Linux | Windows |
|---|---|---|
| Local search by meaning (large: torch and a 1.3 GB model) | add `--vectors` | not yet |
| Claude Code only, not the desktop app | remove `--desktop` | remove `-Desktop` |
| [Another harness](#other-harnesses): Codex, Cursor, Antigravity and more | add `--for codex,cursor` | add `-For codex,cursor` |

## Before you start

| You need | Why | Check |
|---|---|---|
| macOS, Linux, or Windows 10 1809+ | the installer sets up the daily and weekly jobs (Windows: scheduled tasks) | `uname`, or `winver` |
| a minute; more disk and time with `--vectors` | local vectors bring torch and a 1.3 GB model | |
| Claude Code | the agent runs inside it; the installer adds it if missing, unless `--for` names other harnesses only | `claude --version` |
| Node 18+, for `--for` | it runs `add-mcp`, which writes each harness's setting. On macOS the installer adds Node | `node --version` |

Pick two names before you run the command: the agent's name (`--agent`), which becomes its folder and identity, and your own (`--user`), which is how the agent addresses you. Both can be changed later by editing `CLAUDE.md`.

## macOS, one line

<img src="img/install.svg" alt="install.sh transcript" width="820">

```bash
curl -fsSL https://raw.githubusercontent.com/xy-claude/brain-core/main/install.sh | bash -s -- --agent Atlas --user Alex --desktop
```

That line is vault plus SQLite full-text search, installed in about a minute. Everything in the five tools works, including search keys, which is how a question in other words finds a memory. The keyword numbers in [Does it work?](EVALS.md) are measured this way; the ones with vectors, a model judge or raw transcripts are not. Mental models need nothing more: `brain models` writes them through your Claude Code login or an API key ([Mental models](GUIDE.md#mental-models)).

For search by meaning, add `--vectors`: brain-core is installed with the `[vectors]` extra (torch), a new agent's `brain.yaml` gets a `vectors:` line, and the first index downloads a 1.3 GB embedding model. It runs on macOS and Linux for now, and indexing on a CPU alone is slow ([Does it work?](EVALS.md)). `--lite`, the old way to ask for the plain install, still runs.

```bash
curl -fsSL https://raw.githubusercontent.com/xy-claude/brain-core/main/install.sh | bash -s -- --agent Atlas --user Alex --desktop --vectors
```

The installer never rewrites the `brain.yaml` of an agent that already exists. Run with `--vectors` on it, the line prints what to add instead: a `vectors:` line.

What it does, in order. Re-running skips what is already there, so after a failure you fix the cause and run the same line again.

```
== 1/8 Xcode command line tools      present
== 2/8 Homebrew                      present
== 3/8 uv, gh, gitleaks, node, Claude Code
== 4/8 brain-core                    installed with uv tool
== 5/8 Agent Atlas at ~/Agents/Atlas  33 files
== 6/8 Search                        by words and search keys
== 7/8 Cron                          daily 06:07, weekly Sun 07:13
== 8/8 Doctor                        Brain: OK
```

| Step | What happens | If it stops here |
|---|---|---|
| 1 | checks for `git` via the Xcode command line tools | macOS opens an install dialog; finish it, then re-run |
| 2 | installs Homebrew if missing | Homebrew asks for your password itself |
| 3 | installs `uv`, `gh`, `gitleaks`, `node` and Claude Code with Homebrew | anything already present is left alone |
| 4 | installs the `brain` command from PyPI with `uv tool` | `--ref v0.9.0` pins a git tag instead. Run again, it updates `brain` with `brain update --apply` (a `brain` older than 0.21.0: `uv tool upgrade`) |
| 5 | runs `brain init` and writes the agent folder | an existing `brain.yaml` is never overwritten |
| 6 | search by meaning, when asked: `--vectors` turns on local vectors for a new agent and runs the first index | the first index downloads a model; give it a few minutes |
| 7 | installs `brain daily` and `brain weekly` as launchd agents | |
| 8 | runs `brain doctor` on the new agent | `brain doctor ~/Agents/Atlas` repeats it any time |
| + | with `--desktop`: connects the agent to the Claude desktop app | see [Claude desktop app](#claude-desktop-app) |
| + | with `--for`: connects the agent to other harnesses | see [Other harnesses](#other-harnesses) |

## After the installer

One thing the installer cannot do for you:

```bash
claude                                  # sign in to Claude Code once
```

| Flag | Meaning |
|---|---|
| `--agent NAME` | the agent's name (required) |
| `--user Alex` | how the agent addresses you |
| `--dir PATH` | where the agent lives, default `~/Agents/NAME` |
| `--vectors` | local search by meaning: brain-core with the `[vectors]` extra, turned on for a new agent, which is then indexed (macOS and Linux). For an install or an agent that exists, it prints what to add |
| `--profile DIR` | a folder copied over the generic rules last, for your own doctrine |
| `--lite` | the plain install, now the default; kept so older lines still run |
| `--desktop` | connect the agent to the Claude desktop app (macOS; skipped on Linux, which has no build of the app) |
| `--for codex,cursor` | connect the agent to [other harnesses](#other-harnesses); Claude Code is then installed only when `claude-code` is in the list |
| `--hindsight`, `--provider`, `--api-key-env`, `--dashboard` | removed in 0.23.0 with Hindsight support: still accepted so older lines run, and ignored with a one-line note |
| `--ref v0.9.0` | pin a git tag instead of the PyPI release |

## Already have an agent?

```bash
brain adopt ~/Agents/Atlas --vault ~/Agents/Atlas/vault --user Alex
```

Adds `brain/brain.yaml` (with a `brain/.gitignore` for its data and page), the `brain` MCP server, the four hooks and the memory rule to an existing Claude Code folder, then indexes its facts. CLAUDE.md, skills and the vault are left alone, and every record already in the vault becomes searchable on the first recall. A hook or a `brain` server your user settings already run in every project (no `--path`) is not added again, so it does not run twice: it is reported `kept (user level)`. The `wrote` lines list every file it wrote.

## Linux

The same one line; `--desktop` is skipped, because the desktop app has no Linux build. It needs `git` and `curl` already present. It then installs `uv` from astral.sh, installs Claude Code with npm when node is present, and writes the two jobs into your user crontab as tagged lines it can find and replace on re-run.

## Windows

One line in PowerShell (Windows PowerShell 5.1 or PowerShell 7), with the same flags as on macOS in PowerShell spelling: `-Desktop` for `--desktop`, `-For codex,cursor` for `--for codex,cursor`. It works under the default `Restricted` execution policy; nothing has to be changed first.

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/xy-claude/brain-core/main/install.ps1))) -Agent Atlas -User Alex -Desktop
```

Every step says what it is doing while it does it: downloads count their megabytes, longer steps print "still working" every 15 seconds, and nothing waits without a time limit.

| Step | What it does | Good to know |
|---|---|---|
| 1 | checks for Git for Windows; installs it with winget when missing | Claude Code runs its hooks in Git Bash. No winget, or a declined install, is reported and the install goes on |
| 2 | downloads `uv` from its GitHub release and unpacks it to `~\.local\bin` | about 15 MB |
| 3 | installs the `brain` command on Python 3.12 with `uv tool` | uv fetches Python itself. Running the line again upgrades `brain`, unless you pinned a version yourself: then `brain update` |
| 4 | runs `brain init` and writes the agent folder (`~\Agents\Atlas`) | an existing `brain.yaml` is never overwritten |
| 5 | search by words and search keys | nothing to install: local vectors do not run on Windows yet |
| + | with `-Desktop`: adds brain-core to the Claude desktop app's settings | all three places the app may read, including Microsoft Store builds |
| 6 | registers `brain daily` and `brain weekly` in Task Scheduler | tasks `brain-core.atlas.daily` and `.weekly`; they also start on battery |
| + | with `-For`: connects the agent to [other harnesses](#other-harnesses) | needs Node 18+: `winget install OpenJS.NodeJS.LTS` |
| 7 | downloads and installs Claude Code | about 330 MB, checksum checked. Skipped when `-For` names other harnesses only |
| end | with `-Desktop`: checks that the Claude app has loaded brain-core | if the app was open during the install, the script says how to quit it from the icon near the clock, watches for the restart, and reports what the app did |

The last lines are the verdict, one of two:

```
== Install complete: every step above finished
  memory folder     C:\Users\Alex\Agents\Atlas
  desktop app       connected and loaded
  scheduled tasks   created
  Claude Code       installed
```

or `== Install NOT complete: N step(s) did not work`, followed by each step that failed, why, and the command to run it again. Running the whole line again is always safe: what is in place is kept, and `brain` is upgraded, unless you pinned a version yourself (then `brain update`).

The plain line is vault plus SQLite full-text search. The keyword numbers in [Does it work?](EVALS.md) are measured this way; the ones with vectors, a model judge or raw transcripts are not. Local vectors do not run on Windows yet: `-Vectors` says so and changes nothing. `-Lite` still runs, and `-Hindsight`, `-Provider`, `-ApiKeyEnv` and `-Dashboard` are ignored with a one-line note (Hindsight support was removed in 0.23.0). Other options: `-Dir`, `-ProfileDir`, `-Ref`. Open a new terminal afterwards so `brain` is on PATH.

## Claude desktop app

The agent's memory also works in the Claude desktop app's chat, on macOS and Windows. The install lines above carry `--desktop` (macOS) and `-Desktop` (Windows) for this. To connect an agent you already have:

```bash
brain desktop ~/Agents/Atlas
```

It adds one `brain` server to the app's `claude_desktop_config.json`, keeps everything else in that file, and leaves a `.bak` copy the first time it changes one. Then quit the app fully and reopen it; closing the window is not enough. On Windows the installer watches for that restart and tells you whether the app has loaded brain-core. On Windows a Microsoft Store install keeps its settings in a package folder, and that one is written too when it exists. If the file is somewhere else, open it from the app (Settings, Developer, Edit Config) and pass it with `--config`.

| | Claude Code | Claude desktop app |
|---|---|---|
| The five tools, on the same vault and database | yes | yes |
| Brief at session start, capture at the end (hooks) | yes | no: say "start a brain session" and "close the session" |
| The rules in `CLAUDE.md` and `.claude/rules/` | loaded every session | not loaded; put what you need in a project's instructions |

The desktop app has a memory of its own, kept on Anthropic's servers. The two do not conflict, but a fact can end up in both. For one source of truth, work in a desktop project with "Use account memory" turned off and tell it in the project instructions to use `brain_recall` and `brain_remember`.

## Other harnesses

`--for` (Windows: `-For`) connects the agent to coding agents other than Claude Code. The [README](../README.md#works-with) says which were run and which were only set up. You can run the install line with it at any time: an agent that exists is kept. Add `--dir` when its folder is not `~/Agents/NAME`, or you get a second, empty agent.

```bash
curl -fsSL https://raw.githubusercontent.com/xy-claude/brain-core/main/install.sh | bash -s -- --agent Atlas --user Alex --for codex,cursor
```

What it does:

1. Writes `AGENTS.md` in the agent's folder: about 390 tokens of rules that tell the harness to open and close a session, recall before it answers, and save as it goes. An `AGENTS.md` of your own is left as it is, and the installer says where to find the lines to add. Claude Code reads `CLAUDE.md` and leaves `AGENTS.md` alone.
2. Adds one MCP server, `brain`, to each harness's setting with [`add-mcp`](https://github.com/neon-solutions/add-mcp) (Neon, Apache-2.0), at a fixed version. A `brain` server that is already there is never replaced: the installer says "left alone" and what it points to.
3. Says which harnesses are connected and which are not.

Then open the agent's folder in the harness. The rules are there, and so is the setting, except where the table gives a path that starts with `~`.

| Harness | Name | Setting | It may ask you to |
|---|---|---|---|
| Codex | `codex` | `.codex/config.toml` | trust the folder, and approve a brain tool |
| Cursor | `cursor` | `.cursor/mcp.json` | turn `brain` on in its MCP settings |
| VS Code with GitHub Copilot | `vscode` | `.vscode/mcp.json` | trust and start the server |
| GitHub Copilot CLI | `github-copilot-cli` | `.mcp.json`, already there | trust the folder |
| Qwen Code | `qwen-code` | `.mcp.json`, already there | run `qwen mcp approve brain` |
| Gemini CLI | `gemini-cli` | `.gemini/settings.json`, and a `GEMINI.md` that loads `AGENTS.md` | trust the folder |
| OpenCode | `opencode` | `opencode.jsonc` | |
| Kilo Code | `kilo-code` | `kilo.json` | |
| Factory Droid | `factory-droid` | `.factory/mcp.json` | |
| Kimi Code | `kimi-code` | `.kimi-code/mcp.json` | trust the folder |
| Mastra Code | `mastracode` | `.mastracode/mcp.json` | |
| Pi | `pi` | `.pi/mcp.json` | trust the project |
| Zed | `zed` | `.zed/settings.json` | trust the project |
| Kiro CLI | `kiro-cli` | `.kiro/settings/mcp.json` | |
| Junie | `junie` | `.junie/mcp/mcp.json` | |
| Amp | `amp` | `.amp/settings.json` | add the folder to `amp.mcpTrustedWorkspaces` in `~/.config/amp/settings.json` |
| Devin | `devin` | `.devin/mcp_config.json` | |
| Grok Build | `grok-build` | `.grok/config.toml` | |
| Antigravity: app, IDE and CLI | `antigravity` | `~/.gemini/config/mcp_config.json` | |
| Windsurf | `windsurf` | `~/.codeium/windsurf/mcp_config.json` | |
| Goose | `goose` | `~/.config/goose/config.yaml` | |
| OpenClaw | `openclaw` | `~/.openclaw/openclaw.json` | |
| Cline for VS Code | `cline` | the extension's own settings, for your whole user account | |
| Cline CLI | `cline-cli` | `~/.cline/data/settings/cline_mcp_settings.json` | trust the folder |
| Hermes Agent | `hermes` | `~/.hermes/config.yaml` | run `/reload-mcp` in an open session |
| fx | `fx` | `~/.fx/mcp.json` | run `/mcp reload` in an open session |

A setting that starts with `~` (and the Cline extension's) is one for your whole user account. That app has the same `brain` in every folder, so it holds one agent at a time. To give it to another agent, remove the entry, then run the install line for the new agent:

```bash
npx add-mcp remove brain -g -a antigravity
```

| | Claude Code | Other harnesses |
|---|---|---|
| The five tools, on the same vault and database | yes | yes |
| Brief at the start, capture at the end, past fixes when a command fails (hooks) | yes | no: only what the agent does through the tools |
| Past conversations searchable (`scope='transcript'`) | yes | no |
| Rules | `CLAUDE.md` and `.claude/rules/`, loaded every session | `AGENTS.md`, which points to the rule files. If your harness does not read it, start with "call brain_session start" and finish with "close the session" |
| Skills, and the hook that blocks dangerous commands | yes | no |
| Daily and weekly jobs | yes | yes, they belong to the agent |

Several harnesses can use the same agent and share its memory.

### Any other harness

A program that can start a local (stdio) MCP server can use the agent. Most take this form, with your own paths in it (`which brain` prints the first one, `where.exe brain` on Windows):

```json
{
  "mcpServers": {
    "brain": {
      "command": "/Users/alex/.local/bin/brain",
      "args": ["serve", "/Users/alex/Agents/Atlas"]
    }
  }
}
```

Crush takes `mcp` and a type, in `crush.json` in the agent's folder:

```json
{
  "mcp": {
    "brain": {
      "type": "stdio",
      "command": "/Users/alex/.local/bin/brain",
      "args": ["serve", "/Users/alex/Agents/Atlas"]
    }
  }
}
```

Add the rules too: save [AGENTS.md](../src/brain_core/templates/agent/AGENTS.md) in the agent's folder and put the agent's name and yours in place of `$name` and `$user`. An app that only takes a server's web address cannot use brain-core, which runs on your computer and has none.

## Manual, any platform

```bash
uv tool install --python 3.12 brain-core-mcp   # Python 3.12 to 3.14; or: uv tool install git+https://github.com/xy-claude/brain-core@v0.9.0
brain init Atlas --path ~/Agents/Atlas --user Alex
brain cron install ~/Agents/Atlas    # launchd, crontab or Task Scheduler
brain desktop ~/Agents/Atlas         # optional: the Claude desktop app, macOS and Windows
brain doctor ~/Agents/Atlas
```

## Updating

Nothing updates by itself: the copy you installed stays as it is until you change it. brain-core tells you when there is something newer. `brain daily` asks PyPI once a day, and when a newer version exists the daily brief, `brain doctor`, `brain_status` and `brain_session('start')` say so in one line; the agent template's session-start rule has Claude pass it on to you:

```
update     brain-core 0.4.25 is available (this is 0.4.23). Update: `brain update` shows the command, `brain update --apply` runs it.
```

`brain update` asks PyPI for the newest release and prints the `uv` command that installs it the way yours was installed: the same extras (`[vectors]`), anything installed with it, the same Python, and a version you pinned moved to the new one. `--apply` runs it, then checks that `brain version` gives the new version and that each extra's modules import (torch for `[vectors]`), and stops the embed worker so the next one starts on the new code. When any of that fails it says so, exits 1 and prints the one command that puts the previous version back. It refuses while another install of brain-core runs, and while the new version is on PyPI but not yet in the package index uv installs from (its copies lag a new release by some minutes; run it again a little later), and it changes nothing for a copy installed from git or a folder: it says how to move that one. Restart Claude Code and the Claude desktop app afterwards: every open session runs its own `brain serve`, which keeps the copy it started with (`brain update` lists them). Your agent folder is not touched.

A `brain` too old to have `brain update` takes this line instead (`uv tool list --show-extras --show-python` shows your extras and Python; leave out `[vectors]` if you have none):

```
uv tool install 'brain-core-mcp[vectors]==0.4.25' --python 3.12 --upgrade-package brain-core-mcp --refresh-package brain-core-mcp
```

Never add `--force`: it installs the package without the extras it had, and recall falls back to keywords. `uv tool upgrade` leaves a pinned version where it is. `--refresh-package` (which `--upgrade-package` implies) has uv ask PyPI's index again instead of trusting its own copy. A release a few minutes old can still be missing from PyPI's index for some minutes more: when uv answers "no version of brain-core-mcp[vectors]==…", run the line again a little later. The daily request sends nothing about you or your memory; it only reads the version number. To stop it, set `update_check: false` under `cron:` in `brain.yaml`.

An update replaces the program, not the files in your agent folder. When a release changes a rule, a hook or a setting in the template, the changelog says what to copy.

## After updating to 0.23.0

0.23.0 removed Hindsight support. brain-core no longer writes to Hindsight, asks it on recall, backs it up, or installs and manages its service. Everything brain-core saved went to the vault first, so the vault still holds it all.

- Your `brain.yaml` keeps loading. `stores.hindsight`, `session.queue`, `session.mental_models` and the old Hindsight backup keys are ignored, and `brain doctor` names each one as safe to delete.
- If you used `--hindsight` for search by meaning, use `--vectors` instead (macOS and Linux). Run the install line again with `--vectors`: for an agent that exists it prints what to add ([flags](#after-the-installer)).
- A Hindsight server you installed earlier keeps running until you remove it. brain-core no longer manages it.
- Mental models kept in Hindsight are no longer loaded at session start. For new ones, add a `models:` block to `brain.yaml`; `brain models` then writes them into `vault/models/` ([Mental models](GUIDE.md#mental-models)).
- `knowledge/_reflections.md` is no longer written. One that exists stays where it is and is still read.

## Moving to the brain folder

`brain init` puts the memory in one visible folder, `brain/`: brain.yaml, the vault, the data and `memory-graph.html`, so opening that folder shows the memory and its page. A project made before keeps `brain.yaml` at its root and its data where brain.yaml says (often a hidden `.brain/`); it works as it is, and `brain doctor` says `old layout: run "brain move" …` once per run.

```bash
brain move ~/Agents/Atlas            # prints what would move and the brain.yaml lines that change; changes nothing
brain move ~/Agents/Atlas --apply    # moves
```

It moves `brain.yaml`, `traits.yaml` and `memory-graph.html` (from the data folder, where the old layout keeps it) into `brain/`, and every file of `.brain/` with them (`.brain/data` becomes `brain/data`). It rewrites only the paths in brain.yaml, as text, so your comments stay: `./.brain/data` becomes `./data`, a project file such as `CLAUDE.md` becomes `../CLAUDE.md`, and `~` or absolute paths stay as they are. What git ignored before stays ignored, through `brain/.gitignore`. Then it proves that every path in the new brain.yaml reaches the same files as before; if one does not, it moves everything back and says which. Quit Claude Code in the project first: it refuses while anything holds `brain.db` open (a `brain.db-wal` beside it; when nothing runs, `brain doctor` once closes it cleanly), while a session is open, when `brain/` already holds files, and when brain.yaml uses YAML it cannot rewrite faithfully (an anchor or a block scalar on a path). `brain init --force` refuses an agent whose memory is not in `brain/vault` and `brain/data`. Hooks, `brain serve`, a path that still names the old `brain.yaml`, and the cron jobs find `brain/brain.yaml` by themselves; a path you wrote elsewhere to the old place (another agent's `session.peers`, a script) is yours to change.

## Unattended runs

A scheduled job that runs `claude -p` in a project (a nightly report, a batch job) goes through the same hooks as you do: it gets the brief, its prompt lands in the day's session file, and its failed commands search past sessions. To keep the hooks out of such a run, set `BRAIN_HOOKS=off` in the job's own script, before the `claude` call:

```bash
export BRAIN_HOOKS=off  # the memory hooks skip this run
claude -p "$PROMPT"
```

`brain brief --hook`, `brain capture` (as a hook, reading stdin) and `brain recall --hook` then exit at once: they print nothing, write nothing and open no database. Any other value, or none, keeps them as they are. Set it in the job, not in your shell profile, so your own sessions keep full memory. Commands you run yourself (`brain recall "…"`, `brain graph view`, `brain capture --transcript FILE`) ignore it. The switch covers the hooks only: the `brain` MCP tools stay available to the run, and the memory rule asks an agent to open and close a session with `brain_session`, which writes. For a run that must leave memory untouched, its prompt also says not to call the `brain` tools.

## Check it worked

```bash
brain doctor ~/Agents/Atlas
```

It prints the agent name, the config path, one line per store, the knowledge lint, the always-loaded context in tokens, the last session start and close, pending decisions, recall misses, and ends with `Brain: OK` (or `Brain: ATTENTION` with the store that failed). The same report is `brain_status()` inside a session. The common problems:

| Symptom | Cause | Fix |
|---|---|---|
| `brain: command not found` | the `uv tool` bin folder is not on your PATH | `uv tool update-shell`, then open a new terminal |
| `ERROR: no brain.yaml at ...` | wrong path | pass the agent folder, or the `brain.yaml` inside it |
| Another harness shows no `brain` tools | the folder or the server is not trusted yet, or another folder is open | open the agent's folder, say yes to the trust question, restart the harness |
| Claude Code shows no `brain` tools | it was started outside the agent folder | `cd ~/Agents/Atlas && claude`, then `/mcp` to confirm |

## Requirements

- macOS, Linux, or Windows 10 1809+ for the installer; the library and MCP run anywhere Python 3.12 does
- optional: local vectors, `brain-core-mcp[vectors]` (sentence-transformers and torch), installed with `--vectors` on macOS and Linux

On PyPI the package is `brain-core-mcp` (the plain name collides with an unrelated project); the command is still `brain` and the import is still `brain_core`.
