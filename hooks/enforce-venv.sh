#!/usr/bin/env bash
# PreToolUse hook — enforce `.venv/bin/python` for project work.
#
# Claude Code runs this before every `Bash` tool call (matcher restricts it to Bash). Once a
# local `.venv` exists, it blocks bare `python`/`python3` invocations that run project code,
# pointing the agent at `.venv/bin/python`. It does NOT interfere with the bootstrap phase.
#
# Allow (exit 0) when ANY of:
#   1. The command references an orientation script (tcex_init.py / tcex_briefing.py).
#   2. The command uses `uv run ...` (uv manages its own environment).
#   3. No `.venv/bin/python` exists yet — bootstrap phase; python3 is the only option.
#   4. A bare interpreter is only doing a version/help check (no code execution).
#
# Block (exit 2, message on stderr) only when ALL of:
#   - a `.venv/bin/python` exists, AND
#   - a simple-command segment (split on ; && || |, leading VAR=val stripped) STARTS WITH a
#     bare python/python3/python3.x (not a path such as `.venv/bin/python`), AND
#   - that segment runs code (a `.py` file, ` -m `, or ` -c `).
#
# Input: hook JSON on stdin. Requires `jq`; if jq is missing or the payload is unparsable the
# hook FAILS OPEN (exit 0) — it never errors or over-blocks.

set -u

# jq is required to parse the payload safely (commands often contain quotes). Fail open.
command -v jq >/dev/null 2>&1 || exit 0

payload="$(cat)"
cmd="$(printf '%s' "$payload" | jq -r '.tool_input.command // empty' 2>/dev/null)"
[ -n "$cmd" ] || exit 0

payload_cwd="$(printf '%s' "$payload" | jq -r '.cwd // empty' 2>/dev/null)"
project_dir="${CLAUDE_PROJECT_DIR:-${payload_cwd:-$PWD}}"

# (1) Orientation/bootstrap scripts always use python3 by design.
case "$cmd" in
  *tcex_init.py*|*tcex_briefing.py*) exit 0 ;;
esac

# (2) `uv run ...` — uv manages its own environment.
printf '%s' "$cmd" | grep -Eq '(^|[^[:alnum:]_])uv[[:space:]]+run([^[:alnum:]_]|$)' && exit 0

# (3) Bootstrap phase: no venv yet, python3 is the only option.
[ -e "$project_dir/.venv/bin/python" ] || exit 0

# Split the command into simple-command segments (separators -> newlines).
segments="$(awk '{gsub(/&&|\|\||\||;/, "\n"); print}' <<<"$cmd")"

while IFS= read -r seg; do
  # Trim leading whitespace.
  seg="${seg#"${seg%%[![:space:]]*}"}"
  # Strip leading `VAR=val ` environment assignments.
  while printf '%s' "$seg" | grep -Eq '^[A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*[[:space:]]+'; do
    seg="$(printf '%s' "$seg" | sed -E 's/^[A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*[[:space:]]+//')"
  done
  # Segment must START WITH a bare python interpreter (not a path like .venv/bin/python).
  printf '%s' "$seg" | grep -Eq '^python(3(\.[0-9]+)?)?([[:space:]]|$)' || continue
  # ...and actually run code (a .py file, -m module, or -c snippet).
  if printf '%s' "$seg" | grep -Eq '([^[:space:]]+\.py([[:space:]]|$)|[[:space:]]-m[[:space:]]|[[:space:]]-c[[:space:]])'; then
    printf '%s\n' \
      'Blocked: a local .venv exists, so use `.venv/bin/python` (and `.venv/bin/<tool>` such as ruff/pytest/ty/tcex) instead of bare `python3`/`python` for project work — see CLAUDE.md -> Running Project Scripts. Only the stdlib-only startup scripts tcex_init.py and tcex_briefing.py stay on python3. Re-run this command with `.venv/bin/python` in place of `python3`/`python`.' >&2
    exit 2
  fi
done <<<"$segments"

exit 0
