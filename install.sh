#!/bin/bash
# brain-core one-line installer (macOS and Linux; Windows uses install.ps1).
#
#   curl -fsSL https://raw.githubusercontent.com/xy-claude/brain-core/main/install.sh | bash -s -- --agent NAME [--user Alex] [--dir ~/Agents/NAME] [--vectors] [--profile DIR] [--desktop] [--for codex,cursor] [--ref v0.4.0]
#
# A plain install searches by words and by the search keys saved with each memory: about a minute.
# --vectors adds local search by meaning (large: torch and a 1.3 GB embedding model).
# --for connects the agent to other harnesses (names: npx add-mcp list-agents), and leaves Claude
# Code uninstalled unless claude-code is one of them.
# --lite, the default, still runs. --hindsight, --provider, --api-key-env and --dashboard were
# removed in 0.23.0: a line that has them still runs, and they are ignored.
# Idempotent: re-running skips what is already in place. Every step prints what it did.
# It never asks for secrets. Three things stay yours: `claude` login, `gh auth login`, SSH keys.
set -euo pipefail

AGENT=""; USER_NAME="the user"; DIR=""; PROFILE=""; DESKTOP=0; REF=""; VECTORS=0; FOR=""
while [ $# -gt 0 ]; do
  case "$1" in
    --agent) AGENT="$2"; shift 2;;
    --user) USER_NAME="$2"; shift 2;;
    --dir) DIR="$2"; shift 2;;
    --profile) PROFILE="$2"; shift 2;;
    --desktop) DESKTOP=1; shift;;
    --for) FOR="${2// /}"; shift 2;;
    --lite) shift;;  # the default: brain init gets --lite either way
    --hindsight|--dashboard) echo "$1 was removed in 0.23.0 and is ignored" >&2; shift;;
    --vectors) VECTORS=1; shift;;
    --provider|--api-key-env) echo "$1 was removed in 0.23.0 and is ignored" >&2; shift; [ $# -eq 0 ] || shift;;
    --ref) REF="$2"; shift 2;;
    -h|--help) sed -n '2,13p' "$0"; exit 0;;
    *) echo "unknown option: $1" >&2; exit 2;;
  esac
done
[ -n "$AGENT" ] || { echo "usage: install.sh --agent NAME [--user Alex] [--dir PATH] [--vectors] [--profile DIR] [--desktop] [--for codex,cursor] [--ref TAG]" >&2; exit 2; }
DIR="${DIR:-$HOME/Agents/$AGENT}"
OS="$(uname -s)"
case "$OS" in Darwin|Linux) ;; *) echo "install.sh supports macOS and Linux (got $OS). Windows: install.ps1, see the README" >&2; exit 1;; esac
case "$AGENT" in *[!A-Za-z0-9_-]*|"") echo "--agent must be letters, digits, '-' or '_' only (got '$AGENT')" >&2; exit 2;; esac

step() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
have() { command -v "$1" >/dev/null 2>&1; }
CLAUDE=1  # --for without claude-code: another harness runs this agent, so Claude Code is not installed
case ",$FOR," in ,,|*,claude-code,*) ;; *) CLAUDE=0;; esac
export PATH="$HOME/.local/bin:/opt/homebrew/bin:$PATH"

if [ "$OS" = "Darwin" ]; then
  step "1/8 Xcode command line tools (git)"
  if xcode-select -p >/dev/null 2>&1; then echo "present"; else xcode-select --install || true; echo "finish the macOS dialog, then re-run this script"; exit 1; fi

  step "2/8 Homebrew"
  if have brew; then echo "present"; else
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  fi
  [ -x /opt/homebrew/bin/brew ] && eval "$(/opt/homebrew/bin/brew shellenv)"

  step "3/8 uv, gh, gitleaks, node, Claude Code"
  for pkg in uv gh gitleaks node; do have "$pkg" && echo "$pkg present" || brew install "$pkg"; done
  if have claude; then echo "claude present ($(claude --version 2>/dev/null | head -1))"; elif [ "$CLAUDE" = 0 ]; then echo "Claude Code not installed (--for $FOR)"; else brew install --cask claude-code || npm install -g @anthropic-ai/claude-code; fi
else
  step "1/8 git, curl"
  for pkg in git curl; do have "$pkg" || { echo "$pkg is required: install it with your package manager, then re-run" >&2; exit 1; }; done; echo "present"

  step "2/8 uv"
  if have uv; then echo "present"; else curl -LsSf https://astral.sh/uv/install.sh | sh; fi

  step "3/8 node, Claude Code (gh and gitleaks optional on Linux)"
  if have node; then echo "node present"; else echo "node not found: install Node 18+ (https://nodejs.org or your package manager) for Claude Code and --for"; fi
  if have claude; then echo "claude present"; elif [ "$CLAUDE" = 0 ]; then echo "Claude Code not installed (--for $FOR)"; elif have npm; then npm install -g @anthropic-ai/claude-code; else echo "skipping Claude Code (no npm)"; fi
