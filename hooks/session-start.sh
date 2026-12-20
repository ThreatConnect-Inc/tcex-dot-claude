#!/usr/bin/env bash
# SessionStart hook — run one-time, per-project setup exactly once, and ask for the startup
# wizard on a brand-new session (see the nudge at the bottom).
#
# Wired by the tcex plugin's hooks/hooks.json. Claude Code runs this at the start of a session
# in every project where the plugin is enabled, so it does nothing unless the project is a TcEx
# app (see lib.sh). In a TcEx app, the first run performs the one-time setup and drops a marker
# file in the app's own .claude/ directory (<app>/.claude/.initialized); every later session
# sees the marker and does nothing. Safe to run every session.
#
# The marker is project-side state, not part of the plugin, and must NOT be committed — add
# `.claude/.initialized` to the app's .gitignore so each clone runs its own one-time setup.
#
# Input: hook JSON on stdin (used only for the `.cwd` fallback; jq is optional). Fail-open: this
# hook always exits 0.

set -u

# Shared helpers (project-root resolution + the TcEx-app guard). Fail open if unavailable.
# shellcheck source=hooks/lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh" 2>/dev/null || exit 0

# Read the payload only when stdin is not a terminal (a manual run must not block).
payload=""
[ -t 0 ] || payload="$(cat 2>/dev/null)"

# Resolve the project root: $CLAUDE_PROJECT_DIR, else the payload cwd, else $PWD.
project_dir="$(tcex_project_dir "$payload")"
tcex_is_app "$project_dir" || exit 0

marker="${project_dir}/.claude/.initialized"

if [ ! -f "$marker" ]; then
  # --- one-time setup goes here -------------------------------------------------
  # (add commands to run once per checkout)
  # ------------------------------------------------------------------------------
  mkdir -p "${project_dir}/.claude" 2>/dev/null && touch "$marker" 2>/dev/null
fi

# Startup-wizard nudge. A plugin agent's `initialPrompt` does not fire, even when the agent is
# the session default, so the wizard is requested here instead: SessionStart stdout is added to
# the session's context. Emitted only for a brand-new session (source "startup", or unknown when
# jq is unavailable) — never on resume / clear / compact / fork.
source=""
if [ -n "$payload" ] && command -v jq >/dev/null 2>&1; then
  source="$(printf '%s' "$payload" | jq -r '.source // empty' 2>/dev/null)"
fi
case "$source" in
  ""|startup)
    printf '%s\n' \
      'This project is a ThreatConnect TcEx app and the tcex plugin is active. Unless the first message of this session is already a specific task or question, begin by invoking the `tcex:start` skill (the startup wizard). When the first message is a specific request, skip the wizard and handle the request; the wizard can be run at any time with /tcex:start.'
    ;;
esac

exit 0
