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
# job file (<prefix>.job.json, e.g. rh-isac.job.json, STIX_Import.job.json); and the plugin's
# managed test harness, _tcex.py (tests/_tcex.py, and the copy tcex:test-migrate stages). The
# harness is written only by the plugin's scripts (shutil copies), never by Edit/Write. Likewise
# the plugin-managed API client base class, client_abc.py (api_client/client_abc.py), written only by tcex:api-client-setup.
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
  _tcex.py)
    printf '%s\n' \
      "Blocked: ${base} is the tcex plugin's MANAGED test harness — do not edit it in the app. tcex:test-setup keeps it identical to the plugin's templates/tests/_tcex.py (a local edit shows up as drift and is replaced by --sync-harness). Put app-specific fixtures in tests/conftest.py; if the harness itself is wrong or missing something, write the finding to .claude/plans/YYYY-MM/YYYYMMDD_harness-issue-<slug>.md so it can be fixed in the plugin." >&2
    exit 2
    ;;
  client_abc.py)
    printf '%s\n' \
      "Blocked: ${base} is the tcex plugin's MANAGED API client base class — do not edit it in the app. tcex:api-client-setup keeps it identical to the plugin's templates/api_client/client_abc.py (a local edit shows up as drift and is replaced by --sync). Override what you need in api_client/client.py (class attributes such as retries/timeout, or methods such as error_message, error_detail, on_rate_limit, _send); if the base class itself is wrong or missing something, write the finding to .claude/plans/YYYY-MM/YYYYMMDD_api-client-issue-<slug>.md so it can be fixed in the plugin." >&2
    exit 2
    ;;
  install.json|layout.json|tcex.json|job.json|*.job.json)
    printf '%s\n' \
      "Blocked: ${base} is a GENERATED configuration file — do not edit it directly. Configuration changes are the tcex:spec-specialist's domain: edit app_spec.yml (the single source of truth) and regenerate the derived files with \`.venv/bin/tcex spec-tool --install-json --layout-json --readme-md --tcex-json --overwrite\`. install.json, layout.json, tcex.json, and job.json are produced by \`tcex spec-tool\` and must never be hand-edited. The one exception is package.excludes in tcex.json: the tcex:release-check skill changes it with its tcex_package_excludes.py script." >&2
    exit 2
    ;;
esac

exit 0
