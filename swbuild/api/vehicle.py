# pyright: strict

"""Vehicle builder. Positions are integer voxels. One voxel is 0.25 m.

``place`` and ``box`` default to ``NORTH_UP`` and paint ``C2C3C7`` on every
surface. ``save`` writes a project draft and does not look at the game folder.
"""

from __future__ import annotations

import inspect
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from swbuild.api.export import export_vehicle
from swbuild.api.group import Group, GroupFrame, Placement
from swbuild.api.handles import DEFAULT, DefaultRotation, PartHandle, PartToken, PortEnd
from swbuild.api.hull import hull_from_profile
from swbuild.api.mirror import reflected_placement
from swbuild.api.parts import CATALOG
from swbuild.api.project import env_value, project_root, write_draft
from swbuild.catalog.import_defs import snake_name
from swbuild.catalog.schema import Direction, PartDef
from swbuild.core._assert import assert_never
from swbuild.core.geom import add, world_voxel
from swbuild.core.model import (
    Component,
    Link,
    NodeType,
    Paint,
    PortRef,
    assumed_rotation,
    new_vehicle,
)
from swbuild.core.model import (
    Vehicle as Model,
)
from swbuild.core.orient import (
    NORTH,
    Orientation,
    RawMatrix,
    Rotation,
    apply,
    multiply,
    resolve_orientation,
)
from swbuild.core.save import to_xml

_PKG = Path(__file__).resolve().parent.parent
DEFAULT_PAINT = "C2C3C7"
_REGISTRY: list[Vehicle] = []


_PENDING_EXPORTS: list[str] = []
_REPLAY: ContextVar[bool] = ContextVar("swbuild_replay", default=False)


@contextmanager
def replay_scope() -> Generator[None, None, None]:
    """Skip ``save`` writes while a decompiled script is executed again.

    The replay rebuilds the in-memory vehicle. It does not write a draft or
    export. Vehicles registered for this replay are dropped when it ends.
    """
    token = _REPLAY.set(True)
    before = len(_REGISTRY)
    try:
        yield
    finally:
        del _REGISTRY[before:]
        _REPLAY.reset(token)


def pending_exports() -> list[str]:
    """Draft names a sandboxed script asked to export. The parent performs them."""
    return list(_PENDING_EXPORTS)


def placed_vehicles() -> list[Vehicle]:
    """Vehicles created in this process, oldest first.

    The sandbox reads the last one after it runs a script. Positions on those
    vehicles are voxels (0.25 m).
    """
    return list(_REGISTRY)


def _track(vehicle: Vehicle) -> None:
    """Register a vehicle only for the active replay or sandbox child."""
    if _REPLAY.get() or env_value("SWBUILD_SANDBOX") == "1":
        _REGISTRY.append(vehicle)


class GroupBuilder:
    """The object bound by ``with vehicle.group(...) as bay``.

    ``place`` uses the group's origin and facing. Positions are voxels (0.25 m).
    ``group`` is the record ``instance`` can stamp again.
    """

    def __init__(self, vehicle: Vehicle, group: Group) -> None:
        self._vehicle = vehicle
        self.group = group

    @property
    def name(self) -> str:
        """The group name passed to ``Vehicle.group``."""
        return self.group.name

    def place(
        self,
        part: type[PartToken],
        at: tuple[int, int, int] = (0, 0, 0),
        facing: tuple[int, int, int] | None = None,
        up: tuple[int, int, int] | None = None,
        rotation: Orientation | RawMatrix | DefaultRotation | None = None,
        paint: str | None = None,
    ) -> PartHandle:
        """Place ``part`` in this group's local frame. See ``Vehicle.place``."""
        return self._vehicle.place(
            part,
            at=at,
            facing=facing,
            up=up,
            rotation=rotation,
            paint=paint,
        )


