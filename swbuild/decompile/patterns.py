# pyright: strict

"""Find array, box, and mirror groups. Positions are voxels (0.25 m).

Search order is array (3 or more on a straight step), then a filled box,
then a mirror pair, otherwise the caller places the part alone.
"""

from __future__ import annotations

from dataclasses import dataclass

from swbuild.api.mirror import reflected_placement
from swbuild.api.parts import CATALOG
from swbuild.catalog.schema import PartDef
from swbuild.core.geom import add
from swbuild.core.model import Component
from swbuild.core.orient import Rotation

type Vec3 = tuple[int, int, int]
type Signature = tuple[str, Rotation, bool, int, tuple[str | None, ...]]


@dataclass(frozen=True)
class ArrayGroup:
    """``count`` copies of one part from ``start``, moving by ``step``."""

    components: tuple[Component, ...]
    start: Vec3
    step: Vec3


@dataclass(frozen=True)
class BoxGroup:
    """A filled inclusive box of one 1x1x1 part. ``end`` is the far corner."""

    components: tuple[Component, ...]
    start: Vec3
    end: Vec3


@dataclass(frozen=True)
class MirrorGroup:
    """``source`` placed inside ``mirror(axis)``. ``copy`` is the reflection."""

    source: Component
    copy: Component
    axis: str


def signature(component: Component) -> Signature:
    """Parts that can share an array or a box."""
    return (
        component.definition_id,
        component.rotation,
        component.rotation_explicit,
        component.mirror,
        component.paint.surfaces,
    )


def take_array(components: list[Component]) -> ArrayGroup | None:
    """Longest straight run of length at least 3, or None."""
    best: list[Component] | None = None
    best_step: Vec3 = (0, 0, 0)
    by_sig: dict[Signature, list[Component]] = {}
    for component in components:
        by_sig.setdefault(signature(component), []).append(component)
    for group in by_sig.values():
        located = {item.origin: item for item in group}
        for start in group:
            for other in group:
                step = _sub(other.origin, start.origin)
                if step == (0, 0, 0) or _negative(step):
                    continue
                chain = [start]
                cursor = start.origin
                while True:
                    cursor = add(cursor, step)
                    nxt = located.get(cursor)
                    if nxt is None:
                        break
                    chain.append(nxt)
                if len(chain) >= 3 and (best is None or len(chain) > len(best)):
                    best = chain
                    best_step = step
    if best is None:
        return None
    return ArrayGroup(tuple(best), best[0].origin, best_step)


def take_box(components: list[Component]) -> BoxGroup | None:
    """A filled box that spans at least two axes, or None.

    A straight line is left for ``take_array``. Only 1x1x1 parts qualify.
    """
    best: list[Component] | None = None
    by_sig: dict[Signature, list[Component]] = {}
    for component in components:
        part = _part(component)
        if part is None or not part.is_unit_cube():
            continue
        by_sig.setdefault(signature(component), []).append(component)
    chosen_start = (0, 0, 0)
    chosen_end = (0, 0, 0)
    for group in by_sig.values():
        origins = {item.origin for item in group}
        xs = sorted({item[0] for item in origins})
        ys = sorted({item[1] for item in origins})
        zs = sorted({item[2] for item in origins})
        spans = sum(len(axis) > 1 for axis in (xs, ys, zs))
        if spans < 2:
            continue
        filled = len(xs) * len(ys) * len(zs)
        if filled != len(origins) or filled < 4:
            continue
        if any(_gap(axis) for axis in (xs, ys, zs)):
            continue
        if best is None or len(group) > len(best):
            best = group
            chosen_start = (xs[0], ys[0], zs[0])
            chosen_end = (xs[-1], ys[-1], zs[-1])
    if best is None:
        return None
    ordered = _box_order(best, chosen_start, chosen_end)
    return BoxGroup(tuple(ordered), chosen_start, chosen_end)


def take_mirror(components: list[Component]) -> MirrorGroup | None:
    """A pair that ``Vehicle.mirror`` would produce across x, y, or z through 0."""
    for source in components:
        part = _part(source)
        if part is None:
            continue
        for axis in ("x", "y", "z"):
            reflected = reflected_placement(part, source, axis, (0, 0, 0))
            if reflected is None:
                continue
            origin, rotation, flags = reflected
            for copy in components:
                if copy is source:
                    continue
                if copy.definition_id != source.definition_id:
                    continue
                if copy.origin != origin or copy.rotation != rotation or copy.mirror != flags:
                    continue
                return MirrorGroup(source, copy, axis)
    return None


def _part(component: Component) -> PartDef | None:
    token = CATALOG.get(component.definition_id)
    if token is None:
        return None
    return token.definition


def _box_order(components: list[Component], start: Vec3, end: Vec3) -> list[Component]:
    located = {item.origin: item for item in components}
    ordered: list[Component] = []
    for x in _span(start[0], end[0]):
        for y in _span(start[1], end[1]):
            for z in _span(start[2], end[2]):
                ordered.append(located[(x, y, z)])
    return ordered


def _span(start: int, end: int) -> range:
    if start <= end:
        return range(start, end + 1)
    return range(end, start + 1)


def _gap(values: list[int]) -> bool:
    for index in range(1, len(values)):
        if values[index] != values[index - 1] + 1:
            return True
    return False


def _sub(left: Vec3, right: Vec3) -> Vec3:
    return (left[0] - right[0], left[1] - right[1], left[2] - right[2])


def _negative(step: Vec3) -> bool:
    for value in step:
        if value < 0:
            return True
        if value > 0:
            return False
    return False
