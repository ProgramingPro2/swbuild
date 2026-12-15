"""A flat deck above y = 0, symmetric across X, with voxels below the waterline."""

from swbuild import Vehicle, parts


def build() -> Vehicle:
    """Deck at y = 1. The mirrored layer at y = -1 is below the waterline."""
    vehicle = Vehicle("raft")
    with vehicle.mirror(axis="x"):
        vehicle.box(parts.Block, (0, 1, 0), (2, 1, 4))
        vehicle.box(parts.Block, (0, -1, 0), (2, -1, 4))
    return vehicle


if __name__ == "__main__":
    build().save("raft")
