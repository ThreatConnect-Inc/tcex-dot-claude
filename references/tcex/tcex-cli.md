# tcex CLI Reference

The `tcex` CLI is the ThreatConnect Exchange App development tool. It handles project initialization, dependency management, code generation, packaging, deployment, and local running of TC Exchange apps.

**Source:** installed in the project `.venv` (package `tcex_cli`; the `tcex` console script) — it is a dev tool, not a runtime dependency, so it lives in `.venv`, not `deps/`.
**Entry point:** `tcex_cli.cli.cli:app` (Typer-based CLI)
**Install:** `pip install tcex-cli` (registered as `tcex` console script)
**Minimum Python:** 3.11

## Global Options

| Option | Description |
|:-------|:-----------|
| `--version` | Display versions of TcEx CLI, TcEx Framework, and TcEx App Testing (if installed), then exit. |
| `--help` | Show help for any command. |

The CLI loads `.env` files via `python-dotenv` on startup.

If a build or pre-release version of the TcEx Framework is detected, a warning is displayed.

---

## Commands Overview

| Command | Purpose | Used by Claude Code |
|:--------|:--------|:--------------------|
| `app-inputs` | Generate `app_inputs.json` from `install.json` | -- |
| `deploy` | Upload packaged app to ThreatConnect Exchange | -- |
| `deps` | Install Python dependencies into `deps/` | -- |
| `generate-manifest` | Regenerate `manifest.json` from template without modifying files | `/git:commit` |
| `init` | Initialize a new app from a template | -- |
| `list` | List available templates | -- |
| `migrate` | Migrate app code from TcEx 2/3 to TcEx 4 | -- |
| `package` | Validate and package app into `.tcx` file | -- |
| `run` | Run the app locally | -- |
| `spec-tool` | Generate config files from `app_spec.yml` | `/git:commit` (via `tcspec` alias) |
| `update` | Update project files from template | -- |
| `validate` | Validate app file syntax and schemas | -- |
| `test` | (Conditional) Run app tests. Only available if `tcex-app-testing` is installed. | -- |

### Common Workflows

```
# New app from scratch
tcex init --template basic --type playbook
tcex deps
tcex run --config-json app_inputs.json

# Development cycle
# (edit code)
tcex spec-tool --install-json --job-json --layout-json --readme-md --tcex-json --overwrite
tcex package
tcex deploy myserver.threatconnect.com

# Update template files
tcex update

# Regenerate manifest only (no file changes)
tcex generate-manifest
```

---

## spec-tool

Generate one or more configuration files from the `app_spec.yml` specification.

This is one of the most frequently used commands. The alias `tcspec` runs the full generation suite:

```bash
tcspec
# equivalent to:
tcex spec-tool --install-json --job-json --layout-json --readme-md --tcex-json --overwrite
```

### Syntax

```bash
tcex spec-tool [OPTIONS]
```

### Options

| Option | Type | Default | Description |
|:-------|:-----|:--------|:-----------|
| `--all` | bool | `false` | Generate all configuration files. |
| `--app-input` | bool | `false` | Generate `app_input.py` (typed input model). |
| `--app-spec` | bool | `false` | Generate `app_spec.yml` (reverse-generate from `install.json`). |
| `--install-json` | bool | `false` | Generate `install.json`. |
| `--job-json` | bool | `false` | Generate `job.json` (feed apps only). |
| `--layout-json` | bool | `false` | Generate `layout.json` (playbook/trigger apps only). |
| `--readme-md` | bool | `false` | Generate `README.md`. |
| `--tcex-json` | bool | `false` | Generate `tcex.json`. |
| `--overwrite` | bool | `false` | Force overwrite without prompting. Without this flag, each existing file triggers a "yes/no" prompt. |

### Behavior

- **Reads:** `app_spec.yml` (primary input for all generators except `--app-spec`)
- **Writes:** The selected output files in the project root
- If `--app-spec` is provided, it generates `app_spec.yml` from the existing `install.json` (reverse direction). When `--app-spec` is set, no other files are generated even if their flags are also set.
- If `app_spec.yml` does not exist and you try to generate other files, it fails with a message suggesting you run `tcex spec-tool --app-spec` first.
- Auto-renames legacy `app.yaml` to `app_spec.yml` (uses `git mv` if git is available to preserve history).
- The `--app-input` flag generates the `app_input.py` file and runs `black`/`isort` formatting on the output.

