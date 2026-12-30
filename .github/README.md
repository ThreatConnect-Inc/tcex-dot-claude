# tcex plugin (internal)

This branch installs as its own marketplace, `tcex-dot-claude-internal`:

```bash
claude plugin marketplace add ThreatConnect-Inc/tcex-dot-claude#internal
claude plugin install tcex@tcex-dot-claude-internal
```

To update:

```bash
claude plugin marketplace update tcex-dot-claude-internal
claude plugin update tcex@tcex-dot-claude-internal
```

Check which versions are **installed** with `claude plugin list`. If a copy is still old although
`update` says it is already at the latest version, the plugin is installed at more than one
scope: name the one to update.

```bash
claude plugin update tcex@tcex-dot-claude-internal --scope user   # or: --scope project, from that app
```

Then, in each app, restart Claude Code, **run `/reload-plugins`** (a restart alone does not
always load the new version), and run `/tcex:up`. Its header names the version **running** in
the session, as does `/tcex:checkup`.

Everything else is in the [main README](../README.md). Where it says `tcex-dot-claude`, use
`tcex-dot-claude-internal`. Don't enable both plugins in the same project.
