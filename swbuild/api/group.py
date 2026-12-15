# pyright: strict

"""Subassemblies. Instances copy components; the game file has no prefab reference.

Positions are voxels (0.25 m). Nested groups compose rotations.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from swbuild.api.handles import PartToken
from swbuild.core.orient import Orientation, Rotation


def _placements() -> list[Placement]:
    return []


@dataclass
class Placement:
    """One part in a group's local voxel frame."""

    part: type[PartToken]
    at: tuple[int, int, int]
    rotation: Rotation
    explicit: bool
    paint: str | None


@dataclass
class Group:
    """A named set of local placements. ``instance`` stamps a copy."""

    name: str
    placements: list[Placement] = field(default_factory=_placements)


@dataclass
class GroupFrame:
    """The transform of a group that is currently open, in its parent's frame."""

    origin: tuple[int, int, int]
    rotation: Orientation
    group: Group
