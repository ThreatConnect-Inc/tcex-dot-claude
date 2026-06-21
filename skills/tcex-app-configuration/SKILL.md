---
name: tcex-app-configuration
description: Complete workflow for authoring, validating, and generating TcEx app configuration. Covers app_spec.yml field reference, semantic validation checklist, JSON schema validation via script, and spec-tool regeneration. Invoke for any app_spec.yml change, validation task, or spec-tool run.
---

# TcEx App Configuration

`app_spec.yml` is the **single source of truth** for a TcEx app. `install.json`,
`layout.json`, `README.md`, and `tcex.json` are **generated outputs** — never edit them
by hand. This skill covers the full authoring → validate → generate pipeline.

---

## Quick Reference: Spec-Tool Command

After any change to `app_spec.yml`, regenerate all derived files:

```bash
.venv/bin/tcex spec-tool --install-json --layout-json --readme-md --tcex-json --overwrite
```

The `tcspec` alias is equivalent and always includes `--overwrite`.

For feed apps, add `--job-json`. For first-time setup from `install.json`, use
`--app-spec` instead (reverse-generates `app_spec.yml`; this flag suppresses all others).

Full CLI reference: `.claude/references/tcex/tcex-cli.md`

---

## Standard Workflow

1. **Read** `app_spec.yml` in full before making any change.
2. **Edit** `app_spec.yml` — targeted changes only.
3. **Validate before spec-tool** (catches errors early):
   ```bash
   .venv/bin/python .claude/skills/tcex-app-configuration/tcex_validate.py --pre-spec-tool
   ```
4. **Fix** any schema errors reported by the script.
5. **Run spec-tool** to regenerate derived files (command above).
6. **Validate after spec-tool** (confirms generated files are conformant):
   ```bash
   .venv/bin/python .claude/skills/tcex-app-configuration/tcex_validate.py
   ```
7. **Apply semantic validation checklist** (see below) — the script checks structure;
   semantic correctness requires reading `app.py` and `app_inputs.py`.
8. **Report**: what changed, any remaining issues.

---

## app_spec.yml — Key Sections

### Top-level required fields

```yaml
appId: <uuid4>                    # never change after first release
displayName: <3–100 chars>
packageName: TCPB_-_<Name>        # naming convention: TCPB/TCVF/TC prefix
programVersion: <semver>          # bump for every release
programLanguage: PYTHON
programMain: app
runtimeLevel: Playbook
sdkVersion: "4"                   # auto-updated by spec-tool
schemaVersion: "1.1.0"            # auto-managed
listDelimiter: "|"
allowOnDemand: true               # set true if app should appear in "Run Now"
category: <string>                # e.g., "Utility", "Enrichment"
labels: [...]                     # at least one entry required
features: [...]                   # only add non-default features; spec-tool manages defaults
```

### sections (params)

Parameters are defined inside `sections`, each with a `sectionName` and `params` list.
The `display` field on a param controls conditional visibility in layout — it is NOT
written to `install.json`.

```yaml
sections:
  - sectionName: Action
    params:
      - name: tc_action          # snake_case; auto-lowercased by spec-tool
        label: Action            # shown in TC UI
        type: Choice             # see type table below
        required: true
        validValues:
          - Encode to Base64
          - Decode from Base64
        sequence: 1              # NOT set in app_spec — spec-tool assigns automatically
  - sectionName: Inputs
    params:
      - name: binary_data
        label: Binary Data
        type: String
        required: true
        playbookDataType: [Binary]
        note: The binary data to process.
        display: "tc_action in ('Encode to Base64')"
```

**Valid `type` values:** `Boolean`, `Choice`, `EditChoice`, `KeyValueList`,
`MultiChoice`, `String`, `StringMixed`

> `sequence` is auto-assigned by spec-tool — do **not** set it in `app_spec.yml`.

### Parameter → app_inputs.py type mapping

