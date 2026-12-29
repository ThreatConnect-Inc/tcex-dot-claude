# app_spec.yml Reference

The `app_spec.yml` file is the single source of truth for a TC Exchange app's configuration. The `tcex spec-tool` command (aliased as `tcspec`) reads this file and generates derived files: `install.json`, `layout.json`, `job.json` (for feed apps), `tcex.json`, `README.md`, and `app_input.py`.

**Schema version:** `1.1.0` (current). Older `1.0.0` schemas (which used `app:` top-level key and `inputGroups` instead of `sections`) are auto-migrated on read.

**YAML key format:** All keys use **camelCase** in the YAML file (e.g., `displayName`, `runtimeLevel`). The pydantic model uses `snake_to_camel` alias generation.

**Source code:** The authoritative model is `AppSpecYmlModel` in `tcex-cli/tcex_cli/app/config/model/app_spec_yml_model.py`, which extends `InstallJsonCommonModel` from `install_json_model.py`.

---

## Table of Contents

- [App Identity and Metadata](#app-identity-and-metadata)
- [Runtime and Deployment](#runtime-and-deployment)
- [Features](#features)
- [Sections (Parameters)](#sections-parameters)
- [Parameter Fields](#parameter-fields)
- [Output Data (Playbook/Service Apps)](#output-data-playbookservice-apps)
- [Organization / Feed Configuration](#organization--feed-configuration)
- [Feed Job Configuration](#feed-job-configuration)
- [Playbook Configuration](#playbook-configuration)
- [Release Notes](#release-notes)
- [Other Fields](#other-fields)
- [Generated Files](#generated-files)
- [Runtime Level Reference](#runtime-level-reference)
- [Gotchas and Edge Cases](#gotchas-and-edge-cases)

---

## App Identity and Metadata

| Field | Type | Required | Modified by | Description |
|:------|:-----|:---------|:------------|:------------|
| `appId` | UUID4/UUID5 | No (auto-generated) | Never after first release | Unique identifier for the app. Auto-generated from `uuid.uuid4()` if missing. Once released, **never change this**. The appId + major version from `programVersion` form a unique release identity. |
| `displayName` | string (3-100 chars) | **Yes** | Developer | Name shown in the ThreatConnect UI. |
| `displayPath` | string (3-100 chars) | Conditional | Developer | URL path segment for API/Feed service apps. Auto-set from `displayName` (lowercased, spaces to hyphens) if missing for `ApiService`/`FeedApiService` runtime levels. Not used for other app types. |
| `packageName` | string | **Yes** | Developer | The package name (maps to `app_name` in `tcex.json`). Convention: `TCVF_-_Name` (TIE), `TCPB_-_Name` (Playbook), `TC_-_Name` (Organization). |
| `category` | string | No (defaults to `""`) | Developer | App category (e.g., `"Threat Intelligence"`, `"Enrichment"`, `"Utility"`). For playbook apps, this also becomes `playbook.type` in `install.json`. |
| `labels` | list[string] | No | Developer | Searchable tags for the app in the TC Exchange (e.g., `["alerts", "events"]`). |
| `note` | string | No | Developer | Top-level description shown in the TC UI when configuring the app. Supports HTML. |
| `deprecatesApps` | list[string] | No | Developer | List of app display names that this app supersedes. |

## Runtime and Deployment

| Field | Type | Required | Modified by | Description |
|:------|:-----|:---------|:------------|:------------|
| `runtimeLevel` | string | **Yes** | Developer (set once) | The app type. See [Runtime Level Reference](#runtime-level-reference). |
| `programVersion` | semver string | **Yes** | Developer (each release) | App version using semantic versioning (e.g., `"2.0.5"`). **Bump this for every release.** |
| `programLanguage` | string | **Yes** | Developer (set once) | Always `"PYTHON"` for Python apps. |
| `programMain` | string | **Yes** | Developer (set once) | Entry point file. Auto-corrected to `"run.py"` if set to `"run"` or null. |
| `languageVersion` | string | No (auto-detected) | Auto | Major.minor Python version (e.g., `"3.11"`). Auto-detected from the current Python runtime if not set. |
| `sdkVersion` | semver string | No (auto-detected) | Auto | TcEx SDK version. For v4+ apps, auto-updated to the installed `tcex` package version when spec-tool runs. For older apps, defaults to `"2.0.0"`. |
| `minServerVersion` | semver string | No (defaults to `"7.2.0"`) | Developer | Minimum ThreatConnect platform version required. Enforced minimum: `7.2.0` for all tcex v4 apps. |
| `schemaVersion` | semver string | **Yes** | Auto | App spec schema version. Current: `"1.1.0"`. Defaults to `"1.0.0"` if missing (triggers migration). |
| `listDelimiter` | string | **Yes** | Developer (set once) | Character used to delimit multi-value inputs. Almost always `"|"`. |
| `allowOnDemand` | boolean | No (defaults to `false`) | Developer | Whether the app can be triggered manually via "Run Now" in the TC UI. |
| `apiUserTokenParam` | boolean | No (defaults to `true`) | Rarely changed | **Deprecated.** Whether the app uses an API user token for DataStore access. |

## Features

| Field | Type | Required | Modified by | Description |
|:------|:-----|:---------|:------------|:------------|
| `features` | list[string] | **Yes** | Developer + Auto | Feature flags. The spec-tool **auto-manages** default features based on `runtimeLevel` and tcex version. Developer-specified features are merged in. |

**Auto-added features** (you don't need to list these; they're added automatically based on runtime level):

| Feature | Auto-added for | Description |
|:--------|:---------------|:------------|
| `fileParams` | All app types | File parameter support. |
| `redisPasswordSupport` | All app types (tcex >= 3.0.9) | Redis password support. |
| `appBuilderCompliant` | Playbook, TriggerService, WebhookTriggerService | App Builder compatibility. |
| `runtimeVariables` | Playbook (tcex >= 3.0.2) | Runtime variable support. |

**Developer-specified features** (add these manually when needed):

| Feature | Valid for | Description |
|:--------|:----------|:------------|
| `advancedRequest` | Playbook | Adds Advanced Request action with standard inputs/outputs. Requires a `Configure` section and `outputPrefix` field. |
| `layoutEnabledApp` | Playbook, TriggerService, WebhookTriggerService | Auto-added if `layout.json` exists. Enables display-clause-driven layouts. |
| `linkApiPath` | ApiService, FeedApiService | Enables API path linking in the TC UI. |
| `CALSettings` | Any | CAL (Collective Analytics Layer) settings support. |
| `smtpSettings` | Any | SMTP settings access. |
| `webhookResponseMarshall` | WebhookTriggerService | Webhook response marshalling (tcex >= 4.0.0). |
| `webhookServiceEndpoint` | WebhookTriggerService | Webhook service endpoint (tcex >= 4.0.0). |
| `CreatesGroup` | Playbook | Loop prevention: declares that this app creates groups. |
| `CreatesIndicator` | Playbook | Loop prevention: declares that this app creates indicators. |
| `CreatesSecurityLabel` | Playbook | Loop prevention: declares that this app creates security labels. |
| `CreatesTag` | Playbook | Loop prevention: declares that this app creates tags. |
| `DeletesGroup` | Playbook | Loop prevention: declares that this app deletes groups. |
| `DeletesIndicator` | Playbook | Loop prevention: declares that this app deletes indicators. |
| `DeletesSecurityLabel` | Playbook | Loop prevention: declares that this app deletes security labels. |
| `DeletesTag` | Playbook | Loop prevention: declares that this app deletes tags. |

**Deprecated features** (auto-removed by spec-tool):
- `aotExecutionEnabled` -- removed silently.

## Sections (Parameters)

The `sections` field replaces the old `inputGroups` from schema 1.0.0. It defines both the layout structure and the parameter definitions in a single place.

```yaml
sections:
- params:
  - label: API Key
    name: api_key
    encrypt: true
    required: true
    serviceConfig: true
    validValues:
    - ${USER:KEYCHAIN}
    - ${ORGANIZATION:KEYCHAIN}
    - ${KEYCHAIN}
  sectionName: Configuration
- params:
  - label: Advanced Settings
    name: advanced_settings
    hidden: true
  sectionName: Advanced
```

| Field | Type | Required | Description |
|:------|:-----|:---------|:------------|
| `sectionName` | string | **Yes** | Display name of the section in the TC UI. |
| `params` | list[ParamsSpecModel] | **Yes** | List of parameters in this section. |

**Important:** The spec-tool generates `layout.json` from sections for Playbook and Trigger apps. For Organization, ApiService, and FeedApiService apps, no `layout.json` is generated. The `display` field on parameters controls conditional visibility in the layout.

**Validation:** A root validator ensures no two parameters across all sections share the same `name`. Duplicate names raise a `ValueError`.

## Parameter Fields

Each parameter in a section's `params` list supports the following fields:

| Field | Type | Default | Description |
|:------|:-----|:--------|:------------|
| `name` | string | **Required** | Internal parameter name passed to the app at runtime. Auto-lowercased, spaces replaced with underscores, non-alphanumeric chars stripped. |
| `label` | string | **Required** | Human-readable label shown in the TC UI. |
| `type` | TypeEnum | `"String"` | Input type. One of: `Boolean`, `Choice`, `EditChoice`, `KeyValueList`, `MultiChoice`, `String`, `StringMixed`. |
| `required` | boolean | `false` | Whether the parameter must be filled to save the app config. |
| `default` | bool/string/null | `null` | Default value for the parameter. |
| `note` | string | `null` | Tooltip text shown under the `?` icon in the TC UI. Keep to 2-3 sentences. |
| `encrypt` | boolean | `false` | Marks the parameter as sensitive (passwords, API keys). Renders as a password field and uses Keychain storage. |
| `hidden` | boolean | `false` | Hides the parameter from the UI. Used for persisting values between executions. Hidden params are excluded from `layout.json`. |
| `serviceConfig` | boolean | `false` | **Service apps only.** If `true`, this parameter is configured at the service level (shared across all jobs), not per-job. Excluded from `layout.json`. |
| `feedDeployer` | boolean | `false` | **Feed apps only.** If `true`, this parameter appears in the feed deployer UI. |
| `display` | string | `null` | Display clause controlling when this parameter is visible. Uses TC expression syntax (e.g., `"tc_action in ('Add', 'Get')"`). Only used for `layout.json` generation. Not written to `install.json`. |
| `disabled` | boolean | `false` | If `true`, the parameter is excluded from generated `install.json` and `layout.json` files. Useful for temporarily removing a parameter without deleting it. |
| `validValues` | list[string] | `[]` | Pre-defined values for Choice, MultiChoice, EditChoice, and String types. For String params in Playbook apps, auto-set to `["${TEXT}"]` if empty. For encrypted String params, auto-set to `["${KEYCHAIN}"]`. |
| `playbookDataType` | list[string] | `[]` | **Playbook apps only.** Restricts the data type of incoming playbook variables. Auto-set to `["String"]` for String/EditChoice/KeyValueList params in Playbook apps if empty. Common values: `String`, `StringArray`, `Binary`, `TCEntity`, `TCEntityArray`, `KeyValue`, `KeyValueArray`. |
| `allowMultiple` | boolean | `false` | Allows multiple pipe-delimited values in a single field. Auto-set to `true` for MultiChoice type. |
| `allowNested` | boolean | `false` | Allows nested playbook variable references. |
| `exposePlaybookKeyAs` | enum | `null` | Exposes the parameter value as a specific playbook variable type. |
| `intelType` | list[string] | `[]` | Intel types associated with this parameter. |
| `viewRows` | integer | `null` | **Playbook apps only.** Controls input height. `1` = text input (default), `>1` = textarea. |
| `setup` | boolean | `false` | Marks parameter as a setup parameter. |

### Common validValues Patterns

```yaml
# Plain text input
validValues: ["${TEXT}"]

# Encrypted/keychain input
validValues: ["${KEYCHAIN}"]

# User or org-level text
validValues: ["${USER:TEXT}", "${ORGANIZATION:TEXT}", "${TEXT}"]

# User or org-level keychain
validValues: ["${USER:KEYCHAIN}", "${ORGANIZATION:KEYCHAIN}", "${KEYCHAIN}"]

# System-provided lists
validValues: ["${OWNERS}"]
validValues: ["${GROUP_TYPES}"]
validValues: ["${INDICATOR_TYPES}"]
validValues: ["${USERS}", "${USER_GROUPS}"]

# Static choices
validValues: ["GET", "POST", "PUT", "DELETE"]
```

## Output Data (Playbook/Service Apps)

The `outputData` field defines output variables for Playbook and Service apps. Each entry groups outputs by a display clause.

```yaml
outputData:
- display: '1'                              # Always visible
  outputVariables:
  - name: tc.action
  - name: tc.response.json.raw
  - name: tc.response.status_code
- display: "tc_action in ('Get Multiple')"  # Conditionally visible
  outputVariables:
  - name: tc.notes.id
    type: StringArray
  - name: tc.notes.count
```

| Field | Type | Default | Description |
|:------|:-----|:--------|:------------|
| `display` | string | `null` | Display clause. Use `"1"` for always-visible outputs. |
| `outputVariables` | list | **Required** | List of output variable definitions. |

**Output variable fields:**

| Field | Type | Default | Description |
|:------|:-----|:--------|:------------|
| `name` | string | **Required** | Output variable name (e.g., `"tc.response.json.raw"`). |
| `type` | string | `"String"` | Variable type: `String`, `StringArray`, `Binary`, `TCEntity`, `TCEntityArray`, `KeyValue`, `KeyValueArray`. |
| `disabled` | boolean | `false` | Excludes from generated files without removing from app_spec. |
| `encrypt` | boolean | `false` | Marks output as sensitive. |
| `intelTypes` | list | `[]` | Associated intel types. |
| `note` | string | `null` | Description of the output. |

## Organization / Feed Configuration

The `organization` field is used by **Organization** (job) and **FeedApiService** (TIE) apps.

```yaml
organization:
  feeds:
  - attributesFile: attributes.json
    documentStorageLimitMb: 10240
    indicatorLimit: 10000000
    job: { ... }                    # See Feed Job Configuration
    jobFile: service.job.json
    sourceCategory: Premium
    sourceDescription: Description of the feed source
    sourceName: Source Name
  publishOutFiles: []               # Optional: files to serve via HTTP
  repeatingMinutes: [60, 120, 240]  # Optional: schedule intervals (Organization apps only)
```

### Feed Fields

| Field | Type | Required | Description |
|:------|:-----|:---------|:------------|
| `attributesFile` | string | No | Name of CSV/JSON file with custom attributes for the feed (e.g., `"attributes.json"`). |
| `deprecation` | list | No | Deprecation rules for indicators (see below). |
| `documentStorageLimitMb` | integer | **Yes** | Document storage limit in MB. |
| `enableBulkJson` | boolean | No (default `false`) | Enables bulk JSON capability. |
| `firstRunParams` | list | No | Parameter overrides for the first execution of the feed. |
| `indicatorLimit` | integer | **Yes** | Maximum number of indicators. |
| `jobFile` | string | **Yes** | Filename for the generated job JSON (e.g., `"service.job.json"`). |
| `sourceCategory` | string | **Yes** | Source categorization (e.g., `"Premium"`, `"Open Source"`). |
| `sourceDescription` | string | **Yes** | Description of the data source as shown in TC. |
| `sourceName` | string | **Yes** | Name of the source in TC where feed content is created. |
| `job` | JobJsonCommonModel | **Yes** (in app_spec) | Job configuration. Written to `jobFile`, **not** to `install.json`. |

### Deprecation Rules

```yaml
deprecation:
- indicatorType: File
  intervalDays: 30
  confidenceAmount: 10
  deleteAtMinimum: false
  percentage: false
```

### First Run Params

```yaml
firstRunParams:
- param: lookback_days
  value: 90
```

## Feed Job Configuration

**The owner variable is `owner`.** The platform reserves `owner` for the ThreatConnect owner a
job writes to, and Feed Deployer relies on it. Never use `tc_owner` or another spelling, in the
job params, the app's inputs, or the code. The usual job default is the feed's `sourceName`:

```yaml
- default: Dataminr Alerts
  name: owner
  preventUpdates: true
```

`tcex_validate.py` fails a job app that misnames it (`job-owner-variable`).

The `job` object nested under each feed defines the job schedule and default parameters. This is written to the file specified by `jobFile` (e.g., `service.job.json`), **not** to `install.json`.

```yaml
job:
  allowOnDemand: true
  enableNotifications: false
  jobName: Dataminr Alerts
  notifyEmail: ''
  notifyIncludeLogFiles: true
  notifyOnComplete: false
  notifyOnFailure: true
  notifyOnPartialFailure: false
  params:
  - default: ${ORGANIZATION:TEXT:Dataminr API Public}
    name: public_key
  - default: ${ORGANIZATION:KEYCHAIN:Dataminr API Secret}
    name: secret_key
  publishAuth: false
  scheduleCronFormat: 00 00 0 * * ? *
  scheduleStartDate: 1484858999000
  scheduleType: Daily
```

| Field | Type | Required | Description |
|:------|:-----|:---------|:------------|
| `allowOnDemand` | boolean | **Yes** | Whether the job can be run on demand. |
| `enableNotifications` | boolean | **Yes** | Enable pass/fail notifications. |
| `jobName` | string | **Yes** | Display name of the job in TC. |
| `notifyEmail` | string | **Yes** | Email for notifications (empty string for none). |
| `notifyIncludeLogFiles` | boolean | **Yes** | Include log files in notification emails. |
| `notifyOnComplete` | boolean | **Yes** | Notify on successful completion. |
| `notifyOnFailure` | boolean | **Yes** | Notify on failure. |
| `notifyOnPartialFailure` | boolean | **Yes** | Notify on partial failure. |
| `params` | list | **Yes** | Default parameter values. Each has `name`, `default`, optional `encrypt` and `preventUpdates`. The ThreatConnect owner variable **must** be named `owner` (see below). |
| `publishAuth` | boolean | **Yes** | Publish authentication token. |
| `scheduleCronFormat` | string | **Yes** | Cron expression for scheduling (e.g., `"00 00 0 * * ? *"`). |
| `scheduleStartDate` | integer | **Yes** | Schedule start date as Unix timestamp in milliseconds. |
| `scheduleType` | string | **Yes** | Schedule type (e.g., `"Daily"`, `"Continuous"`). |

## Playbook Configuration

The `playbook` field is used only by **Playbook** apps, primarily for retry configuration.

```yaml
playbook:
  retry:
    actions:
    - Enrich Text
    allowed: true
    defaultDelayMinutes: 5
    defaultMaxRetries: 3
```

| Field | Type | Required | Description |
|:------|:-----|:---------|:------------|
| `playbook.retry.allowed` | boolean | **Yes** (if retry block present) | Whether the app supports retry. |
| `playbook.retry.actions` | list[string] | No | Which `tc_action` values support retry. |
| `playbook.retry.defaultDelayMinutes` | integer | **Yes** (if retry block present) | Minutes between retries. |
| `playbook.retry.defaultMaxRetries` | integer | **Yes** (if retry block present) | Maximum retry count. |

## Release Notes

```yaml
releaseNotes:
- notes:
  - APP-5159 - Remove truncation of the data source URL.
  version: 2.0.5 (2026-04-07)
- notes:
  - APP-5026 - Initial Release.
  version: 2.0.0 (2025-12-11)
```

| Field | Type | Required | Description |
|:------|:-----|:---------|:------------|
| `releaseNotes` | list[ReleaseNoteModel] | **Yes** | List of release entries, newest first by convention. |
| `releaseNotes[].version` | string | **Yes** | Version string, typically `"X.Y.Z (YYYY-MM-DD)"`. Must start with a valid semver for sorting. |
| `releaseNotes[].notes` | list[string] | **Yes** | One or more notes for this release. Convention: start with Jira ticket number (e.g., `"APP-5159 - Description"`). |

Release notes are rendered into `README.md` by the spec-tool, sorted by semver descending.

## Other Fields

| Field | Type | Required | Description |
|:------|:-----|:---------|:------------|
| `internalNotes` | list[string] | No | Internal notes not shown to customers. Used for dev references (API docs, vault links, etc.). Not written to any generated file. |
| `notePerAction` | list[NotesPerActionModel] | No | **Playbook apps with multiple actions.** Describes each action. Appended to the `note` field in `install.json`. |
| `outputPrefix` | string | Conditional | **Required** when `advancedRequest` feature is enabled. Prefix for Advanced Request output variables (e.g., `"qualys_vm.request"`). |
| `serviceDetails` | string | No | Additional service details appended to the note in `install.json`. For Service apps only. |
| `service` | object | No | Service-specific configuration. Contains `discoveryTypes` (list[string], e.g., `["TaxiiApi"]`). |
| `allowRunAsUser` | boolean | No (default `false`) | **Playbook apps only.** Whether the app supports run-as-user functionality. |

### notePerAction Format

```yaml
notePerAction:
- action: Add
  note: Add note on a ThreatConnect object.
- action: Get
  note: Get notes from a ThreatConnect object.
```

## Generated Files

The `tcex spec-tool` command generates the following from `app_spec.yml`:

| Generated File | Command Flag | What it Contains |
|:---------------|:-------------|:-----------------|
| `install.json` | `--install-json` | All metadata, params (with sequence numbers), features, feeds (without job), playbook outputs. The main deployment manifest consumed by ThreatConnect. |
| `layout.json` | `--layout-json` | Section layout with display clauses. **Only generated for Playbook and Trigger apps** that have display clauses on params or outputs. Never generated for Organization, ApiService, or FeedApiService apps. |
| `*.job.json` | `--job-json` | Job schedule and default params. **Only generated for feed apps** (Organization with feeds, FeedApiService). Filename from `feeds[].jobFile`. |
| `tcex.json` | `--tcex-json` | Package metadata. Updates `package.app_name` from `packageName`. |
| `README.md` | `--readme-md` | Auto-generated readme with formatted release notes. |
| `app_input.py` | via `--app-input` flag (separate) | Pydantic input models generated from params. |

**The `tcspec` alias runs:** `tcex spec-tool --install-json --job-json --layout-json --readme-md --tcex-json --overwrite`

Note: `--app-spec` is a special flag that generates/migrates the `app_spec.yml` file itself (from `install.json` if no spec exists). It runs **instead of** the other generators, not alongside them.

## Runtime Level Reference

| Value | App Type | Description |
|:------|:---------|:------------|
| `Playbook` | Playbook App | Event-driven automation apps that run in playbook workflows. Support display clauses, output variables, retry. |
| `Organization` | Organization/Job App | Scheduled batch jobs. Support feeds, repeating minutes, publish out files. |
| `FeedApiService` | TIE (Threat Intelligence Engine) | Long-running service apps that ingest threat intelligence feeds. Support feeds, `displayPath`, `linkApiPath`. |
| `ApiService` | API Service | Long-running service apps that expose API endpoints. Support `displayPath`. |
| `TriggerService` | Trigger Service | Service apps that trigger playbooks based on events. |
| `WebhookTriggerService` | Webhook Trigger | Service apps that trigger playbooks from incoming webhooks. |

## Gotchas and Edge Cases

1. **camelCase keys.** The YAML file uses camelCase (e.g., `displayName`, `runtimeLevel`, `serviceConfig`). The pydantic model uses snake_case internally with a `snake_to_camel` alias generator. When editing the file manually, always use camelCase.

2. **Rewrite on read.** The `AppSpecYml` class rewrites the file every time it reads it (via `rewrite_contents`). This means running any spec-tool command may reformat your `app_spec.yml` (sorting keys, fixing missing defaults, normalizing features). This is by design.

3. **Features are auto-managed.** Don't manually add default features like `fileParams` or `redisPasswordSupport`. They'll be added automatically. Only add features you specifically need (like `advancedRequest` or `linkApiPath`). The `aotExecutionEnabled` feature is silently stripped.

4. **`display` on params is layout-only.** The `display` field on parameters is consumed by `layout.json` generation and then stripped from `install.json` output. Similarly, `disabled` is stripped from `install.json`.

5. **`advancedRequest` feature.** When enabled, the spec-tool automatically injects standard Advanced Request parameters into the `Configure` section and outputs into `outputData`. The `Configure` section must already exist or you get a `RuntimeError`. It also auto-adds `"Advanced Request"` to the `tc_action` parameter's `validValues`.

6. **`sequence` is auto-generated.** Don't set `sequence` on params in `app_spec.yml`. The spec-tool assigns sequential numbers when generating `install.json`. The field is explicitly excluded from the app_spec model config.

7. **`name` normalization.** Parameter names are auto-lowercased, spaces are replaced with underscores, and non-alphanumeric characters (except underscores) are stripped.

8. **Playbook auto-defaults for `validValues`.** For Playbook apps, String-type params without `validValues` auto-get `["${TEXT}"]`. Encrypted params auto-get `["${KEYCHAIN}"]`. KeyValueList params get `["${TEXT}"]`. Organization and trigger apps also get these defaults.

9. **Playbook auto-defaults for `playbookDataType`.** For Playbook apps, String/EditChoice/KeyValueList params without `playbookDataType` auto-get `["String"]`.

10. **Feed `job` is not in `install.json`.** The `job` object under each feed is written to a separate file (specified by `jobFile`). It's explicitly removed from the feed data when generating `install.json`.

11. **`outputPrefix` validation.** If `advancedRequest` is in `features`, `outputPrefix` is required. If `advancedRequest` is NOT in features, `outputPrefix` is forced to `null` regardless of what you set.

12. **Schema 1.0.0 migration.** Old-format files (with `app:` wrapper, `inputGroups`, `outputGroups` as dict, `notes` as dict) are auto-migrated to 1.1.0 on first read. The Qualys VM app_spec above is an example of the old format.

13. **`programMain` auto-fix.** If set to `"run"` (without extension) or null, it's auto-corrected to `"run.py"`.

14. **`minServerVersion` floor.** Any value below `7.2.0` is auto-bumped to `7.2.0` for tcex v4 apps.
