#!/usr/bin/env bash
# One-command setup for project2paper (macOS, Linux, or Windows via WSL).
#
#   ./setup.sh                  create .venv, install everything, run the test suite and `project2paper doctor`
#   ./setup.sh --live           also make one tiny real agent call through your connected provider
#   ./setup.sh --install-skill  also install the original Paper2Agent skill into ~/.claude/skills/paper2agent
#                               (lets you run it directly inside Claude Code as /paper2agent)
#   ./setup.sh --no-tests       skip the test suite
set -euo pipefail
cd "$(dirname "$0")"

LIVE=0; SKILL=0; TESTS=1
for a in "$@"; do
  case "$a" in
    --live) LIVE=1 ;;
    --install-skill) SKILL=1 ;;
    --no-tests) TESTS=0 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "unknown option: $a (see ./setup.sh --help)"; exit 2 ;;
  esac
done

PY=""
for c in ${PYTHON:-} python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PY="$(command -v "$c")"; break
  fi
done
if [ -z "$PY" ]; then echo "Python 3.10+ is required: https://www.python.org/downloads/"; exit 1; fi
command -v git >/dev/null 2>&1 || { echo "git is required: https://git-scm.com/downloads"; exit 1; }
echo "==> Python: $PY ($("$PY" --version 2>&1))"

if [ ! -x .venv/bin/python ]; then
  echo "==> creating .venv"
  "$PY" -m venv .venv
fi
echo "==> installing project2paper + Claude Agent SDK + uv + test tools"
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -e ".[dev]"
# pin every package to uv.lock now; otherwise the first `uv run` re-syncs .venv in the middle of a run
echo "==> pinning packages to the versions in uv.lock"
.venv/bin/uv sync --all-extras --inexact --quiet

if [ ! -f .env ]; then cp .env.example .env; echo "==> created .env (optional: keys can live there instead of project2paper login)"; fi

if [ "$SKILL" = 1 ]; then
  dest="$HOME/.claude/skills/paper2agent"
  echo "==> installing the upstream Paper2Agent skill into $dest"
  mkdir -p "$dest"
  cp presets/paper2agent-SKILL.md "$dest/SKILL.md"
  cp -R presets/paper2mcp presets/paper2skill presets/paper2agent-paper "$dest/"
fi

if [ "$TESTS" = 1 ]; then
  echo "==> running the test suite (no API calls)"
  .venv/bin/python -m pytest -q
  echo "==> running the upstream Paper2Skill self-test"
  PATH="$PWD/.venv/bin:$PATH" uv run -q presets/paper2skill/scripts/test_paper_bundle.py 2>&1 | tail -3
fi

echo "==> doctor"
if [ "$LIVE" = 1 ]; then .venv/bin/project2paper doctor --live || true; else .venv/bin/project2paper doctor || true; fi

cat <<'MSG'

Setup complete. Next:

  source .venv/bin/activate
  project2paper login                      # connect a model: OpenRouter account, an API key, or Claude Code
  project2paper doctor --live              # one tiny real call to confirm it works
  project2paper run smoke -p runs/smoke    # two real agents, a few cents

Write a paper about a project:

  project2paper run -p runs/my-paper --set project=/path/to/project \
      --set notes="what the contribution is" --max-usd 15

Keep the model, limits and inputs in a settings file instead of flags:

  project2paper config init && project2paper config show

Try it on the bundled sample first (no web search needed):

  project2paper run -p runs/sample --set project=examples/sample-project \
      --set bib=examples/sample-project/refs.bib --set lit_search=off --max-usd 5

MSG
