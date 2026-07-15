# Receiver and MCP server

The receiver accepts signed browser-history batches, appends visits to JSONL,
and exposes bounded, read-only MCP queries over the same history.

For the complete sender/receiver setup, start with the
[project README](../README.md).

## Start

```bash
cp config.example.json config.json
chmod 600 config.json

python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python server.py \
  --config config.json \
  --host 0.0.0.0 \
  --port 8082
```

Use a long random `browser_history` secret in `config.json`. Browser-history
ingestion fails closed with HTTP 503 when no secret is configured.

Configuration can instead come from:

```bash
export WEBHOOK_CONFIG_PATH=/absolute/path/to/config.json
# or, for browser history only:
export WEBHOOK_SECRET_BROWSER_HISTORY='<shared-secret>'
```

The original macOS credential helper remains supported for compatibility.

## Storage

Set a writable data directory:

```bash
export BROWSER_HISTORY_DATA_PATH="$HOME/.local/share/browser-history-receiver"
```

Visits are appended to `state/browser-history.jsonl` beneath that directory.
Compatibility sense-event files are written beneath `system/senses/`.

`SAMARA_MIND_PATH` and `MIND_PATH` remain supported as legacy aliases. Without
an override, the historical default is `~/.claude-mind`.

## Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/webhook/browser_history` | POST | Authenticated browser-history ingestion |
| `/mcp` | POST/GET | Authenticated Streamable HTTP MCP |
| `/health` | GET | Health check |
| `/status` | GET | Registered sources and event count |
| `/webhook/{source_id}` | POST | Legacy generic webhook support |

## MCP

Configure a credential distinct from the webhook secret and allow the hostnames
clients will send in their HTTP `Host` header:

```bash
export MCP_BEARER_TOKEN="$(openssl rand -hex 32)"
export MCP_ALLOWED_HOSTS="receiver-host:8082,receiver.example:443"
```

Register `http://receiver-host:8082/mcp` and send:

```text
Authorization: Bearer <MCP_BEARER_TOKEN>
```

The endpoint exposes:

- `recent_history`
- `search_history`
- `domain_summary`
- `visits_for_domain`
- `browser-history://recent`

MCP requests fail closed with HTTP 401 when the bearer token is unset or wrong.
DNS-rebinding protection remains enabled through `MCP_ALLOWED_HOSTS`.

## Authentication

The exporter signs the exact JSON body using HMAC-SHA256 and sends:

```text
X-Hub-Signature-256: sha256=<hex digest>
```

The receiver compares this digest in constant time with the configured
`browser_history` secret. MCP uses its own bearer token.

## Managed operation

`com.claude.webhook-receiver.plist.template` is retained as a launchd template
from the original deployment. Replace its placeholders and add the required
environment variables before loading it. Linux deployments should use their
normal process supervisor and persist `BROWSER_HISTORY_DATA_PATH`.

## Development

Tests and validation commands are documented in
[CONTRIBUTING.md](../CONTRIBUTING.md).
