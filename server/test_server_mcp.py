import importlib
import json
import os
import sys
import tempfile
import unittest
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", message="Using `httpx` with `starlette.testclient`.*")
from fastapi.testclient import TestClient

SERVER_DIR = Path(__file__).parent
sys.path.insert(0, str(SERVER_DIR))


class ServerMcpMountTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        os.environ["SAMARA_MIND_PATH"] = self.temp_dir.name
        os.environ["MCP_BEARER_TOKEN"] = "test-mcp-token"
        os.environ["MCP_ALLOWED_HOSTS"] = "192.0.2.10:8082"
        sys.modules.pop("server", None)

    def tearDown(self):
        sys.modules.pop("server", None)
        os.environ.pop("SAMARA_MIND_PATH", None)
        os.environ.pop("MCP_BEARER_TOKEN", None)
        os.environ.pop("MCP_ALLOWED_HOSTS", None)
        os.environ.pop("WEBHOOK_CONFIG_PATH", None)
        self.temp_dir.cleanup()

    def test_receiver_mounts_mcp_without_replacing_webhook(self):
        receiver = importlib.import_module("server")
        route_paths = {route.path for route in receiver.app.routes}

        self.assertIn("/mcp", route_paths)
        self.assertIn("/webhook/browser_history", route_paths)
        self.assertEqual(
            receiver.history_store.history_path,
            Path(self.temp_dir.name) / "state" / "browser-history.jsonl",
        )

    def test_browser_history_webhook_fails_closed_without_secret(self):
        receiver = importlib.import_module("server")

        with TestClient(receiver.app, base_url="http://localhost:8082") as client:
            response = client.post(
                "/webhook/browser_history",
                json={"visits": []},
                headers={"X-Hub-Signature-256": "sha256=invalid"},
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], "Browser history source is not configured")

    def test_json_config_path_supplies_browser_history_secret(self):
        config_path = Path(self.temp_dir.name) / "receiver.json"
        config_path.write_text(
            json.dumps(
                {
                    "sources": {
                        "browser_history": {
                            "secret": "configured-secret",
                            "rate_limit": "60/minute",
                        }
                    }
                }
            )
        )
        os.environ["WEBHOOK_CONFIG_PATH"] = str(config_path)
        receiver = importlib.import_module("server")

        self.assertEqual(
            receiver.load_config()["sources"]["browser_history"]["secret"],
            "configured-secret",
        )

    def test_mcp_initialization_requires_token_and_accepts_allowed_host(self):
        receiver = importlib.import_module("server")
        initialize = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "integration-test", "version": "1.0"},
            },
        }
        headers = {"Accept": "application/json, text/event-stream"}

        with TestClient(
            receiver.app, base_url="http://192.0.2.10:8082"
        ) as client:
            denied = client.post("/mcp/", json=initialize, headers=headers)
            allowed = client.post(
                "/mcp/",
                json=initialize,
                headers={**headers, "Authorization": "Bearer test-mcp-token"},
            )
            tools = client.post(
                "/mcp/",
                json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                headers={
                    **headers,
                    "Authorization": "Bearer test-mcp-token",
                    "MCP-Protocol-Version": "2025-06-18",
                },
            )
            resources = client.post(
                "/mcp/",
                json={
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "resources/list",
                    "params": {},
                },
                headers={
                    **headers,
                    "Authorization": "Bearer test-mcp-token",
                    "MCP-Protocol-Version": "2025-06-18",
                },
            )

        self.assertEqual(denied.status_code, 401)
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.json()["result"]["serverInfo"]["name"], "Browser History")
        self.assertEqual(
            {tool["name"] for tool in tools.json()["result"]["tools"]},
            {
                "recent_history",
                "search_history",
                "domain_summary",
                "visits_for_domain",
            },
        )
        self.assertEqual(
            [resource["uri"] for resource in resources.json()["result"]["resources"]],
            ["browser-history://recent"],
        )


if __name__ == "__main__":
    unittest.main()
