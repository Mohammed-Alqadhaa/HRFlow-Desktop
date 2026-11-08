"""Payroll column mapping safety (release gate 2). All data is synthetic.

The mapping is safety-critical: suggestions are deterministic, the gross total is identified
separately from its components, conflicting or missing mappings block the run, and ambiguous or
unusual ones need an explicit confirmation tied to the exact mapping and file schemas.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from hrflow.app.tasks import TASKS, TaskInputs, payroll_review, run_task, suggest_mapping
from hrflow.core.errors import ConfigError
from tests.conftest import make_ds

SLOTS = {s.id: s for s in TASKS["payroll"].slots}

EN = ["Employee ID", "Employee Name", "Basic Salary", "Housing Allowance", "Transport Allowance",
      "Overtime Hours", "Overtime Amount", "Gross Pay", "Employment Status"]  # fmt: skip
AR = ["رقم الموظف", "اسم الموظف", "الراتب الأساسي", "بدل السكن", "بدل النقل",
      "ساعات العمل الإضافي", "مبلغ العمل الإضافي", "إجمالي الراتب", "حالة الموظف"]  # fmt: skip


def _rows(n: int = 30, bad_gross: int = 1) -> list[list[str]]:
    rows = []
    for i in range(n):
        basic, housing, transport = (
            Decimal(8000 + i * 10) + Decimal("0.10"),
            Decimal("2000.20"),
            Decimal("500"),
        )
        hours = i % 4
        ot = Decimal(hours) * Decimal("62.55")
        gross = basic + housing + transport + ot
        if i < bad_gross:
            gross += Decimal("0.01")
        rows.append([f"{1000 + i:05d}", f"Emp {i}", str(basic), str(housing), str(transport), str(hours),
                     str(ot), str(gross), "Active"])  # fmt: skip
    return rows


def _inputs(
    cur, mapping=None, previous=None, overtime=None, ot_map=None, master=None, extra=None
) -> TaskInputs:
    t = TaskInputs(datasets={"current": [cur]})
    t.mapping["current"] = mapping if mapping is not None else suggest_mapping(SLOTS["current"], cur)
    if previous is not None:
        t.datasets["previous"] = [previous]
    if overtime is not None:
        t.datasets["overtime"] = [overtime]
        t.mapping["overtime"] = ot_map if ot_map is not None else suggest_mapping(SLOTS["overtime"], overtime)
    if master is not None:
        t.datasets["master"] = [master]
        t.mapping["master"] = suggest_mapping(SLOTS["master"], master)
    t.options = {"change_threshold_pct": "10", "max_decimals": 2}
    t.extra = extra or {}
    return t


def _keys(review, level=None):
    return [i.key for i in review.issues if level is None or i.level == level]


# ------------------------------------------------------------------ standard English / Arabic / mixed
def test_standard_english_payroll_suggestion_is_safe():
    cur = make_ds(EN, _rows())
    m = suggest_mapping(SLOTS["current"], cur)
    assert m["employee_id"] == "Employee ID" and m["name"] == "Employee Name"
    assert m["amount_columns"] == ["Basic Salary", "Housing Allowance", "Transport Allowance"]
    assert m["gross"] == "Gross Pay" and "Gross Pay" not in m["amount_columns"]  # total kept separate
    assert m["components"] == ["Basic Salary", "Housing Allowance", "Transport Allowance", "Overtime Amount"]
    assert m["overtime_hours"] == "Overtime Hours" and m["overtime_amount"] == "Overtime Amount"
    assert m["status"] == "Employment Status"
    review = payroll_review(_inputs(cur))
    assert not review.blocked and not review.needs_confirmation
    assert "map.info.formula" in _keys(review, "info")


def test_common_arabic_payroll_headers():
    cur = make_ds(AR, _rows())
    m = suggest_mapping(SLOTS["current"], cur)
    assert m["employee_id"] == "رقم الموظف" and m["gross"] == "إجمالي الراتب"
    assert m["amount_columns"] == ["الراتب الأساسي", "بدل السكن", "بدل النقل"]
    assert m["components"] == ["الراتب الأساسي", "بدل السكن", "بدل النقل", "مبلغ العمل الإضافي"]
    assert m["overtime_hours"] == "ساعات العمل الإضافي" and m["status"] == "حالة الموظف"
    assert not payroll_review(_inputs(cur)).needs_confirmation


def test_mixed_arabic_english_headers_and_variants():
    cols = ["Emp No.", "الاسم", "Basic Pay", "بدل سكن", "Transportation Allowance", "OT Hrs", "OT Amount",
            "Total Earnings", "حالة التوظيف"]  # fmt: skip
    m = suggest_mapping(SLOTS["current"], make_ds(cols, _rows()))
    assert m["employee_id"] == "Emp No." and m["name"] == "الاسم"
    assert m["amount_columns"] == ["Basic Pay", "بدل سكن", "Transportation Allowance"]
    assert (
        m["gross"] == "Total Earnings"
        and m["overtime_hours"] == "OT Hrs"
        and m["overtime_amount"] == "OT Amount"
    )


def test_reordered_columns_give_the_same_mapping_and_fingerprint():
    a = make_ds(EN, _rows())
    order = [8, 7, 6, 5, 4, 3, 2, 1, 0]
    b = make_ds([EN[i] for i in order], [[r[i] for i in order] for r in _rows()])
    assert suggest_mapping(SLOTS["current"], a) == suggest_mapping(SLOTS["current"], b)


# ------------------------------------------------------------------ gross vs components
def test_gross_and_components_compared_together_needs_confirmation():
    cur = make_ds(EN, _rows())
    m = suggest_mapping(SLOTS["current"], cur)
    m["amount_columns"] = ["Basic Salary", "Gross Pay"]  # the rc.4 suggestion
    t = _inputs(cur, m)
    review = payroll_review(t)
    assert _keys(review, "confirm") == ["map.confirm.total_and_components"]
    with pytest.raises(ConfigError) as err:
        run_task("payroll", t)
    assert err.value.key == "err.mapping_unconfirmed"
    t.extra["mapping_confirmed"] = review.fingerprint  # explicit confirmation -> runs
    res = run_task("payroll", t)
    assert ("rule.mapping_check", "rule.mapping_check_confirmed") in res.rules


def test_gross_inside_its_own_components_is_blocked():
    cur = make_ds(EN, _rows())
    m = suggest_mapping(SLOTS["current"], cur)
    m["components"] = [*m["components"], "Gross Pay"]
    t = _inputs(cur, m)
    assert "map.block.total_in_components" in _keys(payroll_review(t), "block")
    with pytest.raises(ConfigError) as err:
        run_task("payroll", t)
    assert err.value.key == "err.mapping_blocked"


def test_components_not_suggested_when_the_file_does_not_support_the_formula():
    rows = _rows()
    for r in rows:  # gross includes an unlisted allowance -> formula holds in 0 % of rows
        r[7] = str(Decimal(r[7]) + Decimal(300))
    cur = make_ds(EN, rows)
    m = suggest_mapping(SLOTS["current"], cur)
    assert m["components"] == [] and m["gross"] == "Gross Pay"
    assert "map.info.no_components" in _keys(payroll_review(_inputs(cur)))
    m["components"] = ["Basic Salary", "Housing Allowance", "Transport Allowance", "Overtime Amount"]
    review = payroll_review(_inputs(cur, m))
    issue = next(i for i in review.confirmations if i.key == "map.confirm.formula")
    assert issue.params["pct"] == "0.0"


# ------------------------------------------------------------------ similarly named fields / ambiguity
def test_two_gross_like_columns_are_ambiguous():
    cols = [*EN, "Gross Salary"]
    cur = make_ds(cols, [[*r, r[7]] for r in _rows()])
    review = payroll_review(_inputs(cur))
    amb = [i for i in review.confirmations if i.key == "map.confirm.ambiguous"]
    assert amb and amb[0].params["others"] in ("Gross Salary", "Gross Pay")


def test_two_employee_number_columns_are_ambiguous():
    cols = ["Employee ID", "Employee Number", *EN[1:]]
    cur = make_ds(cols, [[r[0], "E" + r[0], *r[1:]] for r in _rows()])
    review = payroll_review(_inputs(cur))
    assert any(
        i.key == "map.confirm.ambiguous" and i.params["role"] == "role.employee_id"
        for i in review.confirmations
    )


def test_multiple_salary_columns_keep_the_best_match():
    cols = ["Employee ID", "Basic Salary", "Salary Advance", "Gross Pay"]
    rows = [[f"{i}", "5000", "250", "5000"] for i in range(25)]
    m = suggest_mapping(SLOTS["current"], make_ds(cols, rows))
    assert m["amount_columns"] == ["Basic Salary"]


# ------------------------------------------------------------------ missing / duplicate assignments
def test_missing_employee_id_is_blocked_with_an_explanation():
    cols = ["Name", "Basic Salary", "Gross Pay"]
    cur = make_ds(cols, [["A", "5000", "5000"]])
    t = _inputs(cur)
    assert t.mapping["current"]["employee_id"] is None
    review = payroll_review(t)
    assert "map.block.no_employee_id" in _keys(review, "block")
    assert "every check is per employee" in review.blocks[0].message("en")


def test_duplicate_assignment_is_blocked():
    cur = make_ds(EN, _rows())
    m = suggest_mapping(SLOTS["current"], cur)
    m["overtime_amount"] = "Gross Pay"  # same column as the gross total
    m["amount_columns"] = [*m["amount_columns"], "Employee ID"]
    m["components"] = [*m["components"], "Overtime Hours"]
    keys = _keys(payroll_review(_inputs(cur, m)), "block")
    assert keys.count("map.block.same_column") == 2 and "map.block.hours_as_money" in keys


def test_overtime_approval_columns_recognised_or_blocked_when_missing():
    cur = make_ds(EN, _rows())
    ot = make_ds(["Employee ID", "Approved Hours", "Approved Amount", "Month"],
                 [["01000", "0", "0", "2026-10"]], "overtime.xlsx")  # fmt: skip
    assert suggest_mapping(SLOTS["overtime"], ot) == {
        "employee_id": "Employee ID", "overtime_hours": "Approved Hours", "overtime_amount": "Approved Amount"}  # fmt: skip
    ar = make_ds(["رقم الموظف", "الساعات المعتمدة", "المبلغ المعتمد"], [["01000", "0", "0"]], "ot_ar.xlsx")
    assert suggest_mapping(SLOTS["overtime"], ar)["overtime_amount"] == "المبلغ المعتمد"
    unknown = make_ds(["Employee ID", "Qty", "Value"], [["01000", "1", "2"]], "ot2.xlsx")
    t = _inputs(cur, overtime=unknown)
    assert "map.block.overtime_nothing" in _keys(payroll_review(t), "block")
    m = suggest_mapping(SLOTS["current"], cur)
    m["overtime_hours"] = m["overtime_amount"] = None
    t = _inputs(cur, m, overtime=ot)
    assert "map.block.overtime_no_pair" in _keys(payroll_review(t), "block")


def test_previous_payroll_without_id_or_amount_columns():
    cur = make_ds(EN, _rows())
    prev = make_ds(["Emp", "Basic Salary"], [["01000", "8000"]], "prev.xlsx")
    review = payroll_review(_inputs(cur, previous=prev))
    assert "map.block.previous_no_id" in _keys(review, "block")
    prev2 = make_ds(["Employee ID", "Basic Salary"], [["01000", "8000"]], "prev.xlsx")
    review = payroll_review(_inputs(cur, previous=prev2))
    issue = next(i for i in review.confirmations if i.key == "map.confirm.not_in_previous")
    assert issue.params["columns"] == "Housing Allowance, Transport Allowance"


# ------------------------------------------------------------------ renamed columns / saved workflow
def test_renamed_column_in_a_saved_mapping_cannot_run():
    old = make_ds(EN, _rows())
    saved = suggest_mapping(SLOTS["current"], old)
    renamed = [c if c != "Gross Pay" else "Gross Salary" for c in EN]
    new = make_ds(renamed, _rows())
    review = payroll_review(_inputs(new, dict(saved)))
    assert any(
        i.key == "map.block.column_missing" and i.params["column"] == "Gross Pay" for i in review.blocks
    )
    with pytest.raises(ConfigError):
        run_task("payroll", _inputs(new, dict(saved)))


def test_confirmation_survives_an_unchanged_schema_but_not_a_changed_one():
    cur = make_ds(EN, _rows())
    m = suggest_mapping(SLOTS["current"], cur)
    m["amount_columns"] = ["Basic Salary", "Gross Pay"]
    fp = payroll_review(_inputs(cur, m)).fingerprint
    next_month = make_ds(EN, _rows(40, bad_gross=3))  # same layout, new values
    assert payroll_review(_inputs(next_month, dict(m))).confirmed_by(fp)
    run_task("payroll", _inputs(next_month, dict(m), extra={"mapping_confirmed": fp}))
    changed = make_ds([*EN, "Bonus"], [[*r, "0"] for r in _rows()])  # new column -> review again
    assert not payroll_review(_inputs(changed, dict(m))).confirmed_by(fp)


# ------------------------------------------------------------------ values
def test_text_column_chosen_as_amount_is_blocked_and_some_invalid_values_reported():
    cur = make_ds(EN, _rows())
    m = suggest_mapping(SLOTS["current"], cur)
    m["amount_columns"] = ["Employee Name"]
    m["name"] = None
    assert "map.block.not_numeric" in _keys(payroll_review(_inputs(cur, m)), "block")
    rows = _rows()
    rows[3][2] = "8,5OO"  # letter O instead of zero
    cur2 = make_ds(EN, rows)
    t = _inputs(cur2)
    assert "map.info.some_text" in _keys(payroll_review(t), "info")
    res = run_task("payroll", t)
    bad = res.findings_by_code("PAYROLL_INVALID_AMOUNT")
    assert [(f.row, f.column, f.value) for f in bad] == [(5, "Basic Salary", "8,5OO")]


def test_mostly_text_amount_column_needs_confirmation():
    rows = _rows()
    for r in rows[:20]:
        r[4] = "n/a"
    review = payroll_review(_inputs(make_ds(EN, rows)))
    assert any(
        i.key == "map.confirm.mostly_text" and i.params["column"] == "Transport Allowance"
        for i in review.confirmations
    )


def test_exact_decimal_calculations():
    cols = ["Employee ID", "Basic Salary", "Housing Allowance", "Gross Pay"]
    rows = [["1", "1000.10", "200.20", "1200.30"],  # exact in Decimal (0.1 + 0.2 issue in floats)
            ["2", "1000.10", "200.20", "1200.31"],  # off by one fils
            ["3", "1250000.75", "0.25", "1250001.00"]]  # fmt: skip
    rows += [[str(i), "100", "0", "100"] for i in range(4, 30)]
    cur = make_ds(cols, rows)
    t = _inputs(cur)
    assert t.mapping["current"]["components"] == ["Basic Salary", "Housing Allowance"]
    res = run_task("payroll", t)
    mism = res.findings_by_code("PAYROLL_TOTAL_MISMATCH")
    assert [(f.key, f.params["expected"], f.params["actual"], f.params["difference"]) for f in mism] == [
        ("2", "1200.30", "1200.31", "0.01")
    ]
    totals = {r[0]: r for r in res.output("out.column_totals").iter_rows()}
    assert Decimal(totals["Basic Salary"][2]) == Decimal("1000.10") * 2 + Decimal("1250000.75") + 2600
    assert Decimal(totals["Housing Allowance"][2]) == Decimal("400.65")
