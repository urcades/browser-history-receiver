# Adding a browser

The exporter converts each browser's native history database into one common
visit shape. Adding a browser normally requires a database path, a reader, and
tests; the sender/receiver protocol does not change.

## Normalized visit format

Every reader returns records containing:

```python
{
    "url": "https://example.com/page",
    "title": "Example",
    "timestamp": "2026-07-15T12:00:00+00:00",
    "unix_timestamp": 1784116800.0,
}
```

`unix_timestamp` is internal bookkeeping and is removed before transmission.
`read_browser_history()` adds the browser identifier. Optional fields such as
Safari's `device_origin` are preserved in the webhook payload.

## Chromium-family browsers

Chrome, Dia, and Arc share the Chromium history schema. For another
Chromium-based browser:

1. Find its active profile's `History` SQLite file.
2. Add a stable lowercase identifier and path to `BROWSER_PATHS` in
   `client/exporter.py`.
3. Route that identifier through `read_chrome_history()`.
4. Add it to the `browsers` array in the client configuration.

A typical macOS path looks like:

```python
"my-browser": Path.home()
    / "Library/Application Support/My Browser/User Data/Default/History"
```

Some browsers use `Profile 1` rather than `Default`. Prefer explicit profile
configuration or deterministic discovery; do not silently combine unrelated
profiles under one state cursor.

## Browsers with another schema

Implement a dedicated reader when the schema or timestamp epoch differs:

```python
def read_my_browser_history(db_path: Path, since_timestamp: float) -> list[dict]:
    temp_db = copy_locked_db(db_path)
    if not temp_db:
        return []
    # Open the copied SQLite database read-only, query visits newer than
    # since_timestamp, normalize timestamps to UTC, then remove the temp copy.
```

Follow these invariants:

- Never query a live browser database directly; use `copy_locked_db()`.
- Query strictly newer visits so successful batches are not replayed forever.
- Order results oldest-to-newest and cap each read to a bounded batch.
- Convert native timestamps to both UTC ISO 8601 and Unix seconds.
- Close SQLite connections and remove temporary files on every error path.
- Do not advance state when delivery fails.
- Keep browser identifiers stable because they are state-file keys.

## Finding the schema safely

Work on a copy of your own browser database and inspect it with SQLite:

```bash
cp "/path/to/History" /tmp/browser-history-copy.sqlite
sqlite3 /tmp/browser-history-copy.sqlite '.tables'
sqlite3 /tmp/browser-history-copy.sqlite '.schema'
```

Do not publish the copied database. Test fixtures should contain invented URLs,
titles, and timestamps only.

## Tests

Add focused tests for:

- native timestamp conversion;
- the `since_timestamp` boundary;
- locked/WAL-backed database copying;
- missing or changed schemas;
- stable browser labeling;
- retry behavior when one receiver fails.

Run the complete suite described in [CONTRIBUTING.md](../CONTRIBUTING.md).
