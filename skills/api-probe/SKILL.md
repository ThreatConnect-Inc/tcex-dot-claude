---
name: api-probe
description: Make a live call to a vendor API without ever seeing a credential. A probe is a JSON request spec saved in the app at .claude/api-probes/<name>.json, with credentials written only as ${env:NAME}; a script resolves them from the app's .env inside its own process, sends the request, and returns the status, headers, and body with every .env value masked, saving the masked response to .claude/cache/api-probes/. Probes are kept so later agents can re-run them. Read-only (GET/HEAD) unless the user agrees to a write. Use when designing or debugging an app needs real API responses (auth flow, response shape, pagination, errors).
allowed-tools: Bash(.venv/bin/python ${CLAUDE_SKILL_DIR}/*)
---

# API probe — live calls with masked credentials

You never open, read, list, or print `.env`, and you never ask for a credential's value. The
probe script loads `.env` itself, in its own process, and masks every value in what it returns.
So the only thing you need is the variable **name** (for example `VT_API_KEY`); if it is not
set yet, tell the user which name to add to `.env`.

## Step 1 — Write (or reuse) a probe

Probes live in the app at **`.claude/api-probes/<name>.json`** — one file per request, named
for what it does (`lookup_file_hash.json`, `list_indicators_page2.json`). Before writing one,
list that folder: an earlier session may already have the probe you need.

```json
{
  "description": "File report by SHA-256 (design: Lookup Hash action)",
  "method": "GET",
  "url": "https://www.virustotal.com/api/v3/files/{hash}",
  "headers": {"x-apikey": "${env:VT_API_KEY}", "Accept": "application/json"},
  "params": {"relationships": "contacted_domains"},
  "timeout": 30
}
```

- `${env:NAME}` — a credential or account-specific value, resolved from the environment or `.env`.
- `{name}` — a non-secret value passed at run time with `--var name=value` (a hash, an id).
- Body: `"json": {...}` (sent as JSON) or `"data": "..."` (sent as-is).
- Never write a literal secret: the script refuses to run a probe that contains a `.env` value.

**Auth, login steps, TLS, proxy** (optional keys; values may use `${env:NAME}`):

```json
"auth": {"type": "basic", "username": "${env:USER}", "password": "${env:PASS}"}
"auth": {"type": "bearer", "token": "${env:TOKEN}"}
"auth": {"type": "api_key", "in": "header", "name": "x-apikey", "value": "${env:KEY}"}
"auth": {"type": "api_key", "in": "query", "name": "apikey", "value": "${env:KEY}"}
"auth": {"type": "oauth2_client_credentials", "token_url": "https://…/oauth/token",
         "client_id": "${env:CID}", "client_secret": "${env:CSECRET}",
         "scope": "read", "send_as": "basic"}
"steps": [{"name": "login", "method": "POST", "url": "https://…/login",
           "json": {"user": "${env:USER}", "password": "${env:PASS}"},
           "extract": {"token": "body.session_token", "sid": "cookie.sid"}}],
"headers": {"X-Session": "${step:login.token}", "Cookie": "sid=${step:login.sid}"},
"tls": {"verify": false, "ca_bundle": "/path/ca.pem", "client_cert": "${env:CERT}", "client_key": "${env:KEY_FILE}"},
"proxy": "${env:HTTPS_PROXY}"
```

Login steps run first, in order (they may POST: they log in, they do not change vendor data);
`extract` takes `body.<dotted.path>`, `header.<Name>`, or `cookie.<name>`, and later requests use
the value as `${step:<step>.<key>}`. Every extracted value, token, and encoded credential is
masked. This auth code is deliberately **separate from the app's `api_client/`**: a probe is the
independent check of what the real API accepts, so an API client bug cannot hide behind shared code.
Signed requests (HMAC, AWS SigV4, JWT assertions) are not supported by probes.

## Step 2 — Run it

From the app root, exactly as written (no pipes or chains):

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_api_probe.py .claude/api-probes/<name>.json --var hash=<value> --json
```

| Option | Effect |
| :----- | :----- |
| `--var name=value` | fills `{name}` (repeatable) |
| `--allow-write` | permits POST / PUT / PATCH / DELETE — **only after the user agreed** to a call that can change vendor data |
| `--max-body N` | body characters returned (default 20000; the saved file has all of it) |

JSON result: `status`, `reason`, `elapsed_ms`, `url` (masked), `headers` (masked), `body`
(parsed JSON when possible, masked), `masked` (names of masked variables), `truncated`, `saved`
(`.claude/cache/api-probes/<name>.latest.json`). Exit `1` = probe problem (message says which:
missing variable, literal secret, write without `--allow-write`, non-http URL); `2` = the
request failed (DNS, TLS, timeout); `0` = a response arrived, whatever its HTTP status.

## Step 3 — Use the result

- Record what the response proves (field names and types, pagination, error shapes, rate-limit
  headers) in the design or the plan, citing the probe file.
- The saved response is a ready **mock fixture**: the tester can turn it into a `responses`
  mock for mocked tests (strip anything customer-specific first).
- Keep the probe file. `.claude/api-probes/` holds no secrets and is meant to be committed, so
  the next session can re-run the same call; `.claude/cache/` is not committed.
