"""Lengthen the imported hull by two voxels and export a new file."""

import swbuild
import swbuild.api.project as project
from swbuild import Vehicle, parts
from swbuild.core.load import load_xml


def _before(name: str) -> str:
    root = project.Path(swbuild.__file__).resolve().parents[1]
    return (root / "evals" / "fixtures" / name).read_text(encoding="utf-8")


def build() -> Vehicle:
    """Two blocks past the old max z. The original file is not rewritten."""
    vehicle = Vehicle.adopt("longer", load_xml(_before("lengthen_before.xml")))
    blocks = [
        handle for handle in vehicle.handles() if handle.component.definition_id == "01_block"
    ]
    max_z = max(handle.component.origin[2] for handle in blocks)
    vehicle.place(parts.Block, at=(0, 0, max_z + 1))
    vehicle.place(parts.Block, at=(0, 0, max_z + 2))
    return vehicle


if __name__ == "__main__":
    build().save("longer", export=True)
