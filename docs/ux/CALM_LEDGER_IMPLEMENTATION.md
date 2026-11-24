# Calm Ledger redesign: what was built

Branch `feature/ux-calm-ledger` (from `feature/hrflow-reconcile`). It follows the owner-approved
direction in the hands-on review (`C:\CV Project\HRFlow-HandsOn\HRFlow_UX_Design_Review.md`), §10
work packages, after Phase 0 (`docs/ux/PHASE0_TRUST_FIXES.md`).

- **Data:** synthetic only.
- **Not done:** nothing was merged into `main`, no release or tag was made, and the installed copy of HRFlow and its data were not touched.
- **Unchanged rules:** no network, cloud, telemetry or AI was added. The engine still never decides for the reviewer.

## Owner decisions applied

| Decision | How it is applied |
|---|---|
| Calm Ledger, as a phased redesign of the existing app | One type scale, one vocabulary and one decision pattern across Today, Inbox, Compare files, Monthly closing, the tools and Settings. Each phase is one commit with its own tests. |
| Employee names may be kept locally, with privacy limits | See the "Employee names" section below. |
| A reviewer may say which source needs correcting; HRFlow never decides | **Choice:** wage-rule differences offer "The value in ‹source› needs correcting" for each source. Nothing is pre-selected and a reason is required (`source_needs_correction`, `target_role`). **Effect:** it adds a "check and correct" line to that source's action list, with no invented value. |

**Employee names** (`operations/names.py`, `operations/store.py`):

- **What is kept:** only employees who appear in a case and are tied to an employee number.
- **Where:** an extra table of the local operations file. Older builds ignore it.
- **Limits:**
  - never used for matching;
  - removed with their operation;
  - never written to logs;
  - can be switched off and cleared in Settings.

## Work packages

| WP | What changed | Main findings | Tests |
|---|---|---|---|
| Phase 0 | Trust fixes: mouse wheel, Save and next, errors beside the field, dialogs on HRFlow's screen, dates, Arabic buttons, resizing, focus ring | D-01, D-02, UX-04, D-03, D-12, D-13, D-20, D-22, D-43, CODE-48 | `test_trust_fixes.py`, `test_trust_fixes_ui.py`, `test_plural.py` |
| 1 | Body text 18 px (13.5 pt) on one type scale; text size setting 100/115/130/150 %; reading and data widths | §7 text targets | `test_settings_ux.py` (scale) |
| 2 | Review card: critical first, values with source colour and meaning, the difference in one sentence, sources named by type, progress "x of n decided", names in the list, reviewer-named source to correct | UX-05, UX-06, UX-14, UX-16, P-07, P-15 | `test_review_card.py`, `test_review_decisions.py` |
| 3 | Compare files setup: one empty-state card, Saudi wage rule on by default (can be unticked), folded technical options, source card in reading order, type guessed from headers | UX-08, UX-09, UX-10, UX-18, UX-36, UX-44, UX-45 | `test_compare_setup.py` |
| 4 | Monthly closing: tags instead of bars, "results vs cases" explained, names, decision before facts, one vocabulary with Review, signs kept on the right side in Arabic cells | UX-11, UX-24, UX-30, UX-31, D-21, P-07 | `test_closing_review.py` |
| 5 | Today lists every unfinished job; Inbox search in view, names, reference last, Back to the Inbox | UX-33, UX-34, UX-35, UX-41, P-07 | `test_today_inbox.py` |
| 6 | Tools: one main button at a time, one action per file slot, "Needs a look" first, whole weekday names | UX-38, UX-39, UX-40 | `test_tools_ux.py` |
| 7 | Exports: numbers as numbers, readable times, autofit columns, person first and reference last, values in the user's words, outputs in Documents\HRFlow Outputs | D-26, UX-27, UX-28 | `test_package_ux.py`, `run_validation.py` (54 checks) |
| 8 | Settings: one-click choices, text size with preview, names privacy controls; saving one setting keeps the others | §7 | `test_settings_ux.py` |
| 9 | Small windows and keyboard (below) | UX-42, §7 | `test_small_windows.py` |

### WP9: small windows, scaling and keyboard

- **Collapsed sidebar:**
  - items were 40 px wide inside a 32 px rail, so one side was cut off (the right in English, the left in Arabic) and the icons sat off-centre;
  - they now fit the rail;
  - the counts are numbers ("9", "99+") drawn inside the item, not an unlabelled dot.
- **Monthly closing at 1280×720:**
  - the filter column folds away below 1240 px, and the reviewer's own choice to show it wins;
  - decision buttons wrap to the next line instead of being cut off (`FlowLayout`, also right-to-left);
  - the decision panel claims its minimum width from the case list, which can scroll;
  - long "keep which row" choices are shortened, with the whole row in the tooltip.
