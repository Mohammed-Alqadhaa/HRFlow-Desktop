"""Reconciliation engine: identity matching and field comparison (synthetic records only)."""

from __future__ import annotations

from typing import Any

from hrflow.core.models import Severity
from hrflow.reconcile.engine import DecisionContext, ReconResult, SourceTable, reconcile
from hrflow.reconcile.schema import SourceSpec, mask_id, name_tokens, norm_id, norm_status
from tests.conftest import make_ds

MASTER_COLS = [
    "Emp ID",
    "National ID",
    "Name",
    "Status",
    "Hire Date",
    "Department",
    "Basic Salary",
    "Housing",
]
GOV_COLS = ["Employee No", "ID Number", "Full Name", "Status", "Join Date", "Wage"]


def master(rows: list[list[Any]], **kw: Any) -> SourceTable:
    spec = SourceSpec(
        role="s1",
        name="HR master",
        system="hr_master",
        owner="internal",
        as_of=kw.pop("as_of", "2026-10-31"),
        ids={"employee_id": "Emp ID", "national_id": "National ID"},
        fields={"name": "Name", "status": "Status", "hire_date": "Hire Date", "department": "Department"},
        amounts={"basic": "Basic Salary", "housing": "Housing"},
        **kw,
    )
    return SourceTable(spec, make_ds(MASTER_COLS, rows, "master.xlsx").df, "master.xlsx")


def gov(rows: list[list[Any]], amount: str = "registered_wage", **kw: Any) -> SourceTable:
    spec = SourceSpec(
        role="s2",
        name="Insurance export",
        system="social_insurance",
        owner="external",
        as_of=kw.pop("as_of", "2026-10-31"),
        ids={"employee_id": "Employee No", "national_id": "ID Number"},
        fields={"name": "Full Name", "status": "Status", "hire_date": "Join Date"},
        amounts={amount: "Wage"},
        **kw,
    )
    return SourceTable(spec, make_ds(GOV_COLS, rows, "gov.xlsx").df, "gov.xlsx")


M1 = ["000214", "1000000001", "Lina Haddad", "Active", "2021-03-01", "Finance", "8500", "2125"]
G1 = ["000214", "1000000001", "Lina Haddad", "Active", "2021-03-01", "8500"]


def codes(res: ReconResult) -> list[str]:
    return sorted(f.code for f in res.findings)


def one(res: ReconResult, code: str):
    found = [f for f in res.findings if f.code == code]
    assert len(found) == 1, (code, codes(res))
    return found[0]


def test_identical_records_produce_no_findings():
    res = reconcile([master([M1]), gov([G1])], period_end="2026-10-31")
    assert res.findings == []
    assert res.stats["entities"] == 1 and res.stats["in_all"] == 1


def test_leading_zeros_are_significant_and_only_hinted():
    g = ["214", "", "Lina Haddad", "Active", "2021-03-01", "8500"]
    m = ["000214", "", *M1[2:]]
    res = reconcile([master([m]), gov([g])])
    assert res.stats["entities"] == 2 and res.stats["single_source"] == 2
    missing = [f for f in res.findings if f.code == "RECON_NOT_IN_SOURCE"]
    assert len(missing) == 2
    in_gov = next(f for f in missing if f.source == "Insurance export")
    assert in_gov.key == "000214" and in_gov.params["hint"] == "leading_zeros"
    assert in_gov.params["hint_key"] == "214"


def test_names_never_link_records():
    m = ["E100", "", "Sara Nasser", "Active", "2020-01-01", "Sales", "5000", "1250"]
    g = ["E777", "", "Sara Nasser", "Active", "2020-01-01", "5000"]
    res = reconcile([master([m]), gov([g])])
    assert res.stats["entities"] == 2
    f = next(f for f in res.findings if f.code == "RECON_NOT_IN_SOURCE" and f.key == "E100")
    assert f.params["hint"] == "same_name"  # offered as a hint, not applied


def test_similar_names_with_different_ids_stay_separate():
    rows_m = [
        ["E1", "1000000001", "Mohammed Ali", "Active", "2020-01-01", "IT", "5000", "1250"],
        ["E2", "1000000002", "Mohammed Ali", "Active", "2021-01-01", "IT", "6000", "1500"],
    ]
    rows_g = [
        ["E1", "1000000001", "Mohammed Ali", "Active", "2020-01-01", "5000"],
        ["E2", "1000000002", "Mohammed Ali", "Active", "2021-01-01", "6000"],
    ]
    res = reconcile([master(rows_m), gov(rows_g, amount="basic")])
    assert res.findings == [] and res.stats["entities"] == 2


