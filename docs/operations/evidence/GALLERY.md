# Monthly Operations — screenshots (real application window)

Captured by `qa/operations/gui_operations.py` from HRFlow's own `MainWindow`, rendered off-screen with the
Windows fonts, using the synthetic Horizon company. Each name exists in three versions:
`<name>.png` (English, dark), `arabic_<name>.png` (Arabic, dark), `<name>_light.png` (English, light —
payroll flow only).

| Screenshot | What it shows |
|---|---|
| `ops_list_empty` | Monthly Operations before the first operation |
| `ops_create_form` | The short create form: month, operation, workspace folder, name, optional saved workflow |
| `ops_files` | File cards: fingerprint, rows, columns, status, column mapping |
| `ops_checks` | Check settings, last run, findings by severity, cases by issue |
| `ops_resolve_propose` | Resolution Center: an unexpected +50 % salary change, proposed correction with reason and impact |
| `ops_resolve_history` | The same case after *Accept for output*, with its decision history |
| `ops_resolve_duplicate` | Duplicate employee: choosing the record that stays in the proposed output |
| `ops_closing_blocked` | Closing checklist with blocking gates and "Show N" links |
| `ops_closing_blockers_pinned` | "Show 54": the critical blockers pinned in the Resolution Center until *Show all cases* |
| `ops_resolve_center` | All cases after review (filters, categories, counts) |
| `ops_bridge_editor` | Bridge destination format editor (fictional generic import template) |
| `ops_bridge_validation_role_mismatch` | Scenario H: *Gross Pay* mapped to a *BasicSalary* destination column needs confirmation |
| `ops_bridge_destination_preview` | Destination preview after correcting the mapping |
| `ops_bridge_validation` | Validation passed; export enabled |
| `ops_closing_ready` | All gates pass (non-critical items with recorded reasons) |
| `ops_closing_package` | Package written and verified; package history with verification steps |
| `ops_overview` | Overview after the package: stage progress, figures from recorded data, recent activity |
| `ops_list` | Operations list with status and counts |
| `ops_attendance_checks` | Attendance & leave operation: 303 attendance + 16 leave findings |
| `ops_attendance_missing_checkout` | Missing check-out: proposed time with reason |
| `ops_attendance_output` | Proposed attendance output with the added punch, reconciled |
