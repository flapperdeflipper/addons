"""Retained values for one provider: the state JSON and its scalar topics."""

import json
from typing import Any

from models import Reading, Role
from service import ProviderView
from topics import ProviderTopics

# Window values that also get their own topic, for displays.
WINDOW_METRICS = ("used_percent", "resets_at", "duration_seconds", "active")
# Roles with a fixed alias topic, as long as one window holds the role.
ALIAS_ROLES = (Role.SESSION, Role.WEEK)


def aliases(readings: tuple[Reading, ...]) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for role in ALIAS_ROLES:
        matches = [reading for reading in readings if reading.window.role is role]
        reading = matches[0] if len(matches) == 1 else None
        values[f"{role}_percent"] = reading.used_percent if reading else None
        values[f"{role}_resets_at"] = reading.resets_at if reading else None
    return values


def provider_messages(view: ProviderView, topics: ProviderTopics) -> dict[str, Any]:
    """Topic to value; None clears the retained topic."""
    readings = view.snapshot.readings if view.snapshot else ()
    windows = {reading.window.id: reading.public() for reading in readings}
    alias_values = aliases(readings)
    state = {
        "schema_version": 1,
        "status": view.status,
        "message": view.message,
        "connection": view.connection,
        "available": view.available,
        "last_update": view.confirmed_at,
        "windows": windows,
        "aliases": alias_values,
    }
    messages: dict[str, Any] = {
        topics.state: json.dumps(state, allow_nan=False),
        topics.status: view.status,
        topics.availability: "online" if view.available else "offline",
        topics.last_update: view.confirmed_at,
    }
    for window_id, window in windows.items():
        for metric in WINDOW_METRICS:
            messages[topics.window(window_id, metric)] = window[metric]
    for name, value in alias_values.items():
        messages[topics.alias(name)] = value
    return messages
