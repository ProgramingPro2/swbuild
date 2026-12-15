# pyright: strict

"""Part catalog records. Positions are voxels (0.25 m)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from swbuild.core.model import NodeType


class Direction(Enum):
    """Port direction. ``OUT`` is definition mode 0. ``IN`` is mode 1.

    A missing ``mode`` on a definition node means output.
    """

    OUT = "out"
    IN = "in"


@dataclass(frozen=True)
class Voxel:
    """One definition voxel. ``flags & 1`` is physical. ``flags & 4`` moves with a dynamic body."""

    position: tuple[int, int, int]
    flags: int


@dataclass(frozen=True)
class Surface:
    """One definition face. ``orientation`` 0..5 is +X, -X, +Y, -Y, +Z, -Z."""

    position: tuple[int, int, int]
    orientation: int
    shape: int = 0
    rotation: int = 0
    trans_type: int = 0


@dataclass(frozen=True)
class PortDef:
    """A logic node. ``attr`` is the Python name generated from ``label``."""

    label: str
    attr: str
    direction: Direction
    type: NodeType
    position: tuple[int, int, int]
    orientation: int = 0
    description: str = ""

    def is_throttle(self) -> bool:
        """True for a number input whose definition label is ``Throttle``."""
        return (
            self.direction is Direction.IN
            and self.type is NodeType.NUMBER
            and self.label.casefold() == "throttle"
        )


@dataclass(frozen=True)
class ChildLink:
    """Where a multi-body part's child body sits, in the parent's voxel frame."""

    part: str
    voxel_location: tuple[int, int, int]


@dataclass(frozen=True)
class PropSpec:
    """An editor property learned from a definition or a save."""

    name: str
    kind: str


@dataclass(frozen=True)
class PartDef:
    """One part definition.

    ``mass`` is the definition's mass number, not kilograms. ``kind`` is the
    definition ``type`` attribute. Voxels and port positions are in the part's
    local voxel frame.
    """

    id: str
    title: str
    summary: str
    description: str
    mass: float
    kind: int
    voxels: tuple[Voxel, ...]
    surfaces: tuple[Surface, ...]
    buoyancy_surfaces: tuple[Surface, ...]
    ports: tuple[PortDef, ...]
    child: ChildLink | None = None
    props: tuple[PropSpec, ...] = ()
    category: int | None = None

    def physical_positions(self) -> tuple[tuple[int, int, int], ...]:
        """Voxels that occupy space. Flags bit 0 is physical; if none are, every voxel counts."""
        physical = tuple(voxel.position for voxel in self.voxels if voxel.flags & 1)
        if physical:
            return physical
        if self.voxels:
            return tuple(voxel.position for voxel in self.voxels)
        return ((0, 0, 0),)

    def is_unit_cube(self) -> bool:
        """True when every voxel shares one cell, so ``box`` may repeat the part."""
        positions = self.physical_positions()
        xs = [item[0] for item in positions]
        ys = [item[1] for item in positions]
        zs = [item[2] for item in positions]
        return max(xs) - min(xs) == 0 and max(ys) - min(ys) == 0 and max(zs) - min(zs) == 0

    def is_seat(self) -> bool:
        """True for the pilot seat id ``seat`` (the game definition filename)."""
        return self.id == "seat"

    def is_motor(self) -> bool:
        """True for the authored small electric motor id."""
        return self.id == "motor_small"

    def is_propeller(self) -> bool:
        """True when the definition id names a propeller."""
        return "propeller" in self.id

    def is_powered_wheel(self) -> bool:
        """True for a wheel definition that has a mechanical power port."""
        wheeled = self.id.startswith("wheel") or self.id.startswith("train_wheels")
        if not wheeled:
            return False
        return any(port.type is NodeType.POWER for port in self.ports)

    def omits_default_r(self) -> bool:
        """True when an omitted ``r`` is the upright default for this part."""
        return self.id == "wheel_advanced_5"
