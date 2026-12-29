# TcEx Playbook App

**Type:** TcEx Playbook App (Python) — TcEx 4 or TcEx 5; the `tcex` pin in `requirements.txt`
says which. New apps are TcEx 5.

## Key Files

| File | Role |
| :--- | :--- |
| `app.py` | Main app logic — extends `PlaybookApp`, implements each `tc_action` |
| `app_inputs.py` | Pydantic `BaseModel` definitions — one model per action (Pydantic 1 API on TcEx 4, Pydantic 2 on TcEx 5) |
| `app_spec.yml` | **Single source of truth** — all params, outputs, layout, versioning |
| `install.json` | **Generated** — do not edit directly; produced by `tcex spec-tool` |
| `layout.json` | **Generated** — do not edit directly; produced by `tcex spec-tool` |
| `tcex.json` | **Generated** — do not edit directly; produced by `tcex spec-tool` |
| `job.json` (incl. `<prefix>.job.json`) | **Generated** — do not edit directly; produced by `tcex spec-tool` |
| `README.md` | **Generated** — do not edit directly; produced by `tcex spec-tool` |
| `api_client/` | Vendor API code (apps that call an API): `client_abc.py` is **plugin-managed** (never edit; `tcex:api-client-setup` syncs it), `client.py` holds every endpoint method (`class Client(ClientABC)`). No `requests` calls in `app.py`, no micro-SDK submodules (`tcex:api-client-migrate`) |
| `deps/` | Vendored pure-Python packages — already on `sys.path` at runtime; do not install these into `.venv` |

## Generating Derived Files

After any change to `app_spec.yml`, regenerate derived files:

```bash
.venv/bin/tcex spec-tool --install-json --layout-json --readme-md --tcex-json --overwrite
```

Never edit `install.json`, `layout.json`, `tcex.json`, or `job.json` by hand — they are the
configuration specialist's output, generated from `app_spec.yml`. Hand-edits via the
Edit/Write tools are **blocked** by a `PreToolUse` hook that ships with the `tcex` plugin
(`protect-generated-config`); edit `app_spec.yml` and regenerate instead. The one exception is
`package.excludes` in `tcex.json`, which `tcex:release-check` changes with its own script.

## Environments

A TcEx App has two separate Python environments:

- **`deps/`** holds the packages the app **ships**. It is built only by
  `.venv/bin/tcex deps` from `requirements.lock`, never by installing into it by hand. Ad-hoc
  commands get `PYTHONPATH=deps`; tests run through `tcex:test-run` (the harness sets up
  `deps/` itself), and there is no `deps_tests/`. The shipped copy is built on Linux in CI;
  never package an app from a machine whose `deps/` was built on another OS.
- **`.venv`** holds developer tooling only (`tcex-cli`, `ruff`, `bandit`, `pre-commit`,
  `pyupgrade`, `pytest`, `pytest-xdist`, `responses`, `pytest-cov`, `check-jsonschema`, `ty`) and is never shipped.

Run app commands from `.venv/bin/` (`.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/tcex`).
Do not use `uv run`: it can create or sync an environment other than this project's `.venv`.
`uv venv` and `uv pip install` are fine for setting up the `.venv`.

## Tests

- `tests/` runs on the plugin's pytest harness. `tests/_tcex.py` is **managed by the plugin**
  (never edit it; `tcex:test-setup` creates and refreshes it); `tests/conftest.py` and the test
  modules belong to the app.
- Run tests through `tcex:test-run` (not bare `pytest`): `mocked` cases always (the CI suite),
  `live` cases only on request (credentials come from `.env`, inside the test process).
- Every case keeps its app run under `log/tests/<module>/<test>/<case>/run-N/` (`log/app.log`,
  `out/`), replaced on each run.
- `tcex:tester` owns the suite. An old tcex-app-testing suite (`tests/<Feature>/profiles.d/`)
  is migrated with `tcex:test-migrate`.

## Running Project Scripts

Launch project python scripts with the local virtualenv interpreter:

```bash
.venv/bin/python <script>    # fall back to `python3 <script>` only if no .venv exists yet
```

This project is set up to expect a local `.venv`. Use `.venv/bin/python` (and
`.venv/bin/<tool>`) rather than a bare `python3`/`python`, so scripts run with the project's
tooling. If `.venv` is missing, that is a setup gap worth surfacing.

