"""Decompiled scripts rebuild ids, origins, rotations, and resolved links."""

from __future__ import annotations

from swbuild import Vehicle, parts
from swbuild.core.load import load_xml
from swbuild.core.model import Link, NodeType
from swbuild.core.orient import Orientation
from swbuild.decompile.emit import decompile
from swbuild.mcp.replay import replay_script


def test_array_box_mirror_wire_and_dangling_comment() -> None:
    vehicle = Vehicle("craft")
    vehicle.array(parts.Block, at=(0, 0, 0), step=(1, 0, 0), count=3)
    vehicle.box(parts.Wedge, (0, 1, 0), (1, 1, 1))
    with vehicle.mirror(axis="x"):
        vehicle.place(parts.Pyramid, at=(3, 0, 0))
    seat = vehicle.place(parts.PilotSeat, at=(0, 2, 0))
    motor = vehicle.place(parts.SmallElectricMotor, at=(0, 2, 4))
    propeller = vehicle.place(parts.Propeller, at=(0, 2, 8))
    vehicle.wire(seat.axis_2, motor.throttle)
    vehicle.pipe(motor.rps, propeller.rps)
    vehicle.model.links.append(
        Link(type=NodeType.NUMBER, a=(9, 9, 9), b=(8, 8, 8), source_file="x.py", source_line=1)
    )
    script = decompile(vehicle.model, name="craft")
    assert "v.array" in script
    assert "v.box" in script
    assert "v.mirror" in script
    assert "v.wire(" in script
    assert "v.pipe(" in script
    assert "# dangling link number (9, 9, 9) -> (8, 8, 8)" in script
    rebuilt = replay_script(script)
    assert rebuilt is not None
    assert _projection(vehicle) == _projection(rebuilt)


def test_decompile_emits_paint_and_wheel_default() -> None:
    text = """<?xml version="1.0" encoding="UTF-8"?>
<vehicle data_version="3" bodies_id="1">
  <authors/>
  <bodies>
    <body unique_id="1">
      <components>
        <c d="wheel_advanced_5"><o><vp x="2"/></o></c>
        <c><o sc="6,FF0000,FF0000,FF0000,FF0000,FF0000,FF0000"><vp/></o></c>
      </components>
    </body>
  </bodies>
  <logic_node_links/>
</vehicle>
"""
    model = load_xml(text)
    wheel = model.bodies[0].components[0]
    block = model.bodies[0].components[1]
    assert wheel.rotation_explicit is False
    assert block.paint.surfaces[0] == "FF0000"
    script = decompile(model, name="painted")
    assert "rotation=DEFAULT" in script
    assert "FF0000" in script


def _projection(vehicle: Vehicle) -> tuple[list[object], list[object]]:
    rows: list[tuple[str, tuple[int, int, int], str, bool, int]] = []
    for _body, _index, component in vehicle.model.all_components():
        rotation = component.rotation
        label = rotation.name if isinstance(rotation, Orientation) else "raw"
        rows.append(
            (
                component.definition_id,
                component.origin,
                label,
                component.rotation_explicit,
                component.mirror,
            )
        )
    links = [
        (int(link.type), link.a, link.b)
        for link in vehicle.model.links
        if link.a != (9, 9, 9)
    ]
    return rows, links
