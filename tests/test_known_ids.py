"""Component ids written by the fixture catalog stay in an authored allow-list.

The list is ``tests/fixtures/known_ids.txt``. It does not read a game install.
A missing ``d`` in version-3 XML is ``01_block``, which is in the list.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

from swbuild import parts
from swbuild.catalog.import_defs import common_ids
from swbuild.core.load import load_xml
from swbuild.core.model import Vehicle
from swbuild.core.save import to_xml

ROOT = Path(__file__).resolve().parents[1]
KNOWN = ROOT / "tests" / "fixtures" / "known_ids.txt"
BOAT_XML = ROOT / "review" / "simple-boat" / "simple-boat.xml"
BOAT_SCRIPT = ROOT / "review" / "simple-boat" / "simple_boat.py"


def _allowed() -> frozenset[str]:
    return common_ids(KNOWN)


def _ids(model: Vehicle) -> set[str]:
    return {component.definition_id for _body, _index, component in model.all_components()}


def _boat() -> Vehicle:
    spec = importlib.util.spec_from_file_location("simple_boat_review", BOAT_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {BOAT_SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build()


def test_catalog_ids_are_allowed() -> None:
    assert set(parts.CATALOG) <= _allowed()
    assert "seat_pilot" not in parts.CATALOG
    assert parts.PilotSeat.id == "seat"


def test_simple_boat_writes_allowed_ids() -> None:
    vehicle = _boat()
    ids = _ids(vehicle.model)
    assert ids <= _allowed()
    assert {"01_block", "seat", "motor_small", "battery_small"} <= ids
    assert BOAT_XML.read_text(encoding="utf-8") == to_xml(vehicle.model)
    loaded = load_xml(BOAT_XML.read_text(encoding="utf-8"))
    assert _ids(loaded) <= _allowed()
