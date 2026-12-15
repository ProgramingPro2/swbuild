"""Edit tools. A successful edit appends Python. An error rolls the model back.

Positions are voxels (0.25 m). ``place_part`` and ``wire`` use the handle names
on the live vehicle (``block``, ``block_2``). The appended line uses ``v``,
which is the name the decompiler binds.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from swbuild.api.export import ExportError, export_vehicle, vehicles_dir
from swbuild.api.handles import PartHandle, PortEnd
from swbuild.api.parts import CATALOG
from swbuild.api.project import project_root, single_segment, write_draft
from swbuild.api.vehicle import Vehicle
from swbuild.core.load import LoadError, load_xml
from swbuild.core.model import rotation_name
from swbuild.core.orient import Orientation
from swbuild.core.save import to_xml
from swbuild.decompile.emit import decompile
from swbuild.feedback.render import View
from swbuild.mcp.respond import tool_result
from swbuild.mcp.session import Session
from swbuild.validate.checks import check
from swbuild.validate.report import Diagnostic, Severity

_EMPTY = 'from swbuild import Vehicle, parts\n\nv = Vehicle("session")\n'


def register_edit_tools(server: MCPServer, session: Session) -> None:
    """Add the no-code tools to ``server``. They share ``session`` with run_build."""

    @server.tool()
    def place_part(
        part_id: str,
        x: int = 0,
        y: int = 0,
        z: int = 0,
    ) -> CallToolResult:
        """Place ``part_id`` at ``x, y, z`` voxels (0.25 m).

        Appends a ``place`` call when the validator reports no error. An error
        removes the part again and leaves the session script unchanged.
        """
        token = CATALOG.get(part_id)
        if token is None:
            return _error(f"unknown part {part_id!r}")
        _ensure(session)

        def mutate(vehicle: Vehicle) -> str:
            handle = vehicle.place(token, at=(x, y, z))
            return f"{handle.name} = v.place(parts.{token.__name__}, at=({x}, {y}, {z}))"

        return _transaction(session, mutate)

    @server.tool()
    def remove_parts(
        x0: int | None = None,
        y0: int | None = None,
        z0: int | None = None,
        x1: int | None = None,
        y1: int | None = None,
        z1: int | None = None,
        names: list[str] | None = None,
    ) -> CallToolResult:
        """Remove handles in ``names`` or every origin inside the inclusive box.

        The box corners are voxels (0.25 m). An error restores the parts and
        does not append. Otherwise the session script gains ``remove`` calls.
        """
        if session.vehicle is None:
            return _error("no vehicle in the session")
        selected = list(names) if names else None
        boxed: tuple[tuple[int, int, int], tuple[int, int, int]] | None
        if selected is not None:
            boxed = None
        elif (
            x0 is not None
            and y0 is not None
            and z0 is not None
            and x1 is not None
            and y1 is not None
            and z1 is not None
        ):
            boxed = ((x0, y0, z0), (x1, y1, z1))
        else:
            return _error("remove_parts needs names or a box")

        def mutate(vehicle: Vehicle) -> str:
            if selected is not None:
                for name in selected:
                    vehicle.remove(_handle(vehicle, name))
                return "\n".join(f"v.remove({name})" for name in selected)
            if boxed is None:
                raise ValueError("remove_parts needs names or a box")
            start, end = boxed
            vehicle.remove_region(start, end)
            return f"v.remove_region({start}, {end})"

        return _transaction(session, mutate)

    @server.tool()
    def wire(src: str, dst: str) -> CallToolResult:
        """Link ``src`` to ``dst``. Each is ``handle.port``, for example ``pilot_seat.axis_2``.

        Direction and type are checked. A bad port does not append.
        """
        if session.vehicle is None:
            return _error("no vehicle in the session")

        def mutate(vehicle: Vehicle) -> str:
            vehicle.wire(_port(vehicle, src), _port(vehicle, dst))
            return f"v.wire({src}, {dst})"

        return _transaction(session, mutate)

    @server.tool()
    def inspect(name: str | None = None) -> CallToolResult:
        """Origins, rotations, ports, and links. ``name`` limits the result to one handle.

        No image. Coordinates are voxels (0.25 m).
        """
        vehicle = session.vehicle
        if vehicle is None:
            return _error("no vehicle in the session")
        handles = vehicle.handles()
        if name is not None:
            handles = [handle for handle in handles if handle.name == name]
        parts = []
        for handle in handles:
            component = handle.component
            rotation = component.rotation
            label = rotation.name if isinstance(rotation, Orientation) else rotation_name(rotation)
            parts.append(
                {
                    "name": handle.name,
                    "id": component.definition_id,
                    "origin": list(component.origin),
                    "rotation": label,
                    "rotation_explicit": component.rotation_explicit,
                    "mirror": component.mirror,
                    "ports": [port.attr for port in handle.part.definition.ports],
                }
            )
        links = [
            {
                "type": link.type.name.lower(),
                "a": list(link.a),
                "b": list(link.b),
            }
            for link in vehicle.model.links
        ]
        return tool_result(
            [],
            vehicle.model,
            draft=session.draft,
            views=(),
            extra={"parts": parts, "links": links},
        )

    @server.tool()
    def search_parts(query: str = "", limit: int = 10, offset: int = 0) -> CallToolResult:
        """Page through the catalog. ``query`` matches the id or the title.

        Read swbuild://guides/build, swbuild://guides/drive, and
        swbuild://guides/hull before placing a drive or a hull.
        swbuild://parts/{id} is the generated definition page when
        ``.local/parts`` has been built.

        ``limit`` and ``offset`` select the page. Mass is the definition mass.
        Size is the voxel span (0.25 m per voxel).
        """
        if limit < 1 or offset < 0:
            return _error("limit must be at least 1 and offset must be at least 0")
        needle = query.lower()
        matches = []
        for part_id, token in sorted(CATALOG.items()):
            if needle and needle not in part_id.lower() and needle not in token.title.lower():
                continue
            positions = token.definition.physical_positions()
            size = (
                max(item[0] for item in positions) - min(item[0] for item in positions) + 1,
                max(item[1] for item in positions) - min(item[1] for item in positions) + 1,
                max(item[2] for item in positions) - min(item[2] for item in positions) + 1,
            )
            matches.append(
                {
                    "id": part_id,
                    "title": token.title,
                    "mass": token.mass,
                    "size": list(size),
                    "ports": [port.attr for port in token.definition.ports],
                }
            )
        page = matches[offset : offset + limit]
        return tool_result(
            [],
            None,
            views=(),
            extra={
                "parts": page,
                "total": len(matches),
                "limit": limit,
                "offset": offset,
                "guides": [
                    "swbuild://guides/build",
                    "swbuild://guides/drive",
                    "swbuild://guides/hull",
                ],
                "part_page": "swbuild://parts/{id}",
            },
        )

    @server.tool()
    def save(name: str, export: bool = False) -> CallToolResult:
        """Write the next ``drafts/<name>/<revision>.xml`` and ``script.py``.

        ``export=True`` copies into the vehicles folder only when that file
        does not already exist. An existing vehicles file is left untouched.
        """
        vehicle = session.vehicle
        if vehicle is None:
            return _error("no vehicle in the session")
        if not single_segment(name):
            return _error(f"draft name {name!r} must be a single path segment")
        xml = to_xml(vehicle.model)
        try:
            write_draft(project_root(), name, xml, script=session.script)
        except ValueError as exc:
            return _error(str(exc))
        session.draft = name
        exports: list[dict[str, str]] = []
        if export:
            try:
                exported = export_vehicle(xml, name)
            except ExportError as exc:
                exports.append({"name": name, "error": str(exc)})
            else:
                exports.append({"name": name, "path": str(exported)})
        return tool_result([], vehicle.model, draft=name, views=(), exports=exports)

    @server.tool()
    def render(view: str = "top") -> CallToolResult:
        """One PNG. ``view`` is ``top``, ``side``, ``front``, or ``iso``.

        X is not flipped. The long edge is at most 800 pixels.
        """
        vehicle = session.vehicle
        if vehicle is None:
            return _error("no vehicle in the session")
        try:
            chosen = View(view)
        except ValueError:
            return _error("view must be top, side, front, or iso")
        return tool_result([], vehicle.model, draft=session.draft, views=(chosen,))

    @server.tool()
    def import_vehicle(name: str) -> CallToolResult:
        """Copy a vehicle XML into a new draft and decompile it.

        ``name`` is a file path or a file in ``SWBUILD_VEHICLES``. The source
        file is not modified. The session script becomes the decompiled Python.
        """
        try:
            path = _import_path(name)
            original = path.read_bytes()
            model = load_xml(original.decode("utf-8"))
        except (OSError, UnicodeDecodeError, LoadError, ValueError) as exc:
            return _error(str(exc))
        draft = path.stem if single_segment(path.stem) else "import"
        script = decompile(model, name=draft)
        write_draft(project_root(), draft, original.decode("utf-8"), script=script)
        if path.read_bytes() != original:
            return _error("import changed the source file")
        session.script = script
        session.draft = draft
        session.vehicle = Vehicle.adopt(draft, model)
        return tool_result(check(model), model, draft=draft, views=())


def _ensure(session: Session) -> Vehicle:
    if session.vehicle is None:
        session.vehicle = Vehicle("session")
        session.script = _EMPTY
    return session.vehicle


def _append(session: Session, line: str) -> None:
    if session.script and not session.script.endswith("\n"):
        session.script += "\n"
    session.script += line
    if not line.endswith("\n"):
        session.script += "\n"


def _transaction(session: Session, mutate: Callable[[Vehicle], str]) -> CallToolResult:
    """Apply ``mutate`` to a copy. Keep the previous vehicle when it fails."""
    original = session.vehicle
    if original is None:
        return _error("no vehicle in the session")
    trial = copy.deepcopy(original)
    try:
        statement = mutate(trial)
    except (TypeError, ValueError, AttributeError) as exc:
        return _error(str(exc))
    findings = check(trial.model)
    if _failed(findings):
        return tool_result(findings, original.model, draft=session.draft, views=())
    _append(session, statement)
    session.vehicle = trial
    _persist(session)
    return tool_result(findings, trial.model, draft=session.draft, views=())


def _persist(session: Session) -> None:
    vehicle = session.vehicle
    if vehicle is None:
        return
    name = session.draft or vehicle.name
    if not single_segment(name):
        return
    write_draft(project_root(), name, to_xml(vehicle.model), script=session.script)
    session.draft = name


def _failed(findings: list[Diagnostic]) -> bool:
    return any(item.severity is Severity.ERROR for item in findings)


def _error(message: str) -> CallToolResult:
    return tool_result(
        [Diagnostic(Severity.ERROR, "edit", message, "session.py", 1)],
        None,
        views=(),
    )


def _handle(vehicle: Vehicle, name: str) -> PartHandle:
    for handle in vehicle.handles():
        if handle.name == name:
            return handle
    raise ValueError(f"no handle named {name!r}")


def _port(vehicle: Vehicle, ref: str) -> PortEnd:
    if "." not in ref:
        raise ValueError(f"{ref!r} must be handle.port")
    name, attr = ref.split(".", 1)
    handle = _handle(vehicle, name)
    port = getattr(handle, attr)
    if not isinstance(port, PortEnd):
        raise ValueError(f"{ref!r} is not a port")
    return port


def _import_path(name: str) -> Path:
    candidate = Path(name)
    if candidate.is_file():
        return candidate
    if not single_segment(name):
        raise ValueError(f"import name {name!r} must be a file or a single path segment")
    folder = vehicles_dir()
    if folder is None:
        raise ValueError("SWBUILD_VEHICLES is not set and the path is not a file")
    path = folder / f"{name}.xml"
    if not path.is_file():
        raise ValueError(f"no vehicle file {path}")
    return path

