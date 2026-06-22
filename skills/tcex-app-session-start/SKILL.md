---
name: tcex-app-session-start
description: Run the TcEx session-start wizard — silently scaffold project files, then present a single multi-select prompt (Overview / Project status / Setup), run the chosen actions in order, and ask what to work on. Invoke at the very start of a session, or when the user asks to re-run startup, re-orient, or show the startup menu again. Do not invoke mid-task for unrelated work.
---

# TcEx Session Start (startup wizard)

The conductor for session startup. It is **stateless** and user-driven: it runs the silent
scaffolder, lets the user pick which startup actions to run, runs them in a fixed order, then
hands off to work. It calls the existing skills (`tcex-app-project-scaffold`, `tcex-app-overview`,
`tcex-app-project-status`, `tcex-app-project-setup`) — it does not duplicate their logic.

## Step 1 — Silent scaffold

Invoke the `tcex-app-project-scaffold` skill to scaffold any missing per-project files (CLAUDE.md,
CLAUDE.local.md, settings.local.json) — **project files only, not the environment**. It is
idempotent; say nothing unless it reports `scaffolded=true`, in which case briefly note what
was created.

## Step 2 — Ask which startup actions to run (single multi-select)

Present **one** multi-select prompt. Keep the option **order stable** (Overview → Project status →
Setup) and the descriptions plain and user-facing (the *why* in the description, not jargon
in the question — see *Asking the User to Choose* in `CLAUDE.md`):

- **Overview** — what this orchestrator can do and which specialists are available.
- **Project status** — current project status with a READY / NOT READY verdict (also checks for
  upstream changes).
- **Setup** — bootstrap the environment; only does something if status is NOT READY.

Use the `AskUserQuestion` tool in **multi-select** mode when available. The options render
**unchecked** — the tool has no model-set pre-selected default, so do not pre-check or claim
a default. If it is not available (e.g. when running as a sub-agent, which cannot call
`AskUserQuestion`), fall back to a typed prompt: "Reply with the numbers to run (e.g.
`1,2`), or `none` to skip to work."

## Step 3 — Run the selected actions (canonical order)

Run the chosen actions in this order **regardless of selection order**:
**Overview → Project status → Setup**.

- The status check prints a final verdict: `RESULT: READY` or `RESULT: NOT READY`.
- If the status check ran and reports **NOT READY** and the user did **not** select Setup,
  surface the WARN items and offer the gated next actions — run `tcex-app-project-setup`,
  `git switch develop`, or proceed — via `AskUserQuestion` (or a numbered text fallback).
- Never run a gated action (install, venv change, branch switch) without the user's
  selection.

## Step 4 — Hand off

Close with this **exact** routing menu (verbatim, same wording and order every run — keep it
deterministic; do not paraphrase or reorder). It mirrors the orchestrator's routing table in
`CLAUDE.md`; if that table changes, update this block to match.

> **What would you like to work on?** I can route to the right specialist — for example:
>
> - Add or change an action (new `tc_action`, bug fix, enhancement) → playbook engineer
> - Edit config (`app_spec.yml` params/outputs/layout, versioning) → configuration specialist
> - Migrate older TcEx 2/3 code or config to TcEx 4 → migration specialist
> - Design a new app or major feature → solution architect
> - Release readiness check / quality audit → tcex-app-release-reviewer
>
> Just describe what you need and I'll take it from there.

This is an **open-ended free-text handoff**, not a gated choice — do not render it through
`AskUserQuestion`. Present the five routes as a stable bulleted list so the same options
always appear; the user replies in their own words and the orchestrator routes accordingly.

## What this skill does NOT do

- Does not store any session state (no marker) — defaults are derived from `scaffolded`.
- Does not run gated actions without an explicit user choice.
- Does not duplicate the called skills' logic — it only sequences them.
