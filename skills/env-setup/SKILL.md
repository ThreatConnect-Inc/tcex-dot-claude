---
name: env-setup
description: Gated bootstrap of the local development environment for a TcEx app — installs uv, creates the .venv (python 3.11), and installs the dev toolchain (tcex-cli v1, ruff, bandit, pre-commit, pyupgrade, pytest, ty). Every install or virtualenv action requires explicit user confirmation; nothing is installed or modified without a yes. Invoke when the user wants to set up / bootstrap / repair the project environment, or when the tcex:env-check skill reports a missing .venv, missing uv, or missing tools.
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/skills/env-check/*), Bash(.venv/bin/python ${CLAUDE_PLUGIN_ROOT}/skills/env-check/*)
---

# TcEx Project Setup (gated)

Bootstraps the local dev environment in confirmation-gated phases. This skill **mutates the
machine** (installs tools, creates a `.venv`), so it is explicitly invoked — never run
automatically. Run the `tcex:env-check` skill first if you want to see what is missing.

## Read current state once (don't improvise)

For every phase guard below, determine current state from a **single, consistent,
pre-allowlisted** command rather than ad-hoc shell one-liners (which change each run and
re-trigger permission prompts):

Try the `.venv/bin/python` form first, without a separate existence check (any check is another
command, and a compound one would break the allow-rule match). If it fails because
`.venv/bin/python` does not exist (first run, no environment yet), use the system `python3`
form instead. The `enforce-venv` hook blocks `python3` once a `.venv` exists, with a message
that says how to retry. Run one command at a time, with no pipes or chains:

```bash
.venv/bin/python ${CLAUDE_PLUGIN_ROOT}/skills/env-check/tcex_status.py --json   # .venv exists
python3 ${CLAUDE_PLUGIN_ROOT}/skills/env-check/tcex_status.py --json            # no .venv yet
```

Run it from the app's project root. The script ships with the `tcex` plugin, so it is addressed
through the plugin root, never through the project's `.claude/` directory.

Use its fields: `uv` (present/version), `venv` (present), `toolchain` (present/missing list),
and `tcex4_reference` (`tier` = `deps` | `cache` | `docs`, plus `deps_tcex_is_4x` /
`cache_present`). Do not hand-roll `uv --version` / `[ -d .venv ]` / `[ -d deps/tcex ]`
checks.

## The one hard rule

> **Never run an install command, create, or modify the virtual environment without the
> user's explicit confirmation.**

Prefer the `AskUserQuestion` tool to present each gated decision as a selectable menu (e.g.
**Yes, run it** / **I'll do it myself** / **Skip**) when it is available; if it is not (e.g.
when running as a sub-agent, which cannot call `AskUserQuestion`), **ask in plain text and
wait for an explicit "yes."** Either way, always show the exact command you intend to run,
and **wait for explicit confirmation** before each gated action. If the user declines, stop
and let them handle it themselves.

---

## Phase 1 — Installation checks (general protocol)

Apply this protocol before running **any** install command, for every tool below:

1. **Check if it is already installed** — e.g. `which <tool>` or `<tool> --version`.
2. **If it is missing, ask the user** whether they want you to run the install command, or
   would prefer to handle it themselves. Show the exact command.
3. **Only proceed on explicit confirmation.** Never install silently.

If a tool is already installed, report its version and move on — do not reinstall.

---

## Phase 2 — `uv`

`uv` is the package/venv manager used by this project.

1. Check it: `uv --version` (or `which uv`).
2. If missing, ask before installing. Offer the platform-appropriate option, e.g.:
   - macOS (Homebrew): `brew install uv`
   - Official installer: `curl -LsSf https://astral.sh/uv/install.sh | sh`
   - Via pip: `python3 -m pip install uv`
3. Run the chosen command **only after** the user confirms.

Do not proceed to Phase 3 until `uv` is available.

---

## Phase 3 — Virtual environment

After `uv` is available:

1. Check if a `.venv` already exists in the project root.
2. Confirm `uv` is available (`uv --version`).
3. **If `.venv` does not exist, ask the user:**
   > "No `.venv` found. Should I create one now using `uv venv --python 3.11`, or would you
   > prefer to set it up manually?"
4. Create it **only after** the user confirms:
   ```bash
   uv venv --python 3.11
   ```
5. **Never create or modify the virtual environment without explicit confirmation.** If a
   `.venv` already exists, do not recreate or alter it — report it and continue.
6. **Python parity.** The `.venv` Python should match `languageVersion` in `install.json`
   (the status check reports a mismatch as `WARN`). When it differs from 3.11, use that version
   in the commands above (for example `uv venv --python 3.12`; it is not on the pre-approved
   list, so expect one prompt). To fix a mismatched existing `.venv`, tell the user it must be
   recreated, and do it only after they confirm (remove `.venv`, then `uv venv --python <X.Y>`).
   The `.venv` holds developer tooling only. The packages the app ships live in `deps/` and are
   built by `.venv/bin/tcex deps`, never by installing into `deps/` by hand.

---

## Phase 4 — Dev toolchain

After a `.venv` exists, install the project's dev toolchain. Check each tool first
(`.venv/bin/<tool> --version`) and only install the **missing** ones.

| Tool | Command | Purpose |
| :--- | :------ | :------ |
| tcex-cli v1 | `tcex` | TcEx app CLI (spec-tool, package, run) |
| ruff | `ruff` | Lint + format |
| bandit | `bandit` | Security linting |
| pre-commit | `pre-commit` | Git pre-commit hook runner |
| pyupgrade | `pyupgrade` | Upgrade syntax to newer Python |
| pytest | `pytest` | Tests |
| ty | `ty` | Type checking |

Ask before installing, showing the exact command. Suggested (gated; the user can amend the
versions or trim to only what is missing):

```bash
uv pip install 'tcex-cli>=1.0.0,<2.0.0' ruff bandit pre-commit pyupgrade pytest ty
```

Run **only after** the user confirms.

---

## Phase 5 — TcEx 4 reference bridge (gated, optional)

Agents (`tcex:plan-reviewer`, `tcex:spec-specialist`,
`tcex:architect`) ground against the TcEx 4 framework source via the
**TcEx 4 Reference Resolution** order in the project-root `CLAUDE.md`. When a TcEx 4.x reference isn't already available locally, this step vendors a
read-only copy so they don't have to wait for the migration's `tcex deps`.

1. **Guard (read state, don't improvise):** from `tcex_status.py --json` (above), only
   offer the bridge when `tcex4_reference.tier` is `"docs"` — i.e. `deps_tcex_is_4x` is false
   **and** `cache_present` is false. If the tier is `deps` or `cache`, a TcEx 4.x reference
   already resolves, so **skip this phase**.
2. **Ask before running** — present this as a deterministic choice with the **recommended
   option first** (so "vendor it" is the default), and keep jargon out of the question:
   - **Question:** "This is a TcEx 2 app. Vendor a small TcEx 4 source copy so the
     config/reviewer/architect agents can ground against TcEx 4 before `deps` are built?"
   - **Option 1 — "Yes, vendor it" (Recommended):** "Installs only the `tcex` source into
     `.claude/cache/tcex4-ref` (a few MB, for agents to read — not used at runtime)."
   - **Option 2 — "Skip for now":** "Don't vendor it yet; it can be added before a migration."
3. **Only after the user confirms, run (gated):**
   ```bash
   uv pip install "tcex>=4,<5" --no-deps --target .claude/cache/tcex4-ref
   ```
   - `--no-deps` installs **only `tcex`** (no transitive deps → minimal disk).
   - The copy is a **read-only source reference, not runnable** — for grounding/validation,
     not execution.
   - **Never** target `./deps` — that is the runtime vendoring, built canonically by
     `tcex deps` from pinned requirements at migration time (which then becomes tier 1 of the
     resolution order and makes this cache redundant).
   - `.claude/cache/` is project-side working state in the app's own `.claude/` directory, not
     part of the plugin. Make sure the app's `.gitignore` ignores `.claude/cache/` so the
     vendored copy is never committed.

---

## After setup

Suggest re-running the status check to confirm everything is green:

```bash
.venv/bin/python ${CLAUDE_PLUGIN_ROOT}/skills/env-check/tcex_status.py
```

(The `.venv` exists by now, so use its interpreter.)

## What this skill does NOT do

- Does not install anything or touch the `.venv` without explicit confirmation.
- Does not recreate or modify an existing `.venv`.
- Does not pin or upgrade tools beyond what the user approves.
