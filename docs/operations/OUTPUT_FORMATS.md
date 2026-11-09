# HRFlow Operations — output formats (HRFlow Bridge)

HRFlow Bridge converts a validated dataset into the column layout another system expects. It is a small,
deterministic converter, not a programming language. No connection to any external system exists and no
compatibility with a named product (SAP, Oracle, Odoo, Zoho, …) is claimed: none has been supplied and
tested.

## Destination format (profile)

| Field | Meaning |
|---|---|
| Name, destination | free text; the name is unique |
| Columns | ordered destination columns (below) |
| Unique key columns | destination columns whose combination must be unique and non-empty |
| File type | Excel `.xlsx` (one sheet, header frozen) or CSV (UTF-8 with BOM, comma by default) |
| Version | raised automatically whenever the definition changes; stored in the package manifest |
| Last status | `valid` / `needs_attention` from the last save |
| Expected source columns | the source columns the profile uses; a later file without one of them is refused before conversion |

Default when no profile is chosen: **Keep the source layout** — same columns as the source; payroll money
columns written as exact amounts; for payroll, one row per employee ID (blank or repeated IDs block).

## Column definition

| Setting | Options |
|---|---|
| Source | one source column · `[combine columns]` (A + B with a separator) · `[constant value]` · `[leave blank]` |
| Type | Text · Exact amount (written unchanged) · Whole number · Decimal (0–6 fixed places) · Date · Time |
| Format | Date: `YYYY-MM-DD`, `DD/MM/YYYY`, `MM/DD/YYYY`, `YYYY/MM/DD`, `DD-MM-YYYY`, `DD.MM.YYYY`, `YYYYMMDD`; Time: `HH:MM`, `HH:MM:SS`, `HHMM`; Decimal: places |
| Required | empty values block the export |
| Default when empty | explicit value used only for empty cells |
| Value map | `A=X; B=Y` — e.g. `Active=A; Terminated=T`; with a map, unmapped values block |
| Zero-pad to | text IDs made only of digits are left-padded (`42` → `000042`); IDs are never converted to numbers |

## Validation (before any export)

Blocking: unknown/duplicate/empty destination names, unknown key columns, missing source columns
(schema changed), bad formats, missing required values, values that are not numbers / whole numbers /
dates / times, **decimals that would have to be rounded**, values starting like a spreadsheet formula,
text longer than a cell, unmapped values, repeated or empty keys, changed record count, and a change of
any money column total.

Needs confirmation: a money column mapped to a different money meaning (for example *Gross Pay* into a
*Basic Salary* destination column), or a money column written as text. The user ticks a confirmation per
destination column; it is saved in the profile (new version).

The Output stage shows **Source preview → Destination preview → Validation → Export**; the preview shows
exactly the rows the file will contain (first 500 on screen). Export writes atomically and is enabled only
when validation passes. Exported amounts are written as numbers only when Excel stores them exactly
(≤ 15 significant digits and an exact binary round trip); otherwise as text.

## Reuse next month

Profiles are stored in the operations database and can be chosen in any operation. On the next month's
file, the profile is re-validated against the new columns; a missing source column is reported as
*The file no longer has: …* and nothing is converted.
