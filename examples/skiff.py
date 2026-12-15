"""Smallest vehicle with a seat, a motor, and a wire.

Positions are voxels (0.25 m). Run with ``uv run python examples/skiff.py``.
"""

from swbuild import NORTH, Vehicle, parts


def build() -> Vehicle:
    """A mirrored deck, a seat, a motor, and a throttle wire."""
    vehicle = Vehicle("skiff")
    with vehicle.mirror(axis="x"):
        vehicle.box(parts.Block, (0, 0, 0), (2, 0, 8))
    seat = vehicle.place(parts.PilotSeat, at=(0, 1, 2), facing=NORTH)
    motor = vehicle.place(parts.SmallElectricMotor, at=(0, 1, 6), facing=NORTH)
    vehicle.wire(seat.axis_ws, motor.throttle)
    return vehicle


if __name__ == "__main__":
    build().save("skiff")
