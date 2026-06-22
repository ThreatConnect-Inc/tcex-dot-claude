---
name: tcex-app-project-scaffold
description: Idempotently scaffold the per-project files when the .claude template is dropped into a new or existing project. Creates a root CLAUDE.md (from .claude/CLAUDE-default.md), an empty CLAUDE.local.md, and .claude/settings.local.json — each only when missing, never overwriting. The .claude/settings.json template is never modified. Invoke at the start of a session (init phase), or when bootstrapping a project that just received the .claude directory.
---

# TcEx Project Init

Scaffolds the project-specific files that are **not** part of the shared `.claude`
template. It is **create-if-missing** and idempotent for every file except the project-root
`CLAUDE.md`, which it keeps **in sync with** `.claude/CLAUDE-default.md` (created when missing,
refreshed when it has drifted, left as-is when identical). App-specific content lives in
`CLAUDE.local.md` — never overwritten — so re-syncing a drifted `CLAUDE.md` is safe. It is
safe to run silently every session.

## The `scaffolded` signal (stateless first-run hint)

The script reports `scaffolded` (bool): **true** when it created at least one file this run
(a fresh project), **false** when everything already existed (a returning project). This is
computed from file presence each run — there is **no persistent marker**. The orchestrator
uses it only to decide whether to announce what was just scaffolded.

## Step 1 — Run the init script

This is a stdlib-only bootstrap script that runs before a `.venv` can exist, so launch it
with `python3` directly:

```bash
python3 .claude/skills/tcex-app-project-scaffold/tcex_init.py
```

It performs these actions, reporting each as `created`, `updated`, `exists`, `skipped`,
or `untouched`:

| Item | Action |
| :--- | :----- |
| `CLAUDE.md` (project root) | sync to `.claude/CLAUDE-default.md`: copy when missing (`created`), refresh when drifted (`updated`), leave as-is when identical (`exists`); skipped with a warning if the template is absent |
| `CLAUDE.local.md` (project root) | create an empty file when missing |
| `.claude/settings.local.json` | create with `{}` when missing |
| `.claude/settings.json` | **never modified** — it is a checked-in template; reported as `untouched` |

Options: `--app-dir PATH` (default cwd), `--json` (machine-readable; includes `scaffolded`).

## Step 2 — Relay what happened

This skill only scaffolds the project **files** listed above — it does **not** set up the
environment (`.venv`, `uv`, tooling). Do not describe the project as "initialized" in a way
that implies the environment is ready; that is reported separately by `tcex-app-project-status`.

- **`scaffolded=false`** — nothing was created; stay quiet (this runs silently up front)
  unless a `CLAUDE.md` was `updated` (refreshed from the template) — mention that, since the
  project-root memory just changed.
- **`scaffolded=true`** — tell the user which scaffold files were created. For a freshly
  created `CLAUDE.local.md`, note that it is intentionally empty and should be filled in
  with this app's identity and conventions.

## What this skill does NOT do

- Does not overwrite or edit an existing `CLAUDE.local.md` or `settings.local.json` (and
  refreshes `CLAUDE.md` only from `.claude/CLAUDE-default.md`, never editing it in place).
- Never modifies `.claude/settings.json` (template file).
- Does not install tools or create a virtualenv — that is `tcex-app-project-setup`.
