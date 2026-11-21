"""Review decisions added by the Calm Ledger redesign (WP2).

* The reviewer may say which source of a wage-rule difference must be corrected (P-15). HRFlow never
  decides it: the option is only recorded when the reviewer chooses it, with a reason, and it adds a
  "check and correct" line to that source's action list without inventing a value.
* A source the user did not name is called by what it is ("Payroll"), not "Source 2".
"""

from __future__ import annotations

import pytest

from hrflow.i18n import set_language, tr
from hrflow.operations import cases as C
from hrflow.operations.model import Action, CaseState
from hrflow.reconcile.package import action_label, actions_for, conclusion_label
from tests.reconcile.helpers import make_recon
from tests.reconcile.test_service import run

RULE = {"amount_rules": [{"left": "registered_wage", "right": ["basic", "housing"]}]}


@pytest.fixture(autouse=True)
def _english():
    set_language("en")
    yield
    set_language("en")


def _rule_case(tmp_path):
    svc, op, ds = make_recon(tmp_path, options=RULE)
    run(svc, op, ds)
    case = next(
        c for c in svc.cases_for(op) if c.code == "RECON_AMOUNT_RULE_MISMATCH" and c.employee_key == "000107"
    )
    return svc, op, ds, case


def test_reviewer_names_the_source_to_correct(tmp_path):
    svc, op, _ds, case = _rule_case(tmp_path)
    assert case.employee_key == "000107" and case.critical
    roles = [e[0] for e in case.params["entries"]]
    assert "s3" in roles
    # a reason is required: the conclusion is the reviewer's, and it is written down
    with pytest.raises(C.DecisionError) as e:
        svc.decide(case.id, Action.CONFIRM, case.version, "", "Tester",
                   resolution="source_needs_correction", target_role="s3")  # fmt: skip
    assert e.value.key == "err.ops_reason_required"
    after = svc.decide(case.id, Action.CONFIRM, case.version, "GOSI wage not updated after the raise", "Tester",
                       resolution="source_needs_correction", target_role="s3")  # fmt: skip
    assert after.state == CaseState.CONFIRMED
    assert after.resolution == "source_needs_correction" and after.target_role == "s3"
    assert after.proposed_value is None  # no value is invented
    # the action list of that source, and only that one, gets the line
    cases = svc.cases_for(op)
    assert [c.id for c in actions_for("s3", cases)] == [case.id]
    assert case.id not in [c.id for c in actions_for("s1", cases)]
    assert action_label(after) == tr("rec.act.check_correct")
    assert conclusion_label(after) == tr("rec.res.source_needs_correction")


def test_a_source_outside_the_difference_cannot_be_named(tmp_path):
    svc, _op, _ds, case = _rule_case(tmp_path)
    other = "s4"  # no file in that slot
    with pytest.raises(C.DecisionError) as e:
        svc.decide(case.id, Action.CONFIRM, case.version, "x", "Tester",
                   resolution="source_needs_correction", target_role=other)  # fmt: skip
    assert e.value.key == "err.recon_choose_source"


def test_unnamed_sources_are_called_by_what_they_are(tmp_path):
    svc, op, _ds = make_recon(tmp_path)
    store = svc.store
    for role in ("s2", "s3"):
        m = store.mapping(op.id, role)
        m["_source"]["name"] = ""  # the user left the name empty
        store.save_mapping(op.id, role, m, store.confirmed_fp(op.id, role), "Tester")
    specs = svc.specs(op)
    assert specs["s1"].name == "HR master"  # a name the user typed stays
    assert specs["s2"].name == tr("rec.system_short.payroll") == "Payroll"
    assert specs["s3"].name == "Social insurance"
    set_language("ar")
    assert svc.specs(op)["s2"].name == "مسير الرواتب"
