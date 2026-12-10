"""Home Assistant add-on options."""

import json
import os
from dataclasses import dataclass
from pathlib import Path


def data_directory() -> Path:
    return Path(
        os.environ.get(
            "AI_USAGE_PROXY_DATA", os.environ.get("CLAUDE_PROXY_DATA", "/data")
        )
    )


@dataclass(frozen=True)
class Options:
    poll_interval: int = 60
    ai_topic_prefix: str = "ai/usage"
    discovery: bool = True
    mqtt_host: str = ""
    mqtt_port: int = 1883
    mqtt_username: str = ""
    mqtt_password: str = ""


def load_options(root: Path) -> Options:
    try:
        raw = json.loads((root / "options.json").read_text())
    except FileNotFoundError:
        raw = {}
    if not isinstance(raw, dict):
        raise TypeError("Options must be an object")

    def string(key: str, default: str = "") -> str:
        value = raw.get(key) or default
        if not isinstance(value, str) or value.startswith("!secret "):
            raise ValueError(f"Option {key} must be a resolved string")
        return value

    def prefix(key: str, default: str) -> str:
        value = string(key, default).strip("/")
        if (
            not value
            or any(char in value for char in ("#", "+", "\x00"))
            or any(c.isspace() for c in value)
        ):
            raise ValueError(f"Invalid MQTT topic prefix: {key}")
        return value

    return Options(
        poll_interval=max(10, min(3600, int(raw.get("poll_interval", 60)))),
        ai_topic_prefix=prefix("ai_topic_prefix", "ai/usage"),
        discovery=raw.get("discovery", True) is True,
        mqtt_host=string("mqtt_host"),
        mqtt_port=max(1, min(65535, int(raw.get("mqtt_port") or 1883))),
        mqtt_username=string("mqtt_username"),
        mqtt_password=string("mqtt_password"),
    )
