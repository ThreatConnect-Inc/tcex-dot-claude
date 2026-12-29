# tcex — ThreatConnect Exchange App Framework

## What It Is

`tcex` is the Python framework that all ThreatConnect Exchange apps are built on. It provides the runtime environment, API access, input handling, logging, session management, and exit handling that apps need to run inside the ThreatConnect platform.

**Versions:** TcEx 4 (`tcex>=4.0.0,<4.1.0`, Pydantic 1) and TcEx 5 (`tcex>=5.0.0,<5.1.0`, Pydantic 2). TcEx 5 is TcEx 4 on Pydantic 2: the app-facing API described here (`self.in_`, outputs, exit, session, `tcex.input.field_type`) is the same; what differs is the app's own pydantic code (`app_inputs.py`). New apps are TcEx 5; their templates come from the tcex-app-templates `v3` branch (`tcex init --branch v3`).
**Source:** `deps/tcex` when it matches the app's tcex major; for a TcEx 2/3 → 4 migration, the read-only `.claude/cache/tcex4-ref/tcex` — see *TcEx Reference Resolution* in `CLAUDE.md`.
**Install:** `pip install tcex`
**Python:** 3.11+
**Key deps:** pydantic, requests, redis, pyyaml, arrow

## Core Class: `TcEx`

The main entry point. Instantiated once at app startup and provides access to everything.

```python
from tcex import TcEx

tcex = TcEx()
```

### What it provides:

| Property | Type | Purpose |
| :------- | :--- | :------ |
| `tcex.inputs` | `Input` | All app inputs (config, params, resolved variables) |
| `tcex.log` | `TraceLogger` | Logger instance |
| `tcex.session.external` | `ExternalSession` | HTTP session for vendor API calls |
| `tcex.session.tc` | `TcSession` | HTTP session for ThreatConnect API calls (pre-authenticated) |
| `tcex.api.tc` | `TC` | ThreatConnect API wrapper (v2, v3, transforms) |
| `tcex.exit` | `Exit` | App exit handling with exit codes and messages |
| `tcex.app` | `App` | App utilities (playbook, key-value store, token, file ops) |
| `tcex.util` | `Util` | General utilities |

## Registry

`tcex` uses a service registry pattern. Services are registered at startup and can be accessed globally:

```python
from tcex.registry import registry

# Access registered services by type
inputs = registry.inputs        # Input instance
logger = registry.logger        # Logger instance
session_tc = registry.session_tc  # TC API session
```

The registry supports:
- **Services**: Direct instances (`registry.add_service(Type, instance)`)
- **Factories**: Callables that create instances on demand (`registry.add_factory(Type, callable)`)
- **Providers**: Classes with `@registry.factory` decorated methods
- **Singletons**: Factories that are called once and cached

## Input Handling

`tcex.inputs` manages all app configuration:

```python
# Access the resolved input model (all variables resolved)
model = tcex.inputs.model

# Access raw contents (unresolved)
contents = tcex.inputs.contents

# Access TC-specific inputs only
tc_model = tcex.inputs.model_tc
```

### How inputs flow:
1. Config dict and/or config file are loaded
2. Encrypted file params from the platform are decrypted and merged
3. Pydantic models validate and type the inputs
4. TC/playbook variables are resolved (keychains, file references, playbook outputs)

### Adding custom input models:
Apps extend the base input model with their own fields:

```python
from pydantic import BaseModel

class AppInputs(BaseModel):
    api_key: str
    confidence: str = "Inherit from Google TI"
    rating: str = "Inherit from Google TI"

tcex.inputs.add_model(AppInputs)
# Now tcex.inputs.model.api_key works
```

## External HTTP Sessions (Vendor API Calls)

`ExternalSession` extends `requests.Session` with built-in retry, rate limiting, and 429 handling.

```python
session = tcex.session.external

# Set base URL for all requests
session.base_url = "https://api.vendor.com/v1"

# Configure rate limiting using vendor's headers
session.rate_limit_config(
    limit_remaining_header="X-RateLimit-Remaining",
    limit_reset_header="X-RateLimit-Reset",
    remaining_threshold=5,
)

# Configure retry behavior
session.retry(
    retries=3,
    backoff_factor=0.3,
    status_forcelist=[500, 502, 504],
)

# Make requests (base_url is prepended automatically)
response = session.get("/indicators", params={"limit": 100})
```

### Built-in features:
- **Retry**: Configurable retries with backoff on 500/502/504 (default: 3 retries, 0.3 backoff)
- **Rate limiting**: Automatic throttling based on `X-RateLimit-Remaining` / `X-RateLimit-Reset` headers
- **429 handling**: Automatic retry on Too Many Requests with `Retry-After` header support
- **Curl logging**: Failed requests are logged as curl commands for debugging
- **Proxy support**: Proxy configuration from platform settings is applied automatically

### Custom 429 handler:
```python
def my_429_handler(response):
    """Return seconds to wait."""
    return float(response.headers.get("Retry-After", 60))

session.too_many_requests_handler = my_429_handler
```

## ThreatConnect API Sessions

`TcSession` is pre-authenticated for ThreatConnect API calls:

