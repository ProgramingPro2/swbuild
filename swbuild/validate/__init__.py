"""Validators for a built or loaded vehicle."""

from swbuild.validate.checks import COMPONENT_ERROR_AT, COMPONENT_WARN_AT, check
from swbuild.validate.report import Diagnostic, Severity

__all__ = [
    "COMPONENT_ERROR_AT",
    "COMPONENT_WARN_AT",
    "Diagnostic",
    "Severity",
    "check",
]