class Vehicle:
    """A vehicle you build by placing parts.

    The name is the draft name you pass to ``save``. One body is created.
    Coordinates are voxels (0.25 m), Y up, +Z north. The default orientation
    is ``NORTH_UP``. The default paint is ``C2C3C7``.

    ``save`` writes ``<project>/drafts/<name>/<revision>.xml``. It does not
    write the Stormworks vehicles folder.     A bad port name raises
    ``AttributeError``. A bad wire, a bad pipe, a non-unit ``box``, or a bad
    mirror axis raises ``ValueError``.
    """

    def __init__(self, name: str) -> None:
        self.name = name
        self.model: Model = new_vehicle(name)
        self.warnings: list[str] = []
        self._handles: list[PartHandle] = []
        self._counts: dict[str, int] = {}
        self._groups: list[GroupFrame] = []
        _track(self)

    @classmethod
    def adopt(cls, name: str, model: Model) -> Vehicle:
        """Use a loaded model as this vehicle without rewriting it.

        Catalog parts get handles. Unknown parts and raw leftovers stay on
        the model. The loaded DOM stays pristine until a later edit calls
        ``mark_dirty``.
        """
        vehicle = cls.__new__(cls)
        vehicle.name = name
        vehicle.model = model
        vehicle.warnings = []
        vehicle._handles = []
        vehicle._counts = {}
        vehicle._groups = []
        for body_index, _index, component in model.all_components():
            token = CATALOG.get(component.definition_id)
            if token is None:
                continue
            vehicle._handles.append(
                PartHandle(
                    name=vehicle._next_name(token),
                    component=component,
                    part=token,
                    body_index=body_index,
                )
            )
        _track(vehicle)
        return vehicle

    def place(
        self,
        part: type[PartToken],
        at: tuple[int, int, int] = (0, 0, 0),
        facing: tuple[int, int, int] | None = None,
        up: tuple[int, int, int] | None = None,
        rotation: Orientation | RawMatrix | DefaultRotation | None = None,
        paint: str | None = None,
    ) -> PartHandle:
        """Place ``part`` at ``at`` (voxels, 0.25 m).

        Default facing is north with up as +Y (``NORTH_UP``). ``facing=NORTH``
        is that orientation. ``facing=UP`` uses ``UP_NORTH``. ``rotation=DEFAULT``
        omits ``r`` (the upright advanced wheel). Any other rotation writes ``r``.

        Raises ``TypeError`` if ``part`` is not a part class, and ``ValueError``
        if ``facing`` and ``rotation`` are both set or the directions are not
        a proper orientation.
        """
        self._require_part(part)
        local_rotation, explicit = _choose_rotation(facing, up, rotation)
        if not explicit and _groups_turn(self._groups):
            explicit = True
        world_at, world_rotation = self._compose(part, at, local_rotation, explicit, paint)
        return self._place_world(part, world_at, world_rotation, explicit, paint, mirror=0)

    def box(
        self,
        part: type[PartToken],
        start: tuple[int, int, int],
        end: tuple[int, int, int],
        facing: tuple[int, int, int] | None = None,
        up: tuple[int, int, int] | None = None,
        rotation: Orientation | RawMatrix | DefaultRotation | None = None,
        paint: str | None = None,
    ) -> list[PartHandle]:
        """Place ``part`` on every voxel of the inclusive range ``start``..``end``.

        Only 1x1x1 parts are accepted. Larger parts raise ``ValueError``; place
        them one at a time. Defaults match ``place`` (``NORTH_UP``, ``C2C3C7``).
        Units are voxels (0.25 m).
        """
        self._require_part(part)
        if not part.definition.is_unit_cube():
            raise ValueError(
                f"{part.title} is not 1×1×1 in voxels; box cannot pack it. "
                "Place it one at a time."
            )
        handles: list[PartHandle] = []
        for x in _span(start[0], end[0]):
            for y in _span(start[1], end[1]):
                for z in _span(start[2], end[2]):
                    handles.append(
                        self.place(
                            part,
                            at=(x, y, z),
                            facing=facing,
                            up=up,
                            rotation=rotation,
                            paint=paint,
                        )
                    )
        return handles

    def array(
        self,
        part: type[PartToken],
        at: tuple[int, int, int],
        step: tuple[int, int, int],
        count: int,
        facing: tuple[int, int, int] | None = None,
        up: tuple[int, int, int] | None = None,
        rotation: Orientation | RawMatrix | DefaultRotation | None = None,
        paint: str | None = None,
    ) -> list[PartHandle]:
        """Place ``part`` ``count`` times, starting at ``at`` and moving by ``step``.

        ``count`` is at least 1. Units are voxels (0.25 m). Defaults match
        ``place``. Raises ``ValueError`` when ``count`` is below 1.
        """
        if count < 1:
            raise ValueError("array count must be at least 1")
        handles: list[PartHandle] = []
        for index in range(count):
            origin = (
                at[0] + step[0] * index,
                at[1] + step[1] * index,
                at[2] + step[2] * index,
            )
            handles.append(
                self.place(
                    part,
                    at=origin,
                    facing=facing,
                    up=up,
                    rotation=rotation,
                    paint=paint,
                )
            )
        return handles

    @contextmanager
    def mirror(
        self,
        axis: str = "x",
        origin: tuple[int, int, int] = (0, 0, 0),
    ) -> Generator[None, None, None]:
        """Reflect placements made in the block across ``axis`` through ``origin``.

        ``axis`` is ``"x"``, ``"y"``, or ``"z"`` in world voxels (0.25 m).
        The default plane passes through the origin. A part on the plane is
        not copied. The copy is a proper rotation when the shape matches one,
        otherwise a ``t`` flag plus a rotation. Raises ``ValueError`` for an
        unknown axis.
        """
        if axis not in {"x", "y", "z"}:
            raise ValueError(f"mirror axis must be 'x', 'y', or 'z', got {axis!r}")
        start = len(self._handles)
        try:
            yield None
        finally:
            added = list(self._handles[start:])
            for handle in added:
                self._reflect(handle, axis, origin)

    @contextmanager
    def group(
        self,
        name: str,
        at: tuple[int, int, int] = (0, 0, 0),
        facing: tuple[int, int, int] | None = None,
        up: tuple[int, int, int] | None = None,
    ) -> Generator[GroupBuilder, None, None]:
        """Open a subassembly at ``at`` with ``facing``.

        Placements inside use the group's local voxels (0.25 m). Nested groups
        compose. The yielded builder's ``group`` can be passed to ``instance``.
        Default facing is ``NORTH_UP``. Raises ``ValueError`` for a bad facing.
        """
        rotation, _explicit = _choose_rotation(facing, up, None)
        if not isinstance(rotation, Orientation):
            raise ValueError("group facing must be one of the 24 orientations")
        record = Group(name=name)
        self._groups.append(GroupFrame(origin=at, rotation=rotation, group=record))
        try:
            yield GroupBuilder(self, record)
        finally:
            self._groups.pop()

    def instance(
        self,
        group: Group | GroupBuilder,
        at: tuple[int, int, int] = (0, 0, 0),
        facing: tuple[int, int, int] | None = None,
        up: tuple[int, int, int] | None = None,
    ) -> list[PartHandle]:
        """Stamp a copy of ``group`` at ``at``.

        Copies components. There is no game-file prefab. Units are voxels
        (0.25 m). Default facing is ``NORTH_UP``. Raises ``ValueError`` for a
        bad facing.
        """
        record = group.group if isinstance(group, GroupBuilder) else group
        rotation, _explicit = _choose_rotation(facing, up, None)
        if not isinstance(rotation, Orientation):
            raise ValueError("instance facing must be one of the 24 orientations")
        frame = GroupFrame(origin=at, rotation=rotation, group=Group(name=record.name))
        self._groups.append(frame)
        try:
            handles: list[PartHandle] = []
            for placement in list(record.placements):
                chosen: Orientation | RawMatrix | DefaultRotation
                if placement.explicit:
                    match placement.rotation:
                        case Orientation() as named:
                            chosen = named
                        case RawMatrix() as raw:
                            chosen = raw
                        case _ as unreachable:
                            assert_never(unreachable)
                else:
                    chosen = DEFAULT
                handles.append(
                    self.place(
                        placement.part,
                        at=placement.at,
                        rotation=chosen,
                        paint=placement.paint,
                    )
                )
            return handles
        finally:
            self._groups.pop()

    def wire(self, source: PortEnd, dest: PortEnd) -> None:
        """Link ``source`` (output) to ``dest`` (input) of the same node type.

        This is the call for bool, number, and electric signals. Power and
        fluid may use ``pipe`` instead. Power, fluid, and electric may also
        touch without a link; this call still writes the link. Raises
        ``ValueError`` when the direction or the type does not match. Voxels
        are 0.25 m.
        """
        if source.direction is not Direction.OUT or dest.direction is not Direction.IN:
            raise ValueError(
                f"wire {source.handle.name}.{source.attr} -> "
                f"{dest.handle.name}.{dest.attr}: "
                f"{source.direction.value} to {dest.direction.value}"
            )
        if source.type is not dest.type:
            raise ValueError(
                f"wire {source.handle.name}.{source.attr} -> "
                f"{dest.handle.name}.{dest.attr}: "
                f"{source.type.name.lower()} output to {dest.type.name.lower()} input"
            )
        self._add_link(source, dest)

    def pipe(self, source: PortEnd, dest: PortEnd) -> None:
        """Link two power ports or two fluid ports. This is the shaft or pipe.

        Node type 2 is power and type 3 is fluid. A number pair or a bool pair
        raises ``ValueError``. When the directions differ, the output comes
        first. Two inputs of the same power or fluid type are allowed, because
        those definitions mark both ends as inputs. Voxels are 0.25 m.
        """
        if source.type is not dest.type:
            raise ValueError(
                f"pipe {source.handle.name}.{source.attr} -> "
                f"{dest.handle.name}.{dest.attr}: "
                f"{source.type.name.lower()} to {dest.type.name.lower()}"
            )
        if source.type is not NodeType.POWER and source.type is not NodeType.FLUID:
            raise ValueError(f"pipe joins power or fluid, not {source.type.name.lower()}")
        crossed = source.direction is not dest.direction
        ordered = source.direction is Direction.OUT and dest.direction is Direction.IN
        if crossed and not ordered:
            raise ValueError(
                f"pipe {source.handle.name}.{source.attr} -> "
                f"{dest.handle.name}.{dest.attr}: "
                f"{source.direction.value} to {dest.direction.value}"
            )
        self._add_link(source, dest)

    def _add_link(self, source: PortEnd, dest: PortEnd) -> None:
        filename, line = _call_site()
        link = Link(
            type=source.type,
            a=source.world_voxel(),
            b=dest.world_voxel(),
            type_explicit=source.type is not NodeType.BOOL,
            endpoints=(
                PortRef(
                    source.handle.body_index,
                    _component_index(self.model, source.handle),
                    _port_index(source),
                    source.label,
                ),
                PortRef(
                    dest.handle.body_index,
                    _component_index(self.model, dest.handle),
                    _port_index(dest),
                    dest.label,
                ),
            ),
            source_line=line,
            source_file=filename,
        )
        self.model.links.append(link)
        self.model.mark_dirty()

    def paint(self, handle: PartHandle, colour: str) -> None:
        """Paint every surface of ``handle``. ``colour`` is hex ``RRGGBB``.

        A short hex value is padded to six digits. ``#`` is optional.
        Raises ``ValueError`` when ``colour`` is not hex. Paint does not move
        the part.
        """
        filled = _colour(colour)
        count = handle.part.surface_count
        handle.component.paint = Paint(
            surfaces=tuple(filled for _index in range(count)),
            base=handle.component.paint.base,
            additive=handle.component.paint.additive,
            glow=handle.component.paint.glow,
        )
        self.model.mark_dirty()

    def paint_surfaces(self, handle: PartHandle, colours: dict[int, str]) -> None:
        """Paint individual surfaces. Keys are surface indexes starting at 0.

        Omitted surfaces stay as they are. Raises ``ValueError`` for an index
        outside the part or a non-hex colour. Units are not changed; this only
        edits ``sc``.
        """
        count = handle.part.surface_count
        current = list(handle.component.paint.surfaces)
        if len(current) != count:
            current = [DEFAULT_PAINT] * count
        for index, colour in colours.items():
            if index < 0 or index >= count:
                raise ValueError(f"surface {index} is outside 0..{count - 1}")
            current[index] = _colour(colour)
        handle.component.paint = Paint(
            surfaces=tuple(current),
            base=handle.component.paint.base,
            additive=handle.component.paint.additive,
            glow=handle.component.paint.glow,
        )
        self.model.mark_dirty()

    def remove(self, handle: PartHandle) -> None:
        """Remove one placed part and links that touch its voxels.

        Raises ``ValueError`` if the handle is not on this vehicle. Voxels are
        0.25 m.
        """
        self._remove_uids({handle.component.uid})

    def remove_region(
        self,
        start: tuple[int, int, int],
        end: tuple[int, int, int],
    ) -> None:
        """Remove every part whose origin lies in the inclusive voxel box."""
        uids: set[int] = set()
        for _body_index, _component_index, component in self.model.all_components():
            if _inside(component.origin, start, end):
                uids.add(component.uid)
        self._remove_uids(uids)

    def handles(self) -> list[PartHandle]:
        """Placed parts in order. The first block is ``block``, the next ``block_2``.

        Names follow placement order, including copies made by ``mirror``.
        Positions on each handle are voxels (0.25 m).
        """
        return list(self._handles)

    def hull_from_profile(self, stations: list[tuple[int, int, int]]) -> None:
        """Fill a solid half-hull and mirror it across X.

        Each station is ``(z, half_beam, deck_y)`` in voxels (0.25 m), inclusive.
        The deck is ``y = deck_y``. A one-voxel rise toward +Z is an unrotated
        wedge. Other slopes stay blocks and append a warning on ``warnings``.
        Raises ``ValueError`` when there are fewer than two stations or two
        stations share a z.
        """
        hull_from_profile(self, stations)

    def save(self, name: str, project: Path | None = None, *, export: bool = False) -> Path:
        """Write the next draft revision under the project directory.

        The project is ``project``, or ``SWBUILD_PROJECT``, or
        ``./swbuild-project``. A sandbox child writes in its current directory.
        ``export=True`` copies the same XML into the vehicles folder, and only
        when that filename does not already exist. On Linux that folder is
        ``SWBUILD_VEHICLES``; if it is unset, export raises ``ExportError``.
        A sandbox child records the request and the parent performs it, so the
        child cannot write the vehicles folder itself. Raises ``ValueError``
        if ``name`` would leave the drafts directory.
        """
        if _REPLAY.get():
            return project_root(project) / "drafts" / name / "0.xml"
        path = write_draft(project_root(project), name, to_xml(self.model))
        if export:
            if env_value("SWBUILD_SANDBOX") == "1":
                _PENDING_EXPORTS.append(name)
            else:
                export_vehicle(path.read_text(encoding="utf-8"), name)
        return path

    def _require_part(self, part: object) -> None:
        if not isinstance(part, type) or not issubclass(part, PartToken):
            raise TypeError("place expects a part class, for example parts.Block")

    def _compose(
        self,
        part: type[PartToken],
        at: tuple[int, int, int],
        rotation: Rotation,
        explicit: bool,
        paint: str | None,
    ) -> tuple[tuple[int, int, int], Rotation]:
        origin = at
        turned = rotation
        for index in range(len(self._groups) - 1, -1, -1):
            frame = self._groups[index]
            frame.group.placements.append(
                Placement(
                    part=part,
                    at=origin,
                    rotation=turned,
                    explicit=explicit,
                    paint=paint,
                )
            )
            moved = apply(frame.rotation, origin)
            origin = add(frame.origin, moved)
            turned = multiply(frame.rotation, turned)
        return origin, turned

    def _place_world(
        self,
        part: type[PartToken],
        origin: tuple[int, int, int],
        rotation: Rotation,
        explicit: bool,
        paint: str | None,
        mirror: int,
        surfaces: tuple[str | None, ...] | None = None,
    ) -> PartHandle:
        filename, line = _call_site()
        if surfaces is None:
            colour = DEFAULT_PAINT if paint is None else _colour(paint)
            painted = tuple(colour for _index in range(part.surface_count))
        else:
            painted = surfaces
        component = Component(
            definition_id=part.id,
            origin=origin,
            rotation=rotation,
            rotation_explicit=explicit,
            mirror=mirror,
            paint=Paint(surfaces=painted),
            source_line=line,
            source_file=filename,
            uid=self.model.alloc_uid(),
        )
        body = self.model.bodies[0]
        body.components.append(component)
        self.model.source_map.entries[component.uid] = (filename, line, 0)
        self.model.mark_dirty()
        handle = PartHandle(
            name=self._next_name(part),
            component=component,
            part=part,
            body_index=0,
        )
        self._handles.append(handle)
        return handle

    def _reflect(
        self,
        handle: PartHandle,
        axis: str,
        origin: tuple[int, int, int],
    ) -> None:
        found = reflected_placement(handle.part.definition, handle.component, axis, origin)
        if found is None:
            return
        new_origin, rotation, flags = found
        explicit = handle.component.rotation_explicit or flags != handle.component.mirror
        if not handle.component.rotation_explicit and rotation != handle.component.rotation:
            explicit = True
        self._place_world(
            handle.part,
            new_origin,
            rotation,
            explicit,
            paint=None,
            mirror=flags,
            surfaces=handle.component.paint.surfaces,
        )

    def _next_name(self, part: type[PartToken]) -> str:
        raw = snake_name(part.__name__)
        count = self._counts.get(raw, 0) + 1
        self._counts[raw] = count
        if count == 1:
            return raw
        return f"{raw}_{count}"

    def _remove_uids(self, uids: set[int]) -> None:
        if not uids:
            return
        occupied: set[tuple[int, int, int]] = set()
        for handle in self._handles:
            if handle.component.uid in uids:
                occupied.update(_footprint(handle.part.definition, handle.component))
        for body in self.model.bodies:
            body.components = [
                component for component in body.components if component.uid not in uids
            ]
        self._handles = [handle for handle in self._handles if handle.component.uid not in uids]
        self.model.links = [
            link
            for link in self.model.links
            if link.a not in occupied and link.b not in occupied
        ]
        self.model.mark_dirty()


