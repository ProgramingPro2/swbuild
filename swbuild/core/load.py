# pyright: strict

"""XML text to a vehicle model.

Version-3 defaults: a missing ``d`` is ``01_block``, and a missing ``vp`` x, y,
or z is 0. A missing ``r`` leaves ``rotation_explicit`` false and does not
invent a matrix. A missing link ``type`` is bool (0). Unknown elements and
``microprocessor_definition`` stay raw. The original DOM is kept so save can
emit the same bytes.
"""

from swbuild.core.model import (
    Body,
    Component,
    Link,
    NodeType,
    Paint,
    Prop,
    RawElement,
    Vehicle,
)
from swbuild.core.orient import Orientation, parse_r
from swbuild.core.xmlio import Element, parse, unescape

_BLOCK: str = "01_block"
_TRANSFORM_TAGS: frozenset[str] = frozenset({"initial_local_transform", "local_transform"})
_CHIP_TAGS: frozenset[str] = frozenset({"microprocessor_definition", "microcontroller_definition"})


class LoadError(Exception):
    """The document parsed, but it is not a vehicle this loader understands."""


def load_xml(text: str) -> Vehicle:
    """Parse a vehicle document.

    Raises ``XmlError`` for broken markup and ``LoadError`` for a document that
    is not a ``<vehicle>``. Positions are voxels (0.25 m).
    """
    document = parse(text)
    if document.root.name != "vehicle":
        raise LoadError(f"root element is <{document.root.name}>, not <vehicle>")
    vehicle = _vehicle(document.root)
    vehicle.bind_source(document)
    return vehicle


def _vehicle(root: Element) -> Vehicle:
    vehicle = Vehicle(
        name="",
        root_attrs=[(attr.name, _decoded(attr.raw)) for attr in root.attrs],
        authors=RawElement(tag="authors", self_closing=True),
    )
    for child in root.elements():
        if child.name == "editor_placement_offset":
            vehicle.editor_placement_offset = _raw(child)
        elif child.name == "authors":
            vehicle.authors = _raw(child)
        elif child.name == "bodies":
            for body_el in child.children_named("body"):
                vehicle.bodies.append(_body(body_el, vehicle))
        elif child.name == "logic_node_links":
            for link_el in child.children_named("logic_node_link"):
                vehicle.links.append(_link(link_el))
        else:
            vehicle.extra.append(_raw(child))
    return vehicle


def _body(element: Element, vehicle: Vehicle) -> Body:
    unique = _int_value(element.attr("unique_id"), default=0, what="body unique_id")
    attrs = [
        (attr.name, _decoded(attr.raw)) for attr in element.attrs if attr.name != "unique_id"
    ]
    body = Body(unique_id=unique, attrs=attrs)
    for child in element.elements():
        if child.name == "components":
            for component_el in child.children_named("c"):
                body.components.append(_component(component_el, vehicle))
        elif child.name in _TRANSFORM_TAGS:
            body.transforms.append(_raw(child))
        else:
            body.extra.append(_raw(child))
    return body


