"""Options compatibility and display/HA MQTT contracts."""

import dataclasses
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rootfs/app"))
from config import load_options
from models import Reading, UsageSnapshot
from mqtt_publisher import MqttPublisher
from providers.claude import WINDOWS
from providers.zai import QUOTAS
from retained import RetainedTopics
from service import ProviderView

FIVE_HOUR, WEEKLY = WINDOWS


class FakeClient:
    def __init__(self):
        self.messages = {}
        self.subscriptions = []

    def publish(self, topic, payload, qos=0, retain=False):
        self.messages[topic] = str(payload)

    def subscribe(self, topic, qos=0):
        self.subscriptions.append(topic)


def view(used=22, reset=1800000000, **changes):
    snapshot = UsageSnapshot(
        "claude",
        1700000000,
        (Reading(FIVE_HOUR, used, reset), Reading(WEEKLY, 35)),
    )
    claude = ProviderView(
        id="claude",
        name="Claude",
        auth_kind="authorization_code",
        connection="connected",
        status="ok",
        message="Connected",
        auth_message="",
        snapshot=snapshot,
        confirmed_at=None,
        available=True,
        stale=False,
        busy=False,
        retry_at=None,
        flow_id="",
        flow_ready=False,
    )
    return dataclasses.replace(claude, **changes)


def zai_view(*readings):
    return view(
        id="zai",
        name="z.ai",
        snapshot=UsageSnapshot("zai", 1700000000, readings),
    )


class ConfigMqttTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def publisher(self, client=None, *, owners=None, refresh=lambda _: None):
        """A publisher, connected through its connect callback when given a client."""
        publisher = MqttPublisher(
            load_options(self.root),
            RetainedTopics(self.root / "mqtt_manifest.json", owners),
            broker=lambda: None,
            refresh=refresh,
        )
        if client is not None:
            publisher.on_connect(client, None, None, 0, None)
        return publisher

    def config(self, client, object_id, component="sensor"):
        return json.loads(
            client.messages[
                f"homeassistant/{component}/ai_usage_proxy/{object_id}/config"
            ]
        )

    def test_options_defaults_and_secret_rejection(self):
        opts = load_options(self.root)
        self.assertEqual(opts.ai_topic_prefix, "ai/usage")
        (self.root / "options.json").write_text(
            json.dumps({"mqtt_password": "!secret missing"})
        )
        with self.assertRaises(ValueError):
            load_options(self.root)

    def test_used_metrics_ai_identities_and_missing_value_cleanup(self):
        client = FakeClient()
        publisher = self.publisher(client)
        publisher.publish(view())
        self.assertEqual(client.messages["ai/usage/claude/session_percent"], "22")
        self.assertEqual(
            client.messages["ai/usage/claude/windows/five_hour/used_percent"], "22"
        )
        payload = self.config(client, "claude_five_hour_used_percent")
        self.assertEqual(
            payload["unique_id"], "ai_usage_proxy_claude_five_hour_used_percent"
        )
        self.assertEqual(payload["state_topic"], "ai/usage/claude/state")
        self.assertIn("five_hour", payload["value_template"])
        self.assertEqual(payload["availability"][0]["topic"], "ai/usage/status")
        publisher.publish(view(used=None, reset=None))
        self.assertEqual(client.messages["ai/usage/claude/session_percent"], "")
        self.assertEqual(
            client.messages["ai/usage/claude/windows/five_hour/used_percent"], ""
        )
        self.assertEqual(
            client.messages["ai/usage/claude/windows/five_hour/resets_at"], ""
        )

    def test_disconnect_clears_retained_values_across_publisher_restart(self):
        client = FakeClient()
        self.publisher(client).publish(view())
        self.publisher(client).publish(
            view(
                snapshot=None,
                available=False,
                connection="disconnected",
                status="disconnected",
            )
        )
        self.assertEqual(
            client.messages["ai/usage/claude/windows/five_hour/used_percent"], ""
        )
        self.assertEqual(client.messages["ai/usage/claude/session_percent"], "")

    def test_unknown_reset_stays_available_in_discovery(self):
        client = FakeClient()
        self.publisher(client).publish(view(reset=None))
        cfg = self.config(client, "claude_five_hour_resets_at")
        # Availability follows the provider and the window, never the value:
        # a null reset in a current reading reads as unknown.
        self.assertEqual(
            cfg["availability"][1]["value_template"],
            "{{ 'online' if value_json.available and "
            "\"five_hour\" in value_json.windows else 'offline' }}",
        )

    def test_active_flag_topics_state_and_binary_sensor(self):
        client = FakeClient()
        publisher = self.publisher(client)
        publisher.publish(view(used=0, reset=None))
        windows = "ai/usage/claude/windows"
        self.assertEqual(client.messages[f"{windows}/five_hour/active"], "false")
        self.assertEqual(client.messages[f"{windows}/seven_day/active"], "true")
        state = json.loads(client.messages["ai/usage/claude/state"])
        self.assertIs(state["windows"]["five_hour"]["active"], False)
        self.assertNotIn("bucket_id", state["windows"]["five_hour"])
        cfg = self.config(client, "claude_five_hour_active", "binary_sensor")
        self.assertEqual(cfg["name"], "Claude 5-hour Active")
        self.assertEqual(cfg["unique_id"], "ai_usage_proxy_claude_five_hour_active")
        self.assertEqual(cfg["device_class"], "running")
        self.assertEqual(
            cfg["value_template"],
            "{{ 'ON' if value_json.windows[\"five_hour\"].active else 'OFF' }}",
        )
        publisher.publish(view(used=0, reset=1800000000))
        self.assertEqual(client.messages[f"{windows}/five_hour/active"], "true")

    def test_calendar_window_is_active_without_a_sensor(self):
        client = FakeClient()
        self.publisher(client).publish(
            zai_view(
                Reading(QUOTAS["TIME_LIMIT"], 4, 1800000000),
                Reading(QUOTAS["TOKENS_LIMIT"], 2),
            )
        )
        self.assertEqual(client.messages["ai/usage/zai/windows/mcp/active"], "true")
        self.assertNotIn(
            "homeassistant/binary_sensor/ai_usage_proxy/zai_mcp_active/config",
            client.messages,
        )
        self.assertEqual(client.messages["ai/usage/zai/windows/tokens/active"], "true")

    def test_unknown_reset_renders_none_instead_of_template_error(self):
        client = FakeClient()
        publisher = self.publisher(client)
        publisher.publish(
            zai_view(
                Reading(QUOTAS["TIME_LIMIT"], 0),
                Reading(QUOTAS["TOKENS_LIMIT"], 2),
            )
        )
        publisher.publish(view(reset=None))
        cfg = self.config(client, "zai_tokens_resets_at")
        self.assertEqual(
            cfg["value_template"],
            '{{ (value_json.windows["tokens"].resets_at | int) | timestamp_utc '
            "if value_json.windows[\"tokens\"].resets_at is not none else 'None' }}",
        )
        claude = self.config(client, "claude_five_hour_resets_at")
        self.assertIn("is not none else 'None'", claude["value_template"])
        used = self.config(client, "zai_tokens_used_percent")
        self.assertEqual(
            used["value_template"], '{{ value_json.windows["tokens"].used_percent }}'
        )

    def test_provider_diagnostics_sensors(self):
        client = FakeClient()
        self.publisher(client).publish(view())
        status = self.config(client, "claude_status")
        self.assertEqual(status["unique_id"], "ai_usage_proxy_claude_status")
        self.assertEqual(status["state_topic"], "ai/usage/claude/status")
        self.assertEqual(status["availability"][0]["topic"], "ai/usage/status")
        last_update = self.config(client, "claude_last_update")
        self.assertEqual(last_update["device_class"], "timestamp")
        self.assertIn("if value else 'None'", last_update["value_template"])
        availability = self.config(client, "claude_availability", "binary_sensor")
        self.assertEqual(availability["payload_on"], "online")
        self.assertEqual(availability["payload_off"], "offline")
        self.assertEqual(availability["device_class"], "connectivity")

    def test_connect_publishes_process_status(self):
        client = FakeClient()
        self.publisher(client)
        # "starting" clears any retained crash will, then "ok" once the
        # bootstrap (discovery + views) finished.
        self.assertEqual(client.messages["ai/usage/status"], "ok")
        config = self.config(client, "status")
        self.assertEqual(config["unique_id"], "ai_usage_proxy_status")
        self.assertEqual(config["name"], "Status")
        self.assertEqual(config["state_topic"], "ai/usage/status")
        self.assertEqual(client.subscriptions, ["ai/usage/+/command/refresh"])

    def test_views_before_connect_are_published_on_connect(self):
        client = FakeClient()
        publisher = self.publisher()
        publisher.publish(view())
        self.assertEqual(client.messages, {})
        publisher.on_connect(client, None, None, 0, None)
        self.assertEqual(client.messages["ai/usage/claude/session_percent"], "22")

    def test_close_marks_providers_and_process_offline(self):
        client = FakeClient()
        publisher = self.publisher(client)
        publisher.publish(view())
        publisher.close()
        self.assertEqual(client.messages["ai/usage/claude/availability"], "offline")
        self.assertEqual(client.messages["ai/usage/status"], "proxy offline")

    def test_new_provider_commands_need_no_publisher_changes(self):
        calls = []
        publisher = self.publisher(refresh=calls.append)

        class Message:
            topic = "ai/usage/fourth_provider/command/refresh"
            retain = False

        publisher.on_message(None, None, Message())
        self.assertEqual(calls, ["fourth_provider"])

    def test_failed_retained_cleanup_is_retried_after_restart(self):
        class RejectOneClear(FakeClient):
            reject = True

            def publish(self, topic, payload, qos=0, retain=False):
                if (
                    self.reject
                    and topic.endswith("/seven_day/used_percent")
                    and payload == ""
                ):
                    self.reject = False
                    return type("FailedPublish", (), {"rc": 4})()
                return super().publish(topic, payload, qos, retain)

        client = RejectOneClear()
        publisher = self.publisher(client)
        publisher.publish(view())
        five_hour_only = view()
        five_hour_only = dataclasses.replace(
            five_hour_only,
            snapshot=dataclasses.replace(
                five_hour_only.snapshot, readings=five_hour_only.snapshot.readings[:1]
            ),
        )
        publisher.publish(five_hour_only)
        self.publisher(client).publish(five_hour_only)
        self.assertEqual(
            client.messages["ai/usage/claude/windows/seven_day/used_percent"], ""
        )

    def test_retired_provider_topics_are_cleared_and_forgotten(self):
        client = FakeClient()
        # An earlier release tracked the OpenAI provider's retained topics.
        (self.root / "mqtt_manifest.json").write_text(
            json.dumps(
                {
                    "claude": ["ai/usage/claude/status"],
                    "openai": [
                        "ai/usage/openai/state",
                        "homeassistant/sensor/ai_usage_proxy/openai_status/config",
                    ],
                }
            )
        )
        self.publisher(client, owners=("claude", "zai")).publish(view())
        self.assertEqual(client.messages["ai/usage/openai/state"], "")
        self.assertEqual(
            client.messages["homeassistant/sensor/ai_usage_proxy/openai_status/config"],
            "",
        )
        manifest = json.loads((self.root / "mqtt_manifest.json").read_text())
        self.assertEqual(list(manifest), ["claude"])

    def test_failed_retired_provider_clear_is_retried_after_restart(self):
        class RejectFirstClear(FakeClient):
            reject = True

            def publish(self, topic, payload, qos=0, retain=False):
                # Only the retired provider's clear is rejected; Claude
                # publishes empty payloads of its own (an unknown reset).
                if (
                    self.reject
                    and topic.startswith("ai/usage/openai/")
                    and payload == ""
                ):
                    self.reject = False
                    return type("FailedPublish", (), {"rc": 4})()
                return super().publish(topic, payload, qos, retain)

        client = RejectFirstClear()
        (self.root / "mqtt_manifest.json").write_text(
            json.dumps({"openai": ["ai/usage/openai/state"]})
        )

        self.publisher(client, owners=("claude", "zai")).publish(view())
        # The rejected clear is neither delivered nor forgotten.
        self.assertNotIn("ai/usage/openai/state", client.messages)
        manifest = json.loads((self.root / "mqtt_manifest.json").read_text())
        self.assertEqual(manifest["openai"], ["ai/usage/openai/state"])

        self.publisher(client, owners=("claude", "zai")).publish(view())
        self.assertEqual(client.messages["ai/usage/openai/state"], "")
        manifest = json.loads((self.root / "mqtt_manifest.json").read_text())
        self.assertNotIn("openai", manifest)

    def test_retained_or_nonexact_commands_do_not_trigger_http_work(self):
        calls = []
        publisher = self.publisher(refresh=calls.append)

        class Message:
            topic = "ai/usage/zai/command/refresh"
            retain = True

        publisher.on_message(None, None, Message())
        self.assertFalse(calls)
        Message.retain = False
        publisher.on_message(None, None, Message())
        self.assertEqual(calls, ["zai"])
        Message.topic = "other/command/refresh"
        publisher.on_message(None, None, Message())
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