### Gotchas

- Without `--overwrite`, the command is interactive and prompts for each file. The `tcspec` alias always includes `--overwrite`.
- Layout JSON is only generated for playbook and trigger apps (`is_playbook_app` or `is_trigger_app`).
- Job JSON is only generated for feed apps (`is_feed_app`).

---

## run

Run the app locally for development and testing.

### Syntax

```bash
tcex run [OPTIONS]
```

### Options

| Option | Type | Default | Description |
|:-------|:-----|:--------|:-----------|
| `--config-json` | Path | `app_inputs.json` | Configuration file containing app inputs. |
| `--debug` | bool | `false` | Run in VS Code debug mode (waits for debugpy client to attach). |
| `--debug-port` | int | `5678` | Port for the debug server. Must match your `launch.json`. |

### Behavior

- **Reads:** The config JSON file, `install.json` (for `runtimeLevel`)
- **Requires:** Must be run from the app directory (checks for `app.py` and `run.py`).
- Sets `TCEX_RUN_LOCAL=1` in the environment.
- Launches different runners based on `runtimeLevel` in `install.json`:

| Runtime Level | Runner | Notes |
|:-------------|:-------|:------|
| `ApiService` | `LaunchServiceApi` | Starts web server, displays API host/port settings |
| `FeedApiService` | `LaunchServiceApi` | Same as ApiService |
| `Organization` / `System` | `LaunchOrganization` | Job app, prints input data after run |
| `Playbook` | `LaunchPlaybook` | Stages data, prints input/output data |
| `TriggerService` | `LaunchServiceCustomTrigger` | Starts trigger service |
| `WebhookTriggerService` | `LaunchServiceWebhookTrigger` | Starts webhook + web server |

- Starts a fake Redis server (via `fakeredis`) for local key-value store operations.
- API service host/port can be overridden via `API_SERVICE_HOST` and `API_SERVICE_PORT` environment variables.
- In debug mode, the process blocks on `debugpy.wait_for_client()` until a debugger attaches.

### Example

```bash
# Standard local run
tcex run --config-json local.json

# Debug mode (attach VS Code)
tcex run --config-json local.json --debug --debug-port 5678
```

---

## package

Validate the app and create a deployable `.tcx` package.

### Syntax

```bash
tcex package [OPTIONS]
```

### Options

| Option | Type | Default | Description |
|:-------|:-----|:--------|:-----------|
| `--app-builder` | bool | `false` | (Advanced) Run in App Builder mode. |
| `--excludes` | str | `""` | Comma-separated list of additional files/directories to exclude. |
| `--ignore-validation` | bool | `false` | Package even if validation fails. |
| `--json-output` | bool | `false` | Output results as JSON (for App Builder integration). |
| `--output-dir` | Path | `target` | Directory to write the `.tcx` file to (relative to app root). |

### Behavior

- **Reads:** All project files, `install.json`, `tcex.json`, `layout.json`, `job.json`
- **Writes:** `target/<app_name>_<version>.tcx` (a renamed `.zip`)
- Runs full validation first (syntax, schema, layout, feeds). If validation fails and `--ignore-validation` is not set, packaging is aborted.
- The zip internal folder name is `<app_name>_<version>` where version comes from `tcex.json` `package.app_version` or the major version from `install.json` `programVersion` (e.g., `v1`).
- **Important:** The internal folder name is the upgrade key. Changing it creates a new app instead of upgrading.
- Automatically excludes a large set of development files (`.git`, `.venv`, `tests/`, `pyproject.toml`, `log/`, `local-*`, `deps_tests/`, etc.). See `PackageCli._build_excludes_base` for the full list.
- Additional excludes from `tcex.json` `package.excludes` are also applied.
- Updates `languageVersion` and `sdkVersion` in the packaged `install.json`.

### Example

```bash
# Standard package
tcex package

# Package with extra excludes
tcex package --excludes "data,custom_scripts"

# Package ignoring validation errors
tcex package --ignore-validation
```

---

## deploy

Upload a packaged app to a ThreatConnect instance.

### Syntax

```bash
tcex deploy SERVER [OPTIONS]
```

### Arguments

