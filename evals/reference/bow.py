"""Add a wedge bow to the imported barge without moving the seat."""

import swbuild
import swbuild.api.project as project
from swbuild import Vehicle, parts
from swbuild.core.load import load_xml


def _before(name: str) -> str:
    root = project.Path(swbuild.__file__).resolve().parents[1]
    return (root / "evals" / "fixtures" / name).read_text(encoding="utf-8")


def build() -> Vehicle:
    """Wedges sit one voxel past the existing hull. The seat origin is unchanged."""
    vehicle = Vehicle.adopt("bow", load_xml(_before("bow_before.xml")))
    blocks = [
        handle for handle in vehicle.handles() if handle.component.definition_id == "01_block"
    ]
    max_z = max(handle.component.origin[2] for handle in blocks)
    xs = sorted({handle.component.origin[0] for handle in blocks})
    for x in xs:
        vehicle.place(parts.Wedge, at=(x, 0, max_z + 1))
    return vehicle


if __name__ == "__main__":
    build().save("bow")