fi

# local vectors are the [vectors] extra; a --ref reinstall (--force) keeps it when the install has it
HAS_VECTORS=0
if uv tool list --show-extras 2>/dev/null | grep -q '^brain-core-mcp .*\[extras:[^]]*vectors'; then HAS_VECTORS=1; fi
EXTRA=""
if [ "$VECTORS" = 1 ] || { [ -n "$REF" ] && [ "$HAS_VECTORS" = 1 ]; }; then EXTRA="[vectors]"; fi
step "4/8 brain-core${REF:+ ($REF)}${EXTRA:+ with local vectors}"
if [ -n "$REF" ]; then
  uv tool install --python 3.12 --force "brain-core-mcp$EXTRA @ git+https://github.com/xy-claude/brain-core@$REF"
elif have brain; then
  # a second run updates brain-core as `brain update` does: extras, Python and a pin kept, never
  # --force, then the version and the extras' imports checked. It leaves alone a copy from git or a
  # folder, and one installed some other way. A brain older than 0.21.0 has no `brain update`:
  # uv's own upgrade, which asks PyPI's index again and keeps uv's cache (torch is not fetched again)
  if brain update --help >/dev/null 2>&1; then
    brain update --apply || echo "brain-core left as it is (the lines above say why)"
  else
    uv tool upgrade brain-core-mcp 2>/dev/null || true
  fi
  if [ "$VECTORS" = 1 ] && [ "$HAS_VECTORS" = 0 ]; then
    # adding an extra needs this install's Python, pin and --with, which only its receipt holds
    echo "--vectors: this brain-core was installed without local vectors. To add them, with your own"
    echo "Python and version (uv tool list --show-extras --show-python shows both):"
    echo "  uv tool install 'brain-core-mcp[vectors]' --python 3.12 --upgrade-package brain-core-mcp"
    VECTORS=0
  fi
  echo "brain $(brain version)"
else
  uv tool install --python 3.12 --refresh "brain-core-mcp$EXTRA" || uv tool install --python 3.12 "brain-core-mcp$EXTRA @ git+https://github.com/xy-claude/brain-core@main"
fi

step "5/8 Agent $AGENT at $DIR"
CFG="$DIR/brain/brain.yaml"; [ -f "$CFG" ] || CFG="$DIR/brain.yaml"  # the brain/ folder, or the old root
VECTORS_LINE="vectors: {model: Qwen/Qwen3-Embedding-0.6B}  # local search by meaning (install.sh --vectors)"
NEW_AGENT=0
if [ -f "$CFG" ]; then
  echo "already initialised, leaving it"
  # an existing brain.yaml is never rewritten: the agent keeps the search it was made with, and a
  # flag that asks for more says how to add it
  if [ "$VECTORS" = 1 ] && ! grep -q '^  vectors:' "$CFG"; then
    echo "local vectors for this agent: add this line under stores: in $CFG, then run brain index \"$DIR\""
    echo "  $VECTORS_LINE"
  fi
else
  # --lite is a no-op from 0.23.0; a --ref older than that writes a Hindsight store without it
  ARGS=(init "$AGENT" --path "$DIR" --user "$USER_NAME" --lite); [ -n "$PROFILE" ] && ARGS+=(--profile "$PROFILE")
  brain "${ARGS[@]}"
  NEW_AGENT=1
fi

SEARCH=0  # whether step 6 set up a search by meaning
if [ "$VECTORS" = 1 ] && [ "$NEW_AGENT" = 1 ]; then
  step "6/8 Local vectors (search by meaning)"
  CFG="$DIR/brain/brain.yaml"  # where brain init writes it
  # turned on only when the libraries import: brain.yaml must not ask for a search that is missing
  if [ -f "$CFG" ] && "$(uv tool dir)/brain-core-mcp/bin/python" -c "import sentence_transformers" 2>/dev/null; then
    awk -v line="  $VECTORS_LINE" '{ print } /^stores:$/ && !done { print line; done = 1 }' "$CFG" > "$CFG.new" && mv "$CFG.new" "$CFG"
    echo "turned on in $CFG. The first index downloads the embedding model (about 1.3 GB) and starts the embed worker:"
    brain index "$DIR" || echo "the index did not finish; run it again later: brain index \"$DIR\""
    SEARCH=1
  else
    echo "not turned on: the vector libraries do not import. Check: uv tool list --show-extras"
  fi
