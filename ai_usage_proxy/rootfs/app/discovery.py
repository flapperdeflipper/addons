"""Home Assistant MQTT discovery for the process, providers and windows."""

import json
from typing import Any

from models import Reading
from service import ProviderView
from topics import ProviderTopics, Topics, topic_id

NODE = "ai_usage_proxy"
DEVICE = {
    "identifiers": [NODE],
    "name": "AI Usage Proxy",
    "manufacturer": "flapperdeflipper",
}
# The process status payload of the last will.
PROCESS_OFFLINE = "proxy offline"

Configs = dict[str, dict[str, Any]]


def template(expression: str) -> str:
    """A Home Assistant template rendering one Jinja expression."""
    return "{{ " + expression + " }}"


class Discovery:
    def __init__(self, topics: Topics, expire_after: int) -> None:
        self.topics = topics
        self.expire_after = expire_after
        # One connection has one last will: every entity follows the process.
        self.process_availability = {
            "topic": topics.status,
            "value_template": template(
                f"'offline' if value == '{PROCESS_OFFLINE}' else 'online'"
            ),
        }

    def _entity(
        self,
        component: str,
        object_id: str,
        name: str,
        *,
        availability: tuple[dict[str, str], ...] = (),
        **fields: Any,
    ) -> Configs:
        return {
            f"homeassistant/{component}/{NODE}/{object_id}/config": {
                "name": name,
                "unique_id": f"{NODE}_{object_id}",
                "device": DEVICE,
                "availability_mode": "all",
                "availability": [self.process_availability, *availability],
                **fields,
            }
        }

    def process(self) -> Configs:
        # Device-name prefixing completes this to "AI Usage Proxy Status".
        return self._entity(
            "sensor",
            "status",
            "Status",
            state_topic=self.topics.status,
            entity_category="diagnostic",
            icon="mdi:progress-clock",
        )

    def provider(self, view: ProviderView) -> Configs:
        topics = self.topics.provider(view.id)
        configs = self._diagnostics(view, topics)
        for reading in view.snapshot.readings if view.snapshot else ():
            configs |= self._window(view, topics, reading)
        return configs

    def _diagnostics(self, view: ProviderView, topics: ProviderTopics) -> Configs:
        """Status, last-update and online/offline sensors per provider."""
        return (
            self._entity(
                "sensor",
                f"{view.id}_status",
                f"{view.name} Status",
                state_topic=topics.status,
                entity_category="diagnostic",
                icon="mdi:connection",
            )
            | self._entity(
                "sensor",
                f"{view.id}_last_update",
                f"{view.name} Last Update",
                state_topic=topics.last_update,
                # Empty payload (no snapshot yet) must not reach int - same
                # null-safety rule as the window reset templates.
                value_template=template(
                    "(value | int) | timestamp_utc if value else 'None'"
                ),
                entity_category="diagnostic",
                device_class="timestamp",
            )
            | self._entity(
                "binary_sensor",
                f"{view.id}_availability",
                f"{view.name} Online",
                state_topic=topics.availability,
                payload_on="online",
                payload_off="offline",
                device_class="connectivity",
                entity_category="diagnostic",
            )
        )

    def _window(
        self, view: ProviderView, topics: ProviderTopics, reading: Reading
    ) -> Configs:
        window = reading.window
        field = json.dumps(window.id)
        value = f"value_json.windows[{field}]"
        object_id = f"{view.id}_{topic_id(window.id)}"

        # Offline only while the provider has no current reading or the window
        # is gone. A null value in a current reading (no reset time while a
        # window waits for first use) is real and reads as unknown.
        in_reading = {
            "topic": topics.state,
            "value_template": template(
                f"'online' if value_json.available and {field} in value_json.windows "
                "else 'offline'"
            ),
        }

        def entity(component: str, name: str, title: str, **fields: Any) -> Configs:
            return self._entity(
                component,
                f"{object_id}_{name}",
                f"{view.name} {window.label} {title}",
                availability=(in_reading,),
                state_topic=topics.state,
                expire_after=self.expire_after,
                **fields,
            )

        configs = entity(
            "sensor",
            "used_percent",
            "Usage",
            unit_of_measurement="%",
            state_class="measurement",
            icon="mdi:progress-clock",
            value_template=template(f"{value}.used_percent"),
        ) | entity(
            "sensor",
            "resets_at",
            "Reset",
            device_class="timestamp",
            # HA renders value_template for every state payload even while
            # availability reports offline, and int(None) raises without a
            # default. Yield the string None so an unknown reset reads as
            # unknown instead of logging a template error on every publish.
            value_template=template(
                f"({value}.resets_at | int) | timestamp_utc "
                f"if {value}.resets_at is not none else 'None'"
            ),
        )
        if window.starts_on_use:
            configs |= entity(
                "binary_sensor",
                "active",
                "Active",
                device_class="running",
                payload_on="ON",
                payload_off="OFF",
                value_template=template(f"'ON' if {value}.active else 'OFF'"),
            )
        return configs
