"""Stats and PNG smoke tests. Colours are not snapshotted."""

from __future__ import annotations

import struct
import zlib
from collections.abc import Callable
from pathlib import Path

from examples.hull import build as build_hull

from swbuild import Vehicle, parts
from swbuild.feedback.render import View, project, render_png, render_views
from swbuild.feedback.stats import stats


def test_stats_mass_centre_and_submerged_estimate() -> None:
    vehicle = Vehicle("mass")
    vehicle.place(parts.Block, at=(0, 0, 0))
    measured = stats(vehicle.model)
    assert measured.part_count == 1
    assert measured.mass == 10
    assert measured.centre_of_mass == (0.5, 0.5, 0.5)
    assert measured.bounds_min == (0, 0, 0)
    assert measured.bounds_max == (0, 0, 0)
    assert measured.submerged_voxel_estimate == 0
    vehicle.place(parts.Block, at=(0, -2, 0))
    both = stats(vehicle.model)
    assert both.mass == 20
    assert both.centre_of_mass == (0.5, -0.5, 0.5)
    assert both.submerged_voxel_estimate == 1
    assert both.bounds_min == (0, -2, 0)


def test_top_view_does_not_flip_x() -> None:
    origin = project(View.TOP, 0, 0, 0)
    east = project(View.TOP, 3, 0, 0)
    assert east[0] > origin[0]
    vehicle = Vehicle("hand")
    vehicle.place(parts.Block, at=(0, 0, 0))
    painted = vehicle.place(parts.Block, at=(4, 0, 0))
    vehicle.paint(painted, "FF0000")
    width, _height, rows = _decode(render_png(vehicle.model, View.TOP))
    grey_x = _columns(rows, width, lambda pixel: pixel != (255, 255, 255) and pixel[0] < 250)
    red_x = _columns(rows, width, lambda pixel: pixel[0] > 200 and pixel[1] < 40)
    assert grey_x and red_x
    assert sum(red_x) / len(red_x) > sum(grey_x) / len(grey_x)


def test_hull_renders_four_views(tmp_path: Path) -> None:
    written = render_views(build_hull().model, tmp_path)
    assert set(written) == {"top", "side", "front", "iso"}
    for path in written.values():
        blob = path.read_bytes()
        assert blob.startswith(b"\x89PNG\r\n\x1a\n")
        assert 200 < len(blob) < 800_000
        width, height, rows = _decode(blob)
        assert 1 <= width <= 800
        assert 1 <= height <= 800
        assert any(pixel != (255, 255, 255) for row in rows for pixel in row)


def _decode(blob: bytes) -> tuple[int, int, list[list[tuple[int, int, int]]]]:
    assert blob.startswith(b"\x89PNG\r\n\x1a\n")
    pos = 8
    width = height = 0
    data = b""
    while pos < len(blob):
        length = struct.unpack(">I", blob[pos : pos + 4])[0]
        tag = blob[pos + 4 : pos + 8]
        chunk = blob[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if tag == b"IHDR":
            width, height = struct.unpack(">II", chunk[:8])
        elif tag == b"IDAT":
            data += chunk
        elif tag == b"IEND":
            break
    raw = zlib.decompress(data)
    rows: list[list[tuple[int, int, int]]] = []
    stride = width * 3
    cursor = 0
    for _y in range(height):
        cursor += 1
        row = raw[cursor : cursor + stride]
        cursor += stride
        pixels = [tuple(row[index : index + 3]) for index in range(0, stride, 3)]
        rows.append([(item[0], item[1], item[2]) for item in pixels])
    return width, height, rows


def _columns(
    rows: list[list[tuple[int, int, int]]],
    width: int,
    match: Callable[[tuple[int, int, int]], bool],
) -> list[int]:
    found: list[int] = []
    for row in rows:
        for x in range(width):
            if match(row[x]):
                found.append(x)
    return found
