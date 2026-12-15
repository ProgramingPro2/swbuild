"""MCP server. ``run_build`` executes model-written Python in the sandbox.

The process holds one session: the script, the model, and the draft name.
A reconnect starts empty unless ``run_build`` is given ``draft``. Leaving the
stdio process running keeps the session.
"""

from __future__ import annotations

import inspect
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult

from swbuild.api.export import ExportError, export_vehicle
from swbuild.api.parts import CATALOG
from swbuild.api.project import project_root, single_segment, write_draft
from swbuild.api.vehicle import Vehicle
from swbuild.core.save import to_xml
from swbuild.mcp.replay import replay_script
from swbuild.mcp.respond import tool_result
from swbuild.mcp.session import Session
from swbuild.mcp.tools import register_edit_tools
from swbuild.runner.sandbox import RunResult, run
from swbuild.validate.report import Diagnostic, Severity

_ROOT = Path(__file__).resolve().parents[2]
_EXAMPLES = _ROOT / "examples"
_GUIDES = Path(__file__).resolve().parents[1] / "guides"
_PART_PAGES = _ROOT / ".local" / "parts"
_GUIDE_NAMES = frozenset({"build", "drive", "hull"})


def build_server() -> MCPServer:
    """A server with ``run_build`` and the ``swbuild://`` resources.

    Drafts go to ``SWBUILD_PROJECT`` or ``./swbuild-project``. Export uses
    ``SWBUILD_VEHICLES`` and refuses to overwrite.
    """
    session = Session()
    server = MCPServer("swbuild", instructions=_instructions())

    @server.tool(description=_tool_description())
    def run_build(code: str, draft: str | None = None) -> CallToolResult:
        """Run ``code`` in the sandbox. ``draft`` names the project draft.

        Returns diagnostics, stats, and four PNGs. On a finished script, the
        session script becomes ``code``. ``save(export=True)`` in the script
        copies into the vehicles folder only when that filename is absent.
        Units in the stats are voxels (0.25 m). A timeout or an import outside
        the allowlist is an error diagnostic.
        """
        if draft is not None and not single_segment(draft):
            return tool_result(
                [
                    Diagnostic(
                        Severity.ERROR,
                        "export",
                        f"draft name {draft!r} must be a single path segment",
                        "session.py",
                        1,
                    )
                ],
                None,
                draft=draft,
                views=(),
            )
        root = project_root()
        outcome = run(code, "session.py", timeout_s=10, project=root)
        if draft is not None and outcome.model is not None:
            latest = root / "drafts" / draft / "latest"
            if not latest.is_file():
                write_draft(root, draft, to_xml(outcome.model), script=code)
        exports = _perform_exports(root, outcome)
        if outcome.model is not None:
            try:
                replayed = replay_script(code)
            except Exception as exc:
                outcome.diagnostics.append(
                    Diagnostic(
                        Severity.ERROR,
                        "replay",
                        f"{type(exc).__name__}: {exc}",
                        "session.py",
                        1,
                    )
                )
            else:
                if replayed is None:
                    outcome.diagnostics.append(
                        Diagnostic(
                            Severity.ERROR,
                            "replay",
                            "replay did not build a vehicle",
                            "session.py",
                            1,
                        )
                    )
                else:
                    session.script = code
                    session.draft = draft
                    session.vehicle = replayed
        return tool_result(
            outcome.diagnostics,
            outcome.model,
            draft=draft,
            exports=exports,
        )

    register_edit_tools(server, session)

    @server.resource("swbuild://docs/api", mime_type="text/plain")
    def docs_api() -> str:
        """Docstrings for the public builder. Positions are voxels (0.25 m)."""
        return _api_text()

    @server.resource("swbuild://catalog/index", mime_type="text/plain")
    def catalog_index() -> str:
        """One catalog line per part: id, title, and definition mass."""
        lines = [
            f"{part_id}\t{token.title}\tmass={token.mass:g}"
            for part_id, token in sorted(CATALOG.items())
        ]
        return "\n".join(lines) + "\n"

    @server.resource("swbuild://catalog/part/{part_id}", mime_type="text/plain")
    def catalog_part(part_id: str) -> str:
        """Mass, voxels, ports, and description for one definition id."""
        token = CATALOG.get(part_id)
        if token is None:
            raise ValueError(f"unknown part {part_id!r}")
        part = token.definition
        ports = [
            (
                f"{port.attr} {port.direction.value} {port.type.name.lower()} "
                f"at {port.position}"
            )
            for port in part.ports
        ]
        port_text = "\n".join(ports) if ports else "(none)"
        return (
            f"{part.id} {part.title}\n"
            f"mass {part.mass:g}\n"
            f"voxels {part.physical_positions()}\n"
            f"ports\n{port_text}\n"
            f"{part.description}\n"
        )

    @server.resource("swbuild://guides/{name}", mime_type="text/markdown")
    def guide(name: str) -> str:
        """Grid, drive, and hull notes. ``name`` is ``build``, ``drive``, or ``hull``."""
        if name not in _GUIDE_NAMES:
            raise ValueError(f"unknown guide {name!r}")
        return (_GUIDES / f"{name}.md").read_text(encoding="utf-8")

    @server.resource("swbuild://parts/{part_id}", mime_type="text/markdown")
    def part_page(part_id: str) -> str:
        """A generated definition page from ``.local/parts``, when that file exists."""
        if not single_segment(part_id):
            raise ValueError(f"part id {part_id!r} must be a single path segment")
        path = (_PART_PAGES / f"{part_id}.md").resolve()
        root = _PART_PAGES.resolve()
        if not path.is_relative_to(root):
            raise ValueError(f"part id {part_id!r} must be a single path segment")
        if not path.is_file():
            return (
                f"No generated page for {part_id}.\n"
                "Set SWBUILD_ROM and run: uv run python -m swbuild.catalog.parts_lib\n"
                "Pages are written to .local/parts/ and are not in git.\n"
            )
        return path.read_text(encoding="utf-8")

    @server.resource("swbuild://examples/{name}", mime_type="text/x-python")
    def example(name: str) -> str:
        """An example script. ``name`` is ``skiff``, ``electric_skiff``, ``hull``, or ``buggy``."""
        if not single_segment(name):
            raise ValueError(f"example name {name!r} must be a single path segment")
        path = _EXAMPLES / f"{name}.py"
        if not path.is_file():
            raise ValueError(f"unknown example {name!r}")
        return path.read_text(encoding="utf-8")

    @server.resource("swbuild://session/script", mime_type="text/x-python")
    def session_script() -> str:
        """The Python the current session last built. Empty until ``run_build``."""
        return session.script

    return server


