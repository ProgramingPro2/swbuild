"""A short hard-chine hull. Stations are (z, half-beam, deck_y) in voxels (0.25 m)."""

from swbuild import NORTH, UP, Vehicle, parts


def build() -> Vehicle:
    """Blocks and wedges from a profile, plus a seat on the deck."""
    vehicle = Vehicle("hull")
    vehicle.hull_from_profile(
        stations=[
            (0, 1, 1),
            (6, 3, 2),
            (14, 3, 2),
            (20, 1, 1),
        ],
    )
    vehicle.place(parts.PilotSeat, at=(0, 3, 8), facing=NORTH, up=UP)
    return vehicle


if __name__ == "__main__":
    build().save("hull")
