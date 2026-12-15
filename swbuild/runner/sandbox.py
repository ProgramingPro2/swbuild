"""Run a build script in a child process.

The allowlist is ``swbuild``, ``math``, ``typing``, ``dataclasses``,
``collections``, ``itertools``, ``functools``, ``copy``, ``enum``, and
``time``. ``time`` is not in the plan's list. It is allowed so a wall-clock
timeout can kill ``time.sleep``; ``RLIMIT_CPU`` does not count a sleep.
Anything else raises ``ImportError`` naming the module and the script line.

The child sets ``RLIMIT_CPU``, ``RLIMIT_AS`` (2 GiB), and a small
``RLIMIT_NOFILE``, and uses an empty temp directory as its cwd. Writes
outside that directory raise ``PermissionError`` and do not create the file.
``Vehicle.save`` sees ``SWBUILD_SANDBOX=1`` and writes the temp directory.
The parent copies those drafts into ``project`` when one is passed.

Before the script runs, the child removes ``os``, ``sys``, ``subprocess``,
and ``resource`` from swbuild modules the script can import. This is not a
security boundary against a hostile escape from CPython. ``run_build``
executes code the model wrote.
"""

from __future__ import annotations

import builtins
import json
import os
import resource
import subprocess
import sys
import sysconfig
import tempfile
import traceback
import types
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import swbuild
from swbuild.api.project import write_draft
from swbuild.api.vehicle import pending_exports, placed_vehicles
from swbuild.core.load import LoadError, load_xml
from swbuild.core.model import Vehicle
from swbuild.core.save import to_xml
from swbuild.validate.checks import check
from swbuild.validate.report import Diagnostic, Severity

_ALLOW = frozenset(
    {
        "swbuild",
        "math",
        "typing",
        "dataclasses",
        "collections",
        "itertools",
        "functools",
        "copy",
        "enum",
        "time",
    }
)
_AS_LIMIT = 2 * 1024 * 1024 * 1024
_NOFILE = 64
_MARKER = "<<<SWBUILD>>>"
_END = "<<<END>>>"
_ORIGINAL_IMPORT = builtins.__import__
_ORIGINAL_OPEN = builtins.open
_HARD_TIMEOUT = 30.0
_HIDDEN = ("os", "sys", "subprocess", "resource")
_CAPTURED_WRITE: Callable[[str], object] | None = None


@dataclass
class RunResult:
    """A finished sandbox run.

    ``model`` is None when the script did not build a vehicle. Diagnostics
    include validator findings and runner failures. ``limits`` echoes the
    rlimits the child installed (``as`` is bytes).
    """

    model: Vehicle | None
    diagnostics: list[Diagnostic]
    limits: dict[str, int]
    exports: list[str] = field(default_factory=list)


