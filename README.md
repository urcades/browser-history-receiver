# Browser History Receiver

A self-hosted pipeline for exporting browser history from macOS to one or more
private receivers. The receiver persists visits as JSONL and optionally exposes
bounded, read-only history queries over the Model Context Protocol (MCP).

> [!WARNING]
> Browser history is sensitive personal data. This project is intended for
> private, authenticated deployments. Read [SECURITY.md](SECURITY.md) before
> exposing a receiver to any network.

## How it works

```text
macOS browser databases
        │
        ▼ every 15 minutes
client/exporter.py
        │ signed JSON webhook; one independent cursor per receiver
        ├───────────────────────┐
        ▼                       ▼
receiver A                  receiver B
        │
        ├── state/browser-history.jsonl
        ├── POST /webhook/browser_history
        └── /mcp (optional, read-only)
```

The client copies each SQLite database before reading it, exports only visits
newer than its saved cursor, deduplicates near-simultaneous visits, signs the
exact JSON body with HMAC-SHA256, and advances a receiver's cursor only after
that receiver acknowledges the batch.

## Features

- Chrome, Dia, Arc, Safari, and discovered Safari profiles on macOS
- Multiple receivers with independent retry state
- HMAC-SHA256 webhook authentication
- Append-only JSONL history storage
- Read-only Streamable HTTP MCP tools and resource
- No third-party client dependencies
- Launchd scheduling for the macOS exporter

## Requirements

### Sender

- macOS
- Python 3.9 or newer
- Full Disk Access when exporting Safari history

### Receiver

- Python 3.10 or newer
- A writable state directory
- Network connectivity from each sender

The receiver's Python dependencies are listed in `server/requirements.txt`.

## Quick start

### 1. Create receiver configuration

Generate a long random secret:

```bash
openssl rand -hex 32
```

Copy the example configuration and replace its placeholder with that secret:

```bash
cp server/config.example.json server/config.json
chmod 600 server/config.json
```

Never commit `server/config.json`.

### 2. Start the receiver

```bash
cd server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python server.py --config config.json --host 0.0.0.0 --port 8082
```

Check it locally:

```bash
curl http://127.0.0.1:8082/health
```

The receiver stores data beneath `~/.claude-mind` by default for compatibility
with its original deployment. Set `BROWSER_HISTORY_DATA_PATH` to use a neutral
location:

```bash
export BROWSER_HISTORY_DATA_PATH="$HOME/.local/share/browser-history-receiver"
```

`SAMARA_MIND_PATH` and `MIND_PATH` remain supported as legacy aliases.

### 3. Install the sender

From the project root on the Mac whose history you want to export:

```bash
./client/install.sh \
  --id home-receiver \
  --url http://receiver-host:8082/webhook/browser_history \
  --secret '<the-same-webhook-secret>'
```

The installer places the exporter under `/Users/Shared/.claude-client/`, writes
`~/.claude-client/config.json` with mode `0600`, and loads a launchd agent that
runs every 15 minutes.

Run one manual export before relying on the schedule:

```bash
python3 /Users/Shared/.claude-client/browser-history-exporter/exporter.py
```

Receiver configuration lives in `~/.claude-client/config.json`:

```json
{
  "receivers": [
    {
      "id": "home-receiver",
      "webhook_url": "http://receiver-host:8082/webhook/browser_history",
      "webhook_secret": "replace-with-the-shared-secret"
    }
  ],
  "browsers": ["dia", "safari", "chrome"],
  "poll_interval_min": 15,
  "device_name": "my-mac"
}
```

Receiver IDs must be unique and stable: each ID owns a separate delivery
cursor. Put an existing receiver first when migrating from the legacy
top-level `webhook_url` configuration.

## Multiple receivers

Add another object to `receivers`, using that receiver's own URL and secret.
Each destination advances independently. A temporarily unavailable receiver
retries from its own cursor without causing successful receivers to replay the
same batch.

A newly added receiver starts with the history still available in each browser
and catches up in batches of at most 1000 visits per browser per run.

## MCP access

The receiver can expose its stored history to MCP clients. Configure a separate
credential and an allowlist of HTTP `Host` values:

```bash
export MCP_BEARER_TOKEN="$(openssl rand -hex 32)"
export MCP_ALLOWED_HOSTS="receiver-host:8082"
```

Connect a Streamable HTTP MCP client to:

```text
http://receiver-host:8082/mcp
Authorization: Bearer <MCP_BEARER_TOKEN>
```

Available tools:

- `recent_history`
- `search_history`
- `domain_summary`
- `visits_for_domain`

The `browser-history://recent` resource contains at most 200 visits from the
preceding 24 hours. Tool results are capped at 500 records. MCP access fails
closed when its bearer token is unset.

## Supported browsers

| Browser | Reader | Default database |
|---|---|---|
| Dia | Chromium | `~/Library/Application Support/Dia/User Data/Default/History` |
| Chrome | Chromium | `~/Library/Application Support/Google/Chrome/Default/History` |
| Arc | Chromium | `~/Library/Application Support/Arc/User Data/Default/History` |
| Safari | Safari/Core Data | `~/Library/Safari/History.db` |
| Safari profiles | Safari/Core Data | Auto-discovered under Safari's container |

See [Adding a browser](docs/adding-a-browser.md) for the normalized visit
contract, Chromium adapter instructions, schema investigation workflow, and
testing requirements.

## Authentication contract

The sender posts JSON to `/webhook/browser_history` with:

```text
X-Hub-Signature-256: sha256=<HMAC-SHA256 of the exact request body>
```

The receiver refuses browser-history requests when no non-placeholder secret is
configured. Configuration precedence is:

1. `--config` or `WEBHOOK_CONFIG_PATH`
2. the legacy credential helper, when present
3. `WEBHOOK_SECRET_BROWSER_HISTORY`

The webhook and MCP credentials are separate by design.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for the test and validation commands.

## Project layout

```text
client/       macOS exporter, installer, launchd template, and tests
server/       FastAPI webhook receiver, MCP interface, and tests
docs/         extension guides
```

## Status

This is a small pre-1.0 project. Its wire format and state files are intentionally
simple, but compatibility is not yet guaranteed between every revision. Back up
receiver state before upgrading.

## License

Distributed under the [MIT License](LICENSE).
