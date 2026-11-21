# Phase 0: trust fixes (Calm Ledger redesign)

Branch `feature/ux-calm-ledger`, from `feature/hrflow-reconcile`. The findings come from the hands-on
review of the recorded test: `C:\CV Project\HRFlow-HandsOn\HRFlow_UX_Design_Review.md`.

All data is synthetic. No release was made and the installed copy of HRFlow was not touched.

## What changed

### D-01: the mouse wheel changed a column mapping

- **Cause:** drop-down lists, spin boxes and date fields took the wheel even when the user only meant to scroll the page.
- **Fix** (`ui/guards.py`, used everywhere):
  - these controls now react to the wheel only after a click or Tab;
  - otherwise the page scrolls;
  - the wheel no longer gives them focus either.
- **If a confirmed mapping changes anyway:** the source card says which meaning changed and that the confirmation was withdrawn, and offers **تراجع / Undo**. Undo puts the confirmed columns back. The confirmation returns only if the result is exactly the mapping that was confirmed for the same file (`ui/recon_sources.py`).
- **Tests:** `test_wheel_over_unfocused_controls_scrolls_the_page_instead_of_changing_them`, `test_wheel_still_works_on_a_control_the_user_focused` and `test_a_changed_confirmed_mapping_is_announced_and_can_be_undone`.

### D-02: "حفظ والانتقال للتالي" stayed on the same employee

- **Fix:** after any save the next case opens. Kept-open cases (under review) move to the end of the queue, so reopening Review starts at a case that still needs its first decision (`FocusReview.next_after`, `ui/recon_focus.py`).
- **The one deliberate exception:** a proposed correction stays one step for acceptance. This is the existing two-step flow and is tested.
- **Tests:** `test_save_and_next_moves_on_after_keep_open` and `test_a_proposal_still_stays_for_acceptance`.

### UX-04: the error showed for about two seconds over the Save button

- **Errors beside the field:** a missing reason or value is shown directly under the field, in red. The field is outlined, the cursor is placed in it, and the page scrolls to it. The message stays until the field is changed (`FieldMessage`, `ui/components.py`).
- **Reason field:** it now sits under the answers, no longer inside "التفاصيل". It appears once an answer is chosen and says **(مطلوب)** or **(اختياري)** before saving. The rule is shared with the engine through `operations.cases.reason_needed`.
- **Same for Monthly closing:** the decision panel (`ui/ops_resolve.py`) behaves the same way.
- **Notes:** they appear at the top centre, never over the action buttons. Success notes stay 6 s; errors stay until closed.
- **Tests:** `test_review_one_case_at_a_time` (updated) and `test_monthly_closing_errors_stay_beside_their_field`.

### D-03: file dialogs and "فتح المجلد" opened on the other screen

- **File dialogs:** every open, save and folder dialog goes through `ui/dialogs.py`. It keeps the Windows dialog and moves it to the centre of the HRFlow window, on HRFlow's screen, as it opens.
- **Paths:** they come back in one style, with back-slashes.
- **Written files:** files written by a package are listed inside the window, each with **فتح**. "إظهار في المجلد" is a secondary link (`ui/files_panel.py`).
- **Real check:** `qa/ux/dialog_placement.py`, with native Windows dialogs (not the test platform), on the primary screen:

| Run | Dialog centre | HRFlow window centre |
|---|---|---|
| Before the fix (plain Qt) | (1439, 809) | (529, 368) |
| After the fix (`hrflow.ui.dialogs`) | (528, 367) | (529, 368) |

- **Still to check:** the placement on a desk with two screens, on the owner's PC.
- **Tests:** `test_dialogs_are_centred_over_hrflow_on_its_own_screen`, `test_dialog_helpers_return_one_path_style` and `test_written_files_are_listed_in_the_window`.

### D-12 and D-13: dark calendar unreadable, typed dates ignored

- **Typed dates:** date fields accept typing in several forms: 31/10/2026, 31-10-2026, 2026-10-31, or Arabic-Indic digits. An invalid date is kept as typed and marked, never silently reverted.
- **Calendar:** it shows weekday names, starts on Sunday, and uses the interface language with 0–9 digits. It is styled for both themes (`ui/datefields.py`).
- **Export date:** it now defaults to the end of the period, not today.
- **Tests:** `test_typed_dates_are_accepted_in_common_forms`, `test_date_field_takes_typing_and_never_reverts_silently` and `test_calendar_shows_weekday_names_and_the_interface_language`.

### D-20: English month names in the Arabic screens

- **Fix:** the month is picked by its Arabic name ("أكتوبر") plus a year. Default titles read "إقفال الرواتب — شهر أكتوبر 2026" (`i18n/dates.py`, `MonthField`).
- **Tests:** `test_month_field_uses_arabic_month_names` and `test_default_operation_title_has_an_arabic_month`.

### D-22: "Cancel / OK" in the Arabic screens

- **Fix:** Qt's standard buttons say موافق / إلغاء / نعم / لا when the interface is Arabic (`ui/qt_texts.py`).
- **Test:** `test_standard_dialog_buttons_are_arabic_in_the_arabic_interface`.

### D-43: the window could not be resized after a language or theme switch

- **Fix:** the rebuilt window keeps its normal size apart from its maximized state (`carry_window`, `ui/main_window.py`).
- **Test:** `test_rebuilt_window_keeps_its_normal_size_and_maximized_state`.

### CODE-48: invisible keyboard focus

- **Fix:** buttons, check boxes and radio buttons show a 2 px violet ring when reached with Tab, and no ring after a mouse click. Input fields show a 2 px focus border.
- **Test:** `test_keyboard_focus_shows_a_ring_and_a_click_does_not`.

### Also fixed while there

- **Number agreement:** Arabic nouns agree with their numbers ("بندان"، "4 أمور"، "4 مشكلات"، "رقمان"), using `{n:noun}` in the catalog (`i18n/plural.py`).
- **Bidi:** file names stay intact inside Arabic lines.
- **Monthly closing file line:** it no longer shows the SHA-256 fingerprint in view; the fingerprint is on the tooltip.

## Verification

| Check | Result |
|---|---|
| `ruff check`, `ruff format --check`, `mypy` | clean |
| `pytest` (whole suite) | 385 passed (357 before; 28 new or updated) |
| `qa/reconcile/run_validation.py` | 52/52 |
| `qa/operations/payroll_closing.py` / `attendance_closing.py` | 26/26 · 16/16 |
| `qa/horizon/validate_exports.py` | 286/286 |
| `qa/reconcile/gui_reconcile.py` en, ar · `qa/operations/gui_operations.py` en, ar · `qa/ux/gui_tools.py` | complete, no errors |
| `qa/ux/dialog_placement.py` (real Windows dialogs) | PASS |
| `qa/ux/phase0_gallery.py` en, ar | all facts true; screenshots in `docs/ux/evidence/phase0_*` |

**Speed:** the suite took longer on this run because another program was using the processor. Timing the same tests on the code before and after these changes gave the same result (41.5 s vs 42.7 s; 25.8 s vs 25.6 s).
