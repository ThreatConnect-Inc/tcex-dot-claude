# TcEx Playbook App

**Type:** TcEx 4 Playbook App (Python)

## Key Files

| File | Role |
| :--- | :--- |
| `app.py` | Main app logic — extends `PlaybookApp`, implements each `tc_action` |
| `app_inputs.py` | Pydantic v2 `BaseModel` definitions — one model per action |
| `app_spec.yml` | **Single source of truth** — all params, outputs, layout, versioning |
| `install.json` | **Generated** — do not edit directly; produced by `tcex spec-tool` |
| `layout.json` | **Generated** — do not edit directly; produced by `tcex spec-tool` |
| `tcex.json` | **Generated** — do not edit directly; produced by `tcex spec-tool` |
| `job.json` (incl. `<prefix>.job.json`) | **Generated** — do not edit directly; produced by `tcex spec-tool` |
| `README.md` | **Generated** — do not edit directly; produced by `tcex spec-tool` |
| `deps/` | Vendored pure-Python packages — already on `sys.path` at runtime; do not install these into `.venv` |

## Generating Derived Files

After any change to `app_spec.yml`, regenerate derived files:

```bash
.venv/bin/tcex spec-tool --install-json --layout-json --readme-md --tcex-json --overwrite
```

Never edit `install.json`, `layout.json`, `tcex.json`, or `job.json` by hand — they are the
configuration specialist's output, generated from `app_spec.yml`. Hand-edits via the
Edit/Write tools are **blocked** by a `PreToolUse` hook
(`.claude/hooks/protect-generated-config.sh`); edit `app_spec.yml` and regenerate instead.

## Running Project Scripts

Launch project python scripts with the local virtualenv interpreter:

```bash
.venv/bin/python <script>    # fall back to `python3 <script>` only if no .venv exists
```

This project is set up to expect a local `.venv`. Prefer `.venv/bin/python` (and
`.venv/bin/<tool>`) over a bare `python3`/`python` so scripts run against the project's
pinned dependencies. If `.venv` is missing, that is a setup gap worth surfacing.

**Exception — orientation/bootstrap scripts.** Stdlib-only scripts that run *before* a
`.venv` can exist (e.g. `tcex_init.py` and `tcex_status.py`, which run at session start)
are launched with `python3` directly. They have no project dependencies, and preferring
`.venv` for the very scripts that run before the venv is created is backwards.

This is **enforced** by a `PreToolUse` hook (`.claude/hooks/enforce-venv.sh`): once a `.venv`
exists, a bare `python`/`python3` that runs project code is blocked in favor of
`.venv/bin/python`. The hook does not fire before the venv exists (bootstrap phase), for
`uv run …`, or for the two orientation scripts above.

## Paths in Skills and Agent Files

