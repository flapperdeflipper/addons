"""Which MQTT broker to use: Home Assistant's MQTT service, else the options."""

import logging
from dataclasses import dataclass

from config import Options
from supervisor import Supervisor

LOG = logging.getLogger(__name__)

NO_BROKER = "MQTT service unavailable; no manual broker configured"


@dataclass(frozen=True)
class Broker:
    host: str
    port: int
    username: str
    password: str
    # Shown on the dashboard: where the settings came from.
    source: str


def resolve_broker(options: Options, supervisor: Supervisor) -> Broker | None:
    if supervisor.token:
        try:
            data = supervisor.get("/services/mqtt")
            return Broker(
                data["host"],
                int(data["port"]),
                data.get("username", ""),
                data.get("password", ""),
                "Home Assistant MQTT service",
            )
        except (OSError, KeyError, TypeError, ValueError):
            LOG.warning("Supervisor MQTT service unavailable; checking manual fallback")
    if options.mqtt_host:
        return Broker(
            options.mqtt_host,
            options.mqtt_port,
            options.mqtt_username,
            options.mqtt_password,
            "Manual broker configuration",
        )
    return None
