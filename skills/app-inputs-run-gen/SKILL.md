---
name: app-inputs-run-gen
description: Generate and validate app_inputs.d/*.json run inputs for `tcex run` (not app_inputs.py, the input models), tailored per tc_action, that stage realistic values and never put a literal secret into the file (encrypt:true params are routed to .env as ${env.KEY}). Invoke when building or regenerating a local-run fixture for a TcEx Playbook app, or when testing the app after an update/migration.
allowed-tools: Bash(.venv/bin/python ${CLAUDE_SKILL_DIR}/*)
---

# Build app_inputs.d Fixtures

`tcex run --config app_inputs.d/<name>.json` is the repeatable post-change / post-migration
test harness for a Playbook app. This skill produces those fixtures so they are (a) tailored to a
specific `tc_action`, (b) stage realistic values, and (c) **never** contain a literal value for any
`encrypt: true` param — those are routed to `.env` and referenced as `${env.KEY}`.

`app_spec.yml` is the single source of truth for which params exist, which are encrypted, and which
action each param belongs to. Read it; do not guess.

**Scope: `app_inputs.d/` only.** Root `app_inputs-*.json` files are out of scope.

> The examples below use a **generic example app** — an integration with a connection
> (`base_url`, `api_token`, `workspace`), a data param (`path`), and three actions
> (`List Items`, `Get Item`, `Create Item`). Substitute the real params/actions from the target
> app's `app_spec.yml`. `#App:1234:` is the conventional placeholder instance id — a real fixture
> uses the app's actual id.

---

## The `${env.KEY}` syntax (read this first)

A staged value of the form `${env.KEY}` is resolved from the environment / `.env` at run time. The
working form uses a **dot**:

- Correct: `"#App:1234:api_token!String": "${env.API_TOKEN}"`
- Wrong: `${env:API_TOKEN}` (colon form does **not** resolve — it is treated as a literal and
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

- `--name <name>` → writes `app_inputs.d/<name>.json` (e.g. `list_items`, `get_item`, `create_item`).
- `--description "<desc>"` → a one-line description of what the fixture exercises.
- `--include-optional` → include optional params so you can prune deliberately in step 3 (omit it to
  be prompted per optional param).

This is an interactive command (it prompts for optional-param inclusion and playbook data types) and
overwrites only after confirming. Use it as the structural starting point, then customize.

### 2. Read `app_spec.yml`

Collect, from `app_spec.yml`:

- **The `encrypt: true` param-name set** — every one of these MUST be routed to `${env.KEY}`.
  (In the running example, the only encrypted param is `api_token`.)
- **Each param's `display` clause** — controls which `tc_action` the param belongs to.
- **Required-ness** — required params must be present (and, if encrypted, env-referenced).
- **The action's declared outputs** from `outputData` — these populate
  `tc_playbook_out_variables` (they are outputs, **not** staged).

### 3. Customize for the target `tc_action`

- Set `inputs.tc_action` to the chosen action (must match a `validValues` entry exactly).
- **Prune inputs to the per-action set.** Keep a param when its `display` is empty (always shown) or
  its `display` clause names the chosen action. Worked example:

  | Param | `display` | Belongs to |
  | :---- | :-------- | :--------- |
  | `tc_action`, `base_url`, `api_token`, `workspace`, `path` | (none) | every action |
  | `item_id` | `tc_action in ('Get Item')` | Get Item only |
  | `item_data` | `tc_action in ('Create Item')` | Create Item only |

  e.g. a **List Items** fixture keeps only `tc_action`, `base_url`, `api_token`, `workspace`,
  `path`; **Get Item** adds `item_id`; **Create Item** adds `item_data`.

- **Stage realistic values** in `stage.kvstore` for every kept variable, keyed by the exact
  `#App:...` reference from `inputs`.

- **Secret / connection routing:**
  - Every `encrypt: true` param **MUST** be staged as `${env.KEY}`. A literal is a violation.
    (`api_token` → `${env.API_TOKEN}`.)
  - Connection params like `base_url` and `workspace` **SHOULD** also be routed to `${env.KEY}` for
    portability (e.g. `${env.BASE_URL}`, `${env.WORKSPACE}`).
  - Non-secret **data** params stay **literal** — `path` (e.g. `"records/active"`), and any
    `KeyValueArray` payload such as `item_data` (a list of `{"key": ..., "value": ...}`).

- **Env KEY naming:** default `KEY = uppercase(param name)` (`api_token` → `API_TOKEN`). The
  convention is **not** strictly mechanical — an existing fixture may use a suffixed key like
  `${env.WORKSPACE1}`. Surface the chosen KEY for each routed param to the user; do not invent
  silently.
  - **On regeneration of an existing fixture, reuse the env KEY already present in that file** rather
    than re-deriving it (so a populated `${env.WORKSPACE1}` is preserved, not reset to `WORKSPACE`).

- **Populate `tc_playbook_out_variables`** with the action's declared output variables from
  `app_spec.yml` `outputData`. These are **outputs** — they are listed under `inputs` as the
  requested-output set but are **not** staged in `stage.kvstore`.

### 4. Validate

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_check_app_inputs.py app_inputs.d/<name>.json
```

The validator (see below) fails on a literal secret or a `#App:` input reference missing from
`stage.kvstore`, and exits 0 when clean. With no path it globs `app_inputs.d/*.json`.

### 5. Report and hand off

- State the env KEYs the user must set in `.env` (the skill cannot write `.env`).
- The user runs `.venv/bin/tcex run --config app_inputs.d/<name>.json` with `.env` populated and
  confirms `exit-code=0`.

---

## Reference fixture shape

A **List Items** fixture (only that action's inputs; `api_token` env-referenced; `path` literal):

```json
{
  "description": "Basic run of the action \"List Items\", should output 'item.ids' and 'request_id'",
  "inputs": {
    "path": "#App:1234:path!String",
    "tc_action": "List Items",
    "workspace": "#App:1234:workspace!String",
    "api_token": "#App:1234:api_token!String",
    "base_url": "#App:1234:base_url!String"
  },
  "stage": {
    "kvstore": {
      "#App:1234:path!String": "records/active",
      "#App:1234:workspace!String": "${env.WORKSPACE}",
      "#App:1234:api_token!String": "${env.API_TOKEN}",
      "#App:1234:base_url!String": "${env.BASE_URL}"
    }
  }
}
```

A **Create Item** fixture additionally carries `item_data` (a literal `KeyValueArray`) and
`tc_playbook_out_variables` (the requested outputs, unstaged):

```json
{
  "inputs": {
    "item_data": "#App:1234:item_data!KeyValueArray",
    "tc_action": "Create Item",
    "tc_playbook_out_variables": ["#App:1234:item.id!String", "#App:1234:item.name!String"]
  },
  "stage": {
    "kvstore": {
      "#App:1234:item_data!KeyValueArray": [
        {"key": "name", "value": "Example"},
        {"key": "status", "value": "active"}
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
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_check_app_inputs.py \
    app_inputs.d/list_items.json app_inputs.d/get_item.json app_inputs.d/create_item.json

# Validate every fixture (default glob app_inputs.d/*.json)
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_check_app_inputs.py

# Content mode (used by the PreToolUse hook): read candidate JSON from stdin
cat candidate.json | .venv/bin/python \
    ${CLAUDE_SKILL_DIR}/tcex_check_app_inputs.py \
    --check-content --secrets --path app_inputs.d/list_items.json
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
