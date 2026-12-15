"""In-memory MCP client: skiff, diagnostics, images, and a refused export."""

from __future__ import annotations

import asyncio
from pathlib import Path

from mcp import Client
from swbuild.core.load import load_xml
from swbuild.mcp.server import build_server

ROOT = Path(__file__).resolve().parents[1]


def test_run_build_skiff_and_resources(tmp_path: Path, monkeypatch: object) -> None:
    asyncio.run(_skiff(tmp_path, monkeypatch))


def test_export_leaves_taken_xml_unchanged(tmp_path: Path, monkeypatch: object) -> None:
    asyncio.run(_export(tmp_path, monkeypatch))


def test_export_without_vehicles_dir_is_an_error(tmp_path: Path, monkeypatch: object) -> None:
    asyncio.run(_unset(tmp_path, monkeypatch))


def test_import_then_place_appends_and_rolls_back(tmp_path: Path, monkeypatch: object) -> None:
    asyncio.run(_edit(tmp_path, monkeypatch))


def test_import_keeps_paint_and_omitted_r(tmp_path: Path, monkeypatch: object) -> None:
    asyncio.run(_keep(tmp_path, monkeypatch))


def test_replay_failure_keeps_the_session(tmp_path: Path, monkeypatch: object) -> None:
    asyncio.run(_replay_failure(tmp_path, monkeypatch))


def test_failed_edit_keeps_a_pristine_import(tmp_path: Path, monkeypatch: object) -> None:
    asyncio.run(_pristine(tmp_path, monkeypatch))


async def _skiff(tmp_path: Path, monkeypatch: object) -> None:
    _env(monkeypatch, "SWBUILD_PROJECT", str(tmp_path / "project"))
    _env(monkeypatch, "SWBUILD_VEHICLES", str(tmp_path / "vehicles"))
    code = (ROOT / "examples" / "skiff.py").read_text(encoding="utf-8")
    async with Client(build_server()) as client:
        tools = await client.list_tools()
        names = [tool.name for tool in tools.tools]
        assert "run_build" in names
        result = await client.call_tool("run_build", {"code": code, "draft": "skiff"})
        payload = result.structured_content
        assert isinstance(payload, dict)
        diagnostics = payload["diagnostics"]
        assert isinstance(diagnostics, list)
        assert diagnostics
        assert all("line" in item and "code" in item for item in diagnostics)
        images = [block for block in result.content if block.type == "image"]
        assert len(images) == 4
        assert all(block.mime_type == "image/png" for block in images)
        script = await client.read_resource("swbuild://session/script")
        assert "PilotSeat" in script.contents[0].text
        index = await client.read_resource("swbuild://catalog/index")
        assert "01_block" in index.contents[0].text
        part = await client.read_resource("swbuild://catalog/part/seat")
        assert "axis_2" in part.contents[0].text
        drive = await client.read_resource("swbuild://guides/drive")
        assert "Axis 2" in drive.contents[0].text
        hull = await client.read_resource("swbuild://guides/hull")
        assert "02_wedge" in hull.contents[0].text
        missing = await client.read_resource("swbuild://parts/not_a_generated_part")
        assert "SWBUILD_ROM" in missing.contents[0].text
        search = next(tool for tool in tools.tools if tool.name == "search_parts")
        assert "swbuild://guides/build" in (search.description or "")
        found = await client.call_tool("search_parts", {"query": "seat", "limit": 5})
        listed = found.structured_content
        assert isinstance(listed, dict)
        guides = listed["guides"]
        assert "swbuild://guides/drive" in guides
        example = await client.read_resource("swbuild://examples/skiff")
        assert "mirror" in example.contents[0].text
        docs = await client.read_resource("swbuild://docs/api")
        assert "0.25 m" in docs.contents[0].text
    folder = tmp_path / "project" / "drafts" / "skiff"
    assert (folder / "1.xml").is_file()
    assert (folder / "latest").read_text(encoding="utf-8") == "1\n"


