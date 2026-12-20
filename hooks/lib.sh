#!/usr/bin/env bash
# Shared helpers for the tcex plugin hooks. Sourced, never executed.
#
# The plugin's hooks fire in EVERY project where the plugin is enabled (a user-scope install
# enables it everywhere), so each hook must do nothing unless the session's project is a TcEx
# app. Each hook sources this file, resolves the project root with `tcex_project_dir`, and exits
# 0 straight away when `tcex_is_app` says the project is not a TcEx app.
#
# Everything here is fail-open and POSIX-bash portable (macOS + Linux): no helper ever exits or
# returns an error that would abort the calling hook.

# Print the project root: $CLAUDE_PROJECT_DIR, else the payload's `.cwd`, else $PWD.
# $1 is the hook's JSON payload (may be empty). jq is optional here; without it the payload
# is skipped.
tcex_project_dir() {
  local dir="${CLAUDE_PROJECT_DIR:-}"
  if [ -z "$dir" ] && [ -n "${1:-}" ] && command -v jq >/dev/null 2>&1; then
    dir="$(printf '%s' "$1" | jq -r '.cwd // empty' 2>/dev/null)"
  fi
  printf '%s' "${dir:-$PWD}"
}

# Succeed when the directory in $1 is a TcEx app: it holds app_spec.yml, install.json, or
# tcex.json.
tcex_is_app() {
  [ -n "${1:-}" ] || return 1
  [ -f "$1/app_spec.yml" ] || [ -f "$1/install.json" ] || [ -f "$1/tcex.json" ]
}

# Print the plugin root: $CLAUDE_PLUGIN_ROOT (exported to hook processes by Claude Code), else
# the parent of this hooks/ directory.
tcex_plugin_root() {
  if [ -n "${CLAUDE_PLUGIN_ROOT:-}" ]; then
    printf '%s' "$CLAUDE_PLUGIN_ROOT"
  else
    (cd "$(dirname "${BASH_SOURCE[0]}")/.." 2>/dev/null && pwd)
  fi
}
