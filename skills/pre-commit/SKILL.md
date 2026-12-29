---
name: pre-commit
description: Run pre-commit on all files and fix failures until every hook passes. Reports
  anything that cannot be fixed in the code. Used on its own or by tcex:wrap-up.
allowed-tools: Bash(.venv/bin/pre-commit run --all-files)
---

Run pre-commit against all tracked files and get it clean.

## Step 1 — Run

From the project root:

```bash
.venv/bin/pre-commit run --all-files
```

With no `.pre-commit-config.yaml`, say so and stop. With a config but no `pre-commit` in
`.venv`, report it as blocking and offer `tcex:setup`.

## Step 2 — Fix

Auto-fix hooks edit files themselves; note which. Fix every other failure in the code: security
findings first, then correctness, then lint, then spelling and style. Code edits follow the
usual routing (`tcex:engineer`, `tcex:spec-specialist`).

**Fix the cause, not the hook.** Never disable or remove a hook, add an `exclude`, use
`--no-verify` or `SKIP=`, or weaken a hook's arguments. A suppression is only for a confirmed
false positive: one line, one rule, with the reason. Fix a flagged spelling in the source; add a
word to the project dictionary only when it cannot change (a product name, a third-party
identifier).

Some failures are not code problems: a protected-branch guard, a vulnerable dependency that
needs an upgrade the user has not approved, a missing tool or network. Do not work around them;
record the exact error and what the user has to do.

## Step 3 — Re-run

Repeat Steps 1 and 2 until every hook passes, at most five runs. When code changed, run the
tests that cover it.

## Step 4 — Report

1. **Passed** — hooks that ran clean
2. **Fixed** — files auto-fixed or edited, and what changed
3. **Blocked** — what still fails, the exact error, and the action needed
4. **Verdict** — commit-ready or blocked
