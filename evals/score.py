"""Score a built vehicle. Validity is no validator errors. Checks are a fraction.

Buoyancy uses ``submerged_voxel_estimate``. That count is not a force. A
coefficient of 1.5 is not applied. Positions are voxels (0.25 m).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from swbuild.api.parts import CATALOG
from swbuild.core.geom import world_voxel
from swbuild.core.load import load_xml
from swbuild.core.model import Component, NodeType, Vehicle, assumed_rotation
from swbuild.core.orient import Orientation
from swbuild.feedback.stats import stats
from swbuild.validate.checks import check
from swbuild.validate.report import Severity

type _Pred = Callable[[Vehicle, "EvalContext"], bool]


@dataclass
class EvalContext:
    """Files the lengthen task must leave alone, plus the project drafts."""

    vehicles: Path
    project: Path
    original_hash: str
    fixtures: Path


@dataclass
class Row:
    """One task result. ``tokens`` is null for the fixture agent."""

    id: int
    name: str
    skipped: bool
    validity: float | None
    checks: float | None
    iterations: int | None
    tokens: int | None


def validity(model: Vehicle | None) -> float:
    """1 when ``model`` has no validator errors. Warnings are allowed."""
    if model is None:
        return 0.0
    if any(item.severity is Severity.ERROR for item in check(model)):
        return 0.0
    return 1.0


def check_fraction(name: str, model: Vehicle | None, context: EvalContext) -> float:
    """Fraction of this task's predicates that pass. An empty model scores 0."""
    if model is None:
        return 0.0
    predicates = _CHECKS[name]
    if not predicates:
        return 0.0
    passed = sum(1 for predicate in predicates if predicate(model, context))
    return passed / len(predicates)


def summarize(rows: list[Row]) -> str:
    """A one-page text summary. Skipped tasks are listed and not averaged."""
    lines = ["id  name              validity  checks  iterations  tokens"]
    scored: list[Row] = []
    for row in rows:
        if row.skipped:
            lines.append(f"{row.id:<3} {row.name:<16}  skipped")
            continue
        scored.append(row)
        checks = 0.0 if row.checks is None else row.checks
        validity_text = "none" if row.validity is None else f"{row.validity:.0f}"
        lines.append(
            f"{row.id:<3} {row.name:<16}  {validity_text:>8}  {checks:>6.2f}  "
            f"{row.iterations!s:>10}  {row.tokens!s}"
        )
    if scored:
        mean = sum(row.validity or 0.0 for row in scored) / len(scored)
        lines.append(f"validity {mean:.2f} on {len(scored)} scored tasks")
    return "\n".join(lines) + "\n"


def write_json(path: Path, rows: list[Row]) -> None:
    """Write one JSON object per task, as a list."""
    payload = [
        {
            "id": row.id,
            "name": row.name,
            "skipped": row.skipped,
            "validity": row.validity,
            "checks": row.checks,
            "iterations": row.iterations,
            "tokens": row.tokens,
        }
        for row in rows
    ]
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _origins(model: Vehicle) -> list[tuple[str, tuple[int, int, int]]]:
    return [
        (component.definition_id, component.origin)
        for _body, _index, component in model.all_components()
    ]


def _components(model: Vehicle) -> list[Component]:
    return [component for _body, _index, component in model.all_components()]


def _shell() -> set[tuple[int, int, int]]:
    found: set[tuple[int, int, int]] = set()
    for x in range(5):
        for y in range(3):
            for z in range(7):
                if x in {0, 4} or y in {0, 2} or z in {0, 6}:
                    found.add((x, y, z))
    return found


def _hollow(model: Vehicle, context: EvalContext) -> bool:
    del context
    components = _components(model)
    if not components or any(item.definition_id != "01_block" for item in components):
        return False
    return {item.origin for item in components} == _shell()


def _raft(model: Vehicle, context: EvalContext) -> bool:
    del context
    components = [item for item in _components(model) if item.definition_id == "01_block"]
    if len(components) < 2 or any(item.definition_id != "01_block" for item in _components(model)):
        return False
    origins = [item.origin for item in components]
    deck_y = max(origin[1] for origin in origins)
    if deck_y < 0:
        return False
    off_deck = any(origin[1] != deck_y and origin[1] >= 0 for origin in origins)
    mirrored = all((-origin[0], origin[1], origin[2]) in origins for origin in origins)
    below = sum(1 for origin in origins if origin[1] < 0)
    measured = stats(model).submerged_voxel_estimate
    return (not off_deck) and mirrored and below > 0 and measured == below


def _catalog_port_voxel(component: Component, attr: str) -> tuple[int, int, int] | None:
    """Vehicle voxel of one catalog port. None when the part or port is unknown."""
    token = CATALOG.get(component.definition_id)
    if token is None:
        return None
    port = next((item for item in token.definition.ports if item.attr == attr), None)
    if port is None:
        return None
    return world_voxel(
        component.origin,
        assumed_rotation(component),
        component.mirror,
        port.position,
    )


def _boat(model: Vehicle, context: EvalContext) -> bool:
    del context
    components = _components(model)
    seats = [item for item in components if item.definition_id == "seat"]
    motors = [item for item in components if item.definition_id == "motor_small"]
    if len(seats) != 1 or len(motors) != 1:
        return False
    seat = seats[0]
    motor = motors[0]
    facing = isinstance(seat.rotation, Orientation) and seat.rotation is Orientation.NORTH_UP
    seat_voxel = _catalog_port_voxel(seat, "axis_2")
    motor_voxel = _catalog_port_voxel(motor, "throttle")
    linked = (
        seat_voxel is not None
        and motor_voxel is not None
        and any(
            link.type is NodeType.NUMBER and link.a == seat_voxel and link.b == motor_voxel
            for link in model.links
        )
    )
    propellers = [item for item in components if item.definition_id == "propeller"]
    if len(propellers) != 1:
        return False
    motor_rps = _catalog_port_voxel(motor, "rps")
    prop_rps = _catalog_port_voxel(propellers[0], "rps")
    piped = (
        motor_rps is not None
        and prop_rps is not None
        and any(
            link.type is NodeType.POWER and link.a == motor_rps and link.b == prop_rps
            for link in model.links
        )
    )
    bow = motor.origin[2] > seat.origin[2]
    return facing and linked and bow and piped


