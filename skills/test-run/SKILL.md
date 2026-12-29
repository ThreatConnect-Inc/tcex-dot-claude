---
name: test-run
description: Run a TcEx app's pytest suite (the plugin harness in tests/_tcex.py) and report each failure as its case id, the assertion diff, and the app's exit code, exit message, and log errors. Selects tests by path, -k expression, or marker (mocked / live), runs live tests only on request, and never in CI. Use whenever tests need to run — after writing or changing tests, after an app change, while debugging one case, or as a release check.
allowed-tools: Bash(.venv/bin/python ${CLAUDE_SKILL_DIR}/*)
---

# Run the app's tests

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_test_run.py --json [PATH ...] [-k EXPR] [-m EXPR] [--live] [--last-failed] [--exitfirst] [--workers N] [--coverage]
```

Run it from the app root, exactly as written (no pipes, redirects, or `&&` chains — the
skill's allow rule matches the bare command only). It runs pytest with the app's `.venv`
interpreter and **without `PYTHONPATH`** (the app's `tests/conftest.py` sets up `sys.path`;
a `PYTHONPATH` naming `deps_tests` would defeat the harness's isolation from `.venv`). JUnit
XML and the full console log go to `.claude/cache/test-run/`.

| Option | Effect |
| :----- | :----- |
| `PATH ...` | files, folders, or node ids (default `tests`) |
| `-k EXPR` | tests whose id matches, e.g. `-k hex_to_float__empty` — case ids are the parametrize ids |
| `-m EXPR` | markers: `mocked`, `live`, `"not live"` |
| `--live` | also run `@pytest.mark.live` tests (real APIs; the test process loads credentials from the environment or the app's `.env`); refused when `CI` is set |
| `--last-failed` | only the tests that failed last run |
| `--exitfirst` | stop at the first failure |
| `--workers N` | run in parallel with pytest-xdist (`auto` = one worker per CPU); use it for full-suite runs, not for one case. Needs pytest-xdist in `.venv` (`tcex:setup`) |
| `--coverage` | measure which lines and branches of the app's own code the run executed (pytest-cov; works with `--workers`). Writes `coverage.xml` (Cobertura, for GitLab), `coverage.json`, and `htmlcov/index.html` next to the JUnit file. Needs pytest-cov in `.venv` |

Without `--live`, live tests are **skipped** with a reason, so a plain run is the CI suite.

**Credentials.** Only a `--live` run reads `.env`, and pytest reads it in its own process; this
skill never handles a value. After pytest exits, every `.env` value is masked as
`***<NAME>***` in the JUnit XML and console log (and the harness masks the app's logs), so the
report, those files, and the app log paths it lists are safe to read. Don't read `.env` itself.

## Reading the JSON

- `exit_code` / `exit_meaning` — pytest's: 0 all passed, 1 failures, 2 interrupted, 4 usage or
  collection error, 5 nothing collected.
- `counts` — passed / failed / error / skipped / total.
- `failures[]` — per failing test: `classname`, `name`, `case_id`, `message`, and `details`: the
  trimmed traceback. For harness tests `details` holds the assertion diff (`Differing items:`
  names the output that differed) and the harness's `explain()` block: exit code, exit message,
  the app log path, its ERROR/WARNING lines, and its last lines.
- `skipped_reasons[]` — e.g. live tests not enabled, or a live test's env var unset.
- `tcex_version` / `pydantic_version` — what `deps/` holds (the app ran with these); `app_logs` —
  where every case's run is kept: `log/tests/<module>/<test>/<case>/run-N/log/app.log` (and
  `out/`), for passing cases too; replaced on each run.
- `coverage` (with `--coverage`) — `percent` (lines + branches), `statements`, `missing`,
  `branches`, and `files[]` lowest first: `file`, `percent`, `missing_lines`, `missing_branches`;
  plus the `xml` and `html` report paths. Measured: the app's own code — not tests, `deps/`,
  `local-*` helpers, the tcex template entry points (`run.py`, `*_app.py`), or the
  plugin-managed `api_client/client_abc.py`. Use the missing lines to find actions, branches,
  and error paths with no case; coverage is a pointer to gaps, not a goal to game.
- `collection_error` — set when pytest ran no tests (exit 2/3/4): the end of its output. The
  harness reports its rule violations here (missing `mocked`/`live` marker, a non-descriptive or
  duplicate case id, `ids=case_id` missing).

## Harness messages that are not test bugs

- **"the app imported packages that are not in deps/"** — the app needs a package that is
  missing from `requirements.txt` (it only resolved from `.venv`). Add it and run `tcex deps`.
- **"mocked test tried to reach the network: <host>"** — mock that call (`tc_api` for
  `threatconnect.mocked.invalid`, `responses` for a vendor host), or the case belongs under
  `@pytest.mark.live`.
- **"a mocked test uses Env(...)"** — credentials belong to live cases only.
- **skipped "live test: set NAME"** — the user puts `NAME` in `.env`.
- **"no deps/ directory"** — run `tcex deps` first.
