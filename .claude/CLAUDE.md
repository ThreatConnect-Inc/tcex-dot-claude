# CLAUDE.md — tcex-dot-claude template (developer memory)

You are working in the **tcex-dot-claude template repository itself**, not a TcEx App. This file
is the template's own developer memory and is **not** part of any host project.

It is committed so teammates who clone this repo to work on the template get the dev guide
auto-loaded (Claude loads this one-level `.claude/CLAUDE.md`, which then `@`-imports CONTRIBUTING).
**Downstream it is NOT inert** — the original assumption that a two-levels-deep
`<app>/.claude/.claude/CLAUDE.md` is never auto-loaded turned out to be wrong; Claude *does* load it
in a deployed app, pulling in `CONTRIBUTING.md` too. So the deployed `settings.json` suppresses both
via `claudeMdExcludes` (`**/.claude/.claude/CLAUDE.md`, `**/.claude/CONTRIBUTING.md`). If you are
seeing this inside a deployed app, ignore it — it has nothing to do with building the app, and a
`claudeMdExcludes` entry should be keeping it out of context.

Full authoring guide:

@../CONTRIBUTING.md