```python
session_tc = tcex.session.tc

# v2 API
response = session_tc.get("/v2/indicators")

# v3 API
response = session_tc.get("/v3/indicators")
```

## ThreatConnect API Wrapper

Higher-level access to TC API objects:

```python
tc = tcex.api.tc

# v3 API (preferred)
v3 = tc.v3

# v2 API (legacy, still used for some operations)
v2 = tc.v2
```

### TI Transform

The transform system maps vendor data to ThreatConnect batch format. This is the core of how TIE apps convert vendor data.

```python
# Define transforms for mapping vendor fields to TC objects
group_transform = tc.group_transform({
    "applies_to": ["report"],
    "source_field": "title",
    "target_field": "name",
})

indicator_transform = tc.indicator_transform({
    "applies_to": ["ip"],
    "source_field": "ip_address",
    "target_field": "summary",
})

# Apply transforms to vendor data
ti = tc.ti_transform(vendor_data_dict, [group_transform, indicator_transform])

# Batch transform a list
ti_list = tc.ti_transforms(vendor_data_list, transforms)
```

## Logging

`tcex` provides a `TraceLogger` (extends Python's standard logger with a TRACE level):

```python
tcex.log.trace("Very detailed debug info")  # TRACE level (below DEBUG)
tcex.log.debug("Debug info")
tcex.log.info("Normal operation")
tcex.log.warning("Something to watch")
tcex.log.error("Something failed")
```

The logger automatically:
- Writes to rotating log files in `tc_log_path`
- Optionally sends logs to TC's API logging endpoint
- Filters sensitive values from log output (`SensitiveFilter`)
- Log level is controlled by `tc_log_level` platform setting

## Exit Handling

Apps must exit with proper exit codes:

```python
from tcex.exit.exit import ExitCode

# Success
tcex.exit.exit(ExitCode.SUCCESS, "Ingestion complete: 42 indicators created")

# Failure
tcex.exit.exit(ExitCode.FAILURE, "API authentication failed")

# Partial failure (not valid for playbook apps — auto-converts to SUCCESS)
tcex.exit.exit(ExitCode.PARTIAL_FAILURE, "3 of 10 jobs failed")

# Hard failure
tcex.exit.exit(ExitCode.HARD_FAILURE, "Critical configuration error")
```

Exit codes:
| Code | Name | Meaning |
| :--- | :--- | :------ |
| 0 | SUCCESS | App completed successfully |
| 1 | FAILURE | App failed |
| 3 | PARTIAL_FAILURE | Some operations succeeded, some failed (not for playbook apps) |
| 4 | HARD_FAILURE | Unrecoverable error |

The exit message (last 255 chars) is written to `message.tc` and displayed in the TC platform.

## App Utilities

### Playbook (for Playbook apps)
```python
playbook = tcex.app.playbook

# Read input variables
value = playbook.read.variable("#App:1234:output!String")

# Write output variables
playbook.output.process()
```

### Key-Value Store
```python
kvstore = tcex.app.key_value_store
redis_client = registry.redis_client
```

### File Operations
```python
file_ops = tcex.app.file_operation
# Access tc_out_path, tc_temp_path for file I/O
```

### Token Management
```python
token = tcex.app.token
# Handles TC API token renewal automatically
```

## Package Structure

```
tcex/
├── tcex.py              # TcEx main class
├── registry.py          # Service registry (global singleton)
├── api/
│   └── tc/
│       ├── tc.py        # TC API wrapper
│       ├── ti_transform/  # Vendor-to-TC data transform system
│       ├── v2/          # TC API v2 endpoints
│       └── v3/          # TC API v3 endpoints
├── app/
│   ├── app.py           # App utilities
│   ├── config/          # install.json parsing
│   ├── key_value_store/ # Redis/TC KV store
│   ├── playbook/        # Playbook variable I/O
│   ├── service/         # Service app base classes (API, trigger, webhook)
│   └── token/           # TC API token management
├── exit/
│   └── exit.py          # Exit codes and message handling
├── input/
│   ├── input.py         # Input loading, resolution, validation
│   ├── field_type/      # Custom pydantic field types (Sensitive, etc.)
│   └── model/           # Pydantic input models per app type
├── logger/
│   ├── logger.py        # Logger setup (rotating files, API handler)
│   ├── trace_logger.py  # TRACE level extension
│   └── sensitive_filter.py  # Filters secrets from logs
├── requests_external/
│   ├── external_session.py  # ExternalSession (vendor API calls)
│   └── rate_limit_handler.py  # Rate limiting via X-RateLimit headers
├── requests_tc/         # TcSession (TC API calls, pre-authenticated)
└── util/                # General utilities (datetime, encryption, etc.)
```

## Related Tools

- **tcex-cli** (installed in the project `.venv` — dev toolchain; the `tcex` console script, package `tcex_cli`): CLI for managing apps — init, update, package, deploy, spec-tool. See `tcex-cli.md`.
- **tcex-app-templates** (no local path — downloaded by `tcex update` from GitHub: `https://github.com/ThreatConnect-Inc/tcex-app-templates`, `v2` branch): project templates for all app types
- **tcspec** alias: `tcex spec-tool --install-json --job-json --layout-json --readme-md --tcex-json --overwrite` — regenerates derived files from app_spec.yml
