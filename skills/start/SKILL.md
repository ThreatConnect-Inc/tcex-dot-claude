---
name: start
description: Run the TcEx session-start wizard — silently scaffold project files, then present a single multi-select prompt (Overview / Project status / Setup), run the chosen actions in order, and ask what to work on. Invoke at the very start of a session, or when the user asks to re-run startup, re-orient, or show the startup menu again. Do not invoke mid-task for unrelated work.
---

# TcEx Session Start (startup wizard)

The conductor for session startup. It is **stateless** and user-driven: it runs the silent
scaffolder, lets the user pick which startup actions to run, runs them in a fixed order, then
hands off to work. It calls the existing skills (`tcex:project-init`,
`tcex:help`, `tcex:env-check`, `tcex:env-setup`) — it
does not duplicate their logic.

> **What starts this wizard.** The plugin's `SessionStart` hook requests it at the start of a
> brand-new session in any TcEx app, including one that has never been scaffolded, unless the
> user's first message is already a specific task or question. The user can also start it by
> typing `/tcex:start`. The `tcex:orchestrator` agent is a separate
> matter: it becomes the project's default agent only after the scaffold in Step 1
> has written `.claude/settings.json` **and the session is restarted**. When Step 1
> has just created `.claude/settings.json`, say so in the Step 4 hand-off.

## Step 1 — Silent scaffold

Invoke the `tcex:project-init` skill to scaffold any missing per-project files
(`CLAUDE.md`, `CLAUDE.local.md`, `.claude/settings.json`, `.claude/settings.local.json`) —
**project files only, not the environment**. It is idempotent; say nothing unless:

- it reports `scaffolded=true` — briefly note what was created;
- it reports `settings_created=true` — remember this for the Step 4 hand-off (a session
  restart is needed before the orchestrator is the default agent);
- it reports any `warnings` (for example, an existing `.claude/settings.json` that does not
  set `"agent": "tcex:orchestrator"`) — relay them;
- it reports `settings_drift=true` — the project's `.claude/settings.json` has drifted from
  the plugin's settings template. Surface it **before the Step 2 menu** by following the
  `tcex:project-init` skill's own "Settings drift" step: show the changes (conflicts first),
  ask **Sync settings (Recommended)** / **Not now**, and sync only on an explicit yes. Do not
  restate or re-implement the merge here. If the user syncs, remember it for the Step 4
  hand-off (a session restart is needed). With no drift, stay silent about settings.

## Step 2 — Ask which startup actions to run (single multi-select)

Present **one** multi-select prompt. Keep the option **order stable** (Overview → Project status →
Setup) and the descriptions plain and user-facing (the *why* in the description, not jargon
in the question — see *Asking the User to Choose* in `CLAUDE.md`):

- **Overview** — what this orchestrator can do and which specialists are available.
- **Project status** — current project status with a READY / NOT READY verdict (also checks
  the app repository for upstream changes).
- **Setup** — bootstrap the environment; only does something if status is NOT READY.

Use the `AskUserQuestion` tool in **multi-select** mode when available. The options render
**unchecked** — the tool has no model-set pre-selected default, so do not pre-check or claim
a default. If it is not available (e.g. when running as a sub-agent, which cannot call
`AskUserQuestion`), fall back to a typed prompt: "Reply with the numbers to run (e.g.
`1,2`), or `none` to skip to work."

## Step 3 — Run the selected actions (canonical order)

Run the chosen actions in this order **regardless of selection order**:
**Overview → Project status → Setup** — the `tcex:help`,
`tcex:env-check`, and `tcex:env-setup` skills, respectively.

- The status check prints a final verdict: `RESULT: READY` or `RESULT: NOT READY`.
- If the status check ran and reports **NOT READY** and the user did **not** select Setup,
  surface the WARN items and offer the gated next actions — run the
  `tcex:env-setup` skill,
  `git switch develop`, or proceed — via `AskUserQuestion` (or a numbered text fallback).
- Never run a gated action (install, venv change, branch switch) without the user's
  selection.

## Step 4 — Hand off

Close with this **exact** routing menu (verbatim, same wording and order every run — keep it
deterministic; do not paraphrase or reorder). It mirrors the orchestrator's routing table in
the project-root `CLAUDE.md`; if that table changes, update this block to match.

**If Step 1 synced `.claude/settings.json`** (`settings_synced=true`), say immediately
**before** the menu that the updated settings take effect after a session restart and that the
previous file is in `.claude/settings.json.bak`.

**If Step 1 just created `.claude/settings.json`** (`settings_created=true`), put this note
immediately **before** the menu:

> **One-time step:** I just created `.claude/settings.json`, which makes
> `tcex:orchestrator` this project's default agent. That takes effect the next time
> a session starts, so restart Claude Code in this project when convenient. Until then, you
> can keep working here, and re-run this startup menu any time with
> `/tcex:start`.

> **What would you like to work on?** I can route to the right specialist — for example:
>
> - Add or change an action (new `tc_action`, bug fix, enhancement) → playbook engineer
> - Edit config (`app_spec.yml` params/outputs/layout, versioning) → configuration specialist
> - Migrate older TcEx 2/3 code or config to TcEx 4 → migration specialist
> - Design a new app or major feature → solution architect
> - Release readiness check / quality audit → tcex:release-reviewer
>
> Just describe what you need and I'll take it from there.

This is an **open-ended free-text handoff**, not a gated choice — do not render it through
`AskUserQuestion`. Present the five routes as a stable bulleted list so the same options
always appear; the user replies in their own words and the orchestrator routes accordingly.

## What this skill does NOT do

- Does not store any session state (no marker) — defaults are derived from `scaffolded`.
- Does not run gated actions (including a settings sync) without an explicit user choice.
- Does not duplicate the called skills' logic — it only sequences them.
