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
- **hooks** that enforce project guardrails (require the `.venv`, block hand-edits of generated
  config files, keep literal secrets out of `app_inputs.d` fixtures);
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
| `.claude/settings.json` | the plugin's `templates/settings.json` | Shared project settings: default agent, `PYTHONPATH`, permissions, `claudeMdExcludes`, and the marketplace + plugin enablement. Created **only when missing** — an existing file is never overwritten or merged. |
| `.claude/settings.local.json` | `{}` | **Your** local Claude Code settings/permissions. Never overwritten. |

The scaffolder is idempotent, so it is safe to re-run every session. If your app already had a
`.claude/settings.json`, the scaffolder leaves it alone and warns when it does not set
`"agent": "tcex:orchestrator"`.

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

An update replaces the plugin's own files only. Everything in your app — `CLAUDE.local.md`,
`.claude/settings.json`, `.claude/settings.local.json`, `.claude/plans/`, `.claude/cache/` — is
untouched. The project-root `CLAUDE.md` is re-synced from the new template the next time the
scaffolder runs.

Never edit the installed plugin's files: Claude Code keeps them in a cache that the next update
overwrites. `/tcex:retro` writes session learnings to the project (`CLAUDE.md`,
`CLAUDE.local.md`) and drafts anything that belongs in the plugin as an upstream proposal for
this repository.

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
| **`.claude/settings.json`** | Shared project settings. A plugin cannot ship a default agent, `env`, or permissions, so they live here. Edit it freely once it exists. |
| **`.claude/settings.local.json`** | Machine/developer-specific Claude Code settings: extra allowed shell commands, MCP server connections, local permission grants, output-style preferences. |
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

If the app kept **its own** `.claude/settings.json`, the scaffolder will not touch it. Edit it
yourself:

- set `"agent": "tcex:orchestrator"` (the old value was `tcex-app-orchestrator`);
- remove the old `hooks` entries that point at `.claude/hooks/…` — the plugin ships its own
  hooks, and those scripts no longer exist in the project;
- optionally copy `extraKnownMarketplaces` and `enabledPlugins` from the plugin's
  `templates/settings.json` so teammates are offered the plugin.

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
├── hooks/           # hooks.json + guardrails: enforce-venv, protect-generated-config,
│                    #   guard-fixture-secrets, session-start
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
| Environment | `/tcex:project-init` | Creates the app's Claude project files (`CLAUDE.md`, `CLAUDE.local.md`, `.claude/settings.json`, `.claude/settings.local.json`) |
| Environment | `/tcex:env-check` | Reports the app, Python, and TcEx versions, tooling, project settings, and git-branch sync, ending in READY / NOT READY |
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
  `.claude/settings.json` allows a few common commands, and each skill that runs its own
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
- **First run needs a restart** before the orchestrator is the default agent (see above).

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
