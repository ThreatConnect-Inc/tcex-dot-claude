---
name: api-client-migrate
description: Migrate a TcEx app's micro-SDK — a git submodule (e.g. tcm/virustotal) or an in-repo client folder (e.g. threatcheck/), including one that wraps a third-party vendor library — to the standard api_client/ layout (plugin-managed client_abc.py + app-owned client.py). A script maps the surface the app actually uses (call chains with file:line), the transport, auth/retry/error/paging behavior and app logic that must stay in the app; --apply creates api_client/ and a migration checklist; the tcex:api-client agent ports the methods and the engineer switches the app; --remove-source deletes the old code only after the app no longer imports it. Gated on the test suite being on the plugin harness. Use when an app has a micro-SDK submodule or client folder, or when asked to standardize an app's API client. Only the current app is migrated.
allowed-tools: Bash(.venv/bin/python ${CLAUDE_SKILL_DIR}/*)
---

# Migrate a micro-SDK to `api_client/`

Target layout, rules, and the base-class API: the `tcex:api-client-setup` skill and the
`api_client/client_abc.py` docstring. Only vendor API code goes in `api_client/`; TcEx inputs, playbook outputs,
and ThreatConnect mapping stay in the app.

Commands (from the app root, exactly as written; no pipes or chains):

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_api_client_migrate.py --json                         # 1. analyze
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_api_client_migrate.py --apply --vendor "<Vendor>" --base-url <url> --auth <kind> [--auth-name <name>] --json   # 2. scaffold
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_api_client_migrate.py --remove-source --json         # 5. preview removal
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_api_client_migrate.py --remove-source --apply --json # 6. remove
```

Add `--source <path>` when the micro-SDK is not detected or there are several candidates.

## The flow

| # | Step | Who / how |
| :- | :--- | :-------- |
| 0 | **Test gate**: the app's tests are on the plugin harness and green | `tcex:tester` (`tcex:test-migrate` first for a tcex-app-testing suite), `/tcex:test-run` |
| 1 | Analyze (writes nothing): report the source, its kind, transport, the surface table, hints, app-logic files, and the gate to the user | this script |
| 2 | `--apply` (after the user agrees): creates `api_client/` beside the old code, writes `.claude/plans/YYYY-MM/YYYYMMDD_api_client_migration.md`; refused while the gate is blocked (`--skip-test-gate` only with the user's explicit yes) | this script; vendor / base URL / auth from the analysis (`base_urls`, auth hints) |
| 3 | Port every checklist item into `api_client/client.py`; list app-logic code from the old package | `tcex:api-client` |
| 3b | Switch `app.py` to `Client.from_tcex(...)` and `ApiError` subclasses; move the listed app logic into the app | `tcex:engineer` |
| 4 | Full mocked suite passes with unchanged expectations (any behavior change is listed and justified, never re-recorded silently) | `tcex:tester` |
| 5–6 | `--remove-source` preview, then `--apply` after the user agrees: refused while any app file still imports the old package | this script |
| 7 | `requirements.txt`: keep what `api_client/client.py` still imports (a vendor library stays); `tcex deps`; commit | engineer, user |

## Reading the analysis

- `source` — `{path, kind: submodule | folder}`.
- `surface.calls` — every call chain the app makes into the micro-SDK, with `file:line`
  (`self.vt_sdk.files().get()`): this is the list of `Client` methods to write. Nothing else is
  ported (old endpoints the app never calls are dropped).
- `analysis.transport` — `requests / tcex session` (default `_send`) or
  `third-party library (<name>)`: override `_send` in `client.py` to call the library and return an
  `ApiResponse`; turn the library's retries off, or set `retry_owner = 'library'`.
- `analysis.hints` (auth / retries / paging), `base_urls`, `error_classes` — what to carry over
  or replace with ClientABC behavior (ClientABC owns retries and 429 handling now; vendor specifics such
  as a quota callback go in `on_rate_limit`).
- `analysis.app_logic` — files with TcEx / playbook / ThreatConnect code: these move into the
  app, not `api_client/`.
- `test_gate` — `ready` or `blocked` with the reason.

## Rules

- Never delete the old code before step 4 is green; never edit `api_client/client_abc.py` (a hook blocks
  it; write `.claude/plans/YYYY-MM/YYYYMMDD_api-client-issue-<slug>.md` instead).
- Keep the app's behavior: same outputs, exit codes, and messages unless the user approves a
  change (better messages from ClientABC are a change: list them).
- One app per run. For another app of the same vendor, migrate it separately and reuse this
  app's `api_client/client.py` as the starting point.
- Removing a submodule stages `git rm` changes; nothing is committed or pushed.
