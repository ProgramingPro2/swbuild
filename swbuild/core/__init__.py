# pyright: strict

"""Core vehicle model, orientations, and lossless XML."""

from swbuild.core.model import (
    Body,
    Component,
    Link,
    NodeType,
    Paint,
    PortRef,
    Prop,
    RawElement,
    SourceMap,
    Vehicle,
    assumed_rotation,
    new_vehicle,
)
from swbuild.core.orient import (
    DOWN,
    EAST,
    NORTH,
    SOUTH,
    UP,
    WEST,
    Orientation,
    RawMatrix,
    Rotation,
    resolve_orientation,
)

__all__ = [
    "DOWN",
    "EAST",
    "NORTH",
    "SOUTH",
    "UP",
    "WEST",
    "Body",
    "Component",
    "Link",
    "NodeType",
    "Orientation",
    "Paint",
    "PortRef",
    "Prop",
    "RawElement",
    "RawMatrix",
    "Rotation",
    "SourceMap",
    "Vehicle",
    "assumed_rotation",
    "new_vehicle",
    "resolve_orientation",
]
