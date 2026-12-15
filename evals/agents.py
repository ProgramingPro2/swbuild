"""Agent backends. The fixture agent returns the reference script.

Live backends are stubs. They do not call a network model.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class FixtureAgent:
    """CI agent. ``complete`` ignores the prompt and returns the reference script."""

    def complete(self, prompt: str, reference: str) -> str:
        """Return ``reference``. ``prompt`` is unused. Tokens are not counted."""
        del prompt
        return reference


@dataclass
class LiveAgent:
    """A named live backend that is not connected.

    ``complete`` raises before any network call. ``name`` is ``anthropic`` or
    ``openai`` or another label the CLI accepted.
    """

    name: str

    def complete(self, prompt: str, reference: str) -> str:
        """Refuse. This process does not call a network model."""
        del prompt, reference
        raise RuntimeError(f"{self.name} is a stub. This eval does not call a network model.")
