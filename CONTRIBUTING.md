# Contributing to tcex-dot-claude

Guidance for working **on this plugin** (humans and Claude Code alike). It is *not* guidance for
building a TcEx App. Plugin users never have it loaded: Claude Code does not load a plugin's
`CONTRIBUTING.md`, root `CLAUDE.md`, or `.claude/` directory into a user's session. In this
repository, the committed `.claude/CLAUDE.md` shim imports this file (`@../CONTRIBUTING.md`) so
local Claude sessions pick it up.

## What this repository is

This is **tcex-dot-claude** — the `tcex` Claude Code **plugin** for ThreatConnect TcEx 4 Playbook
App projects, and its own single-plugin **marketplace** (named `tcex-dot-claude`). It is **not** a
TcEx App and contains no `app.py`/`app_spec.yml`. You are working on the **authoring side** of a
plugin that Claude Code installs for other projects.

The single most important fact for orienting here:

> **This repository's root *is* the plugin root.** `.claude-plugin/plugin.json` declares the
> plugin, and `.claude-plugin/marketplace.json` lists it with source `./`. Claude Code copies the
> repository into its plugin cache and loads `agents/`, `skills/`, `commands/`, and
> `hooks/hooks.json` from there. Nothing here is cloned into an app's `.claude/` directory any
> more.

`README.md` (install/update/disclaimer) and `REFERENCE.md` (full agent/skill/command/plan
reference) are the authoritative descriptions of the product — read them before changing
behavior. `templates/CLAUDE-default.md` is the **source** of an app's project-root `CLAUDE.md`
(the scaffolder keeps the two in sync); it is content for app sessions, not guidance for this repo.

## Plugin files vs. project files

| Lives in the plugin (this repo, read-only once installed) | Lives in the app's project (owned by the app) |
| :-- | :-- |
| `agents/`, `skills/`, `commands/`, `hooks/`, `references/`, `patterns/`, `scripts/`, `templates/`, `.claude-plugin/` | `CLAUDE.md` (synced from `templates/CLAUDE-default.md`), `CLAUDE.local.md`, `.claude/settings.json` (created from `templates/settings.json` only when missing), `.claude/settings.local.json`, `.claude/plans/`, `.claude/cache/`, `.claude/.initialized` |

Two consequences shape most design decisions:

- **A plugin cannot ship permissions, `env`, or a default agent.** Those go in the app's
  `.claude/settings.json`, which `tcex:project-init` writes from `templates/settings.json`.
  To change what new projects get, edit the template; existing projects are never rewritten.
- **The plugin cache must not be edited at runtime.** No skill, agent, command, or hook may write
  under the plugin root. Working state (plans, caches, markers) goes in the app's `.claude/`.
  `/tcex:retro` writes learnings to the project and drafts upstream proposals for this
  repository instead of editing agents or references.

## Path conventions

| Where you are writing | A skill's own script | Any other plugin file |
| :-- | :-- | :-- |
| `SKILL.md` | `${CLAUDE_SKILL_DIR}/<script>.py` | `${CLAUDE_PLUGIN_ROOT}/…` |
| Agent or command body | — | `${CLAUDE_PLUGIN_ROOT}/…` |
| `hooks/hooks.json` and hook scripts | — | `${CLAUDE_PLUGIN_ROOT}/…` (use `tcex_plugin_root` from `hooks/lib.sh` in scripts) |
| References, patterns, secondary skill docs, `templates/CLAUDE-default.md` | refer to the skill **by name** (`tcex:lint-patterns`) | refer to the skill or agent by name |
| Python scripts | `Path(__file__)` | `Path(__file__).resolve().parents[2]` (the plugin root) |

- `${CLAUDE_SKILL_DIR}` and `${CLAUDE_PLUGIN_ROOT}` are **text-substituted by Claude Code in
  skill, agent, and command bodies only.** They are **not** environment variables in a Bash tool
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
- commands — `/tcex:retro`, `/tcex:pre-commit`.

Use the namespaced name wherever prose **instructs** Claude or a user to invoke something. File
names, frontmatter `name:` values, and directory names stay un-prefixed (Claude Code adds the
prefix).

**Naming rules for a new skill, command, or agent** (the full scheme and the current names are
in `README.md`, "Skill and agent names" — add the new name to its tables):

1. Never repeat the namespace: no `tcex` and no "app" in a name.
2. Object first, action second, so related names sort together in the `/tcex:` autocomplete
   list (`env-check`, `env-setup`).
3. A single word only when nothing else could be meant (`start`, `plan`, `retro`).
4. Name the thing acted on; avoid vague words such as "project", "configure", or "review".

A skill's `name:` must equal its directory name, and an agent's or command's `name:` must equal
its file stem.

## Validating and testing

There is no `pyproject.toml`, `.pre-commit-config.yaml`, or test suite in this repo — those
belong to the *app*, not the plugin. The pre-commit suite, `tcex spec-tool`, and `.venv`
referenced throughout the docs all run inside a TcEx App, not here.

