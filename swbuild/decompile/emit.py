# pyright: strict

"""Turn a vehicle into Python. Re-running that script rebuilds the projection.

Patterns are tried in order: array, box, mirror, then one ``place``. Links
become ``wire``. A link that does not land on a matching port becomes a
comment. Positions are voxels (0.25 m).
"""

from __future__ import annotations

from swbuild.api.parts import CATALOG
from swbuild.catalog.import_defs import snake_name
from swbuild.catalog.schema import Direction
from swbuild.core._assert import assert_never
from swbuild.core.geom import world_voxel
from swbuild.core.model import Component, NodeType, Vehicle, assumed_rotation
from swbuild.core.orient import Orientation, RawMatrix
from swbuild.decompile.patterns import (
    ArrayGroup,
    BoxGroup,
    MirrorGroup,
    take_array,
    take_box,
    take_mirror,
)

_DEFAULT_PAINT = "C2C3C7"

type _Op = ArrayGroup | BoxGroup | MirrorGroup | Component


def decompile(model: Vehicle, name: str | None = None) -> str:
    """Python that rebuilds ``model`` when executed.

    ``name`` is the ``Vehicle`` constructor argument. It defaults to the
    model's name, or ``vehicle``. The script binds the vehicle to ``v``.
    Unknown definition ids are skipped with a comment. Raises nothing.
    """
    vehicle_name = name or model.name or "vehicle"
    remaining = [component for _body, _index, component in model.all_components()]
    ops: list[_Op] = []
    while remaining:
        array = take_array(remaining)
        if array is not None:
            ops.append(array)
            _drop(remaining, array.components)
            continue
        box = take_box(remaining)
        if box is not None:
            ops.append(box)
            _drop(remaining, box.components)
            continue
        mirror = take_mirror(remaining)
        if mirror is not None:
            ops.append(mirror)
            _drop(remaining, (mirror.source, mirror.copy))
            continue
        ops.append(remaining.pop(0))
    expressions = _expressions(ops)
    lines = _header(ops)
    lines.append(f"v = Vehicle({vehicle_name!r})")
    if len(model.bodies) > 1:
        lines.append("# extra bodies were placed on the single script body")
    lines.extend(_emit_ops(ops, expressions))
    lines.extend(_emit_links(model, expressions))
    return "\n".join(lines) + "\n"


def _header(ops: list[_Op]) -> list[str]:
    orientations: set[str] = set()
    needs_default = False
    needs_raw = False
    for component in _components(ops):
        if not component.rotation_explicit:
            if _omits_r(component):
                needs_default = True
            continue
        match component.rotation:
            case Orientation.NORTH_UP:
                pass
            case Orientation() as named:
                orientations.add(named.name)
            case RawMatrix():
                needs_raw = True
            case _ as unreachable:
                assert_never(unreachable)
    public = {"Vehicle", "parts", *orientations}
    if needs_default:
        public.add("DEFAULT")
    lines = [f"from swbuild import {', '.join(sorted(public))}"]
    if needs_raw:
        lines.append("from swbuild.core.orient import RawMatrix")
    lines.append("")
    return lines


def _emit_ops(ops: list[_Op], expressions: dict[int, str]) -> list[str]:
    lines: list[str] = []
    array_index = 0
    box_index = 0
    for op in ops:
        match op:
            case ArrayGroup() as array:
                array_index += 1
                extra = _style_args(array.components[0])
                lines.append(
                    f"_array_{array_index} = v.array("
                    f"parts.{_class(array.components[0])}, at={array.start}, "
                    f"step={array.step}, count={len(array.components)}{extra})"
                )
                for index in range(len(array.components)):
                    lines.extend(
                        _paint_followups(f"_array_{array_index}[{index}]", array.components[0])
                    )
            case BoxGroup() as box:
                box_index += 1
                extra = _style_args(box.components[0])
                lines.append(
                    f"_box_{box_index} = v.box("
                    f"parts.{_class(box.components[0])}, {box.start}, {box.end}{extra})"
                )
                for index in range(len(box.components)):
                    lines.extend(_paint_followups(f"_box_{box_index}[{index}]", box.components[0]))
            case MirrorGroup() as mirror:
                source = expressions[mirror.source.uid]
                copy = expressions[mirror.copy.uid]
                lines.append(f"with v.mirror(axis={mirror.axis!r}):")
                lines.append(
                    f"    {source} = v.place(parts.{_class(mirror.source)}"
                    f"{_style_args(mirror.source, at=mirror.source.origin)})"
                )
                lines.extend(f"    {line}" for line in _paint_followups(source, mirror.source))
                lines.append(f"{copy} = v.handles()[-1]")
            case Component() as component:
                if CATALOG.get(component.definition_id) is None:
                    lines.append(
                        f"# unknown part {component.definition_id} at {component.origin}"
                    )
                    continue
                label = expressions[component.uid]
                lines.append(
                    f"{label} = v.place(parts.{_class(component)}"
                    f"{_style_args(component, at=component.origin)})"
                )
                lines.extend(_paint_followups(label, component))
            case _ as unreachable:
                assert_never(unreachable)
    return lines


def _style_args(component: Component, at: tuple[int, int, int] | None = None) -> str:
    return _rotation_args(component, at=at) + _paint_kw(component)


