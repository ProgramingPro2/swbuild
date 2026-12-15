# pyright: strict

"""In-memory vehicle. XML is a serialization of this model.

Omitted ``r`` is its own state (``rotation_explicit`` is false). Saving a
loaded component that omitted ``r`` omits ``r`` again. This module does not
pick a universal geometric default for that omission.

``assumed_rotation`` is the only geometric reading of a component's rotation.
When ``r`` was written, it returns that matrix. When ``r`` was omitted, it
returns identity (``NORTH_UP``) as a placeholder. That placeholder is
unresolved: Stormworks-MCP measured missing ``r`` on wedges as ``DOWN_WEST``
(``0,0,1,-1,0,0,0,-1,0``), while sw-built-suit treats ordinary parts as
identity and advanced wheels as the map ``(x, y, z) -> (-y, -z, x)``. Those
disagree. Identity here is a named stand-in for ordinary parts so callers have
one function to call. It is not written back on save. The advanced-wheel map
waits until a wheel definition is in the catalog; nothing here rewrites an
omitted ``r`` into an explicit matrix.

Positions are integer voxels. One voxel is 0.25 m. Y is up, +Z is north.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum

from swbuild.core._assert import assert_never
from swbuild.core.orient import Orientation, RawMatrix, Rotation
from swbuild.core.xmlio import Document, Element


def _str_pairs() -> list[tuple[str, str]]:
    return []


def _raw_elements() -> list[RawElement]:
    return []


def _props() -> list[Prop]:
    return []


def _components() -> list[Component]:
    return []


def _bodies() -> list[Body]:
    return []


def _links() -> list[Link]:
    return []


def _source_entries() -> dict[int, tuple[str, int, int]]:
    return {}


class NodeType(IntEnum):
    """Logic node type. The integer is the file's ``type`` attribute.

    An omitted link ``type`` means ``BOOL`` (0).
    """

    BOOL = 0
    NUMBER = 1
    POWER = 2
    FLUID = 3
    ELECTRIC = 4
    COMPOSITE = 5
    VIDEO = 6
    AUDIO = 7
    ROPE = 8


@dataclass
class RawElement:
    """An XML element the typed model does not interpret.

    Digit-leading attribute names are kept as stored. When ``element`` is set
    it is the lossless DOM node, and save emits that node rather than a
    rebuilt tag.
    """

    tag: str
    attributes: list[tuple[str, str]] = field(default_factory=_str_pairs)
    children: list[RawElement] = field(default_factory=_raw_elements)
    self_closing: bool = True
    element: Element | None = field(default=None, compare=False, repr=False)


@dataclass
class Paint:
    """Surface colours. ``None`` in ``surfaces`` is the file's ``x`` (unpainted).

    Hex strings are ``RRGGBB``. A short hex token is padded in ``surfaces`` so
    callers see six digits. ``sc_raw`` keeps the original ``sc`` text, and a
    dirty save writes that token back. ``base``, ``additive``, and ``glow``
    are ``bc``, ``ac``, and ``gc``.
    """

    surfaces: tuple[str | None, ...] = ()
    base: str | None = None
    additive: str | None = None
    glow: str | None = None
    sc_raw: str | None = None


@dataclass
class Prop:
    """One extra ``<o>`` attribute, or one extra child element of ``<o>``.

    Attribute props set ``value`` and leave ``element`` empty. Child props set
    ``element``. Order in ``Component.props`` is file order within each kind
    (all attributes, then all children are not interleaved in the file).
    """

    name: str
    value: str | None = None
    element: RawElement | None = None


@dataclass(frozen=True)
class PortRef:
    """A resolved link endpoint. Indices are into the vehicle's bodies and components."""

    body_index: int
    component_index: int
    port_index: int
    label: str = ""


@dataclass
class Link:
    """A logic link between two voxels. Endpoints are filled once a catalog resolves them.

    Omitted ``type`` is ``BOOL`` and ``type_explicit`` is false, so a canonical
    save omits ``type`` again.
    """

    type: NodeType
    a: tuple[int, int, int]
    b: tuple[int, int, int]
    type_explicit: bool = True
    endpoints: tuple[PortRef, PortRef] | None = None
    source_line: int | None = None
    source_file: str | None = None


@dataclass
class Component:
    """One placed part.

    ``definition_id`` is ``d``. A missing ``d`` in a version-3 file is
    ``01_block``. ``origin`` is ``vp``; a missing x, y, or z is 0.
    ``mirror`` is the ``t`` bitfield (0 when the file omitted it): bit 0 flips
    local X, bit 1 local Y, bit 2 local Z, applied before ``rotation``.
    ``rotation_explicit`` is false when the file omitted ``r``.
    """

    definition_id: str
    origin: tuple[int, int, int]
    rotation: Rotation
    rotation_explicit: bool
    mirror: int = 0
    paint: Paint = field(default_factory=Paint)
    props: list[Prop] = field(default_factory=_props)
    logic_slots: RawElement | None = None
    microcontroller: RawElement | None = None
    source_line: int | None = None
    source_file: str | None = None
    uid: int = 0
    c_attrs: list[tuple[str, str]] = field(default_factory=_str_pairs)


