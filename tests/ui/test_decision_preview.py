"""The woven decision preview and the confirmation seal in Employee review (Selvedge decisionPath/Seal).

Synthetic reconciliation files only. The preview shows what the picked answer would carry and nothing
before an answer is picked; the seal appears only after the store has recorded the decision.
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

from hrflow.i18n import set_language, tr
from hrflow.operations.model import CaseState
from hrflow.ui import motion
from hrflow.ui.decision import STRANDS, Seal
from hrflow.ui.recon_focus import amount_text

pytestmark = pytest.mark.timeout(240)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    motion.set_reduce_motion(True)
    yield
    motion.set_reduce_motion(False)
    set_language("en")
    app = QApplication.instance()
    if app is not None:
        app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)


def _amount_case(qtbot, tmp_path, monkeypatch, lang: str = "en"):
    from tests.ui.test_reconcile_ui import _setup

    w, page, ctl, _files = _setup(qtbot, tmp_path, monkeypatch, lang)
    for role in ("s1", "s2", "s3"):
        page.sources.cards[role].confirm.setChecked(True)
    page.show_stage("matching")
    page.matching.wage_rule.setChecked(True)
    QApplication.processEvents()
    page.matching.run_btn.click()
    qtbot.waitUntil(lambda: not page.busy(), timeout=60000)
    page.show_stage("review")
    QApplication.processEvents()
    case = next(c for c in ctl.recon.cases_for(ctl.op) if c.code == "RECON_AMOUNT_MISMATCH")
    page.review.show_only([case.id])
    QApplication.processEvents()
    return w, page, ctl, case


def _ends(pv, j: int) -> list[float]:
    """Where each thread of source ``j``'s bundle ends (the last y of its path)."""
    return [pv.weave.fibers[j * STRANDS + z].path.nums[-1] for z in range(STRANDS)]


def test_preview_follows_the_answer_and_never_preselects(qtbot, tmp_path, monkeypatch) -> None:
    w, page, _ctl, case = _amount_case(qtbot, tmp_path, monkeypatch)
    d = page.review.focus.details
    pv = d.preview
    assert pv is not None and pv.isVisibleTo(d)
    assert [s.role for s in pv.sources] == ["s1", "s2"]
    values = case.params["values"]
    assert [s.value for s in pv.sources] == [str(values["s1"]), str(values["s2"])]  # the recorded values
    # nothing is chosen in advance: no bundle reaches the value line, the value side says so
    assert pv.chosen == set() and pv.value.text() == tr("decision.no_value")
    assert all(abs(y - 44) > 20 for j in range(2) for y in _ends(pv, j))
    assert pv.state_label.text() == tr("decision.pending")
    assert not d.findChildren(Seal)
    # choosing "the HR master is right" carries its value: that bundle runs to the value line
    d.cards["right:s1"].radio.setChecked(True)
    QApplication.processEvents()
    assert pv.chosen == {0} and pv.value.text() == amount_text(str(values["s1"]))
    assert _ends(pv, 0) == [44.0 + z * 2 for z in range(STRANDS)]
    assert all(y >= 84 for y in _ends(pv, 1))  # the other source falls away
    assert all(f.opacity < 0.3 for f in pv.weave.fibers[STRANDS:])
    # the other answer redirects the paths to the other value
    d.cards["right:s2"].radio.setChecked(True)
    QApplication.processEvents()
    assert pv.chosen == {1} and pv.value.text() == amount_text(str(values["s2"]))
    # "both are right" carries no source value, and says so
    d.cards["both"].radio.setChecked(True)
    QApplication.processEvents()
    assert pv.chosen == set() and pv.value.text() == tr("decision.no_source")
    # still nothing recorded: no seal, still pending
    assert not d.findChildren(Seal) and pv.state_label.text() == tr("decision.pending")
    # hovering a bundle tells its source, value and the difference from the other source
    ev = d._preview_evidence(0)
    assert ev is not None and (tr("decision.ev.source"), pv.sources[0].name) in ev.facts
    assert any(a == tr("decision.ev.difference") for a, _b in ev.facts)
    w.close()


def test_seal_only_after_the_decision_is_recorded(qtbot, tmp_path, monkeypatch) -> None:
    w, page, ctl, case = _amount_case(qtbot, tmp_path, monkeypatch)
    focus = page.review.focus
    d = focus.details
    d.cards["right:s1"].radio.setChecked(True)
    QApplication.processEvents()
    assert not d.findChildren(Seal)
    # a refused save (stale version) records nothing and shows no seal
    from hrflow.operations.store import StaleVersionError

    real = ctl.recon.decide

    def stale(*a, **k):
        raise StaleVersionError("synthetic")

    monkeypatch.setattr(ctl.recon, "decide", stale)
    assert d.save() is False
    QApplication.processEvents()
    assert not [s for s in w.findChildren(Seal) if s.isVisible()]
    monkeypatch.setattr(ctl.recon, "decide", real)
    # recorded: the proposal stays on screen with the seal, marked as recorded and carrying the value
    page.review.show_only([case.id])
    QApplication.processEvents()
    d = focus.details
    d.cards["right:s1"].radio.setChecked(True)
    d.reason.setText("Payroll workbook not updated after the raise")  # the reason the app asks for
    focus.save()
    QApplication.processEvents()
    saved = next(c for c in ctl.recon.cases_for(ctl.op) if c.id == case.id)
    assert saved.state == CaseState.PROPOSED
    d = focus.details
    assert d.case is not None and d.case.id == case.id
    seals = d.findChildren(Seal)
    assert len(seals) == 1
    qtbot.waitUntil(lambda: seals[0].progress() == (1.0, 1.0), timeout=3000)  # diamond, then the tick
    pv = d.preview
    assert pv is not None and pv.state_label.text() == tr("decision.proposed")
    assert pv.chosen == {0} and pv.value.text() == amount_text(str(case.params["values"]["s1"]))
    # coming back to the case later does not repeat the seal
    other = next(c for c in ctl.recon.cases_for(ctl.op) if c.id != case.id)
    page.review.show_only([other.id])
    QApplication.processEvents()
    page.review.show_only([case.id])
    QApplication.processEvents()
    assert not focus.details.findChildren(Seal)
    w.close()


def test_preview_mirrors_in_arabic(qtbot, tmp_path, monkeypatch) -> None:
    w, page, _ctl, _case = _amount_case(qtbot, tmp_path, monkeypatch, "ar")
    pv = page.review.focus.details.preview
    assert pv is not None and pv.weave.mirror
    first = pv.weave.fibers[0].path.nums
    assert first[0] > 400  # threads start at the right edge in Arabic
    value = next(lab for lab in pv.findChildren(QLabel) if lab.property("decision_value"))
    assert value.text() == tr("decision.no_value")
    w.close()
