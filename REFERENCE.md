# Reference — the `tcex` Claude Code Plugin

> Deep reference for the agents, skills, commands, plans, references, and settings. For what this
> project is and how to install/update it, start at **[README.md](README.md)**. Paths below are
> relative to the **plugin root** (this repository's root) unless they start with `.claude/` or
> name a project-root file — those are in **your TcEx App project**.

Once installed, the plugin configures the Claude Code AI assistant for a **TcEx Playbook App** project. It provides a multi-agent system, skills, reference documentation, and session planning infrastructure.

Everything is namespaced with the plugin name `tcex`: skills are invoked as `/tcex:<skill-name>`, and agents are addressed as `tcex:<agent-name>`.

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
│   ├── release-reviewer.md
│   ├── tester.md                    # Owns the test suite (create, migrate, run, debug)
│   └── api-client.md                # Owns api_client/, probes, vendor SDK wrapping, micro-SDK migration
├── hooks/                           # Guardrail hooks
│   ├── hooks.json                   # Wires the hooks below (PreToolUse, SessionStart)
│   ├── lib.sh                       # Shared helpers — project root + the TcEx-app guard
│   ├── enforce-venv.sh              # Require .venv/bin/python for project work; block `uv run` once a .venv exists
│   ├── guard-deps-dir.sh            # Block hand-built installs into deps/ (and a leftover deps_tests/)
│   ├── protect-generated-config.sh  # Block hand-edits of generated config files
│   ├── guard-fixture-secrets.sh     # Keep literal secrets out of app_inputs.d fixtures
│   └── session-start.sh             # Suggests /tcex:up when the app needs it (SessionStart)
├── references/                      # Read-only reference documentation for agents
│   ├── code/
│   │   └── python/
│   │       └── coding-standards.md
│   └── tcex/
│       ├── tcex-cli.md              # Full tcex CLI reference (all commands)
│       └── tcex-framework.md        # TcEx 4 framework architecture
├── patterns/                        # Reusable ThreatConnect API snippets (one file per operation)
├── scripts/                         # Shared runtime helpers imported by skill scripts
│   ├── skill_io.py                  # Output modes + reporter (every script)
│   ├── settings_merge.py            # settings.json three-way merge (up, checkup)
│   ├── test_scaffold.py             # tests/ state vs the harness (up, test-setup)
│   ├── client_scaffold.py              # api_client/ state vs the API client base (up, api-client-setup, api-client-migrate)
│   └── pytest_report.py             # Run pytest, parse JUnit (test-run, test-migrate)
├── skills/                          # Plugin skills (invoked as /tcex:skill-name)
│   ├── api-probe/                   # Saved live API calls, credentials masked (architect)
│   ├── app-inputs-run-gen/          # Secret-safe app_inputs.d inputs for `tcex run`
│   ├── spec-sync/                   # Config authoring, validation, spec-tool workflow
│   ├── patterns-check/              # Deterministic TcEx-4 pattern scan (engineer code review)
│   ├── migrate-to-v4/               # TcEx 2/3 → 4 script-driven mechanical phase
│   ├── migrate-to-v5/               # TcEx 4 → 5 (Pydantic 1 → 2) mechanical phase
│   ├── plan/                        # Deterministic plan-file scaffold (date/branch/frontmatter)
│   ├── release-check/               # Release readiness + error-message self-serviceability (scripts + judgment)
│   ├── help/                        # Orchestrator intro / capabilities
│   ├── pre-commit/                  # Run pre-commit and fix until clean
│   ├── retro/                       # End-of-session review
│   ├── wrap-up/                     # Commit-ready, and release-ready on a version change
│   ├── commit-message/              # commit-message.txt for all local changes
│   ├── cleanup/                     # Remove leftovers, one named task at a time
│   ├── up/                          # Project files up (first run) or up to date (after an update)
│   ├── api-client-setup/                   # Create api_client/, refresh the plugin-managed client_abc.py
│   ├── api-client-migrate/                 # Micro-SDK submodule / client folder → api_client/
│   ├── test-setup/                  # tests/ scaffold, harness refresh, leftover cleanup
│   ├── test-run/                    # Run the suite; structured failures
│   ├── test-migrate/                # tcex-app-testing suite → harness, with parity
│   ├── setup/                       # Gated environment bootstrap (uv, .venv, tools)
│   └── checkup/                     # Project status briefing (READY / NOT READY), incl. local/CI parity checks
├── templates/                       # Copied into the app by the scaffolder
│   ├── CLAUDE-default.md            # Source of the project-root CLAUDE.md
│   ├── settings.json                # Seed for the app's .claude/settings.json
│   ├── api_client/
│   │   ├── client_abc.py               # The plugin-managed API client base class (copied to api_client/)
│   │   └── __init__.py              # Seed for the app's api_client/__init__.py
│   └── tests/
│       ├── _tcex.py                 # The plugin-managed pytest harness (copied to tests/)
│       └── conftest.py              # Seed for the app's tests/conftest.py (app-owned after)
├── dev/tests/                       # Maintainer-only tests for templates/api_client/client_abc.py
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
    │   └── YYYY-MM/YYYYMMDD_<description>.md   # one folder per month
    └── cache/                       # Read-only caches, e.g. tcex4-ref (not committed)
<app>/tests/                         # Created by /tcex:test-setup (or test-migrate)
    ├── _tcex.py                     # The harness, plugin-managed (committed, never edited)
    ├── conftest.py                  # App-owned (committed)
    └── test_<feature>.py            # The tester's modules (committed)
<app>/api_client/                           # Vendor API code (apps that call an API)
    ├── client_abc.py                   # Plugin-managed base class (committed, never edited)
    ├── client.py                       # class Client(ClientABC): every endpoint method (committed)
    └── __init__.py
<app>/log/tests/                     # Per-case app runs (self-gitignored, reset each session)
```

### Project scaffold behavior

The `/tcex:up` skill (run when you first open an app, and again after a plugin update) brings the project-side files up, or up to date, then runs `tcex:checkup` and offers `tcex:setup`. Its script does the file work:

| Item | Source | Behavior |
| :--- | :----- | :------- |
| `CLAUDE.md` (project root) | `templates/CLAUDE-default.md` | Synced: created when missing, refreshed when it has drifted from the template, left as-is when identical |
| `CLAUDE.local.md` (project root) | empty | Created when missing; never overwritten |
| `.claude/` | — | Directory created when missing |
| `.claude/settings.json` | `templates/settings.json` | Created when missing. An existing file is compared with the template on every run: no difference → `exists`; a difference → `drift`, reported with the change list and **not modified**. With `--sync-settings` (run by the skill only after the user says yes) the template is merged in. A warning is reported when the file does not set `"agent": "tcex:orchestrator"`, and a file that is not valid JSON is never modified |
| `.claude/tcex-settings-base.json` | `templates/settings.json` | The baseline: written whenever the scaffolder writes `settings.json` (create or sync). Records the template last applied |
| `.claude/settings.json.bak` | the previous `settings.json` | Written by a settings sync, replacing any older `.bak` |
| `.claude/settings.local.json` | `{}` | Created when missing; never overwritten |
| `tests/_tcex.py`, test leftovers | — | **Reported only** (`harness`, `test_leftovers`, `test_setup_needed`); `/tcex:test-setup` makes the changes |
| `.gitignore` | — | **Reported** (`gitignore_missing`, `plans_tracked`); with `--sync-gitignore` (on the user's yes) the missing plugin entries are appended under a `# tcex plugin` comment |
| `api_client/client_abc.py` | — | **Reported only** (`api_client`, `api_client_setup_needed`); `/tcex:api-client-setup --sync` refreshes it |

**Settings merge.** The plugin owns `.claude/settings.json`; developers put their own settings in `.claude/settings.local.json`. A sync is a three-way merge of the baseline, the project's file, and the new template (logic in `scripts/settings_merge.py`):

| Kind | When | Result |
| :--- | :--- | :----- |
| `add` | The template has a key or list entry the project lacks | Added (lists of scalars such as `permissions.allow` are sets; new entries are appended) |
| `update` | The template changed a value and the project still has the baseline value | Template value |
| `remove` | The template dropped a key or list entry that is in the baseline, and the project had not changed it | Removed |
| `conflict` | The project's value differs from both the baseline and the template | **Template value wins**; reported first, and the old file is kept as `.bak` |
| `kept` | The template dropped a key the project had changed | Left in place, no longer managed; informational |

Keys and list entries only the project has are always kept and never reported. Without a usable baseline the merge is additive: nothing is removed, and every differing value is a conflict. `/tcex:checkup` reports drift at `INFO`, which never changes its verdict.

When the scaffold has just created or synced `.claude/settings.json`, the session must be restarted before the orchestrator becomes the default agent or the new settings apply. `.claude/plans/` and `.claude/cache/` are created later, by the skills that write to them.

### Hooks

The hooks are declared in `hooks/hooks.json` and run from the plugin (`${CLAUDE_PLUGIN_ROOT}/hooks/…`, which is an environment variable inside hook processes). Each one sources `hooks/lib.sh` and **does nothing unless the project root holds `app_spec.yml`, `install.json`, or `tcex.json`**, so a user-scope install is inert outside TcEx Apps.

| Hook | Event | What it does |
| :--- | :---- | :----------- |
| `enforce-venv.sh` | `PreToolUse` (`Bash`) | Once a project `.venv` exists, requires `.venv/bin/python` / `.venv/bin/<tool>` for project work: blocks a bare `python`/`python3` that runs code (including the `tcex_init.py` and `tcex_status.py` scripts) and `uv run`. Before a `.venv` exists, everything is allowed. `uv venv`, `uv pip`, and version/help checks are never blocked |
| `guard-deps-dir.sh` | `PreToolUse` (`Bash`) | Blocks a `pip`/`python -m pip`/`uv pip` install whose `--target`/`-t` is `deps/` or `deps_tests/`. Those directories are built only by `.venv/bin/tcex deps` from `requirements.lock` |
| `protect-generated-config.sh` | `PreToolUse` (`Write`, `Edit`, `MultiEdit`) | Blocks hand-edits of files generated by `tcex spec-tool`, of the managed test harness `tests/_tcex.py`, and of the managed API client base class `api_client/client_abc.py` |
| `guard-fixture-secrets.sh` | `PreToolUse` (`Write`, `Edit`, `MultiEdit`) | Keeps literal secrets out of `app_inputs.d` fixtures |
| `session-start.sh` | `SessionStart` | On a brand-new session (not resume, clear, compact, or fork) in a TcEx app, runs `tcex_init.py --check` and, only when the app needs attention, asks Claude to say why and suggest `/tcex:up`. Writes nothing |

---

## Agent System

Agent names below are shown without the namespace; address them as `tcex:<name>` (for example `tcex:orchestrator`). All requests to Claude Code enter through the **orchestrator** (the project's default agent, set by the app's `.claude/settings.json`), which classifies the work, writes a plan if one is required, and delegates to the right specialist. Specialists write changes to disk and report back; the orchestrator synthesizes the final response.

```
User Request
  └─► orchestrator                (analyzes, plans, delegates, synthesizes)
        ├─► architect             (research, API investigation, design doc)
        ├─► spec-specialist       (app_spec.yml, spec-tool)
        ├─► migrator              (TcEx 2/3 → 4, TcEx 4 → 5)
        ├─► engineer              (app.py, app_inputs.py)
        ├─► api-client            (api_client/, probes, micro-SDK migration)
        ├─► tester                (the test suite)
        ├─► plan-reviewer         (adversarial plan review)
        └─► release-reviewer      (release-readiness audit)
```

### Agents

#### `architect`

Research and design agent for net-new apps and major enhancements. Runs before the orchestrator writes an implementation plan — its output *is* the design that the plan is based on.

**Invoked for:** building a new app from scratch, adding a major integration with an unfamiliar API, or any work where the right action set, input types, and output shapes are not yet known.

**What it does:**
- Reads product documentation from PDF files and web URLs
- Parses OpenAPI/Swagger specs to extract endpoints, request/response shapes, and auth requirements
- Makes live API calls through saved probes (`.claude/api-probes/*.json`, run by `/tcex:api-probe`) to verify real behavior and response shapes; the probe script reads `.env` in its own process and masks every value
- Maps API data types to TcEx primitives (`String`, `Binary`, `KeyValueArray`, etc.)
- Proposes the `tc_action` set with full input/output tables per action
- Documents auth flow, rate limits, pagination, edge cases, and known limitations

**Output:** A design document scaffolded via the `tcex:plan` skill (`--kind design`) at the app's `.claude/plans/YYYY-MM/YYYYMMDD_<name>_design.md`. After user approval, this document is the source of truth for both the configuration specialist (`app_spec.yml`) and the engineer (`app.py`, `app_inputs.py`).

**Credential safety:** Never opens, reads, or lists `.env`, and never sees a credential value: probes carry `${env:NAME}` placeholders only, and their output is masked. Never writes a raw credential to any file.

**Primary references:** `references/tcex/tcex-framework.md`, `skills/spec-sync/app_spec_reference.md`, `.claude/api-probes/` (saved probes), documentation provided in the task prompt.

---

#### `orchestrator`

Entry point for every request. Never implements features directly — its role is to understand the request, determine if a plan is needed, delegate to specialists, and produce the final summary.

**Routing logic:**

| Request type | Routed to |
| :----------- | :-------- |
| Design a new app or a major feature | `architect` |
| Migrate code from TcEx 2 or 3 | `migrator` |
| Upgrade a TcEx 4 app to TcEx 5 | `tester` (suite on the harness and green — the gate), then `migrator`, then `tester` |
| Update `app_spec.yml`, add params/outputs, validate config | `spec-specialist` |
| Add a new action, fix a bug, enhance logic | `engineer`, then `tester` |
| Write, migrate, run, or debug tests | `tester` |
| A vendor API call, auth, paging, a vendor SDK library, micro-SDK migration | `api-client`, then `engineer` |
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

Converts TcEx 2/3 apps and configuration to TcEx 4, and TcEx 4 apps to TcEx 5 (Pydantic 1 → 2, through `/tcex:migrate-to-v5`, gated on a green test suite).

**TcEx 2/3 → 4:** Runs the `/tcex:migrate-to-v4` skill's script-driven mechanical phase (steps 2–7: bootstrap `app_spec.yml`, bump versions, regenerate config, `tcex update`, `tcex migrate`, cleanup), performs the read-only step-10 audit, then implements everything that cannot be automated: Pydantic input models, deprecated method removal, and the `self.in_` cast pattern in action methods.

**Runs on the main working tree under a commit-gate** — the orchestrator confirms files are committed/backed up before the destructive phase, and changes are reviewed via `git diff` at each phase (no isolated worktree).

**Primary references:** `references/tcex/tcex-framework.md`, `skills/migrate-to-v4/`, TcEx 4 source in `.venv`

---

#### `engineer`

Implements Python logic in `app.py` and `app_inputs.py` for TcEx 4 and TcEx 5 apps (new apps are TcEx 5); the pydantic API follows the app's tcex major (Pydantic 1 on 4, Pydantic 2 on 5). Coordinates with `spec-specialist` for any `app_spec.yml` changes that accompany implementation work.

**Key constraint:** All action methods accumulate results into shared lists on `self` (e.g. `self.output_md5`). `write_output()` flushes every list. Never write outputs from inside an action method.

**Primary references:** `references/tcex/tcex-framework.md`, `references/code/python/coding-standards.md`, `patterns/<Name>.md` (reusable ThreatConnect API snippets), TcEx 4 source in `.venv`

---

#### `tester`

Owns everything under `tests/` except the harness file: designs the case matrix from `app_spec.yml` (a success case per input shape, empty and null inputs, invalid values, boundaries, each error exit), writes the modules, runs them through `/tcex:test-run`, debugs failures (test bug vs app bug vs environment), migrates tcex-app-testing suites with `/tcex:test-migrate`, and keeps the suite in step with app changes. Never edits app code: an app bug goes back to `engineer` with the evidence.

**Rules it follows:** `mocked` cases always (the CI suite); `live` cases when the app makes external calls (credentials as `Env('NAME')`, never literal); descriptive ids (`<action>__<condition>__<expected>`); every output asserted; never weaken a test to make it pass; never silently edit a pre-existing test it did not write (keep / rewrite / delete is the user's call). Never reads `.env`.

**Skills:** `tcex:test-setup`, `tcex:test-run`, `tcex:test-migrate`, `tcex:app-inputs-run-gen`.

---

#### `api-client`

Owns the app's vendor API client: `api_client/client.py` (`class Client(ClientABC)` on the plugin-managed base class), the probes in `.claude/api-probes/`, wrapping a vendor's own SDK library (`_send` override), and the `/tcex:api-client-setup` and `/tcex:api-client-migrate` workflows. Proves every method with a probe before writing it; returns vendor data and raises `ApiError` subclasses, never TcEx outputs or exit decisions. Its deliverable is the **contract** — method signatures, return shapes, raised errors, constructor arguments — which the engineer calls from `app.py`. Never edits app code, tests, or `api_client/client_abc.py`; never reads `.env`.

**Skills:** `tcex:api-client-setup`, `tcex:api-client-migrate`, `tcex:api-probe`.

---

#### `release-reviewer`

Audits the app before a release is cut. Drives the `/tcex:release-check` skill (two modes — full release review, and a standalone error-message self-serviceability audit): the scripts surface all mechanical facts, then the agent applies judgment to everything a script cannot rate. Produces a findings report with BLOCKER / WARNING / PASS ratings, writes a gated remediation plan before making any changes, and waits for user approval. When the review is clean, writes the commit message with the `tcex:commit-message` skill.

**Mechanical checks (script):** pre-commit suite, JSON schema validation, `programVersion` bump vs. `main`, a `package.app_version` override in `tcex.json` (warned; removed only on a major release), and an inventory of every `@OnException` / `@OnSuccess` / `self.tcex.exit.exit()` path plus exception anti-patterns (bare `except`, `try/except/pass`, broad `except Exception`, an except block that logs without the traceback, or with `log.exception`).

**Judgment checks (agent):** exit-message actionability (can a user self-service from it?), `notePerAction` and `note` quality, version/release-note alignment, `deprecatesApps`, label coverage, `appId` validity — the 11-item `app_spec.yml` semantic checklist — plus classifying each caught exception (user-addressable vs not) and recommending self-serviceable messages.

The skill's **self-serve audit** mode runs by default inside every release review and can also be invoked **standalone** (not tied to a release) to inventory caught exceptions and recommend more self-serviceable error messages, writing its own gated remediation plan.

**Primary references:** `skills/release-check/`, `skills/spec-sync/app_spec_reference.md`, `references/code/python/coding-standards.md`

---

## Skills

Skills are plugin capabilities invoked as `/tcex:<skill-name>`. Skills can package runnable scripts alongside their `SKILL.md`. Skills in `skills/` ship with the plugin — every user gets the same scripts and workflows without needing separate tool installations.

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
- Uses `check-jsonschema` from `.venv` (pinned in the dev toolchain; `tcex:setup` installs it) and stops with a setup hint when it is missing — it never installs packages itself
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

### `/tcex:patterns-check`

**Location:** `skills/patterns-check/`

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
| Git hygiene | WARNING when the app's own `.gitignore` misses the plugin's working files (`.claude/plans/`, `.claude/cache/`, `.claude/settings.local.json`, `.claude/settings.json.bak`, `commit-message.txt`) or plan files are committed; `/tcex:up --sync-gitignore` adds the entries |
| Lint tooling | WARNING when `.pre-commit-config.yaml` still runs linters or formatters that ruff replaces (pylint, black, isort, pydocstyle, flake8, autopep8, yapf) or when `# pylint:` comments remain (`/tcex:cleanup` removes them); a pre-commit hook whose program is missing from `.venv` is reported as an environment gap |
| Package archive | Opens the built `.tcx`: FAIL on secrets, logs, backup files, Claude or git files; WARNING on untracked, large (over 1 MB), or stale content |
| Package contents | FAIL when `tcex.json` `package.excludes` would let `.claude/`, `CLAUDE.md`, `CLAUDE.local.md`, or `commit-message.txt` into the app package; fixed with `tcex_package_excludes.py` (previews, `--apply` writes only `package.excludes`) |
| API client layout | WARNING for a micro-SDK git submodule (migrate with `/tcex:api-client-migrate`) or a drifted `api_client/client_abc.py` |
| Package version | Strong WARNING when `tcex.json` sets `package.app_version`, a legacy override of the package name (`<app_name>_<version>`, the app's unique key in ThreatConnect; default `v<major>`). On a major bump vs `main`: remove it. On a minor/patch release: keep it — the key must not change |
| Exception / exit audit | Inventories every `@OnException`, `@OnSuccess`, and `self.tcex.exit.exit()`; flags anti-patterns (bare `except`, `try/except/pass`, broad `except Exception`, `log.error`/`warning`/`debug` inside an except block) |

Exit codes: 0 = passed (warnings allowed), 1 = a FAIL (pre-commit, schema, version not bumped, or a BLOCKER anti-pattern).

**`tcex_check_self_serve.py` — caught-exception self-serviceability inventory:** walks the app's `.py` files (reusing the release-check skip set), inventories every `except` clause keyed per-clause, and records: `except_type` (specific/broad/bare), the surfaced `messages` (each `literal` or `<dynamic: …>`, one-hop local-string resolution), `logs_traceback`, a `guard_hint` (remote-ingestion / input-validation / internal), and a generic-message triage flag. Exit codes: 0 = nothing flagged generic, 1 = ≥1 flagged; a missing traceback (`format_exc`) is a reported fact but never gates the exit code.

```bash
# Release-readiness checks                          # Self-serviceability inventory
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_check_release.py
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_check_self_serve.py
# both accept --json and --app-dir /path/to/app
```

**`SKILL.md`** carries the judgment layer the scripts cannot automate: the exit-message quality rubric (R2), the exception anti-pattern table (R3), the 11-item `app_spec.yml` semantic checklist (R4), the self-serve exception classification + message-recommendation convention, the gated remediation-plan format, and the final `tcex:commit-message` step. It points at `references/code/python/coding-standards.md` (Error Handling) for the `[Action Required]` message convention rather than duplicating it.

---

### `/tcex:api-probe`

**Location:** `skills/api-probe/`

Live vendor-API calls without any agent seeing a credential. A probe is a JSON request spec saved in the app at `.claude/api-probes/<name>.json` (committed, so later sessions re-run it), with credentials as `${env:NAME}` and run-time values as `{name}`:

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_api_probe.py .claude/api-probes/<name>.json --var hash=<value> --json
```

The script resolves `${env:NAME}` from the environment or the app's `.env` inside its own process, sends the request (stdlib `urllib`, http/https only), and returns status, headers, and body with every `.env` value and every substituted value masked as `***<NAME>***`; the full masked response is saved to `.claude/cache/api-probes/<name>.latest.json` (a ready mock fixture for the tester). Optional `auth` (`basic`, `bearer`, `api_key` header/query, `oauth2_client_credentials`), login `steps` with `extract` (`body.`/`header.`/`cookie.`) referenced as `${step:name.key}`, `tls` (verify, CA bundle, client cert), and `proxy` — implemented independently of the app's `api_client/` so probes stay an independent check. Guards: GET/HEAD only unless `--allow-write` (after the user agrees); a probe containing a literal `.env` value is refused; a missing variable is an error naming it. Exit 0 = a response arrived, 1 = probe error, 2 = request failed.

---

### `/tcex:migrate-to-v5`

**Location:** `skills/migrate-to-v5/`

The mechanical phase of a TcEx 4 → 5 migration (TcEx 5 is TcEx 4 on Pydantic 2). One script, four phases, each from the app root:

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_migrate_v5.py --json            # preview (writes nothing)
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_migrate_v5.py --apply --json    # rewrite (gated on the test suite)
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_migrate_v5.py --deps --json     # tcex deps without PYTHONPATH
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_migrate_v5.py --verify --json   # deps/ versions + import check
```

`--apply` pins `tcex>=5.0.0,<5.1.0`, drops a Pydantic 1 pin and `requirements.lock`, removes the old test framework's `tests/requirements.*` and `deps_tests/`, sets `sdkVersion: 5.0.0`, and rewrites the app's pydantic code with AST-located edits that keep formatting: `validator` → `field_validator` (`pre=True` → `mode='before'`), `X | None` fields get `= None`, `Extra.*` → strings. It refuses until the tests are on the plugin harness. Everything it cannot port (`root_validator`, `class Config`, validators taking `values`/`field`, `.dict()`, `regex=`, …) is listed as a `manual` item with `file:line`. `--deps` exists because the session's `PYTHONPATH=deps` would make tcex-cli 2 import the old pydantic 1 from `deps/`. After migration, input-validation exit messages change wording (Pydantic 2); the tester updates those expectations.

---

### `/tcex:api-client-setup`

**Location:** `skills/api-client-setup/`

Creates the standard `api_client/` for an app that calls a vendor API, and refreshes the plugin-managed base class:

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_api_client_setup.py --json                     # preview
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_api_client_setup.py --init --vendor "<Vendor>" --base-url <url> --auth <kind> [--auth-name <name>] --json
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_api_client_setup.py --sync --json              # refresh client_abc.py
```

`--auth`: `api_key_header`, `api_key_query`, `bearer`, `basic`, `oauth2` (client credentials; `--auth-name` = token URL), `none`. `--init` writes `api_client/__init__.py`, `api_client/client_abc.py`, and a `api_client/client.py` skeleton (`class Client(ClientABC)` with the constructor for that auth); existing files are never overwritten.

**`templates/api_client/client_abc.py` (`ClientABC`, version `CLIENT_ABC_VERSION`)** — standard library + requests, no pydantic, TcEx 4 and 5. `request(method, path, what=..., allow=...)` → retries (single owner: 429 with `Retry-After` seconds or HTTP-date, 500/502/503/504, connection errors; never TLS / invalid-URL; injectable `sleep`; `on_rate_limit` hook; `retry_owner='library'` when a vendor library retries itself) → `_send` (the only network call: a `requests.Session`, or tcex `ExternalSession` via `Client.from_tcex`, whose own retries and 429 sleep are turned off; override it to call a vendor library and return an `ApiResponse`) → error mapping (`AuthError` 401, `EntitlementError` 403, `NotFoundError` 404, `RateLimitError` 429, `RequestError`, `ServerError`, `TransportError`, `ResponseError`; messages name the call, are credential-free, and fit `exit_message_limit`). Auth strategies `ApiKeyHeader`, `ApiKeyQuery`, `Bearer`, `Basic`, `TokenAuth` (subclass for custom logins), `OAuth2ClientCredentials` (refresh on expiry and once on 401). Paginators `paginate_next_link`, `paginate_cursor`, `paginate_offset` yield `Page(items, next, response)`. A logging filter masks every credential in the API client's log and in tcex's session log. Tests: `dev/tests/test_client_abc.py`.

---

### `/tcex:api-client-migrate`

**Location:** `skills/api-client-migrate/`

Moves one app's micro-SDK (a git submodule or an in-repo client folder) to `api_client/`:

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_api_client_migrate.py --json                          # analyze
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_api_client_migrate.py --apply --vendor ... --base-url ... --auth ... --json
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_api_client_migrate.py --remove-source [--apply] --json
```

The analysis finds the micro-SDK (`.gitmodules` paths and imported folders, or `--source`), the surface the app uses (AST: imports and call chains with `file:line`, following objects built from its classes), the transport (requests / tcex session, or a third-party library), auth / retry / paging hints, base URLs, error classes, and app-logic files (TcEx, playbook, ThreatConnect code — matched on code, not comments). `--apply` (gated on the test suite being on the plugin harness; `--skip-test-gate` overrides) creates `api_client/` beside the old code and writes `.claude/plans/YYYY-MM/YYYYMMDD_api_client_migration.md`; the `api-client` agent ports the methods and the engineer switches the app. `--remove-source` refuses while app code still imports the old package; with `--apply` it runs `git submodule deinit -f`, `git rm -f`, and removes `.git/modules/<path>` (or `git rm -r` for a folder) — staged, never committed.

---

### `/tcex:test-setup`

**Location:** `skills/test-setup/`

Gets `tests/` ready for the harness and keeps it so. A plain run previews; each change needs its flag and the user's yes:

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_setup.py --json                     # preview
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_setup.py --init --json              # tests/__init__.py, conftest.py, _tcex.py
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_setup.py --sync-harness --json      # refresh a drifted _tcex.py
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_setup.py --remove-leftovers --json  # delete the listed leftovers
```

**Leftovers** (listed only when no tcex-app-testing profiles remain): `deps_tests/`, `tests/requirements.*`, a tcex-app-testing `conftest.py` or hook module, feature folders without profiles, and placeholder tests that never run or import the app. `--init` refuses while a tcex-app-testing suite or conftest is present; `--remove-leftovers --init` together turn a leftover-only `tests/` into a fresh scaffold. An app with profiles migrates with `/tcex:test-migrate`. Logic in `scripts/test_scaffold.py` (shared with `/tcex:up`, which reports the same state read-only).

---

### `/tcex:test-run`

**Location:** `skills/test-run/`

Runs the suite with the app's `.venv` interpreter, from the app root, without `PYTHONPATH`, and returns structured results: per failure the case id, the assertion diff, the app's exit code and message, and the app log's errors and tail.

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_run.py --json [PATH ...] [-k EXPR] [-m EXPR] [--live] [--last-failed] [--exitfirst] [--workers N] [--coverage]
```

`--coverage` adds pytest-cov with a generated config (branch coverage of the app's own code; tests, `deps/`, `local-*`, template entry points, and `api_client/client_abc.py` omitted) and writes `coverage.xml` (Cobertura), `coverage.json`, and `htmlcov/`; the JSON gains `coverage` (`percent`, per-file `missing_lines`, lowest first). Live tests are skipped unless `--live` (refused when `CI` is set). After pytest exits, every `.env` value is masked as `***<NAME>***` in the JUnit XML and console log (under `.claude/cache/test-run/`). The JSON also carries `tcex_version` / `pydantic_version` (what `deps/` holds) and `app_logs` (`log/tests/…`).

---

### `/tcex:test-migrate`

**Location:** `skills/test-migrate/`

Converts a tcex-app-testing suite (`tests/<Feature>/profiles.d/*.json`) to harness modules, one `Case` per profile with a descriptive id and `legacy=` kept for traceability:

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_migrate.py --json                     # preview + baseline readiness
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_migrate.py --apply --json             # write tests_migrated/
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_migrate.py --parity --json            # old vs new outcome per profile
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_migrate.py --promote [--apply] --json # swap into tests/
```

Unportable parts become `# TODO(migrate):` for the tester (custom hooks, staged ThreatConnect data, unmapped operators, volatile live values). Secret references in profiles become `Env('NAME')` live inputs. Parity needs a baseline: live `TC_API_*` credentials (the old suite always needs a token) or `--legacy-junit <file>`. `--promote --apply` removes the old suite, `tests/requirements.*`, and `deps_tests/`.

---

### `/tcex:plan`

**Location:** `skills/plan/`

The deterministic half of plan creation, used by the `tcex:orchestrator` (implementation plans), the `tcex:release-reviewer` (remediation plans), and the `tcex:architect` (design docs). Splits plan authoring into a script (fixed-step scaffold) and the agent (judgment — the plan's actual content).

**`tcex_plan_new.py` — plan scaffold script:** computes the UTC date/timestamp, derives the branch by reading `.git/HEAD` **directly** (never invokes `git`, so no hooks/fsmonitor/branch creation), `mkdir -p`s the app's `.claude/plans/<YYYY-MM>/` (one folder per month), and writes `<YYYYMMDD>_<slug>.md` with filled frontmatter (`date`, `prompt`, `branch`, `affected_areas`, `requires_spec_regen`, `status: draft`; plus `revision: 0` for the orchestrator kind) plus an empty body skeleton. Prints the path; exits `1` without overwriting an existing file. `--kind` selects the skeleton:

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

## Finishing skills

Instruction-only skills for the end of a change or a session.

### Packaged app files

`/tcex:up` creates `.gitignore`, `.pre-commit-config.yaml`, and `pyproject.toml` from the plugin's copies when an
app has none. A different file is reported with its diff and changed only on your yes (the
previous one is kept under `.claude/cache/templates/`): `.gitignore` is merged, keeping the
app's own entries, and the others are replaced.

### `/tcex:pre-commit`

Runs pre-commit on all files and fixes failures until every hook passes (at most five runs). Auto-fix hooks modify files in place — those files must be re-staged. Hooks are never disabled, excluded, or skipped; a failure that is not a code problem is reported as blocking.

### `/tcex:cleanup`

Removes leftovers from the app's code, one named task at a time; it previews and changes files
only on your yes. The `pylint` task removes `# pylint:` comments (ruff does not use them),
keeping other pragmas and text in strings, then compares ruff findings and runs the tests.

### `/tcex:wrap-up`

Runs `spec-sync`, `pre-commit`, `test-run`, `release-check`, and `commit-message` in that order and ends with **commit-ready**, **release-ready**, or **blocked**. The release check runs when `programVersion` differs from `main` / `master` (`tcex_check_release.py --version-only`), or with `--release`; its remediation plan still needs approval. Checks repeat after any later edit. It never stages or commits, and it is not a gate: nothing stops a release that skipped it.

---

### `/tcex:retro`

Saves what is true of this app for later sessions and teammates: API behavior, decisions, and conventions in `CLAUDE.local.md`; helper scripts in `.claude/scripts/` (listed in `CLAUDE.local.md`); repeatable API calls in `.claude/api-probes/`. All are committed, so no secrets or personal details go in them, and `wrap-up` blocks when an ignore rule would leave them out.

**When to use:** at the end of a session; `/tcex:wrap-up` runs it for you.

**Never writes** `CLAUDE.md` (overwritten by `tcex:up`), settings, or the plugin, and never stages or commits.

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

The test harness's API reference is the module docstring of `templates/tests/_tcex.py` (copied into each app as `tests/_tcex.py`).

---

## Settings

A plugin cannot ship a default agent, `env`, or permissions, so settings live in the app:

| File | Role |
| :--- | :--- |
| `.claude/settings.json` | Shared project settings, created by the scaffolder from `templates/settings.json` and meant to be committed. The plugin owns it: template changes are merged in by a user-approved sync (see [Project scaffold behavior](#project-scaffold-behavior)). Carries the default agent (`"agent": "tcex:orchestrator"`), `env.PYTHONPATH` (`deps`), the permission allow/deny lists, `claudeMdExcludes` for vendored `deps/` (and leftover `deps_tests/`) memory, and `extraKnownMarketplaces` + `enabledPlugins` so teammates who trust the folder are offered the plugin. |
| `.claude/tcex-settings-base.json` | The baseline for the settings merge: the template the plugin last applied. Committed with `settings.json`; not edited by hand. |
| `.claude/settings.local.json` | Local Claude Code behavior for this project — extra allowed shell commands, MCP server connections, and other per-developer permissions. Claude Code layers it on top of `settings.json`, so this is where a developer's own settings go. Not committed. |

The permission allow list in `templates/settings.json` covers `.venv/bin/tcex spec-tool`, `.venv/bin/ruff check|format`, the exact `uv venv --python 3.11` and `uv pip install` toolchain commands that `tcex:setup` runs (including `pytest-xdist` / `responses` and tcex-cli 2), the settings sync (`Bash(.venv/bin/python *tcex_init.py --sync-settings)`), `/tcex:test-run`'s script, and `/tcex:test-setup`'s preview, `--init`, and `--sync-harness` (not `--remove-leftovers`, which deletes files and prompts). The deny list blocks reading `.env*` files and several noisy directories.

### `/tcex:checkup` outputs

`tcex_status.py` prints one row per check and a `READY` / `NOT READY` verdict (only `WARN` rows count; `INFO` rows never do). `--json` carries the same data. Besides the environment, settings, and git rows, it reports three parity checks (see README, "Local and CI parity"):

| Row | Level | Meaning | Fix |
| :-- | :---- | :------ | :-- |
| Python parity | `WARN` on mismatch | `.venv` Python major.minor (from `.venv/pyvenv.cfg`) vs `languageVersion` in `install.json`; no row without a `.venv` or `languageVersion` | Recreate the venv with the matching Python (`tcex:setup`) |
| deps vs lock | `WARN` on mismatch, `INFO` when `deps/` is not built | Pins in `requirements.lock` (else exact `==` pins in `requirements.txt`) vs `deps/*.dist-info`; names compared PEP 503 style, versions as strings; marker, editable, and URL entries skipped | `.venv/bin/tcex deps` |
| deps platform | `INFO` only | `deps/*.dist-info/WHEEL` tags for a non-Linux platform (`macosx_*`, `win_*`) | Build the shipped copy on Linux in CI; never package from this machine |

`--json` adds `parity`: `{python: {venv, required, match}, deps: {status, lock_file, missing, mismatched: [{name, locked, installed}], not_built}, platform: {foreign_count, foreign_platforms}}`.

The plugin's own `templates/settings.json` seeds new projects and is merged into existing ones: after a plugin update, `/tcex:checkup` and the session-start check report the drift, and `/tcex:up` previews and syncs it.
