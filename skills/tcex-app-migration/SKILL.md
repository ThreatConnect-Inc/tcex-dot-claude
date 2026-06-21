---
name: tcex-app-migration
description: Run the mechanical phase of a TcEx 2/3 → TcEx 4 migration via a reusable script suite plus the `tcex` CLI. Bootstraps `app_spec.yml`, bumps versions/release notes, regenerates config, pulls TcEx 4 template files, rewrites code patterns (`tcex migrate`), and removes legacy files — stopping at the step-8 audit that hands back to the orchestrator for planning. Use when starting a migration, before the manual step-8 work (app_inputs.py, cast pattern, deprecated removal).
---

# TcEx App Migration — Script-Driven Mechanical Phase

This skill runs the **mechanical phase** of a TcEx 2/3 → 4 migration. Every step that can be
scripted is a small, single-purpose, idempotent script in this directory; a thin driver
(`tcex_migrate_run.py`) sequences them and invokes the two bare `tcex` CLI commands. The driver
covers **steps 2–7** and stops before the **step-8 audit** — the judgment work (Pydantic
`app_inputs.py`, the cast pattern, deprecated-method removal, typing/docstrings) that the
migration specialist hands back to the orchestrator for planning.

> This flow is expected to **evolve** — as missing patterns are found or new tasks are needed,
> add a focused script here and a step to the driver. Keep each script single-purpose.

## The 11-step flow (where this skill fits)

| # | Step | Owner | This skill |
| :- | :--- | :---- | :--------- |
| 1 | Confirm files committed/backed up + warn destructive (`AskUserQuestion`) | Orchestrator (gate 1) | — |
| 2 | Ensure `app_spec.yml` exists | Specialist (phase 1) | `tcex_bootstrap_app_spec.py` |
| 3 | Versions + release notes in `app_spec.yml` | Specialist (phase 1) | `tcex_bump_versions.py` |
| 4 | Regenerate config (`tcex spec-tool`) | Specialist (phase 1) | `tcex_regen_config.py` |
| 5 | `tcex update … --no-prompt` (template files) | Specialist (phase 1) | driver (bare CLI) |
| 6 | `tcex migrate --apply --no-prompt` (code) + decorator-import fixup | Specialist (phase 1) | driver (bare CLI) + `tcex_fix_decorator_imports.py` |
| 7 | Remove legacy files | Specialist (phase 1) | `tcex_cleanup_legacy.py` |
| 8 | **Audit → plan → implement** (cast, deprecated, imports, AST, typing, docstrings) | Specialist audit → Orchestrator plan → Specialist implement | — (judgment) |
| 9 | Pin `tcex` in `requirements.txt` → `>=4.0.0,<4.1.0` | Specialist (phase 2) | `tcex_bump_requirements.py` |
| 10 | `tcex deps` | Specialist (phase 2) | bare CLI |
| 11 | Hand off to `tcex-configuration-specialist` | Orchestrator | — |

## Scripts in this skill

Run each with the project interpreter (`.venv/bin/python …`). All accept `--app-dir PATH`
(default: cwd). **Every mutating script previews by default and makes changes only with
`--apply`** — one consistent, safe-by-default convention across the suite.

| Script | Step | What it does |
| :----- | :--- | :----------- |
| `tcex_migrate_run.py` | 2–7 | **Driver.** Sequences the suite + bare CLI; preview by default, `--apply` to execute, `--from N`, `--to N`. Fails loudly on any non-zero step; runs `py_compile app.py` after steps 6 and 7. |
| `tcex_bootstrap_app_spec.py` | 2 | Ensures `app_spec.yml` exists: no-op if present; else rename legacy `app.yaml`/`app.yml`; else `tcex spec-tool --app-spec --overwrite`; else hard error. |
| `tcex_bump_versions.py` | 3 | Targeted line-anchored edits to `app_spec.yml`: `languageVersion: '3.11'`, `sdkVersion: '4.0.0'` (inserted if absent), patch-bump `programVersion`, append a `releaseNotes` entry. |
| `tcex_regen_config.py` | 4 | Runs `tcex spec-tool --overwrite --install-json --readme-md --tcex-json` (+`--layout-json` for playbook/trigger apps). Never `--app-input`. |
| `tcex_fix_decorator_imports.py` | 6 | **Post-`tcex migrate`.** Repairs decorator imports the CLI can't translate (top-level `from tcex import …`): rewrites the surviving decorators to `from tcex.app.decorator import …`, flags unmappable ones for step-8. Preview by default; `--apply` to write. |
| `tcex_cleanup_legacy.py` | 7 | Removes the frozen legacy set (see below). Preview by default; `--apply` to delete. |
| `tcex_bump_requirements.py` | 9 | Pins the `tcex` line in `requirements.txt` to `tcex>=4.0.0,<4.1.0` **and** removes any `requirements.lock` so `tcex deps` resolves fresh. |

