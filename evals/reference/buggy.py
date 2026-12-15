"""Four upright wheels. Steering wires go to the front pair only."""

from swbuild import DEFAULT, NORTH, Vehicle, parts


def build() -> Vehicle:
    """Rear wheels at z = 5 are not wired."""
    vehicle = Vehicle("buggy")
    vehicle.box(parts.Block, (-1, 1, 0), (1, 1, 6))
    seat = vehicle.place(parts.PilotSeat, at=(0, 2, 1), facing=NORTH)
    wheels = []
    for x, z in ((-2, 1), (2, 1), (-2, 5), (2, 5)):
        wheels.append(vehicle.place(parts.WheelAdvanced5, at=(x, 0, z), rotation=DEFAULT))
    vehicle.wire(seat.axis_a_d, wheels[0].steering)
    vehicle.wire(seat.axis_a_d, wheels[1].steering)
    return vehicle


if __name__ == "__main__":
    build().save("buggy")
