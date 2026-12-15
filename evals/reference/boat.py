"""A seat, a motor, a battery, and a propeller. The bow is toward +Z."""

from swbuild import NORTH, Vehicle, parts


def build() -> Vehicle:
    """The seat faces north. The motor shaft is piped to a propeller."""
    vehicle = Vehicle("boat")
    vehicle.box(parts.Block, (0, 0, 0), (0, 0, 6))
    seat = vehicle.place(parts.PilotSeat, at=(0, 1, 1), facing=NORTH)
    motor = vehicle.place(parts.SmallElectricMotor, at=(0, 1, 5), facing=NORTH)
    battery = vehicle.place(parts.SmallBattery, at=(1, 1, 4))
    propeller = vehicle.place(parts.Propeller, at=(0, 0, 8))
    vehicle.wire(seat.axis_2, motor.throttle)
    vehicle.wire(battery.electric, motor.electric)
    vehicle.pipe(motor.rps, propeller.rps)
    return vehicle


if __name__ == "__main__":
    build().save("boat")
