"""Run every task through the registry on the shipped synthetic example files."""

from collections import Counter

import pytest

from hrflow.app.tasks import TASKS, TaskInputs, run_task, suggest_mapping
from hrflow.importers import ImportRequest, load
from hrflow.reports.exporter import export_result


def inputs(task, slots, **options):
    spec = TASKS[task]
    t = TaskInputs(options={o.id: o.default for o in spec.options})
    t.options.update(options)
    for s in spec.slots:
        if s.id in slots:
            dss = slots[s.id] if isinstance(slots[s.id], list) else [slots[s.id]]
            t.datasets[s.id] = dss
            t.mapping[s.id] = suggest_mapping(s, dss[0])
    return t


@pytest.fixture(scope="module")
def ds(examples):
    names = {
        "master": "employees_master.xlsx",
        "att": "attendance_october.xlsx",
        "daily": "attendance_daily.csv",
        "shifts": "shift_schedule.xlsx",
        "leave": "leave_records.xlsx",
        "prev": "payroll_september.xlsx",
        "cur": "payroll_october.csv",
        "ot": "approved_overtime.xlsx",
        "docs": "employee_documents.xlsx",
        "riy": "branch_riyadh.xlsx",
        "jed": "branch_jeddah.xlsx",
    }
    out = {k: load(examples / v) for k, v in names.items()}
    out["arabic"] = load(ImportRequest(str(examples / "staff_arabic_windows1256.csv"), encoding="cp1256"))
    return out


def codes(res):
    return Counter(f.code for f in res.findings)


def test_master_file_problems_are_found(ds):
    res = run_task("clean", inputs("clean", {"data": ds["master"]}))
    c = codes(res)
    for code in (
        "MISSING_ID",
        "INVALID_DATE",
        "INVALID_NUMBER",
        "DUPLICATE_ID",
        "EXACT_DUPLICATE_ROW",
        "CONFLICTING_RECORD",
        "DEPARTMENT_VARIANT",
    ):
        assert c[code] >= 1, code
    assert res.stats["input_records"] == 203 and res.stats["output_records"] == 202  # one empty row removed
    val = run_task("validate", inputs("validate", {"data": ds["master"]}, reference_date="2026-10-31"))
    vc = codes(val)
    assert vc["END_BEFORE_START"] >= 1 and vc["TERMINATED_WITHOUT_DATE"] >= 1 and vc["NEGATIVE_VALUE"] >= 1


def test_attendance_punch_log_with_leave(ds):
    t = inputs(
        "attendance",
        {"attendance": ds["att"], "leave": ds["leave"]},
        period_start="2026-10-01",
        period_end="2026-10-31",
    )
    res = run_task("attendance", t)
    c = codes(res)
    assert c["MISSING_CHECK_OUT"] > 0 and c["DUPLICATE_PUNCH"] > 0 and c["NO_PUNCHES"] > 0
    assert c["ATTENDANCE_ON_LEAVE"] + c["ABSENCE_COVERED_BY_LEAVE"] > 0
    assert res.complete


def test_attendance_daily_layout_with_schedule(ds):
    t = inputs(
        "attendance",
        {"attendance": ds["daily"], "schedule": ds["shifts"]},
        layout="daily",
        period_start="2026-10-01",
        period_end="2026-10-12",
        report_missing_days=False,
    )
    res = run_task("attendance", t)
    c = codes(res)
    assert c["LATE_ARRIVAL"] > 0 and c["EARLY_DEPARTURE"] > 0 and c["MISSING_CHECK_IN"] == 1


def test_leave_reconciliation(ds):
    res = run_task(
        "leave", inputs("leave", {"leave": ds["leave"], "attendance": ds["att"], "master": ds["master"]})
    )
    assert codes(res)["ATTENDANCE_DURING_LEAVE"] > 0


def test_payroll_precheck(ds):
    res = run_task(
        "payroll",
        inputs(
            "payroll",
            {"current": ds["cur"], "previous": ds["prev"], "overtime": ds["ot"], "master": ds["master"]},
        ),
    )
    c = codes(res)
    assert c["PAYROLL_UNEXPECTED_CHANGE"] > 0 and c["OVERTIME_NOT_APPROVED"] == 3


def test_compare_monthly_merge(ds):
    cmp_ = run_task("compare", inputs("compare", {"old": ds["prev"], "new": ds["cur"]}))
    assert cmp_.output("out.cell_changes").height > 0
    monthly = run_task("monthly", inputs("monthly", {"previous": ds["prev"], "current": ds["cur"]}))
    assert codes(monthly)["MONTHLY_SALARY_CHANGE"] > 0
    t = inputs("merge", {"files": [ds["riy"], ds["jed"]]})
    t.extra["key_columns"] = ["Emp No"]
    merged = run_task("merge", t)
    assert merged.output("out.merged_data").height == ds["riy"].height + ds["jed"].height
    assert codes(merged)["MERGE_DUPLICATE"] == 2


def test_expiry_and_department(ds):
    con = run_task("contracts", inputs("contracts", {"data": ds["master"]}, reference_date="2026-10-31"))
    assert codes(con)["CONTRACT_EXPIRED"] > 0
    docs = run_task("documents", inputs("documents", {"data": ds["docs"]}, reference_date="2026-10-31"))
    assert codes(docs)["DOC_EXPIRING"] > 0
    dep = run_task("department", inputs("department", {"data": ds["master"]}))
    assert codes(dep)["SENSITIVE_COLUMN_EXCLUDED"] >= 3


def test_arabic_legacy_csv_inspection(ds):
    res = run_task("inspect", inputs("inspect", {"data": ds["arabic"]}))
    assert res.stats["input_records"] == 30


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_every_task_exports(ds, tmp_path, lang):
    runs = {
        "inspect": {"data": ds["master"]},
        "clean": {"data": ds["master"]},
        "attendance": {"attendance": ds["daily"]},
        "payroll": {"current": ds["cur"], "previous": ds["prev"]},
        "contracts": {"data": ds["master"]},
        "department": {"data": ds["master"]},
    }
    for task, slots in runs.items():
        res = run_task(task, inputs(task, slots))
        for ext in (".xlsx", ".pdf", ".csv"):
            out = export_result(res, tmp_path / f"{task}_{lang}{ext}", lang)
            assert out.stat().st_size > 0
