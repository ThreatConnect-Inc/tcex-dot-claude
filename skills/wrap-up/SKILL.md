---
name: wrap-up
description: Get a TcEx app commit-ready in one pass, and release-ready when this change is a release. Validates app_spec.yml and regenerates derived files, runs pre-commit until clean, runs the tests, runs the full tcex:release-check when programVersion differs from the main branch (or with --release), saves what was learned with tcex:retro, then writes commit-message.txt. Never stages or commits. Use when the user asks to wrap up, get ready to commit, or get ready to release.
argument-hint: "[--release]"
allowed-tools: Bash(.venv/bin/python ${CLAUDE_PLUGIN_ROOT}/skills/release-check/*), Bash(.venv/bin/python ${CLAUDE_PLUGIN_ROOT}/skills/spec-sync/*), Bash(.venv/bin/python ${CLAUDE_PLUGIN_ROOT}/skills/test-run/*), Bash(.venv/bin/pre-commit run --all-files), Bash(git check-ignore *)
---

# TcEx wrap-up

Runs the other skills in order and reports one verdict. It calls them; it does not restate
their rules. Code fixes follow the usual routing (`tcex:engineer` for code,
`tcex:spec-specialist` for `app_spec.yml`). It never stages or commits.

Without a `.venv`, stop and offer `tcex:setup`: nothing can be called ready without the tools.

## Step 1 — Is this a release?

```bash
.venv/bin/python ${CLAUDE_PLUGIN_ROOT}/skills/release-check/tcex_check_release.py --version-only --json
```

| `release` | Meaning |
| :-------- | :------ |
| `true` | `programVersion` differs from the main branch: run Step 5 |
| `false` | same version: skip Step 5 |
| `null` | it cannot be compared (no `app_spec.yml`, or no readable main branch): ask whether this is a release |

`--release` in the request runs Step 5 whatever the answer. A bump already committed on the
main branch is not detected, so that case needs `--release`. Say which way this run is going
before continuing.

## Step 2 — Spec

When `app_spec.yml` exists, follow `tcex:spec-sync`: validate, and when `app_spec.yml` has
changed (`git status`), regenerate the derived files and validate again.

## Step 3 — Pre-commit, until clean

Run `tcex:pre-commit`. With no `.pre-commit-config.yaml`, say so and continue; on a
release, report it as blocking.

## Step 4 — Tests

With `tests/_tcex.py` present, run `tcex:test-run` for the whole suite, never with `--live`.
Fix failures in the app or the test, whichever is wrong; never skip, delete, or weaken a test to
pass. Without the harness, report that no tests were run; on a release, ask the user whether to
release untested.

## Step 5 — Release check (releases only)

Run `tcex:release-check` in release-review mode. Its gate stands: findings go into a plan, and
nothing is edited until the user approves it. Skip its commit-message step; Step 8 does that.
A declined plan, or an open BLOCKER or failed checklist item, makes the verdict **blocked**.

## Step 6 — Save what was learned

Run `tcex:retro`, so anything learned lands in this commit. Then check that the shared files can
be committed:

```bash
git check-ignore -v CLAUDE.local.md .claude/scripts/probe.py .claude/api-probes/probe.json
```

No output is correct. Each line printed names an ignore rule (in the repository or in the
developer's global excludes) that would keep a shared file out of the commit: the verdict is
**blocked**; show the rule and what to remove. Do not edit ignore files without asking.

## Step 7 — Verify again

When anything changed after Step 3 or 4 passed (release-check fixes, test fixes, new notes or
scripts), repeat Steps
2 to 4 until one full pass changes nothing, at most three times. A check that passed before an
edit proves nothing about the code now.

## Step 8 — Commit message

Run `tcex:commit-message`, last, so it describes the final tree. Write it even when blocked,
and say it is not ready to use.

## Step 9 — Report

One line per step: passed, fixed (which files), skipped (why), or blocked (the exact error and
what the user has to do). End with the verdict, one of:

- **commit-ready** — spec, pre-commit, and tests passed (skipped steps named).
- **release-ready** — commit-ready, and the release check passed with nothing open. List any
  accepted warnings.
- **blocked** — anything else. Never report ready for a step that did not run and was needed.
