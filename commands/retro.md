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

1. **Already documented?** Read `CLAUDE.md` and the relevant agent files in `.claude/agents/`
   that could cover this. If the content is already captured, drop it — do not duplicate.

2. **Ephemeral?** One-time operational steps, debug output, or context that only applies
   to this session → drop it.

3. **Worth persisting?** Would a future session be meaningfully better if this were
   written down? If the answer is no or uncertain, drop it.

What survives all three tests is the action list.

---

## Step 3 — Classify & Apply

For each item on the action list, pick one destination and write it immediately:

| Destination | Use for |
|---|---|
| **`CLAUDE.md`** | Project-wide rules, app structure decisions, and gotchas relevant to any agent or session |
| **`.claude/agents/tcex-orchestrator.md`** | Routing rules, coordination patterns, or multi-specialist workflow decisions |
| **`.claude/agents/tcex-configuration-specialist.md`** | app_spec.yml field quirks, spec-tool behaviors, validation rules |
| **`.claude/agents/tcex-migration-specialist.md`** | Migration patterns, deprecated API discoveries, TcEx version-specific gotchas |
| **`.claude/agents/tcex-playbook-app-engineer.md`** | TcEx 4 implementation patterns, coding conventions, anti-patterns discovered |
| **`.claude/references/tcex/`** | Factual TcEx reference content (framework APIs, CLI flags, spec schema details) |
| **`.claude/references/code/`** | Language or testing reference content applicable across apps |
| **`CLAUDE.local.md`** | Personal/private context — local paths, current focus, WIP notes that should not be committed |
| **Project memory** | Narrow, session-specific insights too specific for any of the above |

When deciding between **`CLAUDE.md`** and an **agent file**: ask "which agents need this?"
If only one specialist needs it (e.g. only the configuration specialist needs a particular
app_spec.yml rule), put it in that agent's file. If multiple agents or the orchestrator
need it, put it in `CLAUDE.md`.

When deciding between an **agent file** and a **reference file**: agent files contain
behavioral rules ("always do X", "never do Y"). Reference files contain facts and lookup
tables (field schemas, type mappings, CLI flags). If it's a rule, it belongs in an agent
file. If it's a fact an agent should look up, it belongs in a reference file.

Writing guidelines:
- Be concise and concrete — prefer a two-line rule with an example over a five-sentence
  paragraph
- Do not pad entries to seem thorough
- Do not commit the changes — leave committing to the user

---

## Step 4 — Report

Present a summary in two sections, one line per entry:

**Applied:**
1. ✅ [Category] Brief description → [Destination] what was added or changed

**Skipped:**
1. ⏭️ Brief description → reason (already documented / ephemeral / not worth persisting)

If the session was short or routine with nothing that passes the Step 2 filters, say so
and stop.
