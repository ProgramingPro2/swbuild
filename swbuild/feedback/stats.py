# pyright: strict

"""Mass, centre of mass, bounds, and a named buoyancy estimate.

Mass is the sum of definition masses, not kilograms. The centre of mass is in
voxels (0.25 m): each part's mass is spread evenly across its physical voxels
and applied at the voxel centre (the integer coordinate plus 0.5).

``submerged_voxel_estimate`` counts physical voxels with y < 0. It is a count,
not a force. A coefficient of 1.5 newtons per submerged voxel appears in
published notes and is not applied here; treating that number as physics would
overstate what this model knows.
"""

from __future__ import annotations

from dataclasses import dataclass

from swbuild.api.parts import CATALOG
from swbuild.core.geom import world_voxel
from swbuild.core.model import Vehicle, assumed_rotation

type Vec3 = tuple[int, int, int]


@dataclass(frozen=True)
class Stats:
    """Summary of one vehicle. Empty vehicles report zeros.

    ``submerged_voxel_estimate`` is a voxel count below y = 0. It is not a
    buoyancy force and it is not a claim that the vehicle floats.
    """

    part_count: int
    mass: float
    centre_of_mass: tuple[float, float, float]
    bounds_min: Vec3
    bounds_max: Vec3
    submerged_voxel_estimate: int


def stats(model: Vehicle) -> Stats:
    """Measure ``model``. Unknown definition ids contribute no mass and no voxels."""
    weighted = [0.0, 0.0, 0.0]
    mass = 0.0
    count = 0
    occupied: set[Vec3] = set()
    for _body, _index, component in model.all_components():
        count += 1
        token = CATALOG.get(component.definition_id)
        if token is None:
            continue
        part = token.definition
        cells = [
            world_voxel(component.origin, assumed_rotation(component), component.mirror, local)
            for local in part.physical_positions()
        ]
        if not cells:
            continue
        share = part.mass / len(cells)
        for cell in cells:
            occupied.add(cell)
            mass += share
            weighted[0] += share * (cell[0] + 0.5)
            weighted[1] += share * (cell[1] + 0.5)
            weighted[2] += share * (cell[2] + 0.5)
    if mass == 0.0 or not occupied:
        centre = (0.0, 0.0, 0.0)
        low: Vec3 = (0, 0, 0)
        high: Vec3 = (0, 0, 0)
    else:
        centre = (weighted[0] / mass, weighted[1] / mass, weighted[2] / mass)
        low = (
            min(cell[0] for cell in occupied),
            min(cell[1] for cell in occupied),
            min(cell[2] for cell in occupied),
        )
        high = (
            max(cell[0] for cell in occupied),
            max(cell[1] for cell in occupied),
            max(cell[2] for cell in occupied),
        )
    submerged = sum(1 for cell in occupied if cell[1] < 0)
    return Stats(
        part_count=count,
        mass=mass,
        centre_of_mass=centre,
        bounds_min=low,
        bounds_max=high,
        submerged_voxel_estimate=submerged,
    )
