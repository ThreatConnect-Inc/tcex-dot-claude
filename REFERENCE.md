# Reference — `.claude/` Claude Code Configuration

> Deep reference for the agents, skills, commands, plans, references, and settings. For what this
> project is and how to install/update it, start at **[README.md](README.md)**. Paths below use
> the **deployed** layout — i.e. how the template appears as `.claude/` inside your TcEx App
> project after install (this repo's own root *is* that `.claude/` payload).

Once installed, this configures the Claude Code AI assistant for a **TcEx Playbook App** project. It provides a multi-agent system, skills, slash commands, reference documentation, and session planning infrastructure.

---

## Directory Structure

Layout as **deployed** into a TcEx App project (this repo's root *is* the `.claude/` payload):

```
.claude/
├── agents/                          # Specialist agent definitions
│   ├── tcex-app-orchestrator.md         # Entry point — routes all requests
│   ├── tcex-app-solution-architect.md   # Research & design for new apps and enhancements
│   ├── tcex-app-configuration-specialist.md
│   ├── tcex-app-migrator.md
│   ├── tcex-app-playbook-engineer.md
│   ├── tcex-app-plan-reviewer.md        # Adversarial read-only plan review
│   └── tcex-app-release-reviewer.md
├── commands/                        # Slash commands (invoked as /command-name)
│   ├── pre-commit-run-all.md
│   └── retro.md
├── hooks/                           # Guardrail hooks (wired in settings.json)
│   ├── enforce-venv.sh              # Require .venv/bin/python for project work
│   ├── protect-generated-config.sh  # Block hand-edits of generated config files
│   └── session-start.sh             # One-time bootstrap marker (SessionStart)
├── plans/                           # Implementation plans (written before changes; git-ignored)
│   └── YYYY-MM-DD/YYYYMMDD_<description>.md
├── references/                      # Read-only reference documentation for agents
│   ├── code/
│   │   ├── playbook-testing.md
│   │   └── python/
│   │       └── coding-standards.md
│   └── tcex/
│       ├── tcex-cli.md              # Full tcex CLI reference (all commands)
│       └── tcex-framework.md        # TcEx 4 framework architecture
├── scripts/                         # Shared runtime helpers imported by skill scripts
│   └── skill_io.py
├── skills/                          # Project skills (invoked as /skill-name)
│   ├── tcex-app-build-inputs/       # Secret-safe app_inputs.d local-run fixtures
│   ├── tcex-app-configure/          # Config authoring, validation, spec-tool workflow
│   ├── tcex-app-lint/               # Deterministic TcEx-4 pattern scan (engineer code review)
│   ├── tcex-app-migrate/            # TcEx 2/3 → 4 script-driven mechanical phase
│   ├── tcex-app-plan/               # Deterministic plan-file scaffold (date/branch/frontmatter)
│   ├── tcex-app-review/             # Release readiness + error-message self-serviceability (scripts + judgment)
│   ├── tcex-app-overview/               # Orchestrator intro / capabilities
│   ├── tcex-app-project-scaffold/       # Create-if-missing per-project files
│   ├── tcex-app-project-setup/          # Gated environment bootstrap (uv, .venv, tools)
│   ├── tcex-app-project-status/         # Project status briefing (READY / NOT READY)
│   └── tcex-app-session-start/          # Startup wizard (scaffold → menu → work)
├── patterns/                        # Reusable agent patterns
├── CLAUDE-default.md                # Seed for the project-root CLAUDE.md
├── settings.json                    # Shared base settings (committed)
├── settings.local.json              # Local Claude Code settings/permissions (git-ignored)
├── LICENSE                          # Apache-2.0 (rides along on clone)
├── README.md                        # Project front page (install / update / disclaimer)
└── REFERENCE.md                     # This file — the full reference
```

---

## Agent System

All requests to Claude Code enter through the **orchestrator**, which classifies the work, writes a plan if one is required, and delegates to the right specialist. Specialists write changes to disk and report back; the orchestrator synthesizes the final response.

```
User Request
  └─► tcex-app-orchestrator              (analyzes, plans, delegates, synthesizes)
        ├─► tcex-app-solution-architect       (research, API investigation, design doc)
        ├─► tcex-app-configuration-specialist (app_spec.yml, spec-tool)
        ├─► tcex-app-migrator     (TcEx 2/3 → 4 conversions)
        ├─► tcex-app-playbook-engineer    (app.py, app_inputs.py)
        └─► tcex-app-release-reviewer     (release-readiness audit)
```

### Agents

#### `tcex-app-solution-architect`

Research and design agent for net-new apps and major enhancements. Runs before the orchestrator writes an implementation plan — its output *is* the design that the plan is based on.

**Invoked for:** building a new app from scratch, adding a major integration with an unfamiliar API, or any work where the right action set, input types, and output shapes are not yet known.

**What it does:**
- Reads product documentation from PDF files and web URLs
- Parses OpenAPI/Swagger specs to extract endpoints, request/response shapes, and auth requirements
- Makes live API calls using credentials stored in `.env` to verify real behavior and response shapes
- Maps API data types to TcEx primitives (`String`, `Binary`, `KeyValueArray`, etc.)
- Proposes the `tc_action` set with full input/output tables per action
- Documents auth flow, rate limits, pagination, edge cases, and known limitations

**Output:** A design document scaffolded via `tcex-app-plan` (`--kind design`) at `.claude/plans/YYYY-MM-DD/YYYYMMDD_<name>_design.md`. After user approval, this document is the source of truth for both the configuration specialist (`app_spec.yml`) and the engineer (`app.py`, `app_inputs.py`).

**Credential safety:** Never writes raw credential values to any file. References credentials by environment variable name only (e.g., `$API_KEY`).

**Primary references:** `references/tcex/tcex-framework.md`, `skills/tcex-app-configure/app_spec_reference.md`, `.env` (credentials), documentation provided in the task prompt.

---

#### `tcex-app-orchestrator`

Entry point for every request. Never implements features directly — its role is to understand the request, determine if a plan is needed, delegate to specialists, and produce the final summary.

**Routing logic:**

| Request type | Routed to |
| :----------- | :-------- |
| Migrate code from TcEx 2 or 3 | `tcex-app-migrator` |
| Update `app_spec.yml`, add params/outputs, validate config | `tcex-app-configuration-specialist` |
| Add a new action, fix a bug, enhance logic | `tcex-app-playbook-engineer` |
| Work spanning config + implementation | Both specialists (parallel after plan approval) |
| Release readiness check | `tcex-app-release-reviewer` |

**Plan requirement:** Any change beyond a simple string fix or 1-2 line tweak requires a plan written to `.claude/plans/` and approved by the user before implementation begins. See [Plans](#plans) below.

---

#### `tcex-app-configuration-specialist`

Owns everything in `app_spec.yml`. Knows the full field schema, required vs. optional fields, valid value constraints, and how the spec maps to generated files. Runs `tcex spec-tool` after every `app_spec.yml` change to regenerate `install.json`, `layout.json`, `tcex.json`, and `README.md`.

**Invoked for:** adding/changing params or outputs, updating display conditions, editing release notes, updating labels, versioning, `notePerAction` authoring, and layout changes.

**Workflow:** read → edit → validate with `/tcex-app-configure` script → run spec-tool → validate again → semantic checklist.

**Primary references:** `skills/tcex-app-configure/` (SKILL.md, app_spec_reference.md, schemas), `references/tcex/tcex-cli.md`

---

#### `tcex-app-migrator`

Converts TcEx 2/3 apps and configuration to TcEx 4. Runs the `/tcex-app-migrate` skill's script-driven mechanical phase (steps 2–7: bootstrap `app_spec.yml`, bump versions, regenerate config, `tcex update`, `tcex migrate`, cleanup), performs the read-only step-10 audit, then implements everything that cannot be automated: Pydantic v2 input models, deprecated method removal, and the `self.in_` cast pattern in action methods.

**Runs on the main working tree under a commit-gate** — the orchestrator confirms files are committed/backed up before the destructive phase, and changes are reviewed via `git diff` at each phase (no isolated worktree).

**Primary references:** `references/tcex/tcex-framework.md`, `skills/tcex-app-migrate/`, TcEx 4 source in `.venv`

---

#### `tcex-app-playbook-engineer`

Implements Python logic in `app.py` and `app_inputs.py`. Works exclusively in TcEx 4 patterns. Coordinates with `tcex-app-configuration-specialist` for any `app_spec.yml` changes that accompany implementation work.

**Key constraint:** All action methods accumulate results into shared lists on `self` (e.g. `self.output_md5`). `write_output()` flushes every list. Never write outputs from inside an action method.

**Primary references:** `references/tcex/tcex-framework.md`, `references/code/python/coding-standards.md`, TcEx 4 source in `.venv`

---

#### `tcex-app-release-reviewer`

Audits the app before a release is cut. Drives the `/tcex-app-review` skill (two modes — full release review, and a standalone error-message self-serviceability audit): the scripts surface all mechanical facts, then the agent applies judgment to everything a script cannot rate. Produces a findings report with BLOCKER / WARNING / PASS ratings, writes a gated remediation plan before making any changes, and waits for user approval. When the review is clean, generates the commit message via `/generate-commit-message`.

**Mechanical checks (script):** pre-commit suite, JSON schema validation, `programVersion` bump vs. `main`, and an inventory of every `@OnException` / `@OnSuccess` / `self.tcex.exit.exit()` path plus exception anti-patterns (bare `except`, `try/except/pass`, broad `except Exception`, `log.error` in an except block).

**Judgment checks (agent):** exit-message actionability (can a user self-service from it?), `notePerAction` and `note` quality, version/release-note alignment, `deprecatesApps`, label coverage, `appId` validity — the 11-item `app_spec.yml` semantic checklist — plus classifying each caught exception (user-addressable vs not) and recommending self-serviceable messages.

The skill's **self-serve audit** mode runs by default inside every release review and can also be invoked **standalone** (not tied to a release) to inventory caught exceptions and recommend more self-serviceable error messages, writing its own gated remediation plan.

**Primary references:** `skills/tcex-app-review/`, `skills/tcex-app-configure/app_spec_reference.md`, `references/code/python/coding-standards.md`

---

## Skills

Skills are project-level capabilities invoked as `/skill-name`. Unlike slash commands (which are instruction-only), skills can package runnable scripts alongside their `SKILL.md`. Skills in `skills/` are part of the distributable `.claude/` package — external users get the same scripts and workflows without needing separate tool installations.

### `/tcex-app-migrate`

**Location:** `skills/tcex-app-migrate/`

Runs the **script-driven mechanical phase** (steps 2–7) of a TcEx 2/3 → 4 migration: a suite of
small, single-purpose, idempotent scripts plus a thin driver. Code-pattern rewriting is delegated
to the real `tcex migrate --apply --no-prompt` CLI (there is no custom regex script).

**The script suite (each: `--app-dir PATH`; every mutating script previews by default and makes
changes only with `--apply`):**
- `tcex_migrate_run.py` — driver; sequences steps 2–7, fails loudly on any non-zero step, runs
  `py_compile app.py` after steps 6 and 7; preview by default, `--apply` to execute, `--from N`, `--to N`
- `tcex_bootstrap_app_spec.py` (2), `tcex_bump_versions.py` (3), `tcex_fix_decorator_imports.py`
  (post-6), `tcex_cleanup_legacy.py` (7, `--apply` to delete), `tcex_bump_requirements.py` (9).
  Step 4 (regenerate config) runs the `tcex-app-configure` skill's `tcex_regen_config.py` — the
  driver calls it cross-skill, since regeneration is a configuration concern.

**Usage:**
```bash
# Preview the whole mechanical phase — the default; writes nothing
.venv/bin/python .claude/skills/tcex-app-migrate/tcex_migrate_run.py

# Run it
.venv/bin/python .claude/skills/tcex-app-migrate/tcex_migrate_run.py --apply
```

**What it does NOT handle** (manual steps that remain the migration specialist's job):
- Creating `app_inputs.py` with Pydantic `BaseModel` classes
- Adding the `cast('ModelClass', self.in_)` pattern to every action method
- Converting `install.json` → `app_spec.yml`
- Removing deprecated TcEx 2.x methods

---

### `/tcex-app-configure`

**Location:** `skills/tcex-app-configure/`

Complete workflow for authoring, validating, and regenerating TcEx app configuration. Covers the `app_spec.yml` field reference, semantic validation checklist, JSON schema validation script, and the exact `tcex spec-tool` invocation.

**`tcex_validate.py` — validation script:**
- Auto-installs `check-jsonschema` into `.venv` if absent
- Validates all 4 config files in a single pass
- Skips files that don't exist (e.g., `layout.json` on non-Playbook apps)
- Enforces deterministic **cross-field rules** the JSON schema cannot express: `notePerAction`
  completeness (every `tc_action` `validValue` has an exact-match entry, no stale entries) and
  `deprecatesApps`-per-major. These FAIL even when the schema passes (both fields are schema-optional).
- `--pre-spec-tool` flag: only validate `app_spec.yml` (use before running spec-tool)
- `--app-dir PATH` for external use

```bash
# Before spec-tool (validate app_spec.yml only)
.venv/bin/python .claude/skills/tcex-app-configure/tcex_validate.py --pre-spec-tool

# After spec-tool (validate all present files)
.venv/bin/python .claude/skills/tcex-app-configure/tcex_validate.py
```

**Exit codes:** 0 = all pass, 1 = at least one fails.

**`tcex_regen_config.py` — regenerate derived files:** assembles the correct `tcex spec-tool` flag set for the app (always `--overwrite --install-json --readme-md --tcex-json`; adds `--layout-json` only for playbook/trigger apps; never `--app-input`) and runs it. Preview by default, `--apply` to run. The config workflow's step 4 and the migration driver's step 4 both call it (regeneration is a configuration concern, so it lives here, not in the migrate skill).

**`app_spec_reference.md`** — the complete `app_spec.yml` field reference: all top-level fields, section structure, param types and defaults, output variable types, features, display condition syntax, organization/feed/service app fields, runtime level reference, and edge cases.

**`schemas/`** — JSON Schema files for all 4 config files, co-located with the validation script so the skill is fully self-contained.

---

### `/tcex-app-lint`

**Location:** `skills/tcex-app-lint/`

The deterministic half of the `tcex-app-playbook-engineer`'s code review. Splits review into a script (fixed anti-patterns) and the agent (judgment — logic, design, framework correctness). Complements `ruff` (style); this checks TcEx-4 framework conformance.

**`tcex_lint.py` — TcEx-4 pattern scanner:** greps the app's hand-written `.py` files (skipping `deps/`, `.venv/`, `.claude/`, build dirs, and the regenerated `run.py`/`playbook_app.py`) for unambiguous TcEx 2/3 leaks — wrong import paths, `field_types` (plural), `self.tcex.exit(` vs `.exit.exit(`, `self.tcex.log.` vs `self.log.`, `tcex.playbook.read/write`, the `Args` class, module-level `tcex = TcEx()` — and reports each as `file:line` + a fix. Exit `1` if any found. Scoped to avoid false positives on the correct forms.

```bash
.venv/bin/python .claude/skills/tcex-app-lint/tcex_lint.py [--app-dir /path/to/app]
```

**`SKILL.md`** lists what stays the engineer's judgment (the scanner does not check these): a missing `cast('Model', self.in_)`, output-variable ↔ `app_spec.yml` alignment, `| None = None` on non-required inputs, and whether exception handling/logic is sound.

---

### `/tcex-app-review`

**Location:** `skills/tcex-app-review/`

Reviews a TcEx app for **release readiness** and **error-message self-serviceability**. Built on the skill-wide rule that **deterministic work runs in a script and all judgment is the model's**: two scripts surface facts; the `tcex-app-release-reviewer` agent rates quality and writes a gated remediation plan. Two modes — a full **release review**, and a **self-serve audit** (run by default inside a release review, and also standalone).

**`tcex_check_release.py` — release-readiness mechanical checks:**

| Category | What it checks |
| :------- | :------------- |
| Pre-commit | Runs `.venv/bin/pre-commit run --all-files`; reports failed hooks |
| Schema validation | Delegates to `tcex-app-configure/tcex_validate.py` for all config files |
| Version hygiene | Compares `programVersion` against `main` / `origin/main`; FAIL if not bumped |
| Exception / exit audit | Inventories every `@OnException`, `@OnSuccess`, and `self.tcex.exit.exit()`; flags anti-patterns (bare `except`, `try/except/pass`, broad `except Exception`, `log.error`/`warning`/`debug` inside an except block) |

Exit codes: 0 = passed (warnings allowed), 1 = a FAIL (pre-commit, schema, version not bumped, or a BLOCKER anti-pattern).

**`tcex_check_self_serve.py` — caught-exception self-serviceability inventory:** walks the app's `.py` files (reusing the release-check skip set), inventories every `except` clause keyed per-clause, and records: `except_type` (specific/broad/bare), the surfaced `messages` (each `literal` or `<dynamic: …>`, one-hop local-string resolution), `logs_traceback`, a `guard_hint` (remote-ingestion / input-validation / internal), and a generic-message triage flag. Exit codes: 0 = nothing flagged generic, 1 = ≥1 flagged; a missing `log.exception` is a reported fact but never gates the exit code.

```bash
# Release-readiness checks                          # Self-serviceability inventory
.venv/bin/python .claude/skills/tcex-app-review/tcex_check_release.py
.venv/bin/python .claude/skills/tcex-app-review/tcex_check_self_serve.py
# both accept --json and --app-dir /path/to/app
```

**`SKILL.md`** carries the judgment layer the scripts cannot automate: the exit-message quality rubric (R2), the exception anti-pattern table (R3), the 11-item `app_spec.yml` semantic checklist (R4), the self-serve exception classification + message-recommendation convention, the gated remediation-plan format, and the final `/generate-commit-message` step. It points at `references/code/python/coding-standards.md` (Error Handling) for the `[Action Required]` message convention rather than duplicating it.

---

### `/tcex-app-plan`

**Location:** `skills/tcex-app-plan/`

The deterministic half of plan creation, used by the `tcex-app-orchestrator` (implementation plans), the `tcex-app-release-reviewer` (remediation plans), and the `tcex-app-solution-architect` (design docs). Splits plan authoring into a script (fixed-step scaffold) and the agent (judgment — the plan's actual content).

**`tcex_plan_new.py` — plan scaffold script:** computes the UTC date/timestamp, derives the branch by reading `.git/HEAD` **directly** (never invokes `git`, so no hooks/fsmonitor/branch creation), `mkdir -p`s `.claude/plans/<date>/`, and writes `<YYYYMMDD>_<slug>.md` with filled frontmatter (`date`, `prompt`, `branch`, `affected_areas`, `requires_spec_regen`, `status: draft`; plus `revision: 0` for the orchestrator kind) plus an empty body skeleton. Prints the path; exits `1` without overwriting an existing file. `--kind` selects the skeleton:

- **`orchestrator`** (default) — implementation plan (Goal / Files affected / Approach / Acceptance Criteria / Human Acceptance Criteria).
- **`release-review`** — `tcex-app-review` remediation plan (Audit Results / Remediation Steps / Self-Serve Error-Message Fixes).
- **`design`** — `tcex-app-solution-architect` design doc (git-free frontmatter — `type: design`, no `branch`; Purpose / API Overview / Proposed Actions / Action Detail / …).

```bash
.venv/bin/python .claude/skills/tcex-app-plan/tcex_plan_new.py \
  --name add_encode_action --prompt "add an Encode action" \
  --affected-areas app_spec,implementation [--requires-spec-regen] [--kind release-review]
```

The calling agent then fills the body and drives the `draft → approved` transition (and, for the orchestrator, review rounds) — the judgment the script does not touch.

---

## Commands

Slash commands are invoked in the Claude Code chat as `/command-name`. Each command file in `commands/` defines a multi-step procedure the agent follows.

### `/pre-commit-run-all`

Runs the full pre-commit hook suite against all tracked files, then writes a remediation plan for any issues that require manual fixes.

**When to use:** Before committing — ensures linting, formatting, security scans, and syntax checks all pass.

**Hook types:**

| Category | Hooks |
| :------- | :---- |
| Auto-fix | `end-of-file-fixer`, `mixed-line-ending`, `trailing-whitespace`, `pretty-format-json`, `requirements-txt-fixer`, `pyupgrade`, `ruff-check`, `ruff-format` |
| Validation | `check-ast`, `check-json`, `check-yaml`, `check-toml`, `check-merge-conflict`, `check-builtin-literals`, `check-docstring-first`, `check-added-large-files`, `check-symlinks`, `debug-statements` |
| Security | `detect-aws-credentials`, `detect-private-key`, `bandit`, `pip-audit` |
| Guard | `no-commit-to-branch` (blocks commits directly to `main` or `qa`) |

Auto-fix hooks modify files in place — those files must be re-staged. If manual fixes are needed, a plan is written to `.claude/plans/pre-commit-fixes.md`.

---

### `/retro`

End-of-session review. Scans the conversation for knowledge, conventions, friction points, and automation candidates, filters out anything ephemeral or already documented, then persists what's worth keeping to the right location.

**When to use:** At the end of a work session before closing the conversation.

**Writes to:** `CLAUDE.md`, agent files in `agents/`, reference files in `references/`, or project memory — whichever is the right home for each piece of knowledge. Does not commit changes.

---

## Plans

The `plans/` directory holds implementation plans written by the orchestrator before any non-trivial change is made. Plans are the approval gate: no specialist implements anything until the user approves the plan.

### When a plan is required

| Change type | Plan required? |
| :---------- | :------------- |
| Typo, label, string change | No |
| 1–2 line code change, no architectural impact | No |
| New `tc_action`, new files, multi-file edits, `app_spec.yml` changes, migration | **Yes** |

### Plan file format

Filename: `YYYYMMDD_<short_descriptive_name>.md` (e.g. `20260505_add_analyze_file_action.md`)

Every plan opens with YAML frontmatter:

```yaml
---
date: YYYY-MM-DDTHH:MM:SSZ
prompt: "<the user's exact request>"
branch: "<current git branch>"
affected_areas: [app_spec, implementation, migration]
requires_spec_regen: false
status: draft        # updated to "approved" when user approves
---
```

The body covers: goal, files affected, approach/steps, and open questions or risks.

### Plan lifecycle

1. Orchestrator writes plan → **offers an adversarial `tcex-app-plan-reviewer` gate at a user-chosen depth** → presents it to user → asks **"Implement the plan?"**
2. User approves → orchestrator updates `status: draft` → `status: approved`
3. Specialists implement per the approved plan
4. Plan file remains as a permanent record of the decision

The optional review gate is **tiered** — the chosen depth sets the round cap: **Skip** (no review), **Quick** (single pass, no re-review), **Normal** (≤ 2 rounds), or **Deep Dive** (iterate toward a `CLEAN` verdict, ≤ 5 rounds). The orchestrator suggests a tier matching the change's risk; the user may override.

Migration plans follow the same process but run on the main working tree under a commit-gate (the orchestrator confirms files are committed/backed up before the destructive phase) plus a second approval gate on the step-10 plan, with a `git diff` review at each phase.

---

## References

The `references/` directory contains read-only factual documentation that agents consult during their work. Reference files contain **facts** (CLI flags, framework API signatures, type mappings) — not behavioral rules. Rules belong in agent files. Configuration-specific reference material (the `app_spec.yml` field reference and JSON schemas) lives in `skills/tcex-app-configure/` as part of that skill's self-contained package.

### `references/tcex/`

| File | Contents | Used by |
| :--- | :------- | :------ |
| `tcex-framework.md` | TcEx 4 framework architecture — `PlaybookApp` base class, input handling, output methods, exit codes, session lifecycle | playbook engineer, migration specialist, solution architect |
| `tcex-cli.md` | Full `tcex` CLI reference — all subcommands and flags, including `spec-tool`, `deps`, `run`, `package`, `deploy`, `migrate` | all agents |

### `references/code/`

| File | Contents |
| :--- | :------- |
| `python/coding-standards.md` | Python coding standards for this project — OOP design, logging, error handling, type annotations, exception message style |
| `playbook-testing.md` | Playbook app testing reference — `tcex_testing` pytest framework, profile structure, test runner setup, assertion patterns |

---

## Settings

`settings.local.json` configures Claude Code's local behavior for this project — allowed shell commands, MCP server connections, and other project-specific permissions. This file is not committed.
