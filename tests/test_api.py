"""Milestone 3: catalog stubs, builder, and example projections."""

from __future__ import annotations

from pathlib import Path

import pytest
from examples.buggy import build as build_buggy
from examples.electric_skiff import build as build_electric_skiff
from examples.hull import build as build_hull
from examples.skiff import build as build_skiff

from swbuild import DEFAULT, NORTH, UP, Vehicle, parts
from swbuild.api.handles import PortEnd
from swbuild.api.vehicle import _component_index, _port_index, placed_vehicles, replay_scope
from swbuild.catalog.generate import render
from swbuild.catalog.import_defs import import_directory, import_rom
from swbuild.catalog.schema import Direction, PartDef, PortDef
from swbuild.core.model import NodeType
from swbuild.core.orient import Orientation
from swbuild.validate.checks import check
from swbuild.validate.report import Severity

ROOT = Path(__file__).resolve().parents[1]


def _rows(vehicle: Vehicle) -> list[tuple[str, tuple[int, int, int], str, bool, int]]:
    rows: list[tuple[str, tuple[int, int, int], str, bool, int]] = []
    for _body, _index, component in vehicle.model.all_components():
        rotation = component.rotation
        name = rotation.name if isinstance(rotation, Orientation) else "raw"
        rows.append(
            (
                component.definition_id,
                component.origin,
                name,
                component.rotation_explicit,
                component.mirror,
            )
        )
    return rows


def test_generator_matches_committed_stubs() -> None:
    catalog = import_directory(ROOT / "tests" / "fixtures" / "definitions")
    py_text, pyi_text = render(catalog)
    assert (ROOT / "swbuild" / "api" / "parts.py").read_text(encoding="utf-8") == py_text
    assert (ROOT / "swbuild" / "api" / "parts.pyi").read_text(encoding="utf-8") == pyi_text
    again, _stub = render(catalog)
    assert again == py_text


def test_facing_defaults() -> None:
    vehicle = Vehicle("facing")
    north = vehicle.place(parts.Block, facing=NORTH)
    up = vehicle.place(parts.Block, at=(1, 0, 0), facing=UP)
    assert north.component.rotation is Orientation.NORTH_UP
    assert north.component.rotation_explicit
    assert up.component.rotation is Orientation.UP_NORTH
    assert up.component.rotation_explicit


def test_box_rejects_non_unit_parts() -> None:
    vehicle = Vehicle("box")
    with pytest.raises(ValueError, match="1×1×1"):
        vehicle.box(parts.Pyramid, (0, 0, 0), (1, 0, 0))
    with pytest.raises(ValueError, match="1×1×1"):
        vehicle.box(parts.PilotSeat, (0, 0, 0), (0, 0, 0))


def test_mirror_sets_t_on_chiral_pyramid() -> None:
    vehicle = Vehicle("pyramid")
    with vehicle.mirror(axis="x"):
        vehicle.place(parts.Pyramid, at=(2, 0, 0))
    rows = _rows(vehicle)
    assert len(rows) == 2
    by_origin = {row[1]: row for row in rows}
    assert by_origin[(2, 0, 0)][4] == 0
    assert by_origin[(-2, 0, 0)][4] != 0


def test_mirror_skips_centreline() -> None:
    vehicle = Vehicle("line")
    with vehicle.mirror(axis="x"):
        vehicle.place(parts.Block, at=(0, 0, 0))
        vehicle.place(parts.Block, at=(1, 0, 0))
    origins = [row[1] for row in _rows(vehicle)]
    assert origins.count((0, 0, 0)) == 1
    assert (-1, 0, 0) in origins


def test_wire_checks_direction_and_type() -> None:
    vehicle = Vehicle("wire")
    seat = vehicle.place(parts.PilotSeat)
    motor = vehicle.place(parts.SmallElectricMotor, at=(0, 0, 2))
    with pytest.raises(AttributeError, match="not_a_port"):
        _ = seat.not_a_port
    with pytest.raises(ValueError, match="out to out"):
        vehicle.wire(seat.axis_2, seat.axis_a_d)
    with pytest.raises(ValueError, match="power output to number input"):
        vehicle.wire(motor.rps, motor.throttle)
    vehicle.wire(seat.axis_2, motor.throttle)
    assert vehicle.model.links[0].type is NodeType.NUMBER
    assert vehicle.model.links[0].a == (1, 1, 2)
    assert vehicle.model.links[0].b == (0, 0, 2)


