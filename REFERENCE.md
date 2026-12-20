# Reference — the `tcex` Claude Code Plugin

> Deep reference for the agents, skills, commands, plans, references, and settings. For what this
> project is and how to install/update it, start at **[README.md](README.md)**. Paths below are
> relative to the **plugin root** (this repository's root) unless they start with `.claude/` or
> name a project-root file — those are in **your TcEx App project**.

Once installed, the plugin configures the Claude Code AI assistant for a **TcEx Playbook App** project. It provides a multi-agent system, skills, slash commands, reference documentation, and session planning infrastructure.

Everything is namespaced with the plugin name `tcex`: skills are invoked as `/tcex:<skill-name>`, commands as `/tcex:<command-name>`, and agents are addressed as `tcex:<agent-name>`.

---

## Directory Structure

### The plugin (this repository — installed and updated by Claude Code)

```
tcex-dot-claude/
├── .claude-plugin/
│   ├── plugin.json                  # Plugin manifest (name: tcex)
│   └── marketplace.json             # Single-plugin marketplace (name: tcex-dot-claude, source ./)
├── agents/                          # Specialist agent definitions
│   ├── orchestrator.md              # Entry point — routes all requests
│   ├── architect.md                 # Research & design for new apps and enhancements
│   ├── spec-specialist.md
│   ├── migrator.md
│   ├── engineer.md
│   ├── plan-reviewer.md             # Adversarial read-only plan review
│   └── release-reviewer.md
├── commands/                        # Slash commands (invoked as /tcex:command-name)
│   ├── pre-commit.md
│   └── retro.md
├── hooks/                           # Guardrail hooks
│   ├── hooks.json                   # Wires the hooks below (PreToolUse, SessionStart)
│   ├── lib.sh                       # Shared helpers — project root + the TcEx-app guard
│   ├── enforce-venv.sh              # Require .venv/bin/python for project work; block `uv run` once a .venv exists
│   ├── guard-deps-dir.sh            # Block hand-built installs into deps/ and deps_tests/
│   ├── protect-generated-config.sh  # Block hand-edits of generated config files
│   ├── guard-fixture-secrets.sh     # Keep literal secrets out of app_inputs.d fixtures
│   └── session-start.sh             # One-time bootstrap marker + startup-wizard nudge (SessionStart)
├── references/                      # Read-only reference documentation for agents
│   ├── code/
│   │   ├── playbook-testing.md
│   │   └── python/
│   │       └── coding-standards.md
│   └── tcex/
│       ├── tcex-cli.md              # Full tcex CLI reference (all commands)
│       └── tcex-framework.md        # TcEx 4 framework architecture
├── patterns/                        # Reusable ThreatConnect API snippets (one file per operation)
├── scripts/                         # Shared runtime helpers imported by skill scripts
│   └── skill_io.py
├── skills/                          # Plugin skills (invoked as /tcex:skill-name)
│   ├── test-inputs/                 # Secret-safe app_inputs.d local-run fixtures
│   ├── spec-sync/                   # Config authoring, validation, spec-tool workflow
│   ├── lint-patterns/               # Deterministic TcEx-4 pattern scan (engineer code review)
│   ├── migrate-to-v4/               # TcEx 2/3 → 4 script-driven mechanical phase
│   ├── plan/                        # Deterministic plan-file scaffold (date/branch/frontmatter)
│   ├── release-check/               # Release readiness + error-message self-serviceability (scripts + judgment)
│   ├── help/                        # Orchestrator intro / capabilities
│   ├── project-init/                # Sync/create the per-project files
│   ├── env-setup/                   # Gated environment bootstrap (uv, .venv, tools)
│   ├── env-check/                   # Project status briefing (READY / NOT READY), incl. local/CI parity checks
│   └── start/                       # Startup wizard (scaffold → menu → work)
├── templates/                       # Copied into the app by the scaffolder
│   ├── CLAUDE-default.md            # Source of the project-root CLAUDE.md
│   └── settings.json                # Seed for the app's .claude/settings.json
├── CONTRIBUTING.md                  # Authoring guide for working on the plugin
├── LICENSE                          # Apache-2.0
├── README.md                        # Project front page (install / update / disclaimer)
└── REFERENCE.md                     # This file — the full reference
```

### The project side (in your TcEx App — owned by the app)

```
<app>/
├── CLAUDE.md                        # Synced from the plugin's templates/CLAUDE-default.md
├── CLAUDE.local.md                  # This app's identity and conventions (never overwritten)
└── .claude/
    ├── settings.json                # Shared project settings, owned by the plugin (committed)
    ├── tcex-settings-base.json      # Baseline: the settings template last applied (committed)
    ├── settings.json.bak            # Previous settings.json, saved by a settings sync (not committed)
    ├── settings.local.json          # Your local Claude Code settings/permissions (not committed)
    ├── plans/                       # Implementation plans (written before changes; not committed)
    │   └── YYYY-MM-DD/YYYYMMDD_<description>.md
    ├── cache/                       # Read-only caches, e.g. tcex4-ref (not committed)
    └── .initialized                 # One-time session-start marker (not committed)
```

### Project scaffold behavior

The `/tcex:project-init` skill (run silently by the startup wizard) writes the project-side files:

| Item | Source | Behavior |
| :--- | :----- | :------- |
| `CLAUDE.md` (project root) | `templates/CLAUDE-default.md` | Synced: created when missing, refreshed when it has drifted from the template, left as-is when identical |
| `CLAUDE.local.md` (project root) | empty | Created when missing; never overwritten |
| `.claude/` | — | Directory created when missing |
| `.claude/settings.json` | `templates/settings.json` | Created when missing. An existing file is compared with the template on every run: no difference → `exists`; a difference → `drift`, reported with the change list and **not modified**. With `--sync-settings` (run by the skill only after the user says yes) the template is merged in. A warning is reported when the file does not set `"agent": "tcex:orchestrator"`, and a file that is not valid JSON is never modified |
| `.claude/tcex-settings-base.json` | `templates/settings.json` | The baseline: written whenever the scaffolder writes `settings.json` (create or sync). Records the template last applied |
| `.claude/settings.json.bak` | the previous `settings.json` | Written by a settings sync, replacing any older `.bak` |
| `.claude/settings.local.json` | `{}` | Created when missing; never overwritten |

**Settings merge.** The plugin owns `.claude/settings.json`; developers put their own settings in `.claude/settings.local.json`. A sync is a three-way merge of the baseline, the project's file, and the new template (logic in `scripts/settings_merge.py`):

| Kind | When | Result |
| :--- | :--- | :----- |
| `add` | The template has a key or list entry the project lacks | Added (lists of scalars such as `permissions.allow` are sets; new entries are appended) |
| `update` | The template changed a value and the project still has the baseline value | Template value |
| `remove` | The template dropped a key or list entry that is in the baseline, and the project had not changed it | Removed |
| `conflict` | The project's value differs from both the baseline and the template | **Template value wins**; reported first, and the old file is kept as `.bak` |
| `kept` | The template dropped a key the project had changed | Left in place, no longer managed; informational |

Keys and list entries only the project has are always kept and never reported. Without a usable baseline the merge is additive: nothing is removed, and every differing value is a conflict. `/tcex:env-check` reports drift at `INFO`, which never changes its verdict.

When the scaffold has just created or synced `.claude/settings.json`, the session must be restarted before the orchestrator becomes the default agent or the new settings apply. `.claude/plans/` and `.claude/cache/` are created later, by the skills that write to them.

### Hooks

The hooks are declared in `hooks/hooks.json` and run from the plugin (`${CLAUDE_PLUGIN_ROOT}/hooks/…`, which is an environment variable inside hook processes). Each one sources `hooks/lib.sh` and **does nothing unless the project root holds `app_spec.yml`, `install.json`, or `tcex.json`**, so a user-scope install is inert outside TcEx Apps.

| Hook | Event | What it does |
| :--- | :---- | :----------- |
| `enforce-venv.sh` | `PreToolUse` (`Bash`) | Once a project `.venv` exists, requires `.venv/bin/python` / `.venv/bin/<tool>` for project work: blocks a bare `python`/`python3` that runs code (including the `tcex_init.py` and `tcex_status.py` scripts) and `uv run`. Before a `.venv` exists, everything is allowed. `uv venv`, `uv pip`, and version/help checks are never blocked |
| `guard-deps-dir.sh` | `PreToolUse` (`Bash`) | Blocks a `pip`/`python -m pip`/`uv pip` install whose `--target`/`-t` is `deps/` or `deps_tests/`. Those directories are built only by `.venv/bin/tcex deps` from `requirements.lock` |
| `protect-generated-config.sh` | `PreToolUse` (`Write`, `Edit`, `MultiEdit`) | Blocks hand-edits of files generated by `tcex spec-tool` |
| `guard-fixture-secrets.sh` | `PreToolUse` (`Write`, `Edit`, `MultiEdit`) | Keeps literal secrets out of `app_inputs.d` fixtures |
| `session-start.sh` | `SessionStart` | Runs one-time per-project setup and drops the `.claude/.initialized` marker in the app; on a brand-new session (not resume, clear, compact, or fork), asks Claude to run the startup wizard (`tcex:start`) unless the first message is already a specific task or question |

---

## Agent System

Agent names below are shown without the namespace; address them as `tcex:<name>` (for example `tcex:orchestrator`). All requests to Claude Code enter through the **orchestrator** (the project's default agent, set by the app's `.claude/settings.json`), which classifies the work, writes a plan if one is required, and delegates to the right specialist. Specialists write changes to disk and report back; the orchestrator synthesizes the final response.

```
User Request
  └─► orchestrator                (analyzes, plans, delegates, synthesizes)
        ├─► architect             (research, API investigation, design doc)
        ├─► spec-specialist       (app_spec.yml, spec-tool)
        ├─► migrator              (TcEx 2/3 → 4 conversions)
        ├─► engineer              (app.py, app_inputs.py)
        └─► release-reviewer      (release-readiness audit)
```

### Agents

#### `architect`

Research and design agent for net-new apps and major enhancements. Runs before the orchestrator writes an implementation plan — its output *is* the design that the plan is based on.

**Invoked for:** building a new app from scratch, adding a major integration with an unfamiliar API, or any work where the right action set, input types, and output shapes are not yet known.

**What it does:**
- Reads product documentation from PDF files and web URLs
- Parses OpenAPI/Swagger specs to extract endpoints, request/response shapes, and auth requirements
- Makes live API calls using credentials stored in `.env` to verify real behavior and response shapes
- Maps API data types to TcEx primitives (`String`, `Binary`, `KeyValueArray`, etc.)
- Proposes the `tc_action` set with full input/output tables per action
- Documents auth flow, rate limits, pagination, edge cases, and known limitations

**Output:** A design document scaffolded via the `tcex:plan` skill (`--kind design`) at the app's `.claude/plans/YYYY-MM-DD/YYYYMMDD_<name>_design.md`. After user approval, this document is the source of truth for both the configuration specialist (`app_spec.yml`) and the engineer (`app.py`, `app_inputs.py`).

**Credential safety:** Never writes raw credential values to any file. References credentials by environment variable name only (e.g., `$API_KEY`).

**Primary references:** `references/tcex/tcex-framework.md`, `skills/spec-sync/app_spec_reference.md`, `.env` (credentials), documentation provided in the task prompt.

---

#### `orchestrator`

Entry point for every request. Never implements features directly — its role is to understand the request, determine if a plan is needed, delegate to specialists, and produce the final summary.

**Routing logic:**

| Request type | Routed to |
| :----------- | :-------- |
| Migrate code from TcEx 2 or 3 | `migrator` |
| Update `app_spec.yml`, add params/outputs, validate config | `spec-specialist` |
| Add a new action, fix a bug, enhance logic | `engineer` |
| Work spanning config + implementation | Both specialists (parallel after plan approval) |
| Release readiness check | `release-reviewer` |

**Plan requirement:** Any change beyond a simple string fix or 1-2 line tweak requires a plan written to the app's `.claude/plans/` and approved by the user before implementation begins. See [Plans](#plans) below.

---

#### `spec-specialist`

Owns everything in `app_spec.yml`. Knows the full field schema, required vs. optional fields, valid value constraints, and how the spec maps to generated files. Runs `tcex spec-tool` after every `app_spec.yml` change to regenerate `install.json`, `layout.json`, `tcex.json`, and `README.md`.

**Invoked for:** adding/changing params or outputs, updating display conditions, editing release notes, updating labels, versioning, `notePerAction` authoring, and layout changes.

**Workflow:** read → edit → validate with the `/tcex:spec-sync` script → run spec-tool → validate again → semantic checklist.

**Primary references:** `skills/spec-sync/` (SKILL.md, app_spec_reference.md, schemas), `references/tcex/tcex-cli.md`

---

#### `migrator`

Converts TcEx 2/3 apps and configuration to TcEx 4. Runs the `/tcex:migrate-to-v4` skill's script-driven mechanical phase (steps 2–7: bootstrap `app_spec.yml`, bump versions, regenerate config, `tcex update`, `tcex migrate`, cleanup), performs the read-only step-10 audit, then implements everything that cannot be automated: Pydantic v2 input models, deprecated method removal, and the `self.in_` cast pattern in action methods.

**Runs on the main working tree under a commit-gate** — the orchestrator confirms files are committed/backed up before the destructive phase, and changes are reviewed via `git diff` at each phase (no isolated worktree).

**Primary references:** `references/tcex/tcex-framework.md`, `skills/migrate-to-v4/`, TcEx 4 source in `.venv`

---

#### `engineer`

Implements Python logic in `app.py` and `app_inputs.py`. Works exclusively in TcEx 4 patterns. Coordinates with `spec-specialist` for any `app_spec.yml` changes that accompany implementation work.

**Key constraint:** All action methods accumulate results into shared lists on `self` (e.g. `self.output_md5`). `write_output()` flushes every list. Never write outputs from inside an action method.

**Primary references:** `references/tcex/tcex-framework.md`, `references/code/python/coding-standards.md`, `patterns/<Name>.md` (reusable ThreatConnect API snippets), TcEx 4 source in `.venv`

---

#### `release-reviewer`

Audits the app before a release is cut. Drives the `/tcex:release-check` skill (two modes — full release review, and a standalone error-message self-serviceability audit): the scripts surface all mechanical facts, then the agent applies judgment to everything a script cannot rate. Produces a findings report with BLOCKER / WARNING / PASS ratings, writes a gated remediation plan before making any changes, and waits for user approval. When the review is clean, generates the commit message via the global `/generate-commit-message` skill (not part of this plugin).

**Mechanical checks (script):** pre-commit suite, JSON schema validation, `programVersion` bump vs. `main`, and an inventory of every `@OnException` / `@OnSuccess` / `self.tcex.exit.exit()` path plus exception anti-patterns (bare `except`, `try/except/pass`, broad `except Exception`, `log.error` in an except block).

**Judgment checks (agent):** exit-message actionability (can a user self-service from it?), `notePerAction` and `note` quality, version/release-note alignment, `deprecatesApps`, label coverage, `appId` validity — the 11-item `app_spec.yml` semantic checklist — plus classifying each caught exception (user-addressable vs not) and recommending self-serviceable messages.

The skill's **self-serve audit** mode runs by default inside every release review and can also be invoked **standalone** (not tied to a release) to inventory caught exceptions and recommend more self-serviceable error messages, writing its own gated remediation plan.

**Primary references:** `skills/release-check/`, `skills/spec-sync/app_spec_reference.md`, `references/code/python/coding-standards.md`

---

## Skills

Skills are plugin capabilities invoked as `/tcex:<skill-name>`. Unlike slash commands (which are instruction-only), skills can package runnable scripts alongside their `SKILL.md`. Skills in `skills/` ship with the plugin — every user gets the same scripts and workflows without needing separate tool installations.

**How the scripts are addressed.** Inside a `SKILL.md`, a skill's own scripts are written as `${CLAUDE_SKILL_DIR}/<script>.py`, and other plugin files as `${CLAUDE_PLUGIN_ROOT}/…`; Claude Code substitutes both when it loads the skill. They are **not** shell environment variables in a Bash tool call, so don't type them yourself — invoke the skill. The usage blocks below show the commands as the skill runs them, from the app's project root. Skills that run their own scripts pre-approve them with `allowed-tools` in their frontmatter.

### `/tcex:migrate-to-v4`

**Location:** `skills/migrate-to-v4/`

Runs the **script-driven mechanical phase** (steps 2–7) of a TcEx 2/3 → 4 migration: a suite of
small, single-purpose, idempotent scripts plus a thin driver. Code-pattern rewriting is delegated
to the real `tcex migrate --apply --no-prompt` CLI (there is no custom regex script).

**The script suite (each: `--app-dir PATH`; every mutating script previews by default and makes
changes only with `--apply`):**
- `tcex_migrate_run.py` — driver; sequences steps 2–7, fails loudly on any non-zero step, runs
  `py_compile app.py` after steps 6 and 7; preview by default, `--apply` to execute, `--from N`, `--to N`
- `tcex_bootstrap_app_spec.py` (2), `tcex_bump_versions.py` (3), `tcex_fix_decorator_imports.py`
  (post-6), `tcex_cleanup_legacy.py` (7, `--apply` to delete), `tcex_bump_requirements.py` (9).
  Step 4 (regenerate config) runs the `tcex:spec-sync` skill's `tcex_regen_config.py` — the
  driver calls it cross-skill, since regeneration is a configuration concern.

**Usage:**
```bash
# Preview the whole mechanical phase — the default; writes nothing
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_migrate_run.py

# Run it
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_migrate_run.py --apply
```

**What it does NOT handle** (manual steps that remain the migration specialist's job):
- Creating `app_inputs.py` with Pydantic `BaseModel` classes
- Adding the `cast('ModelClass', self.in_)` pattern to every action method
- Converting `install.json` → `app_spec.yml`
- Removing deprecated TcEx 2.x methods

---

### `/tcex:spec-sync`

**Location:** `skills/spec-sync/`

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
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_validate.py --pre-spec-tool

# After spec-tool (validate all present files)
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_validate.py
```

**Exit codes:** 0 = all pass, 1 = at least one fails.

**`tcex_regen_config.py` — regenerate derived files:** assembles the correct `tcex spec-tool` flag set for the app (always `--overwrite --install-json --readme-md --tcex-json`; adds `--layout-json` only for playbook/trigger apps; never `--app-input`) and runs it. Preview by default, `--apply` to run. The config workflow's step 4 and the migration driver's step 4 both call it (regeneration is a configuration concern, so it lives here, not in the migrate skill).

**`app_spec_reference.md`** — the complete `app_spec.yml` field reference: all top-level fields, section structure, param types and defaults, output variable types, features, display condition syntax, organization/feed/service app fields, runtime level reference, and edge cases.

**`schemas/`** — JSON Schema files for all 4 config files, co-located with the validation script so the skill is fully self-contained.

---

### `/tcex:lint-patterns`

**Location:** `skills/lint-patterns/`

The deterministic half of the `tcex:engineer`'s code review. Splits review into a script (fixed anti-patterns) and the agent (judgment — logic, design, framework correctness). Complements `ruff` (style); this checks TcEx-4 framework conformance.

**`tcex_lint.py` — TcEx-4 pattern scanner:** greps the app's hand-written `.py` files (skipping `deps/`, `.venv/`, `.claude/`, build dirs, and the regenerated `run.py`/`playbook_app.py`) for unambiguous TcEx 2/3 leaks — wrong import paths, `field_types` (plural), `self.tcex.exit(` vs `.exit.exit(`, `self.tcex.log.` vs `self.log.`, `tcex.playbook.read/write`, the `Args` class, module-level `tcex = TcEx()` — and reports each as `file:line` + a fix. Exit `1` if any found. Scoped to avoid false positives on the correct forms.

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_lint.py [--app-dir /path/to/app]
```

**`SKILL.md`** lists what stays the engineer's judgment (the scanner does not check these): a missing `cast('Model', self.in_)`, output-variable ↔ `app_spec.yml` alignment, `| None = None` on non-required inputs, and whether exception handling/logic is sound.

---

### `/tcex:release-check`

**Location:** `skills/release-check/`

Reviews a TcEx app for **release readiness** and **error-message self-serviceability**. Built on the skill-wide rule that **deterministic work runs in a script and all judgment is the model's**: two scripts surface facts; the `tcex:release-reviewer` agent rates quality and writes a gated remediation plan. Two modes — a full **release review**, and a **self-serve audit** (run by default inside a release review, and also standalone).

**`tcex_check_release.py` — release-readiness mechanical checks:**

| Category | What it checks |
| :------- | :------------- |
| Pre-commit | Runs `.venv/bin/pre-commit run --all-files`; reports failed hooks |
| Schema validation | Delegates to `spec-sync/tcex_validate.py` for all config files |
| Version hygiene | Compares `programVersion` against `main` / `origin/main`; FAIL if not bumped |
| Exception / exit audit | Inventories every `@OnException`, `@OnSuccess`, and `self.tcex.exit.exit()`; flags anti-patterns (bare `except`, `try/except/pass`, broad `except Exception`, `log.error`/`warning`/`debug` inside an except block) |

Exit codes: 0 = passed (warnings allowed), 1 = a FAIL (pre-commit, schema, version not bumped, or a BLOCKER anti-pattern).

**`tcex_check_self_serve.py` — caught-exception self-serviceability inventory:** walks the app's `.py` files (reusing the release-check skip set), inventories every `except` clause keyed per-clause, and records: `except_type` (specific/broad/bare), the surfaced `messages` (each `literal` or `<dynamic: …>`, one-hop local-string resolution), `logs_traceback`, a `guard_hint` (remote-ingestion / input-validation / internal), and a generic-message triage flag. Exit codes: 0 = nothing flagged generic, 1 = ≥1 flagged; a missing `log.exception` is a reported fact but never gates the exit code.

```bash
# Release-readiness checks                          # Self-serviceability inventory
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_check_release.py
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_check_self_serve.py
# both accept --json and --app-dir /path/to/app
```

**`SKILL.md`** carries the judgment layer the scripts cannot automate: the exit-message quality rubric (R2), the exception anti-pattern table (R3), the 11-item `app_spec.yml` semantic checklist (R4), the self-serve exception classification + message-recommendation convention, the gated remediation-plan format, and the final `/generate-commit-message` step. It points at `references/code/python/coding-standards.md` (Error Handling) for the `[Action Required]` message convention rather than duplicating it.

---

### `/tcex:plan`

**Location:** `skills/plan/`

The deterministic half of plan creation, used by the `tcex:orchestrator` (implementation plans), the `tcex:release-reviewer` (remediation plans), and the `tcex:architect` (design docs). Splits plan authoring into a script (fixed-step scaffold) and the agent (judgment — the plan's actual content).

**`tcex_plan_new.py` — plan scaffold script:** computes the UTC date/timestamp, derives the branch by reading `.git/HEAD` **directly** (never invokes `git`, so no hooks/fsmonitor/branch creation), `mkdir -p`s the app's `.claude/plans/<date>/`, and writes `<YYYYMMDD>_<slug>.md` with filled frontmatter (`date`, `prompt`, `branch`, `affected_areas`, `requires_spec_regen`, `status: draft`; plus `revision: 0` for the orchestrator kind) plus an empty body skeleton. Prints the path; exits `1` without overwriting an existing file. `--kind` selects the skeleton:

- **`orchestrator`** (default) — implementation plan (Goal / Files affected / Approach / Acceptance Criteria / Human Acceptance Criteria).
- **`release-review`** — `tcex:release-check` remediation plan (Audit Results / Remediation Steps / Self-Serve Error-Message Fixes).
- **`design`** — `tcex:architect` design doc (git-free frontmatter — `type: design`, no `branch`; Purpose / API Overview / Proposed Actions / Action Detail / …).

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_plan_new.py \
  --name add_encode_action --prompt "add an Encode action" \
  --affected-areas app_spec,implementation [--requires-spec-regen] [--kind release-review]
```

The calling agent then fills the body and drives the `draft → approved` transition (and, for the orchestrator, review rounds) — the judgment the script does not touch.

---

## Commands

Slash commands are invoked in the Claude Code chat as `/tcex:<command-name>`. Each command file in `commands/` defines a multi-step procedure the agent follows.

### `/tcex:pre-commit`

Runs the full pre-commit hook suite against all tracked files, then writes a remediation plan for any issues that require manual fixes.

**When to use:** Before committing — ensures linting, formatting, security scans, and syntax checks all pass.

**Hook types:**

| Category | Hooks |
| :------- | :---- |
| Auto-fix | `end-of-file-fixer`, `mixed-line-ending`, `trailing-whitespace`, `pretty-format-json`, `requirements-txt-fixer`, `pyupgrade`, `ruff-check`, `ruff-format` |
| Validation | `check-ast`, `check-json`, `check-yaml`, `check-toml`, `check-merge-conflict`, `check-builtin-literals`, `check-docstring-first`, `check-added-large-files`, `check-symlinks`, `debug-statements` |
| Security | `detect-aws-credentials`, `detect-private-key`, `bandit`, `pip-audit` |
| Guard | `no-commit-to-branch` (blocks commits directly to `main` or `qa`) |

Auto-fix hooks modify files in place — those files must be re-staged. If manual fixes are needed, a plan is written to the app's `.claude/plans/pre-commit-fixes.md`.

---

### `/tcex:retro`

End-of-session review. Scans the conversation for knowledge, conventions, friction points, and automation candidates, filters out anything ephemeral or already documented, then persists what's worth keeping to the right location.

**When to use:** At the end of a work session before closing the conversation.

**Writes to:** the project only — `CLAUDE.md`, `CLAUDE.local.md`, or project memory, whichever is the right home for each piece of knowledge. Does not commit changes.

**Never edits the plugin.** The installed plugin is a read-only cache that the next update overwrites, so anything that belongs in a plugin agent (`agents/`) or reference (`references/`) is **drafted as an upstream proposal** in the report — target file plus the exact text — for you to raise at https://github.com/ThreatConnect-Inc/tcex-dot-claude. When the current app needs the learning before the plugin is updated, it is also recorded in `CLAUDE.local.md`.

---

## Plans

The app's `.claude/plans/` directory holds implementation plans written by the orchestrator before any non-trivial change is made. Plans are the approval gate: no specialist implements anything until the user approves the plan.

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

1. Orchestrator writes plan → **offers an adversarial `tcex:plan-reviewer` gate at a user-chosen depth** → presents it to user → asks **"Implement the plan?"**
2. User approves → orchestrator updates `status: draft` → `status: approved`
3. Specialists implement per the approved plan
4. Plan file remains in the app's `.claude/plans/` as a local record of the decision (working notes — not committed)

The optional review gate is **tiered** — the chosen depth sets the round cap: **Skip** (no review), **Quick** (single pass, no re-review), **Normal** (≤ 2 rounds), or **Deep Dive** (iterate toward a `CLEAN` verdict, ≤ 5 rounds). The orchestrator suggests a tier matching the change's risk; the user may override.

Migration plans follow the same process but run on the main working tree under a commit-gate (the orchestrator confirms files are committed/backed up before the destructive phase) plus a second approval gate on the step-10 plan, with a `git diff` review at each phase.

---

## References

The plugin's `references/` directory contains read-only factual documentation that agents consult during their work. Reference files contain **facts** (CLI flags, framework API signatures, type mappings) — not behavioral rules. Rules belong in agent files. Configuration-specific reference material (the `app_spec.yml` field reference and JSON schemas) lives in `skills/spec-sync/` as part of that skill's self-contained package.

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

A plugin cannot ship a default agent, `env`, or permissions, so settings live in the app:

| File | Role |
| :--- | :--- |
| `.claude/settings.json` | Shared project settings, created by the scaffolder from `templates/settings.json` and meant to be committed. The plugin owns it: template changes are merged in by a user-approved sync (see [Project scaffold behavior](#project-scaffold-behavior)). Carries the default agent (`"agent": "tcex:orchestrator"`), `env.PYTHONPATH` (`deps:deps_tests`), the permission allow/deny lists, `claudeMdExcludes` for vendored `deps/` and `deps_tests/` memory, and `extraKnownMarketplaces` + `enabledPlugins` so teammates who trust the folder are offered the plugin. |
| `.claude/tcex-settings-base.json` | The baseline for the settings merge: the template the plugin last applied. Committed with `settings.json`; not edited by hand. |
| `.claude/settings.local.json` | Local Claude Code behavior for this project — extra allowed shell commands, MCP server connections, and other per-developer permissions. Claude Code layers it on top of `settings.json`, so this is where a developer's own settings go. Not committed. |

The permission allow list in `templates/settings.json` covers `.venv/bin/tcex spec-tool`, `.venv/bin/ruff check|format`, the exact `uv venv --python 3.11` and `uv pip install` toolchain commands that `tcex:env-setup` runs, and the settings sync (`Bash(.venv/bin/python *tcex_init.py --sync-settings)`; the older `python3` form was replaced, so a sync reaches existing apps as one add plus one remove). The deny list blocks reading `.env*` files and several noisy directories.

### `/tcex:env-check` outputs

`tcex_status.py` prints one row per check and a `READY` / `NOT READY` verdict (only `WARN` rows count; `INFO` rows never do). `--json` carries the same data. Besides the environment, settings, and git rows, it reports three parity checks (see README, "Local and CI parity"):

| Row | Level | Meaning | Fix |
| :-- | :---- | :------ | :-- |
| Python parity | `WARN` on mismatch | `.venv` Python major.minor (from `.venv/pyvenv.cfg`) vs `languageVersion` in `install.json`; no row without a `.venv` or `languageVersion` | Recreate the venv with the matching Python (`tcex:env-setup`) |
| deps vs lock | `WARN` on mismatch, `INFO` when `deps/` is not built | Pins in `requirements.lock` (else exact `==` pins in `requirements.txt`) vs `deps/*.dist-info`; names compared PEP 503 style, versions as strings; marker, editable, and URL entries skipped | `.venv/bin/tcex deps` |
| deps platform | `INFO` only | `deps/*.dist-info/WHEEL` tags for a non-Linux platform (`macosx_*`, `win_*`) | Build the shipped copy on Linux in CI; never package from this machine |

`--json` adds `parity`: `{python: {venv, required, match}, deps: {status, lock_file, missing, mismatched: [{name, locked, installed}], not_built}, platform: {foreign_count, foreign_platforms}}`.

The plugin's own `templates/settings.json` seeds new projects and is merged into existing ones: after a plugin update, `/tcex:env-check` and the startup wizard report the drift, and `/tcex:project-init` previews and syncs it.