def main() -> None:
    """Serve stdio until the client disconnects. The session lives in this process."""
    build_server().run(transport="stdio")


def _instructions() -> str:
    return (
        "Design a Stormworks vehicle in Python with swbuild. "
        "Positions are voxels (0.25 m). Call run_build with a script. "
        "Read swbuild://docs/api, swbuild://guides/build, swbuild://guides/drive, "
        "swbuild://guides/hull, and swbuild://examples/skiff before writing. "
        "swbuild://parts/{id} is the generated definition page. "
        "run_build executes the script."
    )


def _tool_description() -> str:
    return (
        "Run a Python vehicle script in a sandbox. Returns diagnostics, stats, "
        "and top/side/front/iso PNGs. save() writes a project draft. "
        "save(export=True) copies to the vehicles folder only if that file "
        "does not already exist."
    )


def _perform_exports(root: Path, outcome: RunResult) -> list[dict[str, str]]:
    reports: list[dict[str, str]] = []
    for name in outcome.exports:
        draft = _latest_xml(root, name)
        if draft is None:
            reports.append({"name": name, "error": f"no draft named {name} to export"})
            continue
        try:
            path = export_vehicle(draft.read_text(encoding="utf-8"), name)
        except ExportError as exc:
            reports.append({"name": name, "error": str(exc)})
            continue
        copy = root / "exports" / path.name
        copy.parent.mkdir(parents=True, exist_ok=True)
        if not copy.exists():
            copy.write_text(draft.read_text(encoding="utf-8"), encoding="utf-8")
        reports.append({"name": name, "path": str(path)})
    return reports


def _latest_xml(root: Path, name: str) -> Path | None:
    if not single_segment(name):
        return None
    folder = root / "drafts" / name
    latest = folder / "latest"
    if not latest.is_file():
        return None
    revision = latest.read_text(encoding="utf-8").strip()
    path = folder / f"{revision}.xml"
    if path.is_file():
        return path
    return None


def _api_text() -> str:
    lines = [
        "Positions are integer voxels. One voxel is 0.25 m.",
        "NORTH is +Z and UP is +Y. facing=NORTH is NORTH_UP. facing=UP is UP_NORTH.",
        "save writes a project draft. export=True never overwrites a vehicles file.",
        "",
        inspect.getdoc(Vehicle) or "",
    ]
    for name, member in inspect.getmembers(Vehicle, inspect.isfunction):
        if name.startswith("_"):
            continue
        lines.append(f"\n## Vehicle.{name}\n")
        lines.append(inspect.getdoc(member) or "")
    return "\n".join(lines) + "\n"
