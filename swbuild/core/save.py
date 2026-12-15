# pyright: strict

"""Vehicle model to XML.

A vehicle that was loaded and not marked dirty emits its original DOM, so
fixture files round-trip byte for byte, including digit attribute names, raw
newlines, repeated attributes, and the original quote characters.

A vehicle built in Python uses a stable layout: XML declaration, ``vehicle``
with ``data_version`` and ``bodies_id`` (at least the max body ``unique_id``),
``authors``, ``bodies``, ``logic_node_links``, then unknown extras. Inside a
component, ``d`` is omitted for ``01_block``, ``t`` is omitted when 0, ``r`` is
omitted when ``rotation_explicit`` is false, zero ``vp`` coordinates are
omitted, and raw leftovers are written after the typed fields.

Files this module creates are not required to match one particular editor save
byte for byte. A second save of the same model matches the first.
"""

from swbuild.core.model import (
    Body,
    Component,
    Link,
    NodeType,
    Paint,
    RawElement,
    Vehicle,
)
from swbuild.core.orient import r_attr
from swbuild.core.xmlio import (
    Document,
    Element,
    Text,
    declaration,
    emit,
)

_BLOCK: str = "01_block"


def to_xml(vehicle: Vehicle) -> str:
    """Serialize ``vehicle``.

    Loaded, unmodified vehicles come back byte-identical. New vehicles use the
    canonical layout described in the module docstring. Positions are voxels
    (0.25 m).
    """
    document = vehicle.source_document()
    if document is not None:
        return emit(document)
    return emit(to_document(vehicle))


def to_document(vehicle: Vehicle) -> Document:
    """Canonical DOM for a vehicle this library is writing."""
    max_id = 0
    for body in vehicle.bodies:
        if body.unique_id > max_id:
            max_id = body.unique_id
    root = Element(name="vehicle")
    for key, value in _bodies_id(vehicle.root_attrs, max_id):
        root.push_attr(key, value)
    if vehicle.editor_placement_offset is not None:
        _append(root, _embed(vehicle.editor_placement_offset), 1)
    _append(root, _embed(vehicle.authors), 1)
    bodies = Element(name="bodies")
    for body in vehicle.bodies:
        _append(bodies, _body(body), 2)
    _close(bodies, 1)
    _append(root, bodies, 1)
    links = Element(name="logic_node_links")
    for link in vehicle.links:
        _append(links, _link(link), 2)
    _close(links, 1)
    _append(root, links, 1)
    for extra in vehicle.extra:
        _append(root, _embed(extra), 1)
    _close(root, 0)
    return Document(prolog=[declaration(), Text("\n")], root=root, epilog=[Text("\n")])


def _bodies_id(attrs: list[tuple[str, str]], max_id: int) -> list[tuple[str, str]]:
    """``bodies_id`` is at least the highest body id. Other root attributes stay in order."""
    found = False
    out: list[tuple[str, str]] = []
    for key, value in attrs:
        if key == "bodies_id":
            found = True
            try:
                current = int(value)
            except ValueError:
                current = -1
            if current < max_id:
                value = str(max_id)
        out.append((key, value))
    if found:
        return out
    inserted: list[tuple[str, str]] = []
    placed = False
    for key, value in out:
        inserted.append((key, value))
        if key == "data_version" and not placed:
            inserted.append(("bodies_id", str(max_id)))
            placed = True
    if not placed:
        inserted.insert(0, ("bodies_id", str(max_id)))
    return inserted


def _body(body: Body) -> Element:
    element = Element(name="body")
    element.set_attr("unique_id", str(body.unique_id))
    for key, value in body.attrs:
        element.push_attr(key, value)
    for transform in body.transforms:
        _append(element, _embed(transform), 3)
    components = Element(name="components")
    for component in body.components:
        _append(components, _component(component), 4)
    _close(components, 3)
    _append(element, components, 3)
    for extra in body.extra:
        _append(element, _embed(extra), 3)
    _close(element, 2)
    return element


def _component(component: Component) -> Element:
    element = Element(name="c")
    if component.definition_id != _BLOCK:
        element.set_attr("d", component.definition_id)
    if component.mirror != 0:
        element.set_attr("t", str(component.mirror))
    for key, value in component.c_attrs:
        element.push_attr(key, value)
    obj = Element(name="o")
    if component.rotation_explicit:
        obj.set_attr("r", r_attr(component.rotation))
    sc = component.paint.sc_raw if component.paint.sc_raw is not None else _sc(component.paint)
    if sc is not None:
        obj.set_attr("sc", sc)
    if component.paint.base is not None:
        obj.set_attr("bc", component.paint.base)
    if component.paint.additive is not None:
        obj.set_attr("ac", component.paint.additive)
    if component.paint.glow is not None:
        obj.set_attr("gc", component.paint.glow)
    for prop in component.props:
        if prop.element is None and prop.value is not None:
            obj.push_attr(prop.name, prop.value)
    _append(obj, _voxel("vp", component.origin), 5)
    if component.logic_slots is not None:
        _append(obj, _embed(component.logic_slots), 5)
    if component.microcontroller is not None:
        _append(obj, _embed(component.microcontroller), 5)
    for prop in component.props:
        if prop.element is not None:
            _append(obj, _embed(prop.element), 5)
    _close(obj, 4)
    _append(element, obj, 4)
    _close(element, 3)
    return element


def _sc(paint: Paint) -> str | None:
    if not paint.surfaces:
        return None
    parts = [str(len(paint.surfaces))]
    for surface in paint.surfaces:
        if surface is None:
            parts.append("x")
        else:
            parts.append(surface)
    return ",".join(parts)


def _link(link: Link) -> Element:
    element = Element(name="logic_node_link")
    if link.type != NodeType.BOOL:
        element.set_attr("type", str(int(link.type)))
    _append(element, _voxel("voxel_pos_0", link.a), 3)
    _append(element, _voxel("voxel_pos_1", link.b), 3)
    _close(element, 2)
    return element


def _voxel(name: str, origin: tuple[int, int, int]) -> Element:
    element = Element(name=name, self_closing=True)
    x, y, z = origin
    if x != 0:
        element.set_attr("x", str(x))
    if y != 0:
        element.set_attr("y", str(y))
    if z != 0:
        element.set_attr("z", str(z))
    return element


def _embed(raw: RawElement) -> Element:
    """Use the lossless node when the element was loaded; otherwise build one."""
    if raw.element is not None:
        return raw.element
    element = Element(name=raw.tag, self_closing=not raw.children)
    for key, value in raw.attributes:
        element.push_attr(key, value)
    for child in raw.children:
        _append(element, _embed(child), 1)
    if raw.children:
        _close(element, 0)
    return element


def _append(parent: Element, child: Element, indent: int) -> None:
    parent.self_closing = False
    parent.children.append(Text("\n" + ("  " * indent)))
    parent.children.append(child)


def _close(element: Element, indent: int) -> None:
    if element.children:
        element.children.append(Text("\n" + ("  " * indent)))
        element.self_closing = False
    else:
        element.self_closing = True