fi
if [ "$SEARCH" = 0 ]; then step "6/8 Search by words and search keys (by meaning: --vectors for local vectors)"; fi

step "7/8 Cron (brain daily 06:07, brain weekly Sun 07:13)"
brain cron install "$DIR"

step "8/8 Doctor"
brain doctor "$DIR" || true

if [ "$DESKTOP" = 1 ]; then
  step "+ Claude desktop app (--desktop)"
  if [ "$OS" = "Linux" ]; then echo "skipped: the Claude desktop app has no Linux build"
  else brain desktop "$DIR" || echo "not connected; try: brain desktop \"$DIR\" --config /path/to/claude_desktop_config.json"; fi
fi

if [ -n "$FOR" ]; then
  step "+ Other harnesses (--for $FOR)"
  RAW="https://raw.githubusercontent.com/xy-claude/brain-core/main/src/brain_core/templates/agent/AGENTS.md"
  BRAIN="$(command -v brain)"
  cd "$DIR"  # add-mcp writes a project's config into the working folder
  DIR="$PWD"
  # AGENTS.md is what these harnesses read in place of CLAUDE.md. brain-core up to 0.23.10 has none
  if [ -f AGENTS.md ]; then
    grep -q brain_session AGENTS.md || echo "AGENTS.md is yours and says nothing about the memory. Add these lines to it: $RAW"
  elif text="$(curl -fsSL "$RAW")"; then
    text=${text//\$name/"$AGENT"}; text=${text//\$user/"$USER_NAME"}
    printf '%s\n' "$text" > AGENTS.md; echo "wrote AGENTS.md"
  else echo "AGENTS.md was not written (no answer from GitHub). Without it the agent does not use its memory by itself: run this line again"; fi
  FAILED=""; OK=""
  for h in ${FOR//,/ }; do
    case "$h" in
      claude-code|qwen|qwen-code) echo "$h: connected through .mcp.json"; OK="$OK $h"; continue;;
      claude-desktop) if brain desktop "$DIR"; then OK="$OK $h"; else FAILED="$FAILED $h"; fi; continue;;
      gemini|gemini-cli) [ -f GEMINI.md ] || echo '@./AGENTS.md' > GEMINI.md;;  # it reads no AGENTS.md
    esac
    # these have one config for the whole user: an entry already there may serve another agent
    # or every project, and add-mcp would replace it without a word
    SCOPE=""
    case "$h" in antigravity|cline|cline-vscode|cline-cli|fx|goose|hermes|hermes-agent|openclaw|windsurf|codeium|cascade) SCOPE="-g";; esac
    # pinned: a version of add-mcp that was read and tried. </dev/null: this script is bash's stdin
    # shellcheck disable=SC2086
    HELD="$(npx -y add-mcp@2.8.0 list $SCOPE -a "$h" </dev/null 2>/dev/null | sed $'s/\x1b\\[[0-9;]*m//g' | sed -n 's/^ *- brain (\(.*\))$/\1/p')" || true
    # shellcheck disable=SC2086
    # `brain serve .` in a file of this folder is brain init's own .mcp.json, which some of them read
    if [ "$HELD" = "$BRAIN serve $DIR" ] || [ "$SCOPE$HELD" = "brain serve ." ]; then echo "$h: already connected"; OK="$OK $h"
    elif [ -n "$HELD" ]; then echo "$h: left alone, it already has a brain server: $HELD"
    elif out="$(npx -y add-mcp@2.8.0 "$BRAIN" --args serve --args "$DIR" -n brain -y $SCOPE -a "$h" </dev/null 2>&1)"; then
      echo "$h: connected"; OK="$OK $h"
    else printf '%s\n' "$out" | tail -12; FAILED="$FAILED $h"; fi
  done
  [ -z "$FAILED" ] || echo "NOT connected:$FAILED (needs Node 18+; the names are in: npx add-mcp list-agents)"
fi

if [ "$CLAUDE" = 0 ]; then
  [ -n "$OK" ] || { printf '\nThe agent is ready, but no harness was connected: see the lines above.\n'; exit 1; }
  printf '\nDone. Open %s in:%s. Say hello: the agent starts with brain_session.\nRestart it if it was open, and say yes when it asks to trust the folder or the brain server.\n' "$DIR" "$OK"
  exit 0
fi

cat <<EOF

Done. Still yours to do, once:
  claude            # sign in to Claude Code
  gh auth login     # GitHub, if the agent pushes
  ssh-keygen ...    # keys for your GitHub accounts, if any

Then: cd "$DIR" && claude
EOF
