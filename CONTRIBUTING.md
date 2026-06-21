# Contributing to tcex-dot-claude

Guidance for working **on this template** (humans and Claude Code alike). It is committed and
ships inside the deployed `.claude/` payload as `.claude/CONTRIBUTING.md`, alongside `README.md`
and `REFERENCE.md` — it is *not* guidance for building a TcEx App. It is pulled into a consumer's
session indirectly: the committed `.claude/CLAUDE.md` shim (deployed two levels deep) `@`-imports
it, and Claude *does* auto-load that shim downstream. To keep these authoring notes out of a
consumer's context, the deployed `settings.json` excludes both the shim and this file via
`claudeMdExcludes` (see "Local vs. committed config" below). This repo's own git-ignored
`CLAUDE.md` imports this file (`@CONTRIBUTING.md`) so local Claude sessions pick it up.

## What this repository is

This is **tcex-dot-claude** — a Claude Code *configuration template* for ThreatConnect TcEx 4
Playbook App projects. It is **not** a TcEx App and contains no `app.py`/`app_spec.yml`. You are
working on the **authoring side** of the template that gets deployed into other projects.

The single most important fact for orienting here:

> **This repository's root *is* the deployed `.claude/` payload.** A consumer installs the
> template by cloning this repo straight into a `.claude/` directory at the root of their TcEx App
> (`git clone … .claude`). So a file that lives at `agents/foo.md` here appears as
> `.claude/agents/foo.md` after deployment.

Because of this, **agent/skill/reference prose and Bash examples are written in the *deployed*
layout** — they say `.claude/skills/...`, `.claude/hooks/...`, `CLAUDE.md` at "project root", etc.
That is correct for the consumer and intentional; do not "fix" those paths to be relative to this
repo. When editing docs, keep writing paths as the consumer will see them (`.claude/...`).

`README.md` (install/update/disclaimer) and `REFERENCE.md` (full agent/skill/command/plan
reference) are the authoritative descriptions of the deployed product — read them before changing
behavior. `CLAUDE-default.md` is the **seed** copied to a consumer's project-root `CLAUDE.md` on
first run; it is template content, not guidance for this repo.

## No build / test / lint here

There is no `pyproject.toml`, `.pre-commit-config.yaml`, or test suite in this repo — those belong
to the *consumer* app, not the template. The pre-commit suite, `tcex spec-tool`, and `.venv`
referenced throughout the docs all run inside a deployed TcEx App, not here.

You validate changes by **running the skill scripts against a real or sample TcEx App** via their
`--app-dir` flag, e.g.:

```bash
python3 skills/tcex-app-configuration/tcex_validate.py --app-dir /path/to/an/app
python3 skills/tcex-app-release-check/tcex_release_check.py --json --app-dir /path/to/an/app
```

The deployed invocation prefixes these with `.venv/bin/python .claude/` — that path only exists in
a consumer project.

## Skill-script architecture (the parts that bite)

Every runnable script lives under `skills/<skill>/` and shares one helper, `scripts/skill_io.py`:

- **Shared helper resolution.** Scripts add the helper dir to `sys.path` with
  `Path(__file__).resolve().parents[2] / 'scripts'`. `parents[2]` assumes the *deployed* depth
  `.claude/skills/<skill>/<script>.py` → `.claude/`. This works here too because this repo root ==
  `.claude/`. If you move a script to a different nesting depth, fix the `parents[N]`.
- **`scripts/skill_io.py` is a library, not a command** (no `__main__`). It looks "unused" to a
  casual search — **do not delete it.** `scripts/README.md` lists every consumer; update that table
  when you add or move a script.
- **Two-audience output.** Scripts expose `--output auto|human|json|plain` via `skill_io.Reporter`.
  In `json` mode, progress goes to stderr and stdout stays a single parseable JSON object. Honor
  this when adding scripts — agents parse stdout.
- **stdlib-only bootstrap scripts.** `skills/tcex-project-scaffold/tcex_init.py` and
  `skills/tcex-project-status/tcex_briefing.py` run with a bare `python3` *before* a `.venv`
  exists. They — and `skill_io.py` — must import **standard library only** (`rich` is imported
  lazily with a plain fallback; `typer` is never imported in `skill_io`). Don't add third-party
  imports at module load to any of these three.
- **Mutating migration scripts preview by default**; they change files only with `--apply`. Keep
  that contract for any new mutating script.

## Architecture in brief

Requests in a deployed project enter through the **`tcex-orchestrator`** agent (set as the default
`agent` in `settings.json`), which plans non-trivial work, has `tcex-plan-reviewer` adversarially
review the plan, then delegates to specialists (`tcex-solution-architect`,
`tcex-configuration-specialist`, `tcex-migration-specialist`, `tcex-playbook-app-engineer`,
`release-review-specialist`). See `REFERENCE.md` for the full routing table and per-agent detail —
don't duplicate it; treat `REFERENCE.md` as the source of truth and keep it in sync when behavior
changes.

