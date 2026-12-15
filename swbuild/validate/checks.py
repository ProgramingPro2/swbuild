# pyright: strict

"""Vehicle checks. Each finding carries the script file and line of the part.

Positions are voxels (0.25 m). A missing catalog id is an error. Omitted ``r``
on a part the API placed is an error except for a wheel (the upright default).
Imported raw matrices and dangling links are warnings. One body is treated as
connected. Component count errors at 131072 and warns at 100000; tests may
pass a lower ``error_at`` or ``warn_at``.

A motor with no number link on Throttle, no electric source, or no power path
from its power port to a propeller or powered wheel is an error. Other
unconnected power and fluid ports stay warnings.
"""

from __future__ import annotations

from dataclasses import dataclass

from swbuild.api.parts import CATALOG
from swbuild.catalog.schema import Direction, PartDef, PortDef
from swbuild.core.geom import world_voxel
from swbuild.core.model import Component, NodeType, Vehicle, assumed_rotation
from swbuild.core.orient import RawMatrix
from swbuild.validate.report import Diagnostic, Severity

COMPONENT_ERROR_AT = 131072
COMPONENT_WARN_AT = 100000

type Vec3 = tuple[int, int, int]
type Box = tuple[Vec3, Vec3]


@dataclass(frozen=True)
class _Site:
    body_index: int
    component_index: int
    port_index: int
    component: Component
    port: PortDef
    voxel: Vec3


def check(
    model: Vehicle,
    *,
    workbench: Box | None = None,
    error_at: int = COMPONENT_ERROR_AT,
    warn_at: int = COMPONENT_WARN_AT,
) -> list[Diagnostic]:
    """Run every check. ``workbench`` is an inclusive voxel box, or None.

    ``error_at`` and ``warn_at`` default to 131072 and 100000. A count at or
    above ``error_at`` is an error. A count at or above ``warn_at`` and below
    ``error_at`` is a warning. Raises nothing; unknown parts are findings.
    """
    findings: list[Diagnostic] = []
    located = model.all_components()
    _count(findings, located, error_at, warn_at)
    definitions: dict[int, PartDef | None] = {}
    for _body_index, _index, component in located:
        definitions[id(component)] = _definition(component, findings)
    _overlaps(findings, located, definitions)
    _workbench(findings, located, workbench)
    _rotations(findings, located, definitions)
    _surfaces(findings, located, definitions)
    sites = _sites(located, definitions)
    _links(findings, model, sites)
    _power_fluid(findings, model, sites)
    _seat_and_electric(findings, model, located, definitions, sites)
    _motor_drive(findings, model, definitions, sites)
    _floating(findings, model, located, definitions)
    return findings


def _definition(component: Component, findings: list[Diagnostic]) -> PartDef | None:
    token = CATALOG.get(component.definition_id)
    if token is None:
        findings.append(
            _finding(
                Severity.ERROR,
                "unknown_part",
                f"unknown definition {component.definition_id!r}",
                component,
            )
        )
        return None
    return token.definition


def _count(
    findings: list[Diagnostic],
    located: list[tuple[int, int, Component]],
    error_at: int,
    warn_at: int,
) -> None:
    count = len(located)
    anchor = located[0][2] if located else None
    if count >= error_at:
        findings.append(
            _finding(
                Severity.ERROR,
                "component_count",
                f"{count} components is at or above the {error_at} spawn limit",
                anchor,
            )
        )
        return
    if count >= warn_at:
        findings.append(
            _finding(
                Severity.WARNING,
                "component_count",
                f"{count} components is at or above {warn_at}",
                anchor,
            )
        )


def _overlaps(
    findings: list[Diagnostic],
    located: list[tuple[int, int, Component]],
    definitions: dict[int, PartDef | None],
) -> None:
    occupied: dict[tuple[int, Vec3], Component] = {}
    for body_index, _index, component in located:
        part = definitions[id(component)]
        if part is None:
            continue
        for local in part.physical_positions():
            voxel = world_voxel(
                component.origin,
                assumed_rotation(component),
                component.mirror,
                local,
            )
            key = (body_index, voxel)
            previous = occupied.get(key)
            if previous is not None:
                findings.append(
                    _finding(
                        Severity.ERROR,
                        "overlap",
                        f"{component.definition_id} at {voxel} overlaps "
                        f"{previous.definition_id} at {voxel}",
                        component,
                    )
                )
            else:
                occupied[key] = component


