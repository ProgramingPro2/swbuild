"""Hollow 5×3×7 block shell. One voxel is 0.25 m. The interior is empty."""

from swbuild import Vehicle, parts


def build() -> Vehicle:
    """Place only the outer voxels of a 5 by 3 by 7 box."""
    vehicle = Vehicle("hollow")
    for x in range(5):
        for y in range(3):
            for z in range(7):
                shell = x in {0, 4} or y in {0, 2} or z in {0, 6}
                if shell:
                    vehicle.place(parts.Block, at=(x, y, z))
    return vehicle


if __name__ == "__main__":
    build().save("hollow")
