"""A short symmetric hull. Stations are (z, half_beam, deck_y) in voxels."""

from swbuild import Vehicle


def build() -> Vehicle:
    """Half-beam stays within 2 voxels, then the helper mirrors across X."""
    vehicle = Vehicle("hull")
    vehicle.hull_from_profile(
        [
            (0, 1, 1),
            (4, 2, 1),
            (8, 1, 1),
        ]
    )
    return vehicle


if __name__ == "__main__":
    build().save("hull")
