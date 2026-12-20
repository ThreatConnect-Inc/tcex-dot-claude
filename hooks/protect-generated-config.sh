#!/usr/bin/env bash
# PreToolUse hook — protect generated configuration files from hand-edits.
#
# Wired by the tcex plugin's hooks/hooks.json. Claude Code runs this before Edit / Write /
# MultiEdit tool calls (restricted by the matcher) in every project where the plugin is enabled,
# so it does nothing unless the project is a TcEx app (see lib.sh). In a TcEx app it blocks any attempt to edit a generated configuration file and explains the
# existing rule: configuration is the tcex:spec-specialist's domain, and these files
# are produced by `tcex spec-tool` from app_spec.yml — they are never hand-edited.
#
# Protected (by basename): install.json, layout.json, tcex.json, job.json and any prefixed
# job file (<prefix>.job.json, e.g. rh-isac.job.json, STIX_Import.job.json).
#
# Input: hook JSON on stdin. Requires `jq`; if jq is missing or the payload is unparsable the
# hook FAILS OPEN (exit 0) — it never errors.

set -u

# jq is required to parse the payload safely. Fail open.
command -v jq >/dev/null 2>&1 || exit 0

# Shared helpers (project-root resolution + the TcEx-app guard). Fail open if unavailable.
# shellcheck source=hooks/lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh" 2>/dev/null || exit 0

payload="$(cat)"

# Not a TcEx app: install.json / tcex.json here belong to something else. Leave them alone.
tcex_is_app "$(tcex_project_dir "$payload")" || exit 0

file_path="$(printf '%s' "$payload" | jq -r '.tool_input.file_path // empty' 2>/dev/null)"
[ -n "$file_path" ] || exit 0

base="$(basename "$file_path")"

case "$base" in
  install.json|layout.json|tcex.json|job.json|*.job.json)
    printf '%s\n' \
      "Blocked: ${base} is a GENERATED configuration file — do not edit it directly. Configuration changes are the tcex:spec-specialist's domain: edit app_spec.yml (the single source of truth) and regenerate the derived files with \`.venv/bin/tcex spec-tool --install-json --layout-json --readme-md --tcex-json --overwrite\`. install.json, layout.json, tcex.json, and job.json are produced by \`tcex spec-tool\` and must never be hand-edited." >&2
    exit 2
    ;;
esac

exit 0
