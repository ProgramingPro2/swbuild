"""Each validator check points at the script line that caused it."""

from __future__ import annotations

from pathlib import Path

from swbuild import Vehicle
from swbuild.validate.checks import COMPONENT_ERROR_AT, COMPONENT_WARN_AT, check
from swbuild.validate.report import Diagnostic, Severity


def _build(tmp_path: Path, source: str) -> Vehicle:
    path = tmp_path / "script.py"
    path.write_text(source, encoding="utf-8")
    namespace: dict[str, object] = {"__name__": "__main__"}
    exec(compile(source, str(path), "exec"), namespace)  # noqa: S102
    vehicle = namespace["v"]
    assert isinstance(vehicle, Vehicle)
    return vehicle


def _one(findings: list[Diagnostic], code: str) -> Diagnostic:
    matches = [item for item in findings if item.code == code]
    assert matches, code
    return matches[0]


def test_overlap_points_at_the_second_place(tmp_path: Path) -> None:
    vehicle = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        'v = Vehicle("t")\n'
        "v.place(parts.Block, at=(0, 0, 0))\n"
        "v.place(parts.Block, at=(0, 0, 0))\n",
    )
    found = _one(check(vehicle.model), "overlap")
    assert found.severity is Severity.ERROR
    assert found.line == 4
    assert found.file.endswith("script.py")


def test_multivoxel_overlap(tmp_path: Path) -> None:
    vehicle = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        'v = Vehicle("t")\n'
        "v.place(parts.Pyramid, at=(0, 0, 0))\n"
        "v.place(parts.Block, at=(1, 0, 0))\n",
    )
    found = _one(check(vehicle.model), "overlap")
    assert found.line == 4
    assert "(1, 0, 0)" in found.message


def test_workbench_is_optional(tmp_path: Path) -> None:
    vehicle = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        'v = Vehicle("t")\n'
        "v.place(parts.Block, at=(5, 0, 0))\n",
    )
    assert "workbench" not in {item.code for item in check(vehicle.model)}
    found = _one(check(vehicle.model, workbench=((0, 0, 0), (1, 1, 1))), "workbench")
    assert found.severity is Severity.WARNING
    assert found.line == 3


def test_raw_rotation_is_an_error_for_the_api_and_a_warning_when_imported(
    tmp_path: Path,
) -> None:
    placed = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        "from swbuild.core.orient import RawMatrix\n"
        'v = Vehicle("t")\n'
        "v.place(parts.Block, rotation=RawMatrix((2, 0, 0, 0, 1, 0, 0, 0, 1)))\n",
    )
    found = _one(check(placed.model), "rotation")
    assert found.severity is Severity.ERROR
    assert found.line == 4
    imported = _build(
        tmp_path,
        "from swbuild import Vehicle\n"
        "from swbuild.core.model import Component, Paint\n"
        "from swbuild.core.orient import RawMatrix\n"
        'v = Vehicle("t")\n'
        "v.model.bodies[0].components.append(Component(\n"
        '    definition_id="01_block",\n'
        "    origin=(0, 0, 0),\n"
        "    rotation=RawMatrix((2, 0, 0, 0, 1, 0, 0, 0, 1)),\n"
        "    rotation_explicit=True,\n"
        '    paint=Paint(surfaces=("C2C3C7",) * 6),\n'
        '    source_line=5,\n'
        "))\n",
    )
    warning = _one(check(imported.model), "rotation")
    assert warning.severity is Severity.WARNING
    assert warning.line == 5


def test_omitted_r_is_an_error_except_on_the_wheel(tmp_path: Path) -> None:
    block = _build(
        tmp_path,
        "from swbuild import DEFAULT, Vehicle, parts\n"
        'v = Vehicle("t")\n'
        "v.place(parts.Block, rotation=DEFAULT)\n",
    )
    found = _one(check(block.model), "omitted_r")
    assert found.severity is Severity.ERROR
    assert found.line == 3
    wheel = _build(
        tmp_path,
        "from swbuild import DEFAULT, Vehicle, parts\n"
        'v = Vehicle("t")\n'
        "v.place(parts.WheelAdvanced5, rotation=DEFAULT)\n",
    )
    assert "omitted_r" not in {item.code for item in check(wheel.model)}


