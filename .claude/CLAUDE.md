# CLAUDE.md — tcex-dot-claude template (developer memory)

You are working in the **tcex-dot-claude template repository itself**, not a TcEx App. This file
is the template's own developer memory and is **not** part of any host project.

It is committed so teammates who clone this repo to work on the template get the dev guide
auto-loaded. It is safe downstream: the template installs into a consumer at `<app>/.claude/`, so
this file lands two levels deep at `<app>/.claude/.claude/CLAUDE.md`, which Claude never
auto-loads (only a one-level `.claude/CLAUDE.md` is a recognized memory path). If you are seeing
this inside a deployed app, ignore it — it has nothing to do with building the app.

Full authoring guide:

@../CONTRIBUTING.md
