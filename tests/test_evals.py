"""The fixture agent scores validity 1 without an API key."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from evals.score import EvalContext, check_fraction

from swbuild import NORTH, Vehicle, parts
from swbuild.core.model import Link, NodeType


def test_fixture_agent_validity(tmp_path: Path) -> None:
    report = tmp_path / "results.json"
    completed = subprocess.run(
        [sys.executable, "evals/run.py", "--agent", "fixture", "--out", str(report)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    rows = json.loads(report.read_text(encoding="utf-8"))
    skipped = [row for row in rows if row["skipped"]]
    scored = [row for row in rows if not row["skipped"]]
    assert [row["id"] for row in skipped] == [9]
    assert len(scored) == 9
    assert all(row["validity"] == 1 for row in scored)
    assert all(row["checks"] == 1 for row in scored)
    assert all(row["tokens"] is None for row in scored)


def test_predicates_reject_stand_ins() -> None:
    context = EvalContext(
        vehicles=Path("evals/fixtures"),
        project=Path("evals/fixtures"),
        original_hash="unused",
        fixtures=Path("evals/fixtures"),
    )
    hollow = Vehicle("hollow")
    hollow.place(parts.Block, at=(0, 0, 0))
    hollow.place(parts.Block, at=(4, 2, 6))
    assert check_fraction("hollow_box", hollow.model, context) < 1
    raft = Vehicle("raft")
    raft.place(parts.Block, at=(0, 0, 0))
    raft.place(parts.Block, at=(-1, 0, 0))
    assert check_fraction("raft", raft.model, context) < 1
    boat = Vehicle("boat")
    boat.place(parts.PilotSeat, facing=NORTH)
    boat.place(parts.SmallElectricMotor, at=(0, 0, 3), facing=NORTH)
    boat.model.links.append(Link(type=NodeType.NUMBER, a=(9, 9, 9), b=(8, 8, 8)))
    assert check_fraction("boat", boat.model, context) < 1
    no_prop = Vehicle("no-prop")
    seat = no_prop.place(parts.PilotSeat, at=(0, 1, 1), facing=NORTH)
    motor = no_prop.place(parts.SmallElectricMotor, at=(0, 1, 5), facing=NORTH)
    no_prop.place(parts.SmallBattery, at=(1, 1, 4))
    no_prop.wire(seat.axis_2, motor.throttle)
    assert check_fraction("boat", no_prop.model, context) < 1
    scratch = Vehicle("scratch")
    scratch.place(parts.PilotSeat, at=(0, 1, 2), facing=NORTH)
    scratch.place(parts.Wedge, at=(0, 0, 5))
    assert check_fraction("bow", scratch.model, context) < 1


def test_live_agent_is_a_stub() -> None:
    completed = subprocess.run(
        [sys.executable, "evals/run.py", "--agent", "anthropic"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 2
    assert "stub" in completed.stdout
    assert "network" in completed.stdout
