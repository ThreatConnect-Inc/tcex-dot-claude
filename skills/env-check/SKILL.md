---
name: env-check
description: Project status check for the current TcEx app project. Runs a script that reports the app version, Python version, TcEx version, whether the project settings make the orchestrator the default agent and have drifted from the plugin's settings template, and validates git-branch sync (flagging when work is not on the develop branch). Invoke at the start of a session, after onboarding, or whenever the user asks for project status, "where are we", or a health/orientation check.
allowed-tools: Bash(python3 ${CLAUDE_SKILL_DIR}/*), Bash(.venv/bin/python ${CLAUDE_SKILL_DIR}/*)
---

# TcEx Project Status

Produces a consistent current-project status snapshot. The facts are gathered by a script
so the output is identical every session and across TcEx 2/3/4 apps.

## Step 1 — Run the status script

This is a stdlib-only orientation script that may run before a `.venv` exists. Launch it from
the app's project root. Try the `.venv/bin/python` form first, without a separate existence
check (any check is another command, and a compound one would break the allow-rule match). If
it fails because `.venv/bin/python` does not exist (first run, no environment yet), run the
system `python3` form instead. The `enforce-venv` hook blocks `python3` once a `.venv` exists,
with a message that says how to retry. Pass `--fetch` at session start so the app repository's
upstream-changes check is fresh. Run exactly one of these, exactly as written, with no pipes
or chains:

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_status.py --fetch    # when .venv/bin/python exists
python3 ${CLAUDE_SKILL_DIR}/tcex_status.py --fetch             # first run, no .venv yet
```

The script reports several things and prints a structured dashboard:

| # | Item | What it does |
| :- | :--- | :----------- |
| 0 | Virtualenv | Checks for a local `.venv` — the project is set up to expect one; `WARN` if missing |
| 0b | uv | Checks whether the `uv` package/venv manager is on PATH; `WARN` if missing |
| 0c | Toolchain | Checks which dev tools (`tcex-cli`, `ruff`, `bandit`, `pytest`, `ty`) are present in `.venv/bin`; `WARN` lists the missing ones |
| 0d | Plugin | Reports the `tcex` plugin root the script is running from (`INFO`). The plugin is installed and updated by Claude Code, so there is nothing to sync |
| 0e | Project settings | Checks that `.claude/settings.json` exists and sets `"agent": "tcex:orchestrator"`; `WARN` if it is missing, is not valid JSON, or the orchestrator is not the default agent. Also compares the file with the plugin's settings template: any other drift is reported at `INFO` with its counts (for example `2 add, 1 conflict`) and **does not change the verdict** |
| 1 | App version | Reads `programVersion` (+ `displayName`) from `app_spec.yml` / `app.yaml`, falling back to `install.json` |
| 2 | Python version | Reports the `.venv` interpreter; else the declared `languageVersion`; else system `python3` |
| 3 | TcEx version | The `tcex` version installed in `.venv`; else the pin parsed from `requirements.txt` / `pyproject.toml` |
| 3b | TcEx 4 ref | Which TcEx 4 reference tier resolves — `deps/tcex` (4.x) → `.claude/cache/tcex4-ref/tcex` → docs (`INFO`; `tier`/flags in `--json` for setup guards) |
| 2b | Python parity | Compares the `.venv` interpreter's major.minor (read from `.venv/pyvenv.cfg`, not executed) with `languageVersion` in `install.json`; `WARN` on mismatch. No row when there is no `.venv` or no `languageVersion` |
| 3c | deps vs lock | Compares the pins in `requirements.lock` (else exact `==` pins in `requirements.txt`) with the `deps/*.dist-info` directories. `WARN` lists packages missing from `deps/` and packages whose version differs; `INFO` when `deps/` is not built. No row when neither file exists |
| 3d | deps platform | `INFO` only: reports when `deps/` holds wheels built for another OS (a `macosx_*` or `win_*` tag in a `WHEEL` file) |
| 4 | Git sync | Current branch, whether it is `develop` (policy), ahead/behind `origin/<branch>`, and any `develop`↔`main` divergence |

Useful options:

- `--fetch` — fetch the app repository's `origin` first (with a ~5s timeout, fail-soft) so the
  upstream-changes check is current. On timeout/offline it falls back to the last-known refs
  and flags the upstream status as stale. Without `--fetch`, numbers reflect the last fetch.
- `--dev-branch <name>` — override the expected development branch (default `develop`).
- `--json` — machine-readable output (Git result includes `fetched`; the `settings` result
  includes `drift`, `drift_counts`, `conflicts`, `baseline`, and `changes`).
- `--app-dir <path>` — run against another app directory.

### Parity checks and their fixes

The three parity rows keep a local run close to what CI ships (see `README.md`, "Local and CI
parity"). Each says what to do:

- **Python parity** (`WARN`): the `.venv` runs a different Python than `languageVersion`.
  Recreate the venv with the matching Python through `tcex:env-setup`.
- **deps vs lock** (`WARN` on mismatch, `INFO` when not built): `deps/` does not match the
  lock. Run `.venv/bin/tcex deps`, which wipes and rebuilds `deps/` from `requirements.lock`.
  The printed list is capped at about 8 names; `--json` carries the full lists. Only pins in
  the lock are compared (no extras, no transitive packages, no marker-gated entries).
- **deps platform** (`INFO`, never blocks): `deps/` was built on this machine's OS. That is
  fine for local runs, but the shipped copy must be built on Linux in CI and never packaged
  from this machine.

`--json` adds a `parity` object (the **`parity`** key of the report):
`{python: {venv, required, match}, deps: {status, lock_file, missing, mismatched, not_built},
platform: {foreign_count, foreign_platforms}}`. `python.match` is `null` when it was skipped;
`deps.status` is `ok`, `mismatch`, `not_built`, or `none` (no lock or requirements file);
`deps.mismatched` entries are `{name, locked, installed}`.

The status check is **informational** — it always exits `0`, never pushes, pulls, or switches
branches, and only fetches (read-only) when `--fetch` is passed.

## Step 2 — Relay the verdict and act on it

**Always reproduce the script's output verbatim** — the full per-check **table** (one
icon-prefixed row per check: `✅` pass / `⚠️` warn / `ℹ️` info / `❓` unknown), followed by the
closing `RESULT:` line and any "Action needed" list. Render it exactly as printed, in a code
block; do **not** paraphrase the per-check rows into prose, summarize them away, or drop the
table, and **keep the status emoji** (they are the color cues — ANSI terminal colors don't
render in chat). The table must look the same every run. Add your commentary and the choice
menu **below** the table — never instead of it.

Example shape to reproduce (values vary):

```
  ✅ Virtualenv       OK     ...
  ⚠️ Toolchain        WARN   ...
  ℹ️ Plugin           INFO   ...
  ✅ Project settings OK     ...
  ℹ️ TcEx 4 ref       INFO   ...
  ...
RESULT: NOT READY ⚠️ — N item(s) need attention: ...
```

**If `NOT READY`:** do **not** ask an open-ended "what would you like to work on?" that
implies all is well. Clearly state the project is not ready, list the WARN items, then
present a short choice menu of next actions (tailored to the WARNs) and stop to await the
user's pick. Prefer the `AskUserQuestion` tool to present the options as a selectable menu
when it is available; if it is not (e.g. when running as a sub-agent, which cannot call
`AskUserQuestion`), fall back to a numbered text menu.

Build the menu **deterministically** (see *Asking the User to Choose* in `CLAUDE.md`):
include only options for the WARNs present, in this fixed priority order, with the
highest-impact remediation **first (Recommended)** and "Proceed anyway" always **last**;
use plain labels with the *why* in the description:

1. **Set up the environment** *(Recommended; when `.venv`/`uv`/toolchain/Python parity WARN)* — run the
   `tcex:env-setup` skill (confirmation-gated install). Never auto-create the venv
   or install anything from the status check itself.
2. **Fix the project settings** *(when Project settings WARN)* — run the
   `tcex:project-init` skill. If `.claude/settings.json` is missing, the skill creates it. If
   it exists but does not set the orchestrator, the skill previews a merge of the plugin's
   settings template (which restores `"agent": "tcex:orchestrator"`) and syncs it only after
   the user says yes. Either way, tell the user to restart the session afterward. If the file
   is not valid JSON, the skill will not touch it — say so and offer to help fix the JSON.
2b. **Rebuild `deps/`** *(when deps vs lock WARN)* — run `.venv/bin/tcex deps` (it rebuilds
   `deps/` from `requirements.lock`; confirm with the user first because it wipes `deps/`).
3. **Switch to `develop`** *(when not on `develop`)* — run `git switch develop`.
4. **Pull upstream changes** *(when behind `origin/<branch>`)* — new upstream commits; if the
   line was flagged stale (fetch failed/offline), say so, as it may be out of date.
5. **Push local commits** *(when ahead of `origin/<branch>`)* — unpushed work.
6. **Proceed anyway** — continue to "What would you like to work on?" without fixing.
- **Settings drift at `INFO`** (Project settings row, orchestrator still the default) → not a
  blocker and not a menu option under NOT READY. Below the table, say that the project's
  settings differ from the plugin's template and offer to run the `tcex:project-init` skill,
  which shows the changes and asks before syncing.
- **`develop`↔`main` divergence** → note it; do not auto-resolve.
- **App / TcEx version `UNKNOWN`** → config/environment incomplete; surface it plainly.

**If `READY`:** ask "What would you like to work on?" (after the settings-drift offer above,
when the row reports drift).

Never switch branches, push, pull, fetch, install, or edit `.claude/settings.json` without the
user's explicit go-ahead.
