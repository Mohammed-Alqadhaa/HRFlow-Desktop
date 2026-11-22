"""Shared fixtures. All test data is synthetic and created on the fly."""

from __future__ import annotations

import datetime as dt
import os
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# hrflow selects the Polars runtime for this CPU, so it is imported before Polars.
import hrflow  # noqa: E402

_ = hrflow.__version__

import polars as pl  # noqa: E402

from hrflow.core.models import ROW_COL, Dataset, SourceInfo  # noqa: E402
from hrflow.demo import synthetic as S  # noqa: E402
from hrflow.i18n import set_language  # noqa: E402

EXAMPLES = ROOT / "examples"


@pytest.fixture(autouse=True)
def _gui_thread_garbage():
    """Once a worker has run, collection happens on the GUI thread only, so collect between tests."""
    yield
    guard = sys.modules.get("hrflow.ui.gc_guard")
    if guard is not None:
        guard.collect_if_due()


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Settings, profiles and logs go to a temporary folder, never the real user profile."""
    home = tmp_path_factory.mktemp("hrflow_home")
    monkeypatch.setenv("HRFLOW_HOME", str(home))
    set_language("en")
    return home


def make_ds(
    columns: list[str], rows: list[list[Any]], label: str = "test.xlsx", start_row: int = 2
) -> Dataset:
    """Build a dataset as the importer would (text cells, row numbers starting after the header)."""
    data: dict[str, list] = {ROW_COL: list(range(start_row, start_row + len(rows)))}
    for i, c in enumerate(columns):
        data[c] = [None if r[i] is None else str(r[i]) for r in rows]
    df = pl.DataFrame(data, schema={ROW_COL: pl.Int64, **{c: pl.String for c in columns}})
    return Dataset(df, SourceInfo(f"C:/data/{label}", "Sheet1", "xlsx", header_row=start_row - 1))


@pytest.fixture
def ds_factory():
    return make_ds


def write_xlsx(
    path: Path, sheets: dict[str, tuple[list[str], list[list[Any]]]], title: str | None = None
) -> Path:
    return S.write_xlsx(path, {k: S.Table(h, r) for k, (h, r) in sheets.items()}, title)


@pytest.fixture
def xlsx_factory(tmp_path: Path):
    def _make(
        name: str, sheets: dict[str, tuple[list[str], list[list[Any]]]], title: str | None = None
    ) -> Path:
        return write_xlsx(tmp_path / name, sheets, title)

    return _make


@pytest.fixture(scope="session")
def examples() -> Path:
    if not (EXAMPLES / "employees_master.xlsx").exists():
        import subprocess

        subprocess.run([sys.executable, str(ROOT / "scripts" / "make_examples.py")], check=True)
    return EXAMPLES


D = dt.date