def _workbench(
    findings: list[Diagnostic],
    located: list[tuple[int, int, Component]],
    workbench: Box | None,
) -> None:
    if workbench is None:
        return
    low, high = workbench
    for _body_index, _index, component in located:
        origin = component.origin
        outside = False
        for axis in range(3):
            if origin[axis] < low[axis] or origin[axis] > high[axis]:
                outside = True
        if outside:
            findings.append(
                _finding(
                    Severity.WARNING,
                    "workbench",
                    f"origin {origin} is outside the workbench {low}..{high}",
                    component,
                )
            )


def _rotations(
    findings: list[Diagnostic],
    located: list[tuple[int, int, Component]],
    definitions: dict[int, PartDef | None],
) -> None:
    for _body_index, _index, component in located:
        part = definitions[id(component)]
        if isinstance(component.rotation, RawMatrix):
            imported = component.source_file is None
            findings.append(
                _finding(
                    Severity.WARNING if imported else Severity.ERROR,
                    "rotation",
                    "rotation is not one of the 24 named orientations",
                    component,
                )
            )
        if component.source_file is None or component.rotation_explicit:
            continue
        if part is not None and part.omits_default_r():
            continue
        findings.append(
            _finding(
                Severity.ERROR,
                "omitted_r",
                f"{component.definition_id} omitted r; only the wheel default may do that",
                component,
            )
        )


def _surfaces(
    findings: list[Diagnostic],
    located: list[tuple[int, int, Component]],
    definitions: dict[int, PartDef | None],
) -> None:
    for _body_index, _index, component in located:
        part = definitions[id(component)]
        if part is None:
            continue
        expected = len(part.surfaces)
        actual = len(component.paint.surfaces)
        if actual != expected:
            findings.append(
                _finding(
                    Severity.ERROR,
                    "surface_count",
                    f"sc has {actual} colours and {component.definition_id} has {expected}",
                    component,
                )
            )


def _sites(
    located: list[tuple[int, int, Component]],
    definitions: dict[int, PartDef | None],
) -> list[_Site]:
    sites: list[_Site] = []
    for body_index, component_index, component in located:
        part = definitions[id(component)]
        if part is None:
            continue
        for port_index, port in enumerate(part.ports):
            voxel = world_voxel(
                component.origin,
                assumed_rotation(component),
                component.mirror,
                port.position,
            )
            sites.append(
                _Site(
                    body_index=body_index,
                    component_index=component_index,
                    port_index=port_index,
                    component=component,
                    port=port,
                    voxel=voxel,
                )
            )
    return sites


def _links(findings: list[Diagnostic], model: Vehicle, sites: list[_Site]) -> None:
    for link in model.links:
        ends = (
            _matching(sites, link.a, link.type),
            _matching(sites, link.b, link.type),
        )
        api = link.source_file is not None
        if not ends[0] or not ends[1]:
            findings.append(
                Diagnostic(
                    severity=Severity.ERROR if api else Severity.WARNING,
                    code="link",
                    message=(
                        f"link {link.type.name.lower()} {link.a} -> {link.b} "
                        "does not match a port of that type"
                    ),
                    file=link.source_file or "",
                    line=link.source_line or 1,
                    column=0,
                )
            )
            continue
        if link.endpoints is None:
            continue
        left_ref, right_ref = link.endpoints
        left = _by_ref(sites, left_ref.body_index, left_ref.component_index, left_ref.port_index)
        right = _by_ref(
            sites, right_ref.body_index, right_ref.component_index, right_ref.port_index
        )
        if left is None or right is None:
            findings.append(
                Diagnostic(
                    severity=Severity.ERROR,
                    code="link",
                    message=(
                        f"link {link.type.name.lower()} {link.a} -> {link.b} "
                        "has an unresolved endpoint"
                    ),
                    file=link.source_file or "",
                    line=link.source_line or 1,
                    column=0,
                )
            )
            continue
        bad_direction = (
            left.port.direction is not Direction.OUT or right.port.direction is not Direction.IN
        )
        bad_type = left.port.type is not right.port.type
        if bad_direction or bad_type:
            findings.append(
                Diagnostic(
                    severity=Severity.ERROR,
                    code="wire",
                    message=(
                        f"wire {left.port.attr} -> {right.port.attr}: "
                        f"{left.port.direction.value} {left.port.type.name.lower()} to "
                        f"{right.port.direction.value} {right.port.type.name.lower()}"
                    ),
                    file=link.source_file or "",
                    line=link.source_line or 1,
                    column=0,
                )
            )


