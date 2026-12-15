"""Optional checks against a Stormworks backup. Game files stay on disk."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from swbuild.catalog.import_defs import common_ids, definitions_dir, import_rom
from swbuild.catalog.parts_lib import write_part_pages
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


def _row(text: str, label: str) -> list[str]:
    found = [line for line in text.splitlines() if line.startswith(f"| {label} |")]
    assert found, label
    return [cell.strip() for cell in found[0].strip("|").split("|")]


def test_common_txt_ids_are_definition_files() -> None:
    raw = os.environ.get("SWBUILD_ROM")
    if not raw:
        pytest.skip("SWBUILD_ROM is not set")
    folder = definitions_dir(Path(raw))
    missing = sorted(
        part_id for part_id in common_ids() if not (folder / f"{part_id}.xml").is_file()
    )
    assert missing == []


def test_part_pages_list_drive_nodes(tmp_path: Path) -> None:
    raw = os.environ.get("SWBUILD_ROM")
    if not raw:
        pytest.skip("SWBUILD_ROM is not set")
    dest = write_part_pages(Path(raw), tmp_path / "parts")
    for part_id in ("propeller", "seat", "motor_small"):
        assert (dest / f"{part_id}.md").is_file()
    motor = _row((dest / "motor_small.md").read_text(encoding="utf-8"), "Throttle")
    assert motor[1] == "throttle"
    assert motor[2] == "number"
    electric = _row((dest / "motor_small.md").read_text(encoding="utf-8"), "Electric")
    assert electric[1] == "electric"
    assert electric[2] == "electric"
    rps = _row((dest / "motor_small.md").read_text(encoding="utf-8"), "RPS")
    assert rps[1] == "rps"
    assert rps[2] == "power"
    seat = (dest / "seat.md").read_text(encoding="utf-8")
    axis_line = next(line for line in seat.splitlines() if line.startswith("| Axis 2 "))
    axis = [cell.strip() for cell in axis_line.strip("|").split("|")]
    assert axis[1] == "axis_2"
    assert axis[4] == "(1, 1, 2)"
    index = (dest / "index.md").read_text(encoding="utf-8")
    assert "Propulsion" in index
    assert "propeller" in index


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


def test_exported_boat_definitions_exist() -> None:
    """Every component id in the reviewed skiff is a definition file under SWBUILD_ROM."""
    raw = os.environ.get("SWBUILD_ROM")
    if not raw:
        pytest.skip("SWBUILD_ROM is not set")
    root = Path(raw)
    direct = root / "rom" / "data" / "definitions"
    folder = direct if direct.is_dir() else root
    boat = Path(__file__).resolve().parents[1] / "review" / "simple-boat" / "simple-boat.xml"
    model = load_xml(boat.read_text(encoding="utf-8"))
    ids = {component.definition_id for _body, _index, component in model.all_components()}
    missing = sorted(part_id for part_id in ids if not (folder / f"{part_id}.xml").is_file())
    assert ids
    assert "seat" in ids
    assert not missing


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
