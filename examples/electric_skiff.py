"""Minimum electric drive: seat, battery, motor, and a propeller shaft.

Positions are voxels (0.25 m). Run with ``uv run python examples/electric_skiff.py``.
"""

from swbuild import NORTH, Vehicle, parts


def build() -> Vehicle:
    """Axis 2 to throttle, battery to electric, motor RPS piped to the propeller."""
    vehicle = Vehicle("electric-skiff")
    # Hull wedges, blocks inside, mirror across X: the stormworks-hull skill.
    seat = vehicle.place(parts.PilotSeat, at=(0, 1, 0), facing=NORTH)
    motor = vehicle.place(parts.SmallElectricMotor, at=(0, 1, 3), facing=NORTH)
    battery = vehicle.place(parts.SmallBattery, at=(1, 1, 2))
    propeller = vehicle.place(parts.Propeller, at=(0, 0, 6))
    vehicle.wire(seat.axis_2, motor.throttle)
    vehicle.wire(battery.electric, motor.electric)
    vehicle.pipe(motor.rps, propeller.rps)
    return vehicle


if __name__ == "__main__":
    build().save("electric-skiff")
