import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from history_mcp import HistoryStore, bearer_token_is_valid, configured_mcp_hosts


class HistoryStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.history_path = Path(self.temp_dir.name) / "browser-history.jsonl"
        now = datetime.now(timezone.utc)
        records = [
            {
                "timestamp": (now - timedelta(hours=1)).isoformat(),
                "url": "https://example.com/alpine",
                "title": "Alpine receiver notes",
                "browser": "dia",
                "device": "test-mac",
            },
            {
                "timestamp": (now - timedelta(days=3)).isoformat(),
                "url": "https://example.com/old",
                "title": "Old result",
                "browser": "chrome",
                "device": "test-mac",
            },
            {
                "timestamp": (now - timedelta(minutes=10)).isoformat(),
                "url": "https://python.org/docs",
                "title": "Python documentation",
                "browser": "safari",
                "device": "other-mac",
            },
        ]
        self.history_path.write_text(
            "\n".join(json.dumps(record) for record in records) + "\n"
        )
        self.store = HistoryStore(self.history_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_recent_history_filters_by_age_and_caps_limit(self):
        results = self.store.recent_history(hours=24, limit=5000)

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["url"], "https://python.org/docs")
        self.assertLessEqual(len(results), 500)

    def test_search_matches_title_or_url_case_insensitively(self):
        results = self.store.search_history("ALPINE", limit=20)

        self.assertEqual([item["title"] for item in results], ["Alpine receiver notes"])

    def test_domain_summary_filters_by_device(self):
        summary = self.store.domain_summary(days=7, device="test-mac")

        self.assertEqual(summary, {"example.com": 2})

    def test_malformed_and_partial_lines_are_ignored(self):
        with self.history_path.open("a") as history:
            history.write("not json\n")
            history.write('{"timestamp": "2026-07-15T00:00:00+00:00"')

        results = self.store.recent_history(hours=24, limit=20)

        self.assertEqual(len(results), 2)


class AuthenticationTests(unittest.TestCase):
    def test_requires_exact_bearer_token(self):
        self.assertTrue(bearer_token_is_valid("Bearer secret-token", "secret-token"))
        self.assertFalse(bearer_token_is_valid("Bearer wrong", "secret-token"))
        self.assertFalse(bearer_token_is_valid(None, "secret-token"))

    def test_refuses_access_when_server_token_is_not_configured(self):
        self.assertFalse(bearer_token_is_valid("Bearer anything", ""))

    def test_external_hosts_are_added_without_removing_local_access(self):
        self.assertEqual(
            configured_mcp_hosts("192.0.2.10:8082, history.example:8082"),
            [
                "127.0.0.1:8082",
                "localhost:8082",
                "192.0.2.10:8082",
                "history.example:8082",
            ],
        )


if __name__ == "__main__":
    unittest.main()
