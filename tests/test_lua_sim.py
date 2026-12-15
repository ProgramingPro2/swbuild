"""Run Lua through the Pony IDE emulator in an external checkout.

The checkout is SWBUILD_LUA_EDITOR. This file does not vendor that project.
A passing tick is the emulator's onTick/onDraw, not Stormworks itself.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from swbuild.core.xmlio import Element, parse

pytestmark = pytest.mark.lua

HOST = Path(__file__).resolve().parents[1] / "tools" / "pony_lua_host.js"

_DOUBLE = """
function onTick()
    output.setNumber(1, input.getNumber(1) * 2)
    output.setBool(1, input.getBool(1))
end
"""

_SCREEN = """
function onTick()
    screen.drawLine(0, 0, 1, 1)
end
"""

_WIDTH = """
w = 0
function onTick()
    output.setNumber(1, w)
end
function onDraw()
    w = screen.getWidth()
end
"""


def _editor() -> Path:
    raw = os.environ.get("SWBUILD_LUA_EDITOR")
    if not raw:
        pytest.skip("SWBUILD_LUA_EDITOR is not set")
    path = Path(raw)
    bundle = path / "scripts" / "lib" / "fengari_web.js"
    if not bundle.is_file():
        pytest.skip("SWBUILD_LUA_EDITOR has no scripts/lib/fengari_web.js")
    return path


def _run(
    editor: Path,
    script: Path,
    ticks: int = 1,
    numbers: dict[int, float] | None = None,
    bools: dict[int, bool] | None = None,
) -> dict[str, object]:
    command = [
        "node",
        str(HOST),
        "--editor",
        str(editor),
        "--script",
        str(script),
        "--ticks",
        str(ticks),
    ]
    for channel, value in (numbers or {}).items():
        command.extend(["--number", f"{channel}={value}"])
    for channel, value in (bools or {}).items():
        command.extend(["--bool", f"{channel}={'true' if value else 'false'}"])
    completed = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr[-400:]
    payload = json.loads(completed.stdout)
    assert isinstance(payload, dict)
    return payload


def _write(tmp_path: Path, name: str, source: str) -> Path:
    path = tmp_path / name
    path.write_text(source, encoding="utf-8")
    return path


def test_on_tick_doubles_the_number_input(tmp_path: Path) -> None:
    editor = _editor()
    result = _run(
        editor,
        _write(tmp_path, "double.lua", _DOUBLE),
        numbers={1: 3},
        bools={1: True},
    )
    assert result["ok"] is True
    output = result["output"]
    assert isinstance(output, dict)
    assert output["number"]["1"] == 6
    assert output["bool"]["1"] is True


def test_screen_draw_is_rejected_outside_on_draw(tmp_path: Path) -> None:
    editor = _editor()
    result = _run(editor, _write(tmp_path, "screen.lua", _SCREEN))
    assert result["ok"] is False
    error = result["error"]
    assert isinstance(error, str)
    assert "screen can only be called from within onDraw()" in error


def test_on_draw_reads_the_emulator_screen_width(tmp_path: Path) -> None:
    editor = _editor()
    result = _run(editor, _write(tmp_path, "width.lua", _WIDTH), ticks=2)
    assert result["ok"] is True
    output = result["output"]
    assert isinstance(output, dict)
    assert output["number"]["1"] == 32


def _collect_scripts(element: Element, into: list[str]) -> None:
    value = element.attr("script")
    if value and "function onTick" in value:
        into.append(value)
    for child in element.elements():
        _collect_scripts(child, into)


def _backup_scripts(tmp_path: Path) -> list[Path]:
    samples = os.environ.get("SWBUILD_LUA_SAMPLES")
    if samples:
        return sorted(Path(samples).glob("*.lua"))[:2]
    rom = os.environ.get("SWBUILD_ROM")
    if not rom:
        return []
    folder = Path(rom) / "microprocessors"
    if not folder.is_dir():
        return []
    found: list[str] = []
    for path in sorted(folder.glob("*.xml")):
        document = parse(path.read_text(encoding="utf-8"))
        _collect_scripts(document.root, found)
    found.sort(key=len)
    written: list[Path] = []
    for index, source in enumerate(found[:2]):
        path = tmp_path / f"backup{index}.lua"
        path.write_text(source, encoding="utf-8")
        written.append(path)
    return written


def test_backup_microcontroller_scripts_tick(tmp_path: Path) -> None:
    editor = _editor()
    scripts = _backup_scripts(tmp_path)
    if not scripts:
        pytest.skip("no SWBUILD_LUA_SAMPLES and no backup microprocessors")
    for script in scripts:
        result = _run(editor, script)
        assert result["ticks"] == 1
        assert isinstance(result["ok"], bool)
        assert result["error"] is None or isinstance(result["error"], str)
