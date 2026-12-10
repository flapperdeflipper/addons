"""The broker connection: publishes provider views, takes refresh commands."""

import json
import logging
import threading
from collections.abc import Callable
from typing import Any

import paho.mqtt.client as mqtt
from broker import NO_BROKER, Broker
from config import Options
from discovery import PROCESS_OFFLINE, Discovery
from payloads import provider_messages
from providers.base import ProviderError
from retained import RetainedTopics
from service import ProviderView
from topics import Topics

LOG = logging.getLogger(__name__)

CLIENT_ID = "ai_usage_proxy"
# How long to wait before asking for broker settings again.
BROKER_RETRY = 10


class MqttPublisher:
    def __init__(
        self,
        options: Options,
        retained: RetainedTopics,
        *,
        broker: Callable[[], Broker | None],
        refresh: Callable[[str], None],
    ) -> None:
        self.options = options
        self.topics = Topics(options.ai_topic_prefix)
        self.discovery = Discovery(self.topics, max(options.poll_interval * 3, 900))
        self.retained = retained
        self.broker = broker
        self.refresh = refresh
        self.lock = threading.RLock()
        self.client: Any = None
        self.connected = False
        self.source = "not connected"
        self.views: dict[str, ProviderView] = {}
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._connect, daemon=True, name="mqtt")

    def public(self) -> dict[str, Any]:
        return {
            "connected": self.connected,
            "source": self.source,
            "topic_root": self.options.ai_topic_prefix,
            "discovery": self.options.discovery,
            "poll_interval": self.options.poll_interval,
        }

    def publish(self, view: ProviderView) -> None:
        with self.lock:
            self.views[view.id] = view
            if not self.connected:
                return
            messages = provider_messages(view, self.topics.provider(view.id))
            if self.options.discovery:
                messages |= {
                    topic: json.dumps(config)
                    for topic, config in self.discovery.provider(view).items()
                }
            self.retained.sync(view.id, messages)

    def start(self) -> None:
        self.thread.start()

    def close(self) -> None:
        self.stop.set()
        with self.lock:
            for provider_id in self.views:
                self.retained.publish(
                    self.topics.provider(provider_id).availability, "offline"
                )
            self.retained.publish(self.topics.status, PROCESS_OFFLINE)
            self.connected = False
            self.retained.detach()
        if self.client is not None:
            self.client.disconnect()
            self.client.loop_stop()
        if self.thread.is_alive():
            self.thread.join(timeout=3)

    def _connect(self) -> None:
        """Find a broker, then leave reconnecting to paho."""
        while (broker := self.broker()) is None:
            self.source = NO_BROKER
            if self.stop.wait(BROKER_RETRY):
                return
        self.source = broker.source
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=CLIENT_ID)
        if broker.username:
            client.username_pw_set(broker.username, broker.password)
        client.will_set(self.topics.status, PROCESS_OFFLINE, qos=1, retain=True)
        client.on_connect = self.on_connect
        client.on_disconnect = self.on_disconnect
        client.on_message = self.on_message
        client.reconnect_delay_set(min_delay=2, max_delay=60)
        client.connect_async(broker.host, broker.port, keepalive=60)
        self.client = client
        client.loop_start()

    def on_connect(
        self, client: Any, userdata: Any, flags: Any, reason: Any, properties: Any
    ) -> None:
        if reason != 0:
            return
        with self.lock:
            self.connected = True
            self.retained.attach(client)
            client.subscribe(self.topics.refresh_requests, qos=1)
            # Replaces a retained last will from an earlier crash.
            self.retained.publish(self.topics.status, "starting")
            if self.options.discovery:
                for topic, config in self.discovery.process().items():
                    self.retained.publish(topic, json.dumps(config))
            for view in list(self.views.values()):
                self.publish(view)
            # Bootstrap is done.
            self.retained.publish(self.topics.status, "ok")

    def on_disconnect(self, *args: Any) -> None:
        with self.lock:
            self.connected = False
            self.retained.detach()

    def on_message(self, client: Any, userdata: Any, message: Any) -> None:
        # A retained command is history, not a request.
        if message.retain:
            return
        provider_id = self.topics.refresh_target(message.topic)
        if provider_id is None:
            return
        try:
            self.refresh(provider_id)
        except ProviderError as error:
            LOG.info("Refresh for %s not started: %s", provider_id, error)
