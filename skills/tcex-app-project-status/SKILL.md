---
name: tcex-app-project-status
description: Project status check for the current TcEx app project. Runs a script that reports the app version, Python version, TcEx version, and validates git-branch sync (flagging when work is not on the develop branch). Invoke at the start of a session, after onboarding, or whenever the user asks for project status, "where are we", or a health/orientation check.
---

# TcEx Project Status

Produces a consistent current-project status snapshot. The facts are gathered by a script
so the output is identical every session and across TcEx 2/3/4 apps.

## Step 1 — Run the status script

This is a stdlib-only orientation script that may run before a `.venv` exists, so launch it
with `python3` directly (it probes `.venv` itself to report versions). Pass `--fetch` at
session start so the upstream-changes check is fresh:

```bash
python3 .claude/skills/tcex-app-project-status/tcex_status.py --fetch
```

The script reports several things and prints a structured dashboard:

| # | Item | What it does |
| :- | :--- | :----------- |
| 0 | Virtualenv | Checks for a local `.venv` — the project is set up to expect one; `WARN` if missing |
| 0b | uv | Checks whether the `uv` package/venv manager is on PATH; `WARN` if missing |
| 0c | Toolchain | Checks which dev tools (`tcex-cli`, `ruff`, `bandit`, `pytest`, `ty`) are present in `.venv/bin`; `WARN` lists the missing ones |
| 1 | App version | Reads `programVersion` (+ `displayName`) from `app_spec.yml` / `app.yaml`, falling back to `install.json` |
| 2 | Python version | Reports the `.venv` interpreter; else the declared `languageVersion`; else system `python3` |
| 3 | TcEx version | The `tcex` version installed in `.venv`; else the pin parsed from `requirements.txt` / `pyproject.toml` |
| 3b | TcEx 4 ref | Which TcEx 4 reference tier resolves — `deps/tcex` (4.x) → `.claude/cache/tcex4-ref/tcex` → docs (`INFO`; `tier`/flags in `--json` for setup guards) |
| 4 | Git sync | Current branch, whether it is `develop` (policy), ahead/behind `origin/<branch>`, and any `develop`↔`main` divergence |

Useful options:

- `--fetch` — fetch from `origin` first (with a ~5s timeout, fail-soft) so the
  upstream-changes check is current. On timeout/offline it falls back to the last-known refs
  and flags the upstream status as stale. Without `--fetch`, numbers reflect the last fetch.
- `--dev-branch <name>` — override the expected development branch (default `develop`).
- `--json` — machine-readable output (Git result includes `fetched`).
- `--app-dir <path>` — run against another app directory.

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

1. **Set up the environment** *(Recommended; when `.venv`/`uv`/toolchain WARN)* — run the
   `tcex-app-project-setup` skill (confirmation-gated install). Never auto-create the venv or
   install anything from the status check itself.
2. **Switch to `develop`** *(when not on `develop`)* — run `git switch develop`.
3. **Pull upstream changes** *(when behind `origin/<branch>`)* — new upstream commits; if the
   line was flagged stale (fetch failed/offline), say so, as it may be out of date.
4. **Push local commits** *(when ahead of `origin/<branch>`)* — unpushed work.
5. **Proceed anyway** — continue to "What would you like to work on?" without fixing.
- **`develop`↔`main` divergence** → note it; do not auto-resolve.
- **App / TcEx version `UNKNOWN`** → config/environment incomplete; surface it plainly.

**If `READY`:** ask "What would you like to work on?".

Never switch branches, push, pull, fetch, or install without the user's explicit go-ahead.