def test_different_pay_definitions_are_not_compared():
    g = [*G1[:5], "7500"]  # registered wage 7,500 vs basic 8,500: different meanings
    res = reconcile([master([M1]), gov([g])])
    assert res.findings == []


def test_equivalent_definitions_disagreeing_create_one_finding_without_a_verdict():
    g = [*G1[:5], "7,500.00"]
    res = reconcile([master([M1]), gov([g], amount="basic")])
    f = one(res, "RECON_AMOUNT_MISMATCH")
    assert f.key == "000214" and f.column == "amount:basic"
    assert f.params["values"] == {"s1": "8500", "s2": "7,500.00"}
    assert f.params["columns"] == {"s1": "Basic Salary", "s2": "Wage"}
    assert f.value == "s1=8500|s2=7500"  # formatting does not change the signature
    assert f.params["difference"] == "1000"


def test_amount_tolerance():
    g = [*G1[:5], "8500.40"]
    assert codes(reconcile([master([M1]), gov([g], amount="basic")])) == ["RECON_AMOUNT_MISMATCH"]
    assert reconcile([master([M1]), gov([g], amount="basic")], {"amount_tolerance": "0.5"}).findings == []


def test_user_rule_compares_registered_wage_with_basic_plus_housing():
    rule = {"amount_rules": [{"left": "registered_wage", "right": ["basic", "housing"]}]}
    ok = [*G1[:5], "10625"]
    assert reconcile([master([M1]), gov([ok])], rule).findings == []
    bad = [*G1[:5], "8500"]
    f = one(reconcile([master([M1]), gov([bad])], rule), "RECON_AMOUNT_RULE_MISMATCH")
    assert f.params["entries"] == [["s1", "basic+housing", "10625"], ["s2", "registered_wage", "8500"]]


def test_status_conflict_and_status_explained_by_snapshot_dates():
    g = [*G1[:3], "Terminated", *G1[4:]]
    res = reconcile([master([M1]), gov([g])])
    f = one(res, "RECON_STATUS_CONFLICT")
    assert f.severity == Severity.REVIEW and f.params["classes"] == {"s1": "active", "s2": "inactive"}
    # the inactive source was exported later, but no termination date is on record: the dates are
    # shown with the conflict, they do not explain it away
    res = reconcile([master([M1], as_of="2026-09-30"), gov([g], as_of="2026-10-31")])
    f = one(res, "RECON_STATUS_CONFLICT")
    assert f.params["as_of"] == {"s1": "2026-09-30", "s2": "2026-10-31"}


def _hr(rows, as_of):
    cols = ["Emp ID", "Status", "Termination Date"]
    spec = SourceSpec(
        role="s1",
        name="HR master",
        as_of=as_of,
        ids={"employee_id": "Emp ID"},
        fields={"status": "Status", "termination_date": "Termination Date"},
    )
    return SourceTable(spec, make_ds(cols, rows).df)


def _other(role, name, rows, as_of):
    spec = SourceSpec(
        role=role, name=name, as_of=as_of, ids={"employee_id": "Emp ID"}, fields={"status": "Status"}
    )
    return SourceTable(spec, make_ds(["Emp ID", "Status"], rows).df)


def test_termination_between_two_exports_is_information_and_explains_the_absence():
    hr = _hr([["E1", "Terminated", "2026-10-25"], ["E2", "Active", ""]], "2026-10-31")
    older = _other("s2", "Insurance export", [["E1", "Active"], ["E2", "Active"]], "2026-10-20")
    newer = _other("s3", "Contracts", [["E2", "Active"]], "2026-10-31")  # E1 rightly not listed any more
    res = reconcile([hr, older, newer])
    f = one(res, "RECON_STATUS_TIMING")
    assert f.severity == Severity.INFO and f.key == "E1" and f.params["termination_date"] == "2026-10-25"
    assert codes(res) == ["RECON_STATUS_TIMING"] and res.stats["explained_inactive"] == 1
    # the older export called the employee inactive while the newer one says active: a real conflict
    hr = _hr([["E1", "Active", ""]], "2026-10-31")
    older = _other("s2", "Insurance export", [["E1", "Excluded"]], "2026-10-20")
    assert codes(reconcile([hr, older])) == ["RECON_STATUS_CONFLICT"]
    # absent from an export that is older than the leaving: that export should still list them
    hr = _hr([["E1", "Terminated", "2026-10-25"], ["E2", "Active", ""]], "2026-10-31")
    old_contracts = _other("s3", "Contracts", [["E2", "Active"]], "2026-10-10")
    older = _other("s2", "Insurance export", [["E1", "Active"], ["E2", "Active"]], "2026-10-20")
    res = reconcile([hr, older, old_contracts])
    assert one(res, "RECON_NOT_IN_SOURCE").source == "Contracts"


