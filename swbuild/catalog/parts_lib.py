"""Write a gitignored markdown page for every definition under ``SWBUILD_ROM``.

Output is ``.local/parts/<id>.md`` plus ``index.md``. The pages are not
committed. Port attributes use ``attr_name`` after ``[$[...]]`` tokens are
removed, so ``Axis 2 [$[action_up]]/[$[action_down]]`` is ``axis_2`` and
``RPS`` is ``rps``. ``snake_name`` is the handle helper for class names.
"""

from __future__ import annotations

import re
from pathlib import Path

from swbuild.catalog.import_defs import attr_name, definitions_dir, import_directory
from swbuild.catalog.schema import PartDef
from swbuild.core.model import NodeType

_CATEGORIES: dict[int, str] = {
    0: "Blocks",
    1: "Vehicle",
    2: "Mechanisms",
    3: "Propulsion",
    4: "Equipment",
    5: "Logic",
    6: "Displays",
    7: "Sensors",
    8: "Decorative",
    9: "Fluid",
    10: "Electric",
    11: "Jet engines",
    12: "Weapons",
    13: "Modular engines",
    14: "Industry",
    15: "Windows",
}

_LOCALIZED = re.compile(r"\[\$\[[^\]]*\]\]")

_CONNECTS: tuple[tuple[NodeType, str, str], ...] = (
    (
        NodeType.POWER,
        "Power",
        "pipe() or a shared voxel joins this to another power node (type 2).",
    ),
    (
        NodeType.FLUID,
        "Fluid",
        "pipe() or a shared voxel joins this to another fluid node (type 3).",
    ),
    (
        NodeType.ELECTRIC,
        "Electric",
        "wire() or a shared voxel joins this to another electric node (type 4).",
    ),
)


def render_part(part: PartDef) -> str:
    """One definition page. Positions in the table are local voxels (0.25 m)."""
    size = _voxel_size(part)
    lines = [
        f"# {part.id}",
        "",
        f"- id: `{part.id}`",
        f"- name: {part.title}",
        f"- category: {_category_title(part.category)}",
        f"- mass: {part.mass:g}",
        f"- voxel size: {size[0]} x {size[1]} x {size[2]}",
        "",
        "## Logic nodes",
        "",
    ]
    if part.ports:
        lines.append(
            "| Label | Python attribute | Type | Direction | Local voxel | Description |"
        )
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for port in part.ports:
            cells = [
                _cell(port.label),
                _cell(_python_attr(port.label)),
                port.type.name.lower(),
                port.direction.value,
                _cell(str(port.position)),
                _cell(port.description),
            ]
            lines.append("| " + " | ".join(cells) + " |")
    else:
        lines.append("No logic nodes.")
    lines.extend(["", "## Connects to", ""])
    present = {port.type for port in part.ports}
    for node_type, name, hint in _CONNECTS:
        text = hint if node_type in present else "none."
        lines.append(f"- {name}: {text}")
    lines.append("")
    return "\n".join(lines)


def render_index(parts: list[PartDef]) -> str:
    """Category index. Each line links to that definition's page."""
    groups: dict[int | None, list[PartDef]] = {}
    for part in sorted(parts, key=lambda item: item.id):
        groups.setdefault(part.category, []).append(part)
    lines = [
        "# Parts",
        "",
        "One file per definition. Search this index, then open that file. Do not invent an id.",
        "",
        "Guides: swbuild://guides/build, swbuild://guides/drive, swbuild://guides/hull.",
        "",
    ]
    for category in sorted(groups, key=_category_sort):
        lines.append(f"## {_category_title(category)}")
        lines.append("")
        for part in groups[category]:
            lines.append(f"- [{part.id}]({part.id}.md) — {part.title}")
        lines.append("")
    return "\n".join(lines)


def write_part_pages(root: Path | None = None, dest: Path | None = None) -> Path:
    """Write one markdown file per definition plus ``index.md``.

    ``root`` is an install root or a definitions directory. When it is omitted,
    ``SWBUILD_ROM`` is used. ``dest`` defaults to ``.local/parts`` in the repo.
    Raises ``CatalogError`` when the definitions directory cannot be found.
    """
    parts = import_directory(definitions_dir(root))
    target = dest if dest is not None else _default_dest()
    target.mkdir(parents=True, exist_ok=True)
    keep = {f"{part.id}.md" for part in parts}
    keep.add("index.md")
    for existing in target.glob("*.md"):
        if existing.name not in keep:
            existing.unlink()
    for part in parts:
        (target / f"{part.id}.md").write_text(render_part(part), encoding="utf-8")
    (target / "index.md").write_text(render_index(parts), encoding="utf-8")
    return target


def _default_dest() -> Path:
    return Path(__file__).resolve().parents[2] / ".local" / "parts"


def _voxel_size(part: PartDef) -> tuple[int, int, int]:
    positions = [voxel.position for voxel in part.voxels] or [(0, 0, 0)]
    spans: list[int] = []
    for axis in range(3):
        values = [item[axis] for item in positions]
        spans.append(max(values) - min(values) + 1)
    return (spans[0], spans[1], spans[2])


def _category_title(category: int | None) -> str:
    if category is None:
        return "Uncategorized"
    name = _CATEGORIES.get(category, "Category")
    return f"{name} ({category})"


def _category_sort(category: int | None) -> tuple[int, int]:
    if category is None:
        return (1, 0)
    return (0, category)


def _python_attr(label: str) -> str:
    """``attr_name`` of ``label`` with localization tokens removed."""
    return attr_name(_LOCALIZED.sub(" ", label))


def _cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def main() -> None:
    """Write ``.local/parts`` from ``SWBUILD_ROM``."""
    print(write_part_pages())


if __name__ == "__main__":
    main()
