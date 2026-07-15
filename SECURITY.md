# Security

Browser history is highly sensitive. Treat receiver logs, configuration files,
backups, and MCP responses as private data.

## Supported versions

This project is currently pre-1.0. Security fixes are applied to the latest
revision only.

## Deployment guidance

- Generate separate random secrets for webhook HMAC signing and MCP access.
- Never expose the receiver without configuring `browser_history` authentication.
- Prefer a private network such as Tailscale, or put TLS in front of the service.
- Restrict filesystem access to the receiver state directory and client config.
- Do not commit real URLs, secrets, browser databases, state, or JSONL history.
- Rotate any credential that has appeared in logs, screenshots, chat, or commits.

The webhook endpoint fails closed with HTTP 503 when no browser-history secret
is configured. The MCP endpoint fails closed with HTTP 401 when
`MCP_BEARER_TOKEN` is unset.

## Reporting a vulnerability

Until a public security contact is established, please report vulnerabilities
privately to the repository owner rather than opening a public issue.
