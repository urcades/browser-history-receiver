"""Read-only browser-history queries and MCP transport integration."""

from __future__ import annotations

import hmac
import json
import os
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlparse


MAX_RESULTS = 500


def _parse_timestamp(value: Any) -> Optional[datetime]:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _bounded_limit(limit: int) -> int:
    return max(1, min(int(limit), MAX_RESULTS))


class HistoryStore:
    """Query the receiver's append-only JSONL history safely.

    The file can be appended while a query runs. Invalid or partially written
    final lines are skipped so readers never interfere with webhook ingestion.
    """

    def __init__(self, history_path: Path):
        self.history_path = history_path

    def _records(self) -> list[dict]:
        if not self.history_path.exists():
            return []

        records = []
        with self.history_path.open(encoding="utf-8") as history:
            for line in history:
                try:
                    record = json.loads(line)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    continue
                if isinstance(record, dict) and _parse_timestamp(record.get("timestamp")):
                    records.append(record)
        return records

    def recent_history(self, hours: int = 24, limit: int = 100) -> list[dict]:
        """Return newest visits within the requested number of hours."""
        cutoff = datetime.now(timezone.utc) - timedelta(hours=max(1, int(hours)))
        records = [
            record
            for record in self._records()
            if _parse_timestamp(record.get("timestamp")) >= cutoff
        ]
        records.sort(key=lambda record: _parse_timestamp(record["timestamp"]), reverse=True)
        return records[:_bounded_limit(limit)]

    def search_history(
        self,
        query: str,
        days: int = 30,
        limit: int = 100,
        device: Optional[str] = None,
    ) -> list[dict]:
        """Search visit URLs and titles within a recent time window."""
        needle = query.strip().casefold()
        if not needle:
            return []
        cutoff = datetime.now(timezone.utc) - timedelta(days=max(1, int(days)))
        records = []
        for record in self._records():
            searchable = f"{record.get('title', '')} {record.get('url', '')}".casefold()
            if (
                _parse_timestamp(record.get("timestamp")) >= cutoff
                and needle in searchable
                and (device is None or record.get("device") == device)
            ):
                records.append(record)
        records.sort(key=lambda record: _parse_timestamp(record["timestamp"]), reverse=True)
        return records[:_bounded_limit(limit)]

    def domain_summary(
        self,
        days: int = 7,
        limit: int = 50,
        device: Optional[str] = None,
    ) -> dict[str, int]:
        """Count visited domains during a recent time window."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=max(1, int(days)))
        domains: Counter[str] = Counter()
        for record in self._records():
            if _parse_timestamp(record.get("timestamp")) < cutoff:
                continue
            if device is not None and record.get("device") != device:
                continue
            domain = urlparse(str(record.get("url", ""))).netloc
            if domain:
                domains[domain] += 1
        return dict(domains.most_common(_bounded_limit(limit)))

    def visits_for_domain(
        self,
        domain: str,
        days: int = 30,
        limit: int = 100,
        device: Optional[str] = None,
    ) -> list[dict]:
        """Return recent visits whose hostname exactly matches a domain."""
        wanted = domain.strip().casefold()
        cutoff = datetime.now(timezone.utc) - timedelta(days=max(1, int(days)))
        records = [
            record
            for record in self._records()
            if _parse_timestamp(record.get("timestamp")) >= cutoff
            and urlparse(str(record.get("url", ""))).netloc.casefold() == wanted
            and (device is None or record.get("device") == device)
        ]
        records.sort(key=lambda record: _parse_timestamp(record["timestamp"]), reverse=True)
        return records[:_bounded_limit(limit)]


def bearer_token_is_valid(authorization: Optional[str], expected_token: str) -> bool:
    """Validate an Authorization header without accepting an unset token."""
    if not expected_token or not authorization or not authorization.startswith("Bearer "):
        return False
    supplied_token = authorization.removeprefix("Bearer ")
    return hmac.compare_digest(supplied_token, expected_token)


def configured_mcp_hosts(raw_hosts: str) -> list[str]:
    """Build the MCP Host allowlist while preserving local health checks."""
    hosts = ["127.0.0.1:8082", "localhost:8082"]
    for host in raw_hosts.split(","):
        normalized = host.strip()
        if normalized and normalized not in hosts:
            hosts.append(normalized)
    return hosts


class BearerAuthASGI:
    """Require a bearer token before requests reach the MCP application."""

    def __init__(self, app: Callable, token_provider: Callable[[], str]):
        self.app = app
        self.token_provider = token_provider

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", [])
        }
        if not bearer_token_is_valid(
            headers.get("authorization"), self.token_provider()
        ):
            body = b'{"error":"MCP authorization required"}'
            await send(
                {
                    "type": "http.response.start",
                    "status": 401,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"content-length", str(len(body)).encode()),
                        (b"www-authenticate", b"Bearer"),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return

        await self.app(scope, receive, send)


def create_mcp_server(store: HistoryStore):
    """Create the Streamable HTTP MCP server and register read-only tools."""
    from mcp.server.fastmcp import FastMCP
    from mcp.server.transport_security import TransportSecuritySettings

    server = FastMCP(
        "Browser History",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=configured_mcp_hosts(os.environ.get("MCP_ALLOWED_HOSTS", "")),
        ),
    )
    server.settings.streamable_http_path = "/"

    server.tool()(store.recent_history)
    server.tool()(store.search_history)
    server.tool()(store.domain_summary)
    server.tool()(store.visits_for_domain)

    @server.resource(
        "browser-history://recent",
        name="Recent browser history",
        description="The 200 newest browser visits from the last 24 hours.",
        mime_type="application/json",
    )
    def recent_history_resource() -> str:
        return json.dumps(store.recent_history(hours=24, limit=200))

    return server
