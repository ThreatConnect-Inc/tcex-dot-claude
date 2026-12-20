#!/usr/bin/env bash
# PreToolUse hook — enforce `.venv/bin/` for project work.
#
# Wired by the tcex plugin's hooks/hooks.json. Claude Code runs this before every `Bash` tool
# call (matcher restricts it to Bash) in every project where the plugin is enabled, so it does
# nothing unless the project is a TcEx app (see lib.sh). In a TcEx app, once a local `.venv`
# exists, it blocks (a) bare `python`/`python3` invocations that run code and (b) `uv run`,
# pointing the agent at `.venv/bin/python` and `.venv/bin/<tool>`. The packages an app SHIPS
# live in deps/ (built only by `tcex deps`); the .venv holds developer tooling. `uv run` could
# create or sync a third environment, so it is not allowed once the project .venv exists.
#
# Allow (exit 0) when ANY of:
#   0. The project is not a TcEx app (no app_spec.yml / install.json / tcex.json at its root).
#   1. No `.venv/bin/python` exists yet — bootstrap phase; python3 is the only option. This
#      covers the first run of the stdlib-only scripts tcex_init.py / tcex_status.py. Once a
#      venv exists they run with `.venv/bin/python` like every other script.
#   2. The segment is not a bare interpreter or `uv run` (including `uv venv`, `uv pip ...`,
#      `uv --version`, which env-setup needs).
#   3. A bare interpreter is only doing a version/help check (no code execution).
#
# Block (exit 2, message on stderr) only when a `.venv/bin/python` exists AND a simple-command
# segment (split on ; && || |, leading VAR=val stripped):
#   - STARTS WITH `uv run`, OR
#   - STARTS WITH a bare python/python3/python3.x (not a path such as `.venv/bin/python`) and
#     runs code (a `.py` file, ` -m `, or ` -c `).
#
# Input: hook JSON on stdin. Requires `jq`; if jq is missing or the payload is unparsable the
# hook FAILS OPEN (exit 0) — it never errors or over-blocks.

set -u

# jq is required to parse the payload safely (commands often contain quotes). Fail open.
command -v jq >/dev/null 2>&1 || exit 0

# Shared helpers (project-root resolution + the TcEx-app guard). Fail open if unavailable.
# shellcheck source=hooks/lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh" 2>/dev/null || exit 0

payload="$(cat)"

# (0) Not a TcEx app: this hook has nothing to enforce.
project_dir="$(tcex_project_dir "$payload")"
tcex_is_app "$project_dir" || exit 0

cmd="$(printf '%s' "$payload" | jq -r '.tool_input.command // empty' 2>/dev/null)"
[ -n "$cmd" ] || exit 0

# (1) Bootstrap phase: no venv yet, python3 is the only option.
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

  # `uv run ...` could create or sync an environment other than the project's .venv.
  if printf '%s' "$seg" | grep -Eq '^uv[[:space:]]+run([[:space:]]|$)'; then
    printf '%s\n' \
      'Blocked: `uv run` can create or sync an environment other than the project .venv. Run the tool from the project .venv instead: `.venv/bin/<tool>` (pytest, ruff, tcex, ...) or `.venv/bin/python <script>`. `uv venv` and `uv pip install` remain fine for environment setup (tcex:env-setup). Re-run this command without `uv run`.' >&2
    exit 2
  fi

  # Segment must START WITH a bare python interpreter (not a path like .venv/bin/python).
  printf '%s' "$seg" | grep -Eq '^python(3(\.[0-9]+)?)?([[:space:]]|$)' || continue
  # ...and actually run code (a .py file, -m module, or -c snippet).
  if printf '%s' "$seg" | grep -Eq '([^[:space:]]+\.py([[:space:]]|$)|[[:space:]]-m[[:space:]]|[[:space:]]-c[[:space:]])'; then
    printf '%s\n' \
      'Blocked: a local .venv exists, so use `.venv/bin/python` (and `.venv/bin/<tool>` such as ruff/pytest/ty/tcex) instead of bare `python3`/`python` for project work — see CLAUDE.md -> Running Project Scripts. This includes the startup scripts tcex_init.py and tcex_status.py once a .venv exists. Re-run this command with `.venv/bin/python` in place of `python3`/`python`.' >&2
    exit 2
  fi
done <<<"$segments"

exit 0
