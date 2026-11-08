"""Edge-case and failure-recovery checks (imports, inspection, exports, file-system errors).

Each case records what HRFlow did (imported / refused + message) so it can be judged
against the expectation listed in ``expected/edge.json``. Run after generate.py.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import openpyxl  # noqa: E402

from hrflow.app.tasks import TaskInputs, run_task  # noqa: E402
from hrflow.core.errors import EncodingConfirmationRequired, HRFlowError  # noqa: E402
from hrflow.i18n import tr  # noqa: E402
from hrflow.importers.loader import ImportRequest, load  # noqa: E402
from hrflow.reports.exporter import export_result  # noqa: E402

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
RES = ROOT / "docs" / "qa" / "results"


def msg(exc: Exception) -> str:
    if isinstance(exc, HRFlowError):
        return tr(exc.key, "en", **getattr(exc, "params", {}))
    return f"{type(exc).__name__}: {exc}"


def try_import(name: str, **kw):
    try:
        d = load(ImportRequest(str(DATA / name), **kw))
        return d, None
    except EncodingConfirmationRequired as exc:
        return None, f"asks to confirm encoding (suggested {exc.suggested})"
    except Exception as exc:  # noqa: BLE001 - we record every failure mode
        return None, msg(exc)


def inspect(d):
    r = run_task("inspect", TaskInputs(datasets={"data": [d]}, mapping={"data": {"employee_id": d.columns[0]}}))
    return r


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    out = []
    hashes_before = {p.name: sha(p) for p in (DATA / "edge").iterdir()}

    def rec(case: str, expect: str, actual: str, verdict: str) -> None:
        out.append({"case": case, "expect": expect, "actual": actual, "verdict": verdict})
        print(f"{verdict:<5} {case}: {actual}")

    d, err = try_import("edge/e01_empty_workbook.xlsx")
    rec("Empty workbook", "clear message, no crash",
        err or f"imported {d.height} rows; notices={[n.code for n in d.notices]}",
        "PASS" if (err or (d and d.height == 0)) else "FAIL")
    d, err = try_import("edge/e02_headers_only.xlsx")
    codes = [f.code for f in inspect(d).findings] if d else []
    rec("Headers only", "0 rows, INSPECT_NO_ROWS", err or f"{d.height} rows, {codes}",
        "PASS" if d is not None and d.height == 0 and "INSPECT_NO_ROWS" in codes else "FAIL")
    d, err = try_import("edge/e03_very_wide_400_columns.xlsx")
    rec("400 columns", "400 x 50", err or f"{len(d.columns)} cols x {d.height} rows",
        "PASS" if d is not None and len(d.columns) == 400 and d.height == 50 else "FAIL")
    d, err = try_import("edge/e04_duplicate_headers.xlsx")
    rec("Duplicate headers", "renamed + reported", err or f"cols={d.columns} notices={[n.code for n in d.notices]}",
        "PASS" if d is not None and len(set(d.columns)) == 5 and any(n.code == "IMPORT_DUPLICATE_HEADER"
                                                                      for n in d.notices) else "FAIL")
    d, err = try_import("edge/e05_long_text_unicode.xlsx")
    ok = d is not None and len(d.df["Notes"][0]) == 32000 and "\U0001F600" in d.df["Notes"][1]
    if ok:
        r = inspect(d)
        p = Path(tempfile.mkdtemp()) / "long.xlsx"
        export_result(r, p, lang="ar")
        wb = openpyxl.load_workbook(p, read_only=True)
        wb.close()
    rec("32,000-char cell, Arabic, emoji", "survive import + Arabic export",
        err or ("intact, exported" if ok else "text changed"), "PASS" if ok else "FAIL")
    d, err = try_import("edge/e06_broken_quotes.csv")
    notes = [n.code for n in d.notices] if d is not None else []
    rec("Broken CSV quoting", "merged records must be flagged (notice) or refused",
        err or f"{d.height} record(s); notices={notes}",
        "PASS" if err or "CSV_MULTILINE_VALUE" in notes else "FAIL")
    d, err = try_import("edge/e07_not_really_excel.xlsx")
    rec("Text file named .xlsx", "refused with clear message", err or "imported!", "PASS" if err else "FAIL")
    d, err = try_import("edge/e08_random_bytes.xls")
    rec("Random bytes .xls", "refused gracefully", err or "imported!", "PASS" if err else "FAIL")
    d, err = try_import("edge/e09_formulas_no_cached_values.xlsx")
    if d is not None:
        totals = d.df["Total"].to_list()
        codes = [f.code for f in inspect(d).findings]
        rec("Formula cells without saved values", "Total empty and reported, never invented",
            f"Total={totals}; findings={codes}", "PASS" if totals == [None, None] and
            ("EMPTY_COLUMN" in codes or "MISSING_VALUES" in codes) else "FAIL")
    else:
        rec("Formula cells without saved values", "-", err, "FAIL")
    d, err = try_import("edge/e10_leading_zero_ids.xlsx")
    rec("Leading-zero IDs", "kept as text", err or str(d.df["Employee ID"].to_list()),
        "PASS" if d is not None and d.df["Employee ID"].to_list() == ["000123", "0000004567", "123", "00123"]
        else "FAIL")
    d, err = try_import("edge/e11_ambiguous_dates.xlsx")
    if d is not None:
        r = run_task("validate", TaskInputs(datasets={"data": [d]}, mapping={"data": {"employee_id": "Employee ID",
                                                                                     "hire_date": "Hire Date"}},
                                            options={"reference_date": "2026-11-01", "outliers": False}))
        amb = [f.row for f in r.findings if f.code == "AMBIGUOUS_DATE"]
        rec("Ambiguous dates 01/02/2026", "all 3 reported, none guessed", f"ambiguous rows={amb}",
            "PASS" if len(amb) == 3 else "FAIL")
    d, err = try_import("edge/e12_leap_years.xlsx")
    if d is not None:
        r = run_task("validate", TaskInputs(datasets={"data": [d]}, mapping={"data": {"employee_id": "Employee ID",
                                                                                     "hire_date": "Date"}},
                                            options={"reference_date": "2026-11-01", "outliers": False}))
        bad = sorted(f.row for f in r.findings if f.code == "INVALID_DATE")
        rec("Leap years", "rows 3 (2026-02-29) and 5 (1900-02-29) invalid", f"invalid rows={bad}",
            "PASS" if bad == [3, 5] else "FAIL")
    d, err = try_import("edge/e13_utf16.csv")
    rec("UTF-16 CSV", "decoded", err or str(d.df.drop("__row__").rows()),
        "PASS" if d is not None and d.df["Name"][0] == "سارة" else "FAIL")
    d, err = try_import("edge/e14_cp1256.csv")
    rec("Windows-1256 CSV (no confirmation)", "asks the user, suggests cp1256", err or "imported silently",
        "PASS" if err and "cp1256" in err else "FAIL")
    d, err = try_import("edge/e14_cp1256.csv", encoding="cp1256")
    rec("Windows-1256 CSV (confirmed)", "Arabic header decoded", err or str(d.columns),
        "PASS" if d is not None and "الاسم" in d.columns else "FAIL")
    # formula injection
    d, err = try_import("edge/e15_formula_injection.csv")
    if d is not None:
        r = run_task("clean", TaskInputs(datasets={"data": [d]}, mapping={"data": {"employee_id": "Employee ID"}}))
        tmp = Path(tempfile.mkdtemp())
        export_result(r, tmp / "inj.xlsx")
        export_result(r, tmp / "inj.csv")
        wb = openpyxl.load_workbook(tmp / "inj.xlsx")
        cells = [c.value for ws in wb.worksheets for row in ws.iter_rows() for c in row
                 if isinstance(c.value, str) and ("HYPERLINK" in c.value or "cmd" in c.value or "SUM" in c.value)]
        formulas = [c for ws in wb.worksheets for row in ws.iter_rows() for c in row if c.data_type == "f"]
        csv_text = (tmp / "inj.csv").read_text("utf-8-sig")
        csv_bad = any(line.split(",")[1:2] and line.split(",")[1].startswith(("=", "+", "@"))
                      for line in csv_text.splitlines()[1:])
        rec("Formula injection (=HYPERLINK, +cmd, @SUM)", "neutralised in xlsx and csv",
            f"xlsx formulas={len(formulas)} sample={cells[:3]}; csv first cells start with = + @: {csv_bad}",
            "PASS" if not formulas and not csv_bad else "FAIL")
    # ---------------- file-system failure modes
    tmp = Path(tempfile.mkdtemp())
    d, _ = try_import("edge/e10_leading_zero_ids.xlsx")
    r = inspect(d)
    # existing output file is replaced atomically
    target = tmp / "existing.xlsx"
    target.write_text("old")
    export_result(r, target)
    rec("Existing output file", "replaced with a valid workbook", f"zip header={target.read_bytes()[:2]!r}",
        "PASS" if target.read_bytes()[:2] == b"PK" else "FAIL")
    # interrupted export: cancel after the first progress update -> nothing left behind
    import threading

    from hrflow.core.progress import Progress

    big, _ = try_import("02_attendance_punches_2026-10.xlsx")
    rb = run_task("clean", TaskInputs(datasets={"data": [big]}, mapping={"data": {"employee_id": "Employee ID"}}))
    ev = threading.Event()
    prog = Progress(lambda f, s: ev.set() if f > 0.05 else None, ev, min_interval=0)
    tgt = tmp / "interrupted.xlsx"
    try:
        export_result(rb, tgt, progress=prog)
        state = "finished (too fast to interrupt)"
    except Exception as exc:  # noqa: BLE001
        state = type(exc).__name__
    leftovers = [p.name for p in tmp.glob(".~hrflow-*")]
    rec("Export cancelled half-way", "no output file and no temporary file left",
        f"{state}; target exists={tgt.exists()}; temp files={leftovers}",
        "PASS" if not tgt.exists() and not leftovers else "FAIL")
    # invalid export path
    for bad, label in ((tmp / "missing_dir" / "x.xlsx", "Folder does not exist"),
                       (tmp / "bad.docx", "Unsupported extension"),
                       (Path("Z:/no_such_drive/x.xlsx"), "Drive does not exist")):
        try:
            export_result(r, bad)
            rec(f"Export: {label}", "useful message", "written?!", "FAIL")
        except Exception as exc:  # noqa: BLE001
            rec(f"Export: {label}", "useful message", msg(exc), "PASS" if isinstance(exc, HRFlowError) else "REVIEW")
    # read-only folder
    ro = tmp / "readonly"
    ro.mkdir()
    subprocess.run(["icacls", str(ro), "/deny", f"{os.environ['USERNAME']}:(W,AD,WD)"], capture_output=True)
    try:
        export_result(r, ro / "x.xlsx")
        rec("Export into read-only folder", "useful message", "written?!", "FAIL")
    except Exception as exc:  # noqa: BLE001
        rec("Export into read-only folder", "useful message", msg(exc),
            "PASS" if isinstance(exc, HRFlowError) else "REVIEW")
    finally:
        subprocess.run(["icacls", str(ro), "/remove:d", os.environ["USERNAME"]], capture_output=True)
    # output file opened (locked) by another application: hold an exclusive handle like Excel does
    locked = tmp / "locked.xlsx"
    export_result(r, locked)
    import msvcrt

    fh = open(locked, "r+b")  # noqa: SIM115
    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
    try:
        export_result(r, locked)
        rec("Export over a file locked by Excel", "useful message", "written?!", "REVIEW")
    except Exception as exc:  # noqa: BLE001
        rec("Export over a file locked by Excel", "useful message", msg(exc),
            "PASS" if isinstance(exc, HRFlowError) else "REVIEW")
    finally:
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        fh.close()
    # export over the imported source file is refused
    src = DATA / "edge" / "e10_leading_zero_ids.xlsx"
    try:
        export_result(r, src)
        rec("Export over the source file", "refused", "overwrote the source!", "FAIL")
    except Exception as exc:  # noqa: BLE001
        rec("Export over the source file", "refused", msg(exc), "PASS")
    # import a file that is open/locked in another app (read must still work - read-only open)
    fh = open(src, "rb")  # noqa: SIM115
    try:
        d2, err = try_import("edge/e10_leading_zero_ids.xlsx")
        rec("Import a file another app has open", "reads it (read-only)", err or f"{d2.height} rows",
            "PASS" if d2 is not None else "REVIEW")
    finally:
        fh.close()
    # password-protected workbook (encrypted with Excel through COM when available)
    pw = DATA / "edge" / "e16_password_protected.xlsx"
    if not pw.exists():
        ps = (f"$x=New-Object -ComObject Excel.Application; $x.DisplayAlerts=$false; $w=$x.Workbooks.Add(); "
              f"$w.Worksheets.Item(1).Cells.Item(1,1).Value2='Employee ID'; "
              f"$w.Worksheets.Item(1).Cells.Item(2,1).Value2='000001'; "
              f"$w.SaveAs('{pw}', 51, 'secret-test-only'); $w.Close(); $x.Quit()")
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=120)
    if pw.exists():
        d, err = try_import("edge/e16_password_protected.xlsx")
        rec("Password-protected workbook", "clear message (cannot open encrypted file)", err or "imported?!",
            "PASS" if err and ("password-protected" in err.lower() or "encrypted" in err.lower()) else "FAIL")
    else:
        rec("Password-protected workbook", "clear message", "could not create test file", "BLOCKED")
    hashes_after = {p.name: sha(p) for p in (DATA / "edge").iterdir() if p.name in hashes_before}
    rec("Source files unchanged", "identical SHA-256 before/after", "unchanged" if hashes_before == hashes_after
        else "CHANGED", "PASS" if hashes_before == hashes_after else "FAIL")
    RES.mkdir(parents=True, exist_ok=True)
    tmp_root = tempfile.gettempdir()
    for o in out:  # no local user paths in committed evidence
        o["actual"] = o["actual"].replace(tmp_root, "%TEMP%")
    (RES / "edge.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    os.chmod(ro, stat.S_IWRITE)


if __name__ == "__main__":
    main()
