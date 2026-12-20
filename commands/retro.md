---
name: retro
description: End-of-session review. Audits what was learned and where friction occurred,
  persists useful knowledge to the right location, and reports a summary.
---

# Session Wrap-Up

Work through the four steps below in order. Auto-apply all changes without asking for
approval on each one. Present a single consolidated report at the end.

---

## Step 1 — Audit

Scan the full conversation and build a candidate list across four categories:

- **Knowledge** — Facts about the app, TcEx framework, or environment that weren't in any
  CLAUDE.md or agent file at the start of the session (API gotchas, app_spec.yml quirks,
  framework behaviors, design decisions)
- **Conventions** — Patterns, naming rules, or standards established or discovered during
  the session (e.g. how a specific action method should be structured, output variable naming)
- **Friction** — Mistakes made (and corrected), steps that had to be repeated, or things
  the user had to ask for explicitly that should have been automatic
- **Automation candidates** — Recurring manual workflows that could become a command, hook,
  or reference doc

Hold the candidate list internally — do not output it yet.

---

## Step 2 — Filter

For each candidate, apply these tests before acting. Drop anything that fails.

1. **Already documented?** Read `CLAUDE.md`, `CLAUDE.local.md`, and the relevant tcex plugin
   agent files in `${CLAUDE_PLUGIN_ROOT}/agents/` that could cover this. If the content is
   already captured, drop it — do not duplicate.

2. **Ephemeral?** One-time operational steps, debug output, or context that only applies
   to this session → drop it.

3. **Worth persisting?** Would a future session be meaningfully better if this were
   written down? If the answer is no or uncertain, drop it.

What survives all three tests is the action list.

---

## Step 3 — Classify & Apply

For each item on the action list, pick one destination. Write project-side destinations
immediately; **never edit the installed tcex plugin** (anything under `${CLAUDE_PLUGIN_ROOT}`) —
it is a read-only cache that the next plugin update overwrites.

| Destination | Use for |
|---|---|
| **`CLAUDE.md`** | Project-wide rules, app structure decisions, and gotchas relevant to any agent or session |
| **`CLAUDE.local.md`** | App-specific learnings that apply to this app only, plus personal/private context — local paths, current focus, WIP notes that should not be committed |
| **Project memory** | Narrow, session-specific insights too specific for any of the above |
| **Upstream proposal** (draft only — do not write to the plugin) | Improvements to the shared tcex plugin itself, i.e. anything that belongs in a plugin agent (`agents/orchestrator.md`, `agents/spec-specialist.md`, `agents/migrator.md`, `agents/engineer.md`) or a plugin reference (`references/tcex/`, `references/code/`) |

When deciding between a **project file** and an **upstream proposal**: ask "would every TcEx
app benefit from this?" If it only matters for this app, put it in `CLAUDE.md` (shared with
the team) or `CLAUDE.local.md` (app-specific or private). If it is a general routing rule,
app_spec.yml quirk, migration pattern, TcEx 4 coding convention, or TcEx reference fact, draft
an upstream proposal — and, when the current app needs it before the plugin is updated, also
record it in `CLAUDE.local.md` so the next session has it.

For each **upstream proposal**, draft the change as text in the Step 4 report: the target file
(path relative to the plugin root) and the exact text to add or change. For the target, agent
files contain behavioral rules ("always do X", "never do Y"); reference files contain facts and
lookup tables (field schemas, type mappings, CLI flags). The user raises it at
https://github.com/ThreatConnect-Inc/tcex-dot-claude (issue or pull request); it reaches this
project when the plugin is updated (`claude plugin marketplace update tcex-dot-claude`).

Writing guidelines:
- Be concise and concrete — prefer a two-line rule with an example over a five-sentence
  paragraph
- Do not pad entries to seem thorough
- Do not commit the changes — leave committing to the user

---

## Step 4 — Report

Present a summary in three sections, one line per entry (omit **Proposed upstream** when it
is empty):

**Applied:**
1. ✅ [Category] Brief description → [Destination] what was added or changed

**Proposed upstream** (tcex plugin — not applied; raise at https://github.com/ThreatConnect-Inc/tcex-dot-claude):
1. 📤 [Category] Brief description → [plugin file] followed by the drafted text

**Skipped:**
1. ⏭️ Brief description → reason (already documented / ephemeral / not worth persisting)

If the session was short or routine with nothing that passes the Step 2 filters, say so
and stop.