def test_arabic_status_and_headers():
    cols = ["رقم الموظف", "الاسم", "الحالة", "القسم"]
    ar = SourceTable(
        SourceSpec(
            role="s2",
            name="ملف الموارد البشرية",
            ids={"employee_id": "رقم الموظف"},
            fields={"name": "الاسم", "status": "الحالة", "department": "القسم"},
        ),
        make_ds(cols, [["٠٠٠٢١٤", "لينا حداد", "نشط", "المالية"]], "ar.xlsx").df,
    )
    m = ["000214", "", "Lina Haddad", "Active", "2021-03-01", "المالية", "8500", "2125"]
    res = reconcile([master([m]), ar])
    assert res.findings == [] and res.stats["in_all"] == 1  # Arabic-Indic digits, Arabic status word
    m[5] = "Finance"
    f = one(reconcile([master([m]), ar]), "RECON_TEXT_MISMATCH")
    assert f.severity == Severity.WARNING and f.params["values"] == {"s1": "Finance", "s2": "المالية"}
    eq = {"equivalents": {"department": [["Finance", "المالية"]]}}
    assert reconcile([master([m]), ar], eq).findings == []


def test_duplicate_identifier_is_reported_once_and_not_compared():
    dup = [M1, [*M1[:6], "9999", "2125"]]
    res = reconcile([master(dup), gov([[*G1[:5], "1"]], amount="basic")])
    f = one(res, "RECON_DUPLICATE_ID")
    assert f.params["rows"] == [2, 3] and f.key == "000214" and f.source == "HR master"
    assert codes(res) == ["RECON_DUPLICATE_ID"]  # which row is right is unknown: nothing is compared
    assert res.stats["entities"] == 1 and res.stats["in_all"] == 1  # still one employee, present in both


def test_missing_identifier_is_a_case_and_never_matched():
    m = ["", "", "No Id Person", "Active", "2022-01-01", "Ops", "4000", "1000"]
    res = reconcile([master([M1, m]), gov([G1])])
    f = one(res, "RECON_MISSING_IDENTIFIER")
    assert f.row == 3 and f.key is None and f.source == "HR master"
    assert res.stats["no_identifier"] == 1 and res.stats["entities"] == 1


def test_identity_conflict_is_held_until_decided():
    g = ["000214", "1000000999", "Lina Haddad", "Active", "2021-03-01", "7000"]
    tables = [master([M1]), gov([g], amount="basic")]
    res = reconcile(tables)
    f = one(res, "RECON_IDENTITY_CONFLICT")
    assert codes(res) == ["RECON_IDENTITY_CONFLICT"]  # no pay comparison while the identity is open
    assert f.key == "000214" and f.params["linkable"] and f.params["kind"] == "key_conflict"
    assert "1000000999" not in f.value and mask_id("1000000999") in f.value  # never the full ID
    # decision: the same person -> compared
    res = reconcile(tables, context=DecisionContext(links={"000214": (f.value, "link")}))
    assert codes(res) == ["RECON_AMOUNT_MISMATCH", "RECON_IDENTITY_CONFLICT"]
    # decision: different people -> each is missing from the other source
    res = reconcile(tables, context=DecisionContext(links={"000214": (f.value, "separate")}))
    assert codes(res) == ["RECON_IDENTITY_CONFLICT", "RECON_NOT_IN_SOURCE", "RECON_NOT_IN_SOURCE"]
    assert {x.key for x in res.findings if x.code == "RECON_NOT_IN_SOURCE"} == {"000214", "000214~s2"}
    # a decision made on other identifiers no longer applies
    res = reconcile(tables, context=DecisionContext(links={"000214": ("s1=old", "link")}))
    assert codes(res) == ["RECON_IDENTITY_CONFLICT"]


