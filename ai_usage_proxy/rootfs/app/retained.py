"""Retained topics on the broker, tracked per owner across restarts.

Every topic an owner (a provider) published stays in a manifest until a clear
is confirmed, so values that disappear, and whole providers that a release
retires, are removed from the broker even after a restart.
"""

import json
import os
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any


def payload_text(value: Any) -> str:
    """The retained payload; empty clears the topic, booleans read as JSON."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return json.dumps(value)
    return str(value)


class RetainedTopics:
    def __init__(self, manifest: Path, owners: Collection[str] | None = None) -> None:
        self.manifest = manifest
        # Owners that may keep topics; any other owner in the manifest was
        # retired. None leaves unknown owners alone.
        self.owners = owners
        try:
            self.owned: dict[str, list[str]] = json.loads(manifest.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            self.owned = {}
        self.client: Any = None
        # Last payload per topic on this connection, to skip repeats.
        self.sent: dict[str, str] = {}
        # Clears whose delivery the broker has not confirmed yet.
        self.unconfirmed: dict[str, Any] = {}

    def attach(self, client: Any) -> None:
        """Publish through a newly connected client; resend everything."""
        self.client = client
        self.sent.clear()

    def detach(self) -> None:
        self.client = None

    def publish(self, topic: str, value: Any) -> bool:
        """Publish retained; a clear only counts once the broker confirmed it."""
        if self.client is None:
            return False
        text = payload_text(value)
        if self.sent.get(topic) != text:
            result = self.client.publish(topic, text, qos=1, retain=True)
            if result is not None and getattr(result, "rc", 0) != 0:
                return False
            self.sent[topic] = text
            if not text and hasattr(result, "is_published"):
                self.unconfirmed[topic] = result
        if not text and topic in self.unconfirmed:
            if not self.unconfirmed[topic].is_published():
                return False
            del self.unconfirmed[topic]
        return True

    def sync(self, owner: str, messages: Mapping[str, Any]) -> None:
        """Publish an owner's messages and clear what it published before."""
        previous = self.owned.get(owner, [])
        pending = [
            topic
            for topic in set(previous) - set(messages)
            if not self.publish(topic, None)
        ]
        for topic, value in messages.items():
            self.publish(topic, value)
        self._own(owner, sorted([*messages, *pending]))
        self._retire()

    def _retire(self) -> None:
        """Clear what owners this add-on no longer ships left on the broker."""
        if self.owners is None:
            return
        for owner in sorted(set(self.owned) - set(self.owners)):
            topics = self.owned[owner]
            # An unconfirmed clear stays tracked, so it is retried until done.
            pending = [topic for topic in topics if not self.publish(topic, None)]
            if pending != topics:
                self._own(owner, pending)

    def _own(self, owner: str, topics: list[str]) -> None:
        if self.owned.get(owner) == topics or (not topics and owner not in self.owned):
            return
        if topics:
            self.owned[owner] = topics
        else:
            del self.owned[owner]
        tmp = self.manifest.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.owned))
        os.replace(tmp, self.manifest)
