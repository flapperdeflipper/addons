"""Values shared by provider adapters, the dashboard, and MQTT."""

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


def percentage_used(value: Any, *, remaining: bool = False) -> float | None:
    """Normalize a provider percentage to USED; preserve unknown and over-quota values."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Invalid percentage")  # noqa: TRY004 - one invalid-value contract
    number = float(value)
    if not math.isfinite(number) or number < 0 or (remaining and number > 100):
        raise ValueError("Invalid percentage")
    return 100 - number if remaining else number


class Role(StrEnum):
    """What a window means to displays: the short and weekly aliases."""

    SESSION = "session"
    WEEK = "week"
    OTHER = "other"


@dataclass(frozen=True)
class Window:
    """A usage window a provider reports; fixed per provider."""

    id: str
    label: str
    role: Role = Role.OTHER
    duration_seconds: int | None = None
    # Rolling windows start on first use; calendar windows always run.
    starts_on_use: bool = False


@dataclass(frozen=True)
class Reading:
    """One window's usage at the time of a fetch."""

    window: Window
    used_percent: float | None
    resets_at: int | None = None

    @property
    def active(self) -> bool:
        """Whether the window runs; one that starts on use waits until then.

        A running window has a reset time or usage. Not every provider sends a
        reset time while a window runs, so usage alone counts too.
        """
        return (
            not self.window.starts_on_use
            or self.resets_at is not None
            or bool(self.used_percent)
        )

    def public(self) -> dict[str, Any]:
        return {
            "id": self.window.id,
            "label": self.window.label,
            "used_percent": self.used_percent,
            "duration_seconds": self.window.duration_seconds,
            "resets_at": self.resets_at,
            "role": self.window.role.value,
            "active": self.active,
        }


@dataclass(frozen=True)
class UsageSnapshot:
    provider_id: str
    fetched_at: int
    readings: tuple[Reading, ...]
    plan: str | None = None
    account: str | None = None

    def public(self) -> dict[str, Any]:
        """Return only normalized account/usage information, never provider responses."""
        return {
            "provider_id": self.provider_id,
            "fetched_at": self.fetched_at,
            "windows": [reading.public() for reading in self.readings],
            "plan": self.plan,
            "account": self.account,
        }
