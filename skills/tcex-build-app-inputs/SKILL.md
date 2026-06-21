---
name: tcex-build-app-inputs
description: Generate and validate app_inputs.d/*.json fixtures for `tcex run`, tailored per tc_action, that stage realistic values and never put a literal secret into the file (encrypt:true params are routed to .env as ${env.KEY}). Invoke when building or regenerating a local-run fixture for a TcEx Playbook app, or when testing the app after an update/migration.
---

# Build app_inputs.d Fixtures

`tcex run --config app_inputs.d/<name>.json` is the repeatable post-change / post-migration
test harness for a Playbook app. This skill produces those fixtures so they are (a) tailored to a
specific `tc_action`, (b) stage realistic values, and (c) **never** contain a literal value for any
`encrypt: true` param — those are routed to `.env` and referenced as `${env.KEY}`.

`app_spec.yml` is the single source of truth for which params exist, which are encrypted, and which
action each param belongs to. Read it; do not guess.

**Scope: `app_inputs.d/` only.** Root `app_inputs-*.json` files are out of scope.

---

## The `${env.KEY}` syntax (read this first)

A staged value of the form `${env.KEY}` is resolved from the environment / `.env` at run time. The
working form uses a **dot**:

- Correct: `"#App:1022:vault_token!String": "${env.VAULT_TOKEN}"`
- Wrong: `${env:VAULT_TOKEN}` (colon form does **not** resolve — it is treated as a literal and
  will leak / fail the secret check).

The skill **cannot** read or write `.env` (permission-gated). After choosing the env KEY for each
routed param, tell the user the exact keys to set in `.env`. An unset `${env.KEY}` resolves to empty
and surfaces as a `field required` validation error at run time.

---

## Workflow

### 1. Seed (structural correctness)

Generate a skeleton from `install.json` so the variable **ids / names / types** are correct (this
alone prevents the id-mismatch class of bug):

```bash
.venv/bin/tcex app-inputs --name <name> --description "<desc>" --include-optional
```

- `--name <name>` → writes `app_inputs.d/<name>.json` (e.g. `list_keys`, `read_keys`, `write_keys`).
- `--description "<desc>"` → a one-line description of what the fixture exercises.
- `--include-optional` → include optional params so you can prune deliberately in step 3 (omit it to
  be prompted per optional param).

This is an interactive command (it prompts for optional-param inclusion and playbook data types) and
overwrites only after confirming. Use it as the structural starting point, then customize.

### 2. Read `app_spec.yml`

Collect, from `app_spec.yml`:

- **The `encrypt: true` param-name set** — every one of these MUST be routed to `${env.KEY}`.
  (For this app: only `vault_token`.)
- **Each param's `display` clause** — controls which `tc_action` the param belongs to.
- **Required-ness** — required params must be present (and, if encrypted, env-referenced).
- **The action's declared outputs** from `outputData` — these populate
  `tc_playbook_out_variables` (they are outputs, **not** staged).

### 3. Customize for the target `tc_action`

- Set `inputs.tc_action` to the chosen action (must match a `validValues` entry exactly).
- **Prune inputs to the per-action set.** Keep a param when its `display` is empty (always shown) or
  its `display` clause names the chosen action. For this app:

  | Param | `display` | Belongs to |
  | :---- | :-------- | :--------- |
  | `tc_action`, `vault_url`, `vault_token`, `vault_mount`, `path` | (none) | every action |
  | `read_keys` | `tc_action in ('Read Keys')` | Read Keys only |
  | `write_keys` | `tc_action in ('Write Keys')` | Write Keys only |

  e.g. a **List Keys** fixture keeps only `tc_action`, `vault_url`, `vault_token`, `vault_mount`,
  `path`; **Read Keys** adds `read_keys`; **Write Keys** adds `write_keys`.

- **Stage realistic values** in `stage.kvstore` for every kept variable, keyed by the exact
  `#App:...` reference from `inputs`.

- **Secret / connection routing:**
  - Every `encrypt: true` param **MUST** be staged as `${env.KEY}`. A literal is a violation.
    (`vault_token` → `${env.VAULT_TOKEN}`.)
  - Connection params `vault_url` and `vault_mount` **SHOULD** also be routed to `${env.KEY}` for
    portability (matches the existing fixtures: `${env.VAULT_URL}`, `${env.VAULT_MOUNT}`).
  - Non-secret **data** params stay **literal** — `path` (e.g. `"int/pytest/app"`), and the
    `read_keys` / `write_keys` `KeyValueArray` payloads (lists of `{"key": ..., "value": ...}`).

- **Env KEY naming:** default `KEY = uppercase(param name)` (`vault_token` → `VAULT_TOKEN`). The
  convention is **not** strictly mechanical — the existing `read_keys.json` uses
  `${env.VAULT_MOUNT1}`. Surface the chosen KEY for each routed param to the user; do not invent
  silently.
  - **On regeneration of an existing fixture, reuse the env KEY already present in that file** rather
    than re-deriving it (so a populated `${env.VAULT_MOUNT1}` is preserved, not reset to
    `VAULT_MOUNT`).

- **Populate `tc_playbook_out_variables`** with the action's declared output variables from
  `app_spec.yml` `outputData`. These are **outputs** — they are listed under `inputs` as the
  requested-output set but are **not** staged in `stage.kvstore`.

### 4. Validate

```bash
.venv/bin/python .claude/skills/tcex-build-app-inputs/tcex_check_app_inputs.py app_inputs.d/<name>.json
```

The validator (see below) fails on a literal secret or a `#App:` input reference missing from
`stage.kvstore`, and exits 0 when clean. With no path it globs `app_inputs.d/*.json`.

### 5. Report and hand off

- State the env KEYs the user must set in `.env` (the skill cannot write `.env`).
- The user runs `.venv/bin/tcex run --config app_inputs.d/<name>.json` with `.env` populated and
  confirms `exit-code=0`.

---

## Reference fixture shape

A **List Keys** fixture (only that action's inputs; `vault_token` env-referenced; `path` literal):

```json
{
  "description": "Basic run of the action \"List Keys\", should output 'list.keys' and 'request_id'",
  "inputs": {
    "path": "#App:1022:path!String",
    "tc_action": "List Keys",
    "vault_mount": "#App:1022:vault_mount!String",
    "vault_token": "#App:1022:vault_token!String",
    "vault_url": "#App:1022:vault_url!String"
  },
  "stage": {
    "kvstore": {
      "#App:1022:path!String": "int/pytest/app",
      "#App:1022:vault_mount!String": "${env.VAULT_MOUNT}",
      "#App:1022:vault_token!String": "${env.VAULT_TOKEN}",
      "#App:1022:vault_url!String": "${env.VAULT_URL}"
    }
  }
}
```

A **Read Keys** fixture additionally carries `read_keys` (a literal `KeyValueArray`) and
`tc_playbook_out_variables` (the requested outputs, unstaged):

```json
{
  "inputs": {
    "read_keys": "#App:1022:read_keys!KeyValueArray",
    "tc_action": "Read Keys",
    "tc_playbook_out_variables": ["#App:9876:one!String", "#App:9876:two!String"]
  },
  "stage": {
    "kvstore": {
      "#App:1022:read_keys!KeyValueArray": [
        {"key": "one", "value": "one"},
        {"key": "two", "value": "two"}
      ]
    }
  }
}
```

(`tc_playbook_out_variables` has no `stage.kvstore` entry — it is the output set, not staged input.)

---

## Validator: `tcex_check_app_inputs.py`

Deterministic guard for the two invariants. Run with `.venv/bin/python`.

```bash
# Validate specific fixtures
.venv/bin/python .claude/skills/tcex-build-app-inputs/tcex_check_app_inputs.py \
    app_inputs.d/list_keys.json app_inputs.d/read_keys.json app_inputs.d/write_keys.json

# Validate every fixture (default glob app_inputs.d/*.json)
.venv/bin/python .claude/skills/tcex-build-app-inputs/tcex_check_app_inputs.py

# Content mode (used by the PreToolUse hook): read candidate JSON from stdin
cat candidate.json | .venv/bin/python \
    .claude/skills/tcex-build-app-inputs/tcex_check_app_inputs.py \
    --check-content --secrets --path app_inputs.d/list_keys.json
```

**Checks** (grounded in `app_spec.yml`):

1. **Secret-leak** — for each `encrypt: true` param present in the fixture, its staged value (in
   `stage.kvstore`) must match `${env.KEY}` (dot form). A literal **fails**. Only that param's own
   staged value is examined, and only when it is a string (non-string values are never coerced).
2. **Alignment** — every **string** input value that is a `#App:...` reference must have a matching
   key in `stage.kvstore`. `tc_playbook_out_variables` (unstaged outputs) and non-string input
   values (e.g. `KeyValueArray` payloads) are excluded.

**Flags:** `--check-content` (read JSON from stdin), `--path <p>` (context for messages /
`app_spec.yml` lookup), `--secrets` (secret-leak check only), `--output auto|human|json|plain`.
**Exit:** `0` clean, non-zero on any violation; messages go to stderr.

> A PreToolUse hook runs this validator in `--check-content --secrets` mode on `Write`/`Edit` of an
> `app_inputs.d/*.json`, blocking a literal secret before it reaches disk. The on-disk run (step 4)
> is the full backstop.
