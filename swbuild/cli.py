"""Command line. ``swbuild check script.py`` runs the sandbox and prints findings."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from swbuild.feedback.stats import stats
from swbuild.runner.sandbox import run
from swbuild.validate.report import Severity


def main(argv: list[str] | None = None) -> int:
    """Parse ``argv`` and return a process status. 0 means no errors.

    Warnings do not fail the process. A script error, a validator error, or a
    timeout returns 1. ``check`` is the only command. Positions in the stats
    line are voxels (0.25 m). ``submerged_voxel_estimate`` is a count, not a
    force.
    """
    parser = argparse.ArgumentParser(prog="swbuild")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="run a script in the sandbox and validate it")
    check.add_argument("script", help="Python file that builds a vehicle")
    check.add_argument("--timeout", type=float, default=5, help="wall-clock seconds (max 30)")
    args = parser.parse_args(argv)
    if args.command != "check":
        return 2
    path = Path(args.script)
    source = path.read_text(encoding="utf-8")
    result = run(source, str(path.resolve()), timeout_s=float(args.timeout))
    for item in result.diagnostics:
        print(item.format())
    if result.model is not None:
        measured = stats(result.model)
        centre = measured.centre_of_mass
        print(
            f"parts {measured.part_count} mass {measured.mass:g} "
            f"centre {centre[0]:.2f},{centre[1]:.2f},{centre[2]:.2f} "
            f"submerged_voxel_estimate {measured.submerged_voxel_estimate}"
        )
    if any(item.severity is Severity.ERROR for item in result.diagnostics):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
