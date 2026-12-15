# pyright: strict

"""The 24 editor orientations, plus raw integer matrices.

``r`` is nine integers, column-major local-to-world: the world images of local
+X, +Y, and +Z. ``NORTH`` is +Z, ``SOUTH`` is -Z, ``EAST`` is +X, ``WEST`` is
-X, ``UP`` is +Y, and ``DOWN`` is -Y. One voxel is 0.25 m.

Names are ``{facing}_{up}``: facing is where local +Z points, up is where
local +Y points. ``NORTH_UP`` is the identity
``1,0,0,0,1,0,0,0,1``.

A call that passes only a facing uses this roll: horizontal facings keep up
as ``UP``; ``UP`` and ``DOWN`` keep up as ``NORTH``. So ``facing=NORTH`` is
``NORTH_UP``, and ``facing=UP`` is ``UP_NORTH``.

Reflections are the ``t`` mirror bitfield, not extra values of ``r``. A matrix
that is not one of these 24 is a ``RawMatrix`` so a stretched pipe still loads.
"""

from enum import Enum
from typing import Final

from swbuild.core._assert import assert_never

type Vec3 = tuple[int, int, int]
type Mat9 = tuple[int, int, int, int, int, int, int, int, int]

NORTH: Final[Vec3] = (0, 0, 1)
SOUTH: Final[Vec3] = (0, 0, -1)
EAST: Final[Vec3] = (1, 0, 0)
WEST: Final[Vec3] = (-1, 0, 0)
UP: Final[Vec3] = (0, 1, 0)
DOWN: Final[Vec3] = (0, -1, 0)

_AXES: Final[dict[str, Vec3]] = {
    "NORTH": NORTH,
    "SOUTH": SOUTH,
    "EAST": EAST,
    "WEST": WEST,
    "UP": UP,
    "DOWN": DOWN,
}


class RawMatrix:
    """Nine integers that are not one of the 24 proper cube rotations.

    Units are voxel-axis signs (typically -1, 0, or 1, but a pipe stretch may
    use other integers). ``values`` is the same column-major order as ``r``.
    """

    __slots__ = ("values",)

    def __init__(self, values: Mat9) -> None:
        self.values: Mat9 = values

    def __eq__(self, other: object) -> bool:
        if isinstance(other, RawMatrix):
            return self.values == other.values
        return False

    def __hash__(self) -> int:
        return hash(self.values)

    def __repr__(self) -> str:
        return f"RawMatrix({self.values!r})"


class Orientation(Enum):
    """One proper rotation of the cube. ``value`` is the ``r`` matrix."""

    NORTH_EAST = (0, -1, 0, 1, 0, 0, 0, 0, 1)
    NORTH_WEST = (0, 1, 0, -1, 0, 0, 0, 0, 1)
    NORTH_UP = (1, 0, 0, 0, 1, 0, 0, 0, 1)
    NORTH_DOWN = (-1, 0, 0, 0, -1, 0, 0, 0, 1)
    SOUTH_EAST = (0, 1, 0, 1, 0, 0, 0, 0, -1)
    SOUTH_WEST = (0, -1, 0, -1, 0, 0, 0, 0, -1)
    SOUTH_UP = (-1, 0, 0, 0, 1, 0, 0, 0, -1)
    SOUTH_DOWN = (1, 0, 0, 0, -1, 0, 0, 0, -1)
    EAST_NORTH = (0, 1, 0, 0, 0, 1, 1, 0, 0)
    EAST_SOUTH = (0, -1, 0, 0, 0, -1, 1, 0, 0)
    EAST_UP = (0, 0, -1, 0, 1, 0, 1, 0, 0)
    EAST_DOWN = (0, 0, 1, 0, -1, 0, 1, 0, 0)
    WEST_NORTH = (0, -1, 0, 0, 0, 1, -1, 0, 0)
    WEST_SOUTH = (0, 1, 0, 0, 0, -1, -1, 0, 0)
    WEST_UP = (0, 0, 1, 0, 1, 0, -1, 0, 0)
    WEST_DOWN = (0, 0, -1, 0, -1, 0, -1, 0, 0)
    UP_NORTH = (-1, 0, 0, 0, 0, 1, 0, 1, 0)
    UP_SOUTH = (1, 0, 0, 0, 0, -1, 0, 1, 0)
    UP_EAST = (0, 0, 1, 1, 0, 0, 0, 1, 0)
    UP_WEST = (0, 0, -1, -1, 0, 0, 0, 1, 0)
    DOWN_NORTH = (1, 0, 0, 0, 0, 1, 0, -1, 0)
    DOWN_SOUTH = (-1, 0, 0, 0, 0, -1, 0, -1, 0)
    DOWN_EAST = (0, 0, -1, 1, 0, 0, 0, -1, 0)
    DOWN_WEST = (0, 0, 1, -1, 0, 0, 0, -1, 0)

    def matrix(self) -> Mat9:
        """The nine ``r`` integers, column-major."""
        vx, vy, vz, yx, yy, yz, zx, zy, zz = self.value
        return (vx, vy, vz, yx, yy, yz, zx, zy, zz)

    def r_attr(self) -> str:
        """The ``r`` attribute text, comma-separated, no spaces."""
        return ",".join(str(number) for number in self.matrix())


Rotation = Orientation | RawMatrix

_BY_MATRIX: dict[Mat9, Orientation] = {item.matrix(): item for item in Orientation}


def matrix_of(rotation: Rotation) -> Mat9:
    """Nine column-major integers for a named orientation or a raw matrix."""
    match rotation:
        case Orientation() as named:
            return named.matrix()
        case RawMatrix() as raw:
            return raw.values
        case _ as unreachable:
            assert_never(unreachable)


