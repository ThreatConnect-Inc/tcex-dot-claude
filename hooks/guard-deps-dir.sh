#!/usr/bin/env bash
# PreToolUse hook — keep hand-built installs out of deps/ (and a leftover deps_tests/).
#
# Wired by the tcex plugin's hooks/hooks.json (matcher: Bash). The packages a TcEx app ships
# live in deps/ and are built ONLY by `tcex deps` from requirements.lock. deps_tests/ belonged to
# the old tcex-app-testing framework (also built by `tcex deps`); the plugin's test harness keeps
# test tooling in .venv, so a deps_tests/ is a leftover — still guarded here, never installed into.
# An install into those directories by hand would put packages in the shipped copy that the
# lock does not describe, so local runs and CI could diverge.
#
# Blocks (exit 2) a simple-command segment (split on ; && || |, leading VAR=val stripped) that:
#   - is a package install: pip / pip3 / python[3] -m pip / uv pip / .venv/bin/pip /
#     .venv/bin/python -m pip / .venv/bin/uv pip ..., with the word `install`, AND
#   - has a target flag (--target X, --target=X, -t X, -tX) whose path resolves to the
#     project's deps or deps_tests directory.
# Everything else is allowed: `tcex deps`, installs into any other directory (for example
# .claude/cache/tcex4-ref), installs with no target flag, and reads/removals of deps/.
#
# No-op outside a TcEx app. FAILS OPEN when jq is missing or the payload is unparsable.

set -u

command -v jq >/dev/null 2>&1 || exit 0

# shellcheck source=hooks/lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh" 2>/dev/null || exit 0

payload="$(cat)"

project_dir="$(tcex_project_dir "$payload")"
tcex_is_app "$project_dir" || exit 0

cmd="$(printf '%s' "$payload" | jq -r '.tool_input.command // empty' 2>/dev/null)"
[ -n "$cmd" ] || exit 0

# Cheap pre-filter: only commands that mention install and a target flag need a closer look.
case "$cmd" in
  *install*) ;;
  *) exit 0 ;;
esac

# Normalize a path word: strip surrounding quotes, expand $PWD / ${PWD} / a leading ./,
# drop trailing slashes. Prints the project-relative form when the path is inside the project.
normalize_path() {
  local p="$1"
  p="${p#\"}"; p="${p%\"}"; p="${p#\'}"; p="${p%\'}"
  p="${p//\$\{PWD\}/$project_dir}"
  p="${p//\$PWD/$project_dir}"
  p="${p//\$\{CLAUDE_PROJECT_DIR\}/$project_dir}"
  p="${p//\$CLAUDE_PROJECT_DIR/$project_dir}"
  while [ "${p%/}" != "$p" ] && [ -n "$p" ]; do p="${p%/}"; done
  while [ "${p#./}" != "$p" ]; do p="${p#./}"; done
  case "$p" in
    "$project_dir"/*) p="${p#"$project_dir"/}" ;;
  esac
  printf '%s' "$p"
}

# True when the normalized path IS deps or deps_tests (or lies inside them).
is_deps_path() {
  local p
  p="$(normalize_path "$1")"
  case "$p" in
    deps|deps/*|deps_tests|deps_tests/*) return 0 ;;
  esac
  return 1
}

segments="$(awk '{gsub(/&&|\|\||\||;/, "\n"); print}' <<<"$cmd")"

while IFS= read -r seg; do
  seg="${seg#"${seg%%[![:space:]]*}"}"
  while printf '%s' "$seg" | grep -Eq '^[A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*[[:space:]]+'; do
    seg="$(printf '%s' "$seg" | sed -E 's/^[A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*[[:space:]]+//')"
  done

  # Is this segment a package-install command? (first word is the installer, then `install`.)
  printf '%s' "$seg" | grep -Eq \
    '^([^[:space:]]*/)?(pip|pip3|pip3\.[0-9]+|uv[[:space:]]+pip|python[0-9.]*[[:space:]]+-m[[:space:]]+pip)[[:space:]]+(.*[[:space:]])?install([[:space:]]|$)' \
    || continue

  # Tokenize on whitespace (quotes are stripped per word by normalize_path). Splitting on
  # whitespace is enough here: only the word right after the target flag matters.
  # shellcheck disable=SC2206
  set -f
  words=($seg)
  set +f
  n=${#words[@]}
  i=0
  while [ "$i" -lt "$n" ]; do
    w="${words[$i]}"
    target=""
    case "$w" in
      --target=*) target="${w#--target=}" ;;
      --target|-t)
        j=$((i + 1))
        [ "$j" -lt "$n" ] && target="${words[$j]}"
        ;;
      -t?*) target="${w#-t}" ;;
    esac
    if [ -n "$target" ] && is_deps_path "$target"; then
      printf '%s\n' \
        'Blocked: deps/ is built only by `.venv/bin/tcex deps` from requirements.lock — do not install into it by hand (deps/ is what the app ships; hand installs make local runs differ from CI). To change packages, edit requirements.txt / requirements.lock and run `.venv/bin/tcex deps`. Test tools (pytest, pytest-xdist, responses) belong in .venv (the tcex:setup skill), not deps_tests/ — that folder is an old tcex-app-testing leftover the tcex:test-setup skill removes. Installs into other directories (for example .claude/cache/tcex4-ref) are fine.' >&2
      exit 2
    fi
    i=$((i + 1))
  done
done <<<"$segments"

exit 0
