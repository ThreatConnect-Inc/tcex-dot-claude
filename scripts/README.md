# `scripts/` — shared runtime helpers for skill scripts

**⚠️ DO NOT DELETE. These modules are imported at runtime by the Python scripts under
`skills/`.** They have no `__main__` block, so a casual search may make them look
"unused" — they are libraries, not commands.

## `skill_io.py`

The shared output/reporting helper. It provides:

- `OutputMode` — the `auto | human | json | plain` enum behind every script's `--output` flag.
- `Reporter` — renders progress messages (`info`/`success`/`warning`/`error`/`step`/`table`/
  `rule`) and the final result (`emit_result`), honoring the selected output mode.

It is **import-safe with the standard library only**: `rich` is imported lazily (with a plain
fallback when it is absent) and `typer` is never imported here. This is what lets the pre-venv
bootstrap scripts (`tcex_init.py`, `tcex_status.py`) import it under a bare `python3` before a
`.venv` exists.

## `settings_merge.py`

The detect-and-merge logic for an app's `.claude/settings.json`. The plugin owns that file, so
when `templates/settings.json` changes, the change is merged into each app instead of being
copied over it. The module provides:

- `merge_settings(base, project, template)` — a pure three-way merge that returns the merged
  settings and a change list (`path`, `kind` — `add` / `update` / `remove` / `conflict` /
  `kept` — plus `old`, `new`, `note`). `base=None` gives the additive two-way merge used when
  an app has no baseline.
- `evaluate(claude_dir, template_file)` — reads an app's `settings.json` and its baseline
  (`tcex-settings-base.json`) and returns the merge preview. It never writes.
- `template_path(plugin_root)` — the template to use; honors the `TCEX_SETTINGS_TEMPLATE`
  testing override.
- Small display helpers (`summarize`, `count_kinds`, `sort_changes`, `format_value`, `dump`).

The merge rules are in the module docstring. Like `skill_io.py`, it is **standard library
only** and **read-only**: the one writer is `tcex_init.py --sync-settings`, and it writes only
inside the app's `.claude/` directory.

| Consumer | Uses it to |
| :------- | :--------- |
| `skills/up/tcex_init.py` | preview settings drift, and apply the merge with `--sync-settings` |
| `skills/checkup/tcex_status.py` | report settings drift in the Project settings row |

## `pytest_report.py`

Runs pytest for an app and turns its JUnit XML into structured results:

- `run_pytest(app_dir, args, junit, log, env=None)` — runs `<this interpreter> -m pytest` from
  the app root with `PYTHONPATH` removed (the app's `tests/conftest.py` sets up `sys.path`, and a
  `PYTHONPATH` naming `deps_tests` would defeat the harness's isolation from `.venv`), writing
  JUnit XML to `junit` and the console output to `log`. Returns pytest's exit code.
- `parse_junit(junit)` — one record per test case: `classname`, `name`, `case_id` (the
  parametrize id), `outcome` (`passed` / `failed` / `error` / `skipped`), `message`, `details`.
- `summarize(records)`, `log_tail(log)`, and `EXIT_MEANING` (pytest exit codes in words).

Standard library only. It writes only the two files it is given (under the app's
`.claude/cache/`).

| Consumer | Uses it to |
| :------- | :--------- |
| `skills/test-run/tcex_test_run.py` | run the suite and report failures |
| `skills/test-migrate/tcex_test_migrate.py` | run the old and the staged suite for `--parity` |
| `skills/api-probe/tcex_api_probe.py` | `read_dotenv` / `MIN_SECRET_LENGTH` to resolve and mask credentials |

## `test_scaffold.py`

The state of an app's `tests/` folder against the plugin's test harness
(`templates/tests/_tcex.py`):

- `harness_state(app_dir)` — `current` / `drift` / `legacy` / `missing` / `no-template`, with the
  app's and the plugin's `HARNESS_VERSION`.
- `leftovers(app_dir)` — tcex-app-testing leftovers and placeholder tests (`{path, reason}`);
  empty while tcex-app-testing profiles remain (that app migrates with `tcex:test-migrate`).
- `report(app_dir)` — the two above with table rows; never writes.
- `apply(app_dir, init=, sync=, remove=)` — deletes the listed leftovers, refreshes a drifted
  harness, and creates the scaffold (`tests/__init__.py`, `tests/conftest.py`, `tests/_tcex.py`),
  each only when asked; then reports.

Standard library only (`tcex_init.py` imports it before a `.venv` exists). It writes only under
the app's `tests/` (and removes a `deps_tests/`), and only through `apply`.

| Consumer | Uses it to |
| :------- | :--------- |
| `skills/up/tcex_init.py` | report harness drift and test leftovers (read-only) |
| `skills/test-setup/tcex_test_setup.py` | preview, then `--init` / `--sync-harness` / `--remove-leftovers` |
| `skills/api-client-migrate/tcex_api_client_migrate.py` | the test gate (harness present, no profiles) |

## `client_scaffold.py`

The state of an app's `api_client/` against the plugin's API client base class (`templates/api_client/client_abc.py`):
`state(app_dir)` (current / drift / missing / no-template, with `CLIENT_ABC_VERSION`s), `report`
(read-only rows), `render_client(vendor, base_url, auth, auth_name)` (a new `api_client/client.py`), and
`apply(app_dir, init=, sync=, ...)` (create `api_client/`, refresh a drifted `client_abc.py`). Standard
library only (`tcex_init.py` imports it before a `.venv` exists); writes only under `api_client/`.

| Consumer | Uses it to |
| :------- | :--------- |
| `skills/up/tcex_init.py` | report API client drift (read-only) |
| `skills/api-client-setup/tcex_api_client_setup.py` | preview, `--init`, `--sync` |
| `skills/api-client-migrate/tcex_api_client_migrate.py` | create `api_client/` on `--apply` |

## `gitignore_check.py`

The `.gitignore` entries the plugin's working files need (`REQUIRED`: `.claude/plans/`,
`.claude/cache/`, `.claude/settings.local.json`, `.claude/settings.json.bak`, `commit-message.txt`): `missing(app_dir)` (asks `git check-ignore` with the developer's global
excludes file switched off, so only the repo's own rules count; falls back to a literal
`.gitignore` match without git), `tracked_plans(app_dir)` (`git ls-files .claude/plans`), and
`append(app_dir, entries)`. Standard library only.

