"""Every MQTT topic name this add-on publishes or listens on."""

import hashlib
import re
from dataclasses import dataclass


def topic_id(value: str) -> str:
    """Keep readable IDs without collapsing distinct upstream IDs into one topic."""
    if re.fullmatch(r"[a-zA-Z0-9_-]+", value):
        return value
    return (
        re.sub(r"[^a-zA-Z0-9_-]", "_", value)[:64]
        + "_"
        + hashlib.sha256(value.encode()).hexdigest()[:10]
    )


@dataclass(frozen=True)
class ProviderTopics:
    root: str

    @property
    def state(self) -> str:
        return f"{self.root}/state"

    @property
    def status(self) -> str:
        return f"{self.root}/status"

    @property
    def availability(self) -> str:
        return f"{self.root}/availability"

    @property
    def last_update(self) -> str:
        return f"{self.root}/last_update"

    def alias(self, name: str) -> str:
        return f"{self.root}/{name}"

    def window(self, window_id: str, metric: str) -> str:
        return f"{self.root}/windows/{topic_id(window_id)}/{metric}"


@dataclass(frozen=True)
class Topics:
    prefix: str

    @property
    def status(self) -> str:
        """Process status; carries the last will."""
        return f"{self.prefix}/status"

    @property
    def refresh_requests(self) -> str:
        return f"{self.prefix}/+/command/refresh"

    def provider(self, provider_id: str) -> ProviderTopics:
        return ProviderTopics(f"{self.prefix}/{provider_id}")

    def refresh_target(self, topic: str) -> str | None:
        """The provider a refresh command names, if the topic is one."""
        match = re.fullmatch(
            re.escape(self.prefix) + r"/([a-z][a-z0-9_]*)/command/refresh", topic
        )
        return match[1] if match else None
