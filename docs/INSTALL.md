# Install details

Every step, every flag and the common problems. The short version is in the [README](../README.md#install).

Both lines install the same things: the agent, Hindsight (the vector store, about 2 GB), the daily and weekly jobs, Claude Code, and the connection to the Claude desktop app. No API key is needed.

| You want | macOS and Linux | Windows |
|---|---|---|
| The quick install: about a minute, no Hindsight | add `--lite` | add `-Lite` |
| Claude Code only, not the desktop app | remove `--desktop` | remove `-Desktop` |

## Before you start

| You need | Why | Check |
|---|---|---|
| macOS, Linux with systemd, or Windows 10 1809+ | the installer sets up a background service and cron (Windows: a logon entry and scheduled tasks) | `uname`, or `winver` |
| about 2 GB of disk and 10 minutes, or `--lite` (`-Lite` on Windows) | Hindsight ships an embedded Postgres and a CPU embedding model; lite skips it | |
| a Claude Code login, or an Anthropic API key, or lite | Hindsight uses an LLM to reason over memories: the key when `ANTHROPIC_API_KEY` is set, otherwise your Claude Code login | `echo $ANTHROPIC_API_KEY` |
| Claude Code | the agent runs inside it; the installer adds it if missing | `claude --version` |

Pick two names before you run the command: the agent's name (`--agent`), which becomes its folder and identity, and your own (`--user`), which is how the agent addresses you. Both can be changed later by editing `CLAUDE.md`.

## macOS, one line

<img src="img/install.svg" alt="install.sh transcript" width="820">

```bash
curl -fsSL https://raw.githubusercontent.com/xy-claude/brain-core/main/install.sh | bash -s -- --agent Atlas --user Alex --desktop
```

In a hurry, or no 2 GB to spare? Add `--lite`: vault plus SQLite full-text search, no Hindsight, installed in about a minute. Everything in the five tools works, including search keys, which is how a question in other words finds a memory. What you give up is Hindsight's weekly reflection, the one step only Hindsight runs. Search by meaning can come from local vectors instead: the `[vectors]` extra, set up as in [Does it work?](EVALS.md), on macOS and Linux for now. Mental models do not need Hindsight either: `brain models` writes them through your Claude Code login or an API key ([Mental models](GUIDE.md#mental-models)). The recall numbers in [Does it work?](EVALS.md) are measured without Hindsight on the recall path. Upgrade any time with `brain hindsight install`, then uncomment the `hindsight:` block in `brain.yaml`.

```bash
curl -fsSL https://raw.githubusercontent.com/xy-claude/brain-core/main/install.sh | bash -s -- --agent Atlas --user Alex --desktop --lite
```

What it does, in order. Re-running skips what is already there, so after a failure you fix the cause and run the same line again.

```
== 1/8 Xcode command line tools      present
== 2/8 Homebrew                      present
== 3/8 uv, gh, gitleaks, node, Claude Code
== 4/8 brain-core                    installed with uv tool
== 5/8 Agent Atlas at ~/Agents/Atlas  32 files
== 6/8 Hindsight (vector store)      service: healthy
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
| 6 | installs Hindsight as a launchd service on `127.0.0.1:8888` | first start downloads the embedding model; give it a few minutes |
| 7 | installs `brain daily` and `brain weekly` as launchd agents | |
| 8 | runs `brain doctor` on the new agent | `brain doctor ~/Agents/Atlas` repeats it any time |
| + | with `--desktop`: connects the agent to the Claude desktop app | see [Claude desktop app](#claude-desktop-app) |

## After the installer

One thing the installer cannot do for you:

```bash
claude                                  # sign in to Claude Code once
```

Hindsight needs an LLM to reason over memories, and the installer picks one that works. With `ANTHROPIC_API_KEY` in your shell it uses that key. Without it, Hindsight uses your Claude Code login, and the installer says so; that mode is for personal use only. To move to a key later:

```bash
export ANTHROPIC_API_KEY=sk-ant-...     # add it to ~/.zshrc too
brain hindsight install                 # copies the key into ~/.config/hindsight/env (mode 600) and restarts the service
```

| Flag | Meaning |
|---|---|
| `--agent NAME` | the agent's name (required) |
| `--user Alex` | how the agent addresses you |
| `--dir PATH` | where the agent lives, default `~/Agents/NAME` |
| `--provider` | `anthropic`, `openai`, or `claude-code` (your Claude Code login; personal use only). Left out: `anthropic` when `ANTHROPIC_API_KEY` is set, otherwise `claude-code`. A provider you name needs its key in the shell, or the installer stops before it changes anything |
| `--api-key-env VAR` | read the key from a variable other than `<PROVIDER>_API_KEY` |
| `--profile DIR` | a folder copied over the generic rules last, for your own doctrine |
| `--lite` | skip Hindsight: vault + SQLite only, upgrade later. An agent made lite stays lite when the line is run again |
| `--desktop` | connect the agent to the Claude desktop app (macOS; skipped on Linux, which has no build of the app) |
| `--dashboard` | the Hindsight web UI on http://localhost:9999 |
| `--ref v0.9.0` | pin a git tag instead of the PyPI release |

## Already have an agent?

```bash
brain adopt ~/Agents/Atlas --vault ~/Agents/Atlas/vault --bank atlas-brain --user Alex
```

Adds `brain/brain.yaml` (with a `brain/.gitignore` for its data and page), the `brain` MCP server, the four hooks and the memory rule to an existing Claude Code folder, then indexes its facts. CLAUDE.md, skills and the vault are left alone, and every record already in the vault becomes searchable on the first recall; omit `--bank` to run lite. A hook or a `brain` server your user settings already run in every project (no `--path`) is not added again, so it does not run twice: it is reported `kept (user level)`. The `wrote` lines list every file it wrote.

## Linux

The same one line; `--desktop` is skipped, because the desktop app has no Linux build. It needs `git` and `curl` already present. It then installs `uv` from astral.sh, installs Claude Code with npm when node is present, runs Hindsight as a `systemd --user` service, and writes the two jobs into your user crontab as tagged lines it can find and replace on re-run.

## Windows

One line in PowerShell (Windows PowerShell 5.1 or PowerShell 7), with the same flags as on macOS in PowerShell spelling: `-Lite` for `--lite`, `-Desktop` for `--desktop`. It works under the default `Restricted` execution policy; nothing has to be changed first.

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
| 5 | installs and starts Hindsight; skipped with `-Lite` | about 2 GB; runs hidden and starts again at every logon from your own registry Run key |
| + | with `-Desktop`: adds brain-core to the Claude desktop app's settings | all three places the app may read, including Microsoft Store builds |
| 6 | registers `brain daily` and `brain weekly` in Task Scheduler | tasks `brain-core.atlas.daily` and `.weekly`; they also start on battery |
| 7 | downloads and installs Claude Code | about 330 MB, checksum checked |
| end | with `-Desktop`: checks that the Claude app has loaded brain-core | if the app was open during the install, the script says how to quit it from the icon near the clock, watches for the restart, and reports what the app did |

The last lines are the verdict, one of two:

```
== Install complete: every step above finished
  memory folder     C:\Users\Alex\Agents\Atlas
  Hindsight         running (provider claude-code)
  desktop app       connected and loaded
  scheduled tasks   created
  Claude Code       installed
```

or `== Install NOT complete: N step(s) did not work`, followed by each step that failed, why, and the command to run it again. Running the whole line again is always safe: what is in place is kept, and `brain` is upgraded, unless you pinned a version yourself (then `brain update`).

Add `-Lite` to skip Hindsight: vault plus SQLite full-text search. The recall numbers in [Does it work?](EVALS.md) are measured without Hindsight on the recall path. The provider is chosen as on macOS (`-Provider`, `-ApiKeyEnv`). An agent made lite stays lite when the line is run again; it upgrades with `brain hindsight install`, then uncomment the `hindsight:` block in `brain.yaml`. Other options: `-Dir`, `-ProfileDir`, `-Ref`. Open a new terminal afterwards so `brain` is on PATH.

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

## Manual, any platform

```bash
uv tool install --python 3.12 brain-core-mcp   # Python 3.12 to 3.14; or: uv tool install git+https://github.com/xy-claude/brain-core@v0.9.0
brain init Atlas --path ~/Agents/Atlas --user Alex
brain hindsight install          # launchd, systemd --user, or a logon entry on Windows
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
| `hindsight unreachable at http://127.0.0.1:8888` | the service is still starting, or not installed | wait a minute; still down, run `brain hindsight install` |
| installer note `ANTHROPIC_API_KEY is not set in this shell` | the key was not in the shell when the service was installed | export it, then `brain hindsight install` again; it rewrites `~/.config/hindsight/env` |
| Claude Code shows no `brain` tools | it was started outside the agent folder | `cd ~/Agents/Atlas && claude`, then `/mcp` to confirm |

## Requirements

- macOS, Linux with systemd, or Windows 10 1809+ for the installer; the library and MCP run anywhere Python 3.12 does
- optional: [Hindsight](https://github.com/vectorize-io/hindsight) (MIT) as the vector store, installed for you unless `--lite` (`-Lite` on Windows). Postgres is embedded; embeddings run on CPU
- with Hindsight: an LLM key for its reasoning, or a Claude Code login for personal use

On PyPI the package is `brain-core-mcp` (the plain name collides with an unrelated project); the command is still `brain` and the import is still `brain_core`.