| Argument | Type | Required | Description |
|:---------|:-----|:---------|:-----------|
| `SERVER` | str | Yes | ThreatConnect server hostname (e.g., `myorg.threatconnect.com`). Can also be set via `TC_DEPLOY_SERVER` env var. |

### Options

| Option | Type | Default | Description |
|:-------|:-----|:--------|:-----------|
| `--allow-all-orgs` | bool | `true` | Make app available to all orgs. |
| `--allow-distribution` | bool | `true` | Allow app distribution. |
| `--app-file` | str | `None` | Path to `.tcx` file. Auto-detected from `target/` if not provided. |
| `--proxy-host` | str | `None` | Proxy hostname. |
| `--proxy-port` | int | `None` | Proxy port. |
| `--proxy-user` | str | `None` | Proxy username. |
| `--proxy-pass` | str | `None` | Proxy password. |

### Required Environment Variables

| Variable | Description |
|:---------|:-----------|
| `TC_API_ACCESS_ID` | ThreatConnect API access ID |
| `TC_API_SECRET_KEY` | ThreatConnect API secret key |

### Behavior

- **Reads:** `.tcx` file from `target/` directory (or specified path)
- Uses HMAC authentication against the TC API.
- Posts to `/internal/apps/exchange/install` endpoint.
- If no `--app-file` is provided, auto-detects from `target/*.tcx`. Fails if zero or more than one `.tcx` file exists.
- TC may respond with `200` status but an empty array `[]` body, which indicates a deploy failure.

### Example

```bash
# Deploy (auto-detect .tcx file)
tcex deploy myorg.threatconnect.com

# Deploy specific file
tcex deploy myorg.threatconnect.com --app-file target/MyApp_v1.tcx
```

---

## deps

Install Python dependencies from `requirements.txt` (or `requirements.lock`) into the `deps/` directory.

### Syntax

```bash
tcex deps [OPTIONS]
```

### Options

| Option | Type | Default | Description |
|:-------|:-----|:--------|:-----------|
| `--app-builder` | bool | `false` | (Advanced) Run in App Builder mode (suppresses progress bar). |
| `--branch` | str | `None` | **Deprecated.** Fails with error if provided. |
| `--no-cache-dir` | bool | `false` | Disable pip/uv cache. |
| `--pre` | bool | `false` | Allow pre-release packages. |
| `--proxy-host` | str | `None` | Proxy hostname. |
| `--proxy-port` | int | `None` | Proxy port. |
| `--proxy-user` | str | `None` | Proxy username. |
| `--proxy-pass` | str | `None` | Proxy password. |

### Behavior

