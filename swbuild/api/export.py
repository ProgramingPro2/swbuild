# pyright: strict

"""Copy a draft into the game vehicles folder without overwriting anything.

On Linux, ``SWBUILD_VEHICLES`` must be set. Windows uses
``%APPDATA%/Stormworks/data/vehicles`` when the variable is unset. macOS uses
``~/Library/Application Support/Stormworks/data/vehicles``. A name must be a
single path segment. An existing ``<name>.xml`` is left untouched.
"""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

from swbuild.api.project import single_segment


class ExportError(Exception):
    """Export refused. The vehicles folder is unchanged."""


def vehicles_dir() -> Path | None:
    """The vehicles directory, or None when this platform has no default.

    ``SWBUILD_VEHICLES`` wins on every platform. Linux has no default: guessing
    a Proton path is worse than asking. This function only chooses a directory.
    """
    env = os.environ.get("SWBUILD_VEHICLES")
    if env:
        return Path(env)
    match sys.platform:
        case "win32":
            appdata = os.environ.get("APPDATA")
            if not appdata:
                return None
            return Path(appdata) / "Stormworks" / "data" / "vehicles"
        case "darwin":
            home = Path.home() / "Library" / "Application Support"
            return home / "Stormworks" / "data" / "vehicles"
        case _:
            return None


def export_vehicle(xml: str, name: str) -> Path:
    """Write ``<vehicles>/<name>.xml`` if that file does not exist.

    The bytes are written to a temp file in the same directory, fsynced, then
    ``os.replace``d onto the final name after a second existence check. Raises
    ``ExportError`` when the directory is unset, the name would escape it, or
    the file already exists. Never deletes a file in the vehicles folder.
    """
    if not single_segment(name):
        raise ExportError(f"export name {name!r} must be a single path segment")
    folder = vehicles_dir()
    if folder is None:
        raise ExportError(
            "SWBUILD_VEHICLES is not set. "
            "Set it to the Stormworks vehicles directory before export."
        )
    folder.mkdir(parents=True, exist_ok=True)
    root = folder.resolve()
    destination = (folder / f"{name}.xml").resolve()
    if not destination.is_relative_to(root):
        raise ExportError(f"export name {name!r} escapes the vehicles directory")
    if destination.exists():
        raise ExportError(f"{name}.xml already exists and will not be overwritten")
    temporary = folder / f".{name}.{uuid.uuid4().hex}.xml.swbuild-tmp"
    with temporary.open("w", encoding="utf-8") as handle:
        handle.write(xml)
        handle.flush()
        os.fsync(handle.fileno())
    if destination.exists():
        temporary.unlink()
        raise ExportError(f"{name}.xml already exists and will not be overwritten")
    os.replace(temporary, destination)
    return destination
