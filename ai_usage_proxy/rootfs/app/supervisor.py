"""Home Assistant Supervisor API, as far as this add-on uses it."""

import json
import logging
import os
import urllib.request
from pathlib import Path
from typing import Any

LOG = logging.getLogger(__name__)

API = "http://supervisor"
TOKEN_NAMES = ("SUPERVISOR_TOKEN", "HASSIO_TOKEN")


def supervisor_token() -> str:
    for name in TOKEN_NAMES:
        if value := os.environ.get(name, ""):
            return value
    for name in TOKEN_NAMES:
        try:
            value = Path(f"/run/s6/container_environment/{name}").read_text().strip()
        except OSError:
            continue
        if value:
            return value
    return ""


class Supervisor:
    def __init__(self, token: str) -> None:
        self.token = token

    @classmethod
    def from_environment(cls) -> "Supervisor":
        return cls(supervisor_token())

    def get(self, path: str) -> Any:
        """The response's data member; raises OSError, KeyError or ValueError."""
        if not self.token:
            raise OSError("No Supervisor token")
        request = urllib.request.Request(
            f"{API}{path}", headers={"Authorization": f"Bearer {self.token}"}
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response)["data"]

    def addon_slug(self) -> str:
        """This add-on's slug, for the dashboard's configuration link."""
        try:
            slug = self.get("/addons/self/info")["slug"]
        except (OSError, KeyError, TypeError, ValueError):
            return ""
        return slug if isinstance(slug, str) else ""
