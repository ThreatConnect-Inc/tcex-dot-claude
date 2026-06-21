#!/usr/bin/env bash
# tcex-dot-claude-sync — sync `.claude` config changes from a deployed app BACK into this template.
#
# Maintainer tool for the tcex-dot-claude template, committed under this repo's `.claude/skills/`
# so maintainers get it on clone. Downstream it deploys two levels deep
# (<app>/.claude/.claude/skills/); skills are discovered from a project's top-level `.claude/skills/`,
# so it should not register as a consumer skill. (The analogous "nesting is inert" claim for the
# CLAUDE.md *memory* shim proved FALSE and is handled separately via settings `claudeMdExcludes`; if
# this skill ever surfaces in a consumer app, treat that as a bug.) While building an app you improve
# the app's
# `<app>/.claude/` config; run this with `--source <app>/.claude` to pull those changes back into
# this template's source. This repo's ROOT is the deployed payload, so the source's contents map
# onto the root (source `agents/foo.md` -> `<template>/agents/foo.md`). Review the diff and commit
# to upstream the change. Resolves the template root from its own location (runs from anywhere).
#
# Safe by default: previews with rsync --dry-run; pass --apply to write. Additive by default; pass
# --delete to mirror (remove dest files absent from source). A baked-in exclude list protects
# local-only / git-ignored state on both the read (source) and delete (dest) sides. --apply also
# refuses if the destination git work tree has UNSTAGED tracked edits (and, with --delete, any
# UNTRACKED files), so a sync never clobbers them; staged changes are allowed (recoverable from the
# index). Commit or stash first.
#
# Usage:
#   tcex_dot_claude_sync.sh --source PATH [--apply] [--delete] [--exclude PATTERN]...
#
#   --source PATH      (required) source dir whose CONTENTS are copied (a deployed app's .claude)
#   --apply            actually write changes (default: dry-run preview, nothing written)
#   --delete           mirror — also delete dest files not present in source (default: additive)
#   --exclude PATTERN  extra rsync exclude pattern; repeatable, appended to the defaults
#   -h, --help         show this help and exit

set -euo pipefail

prog="$(basename "$0")"

# --- color: red=error, yellow=warning, green=success, bold=labels. Gated PER STREAM so piping one
# stream (e.g. `2>log`) never injects escape codes into it; disabled entirely when NO_COLOR is set
# (https://no-color.org) or the target stream is not a TTY (so agents/pipes get clean text).
if [ -z "${NO_COLOR:-}" ] && [ -t 1 ]; then
  O_GREEN=$'\033[32m'; O_YELLOW=$'\033[33m'; O_BOLD=$'\033[1m'; O_RST=$'\033[0m'
else
  O_GREEN=''; O_YELLOW=''; O_BOLD=''; O_RST=''
fi
if [ -z "${NO_COLOR:-}" ] && [ -t 2 ]; then
  E_RED=$'\033[31m'; E_YELLOW=$'\033[33m'; E_RST=$'\033[0m'
else
  E_RED=''; E_YELLOW=''; E_RST=''
fi

usage() {
  # Print the leading comment block (skip the shebang; stop at the first non-comment line),
  # stripping the leading '# '. awk for BSD/GNU portability; robust to header length.
  awk 'NR==1 {next} /^#/ {sub(/^# ?/, ""); print; next} {exit}' "$0"
}

die() {
  printf '%s%s: error: %s%s\n' "$E_RED" "$prog" "$1" "$E_RST" >&2
  exit "${2:-1}"
}

# --- rsync presence check -------------------------------------------------------------------------
command -v rsync >/dev/null 2>&1 || die "rsync is not installed or not on PATH. Install it (e.g. 'brew install rsync' / 'apt-get install rsync') and retry."

# --- parse args -----------------------------------------------------------------------------------
SOURCE=""
APPLY=0
DELETE=0
EXTRA_EXCLUDES=()

while [ $# -gt 0 ]; do
  case "$1" in
    --source)
      [ $# -ge 2 ] || die "--source requires a PATH argument"
      SOURCE="$2"; shift 2 ;;
    --source=*)
      SOURCE="${1#*=}"; shift ;;
    --apply)   APPLY=1; shift ;;
    --delete)  DELETE=1; shift ;;
    --exclude)
      [ $# -ge 2 ] || die "--exclude requires a PATTERN argument"
      EXTRA_EXCLUDES+=("$2"); shift 2 ;;
    --exclude=*)
      EXTRA_EXCLUDES+=("${1#*=}"); shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown argument: $1 (try --help)" ;;
  esac
done

[ -n "$SOURCE" ] || die "--source is required (try --help)"
[ -d "$SOURCE" ] || die "source is not a directory: $SOURCE"

# Normalize source to an absolute path (contents are copied via the trailing slash below).
SOURCE="$(cd "$SOURCE" && pwd)"

# --- resolve destination (the template repo ROOT == the deployed payload) -------------------------
# Script lives at <root>/.claude/skills/tcex-dot-claude-sync/<script>.sh, so the template root is
# three levels up (skip <script-dir>, skills/, .claude/). Filesystem arithmetic, not git toplevel,
# so it stays correct even if this local .claude/ is ever a clone/submodule.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"

[ "$SOURCE" != "$PROJECT_ROOT" ] || die "source and destination are the same directory: $SOURCE"