async def _export(tmp_path: Path, monkeypatch: object) -> None:
    vehicles = tmp_path / "vehicles"
    vehicles.mkdir()
    taken = vehicles / "taken.xml"
    original = b"<vehicle>original</vehicle>\n"
    taken.write_bytes(original)
    _env(monkeypatch, "SWBUILD_PROJECT", str(tmp_path / "project"))
    _env(monkeypatch, "SWBUILD_VEHICLES", str(vehicles))
    code = (
        "from swbuild import Vehicle, parts\n"
        'v = Vehicle("fresh")\n'
        "v.place(parts.Block, at=(2, 0, 0))\n"
        'v.save("taken", export=True)\n'
        'v.save("fresh", export=True)\n'
    )
    async with Client(build_server()) as client:
        result = await client.call_tool("run_build", {"code": code})
    assert taken.read_bytes() == original
    fresh = vehicles / "fresh.xml"
    assert fresh.is_file()
    assert fresh.read_text(encoding="utf-8").startswith("<?xml")
    payload = result.structured_content
    assert isinstance(payload, dict)
    exports = payload["exports"]
    assert isinstance(exports, list)
    taken_row = next(item for item in exports if item["name"] == "taken")
    assert "will not be overwritten" in taken_row["error"]
    assert any(item["name"] == "fresh" and "path" in item for item in exports)


async def _unset(tmp_path: Path, monkeypatch: object) -> None:
    _env(monkeypatch, "SWBUILD_PROJECT", str(tmp_path / "project"))
    _env(monkeypatch, "SWBUILD_VEHICLES", None)
    code = (
        "from swbuild import Vehicle, parts\n"
        'v = Vehicle("lone")\n'
        "v.place(parts.Block)\n"
        'v.save("lone", export=True)\n'
    )
    async with Client(build_server()) as client:
        result = await client.call_tool("run_build", {"code": code})
    payload = result.structured_content
    assert isinstance(payload, dict)
    exports = payload["exports"]
    assert isinstance(exports, list)
    assert "SWBUILD_VEHICLES" in exports[0]["error"]


async def _edit(tmp_path: Path, monkeypatch: object) -> None:
    _env(monkeypatch, "SWBUILD_PROJECT", str(tmp_path / "project"))
    fixture = ROOT / "tests" / "fixtures" / "one_block.xml"
    original = fixture.read_bytes()
    async with Client(build_server()) as client:
        imported = await client.call_tool("import_vehicle", {"name": str(fixture)})
        assert imported.is_error is False
        placed = await client.call_tool(
            "place_part",
            {"part_id": "01_block", "x": 3, "y": 0, "z": 0},
        )
        assert placed.is_error is False
        script = await client.read_resource("swbuild://session/script")
        text = script.contents[0].text
        assert "v.place" in text
        assert "at=(3, 0, 0)" in text
        overlap = await client.call_tool(
            "place_part",
            {"part_id": "01_block", "x": 0, "y": 0, "z": 0},
        )
        assert overlap.is_error is True
        after = (await client.read_resource("swbuild://session/script")).contents[0].text
        assert after == text
        found = await client.call_tool("search_parts", {"query": "wedge", "limit": 1, "offset": 0})
        payload = found.structured_content
        assert isinstance(payload, dict)
        assert payload["total"] == 1
        page = payload["parts"]
        assert isinstance(page, list)
        assert page[0]["id"] == "02_wedge"
    assert fixture.read_bytes() == original


async def _keep(tmp_path: Path, monkeypatch: object) -> None:
    project = tmp_path / "project"
    _env(monkeypatch, "SWBUILD_PROJECT", str(project))
    fixture = tmp_path / "painted.xml"
    fixture.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<vehicle data_version="3" bodies_id="1">
  <authors/>
  <bodies>
    <body unique_id="1">
      <components>
        <c d="wheel_advanced_5">
          <o sc="4,C2C3C7,C2C3C7,C2C3C7,C2C3C7"><vp x="2"/><mystery keep="1"/></o>
        </c>
        <c><o sc="6,FF0000,00FF00,FF0000,FF0000,FF0000,FF0000"><vp/></o></c>
      </components>
    </body>
  </bodies>
  <logic_node_links/>
