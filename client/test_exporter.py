import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
import exporter


class SafariDiscoveryTests(unittest.TestCase):
    @patch.object(Path, "iterdir", side_effect=PermissionError("not permitted"))
    @patch.object(Path, "exists", return_value=True)
    def test_inaccessible_profiles_are_skipped(self, _exists, _iterdir):
        self.assertEqual(exporter.discover_safari_profiles(), {})

    def test_safari_cursor_advances_past_float_round_trip_boundary(self):
        timestamp = 1_784_058_367.7195039

        cursor = exporter.next_browser_cursor("safari-profile-example", timestamp)

        self.assertGreater(cursor, timestamp)
        self.assertGreater(
            cursor - exporter.COREDATA_EPOCH_OFFSET,
            timestamp - exporter.COREDATA_EPOCH_OFFSET,
        )
        self.assertEqual(exporter.next_browser_cursor("dia", timestamp), timestamp)


class ReceiverConfigurationTests(unittest.TestCase):
    def test_legacy_webhook_config_becomes_one_receiver(self):
        config = {
            "webhook_url": "https://one.example/webhook/browser_history",
            "webhook_secret": "one-secret",
        }

        self.assertEqual(
            exporter.configured_receivers(config),
            [
                {
                    "id": "default",
                    "webhook_url": "https://one.example/webhook/browser_history",
                    "webhook_secret": "one-secret",
                }
            ],
        )

    def test_receiver_ids_must_be_unique(self):
        config = {
            "receivers": [
                {"id": "receiver", "webhook_url": "https://one.example"},
                {"id": "receiver", "webhook_url": "https://two.example"},
            ]
        }

        with self.assertRaisesRegex(ValueError, "unique"):
            exporter.configured_receivers(config)


class ReceiverStateTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "browsers": ["dia"],
            "device_name": "test-mac",
            "receivers": [
                {
                    "id": "one",
                    "webhook_url": "https://one.example/webhook/browser_history",
                    "webhook_secret": "one-secret",
                },
                {
                    "id": "two",
                    "webhook_url": "https://two.example/webhook/browser_history",
                    "webhook_secret": "two-secret",
                },
            ],
        }
        self.visit = {
            "url": "https://example.com",
            "title": "Example",
            "timestamp": "2026-07-15T12:00:00+00:00",
            "unix_timestamp": 1_752_580_800.0,
            "browser": "dia",
        }

    @patch.object(exporter, "send_to_webhook")
    @patch.object(exporter, "read_browser_history")
    @patch.object(exporter, "discover_safari_profiles", return_value={})
    def test_each_receiver_advances_only_after_its_own_success(
        self, _discover, read, send
    ):
        read.return_value = [copy.deepcopy(self.visit)]
        send.side_effect = [True, False]

        state = exporter.export_to_receivers(self.config, {"receivers": {}})

        self.assertEqual(
            state["receivers"]["one"]["last_timestamps"]["dia"],
            self.visit["unix_timestamp"],
        )
        self.assertNotIn("two", state["receivers"])

    @patch.object(exporter, "send_to_webhook", return_value=True)
    @patch.object(exporter, "read_browser_history", return_value=[])
    @patch.object(exporter, "discover_safari_profiles", return_value={})
    def test_legacy_state_is_migrated_to_the_default_receiver(
        self, _discover, _read, _send
    ):
        legacy_state = {"last_timestamps": {"dia": 123.0}}
        legacy_config = {
            "browsers": ["dia"],
            "webhook_url": "https://one.example/webhook/browser_history",
            "webhook_secret": "one-secret",
        }

        state = exporter.export_to_receivers(legacy_config, legacy_state)

        self.assertEqual(
            state,
            {"receivers": {"default": {"last_timestamps": {"dia": 123.0}}}},
        )

    @patch.object(exporter, "send_to_webhook", return_value=True)
    @patch.object(exporter, "read_browser_history", return_value=[])
    @patch.object(exporter, "discover_safari_profiles", return_value={})
    def test_legacy_state_moves_to_first_receiver_when_upgrading_config(
        self, _discover, _read, _send
    ):
        state = exporter.export_to_receivers(
            self.config, {"last_timestamps": {"dia": 123.0}}
        )

        self.assertEqual(
            state["receivers"]["one"]["last_timestamps"]["dia"], 123.0
        )


if __name__ == "__main__":
    unittest.main()
