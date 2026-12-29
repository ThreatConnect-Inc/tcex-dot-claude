# `dev/` — maintainer-only tests for plugin runtime files

Files under `templates/` that run **inside every app** (the API client base class
`templates/api_client/client_abc.py`) are shared by all apps, so a bug there hits every app. Their tests
live here, not in the apps.

```bash
# from the repo root
uv run --python 3.11 --no-project \
  --with 'pytest==8.4.2' --with 'responses==0.26.3' --with 'requests==2.32.5' \
  --with 'typer==0.26.8' --with 'pyyaml==6.0.5' \
  pytest dev/tests -q
```

- `dev/tests/test_client_abc.py` — retries (429 `Retry-After` seconds and HTTP-date, 5xx backoff,
  connection errors, no retry on TLS errors, library-owned retries), error mapping and messages,
  credential masking (errors and logs), auth strategies (header, query, bearer, basic, OAuth2
  client credentials with refresh on 401), the `_send` override for vendor libraries, and the
  three paginators.

- `dev/tests/test_skill_scripts.py` — `up --check` (reports, writes nothing), release detection,
  the package-contents gate, and the job `owner` variable rule. Run it after changing those scripts.

- `dev/tests/test_harness_logs.py` — the harness empties `log/tests/` for a test run, never for
  `--collect-only` and other listing options. Run it after changing `templates/tests/_tcex.py`.

Run it before changing `templates/api_client/client_abc.py`, and bump `CLIENT_ABC_VERSION` with every change
(apps detect drift by content; the version tells the user what changed). Also check the file
still passes an app's ruff config (copy it to `<scratch>/api_client/client_abc.py` next to an app's
`pyproject.toml` and run `ruff check api_client/`), and against a real tcex `ExternalSession` on TcEx 4
and TcEx 5 when the transport code changes.

This folder ships with the plugin (everything tracked does) but nothing loads it at runtime.