def test_surface_count(tmp_path: Path) -> None:
    vehicle = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        "from swbuild.core.model import Paint\n"
        'v = Vehicle("t")\n'
        "block = v.place(parts.Block)\n"
        'block.component.paint = Paint(surfaces=("C2C3C7",))\n',
    )
    found = _one(check(vehicle.model), "surface_count")
    assert found.severity is Severity.ERROR
    assert found.line == 4


def test_link_type_and_imported_dangling(tmp_path: Path) -> None:
    api = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        "from swbuild.core.model import Link, NodeType\n"
        'v = Vehicle("t")\n'
        "v.place(parts.Block, at=(0, 0, 0))\n"
        "v.model.links.append(Link(\n"
        "    type=NodeType.NUMBER,\n"
        "    a=(0, 0, 0),\n"
        "    b=(1, 0, 0),\n"
        '    source_file="script.py",\n'
        "    source_line=5,\n"
        "))\n",
    )
    found = _one(check(api.model), "link")
    assert found.severity is Severity.ERROR
    assert found.line == 5
    imported = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        "from swbuild.core.model import Link, NodeType\n"
        'v = Vehicle("t")\n'
        "v.place(parts.Block, at=(0, 0, 0))\n"
        "v.model.links.append(Link(type=NodeType.NUMBER, a=(9, 0, 0), b=(8, 0, 0)))\n",
    )
    warning = _one(check(imported.model), "link")
    assert warning.severity is Severity.WARNING


def test_unresolved_endpoint_is_an_error(tmp_path: Path) -> None:
    vehicle = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        "from swbuild.core.model import Link, NodeType, PortRef\n"
        'v = Vehicle("t")\n'
        "v.place(parts.SmallElectricMotor, at=(0, 0, 0))\n"
        "v.place(parts.SmallElectricMotor, at=(4, 0, 0))\n"
        "v.model.links.append(Link(\n"
        "    type=NodeType.NUMBER,\n"
        "    a=(0, 0, 0),\n"
        "    b=(4, 0, 0),\n"
        '    endpoints=(PortRef(0, 9, 0, "Throttle"), PortRef(0, 1, 0, "Throttle")),\n'
        '    source_file="script.py",\n'
        "    source_line=7,\n"
        "))\n",
    )
    found = _one(check(vehicle.model), "link")
    assert found.severity is Severity.ERROR
    assert "unresolved" in found.message
    assert found.line == 7


def test_wire_direction(tmp_path: Path) -> None:
    vehicle = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        "from swbuild.core.model import Link, NodeType, PortRef\n"
        'v = Vehicle("t")\n'
        "v.place(parts.SmallElectricMotor, at=(0, 0, 0))\n"
        "v.place(parts.SmallElectricMotor, at=(4, 0, 0))\n"
        "v.model.links.append(Link(\n"
        "    type=NodeType.NUMBER,\n"
        "    a=(0, 0, 0),\n"
        "    b=(4, 0, 0),\n"
        '    endpoints=(PortRef(0, 0, 0, "Throttle"), PortRef(0, 1, 0, "Throttle")),\n'
        '    source_file="script.py",\n'
        "    source_line=6,\n"
        "))\n",
    )
    found = _one(check(vehicle.model), "wire")
    assert found.severity is Severity.ERROR
    assert found.line == 6
    assert "in" in found.message


def test_power_fluid_and_electric(tmp_path: Path) -> None:
    alone = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        'v = Vehicle("t")\n'
        "v.place(parts.SmallElectricMotor)\n",
    )
    findings = check(alone.model)
    throttle = _one(findings, "motor_throttle")
    electric = _one(findings, "electric")
    shaft = _one(findings, "motor_shaft")
    assert throttle.severity is Severity.ERROR
    assert electric.severity is Severity.ERROR
    assert shaft.severity is Severity.ERROR
    assert "motor_small" in throttle.message and "(0, 0, 0)" in throttle.message
    assert "motor_small" in electric.message and "(0, 0, 0)" in electric.message
    assert "motor_small" in shaft.message and "RPS" in shaft.message
    assert "(0, 0, 1)" in shaft.message
    assert "power_fluid" not in {item.code for item in findings}
    linked = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        "from swbuild.core.model import Link, NodeType\n"
        'v = Vehicle("t")\n'
        "v.place(parts.SmallElectricMotor)\n"
        "v.model.links.append(Link(type=NodeType.POWER, a=(0, 0, 1), b=(0, 0, 1)))\n"
        "v.model.links.append(Link(type=NodeType.ELECTRIC, a=(0, 0, 0), b=(0, 0, 0)))\n",
    )
    still = check(linked.model)
    assert "power_fluid" not in {item.code for item in still}
    assert _one(still, "electric").severity is Severity.ERROR
    assert _one(still, "motor_shaft").severity is Severity.ERROR
    sourced = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        'v = Vehicle("t")\n'
        "motor = v.place(parts.SmallElectricMotor)\n"
        "battery = v.place(parts.SmallBattery, at=(3, 0, 0))\n"
        "v.wire(battery.electric, motor.electric)\n",
    )
    assert "electric" not in {item.code for item in check(sourced.model)}
    propeller = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        'v = Vehicle("t")\n'
        "v.place(parts.Propeller)\n",
    )
    loose = _one(check(propeller.model), "power_fluid")
    assert loose.severity is Severity.WARNING


