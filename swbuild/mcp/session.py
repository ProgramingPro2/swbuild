"""The one vehicle this MCP process is editing."""

from __future__ import annotations

from dataclasses import dataclass

from swbuild.api.vehicle import Vehicle


@dataclass
class Session:
    """Script text and the live vehicle."""

    script: str = ""
    draft: str | None = None
    vehicle: Vehicle | None = None