def _paint_kw(component: Component) -> str:
    surfaces = component.paint.surfaces
    if _default_paint(surfaces):
        return ""
    colour = surfaces[0]
    uniform = all(item == colour and item not in (None, _DEFAULT_PAINT) for item in surfaces)
    if surfaces and uniform and colour is not None:
        return f", paint={colour!r}"
    return ""


def _paint_followups(name: str, component: Component) -> list[str]:
    if _paint_kw(component) or _default_paint(component.paint.surfaces):
        return []
    pairs = [
        f"{index}: {colour!r}"
        for index, colour in enumerate(component.paint.surfaces)
        if colour not in (None, _DEFAULT_PAINT)
    ]
    if not pairs:
        return []
    return [f"v.paint_surfaces({name}, {{{', '.join(pairs)}}})"]


def _default_paint(surfaces: tuple[str | None, ...]) -> bool:
    if not surfaces:
        return True
    return all(item == _DEFAULT_PAINT for item in surfaces)


def _rotation_args(component: Component, at: tuple[int, int, int] | None = None) -> str:
    args: list[str] = []
    if at is not None:
        args.append(f"at={at}")
    if not component.rotation_explicit:
        if _omits_r(component):
            args.append("rotation=DEFAULT")
    else:
        match component.rotation:
            case Orientation.NORTH_UP:
                pass
            case Orientation() as named:
                args.append(f"rotation={named.name}")
            case RawMatrix() as raw:
                args.append(f"rotation=RawMatrix({raw.values!r})")
            case _ as unreachable:
                assert_never(unreachable)
    if not args:
        return ""
    return ", " + ", ".join(args)


def _emit_links(model: Vehicle, expressions: dict[int, str]) -> list[str]:
    ports = _ports(model, expressions)
    lines: list[str] = []
    for link in model.links:
        source = _match(ports, link.a, link.type, Direction.OUT)
        dest = _match(ports, link.b, link.type, Direction.IN)
        if source is None or dest is None:
            kind = link.type.name.lower()
            lines.append(f"# dangling link {kind} {link.a} -> {link.b}")
            continue
        verb = "pipe" if link.type in {NodeType.POWER, NodeType.FLUID} else "wire"
        lines.append(f"v.{verb}({source}, {dest})")
    return lines


def _ports(
    model: Vehicle, expressions: dict[int, str]
) -> list[tuple[str, Direction, NodeType, tuple[int, int, int]]]:
    found: list[tuple[str, Direction, NodeType, tuple[int, int, int]]] = []
    for _body, _index, component in model.all_components():
        token = CATALOG.get(component.definition_id)
        label = expressions.get(component.uid)
        if token is None or label is None:
            continue
        for port in token.definition.ports:
            voxel = world_voxel(
                component.origin,
                assumed_rotation(component),
                component.mirror,
                port.position,
            )
            found.append((f"{label}.{port.attr}", port.direction, port.type, voxel))
    return found


def _match(
    ports: list[tuple[str, Direction, NodeType, tuple[int, int, int]]],
    voxel: tuple[int, int, int],
    node_type: NodeType,
    direction: Direction,
) -> str | None:
    for label, port_direction, port_type, at in ports:
        if at == voxel and port_type is node_type and port_direction is direction:
            return label
    return None


def _expressions(ops: list[_Op]) -> dict[int, str]:
    expressions: dict[int, str] = {}
    array_index = 0
    box_index = 0
    counts: dict[str, int] = {}
    for op in ops:
        match op:
            case ArrayGroup() as array:
                array_index += 1
                for index, component in enumerate(array.components):
                    expressions[component.uid] = f"_array_{array_index}[{index}]"
            case BoxGroup() as box:
                box_index += 1
                for index, component in enumerate(box.components):
                    expressions[component.uid] = f"_box_{box_index}[{index}]"
            case MirrorGroup() as mirror:
                expressions[mirror.source.uid] = _individual(counts, mirror.source)
                expressions[mirror.copy.uid] = _individual(counts, mirror.copy)
            case Component() as component:
                expressions[component.uid] = _individual(counts, component)
            case _ as unreachable:
                assert_never(unreachable)
    return expressions


def _individual(counts: dict[str, int], component: Component) -> str:
    token = CATALOG.get(component.definition_id)
    label = token.__name__ if token is not None else "part"
    raw = snake_name(label)
    count = counts.get(raw, 0) + 1
    counts[raw] = count
    if count == 1:
        return raw
    return f"{raw}_{count}"


def _components(ops: list[_Op]) -> list[Component]:
    found: list[Component] = []
    for op in ops:
        match op:
            case ArrayGroup() as array:
                found.extend(array.components)
            case BoxGroup() as box:
                found.extend(box.components)
            case MirrorGroup() as mirror:
                found.append(mirror.source)
                found.append(mirror.copy)
            case Component() as component:
                found.append(component)
            case _ as unreachable:
                assert_never(unreachable)
    return found


def _omits_r(component: Component) -> bool:
    token = CATALOG.get(component.definition_id)
    if token is None:
        return False
    return token.definition.omits_default_r()


def _class(component: Component) -> str:
    token = CATALOG.get(component.definition_id)
    if token is None:
        return "Block"
    return token.__name__


def _drop(remaining: list[Component], used: tuple[Component, ...]) -> None:
    gone = {id(item) for item in used}
    remaining[:] = [item for item in remaining if id(item) not in gone]
