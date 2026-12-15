# pyright: strict

"""Reflect a placed part across a world axis.

A mirror is a proper rotation when the part's voxels and surfaces match one
of the 24 with ``t`` 0. Otherwise the smallest ``t`` bitfield that restores
the reflected shape is used, plus a rotation. Positions are voxels (0.25 m).
"""

from swbuild.catalog.schema import PartDef, Surface
from swbuild.core.geom import FACE_VECTORS, world_voxel
from swbuild.core.model import Component, assumed_rotation
from swbuild.core.orient import (
    Orientation,
    Rotation,
    apply,
    mirror_bits,
    reflect_point,
)

type Vec3 = tuple[int, int, int]
type Face = tuple[Vec3, Vec3]


def reflected_placement(
    part: PartDef,
    component: Component,
    axis: str,
    plane: Vec3,
) -> tuple[Vec3, Rotation, int] | None:
    """World origin, rotation, and ``t`` for the reflected copy.

    Returns None when the reflected voxels sit on the same cells, so the
    centreline is not stacked twice. Raises ``ValueError`` for a bad axis
    via ``reflect_point``.
    """
    rotation = assumed_rotation(component)
    mirror = component.mirror
    origin = component.origin
    cells = _cells(part, origin, rotation, mirror)
    faces = _faces(part, origin, rotation, mirror)
    target_cells = frozenset(reflect_point(cell, axis, plane) for cell in cells)
    target_faces = frozenset(
        (reflect_point(pos, axis, plane), reflect_point(direction, axis, (0, 0, 0)))
        for pos, direction in faces
    )
    new_origin = reflect_point(origin, axis, plane)
    if new_origin == origin and target_cells == cells:
        return None
    preferred: list[Orientation] = []
    if isinstance(rotation, Orientation):
        preferred.append(rotation)
    for item in Orientation:
        if item not in preferred:
            preferred.append(item)
    for flags in (0, 1, 2, 4, 3, 5, 6, 7):
        for candidate in preferred:
            if _cells(part, new_origin, candidate, flags) != target_cells:
                continue
            if faces and _faces(part, new_origin, candidate, flags) != target_faces:
                continue
            return (new_origin, candidate, flags)
    return (new_origin, rotation, mirror | 1)


def _cells(part: PartDef, origin: Vec3, rotation: Rotation, mirror: int) -> frozenset[Vec3]:
    return frozenset(
        world_voxel(origin, rotation, mirror, local) for local in part.physical_positions()
    )


def _faces(part: PartDef, origin: Vec3, rotation: Rotation, mirror: int) -> frozenset[Face]:
    found: set[Face] = set()
    for surface in part.surfaces:
        found.add(_face(origin, rotation, mirror, surface))
    return frozenset(found)


def _face(origin: Vec3, rotation: Rotation, mirror: int, surface: Surface) -> Face:
    direction = FACE_VECTORS[surface.orientation]
    local = mirror_bits(mirror, surface.position)
    turned = mirror_bits(mirror, direction)
    position = (
        origin[0] + apply(rotation, local)[0],
        origin[1] + apply(rotation, local)[1],
        origin[2] + apply(rotation, local)[2],
    )
    world_direction = apply(rotation, turned)
    return (position, world_direction)