- **Reads:** `requirements.lock` (preferred) or `requirements.txt`. Also reads `tests/requirements.lock` or `tests/requirements.txt` for test deps.
- **Writes:** `deps/` directory (or `lib_latest/` for SDK < 4.0.0), `requirements.lock` (created if it doesn't exist)
- Prefers `uv pip install` if `uv` is available and executable; falls back to `pip install`.
- Validates that the Python version matches `languageVersion` in `install.json`.
- Removes previous `deps/` directory before installing.
- Creates `requirements.lock` from `pip freeze --path deps/` after installation (only if the lock file doesn't already exist).
- Test dependencies are installed to `deps_tests/` directory.
- Proxy settings can also be set via `HTTP_PROXY`/`HTTPS_PROXY` environment variables, `TC_PROXY_HOST`, `TC_PROXY_PORT`, `TC_PROXY_USER`/`TC_PROXY_USERNAME`, `TC_PROXY_PASS`/`TC_PROXY_PASSWORD`.
- The `TCEX_PYTHON_PATH` env var can override the Python executable used for pip.

### Example

```bash
# Standard install
tcex deps

# Install with pre-release packages
tcex deps --pre

# Clean install without cache
tcex deps --no-cache-dir
```

---

## init

Initialize a new app from a template in an empty directory.

### Syntax

```bash
tcex init [OPTIONS]
```

### Options

| Option | Type | Default | Description |
|:-------|:-----|:--------|:-----------|
| `--template` | str | (prompted) | Template name (e.g., `basic`, `tcv`, `egress`). Required (will prompt if not provided). |
| `--type` | str | (prompted) | Template type. Required (will prompt if not provided). |
| `--clear` | bool | `false` | Clear the template cache before downloading. |
| `--force` | bool | `false` | Allow init in non-empty directory. |
| `--branch` | str | `v2` | Git branch of `tcex-app-templates` repo. |
| `--app-builder` | bool | `false` | Include `.appbuilderconfig` file. |
| `--proxy-host/port/user/pass` | | | Proxy settings. |

### Valid Template Types

- `api_service`
- `external`
- `feed_api_service`
- `organization`
- `playbook`
- `tie`
- `trigger_service`
- `webhook_trigger_service`

### Behavior

- **Reads:** Template cache at `~/.tcex/templates/templates-{branch}/` (downloads from GitHub if stale)
- **Writes:** Template files into CWD, `tcex.json`, `manifest.json`
- Fails if the directory is not empty (unless `--force`).
- Templates support inheritance via `template_parents` in `template.yaml`. Files are merged parent-first (child overwrites parent). Example chain: `_app_common` -> `basic` -> `egress`.
- The template cache is downloaded as a zipball from `https://api.github.com/repos/ThreatConnect-Inc/tcex-app-templates/zipball/{branch}`.
- Cache freshness is checked by comparing the remote branch's latest commit date against the local cache directory's filesystem mtime.
- `TCEX_TEMPLATE_GITHUB_USER` env var can override the GitHub user/org (for private forks).
- `GITHUB_USER` and `GITHUB_PAT` env vars enable authenticated GitHub API access (avoids 60 req/hr rate limit).
- Files named `gitignore` in templates are renamed to `.gitignore` (GitHub would otherwise ignore them).
- `tcex.json` and `template.yaml` are excluded from the merge (meta-files).
- After merge, `tcex.json` is created/updated with the correct `template_name` and `template_type`.

### Example

```bash
mkdir my-new-app && cd my-new-app
tcex init --template basic --type playbook
```

---

## update

Update an existing project with the latest template files.

### Syntax

```bash
tcex update [OPTIONS]
```

### Options

| Option | Type | Default | Description |
|:-------|:-----|:--------|:-----------|
| `--template` | str | `None` | Template name. Only for legacy projects where `tcex.json` is missing the value (i.e. the model's `template_name`/`template_type` are unset — the legacy single `"template"` key does not count). **Cannot be used if `template_name` is already set in `tcex.json`.** |
| `--type` | str | `None` | Template type. Same restriction as `--template`. |
| `--no-prompt` | bool | `false` | Run non-interactively (e.g. scripting a TcEx 2→4 migration): overwrite template-owned files and preserve locally-modified non-template files (without prompting), reporting them for manual review. |
| `--clear` | bool | `false` | Clear the template cache. |
| `--force` | bool | `false` | Update files even if they haven't changed. |
| `--branch` | str | `v2` | Git branch of the template repository. |
| `--proxy-host/port/user/pass` | | | Proxy settings. |

### Behavior

- **Reads:** `tcex.json` (for `template_name` and `template_type`), `manifest.json` (for tracking file state)
- **Writes:** Updated template files, `manifest.json`
- Requires `tcex.json` to exist.
- Reads `template_name` and `template_type` from `tcex.json` by default.
- Uses a planner/diff system to compare template files against local files:
  - Files matching the template are skipped.
  - New template files are created automatically.
  - Modified files prompt the user before overwriting.
- Migrates legacy `.template_manifest.json` (MD5-based) to `manifest.json` (SHA-256-based) if found.

### Example

```bash
# Update from template (reads template info from tcex.json)
tcex update

# Force update all files
tcex update --force

# First-time setup for legacy project
tcex update --template tcv --type tie
```

---

## generate-manifest

Regenerate `manifest.json` from the template without modifying any other project files.

### Syntax

```bash
tcex generate-manifest [OPTIONS]
```

### Options

| Option | Type | Default | Description |
|:-------|:-----|:--------|:-----------|
| `--branch` | str | `v2` | Git branch of the template repository. |
| `--clear` | bool | `false` | Clear the template cache. |
| `--proxy-host/port/user/pass` | | | Proxy settings. |

### Behavior

- **Reads:** `tcex.json` (must have `template_name` and `template_type`)
- **Writes:** `manifest.json` in project root
- Builds the merged template (resolving parent chain) and extracts just the `manifest.json`. No other files are touched.
- Useful after manually editing template-managed files or when `manifest.json` is out of sync.

### Example

```bash
tcex generate-manifest
```

---

## list

List available templates from the template repository.

### Syntax

```bash
tcex list [OPTIONS]
```

### Options

| Option | Type | Default | Description |
|:-------|:-----|:--------|:-----------|
| `--type` | str | `None` | Filter by template type. Shows all types if not provided. |
| `--branch` | str | `v2` | Git branch. |
| `--proxy-host/port/user/pass` | | | Proxy settings. |

### Behavior

- Downloads/refreshes template cache if stale.
- Walks the cached template directories and reads `template.yaml` from each.
- Displays templates grouped by type with their metadata.

### Example

```bash
# List all templates
tcex list

# List only TIE templates
tcex list --type tie
```

---

## validate

Run validation checks on the current app without packaging.

### Syntax

```bash
tcex validate [OPTIONS]
```

### Options

| Option | Type | Default | Description |
|:-------|:-----|:--------|:-----------|
| `--app-builder` | bool | `false` | (Advanced) Run in interactive App Builder mode. |
| `--ignore-validation` | bool | `false` | Don't exit with error code on validation failures. |

### Checks Performed

1. **File syntax:** All `.py` files parsed with `ast.parse()`, all `.json` files parsed with `json.load()`.
2. **install.json schema:** Validated against Pydantic model.
3. **layout.json schema:** Validated against Pydantic model (if layout exists).
4. **layout.json consistency:** Checks that all layout parameters exist in `install.json`, no duplicates, valid display queries.
5. **job.json schema:** Validates feed job files. Checks `programName` and `programVersion` match `install.json`.
6. **tcex.json schema:** Validates schema. Checks that `package.app_name` contains no spaces.

### Behavior

- **Reads:** All `.py` and `.json` files in CWD (not recursive), `install.json`, `layout.json`, `job.json`, `tcex.json`
- In `--app-builder` mode, runs interactively via stdin (reads `validate` or `quit` commands).
- The `package` command runs all these same validations before packaging.

---

## app-inputs

Generate an `app_inputs.json` file from the app's `install.json`. This is primarily for playbook apps that need input staging.

### Syntax

```bash
tcex app-inputs [OPTIONS]
```

### Options

| Option | Type | Default | Description |
|:-------|:-----|:--------|:-----------|
| `--include-optional` | bool | `false` | Auto-include optional parameters (otherwise prompts for each). |

### Behavior

- **Reads:** `install.json`
- **Writes:** `app_inputs.json`
- Interactive: prompts for optional parameter inclusion and playbook data type selection.
- Generates both `inputs` (parameter values) and `stage.kvstore` (key-value store data) sections.
- Boolean parameters are always treated as required.
- If `app_inputs.json` already exists, prompts before overwriting.

---

## migrate

Migrate app code from TcEx 2/3 to TcEx 4 patterns.

### Syntax

```bash
tcex migrate [OPTIONS]
```

### Options

| Option | Type | Default | Description |
|:-------|:-----|:--------|:-----------|
| `--forward-ref / --no-forward-ref` | bool | `true` | Show typing forward lookup references that need updates. |
| `--apply / --no-apply` (alias `--update-code / --no-update-code`) | bool | `false` (`no-apply`) | Write changes to disk. Without it, only a preview is shown (no files modified). |
| `--prompt / --no-prompt` | bool | `true` (`prompt`) | Confirm each change interactively. Only applies with `--apply`; use `--no-prompt` for unattended/agent runs. |

### Behavior

- **Reads:** All `.py` files recursively (excluding `.history`, `.venv`, `deps`, `deps_tests`, `target`, `.claude`, `__init__.py`)
- **Writes:** Modified `.py` files — **only when `--apply` is given**. By default the command previews the proposed changes and writes nothing.
- **Unattended/agent path:** `tcex migrate --apply --no-prompt` applies every change without prompting. (With `--apply` alone, each change is confirmed interactively.)
- Handles import replacements (e.g., `from tcex.decorators` -> `from tcex.app.decorator`).
  - **Limitation:** only the **module-path** form is rewritten. The **top-level** decorator import
    `from tcex import OnException, OnSuccess, ReadArg` has no rule — the CLI emits a truncated,
    invalid `from tcex.app import` line. The `tcex:migrate-to-v4` skill's
    `tcex_fix_decorator_imports.py` repairs this post-migrate (rewrites surviving decorators to
    `from tcex.app.decorator import …`; flags unmappable ones such as `ReadArg` for step-10).
- Handles code pattern replacements (e.g., `self.args` -> `self.in_`, `self.tcex.v3.` -> `self.tcex.api.tc.v3.`).
- Some replacements are file-scoped (only apply in `app.py`).
- Forward reference analysis uses AST parsing to find string annotations that can be converted to direct references.

---

## Environment Variables Reference

| Variable | Used by | Description |
|:---------|:--------|:-----------|
| `TC_API_ACCESS_ID` | `deploy` | API access ID for ThreatConnect |
| `TC_API_SECRET_KEY` | `deploy` | API secret key for ThreatConnect |
| `TC_DEPLOY_SERVER` | `deploy` | Default deploy server (alternative to positional arg) |
| `TC_PROXY_HOST` | All proxy-enabled commands | Proxy hostname |
| `TC_PROXY_PORT` | All proxy-enabled commands | Proxy port |
| `TC_PROXY_USER` / `TC_PROXY_USERNAME` | All proxy-enabled commands | Proxy username |
| `TC_PROXY_PASS` / `TC_PROXY_PASSWORD` | All proxy-enabled commands | Proxy password |
| `HTTP_PROXY` / `HTTPS_PROXY` | `deps` | Standard proxy env vars (take precedence over TC_PROXY_*) |
| `TCEX_PYTHON_PATH` | `deps` | Override Python executable path for pip |
| `TCEX_TEMPLATE_GITHUB_USER` | `init`, `update`, `list`, `generate-manifest` | Override GitHub org for templates (default: `ThreatConnect-Inc`) |
| `GITHUB_USER` | `init`, `update`, `list`, `generate-manifest` | GitHub username for authenticated API access |
| `GITHUB_PAT` | `init`, `update`, `list`, `generate-manifest` | GitHub personal access token |
| `CI_JOB_TOKEN` | `deps` | CI/CD token forwarded to pip environment |
| `API_SERVICE_HOST` | `run` | Override API service bind host |
| `API_SERVICE_PORT` | `run` | Override API service bind port |
| `TCEX_RUN_LOCAL` | `run` | Set to `1` automatically when using `tcex run` |

## Key Files Read/Written

| File | Read by | Written by | Description |
|:-----|:--------|:-----------|:-----------|
| `app_spec.yml` | `spec-tool` | `spec-tool --app-spec` | Primary app specification (human-authored) |
| `install.json` | Most commands | `spec-tool` | ThreatConnect app installation config |
| `layout.json` | `validate`, `package` | `spec-tool` | UI layout for playbook/trigger apps |
| `job.json` | `validate`, `package` | `spec-tool` | Feed job configuration |
| `tcex.json` | Most commands | `spec-tool`, `init`, `update` | CLI config (app name, template info, excludes) |
| `manifest.json` | `update` | `update`, `init`, `generate-manifest` | Template file tracking (SHA-256 checksums) |
| `requirements.txt` | `deps` | -- | Python dependencies |
| `requirements.lock` | `deps` | `deps` | Locked dependency versions |
| `app_inputs.json` | `run` | `app-inputs` | Local run configuration |
| `app_input.py` | -- | `spec-tool --app-input` | Generated typed input model |
| `README.md` | -- | `spec-tool --readme-md` | Generated documentation |
| `target/*.tcx` | `deploy` | `package` | Packaged app archive |

## Template Cache

Templates are cached at `~/.tcex/templates/templates-{branch}/`. Cache staleness is determined by comparing the latest commit date from the GitHub API against the cache directory's filesystem mtime.

The cache is a flattened copy of the `tcex-app-templates` GitHub repository. It is organized as:

```
~/.tcex/templates/templates-v2/
  _app_common/        # shared base template
  api_service/
    basic/
  feed_api_service/
    basic/
  organization/
    basic/
    ingress/
    egress/
  playbook/
    basic/
    actions/
    utility/
  tie/
    basic/
    tcv/
  ...
```

Each template directory contains a `template.yaml` with metadata including `template_parents` for inheritance resolution.