| Consumer | Uses it to |
| :------- | :--------- |
| `skills/up/tcex_init.py` | report missing entries and committed plans; `--sync-gitignore` appends |
| `skills/release-check/tcex_check_release.py` | row G (git hygiene) |

`template_files.py` — the packaged app files (`templates/app/`): consumed by
`skills/up/tcex_init.py` (create, report drift, `--sync-templates`). Do not delete.

`pylint_comments.py` — find and remove `# pylint:` comments: consumed by
`skills/cleanup/tcex_cleanup.py` and `skills/release-check/tcex_check_release.py` (check H).
Do not delete.

`plugin_version.py` — the running plugin's version: consumed by `skills/up/tcex_init.py` and
`skills/checkup/tcex_status.py`. Do not delete.

## How consumers import `skill_io`

Each script resolves this directory from its own location (so it works from any working
directory) and imports `skill_io`:

```python
import sys
from pathlib import Path

# Shared helper lives in <plugin root>/scripts — see scripts/README.md (do not delete).
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from skill_io import OutputMode, Reporter  # noqa: E402
```

`parents[2]` from `skills/<skill>/<script>.py` is the plugin root, so `… / 'scripts'` is this
directory. Anchoring on `__file__` is what keeps the import working from Claude Code's plugin
cache, whatever the working directory.

## Consumers of `skill_io`

| Skill | Script(s) | CLI / output |
| :---- | :-------- | :----------- |
| `up` | `tcex_init.py` | **bootstrap (pre-venv, stdlib + argparse; uses `settings_merge`, `test_scaffold`)** |
| `checkup` | `tcex_status.py` | **bootstrap (pre-venv, stdlib + argparse)** |
| `spec-sync` | `tcex_validate.py`, `tcex_regen_config.py` | typer + rich |
| `release-check` | `tcex_check_release.py`, `tcex_check_self_serve.py` | typer + rich |
| `cleanup` | `tcex_cleanup.py` | argparse, stdlib only; does not import `skill_io` (uses `pylint_comments`) |
| `release-check` | `tcex_package_excludes.py` | argparse, stdlib only; does not import `skill_io`; previews unless `--apply` |
| `migrate-to-v4` | `tcex_migrate_run.py`, `tcex_bootstrap_app_spec.py`, `tcex_bump_versions.py`, `tcex_fix_decorator_imports.py`, `tcex_cleanup_legacy.py`, `tcex_bump_requirements.py` (step 4 regenerate runs `spec-sync/tcex_regen_config.py`) | typer + rich |
| `plan` | `tcex_plan_new.py` | typer + rich |
| `patterns-check` | `tcex_lint.py` | typer + rich |
| `app-inputs-run-gen` | `tcex_check_app_inputs.py` | argparse (+ PyYAML; runs under `.venv`) |
| `api-probe` | `tcex_api_probe.py` | argparse, stdlib only (runs under `.venv`; uses `pytest_report`) |
| `api-client-setup` | `tcex_api_client_setup.py` | argparse, stdlib only (runs under `.venv`; uses `client_scaffold`) |
| `api-client-migrate` | `tcex_api_client_migrate.py` | argparse, stdlib only (runs under `.venv`; uses `client_scaffold`, `test_scaffold`) |
| `test-setup` | `tcex_test_setup.py` | argparse, stdlib only (runs under `.venv`; uses `test_scaffold`) |
| `test-run` | `tcex_test_run.py` | argparse, stdlib only (runs under `.venv`; uses `pytest_report`) |
| `test-migrate` | `tcex_test_migrate.py` | argparse, stdlib only (runs under `.venv`; uses `pytest_report`) |
| `migrate-to-v5` | `tcex_migrate_v5.py` | argparse, stdlib only (runs under `.venv`) |

When you add a new skill script, import `skill_io` the same way and add it to this table.