### Driver usage

```bash
# Preview the whole mechanical phase — the default; writes nothing, prints the commands:
.venv/bin/python .claude/skills/tcex-app-migration/tcex_migrate_run.py

# Run it for real:
.venv/bin/python .claude/skills/tcex-app-migration/tcex_migrate_run.py --apply

# Re-run from a specific step after fixing a halt:
.venv/bin/python .claude/skills/tcex-app-migration/tcex_migrate_run.py --apply --from 5
```

The driver passes `--template basic --type playbook` to `tcex update` **unless** `tcex.json`
already sets `template_name`/`template_type` (the CLI rejects the flags when they are present;
a TcEx 2/3 `tcex.json` lacks them, so the flags are passed). It halts on any non-zero exit and
runs `.venv/bin/python -m py_compile app.py` after the code-rewrite (6) and cleanup (7) steps so
a dangling legacy import (`app_lib`/`args`) surfaces immediately.

## Code rewriting is owned by `tcex migrate`

Step 6 runs the real CLI: `tcex migrate --apply --no-prompt` (the unattended path — default
`tcex migrate` only previews). It walks every `.py` file (skipping `deps/`, `.venv/`, `.claude/`,
etc.) and rewrites TcEx 2/3 imports, method calls, and typing forward references to TcEx 4.
There is no separate regex script — the CLI is the single source of truth for pattern
replacement. The dangling-import and any-missed-pattern checks happen in the step-8 audit.

### Decorator imports — the one post-`tcex migrate` fixup (`tcex_fix_decorator_imports.py`)

`tcex migrate` only rewrites the **module-path** decorator-import form
(`from tcex.decorators` → `from tcex.app.decorator`, per `tcex-cli.md`). A TcEx 2 app that imports
decorators from the **top-level package** — `from tcex import OnException, OnSuccess, ReadArg` — has
no rule, so the CLI emits a **truncated, invalid** line (`from tcex.app import`) that fails the
post-step-6 `py_compile` checkpoint and dead-ends the driver. The fixup runs immediately after
`tcex migrate` and before that checkpoint to close the gap:

- **Translatable** decorators (TcEx 4 still ships them at `tcex.app.decorator`:
  `Benchmark, Debug, FailOnOutput, OnException, OnSuccess, Output`) → rewritten to
  `from tcex.app.decorator import …` (or the line is removed if none survive).
- **Unmappable** decorators (`ReadArg` and other TcEx 2-only decorators — no TcEx 4 equivalent) →
  **flagged**, not removed. The repaired import makes `py_compile` (a syntax-only gate) pass while
  the unmappable decorators remain referenced; **removing them and re-expressing their behavior as
  Pydantic input access is step-8** (see below).

## Hard prerequisites baked into the scripts (the "why")

These are load-bearing — do not drop them when the flow evolves:

- **`languageVersion` → `3.11`** (step 3). TcEx 4 tooling validates `languageVersion` against the
  running interpreter; an old value (e.g. `3.6`) makes `tcex deps`/`spec-tool` fail immediately.
- **`sdkVersion` → `4.0.0`** (step 3). `tcex deps` builds `deps/` only when `sdkVersion >= 4.0.0`;
  absent or lower, it builds the legacy `lib_latest/` the TcEx 4 `run.py` does not use.
- **`tcex` pin → `>=4.0.0,<4.1.0`** + **`requirements.lock` removed** (both step 9, by
  `tcex_bump_requirements.py`). `tcex deps` (step 10) prefers a `requirements.lock` over
  `requirements.txt` when one exists, so a stale lock vendors old TcEx 2/3-era packages into
  `deps/` and a stale `tcex` constraint vendors TcEx 2.x. **Ordering invariant:** the lock must be
  gone before `tcex deps` runs. (Lock removal lives here, next to `tcex deps` — not in the step-7
  legacy cleanup — because it is a dependency-resolution concern, not a legacy artifact.)

## What this skill does NOT cover (step-8, manual)

These require the migration specialist's judgment after the driver runs:

- Creating `app_inputs.py` with Pydantic `BaseModel` classes (one model per `tc_action`)
- Adding the `cast('ModelClass', self.in_)` pattern to every action method
- Removing deprecated TcEx 2.x methods (`read_indicator_values()`, etc.)
- **Removing unmappable decorators** (`@ReadArg`, etc.) that `tcex_fix_decorator_imports.py` flagged
  (step 6) and re-expressing their behavior as Pydantic input access / explicit validation
- Resolving dangling legacy imports (`app_lib`/`args`) flagged by the `py_compile` checkpoint
- Typing-hint and docstring accuracy; AST/forward-reference cleanup
- Note: `args.py` is intentionally **not** auto-deleted — a leftover is surfaced for review.
