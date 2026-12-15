# pyright: strict

"""Design Stormworks vehicles in Python.

Positions are integer voxels. One voxel is 0.25 m. ``NORTH`` is +Z, ``UP`` is +Y.
``save`` writes a project draft, not the game folder.
"""

from swbuild.api import parts
from swbuild.api.handles import DEFAULT
from swbuild.api.vehicle import Vehicle
from swbuild.core.model import assumed_rotation
from swbuild.core.orient import (
    DOWN,
    EAST,
    NORTH,
    SOUTH,
    UP,
    WEST,
    Orientation,
)

NORTH_EAST = Orientation.NORTH_EAST
NORTH_WEST = Orientation.NORTH_WEST
NORTH_UP = Orientation.NORTH_UP
NORTH_DOWN = Orientation.NORTH_DOWN
SOUTH_EAST = Orientation.SOUTH_EAST
SOUTH_WEST = Orientation.SOUTH_WEST
SOUTH_UP = Orientation.SOUTH_UP
SOUTH_DOWN = Orientation.SOUTH_DOWN
EAST_NORTH = Orientation.EAST_NORTH
EAST_SOUTH = Orientation.EAST_SOUTH
EAST_UP = Orientation.EAST_UP
EAST_DOWN = Orientation.EAST_DOWN
WEST_NORTH = Orientation.WEST_NORTH
WEST_SOUTH = Orientation.WEST_SOUTH
WEST_UP = Orientation.WEST_UP
WEST_DOWN = Orientation.WEST_DOWN
UP_NORTH = Orientation.UP_NORTH
UP_SOUTH = Orientation.UP_SOUTH
UP_EAST = Orientation.UP_EAST
UP_WEST = Orientation.UP_WEST
DOWN_NORTH = Orientation.DOWN_NORTH
DOWN_SOUTH = Orientation.DOWN_SOUTH
DOWN_EAST = Orientation.DOWN_EAST
DOWN_WEST = Orientation.DOWN_WEST

__all__ = [
    "DEFAULT",
    "DOWN",
    "DOWN_EAST",
    "DOWN_NORTH",
    "DOWN_SOUTH",
    "DOWN_WEST",
    "EAST",
    "EAST_DOWN",
    "EAST_NORTH",
    "EAST_SOUTH",
    "EAST_UP",
    "NORTH",
    "NORTH_DOWN",
    "NORTH_EAST",
    "NORTH_UP",
    "NORTH_WEST",
    "SOUTH",
    "SOUTH_DOWN",
    "SOUTH_EAST",
    "SOUTH_UP",
    "SOUTH_WEST",
    "UP",
    "UP_EAST",
    "UP_NORTH",
    "UP_SOUTH",
    "UP_WEST",
    "WEST",
    "WEST_DOWN",
    "WEST_NORTH",
    "WEST_SOUTH",
    "WEST_UP",
    "Orientation",
    "Vehicle",
    "assumed_rotation",
    "parts",
]
