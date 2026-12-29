#!/usr/bin/env bash
# SessionStart hook — suggest /tcex:up on a brand-new session when a TcEx app needs it.
#
# Wired by the tcex plugin's hooks/hooks.json. Claude Code runs this at the start of a session
# in every project where the plugin is enabled, so it does nothing unless the project is a TcEx
# app (see lib.sh). It writes nothing: per-project setup is the tcex:up skill's job (idempotent,
# and every change is shown to the user first), not a run-once hook.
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

# Suggest tcex:up only when the app needs it. SessionStart stdout is added to the session's
# context. Checked only for a brand-new session (source "startup", or unknown when jq is
# unavailable) — never on resume / clear / compact / fork. The check writes nothing, not even
# bytecode into the plugin cache.
source=""
if [ -n "$payload" ] && command -v jq >/dev/null 2>&1; then
  source="$(printf '%s' "$payload" | jq -r '.source // empty' 2>/dev/null)"
fi
case "$source" in
  ""|startup) ;;
  *) exit 0 ;;
esac

python="$project_dir/.venv/bin/python"
[ -x "$python" ] || python="python3"
reasons="$(PYTHONDONTWRITEBYTECODE=1 "$python" "$(tcex_plugin_root)/skills/up/tcex_init.py" \
  --check --app-dir "$project_dir" 2>/dev/null)" || exit 0
[ -n "$reasons" ] || exit 0

printf '%s\n' \
  'This project is a ThreatConnect TcEx app, and the tcex plugin found that it needs attention:' \
  "$reasons" \
  'Tell the user in one or two lines and suggest /tcex:up. Do not run it unless they ask. If their message is a specific task, handle the task.'

exit 0
