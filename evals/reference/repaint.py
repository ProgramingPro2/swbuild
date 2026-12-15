"""Repaint the imported deck. The seat paint stays as it was loaded."""

import swbuild
import swbuild.api.project as project
from swbuild import Vehicle
from swbuild.core.load import load_xml

_DECK = "FF0000"
_SIDE = "0000FF"


def _before(name: str) -> str:
    root = project.Path(swbuild.__file__).resolve().parents[1]
    return (root / "evals" / "fixtures" / name).read_text(encoding="utf-8")


def build() -> Vehicle:
    """Surface 2 (local +Y) is red. The four side faces are blue."""
    vehicle = Vehicle.adopt("repaint", load_xml(_before("repaint_before.xml")))
    for handle in vehicle.handles():
        component = handle.component
        if component.definition_id == "01_block" and component.origin[1] == 1:
            vehicle.paint_surfaces(
                handle,
                {0: _SIDE, 1: _SIDE, 2: _DECK, 4: _SIDE, 5: _SIDE},
            )
    return vehicle


if __name__ == "__main__":
    build().save("repaint")
