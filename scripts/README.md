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
| `skills/project-init/tcex_init.py` | preview settings drift, and apply the merge with `--sync-settings` |
| `skills/env-check/tcex_status.py` | report settings drift in the Project settings row |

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
| `project-init` | `tcex_init.py` | **bootstrap (pre-venv, stdlib + argparse)** |
| `env-check` | `tcex_status.py` | **bootstrap (pre-venv, stdlib + argparse)** |
| `spec-sync` | `tcex_validate.py`, `tcex_regen_config.py` | typer + rich |
| `release-check` | `tcex_check_release.py`, `tcex_check_self_serve.py` | typer + rich |
| `migrate-to-v4` | `tcex_migrate_run.py`, `tcex_bootstrap_app_spec.py`, `tcex_bump_versions.py`, `tcex_fix_decorator_imports.py`, `tcex_cleanup_legacy.py`, `tcex_bump_requirements.py` (step 4 regenerate runs `spec-sync/tcex_regen_config.py`) | typer + rich |
| `plan` | `tcex_plan_new.py` | typer + rich |
| `lint-patterns` | `tcex_lint.py` | typer + rich |
| `test-inputs` | `tcex_check_app_inputs.py` | argparse (+ PyYAML; runs under `.venv`) |

When you add a new skill script, import `skill_io` the same way and add it to this table.
