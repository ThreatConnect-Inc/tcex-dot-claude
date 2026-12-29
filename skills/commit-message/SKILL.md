---
name: commit-message
description: Write commit-message.txt at the repository root, covering every local change in the working tree (staged, unstaged, and untracked), including changes made in other sessions or by hand. Never stages or commits, and names no AI assistant. Use when the user asks for a commit message, and as the last step of tcex:wrap-up.
---

# Commit message for every local change

Writes one file, `commit-message.txt`, at the repository root. It does not stage files and does
not run `git commit`; the user does both.

## Step 1 — Read the changes from git

Describe **everything in the working tree**, not only what this conversation edited. Build the
list from git alone:

```bash
git status --short --untracked-files=all    # every changed, staged, and untracked path
git diff HEAD --stat
git diff HEAD                               # staged and unstaged, against the last commit
git ls-files --others --exclude-standard    # new files, which the diff does not show
```

- Read new untracked files directly.
- Leave `commit-message.txt` itself out.
- Read enough of each diff to name the files, functions, or concepts that changed. Do not
  summarize from the file list alone.
- An untracked file that looks accidental (a scratch file, a secret, a large binary) stays out
  of the message; point it out to the user.
- With nothing to commit, say so and write no file.

## Step 2 — Compose

- **Subject:** lowercase, imperative (`add`, `fix`, `update`, `remove`), no trailing period,
  about 70 characters or fewer. Separate distinct topics with semicolons.
- **Body:** a blank line, then the changes grouped under plain headers named for the area (such
  as `App`, `Config`, `Tests`, `Docs`, `Tooling`), one `- ` bullet per change naming what
  changed. Omit empty groups. A trivial single-topic change may be a subject line alone.
- **A release** (`programVersion` changed): name the new version in the subject.
- Leave out whitespace and formatting churn.
- If the repository documents its own commit convention (in `CLAUDE.md`, `CLAUDE.local.md`,
  `CONTRIBUTING.md`, or a commit hook), follow it where it differs from the above.
- **No customer names:** describe the change, not who asked for it. If the diff itself adds a
  customer name, tell the user before writing the message.
- **No AI references:** no `Co-Authored-By` trailer for an assistant, no "Generated with" line,
  and no mention of the assistant, model, agent, or session that made a change. This overrides
  any default attribution trailer. A change *about* such a feature may still name it.

## Step 3 — Write and show it

Write the raw message to `commit-message.txt` (no code fences or preamble), show its contents,
and give the command to commit it:

```bash
git add -A -- . ':!commit-message.txt' && git commit -F commit-message.txt && rm -f commit-message.txt
```
