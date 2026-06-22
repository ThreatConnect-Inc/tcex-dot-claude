# `.claude/scripts/` — shared runtime helpers for skill scripts

**⚠️ DO NOT DELETE. These modules are imported at runtime by the Python scripts under
`.claude/skills/`.** They have no `__main__` block, so a casual search may make them look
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

## How consumers import it

Each script resolves this directory from its own location (so it works from any working
directory) and imports `skill_io`:

```python
import sys
from pathlib import Path

# Shared helper lives in <repo>/.claude/scripts — see .claude/scripts/README.md (do not delete).
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from skill_io import OutputMode, Reporter  # noqa: E402
```

`parents[2]` from `.claude/skills/<skill>/<script>.py` is `.claude/`, so `… / 'scripts'` is
this directory.

## Consumers

| Skill | Script(s) | CLI / output |
| :---- | :-------- | :----------- |
| `tcex-app-project-scaffold` | `tcex_init.py` | **bootstrap (pre-venv, stdlib + argparse)** |
| `tcex-app-project-status` | `tcex_status.py` | **bootstrap (pre-venv, stdlib + argparse)** |
| `tcex-app-configure` | `tcex_validate.py`, `tcex_regen_config.py` | typer + rich |
| `tcex-app-review` | `tcex_check_release.py`, `tcex_check_self_serve.py` | typer + rich |
| `tcex-app-migrate` | `tcex_migrate_run.py`, `tcex_bootstrap_app_spec.py`, `tcex_bump_versions.py`, `tcex_fix_decorator_imports.py`, `tcex_cleanup_legacy.py`, `tcex_bump_requirements.py` (step 4 regenerate runs `tcex-app-configure/tcex_regen_config.py`) | typer + rich |
| `tcex-app-plan` | `tcex_plan_new.py` | typer + rich |
| `tcex-app-lint` | `tcex_lint.py` | typer + rich |

When you add a new skill script, import `skill_io` the same way and add it to this table.
