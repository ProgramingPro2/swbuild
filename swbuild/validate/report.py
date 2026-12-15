# pyright: strict

"""Line-numbered diagnostics. A finding names the script line that placed the part."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Severity(Enum):
    """``ERROR`` fails a check. ``WARNING`` is reported and does not fail it."""

    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class Diagnostic:
    """One validator or runner finding.

    ``line`` is the script line when the part was placed by the API. ``column``
    is 0 until a caller records a column. Positions mentioned in ``message``
    are voxels (0.25 m).
    """

    severity: Severity
    code: str
    message: str
    file: str
    line: int
    column: int = 0

    def format(self) -> str:
        """``file:line: severity: code: message`` for the CLI."""
        where = f"{self.file}:{self.line}" if self.file else f"line {self.line}"
        return f"{where}: {self.severity.value}: {self.code}: {self.message}"