- **Keyboard:**
  - Enter in a reason or value field runs the main decision through the same checks as a click, so it saves only a valid decision (Review card and Resolution Center);
  - Ctrl+K (search) and Esc already worked.
- **Arabic words in the English interface:** "العربية" and Arabic names use IBM Plex Sans Arabic, instead of whatever font the system picks first (`ui_font_families`).
- **Gallery:** `qa/ux/calm_ledger_gallery.py en|ar [light] [small|s125|s150]`.
  - `s125` and `s150` draw a 1920×1080 screen at Windows scaling 125 % and 150 %.
  - Screenshots are in `docs/ux/evidence/calm_*`.

## Evidence (synthetic data)

| Set | Size | Screens |
|---|---|---|
| `calm_en_*`, `calm_ar_*` | 1500×920, dark | Compare files sources, matching, wage-rule review, reason required, next case with list, Inbox, closing checks, closing review, Today, a tool, Settings |
| `calm_en_light_*` | 1500×920, light | same |
| `calm_en_small_*`, `calm_ar_small_*`, `calm_en_light_small_*` | 1280×720 | same |
| `calm_en_s125_*`, `calm_ar_s125_*` | 1920×1080 at 125 % | same |
| `calm_en_s150_*`, `calm_ar_light_s150_*` | 1920×1080 at 150 % | same |

### Found by CI: garbage collection on a worker thread

- **What happened:** the first GitHub CI run of this branch crashed partway through the tests with "Windows fatal exception: access violation".
  - Python's garbage collector had started on the worker thread that writes the package (`generate_package`) while an Arabic Compare files test (`test_reconcile_ui.py`) waited on the GUI thread.
  - A collection there frees Qt objects off the GUI thread, which Qt does not allow. The same could happen in the app while a package is written.
  - Locally, a collection triggered by a worker freed 620 widgets of closed windows on that thread. That run did not crash, but CI did.
- **Fix (`ui/gc_guard.py`):**
  - The first time background work starts (`workers.start`), automatic collection is switched off.
  - A timer on the GUI thread collects with Python's own thresholds every 0.5 s, and once more when the app quits.
- **Test (`test_gc_guard.py`):** while the GUI thread is blocked, a worker allocates past the threshold. A garbage cycle must survive until the GUI thread collects it. The test failed before the fix (`[False]`: freed on the worker) and passes after it.

## Final polish after the live hands-on test (version 1.3.0.dev1)

The owner's recorded hands-on test of this build (2026-11-23) found the defects below. Each is fixed
and has a test in `tests/ui/test_final_polish.py` unless another test is named.

| Found in the real window | Fix |
|---|---|
| The year beside the month was blank: a spin box without arrows drew its text in a 1-pixel field | The year is a list like the month (`MonthField`); `test_the_year_of_a_month_is_shown` |
| A new case opened where the previous one was scrolled, so its name, critical tag and salary figures were out of view | Every case opens at the top. The action bar always shows the employee and a Critical tag. Choosing an answer glides only as far as needed to show the reason |
| "Save and go to next" stayed on a proposed correction | The button says "Save proposal" when the answer proposes a correction; acceptance is the next step on the same case |
| Saving a follow-up jumped to the next case, which opened blank | The same case stays on screen, scrolled where it was, with Details open |
| After a mouse save, the keyboard ring sat on an answer of the next case and looked chosen | The card takes the focus without the ring; `test_no_answer_looks_chosen_when_the_next_case_opens` |
| The Match page scrolled sideways after a run (four tiles in a row did not fit) | Tiles reflow (as many per row as fit), headings wrap; a layout audit runs on every gallery screen |
| The List view's details panel was cut off on the right | It claims its minimum width from the case list, like the closing panel (`FitsItsContent`) |
| "Critical 104" was cut to "ritical 10" in the queue | The queue column grows with its filters |
| Searching the list by name found nothing | A kept name finds its cases and is shown beside the number |
| "Names do not look alike" showed codes such as `s1=#085f69` | It says "Different names in: HR master, Payroll …"; names are never stored in a case |
| The exported Reason of an accepted correction was blank | An acceptance without a note keeps the proposal's reason (comparison and closing exports) |
| The export said "Confirmed correct" for "to be corrected in this source" | The comparison export uses the review screen's words ("Decided") |
| "case(s)", "value(s)", "difference(s)" … in 42 messages | Counted nouns in both languages, or a label and its number; no message says "(s)" |
| The calendar marked Saturday and Sunday as the weekend and spilled out of the window | Friday and Saturday, in the accent colour; the calendar stays inside HRFlow's window |
| Menus and table rows used Windows' small system font | Every widget class reads in the interface font; tables a step smaller than body text |
| The toast covered the page title | It appears at the top trailing corner |
| Dropdown entries were cut in the middle; the source type list clipped "Social-insurance platform export" | Open lists are as wide as their longest entry; the type box fits its longest type |
| "Choose file…" clipped, the drop hint wrapped word by word | The button keeps its width; a narrow slot shows the button alone (the hint is the tooltip) |
| Two main buttons on the Match page; "All tools" looked like a page | One main button at a time; "All tools" has a chevron that says it opens a list |
| File pickers always started in the program folder | They open where the last file was chosen (this session only, never saved) |
| Settings: "300 MB" against the border; the export folder hint was wrong | Sizes are a one-click list; the hint says `Documents\HRFlow Outputs` |
| An "Unreadable values" card showed nothing to read | A card without values says what HRFlow noticed |
| Closing table columns cut to "Invalid am…" beside an empty column | Columns fit what they hold, icons included |

