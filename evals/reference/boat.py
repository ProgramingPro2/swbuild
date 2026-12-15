"""A seat, a motor, and a throttle wire. The bow is toward +Z."""

from swbuild import NORTH, Vehicle, parts


def build() -> Vehicle:
    """The seat faces north. The motor sits further toward +Z."""
    vehicle = Vehicle("boat")
    vehicle.box(parts.Block, (0, 0, 0), (0, 0, 6))
    seat = vehicle.place(parts.PilotSeat, at=(0, 1, 1), facing=NORTH)
    motor = vehicle.place(parts.SmallElectricMotor, at=(0, 1, 5), facing=NORTH)
    vehicle.wire(seat.axis_ws, motor.throttle)
    return vehicle


if __name__ == "__main__":
    build().save("boat")
