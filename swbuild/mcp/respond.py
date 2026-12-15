"""Tool results shared by run_build and the edit tools."""

from __future__ import annotations

import json

from mcp.server.mcpserver.utilities.types import Image
from mcp.types import CallToolResult, TextContent

from swbuild.core.model import Vehicle
from swbuild.feedback.render import View, render_png
from swbuild.feedback.stats import stats
from swbuild.validate.report import Diagnostic, Severity


def tool_result(
    diagnostics: list[Diagnostic],
    model: Vehicle | None,
    *,
    draft: str | None = None,
    exports: list[dict[str, str]] | None = None,
    views: tuple[View, ...] | None = None,
    extra: dict[str, object] | None = None,
) -> CallToolResult:
    """Diagnostics, stats, and optional PNGs.

    ``views`` defaults to all four cameras. Pass an empty tuple for no image.
    Stats use voxels (0.25 m). ``submerged_voxel_estimate`` is a count.
    """
    export_rows = [] if exports is None else exports
    chosen = tuple(View) if views is None else views
    measured: dict[str, object] | None = None
    images: list[Image] = []
    if model is not None:
        summary = stats(model)
        measured = {
            "part_count": summary.part_count,
            "mass": summary.mass,
            "centre_of_mass": list(summary.centre_of_mass),
            "bounds_min": list(summary.bounds_min),
            "bounds_max": list(summary.bounds_max),
            "submerged_voxel_estimate": summary.submerged_voxel_estimate,
        }
        for view in chosen:
            images.append(Image(data=render_png(model, view), format="png"))
    payload: dict[str, object] = {
        "diagnostics": [
            {
                "severity": item.severity.value,
                "code": item.code,
                "message": item.message,
                "file": item.file,
                "line": item.line,
                "column": item.column,
            }
            for item in diagnostics
        ],
        "stats": measured,
        "draft": draft,
        "exports": export_rows,
    }
    if extra:
        payload.update(extra)
    failed = any(item.severity is Severity.ERROR for item in diagnostics) or any(
        "error" in item for item in export_rows
    )
    content = [TextContent(type="text", text=json.dumps(payload, indent=2))]
    content.extend(image.to_image_content() for image in images)
    return CallToolResult(content=content, structured_content=payload, is_error=failed)