```bash
# 1. Validate the manifests, skills, agents, commands, and hooks (run from the repo root)
claude plugin validate .

# 2. Load the working tree as the plugin for one session, from inside a sample TcEx App
cd /path/to/a/sample/tcex/app
claude --plugin-dir /path/to/tcex-dot-claude
#    …then send a first message (the SessionStart hook starts the wizard) or run
#    /tcex:start, and /reload-plugins after each edit here

# 3. Run a skill script directly against a real or sample TcEx App
python3 skills/spec-sync/tcex_validate.py --app-dir /path/to/an/app
python3 skills/release-check/tcex_check_release.py --json --app-dir /path/to/an/app
```

`claude plugin validate .` currently passes with expected warnings: `ICON_MISSING`, undeclared
network hosts, and a root `CLAUDE.md` when your local git-ignored one is present.

In an app session the skills run the scripts as `.venv/bin/python ${CLAUDE_SKILL_DIR}/<script>.py`
(or bare `python3` for the two bootstrap scripts).

## Skill-script architecture (the parts that bite)

Every runnable script lives under `skills/<skill>/` and shares one helper, `scripts/skill_io.py`:

- **Shared helper resolution.** Scripts add the helper dir to `sys.path` with
  `Path(__file__).resolve().parents[2] / 'scripts'`. `parents[2]` from
  `skills/<skill>/<script>.py` is the plugin root. If you move a script to a different nesting
  depth, fix the `parents[N]`.
- **`scripts/skill_io.py` is a library, not a command** (no `__main__`). It looks "unused" to a
  casual search — **do not delete it.** `scripts/README.md` lists every consumer; update that table
  when you add or move a script.
- **Two-audience output.** Scripts expose `--output auto|human|json|plain` via `skill_io.Reporter`.
  In `json` mode, progress goes to stderr and stdout stays a single parseable JSON object. Honor
  this when adding scripts — agents parse stdout.
- **stdlib-only bootstrap scripts.** `skills/project-init/tcex_init.py` and
  `skills/env-check/tcex_status.py` run with a bare `python3` *before* a `.venv`
  exists. They — and `skill_io.py` — must import **standard library only** (`rich` is imported
  lazily with a plain fallback; `typer` is never imported in `skill_io`). Don't add third-party
  imports at module load to any of these three.
- **Mutating migration scripts preview by default**; they change files only with `--apply`. Keep
  that contract for any new mutating script.
- **Scripts act on the app, never on the plugin.** They take `--app-dir` (default: the current
  directory) and write only there.

## Architecture in brief

Requests in an app enter through the **`tcex:orchestrator`** agent (set as the default
`agent` in the app's `.claude/settings.json`), which plans non-trivial work, has
`tcex:plan-reviewer` adversarially review the plan, then delegates to specialists
(`tcex:architect`, `tcex:spec-specialist`,
`tcex:migrator`, `tcex:engineer`, `tcex:release-reviewer`).
See `REFERENCE.md` for the full routing table and per-agent detail — don't duplicate it; treat
`REFERENCE.md` as the source of truth and keep it in sync when behavior changes.

The startup wizard (`tcex:start`) is driven by the `SessionStart` hook, not by
the orchestrator: an agent's `initialPrompt` does not fire for a plugin agent, even when it is
the session default. `hooks/session-start.sh` prints a context line, only in a TcEx app and only
for a brand-new session (source `startup`, not resume, clear, compact, or fork), telling Claude
to invoke the skill unless the user's first message is already a specific task or question. It
is a nudge, not an auto-submitted prompt, so the wizard starts on the user's first message.

Directory roles:

| Dir | What it holds | Editing notes |
| :-- | :------------ | :------------ |
| `.claude-plugin/` | `plugin.json` (plugin manifest) and `marketplace.json` (single-plugin marketplace, source `./`) | **Bump `version` in `plugin.json` (semver) on every release** — users receive an update only when it changes, so a change shipped without a bump never reaches them |
| `agents/` | Orchestrator + specialist definitions | Behavioral **rules** live here, not in `references/` |
| `skills/` | Self-contained workflows; `SKILL.md` + runnable scripts | Config/schema reference is co-located in `spec-sync/`, not `references/` |
| `hooks/` | `hooks.json` (wiring), `lib.sh` (shared helpers), and the `bash` guardrails | `enforce-venv.sh`, `protect-generated-config.sh`, `guard-fixture-secrets.sh`, `session-start.sh` |
| `references/` | Read-only **facts** (CLI flags, framework API, type maps) | Facts only — no behavioral rules |
| `commands/` | Slash commands (`/tcex:pre-commit`, `/tcex:retro`) — instruction-only | Frontmatter needs `name:` and `description:` |
| `scripts/` | Shared runtime helper (`skill_io.py`) | Do not delete; see above |
| `patterns/` | Reusable ThreatConnect API snippets, one file per operation | Read by `tcex:engineer` |
| `templates/` | `CLAUDE-default.md` and `settings.json`, copied into the app by the scaffolder | Project-side content: no `${CLAUDE_PLUGIN_ROOT}` paths, refer to skills by name |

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