def test_one_record_matching_two_records_is_ambiguous_and_cannot_be_linked():
    rows_m = [
        ["E1", "1000000001", "A One", "Active", "2020-01-01", "IT", "5000", "1250"],
        ["E2", "1000000002", "B Two", "Active", "2020-01-01", "IT", "5000", "1250"],
    ]
    g = ["E1", "1000000002", "A One", "Active", "2020-01-01", "5000"]
    res = reconcile([master(rows_m), gov([g])])
    f = one(res, "RECON_IDENTITY_CONFLICT")
    assert f.params["kind"] == "multi_record" and not f.params["linkable"]
    assert codes(res) == ["RECON_IDENTITY_CONFLICT"]
    res = reconcile([master(rows_m), gov([g])], context=DecisionContext(links={f.key: (f.value, "link")}))
    assert codes(res) == ["RECON_IDENTITY_CONFLICT"]  # a link is refused for this kind


def test_presence_rules_status_and_snapshot_aware():
    left = ["E9", "", "Gone Person", "Terminated", "2019-01-01", "Ops", "4000", "1000"]
    res = reconcile([master([M1, left]), gov([G1])])
    assert res.findings == [] and res.stats["explained_inactive"] == 1
    new = ["E10", "", "New Hire", "Active", "2026-10-20", "Ops", "4000", "1000"]
    res = reconcile([master([M1, new]), gov([G1], as_of="2026-09-30")])
    f = one(res, "RECON_NOT_IN_SOURCE_TIMING")
    assert f.severity == Severity.INFO and f.key == "E10"
    res = reconcile([master([M1, new]), gov([G1])])  # same export date: a real gap
    assert one(res, "RECON_NOT_IN_SOURCE").source == "Insurance export"


def test_partial_coverage_source_does_not_report_missing_employees():
    other = ["E5", "", "Other Person", "Active", "2020-01-01", "Ops", "4000", "1000"]
    res = reconcile([master([M1, other]), gov([G1], coverage="partial")])
    assert res.findings == []
    extra = ["E77", "", "Only There", "Active", "2020-01-01", "1"]
    res = reconcile([master([M1]), gov([G1, extra], coverage="partial")])
    assert one(res, "RECON_NOT_IN_SOURCE").source == "HR master"  # the full source still must have them


def test_wrong_identifier_column_is_flagged_instead_of_flooding():
    rows_m = [[f"E{i:04d}", "", f"P {i}", "Active", "2020-01-01", "Ops", "4000", "1000"] for i in range(40)]
    rows_g = [[f"X{i}", "", f"P {i}", "Active", "2020-01-01", "4000"] for i in range(40)]
    res = reconcile([master(rows_m), gov(rows_g)])
    assert codes(res) == ["RECON_MAPPING_SUSPECT", "RECON_MAPPING_SUSPECT"]
    assert res.stats["suppressed_presence"] == 80
    res = reconcile([master(rows_m), gov(rows_g)], context=DecisionContext(confirmed_sources={"s1", "s2"}))
    assert sum(1 for f in res.findings if f.code == "RECON_NOT_IN_SOURCE") == 80


def test_date_mismatch_and_unreadable_dates():
    g = [*G1[:4], "2021-04-01", "8500"]
    f = one(reconcile([master([M1]), gov([g])]), "RECON_DATE_MISMATCH")
    assert f.value == "s1=2021-03-01|s2=2021-04-01"
    g = [*G1[:4], "01/03/2021", "8500"]  # day/month order cannot be proven: reported, not guessed
    res = reconcile([master([M1]), gov([g])])
    f = one(res, "RECON_UNPARSED_VALUES")
    assert f.params["count"] == 1 and f.source == "Insurance export"
    t = gov([g], date_format="dmy")
    assert reconcile([master([M1]), t]).findings == []


def test_name_mismatch_flags_a_doubtful_link_but_tolerates_transliteration():
    g = [*G1[:2], "Lina Hadad", *G1[3:]]
    assert reconcile([master([M1]), gov([g])]).findings == []
    g = [*G1[:2], "Omar Saleh", *G1[3:]]
    f = one(reconcile([master([M1]), gov([g])]), "RECON_NAME_MISMATCH")
    assert "Omar" not in f.value and "Lina" not in f.value  # names are not stored in the case value
    g = [*G1[:2], "لينا حداد", *G1[3:]]  # another script: not compared
    assert reconcile([master([M1]), gov([g])]).findings == []


