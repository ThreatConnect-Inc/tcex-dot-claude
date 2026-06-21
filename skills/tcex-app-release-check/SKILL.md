---
name: tcex-app-release-check
description: Release-readiness audit for a TcEx app. Runs mechanical checks (pre-commit, schema validation, version hygiene, exception/exit inventory) via a script, then provides the judgment checklist the reviewer applies to exit-message quality and app_spec.yml completeness. Invoke before cutting a release or tagging a version.
---

# TcEx App Release Review

A release review has two layers:

1. **Mechanical checks** — deterministic, run by `tcex_release_check.py`. Pre-commit,
   schema validation, version bump, and an inventory of every exit/exception path.
2. **Judgment checks** — require reading the code and the spec. Is each error message
   actually actionable? Is the release note meaningful? These cannot be scripted — the
   reviewer applies the checklists below.

The script **surfaces facts**; the reviewer **makes the call**. The script never judges
message quality — it lists every exit message so the reviewer can rate each one.

---

## Step 1 — Run the mechanical checks

```bash
.venv/bin/python .claude/skills/tcex-app-release-check/tcex_release_check.py
```

The script runs four categories and prints a structured report:

| # | Category | What it does |
| :- | :------- | :----------- |
| A | Pre-commit | Runs `.venv/bin/pre-commit run --all-files`; reports failed hooks |
| B | Schema validation | Delegates to `tcex-app-configuration/tcex_validate.py` for all config files |
| C | Version hygiene | Compares `programVersion` against `main` / `origin/main`; FAIL if not bumped |
| D | Exception / exit audit | Inventories every `@OnException`, `@OnSuccess`, `self.tcex.exit.exit()`; flags anti-patterns |

**Exit codes:** `0` = all mechanical checks passed (warnings allowed); `1` = at least one
FAIL (pre-commit failure, schema failure, version not bumped, or a BLOCKER anti-pattern).

Add `--json` for machine-readable output, `--app-dir PATH` for external use.

---

## Step 2 — Apply the exit-message quality judgment

The script lists every exit path. For **each** one, the reviewer rates it. A failure
message must let a user **self-service** when the cause is their own error (bad data,
wrong URL, bad credentials). Use this rubric:

| Pattern | Rating | Reason |
| :------ | :----- | :----- |
| `self.tcex.exit.exit(1, s.message)` where `s` is an SDK error (e.g. OCI `ServiceError`) | **PASS** | The SDK message is human-readable and names the specific API failure |
| `self.tcex.exit.exit(1, 'Config File must be a binary variable or a file variable.')` — names the bad input and what is valid | **PASS** | User knows exactly what to fix |
| `@OnException(exit_msg='Encountered an error creating bucket.')` **with** a specific `except` block below it that exits with detail | **WARNING** | Generic decorator message is acceptable as a fallback when the specific block provides detail |
| `@OnException(exit_msg='Encountered an error.')` with **no** specific `except` block to add detail | **BLOCKER** | User gets nothing actionable |
| Exits on an error but does **not** log it (no `self.log.exception(...)` in the block) | **WARNING** | The traceback must reach the TC logs for post-mortem debugging |
| `@OnSuccess(exit_msg=...)` that is blank or a placeholder | **WARNING** | Success message should confirm what happened |

What "actionable" means, by error class:
- **User-input error** — name which input is invalid and what a valid value looks like.
- **Auth / credential error** — name which credential or permission to check.
- **External API error** — passing through the SDK's message is fine; it is already specific.
- **Unexpected / internal error** — generic is acceptable *only* if the traceback is logged.

**User-action message format (PASS shape).** A user-addressable message rates **PASS** when it
follows the self-service convention in `.claude/references/code/python/coding-standards.md` →
*Error Handling → User-facing error messages*. The verbatim prefix is
`[USER ACTION REQUIRED] An error occurred that could be a configuration issue: Validate …`,
surfaced at error severity (exit 1, never a warning), directive "Validate …" phrasing (no
"Please"), naming the quoted UI input and value.
Internal / non-user-addressable errors do **not** carry the prefix (keep generic + `log.exception`).

---

## Step 3 — Resolve the exception anti-patterns

The script flags these from source (cross-reference
`.claude/references/code/python/coding-standards.md` → Error Handling):

