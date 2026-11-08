# Horizon Operations Group — synthetic QA company

**Everything in this folder is fictional test data.** Names are random combinations of common first names
and invented family names; IDs, salaries, dates and document numbers are random (seed `20261101`).

* `generate.py` — builds `data/` (14 workbooks + `data/edge/` failure cases) and `expected/` (the ground
  truth, computed without any HRFlow code) from the company policy in `policy.json`.
* `run_checks.py` — runs every task through HRFlow's `run_task`, compares with `expected/`, exports and
  re-reads Excel/CSV/PDF. `run_edge.py` — edge and failure cases. `gui_campaign.py en|ar` — drives the real
  application window and captures `docs/qa/evidence/`. `run_stability.py`, `close_during_run.py` — memory and
  shutdown checks. `make_reports.py`, `make_gallery.py`, `render_pdfs.py` — documents.
* `excel_screenshots.ps1` — opens exports read-only in Microsoft Excel and captures the Excel window only.

Results: `docs/qa/` (start with `QA_REPORT.md`).