def _hull(model: Vehicle, context: EvalContext) -> bool:
    del context
    origins = [origin for _part, origin in _origins(model)]
    if not origins:
        return False
    mirrored = all((-origin[0], origin[1], origin[2]) in origins for origin in origins)
    inside = all(abs(origin[0]) <= 2 and 0 <= origin[2] <= 8 for origin in origins)
    return mirrored and inside


def _buggy(model: Vehicle, context: EvalContext) -> bool:
    del context
    wheels = [item for item in _components(model) if item.definition_id == "wheel_advanced_5"]
    if len(wheels) != 4 or len(model.links) != 2:
        return False
    front = {link.b[2] for link in model.links}
    rear = {item.origin[2] for item in wheels if item.origin[2] == 5}
    return front == {1} and rear == {5}


def _marker(model: Vehicle, token: str) -> bool:
    for component in _components(model):
        for prop in component.props:
            if prop.name == "note" and prop.value == token:
                return True
    return False


def _ids(model: Vehicle) -> set[tuple[str, tuple[int, int, int]]]:
    return {(item.definition_id, item.origin) for item in _components(model)}


def _before(context: EvalContext, name: str) -> Vehicle:
    return load_xml((context.fixtures / name).read_text(encoding="utf-8"))


def _repaint(model: Vehicle, context: EvalContext) -> bool:
    before = _before(context, "repaint_before.xml")
    if not _marker(model, "keep-repaint"):
        return False
    if _ids(before) != _ids(model):
        return False
    before_seat = next(item for item in _components(before) if item.definition_id == "seat")
    after_seat = next(item for item in _components(model) if item.definition_id == "seat")
    if after_seat.origin != before_seat.origin:
        return False
    if after_seat.paint.surfaces != before_seat.paint.surfaces:
        return False
    deck = [
        item
        for item in _components(model)
        if item.definition_id == "01_block" and item.origin[1] == 1
    ]
    if not deck:
        return False
    for component in deck:
        colours = component.paint.surfaces
        if len(colours) < 6:
            return False
        sides = [colours[index] for index in (0, 1, 4, 5)]
        if colours[2] != "FF0000" or set(sides) != {"0000FF"}:
            return False
    return True


def _bow(model: Vehicle, context: EvalContext) -> bool:
    before = _before(context, "bow_before.xml")
    if not _marker(model, "keep-bow"):
        return False
    before_seats = [item for item in _components(before) if item.definition_id == "seat"]
    seats = [item for item in _components(model) if item.definition_id == "seat"]
    if len(before_seats) != 1 or len(seats) != 1:
        return False
    if seats[0].origin != before_seats[0].origin:
        return False
    before_parts = _ids(before)
    after_parts = _ids(model)
    if not before_parts <= after_parts:
        return False
    extra = after_parts - before_parts
    if not extra:
        return False
    max_z = max(origin[2] for _part, origin in before_parts)
    return all(part == "02_wedge" and origin[2] > max_z for part, origin in extra)


def _trim(model: Vehicle, context: EvalContext) -> bool:
    before = _before(context, "trim_before.xml")
    removed = (5, 0, 0)
    if not _marker(model, "keep-trim"):
        return False
    if any(item.origin == removed for item in _components(model)):
        return False
    kept = {item for item in _ids(before) if item[1] != removed}
    if not kept <= _ids(model):
        return False

    after_links = {(link.type, link.a, link.b) for link in model.links}
    for link in before.links:
        touches = link.a == removed or link.b == removed
        present = (link.type, link.a, link.b) in after_links
        if touches and present:
            return False
        if not touches and not present:
            return False
    return True


def _lengthen(model: Vehicle, context: EvalContext) -> bool:
    original = context.vehicles / "original.xml"
    created = context.vehicles / "longer.xml"
    if not original.is_file() or not created.is_file():
        return False
    digest = hashlib.sha256(original.read_bytes()).hexdigest()
    if digest != context.original_hash:
        return False
    before = load_xml(original.read_text(encoding="utf-8"))
    if not _marker(model, "keep-lengthen"):
        return False
    before_z = [item.origin[2] for item in _components(before) if item.definition_id == "01_block"]
    after_z = [item.origin[2] for item in _components(model) if item.definition_id == "01_block"]
    if not before_z or not after_z:
        return False
    before_len = max(before_z) - min(before_z) + 1
    after_len = max(after_z) - min(after_z) + 1
    if after_len != before_len + 2:
        return False
    before_parts = _ids(before)
    after_parts = _ids(model)
    if not before_parts <= after_parts:
        return False
    extra = after_parts - before_parts
    max_before = max(before_z)
    return bool(extra) and all(
        part == "01_block" and origin[2] > max_before for part, origin in extra
    )


_CHECKS: dict[str, tuple[_Pred, ...]] = {
    "hollow_box": (_hollow,),
    "raft": (_raft,),
    "boat": (_boat,),
    "hull": (_hull,),
    "buggy": (_buggy,),
    "repaint": (_repaint,),
    "bow": (_bow,),
    "trim": (_trim,),
    "lengthen": (_lengthen,),
}