def run(
    source: str,
    filename: str,
    timeout_s: float = 5,
    project: Path | None = None,
) -> RunResult:
    """Execute ``source`` as ``filename``. Kill the child after ``timeout_s``.

    The default timeout is 5 seconds. Values above 30 are capped at 30.
    ``project``, when set, receives copies of drafts the script saved. The
    game vehicles folder is not written. Raises nothing for a script error;
    that comes back as a diagnostic.
    """
    timeout = min(max(timeout_s, 0.1), _HARD_TIMEOUT)
    cpu = max(2, int(timeout) + 1)
    with tempfile.TemporaryDirectory(prefix="swbuild-") as folder:
        work = Path(folder)
        script_path = work / "script.py"
        script_path.write_text(source, encoding="utf-8")
        env = os.environ.copy()
        env["SWBUILD_SANDBOX"] = "1"
        env.pop("SWBUILD_PROJECT", None)
        env.pop("SWBUILD_VEHICLES", None)
        command = [
            sys.executable,
            "-m",
            "swbuild.runner.sandbox",
            "--child",
            str(script_path),
            filename,
            str(cpu),
        ]
        try:
            completed = subprocess.run(
                command,
                cwd=work,
                env=env,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            message = f"script exceeded {timeout_s}s and was killed"
            return RunResult(None, [_error("timeout", message, filename, 1)], {})
        payload = _payload(completed.stdout)
        if payload is None:
            stderr = completed.stderr.decode("utf-8", errors="replace")[-2000:]
            text = stderr.strip() or "sandbox produced no result"
            return RunResult(None, [_error("exception", text, filename, 1)], {})
        diagnostics = [_diagnostic(item) for item in _dict_list(payload.get("diagnostics"))]
        limits = _int_map(payload.get("limits"))
        xml = payload.get("xml")
        model: Vehicle | None = None
        if isinstance(xml, str) and xml:
            try:
                model = load_xml(xml)
            except LoadError as exc:
                diagnostics.append(_error("exception", str(exc), filename, 1))
        exports = _str_list(payload.get("exports"))
        if project is not None:
            _copy_drafts(work, project, _str_list(payload.get("drafts")), source)
        return RunResult(model, diagnostics, limits, exports)


def _child_entry(argv: list[str]) -> None:
    script_path = Path(argv[2])
    display = argv[3]
    cpu = int(argv[4])
    source = script_path.read_text(encoding="utf-8")
    limits = _install_limits(cpu)
    _install_guards()
    try:
        compiled = compile(source, display, "exec")
        exec(compiled, {"__name__": "__main__"})  # noqa: S102
    except Exception as exc:
        _emit_exception(exc, display, limits)
        return
    vehicles = placed_vehicles()
    if not vehicles:
        _emit(
            {
                "ok": False,
                "xml": "",
                "diagnostics": [
                    _plain("error", "exception", "script did not build a vehicle", display, 1)
                ],
                "limits": limits,
                "drafts": [],
                "exports": pending_exports(),
            }
        )
        return
    model = vehicles[-1].model
    findings = check(model)
    drafts = [path.relative_to(Path.cwd()).as_posix() for path in Path.cwd().glob("drafts/*/*.xml")]
    _emit(
        {
            "ok": True,
            "xml": to_xml(model),
            "diagnostics": [_plain_diag(item) for item in findings],
            "limits": limits,
            "drafts": drafts,
            "exports": pending_exports(),
        }
    )


def _install_limits(cpu: int) -> dict[str, int]:
    as_limit = _AS_LIMIT
    nofile = _NOFILE
    try:
        resource.setrlimit(resource.RLIMIT_AS, (as_limit, as_limit))
    except (ValueError, OSError):
        as_limit = 0
    try:
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
    except (ValueError, OSError):
        cpu = 0
    try:
        resource.setrlimit(resource.RLIMIT_NOFILE, (nofile, nofile))
    except (ValueError, OSError):
        nofile = 0
    return {"as": as_limit, "cpu": cpu, "nofile": nofile}


def _install_guards() -> None:
    global _CAPTURED_WRITE
    getframe = sys._getframe
    stdout_write = sys.stdout.write
    package = Path(swbuild.__file__).resolve().parent
    roots = (
        Path.cwd().resolve(),
        package,
        package.parent,
        Path(sys.prefix).resolve(),
        Path(sys.base_prefix).resolve(),
        Path(sysconfig.get_path("stdlib")).resolve(),
    )

    def guarded_import(
        name: str,
        globals: dict[str, object] | None = None,
        locals: dict[str, object] | None = None,
        fromlist: tuple[str, ...] = (),
        level: int = 0,
    ) -> object:
        if level == 0:
            root = name.split(".", 1)[0]
            if root not in _ALLOW:
                frame = getframe(1)
                location = f"{frame.f_code.co_filename}:{frame.f_lineno}"
                raise ImportError(f"import of {name!r} is not allowed ({location})")
        return _ORIGINAL_IMPORT(name, globals, locals, fromlist, level)

    def guarded_open(
        file: object,
        mode: str = "r",
        *args: object,
        **kwargs: object,
    ) -> object:
        if isinstance(file, (str, Path)):
            _reject_outside(Path(file), mode, roots)
        return _ORIGINAL_OPEN(file, mode, *args, **kwargs)

    builtins.__import__ = guarded_import
    builtins.open = guarded_open
    _CAPTURED_WRITE = stdout_write
    _scrub_child(sys)


def _reject_outside(path: Path, mode: str, roots: tuple[Path, ...]) -> None:
    if not path.is_absolute():
        path = Path.cwd() / path
    resolved = path.resolve()
    writing = any(flag in mode for flag in "wxa+")
    if writing:
        if not resolved.is_relative_to(Path.cwd().resolve()):
            raise PermissionError(f"write outside the sandbox: {path}")
        return
    if not any(resolved.is_relative_to(root) for root in roots):
        raise PermissionError(f"read outside the sandbox: {path}")


def _scrub_child(sys_module: types.ModuleType) -> None:
    """Hide os, sys, subprocess, and resource from the script's view of swbuild."""
    dangerous: list[types.ModuleType] = []
    for key in _HIDDEN:
        module = sys_module.modules.get(key)
        if isinstance(module, types.ModuleType):
            dangerous.append(module)
    dangerous_ids = {id(item) for item in dangerous}
    os_module = sys_module.modules.get("os")
    cache: dict[str, str] = {}
    if isinstance(os_module, types.ModuleType):
        environ = getattr(os_module, "environ", None)
        items = getattr(environ, "items", None)
        if callable(items):
            for key, value in items():
                if isinstance(key, str) and isinstance(value, str):
                    cache[key] = value
    for name, module in list(sys_module.modules.items()):
        if not isinstance(module, types.ModuleType):
            continue
        if name != "__main__" and name != "swbuild" and not name.startswith("swbuild."):
            continue
        module.__dict__["_ENV_CACHE"] = dict(cache)
        for attr, value in list(module.__dict__.items()):
            if attr.startswith("__"):
                continue
            if attr in _HIDDEN or id(value) in dangerous_ids:
                del module.__dict__[attr]
            elif attr in {"sysconfig", "tempfile"} and name in {
                "__main__",
                "swbuild.runner.sandbox",
            }:
                del module.__dict__[attr]
    for key in ("os", "subprocess", "resource"):
        sys_module.modules.pop(key, None)


def _emit_exception(exc: Exception, display: str, limits: dict[str, int]) -> None:
    line = 1
    filename = display
    for frame in traceback.extract_tb(exc.__traceback__):
        if frame.filename == display:
            line = frame.lineno or 1
            filename = display
    message = f"{type(exc).__name__}: {exc}"
    code = "import" if "is not allowed" in str(exc) else "exception"
    _emit(
        {
            "ok": False,
            "xml": "",
            "diagnostics": [_plain("error", code, message, filename, line)],
            "limits": limits,
            "drafts": [],
            "exports": pending_exports(),
        }
    )


def _emit(payload: dict[str, object]) -> None:
    encoded = json.dumps(payload)
    text = f"\n{_MARKER}\n{encoded}\n{_END}\n"
    if _CAPTURED_WRITE is not None:
        _CAPTURED_WRITE(text)
        return
    sys.stdout.write(text)


def _plain(severity: str, code: str, message: str, filename: str, line: int) -> dict[str, object]:
    return {
        "severity": severity,
        "code": code,
        "message": message,
        "file": filename,
        "line": line,
        "column": 0,
    }


def _plain_diag(item: Diagnostic) -> dict[str, object]:
    return _plain(item.severity.value, item.code, item.message, item.file, item.line)


def _payload(blob: bytes) -> dict[str, object] | None:
    text = blob.decode("utf-8", errors="replace")
    start = text.rfind(_MARKER)
    if start < 0:
        return None
    body = text[start + len(_MARKER) :]
    stop = body.find(_END)
    if stop >= 0:
        body = body[:stop]
    loaded = json.loads(body)
    if not isinstance(loaded, dict):
        return None
    return {str(key): value for key, value in loaded.items()}


def _dict_list(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        return []
    found: list[dict[str, object]] = []
    for item in value:
        if isinstance(item, dict):
            found.append({str(key): entry for key, entry in item.items()})
    return found


def _str_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def _int_map(value: object) -> dict[str, int]:
    if not isinstance(value, dict):
        return {}
    found: dict[str, int] = {}
    for key, item in value.items():
        if isinstance(item, int):
            found[str(key)] = item
    return found


def _diagnostic(item: dict[str, object]) -> Diagnostic:
    severity = Severity.WARNING if item.get("severity") == "warning" else Severity.ERROR
    code = item.get("code")
    message = item.get("message")
    filename = item.get("file")
    line = item.get("line")
    column = item.get("column")
    return Diagnostic(
        severity=severity,
        code=code if isinstance(code, str) else "exception",
        message=message if isinstance(message, str) else "",
        file=filename if isinstance(filename, str) else "",
        line=line if isinstance(line, int) else 1,
        column=column if isinstance(column, int) else 0,
    )


def _error(code: str, message: str, filename: str, line: int) -> Diagnostic:
    return Diagnostic(Severity.ERROR, code, message, filename, line, 0)


def _copy_drafts(work: Path, project: Path, drafts: list[str], source: str) -> None:
    root = work.resolve()
    for relative in drafts:
        src = (work / relative).resolve()
        if not src.is_relative_to(root) or not src.is_file():
            continue
        name = src.parent.name
        write_draft(project, name, src.read_text(encoding="utf-8"), script=source)


if __name__ == "__main__":
    if len(sys.argv) >= 5 and sys.argv[1] == "--child":
        _child_entry(sys.argv)
