# pyright: strict

"""Orthographic and isometric PNGs. No mesh and no X flip.

Top looks along -Y: +X is right, +Z is up the image. Front looks along -Z:
+X is right, +Y is up. Side looks along +X: +Z is right, +Y is up. Handedness
of the game camera is unconfirmed, so X is not mirrored. Slope parts are drawn
as the boxes of their physical voxels, which is a silhouette rather than a mesh.
The long edge is at most 800 pixels. The background is white.
"""

from __future__ import annotations

import struct
import zlib
from enum import Enum
from pathlib import Path

from swbuild.api.parts import CATALOG
from swbuild.core._assert import assert_never
from swbuild.core.geom import world_voxel
from swbuild.core.model import Vehicle, assumed_rotation

_MAX_EDGE = 800
_MARGIN = 8
_WHITE = (255, 255, 255)
_FALLBACK = (194, 195, 199)


class View(Enum):
    """Which camera to use. Names match the CLI and the MCP render tool."""

    TOP = "top"
    SIDE = "side"
    FRONT = "front"
    ISO = "iso"


def project(view: View, x: int, y: int, z: int) -> tuple[float, float]:
    """Screen point for a voxel corner. +X increases the screen x on top and front.

    Image y grows downward, so a larger world Y or Z (when it should read as
    up) becomes a smaller screen y. One unit is one voxel (0.25 m).
    """
    match view:
        case View.TOP:
            return (float(x), float(-z))
        case View.SIDE:
            return (float(z), float(-y))
        case View.FRONT:
            return (float(x), float(-y))
        case View.ISO:
            return (float(x - z), float(-y) + (x + z) * 0.5)
        case _ as unreachable:
            assert_never(unreachable)


def render_views(model: Vehicle, directory: Path) -> dict[str, Path]:
    """Write ``top.png``, ``side.png``, ``front.png``, and ``iso.png``.

    ``directory`` is created if needed. Returns the four paths. An empty
    vehicle is a small white image. Raises ``OSError`` if the directory cannot
    be written.
    """
    directory.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}
    for view in View:
        path = directory / f"{view.value}.png"
        path.write_bytes(render_png(model, view))
        written[view.value] = path
    return written


def render_png(model: Vehicle, view: View) -> bytes:
    """One PNG. ``view`` selects the camera. The image is at most 800 px on a side."""
    boxes = _boxes(model, view)
    if not boxes:
        return _encode(16, 16, bytes(_WHITE) * (16 * 16))
    min_x = min(box[0] for box in boxes)
    min_y = min(box[1] for box in boxes)
    max_x = max(box[2] for box in boxes)
    max_y = max(box[3] for box in boxes)
    span_x = max(max_x - min_x, 1e-6)
    span_y = max(max_y - min_y, 1e-6)
    scale = (_MAX_EDGE - 2 * _MARGIN) / max(span_x, span_y)
    width = max(1, min(_MAX_EDGE, int(span_x * scale) + 2 * _MARGIN + 1))
    height = max(1, min(_MAX_EDGE, int(span_y * scale) + 2 * _MARGIN + 1))
    pixels = bytearray([255]) * (width * height * 3)
    for left, top, right, bottom, colour in boxes:
        x0 = _MARGIN + int((left - min_x) * scale)
        y0 = _MARGIN + int((top - min_y) * scale)
        x1 = max(x0 + 1, _MARGIN + int((right - min_x) * scale))
        y1 = max(y0 + 1, _MARGIN + int((bottom - min_y) * scale))
        _fill(pixels, width, height, x0, y0, x1, y1, colour)
    return _encode(width, height, bytes(pixels))


def _boxes(
    model: Vehicle, view: View
) -> list[tuple[float, float, float, float, tuple[int, int, int]]]:
    found: list[tuple[float, float, float, float, tuple[int, int, int], float]] = []
    for _body, _index, component in model.all_components():
        token = CATALOG.get(component.definition_id)
        if token is None:
            continue
        colour = _colour(component.paint.surfaces)
        for local in token.definition.physical_positions():
            voxel = world_voxel(
                component.origin,
                assumed_rotation(component),
                component.mirror,
                local,
            )
            corners = (
                project(view, voxel[0], voxel[1], voxel[2]),
                project(view, voxel[0] + 1, voxel[1] + 1, voxel[2] + 1),
            )
            xs = [corner[0] for corner in corners]
            ys = [corner[1] for corner in corners]
            found.append((min(xs), min(ys), max(xs), max(ys), colour, _depth(view, voxel)))
    found.sort(key=lambda item: item[5])
    drawn: list[tuple[float, float, float, float, tuple[int, int, int]]] = []
    for left, top, right, bottom, colour, _depth_value in found:
        drawn.append((left, top, right, bottom, colour))
    return drawn


def _depth(view: View, voxel: tuple[int, int, int]) -> float:
    """Smaller values are farther from the camera and are drawn first."""
    match view:
        case View.TOP:
            return float(voxel[1])
        case View.SIDE:
            return float(voxel[0])
        case View.FRONT:
            return float(-voxel[2])
        case View.ISO:
            return float(voxel[0] + voxel[1] + voxel[2])
        case _ as unreachable:
            assert_never(unreachable)


def _colour(surfaces: tuple[str | None, ...]) -> tuple[int, int, int]:
    for surface in surfaces:
        if surface is None or len(surface) != 6:
            continue
        try:
            return (int(surface[0:2], 16), int(surface[2:4], 16), int(surface[4:6], 16))
        except ValueError:
            continue
    return _FALLBACK


def _fill(
    pixels: bytearray,
    width: int,
    height: int,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    colour: tuple[int, int, int],
) -> None:
    left = max(0, min(width, x0))
    right = max(0, min(width, x1))
    top = max(0, min(height, y0))
    bottom = max(0, min(height, y1))
    for y in range(top, bottom):
        start = (y * width + left) * 3
        for _x in range(left, right):
            pixels[start] = colour[0]
            pixels[start + 1] = colour[1]
            pixels[start + 2] = colour[2]
            start += 3


def _encode(width: int, height: int, rgb: bytes) -> bytes:
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw.extend(rgb[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    compressed = zlib.compress(bytes(raw), 9)
    body = _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", compressed) + _chunk(b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + body


def _chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)