@dataclass
class Body:
    """One merged rigid body. Transforms stay raw, including ``00``-style names."""

    unique_id: int
    attrs: list[tuple[str, str]] = field(default_factory=_str_pairs)
    transforms: list[RawElement] = field(default_factory=_raw_elements)
    components: list[Component] = field(default_factory=_components)
    extra: list[RawElement] = field(default_factory=_raw_elements)


@dataclass
class SourceMap:
    """Component uid to the script that placed it: ``(filename, line, column)``."""

    entries: dict[int, tuple[str, int, int]] = field(default_factory=_source_entries)


@dataclass
class Vehicle:
    """A vehicle file.

    ``root_attrs`` keeps file order, including ``data_version``, ``bodies_id``,
    and ``is_static``. A vehicle loaded from XML keeps the DOM on
    ``_document``. Saving that vehicle emits the DOM, so the bytes match.
    Building one in Python leaves ``_document`` empty and save writes the
    canonical layout.
    """

    name: str
    root_attrs: list[tuple[str, str]] = field(default_factory=_str_pairs)
    editor_placement_offset: RawElement | None = None
    authors: RawElement = field(default_factory=lambda: RawElement(tag="authors"))
    bodies: list[Body] = field(default_factory=_bodies)
    links: list[Link] = field(default_factory=_links)
    extra: list[RawElement] = field(default_factory=_raw_elements)
    source_map: SourceMap = field(default_factory=SourceMap)
    _document: Document | None = field(default=None, compare=False, repr=False)
    _pristine: bool = field(default=False, compare=False, repr=False)
    _next_uid: int = field(default=1, compare=False, repr=False)

    def attr(self, key: str) -> str | None:
        """First root attribute named ``key``, or None."""
        for name, value in self.root_attrs:
            if name == key:
                return value
        return None

    def set_attr(self, key: str, value: str) -> None:
        """Set or append a root attribute. Marks the vehicle so save rewrites XML."""
        self.mark_dirty()
        for index, (name, _) in enumerate(self.root_attrs):
            if name == key:
                self.root_attrs[index] = (key, value)
                return
        self.root_attrs.append((key, value))

    def mark_dirty(self) -> None:
        """Forget the original file text so the next save uses the canonical layout."""
        self._pristine = False

    def bind_source(self, document: Document) -> None:
        """Remember the DOM a file was loaded from so save can emit it unchanged."""
        self._document = document
        self._pristine = True

    def source_document(self) -> Document | None:
        """The loaded DOM when this vehicle has not been edited, else None."""
        if self._pristine:
            return self._document
        return None

    def alloc_uid(self) -> int:
        """Next component id for the source map. Starts at 1."""
        uid = self._next_uid
        self._next_uid += 1
        return uid

    def all_components(self) -> list[tuple[int, int, Component]]:
        """``(body_index, component_index, component)`` in file order."""
        found: list[tuple[int, int, Component]] = []
        for body_index, body in enumerate(self.bodies):
            for component_index, component in enumerate(body.components):
                found.append((body_index, component_index, component))
        return found


def assumed_rotation(component: Component) -> Rotation:
    """Rotation to use for geometry when a caller needs a matrix.

    If ``rotation_explicit`` is true, return ``component.rotation``.

    If ``r`` was omitted, return identity (``NORTH_UP``). This is a placeholder
    for ordinary parts. It is unresolved against the two published measurements
    (wedge default ``DOWN_WEST``, advanced-wheel map ``(x, y, z) -> (-y, -z, x)``).
    The component is not modified, and save still omits ``r``.

    Advanced wheels are not special-cased here; that waits for a wheel definition.
    """
    if component.rotation_explicit:
        return component.rotation
    return Orientation.NORTH_UP


def new_vehicle(name: str) -> Vehicle:
    """A version-3 vehicle with one empty body, empty authors, and no links.

    ``bodies_id`` is ``1``, matching the body's ``unique_id``. Positions the
    caller adds later are voxels (0.25 m).
    """
    return Vehicle(
        name=name,
        root_attrs=[("data_version", "3"), ("bodies_id", "1")],
        authors=RawElement(tag="authors", self_closing=True),
        bodies=[Body(unique_id=1)],
    )


def rotation_name(rotation: Rotation) -> str:
    """Enum name, or ``raw(...)`` for a matrix outside the 24."""
    match rotation:
        case Orientation() as named:
            return named.name
        case RawMatrix() as raw:
            return "raw(" + ",".join(str(number) for number in raw.values) + ")"
        case _ as unreachable:
            assert_never(unreachable)
