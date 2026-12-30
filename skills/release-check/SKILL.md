---
name: release-check
description: Review a TcEx app's release readiness and error-message quality. Deterministic facts come from two scripts (tcex_check_release.py — pre-commit, schema, version hygiene, exception/exit inventory; tcex_check_self_serve.py — caught-exception self-serviceability inventory); the model applies every judgment (rate exit-message actionability, classify user-addressability, recommend messages, work the app_spec.yml checklist) and writes a gated remediation plan before any edit. Two modes — a full pre-release review, and a standalone error-message self-serviceability audit (also folded into every release review). Invoke when the user asks whether the app is ready to release, wants a quality audit, or wants to fix unhelpful error messages.
allowed-tools:
  - Bash(.venv/bin/python ${CLAUDE_SKILL_DIR}/*)
  - Bash(.venv/bin/python ${CLAUDE_PLUGIN_ROOT}/skills/plan/*)
---

# TcEx App Review

Review a TcEx Playbook App for **release readiness** and **error-message self-serviceability**.

## How this skill works — deterministic vs. judgment

This is the load-bearing rule for the whole skill:

- **Deterministic work runs in a script.** The two scripts below only *surface facts* — they walk
  the tree, run tools, and inventory exit/exception sites. They never rate quality or decide what
  is "user-addressable."
- **Everything else is the model's job.** You read the code and the spec and apply the rubrics in
  this file: rate each message, classify each exception, work the `app_spec.yml` checklist.
- **Always gated.** Findings go into a remediation plan that the user approves *before* any file
  is edited. This skill never changes code or config unprompted.

When you find yourself wanting the script to "decide" something, that belongs here in the model
layer; when you find yourself eyeballing a whole tree by hand, that belongs in a script.

## The deterministic layer — two scripts

| Script | Surfaces (facts only) | Exit code |
| :----- | :-------------------- | :-------- |
| `tcex_check_release.py` | Pre-commit result, schema validation, version hygiene vs. `main`, a `package.app_version` override in `tcex.json`, and an inventory of every `@OnException`/`@OnSuccess`/`self.tcex.exit.exit()` with anti-pattern flags | `0` clean (warnings allowed); `1` a mechanical FAIL or a BLOCKER anti-pattern |
| `tcex_check_self_serve.py` | Every `except` clause keyed per-clause: `except_type` (specific/broad/bare), surfaced `messages` (`literal` or `<dynamic: …>`), `logs_traceback`, `guard_hint` (remote-ingestion / input-validation / internal), and a generic-message triage flag | `0` nothing flagged generic; `1` ≥1 message flagged (generic prefix **and** no remediation noun) |

```bash
# Release-readiness mechanical checks
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_check_release.py

# Caught-exception self-serviceability inventory
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_check_self_serve.py
```

Both accept `--json` (machine-readable), `--app-dir PATH` (external app), and
`--output auto|human|json|plain`. `tcex_check_self_serve.py` reuses the release-check script's walk
skip-list (they are co-located) and additionally skips the `tcex update` template files
(`playbook_app.py`, `run.py`) — those are regenerated, so any fix there is overwritten.

## Two modes

| Mode | When | Run | Judgment | Plan |
| :--- | :--- | :-- | :------- | :--- |
| **Release review** | "is it ready to release", quality audit before tagging | both scripts | Steps R1–R4 **plus** the self-serve classification | one `release_review.md` |
| **Self-serve audit** | "fix unhelpful errors", maximize self-serviceability — no release pending | `tcex_check_self_serve.py` only | the self-serve classification only | its own plan |

The self-serve classification (below) runs in **both** modes — inside a release review its findings
fold into the single release plan; standalone it is the whole job. Mode is chosen by intent.

---

# Release review (Steps R1–R4)

## R1 — Run the mechanical checks

Run both scripts (above). `tcex_check_release.py` exit `1` means a mechanical BLOCKER
(pre-commit failure, schema failure, version not bumped, or a BLOCKER anti-pattern). Read the
reports; the scripts have surfaced the facts — you rate them in R2–R4 and the self-serve step.

**Package contents (check I) — BLOCKER.** `tcex package` copies `.claude/`, `CLAUDE.md`, and
`CLAUDE.local.md`, and `commit-message.txt` into the app unless `package.excludes` in
`tcex.json` lists them, so settings and team notes reach customers. Add the entries as described
under *Changing package.excludes*, then re-run the check. A package already built or released with
them should be inspected for secrets; tell the user.

**Package archive (check J).** Opens the newest `.tcx` in `target/` and judges file names and
sizes outside `deps/`. It never prints file contents, and neither should you. When there is no
package, or the detail says it is older than the source, build one with `.venv/bin/tcex package`
(it writes only `target/`) and run the script again; a release is not ready until a current
package has been checked.

- **FAIL**: secrets, logs, backup or editor files, Claude or git files. The fix is to remove the
  file from the working folder, or add it to `package.excludes` (see *Changing
  package.excludes*), then rebuild. Never delete a user's file without
  asking. If a package with secrets was already released, say so: rotate them.
- **WARNING**: untracked, tooling, or large files. Go through each with the user: it belongs in
  the app (commit it), or it does not (exclude or remove it).

**Git hygiene (check G) and lint tooling (check H) — WARNINGs.** G: the app's own `.gitignore`
must cover the plugin's working files (plans, caches, local settings); recommend
`tcex:up --sync-gitignore`, and for committed plans `git rm -r --cached .claude/plans` (the user
runs it). H: linting and formatting are ruff's job; a `.pre-commit-config.yaml` that still runs
pylint, black, isort, pydocstyle, flake8, autopep8 or yapf gets a remediation step to switch to
the `ruff` and `ruff-format` hooks of the current app template. Leftover `# pylint:` comments
are removed with `tcex:cleanup`. A pre-commit "environment gap"
(a hook's program missing from `.venv`) is not a code failure: say which program, and recommend
`tcex:setup` or replacing the hook — never install packages from the review.

**Package version (check E) — a strong WARNING.** `tcex package` names the folder inside the zip
`<app_name>_<version>`, and that name is the app's **unique key** in ThreatConnect (the ATIP
database). Without an override the version is `v<major>` from `programVersion` (`v2`);
`package.app_version` in `tcex.json` overrides it (and the `programName` spec-tool writes to
`job.json`). It exists for legacy apps released under a non-standard key such as `v2.0`, and
spec-tool keeps it when it regenerates `tcex.json`.

**The rule:** once released, the key never changes on a minor or patch release; a major release
gets a new key (`v1` → `v2`, or `v1.0` → `v2`). The finding's `action` says which applies:

- **`remove`** (major bump vs `main`) — put removing it in the plan, so the new key is
  `<app_name>_v<major>`. `tcex.json` is generated and the `protect-generated-config` hook blocks
  Claude from editing it, so this is a **manual step for the user** (name the key and file);
  then regenerate with `tcex:spec-sync` so a Job app's `job.json` `programName` follows.
- **`keep`** (minor/patch, or `main` unreadable) — **never** propose removing it: that would
  change the app's key and break upgrades. Report it as a warning that it must be removed at the
  next major release.

### Changing package.excludes

`tcex.json` is generated, and the `protect-generated-config` hook blocks editing it. The one
exception is `package.excludes`, which `app_spec.yml` does not carry and spec-tool keeps. Change
it only with this script, from the app root:

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_package_excludes.py --add .claude CLAUDE.md CLAUDE.local.md commit-message.txt
```

It previews. Show the user the changes and run it again with `--apply` only on their yes;
`--remove` takes entries out. A pattern matches the path from the app root, so name the file or
folder (`env.bak`, `notes.md`, `sample-data`). Never edit `tcex.json` another way.

---

## R2 — Rate exit-message quality

The release script lists every exit path. For **each**, rate it. A failure message must let a user
**self-service** when the cause is theirs (bad data, wrong URL, bad credentials):

| Pattern | Rating | Reason |
| :------ | :----- | :----- |
| `self.tcex.exit.exit(1, s.message)` where `s` is an SDK error (e.g. OCI `ServiceError`) | **PASS** | The SDK message is human-readable and names the specific API failure |
| `self.tcex.exit.exit(1, 'Config File must be a binary variable or a file variable.')` — names the bad input and what is valid | **PASS** | User knows exactly what to fix |
| `@OnException(exit_msg='Encountered an error creating bucket.')` **with** a specific `except` block below it that exits with detail | **WARNING** | Generic decorator message is acceptable as a fallback when the specific block provides detail |
| `@OnException(exit_msg='Encountered an error.')` with **no** specific `except` block to add detail | **BLOCKER** | User gets nothing actionable |
| Exits on an error but does **not** log it (no `traceback.format_exc()` in a log message in the block) | **WARNING** | The traceback must reach the TC logs for post-mortem debugging |
| `@OnSuccess(exit_msg=...)` that is blank or a placeholder | **WARNING** | Success message should confirm what happened |

What "actionable" means, by error class:
- **User-input error** — name which input is invalid and what a valid value looks like.
- **Auth / credential error** — name which credential or permission to check.
- **External API error** — passing through the SDK's message is fine; it is already specific.
- **Unexpected / internal error** — generic is acceptable *only* if the traceback is logged.

A user-addressable message rates **PASS** only when it follows the self-service convention (below).

## R3 — Resolve the exception anti-patterns

The release script flags these from source (cross-reference
`${CLAUDE_PLUGIN_ROOT}/references/code/python/coding-standards.md` → Error Handling):

| Anti-pattern | Rating | Fix |
| :----------- | :----- | :-- |
| Bare `except:` | **BLOCKER** | Catch a specific exception type |
| `except ...: pass` (silent suppression) | **BLOCKER** | Handle it, or use `contextlib.suppress()` with a comment saying why |
| `except Exception:` / `except BaseException:` | **WARNING** | Narrow to the specific exception unless there is a documented reason |
| Logging in an `except` block without the traceback (`log-without-traceback`) | **WARNING** | Put it in the message: `self.log.error(f'action=..., status=failed\n{traceback.format_exc()}')` |
| `log.exception(...)` (`log-exception`) | **WARNING** | Same form. TcEx sends only the message to the platform, so the traceback is lost there, and it is not secret-masked in `app.log` |

## R4 — Work the `app_spec.yml` checklist

Schema structure is already checked by R1 (schema validation). These are the **semantic** checks
that need reading the spec and `CLAUDE.md`. Record `✅` / `❌` with a specific finding.

1. **`notePerAction` completeness** *(Playbook apps with a `tc_action` Choice)* — every
   `validValues` entry has a matching `notePerAction` entry; `action` strings match exactly
   (capitalisation, spacing); every `note` is a meaningful sentence; no orphans.
2. **Labels present** — `labels` has at least one entry. Empty `labels: []` is a failure.
   Suggest ≥3 concrete labels from `displayName`, `category`, action names, and key vars.
3. **Top-level `note` quality** — exists, non-empty, accurately describes the app (not a restated
   `displayName`), and conveys inputs and important nuances. Not a placeholder.
4. **Release note currency** — `releaseNotes` has an entry whose `version` matches `programVersion`;
   the date is today's date (`YYYY-MM-DD`). Missing/old date = failure.
5. **Version / release-note alignment** — `programVersion` equals the highest version in
   `releaseNotes`. Higher (no note) or lower (note for an undeclared version) = failure.
6. **Param `note` quality** — every param in every section has a present, non-placeholder `note`
   describing what it does, valid values, and defaults; written for the end user. Check
   hidden/disabled params too. Flag each failing param by name.
7. **`deprecatesApps` when major version > 1** — if `programVersion` major > 1, `deprecatesApps`
   must be present and non-empty, listing the superseded display name(s).
8. **`appId` is a real UUID** — valid 8-4-4-4-12 hex; a nil UUID or placeholder is a failure.
9. **`programMain` is set** — present, not a placeholder.
10. **`sdkVersion` and `languageVersion` are set** — both present and non-empty.
11. **`releaseNotes` ordering** — entries in descending version order (newest first).
12. **No customer names** — while reading the hand-written code, `app_spec.yml` (labels, notes,
    release notes), tests, probes, `CLAUDE.local.md`, and docs, look for anything that names a
    real customer: an organization that is not a vendor or product the app integrates with, a
    domain, tenant ID, hostname, email address, or copied data. You do not need a list of
    customers, and this check is **done** once you have read: never report it as "not run", and
    never ask the user to supply names or run searches.
    - Nothing found: `✅`.
    - A clear customer name or customer data: **BLOCKER**, with the file and line.
    - A value that might be one: **WARNING**, with the file and line, for the user to confirm.
    When the user names a customer, search for it yourself.

---

# Error-message self-serviceability (both modes)

This is the standalone **Self-serve audit** mode, and also folds into the release review as the
message-quality layer. Driven by `tcex_check_self_serve.py`.

## S1 — Classify each caught exception

For every `except` clause, decide its bucket. `guard_hint` and `except_type` are starting points —
read the surrounding code to confirm.

| Bucket | Examples | What the message must do |
| :----- | :------- | :----------------------- |
| **User-addressable** | bad input, malformed data, missing field, wrong URL/path, auth/credential/config issue, permission/policy denial the user controls | name **what** went wrong, **why**, and the **concrete fix** the user can apply |
| **Non-user-addressable** | internal bug, unexpected exception, infrastructure failure | a generic message is acceptable **only if** the traceback is in a log message (`traceback.format_exc()`) |

A `<dynamic: …>` message (a function call or unresolved variable) is not a literal — read the
helper's behavior before judging it.

## S2 — Flag the gaps

- **User-addressable + generic/missing/unhelpful message** → a gap to fix. The script's generic
  flag is the starting point; confirm the message truly lacks an actionable fix.
- **Non-user-addressable + generic message + no logged traceback** → flag the **missing log**
  (`logs_traceback: false`); the user-facing text can stay generic, but the traceback must reach
  the logs.
- **Broad `except Exception`** hiding several distinct user-addressable causes (e.g. auth vs. wrong
  path vs. connection failure on one remote call) → flag for **narrowing** to specific exception
  types so each cause gets its own actionable message.

## S3 — Recommend improved messages

For each flagged **user-addressable** item, draft a replacement that follows the self-service
convention (below). Preserve the surfacing mechanism (`self.tcex.exit.exit(1, …)`) and keep the
in-`except` traceback logging.

## Self-service message convention (canonical — referenced by R2 and S3)

The authority is `${CLAUDE_PLUGIN_ROOT}/references/code/python/coding-standards.md` → *Error Handling →
User-facing error messages*; do not restate it in full. In short:

- **Prefix, verbatim:** `[Action Required] An error occurred that could be a configuration issue: Validate …`
- **Error severity** — surface via the existing exit mechanism (exit 1); never downgrade a
  user-addressable failure to a warning (operators ignore warnings).
- **Directive "Validate …"; no "Please."** Name the quoted UI input and the offending value; state
  only causes the code can actually distinguish.
- **Internal / non-user-addressable errors do NOT carry the prefix** — keep a generic user message
  with the traceback logged via `traceback.format_exc()`.

Examples (adapt to the real cause):
- *Generic:* `Failed to initialize the client.`
  *Better:* `[Action Required] An error occurred that could be a configuration issue: Validate
  the 'Server URL' input ("{url}") is reachable and the 'API Token' input is valid.`
- *Generic:* `Failed to read keys.` *Better, after narrowing the except* on `Forbidden` →
  `[Action Required] An error occurred that could be a configuration issue: Validate the
  'API Token' policy grants read on the 'Path' input ("{path}").`

---

# Gated remediation plan (both modes)

When there is anything to fix — any BLOCKER, a flagged user-addressable message, or a failed
checklist item — **scaffold the plan with the `tcex:plan` script** (it sets the dated path,
branch, and frontmatter deterministically, never running `git`), fill the body, present the
findings table, and ask **"Implement the fixes?"** Make **no** edits before approval. A release
review fills one combined plan (self-serve fixes as their own section); a standalone self-serve
audit gets its own (`--name self_serve_audit --prompt "Self-serve error-message audit"`).

```bash
.venv/bin/python ${CLAUDE_PLUGIN_ROOT}/skills/plan/tcex_plan_new.py \
  --kind release-review --name release_review --prompt "Release review audit" \
  --affected-areas app_spec,implementation
```

It creates `.claude/plans/<YYYY-MM>/<YYYYMMDD>_release_review.md` with the frontmatter and body
skeleton below; fill the Audit Results and Remediation Steps.

### Frontmatter (written by the scaffold)

```yaml
---
date: YYYY-MM-DDTHH:MM:SSZ
prompt: "Release review audit"   # or "Self-serve error-message audit"
branch: "<current git branch>"
affected_areas: [app_spec, implementation]
requires_spec_regen: false   # true only if structural app_spec changes are needed
status: draft
---
```

### Body skeleton (you fill)

```markdown
# Review — <displayName> v<programVersion>

## Audit Results
| # | Check | Status | Finding |
|:--|:------|:-------|:--------|
| ... | | | |

## Remediation Steps
For each failure:
- **What to fix**: the exact field, file:line, or section.
- **Proposed content**: the exact text or value to write — never vague.
- **Why**: one sentence on why the current state is insufficient.
```

On approval: set `status: approved`, make targeted minimal changes (hand code-only message edits to
`tcex:engineer`), and — **only** if a structural `app_spec.yml` change was made —
regenerate derived files:

```bash
.venv/bin/tcex spec-tool --install-json --layout-json --readme-md --tcex-json --overwrite
```

# Commit message (release review)

When the review is clean (or all approved fixes are applied), run the `tcex:commit-message`
skill. Skip this when `tcex:wrap-up` started the review; it writes the message itself.

---

## What this skill does NOT do

- Does not edit any file before the user approves the plan.
- Does not stage files or run `git commit`.
- Does not run `tcex spec-tool` speculatively — only after approved structural `app_spec.yml` changes.
- Does not inventory or propose edits to the `tcex update` template files (`playbook_app.py`,
  `run.py`) — they are regenerated, so any fix there is overwritten.
- Does not invent APP ticket numbers for release notes — ask the user if one is required.
- Does not rewrite a param `note` or the top-level `note` wholesale — make targeted, minimal
  corrections that preserve the author's voice.
- Does not touch `install.json`, `layout.json`, `tcex.json`, `job.json`, or `README.md` — all
  generated from `app_spec.yml`.