def _choose_rotation(
    facing: tuple[int, int, int] | None,
    up: tuple[int, int, int] | None,
    rotation: Orientation | RawMatrix | DefaultRotation | None,
) -> tuple[Rotation, bool]:
    if rotation is not None and (facing is not None or up is not None):
        raise ValueError("pass facing/up or rotation, not both")
    match rotation:
        case DefaultRotation():
            return Orientation.NORTH_UP, False
        case Orientation() as named:
            return named, True
        case RawMatrix() as raw:
            return raw, True
        case None:
            vector = NORTH if facing is None else facing
            return resolve_orientation(vector, up), True
        case _ as unreachable:
            assert_never(unreachable)


def _groups_turn(frames: list[GroupFrame]) -> bool:
    for frame in frames:
        if frame.rotation is not Orientation.NORTH_UP:
            return True
    return False


def _call_site() -> tuple[str, int]:
    for frame in inspect.stack():
        path = Path(frame.filename)
        try:
            path.resolve().relative_to(_PKG)
        except ValueError:
            return frame.filename, frame.lineno
    return ("<unknown>", 1)


def _colour(value: str) -> str:
    text = value.strip()
    if text.startswith("#"):
        text = text[1:]
    if text == "" or len(text) > 6:
        raise ValueError(f"paint {value!r} is not a hex colour RRGGBB")
    if any(ch not in "0123456789abcdefABCDEF" for ch in text):
        raise ValueError(f"paint {value!r} is not a hex colour RRGGBB")
    return text.zfill(6).upper()


def _span(start: int, end: int) -> range:
    if start <= end:
        return range(start, end + 1)
    return range(end, start + 1)


def _inside(
    point: tuple[int, int, int],
    start: tuple[int, int, int],
    end: tuple[int, int, int],
) -> bool:
    for index in range(3):
        low = min(start[index], end[index])
        high = max(start[index], end[index])
        if point[index] < low or point[index] > high:
            return False
    return True


def _component_index(model: Model, handle: PartHandle) -> int:
    body = model.bodies[handle.body_index]
    for index, component in enumerate(body.components):
        if component.uid == handle.component.uid:
            return index
    raise ValueError(f"handle {handle.name!r} is not on the vehicle")


def _port_index(end: PortEnd) -> int:
    for index, port in enumerate(end.handle.part.definition.ports):
        if port.attr == end.attr:
            return index
    raise ValueError(f"port {end.attr!r} is not on {end.handle.name}")


def _footprint(part: PartDef, component: Component) -> set[tuple[int, int, int]]:
    rotation = assumed_rotation(component)
    return {
        world_voxel(component.origin, rotation, component.mirror, local)
        for local in part.physical_positions()
    }
