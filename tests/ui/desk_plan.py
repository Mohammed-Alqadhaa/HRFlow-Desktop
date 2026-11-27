"""How each of the twelve tools is fed through the real desk (synthetic example files only).

Shared by the end-to-end desk tests and the Selvedge desk gallery: the files go into the tool's own
slots through its file cards, options are set in its options form, and the payroll column check is
confirmed by the reviewer's tick, exactly as a person would do it.
"""

from __future__ import annotations

from typing import Any

DESKS: dict[str, tuple[dict[str, list[str]], dict[str, Any]]] = {
    "inspect": ({"data": ["employees_master.xlsx"]}, {}),
    "validate": ({"data": ["employees_master.xlsx"]}, {"reference_date": "2026-10-31"}),
    "clean": ({"data": ["employees_master.xlsx"]}, {}),
    "compare": ({"old": ["payroll_september.xlsx"], "new": ["payroll_october.csv"]}, {}),
    "monthly": ({"previous": ["payroll_september.xlsx"], "current": ["payroll_october.csv"]}, {}),
    "merge": ({"files": ["branch_riyadh.xlsx", "branch_jeddah.xlsx"]}, {}),
    "attendance": (
        {"attendance": ["attendance_october.xlsx"], "leave": ["leave_records.xlsx"]},
        {"period_start": "2026-10-01", "period_end": "2026-10-31"},
    ),
    "leave": (
        {
            "leave": ["leave_records.xlsx"],
            "attendance": ["attendance_october.xlsx"],
            "master": ["employees_master.xlsx"],
        },
        {},
    ),
    "payroll": (
        {
            "current": ["payroll_october.csv"],
            "previous": ["payroll_september.xlsx"],
            "overtime": ["approved_overtime.xlsx"],
            "master": ["employees_master.xlsx"],
        },
        {},
    ),
    "contracts": ({"data": ["employees_master.xlsx"]}, {"reference_date": "2026-10-31"}),
    "documents": ({"data": ["employee_documents.xlsx"]}, {"reference_date": "2026-10-31"}),
    "department": ({"data": ["employees_master.xlsx"]}, {}),
}


def feed(panel: Any, examples: Any, wait: Any) -> None:
    """Load a tool's files into its slots, set its options and confirm the payroll check.

    ``wait(predicate)`` pumps the event loop until the predicate holds (qtbot.waitUntil in tests).
    """
    slots, options = DESKS[panel.spec.id]
    for sid, names in slots.items():
        fs = panel.slots[sid]
        fs.add_files([str(examples / n) for n in names])
        wait(lambda fs=fs, n=len(names): len(fs.datasets) == n and not fs.busy())
    if options:
        panel.options.set_values(options)
    card = panel.review_card
    review = getattr(card, "review", None)
    if card is not None and review is not None and review.needs_confirmation:
        card.confirm.setChecked(True)
