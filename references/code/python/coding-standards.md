# Python Coding Standards

## Design Philosophy

- Prefer object-oriented design. Encapsulate related behavior into classes rather than scattering functions across modules.
- Favor composition over inheritance when the relationship isn't clearly "is-a".
- Keep classes focused on a single responsibility.

## No Customer Names

Never put a customer's name, domain, tenant ID, hostname, or data in code, comments,
identifiers, messages, tests, fixtures, or docs. Use invented values such as `Acme` and
`example.com`.

## Logging

Normalize all log messages using consistent `key=value` pairs in f-strings. Messages should be structured and searchable.

```python
# Good - structured key=value, consistent and searchable
self.log.info(f"action=process_indicators, indicator_type={indicator.type}, count={len(results)}, duration_ms={elapsed}")

# Good - feature/event/action pattern for pipeline operations
self.tcex.log.info(f"event=convert, action=process-report, record_count={len(content)}")

# Good - simple message where structure isn't needed
self.log.info(f"Starting {self.service_name} v{self.version}")

# Bad - freeform strings with embedded data (not searchable, inconsistent)
self.log.info(f"Finished processing {len(results)} indicators of type {indicator.type}")
```

### Logging Conventions

- Use `key=value` pairs separated by commas for structured messages
- Always include an `action` or `event` key to identify what is happening
- Use consistent key names across the codebase (e.g., always `duration_ms`, never `elapsed` or `time_taken`)
- Use appropriate log levels:
  - `DEBUG`: Internal state useful during development
  - `INFO`: Normal operational events (job started, completed, counts)
  - `WARNING`: Recoverable issues (retries, fallbacks, deprecations)
  - `ERROR`: Failures that need attention but don't crash the process
  - `CRITICAL`: Process cannot continue
- Include contextual identifiers where available (job_id, indicator_id, batch_id, etc.)

```python
# Error logging with context
self.log.error(f"action=batch_upload, job_id={job.id}, status=failed, error={e}, batch_size={len(batch)}")

# Warning with context
self.log.warning(f"action=download, event=rate_limit_hit, object_id={gti_object_id}, type={indicator_type}")
```

## Comments and Docstrings

### Docstrings

Focus docstrings on what the function does and include example inputs/outputs when it aids understanding. Skip Args/Returns boilerplate — type hints cover that.

```python
def normalize_indicator(raw_value: str, indicator_type: str) -> str:
    """Normalize an indicator value to its canonical form.

    Examples:
        >>> normalize_indicator("  192.168.1.1  ", "ip")
        "192.168.1.1"
        >>> normalize_indicator("EXAMPLE.COM", "domain")
        "example.com"
        >>> normalize_indicator("ABC123def", "md5")
        "abc123def"
    """
```

Keep the function body itself sparse on comments. The code should be readable on its own. If you need a comment to explain what a block does, consider extracting it into a well-named method instead.

### Inline Comments

Use inline comments only when they provide genuine value:

```python
# Good - explains WHY, not what
timeout = 30  # vendor API returns 504 beyond 30s

# Good - clarifies non-obvious behavior
results.sort(key=lambda r: r.confidence, reverse=True)  # highest confidence first for dedup

# Bad - restates the code
count = len(items)  # get the count of items
```

## Strings

- Prefer f-strings for all string formatting.
- Avoid `.format()` and `%` style formatting.

```python
# Good
message = f"Processing {len(batch)} indicators for job {job.id}"

# Bad
message = "Processing {} indicators for job {}".format(len(batch), job.id)
message = "Processing %d indicators for job %s" % (len(batch), job.id)
```

## Type Hints

Use type hints on all public method signatures. Internal/private helpers can omit them if the types are obvious from context.

```python
def process_batch(
    self,
    indicators: list[dict[str, Any]],
    batch_size: int = 500,
) -> BatchResult:
```

## Error Handling

- Catch specific exceptions, not bare `except`.
- Raise meaningful exceptions with context. Don't swallow errors silently.
- Use custom exception classes when the caller needs to distinguish error types.
- **Always put the traceback in the log message inside `except` blocks** — `log.error(f'...\n{traceback.format_exc()}')` — never `log.exception`. TcEx sends only the message to the platform (a `log.exception` traceback is lost there) and masks secrets only in the message (that traceback reaches `app.log` unmasked). This applies even when the exception is "expected" or handled locally without re-raising.
- **Never use `try/except/pass`** — silent suppression hides failures and makes bugs impossible to trace. When suppressing an exception is genuinely necessary, use `contextlib.suppress()` instead so the intent is explicit and reviewable.

### User-facing error messages — self-service convention

This governs the **user-facing message** an app surfaces (e.g. `self.tcex.exit.exit(1, msg)`), which
is a separate concern from the in-`except` logging rule above: the user-facing message follows this
convention **and** the block still logs `traceback.format_exc()`. The two are
complementary — the prefix below does **not** replace the traceback in the log.

When a failure is something the **user** controls — bad input, malformed data, a missing field, a
wrong URL/path, an auth/credential/config problem — the message must let them fix it without
contacting support:

- **Prefix, verbatim:** `[Action Required] An error occurred that could be a configuration issue: Validate ` followed by the concrete thing to validate.
- **Surface at error severity** — exit code 1 via the app's exit mechanism. Never downgrade a
  user-addressable failure to a warning; operators ignore warnings.
- **Directive "Validate …" phrasing; no "Please"** — this is a technical feature, not conversational.
- **Name the input and value** — quote the ThreatConnect UI label (e.g. `'Vault URL'`, `'Vault Token'`)
  and include the offending value where available. State only causes the code can actually
  distinguish (narrow a broad `except` first, or keep the validation target general).