def r_attr(rotation: Rotation) -> str:
    """``r`` attribute text for ``rotation``."""
    return ",".join(str(number) for number in matrix_of(rotation))


def multiply(outer: Rotation, inner: Rotation) -> Rotation:
    """Compose rotations. ``inner`` is applied first, then ``outer``.

    Both are column-major local-to-world matrices in voxel axes. The product
    of two named orientations is a named orientation.
    """
    left = matrix_of(outer)
    right = matrix_of(inner)
    columns: list[int] = []
    for index in range(3):
        column = (right[index * 3], right[index * 3 + 1], right[index * 3 + 2])
        mapped = (
            left[0] * column[0] + left[3] * column[1] + left[6] * column[2],
            left[1] * column[0] + left[4] * column[1] + left[7] * column[2],
            left[2] * column[0] + left[5] * column[1] + left[8] * column[2],
        )
        columns.extend(mapped)
    matrix = (
        columns[0],
        columns[1],
        columns[2],
        columns[3],
        columns[4],
        columns[5],
        columns[6],
        columns[7],
        columns[8],
    )
    named = _BY_MATRIX.get(matrix)
    if named is not None:
        return named
    return RawMatrix(matrix)


def apply(rotation: Rotation, vector: Vec3) -> Vec3:
    """Map a part-space voxel offset into the parent frame.

    ``vector`` is in voxels. Mirror flags are not applied here; apply those
    in part space before calling this.
    """
    m = matrix_of(rotation)
    x, y, z = vector
    return (
        m[0] * x + m[3] * y + m[6] * z,
        m[1] * x + m[4] * y + m[7] * z,
        m[2] * x + m[5] * y + m[8] * z,
    )


def determinant(rotation: Rotation) -> int:
    """Determinant of the local-to-world matrix. The 24 names are all +1."""
    xx, xy, xz, yx, yy, yz, zx, zy, zz = matrix_of(rotation)
    return (
        xx * (yy * zz - zy * yz)
        - yx * (xy * zz - zy * xz)
        + zx * (xy * yz - yy * xz)
    )


def parse_r(text: str) -> Rotation:
    """Parse an ``r`` attribute. A matrix in the table of 24 becomes that name.

    Raises ``ValueError`` when ``text`` is not nine integers.
    """
    parts = [item.strip() for item in text.split(",")]
    if len(parts) != 9:
        raise ValueError(f"r needs 9 comma-separated integers, got {text!r}")
    numbers: list[int] = []
    for part in parts:
        try:
            numbers.append(int(part))
        except ValueError as exc:
            raise ValueError(f"r needs 9 comma-separated integers, got {text!r}") from exc
    matrix = (
        numbers[0],
        numbers[1],
        numbers[2],
        numbers[3],
        numbers[4],
        numbers[5],
        numbers[6],
        numbers[7],
        numbers[8],
    )
    named = _BY_MATRIX.get(matrix)
    if named is not None:
        return named
    return RawMatrix(matrix)


def facing_of(rotation: Rotation) -> Vec3:
    """Where local +Z points, in parent-frame voxels."""
    return apply(rotation, (0, 0, 1))


def up_of(rotation: Rotation) -> Vec3:
    """Where local +Y points, in parent-frame voxels."""
    return apply(rotation, (0, 1, 0))


def axis_name(vector: Vec3) -> str | None:
    """``NORTH`` .. ``DOWN`` when ``vector`` is one of those six, else None."""
    for name, axis in _AXES.items():
        if axis == vector:
            return name
    return None


def resolve_orientation(facing: Vec3, up: Vec3 | None = None) -> Orientation:
    """Orientation for a facing and an optional up vector.

    Both vectors are in voxels and must be one of the six axis directions,
    and perpendicular. When ``up`` is omitted, a horizontal facing uses
    ``UP`` and a vertical facing uses ``NORTH``.

    Raises ``ValueError`` when the pair is not one of the 24.
    """
    if up is None:
        if facing[1] != 0:
            up = NORTH
        else:
            up = UP
    right = (
        up[1] * facing[2] - up[2] * facing[1],
        up[2] * facing[0] - up[0] * facing[2],
        up[0] * facing[1] - up[1] * facing[0],
    )
    matrix = (right[0], right[1], right[2], up[0], up[1], up[2], facing[0], facing[1], facing[2])
    named = _BY_MATRIX.get(matrix)
    if named is None:
        raise ValueError(f"facing {facing} and up {up} are not a proper orientation")
    return named


def mirror_bits(flags: int, vector: Vec3) -> Vec3:
    """Apply the ``t`` bitfield in part space. 1 flips X, 2 flips Y, 4 flips Z."""
    x, y, z = vector
    if flags & 1:
        x = -x
    if flags & 2:
        y = -y
    if flags & 4:
        z = -z
    return (x, y, z)


def reflect_vector(vector: Vec3, axis: str) -> Vec3:
    """Reflect a direction or an offset across a world axis through the origin.

    ``axis`` is ``"x"``, ``"y"``, or ``"z"``. Units are voxels.
    Raises ``ValueError`` for any other axis name.
    """
    x, y, z = vector
    if axis == "x":
        return (-x, y, z)
    if axis == "y":
        return (x, -y, z)
    if axis == "z":
        return (x, y, -z)
    raise ValueError(f"mirror axis must be 'x', 'y', or 'z', got {axis!r}")


def reflect_point(point: Vec3, axis: str, origin: Vec3 = (0, 0, 0)) -> Vec3:
    """Reflect a voxel coordinate across ``axis`` through ``origin``."""
    ox, oy, oz = origin
    dx, dy, dz = point[0] - ox, point[1] - oy, point[2] - oz
    rx, ry, rz = reflect_vector((dx, dy, dz), axis)
    return (ox + rx, oy + ry, oz + rz)
