---
name: pre-commit-run-all
description: Run pre-commit against all files, then write a remediation plan for any
  issues that require manual fixes. Auto-fixable hooks (ruff, whitespace, etc.) are
  applied automatically by pre-commit itself.
---

Run pre-commit against all tracked files and create a plan for any issues found.

## Step 1 — Run

From the project root:

```bash
.venv/bin/pre-commit run --all-files
```

## Step 2 — Analyze output

Identify which hooks passed, which failed, and which auto-fixed files in-place. The hooks configured for this project are:

| Hook | Type | Notes |
| :--- | :--- | :---- |
| `check-added-large-files` | validation | Fails files > 15 MB |
| `check-ast` | validation | Python syntax check |
| `check-builtin-literals` | validation | |
| `check-case-conflict` | validation | |
| `check-docstring-first` | validation | |
| `check-json` | validation | |
| `check-merge-conflict` | validation | |
| `check-symlinks` | validation | |
| `check-toml` | validation | |
| `check-yaml` | validation | |
| `debug-statements` | validation | No `breakpoint()` or `pdb` left in code |
| `detect-aws-credentials` | security | |
| `detect-private-key` | security | |
| `end-of-file-fixer` | auto-fix | |
| `fix-byte-order-marker` | auto-fix | |
| `mixed-line-ending` | auto-fix | |
| `no-commit-to-branch` | guard | Blocks commits directly to `main` or `qa` |
| `pretty-format-json` | auto-fix | Excludes test profiles and staged requests |
| `requirements-txt-fixer` | auto-fix | |
| `trailing-whitespace` | auto-fix | |
| `bandit` | security | Static security analysis; excludes `tests/` |
| `pip-audit` | security | Checks dependencies for known vulnerabilities |
| `pyupgrade` | auto-fix | Upgrades syntax to Python 3.11+ |
| `ruff-check` | auto-fix | Linting with auto-fix enabled |
| `ruff-format` | auto-fix | Code formatting |

Note any files modified by auto-fixing hooks — these need to be staged before committing.

## Step 3 — Write a plan

If any failures require manual intervention, write a plan to `.claude/plans/pre-commit-fixes.md` with:
- Each failing hook and what it checks
- Affected files and the specific violation(s)
- Concrete fix for each
- Priority order (security findings first, then lint, then style)

If everything passed (or all issues were auto-fixed), skip the plan file.

## Step 4 — Report

Summarize:
1. **Passed** — hooks that ran clean
2. **Auto-fixed** — hooks that modified files (list the files; user needs to `git add` them)
3. **Needs manual fix** — remaining failures with a link to the plan file
4. **Verdict** — whether the repo is commit-ready or blocked
