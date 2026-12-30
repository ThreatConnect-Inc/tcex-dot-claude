---
name: up
description: Bring the app's plugin-managed project files up (first run) or up to date (after a plugin update). Syncs the project-root CLAUDE.md from the plugin's template, creates CLAUDE.local.md, .claude/settings.json (default agent, permissions, env, plugin enablement), and .claude/settings.local.json when missing, and previews a merge of a drifted .claude/settings.json, syncing it only after the user agrees. Also reports (never changes) test-harness drift and test leftovers, which tcex:test-setup fixes. Idempotent; safe every session. Does not update the plugin itself or upgrade TcEx. Then runs tcex:checkup and offers tcex:setup when the app is not ready. This is the one command that gets an app ready. Invoke at session start, after a plugin update, or when tcex:checkup reports settings drift.
allowed-tools: Bash(python3 ${CLAUDE_SKILL_DIR}/*), Bash(.venv/bin/python ${CLAUDE_SKILL_DIR}/*)
---

# TcEx up — project files up, or up to date

The agents, skills, and hooks ship with the `tcex` plugin, which lives outside the app's
project. A plugin cannot provide project memory, the default agent, permissions, `env`, or
`claudeMdExcludes`, so this skill scaffolds those **into the app's own project**. It is
idempotent and safe to run silently every session.

Two of the files are **owned by the plugin** and follow its templates:

- The project-root `CLAUDE.md` is kept **in sync with** `templates/CLAUDE-default.md` (created
  when missing, refreshed when it has drifted, left as-is when identical). App-specific content
  lives in `CLAUDE.local.md` — never overwritten — so the refresh is safe.
- `.claude/settings.json` is created from `templates/settings.json` when missing. After that the
  plugin still owns it: developers put their own settings in `.claude/settings.local.json`,
  which Claude Code layers on top. Because a developer may have edited `settings.json` anyway,
  a template change is **merged** in, never copied over, and only after the user agrees
  (see [Settings drift](#settings-drift-preview-then-sync)).

`CLAUDE.local.md` and `.claude/settings.local.json` are **create-if-missing** and never
overwritten.

## The `scaffolded` signal (stateless first-run hint)

The script reports `scaffolded` (bool): **true** when it created at least one file this run
(a fresh project), **false** when everything already existed (a returning project). This is
computed from file presence each run — there is **no persistent marker**. The orchestrator
uses it only to decide whether to announce what was just scaffolded.

## Step 1 — Run the init script

This is a stdlib-only bootstrap script that can run before a `.venv` exists. Launch it from
the app's project root. Try the `.venv/bin/python` form first, without a separate existence
check (any check is another command, and a compound one would break the allow-rule match):

- **It runs:** the environment exists; carry on.
- **It fails because `.venv/bin/python` does not exist** (first run, no environment yet): run
  the same script with the system `python3`.

The script is stdlib-only, so it works under either. The `enforce-venv` hook blocks `python3`
once a `.venv` exists, with a message that says how to retry.

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_init.py    # when .venv/bin/python exists
python3 ${CLAUDE_SKILL_DIR}/tcex_init.py             # first run, no .venv yet
```

Run exactly one of those, exactly as written, with no pipes or chains.

It performs these actions, reporting each as `created`, `updated`, `exists`, `drift`, or
`skipped`:

| Item | Action |
| :--- | :----- |
| `CLAUDE.md` (project root) | sync to the plugin's `templates/CLAUDE-default.md`: copy when missing (`created`), refresh when drifted (`updated`), leave as-is when identical (`exists`); skipped with a warning if the template is absent |
| `CLAUDE.local.md` (project root) | create an empty file when missing |
| `.claude/` | create the directory when missing (listed only when this run created it) |
| `.claude/settings.json` | copy from the plugin's `templates/settings.json` when missing (`created`), and record that template as the baseline, `.claude/tcex-settings-base.json`; when it exists and a merge of the template would change nothing, `exists`; when a merge would change it, `drift` — **reported, not changed**; with `--sync-settings`, merged and `updated` |
| `.claude/settings.local.json` | create with `{}` when missing |
| `.gitignore` | copy from the plugin's `templates/app/` when missing; when it differs, `drift` — **reported, not changed**; with `--sync-templates`, merged: the app's own entries are kept under *Custom Exclusion* |
| `pyproject.toml` | copy from the plugin's `templates/app/` when missing; when it differs, `drift` — **reported, not changed**; with `--sync-templates`, replaced |
| `.gitlab-ci.yml` | only when the installed plugin packages one, which is then the source of truth: copy when missing; when it differs, `drift` — **reported, not changed**; with `--sync-templates`, replaced |
| `.pre-commit-config.yaml` | copy from the plugin's `templates/app/` when missing (`created`); when it differs, `drift` — **reported, not changed**; with `--sync-templates`, replaced (`updated`) |
| `tests/_tcex.py` and test leftovers | **reported only**: `drift` when the app's harness differs from the plugin's, `leftover` rows for `deps_tests/`, `tests/requirements.*`, tcex-app-testing files with no profiles, and placeholder tests. This skill never changes `tests/`; `tcex:test-setup` does |

Options: `--app-dir PATH` (default cwd), `--json` (machine-readable), `--sync-settings` (apply
the previewed settings merge; without it the script only previews).

`--json` fields: `scaffolded`, `settings_created`, `orchestrator_default`, `settings_drift`,
`settings_changes`, `settings_conflicts`, `settings_baseline`, `settings_synced`,
`settings_baseline_written`, `settings_backup`, `settings_error`, `settings_template`,
`template_drift`, `template_diffs`,
`harness` (`missing` / `current` / `drift` / `legacy` / `no-template`), `harness_app_version`,
`harness_plugin_version`, `test_leftovers` (`{path, reason}`), `test_setup_needed` (harness
drift or leftovers), `gitignore_missing`, `gitignore_synced`, `plans_tracked`, `warnings`,
`results`, plus `app_dir`, `plugin_root`, and `plugin_version` (the version **running**; say it in
the closing line).

### What `.claude/settings.json` carries

The template sets what the plugin itself cannot: the default agent
(`"agent": "tcex:orchestrator"`), `env.PYTHONPATH`, the permission allow/deny lists,
`claudeMdExcludes` for vendored `deps/` memory, and `extraKnownMarketplaces` +
`enabledPlugins` so teammates who trust the project folder are offered the `tcex` plugin.
Commit it, together with `.claude/tcex-settings-base.json`. The plugin keeps managing it, so
personal or app-specific settings belong in `.claude/settings.local.json`.

- **`settings_created=true`** — the file was written this run. Claude Code reads the default
  agent at session start, so the orchestrator becomes the default agent only **after the
  session is restarted**.
- **`orchestrator_default=false`** (with an entry in `warnings`) — the file already existed
  and does not set `"agent": "tcex:orchestrator"`, so the orchestrator is **not**
  the default agent in this project. A plain run does not change the file; the mismatch shows
  up as settings drift, and a sync restores the agent.

### Settings drift (preview, then sync)

`settings_drift=true` means the app's `.claude/settings.json` differs from what merging the
plugin's current template would give — usually because a plugin update changed the template.
A plain run is the **preview**: it lists the changes and writes nothing.

The merge compares three things: the **baseline** (`.claude/tcex-settings-base.json`, the
template the plugin last applied), the project's current file, and the new template.

| Kind | Meaning |
| :--- | :------ |
| `add` | The template has a key or list entry the project lacks; it is added. Lists such as `permissions.allow` and `permissions.deny` are treated as sets, and new entries are appended. |
| `update` | The template changed a value the project had not touched; the new value is taken. |
| `remove` | The template dropped a key or list entry that the plugin had put there, and the project had not changed it; it is removed. |
| `conflict` | The project changed a value the plugin manages (for example `agent`). **The template value wins**, because the plugin owns this file. The developer's value is not lost silently: it is reported, and the previous file is kept as `.claude/settings.json.bak`. |
| `kept` | The template dropped a key, but the project had changed it; it stays and is no longer managed. Informational — it is not drift on its own. |

Keys and list entries that only the project has (a developer's own allow rule, an extra
top-level key) are **always kept and never reported**. A plugin-managed key or entry that the
project deleted is added back (an `add` with a "restored" note).

**`settings_baseline`** is `present`, `missing`, or `invalid`. Without a usable baseline (an
app scaffolded before this feature, or a deleted file) the merge is **additive only**: missing
keys and entries are added, differing values are conflicts, and **nothing is removed**, because
entries the template dropped cannot be told apart from the developer's own. The script says so.
A sync writes the baseline, so the next merge is three-way.

`--sync-settings` applies the merge: it saves the previous file as `.claude/settings.json.bak`
(overwriting an older one), writes the merged `settings.json` (existing key order kept, new
keys appended), and rewrites the baseline. It is idempotent — the next run reports no drift —
and it never sets `scaffolded`. A `settings.json` that is not valid JSON is **never modified**;
it is reported in `settings_error` and `warnings`.

## Step 2 — Relay what happened

This skill only scaffolds the project **files** listed above — it does **not** set up the
environment (`.venv`, `uv`, tooling). Do not describe the project as "initialized" in a way
that implies the environment is ready; that is reported separately by the
`tcex:checkup` skill.

- **`scaffolded=false`** — nothing was created; stay quiet (this runs silently up front)
  unless a `CLAUDE.md` was `updated` (refreshed from the template) — mention that, since the
  project-root memory just changed.
- **`scaffolded=true`** — tell the user which scaffold files were created. For a freshly
  created `CLAUDE.local.md`, note that it is intentionally empty, is committed and shared with the team,
  and is filled by `tcex:retro` or by hand with this app's identity and conventions.
- **`settings_created=true`** — tell the user that `.claude/settings.json` was created and
  that they need to **restart the session** for `tcex:orchestrator` to become the
  default agent.
- **Any `warnings`** — always relay them, even when `scaffolded=false`. The
  orchestrator-not-default warning normally comes with settings drift; handle it through
  Step 3. If `settings_error` is set, tell the user the file is not valid JSON and was left
  alone; do not try to sync.
- **`settings_baseline` is `missing` or `invalid` with `settings_drift=false`** — stay quiet;
  the baseline is written by the next sync.

## Step 3 — Settings drift: show it, ask, then sync

Only when the script reports `settings_drift=true`:

1. **Show the changes**, taken from `settings_changes`, in plain words and **conflicts
   first**. For each conflict say what the project has now, what it will become, and that the
   user's own value can be kept by putting it in `.claude/settings.local.json`. Then list the
   updates, additions, and removals (group long permission lists; do not hide any conflict).
   If `settings_baseline` is not `present`, say that this is an additive merge and that
   removals cannot be detected until a baseline exists.
2. **Ask before changing anything.** Use `AskUserQuestion` with two options, in this order:
   **Sync settings (Recommended)** — apply these changes; the previous file is saved as
   `.claude/settings.json.bak` — and **Not now** — leave `.claude/settings.json` as it is; the
   drift is reported again next session. In a sub-agent, which cannot call `AskUserQuestion`,
   fall back to a numbered text prompt with the same two options and wait for the reply.
3. **Only on an explicit yes**, run the script again with the flag:

   ```bash
   .venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_init.py --sync-settings
   ```

   (Use `python3` in place of `.venv/bin/python` only when no `.venv` exists yet.)

   Run it **exactly as written** — no pipes (`| tail`), redirects, `;` / `&&` chains, or extra
   wrappers. This skill's `allowed-tools` rule matches the bare script command only, so any
   addition turns it into a permission prompt (and in a session that cannot answer prompts, an
   automatic denial). The same applies to the first, preview run: `.venv/bin/python
   ${CLAUDE_SKILL_DIR}/tcex_init.py --json` (or `python3 ...` before a `.venv` exists), with
   nothing after it.

4. Confirm what was synced (`settings_synced=true`), mention `.claude/settings.json.bak`, and
   tell the user to **restart the session** for the settings to take effect. Suggest
   committing `.claude/settings.json` and `.claude/tcex-settings-base.json` together.

**Never run `--sync-settings` without an explicit yes** in this conversation, and never edit
`.claude/settings.json` by hand to "apply" the drift. On "Not now", change nothing and carry on.

### Template drift: show it, ask, then replace

`template_drift` lists packaged files that differ from what the plugin would write. Show the
changes from `template_diffs`, then ask about each file.

- **`.gitignore` is merged:** the app's own entries are kept under *Custom Exclusion*, and
  entries of the older template are dropped (`.claude` most of all, which hid the committed
  settings and scripts). After a merge, mention files that `git status` now shows as new.
- **`.gitlab-ci.yml` is replaced**, because the plugin's copy is the source of truth. Recommend
  replacing it, above all when the app's file includes CI templates from a project the plugin's
  file no longer uses (an older CI server or group). Name any job, variable, or stage of the
  app's own that would be lost.
- **`pyproject.toml` is replaced**, dropping the settings of tools the app no longer uses
  (black, isort, pylint, pydocstyle, pyright, codespell). Recommend replacing it. Name anything
  of the app's own that would be lost: a `[project]` or `[dependency-groups]` table, extra
  `addopts`, markers, or ruff ignores.
- **`.pre-commit-config.yaml` is replaced:** point out anything of the app's own that would be
  **lost** (an extra hook, an `exclude`, a newer `rev`); recommend keeping it when there is some.

Only on a yes, run exactly
`.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_init.py --sync-templates <file> ...` (or
`python3 ...` before a `.venv` exists), naming the files agreed to. The previous file is saved
under `.claude/cache/templates/`.

## Step 4 — Tests: point to `tcex:test-setup`

Only when `test_setup_needed=true` — the app's `tests/_tcex.py` is older than the plugin's
(`harness_app_version` → `harness_plugin_version`, usually after a plugin update), or test
leftovers were found. Say so in one or two lines (the versions, or the leftover paths) and
offer the `tcex:test-setup` skill, which previews and then makes those changes with the user's
yes. Do not change anything under `tests/` from this skill.

`harness=legacy` (a tcex-app-testing suite, no harness yet) is not drift: stay quiet at session
start; it is the `tcex:tester` / `tcex:test-migrate` workflow when the user wants it.

## Step 5 — `.gitignore`: show it, ask, then add

`gitignore_missing` lists the plugin's working-file entries the app's own `.gitignore` does not
ignore (`.claude/plans/`, `.claude/cache/`, `.claude/settings.local.json`,
`.claude/settings.json.bak`, and `commit-message.txt`, which
`tcex:commit-message` writes; a developer's global excludes file does not
count — it does not travel with the repo). Plans are working notes: what matters ends up in the
Jira ticket and the commit message, so they are never committed.

When it is non-empty, say which entries are missing and ask: **Add them to .gitignore
(Recommended)** / **Not now**. Only on a yes, run exactly
`.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_init.py --sync-gitignore` (or `python3 ...` before a
`.venv` exists); it appends them under a `# tcex plugin` comment and changes nothing else.

`plans_tracked` lists plan files already committed. Tell the user, and suggest (do not run)
`git rm -r --cached .claude/plans` — it untracks them and keeps them on disk; they commit that.

## Step 6 — Check readiness, then offer setup

`up` is about the plugin's files in the app; `tcex:setup` is about the tools on the machine.
Finish by checking whether the app is ready to work in:

1. Invoke the `tcex:checkup` skill. **Skip this step** when `tcex:checkup` is what sent you
   here (to fix the project settings), so the two skills do not loop.
2. Follow that skill's own instructions for the verdict: on `RESULT: NOT READY` it offers the
   gated next actions, with `tcex:setup` first. Never install anything without the user's
   selection.
3. Close in a line or two: what `up` changed, and, when `settings_created` or
   `settings_synced` is true, that the session must be restarted (`/exit`, then `claude`).
   With nothing left to fix, ask what the user would like to work on.

When the user's message was a specific task and `up` was only needed along the way, skip the
closing question and carry on with the task.

## What this skill does NOT do

- Does not overwrite or edit an existing `CLAUDE.local.md` or `.claude/settings.local.json`
  (and refreshes `CLAUDE.md` only from the plugin's template, never editing it in place).
- Does not change an existing `.claude/settings.json` without the user's explicit yes, and
  never replaces it wholesale: a sync is a merge that keeps the developer's own entries.
- Does not create, change, or delete anything under `tests/` (that is `tcex:test-setup`).
- Does not install or update the `tcex` plugin — Claude Code manages that.
- Does not install tools or create a virtualenv itself — that is the `tcex:setup`
  skill, which Step 6 only offers.
