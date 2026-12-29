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

Then restart Claude Code and run `/tcex:up` in each app.

Everything else is in the [main README](../README.md). Where it says `tcex-dot-claude`, use
`tcex-dot-claude-internal`. Don't enable both plugins in the same project.