def _power_fluid(findings: list[Diagnostic], model: Vehicle, sites: list[_Site]) -> None:
    watched = {NodeType.POWER, NodeType.FLUID}
    for site in sites:
        if site.port.type not in watched:
            continue
        if _motor_power(site):
            continue
        if _shares_link(model, site):
            continue
        if _touches_opposite(sites, site):
            continue
        findings.append(
            _finding(
                Severity.WARNING,
                "power_fluid",
                f"{site.port.type.name.lower()} port {site.port.label!r} at {site.voxel} "
                "neither touches an opposite port nor shares a link",
                site.component,
            )
        )


def _seat_and_electric(
    findings: list[Diagnostic],
    model: Vehicle,
    located: list[tuple[int, int, Component]],
    definitions: dict[int, PartDef | None],
    sites: list[_Site],
) -> None:
    seats = [
        component
        for _body, _index, component in located
        if _role(definitions.get(id(component)), "seat")
    ]
    if not seats:
        anchor = located[0][2] if located else None
        findings.append(_finding(Severity.WARNING, "no_seat", "vehicle has no seat", anchor))
    else:
        throttle_voxels = {
            site.voxel
            for site in sites
            if _role(definitions.get(id(site.component)), "motor") and site.port.is_throttle()
        }
        for seat in seats:
            seat_outs = {
                site.voxel
                for site in sites
                if site.component is seat and site.port.direction is Direction.OUT
            }
            if throttle_voxels & _reachable(model, seat_outs):
                continue
            findings.append(
                _finding(
                    Severity.WARNING,
                    "seat_path",
                    "seat has no link path to a motor or engine throttle",
                    seat,
                )
            )
    for site in sites:
        if site.port.type is not NodeType.ELECTRIC or site.port.direction is not Direction.IN:
            continue
        if _electric_source(model, site, sites):
            continue
        motor = _role(definitions.get(id(site.component)), "motor")
        if motor:
            findings.append(
                _finding(
                    Severity.ERROR,
                    "electric",
                    f"{site.component.definition_id} electric at {site.voxel} "
                    "has no electric source",
                    site.component,
                )
            )
            continue
        findings.append(
            _finding(
                Severity.WARNING,
                "electric",
                f"electric motor port {site.port.label!r} at {site.voxel} has no electric source",
                site.component,
            )
        )


def _motor_drive(
    findings: list[Diagnostic],
    model: Vehicle,
    definitions: dict[int, PartDef | None],
    sites: list[_Site],
) -> None:
    for site in sites:
        part = definitions.get(id(site.component))
        if part is None or not part.is_motor():
            continue
        if site.port.is_throttle() and not _has_typed_link(model, site.voxel, NodeType.NUMBER):
            findings.append(
                _finding(
                    Severity.ERROR,
                    "motor_throttle",
                    f"{site.component.definition_id} throttle at {site.voxel} has no number link",
                    site.component,
                )
            )
        if site.port.type is NodeType.POWER and not _power_reaches_drive(
            model, sites, site, definitions
        ):
            findings.append(
                _finding(
                    Severity.ERROR,
                    "motor_shaft",
                    f"{site.component.definition_id} {site.port.label} at {site.voxel} "
                    "is not piped to a propeller or powered wheel",
                    site.component,
                )
            )


def _floating(
    findings: list[Diagnostic],
    model: Vehicle,
    located: list[tuple[int, int, Component]],
    definitions: dict[int, PartDef | None],
) -> None:
    if len(model.bodies) < 2:
        return
    voxels: dict[int, set[Vec3]] = {index: set() for index in range(len(model.bodies))}
    owners: dict[int, Component | None] = {index: None for index in range(len(model.bodies))}
    for body_index, _index, component in located:
        if owners[body_index] is None:
            owners[body_index] = component
        part = definitions[id(component)]
        if part is None:
            continue
        for local in part.physical_positions():
            voxels[body_index].add(
                world_voxel(
                    component.origin,
                    assumed_rotation(component),
                    component.mirror,
                    local,
                )
            )
    for index, cells in voxels.items():
        others = [item for other, item in voxels.items() if other != index]
        if any(_sets_touch(cells, item) for item in others):
            continue
        findings.append(
            _finding(
                Severity.WARNING,
                "floating_body",
                f"body {model.bodies[index].unique_id} does not touch another body",
                owners[index],
            )
        )


def _sets_touch(left: set[Vec3], right: set[Vec3]) -> bool:
    for voxel in left:
        for other in right:
            if _manhattan(voxel, other) <= 1:
                return True
    return False


