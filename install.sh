#!/bin/bash
# brain-core one-line installer (macOS and Linux; Windows uses install.ps1).
#
#   curl -fsSL https://raw.githubusercontent.com/xy-claude/brain-core/main/install.sh | bash -s -- --agent NAME [--user Alex] [--dir ~/Agents/NAME] [--provider anthropic|openai|claude-code] [--profile DIR] [--lite] [--dashboard] [--desktop] [--ref v0.4.0]
#
# Idempotent: re-running skips what is already in place. Every step prints what it did.
# It never asks for secrets. Three things stay yours: `claude` login, `gh auth login`, SSH keys.
set -euo pipefail

AGENT=""; USER_NAME="the user"; DIR=""; PROFILE=""; DASHBOARD=0; DESKTOP=0; LITE=0; REF=""; PROVIDER=""; KEY_ENV=""
while [ $# -gt 0 ]; do
  case "$1" in
    --agent) AGENT="$2"; shift 2;;
    --user) USER_NAME="$2"; shift 2;;
    --dir) DIR="$2"; shift 2;;
    --profile) PROFILE="$2"; shift 2;;
    --dashboard) DASHBOARD=1; shift;;
    --desktop) DESKTOP=1; shift;;
    --lite) LITE=1; shift;;
    --provider) PROVIDER="$2"; shift 2;;
    --api-key-env) KEY_ENV="$2"; shift 2;;
    --ref) REF="$2"; shift 2;;
    -h|--help) sed -n '2,8p' "$0"; exit 0;;
    *) echo "unknown option: $1" >&2; exit 2;;
  esac
done
[ -n "$AGENT" ] || { echo "usage: install.sh --agent NAME [--user Alex] [--dir PATH] [--provider anthropic|openai|claude-code] [--api-key-env VAR] [--profile DIR] [--lite] [--dashboard] [--desktop] [--ref TAG]" >&2; exit 2; }
DIR="${DIR:-$HOME/Agents/$AGENT}"
OS="$(uname -s)"
case "$OS" in Darwin|Linux) ;; *) echo "install.sh supports macOS and Linux (got $OS). Windows: install.ps1, see the README" >&2; exit 1;; esac
case "$AGENT" in *[!A-Za-z0-9_-]*|"") echo "--agent must be letters, digits, '-' or '_' only (got '$AGENT')" >&2; exit 2;; esac
# Hindsight does not start for a provider whose key is missing. So with no --provider: anthropic
# when its key is in this shell, otherwise the Claude Code login. A named provider needs its key.
if [ -z "$PROVIDER" ]; then
  KEY_VAR="${KEY_ENV:-ANTHROPIC_API_KEY}"
  if [ -n "${!KEY_VAR:-}" ]; then PROVIDER=anthropic; else PROVIDER=claude-code; KEY_ENV=""; fi
elif [ "$PROVIDER" != "claude-code" ] && [ "$LITE" = 0 ]; then
  KEY_VAR="${KEY_ENV:-$(echo "$PROVIDER" | tr a-z A-Z)_API_KEY}"
  [ -n "${!KEY_VAR:-}" ] || { echo "--provider $PROVIDER needs $KEY_VAR in this shell: export it and run this line again, or leave --provider out to use your Claude Code login" >&2; exit 2; }
fi

step() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
have() { command -v "$1" >/dev/null 2>&1; }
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
  if have claude; then echo "claude present ($(claude --version 2>/dev/null | head -1))"; else brew install --cask claude-code || npm install -g @anthropic-ai/claude-code; fi
else
  step "1/8 git, curl"
  for pkg in git curl; do have "$pkg" || { echo "$pkg is required: install it with your package manager, then re-run" >&2; exit 1; }; done; echo "present"

  step "2/8 uv"
  if have uv; then echo "present"; else curl -LsSf https://astral.sh/uv/install.sh | sh; fi

  step "3/8 node, Claude Code (gh and gitleaks optional on Linux)"
  if have node; then echo "node present"; else echo "node not found: install Node 18+ (https://nodejs.org or your package manager) for Claude Code"; fi
  if have claude; then echo "claude present"; elif have npm; then npm install -g @anthropic-ai/claude-code; else echo "skipping Claude Code (no npm)"; fi
fi

step "4/8 brain-core${REF:+ ($REF)}"
if [ -n "$REF" ]; then
  uv tool install --python 3.12 --force "git+https://github.com/xy-claude/brain-core@$REF"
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
  echo "brain $(brain version)"
else
  uv tool install --python 3.12 --refresh brain-core-mcp || uv tool install --python 3.12 "git+https://github.com/xy-claude/brain-core@main"
fi

step "5/8 Agent $AGENT at $DIR"
CFG="$DIR/brain/brain.yaml"; [ -f "$CFG" ] || CFG="$DIR/brain.yaml"  # the brain/ folder, or the old root
if [ -f "$CFG" ]; then
  echo "already initialised, leaving it"
  # an agent made lite stays lite: Hindsight would be 2 GB that its brain.yaml never uses
  if [ "$LITE" = 0 ] && ! grep -q '^  hindsight:' "$CFG"; then LITE=1; echo "this agent was made lite and stays lite"; fi
else
  ARGS=(init "$AGENT" --path "$DIR" --user "$USER_NAME"); [ -n "$PROFILE" ] && ARGS+=(--profile "$PROFILE"); [ "$LITE" = 1 ] && ARGS+=(--lite)
  brain "${ARGS[@]}"
fi

if [ "$LITE" = 1 ]; then
  step "6/8 Hindsight skipped (lite: vault + SQLite only; later: brain hindsight install, then uncomment it in brain.yaml)"
else
step "6/8 Hindsight (vector store, provider $PROVIDER)"
[ "$PROVIDER" = claude-code ] && echo "Hindsight reasons through your Claude Code login (personal use only). For an API key instead: export ANTHROPIC_API_KEY=..., then: brain hindsight install"
HS_ARGS=(hindsight install --provider "$PROVIDER"); [ -n "$KEY_ENV" ] && HS_ARGS+=(--api-key-env "$KEY_ENV"); [ "$DASHBOARD" = 1 ] && HS_ARGS+=(--dashboard)
brain "${HS_ARGS[@]}"
fi

step "7/8 Cron (brain daily 06:07, brain weekly Sun 07:13)"
brain cron install "$DIR"

step "8/8 Doctor"
brain doctor "$DIR" || true

if [ "$DESKTOP" = 1 ]; then
  step "+ Claude desktop app (--desktop)"
  if [ "$OS" = "Linux" ]; then echo "skipped: the Claude desktop app has no Linux build"
  else brain desktop "$DIR" || echo "not connected; try: brain desktop \"$DIR\" --config /path/to/claude_desktop_config.json"; fi
fi

cat <<EOF

Done. Still yours to do, once:
  claude            # sign in to Claude Code$([ "$LITE" = 0 ] && [ "$PROVIDER" = claude-code ] && echo "; Hindsight reasons through this login")
  gh auth login     # GitHub, if the agent pushes
  ssh-keygen ...    # keys for your GitHub accounts, if any

Then: cd "$DIR" && claude
EOF