# --- guard: don't clobber local changes in the destination ----------------------------------------
# rsync --apply overwrites (and with --delete can remove) files in the destination, so require a
# pristine git work tree there before writing. Then the post-sync `git diff` shows exactly what the
# sync changed and no local edits are lost. We use `git status --porcelain`, which flags tracked
# modifications (staged or unstaged) AND untracked files — both can be clobbered — while leaving
# git-ignored local state (settings.local.json, agent-memory/, …) alone, so the normal working dir
# rsync --apply overwrites paths present in the source; --delete additionally removes dest files
# absent from the source. So check the destination git work tree before writing:
#   * always block on UNSTAGED tracked edits (working tree vs index) — they live only in the working
#     tree, so overwriting them loses them outright.
#   * additionally block on UNTRACKED files ONLY when --delete is set, since --delete would remove
#     them (plain --apply leaves files not present in the source alone).
# STAGED changes never block: their content is preserved in the index and is recoverable. Git-ignored
# local state (settings.local.json, agent-memory/, …) is invisible to both checks. Dry-run writes
# nothing, so it only warns — deferred to the final status line so it can't scroll out of view.
dest_dirty=0
if command -v git >/dev/null 2>&1 && git -C "$PROJECT_ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  unstaged="$(git -C "$PROJECT_ROOT" diff --name-only)"                       # tracked, working tree vs index
  untracked=""
  [ "$DELETE" -eq 1 ] && untracked="$(git -C "$PROJECT_ROOT" ls-files --others --exclude-standard)"
  if [ -n "$unstaged" ] || [ -n "$untracked" ]; then
    if [ "$APPLY" -eq 1 ]; then
      # Offending files FIRST, the error LAST — so the error is the final line and can't scroll out
      # of view behind a long file list (which would otherwise look like the command succeeded).
      [ -n "$unstaged" ]  && { printf 'Unstaged changes (lost if overwritten):\n\n';   printf '%s\n\n' "$unstaged"; } >&2
      [ -n "$untracked" ] && { printf 'Untracked files (removed by --delete):\n\n';    printf '%s\n\n' "$untracked"; } >&2
      printf '%s%s: error: refusing --apply — commit or stash the above first so local edits are not clobbered (then `git diff` shows exactly what synced).%s\n' "$E_RED" "$prog" "$E_RST" >&2
      exit 1
    fi
    dest_dirty=1   # dry-run: defer the warning to the very end so it is the last line shown
  fi
elif [ "$APPLY" -eq 1 ]; then
  die "cannot verify a clean destination ($PROJECT_ROOT is not a git work tree, or git is missing); refusing --apply so local changes are not clobbered."
fi

# --- default excludes -----------------------------------------------------------------------------
# Protect local-only / git-ignored state (aligned with .gitignore). Leading '/' anchors a pattern
# to the transfer root (the source dir); unanchored patterns match at any depth.
DEFAULT_EXCLUDES=(
  '/.git/'              # VCS metadata
  '/.claude/'           # local working dir + committed dev-memory shim — never synced
  '/CLAUDE.md'          # git-ignored root developer memory
  'CLAUDE.local.md'     # local memory overlay
  '/plans/'             # local planning notes
  '/settings.local.json'
  '/.env'               # credentials
  '/.initialized'       # one-time bootstrap marker
  '/commit-message.txt'
  'agent-memory/'
  'worktrees/'
  'cache/'
  'tmp/'
  '.history/'
  '__pycache__/'
  '*.pyc'
  '*.jsonl'             # workflow journals / agent transcripts
  '.DS_Store'
)

# --- build rsync invocation -----------------------------------------------------------------------
RSYNC_OPTS=(-a --itemize-changes --human-readable)
[ "$APPLY" -eq 1 ]  || RSYNC_OPTS+=(--dry-run)
[ "$DELETE" -eq 1 ] && RSYNC_OPTS+=(--delete)

EXCLUDE_OPTS=()
for pat in "${DEFAULT_EXCLUDES[@]}" "${EXTRA_EXCLUDES[@]+"${EXTRA_EXCLUDES[@]}"}"; do
  EXCLUDE_OPTS+=("--exclude=$pat")
done

# --- announce -------------------------------------------------------------------------------------
if [ "$APPLY" -eq 1 ]; then
  mode="${O_GREEN}APPLY — writing changes${O_RST}"
else
  mode="${O_YELLOW}DRY RUN — no changes written (pass --apply to apply)${O_RST}"
fi
if [ "$DELETE" -eq 1 ]; then
  delete_state="${O_YELLOW}mirror (--delete: removes dest files absent from source)${O_RST}"
else
  delete_state="additive (no deletions)"
fi

printf '%stcex-dot-claude-sync%s\n' "$O_BOLD" "$O_RST"
printf '  source : %s/\n' "$SOURCE"
printf '  dest   : %s/\n' "$PROJECT_ROOT"
printf '  mode   : %s\n'  "$mode"
printf '  delete : %s\n'  "$delete_state"
printf '\n'

# --- run ------------------------------------------------------------------------------------------
rsync "${RSYNC_OPTS[@]}" "${EXCLUDE_OPTS[@]}" "$SOURCE/" "$PROJECT_ROOT/"

printf '\n'
if [ "$APPLY" -eq 1 ]; then
  printf '%s%s: done — changes applied to %s/%s\n' "$O_GREEN" "$prog" "$PROJECT_ROOT" "$O_RST"
elif [ "$dest_dirty" -eq 1 ]; then
  printf '%s%s: dry run complete (no files changed). WARNING: destination has changes that would block --apply — commit or stash first.%s\n' "$O_YELLOW" "$prog" "$O_RST"
else
  printf '%s: dry run complete — no files changed. Re-run with --apply to write.\n' "$prog"
fi
