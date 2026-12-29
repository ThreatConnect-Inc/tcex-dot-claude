---
name: test-migrate
description: Migrate a TcEx app's tcex-app-testing suite (tests/<Feature>/profiles.d/*.json profiles) to the plugin's pytest harness. A script converts every profile to a Case with a descriptive id, writes the new suite to a staging folder, checks each legacy profile's outcome against the old suite (parity), and only then replaces the old suite and deps_tests/. Every phase previews first and changes files only with --apply. Use when an app still has tcex-app-testing tests, or when asked to migrate, convert, or modernize its tests.
allowed-tools: Bash(.venv/bin/python ${CLAUDE_SKILL_DIR}/*)
---

# Migrate tcex-app-testing tests to the harness

The old framework (`tcex-app-testing`) keeps one folder per feature under `tests/`, each with a
`profiles.d/` of JSON profiles, plus generated `test_profiles.py` / `custom_feature.py` /
`validate_feature.py` files, and installs into `deps_tests/`. Nothing of it is kept: profiles
become `Case`s in plain pytest modules that run on the plugin's harness (`tests/_tcex.py`).

All commands run from the app root, exactly as written (no pipes or chains):

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_migrate.py --json                      # 1. preview
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_migrate.py --apply --json              # 2. write tests_migrated/
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_migrate.py --parity --json             # 3. compare
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_migrate.py --promote --json            # 4. preview the swap
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_migrate.py --promote --apply --json    # 5. swap
```

**Steps 2 and 5 change files. Run each only after the user has agreed to it** (the tester runs
as a sub-agent: the orchestrator asks, then passes the approval in the brief).

## 1. Preview

Lists each feature folder → module (`tests/Hex/` → `test_hex.py`), its case count (mocked /
live), and every **TODO** the script cannot port by itself. Writes nothing. Its `baseline`
result says whether step 3 can build a baseline: `credentials_set` / `credentials_missing`
(names only — the script checks the environment and `.env`; never inspect `.env` yourself,
not even for key names), `deps_tests`, and `junit_files` (candidate `--legacy-junit` files).

How a profile maps:

| Profile | Becomes |
| :------ | :------ |
| `inputs.defaults/optional/required` | `inputs` (merged; `tc_*` platform inputs other than `tc_action` are dropped — the harness sets those) |
| `stage.kvstore` | `kvstore`, minus variables nothing references |
| staged `Binary` / `BinaryArray` (base64 text in profiles) | real `bytes`: inline when short text, else a `data/<feature>/<name>.bin` file read with `(DATA / ...).read_bytes()` |
| `exit_codes` | `exit_code` (TODO when a profile allows several) |
| `exit_message` (`eq`) | `exit_message`, without tcex's trailing newline |
| `outputs` | `outputs` by output name; names not in `install.json` (runtime variables) also go in `extra_outputs`; when the profile lists only some outputs, `request_outputs` requests just those (the old framework did) |
| `Binary` / `BinaryArray` outputs (base64 text in profiles) | `bytes` values, as above |
| `op: eq` / `dd` | the value; `Unordered([...])` for `ignore_order` on a list; `DeepEq(value, exclude=[...], ignore_order=...)` otherwise |
| `op: jeq` / `json_eq` | `JsonEq(value, exclude=[...], ignore_order=...)` (deepdiff paths such as `root['origin']` are kept as written) |
| `op: is_number` / `is_url` / `is_date` / `rex` / `skip` | `IsNumber()` / `IsUrl()` / `IsDate()` / `Regex(...)` / `ANY` |
| `op: heq` | `Sha256(...)`; on a Binary output `Sha256(..., of_base64=True)` (the old hash was of the base64 text) |
| other operators | `ANY` + TODO |
| `environments` without `build` (never ran in CI) | a **live** case + TODO (keep stable checks only; recorded volatile values fail) |
| secret references in inputs: `${env.NAME}`, `${vault.key.field}`, `${env:/…/key/field}` (also `envs:`, `remote:`, `vault:`) | `Env('NAME')` / `Env('KEY_FIELD')` and a **live** case; the preview's `env_names` (and the module docstring) list every variable for `.env` |
| `${tc.…}` / `${tcenv.…}` (staged ThreatConnect objects), or a reference inside other text | left as is + TODO (stage it in the test) |
| `stage.threatconnect` (and `stage.vault` with no reference converted) | a **live** case + TODO (stage it in the test) |
| a Job app (install.json runtimeLevel Organization) | `run_job` modules checking exit code and message, + a TODO: the old suite ran against a real ThreatConnect, so fake its calls with `tc_api` (and check `result.files` / `result.results`) or keep the case live |
| `stage.request`, `stage.env`, `custom`, `validation_criteria`, service `configs` | TODO |
| non-trivial `custom_feature.py` / `validate_feature.py` / `custom.py` / `validate_custom.py` | TODO (the hook code must be ported by hand); hooks that only log a warning count as trivial |
| hand-written `tests/test_*.py` | kept + TODO (each test needs a `mocked`/`live` marker); one that only checks the tcex-app-testing version is removed by `--promote` |

Case ids are `<tc_action>__<profile name without success_/negative_>__<succeeds | fails_validation
| fails_with_exit_N>`; every case keeps `legacy='<Feature>/<profile>'`.

## 2. `--apply`

Writes `tests_migrated/` (replacing an earlier one): `__init__.py`, the harness `_tcex.py`,
`conftest.py`, one module per feature, and `migration.json` (legacy profile → case id). The old
suite is untouched. Then, by hand:

- Resolve every `# TODO(migrate):` comment. Move data files that old hooks read into
  `tests_migrated/data/` and load them in the module. A case that cannot be ported faithfully is
  dropped and replaced by an equivalent one (new id; say so in the report).
- Tidy ids that are only mechanical (keep `legacy=` as is).
- `.venv/bin/ruff format tests_migrated` (generated modules never split strings, so long lines
  stay long).

## 3. `--parity`

Runs the staged suite and compares, per legacy profile, the old outcome with the new one:

- **regressions** (passed before, not now) — must be fixed before promoting; exit 1.
- **fixed** (failed before, pass now) — check the case still tests the same thing.
- **failing_both** — known-broken before the migration; report them.

**The baseline.** tcex-app-testing fetches a ThreatConnect token before **every** test (even in
suites that never call ThreatConnect), so the old suite only runs with real `TC_API_PATH`,
`TC_API_ACCESS_ID`, and `TC_API_SECRET_KEY` (and a populated `deps_tests/`). The script loads
them itself, from the environment or the app's `.env`, hands them only to the old suite's
process, and masks them in its output; you never handle a value (never read or write `.env` —
the developer's tooling fills it). Otherwise pass
`--legacy-junit <file>` with the JUnit XML of an earlier run of the old suite — CI keeps one as
the `py311.xml` artifact of its pytest job. With neither, the result is `baseline: unavailable`
(exit 1) with the staged suite's own results: tell the user and let them choose between
providing a baseline and promoting on the staged results alone.

## 4–5. `--promote`

The preview lists what goes: `tests/conftest.py`, `custom.py`, `profiles.py`, `validate*.py`,
`tests/requirements.txt` and `requirements.lock` (without them `tcex deps` no longer builds
`deps_tests/`), every feature folder, folders left holding only `__pycache__`, a
tcex-app-testing version self-test, and `deps_tests/`; and what moves from `tests_migrated/`
into `tests/`. Files it does not recognize are listed as `keep` — review them (an old
`tests/test_data/` whose files were copied to `data/` can be deleted). With `--apply` it does
it and removes `tests_migrated/`. Finish with `/tcex:test-run`.
