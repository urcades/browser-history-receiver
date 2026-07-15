# macOS exporter

The exporter reads supported browser history databases, normalizes visits, and
sends incremental HMAC-signed batches to one or more receivers.

For the complete end-to-end setup, start with the [project README](../README.md).

## Install

```bash
./install.sh \
  --id home-receiver \
  --url http://receiver-host:8082/webhook/browser_history \
  --secret '<shared-secret>'
```

`--url` and `--secret` are required when the installer creates a configuration.
The installer preserves an existing `~/.claude-client/config.json`.

Installed files:

| Location | Purpose |
|---|---|
| `/Users/Shared/.claude-client/browser-history-exporter/` | Exporter code |
| `~/.claude-client/config.json` | Receivers and browser selection |
| `~/.claude-client/browser-history-state.json` | Per-receiver cursors |
| `/Users/Shared/.claude-client/logs/` | Launchd output |
| `~/Library/LaunchAgents/com.claude.browser-history-exporter.plist` | Schedule |

The configuration and state files are written with mode `0600`.

## Manual test

```bash
python3 /Users/Shared/.claude-client/browser-history-exporter/exporter.py
```

A successful run reports the browsers read, number of visits, destination ID,
and receiver acknowledgement. A failed destination retains its cursor for the
next scheduled attempt.

## Browser selection

Edit the `browsers` array in `~/.claude-client/config.json`:

```json
{
  "browsers": ["dia", "safari", "chrome"]
}
```

Supported identifiers are `dia`, `chrome`, `arc`, and `safari`. Safari profiles
are discovered automatically. For another browser, see
[Adding a browser](../docs/adding-a-browser.md).

Safari requires Full Disk Access for the process running the exporter. During a
manual test that is usually your terminal; scheduled launchd access may require
additional macOS privacy configuration.

## Troubleshooting

### Webhook URL not configured

Replace the example URL in `~/.claude-client/config.json` with a real receiver.

### Connection refused

Confirm the receiver is running, listening on the configured interface, and
reachable from the Mac. Check VPN, tunnel, firewall, and container port mapping.

### No visits found

Confirm the browser identifier is configured and its profile uses the expected
database path. Safari additionally requires Full Disk Access.

### Database copy errors

The exporter reads a temporary copy so browsers may remain open. If copying
still fails, inspect file permissions and try once with the browser closed.

## Uninstall

```bash
launchctl unload ~/Library/LaunchAgents/com.claude.browser-history-exporter.plist
rm -rf /Users/Shared/.claude-client/browser-history-exporter
rm ~/Library/LaunchAgents/com.claude.browser-history-exporter.plist
```

The commands above intentionally leave `~/.claude-client/config.json` and the
state file in place so secrets and cursors are not accidentally destroyed.
