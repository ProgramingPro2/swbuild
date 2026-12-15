"""Execute a session script in-process without writing a draft."""

from __future__ import annotations

from swbuild.api.vehicle import Vehicle, placed_vehicles, replay_scope


def replay_script(script: str) -> Vehicle | None:
    """Run ``script`` and return the last vehicle it constructed.

    ``save`` does not write while this runs. Raises whatever the script raises.
    The script is trusted only after the sandbox or the decompiler produced it.
    """
    with replay_scope():
        compiled = compile(script, "<session>", "exec")
        exec(compiled, {"__name__": "__main__"})  # noqa: S102
        created = placed_vehicles()
        if not created:
            return None
        return created[-1]