def test_pipe_rejects_number_and_bool() -> None:
    vehicle = Vehicle("pipe")
    seat = vehicle.place(parts.PilotSeat)
    motor = vehicle.place(parts.SmallElectricMotor, at=(0, 0, 3))
    propeller = vehicle.place(parts.Propeller, at=(0, 0, 6))
    with pytest.raises(ValueError, match="not number"):
        vehicle.pipe(seat.axis_2, motor.throttle)
    block = vehicle.place(parts.Block, at=(3, 0, 0))
    other = vehicle.place(parts.Block, at=(4, 0, 0))
    outgoing = PortDef(
        label="On",
        attr="on",
        direction=Direction.OUT,
        type=NodeType.BOOL,
        position=(0, 0, 0),
    )
    incoming = PortDef(
        label="On",
        attr="on",
        direction=Direction.IN,
        type=NodeType.BOOL,
        position=(0, 0, 0),
    )
    with pytest.raises(ValueError, match="not bool"):
        vehicle.pipe(PortEnd(block, outgoing), PortEnd(other, incoming))
    with pytest.raises(ValueError, match="in to out"):
        vehicle.pipe(propeller.rps, motor.rps)
    vehicle.pipe(motor.rps, propeller.rps)
    assert vehicle.model.links[-1].type is NodeType.POWER


def test_electric_skiff_has_no_errors() -> None:
    vehicle = build_electric_skiff()
    errors = [item for item in check(vehicle.model) if item.severity is Severity.ERROR]
    assert errors == []
    assert any(link.type is NodeType.POWER for link in vehicle.model.links)


def test_array_group_and_paint() -> None:
    vehicle = Vehicle("array")
    handles = vehicle.array(parts.Block, at=(0, 0, 0), step=(1, 0, 0), count=3)
    assert [handle.component.origin for handle in handles] == [(0, 0, 0), (1, 0, 0), (2, 0, 0)]
    with vehicle.group("bay", at=(0, 5, 0), facing=UP) as bay:
        bay.place(parts.Block, at=(0, 0, 1))
    vehicle.instance(bay.group, at=(4, 0, 0), facing=NORTH)
    origins = {row[1] for row in _rows(vehicle)}
    assert (0, 6, 0) in origins
    assert (4, 0, 1) in origins
    vehicle.paint(handles[0], "#abc")
    assert handles[0].component.paint.surfaces[0] == "000ABC"


def test_save_writes_project_draft(tmp_path: Path) -> None:
    vehicle = Vehicle("draft")
    vehicle.place(parts.Block, at=(1, 2, 3))
    wheel = vehicle.place(parts.WheelAdvanced5, at=(0, 0, 4), rotation=DEFAULT)
    path = vehicle.save("draft", project=tmp_path)
    assert path == tmp_path / "drafts" / "draft" / "1.xml"
    assert (tmp_path / "drafts" / "draft" / "latest").read_text(encoding="utf-8") == "1\n"
    text = path.read_text(encoding="utf-8")
    assert '<vp x="1" y="2" z="3"/>' in text
    assert 'r="1,0,0,0,1,0,0,0,1"' in text
    wheel_chunk = text.split('d="wheel_advanced_5"', maxsplit=1)[1].split("</c>", maxsplit=1)[0]
    assert "r=" not in wheel_chunk
    assert wheel.component.rotation_explicit is False
    again = vehicle.save("draft", project=tmp_path)
    assert again.name == "2.xml"
    with pytest.raises(ValueError, match="path segment"):
        vehicle.save("../escape", project=tmp_path)


def test_skiff_projection() -> None:
    vehicle = build_skiff()
    rows = _rows(vehicle)
    blocks = [row for row in rows if row[0] == "01_block"]
    assert len(blocks) == 45
    assert {row[1][0] for row in blocks} == {-2, -1, 0, 1, 2}
    assert {row[1][1] for row in blocks} == {0}
    assert {row[1][2] for row in blocks} == set(range(9))
    assert all(row[2] == "NORTH_UP" and row[3] and row[4] == 0 for row in blocks)
    seat = next(row for row in rows if row[0] == "seat")
    motor = next(row for row in rows if row[0] == "motor_small")
    assert seat[1:] == ((0, 1, 2), "NORTH_UP", True, 0)
    assert motor[1:] == ((0, 1, 6), "NORTH_UP", True, 0)
    assert len(vehicle.model.links) == 1
    link = vehicle.model.links[0]
    assert link.type is NodeType.NUMBER
    assert (link.a, link.b) == ((1, 2, 4), (0, 1, 6))