def _matching(sites: list[_Site], voxel: Vec3, node_type: NodeType) -> list[_Site]:
    return [site for site in sites if site.voxel == voxel and site.port.type is node_type]


def _by_ref(sites: list[_Site], body: int, component: int, port: int) -> _Site | None:
    for site in sites:
        if (
            site.body_index == body
            and site.component_index == component
            and site.port_index == port
        ):
            return site
    return None


def _shares_link(model: Vehicle, site: _Site) -> bool:
    for link in model.links:
        if link.type is not site.port.type:
            continue
        if link.a == site.voxel or link.b == site.voxel:
            return True
    return False


def _touches_opposite(sites: list[_Site], site: _Site) -> bool:
    for other in sites:
        if other is site or other.port.type is not site.port.type:
            continue
        if other.port.direction is site.port.direction:
            continue
        if _manhattan(site.voxel, other.voxel) <= 1:
            return True
    return False


def _reachable(model: Vehicle, start: set[Vec3]) -> set[Vec3]:
    seen = set(start)
    stack = list(start)
    while stack:
        voxel = stack.pop()
        for link in model.links:
            other: Vec3 | None = None
            if link.a == voxel:
                other = link.b
            elif link.b == voxel:
                other = link.a
            if other is not None and other not in seen:
                seen.add(other)
                stack.append(other)
    return seen


def _role(part: PartDef | None, kind: str) -> bool:
    if part is None:
        return False
    if kind == "seat":
        return part.is_seat()
    if kind == "motor":
        return part.is_motor()
    return False


def _electric_source(model: Vehicle, site: _Site, sites: list[_Site]) -> bool:
    """True when a different component's electric OUT feeds this input."""
    for link in model.links:
        if link.type is not NodeType.ELECTRIC:
            continue
        other_at: Vec3 | None = None
        if link.a == site.voxel and link.b != site.voxel:
            other_at = link.b
        elif link.b == site.voxel and link.a != site.voxel:
            other_at = link.a
        if other_at is None:
            continue
        for other in sites:
            if other.component is site.component or other.voxel != other_at:
                continue
            if other.port.type is NodeType.ELECTRIC and other.port.direction is Direction.OUT:
                return True
    for other in sites:
        if other.component is site.component:
            continue
        if other.port.type is not NodeType.ELECTRIC or other.port.direction is not Direction.OUT:
            continue
        if _manhattan(site.voxel, other.voxel) <= 1:
            return True
    return False


def _motor_power(site: _Site) -> bool:
    token = CATALOG.get(site.component.definition_id)
    if token is None:
        return False
    return token.definition.is_motor() and site.port.type is NodeType.POWER


def _has_typed_link(model: Vehicle, voxel: Vec3, node_type: NodeType) -> bool:
    for link in model.links:
        if link.type is not node_type:
            continue
        if link.a == voxel and link.b != voxel:
            return True
        if link.b == voxel and link.a != voxel:
            return True
    return False


def _power_reaches_drive(
    model: Vehicle,
    sites: list[_Site],
    start: _Site,
    definitions: dict[int, PartDef | None],
) -> bool:
    """True when ``start`` can reach a propeller or powered-wheel power port."""
    power = [site for site in sites if site.port.type is NodeType.POWER]
    seen = {id(start)}
    stack = [start]
    while stack:
        current = stack.pop()
        if current is not start:
            part = definitions.get(id(current.component))
            if part is not None and (part.is_propeller() or part.is_powered_wheel()):
                return True
        for other in power:
            if id(other) in seen:
                continue
            if _power_joined(model, current, other):
                seen.add(id(other))
                stack.append(other)
    return False


def _power_joined(model: Vehicle, left: _Site, right: _Site) -> bool:
    if _manhattan(left.voxel, right.voxel) <= 1:
        return True
    for link in model.links:
        if link.type is not NodeType.POWER:
            continue
        ends = (link.a, link.b)
        if left.voxel in ends and right.voxel in ends:
            return True
    return False


def _manhattan(left: Vec3, right: Vec3) -> int:
    return abs(left[0] - right[0]) + abs(left[1] - right[1]) + abs(left[2] - right[2])


def _finding(
    severity: Severity,
    code: str,
    message: str,
    component: Component | None,
) -> Diagnostic:
    if component is None:
        return Diagnostic(severity, code, message, "", 1, 0)
    return Diagnostic(
        severity,
        code,
        message,
        component.source_file or "",
        component.source_line or 1,
        0,
    )
