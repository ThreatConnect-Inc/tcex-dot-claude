---
name: spec-sync
description: Complete workflow for authoring, validating, and generating TcEx app configuration. Covers app_spec.yml field reference, semantic validation checklist, JSON schema validation via script, and spec-tool regeneration. Invoke for any app_spec.yml change, validation task, or spec-tool run.
allowed-tools: Bash(.venv/bin/python ${CLAUDE_SKILL_DIR}/*)
---

# TcEx App Configuration

`app_spec.yml` is the **single source of truth** for a TcEx app. `install.json`,
`layout.json`, `README.md`, and `tcex.json` are **generated outputs** — never edit them
by hand. This skill covers the full authoring → validate → generate pipeline.

---

## Quick Reference: Regenerate Derived Files

This skill has two scripts: **`tcex_validate.py`** (validate) and **`tcex_regen_config.py`**
(regenerate). After any change to `app_spec.yml`, regenerate the derived files with the regen
script — it assembles the correct `tcex spec-tool` flag set for *this* app (always
`--overwrite --install-json --readme-md --tcex-json`; adds `--layout-json` **only** for
playbook/trigger apps; never `--app-input`) and runs it:

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_regen_config.py --apply
```

(Omit `--apply` to preview the exact command without running it.) For a **feed/job app** that
needs `job.json`, run spec-tool directly with `--job-json` added (the regen script targets
playbook/trigger apps). For **first-time setup** from an existing `install.json`, use
`tcex spec-tool --app-spec` (reverse-generates `app_spec.yml`; suppresses all other flags). The
`tcspec` alias = `tcex spec-tool` with `--overwrite`.

Full CLI reference: `${CLAUDE_PLUGIN_ROOT}/references/tcex/tcex-cli.md`

---

## Standard Workflow

1. **Read** `app_spec.yml` in full before making any change.
2. **Edit** `app_spec.yml` — targeted changes only.
3. **Validate before spec-tool** (catches errors early):
   ```bash
   .venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_validate.py --pre-spec-tool
   ```
4. **Fix** any schema errors reported by the script.
5. **Regenerate derived files** with the regen script (see Quick Reference):
   ```bash
   .venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_regen_config.py --apply
   ```
6. **Validate after spec-tool** (confirms generated files are conformant):
   ```bash
   .venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_validate.py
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
programMain: run.py              # entry point; auto-corrected to run.py if set to "run"/null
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
  - action: Encode to Base64      # must match validValues entry exactly — capitalization matters
    note: Encodes each binary input as a Base64 string.
  - action: Decode from Base64
    note: Decodes each Base64 string input into raw binary bytes.
```

Rules:
- Every `tc_action` `validValue` must have a `notePerAction` entry with an exactly-matching
  `action` (capitalization and spacing), and no stale entries — **enforced deterministically by
  `tcex_validate.py`**: it FAILs when a `tc_action` param exists and an entry is missing or
  orphaned, so this is caught at the pre-spec-tool validation step rather than left to a manual
  check (the schema marks `notePerAction` optional, so plain schema validation would miss it).
- The `note` *content* must be a real, meaningful sentence — **reviewer judgment** (the script
  checks that the entry exists, not that the sentence is good). No placeholders, no blank strings.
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

`tcex_validate.py` enforces the **deterministic** `app_spec.yml` rules — when it passes, these are
already satisfied (don't re-check by hand):

- `deprecatesApps`-per-major (see below)
- `notePerAction` completeness vs `tc_action` `validValues` (exact match, no stale entries)
- `labels` present and non-empty
- `appId` set and not a nil/placeholder UUID (`00000000-…`)
- `releaseNotes` has an entry for the current `programVersion`

The rest need **judgment** or reading `app.py`/`app_inputs.py` — do these by hand:

- [ ] `programVersion` has actually been bumped vs the current `main` branch version
- [ ] each `releaseNotes` note is a **meaningful** sentence (the script checks an entry exists, not its quality)
- [ ] each `notePerAction` `note` is a **meaningful** sentence (not a placeholder or blank)
- [ ] Every `outputVariables[].name` matches a `self.out.variable(name, ...)` call in `app.py`
      — scan for `self.out.variable(` or `self.tcex.app.playbook.create_output`
- [ ] Every `sections[].params[].name` that is not `hidden: true` has a corresponding
      field in at least one Pydantic model in `app_inputs.py`
- [ ] `features` does not **hand-add** auto-managed defaults (`fileParams`, `redisPasswordSupport`,
      `appBuilderCompliant`, `runtimeVariables`) — spec-tool manages these; hand-adding them before a
      spec-tool run causes churn. (Not scripted: spec-tool writes them back, so their presence in a
      regenerated `app_spec.yml` is normal and can't be distinguished from a hand-add.)

---

## JSON Schema Validation Script

`tcex_validate.py` validates all config files in one pass using `check-jsonschema` from `.venv`
(pinned in the dev toolchain; when it is missing the script stops and points to
`tcex:setup` — it never installs packages). Schemas are in `schemas/` alongside the script.

Beyond schema validation, it enforces several deterministic **semantic rules** on `app_spec.yml`
that the schema can't express: `notePerAction` completeness, `labels` non-empty, a non-placeholder
`appId`, a `releaseNotes` entry for the current `programVersion`, and the
**`deprecatesApps`-per-major** check detailed here. When `programVersion`'s major version is > 1,
`deprecatesApps` must contain an entry for every prior major version, named from `packageName`
with underscores replaced by spaces and `" v<n>"` appended — e.g. `packageName: TCPB_-_Vault` at
`programVersion: 3.0.3` requires `["TCPB - Vault v1", "TCPB - Vault v2"]`. Extra entries are
allowed; a missing required entry (or an empty `deprecatesApps`) fails validation. Major version 1
is not applicable.

```bash
# Before running spec-tool (validates app_spec.yml only)
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_validate.py --pre-spec-tool

# After running spec-tool (validates all 4 files)
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_validate.py

# For a different app directory
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_validate.py --app-dir /path/to/app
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
allowed values. The script's **semantic rules** (above) cover the deterministic cross-field/value
checks the schema can't (`notePerAction`, `labels`, `appId`, `releaseNotes`-for-version,
`deprecatesApps`). What **nothing in the script** verifies — left to the manual checklist:
- Output variable names vs `app.py` `self.out.variable(...)` calls (cross-file)
- Param names vs `app_inputs.py` Pydantic model fields (cross-file)
- Whether `programVersion` was actually bumped vs `main`
- Whether any note/label is *meaningful* (quality, not presence)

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

8. **Job apps: the owner variable is `owner`**, never `tc_owner`. The platform reserves it
   for Feed Deployer, and `tcex_validate.py` fails a misnamed one.

9. **Full field reference:** see `app_spec_reference.md` in this skill directory for the
   complete field reference including Organization/Feed/Service app fields.
