---
name: api-client-setup
description: Create a TcEx app's standard api_client/ folder (api_client/__init__.py, the plugin-managed api_client/client_abc.py base class with standard retries, 429 handling, error types, auth strategies, pagination and masking, and the app-owned api_client/client.py), and refresh a drifted client_abc.py after a plugin update. Previews by default; changes only with the user's yes. Use when a new app needs vendor API code, when tcex:up reports SDK drift, or before writing endpoint methods. An app with a micro-SDK submodule or folder uses tcex:api-client-migrate instead.
allowed-tools: Bash(.venv/bin/python ${CLAUDE_SKILL_DIR}/*)
---

# API client setup

Every app has the same layout; only vendor API code goes in it (no TcEx inputs, playbook
outputs, or ThreatConnect mapping):

```
api_client/
  __init__.py   # app-owned: exports Client and the error types
  client_abc.py    # PLUGIN-MANAGED: never edit (a hook blocks it); override in client.py instead
  client.py        # app-owned: class Client(ClientABC) — every endpoint method, in this one file
```

`api_client/client_abc.py`'s module docstring is the API reference: read it before writing `client.py`.

## Commands (from the app root, exactly as written)

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_api_client_setup.py --json          # preview
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_api_client_setup.py --init --vendor "<Vendor>" --base-url <url> --auth <kind> [--auth-name <name>] --json
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_api_client_setup.py --sync --json   # refresh a drifted client_abc.py
```

| `--auth` | Constructor | `--auth-name` |
| :------- | :---------- | :------------ |
| `api_key_header` | `Client(api_key)` | header name, e.g. `x-apikey` |
| `api_key_query` | `Client(api_key)` | query parameter name |
| `bearer` | `Client(token)` | — |
| `basic` | `Client(username, password)` | — |
| `oauth2` | `Client(client_id, client_secret)` (client-credentials grant) | the token URL |
| `none` | `Client()` | — |

Take the vendor, base URL, and auth from the approved design (its API client section) or the probes in
`.claude/api-probes/`. A custom scheme (signed requests, a login call): `--auth none`, then
subclass `TokenAuth` (or `Auth`) in `client.py`. A vendor library that does its own HTTP: override
`_send` in `client.py` (see the docstring).

JSON: `api_client` (`missing` / `current` / `drift` / `no-template`), `api_client_app_version`,
`api_client_plugin_version`, `changed`, `warnings`, `results`. Existing files are never overwritten.

## Flow

1. Preview, show the result, and ask before `--init` or `--sync` (`AskUserQuestion`, recommended
   first; a sub-agent returns the options to its caller instead).
2. After `--init`: the `tcex:api-client` agent writes one method per endpoint in `api_client/client.py`
   (`self.request(..., what='<the data>')` + `self.json_of(...)`), and the app builds the API client
   with `Client.from_tcex(self.tcex, <credentials>, verify=..., ...)`, catching `ApiError`
   subclasses to choose exit messages.
3. After `--sync`: run the test suite (`tcex:test-run`) and commit `api_client/client_abc.py`.

## Rules for client.py

- One method per endpoint the app uses; nothing the app does not call.
- Use `self.request` (never `requests` directly) so retries, errors, and masking apply; pass
  `allow=(404,)` when "not found" is a normal result for that call.
- Paging: `self.paginate_next_link` / `paginate_cursor` / `paginate_offset` (generators).
- Register extra secrets with `self.secret(value)`.
- Override class attributes (`retries`, `retry_statuses`, `timeout`, `exit_message_limit`) or
  methods (`error_detail`, `error_message`, `on_rate_limit`, `_send`) instead of rewriting them.