Directory roles (deployed names):

| Dir | What it holds | Editing notes |
| :-- | :------------ | :------------ |
| `agents/` | Orchestrator + specialist definitions | Behavioral **rules** live here, not in `references/` |
| `skills/` | Self-contained workflows; `SKILL.md` + runnable scripts | Config/schema reference is co-located in `tcex-app-configuration/`, not `references/` |
| `hooks/` | `bash` guardrails wired in `settings.json` | `enforce-venv.sh`, `protect-generated-config.sh`, `session-start.sh` |
| `references/` | Read-only **facts** (CLI flags, framework API, type maps) | Facts only — no behavioral rules |
| `commands/` | Slash commands (`/pre-commit-run-all`, `/retro`) — instruction-only | |
| `scripts/` | Shared runtime helper (`skill_io.py`) | Do not delete; see above |
| `patterns/` | Reusable agent patterns | |
| `plans/` | Git-ignored working notes (`plans/*` ignored except `.gitkeep`) | |

**Rules vs. facts is a hard line:** behavioral instructions belong in `agents/`; CLI/framework
facts belong in `references/`; `app_spec.yml` schema material belongs in
`skills/tcex-app-configuration/`.

## Authoring conventions

- **`$CLAUDE_PROJECT_DIR` is reliable only inside hooks** (it is empty in normal Bash tool calls).
  Hooks in `settings.json` reference `$CLAUDE_PROJECT_DIR/.claude/hooks/...`; everywhere else use
  paths relative to the project root.
- **Hooks are bash + git** (macOS/Linux; no native Windows). Keep them POSIX-bash portable.
- **Shared vs. local discipline** is what makes the template portable: everything tracked here is
  *shared* and must not bake in any single app's identity, credentials, or naming. App-specific
  details live in the consumer's `CLAUDE.local.md` / `settings.local.json`, never in template files.
- When asking the user to choose, prefer `AskUserQuestion` (recommended option first, marked
  `(Recommended)`); fall back to a numbered text menu in sub-agents, which cannot call it.
- Keep `README.md`, `REFERENCE.md`, `CLAUDE-default.md`, and `scripts/README.md` consistent with
  behavior changes — they are part of the deliverable, and drift between them is a real defect.

## Cross-repo sync

This is one of five sibling `tcex-packages` projects that share `.claude` config. The
`tcex-claude-sync` skill propagates useful `.claude`/`CLAUDE.md` changes between them (dry-run →
confirm, staged, never committed). Use it when a change here should land in the siblings.

## Local vs. committed config

Most of the local `.claude/` working dir is git-ignored (`settings.local.json`, `agent-memory/`,
…), and the **repo-root `CLAUDE.md` is git-ignored** too — committed, it would deploy to
`<app>/.claude/CLAUDE.md` (a recognized memory path) and inject these authoring notes into a
consumer's app session.

The one committed exception is **`.claude/CLAUDE.md`**, allowed through by a `!.claude/CLAUDE.md`
negation in `.gitignore`. It is a thin shim that imports this guide (`@../CONTRIBUTING.md`) so a
teammate cloning *this* repo gets the guidance auto-loaded. **It is NOT inert downstream** (a prior
assumption, now disproven): the template installs at `<app>/.claude/`, so the shim lands two levels
deep at `<app>/.claude/.claude/CLAUDE.md`, and Claude *does* auto-load it there — pulling in
`.claude/CONTRIBUTING.md` via the import. We confirmed this in a deployed app (`Loaded
.claude/.claude/CLAUDE.md` / `Loaded .claude/CONTRIBUTING.md` at session start). So the shim must be
suppressed downstream — see `claudeMdExcludes` below.

**Don't try to "clean up" that nesting from the scaffolder.** `tcex-project-scaffold` is
create-if-missing only; `.claude/` is a tracked clone/submodule, so deleting the file dirties the
tree and breaks `git pull --ff-only`, and a pull would restore it anyway. Leave the file in place
and rely on `claudeMdExcludes` to keep it out of a consumer's context.

`claudeMdExcludes` in the committed `settings.json` shields consumers from memory that must not load
in their app session: vendored `deps/`/`deps_tests/` `CLAUDE.md` files **and** this template's own
dev memory — `**/.claude/.claude/CLAUDE.md` (the shim) plus `**/.claude/CONTRIBUTING.md` (its import
target). Patterns are matched against absolute paths, so the `**/` prefix is required. That
committed `settings.json` is only active *downstream* — it deploys to `<app>/.claude/settings.json`,
which Claude reads as the consumer's project settings; a maintainer working in *this* repo uses the
local (git-ignored) `.claude/settings.json` instead, so the shim still auto-loads here as intended.
And don't rename `CONTRIBUTING.md` to `CLAUDE.md` — the magic name is exactly what we're avoiding.
