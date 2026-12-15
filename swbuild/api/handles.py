# pyright: strict

"""Part tokens, placed handles, and the wheel ``DEFAULT`` rotation.

Positions on a handle are voxels (0.25 m). A wrong port name raises
``AttributeError`` at the caller's line.
"""

from typing import ClassVar

from swbuild.catalog.schema import Direction, PartDef, PortDef
from swbuild.core.geom import world_voxel
from swbuild.core.model import Component, NodeType, assumed_rotation


class DefaultRotation:
    """Omit ``r`` when the part is saved.

    This is the upright advanced-wheel default. Any other facing writes ``r``.
    The geometric reading of an omitted ``r`` is unresolved; see
    ``assumed_rotation``. Passing this for a part other than an advanced wheel
    is kept as an omission and the validator reports it.
    """


DEFAULT = DefaultRotation()


class PartToken:
    """A catalog part. Pass the class to ``Vehicle.place``, not an instance.

    ``mass`` is the definition mass, not kilograms. ``surface_count`` is how
    many entries ``sc`` must have. The default facing is ``NORTH_UP``.
    """

    definition: ClassVar[PartDef]
    id: ClassVar[str]
    title: ClassVar[str]
    summary: ClassVar[str]
    description: ClassVar[str]
    mass: ClassVar[float]
    surface_count: ClassVar[int]


class PortEnd:
    """One logic port on a placed part.

    ``world_voxel`` is in vehicle voxels (0.25 m). Direction and type come
    from the definition. Wiring an output to an output, or mismatched types,
    raises ``ValueError`` from ``Vehicle.wire``.
    """

    def __init__(self, handle: "PartHandle", port: PortDef) -> None:
        self.handle = handle
        self.port = port

    @property
    def label(self) -> str:
        """The definition label, for example ``Axis 2``."""
        return self.port.label

    @property
    def attr(self) -> str:
        """The Python attribute name, for example ``axis_2``."""
        return self.port.attr

    @property
    def direction(self) -> Direction:
        """``OUT`` (mode 0) or ``IN`` (mode 1)."""
        return self.port.direction

    @property
    def type(self) -> NodeType:
        """Bool, number, power, fluid, electric, composite, video, audio, or rope."""
        return self.port.type

    def world_voxel(self) -> tuple[int, int, int]:
        """Vehicle-space voxel of this port. Mirror is applied before rotation."""
        component = self.handle.component
        local = world_voxel(
            component.origin,
            assumed_rotation(component),
            component.mirror,
            self.port.position,
        )
        return local


class PartHandle:
    """A part that has been placed. Port attributes are defined by the catalog.

    Reading a name that is not a port raises ``AttributeError`` and lists the
    ports. Positions are voxels (0.25 m).
    """

    def __init__(
        self,
        name: str,
        component: Component,
        part: type[PartToken],
        body_index: int,
    ) -> None:
        self.name = name
        self.component = component
        self.part = part
        self.body_index = body_index
        for port in part.definition.ports:
            setattr(self, port.attr, PortEnd(self, port))

    def __getattr__(self, name: str) -> PortEnd:
        # review/simple-boat/simple_boat.py still calls the previous W/S name.
        if name == "axis_ws":
            try:
                found = object.__getattribute__(self, "axis_2")
            except AttributeError:
                found = None
            if isinstance(found, PortEnd):
                return found
        if name.startswith("_"):
            raise AttributeError(name)
        try:
            part = object.__getattribute__(self, "part")
        except AttributeError:
            raise AttributeError(name) from None
        labels = ", ".join(port.attr for port in part.definition.ports) or "(none)"
        raise AttributeError(f"{part.title} has no port {name!r}. Ports: {labels}")