**Removed (unused):** 17 functions and classes that nothing called, among them the earlier designs' `SectionHeader`, `ActionBar`, `StepTrail`, `EmptyArt`, `page_column` and `hbox`, plus eight unused constants and `RingToolButton`. No feature or screen was removed.

**Upgrade in place:** the installer keeps the AppId `{6B1E2C7A-4F3D-4C8B-9E51-2D7A0F6C9B13}` and the per-user folder of the installed copy, closes a running HRFlow first and never deletes user data. Installing 1.3.0.dev1 replaces Test Build 2 (1.3.0.dev0); settings, cases and history in `%APPDATA%\HRFlow` stay.

## Verification

Final run on the polish commit (version 1.3.0.dev1):

| Check | Result |
|---|---|
| `ruff check`, `ruff format --check`, `mypy src` | clean |
| `pytest` (whole suite) | 437 passed locally on the polish commit, plus 2 small-window tests added after CI found a race (419 before the polish) |
| `qa/reconcile/run_validation.py` · `payroll_closing.py` · `attendance_closing.py` | 54/54 · 26/26 · 16/16 |
| `qa/horizon/validate_exports.py` | 286/286 |
| `qa/reconcile/gui_reconcile.py` en, ar · `qa/operations/gui_operations.py` en, ar · `qa/ux/gui_tools.py` | complete, exit 0 |
| `qa/ux/calm_ledger_gallery.py`, 10 sets with the layout audit (`qa/ux/layout_audit.py`) | 0 layout problems in every set: nothing scrolls sideways, nothing cut off or too narrow for its text |
| Self-test from the source (`python -m hrflow --self-test`) | 25/25, version 1.3.0.dev1 |
| Installer build (`scripts/build_windows.ps1`: PyInstaller, frozen self-test, Inno Setup) | `HRFlow-Desktop-1.3.0.dev1-Setup.exe` built from `bc49b00`; frozen self-test 25/25; SHA-256 `EE5F3754…D17989`. Not installed on the owner's PC |
| GitHub CI on `bc49b00` (run 45430035922) | 439 passed; installer built and checked on a fresh Windows runner (install, launch, self-test 25/25, uninstall): passed |

Earlier run on the WP9 commit (pytest repeated after the CI fix):

| Check | Result |
|---|---|
| `ruff check`, `ruff format --check` (src, tests, scripts, benchmarks, packaging), `mypy src` | clean |
| `pytest` (whole suite) | 419 passed after the CI fix (417 on WP9, 385 after Phase 0) |
| `qa/reconcile/run_validation.py` | 54/54 |
| `qa/operations/payroll_closing.py` / `attendance_closing.py` | 26/26 · 16/16 |
| `qa/horizon/validate_exports.py` | 286/286 |
| `qa/reconcile/gui_reconcile.py` en, ar | complete; final package valid and complete |
| `qa/operations/gui_operations.py` en, ar · `qa/ux/gui_tools.py` | complete, exit 0 (also rerun with the CI fix, as was `gui_reconcile.py`) |
| `qa/ux/calm_ledger_gallery.py`, 8 sets (88 screenshots) | looked over: no cut-off primary action at 1280×720, 125 % or 150 %, in Arabic or English |
| `qa/ux/dialog_placement.py` (real Windows dialogs) | PASS in Phase 0; the dialog code has not changed since |

## Not done, or not verified

- **Not built:**
  - a Tools hub page (UX-37);
  - an interim package for Monthly closing (product decision P-32);
  - a full one-case-at-a-time Focus mode for Monthly closing (the Resolution Center was restyled instead);
  - "show only uncertain mappings";
  - optional Hijri dates;
  - "؟ ما هذا؟" help links;
  - "undo last decision" from the history.
- **Needs the owner's PC:**
  - the dialog placement on a desk with two screens;
  - a new recorded hands-on test (§10 phase 5).
- **Branch and release:** the branch is pushed to the private repository with the owner's approval, for CI only. There is no pull request, merge, tag or release.
