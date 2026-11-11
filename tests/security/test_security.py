"""Security and privacy tests."""

import importlib
import logging
import pkgutil
import socket
import zipfile
from pathlib import Path

import pytest

import hrflow
from hrflow.core.errors import FileImportError, UnsafePathError
from hrflow.importers import load
from hrflow.utils.paths import sanitize_filename, validate_input_path, validate_output_path
from hrflow.utils.sanitize import escape_formula, is_formula_like


@pytest.mark.parametrize(
    "bad",
    [
        "\\\\.\\PhysicalDrive0",
        "\\\\?\\C:\\Windows\\win.ini",
        "C:/data/\x00evil.xlsx",
        "",
    ],
)
def test_device_and_null_paths_rejected(bad):
    with pytest.raises(UnsafePathError):
        validate_input_path(bad)


def test_path_traversal_in_output_name(tmp_path):
    with pytest.raises(UnsafePathError):
        validate_output_path(tmp_path / "missing_dir" / ".." / ".." / "nope" / "x.xlsx")
    with pytest.raises(UnsafePathError):
        validate_output_path(str(tmp_path / "con.xlsx").replace("con", "CON"))
    with pytest.raises(UnsafePathError):
        validate_output_path(tmp_path / "report.bat")
    assert sanitize_filename('a/b\\c:*?"<>|.xlsx') == "a_b_c_______.xlsx"
    assert sanitize_filename("NUL.xlsx") == "_NUL.xlsx"


@pytest.mark.parametrize("value", ["=1+1", "+SUM(A1)", "-2+3", "@cmd", "\t=1", "＝1", '=HYPERLINK("x")'])
def test_formula_like_values_are_escaped(value):
    assert is_formula_like(value)
    assert escape_formula(value) == "'" + value


@pytest.mark.parametrize("value", ["-150", "+966500000000", "1.5", "Ahmed", "", "e=mc2"])
def test_plain_values_untouched(value):
    assert escape_formula(value) == value


