"""The installed app's start: the delivered frontend is pinned, complete and checked; anything else starts
the classic screens."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

from hrflow.webhost import launch


def test_the_delivered_frontend_is_pinned_and_complete() -> None:
    front = launch.frontend_dir()
    assert launch.unavailable() is None
    manifest = front.parent / "frontend.sha256"
    assert hashlib.sha256(manifest.read_bytes()).hexdigest() == launch.MANIFEST_SHA256
    listed = sorted(
        line.split()[1].removeprefix("frontend/") for line in manifest.read_text().splitlines() if line
    )
    assert sorted(p.name for p in front.iterdir()) == listed and len(listed) == 11  # nothing else ships
    assert "selvedge-" + launch.MANIFEST_SHA256[:16] == launch.FRONTEND_REVISION


def _copy(tmp: Path) -> Path:
    src = launch.frontend_dir()
    shutil.copytree(src, tmp / "frontend")
    shutil.copyfile(src.parent / "frontend.sha256", tmp / "frontend.sha256")
    return tmp / "frontend"


def test_a_changed_or_missing_delivery_starts_the_classic_screens(tmp_path: Path) -> None:
    front = _copy(tmp_path)
    assert launch.unavailable(front) is None
    (front / "app.js").write_bytes((front / "app.js").read_bytes() + b"\n")
    assert "does not match" in (launch.unavailable(front) or "")
    (front / "app.js").unlink()
    assert "does not match" in (launch.unavailable(front) or "")
    (tmp_path / "frontend.sha256").write_text("", encoding="utf-8")
    assert "manifest" in (launch.unavailable(front) or "")
    (tmp_path / "frontend.sha256").unlink()
    assert "missing" in (launch.unavailable(front) or "")


def test_classic_screens_on_request() -> None:
    from hrflow.app.main import _parse

    assert _parse(["--classic"]).classic is True
    assert _parse([]).classic is False


def test_a_data_folder_override_keeps_new_operations_inside_it(tmp_path: Path, monkeypatch: object) -> None:
    from hrflow.ui.ops_page import default_workspace

    monkeypatch.setenv("HRFLOW_HOME", str(tmp_path))  # type: ignore[attr-defined]
    assert Path(default_workspace()) == tmp_path / "HRFlow Operations"
    monkeypatch.delenv("HRFLOW_HOME")  # type: ignore[attr-defined]
    assert Path(default_workspace()).name == "HRFlow Operations" and str(tmp_path) not in default_workspace()
