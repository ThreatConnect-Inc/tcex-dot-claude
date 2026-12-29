---
name: retro
description: Save what was learned about this app for every later session and teammate — API behavior, design decisions, conventions, and helper scripts — into the committed CLAUDE.local.md, .claude/scripts/, and .claude/api-probes/. Never writes CLAUDE.md or the plugin. Use at the end of a session, and as part of tcex:wrap-up.
---

# Save what was learned about this app

The plugin's agents and skills are shared by every app and cannot be changed from here. This
skill records what is true of **this app only**, in files that are committed with it. Despite its
name, `CLAUDE.local.md` is **not private**: the whole team reads it.

## Where things go

| Learned | Destination |
| :------ | :---------- |
| Vendor API behavior (auth, paging, limits, field quirks), design decisions, app conventions, known traps | `CLAUDE.local.md` |
| A helper or quick-test script worth running again | `.claude/scripts/<name>.py`, plus one line in `CLAUDE.local.md` saying what it does and how to run it |
| A live API call worth repeating | `.claude/api-probes/*.json`, in the `tcex:api-probe` format |

Write nowhere else: never `CLAUDE.md` (`tcex:up` overwrites it from the plugin's template),
never the plugin, never `.claude/settings*.json`.

## Step 1 — Collect

Look through the conversation for facts and scripts that would make a later session on this app
better. Keep only what is:

- **verified** — seen in a response, a test, or the code, not guessed;
- **about this app** — not general TcEx or plugin behavior;
- **lasting** — not progress notes, current tasks, or one-off debug output;
- **not already there**, and not obvious from the code.

With nothing that passes, say so and stop.

## Step 2 — Write

- Read `CLAUDE.local.md` first. **Correct or remove** entries that are now wrong; do not stack a
  new note on an old one. It loads in every session, so keep it short (about 100 lines).
- When the file is empty, start it with a heading for the app and this line: `Committed and
  shared with the team. No secrets or personal details.`
- **No customer names**, in notes, scripts, or probes. Write "a customer".
- **No secrets or personal details:** no tokens, keys, passwords, customer data, names, email
  addresses, or paths from someone's machine. Scripts read credentials from the environment or
  `.env` and never print them.
- Scripts run from the app root with `.venv/bin/python`, and start with a one-line docstring.
  Do not save a script that changes data in a real system.
- Never stage or commit.

## Step 3 — Report

List each file written and, in a line each, what was added, changed, or removed, so it can be
checked in the diff. If something would help **every** TcEx app, mention it in one line as a
suggestion for the plugin's maintainers; do not draft the change.
