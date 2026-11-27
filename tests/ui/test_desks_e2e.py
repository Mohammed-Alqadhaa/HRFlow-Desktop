"""All twelve tools through the real desk: import, configure, process, inspect, export (synthetic files).

Each tool is fed through its own file cards and options, run on the engine, inspected on its plate (the
record drawn and its evidence must be the engine's own values, with the source file named), then
exported through the export dialog; the exported workbook must hold the same record.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox

from hrflow.i18n import set_language
from hrflow.ui import motion
from hrflow.ui.export_dialog import PreExportDialog
from hrflow.ui.plates import PROOF, draw, evidence
from tests.ui.desk_plan import DESKS, feed

pytestmark = pytest.mark.timeout(300)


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


def _same(a, b) -> bool:
    """Equal as the engine wrote them, or equal amounts (an exported number may lose trailing zeros)."""
    if str(a) == str(b):
        return True
    try:
        return Decimal(str(a).replace(",", "")) == Decimal(str(b).replace(",", ""))
    except ArithmeticError:
        return False


@pytest.mark.parametrize("tid", list(DESKS))
def test_desk_end_to_end(tid, qtbot, tmp_path, monkeypatch, examples) -> None:
    from hrflow.app.history import History
    from hrflow.profiles.store import ProfileStore
    from hrflow.ui.main_window import MainWindow
    from hrflow.utils.settings import Settings

    w = MainWindow(
        Settings(motion="reduced").validate(), ProfileStore(tmp_path / "p"), History(tmp_path / "h.json")
    )
    qtbot.addWidget(w)
    w.resize(1500, 920)
    w.show()
    # import and configure: the tool's own file cards and options
    p = w.open_task(tid)
    feed(p, examples, lambda pred: qtbot.waitUntil(pred, timeout=60000))
    assert not p.missing_inputs()
    # process: the engine, on a worker thread
    p.run()
    qtbot.waitUntil(lambda: p.result is not None and p._worker is None, timeout=120000)
    res = p.result
    assert res.complete
    # inspect: the plate draws a record of the tool's own result
    key = PROOF[tid]
    if key is not None and res.output(key) is not None and res.output(key).height:
        df = res.output(key)
        p.views.set_current("results")
        p.set_view("results")
        p.output_combo.setCurrentIndex(p.output_combo.findData(key))
        p.output_view.selectRow(0)
        QApplication.processEvents()
        rec = p.plate.record
        assert rec is not None and rec.task == tid
        shown = p.output_model.row_dict(0)
        for col, value in df.row(0, named=True).items():
            if col in rec.v:  # every field the plate took from the row is the engine's value
                assert rec.v[col] == value, (tid, col)
        first_value = shown[df.columns[0]]
    else:
        assert res.findings, tid
        p.views.set_current("issues")
        p.set_view("issues")
        p.issues_view.selectRow(0)
        QApplication.processEvents()
        f = p.findings_model.finding(0)
        rec = p.plate.record
        assert rec is not None and rec.finding is f
        first_value = f.key or f.value
    assert p.plate.isVisible()
    drawing = draw(rec)
    if drawing is not None:
        assert drawing.probes and drawing.legend  # hover targets and a caption, never decoration only
        assert p.plate.weave.isVisible()
    ev = evidence(rec, "thread", res)
    assert ev.lead and ev.lead != "—"
    names = {i.path.replace("\\", "/").rsplit("/", 1)[-1] for i in res.inputs}
    facts = ev.lead + " " + " ".join(f"{a} {b}" for a, b in ev.facts)  # the whole record
    if any(word in facts for word in ("Source", "المصدر")) or tid in ("compare", "monthly", "leave"):
        assert any(n in facts for n in names), (tid, facts)  # provenance: the real file name
    # export: the dialog, a real workbook, the same record inside it
    target = tmp_path / f"{tid}.xlsx"
    monkeypatch.setattr(PreExportDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(target), ""))
    p.export()
    qtbot.waitUntil(lambda: p._exported, timeout=60000)
    assert target.stat().st_size > 3000
    import openpyxl

    wb = openpyxl.load_workbook(target, read_only=True)
    try:
        cells = [
            c for ws in wb.worksheets for row in ws.iter_rows(values_only=True) for c in row if c is not None
        ]
    finally:
        wb.close()
    assert first_value is not None and any(_same(c, first_value) for c in cells), (tid, first_value)
    w.close()
