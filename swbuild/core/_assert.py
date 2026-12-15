# pyright: strict

"""Exhaustive-match helper for unions."""

from typing import Never


def assert_never(value: Never) -> Never:
    """Fail if a match over a union gained a variant that nobody handles."""
    raise AssertionError(f"unhandled value: {value!r}")