def test_hull_projection() -> None:
    vehicle = build_hull()
    rows = _rows(vehicle)
    assert len(rows) == 336
    wedges = [row[1] for row in rows if row[0] == "02_wedge"]
    assert set(wedges) == {(-2, 2, 3), (-1, 2, 3), (0, 2, 3), (1, 2, 3), (2, 2, 3)}
    seat = next(row for row in rows if row[0] == "seat")
    assert seat[1:] == ((0, 3, 8), "NORTH_UP", True, 0)
    assert any("non-standard beam slope" in warning for warning in vehicle.warnings)
    assert any("non-standard deck slope" in warning for warning in vehicle.warnings)


def test_buggy_projection() -> None:
    vehicle = build_buggy()
    rows = _rows(vehicle)
    assert sum(row[0] == "01_block" for row in rows) == 21
    wheels = [row for row in rows if row[0] == "wheel_advanced_5"]
    assert {row[1] for row in wheels} == {(-2, 0, 1), (2, 0, 1), (-2, 0, 5), (2, 0, 5)}
    assert all(row[2] == "NORTH_UP" and row[3] is False and row[4] == 0 for row in wheels)
    assert len(vehicle.model.links) == 2
    ends = {(link.a, link.b) for link in vehicle.model.links}
    assert ends == {((0, 2, 1), (-2, 0, 1)), ((0, 2, 1), (2, 0, 1))}
    rear = {(-2, 0, 5), (2, 0, 5)}
    assert all(link.b not in rear for link in vehicle.model.links)


def test_registry_is_limited_to_replay() -> None:
    before = len(placed_vehicles())
    Vehicle("outside")
    assert len(placed_vehicles()) == before
    with replay_scope():
        Vehicle("inside")
        assert len(placed_vehicles()) == before + 1
    assert len(placed_vehicles()) == before


def test_missing_handle_and_port_raise() -> None:
    vehicle = Vehicle("index")
    handle = vehicle.place(parts.PilotSeat)
    vehicle.model.bodies[0].components.clear()
    with pytest.raises(ValueError, match="not on the vehicle"):
        _component_index(vehicle.model, handle)
    fake = PortDef(
        label="Missing",
        attr="missing",
        direction=Direction.OUT,
        type=NodeType.NUMBER,
        position=(0, 0, 0),
    )
    with pytest.raises(ValueError, match="not on"):
        _port_index(PortEnd(handle, fake))


def test_role_predicates_use_exact_ids() -> None:
    assert parts.PilotSeat.definition.is_seat()
    assert parts.SmallElectricMotor.definition.is_motor()
    assert parts.Propeller.definition.is_propeller()
    assert parts.Propeller.id == "propeller"
    assert parts.WheelAdvanced5.definition.is_powered_wheel() is False
    assert parts.WheelAdvanced5.definition.omits_default_r()
    trick = PartDef(
        id="not_a_role",
        title="wheel seat motor",
        summary="",
        description="",
        mass=1,
        kind=0,
        voxels=(),
        surfaces=(),
        buoyancy_surfaces=(),
        ports=(),
    )
    assert trick.is_seat() is False
    assert trick.is_motor() is False
    assert trick.omits_default_r() is False
    fuzzy = PortDef(
        label="Speed",
        attr="throttle_extra",
        direction=Direction.IN,
        type=NodeType.NUMBER,
        position=(0, 0, 0),
    )
    assert fuzzy.is_throttle() is False
    exact = PortDef(
        label="Throttle",
        attr="throttle",
        direction=Direction.IN,
        type=NodeType.NUMBER,
        position=(0, 0, 0),
    )
    assert exact.is_throttle() is True


def test_import_rom_skips_ids_outside_common_txt(tmp_path: Path) -> None:
    definitions = tmp_path / "definitions"
    definitions.mkdir()
    source = ROOT / "tests" / "fixtures" / "definitions" / "01_block.xml"
    (definitions / "01_block.xml").write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    (definitions / "odd_part.xml").write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<definition name="Odd Part" category="0" type="0" mass="1" value="1" flags="0">
  <tooltip_properties short_description="Outside the list." description="Skipped."/>
  <voxels><voxel flags="1"><position x="0" y="0" z="0"/></voxel></voxels>
</definition>
""",
        encoding="utf-8",
    )
    loaded = import_rom(definitions)
    assert [part.id for part in loaded] == ["01_block"]
