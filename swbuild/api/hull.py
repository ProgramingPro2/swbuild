# pyright: strict

"""A solid half-hull from a station profile. Not a shipyard and not a preset.

Each station is ``(z, half_beam, deck_y)`` in voxels (0.25 m). The solid runs
from x = 0 through ``half_beam`` and y = 0 through ``deck_y``, inclusive, then
mirrors across X. A deck that rises by exactly one voxel per one z step skins
that top cell with an unrotated wedge (slope toward +Y/-Z). Any other slope
stays blocks and records a warning that names the station.
"""

from collections.abc import Sequence
from contextlib import AbstractContextManager
from typing import Protocol

from swbuild.api.handles import DefaultRotation, PartHandle, PartToken
from swbuild.api.parts import Block, Wedge
from swbuild.core.orient import Orientation, RawMatrix


class _Host(Protocol):
    warnings: list[str]

    def place(
        self,
        part: type[PartToken],
        at: tuple[int, int, int] = (0, 0, 0),
        facing: tuple[int, int, int] | None = None,
        up: tuple[int, int, int] | None = None,
        rotation: Orientation | RawMatrix | DefaultRotation | None = None,
        paint: str | None = None,
    ) -> PartHandle: ...

    def mirror(
        self,
        axis: str = "x",
        origin: tuple[int, int, int] = (0, 0, 0),
    ) -> AbstractContextManager[None]: ...


def hull_from_profile(host: _Host, stations: Sequence[tuple[int, int, int]]) -> None:
    """Fill ``host`` from ``stations``. Raises ``ValueError`` if fewer than two stations."""
    if len(stations) < 2:
        raise ValueError("hull_from_profile needs at least two stations")
    cells: set[tuple[int, int, int]] = set()
    wedges: set[tuple[int, int, int]] = set()
    for index in range(len(stations) - 1):
        z0, beam0, deck0 = stations[index]
        z1, beam1, deck1 = stations[index + 1]
        _warn_slope(host, z0, z1, beam0, beam1, deck0, deck1)
        if z1 == z0:
            raise ValueError(f"hull stations share z={z0}")
        step = 1 if z1 > z0 else -1
        z = z0
        while z != z1:
            span = z1 - z0
            beam = _lerp(beam0, beam1, z - z0, span)
            deck = _lerp(deck0, deck1, z - z0, span)
            next_z = z + step
            next_beam = beam1 if next_z == z1 else _lerp(beam0, beam1, next_z - z0, span)
            next_deck = deck1 if next_z == z1 else _lerp(deck0, deck1, next_z - z0, span)
            for x in range(0, beam + 1):
                for y in range(0, deck + 1):
                    cells.add((x, y, z))
            if next_deck == deck + 1 and next_beam == beam and step == 1:
                for x in range(0, next_beam + 1):
                    wedges.add((x, next_deck, next_z))
            z = next_z
        for x in range(0, beam1 + 1):
            for y in range(0, deck1 + 1):
                cells.add((x, y, z1))
    with host.mirror(axis="x"):
        for x, y, z in sorted(cells):
            if (x, y, z) in wedges:
                host.place(Wedge, at=(x, y, z))
            else:
                host.place(Block, at=(x, y, z))


def _warn_slope(
    host: _Host,
    z0: int,
    z1: int,
    beam0: int,
    beam1: int,
    deck0: int,
    deck1: int,
) -> None:
    span = abs(z1 - z0)
    beam_delta = abs(beam1 - beam0)
    deck_delta = abs(deck1 - deck0)
    if beam_delta not in {0, span}:
        host.warnings.append(
            f"hull station z={z0}: non-standard beam slope "
            f"({beam0} to {beam1} over {span} voxels); left as blocks"
        )
    if deck_delta not in {0, span}:
        host.warnings.append(
            f"hull station z={z0}: non-standard deck slope "
            f"({deck0} to {deck1} over {span} voxels); left as blocks"
        )


def _lerp(start: int, end: int, along: int, span: int) -> int:
    if span == 0:
        return start
    return int(round(start + (end - start) * (along / span)))
