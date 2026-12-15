"""Remove the block at (5, 0, 0) and keep the wire that does not touch it."""

import swbuild
import swbuild.api.project as project
from swbuild import Vehicle
from swbuild.core.load import load_xml


def _before(name: str) -> str:
    root = project.Path(swbuild.__file__).resolve().parents[1]
    return (root / "evals" / "fixtures" / name).read_text(encoding="utf-8")


def build() -> Vehicle:
    """The seat-to-motor link stays. The link that touched (5, 0, 0) goes."""
    vehicle = Vehicle.adopt("trim", load_xml(_before("trim_before.xml")))
    for handle in list(vehicle.handles()):
        if handle.component.origin == (5, 0, 0):
            vehicle.remove(handle)
    return vehicle


if __name__ == "__main__":
    build().save("trim")
