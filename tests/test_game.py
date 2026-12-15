"""Optional checks against a Stormworks backup. Game files stay on disk."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from swbuild.catalog.import_defs import common_ids, import_rom
from swbuild.core.load import LoadError, load_xml
from swbuild.core.save import to_xml
from swbuild.core.xmlio import XmlError, emit, parse

pytestmark = pytest.mark.game


def _first_diff(left: str, right: str) -> str:
    limit = min(len(left), len(right))
    index = next((i for i in range(limit) if left[i] != right[i]), limit)
    start = max(0, index - 24)
    stop = index + 24
    return (
        f"index={index} len {len(left)} vs {len(right)} "
        f"left={left[start:stop]!r} right={right[start:stop]!r}"
    )


def test_import_rom_keeps_common_ids() -> None:
    raw = os.environ.get("SWBUILD_ROM")
    if not raw:
        pytest.skip("SWBUILD_ROM is not set")
    parts = import_rom(Path(raw))
    found = {part.id for part in parts}
    assert found
    assert found <= common_ids()


def test_vehicle_corpus_is_byte_identical() -> None:
    raw = os.environ.get("SWBUILD_VEHICLES_CORPUS") or os.environ.get("SWBUILD_VEHICLES")
    if not raw:
        pytest.skip("SWBUILD_VEHICLES_CORPUS is not set")
    files = sorted(Path(raw).glob("*.xml"))
    if not files:
        pytest.skip("vehicle corpus has no xml")
    for path in files:
        text = path.read_text(encoding="utf-8")
        try:
            saved = to_xml(load_xml(text))
        except (XmlError, LoadError, UnicodeError) as exc:
            pytest.fail(f"{path.name}: {type(exc).__name__}: {exc}")
        if saved != text:
            pytest.fail(f"{path.name}: {_first_diff(text, saved)}")


def test_microprocessor_dom_is_byte_identical() -> None:
    raw = os.environ.get("SWBUILD_MICROPROCESSORS")
    if raw:
        folder = Path(raw)
    else:
        rom = os.environ.get("SWBUILD_ROM")
        folder = Path(rom) / "microprocessors" if rom else None
    if folder is None or not folder.is_dir():
        pytest.skip("SWBUILD_MICROPROCESSORS is not set")
    files = sorted(folder.glob("*.xml"))
    assert files
    for path in files:
        text = path.read_text(encoding="utf-8")
        try:
            saved = emit(parse(text))
        except XmlError as exc:
            pytest.fail(f"{path.name}: {exc}")
        if saved != text:
            pytest.fail(f"{path.name}: {_first_diff(text, saved)}")
