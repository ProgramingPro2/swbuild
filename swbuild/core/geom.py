# pyright: strict

"""Voxel transforms. Positions are integer voxels (0.25 m)."""

from swbuild.core.orient import Rotation, apply, mirror_bits

type Vec3 = tuple[int, int, int]

# Surface orientation 0..5: +X, -X, +Y, -Y, +Z, -Z.
FACE_VECTORS: tuple[Vec3, ...] = (
    (1, 0, 0),
    (-1, 0, 0),
    (0, 1, 0),
    (0, -1, 0),
    (0, 0, 1),
    (0, 0, -1),
)


def add(left: Vec3, right: Vec3) -> Vec3:
    """Add two voxel offsets."""
    return (left[0] + right[0], left[1] + right[1], left[2] + right[2])


def world_voxel(origin: Vec3, rotation: Rotation, mirror: int, local: Vec3) -> Vec3:
    """Part-space ``local`` voxel in the parent frame.

    ``mirror`` is the ``t`` bitfield, applied in part space before ``rotation``.
    """
    flipped = mirror_bits(mirror, local)
    return add(origin, apply(rotation, flipped))