**First run.** The stdlib-only startup scripts (`tcex_init.py` and `tcex_status.py`, run by the
`tcex:up` and `tcex:checkup` skills) run with `python3` only while no `.venv`
exists. Once it exists they use `.venv/bin/python` like every other script.

This is **enforced** by `PreToolUse` hooks that ship with the `tcex` plugin. Once a `.venv`
exists, `enforce-venv` blocks a bare `python`/`python3` that runs code, and blocks `uv run`.
It does not fire before the venv exists (bootstrap phase). `guard-deps-dir` blocks a hand-built
install into `deps/` or `deps_tests/`.

## Paths: Project Files vs. Plugin Files

The agents, skills, hooks, and reference docs for this workflow are **not in this project** —
they ship with the `tcex` Claude Code plugin, which Claude Code installs and updates outside
the project tree. Two rules follow:

- **Project files** — the agent's working directory is always the **project root**, so
  reference the app's own files with **relative paths** (`app.py`, `app_spec.yml`,
  `.claude/plans/...`) in instructions and Bash commands. The `Read`/`Edit`/`Write` tools take
  absolute paths by contract — the agent derives those from the project root.
  `$CLAUDE_PROJECT_DIR` is reliable **only inside hooks** (it is empty in normal Bash tool
  calls), so do not use it elsewhere.
- **Plugin files** — never guess or hard-code a path to a plugin script or reference doc.
  Invoke the owning skill by its namespaced name (for example, run the `tcex:patterns-check`
  skill) or delegate to the owning agent (for example `tcex:spec-specialist`);
  the skill's own instructions carry the correct script path.

What does live in this project's `.claude/` directory:

| Path | Role |
| :--- | :--- |
| `.claude/settings.json` | Shared project settings (default agent, permissions, plugin enablement) — owned by the plugin: written by the `tcex:up` skill, which also merges later template changes into it after the user approves. Do not hand-edit it for personal preferences |
| `.claude/tcex-settings-base.json` | Baseline for that merge (the settings template last applied) — committed with `settings.json`, never edited by hand |
| `.claude/settings.local.json` | Per-developer settings, layered on top of `settings.json` — put personal or machine-specific settings here; not committed |
| `.claude/api-probes/` | Saved live API calls for `tcex:api-probe` (`${env:NAME}` placeholders, no secrets) — committed so any session can re-run them |
| `.claude/plans/` | Plan files written by the orchestrator — working notes, not committed |
| `.claude/cache/` | Read-only caches such as the TcEx 4 reference bridge — not committed |

## Getting the app ready

| Skill | What it does | Changes |
| :---- | :----------- | :------ |
| `tcex:up` | project files up, or up to date; then runs the checkup and offers setup | plugin-managed files, settings only after a yes |
| `tcex:checkup` | project status with a READY / NOT READY verdict | nothing |
| `tcex:setup` | installs `uv`, `.venv`, and the dev tools | this machine, a yes for each step |
| `tcex:wrap-up` | spec, pre-commit, tests, the release check on a release, then the commit message | fixes in the working tree; never stages or commits |

At the start of a new session the plugin checks, without writing anything, whether the app
needs attention, and suggests `/tcex:up` only when it does.

## No Customer Names

**Never name a customer anywhere in the app's repository or package.** That covers code,
comments, docstrings, identifiers, file and branch names, log and exit messages,
`app_spec.yml` (labels, notes, release notes), tests and fixtures, saved API probes,
`CLAUDE.local.md`, `.claude/scripts/`, docs, and commit messages. It includes customer domains,
tenant IDs, hostnames, email addresses, and data copied from a customer's system.

Write "a customer", or use invented values such as `Acme` and `example.com`. Vendor and product
names the app integrates with are fine. When a request, a ticket, or a sample payload contains a
customer name, leave it out of what you write and tell the user. When you find one already in
the repository, report it with its file and line, and replace it once the user agrees.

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

This project uses a coordinated agent team provided by the `tcex` plugin. **All requests enter
through the `tcex:orchestrator` agent** (the default agent set in
`.claude/settings.json`), which routes to the appropriate specialist.