| `app_spec.yml` type | Python type in `app_inputs.py` |
| :------------------ | :----------------------------- |
| `String` | `String` |
| `StringArray` | `StringArray` |
| `Binary` | `Binary` |
| `BinaryArray` | `BinaryArray` |
| `KeyValue` | `KeyValue` |
| `KeyValueArray` | `KeyValueArray` |
| `TCEntity` | `TCEntity` |
| `TCEntityArray` | `TCEntityArray` |
| `Integer` | `Integer` |
| `Boolean` | `Bool` |
| `Choice` | `String` (value is the selected string) |
| `MultiChoice` | `StringArray` |

Non-required params → `<Type> | None = None`

### outputData

```yaml
outputData:
  - display: '1'                              # always visible
    outputVariables:
      - name: binary.action           # must match self.out.variable(name, ...) in app.py
        type: String
  - display: "tc_action in ('Encode to Base64')"
    outputVariables:
      - name: binary.encode
        type: StringArray
```

**Critical:** output variable names here must match exactly what `app.py` passes to
`self.out.variable(name, value)`. A mismatch means outputs are never written.

### notePerAction

Required whenever a `tc_action` Choice param is present. One entry per `validValue`.

```yaml
notePerAction:
  - action: Encode to Base64      # must match validValues entry exactly — capitalisation matters
    note: Encodes each binary input as a Base64 string.
  - action: Decode from Base64
    note: Decodes each Base64 string input into raw binary bytes.
```

Rules:
- Every `tc_action` `validValue` must have a `notePerAction` entry — no gaps.
- The `note` must be a real sentence. No placeholders, no blank strings.
- Adding a new action to `validValues` requires adding its `notePerAction` entry in the same change.

### labels

```yaml
labels:
  - base64
  - hash
  - binary
```

At least one label required. Lowercase, single-word or hyphenated. Empty `labels: []`
is treated as missing and must be fixed. Derive suggestions from `displayName`,
`category`, action names, and key input/output variable names.

### releaseNotes

```yaml
releaseNotes:
  - version: 2.1.0 (2026-06-19)   # newest first; date in parens is convention
    notes:
      - APP-5200 - Add Decode from Base64 action.
  - version: 2.0.0 (2026-01-15)
    notes:
      - APP-5100 - Initial release.
```

Required on every version bump. APP ticket number is convention, not enforced.

---

## Semantic Validation Checklist

Schema validation (the script) checks structure. These checks require reading source
files and must be done manually:

- [ ] `programVersion` has been bumped vs the current `main` branch version
- [ ] `releaseNotes` has an entry for the current version with a meaningful note
- [ ] Every `outputVariables[].name` matches a `self.out.variable(name, ...)` call in `app.py`
      — scan for `self.out.variable(` or `self.tcex.app.playbook.create_output`
- [ ] Every `sections[].params[].name` that is not `hidden: true` has a corresponding
      field in at least one Pydantic model in `app_inputs.py`
- [ ] If `tc_action` is present: every `validValues` entry has a matching `notePerAction`
      entry with an `action` string that matches exactly (same capitalisation, same spacing)
- [ ] If `tc_action` is present: no stale `notePerAction` entries exist for actions that
      were removed from `validValues`
- [ ] `appId` is a real UUID (not a placeholder like `00000000-...`)
- [ ] `labels` is present and has at least one entry
- [ ] `features` does not manually list auto-managed defaults (`fileParams`,
      `redisPasswordSupport`, `appBuilderCompliant`, `runtimeVariables`) — spec-tool adds
      these; listing them manually causes duplicates

---

## JSON Schema Validation Script

`tcex_validate.py` validates all config files in one pass using `check-jsonschema`
(auto-installed into `.venv` if absent). Schemas are in `schemas/` alongside the script.

