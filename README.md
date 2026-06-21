# tcex-dot-claude — a Claude Code starter kit for TcEx Apps

A drop-in **Claude Code configuration template** for [ThreatConnect TcEx](https://github.com/ThreatConnect-Inc/tcex)
Playbook App projects. You clone this repository straight into a `.claude/` directory at the root
of an existing TcEx App repo, and Claude Code gains a ready-made multi-agent workflow tuned for
TcEx 4 development — an orchestrator, specialist agents, skills, hooks, slash commands, and
reference docs — without you having to wire any of it up yourself.

> For the full agent/skill/command/plan reference, see **[REFERENCE.md](REFERENCE.md)**.

**Scope:** the initial target is **TcEx 4 Playbook Apps**. Support for other app types
(Organization, Service/Trigger, Feed) may be added later, but is not a current guarantee.

> ⚠️ **This is an example/reference project, not a product.** See [Disclaimer](#disclaimer)
> below. It is provided to demonstrate one way to structure a Claude Code setup for TcEx work.
> Do not assume it produces production-ready apps, and use it entirely at your own risk.

---

## What this project is

This repository is **not** a TcEx App itself. It is the **configuration layer** you graft onto
a TcEx App project so that Claude Code behaves like an experienced TcEx development team:

- a single **orchestrator** agent that classifies every request, plans non-trivial work, and
  routes to the right specialist;
- **specialist agents** for solution architecture, configuration (`app_spec.yml`), TcEx 2/3 → 4
  migration, Python implementation, plan review, and release readiness;
- **skills** that package runnable scripts (config validation, migration driver, release
  checks, project status/setup) so the workflow is self-contained;
- **hooks** that enforce project guardrails (require the `.venv`, block hand-edits of generated
  config files);
- **reference docs** capturing TcEx 4 framework facts, the `tcex` CLI, and coding standards.

### Goals it intends to solve

| Goal | How the template addresses it |
| :--- | :---------------------------- |
| Keep `app_spec.yml` the single source of truth | Generated files (`install.json`, `layout.json`, `tcex.json`, `job.json`, `README.md`) are produced by `tcex spec-tool`; a hook blocks hand-edits |
| Make non-trivial changes deliberate | The orchestrator writes an approval-gated plan before any multi-file or config change |
| Lower the barrier to TcEx 4 patterns | Specialists work exclusively in TcEx 4 idioms (Pydantic input models, the `self.in_` cast pattern, output accumulation + `write_output()`) |
| De-risk migrations | A commit-gated, two-phase migration workflow with `git diff` review at each step |
| Standardize release quality | A mechanical + judgment release-readiness audit before a version is cut |

---

## Installing it into your TcEx App project

This repository **is** the payload that belongs in `.claude/`. You install it by cloning the repo
directly into a `.claude/` directory at the **root of your existing TcEx App project**, then
choosing how your project should track it. Run the commands below from your app's project root,
and pick **one** of the two models.

### Model A — git-ignored clone (simplest)

Each developer clones the template themselves; it is **not** committed to your project repo.

```bash
git clone https://github.com/ThreatConnect-Inc/tcex-dot-claude .claude
printf '%s\n' '/.claude/' >> .gitignore   # keep the template out of your project's history
claude                                     # launch Claude Code
```

Update later with a plain pull:

```bash
git -C .claude pull --ff-only
```

### Model B — git submodule (team-shared, version-pinned)

The template is referenced as a submodule, so the exact version is committed with your project and
teammates get the same one.

```bash
git submodule add https://github.com/ThreatConnect-Inc/tcex-dot-claude .claude
git commit -m "Add tcex-dot-claude as .claude submodule"
claude
```

Teammates initialize it after cloning your project:

```bash
git submodule update --init
```

Update to the latest template and record the new pointer:

```bash
git -C .claude pull --ff-only        # or: git submodule update --remote .claude
git commit -am "Update .claude template"
```

> **Alternative — vendored snapshot (no nested git):** if you want `.claude/` committed into your
> own repo with no submodule and no nested `.git`, drop in a snapshot with a tarball instead:
> ```bash
> mkdir .claude
> curl -L https://github.com/ThreatConnect-Inc/tcex-dot-claude/archive/refs/heads/main.tar.gz \
>   | tar -xz --strip-components=1 -C .claude
> ```
> A snapshot has no `git pull` update path — re-run the tarball to update.

> **`--ff-only`** keeps updates safe: if you have edited a *shared* file (e.g. an agent) the pull
> stops instead of silently merging, so you can resolve it deliberately.

### What happens on first launch

When you launch `claude`, the default agent is the **orchestrator** (set by
`.claude/settings.json` → `"agent": "tcex-orchestrator"`). That agent's **`initialPrompt`**
automatically invokes the **`tcex-session-start`** skill, which runs the startup wizard: it
silently scaffolds the per-project files, then offers an Overview / Briefing / Setup menu before
asking what you want to work on. You don't have to type anything to kick it off.

On first run, the wizard's **scaffolder** (`tcex-project-scaffold`) creates anything missing
without overwriting existing files:

| File | Created from | Purpose |
| :--- | :----------- | :------ |
| `CLAUDE.md` (project root) | `.claude/CLAUDE-default.md` | Shared, committed project guidance for Claude |
| `CLAUDE.local.md` (project root) | empty | **Your** local, per-project notes (see below) |
| `.claude/settings.local.json` | `{}` | **Your** local Claude Code settings/permissions (see below) |

The scaffolder is idempotent and **never** overwrites an existing file, so it is safe to re-run
every session.

> **Note:** `.claude/settings.json` is the checked-in template (shared agent, env, hooks, base
> permissions). It is never modified by the scaffolder — your local overrides go in
> `settings.local.json`.

---

## Updating the template

Because `.claude/` is just a git clone (or submodule) of this repo, updating is a normal `git
pull` — there is no custom tooling to run:

```bash
git -C .claude pull --ff-only
```

For **Model B (submodule)**, commit the bumped pointer afterward (`git commit -am "Update .claude
template"`). Your **local** files are never touched by a pull: `settings.local.json`, `plans/`,
`agent-memory/`, `cache/`, `.env`, and the `.initialized` marker are all git-ignored by the
template, so they live as untracked files inside the clone and survive every update. If you have
edited a *shared* tracked file, `--ff-only` stops the pull so you can reconcile it deliberately
rather than absorbing a surprise merge.

---

## Shared vs. local: where things go

The template draws a hard line between **shared, committed** configuration and **local,
per-machine/per-developer** configuration. Respect it and the template stays portable.

### Shared (committed — part of the template)

- `.claude/agents/`, `.claude/skills/`, `.claude/hooks/`, `.claude/commands/`, `.claude/references/`
- `.claude/settings.json` — base settings: the default agent, env vars, hooks, base permissions
- `CLAUDE.md` — project guidance every contributor and every Claude session should see

### Local (NOT committed — yours)

| Goes in… | Put here… |
| :------- | :-------- |
| **`CLAUDE.local.md`** (project root) | This app's identity and conventions — what the app does, its API/credentials, naming quirks, anything specific to *this* project that should not ship with the template. Starts empty; fill it in. |
| **`.claude/settings.local.json`** | Machine/developer-specific Claude Code settings: extra allowed shell commands, MCP server connections, local permission grants, output-style preferences. |

`.claude/settings.local.json` is git-ignored by the template (`.claude/.gitignore`).
`CLAUDE.local.md` lives at your project root and is scaffolded **empty** as a placeholder —
nothing in the template can git-ignore a root-level file in *your* repo, so it is **your
responsibility** to keep it untracked. Add it to your project's root `.gitignore`:

```bash
echo 'CLAUDE.local.md' >> .gitignore
```

Keeping local details out of the shared files is what lets the same `.claude/` template work
across many TcEx App projects.

---

## What's inside `.claude/`

A short map — see **[REFERENCE.md](REFERENCE.md)** for the full reference.

```
.claude/
├── agents/        # Orchestrator + specialist agent definitions
├── skills/        # Runnable, self-contained workflows (config, migration, release, status)
├── hooks/         # Guardrails: enforce-venv, protect-generated-config, session-start
├── commands/      # Slash commands (/pre-commit-run-all, /retro)
├── references/    # TcEx 4 framework + CLI facts, coding standards
├── CLAUDE-default.md   # Seed for the project-root CLAUDE.md
├── settings.json       # Shared base settings (committed)
└── settings.local.json # Your local settings (NOT committed)
```

---

## Requirements

- **[Claude Code](https://claude.com/claude-code) ≥ 2.1.185** — the version this template is
  developed and validated against. Older builds may silently ignore newer features the template
  relies on (the default `agent`, agent `initialPrompt`, `SessionStart` hooks, skills).
- **A TcEx 4 Playbook App project (Python)** as the host repository.
- **`git`** — assumed throughout: the migration workflow's commit-gate and `git diff` reviews,
  the `no-commit-to-branch` guard, and version-vs-`main` release checks all shell out to `git`.
- **A `.env` file** (git-ignored) for credentials — the solution-architect agent reads it to make
  live API calls during design. Never commit real credential values.
- **The TcEx toolchain in a local `.venv`** — the `tcex-project-setup` skill can bootstrap `uv`,
  the `.venv`, and the dev tools for you, gated by your confirmation.

> **Platform:** hooks are `bash` scripts and the install/update steps use `git` (and `curl`/`tar`
> for the optional snapshot). macOS and Linux work out of the box; native **Windows support is not
> yet available** (use WSL or Git Bash for now) — first-class Windows support is a planned
> follow-up.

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
  anything produced with this template before relying on it.

This project is **not affiliated with or endorsed by ThreatConnect** (or Anthropic). "TcEx" and
"ThreatConnect" are the property of their respective owners. AI agents can and do make mistakes —
always review generated code and configuration yourself.

---

## License

Licensed under the **Apache License, Version 2.0**. See [`LICENSE`](LICENSE) for the full text,
including its own warranty disclaimer and limitation-of-liability terms.