</vehicle>
""",
        encoding="utf-8",
    )
    original = fixture.read_bytes()
    async with Client(build_server()) as client:
        imported = await client.call_tool("import_vehicle", {"name": str(fixture)})
        assert imported.is_error is False
        script = (await client.read_resource("swbuild://session/script")).contents[0].text
        assert "rotation=DEFAULT" in script
        assert "FF0000" in script
        placed = await client.call_tool(
            "place_part",
            {"part_id": "01_block", "x": 4, "y": 0, "z": 0},
        )
        assert placed.is_error is False
        after = (await client.read_resource("swbuild://session/script")).contents[0].text
        assert "at=(4, 0, 0)" in after
        assert script in after or "rotation=DEFAULT" in after
    assert fixture.read_bytes() == original
    latest = (project / "drafts" / "painted" / "latest").read_text(encoding="utf-8").strip()
    saved = load_xml((project / "drafts" / "painted" / f"{latest}.xml").read_text(encoding="utf-8"))
    by_id = {}
    for _body, _index, component in saved.all_components():
        by_id.setdefault(component.definition_id, []).append(component)
    wheel = by_id["wheel_advanced_5"][0]
    assert wheel.rotation_explicit is False
    painted = next(item for item in by_id["01_block"] if item.origin == (0, 0, 0))
    assert painted.paint.surfaces[0] == "FF0000"
    assert painted.paint.surfaces[1] == "00FF00"
    assert any(item.origin == (4, 0, 0) for item in by_id["01_block"])
    assert any(
        prop.element is not None and prop.element.tag == "mystery" for prop in wheel.props
    )


async def _pristine(tmp_path: Path, monkeypatch: object) -> None:
    project = tmp_path / "project"
    vehicles = tmp_path / "vehicles"
    vehicles.mkdir()
    (vehicles / "one_block.xml").write_text("<vehicle>taken</vehicle>\n", encoding="utf-8")
    _env(monkeypatch, "SWBUILD_PROJECT", str(project))
    _env(monkeypatch, "SWBUILD_VEHICLES", str(vehicles))
    fixture = ROOT / "tests" / "fixtures" / "one_block.xml"
    original = fixture.read_bytes()
    async with Client(build_server()) as client:
        imported = await client.call_tool("import_vehicle", {"name": str(fixture)})
        assert imported.is_error is False
        overlap = await client.call_tool(
            "place_part",
            {"part_id": "01_block", "x": 0, "y": 0, "z": 0},
        )
        assert overlap.is_error is True
        saved = await client.call_tool("save", {"name": "one_block", "export": False})
        assert saved.is_error is False
        refused = await client.call_tool("save", {"name": "one_block", "export": True})
        assert refused.is_error is True
    written = (project / "drafts" / "one_block" / "2.xml").read_bytes()
    assert written == original
    script = (project / "drafts" / "one_block" / "script.py").read_text(encoding="utf-8")
    assert "Vehicle" in script
    assert (vehicles / "one_block.xml").read_text(encoding="utf-8") == "<vehicle>taken</vehicle>\n"


async def _replay_failure(tmp_path: Path, monkeypatch: object) -> None:
    _env(monkeypatch, "SWBUILD_PROJECT", str(tmp_path / "project"))
    _env(monkeypatch, "SWBUILD_VEHICLES", str(tmp_path / "vehicles"))
    first = (
        "from swbuild import Vehicle, parts\n"
        'v = Vehicle("kept")\n'
        "v.place(parts.Block, at=(1, 0, 0))\n"
    )
    async with Client(build_server()) as client:
        built = await client.call_tool("run_build", {"code": first})
        assert built.is_error is False
        before = (await client.read_resource("swbuild://session/script")).contents[0].text
        assert "kept" in before

        def boom(_script: str) -> None:
            raise RuntimeError("replay failed")

        monkeypatch.setattr("swbuild.mcp.server.replay_script", boom)
        second = (
            "from swbuild import Vehicle, parts\n"
            'v = Vehicle("other")\n'
            "v.place(parts.Block, at=(2, 0, 0))\n"
        )
        failed = await client.call_tool("run_build", {"code": second})
        payload = failed.structured_content
        assert isinstance(payload, dict)
        diagnostics = payload["diagnostics"]
        assert isinstance(diagnostics, list)
        assert any(
            item["code"] == "replay" and "replay failed" in item["message"]
            for item in diagnostics
        )
        after = (await client.read_resource("swbuild://session/script")).contents[0].text
        assert after == before


def _env(monkeypatch: object, name: str, value: str | None) -> None:
    setter = monkeypatch.setenv
    deleter = monkeypatch.delenv
    if value is None:
        deleter(name, raising=False)
    else:
        setter(name, value)
