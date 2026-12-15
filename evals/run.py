"""Run the eval tasks. ``--agent fixture`` needs no API key.

The fixture agent returns the reference script. This runner executes it once
in the sandbox. Live agent names are stubs and do not call a network model.
Task 9 (microcontroller) is skipped.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

from agents import FixtureAgent, LiveAgent
from score import EvalContext, Row, check_fraction, summarize, validity, write_json
from swbuild.api.export import ExportError, export_vehicle
from swbuild.runner.sandbox import run

_ROOT = Path(__file__).resolve().parent
_TASKS = _ROOT / "tasks"
_REFERENCE = _ROOT / "reference"
_FIXTURES = _ROOT / "fixtures"


@dataclass(frozen=True)
class TaskSpec:
    """One task file under ``evals/tasks``."""

    id: int
    name: str
    prompt: str
    reference: str
    skipped: bool


def main(argv: list[str] | None = None) -> int:
    """Score every task. Returns 0 when every scored task has validity 1.

    ``--agent fixture`` is the CI path. Any other agent name exits 2 without a
    network call. ``--out`` is the JSON report. Positions in the scripts are
    voxels (0.25 m).
    """
    parser = argparse.ArgumentParser(prog="python evals/run.py")
    parser.add_argument("--agent", default="fixture")
    parser.add_argument("--out", type=Path, default=_ROOT / "results.json")
    args = parser.parse_args(argv)
    if args.agent != "fixture":
        live = LiveAgent(args.agent)
        print(f"{live.name} is a stub. This eval does not call a network model.")
        return 2
    rows = run_fixture(args.out)
    print(summarize(rows), end="")
    scored = [row for row in rows if not row.skipped]
    if scored and all(row.validity == 1 for row in scored):
        return 0
    return 1


def run_fixture(out: Path) -> list[Row]:
    """Execute each reference script and write the JSON report to ``out``."""
    agent = FixtureAgent()
    rows: list[Row] = []
    for task in _load_tasks():
        if task.skipped:
            rows.append(
                Row(
                    id=task.id,
                    name=task.name,
                    skipped=True,
                    validity=None,
                    checks=None,
                    iterations=None,
                    tokens=None,
                )
            )
            continue
        reference = (_REFERENCE / task.reference).read_text(encoding="utf-8")
        script = agent.complete(task.prompt, reference)
        row = _score_script(task.id, task.name, script)
        rows.append(row)
    write_json(out, rows)
    return rows


def _score_script(task_id: int, name: str, script: str) -> Row:
    with tempfile.TemporaryDirectory(prefix="swbuild-eval-") as folder:
        project = Path(folder)
        vehicles = project / "vehicles"
        vehicles.mkdir()
        original = vehicles / "original.xml"
        before = (_FIXTURES / "lengthen_before.xml").read_bytes()
        original.write_bytes(before)
        original_hash = hashlib.sha256(before).hexdigest()
        previous = os.environ.get("SWBUILD_VEHICLES")
        os.environ["SWBUILD_VEHICLES"] = str(vehicles)
        try:
            result = run(script, f"{name}.py", timeout_s=20, project=project)
            for export_name in result.exports:
                draft = _latest(project, export_name)
                if draft is None:
                    continue
                try:
                    export_vehicle(draft.read_text(encoding="utf-8"), export_name)
                except ExportError:
                    continue
        finally:
            if previous is None:
                os.environ.pop("SWBUILD_VEHICLES", None)
            else:
                os.environ["SWBUILD_VEHICLES"] = previous
        context = EvalContext(
            vehicles=vehicles,
            project=project,
            original_hash=original_hash,
            fixtures=_FIXTURES,
        )
        return Row(
            id=task_id,
            name=name,
            skipped=False,
            validity=validity(result.model),
            checks=check_fraction(name, result.model, context),
            iterations=1,
            tokens=None,
        )


def _latest(root: Path, name: str) -> Path | None:
    latest = root / "drafts" / name / "latest"
    if not latest.is_file():
        return None
    revision = latest.read_text(encoding="utf-8").strip()
    path = root / "drafts" / name / f"{revision}.xml"
    if path.is_file():
        return path
    return None


def _load_tasks() -> list[TaskSpec]:
    found: list[TaskSpec] = []
    for path in sorted(_TASKS.glob("*.toml")):
        with path.open("rb") as handle:
            loaded = tomllib.load(handle)
        found.append(
            TaskSpec(
                id=_need_int(loaded.get("id"), path),
                name=_need_str(loaded.get("name"), path),
                prompt=_need_str(loaded.get("prompt"), path),
                reference=_need_str(loaded.get("reference"), path),
                skipped=_need_bool(loaded.get("skipped"), path),
            )
        )
    found.sort(key=lambda item: item.id)
    return found


def _need_int(value: object, path: Path) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{path} id must be an integer")
    return value


def _need_str(value: object, path: Path) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{path} expected a string")
    return value


def _need_bool(value: object, path: Path) -> bool:
    if not isinstance(value, bool):
        raise TypeError(f"{path} skipped must be a boolean")
    return value


if __name__ == "__main__":
    raise SystemExit(main())
