# Contributing to tcex-dot-claude

Guidance for working **on this plugin** (humans and Claude Code alike). It is *not* guidance for
building a TcEx App. Plugin users never have it loaded: Claude Code does not load a plugin's
`CONTRIBUTING.md`, root `CLAUDE.md`, or `.claude/` directory into a user's session. In this
repository, the committed `.claude/CLAUDE.md` shim imports this file (`@../CONTRIBUTING.md`) so
local Claude sessions pick it up.

## What this repository is

This is **tcex-dot-claude** — the `tcex` Claude Code **plugin** for ThreatConnect TcEx 4 and TcEx 5
App projects, and its own single-plugin **marketplace** (named `tcex-dot-claude`). It is **not** a
TcEx App and contains no `app.py`/`app_spec.yml`. You are working on the **authoring side** of a
plugin that Claude Code installs for other projects.

The single most important fact for orienting here:

> **This repository's root *is* the plugin root.** `.claude-plugin/plugin.json` declares the
> plugin, and `.claude-plugin/marketplace.json` lists it with source `./`. Claude Code copies the
> repository into its plugin cache and loads `agents/`, `skills/`, and
> `hooks/hooks.json` from there. Nothing here is cloned into an app's `.claude/` directory any
> more.

`README.md` (install/update/disclaimer) and `REFERENCE.md` (full agent/skill/plan
reference) are the authoritative descriptions of the product — read them before changing
behavior. `templates/CLAUDE-default.md` is the **source** of an app's project-root `CLAUDE.md`
(the scaffolder keeps the two in sync); it is content for app sessions, not guidance for this repo.

## Plugin files vs. project files

| Lives in the plugin (this repo, read-only once installed) | Lives in the app's project (owned by the app) |
| :-- | :-- |
| `agents/`, `skills/`, `hooks/`, `references/`, `patterns/`, `scripts/`, `templates/`, `.claude-plugin/` | `CLAUDE.md` (synced from `templates/CLAUDE-default.md`), `CLAUDE.local.md`, `.claude/settings.json` (created from `templates/settings.json`, then merged with it on a user-approved sync), `.claude/tcex-settings-base.json` (the merge baseline), `.claude/settings.local.json`, `.claude/plans/`, `.claude/cache/` |

Two consequences shape most design decisions:

- **A plugin cannot ship permissions, `env`, or a default agent.** Those go in the app's
  `.claude/settings.json`, which `tcex:up` writes from `templates/settings.json`.
  To change what projects get, edit the template; existing projects receive the change
  through a merge (see [Changing `templates/settings.json`](#changing-templatessettingsjson)).
- **The plugin cache must not be edited at runtime.** No skill, agent, or hook may write
  under the plugin root. Working state (plans, caches, markers) goes in the app's `.claude/`.
  `/tcex:retro` writes app knowledge to the project and only suggests changes for this
  repository instead of editing agents or references.

## Path conventions

| Where you are writing | A skill's own script | Any other plugin file |
| :-- | :-- | :-- |
| `SKILL.md` | `${CLAUDE_SKILL_DIR}/<script>.py` | `${CLAUDE_PLUGIN_ROOT}/…` |
| Agent body | — | `${CLAUDE_PLUGIN_ROOT}/…` |
| `hooks/hooks.json` and hook scripts | — | `${CLAUDE_PLUGIN_ROOT}/…` (use `tcex_plugin_root` from `hooks/lib.sh` in scripts) |
| References, patterns, secondary skill docs, `templates/CLAUDE-default.md` | refer to the skill **by name** (`tcex:patterns-check`) | refer to the skill or agent by name |
| Python scripts | `Path(__file__)` | `Path(__file__).resolve().parents[2]` (the plugin root) |

- `${CLAUDE_SKILL_DIR}` and `${CLAUDE_PLUGIN_ROOT}` are **text-substituted by Claude Code in
  skill and agent bodies only.** They are **not** environment variables in a Bash tool
  call, and they are **not** substituted in references, patterns, secondary skill docs, Python,
  or an app's `CLAUDE.md` — a literal `${CLAUDE_PLUGIN_ROOT}` there reaches the shell empty.
- `${CLAUDE_PLUGIN_ROOT}` **is** a real environment variable inside hook processes.
- **`$CLAUDE_PROJECT_DIR` is reliable only inside hooks** (it is empty in normal Bash tool calls).
  Hooks resolve the project root with `tcex_project_dir` from `hooks/lib.sh`; everywhere else,
  project files are written as paths relative to the project root (`app.py`, `.claude/plans/…`),
  because the agent's working directory is the app's project root.
- Never write a plugin-bundled file as `.claude/…`. A `.claude/` path always means the **app's
  own** project directory.

## Namespacing

Everything the plugin provides is prefixed with the plugin name:

- skills — `/tcex:<skill>`, such as `/tcex:spec-sync` (and `Skill(tcex:spec-sync)` in an
  agent's `tools`);
- agents — `tcex:<agent>`, such as `tcex:orchestrator` (as `subagent_type`, and as `"agent"` in
  the app's settings);

Use the namespaced name wherever prose **instructs** Claude or a user to invoke something. File
names, frontmatter `name:` values, and directory names stay un-prefixed (Claude Code adds the
prefix).

**Naming rules for a new skill or agent** (the full scheme and the current names are
in `README.md`, section 8 "Reference" — "How skills are named", the Agents table, and the
command cheat sheet; add the new name there). There is no `commands/` folder; add a skill:

1. Never repeat the namespace: no `tcex` and no "app" in a name.
2. A bare verb acts on the whole app (`up`, `checkup`, `setup`); `<object>-<action>` acts on
   one part of it, so related names sort together in the `/tcex:` autocomplete list
   (`test-setup`, `test-run`, `test-migrate`).
3. A single word only when it covers the whole app or nothing else could be meant (`plan`,
   `retro`).
4. Name the thing acted on; avoid vague words such as "project", "configure", or "review".

A skill's `name:` must equal its directory name, and an agent's `name:` must equal
its file stem.

### Agent colors

An agent's `color:` frontmatter groups it by the kind of work, so a user can tell at a glance
what is running. Pick a new agent's color from this table; add a group (with `pink`, the one
color left) only when it fits none of them, and update the README's Agents table too.

| Color | Group | Agents |
| :---- | :---- | :----- |
| `blue` | Coordination | `orchestrator` (only) |
| `green` | Engineering: writes code that ships | `engineer`, `api-client`, `migrator` |
| `red` | Plan review | `plan-reviewer` |
| `yellow` | Release review | `release-reviewer` |
| `purple` | Design and research | `architect` |
| `orange` | Configuration | `spec-specialist` |
| `cyan` | Quality and tests | `tester` |
| `pink` | (unused) | — |

## No customer names

Never name a customer anywhere in this repository: code, examples, tests, docs, or commit
messages. It ships to users. Use invented values such as `Acme` and `example.com`. The rule for
apps is in `templates/CLAUDE-default.md` (*No Customer Names*).

## Validating and testing

There is no `pyproject.toml` or `.pre-commit-config.yaml` in this repo — those belong to the
*app*, not the plugin. The pre-commit suite, `tcex spec-tool`, and `.venv` referenced throughout
the docs all run inside a TcEx App, not here. The one exception is **`dev/tests/`**: tests for
`templates/` runtime files that every app shares (today the API client base class,
`templates/api_client/client_abc.py`). Run them before changing those files — see `dev/README.md`.

```bash
# 1. Validate the manifests, skills, agents, and hooks (run from the repo root)
claude plugin validate .

# 2. Load the working tree as the plugin for one session, from inside a sample TcEx App
cd /path/to/a/sample/tcex/app
claude --plugin-dir /path/to/tcex-dot-claude
#    …then send a first message (the SessionStart hook suggests /tcex:up if needed) or run
#    /tcex:up, and /reload-plugins after each edit here

# 3. Run a skill script directly against a real or sample TcEx App
python3 skills/spec-sync/tcex_validate.py --app-dir /path/to/an/app
python3 skills/release-check/tcex_check_release.py --json --app-dir /path/to/an/app
```

`claude plugin validate .` currently passes with expected warnings: `ICON_MISSING`, undeclared
network hosts, and a root `CLAUDE.md` when your local git-ignored one is present.

In an app session the skills run the scripts as `.venv/bin/python ${CLAUDE_SKILL_DIR}/<script>.py`.
The two bootstrap scripts (`tcex_init.py`, `tcex_status.py`) use `.venv/bin/python` too once a
`.venv` exists, and bare `python3` only on the first run, before one does.

## Skill-script architecture (the parts that bite)

Every runnable script lives under `skills/<skill>/` and shares one helper, `scripts/skill_io.py`
(the two bootstrap scripts also share `scripts/settings_merge.py`):

- **Shared helper resolution.** Scripts add the helper dir to `sys.path` with
  `Path(__file__).resolve().parents[2] / 'scripts'`. `parents[2]` from
  `skills/<skill>/<script>.py` is the plugin root. If you move a script to a different nesting
  depth, fix the `parents[N]`.
- **`scripts/skill_io.py`, `scripts/settings_merge.py`, `scripts/test_scaffold.py`,
  `scripts/client_scaffold.py`, `scripts/gitignore_check.py`, and `scripts/pytest_report.py` are
  libraries, not commands** (no `__main__`). They look "unused" to a casual search — **do not delete them.**
  `scripts/README.md` lists every consumer; update its tables when you add or move a script.
- **Two-audience output.** Scripts expose `--output auto|human|json|plain` via `skill_io.Reporter`.
  In `json` mode, progress goes to stderr and stdout stays a single parseable JSON object. Honor
  this when adding scripts — agents parse stdout.
- **stdlib-only bootstrap scripts.** `skills/up/tcex_init.py` and
  `skills/checkup/tcex_status.py` still run with a bare `python3` on the **first run**, before
  a `.venv` exists (afterward the skills use `.venv/bin/python`; the scripts work under both,
  which is why they must stay stdlib-only). They — and `skill_io.py` — must import **standard
  library only** (`rich` is imported lazily with a plain fallback; `typer` is never imported in
  `skill_io`). Don't add third-party imports at module load to any of these three, or to
  `settings_merge.py`, `test_scaffold.py`, `client_scaffold.py`, or `gitignore_check.py` (which
  `tcex_init.py` imports).
- **Mutating scripts preview by default**; they change files only with an explicit flag
  (`--apply`, `--sync-settings`, `--init`, ...). Keep that contract for any new mutating script. `tcex_init.py` follows it for an existing
  `.claude/settings.json`: a plain run previews the merge, and `--sync-settings` applies it.
- **Scripts act on the app, never on the plugin.** They take `--app-dir` (default: the current
  directory) and write only there.

## Changing `templates/settings.json`

The plugin owns each app's `.claude/settings.json` (developers are told to use
`.claude/settings.local.json` for their own settings), so a template change reaches existing
apps — but only through a merge the user approves, never by overwriting the file.

- **How it travels.** After the plugin updates, `tcex_status.py` and `tcex_init.py` compare the
  app's file with the new template. `/tcex:up` shows the change list and, on a yes,
  runs `tcex_init.py --sync-settings`, which writes the merged file, a `.bak` of the old one,
  and the baseline `.claude/tcex-settings-base.json` (a copy of the template just applied).
- **Merge rules** (`scripts/settings_merge.py`; three-way over baseline / project / template).
  Objects merge key by key. Arrays of scalars (`permissions.allow`, `permissions.deny`,
  `claudeMdExcludes`) are ordered sets: your new entries are appended, and an entry you delete
  is removed from apps that still have it from the baseline. Any other value is opaque: an
  untouched value is updated, and a value the developer changed is a **conflict that the
  template wins** and that is reported to the user. Keys and entries only the project has are
  never touched.
- **Removals need a baseline.** An app scaffolded before the baseline existed (or whose
  baseline was deleted) gets an additive merge: your additions and value changes arrive, your
  removals do not, until its first sync writes a baseline. Don't rely on a removal reaching
  every app.
- **Rewording an array entry is a remove plus an add.** Entries are compared as whole strings.
- **Mind what a conflict overrides.** Changing a scalar's value overrides any developer who had
  edited it. Keep managed scalars few, and prefer adding keys or list entries.
- **Ship it.** A template change needs a `version` bump in `.claude-plugin/plugin.json`, like
  any other change; without it no user receives the new template.
- **Test it without editing the real template.** Both scripts honor
  `TCEX_SETTINGS_TEMPLATE=<path>` — a testing aid that substitutes another template file:

  ```bash
  TCEX_SETTINGS_TEMPLATE=/tmp/new-settings.json \
    python3 skills/up/tcex_init.py --app-dir /path/to/a/sample/app
  ```

## Packaged app files (`templates/app/`)

Copies of `_app_common` on the `v3` branch of `ThreatConnect-Inc/tcex-app-templates`, listed in
`scripts/template_files.py` (add a file there and to `templates/app/`, without its leading dot).
`tcex:up` creates a missing one and changes a drifted one only on the user's yes.
`.pre-commit-config.yaml` started from upstream commit `899e3a3` with newer `pyupgrade`, `ruff`
and `pip-audit` revs (make the same change upstream).
`gitignore` is **cleaned up** from upstream (no blanket `.claude`, plugin entries added,
obsolete entries removed) and is merged, not replaced; `RETIRED` lists what a merge drops.
`pyproject.toml` is upstream's ruff configuration with a trimmed pytest section and a coverage
`omit`; it carries no
settings for isort, black, pylint, pydocstyle, pyright, or codespell.
`gitlab-ci.yml` is organization-specific and is **not** on `main`: a branch that adds it to
`templates/app/` makes it the source of truth: created when missing, replaced on the user's yes.

## Architecture in brief

Requests in an app enter through the **`tcex:orchestrator`** agent (set as the default
`agent` in the app's `.claude/settings.json`), which plans non-trivial work, has
`tcex:plan-reviewer` adversarially review the plan, then delegates to specialists
(`tcex:architect`, `tcex:spec-specialist`, `tcex:api-client`,
`tcex:migrator`, `tcex:engineer`, `tcex:release-reviewer`).
See `REFERENCE.md` for the full routing table and per-agent detail — don't duplicate it; treat
`REFERENCE.md` as the source of truth and keep it in sync when behavior changes.

Getting an app ready is `tcex:up`: its script writes the project files, then the skill runs
`tcex:checkup` and offers `tcex:setup`. There is no startup wizard. `hooks/session-start.sh` runs
`tcex_init.py --check` (read-only), only in a TcEx app and only for a brand-new session (source
`startup`, not resume, clear, compact, or fork), and prints a context line suggesting `/tcex:up`
only when there is a reason to. A new condition that `up` fixes belongs in `check()` too.

Directory roles:

| Dir | What it holds | Editing notes |
| :-- | :------------ | :------------ |
| `dev/` | Maintainer-only tests for shared runtime templates (`dev/tests/test_client_abc.py`) | Ships with the plugin but nothing loads it; see `dev/README.md` |
| `.claude-plugin/` | `plugin.json` (plugin manifest) and `marketplace.json` (single-plugin marketplace, source `./`) | **Bump `version` in `plugin.json` (semver) on every release** — users receive an update only when it changes, so a change shipped without a bump never reaches them |
| `agents/` | Orchestrator + specialist definitions | Behavioral **rules** live here, not in `references/` |
| `skills/` | Self-contained workflows; `SKILL.md` + runnable scripts | Config/schema reference is co-located in `spec-sync/`, not `references/` |
| `hooks/` | `hooks.json` (wiring), `lib.sh` (shared helpers), and the `bash` guardrails | `enforce-venv.sh`, `guard-deps-dir.sh`, `protect-generated-config.sh`, `guard-fixture-secrets.sh`, `session-start.sh` |
| `references/` | Read-only **facts** (CLI flags, framework API, type maps) | Facts only — no behavioral rules |
| `scripts/` | Shared runtime helpers (`skill_io.py`, `settings_merge.py`, `test_scaffold.py`, `client_scaffold.py`, `pytest_report.py`) | Do not delete; see above |
| `patterns/` | Reusable ThreatConnect API snippets, one file per operation | Read by `tcex:engineer` |
| `templates/` | `CLAUDE-default.md` and `settings.json`, copied into the app by the scaffolder; `tests/_tcex.py` (the plugin-managed test harness, copied and refreshed in each app's `tests/` by `tcex:test-setup`; bump its `HARNESS_VERSION` on every change) and `tests/conftest.py` (created once, then app-owned); `api_client/client_abc.py` (the plugin-managed API client base class, copied and refreshed by `tcex:api-client-setup`; bump `CLIENT_ABC_VERSION` and run `dev/tests` on every change) and `api_client/__init__.py` (created once) | Project-side content: no `${CLAUDE_PLUGIN_ROOT}` paths, refer to skills by name. `tests/_tcex.py` runs inside the app: standard library + pytest only (never pydantic), TcEx 4 and 5 compatible, and must pass the app template's ruff config; `api_client/client_abc.py` likewise (standard library + requests only, no pydantic) |

**Rules vs. facts is a hard line:** behavioral instructions belong in `agents/`; CLI/framework
facts belong in `references/`; `app_spec.yml` schema material belongs in
`skills/spec-sync/`.

## Authoring conventions

- **Every hook must source `hooks/lib.sh` and do nothing outside a TcEx App.** The plugin's hooks
  fire in every project where the plugin is enabled (a user-scope install enables it everywhere).
  Resolve the project root with `tcex_project_dir`, and `exit 0` straight away unless
  `tcex_is_app` succeeds (the root holds `app_spec.yml`, `install.json`, or `tcex.json`). Hooks
  are fail-open: if `lib.sh` cannot be sourced, exit 0.
- **Register hooks in `hooks/hooks.json`**, with commands of the form
  `bash "${CLAUDE_PLUGIN_ROOT}/hooks/<script>.sh"`. Never tell users to wire hooks in their
  settings.
- **The two `PreToolUse` `Bash` hooks** (`enforce-venv.sh`, `guard-deps-dir.sh`) split the
  command into simple-command segments (on `;`, `&&`, `||`, `|`), strip leading `VAR=val`
  assignments, and judge each segment on its own. Keep them fail-open (no `jq` means exit 0) and
  never block more than the stated rule.
- **The uv / venv policy, and why.** An app has two environments: `deps/` (what ships, built
  only by `tcex deps` from `requirements.lock`) and `.venv` (developer tooling). So: app commands
  run from `.venv/bin/`; system `python3` is allowed only while no `.venv` exists (bootstrap);
  `uv run` is blocked once a `.venv` exists because it can create or sync a third environment
  (apps have no `uv.lock`); `uv venv` and `uv pip install` stay allowed because `tcex:setup`
  needs them; and installs into `deps/` (or a leftover `deps_tests/`) are blocked by `guard-deps-dir.sh`,
  because only `tcex deps` may build them.
- **Where the parity checks live.** The Python-parity, deps-vs-lock, and deps-platform rows are
  in `skills/checkup/tcex_status.py` (`check_python_parity`, `check_deps_vs_lock`,
  `check_deps_platform`, summarized in the `parity` JSON object). They read small files only,
  and the platform check is `INFO` so it never blocks.
- **Hooks are bash + git** (macOS/Linux; no native Windows). Keep them POSIX-bash portable.
- **Per-skill `allowed-tools`.** A skill that runs scripts declares them in its frontmatter so
  users are not prompted, scoped as narrowly as the skill needs:
  `allowed-tools: Bash(.venv/bin/python ${CLAUDE_SKILL_DIR}/*)` for a skill's own scripts
  (`Bash(python3 ${CLAUDE_SKILL_DIR}/*)` for the pre-venv bootstrap skills), plus one
  `${CLAUDE_PLUGIN_ROOT}/skills/<other-skill>/*` entry per other skill whose script it runs. An
  agent that runs a plugin script directly, outside a skill, is not covered and may prompt —
  prefer routing script runs through the owning skill.
- **Plugin vs. project discipline** is what makes the plugin portable: everything tracked here
  is shared and must not bake in any single app's identity, credentials, or naming. App-specific
  details live in the app's `CLAUDE.local.md` / `.claude/settings.local.json`, never in plugin
  files.
- When asking the user to choose, prefer `AskUserQuestion` (recommended option first, marked
  `(Recommended)`); fall back to a numbered text menu in sub-agents, which cannot call it.
- Keep `README.md`, `REFERENCE.md`, `templates/CLAUDE-default.md`, and `scripts/README.md`
  consistent with behavior changes — they are part of the deliverable, and drift between them is
  a real defect.

## Local vs. committed config

Everything tracked in this repository ships to users as the plugin. Two things are kept out:

- **`.claude/`** is this repository's own maintainer working directory and is git-ignored
  (`.claude/*`), with one exception: **`.claude/CLAUDE.md`**, allowed through by a
  `!.claude/CLAUDE.md` negation in `.gitignore`. It is simply this repo's dev memory — a thin
  shim that imports this guide (`@../CONTRIBUTING.md`) so anyone who clones the repo to work on
  the plugin gets the guidance auto-loaded. It is never loaded for plugin users.
- **The repo-root `CLAUDE.md` stays git-ignored** (`/CLAUDE.md`). Claude Code does not load a
  plugin's root `CLAUDE.md` for users, and `claude plugin validate` warns when one is present, so
  keep any personal notes there local and never commit the file.

Don't rename `CONTRIBUTING.md` to `CLAUDE.md`.