def test_zip_bomb_rejected(tmp_path):
    p = tmp_path / "bomb.xlsx"
    with zipfile.ZipFile(p, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("xl/workbook.xml", "<workbook/>")
        zf.writestr("xl/worksheets/sheet1.xml", "0" * (60 * 1024 * 1024))
    with pytest.raises(FileImportError) as e:
        load(p, max_bytes=500 * 1024 * 1024)
    assert e.value.key == "err.unsafe_archive"


def test_archive_with_traversal_entry_rejected(tmp_path):
    p = tmp_path / "trav.xlsx"
    with zipfile.ZipFile(p, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("xl/workbook.xml", "<workbook/>")
        zf.writestr("../../evil.txt", "x")
    with pytest.raises(FileImportError) as e:
        load(p)
    assert e.value.key == "err.unsafe_archive"


def test_macro_workbook_values_read_without_execution(xlsx_factory, tmp_path):
    src = xlsx_factory("m.xlsx", {"S": (["ID", "Formula"], [["1", "=1+1"]])})
    p = tmp_path / "macro.xlsm"
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(p, "w") as zout:
        for item in zin.infolist():
            zout.writestr(item, zin.read(item.filename))
        zout.writestr("xl/vbaProject.bin", b"\x00fake-vba-project")
    ds = load(p)
    assert ds.df["Formula"][0] == "=1+1"  # text stays text, nothing evaluated
    assert any(n.code == "IMPORT_MACROS_IGNORED" for n in ds.notices)


def test_formula_cells_are_not_evaluated(tmp_path):
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["ID", "Calc"])
    ws.append(["1", '=WEBSERVICE("http://example.invalid")'])  # formula without cached value
    p = tmp_path / "f.xlsx"
    wb.save(p)
    ds = load(p)
    assert ds.df["Calc"][0] is None  # no cached value -> empty, never computed


def test_file_too_large_rejected(tmp_path):
    p = tmp_path / "big.csv"
    p.write_bytes(b"ID\n" + b"1\n" * 600_000)
    with pytest.raises(UnsafePathError) as e:
        load(p, max_bytes=1024 * 1024)
    assert e.value.key == "err.file_too_large"


def test_no_employee_data_in_logs(tmp_path, ds_factory):
    from hrflow.app.tasks import TASKS, TaskInputs, run_task, suggest_mapping
    from hrflow.utils.logging_setup import PrivacyFormatter

    log_file = tmp_path / "test.log"
    handler = logging.FileHandler(log_file, encoding="utf-8")
    handler.setFormatter(PrivacyFormatter("%(levelname)s %(name)s %(message)s"))
    root = logging.getLogger("hrflow")
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    try:
        secret = "SENTINEL-Fatima-998877"
        ds = ds_factory(["Employee ID", "Name", "Salary"], [[secret, secret, "not a number " + secret]])
        for task in ("inspect", "clean", "validate"):
            spec = TASKS[task]
            t = TaskInputs(
                datasets={"data": [ds]},
                mapping={"data": suggest_mapping(spec.slots[0], ds)},
                options={o.id: o.default for o in spec.options},
            )
            run_task(task, t)
        try:
            raise ValueError(f"could not parse {secret}")
        except ValueError:
            logging.getLogger("hrflow.test").exception("parse failed")
    finally:
        root.removeHandler(handler)
        handler.close()
    content = log_file.read_text(encoding="utf-8")
    assert "message withheld" in content
    assert secret not in content


def test_no_network_access(monkeypatch, examples, tmp_path):
    """Importing every module and running a full workflow must not open a socket."""
    calls = []

    class Guard(socket.socket):
        def connect(self, *a, **k):
            calls.append(a)
            raise AssertionError("network access attempted")

    monkeypatch.setattr(socket, "socket", Guard)
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: calls.append(a))
    for mod in pkgutil.walk_packages(hrflow.__path__, "hrflow."):
        if ".ui" in mod.name or mod.name.endswith("__main__"):
            continue
        importlib.import_module(mod.name)
    from hrflow.app.selftest import run_self_test

    assert run_self_test(str(tmp_path)) == 0
    assert calls == []


def test_no_network_libraries_in_source():
    src = Path(hrflow.__file__).parent
    forbidden = (
        "import requests",
        "import urllib.request",
        "import http.client",
        "from urllib.request",
        "import httpx",
        "import aiohttp",
        "QNetworkAccessManager",
        "import telemetry",
    )
    for py in src.rglob("*.py"):
        text = py.read_text(encoding="utf-8")
        for f in forbidden:
            assert f not in text, f"{f} in {py}"


def test_one_version_for_application_installer_and_file_properties():
    """The installer name, its Windows entry and the exe properties follow ``hrflow.__version__``."""
    import re

    root = Path(hrflow.__file__).resolve().parents[2]
    version = hrflow.__version__
    release = tuple(int(x) for x in re.match(r"(\d+)\.(\d+)\.(\d+)", version).groups())
    assert f'version = "{version}"' in (root / "pyproject.toml").read_text(encoding="utf-8")
    iss = (root / "packaging" / "hrflow.iss").read_text(encoding="utf-8")
    assert f'#define AppVersion "{version}"' in iss and "#ifndef AppVersion" in iss
    numeric = ".".join(str(x) for x in release)
    assert (
        f'#define AppNumericVersion "{numeric}"' in iss and "VersionInfoVersion={#AppNumericVersion}" in iss
    )
    info = (root / "packaging" / "version_info.txt").read_text(encoding="utf-8")
    assert f"filevers=({release[0]}, {release[1]}, {release[2]}, 0)" in info
    assert info.count(f"'{version}'") == 2
    build = (root / "scripts" / "build_windows.ps1").read_text(encoding="utf-8")
    assert "/DAppVersion=$version" in build and "/DAppNumericVersion=$numeric" in build
    assert "__init__.py" in build