- **Boundary — internal / non-user-addressable errors do NOT use this prefix.** Keep a generic
  user message and log `traceback.format_exc()`.

```python
# Good — user-addressable: actionable exit message + traceback captured
try:
    client = hvac.Client(url=in_.vault_url, token=in_.vault_token.value)
except hvac.exceptions.Forbidden:
    self.tcex.log.error(f'action=vault_connect, status=forbidden\n{traceback.format_exc()}')
    self.tcex.exit.exit(
        1,
        "[Action Required] An error occurred that could be a configuration issue: "
        f"Validate the 'Vault Token' input grants access to \"{in_.vault_url}\".",
    )
```

```python
# Good — traceback is captured; re-raising after logging
try:
    response = self.client.get(endpoint)
    response.raise_for_status()
except requests.HTTPError:
    log.error(f'action=fetch_indicators, endpoint={endpoint}\n{traceback.format_exc()}')
    ex_msg = f'Failed to fetch indicators from {endpoint}'
    raise VendorAPIError(ex_msg)

# Good — handled locally, no re-raise; traceback still captured
try:
    value = risky_parse(raw)
except ValueError:
    log.warning(f'action=parse, using default value\n{traceback.format_exc()}')
    value = DEFAULT_VALUE

# Bad — traceback is lost
try:
    response = self.client.get(endpoint)
except requests.HTTPError as e:
    log.error('Fetch failed: %s', e)

# Bad — silently swallows the error
try:
    response = self.client.get(endpoint)
except Exception:
    pass

# Bad — try/except/pass, even with a specific exception type
try:
    os.remove(tmp_path)
except FileNotFoundError:
    pass

# Good — use contextlib.suppress when suppression is genuinely necessary
import contextlib
with contextlib.suppress(FileNotFoundError):
    os.remove(tmp_path)
```

## Naming

- Classes: `PascalCase`
- Functions/methods/variables: `snake_case`
- Constants: `UPPER_SNAKE_CASE`
- Private methods/attributes: `_leading_underscore`
- Name things for what they represent, not their type (e.g., `indicators` not `indicator_list`)

## Structure

- One class per file when the class is substantial. Small related classes can share a file.
- Group imports: stdlib, third-party, local (enforced by isort/ruff).
- Use `__init__.py` to define the public API of a package. Keep it minimal.
- Prefer dataclasses or Pydantic models for data structures over raw dicts.

## Pydantic

**Version note:** tcex < 5 uses Pydantic v1. tcex >= 5 uses Pydantic v2. Check the project's tcex version before writing model code.

- Use Pydantic models for all structured configuration and input data.
- Define validators with `@validator` (v1) or `@field_validator` (v2) for parsing external input formats into internal types.
- Use `Field(default=...)` for defaults, not class-level assignments when metadata is needed.
- Inherit from a base model when multiple models share fields. Keep the hierarchy shallow.
- For v1: use `class Config` with `extra = Extra.forbid` or `Extra.allow`. For v2: use `model_config = ConfigDict(...)`.
- For v1: use `@validator('field', pre=True)`. For v2: use `@field_validator('field', mode='before')`.

```python
class AdvancedSettingsModel(BaseModel):
    frequency: int = 1
    max_retries: int = 10
    failure_threshold: timedelta = DEFAULT_FAILURE_THRESHOLD

    @validator('failure_threshold', pre=True)
    def parse_failure_threshold(cls, value: str | float | timedelta) -> timedelta:
        """Convert hours (int/string) or seconds (float from JSON) to timedelta."""
        if isinstance(value, timedelta):
            return value
        if isinstance(value, float):
            return timedelta(seconds=value)
        return timedelta(hours=int(value))


class SettingModel(SettingModelBase):
    """Extend the base — only add vendor-specific fields here."""
    api_key: Sensitive
    confidence: str | None
    rating: str | None
    advanced_settings: AdvancedSettingsModel = Embedded()
```

- Validators should handle the messiness of external input (strings, ints, dicts from JSON) and normalize to clean internal types.
- Use `Sensitive` for secrets — never expose raw key values in logs or error messages.

## Generators and Yield

Use generators for paginated API responses and large data retrieval. Yield individual records rather than collecting everything into a list.

```python
def get_threat_data(self, start_time, end_time, collection_type: str):
    """Yield individual records from a paginated vendor API.

    Examples:
        >>> for record in sdk.get_threat_data(start, end, 'report'):
        ...     process(record)
    """
    more_data = True
    while more_data:
        response = self.session.get(url)
        response.raise_for_status()

        yield from response.json().get('data', [])

        if response.json().get('links', {}).get('next'):
            url = response.json()['links']['next']
        else:
            more_data = False
```

Key conventions:
- Use `yield from` when delegating to an iterable (e.g., a page of results)
- Use `yield` for individual items when you need to transform or filter before yielding
- Callers handle iteration — they can stop early, count, or batch as needed
- Keep pagination logic inside the generator — callers shouldn't know about pages
- For fallback strategies (e.g., try collection endpoint, fall back to download endpoint), chain generators:

```python
def get_indicator_data(self, object_id, indicator_type, start_time, end_time):
    try:
        yield from self.get_via_collection(object_id, indicator_type)
    except TooMuchDataError:
        yield from self.get_via_download(object_id, indicator_type, start_time, end_time)
```

## Testing

- Test class behavior, not implementation details.
- Name tests to describe the expected behavior: `test_normalize_indicator_lowercases_domain`
- Use fixtures for shared setup. Avoid deep test inheritance hierarchies.