| Anti-pattern | Rating | Fix |
| :----------- | :----- | :-- |
| Bare `except:` | **BLOCKER** | Catch a specific exception type |
| `except ...: pass` (silent suppression) | **BLOCKER** | Handle it, or use `contextlib.suppress()` with a comment saying why |
| `except Exception:` / `except BaseException:` | **WARNING** | Narrow to the specific exception unless there is a documented reason |
| `log.error` / `log.warning` / `log.debug` inside an `except` block | **WARNING** | Use `log.exception` — it appends the full traceback |

---

## Step 4 — Apply the app_spec.yml release checklist

Work through every item. Record `✅` / `❌` with a specific finding. Schema structure is
already checked by Step 1B — these are the **semantic** checks that need reading the spec
and `CLAUDE.md`.

1. **`notePerAction` completeness** *(Playbook apps with a `tc_action` Choice)* — every
   `validValues` entry has a matching `notePerAction` entry; `action` strings match
   exactly (capitalisation, spacing); every `note` is a meaningful sentence; no orphans.
2. **Labels present** — `labels` has at least one entry. Empty `labels: []` is a failure.
   Suggest ≥3 concrete labels from `displayName`, `category`, action names, and key vars.
3. **Top-level `note` quality** — exists, non-empty, accurately describes the app (not a
   restated `displayName`), and conveys inputs and important nuances. Not a placeholder.
4. **Release note currency** — `releaseNotes` has an entry whose `version` matches
   `programVersion`; the date is today's date (`YYYY-MM-DD`). Missing/old date = failure.
5. **Version / release-note alignment** — `programVersion` equals the highest version in
   `releaseNotes`. Higher (no note) or lower (note for an undeclared version) = failure.
6. **Param `note` quality** — every param in every section has a present, non-placeholder
   `note` describing what it does, valid values, and defaults; written for the end user.
   Check hidden/disabled params too. Flag each failing param by name.
7. **`deprecatesApps` when major version > 1** — if `programVersion` major > 1,
   `deprecatesApps` must be present and non-empty, listing the superseded display name(s).
8. **`appId` is a real UUID** — valid 8-4-4-4-12 hex; a nil UUID or placeholder is a failure.
9. **`programMain` is set** — present, not a placeholder.
10. **`sdkVersion` and `languageVersion` are set** — both present and non-empty.
11. **`releaseNotes` ordering** — entries in descending version order (newest first).

---

## Step 5 — Verdict and remediation plan

- **Any BLOCKER (mechanical FAIL or a BLOCKER finding):** write a remediation plan to
  `.claude/plans/YYYYMMDD_release_review.md` (see format below), present the full findings
  table, and ask **"Implement the fixes?"** Do not change any file before approval.
- **All pass (warnings allowed and acknowledged):** report a clean bill of health and
  proceed to Step 6.

### Plan frontmatter

```yaml
---
date: YYYY-MM-DDTHH:MM:SSZ
prompt: "Release review audit"
branch: "<current git branch>"
affected_areas: [app_spec, implementation]
requires_spec_regen: false   # true only if structural app_spec changes are needed
status: draft
---
```

### Plan body

```markdown
# Release Review — <displayName> v<programVersion>

## Audit Results

| # | Check | Status | Finding |
|:--|:------|:-------|:--------|
| A | Pre-commit | ✅ | — |
| ... | | | |

## Remediation Steps

For each failure:
- **What to fix**: the exact field, file:line, or section.
- **Proposed content**: the exact text or value to write — never vague.
- **Why**: one sentence on why the current state is insufficient.
```

If approved, update `status` to `approved`, make the targeted changes, and — only if a
structural `app_spec.yml` change was made — regenerate derived files:

```bash
.venv/bin/tcex spec-tool --install-json --layout-json --readme-md --tcex-json --overwrite
```

---

## Step 6 — Generate the commit message

When the review is clean (or all approved fixes are applied), generate the commit message
with the global skill:

```
/generate-commit-message
```

It writes `commit-message.txt` at the repo root. It does **not** stage or commit — that is
left to the user.

---

## What this review does NOT do

- Does not stage files or run `git commit`.
- Does not run `tcex spec-tool` speculatively — only after approved structural changes.
- Does not invent APP ticket numbers for release notes — ask the user if one is required.
- Does not rewrite a param `note` or the top-level `note` wholesale — make targeted,
  minimal corrections that preserve the author's voice.
- Does not touch `install.json`, `layout.json`, `tcex.json`, or `README.md` — all generated.