def _component(element: Element, vehicle: Vehicle) -> Component:
    definition = element.attr("d")
    if definition is None or definition == "":
        definition = _BLOCK
    mirror = _int_value(element.attr("t"), default=0, what="t")
    c_attrs = [
        (attr.name, _decoded(attr.raw)) for attr in element.attrs if attr.name not in {"d", "t"}
    ]
    obj = element.child("o")
    if obj is None:
        raise LoadError(f"component {definition} has no <o>")
    raw_r = obj.attr_raw("r")
    if raw_r is None:
        rotation = Orientation.NORTH_UP
        explicit = False
    else:
        try:
            rotation = parse_r(_decoded(raw_r))
        except ValueError as exc:
            raise LoadError(str(exc)) from exc
        explicit = True
    origin = _ivec(obj.child("vp"))
    paint = _paint(obj)
    props: list[Prop] = []
    for attr in obj.attrs:
        if attr.name in {"r", "sc", "bc", "ac", "gc"}:
            continue
        props.append(Prop(name=attr.name, value=_decoded(attr.raw)))
    logic_slots: RawElement | None = None
    chip: RawElement | None = None
    for child in obj.elements():
        if child.name == "vp":
            continue
        if child.name == "logic_slots":
            logic_slots = _raw(child)
            continue
        if child.name in _CHIP_TAGS:
            chip = _raw(child)
            continue
        wrapped = _raw(child)
        props.append(Prop(name=child.name, element=wrapped))
    component = Component(
        definition_id=definition,
        origin=origin,
        rotation=rotation,
        rotation_explicit=explicit,
        mirror=mirror,
        paint=paint,
        props=props,
        logic_slots=logic_slots,
        microcontroller=chip,
        uid=vehicle.alloc_uid(),
        c_attrs=c_attrs,
    )
    return component


def _link(element: Element) -> Link:
    raw_type = element.attr("type")
    if raw_type is None or raw_type.strip() == "":
        node_type = NodeType.BOOL
        explicit = False
    else:
        code = _int_value(raw_type, default=0, what="link type")
        if code < 0 or code > 8:
            raise LoadError(f"link type {code} is outside 0..8")
        node_type = NodeType(code)
        explicit = True
    return Link(
        type=node_type,
        a=_ivec(element.child("voxel_pos_0")),
        b=_ivec(element.child("voxel_pos_1")),
        type_explicit=explicit,
    )


def _paint(element: Element) -> Paint:
    surfaces: list[str | None] = []
    raw_sc = element.attr("sc")
    if raw_sc is not None and raw_sc.strip() != "":
        parts = raw_sc.split(",")
        if len(parts) > 1:
            for token in parts[1:]:
                text = token.strip()
                if text == "" or text.lower() == "x":
                    surfaces.append(None)
                else:
                    surfaces.append(_colour(text))
    stored = raw_sc if raw_sc is not None and raw_sc.strip() != "" else None
    return Paint(
        surfaces=tuple(surfaces),
        base=_optional_colour(element.attr("bc")),
        additive=_optional_colour(element.attr("ac")),
        glow=_optional_colour(element.attr("gc")),
        sc_raw=stored,
    )


def _optional_colour(value: str | None) -> str | None:
    if value is None or value.strip() == "":
        return None
    return _colour(value.strip())


def _colour(token: str) -> str:
    """Pad a short hex colour to six digits. Non-hex tokens are kept as written."""
    if len(token) == 6 and all(ch in "0123456789abcdefABCDEF" for ch in token):
        return token.upper()
    if token and all(ch in "0123456789abcdefABCDEF" for ch in token) and len(token) < 6:
        return token.zfill(6).upper()
    return token


def _ivec(element: Element | None) -> tuple[int, int, int]:
    if element is None:
        return (0, 0, 0)
    return (
        _int_value(element.attr("x"), default=0, what="x"),
        _int_value(element.attr("y"), default=0, what="y"),
        _int_value(element.attr("z"), default=0, what="z"),
    )


def _int_value(value: str | None, default: int, what: str) -> int:
    if value is None or value.strip() == "":
        return default
    text = value.strip()
    try:
        return int(text)
    except ValueError:
        pass
    try:
        number = float(text)
    except ValueError as exc:
        raise LoadError(f"{what} is not an integer: {value!r}") from exc
    if number != int(number):
        raise LoadError(f"{what} is not an integer: {value!r}")
    return int(number)


def _raw(element: Element) -> RawElement:
    return RawElement(
        tag=element.name,
        attributes=[(attr.name, _decoded(attr.raw)) for attr in element.attrs],
        children=[_raw(child) for child in element.elements()],
        self_closing=element.self_closing and not element.elements(),
        element=element,
    )


def _decoded(raw: str) -> str:
    return unescape(raw)
