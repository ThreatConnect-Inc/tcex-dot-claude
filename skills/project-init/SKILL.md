---
name: project-init
description: Idempotently scaffold the per-project files a TcEx app needs to work with the tcex plugin. Syncs the project-root CLAUDE.md from the plugin's template, and creates CLAUDE.local.md, .claude/settings.json (default agent, permissions, env, plugin enablement), and .claude/settings.local.json — each only when missing, never overwriting. An existing .claude/settings.json is never overwritten or merged. Invoke at the start of a session (init phase), or when bootstrapping a project that has just had the tcex plugin enabled.
allowed-tools: Bash(python3 ${CLAUDE_SKILL_DIR}/*)
---

# TcEx Project Init

The agents, skills, and hooks ship with the `tcex` plugin, which lives outside the app's
project. A plugin cannot provide project memory, the default agent, permissions, `env`, or
`claudeMdExcludes`, so this skill scaffolds those **into the app's own project**. It is
**create-if-missing** and idempotent for every file except the project-root `CLAUDE.md`, which
it keeps **in sync with** the plugin's `templates/CLAUDE-default.md` (created when missing,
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
with `python3` directly, from the app's project root:

```bash
python3 ${CLAUDE_SKILL_DIR}/tcex_init.py
```

It performs these actions, reporting each as `created`, `updated`, `exists`, or `skipped`:

| Item | Action |
| :--- | :----- |
| `CLAUDE.md` (project root) | sync to the plugin's `templates/CLAUDE-default.md`: copy when missing (`created`), refresh when drifted (`updated`), leave as-is when identical (`exists`); skipped with a warning if the template is absent |
| `CLAUDE.local.md` (project root) | create an empty file when missing |
| `.claude/` | create the directory when missing (listed only when this run created it) |
| `.claude/settings.json` | copy from the plugin's `templates/settings.json` when missing (`created`); when it already exists it is left exactly as-is (`exists`) — **never overwritten or merged** |
| `.claude/settings.local.json` | create with `{}` when missing |

Options: `--app-dir PATH` (default cwd), `--json` (machine-readable).

`--json` fields: `scaffolded`, `settings_created`, `orchestrator_default`, `warnings`,
`results`, plus `app_dir` and `plugin_root`.

### What `.claude/settings.json` carries

The template sets what the plugin itself cannot: the default agent
(`"agent": "tcex:orchestrator"`), `env.PYTHONPATH`, the permission allow/deny lists,
`claudeMdExcludes` for vendored `deps/` memory, and `extraKnownMarketplaces` +
`enabledPlugins` so teammates who trust the project folder are offered the `tcex` plugin. Once
created, the file belongs to the project — commit it and edit it freely.

- **`settings_created=true`** — the file was written this run. Claude Code reads the default
  agent at session start, so the orchestrator becomes the default agent only **after the
  session is restarted**.
- **`orchestrator_default=false`** (with an entry in `warnings`) — the file already existed
  and does not set `"agent": "tcex:orchestrator"`, so the orchestrator is **not**
  the default agent in this project. The script does not change the file.

## Step 2 — Relay what happened

This skill only scaffolds the project **files** listed above — it does **not** set up the
environment (`.venv`, `uv`, tooling). Do not describe the project as "initialized" in a way
that implies the environment is ready; that is reported separately by the
`tcex:env-check` skill.

- **`scaffolded=false`** — nothing was created; stay quiet (this runs silently up front)
  unless a `CLAUDE.md` was `updated` (refreshed from the template) — mention that, since the
  project-root memory just changed.
- **`scaffolded=true`** — tell the user which scaffold files were created. For a freshly
  created `CLAUDE.local.md`, note that it is intentionally empty and should be filled in
  with this app's identity and conventions.
- **`settings_created=true`** — tell the user that `.claude/settings.json` was created and
  that they need to **restart the session** for `tcex:orchestrator` to become the
  default agent (the startup wizard runs either way).
- **Any `warnings`** — always relay them, even when `scaffolded=false`. For the
  orchestrator-not-default warning, offer to add `"agent": "tcex:orchestrator"` to
  the existing `.claude/settings.json`, and make that edit only if the user agrees.

## What this skill does NOT do

- Does not overwrite or edit an existing `CLAUDE.local.md`, `.claude/settings.json`, or
  `.claude/settings.local.json` (and refreshes `CLAUDE.md` only from the plugin's template,
  never editing it in place).
- Does not install or update the `tcex` plugin — Claude Code manages that.
- Does not install tools or create a virtualenv — that is the `tcex:env-setup`
  skill.
