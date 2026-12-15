"""Read Geometa-shaped definition XML into ``PartDef`` records.

``SWBUILD_ROM`` is optional. Tests use authored files under
``tests/fixtures/definitions`` and do not need a game install. This module
does not import the builder API.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from swbuild.catalog.schema import (
    ChildLink,
    Direction,
    PartDef,
    PortDef,
    PropSpec,
    Surface,
    Voxel,
)
from swbuild.core.model import NodeType
from swbuild.core.xmlio import Element, XmlError, parse

_LIFTED = frozenset(
    {"name", "category", "type", "mass", "value", "flags", "tags", "child_name"}
)


class CatalogError(Exception):
    """A definition file could not be turned into a part."""


def attr_name(label: str) -> str:
    """Python attribute for a port label. ``Axis A/D`` becomes ``axis_a_d``."""
    parts = re.findall(r"[A-Za-z0-9]+", label.lower().replace("/", " "))
    name = "_".join(parts)
    if name == "" or name[0].isdigit():
        name = "port_" + name
    return name


def class_name(title: str) -> str:
    """``Pilot Seat`` becomes ``PilotSeat``. ``Wheel Advanced 5`` becomes ``WheelAdvanced5``."""
    parts = re.findall(r"[A-Za-z0-9]+", title)
    if not parts:
        raise CatalogError(f"title {title!r} has no class name")
    return "".join(part[:1].upper() + part[1:] for part in parts)


def snake_name(label: str) -> str:
    """``SmallElectricMotor`` becomes ``small_electric_motor``.

    The builder and the decompiler both use this spelling for handle names.
    """
    return re.sub(r"(?<!^)(?=[A-Z0-9])", "_", label).lower()


def common_ids(path: Path | None = None) -> frozenset[str]:
    """Definition ids listed in ``catalog/common.txt``.

    Blank lines and ``#`` comments are ignored. ``import_rom`` emits only these
    ids. The fixture generator does not use this list.
    """
    chosen = path if path is not None else Path(__file__).with_name("common.txt")
    found: list[str] = []
    for line in chosen.read_text(encoding="utf-8").splitlines():
        text = line.split("#", 1)[0].strip()
        if text:
            found.append(text)
    return frozenset(found)


def load_definition(path: Path) -> PartDef:
    """Parse one definition file. The id is the file stem. Raises ``CatalogError``."""
    text = path.read_text(encoding="utf-8")
    try:
        document = parse(text)
    except XmlError as exc:
        raise CatalogError(f"{path}: {exc}") from exc
    return part_from_element(path.stem, document.root)


def import_directory(path: Path) -> list[PartDef]:
    """Load every ``*.xml`` in ``path``, sorted by file name."""
    files = sorted(path.glob("*.xml"))
    return [load_definition(item) for item in files]


def definitions_dir(root: Path | None = None) -> Path:
    """Definitions directory from ``root`` or ``SWBUILD_ROM``.

    Accepts an install root (``rom/data/definitions`` underneath) or the
    definitions directory itself. Raises ``CatalogError`` when the variable
    is unset and ``root`` is omitted.
    """
    chosen = root
    if chosen is None:
        env = os.environ.get("SWBUILD_ROM")
        if not env:
            raise CatalogError(
                "SWBUILD_ROM is not set. Fixture tests do not need a game install."
            )
        chosen = Path(env)
    direct = chosen / "rom" / "data" / "definitions"
    folder = direct if direct.is_dir() else chosen
    if not folder.is_dir():
        raise CatalogError(f"no definitions directory at {chosen}")
    return folder


def import_rom(root: Path | None = None) -> list[PartDef]:
    """Load ``common.txt`` definitions from ``SWBUILD_ROM`` or ``root``.

    See ``definitions_dir`` for the path. Ids outside ``common.txt`` are
    dropped. Not used by CI.
    """
    folder = definitions_dir(root)
    allowed = common_ids()
    return [part for part in import_directory(folder) if part.id in allowed]


def part_from_element(part_id: str, root: Element) -> PartDef:
    """Build a ``PartDef`` from a ``<definition>`` element."""
    if root.name != "definition":
        raise CatalogError(f"{part_id}: root is <{root.name}>, not <definition>")
    title = root.attr("name") or part_id
    tooltip = root.child("tooltip_properties")
    summary = ""
    description = ""
    if tooltip is not None:
        summary = tooltip.attr("short_description") or ""
        description = tooltip.attr("description") or summary
    kind_text = root.attr("type") or "0"
    mass_text = root.attr("mass") or "0"
    category_text = root.attr("category")
    try:
        kind = int(kind_text)
        mass = float(mass_text)
        if category_text is None or category_text.strip() == "":
            category = None
        else:
            category = int(category_text)
    except ValueError as exc:
        raise CatalogError(f"{part_id}: bad type, mass, or category") from exc
    child_name = root.attr("child_name") or ""
    child = None
    if child_name:
        child = ChildLink(part=child_name, voxel_location=_xyz(root.child("voxel_location_child")))
    props = tuple(
        PropSpec(name=attr.name, kind="text")
        for attr in root.attrs
        if attr.name not in _LIFTED and attr.raw != ""
    )
    return PartDef(
        id=part_id,
        title=title,
        summary=summary,
        description=description,
        mass=mass,
        kind=kind,
        voxels=tuple(_voxels(root)),
        surfaces=tuple(_surfaces(root, "surfaces")),
        buoyancy_surfaces=tuple(_surfaces(root, "buoyancy_surfaces")),
        ports=tuple(_ports(root)),
        child=child,
        props=props,
        category=category,
    )


def _voxels(root: Element) -> list[Voxel]:
    parent = root.child("voxels")
    if parent is None:
        return [Voxel(position=(0, 0, 0), flags=1)]
    found: list[Voxel] = []
    for node in parent.children_named("voxel"):
        flags = int(node.attr("flags") or "0")
        found.append(Voxel(position=_xyz(node.child("position")), flags=flags))
    return found or [Voxel(position=(0, 0, 0), flags=1)]


def _surfaces(root: Element, tag: str) -> list[Surface]:
    parent = root.child(tag)
    if parent is None:
        return []
    found: list[Surface] = []
    for node in parent.children_named("surface"):
        found.append(
            Surface(
                position=_xyz(node.child("position")),
                orientation=int(node.attr("orientation") or "0"),
                shape=int(node.attr("shape") or "0"),
                rotation=int(node.attr("rotation") or "0"),
                trans_type=int(node.attr("trans_type") or "0"),
            )
        )
    return found


def _ports(root: Element) -> list[PortDef]:
    parent = root.child("logic_nodes")
    if parent is None:
        return []
    found: list[PortDef] = []
    for node in parent.children_named("logic_node"):
        label = node.attr("label") or ""
        mode = int(node.attr("mode") or "0")
        type_code = int(node.attr("type") or "0")
        if type_code < 0 or type_code > 8:
            raise CatalogError(f"port {label!r} has type {type_code}")
        direction = Direction.IN if mode == 1 else Direction.OUT
        found.append(
            PortDef(
                label=label,
                attr=attr_name(label),
                direction=direction,
                type=NodeType(type_code),
                position=_xyz(node.child("position")),
                orientation=int(node.attr("orientation") or "0"),
                description=node.attr("description") or "",
            )
        )
    return found


def _xyz(element: Element | None) -> tuple[int, int, int]:
    if element is None:
        return (0, 0, 0)

    def one(key: str) -> int:
        raw = element.attr(key)
        if raw is None or raw.strip() == "":
            return 0
        return int(float(raw))

    return (one("x"), one("y"), one("z"))
