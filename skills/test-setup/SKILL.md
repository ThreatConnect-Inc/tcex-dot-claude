---
name: test-setup
description: Get a TcEx app's tests/ folder ready for the plugin's pytest harness, and keep it that way. Previews by default; with the user's yes it creates the test scaffold for an app with no suite (tests/__init__.py, tests/conftest.py, tests/_tcex.py), refreshes a drifted tests/_tcex.py after a plugin update, and deletes old tcex-app-testing leftovers (deps_tests/, tests/requirements.*, feature folders without profiles, placeholder tests). Use before writing the first tests, when tcex:up reports harness drift or test leftovers, or when asked to set up or clean up tests. An app that still has tcex-app-testing profiles migrates with tcex:test-migrate instead.
allowed-tools: Bash(.venv/bin/python ${CLAUDE_SKILL_DIR}/*)
---

# Test setup

The test harness, `tests/_tcex.py`, is **plugin-managed**: the plugin ships it and this skill
copies it into the app. `tests/conftest.py` and `tests/__init__.py` are created once and then
belong to the app (never overwritten). The test modules are the `tcex:tester` agent's work.

Run from the app root, exactly as written (no pipes or chains; the allow rule matches the bare
command only):

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_setup.py --json                     # preview
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_setup.py --init --json              # new suite
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_setup.py --sync-harness --json      # refresh harness
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_setup.py --remove-leftovers --json  # delete leftovers
```

Flags combine; `--remove-leftovers --init` turns a leftover-only `tests/` into a fresh scaffold
in one run (removal runs first).

## Step 1 — Preview

The preview changes nothing. Read the JSON:

| Field | Meaning |
| :---- | :------ |
| `harness` | `missing` (no suite yet), `current` (identical to the plugin's), `drift` (older or edited copy: `harness_app_version` → `harness_plugin_version`), `legacy` (a tcex-app-testing suite or conftest, no harness), `no-template` |
| `has_profiles` | `tests/<Feature>/profiles.d/` exists: this app **migrates** with `tcex:test-migrate`, not this skill (leftovers are not listed; its `--promote` removes them) |
| `test_leftovers` | `{path, reason}` for each path the harness does not need (below) |
| `changed`, `warnings`, `results` | what a mutating run did; a refused flag is a warning |

**Leftovers** (listed only when there are no profiles): `deps_tests/` (its old pytest,
pydantic 1, and tcex-app-testing plugin break test runs when on `PYTHONPATH`),
`tests/requirements.txt` / `.lock` (they make `tcex deps` rebuild `deps_tests/`), a
tcex-app-testing `tests/conftest.py` or hook module (`custom.py`, `validate.py`, ...), old feature
folders without profiles (e.g. an empty `tests/Job/`), and **placeholder tests**:
`tests/test_*.py` modules that never run or import the app (a template's `capital_case` stub).

## Step 2 — Ask, then apply

Show what the preview found in plain words, then ask before each change. Use `AskUserQuestion`
(recommended option first); in a sub-agent, which cannot call it, return the findings and the
options to the caller (or a numbered text prompt) and wait for the answer.

| Found | Option | Flag |
| :---- | :----- | :--- |
| `harness=missing` | **Create the test scaffold (Recommended)** / Not now | `--init` |
| `harness=drift` | **Update the test harness (Recommended)** — replaces `tests/_tcex.py`; `tests/conftest.py` and the tests are not touched / Not now | `--sync-harness` |
| leftovers | **Delete the listed leftovers (Recommended)** — deletes files; list every path / Keep them | `--remove-leftovers` |
| `harness=legacy`, no profiles | Delete the leftovers and create the scaffold | `--remove-leftovers --init` |
| `has_profiles=true` | Migrate the old suite (`tcex:test-migrate`, via `tcex:tester`) | — |

A placeholder test is a pre-existing test: list it by name with keep / rewrite / delete and
never delete it as a side effect of another request. Run a mutating flag **only on an explicit
yes** for that change.

## Step 3 — Report

Relay `results` (created / updated / removed rows) and any `warnings`. After `--init` or
`--sync-harness`, suggest running the suite with `tcex:test-run` and committing `tests/`.

## What this skill does NOT do

- Write or change test modules (that is `tcex:tester`), or edit `tests/_tcex.py` by hand (a hook
  blocks it; a harness bug is fixed in the plugin).
- Overwrite an existing `tests/conftest.py` or `tests/__init__.py`.
- Migrate a tcex-app-testing suite (`tcex:test-migrate`).
- Touch the Claude project files (`tcex:up`).