def test_seat_path_and_missing_seat(tmp_path: Path) -> None:
    bare = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        'v = Vehicle("t")\n'
        "v.place(parts.Block)\n",
    )
    seatless = _one(check(bare.model), "no_seat")
    assert seatless.severity is Severity.WARNING
    assert seatless.line == 3
    unwired = _build(
        tmp_path,
        "from swbuild import NORTH, Vehicle, parts\n"
        'v = Vehicle("t")\n'
        "v.place(parts.PilotSeat, at=(0, 0, 0), facing=NORTH)\n"
        "v.place(parts.SmallElectricMotor, at=(0, 0, 3), facing=NORTH)\n",
    )
    path = _one(check(unwired.model), "seat_path")
    assert path.line == 3
    assert "no_seat" not in {item.code for item in check(unwired.model)}
    wired = _build(
        tmp_path,
        "from swbuild import NORTH, Vehicle, parts\n"
        'v = Vehicle("t")\n'
        "seat = v.place(parts.PilotSeat, at=(0, 0, 0), facing=NORTH)\n"
        "motor = v.place(parts.SmallElectricMotor, at=(0, 0, 3), facing=NORTH)\n"
        "v.wire(seat.axis_2, motor.throttle)\n",
    )
    assert "seat_path" not in {item.code for item in check(wired.model)}


def test_component_count_thresholds(tmp_path: Path) -> None:
    assert COMPONENT_ERROR_AT == 131072
    assert COMPONENT_WARN_AT == 100000
    vehicle = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        'v = Vehicle("t")\n'
        "v.place(parts.Block, at=(0, 0, 0))\n"
        "v.place(parts.Block, at=(1, 0, 0))\n"
        "v.place(parts.Block, at=(2, 0, 0))\n",
    )
    error = _one(check(vehicle.model, error_at=3, warn_at=100), "component_count")
    assert error.severity is Severity.ERROR
    assert error.line == 3
    warning = _one(check(vehicle.model, error_at=10, warn_at=3), "component_count")
    assert warning.severity is Severity.WARNING


def test_floating_body_and_a_single_body(tmp_path: Path) -> None:
    split = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        "from swbuild.core.model import Body, Component, Paint\n"
        "from swbuild.core.orient import Orientation\n"
        'v = Vehicle("t")\n'
        "v.place(parts.Block, at=(0, 0, 0))\n"
        "v.model.bodies.append(Body(unique_id=2, components=[Component(\n"
        '    definition_id="01_block",\n'
        "    origin=(10, 0, 0),\n"
        "    rotation=Orientation.NORTH_UP,\n"
        "    rotation_explicit=True,\n"
        '    paint=Paint(surfaces=("C2C3C7",) * 6),\n'
        '    source_file="script.py",\n'
        "    source_line=6,\n"
        ")]))\n",
    )
    floating = [item for item in check(split.model) if item.code == "floating_body"]
    assert floating
    assert all(item.severity is Severity.WARNING for item in floating)
    assert any(item.line == 6 for item in floating)
    raft = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        'v = Vehicle("t")\n'
        "v.place(parts.Block, at=(0, 0, 0))\n"
        "v.place(parts.Block, at=(5, 0, 0))\n",
    )
    assert "floating_body" not in {item.code for item in check(raft.model)}


def test_unknown_definition(tmp_path: Path) -> None:
    vehicle = _build(
        tmp_path,
        "from swbuild import Vehicle, parts\n"
        'v = Vehicle("t")\n'
        "block = v.place(parts.Block)\n"
        'block.component.definition_id = "missing_part"\n',
    )
    found = _one(check(vehicle.model), "unknown_part")
    assert found.severity is Severity.ERROR
    assert found.line == 3
