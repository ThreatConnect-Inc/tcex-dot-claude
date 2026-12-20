# tcex-dot-claude — a Claude Code plugin for TcEx Apps

> [!IMPORTANT]
> **Version 1.0.0 changes how this project is installed and updated.** It used to be a
> template that you cloned into your app's `.claude/` directory and refreshed with `git pull`.
> It is now a **Claude Code plugin**, installed and updated through Claude Code's plugin
> manager.
>
> | | Before (clone into `.claude/`) | Now (plugin) |
> | :-- | :-- | :-- |
> | Install | `git clone … .claude` (or a submodule) in every app | `claude plugin install tcex@tcex-dot-claude`, once per machine |
> | Update | `git -C .claude pull --ff-only` in every app | `claude plugin marketplace update tcex-dot-claude` |
> | Where it lives | Inside each app, at `.claude/` | Outside your apps, in Claude Code's plugin cache |
> | Your app's `.claude/` | The template itself | Only your project's own files (settings, plans, cache) |
> | Names | `/retro`, `tcex-app-orchestrator` | Namespaced and shorter: `/tcex:retro`, `tcex:orchestrator` |
>
> **The clone and submodule installs are no longer supported**, and an existing clone will not
> work after pulling this version. If you already use this project in an app, follow
> [Migrating from the clone/submodule install](#migrating-from-the-clonesubmodule-install).
> New users can go straight to [Installing the plugin](#installing-the-plugin).

A **Claude Code plugin** (named `tcex`) for [ThreatConnect TcEx](https://github.com/ThreatConnect-Inc/tcex)
Playbook App projects. This repository is both the plugin and its own single-plugin
**marketplace** (named `tcex-dot-claude`). Install it once and Claude Code gains a ready-made
multi-agent workflow tuned for TcEx 4 development — an orchestrator, specialist agents, skills,
hooks, slash commands, and reference docs — without you having to wire any of it up yourself.

> For the full agent/skill/command/plan reference, see **[REFERENCE.md](REFERENCE.md)**.

**Scope:** the initial target is **TcEx 4 Playbook Apps**. Support for other app types
(Organization, Service/Trigger, Feed) may be added later, but is not a current guarantee.

> ⚠️ **This is an example/reference project, not a product.** See [Disclaimer](#disclaimer)
> below. It is provided to demonstrate one way to structure a Claude Code setup for TcEx work.
> Do not assume it produces production-ready apps, and use it entirely at your own risk.

---

## What this project is

This repository is **not** a TcEx App itself. It is a **plugin** that Claude Code installs
outside your app's project tree, so that Claude Code behaves like an experienced TcEx
development team when you work in a TcEx App:

- a single **orchestrator** agent that classifies every request, plans non-trivial work, and
  routes to the right specialist;
- **specialist agents** for solution architecture, configuration (`app_spec.yml`), TcEx 2/3 → 4
  migration, Python implementation, plan review, and release readiness;
- **skills** that package runnable scripts (config validation, migration driver, release
  checks, project status/setup) so the workflow is self-contained;
- **hooks** that enforce project guardrails (require the `.venv` and block `uv run`, keep hand
  installs out of `deps/`, block hand-edits of generated config files, keep literal secrets out
  of `app_inputs.d` fixtures) — see [Local and CI parity](#local-and-ci-parity);
- **reference docs and patterns** capturing TcEx 4 framework facts, the `tcex` CLI, coding
  standards, and reusable ThreatConnect API snippets.

Everything the plugin provides is namespaced with the plugin name: skills and commands are
`/tcex:<name>` (for example `/tcex:start`, `/tcex:env-check`, `/tcex:retro`), and agents are
`tcex:<name>` (for example `tcex:orchestrator`). The full list, and the rules the names follow,
are in [Skill and agent names](#skill-and-agent-names).

### Goals it intends to solve

| Goal | How the plugin addresses it |
| :--- | :---------------------------- |
| Keep `app_spec.yml` the single source of truth | Generated files (`install.json`, `layout.json`, `tcex.json`, `job.json`, `README.md`) are produced by `tcex spec-tool`; a hook blocks hand-edits |
| Make non-trivial changes deliberate | The orchestrator writes an approval-gated plan before any multi-file or config change |
| Lower the barrier to TcEx 4 patterns | Specialists work exclusively in TcEx 4 idioms (Pydantic input models, the `self.in_` cast pattern, output accumulation + `write_output()`) |
| De-risk migrations | A commit-gated, two-phase migration workflow with `git diff` review at each step |
| Standardize release quality | A mechanical + judgment release-readiness audit before a version is cut |

---

## Installing the plugin

The marketplace is this public GitHub repository. Add it, then install the plugin from it:

```bash
claude plugin marketplace add ThreatConnect-Inc/tcex-dot-claude
claude plugin install tcex@tcex-dot-claude
```

The same two steps from inside a Claude Code session:

```text
/plugin marketplace add ThreatConnect-Inc/tcex-dot-claude
/plugin install tcex@tcex-dot-claude
```

On Claude Code 2.1.275 or later, one step does both (it adds the marketplace first when it is
not added yet):

```text
/plugin install tcex --marketplace ThreatConnect-Inc/tcex-dot-claude
```

### User scope or project scope

`claude plugin install` takes `-s, --scope <scope>`: `user` (the default), `project`, or `local`.

| Scope | Command | Effect |
| :---- | :------ | :----- |
| `user` (default) | `claude plugin install tcex@tcex-dot-claude` | Enabled for you in every project. This is safe: the hooks do nothing unless the project root holds `app_spec.yml`, `install.json`, or `tcex.json`, so they are inert outside TcEx Apps. |
| `project` | `claude plugin install tcex@tcex-dot-claude --scope project` | Recorded in the app's committed `.claude/settings.json`, so it is enabled only in that app and shared with the team. |
| `local` | `claude plugin install tcex@tcex-dot-claude --scope local` | Recorded in the app's `.claude/settings.local.json` — only you, only that app. |

Run the `project` and `local` forms from the app's project root.

### First run in a TcEx App

1. Open Claude Code at the root of your TcEx App (`claude`).
2. Send any first message (for example `hi`). The plugin's `SessionStart` hook asks Claude to
   run the startup wizard at the start of a new session, so the wizard starts when you send
   that message. If your first message is already a specific task or question, Claude handles
   it and skips the wizard.
3. The wizard's scaffolder (`tcex:project-init`) creates the project-side files
   below, then the wizard offers an Overview / Project status / Setup menu and asks what you
   want to work on. Claude Code asks you to approve the scaffold skill; approve
   it.
4. **Restart the session.** The scaffolder has just written `.claude/settings.json`, which makes
   `tcex:orchestrator` the project's default agent, and Claude Code reads the default
   agent when a session starts.

From then on every session in that app starts with the orchestrator. You can start the wizard
at any time with `/tcex:start`.

| File | Created from | Purpose |
| :--- | :----------- | :------ |
| `CLAUDE.md` (project root) | the plugin's `templates/CLAUDE-default.md` | Shared project guidance for Claude. Kept **in sync** with the template: created when missing, refreshed when the template changes. Don't hand-edit it — put app-specific content in `CLAUDE.local.md`. |
| `CLAUDE.local.md` (project root) | empty | This app's identity and conventions (see below). Never overwritten. |
| `.claude/settings.json` | the plugin's `templates/settings.json` | Shared project settings: default agent, `PYTHONPATH`, permissions, `claudeMdExcludes`, and the marketplace + plugin enablement. **Owned by the plugin**: created when missing, and later template changes are merged in after you approve them (see [Updating the plugin](#updating-the-plugin)). |
| `.claude/tcex-settings-base.json` | the same template | The baseline: a record of the template the plugin last applied, used to merge the next template change correctly. Don't edit it. |
| `.claude/settings.local.json` | `{}` | **Your** local Claude Code settings/permissions. Never overwritten. Put your own settings here. |

The scaffolder is idempotent, so it is safe to re-run every session. If your app already had a
`.claude/settings.json`, the scaffolder does not change it on its own: it reports how the file
differs from the template and syncs it only when you say yes.

---

## Updating the plugin

```bash
claude plugin marketplace update tcex-dot-claude
```

The plugin is versioned (`version` in `.claude-plugin/plugin.json`), so you receive an update
only when a release bumps that version — commits that leave the version unchanged are not
delivered. If the installed plugin has not moved after the refresh, run
`claude plugin update tcex@tcex-dot-claude`. Restart Claude Code (or run `/reload-plugins` in an
open session) to apply an update.

An update replaces the plugin's own files only. Your `CLAUDE.local.md`,
`.claude/settings.local.json`, `.claude/plans/`, and `.claude/cache/` are never touched. The
project-root `CLAUDE.md` is re-synced from the new template the next time the scaffolder runs.

### Settings after an update

**The plugin owns `.claude/settings.json`. Put your own settings in
`.claude/settings.local.json`**, which Claude Code layers on top of it.

When an update changes the plugin's settings template, your app's `.claude/settings.json` is
not rewritten behind your back:

1. **You are told.** `/tcex:env-check` shows the drift in its Project settings row (for
   example `2 add, 1 conflict`), and the startup wizard raises it before its menu. Drift alone
   never makes the status NOT READY.
2. **You review it.** `/tcex:project-init` lists every change and changes nothing.
3. **You approve it.** On "Sync settings", the changes are merged in, the previous file is
   saved as `.claude/settings.json.bak`, and the baseline is updated. Restart the session for
   the new settings to take effect.

The merge keeps what you added and reports anything it overrides:

| Case | Result |
| :--- | :----- |
| The template added a key or a permission entry | Added |
| The template changed a value you had not touched | Updated |
| The template removed a key or entry the plugin had put there | Removed, unless you had changed it — then it stays and is reported as kept |
| You added your own key or permission entry | Always kept, never reported |
| You changed a value the plugin manages (for example `agent`) | **Conflict: the template value wins**, and the change is listed first, plainly. Your old value is in `.claude/settings.json.bak`; to keep it, put it in `.claude/settings.local.json`. |
| `settings.json` is not valid JSON | Never modified; reported so you can fix it |

The merge relies on `.claude/tcex-settings-base.json`, the record of the template the plugin
last applied. An app with no baseline (scaffolded before this feature, or the file was deleted)
gets an **additive** merge: missing keys and entries are added, values that differ from the
template are conflicts, and nothing is removed. The first sync writes the baseline.

Never edit the installed plugin's files: Claude Code keeps them in a cache that the next update
overwrites. `/tcex:retro` writes session learnings to the project (`CLAUDE.md`,
`CLAUDE.local.md`) and drafts anything that belongs in the plugin as an upstream proposal for
this repository.

---

## Local and CI parity

A TcEx App uses two separate Python environments. Keeping them apart is what lets a local run
behave like the shipped app.

| | `deps/` (and `deps_tests/`) | `.venv` |
| :-- | :-- | :-- |
| **Holds** | The packages the app **ships** | Developer tooling only: `tcex-cli`, `ruff`, `bandit`, `pre-commit`, `pyupgrade`, `pytest`, `ty` |
| **Built by** | Only `tcex deps`, from `requirements.lock` (else `requirements.txt`) | `tcex:env-setup` (`uv venv`, `uv pip install`) |
| **Python** | The `languageVersion` in `install.json` (for example `3.11`); `tcex deps` checks it | Should match `languageVersion` (the status check warns when it does not) |
| **Shipped?** | Yes. The built app is packaged with `deps/` | Never |
| **Built where** | On Linux in CI. Wheels built on a Mac hold macOS-only binaries | On your machine |

Apps run and test with `PYTHONPATH=deps:deps_tests` (set in the scaffolded
`.claude/settings.json`), so the packages an app runs with come from `deps/` whichever
interpreter runs the command.

### Run app commands from `.venv/bin/`

Run everything as `.venv/bin/<tool>` (`.venv/bin/pytest`, `.venv/bin/ruff`, `.venv/bin/tcex`)
or `.venv/bin/python <script>`. The hooks enforce this:

- **Once a `.venv` exists**, a bare `python`/`python3` that runs code is blocked, and so is
  `uv run`: it can create or sync an environment other than the project's `.venv`, and an app
  has no `uv.lock`, so it would add a third package source. The message says which command to
  retry. This includes the plugin's own `tcex_init.py` and `tcex_status.py` scripts.
- **Before a `.venv` exists** (the first run), system `python3` is allowed so the project can
  bootstrap. `uv venv` and `uv pip install` are always allowed, because `tcex:env-setup` uses them.
- **No hand-built installs into `deps/`.** A `pip install --target deps` or
  `uv pip install --target deps_tests` (any `pip`, `python -m pip`, or `uv pip` install whose
  target is `deps/` or `deps_tests/`) is blocked. Edit the requirements and run
  `.venv/bin/tcex deps`. Installs into other directories are unaffected.

### What `/tcex:env-check` reports

| Row | Level | Fix |
| :-- | :---- | :-- |
| **Python parity** | `WARN` when the `.venv` Python major.minor differs from `languageVersion` | Recreate the venv with the matching Python using `tcex:env-setup` |
| **deps vs lock** | `WARN` when packages pinned in `requirements.lock` are missing from `deps/` or have a different version; `INFO` when `deps/` is not built | Run `.venv/bin/tcex deps`; it rebuilds `deps/` from the lock |
| **deps platform** | `INFO` only, when `deps/` holds wheels for another OS (for example macOS) | Nothing locally. Build the shipped copy on Linux in CI |

The deps comparison covers the packages pinned in the lock. It skips entries with an
environment marker, editable or URL requirements, and anything not pinned there.

**Never package an app from a machine whose `deps/` was built on another OS.** A `deps/` built on
a Mac contains `*.darwin.so` binaries that fail on a Linux ThreatConnect install.

### What your CI should do (recommendations)

These are suggestions for matching your local checks, not a description of any particular
pipeline:

1. Build `deps/` on Linux from `requirements.lock`, with `tcex deps`, in an image whose Python
   matches `languageVersion` in `install.json`.
2. Run `pre-commit run --all-files`, the same suite you run locally.
3. Run `pytest` with `PYTHONPATH=deps:deps_tests`, as the app's settings do.
4. Package the app from that CI-built `deps/`, never from a developer machine.

---

## Rolling it out to a team

Commit the scaffolded **`.claude/settings.json`**. It registers the marketplace
(`extraKnownMarketplaces`) and enables the plugin (`enabledPlugins`), so a teammate who opens
the app and trusts the folder is offered the `tcex` plugin. Each teammate still installs it
once on their own machine; after that, the committed settings make the orchestrator their
default agent in the app too.

### What to commit and what to ignore

| Path in your app | Commit? |
| :--- | :--- |
| `CLAUDE.md` | Yes — shared project guidance |
| `.claude/settings.json` | Yes — it is meant to be committed |
| `.claude/tcex-settings-base.json` | Yes — commit it with `settings.json`, so every teammate's settings merge agrees |
| `.claude/settings.json.bak` | No — the previous `settings.json`, saved by a settings sync |
| `CLAUDE.local.md` | Your choice — commit it to share the app's identity and conventions with the team, or ignore it to keep it private |
| `.claude/settings.local.json` | No |
| `.claude/plans/` | No — working notes |
| `.claude/cache/` | No — vendored read-only reference copies |
| `.claude/.initialized` | No — the one-time session-start marker |

Add these lines to the app's `.gitignore`:

```gitignore
.claude/.initialized
.claude/plans/
.claude/cache/
.claude/settings.local.json
.claude/settings.json.bak
```

---

## Plugin files vs. project files

The plugin and your app are kept strictly apart.

**In the plugin** (installed and updated by Claude Code, outside your project, read-only):
agents, skills, hooks, commands, references, patterns, and the two templates.

**In your app** (yours to edit):

| Goes in… | Put here… |
| :------- | :-------- |
| **`CLAUDE.local.md`** (project root) | This app's identity and conventions — what the app does, its API/credentials, naming quirks, anything specific to *this* project. Starts empty; fill it in. |
| **`.claude/settings.json`** | Shared project settings. A plugin cannot ship a default agent, `env`, or permissions, so they live here. The plugin owns this file and merges template changes into it, so prefer `.claude/settings.local.json` for your own settings. |
| **`.claude/settings.local.json`** | **Your** settings — machine/developer-specific Claude Code settings: extra allowed shell commands, MCP server connections, local permission grants, output-style preferences, or a different default agent. |
| **`.claude/plans/`** | Implementation plans, design docs, and remediation plans the agents write. |
| **`.claude/cache/`** | Read-only caches, such as the optional TcEx 4 reference copy. |

Keeping app-specific details out of the plugin is what lets the same plugin work across many
TcEx App projects.

---

## Migrating from the clone/submodule install

Earlier versions of this project were installed by cloning it into the app's `.claude/`
directory (or adding it there as a submodule). That install is no longer supported. To move an
app over:

1. **Save your local files first.** `.claude/settings.local.json` and anything you want to keep
   from `.claude/plans/` live inside the old clone — copy them somewhere outside `.claude/`.
2. **Remove the old `.claude` clone or submodule.**
   - Clone: delete the `.claude/` directory and remove its line (`/.claude/`) from the app's
     `.gitignore`.
   - Submodule: `git submodule deinit -f .claude`, `git rm -f .claude`, then delete
     `.git/modules/.claude` and commit.
3. **Install the plugin** (see [Installing the plugin](#installing-the-plugin)).
4. **Run `/tcex:start`** in the app, restore the files you saved in step 1
   into the new `.claude/`, add the `.gitignore` lines above, and restart the session.

If the app kept **its own** `.claude/settings.json`, the scaffolder does not rewrite it. It
previews a merge of the plugin's settings template and applies it when you choose
"Sync settings" (the previous file is saved as `.claude/settings.json.bak`). Such a file has no
baseline, so the merge is additive, and the template wins where a value differs:

- `"agent"` becomes `tcex:orchestrator` (the old value, `tcex-app-orchestrator`, is reported as
  a conflict);
- missing keys and permission entries are added, including `extraKnownMarketplaces` and
  `enabledPlugins`, so teammates are offered the plugin;
- nothing is removed. **Remove the old `hooks` entries that point at `.claude/hooks/…`
  yourself** — the plugin ships its own hooks, and those scripts no longer exist in the
  project.

Skill, agent, and command names are now namespaced and shorter: `/retro` is `/tcex:retro`,
`/pre-commit-run-all` is `/tcex:pre-commit`, `/tcex-app-configure` is `/tcex:spec-sync`,
`/tcex-app-review` is `/tcex:release-check`, and the `tcex-app-orchestrator` agent is
`tcex:orchestrator`. [Skill and agent names](#skill-and-agent-names) lists every current name.

---

## What's inside the plugin

A short map — see **[REFERENCE.md](REFERENCE.md)** for the full reference. The repository root
is the plugin root.

```
tcex-dot-claude/
├── .claude-plugin/  # plugin.json (the plugin) + marketplace.json (the marketplace)
├── agents/          # Orchestrator + specialist agent definitions
├── skills/          # Runnable, self-contained workflows (config, migration, release, status)
├── hooks/           # hooks.json + guardrails: enforce-venv, guard-deps-dir,
│                    #   protect-generated-config, guard-fixture-secrets, session-start
├── commands/        # Slash commands (/tcex:pre-commit, /tcex:retro)
├── references/      # TcEx 4 framework + CLI facts, coding standards
├── patterns/        # Reusable ThreatConnect API snippets
├── scripts/         # Shared helper imported by the skill scripts
└── templates/       # CLAUDE-default.md and settings.json, copied into your app by the scaffolder
```

---

## Skill and agent names

Claude Code adds the `tcex:` namespace to everything the plugin provides. The names after the
prefix follow four rules:

1. **Never repeat the namespace.** A name does not contain `tcex` or "app" — the prefix already
   says both.
2. **Object first, action second**, so related skills sort together in the `/tcex:`
   autocomplete list (`env-check`, `env-setup`).
3. **A single word only when nothing else could be meant** (`start`, `plan`, `retro`).
4. **Name the thing acted on.** Avoid vague words such as "project", "configure", or "review";
   say what is checked, synced, or built (`spec-sync`, `release-check`, `test-inputs`).

### Skills and commands

| Stage | Name | What it does |
| :---- | :--- | :----------- |
| Start | `/tcex:start` | Startup wizard: scaffolds the project files, then offers the Overview / Project status / Setup menu and asks what to work on |
| Start | `/tcex:help` | Introduces the orchestrator: the requests it handles, its specialists, and the plan-first workflow |
| Environment | `/tcex:project-init` | Creates the app's Claude project files (`CLAUDE.md`, `CLAUDE.local.md`, `.claude/settings.json`, `.claude/settings.local.json`), and previews and syncs settings changes from the plugin's template |
| Environment | `/tcex:env-check` | Reports the app, Python, and TcEx versions, tooling, project settings, local/CI parity (Python version, `deps/` vs the lock, `deps/` platform), and git-branch sync, ending in READY / NOT READY |
| Environment | `/tcex:env-setup` | Bootstraps the environment (`uv`, the `.venv`, the dev toolchain), asking before each install |
| Build | `/tcex:plan` | Creates a plan file (dated directory, frontmatter, body skeleton) |
| Build | `/tcex:spec-sync` | Validates `app_spec.yml` and regenerates the derived config files with `tcex spec-tool` |
| Build | `/tcex:test-inputs` | Builds and validates secret-safe `app_inputs.d` test fixtures for `tcex run` |
| Check | `/tcex:lint-patterns` | Scans the app's Python for TcEx 2/3 leaks and TcEx 4 anti-patterns |
| Check | `/tcex:pre-commit` | Runs the pre-commit suite on all files and plans any manual fixes (command) |
| Check | `/tcex:release-check` | Release-readiness and error-message audit, with a gated remediation plan |
| Upgrade | `/tcex:migrate-to-v4` | Runs the mechanical phase of a TcEx 2/3 → 4 migration |
| Wrap up | `/tcex:retro` | End-of-session review that saves what was learned (command) |

### Agents

| Agent | Role |
| :---- | :--- |
| `tcex:orchestrator` | Entry point and default agent: classifies each request, plans non-trivial work, delegates, and writes the final summary |
| `tcex:architect` | Researches APIs and designs new apps and major enhancements; produces the design document |
| `tcex:spec-specialist` | Owns `app_spec.yml` and the files generated from it |
| `tcex:engineer` | Implements and reviews the Python in `app.py` and `app_inputs.py` |
| `tcex:migrator` | Converts TcEx 2/3 apps and configuration to TcEx 4 |
| `tcex:plan-reviewer` | Adversarial, read-only review of a drafted plan before you see it |
| `tcex:release-reviewer` | Audits release readiness and writes the remediation plan |

New skills, commands, and agents must follow the four rules above; see
[CONTRIBUTING.md](CONTRIBUTING.md#namespacing).

---

## Known limitations

- **Permission prompts.** A plugin cannot grant permissions. The scaffolded
  `.claude/settings.json` allows a few common commands (including the settings sync, as `.venv/bin/python
  …tcex_init.py --sync-settings`; before a `.venv` exists one prompt is expected, and the sync
  still runs only after you answer yes to the offer), and each skill that runs its own
  scripts pre-approves them through `allowed-tools` in its frontmatter, so those scripts run
  without a prompt. When Claude itself invokes a skill that declares `allowed-tools` (for
  example, the wizard invoking `tcex:project-init`), Claude Code asks you to
  approve that skill invocation; a slash command you type does not ask. An agent that runs a
  plugin script directly, outside a skill or in a compound command, may still ask for
  permission; approve the prompt, or add an allow rule to your `.claude/settings.local.json`.
- **Startup wizard.** An agent's `initialPrompt` does not fire for a plugin agent, so the
  plugin's `SessionStart` hook requests the wizard instead. In a TcEx App, at the start of a
  brand-new session (not on resume, clear, compact, or fork), it tells Claude to run the wizard
  unless your first message is already a specific task or question. Because this is a hook
  nudge, the wizard starts when you send your first message, not before. You can always start
  it with `/tcex:start`.
- **First run needs a restart** before the orchestrator is the default agent (see above). A
  settings sync needs one too.
- **Settings merge.** A value you change in `.claude/settings.json` that the plugin manages is
  reported as a conflict and replaced by the template value on the next sync; keep such
  changes in `.claude/settings.local.json`. Entries the plugin removes from its template are
  removed from an app only when the app has a baseline (`.claude/tcex-settings-base.json`).
  List entries are compared as whole strings, so an edited permission rule counts as your own
  entry and the plugin's original is added back beside it.

---

## Requirements

- **[Claude Code](https://claude.com/claude-code) with plugin support.** The plugin was
  validated with Claude Code 2.1.332; the one-step `--marketplace` install needs 2.1.275 or
  later. Older builds may silently ignore features the plugin relies on (plugin skills and
  hooks, the default `agent`).
- **A TcEx 4 Playbook App project (Python)** to work in.
- **`git`** — assumed throughout: the migration workflow's commit-gate and `git diff` reviews,
  the `no-commit-to-branch` guard, and version-vs-`main` release checks all shell out to `git`.
- **A `.env` file** (git-ignored) for credentials — the `tcex:architect` agent reads it to make
  live API calls during design. Never commit real credential values.
- **The TcEx toolchain in a local `.venv`** — the `tcex:env-setup` skill can
  bootstrap `uv`, the `.venv`, and the dev tools for you, gated by your confirmation.

> **Platform:** hooks are `bash` scripts. macOS and Linux work out of the box; native **Windows
> support is not yet available** (use WSL or Git Bash for now) — first-class Windows support is
> a planned follow-up.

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

---

## License

Licensed under the **Apache License, Version 2.0**. See [`LICENSE`](LICENSE) for the full text,
including its own warranty disclaimer and limitation-of-liability terms.