Beyond schema validation, it enforces one **semantic rule** on `app_spec.yml`: the
**`deprecatesApps`-per-major** check. When `programVersion`'s major version is > 1,
`deprecatesApps` must contain an entry for every prior major version, named from `packageName`
with underscores replaced by spaces and `" v<n>"` appended — e.g. `packageName: TCPB_-_Vault` at
`programVersion: 3.0.3` requires `["TCPB - Vault v1", "TCPB - Vault v2"]`. Extra entries are
allowed; a missing required entry (or an empty `deprecatesApps`) fails validation. Major version 1
is not applicable.

```bash
# Before running spec-tool (validates app_spec.yml only)
.venv/bin/python .claude/skills/tcex-app-configuration/tcex_validate.py --pre-spec-tool

# After running spec-tool (validates all 4 files)
.venv/bin/python .claude/skills/tcex-app-configuration/tcex_validate.py

# For a different app directory
.venv/bin/python .claude/skills/tcex-app-configuration/tcex_validate.py --app-dir /path/to/app
```

**Exit codes:** 0 = all present files pass, 1 = at least one fails.

**Files validated** (skipped if they do not exist):

| File | Schema | When validated |
| :--- | :----- | :------------- |
| `app_spec.yml` | `app_spec_yml.schema.json` | Always |
| `install.json` | `install_json.schema.json` | After spec-tool (not with `--pre-spec-tool`) |
| `layout.json` | `layout_json.schema.json` | After spec-tool (if file exists) |
| `tcex.json` | `tcex_json.schema.json` | After spec-tool (if file exists) |

### What the schema catches

**`app_spec.yml`:** Missing required top-level fields, invalid `type` values, malformed
`appId` (not a valid UUID), `displayName` length violations, malformed `releaseNotes`
entries, missing `name`/`type` on output variables.

**`install.json`:** All three of `label`, `name`, and `type` required on every param
(stricter than the app_spec schema), invalid `TypeEnum` values, malformed
`playbook.outputVariables`.

**`layout.json`:** Missing `inputs` array, sections missing required `sequence` or
`title`, title length violations.

**`tcex.json`:** Missing `package` section, missing `package.app_name` or
`package.excludes`.

### Scope of schema validation

Schema checks are **structural only** — they confirm field presence, types, formats, and
allowed values. They do **not** verify:
- Output variable names vs `app.py` create calls
- `notePerAction` completeness vs `tc_action` `validValues`
- Param names vs `app_inputs.py` Pydantic model fields
- Whether `programVersion` was actually bumped

Those semantic checks must be done with the checklist above.

---

## Common Gotchas

1. **camelCase keys.** `app_spec.yml` uses camelCase (`displayName`, `runtimeLevel`,
   `playbookDataType`). The pydantic model uses snake_case internally. Always use
   camelCase when editing the file.

2. **Rewrite on read.** The spec-tool rewrites `app_spec.yml` every time it runs
   (reformat, sort, fill defaults). This is by design. Expect reformatting.

3. **`sequence` is auto-assigned.** Do not set `sequence` on params — spec-tool assigns
   sequential numbers when generating `install.json`.

4. **`display` on params is layout-only.** The `display` field on a param controls
   `layout.json` visibility and is stripped from `install.json`. It does not affect
   `app_spec.yml` validation.

5. **`features` are auto-managed.** Only add features you specifically need
   (`advancedRequest`, `linkApiPath`, `CALSettings`, etc.). Default features
   (`fileParams`, `redisPasswordSupport`, etc.) are added automatically by spec-tool.

6. **`advancedRequest` requires a `Configure` section.** If the feature is enabled but the
   section is missing, spec-tool throws a `RuntimeError`.

7. **`outputPrefix` is required when `advancedRequest` is enabled.** If the feature is
   NOT enabled, `outputPrefix` is forced to `null` regardless of what you set.

8. **Full field reference:** see `app_spec_reference.md` in this skill directory for the
   complete field reference including Organization/Feed/Service app fields.