The agent's working directory is always the **project root**, so reference files with
**relative paths** (`app.py`, `.claude/skills/.../tcex_status.py`) in skill/agent
instructions and Bash commands. `$CLAUDE_PROJECT_DIR` is reliable **only inside hooks** (it
is empty in normal Bash tool calls), so do not use it elsewhere. The `Read`/`Edit`/`Write`
tools take absolute paths by contract — the agent derives those from the project root; there
is no project-base env var, and no relative-path enforcement hook (it would conflict with the
file tools' absolute-path requirement).

## Session Start (startup wizard)

Startup lives in the **`tcex-app-session-start`** skill (the orchestrator's `initialPrompt` just
invokes it; it can also be re-run on demand). It is **stateless** and user-driven: it
silently runs `tcex-app-project-scaffold` (idempotent scaffolder; reports `scaffolded`), then presents
a single multi-select prompt — **Overview / Project status / Setup** — and runs the chosen actions
in canonical order before asking what to work on. The prompt uses `AskUserQuestion`
(multi-select) when available (options render unchecked — the tool has no pre-selected
default), falling back to a typed-numbers prompt (e.g. when running as a sub-agent).

## Asking the User to Choose

When asking the user to choose between options, prefer the `AskUserQuestion` tool so the
choices render as a selectable menu. Fall back to a short **numbered text menu** when
`AskUserQuestion` is unavailable — it requires the main Claude instance with the tool
granted in the agent's `tools:` list, and **sub-agents cannot call it**. Either way, the
choices only *offer* actions; never run a gated action (install, venv change, branch switch)
without the user's explicit selection.

**Make choices deterministic:**
- **List the recommended/default option first** and mark it `(Recommended)` — the first
  option is the highlighted default. Order the rest most- to least-likely. (`AskUserQuestion`
  always appends its own free-text "type something" escape — that is the tool's, not yours.)
- **Self-explanatory labels + descriptions.** Put the *why* (and any trade-off) in the
  option's description, not cryptic implementation jargon in the question stem — e.g. don't
  put "(git-ignored, not runnable)" in the question; say it plainly in the option.
- **Keep wording stable** across runs so the same decision always reads the same way.

## Multi-Agent System

This project uses a coordinated agent team. **All requests enter through `TcEx-Orchestrator`**, which routes to the appropriate specialist.

```
User Request
  └─► TcEx-Orchestrator  (analyzes, decomposes, delegates)
        ├─► tcex-app-migrator      (TcEx 2/3 → 4 conversions)
        ├─► tcex-app-configuration-specialist  (app_spec.yml, config validation)
        ├─► tcex-app-playbook-engineer     (implementation, bug fixes, new actions)
        ├─► tcex-app-release-reviewer      (release-readiness audit)
        └─► tcex-app-plan-reviewer             (adversarial plan review before approval)
```

For plan-required work the orchestrator runs Discovery (`AskUserQuestion`) when warranted,
writes the plan to `.claude/plans/YYYY-MM-DD/`, then has `tcex-app-plan-reviewer` adversarially
review it (severity-graded findings) at a user-chosen depth — **Skip**, **Quick** (single pass),
**Normal** (≤ 2 rounds), or **Deep Dive** (iterate toward `CLEAN`, ≤ 5 rounds) — **before**
presenting it for approval. Plans carry `## Acceptance Criteria` + `## Human Acceptance Criteria`,
verified and checked off after implementation.

### Routing Guide

| Request type | Primary agent |
| :----------- | :------------ |
| Migrate code from TcEx 2 or 3 | `tcex-app-migrator` |
| Update `app_spec.yml`, add params/outputs, validate config | `tcex-app-configuration-specialist` |
| Add a new action, fix a bug, enhance existing logic | `tcex-app-playbook-engineer` |
| Multi-step work spanning config + implementation | Orchestrator coordinates both |
| Release readiness check, quality audit before tagging | `tcex-app-release-reviewer` |

### Agent Principles

- **Context isolation**: each agent receives only what it needs — no cross-contamination of reasoning between phases.
- **Output to disk**: agents write findings and plans to `.claude/` subdirectories so the orchestrator can read them without re-running the agent.
- **Orchestrator synthesizes**: the orchestrator owns the final response; specialists own their domains.

## Project-Specific Guidance

App identity (name, purpose) and any app-specific conventions — such as custom output/design patterns or vendored dependencies — live in `CLAUDE.local.md`. That file is per-app and is **not** copied between apps. Read it for the specifics of this app.

## TcEx Reference Sources

- **Framework reference**: `.claude/references/tcex/tcex-framework.md`
- **CLI reference**: `.claude/references/tcex/tcex-cli.md`
- **app_spec reference**: `.claude/skills/tcex-app-configure/app_spec_reference.md`

### TcEx 4 Reference Resolution

When an agent needs to ground against the TcEx 4 framework source (planning, validation,
design), use the most exact reference available, in this order:

1. **`deps/tcex`** — *only if it is TcEx 4.x* (the vendored runtime version produced by
   `tcex deps`). On a not-yet-migrated TcEx 2 app this is 2.x — skip it.
2. **`.claude/cache/tcex4-ref/tcex`** — the read-only reference bridge (see
   `tcex-app-project-setup`). Installed `--no-deps`, so it is source-for-reading, **not
   runnable**.
3. If neither tier 1 nor 2 is present, **create the bridge** (tier 2) via the
   `tcex-app-project-setup` reference step — it is the portable fallback. When you need concepts
   rather than source, the framework and app_spec **reference docs above** describe the
   available input/output types and runtime behavior.

Grounding (reading source) must never wait on `tcex deps`. A *runnable* TcEx 4 comes from the
`tcex deps` output (tier 1) at migration time; once it exists, tier 1 wins and tier 2 is
redundant.
