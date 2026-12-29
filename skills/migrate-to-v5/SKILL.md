---
name: migrate-to-v5
description: Run the mechanical phase of a TcEx 4 → TcEx 5 migration (Pydantic 1 → 2). One script previews, then with --apply rewrites requirements.txt (tcex>=5.0.0,<5.1.0), removes requirements.lock, sets sdkVersion, and ports the app's pydantic code (validator → field_validator, Optional fields get "= None", Extra.* → strings), flagging every Pydantic 1 construct it cannot port; --deps rebuilds deps/ safely and --verify import-checks the app under deps/. Gated on a passing test suite on the plugin harness. Use when upgrading a TcEx 4 app to TcEx 5.
allowed-tools: Bash(.venv/bin/python ${CLAUDE_SKILL_DIR}/*)
---

# TcEx 4 → 5 — script-driven mechanical phase

TcEx 5 is TcEx 4 on **Pydantic 2**: the tcex API apps call (`self.in_`, `self.out`, playbook,
exit, session, `tcex.input.field_type`) is unchanged; Python stays 3.11. What breaks is the app's
own pydantic code, mostly `app_inputs.py`: a Pydantic 1 `validator(...)` around a tcex helper
(`always_array`, `entity_input`, ...) fails at import, and an `X | None` field without a default
becomes **required**. `tcex migrate` (tcex-cli 1 and 2) does not touch any of this — its rules are
TcEx 2/3 → 4 only — so this skill does the deterministic part and lists the rest.

A TcEx 2/3 app goes to TcEx 4 first (`tcex:migrate-to-v4`), then here.

All commands run from the app root, exactly as written (no pipes or chains):

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_migrate_v5.py --json            # 1. preview
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_migrate_v5.py --apply --json    # 2. write
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_migrate_v5.py --deps --json     # 4. tcex deps
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_migrate_v5.py --verify --json   # 5. import check
```

## The flow

| # | Step | How |
| :- | :--- | :-- |
| 0 | **Test gate**: the app's tests are on the plugin harness and pass on TcEx 4 | `tcex:test-migrate` / `tcex:tester`, then `/tcex:test-run` (all green, before any change) |
| 1 | Preview | this script (writes nothing) |
| 2 | `--apply` (after the user agrees) | this script; refuses while the test gate is not ready (`--skip-test-gate` overrides, with a warning) |
| 3 | tcex-cli 2 in `.venv` | `tcex:setup` (`tcex-cli>=2.0.0,<3.0.0`, gated) — TcEx 5 pairs with tcex-cli 2 (both on Pydantic 2) |
| 4 | `--deps` | this script: `tcex deps` with `PYTHONPATH` removed (below) |
| 5 | `--verify` | this script: `deps/` holds tcex 5.x and pydantic 2.x; `app_inputs` and `app` import (an import failure shows the end of the traceback — usually a `manual` item from step 1, e.g. `root_validator` without `skip_on_failure=True`) |
| 6 | Manual items | every `manual` entry from the preview (below) |
| 7 | Tests | `/tcex:test-run`; update expectations that changed **because of Pydantic 2** (below) |
| 8 | Config + version | `tcex:spec-sync` regenerates `install.json` etc. (never `--app-input`); bump `programVersion` and add a release note ("Upgraded to TcEx 5 / Pydantic 2") |

### What `--apply` changes

| File | Change |
| :--- | :----- |
| `requirements.txt` | `tcex` line → `tcex>=5.0.0,<5.1.0`; a Pydantic 1 pin (`pydantic<2`, `pydantic~=1.10`, `pydantic==1.*`) is removed; other pydantic lines are flagged |
| `requirements.lock` | removed — `tcex deps` prefers a lock, and a TcEx 4 lock would vendor tcex 4 / pydantic 1 again; step 4 writes a new one |
| `tests/requirements.txt`, `tests/requirements.lock`, `deps_tests/` | removed — the old test framework's dependencies. `tcex deps` builds `deps_tests/` (tcex-app-testing, pydantic 1) whenever `tests/requirements.txt` exists; the plugin harness needs none of it |
| `app_spec.yml` | `sdkVersion: 5.0.0` (a non-4.x value is refused: migrate to 4 first) |
| `*.py` (app code; not `deps/`, `tests/`, `local-*`, dot or build folders) | `validator(f, allow_reuse=True)` → `field_validator(f)`; `pre=True` → `mode='before'`; `check_fields=` kept; the `pydantic` import follows. `X \| None` / `Optional[X]` / `Union[..., None]` fields without a default → `= None` (Pydantic 1 made them optional; this keeps that). `Extra.allow/ignore/forbid` → `'allow'/...` (and the `Extra` import goes when unused). The original formatting and comments are kept. |

### Manual items (the preview's `manual` list, with file:line)

- `validator(...)` with `always=`, `each_item=`, or a computed `pre=` — left as is; port to
  `field_validator` by hand (`always` → `Field(validate_default=True)`).
- A validator function that takes `values`, `field`, or `config` — Pydantic 2 passes
  `info: ValidationInfo` (`info.data`, `info.field_name`).
- `root_validator` → `model_validator(mode=...)` (signature changes); `class Config` →
  `model_config = ConfigDict(...)`; `__get_validators__` → `__get_pydantic_core_schema__`;
  `__fields__` → `model_fields`.
- Keywords on pydantic calls: `regex=` → `pattern=`, `min_items=`/`max_items=` →
  `min_length=`/`max_length=`, `const=` → `Literal[...]`.
- `.dict()` / `.json()` / `.parse_obj()` / `.parse_raw()` / `.schema()` / `.construct()` /
  `.update_forward_refs()` → `model_dump()` / `model_dump_json()` / `model_validate()` / ... —
  **only on pydantic models**: the scan cannot tell types, so `response.json()` on a requests
  response is a false positive to dismiss.
- Not detected at all (review by reading): union coercion (Pydantic 2 "smart" unions may pick a
  different member), stricter type coercion (e.g. int → str is no longer implicit), service apps
  that read `self.model.tc_svc_*` (TcEx 5 reads `self.tc_svc_*`).

### Why `--deps` exists (do not run bare `tcex deps` mid-migration)

The app's settings put `deps/` on `PYTHONPATH`. Until it is rebuilt, `deps/` holds TcEx 4's
**pydantic 1**, and tcex-cli 2 (Pydantic 2) would import it instead of its own and crash
(`No module named 'pydantic.json_schema'`). `--deps` runs `.venv/bin/tcex deps` with `PYTHONPATH`
removed and logs to `.claude/cache/migrate-to-v5/deps.log`. Re-run it whenever `requirements.txt`
changes later.

### Test expectations that change on TcEx 5

Pydantic 2 words validation errors differently, so **input-validation exit messages change**
(exit codes do not). On String Operations every changed case was a `__fails_validation` case:

```text
TcEx 4: input_strings: none is not an allowed value
TcEx 5: input_strings,list[function-after[_validate(), str]]: Input should be a valid list
        input_strings,function-after[_validate(), str]: Input should be a valid string
```

Update those expected messages (the tester's rule: say the cause — "Pydantic 2 error wording").
Any other change — an output value, an exit code, an app-raised message — is a real behavior
change: investigate it, do not just re-record it. (The internal labels in `loc` such as
`list[function-after[...]]` come from tcex's `Input.validation_exit_message` joining Pydantic 2's
union-member locations; that is a TcEx SDK formatting issue, reported upstream, not app code.)

### `tcex spec-tool --app-input` is off-limits on TcEx 5

tcex-cli 2's generated `app_inputs.py` still uses Pydantic 1 `validator(..., allow_reuse=True,
pre=True)`, which fails under TcEx 5. Never regenerate `app_inputs.py`; if one is generated
anyway, run this script's preview / `--apply` on it.
