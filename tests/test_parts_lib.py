"""Markdown part pages. This test does not read a game install."""

from __future__ import annotations

from swbuild.catalog.parts_lib import render_index, render_part
from swbuild.catalog.schema import Direction, PartDef, PortDef, Voxel
from swbuild.core.model import NodeType


def test_part_page_names_logic_types() -> None:
    part = PartDef(
        id="motor_small",
        title="Small Electric Motor",
        summary="",
        description="",
        mass=5,
        kind=31,
        voxels=(Voxel(position=(0, 0, 0), flags=1),),
        surfaces=(),
        buoyancy_surfaces=(),
        ports=(
            PortDef(
                label="Throttle",
                attr="ignored",
                direction=Direction.IN,
                type=NodeType.NUMBER,
                position=(0, 0, 0),
                description="Throttle",
            ),
            PortDef(
                label="Electric",
                attr="ignored",
                direction=Direction.IN,
                type=NodeType.ELECTRIC,
                position=(0, 0, 0),
                description="Electricity",
            ),
            PortDef(
                label="RPS",
                attr="ignored",
                direction=Direction.IN,
                type=NodeType.POWER,
                position=(0, 0, 0),
                description="Shaft",
            ),
        ),
        category=3,
    )
    text = render_part(part)
    throttle = _row(text, "Throttle")
    electric = _row(text, "Electric")
    rps = _row(text, "RPS")
    assert throttle[1] == "throttle" and throttle[2] == "number"
    assert electric[1] == "electric" and electric[2] == "electric"
    assert rps[1] == "rps" and rps[2] == "power"
    assert "pipe() or a shared voxel" in text
    index = render_index([part])
    assert "Propulsion (3)" in index
    assert "motor_small" in index


def _row(text: str, label: str) -> list[str]:
    found = [line for line in text.splitlines() if line.startswith(f"| {label} |")]
    assert found, label
    return [cell.strip() for cell in found[0].strip("|").split("|")]
