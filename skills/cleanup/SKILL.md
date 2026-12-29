---
name: cleanup
description: Remove leftovers from a TcEx app's code, such as "# pylint:" comments that mean nothing now that ruff does the linting. Previews by default and changes files only after the user agrees. Use when asked to clean up an app, or when tcex:release-check reports leftover pylint comments.
allowed-tools:
  - Bash(.venv/bin/python ${CLAUDE_SKILL_DIR}/*)
  - Bash(.venv/bin/ruff check *)
---

# Cleanup

Run from the app root. Each cleanup is a named task; all tasks run unless `--task` names some.

| Task | Removes |
| :--- | :------ |
| `pylint` | `# pylint:` comments. Ruff does not use them. Other pragmas on the line (`# noqa`, `# type:`) and text inside strings are kept. |

## Steps

1. **Preview:** `.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_cleanup.py`. If it finds nothing,
   say so and stop.
2. **Ask** before changing anything: the number of comments and files. Recommend committing or
   setting aside other work first, so the cleanup is its own commit.
3. **Baseline:** `.venv/bin/ruff check . --statistics`.
4. **Apply**, only on a yes: `.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_cleanup.py --apply`.
5. **Verify:** run `.venv/bin/ruff check . --statistics` again (the counts should not have
   grown), then the tests with `tcex:test-run`. Report both, and any skipped files.

Do not add `# noqa` comments to replace the removed ones. A finding that ruff reports on such a
line was already reported before the cleanup.