def test_contract_checks():
    cols = ["Emp ID", "Status", "Contract Start", "Contract End"]
    spec = SourceSpec(
        role="s1",
        name="Contracts",
        ids={"employee_id": "Emp ID"},
        fields={"status": "Status", "contract_start": "Contract Start", "contract_end": "Contract End"},
    )
    rows = [
        ["E1", "Active", "2025-01-01", "2026-06-30"],  # ended before the period end
        ["E2", "Active", "2026-12-01", "2027-11-30"],  # starts later
        ["E3", "Terminated", "2024-01-01", "2025-01-01"],  # left: not reported
        ["E4", "Active", "2026-01-01", "2026-12-31"],
    ]
    t = SourceTable(spec, make_ds(cols, rows).df)
    res = reconcile([t], period_end="2026-10-31")
    assert codes(res) == ["RECON_CONTRACT_EXPIRED", "RECON_CONTRACT_FUTURE"]
    assert one(res, "RECON_CONTRACT_EXPIRED").key == "E1"
    assert "date" not in one(res, "RECON_CONTRACT_EXPIRED").params  # "date" would become an attendance day


def test_three_sources_and_alt_key_links_only_by_explicit_name():
    cols = ["Sub No", "Wage"]

    def third(alt_key: str) -> SourceTable:
        return SourceTable(
            SourceSpec(
                role="s3", name="Third", ids={"alt_id": "Sub No"}, alt_key=alt_key, amounts={"basic": "Wage"}
            ),
            make_ds(cols, [["55001", "9000"]]).df,
        )

    m = master([M1])
    m.df = m.df.with_columns(__import__("polars").lit("55001").alias("Insurance No"))
    m.spec.ids["alt_id"] = "Insurance No"
    m.spec.alt_key = "insurance"
    opts = {"match_keys": ["employee_id", "national_id", "alt_id"]}
    res = reconcile([m, gov([G1], amount="basic"), third("insurance")], opts)
    assert one(res, "RECON_AMOUNT_MISMATCH").params["values"] == {"s1": "8500", "s2": "8500", "s3": "9000"}
    res = reconcile([m, gov([G1], amount="basic"), third("other")], opts)  # different namespace: no link
    assert "RECON_AMOUNT_MISMATCH" not in codes(res)
    assert res.stats["entities"] == 2


def test_normalisers():
    assert norm_id(" ٠٠٠٢١٤ ") == "000214" and norm_id("e-12 ") == "E-12" and norm_id("  ") is None
    assert norm_status("على رأس العمل") == "active" and norm_status("Probation") == "other:probation"
    assert name_tokens("Mohammed Al-Qahtani") == name_tokens("Mohammad Alqahtani")
    assert mask_id("1087654321").startswith("•••4321·") and "108765" not in mask_id("1087654321")


def test_keeping_records_apart_only_detaches_the_contradicting_record():
    # a third source knows E1 only by employee number: it stays with the master record
    third = SourceTable(
        SourceSpec(role="s3", name="Payroll", ids={"employee_id": "Emp No"}, amounts={"basic": "Basic"}),
        make_ds(["Emp No", "Basic"], [["000214", "8500"]]).df,
    )
    g = ["000214", "1000000999", "Someone Else", "Active", "2021-03-01", "7000"]
    tables = [master([M1]), gov([g], amount="basic"), third]
    f = one(reconcile(tables), "RECON_IDENTITY_CONFLICT")
    res = reconcile(tables, context=DecisionContext(links={"000214": (f.value, "separate")}))
    by_key = {e.key: sorted(e.rows) for e in res.entities}
    assert by_key == {"000214": ["s1", "s3"], "000214~s2": ["s2"]}
    missing = sorted((x.key, x.source) for x in res.findings if x.code == "RECON_NOT_IN_SOURCE")
    assert missing == [
        ("000214", "Insurance export"),
        ("000214~s2", "HR master"),
        ("000214~s2", "Payroll"),
    ]
    assert "RECON_AMOUNT_MISMATCH" not in codes(res)  # 8500 = 8500; the 7000 belongs to the other person


def test_a_source_that_lists_only_some_employees_does_not_count_as_a_gap():
    other = ["E5", "", "Other Person", "Active", "2020-01-01", "Ops", "4000", "1000"]
    res = reconcile([master([M1, other]), gov([G1], coverage="partial")])
    assert res.stats["in_all"] == 1 and res.stats["single_source"] == 1 and res.stats["in_some"] == 0
    third = SourceTable(
        SourceSpec(role="s3", name="Payroll", ids={"employee_id": "Emp No"}),
        make_ds(["Emp No"], [["000214"], ["E5"]]).df,
    )
    res = reconcile([master([M1, other]), gov([G1], coverage="partial"), third])
    assert res.stats["in_all"] == 2 and res.stats["in_some"] == 0 and res.full_roles == ["s1", "s3"]