```
User Request
  └─► tcex:orchestrator                 (analyzes, decomposes, delegates)
        ├─► tcex:architect              (new app / major feature design)
        ├─► tcex:migrator               (TcEx 2/3 → 4 and 4 → 5 migrations)
        ├─► tcex:spec-specialist        (app_spec.yml, config validation)
        ├─► tcex:engineer               (implementation, bug fixes, new actions)
        ├─► tcex:tester                 (the test suite: create, migrate, run, debug)
        ├─► tcex:api-client             (api_client/: vendor API calls, probes, micro-SDK migration)
        ├─► tcex:release-reviewer       (release-readiness audit)
        └─► tcex:plan-reviewer          (adversarial plan review before approval)
```

For plan-required work the orchestrator runs Discovery (`AskUserQuestion`) when warranted,
writes the plan to `.claude/plans/YYYY-MM/` (one folder per month), then has `tcex:plan-reviewer`
adversarially review it (severity-graded findings) at a user-chosen depth — **Skip**, **Quick**
(single pass), **Normal** (≤ 2 rounds), or **Deep Dive** (iterate toward `CLEAN`, ≤ 5 rounds) —
**before** presenting it for approval. Plans carry `## Acceptance Criteria` +
`## Human Acceptance Criteria`, verified and checked off after implementation.

### Routing Guide

| Request type | Primary agent |
| :----------- | :------------ |
| Design a new app or major feature | `tcex:architect` |
| Migrate code from TcEx 2 or 3, or a TcEx 4 app to TcEx 5 | `tcex:migrator` (TcEx 5: after `tcex:tester` has the suite green) |
| Update `app_spec.yml`, add params/outputs, validate config | `tcex:spec-specialist` |
| Add a new action, fix a bug, enhance existing logic | `tcex:engineer`, then `tcex:tester` |
| Write, migrate, run, or debug tests | `tcex:tester` |
| Vendor API calls, auth, paging, a vendor SDK library, micro-SDK migration | `tcex:api-client`, then `tcex:engineer` |
| Multi-step work spanning config + implementation | Orchestrator coordinates both |
| Release readiness check, quality audit before tagging | `tcex:release-reviewer` |

### Agent Principles

- **Context isolation**: each agent receives only what it needs — no cross-contamination of reasoning between phases.
- **Output to disk**: agents write findings and plans to this project's `.claude/` subdirectories (such as `.claude/plans/`) so the orchestrator can read them without re-running the agent.
- **Orchestrator synthesizes**: the orchestrator owns the final response; specialists own their domains.

## Project-Specific Guidance

App identity (name, purpose) and any app-specific conventions — such as custom output/design patterns or vendored dependencies — live in `CLAUDE.local.md`. That file is per-app, committed with the app (no secrets or personal details; `tcex:retro` maintains it), and **not** copied between apps. Read it for the specifics of this app.

## TcEx Reference Sources

The reference docs ship with the `tcex` plugin, not with this project, so reach them through
the agent or skill that owns them rather than by file path:

- **Framework reference** (input/output types, runtime behavior) — owned by the
  `tcex:engineer`, `tcex:migrator`, and
  `tcex:architect` agents.
- **CLI reference** (`tcex` commands and flags) — owned by the
  `tcex:spec-specialist` agent and the `tcex:spec-sync` and
  `tcex:migrate-to-v4` skills.
- **app_spec reference** (`app_spec.yml` schema) — owned by the `tcex:spec-sync` skill.

### TcEx Reference Resolution

When an agent needs to ground against the TcEx framework source (planning, validation,
design), use the most exact reference available, in this order:

1. **`deps/tcex`** — *only if its major matches the app's `tcex` pin* (4.x for a TcEx 4 app,
   5.x for a TcEx 5 app; the vendored runtime produced by `tcex deps`). On a not-yet-migrated
   TcEx 2 app this is 2.x — skip it.
2. **`.claude/cache/tcex4-ref/tcex`** — for a TcEx 2/3 → 4 migration only: the read-only
   TcEx 4 reference bridge (see the `tcex:setup` skill). Installed `--no-deps`, so it is
   source-for-reading, **not runnable**.
3. If neither tier 1 nor 2 is present, **create the bridge** (tier 2) via the reference step of
   the `tcex:setup` skill — it is the portable fallback. When you need
   concepts rather than source, the framework and app_spec **references above** describe the
   available input/output types and runtime behavior.

A new TcEx 5 app gets tier 1 as soon as `tcex deps` has run (its template already pins
`tcex>=5`). Grounding (reading source) must never wait on `tcex deps`. A *runnable* TcEx 4 comes from the
`tcex deps` output (tier 1) at migration time; once it exists, tier 1 wins and tier 2 is
redundant.
