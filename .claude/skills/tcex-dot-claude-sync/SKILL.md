---
name: tcex-dot-claude-sync
description: Sync `.claude` config changes made while developing a TcEx app BACK into this tcex-dot-claude template repo, via rsync. Pulls the contents of a deployed app's `.claude/` directory (`--source <app>/.claude`) onto this template's root, where the payload `agents/`, `skills/`, `hooks/`, etc. live. Previews by default (dry-run); writes only with `--apply`; additive unless `--delete`. A maintainer tool committed under this repo's `.claude/skills/` (shared with maintainers on clone; not intended for consumers). Use when asked to sync/pull/upstream `.claude` changes from an app back into the template.
---

# tcex-dot-claude-sync — sync an app's `.claude/` changes back into the template

This is a **maintainer tool for the tcex-dot-claude template**. It is committed under this repo's
`.claude/skills/` directory (via a targeted `.gitignore` exception) so maintainers get it on clone.
Downstream it deploys two levels deep at `<app>/.claude/.claude/skills/`. Skills are discovered from
a project's top-level `.claude/skills/`, so it **should not** register as a consumer skill — but note
the analogous "two-level nesting is inert" claim for the `.claude/CLAUDE.md` *memory* shim turned out
to be false (Claude does auto-load that, and the deployed `settings.json` now suppresses it via
`claudeMdExcludes`). There is no equivalent settings-based exclude for skills, so if this skill ever
surfaces in a consumer app's skill list, treat it as a bug to fix.

**The workflow it supports:** while building a TcEx app, the app's `<app>/.claude/` config (agents,
skills, hooks, references…) gets improved. This skill pulls those improvements back into the
template source so every future deployment benefits. This template repo's **root is the deployed
payload**, so a `--source` app `.claude/` directory's *contents* map directly onto the root
(`<app>/.claude/agents/foo.md` → `<template>/agents/foo.md`). After syncing, review the `git diff`
and commit to upstream the change.

It is distinct from the user-scoped `tcex-claude-sync` skill: that one propagates changes *between*
the five sibling `tcex-packages` repos using git auto-detection. **This** skill is a one-directional
rsync import from a specific app's `.claude/` into this template.

## The script

`tcex_dot_claude_sync.sh` is a thin bash wrapper around `rsync` (requires `rsync` on `PATH`; it
errors out cleanly if missing). It resolves the destination — this template repo's root — from its
own location (`.claude/skills/tcex-dot-claude-sync/` → three levels up), so it works from any
working directory.

```bash
# Preview (default — writes nothing, prints an --itemize-changes listing):
bash .claude/skills/tcex-dot-claude-sync/tcex_dot_claude_sync.sh \
  --source /Users/you/path/to/your-app/.claude

# Apply for real:
bash .claude/skills/tcex-dot-claude-sync/tcex_dot_claude_sync.sh \
  --source /Users/you/path/to/your-app/.claude --apply

# Mirror — also delete files in the template that are absent from the app (destructive; preview first):
bash .claude/skills/tcex-dot-claude-sync/tcex_dot_claude_sync.sh \
  --source /Users/you/path/to/your-app/.claude --apply --delete
```

## Flags

| Flag | Default | Effect |
| :--- | :------ | :----- |
| `--source PATH` | *(required)* | Source dir whose **contents** are copied — a deployed app's `.claude/`. |
| `--apply` | off (dry-run) | Actually write changes. Without it, rsync runs `--dry-run` and nothing is modified. |
| `--delete` | off (additive) | Mirror: remove template files not present in the source. Destructive — always dry-run first. |
| `--exclude PATTERN` | — | Extra rsync exclude pattern; repeatable, appended to the defaults below. |
| `-h`, `--help` | — | Show usage. |

## Default excludes (why)

The script always excludes local-only / git-ignored state so the sync never pulls in the app's
machine-specific files and `--delete` never removes the template's own local state (aligned with
`.gitignore`):

`/.git/`, `/.claude/` (the app's nested local working dir + the committed dev-memory shim),
`/CLAUDE.md`, `CLAUDE.local.md`, `/plans/`, `/settings.local.json`, `/.env`, `/.initialized`,
`/commit-message.txt`, `agent-memory/`, `worktrees/`, `cache/`, `tmp/`, `.history/`,
`__pycache__/`, `*.pyc`, `*.jsonl`, `.DS_Store`.

Leading-`/` patterns are anchored to the source root; the rest match at any depth.

## Safety model

- **Preview-first:** dry-run is the default; the banner states the mode, source, dest, and delete
  state before running.
- **Local changes block `--apply` (per mode):** the script refuses to write if the destination (the
  template repo) has **unstaged** tracked edits — and, when `--delete` is also passed, any
  **untracked** files (since `--delete` would remove them). **Staged** changes are allowed (their
  content is recoverable from the index). This protects exactly the changes a sync would otherwise
  destroy. Commit or stash first; afterwards `git diff` shows exactly what synced. Dry-run only
  warns. (If the destination isn't a git work tree, `--apply` is refused outright, since this can't
  be verified.)
- **`--delete` is opt-in** and clearly the only destructive mode — review the dry-run itemized
  output before applying it.
- The script refuses if `--source` is missing/not a directory, if rsync is absent, or if source
  and destination resolve to the same directory.
- After `--apply`, **review `git diff` in the template** before committing — the sync writes to the
  payload but never stages or commits.
