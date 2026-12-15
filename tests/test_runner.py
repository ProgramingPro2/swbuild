"""Sandbox limits, the import allowlist, and the check command."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from swbuild.runner.sandbox import run

_AS_LIMIT = 2 * 1024 * 1024 * 1024


def test_import_os_fails_on_the_script_line(tmp_path: Path) -> None:
    script = tmp_path / "reads.py"
    result = run("import os\nos.getcwd()\n", str(script), timeout_s=5)
    assert result.model is None
    assert result.diagnostics[0].code == "import"
    assert result.diagnostics[0].line == 1
    assert "os" in result.diagnostics[0].message
    assert result.diagnostics[0].file == str(script)


def test_timeout_kills_sleep() -> None:
    started = time.perf_counter()
    result = run("import time\ntime.sleep(30)\n", "sleep.py", timeout_s=0.6)
    elapsed = time.perf_counter() - started
    assert elapsed < 5
    assert result.diagnostics[0].code == "timeout"
    assert result.model is None


def test_swbuild_import_cannot_reach_os_or_subprocess(tmp_path: Path) -> None:
    target = tmp_path / "sandbox-escape.txt"
    source = (
        "import swbuild.api.export as e\n"
        f"target = {str(target)!r}\n"
        "try:\n"
        "    e.sys.modules['__main__'].os.system('touch ' + target)\n"
        "except Exception:\n"
        "    pass\n"
        "try:\n"
        "    e.sys.modules['__main__'].subprocess.run(['/bin/touch', target])\n"
        "except Exception:\n"
        "    pass\n"
    )
    try:
        result = run(source, "escape_swbuild.py", timeout_s=10)
        assert not target.exists()
        assert result.model is None
    finally:
        if target.exists():
            target.unlink()
    blocked = run("import os\n", "import_os.py", timeout_s=5)
    assert blocked.diagnostics[0].code == "import"


def test_write_outside_the_temp_dir_does_not_land(tmp_path: Path) -> None:
    target = tmp_path / "escape.txt"
    source = f"open({str(target)!r}, 'w').write('no')\n"
    result = run(source, "escape.py", timeout_s=5)
    assert not target.exists()
    assert result.diagnostics[0].code == "exception"
    assert "sandbox" in result.diagnostics[0].message


def test_save_is_copied_into_the_project(tmp_path: Path) -> None:
    source = (
        "from swbuild import Vehicle, parts\n"
        'v = Vehicle("boat")\n'
        "v.place(parts.Block, at=(1, 0, 0))\n"
        'v.save("boat")\n'
    )
    result = run(source, "boat.py", timeout_s=10, project=tmp_path)
    draft = tmp_path / "drafts" / "boat" / "1.xml"
    assert draft.is_file()
    assert 'x="1"' in draft.read_text(encoding="utf-8")
    assert (tmp_path / "drafts" / "boat" / "script.py").is_file()
    assert result.model is not None
    assert result.limits.get("as") == _AS_LIMIT
    assert result.diagnostics
    assert all(item.severity.value != "error" for item in result.diagnostics)


def test_cli_check(tmp_path: Path) -> None:
    ok = tmp_path / "ok.py"
    ok.write_text(
        "from swbuild import Vehicle, parts\nv = Vehicle('ok')\nv.place(parts.Block)\n",
        encoding="utf-8",
    )
    good = subprocess.run(
        [sys.executable, "-m", "swbuild", "check", str(ok)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert good.returncode == 0
    assert "no_seat" in good.stdout
    assert "submerged_voxel_estimate" in good.stdout
    bad = tmp_path / "bad.py"
    bad.write_text("import os\n", encoding="utf-8")
    failed = subprocess.run(
        [sys.executable, "-m", "swbuild", "check", str(bad)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert failed.returncode == 1
    assert "os" in failed.stdout
