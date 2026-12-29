---
name: patterns-check
description: Scan a TcEx 4 app's hand-written Python for TcEx 2/3 leaks and TcEx 4 anti-patterns. A deterministic script (tcex_lint.py) greps app.py/app_inputs.py (and other app modules) for fixed, unambiguous violations — wrong import paths, field_types vs field_type, self.tcex.exit( vs .exit.exit(, self.tcex.log. vs self.log., tcex.playbook.read/write, Args class, module-level TcEx() — and reports file:line + a fix. Used by tcex:engineer during code review and after implementation. Complements ruff (style); this checks framework conformance.
allowed-tools: Bash(.venv/bin/python ${CLAUDE_SKILL_DIR}/*)
---

# TcEx App Lint — TcEx 4 pattern conformance

Code review for a TcEx 4 app splits into a **deterministic half** (fixed anti-patterns a grep can
catch) and a **judgment half** (logic, design, framework-correctness that needs reading). This skill
owns the deterministic half so the engineer never relies on remembering each anti-pattern.

This is **not** a style linter — `ruff` already does style, imports, and `TYPE_CHECKING` hygiene.
`tcex_lint.py` checks **TcEx 4 framework conformance**: TcEx 2/3 idioms that compile but are wrong
in TcEx 4.

## What the script catches (deterministic — script)

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_lint.py
```

Greps the app's hand-written `.py` files (skips `deps/`, `.venv/`, `.claude/`, build dirs, and the
regenerated template files `run.py`/`playbook_app.py`) and reports each hit as `file:line` with a
fix hint. Exit `1` if any are found, `0` when clean. `--app-dir PATH` / `--output` supported.

| Anti-pattern | Why it's wrong (the fix) |
| :----------- | :----------------------- |
| `from tcex.tcex import TcEx` | Wrong import — App base is `from tcex.app.playbook_app import PlaybookApp` |
| `from tcex.input.field_types …` | Plural — the module is `field_type` (singular) |
| `self.tcex.exit(…)` | Must be `self.tcex.exit.exit(code, msg)` |
| `self.tcex.log.…` | Must be `self.log.<level>(…)` |
| `tcex.playbook.read/write(…)` | TcEx 3 I/O — use `self.tcex.app.playbook.create.<type>(…)` / `.read.<type>()` |
| `class Args` | TcEx 2/3 input class — use Pydantic `BaseModel`(s) in `app_inputs.py` |
| `self.args` | TcEx 2/3 input access — `cast(...)` `self.in_` and use `in_.<field>` |
| `tcex = TcEx()` (module level) | TcEx 4 apps extend `PlaybookApp`; no module-level `TcEx()` |

It is carefully scoped to avoid false positives — e.g. it does **not** flag the correct
`self.tcex.exit.exit(`, `self.tcex.app.playbook.create.*`, `self.log.*`, or `field_type` (singular).

## What stays the engineer's judgment (model)

The scanner surfaces facts; it does **not** decide these — the engineer does, by reading the code:

- A **missing `cast('Model', self.in_)`** at the top of an action method (needs AST + intent).
- **Output-variable names** in `app.py` matching `app_spec.yml`'s `outputVariables` (cross-file).
- **Non-required inputs** validated before use (`| None = None` fields not assumed non-null).
- Whether **exception handling** is sound (not silently swallowing) and the **logic** is correct.

## When the engineer runs it

- During **code review** — run it first to clear the mechanical anti-patterns, then apply the
  judgment checks above on what remains.
- After **implementation** — alongside `ruff check --fix . && ruff format .` (ruff = style; this =
  TcEx-4 conformance). Resolve every hit before reporting the work complete.
