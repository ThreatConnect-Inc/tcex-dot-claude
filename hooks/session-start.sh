#!/usr/bin/env bash
# SessionStart hook — run one-time, per-project setup exactly once.
#
# Claude Code runs this at the start of a session. On the first run it performs the one-time
# setup and drops a marker file (.claude/.initialized); on every subsequent session it sees
# the marker and does nothing. Safe to run every session.
#
# The marker is intentionally NOT committed — add `.claude/.initialized` to .gitignore so each
# clone runs its own one-time setup.

set -u

# Resolve the project root: prefer the value Claude Code provides, else the script's repo.
project_dir="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
marker="${project_dir}/.claude/.initialized"

if [ ! -f "$marker" ]; then
  # --- one-time setup goes here -------------------------------------------------
  # (add commands to run once per checkout)
  # ------------------------------------------------------------------------------
  touch "$marker"
fi

exit 0
