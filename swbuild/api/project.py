# pyright: strict

"""Project drafts. This never writes the game's vehicles folder."""

from __future__ import annotations

import os
from pathlib import Path

_ENV_CACHE: dict[str, str] = {}


def env_value(key: str) -> str | None:
    """One environment variable.

    The sandbox child deletes the ``os`` module from this package before it
    runs a script. After that, this reads the snapshot taken at scrub time.
    """
    try:
        value = os.environ.get(key)
    except NameError:
        return _ENV_CACHE.get(key)
    if isinstance(value, str):
        return value
    return None


def project_root(explicit: Path | None = None) -> Path:
    """Directory that holds ``drafts/``.

    A sandbox child (``SWBUILD_SANDBOX=1``) uses its current directory.
    Otherwise ``explicit``, then ``SWBUILD_PROJECT``, then ``./swbuild-project``.
    """
    if env_value("SWBUILD_SANDBOX") == "1":
        return Path.cwd()
    if explicit is not None:
        return explicit
    env = env_value("SWBUILD_PROJECT")
    if env:
        return Path(env)
    return Path.cwd() / "swbuild-project"


def write_draft(root: Path, name: str, xml: str, script: str | None = None) -> Path:
    """Write the next ``drafts/<name>/<revision>.xml`` and update ``latest``.

    ``name`` must be a single path segment. Raises ``ValueError`` if it would
    leave the drafts directory. Revisions start at 1. ``xml`` is the vehicle
    file.
    """
    if not single_segment(name):
        raise ValueError(f"draft name {name!r} must be a single path segment")
    folder = root / "drafts" / name
    folder.mkdir(parents=True, exist_ok=True)
    latest_path = folder / "latest"
    revision = 1
    if latest_path.is_file():
        text = latest_path.read_text(encoding="utf-8").strip()
        if text:
            revision = int(text) + 1
    path = folder / f"{revision}.xml"
    path.write_text(xml, encoding="utf-8")
    latest_path.write_text(f"{revision}\n", encoding="utf-8")
    if script is not None:
        (folder / "script.py").write_text(script, encoding="utf-8")
    return path


def single_segment(name: str) -> bool:
    """True when ``name`` is one path segment and cannot escape a directory."""
    if name in {"", ".", ".."}:
        return False
    if "/" in name or "\\" in name:
        return False
    return Path(name).name == name
