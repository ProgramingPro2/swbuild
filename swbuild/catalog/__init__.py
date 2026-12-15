# pyright: strict

"""Catalog schema and definition import. This package does not import the builder API."""

from swbuild.catalog.schema import (
    ChildLink,
    Direction,
    PartDef,
    PortDef,
    PropSpec,
    Surface,
    Voxel,
)

__all__ = [
    "ChildLink",
    "Direction",
    "PartDef",
    "PortDef",
    "PropSpec",
    "Surface",
    "Voxel",
]
