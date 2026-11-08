# Security and Privacy Model

HRFlow Desktop processes personal and sometimes pay-related employee data. It is designed so that
this data **never leaves the computer** and is never altered without the user's knowledge.

## Privacy model

| Principle | How it is implemented | Verified by |
|---|---|---|
| Data stays local | No networking code. The Qt network module and TLS plugins are excluded from the build. No telemetry, analytics, update checks, accounts or cloud sync. | `tests/security/test_security.py::test_no_network_access` (runs every module and a full workflow with sockets blocked), `test_no_network_libraries_in_source`, self-test of the installed app |
| Originals never modified | Files are opened read-only; exports refuse any path that resolves to an imported file. | `test_original_file_is_not_modified`, `test_never_overwrites_source_and_writes_atomically` |
| No employee data in logs | Logs contain event names, counts and durations only. Exception messages (which may quote cell values) are withheld by `PrivacyFormatter`; only exception type and code location are logged. | `test_no_employee_data_in_logs` (sentinel value must not appear) |
| Profiles hold no records | Profiles store header names, mappings and options only. | `test_profiles_store_no_employee_data` |
| Recent work holds no records | `history.json` (Home ▸ Recent work) stores file paths, sheet names, column mappings, options and issue/expiry **counts** — never cell values. It can be turned off and cleared in Settings ▸ Privacy, is capped at 40 entries and stays on this PC. | `tests/unit/test_history.py::test_history_round_trip_without_cell_values` |
| Sensitive columns not shared by accident | Department reports exclude pay, bank and identity columns unless the user explicitly confirms. | `test_department_report_excludes_sensitive_columns` |
| No silent changes | Every change is logged as safe / suggestion / removed row; payroll amounts and leave balances are never modified. | cleaning and payroll tests |

Where data lives:

* Settings, saved workflows (profiles) and the recent-work list: `%APPDATA%\HRFlow` (current user only).
* Logs (no employee data): `%LOCALAPPDATA%\HRFlow\logs`, rotated at 1 MB × 3 files.
* Temporary files: only during export, created in the destination folder with a `.~hrflow-` prefix
  and removed on success or failure. Imported data is held in memory only.
* Uninstalling removes the program; settings, workflows and recent work are kept (they contain no employee data; recent work contains file paths and can be cleared in Settings).

## Threats addressed

| Threat | Mitigation |
|---|---|
| Spreadsheet macros | The reader (calamine) never executes VBA; `.xlsm` macros are reported as ignored. |
| Formula evaluation / external links | Formulas are never evaluated: the value cached by Excel is read. External links are not followed. |
| CSV / formula injection in exports | Excel exports write every text cell with `write_string` (`strings_to_formulas=False`); CSV exports prefix formula-like text (`= + - @ \t \r`, full-width variants) with `'`. Plain numbers are untouched. |
| Malicious or renamed files | File type is detected from content; extension and content must agree. Executables renamed to `.xlsx`, ZIPs renamed to `.csv` and binary "CSV" files are rejected. |
| Zip bombs / archive tricks | `.xlsx` archives are checked before parsing: entry count, total uncompressed size (2 GB), compression ratio (> 200× on large entries), absolute or `..` entry names. |
| Oversized input | Configurable maximum file size (default 300 MB). |
| Path tricks | Device paths (`\\.\`, `\\?\`), NUL bytes, reserved names (CON, NUL…), invalid characters and unknown extensions are rejected; output names are sanitised. |
| Half-written reports | Atomic export: write to a temporary file, then `os.replace`. |
| Elevated privileges | Per-user installation (`PrivilegesRequired=lowest`); no administrator rights, no services, no registry changes beyond the uninstall entry. |

## Out of scope / limitations

* HRFlow does not encrypt exported reports; protect them with your organisation's file-sharing rules.
* The application is not code-signed; Windows SmartScreen may show a warning on first run.
* Memory holding imported data is not explicitly wiped after processing.

## Reporting a vulnerability

Please open a private security advisory on the GitHub repository or contact the maintainer
directly. Do not attach real employee data to any report — use the synthetic examples.
