# tcex — a Claude Code plugin for TcEx Apps

A Claude Code plugin that turns Claude into a TcEx development team for
[ThreatConnect TcEx](https://github.com/ThreatConnect-Inc/tcex) apps: an orchestrator that plans
the work, specialist agents that design, build, migrate, test, and review it, and guardrails that
keep `app_spec.yml`, `deps/`, and your secrets safe.

- **Apps:** TcEx 4 and TcEx 5 Playbook apps. The test harness also runs Job apps; Service apps
  are not supported yet.
- **Where it runs:** inside your app folder, through Claude Code. Install it once per machine.

> [!WARNING]
> **This is an example/reference project, not a product.** It does not guarantee correct,
> secure, or production-ready apps. Review everything it produces. See [Disclaimer](#disclaimer).

## Contents

1. [Install or update the plugin](#1-install-or-update-the-plugin)
2. [First run in an app](#2-first-run-in-an-app)
3. [Common workflows](#3-common-workflows)
   - [A. Build a new app](#a-build-a-new-app)
   - [B. Change an existing app](#b-change-an-existing-app)
   - [C. Migrate an app to TcEx 5 (or 2/3 → 4)](#c-migrate-an-app-to-tcex-5-or-23--4)
   - [D. Migrate an old test suite to the new harness](#d-migrate-an-old-test-suite-to-the-new-harness)
   - [E. Add tests or run them](#e-add-tests-or-run-them)
   - [F. Move an app's API client to `api_client/`](#f-move-an-apps-api-client-to-api_client)
4. [Command cheat sheet](#4-command-cheat-sheet)
5. [How testing works](#5-how-testing-works)
6. [Vendor API code (`api_client/`)](#6-vendor-api-code-api_client)
7. [Settings, teams, and local/CI parity](#7-settings-teams-and-localci-parity)
8. [Reference](#8-reference): agents, naming, limitations, requirements

---

## 1. Install or update the plugin

### Already installed? Update first

```bash
claude plugin marketplace update tcex-dot-claude
claude plugin update tcex@tcex-dot-claude
```

Check which versions are **installed**:

```bash
claude plugin list
```

It lists every install with its version and scope. When the plugin is installed at more than one
scope, `update` changes only one of them and can report "already at the latest version" for it,
so name the scope for any copy still on the old version:

```bash
claude plugin update tcex@tcex-dot-claude --scope user     # or: --scope project, from that app
```

Then, in **each app**:

1. Restart Claude Code, **then run `/reload-plugins`**. A restart alone does not always load the
   new version.
2. Run `/tcex:up`. Its header names the plugin version **running** in this session
   (`/tcex:checkup` shows it too), and it shows what the update changes in that app (settings, template files, the
   test harness) and applies it when you say yes. **⚠ If it synced settings, restart the
   session** (`/exit`, then `claude`).

### First install

```bash
claude plugin marketplace add ThreatConnect-Inc/tcex-dot-claude
claude plugin install tcex@tcex-dot-claude
```

<details>
<summary>Other ways to install (inside a session, one step, project scope)</summary>

From inside a Claude Code session:

```text
/plugin marketplace add ThreatConnect-Inc/tcex-dot-claude
/plugin install tcex@tcex-dot-claude
```

On Claude Code 2.1.275 or later, one step does both:

```text
/plugin install tcex --marketplace ThreatConnect-Inc/tcex-dot-claude
```

`claude plugin install` takes `--scope user` (the default), `project`, or `local`:

| Scope | Effect |
| :---- | :----- |
| `user` | Enabled for you in every project. Safe: the hooks do nothing unless the folder holds `app_spec.yml`, `install.json`, or `tcex.json`. |
| `project` | Recorded in the app's committed `.claude/settings.json`: enabled only in that app, shared with the team. |
| `local` | Recorded in the app's `.claude/settings.local.json`: only you, only that app. |

Run the `project` and `local` forms from the app's root.

</details>

<details>
<summary>Upgrading from the old clone/submodule install (before 1.0.0)</summary>

Versions before 1.0.0 were cloned into the app's `.claude/` folder. That install no longer works.

1. **Save your local files.** Copy `.claude/settings.local.json` and anything you want from
   `.claude/plans/` somewhere outside `.claude/`.
2. **Remove the old clone or submodule.** Clone: delete `.claude/` and its `/.claude/` line in
   `.gitignore`. Submodule: `git submodule deinit -f .claude`, `git rm -f .claude`, delete
   `.git/modules/.claude`, and commit.
3. **Install the plugin** (above), run `/tcex:up` in the app, restore your saved files, and
   **⚠ restart the session** (`/exit`, then `claude`).

If the app kept its own `.claude/settings.json`, `/tcex:up` previews a merge and applies it on
"Sync settings": `"agent"` becomes `tcex:orchestrator`, missing keys are added, and nothing is
removed — delete old `hooks` entries that point at `.claude/hooks/…` yourself.

</details>

---

## 2. First run in an app

| Step | Do this | What happens |
| :--- | :------ | :----------- |
| 1 | `cd` to the app's root and run `claude` | Claude Code opens with the plugin loaded |
| 2 | Type `/tcex:up` | It writes the project files (below), then runs `/tcex:checkup` for a READY / NOT READY verdict |
| 3 | On NOT READY, pick **Set up the environment** | `/tcex:setup` installs `uv`, creates `.venv`, and installs the dev tools, asking before each step |
| 4 | **⚠ Restart the session: `/exit`, then `claude`** | `tcex:orchestrator` becomes the default agent; every later session starts with it |

> [!IMPORTANT]
> **Restart the session after the first run, and after every settings sync.** Claude Code reads
> `.claude/settings.json` only when a session starts. Until you restart, the session keeps running
> **without the plugin's settings**: no orchestrator (no plans, no plan review, no routing to the
> specialists), no `PYTHONPATH=deps`, and none of the plugin's allow rules, so you get extra
> permission prompts or denials. Type `/exit`, then run `claude` again.

At the start of a new session a `SessionStart` hook checks the app without writing anything. When
something needs attention (project files missing or out of date, settings drift, no `.venv`), Claude
says so and suggests `/tcex:up`; otherwise it stays quiet.

`/tcex:start` was removed: use `/tcex:up`. `/tcex:env-check` is now `/tcex:checkup`, and
`/tcex:env-setup` is now `/tcex:setup`.

<details>
<summary>Files the plugin writes in your app</summary>

| File | Purpose | Commit? |
| :--- | :------ | :------ |
| `CLAUDE.md` | Shared guidance for Claude, kept in sync with the plugin. Don't edit it. | Yes |
| `CLAUDE.local.md` | **Yours:** this app's API, decisions, and conventions, filled by `/tcex:retro`. Shared with the team despite the name: no secrets. | Yes |
| `.claude/settings.json` | Default agent, permissions, `PYTHONPATH`, plugin enablement. Owned by the plugin; updates are merged after you approve. | Yes |
| `.claude/tcex-settings-base.json` | The baseline for that merge. Don't edit it. | Yes |
| `.claude/settings.local.json` | **Yours:** personal settings, layered on top. | No |
| `.claude/api-probes/` | Saved live API calls (no secrets: `${env:NAME}` placeholders), re-runnable by any session | Yes |
| `.claude/plans/`, `.claude/cache/` | Plans the agents write; caches (incl. masked probe responses) | No |

`/tcex:up` checks that the app's `.gitignore` covers these and offers to add what is missing
(plans end up in Jira tickets and commit messages, so they are never committed):

```gitignore
.claude/plans/
.claude/cache/
.claude/settings.local.json
.claude/settings.json.bak
commit-message.txt
```

</details>

---

## 3. Common workflows

You talk to the **orchestrator** in plain language. For anything bigger than a one-line fix it
writes a plan to `.claude/plans/`, offers an adversarial plan review (Skip / Quick / Normal /
Deep Dive), and asks **"Implement the plan?"** before changing anything. The slash commands are
optional shortcuts.

### A. Build a new app

First, in a terminal, create a TcEx 5 app from the template and open Claude in it:

```bash
mkdir my_app && cd my_app
uvx --from 'tcex-cli>=2,<3' tcex init --branch v3 --template basic --type playbook
git init
claude
```

`--branch v3` selects the TcEx 5 template; without it, tcex-cli 2 still creates a TcEx 4 app.
Then, in Claude:

| Step | Do this |
| :--- | :------ |
| 1 | `/tcex:up` → pick **Set up the environment** → **⚠ restart the session** (`/exit`, then `claude`; see [First run](#2-first-run-in-an-app)) |
| 2 | Describe the app (prompts below). `tcex:architect` researches the API, checks real responses with saved probes (`/tcex:api-probe`), and writes a design doc; you approve it |
| 3 | Approve the implementation plan. `tcex:spec-specialist` writes `app_spec.yml`, `tcex:engineer` writes `app.py` / `app_inputs.py`, `tcex:tester` writes and runs the tests |
| 4 | `/tcex:wrap-up` |

**Example prompts** — three separate options; use one:

1. **An API app from an OpenAPI spec**

   ```text
   Design a new Playbook app for the VirusTotal v3 API with actions to look up a file hash,
   a URL, and a domain. The OpenAPI spec is at <openapi-url>.
   ```

2. **An app with no external API**

   ```text
   Build a Playbook app that converts between CSV and JSON. No external API.
   ```

3. **An API app from a PDF, with live checks**

   ```text
   The API docs are in docs/vendor-api.pdf, and I put the API key in .env as VENDOR_API_KEY.
   Check the real responses with probes, design the actions, then show me the plan.
   ```

### B. Change an existing app

| Step | Where | Do this |
| :--- | :---- | :------ |
| 1 | Terminal | `cd` to the app, `claude` |
| 2 | Claude | `/tcex:up` (or `/tcex:checkup` for status only); fix anything NOT READY with `/tcex:setup` |
| 3 | Claude | Ask for the change (prompts below) |
| 4 | Claude | Pick a review depth, read the plan, approve it. The engineer and spec specialist make the change; the tester updates the cases and runs the suite |
| 5 | Claude | `/tcex:wrap-up` (a version bump adds the release check) |

**Example prompts** — four separate options; use one:

1. **Add an action**

   ```text
   Add a "Defang URL" action that takes a StringArray and outputs defanged URLs.
   ```

2. **Fix a bug**

   ```text
   The Lookup Hash action fails with a 429 from the vendor. Add retry with backoff and a clear
   exit message when the rate limit is still hit.
   ```

3. **Add an input to every action**

   ```text
   Add an optional "Timeout" input to every action, default 30 seconds.
   ```

4. **Release check**

   ```text
   Is this app ready to release?
   ```

### C. Migrate an app to TcEx 5 (or 2/3 → 4)

TcEx 5 is TcEx 4 on **Pydantic 2**. The app's tests are the safety net, so they come first.

| Step | Where | Do this |
| :--- | :---- | :------ |
| 1 | Terminal | Commit everything and work on a branch (`git switch -c tcex5`) |
| 2 | Claude | `Migrate this app to TcEx 5.` |
| 3 | Claude | **Test gate.** If the tests are still on tcex-app-testing, the tester migrates them first ([workflow D](#d-migrate-an-old-test-suite-to-the-new-harness)); the suite must pass on TcEx 4 |
| 4 | Claude | Approve the migration plan. `tcex:migrator` runs `/tcex:migrate-to-v5`: preview → apply (requirements, `sdkVersion`, Pydantic 2 rewrites) → tcex-cli 2 in `.venv` → rebuild `deps/` → import check |
| 5 | Claude | The migrator fixes the **manual items** the preview listed (e.g. `root_validator`, `class Config`, `.dict()`); review them |
| 6 | Claude | The tester re-runs the suite. Expected messages for input-validation failures change wording under Pydantic 2 and are updated; any other change is investigated |
| 7 | Claude | `/tcex:spec-sync`, bump `programVersion`, add a release note, `/tcex:release-check` |

A **TcEx 2 or 3** app goes to TcEx 4 first (`Migrate this app to TcEx 4.`, which runs
`/tcex:migrate-to-v4`), then to 5.

**Example prompts** — three separate options; use one:

1. **TcEx 4 → 5**

   ```text
   Migrate this app to TcEx 5.
   ```

2. **TcEx 3 → 4, step by step**

   ```text
   Upgrade this TcEx 3 app to TcEx 4. Show me each step before you run it.
   ```

3. **Preview only**

   ```text
   Preview the TcEx 5 migration only. Don't change anything yet.
   ```

### D. Migrate an old test suite to the new harness

For apps whose tests are tcex-app-testing profiles (`tests/<Feature>/profiles.d/*.json`). Every
step previews first, and the old suite stays until the last step.

| Step | Where | Do this |
| :--- | :---- | :------ |
| 1 | Claude | `Migrate the tests to the new harness.` The tester runs the `/tcex:test-migrate` preview: what each feature becomes, every TODO, and whether a **parity baseline** is possible |
| 2 | Claude | Approve **apply**: the new suite is written to `tests_migrated/` |
| 3 | Claude | The tester resolves every TODO (custom hooks, staged data, volatile live values) |
| 4 | Claude | **Parity**: each old profile's result is compared with its new case. The old suite needs a live ThreatConnect token, so either put `TC_API_*` credentials in `.env` yourself, or point it at the old suite's JUnit XML (for example the CI `py311.xml`) |
| 5 | Claude | Approve **promote**: the old suite, `tests/requirements.*`, and `deps_tests/` are removed and the new suite moves into `tests/` |
| 6 | Claude | Final run, all green. Commit `tests/` |

**Example prompts** — three prompts, one per stage (step 1, step 4, step 5):

1. **Start the migration**

   ```text
   Migrate the tests to the new harness.
   ```

2. **Give it a parity baseline**

   ```text
   Use .claude/cache/py311.xml as the parity baseline for the test migration.
   ```

3. **Finish**

   ```text
   Promote the migrated tests.
   ```

### E. Add tests or run them

| Situation | Prompt or command |
| :-------- | :---------------- |
| The app has no tests | `Write tests for every action.` The tester runs `/tcex:test-setup`, then builds a case matrix from `app_spec.yml` |
| After a plugin update | `/tcex:up` reports a newer harness or test leftovers; `/tcex:test-setup` applies the change on your yes |
| Run the CI (mocked) suite | `Run the tests.` or `/tcex:test-run` |
| Run live tests too | `Run the tests including live.` (credentials come from `.env`) |
| A test fails | `Why does hex_to_float__empty_string_input__fails_validation fail?` |
| Old leftovers (`deps_tests/`, placeholder tests) | `/tcex:test-setup` lists them and deletes them only on your yes |

### F. Move an app's API client to `api_client/`

For apps whose vendor API code is a git submodule (for example `tcm/virustotal`) or a client
folder in the repo (for example `threatcheck/`), including one that wraps a vendor library. Only
the current app is migrated. The tests are the safety net, so they come first.

| Step | Where | Do this |
| :--- | :---- | :------ |
| 1 | Claude | `Move this app's API client to the standard api_client/ layout.` If the tests are still on tcex-app-testing, the tester migrates them first ([workflow D](#d-migrate-an-old-test-suite-to-the-new-harness)); the suite must pass |
| 2 | Claude | Review the analysis (`/tcex:api-client-migrate`): every call the app makes into the old client, its auth, retries, paging, and any app logic hiding in it. Approve **apply**: `api_client/` is created beside the old code, with a checklist |
| 3 | Claude | The `tcex:api-client` agent ports each call into `api_client/client.py`, the engineer switches the app to it, and the tester confirms the suite still passes unchanged |
| 4 | Claude | Approve **removal**: the submodule (or folder) is removed. Changes are staged, never committed |
| 5 | Terminal | Review `git diff --staged`, run `tcex deps` if `requirements.txt` changed, commit |

**Example prompts** — three prompts, one per stage (step 1, step 2, step 4):

1. **Start**

   ```text
   Move this app's API client to the standard api_client/ layout.
   ```

2. **Approve the scaffold**

   ```text
   The analysis looks right. Apply it and port the methods.
   ```

3. **Finish**

   ```text
   The suite is green. Remove the old submodule.
   ```

---

## 4. Command cheat sheet

| When | Command | What it does |
| :--- | :------ | :----------- |
| Start | `/tcex:up` | Gets the app ready: project files up or up to date (previews settings syncs), then checkup, then an offer of setup |
| Start | `/tcex:help` | What the orchestrator and its specialists can do |
| Environment | `/tcex:checkup` | Versions, tooling, settings drift, local/CI parity → READY / NOT READY |
| Environment | `/tcex:setup` | Installs `uv`, `.venv`, and the dev tools, asking before each |
| Build | `/tcex:plan` | Starts a plan file |
| Build | `/tcex:spec-sync` | Validates `app_spec.yml` and regenerates `install.json`, `layout.json`, … |
| Build | `/tcex:app-inputs-run-gen` | Generates secret-safe `app_inputs.d/*` inputs for `tcex run` |
| Build | `/tcex:api-probe` | Runs a saved live API call (`.claude/api-probes/*.json`) with credentials from `.env`, masked |
| Build | `/tcex:api-client-setup` | Creates `api_client/` (standard vendor API layout) or refreshes its plugin-managed `client_abc.py` |
| Upgrade | `/tcex:api-client-migrate` | Moves a micro-SDK submodule or client folder to `api_client/`, gated on tests |
| Test | `/tcex:test-setup` | Creates or refreshes `tests/` for the harness; removes old leftovers |
| Test | `/tcex:test-run` | Runs the suite; reports each failure as case id, diff, exit message, log lines |
| Test | `/tcex:test-migrate` | Converts a tcex-app-testing suite to the harness, with a parity check |
| Check | `/tcex:patterns-check` | Flags TcEx 2/3 leftovers and TcEx 4 anti-patterns in the app's Python |
| Finish | `/tcex:wrap-up` | Spec, pre-commit, tests, the release check when `programVersion` changed (or `--release`), then the commit message |
| Check | `/tcex:cleanup` | Removes leftovers such as `# pylint:` comments; previews first |
| Check | `/tcex:pre-commit` | Runs pre-commit and fixes failures until every hook passes |
| Finish | `/tcex:commit-message` | Writes `commit-message.txt` for all local changes |
| Check | `/tcex:release-check` | Release-readiness and error-message audit, with a gated fix plan |
| Upgrade | `/tcex:migrate-to-v4` | TcEx 2/3 → 4, mechanical phase |
| Upgrade | `/tcex:migrate-to-v5` | TcEx 4 → 5 (Pydantic 1 → 2), mechanical phase, gated on tests |
| Wrap up | `/tcex:retro` | Saves app knowledge and helper scripts for the team (also run by wrap-up) |

---

## 5. How testing works

The plugin replaces tcex-app-testing with a **pytest harness** that runs the app in-process: no
Redis, no `deps_tests/`, and no pydantic in the tests.

| | |
| :-- | :-- |
| **Files** | `tests/_tcex.py` is the harness (plugin-managed, never edited in the app). `tests/conftest.py` and `tests/test_*.py` are yours. |
| **Cases** | Each case has a descriptive id, `<action>__<condition>__<expected>`, and asserts every output, the exit code, and the exit message. |
| **Mocked** | `@pytest.mark.mocked`: always run; this is the CI suite. Any network call fails the test; vendor APIs and ThreatConnect are mocked with `responses` (the `tc_api` fixture). |
| **Live** | `@pytest.mark.live`: run only on request, never in CI. Credentials are `Env('NAME')` placeholders resolved from `.env` inside the test process and masked in every log. |
| **Isolation** | The app imports only from `deps/` and the standard library. A package found only in `.venv` fails the test: it is missing from `requirements.txt`. |
| **Logs** | Every case keeps its run under `log/tests/<module>/<test>/<case>/run-N/` (`log/app.log`, `out/`), replaced on each run. The report says which tcex and pydantic `deps/` holds. |
| **Speed** | `/tcex:test-run --workers auto` runs in parallel (pytest-xdist). |
| **Coverage** | `/tcex:test-run --coverage` measures which lines and branches of the app's own code ran (not tests, `deps/`, or template files), with an HTML report and a Cobertura `coverage.xml` for GitLab. The tester uses the missing lines to find untested actions and error paths. |

Claude never reads `.env`. When a live test or an API probe needs a credential, the agent tells
you the variable name to add.

---

## 6. Vendor API code (`api_client/`)

Every app that calls a vendor API keeps that code in the same three files, so retries, 429
handling, errors, and auth behave the same in every app:

```
api_client/
  __init__.py   # exports Client and the error types
  client_abc.py    # managed by the plugin: never edited in the app, refreshed by /tcex:api-client-setup
  client.py        # the app's: class Client(ClientABC), one method per endpoint the app uses
```

| | |
| :-- | :-- |
| **Standard behavior** (in `client_abc.py`) | Retries on 429 (honoring `Retry-After`), 5xx and connection errors, with backoff; one error type per failure (`AuthError`, `NotFoundError`, `RateLimitError`, ...) whose message names the call and fits an exit message; credentials masked in errors and logs; header / query / bearer / basic / OAuth2 auth; next-link, cursor, and offset paging |
| **Vendor libraries** | When a vendor ships its own client (an OpenAPI-generated library), `client.py` wraps it by overriding one method, `_send`; everything else stays standard |
| **Only API code** | TcEx inputs, playbook outputs, and ThreatConnect mapping stay in the app, so the same `Client` serves the app and its tests |
| **New app** | The `tcex:api-client` agent runs `/tcex:api-client-setup` from the design (vendor, base URL, auth), then writes the endpoint methods |
| **Existing micro-SDK** | [Workflow F](#f-move-an-apps-api-client-to-api_client) |

---

## 7. Settings, teams, and local/CI parity

### Settings after an update

**The plugin owns `.claude/settings.json`; put your own settings in
`.claude/settings.local.json`.** When an update changes the plugin's settings template,
`/tcex:checkup` and the session-start check report the drift, `/tcex:up` lists every change, and nothing
changes until you choose **Sync settings** (the old file is kept as `.claude/settings.json.bak`).
**⚠ Restart the session afterwards** (`/exit`, then `claude`): the new settings apply only to a
new session.

<details>
<summary>How the merge treats each change</summary>

| Case | Result |
| :--- | :----- |
| The template added a key or permission | Added |
| The template changed a value you had not touched | Updated |
| The template removed something the plugin had put there | Removed, unless you changed it (then kept and reported) |
| You added your own key or permission | Always kept, never reported |
| You changed a value the plugin manages (e.g. `agent`) | **Conflict: the template wins**, reported first. Put your value in `.claude/settings.local.json` to keep it |
| `settings.json` is not valid JSON | Never modified; reported |

The merge uses `.claude/tcex-settings-base.json` (the template last applied). Without it the
merge is additive: nothing is removed until the first sync writes it.

</details>

### Rolling it out to a team

Commit `.claude/settings.json` and `.claude/tcex-settings-base.json`. They register the
marketplace and enable the plugin, so a teammate who opens the app and trusts the folder is
offered the plugin. Each teammate installs it once; the committed settings then make the
orchestrator their default agent too.

### Local and CI parity

| | `deps/` | `.venv` |
| :-- | :-- | :-- |
| **Holds** | What the app **ships** | Dev tools only: `tcex-cli`, `ruff`, `bandit`, `pre-commit`, `pyupgrade`, `pytest`, `pytest-xdist`, `responses`, `pytest-cov`, `check-jsonschema`, `ty` |
| **Built by** | Only `tcex deps`, from `requirements.lock` | `/tcex:setup` |
| **Shipped?** | Yes. Build it on Linux in CI | Never |

<details>
<summary>Guardrails, checkup rows, and CI recommendations</summary>

**Guardrails (hooks):**

- Once a `.venv` exists, a bare `python` / `python3` that runs code, and `uv run`, are blocked:
  use `.venv/bin/<tool>`. Before a `.venv` exists, system `python3` is allowed for bootstrap.
- A `pip` / `uv pip` install into `deps/` (or a leftover `deps_tests/`) is blocked: edit the
  requirements and run `.venv/bin/tcex deps`.
- Hand-edits of generated files (`install.json`, `layout.json`, `tcex.json`, `job.json`,
  `README.md`) and of `tests/_tcex.py` are blocked.
- Literal secrets in `app_inputs.d` fixtures are blocked.

Claude's commands get `PYTHONPATH=deps`. Tests don't need it: the harness puts `deps/` first, and
`/tcex:test-run` drops `PYTHONPATH`.

**`/tcex:checkup` parity rows:**

| Row | Level | Fix |
| :-- | :---- | :-- |
| Python parity | `WARN` when the `.venv` Python differs from `languageVersion` | Recreate the venv (`/tcex:setup`) |
| deps vs lock | `WARN` when `deps/` differs from `requirements.lock` | `.venv/bin/tcex deps` |
| deps platform | `INFO` when `deps/` holds another OS's wheels | Build the shipped copy on Linux in CI |

**Never package an app from a machine whose `deps/` was built on another OS.** A Mac-built
`deps/` holds `*.darwin.so` files that fail on Linux.

**CI recommendations** (suggestions, not a description of any pipeline):

1. Build `deps/` on Linux from `requirements.lock` with `tcex deps`, on the `languageVersion`
   Python.
2. Run `pre-commit run --all-files`.
3. Run `pytest tests` from the app root with `pytest`, `pytest-xdist`, `responses`, and
   `pytest-cov` installed and **no** `PYTHONPATH`; add `--junitxml py311.xml` (GitLab test report)
   and `--cov --cov-report=xml:coverage.xml` (GitLab coverage in the merge request diff).
4. Package from that CI-built `deps/`.

</details>

---

## 8. Reference

Full detail on every agent, skill, hook, and plan format: **[REFERENCE.md](REFERENCE.md)**.

### Agents

| Agent | Color | Role |
| :---- | :---- | :--- |
| `tcex:orchestrator` | blue | Default agent: classifies each request, plans, delegates, summarizes |
| `tcex:architect` | purple | Researches APIs (live calls through saved probes) and designs new apps (TcEx 5) and big features |
| `tcex:spec-specialist` | orange | Owns `app_spec.yml` and the files generated from it |
| `tcex:engineer` | green | Writes and reviews `app.py` and `app_inputs.py` |
| `tcex:api-client` | green | Owns `api_client/` (the vendor API client), API probes, vendor SDK wrapping, and micro-SDK migration |
| `tcex:migrator` | green | TcEx 2/3 → 4 and TcEx 4 → 5 migrations |
| `tcex:tester` | cyan | Owns the test suite: creates, migrates, runs, and debugs tests |
| `tcex:plan-reviewer` | red | Adversarial, read-only review of a plan before you see it |
| `tcex:release-reviewer` | yellow | Release-readiness audit and fix plan |

Colors group agents by the kind of work: blue coordinates, green writes the code that ships,
red and yellow review, purple designs, orange configures, cyan tests.

<details>
<summary>How skills are named</summary>

Claude Code adds the `tcex:` prefix. After it, names follow four rules:

1. **Never repeat the namespace**: no `tcex` or "app", except as part of a real file name
   (`app-inputs-run-gen` is named for `app_inputs.d`).
2. **A bare verb acts on the whole app** (`up`, `checkup`, `setup`); **thing first, action
   second** acts on one part, so related skills sort together (`test-setup`, `test-run`,
   `test-migrate`). `migrate-to-v4` / `migrate-to-v5` are the deliberate exception.
3. **One word only when it covers the whole app or nothing else could be meant** (`plan`,
   `retro`).
4. **Name the thing acted on**, not a vague word such as "project" or "review".

New names must follow these rules; see [CONTRIBUTING.md](CONTRIBUTING.md#namespacing).

</details>

<details>
<summary>What's inside the plugin</summary>

```
tcex-dot-claude/
├── .claude-plugin/  # plugin.json (the plugin) + marketplace.json (the marketplace)
├── agents/          # orchestrator + specialists
├── skills/          # runnable workflows (config, migration, tests, release, status)
├── hooks/           # guardrails: enforce-venv, guard-deps-dir, protect-generated-config,
│                    #   guard-fixture-secrets, session-start
├── references/      # TcEx framework + CLI facts, coding standards
├── patterns/        # reusable ThreatConnect API snippets
├── scripts/         # shared helpers imported by the skill scripts
└── templates/       # CLAUDE-default.md, settings.json, tests/ (harness + conftest)
```

The plugin lives in Claude Code's plugin cache, outside your app, and each update replaces it.
Never edit it there: `/tcex:retro` saves what it learns about your app into the app, and only suggests plugin
changes.

</details>

### Known limitations

- **Permission prompts.** A plugin cannot grant permissions. `.claude/settings.json` allows the
  common commands, and each skill pre-approves its own scripts. Claude Code still asks you to
  approve a skill that Claude invokes on its own (one you type does not ask), and deleting test
  leftovers always asks.
- **⚠ A session restart is required** after the first run and after every settings sync
  (`/exit`, then `claude`); until then the orchestrator and the plugin's settings are not active.
- **The session-start suggestion needs a first message**: a hook can add context but cannot
  start a turn. In a non-interactive session (`claude -p`), which cannot show permission prompts,
  run `/tcex:up` yourself.
- **Service apps** are not supported by the test harness yet.
- **Windows:** hooks are `bash`; use WSL or Git Bash.

### Requirements

- [Claude Code](https://claude.com/claude-code) with plugin support (validated on 2.1.332; the
  one-step install needs 2.1.275 or later).
- A TcEx 4 or TcEx 5 app (Python) in a `git` repository.
- A git-ignored `.env` for credentials (architect API research, live tests). Never commit it.
- The toolchain in `.venv`; `/tcex:setup` installs it, with your confirmation.

---

## Disclaimer

**This project is provided as an example only.** It is a reference for structuring a Claude Code
configuration around TcEx App development — nothing more.

- It is **not** intended to create production apps, and the agents/skills here do not guarantee
  correct, secure, or production-ready output.
- It is provided **"AS IS", without warranty of any kind**, express or implied, including but not
  limited to the warranties of merchantability, fitness for a particular purpose, and
  non-infringement.
- The author(s) and contributors accept **no liability** whatsoever for any claim, damages, data
  loss, or other consequence arising from the use of this project.
- **Use entirely at your own risk.** You are responsible for reviewing, testing, and validating
  anything produced with this plugin before relying on it.

## License

Licensed under the **Apache License, Version 2.0**. See [`LICENSE`](LICENSE) for the full text,
including its own warranty disclaimer and limitation-of-liability terms.
