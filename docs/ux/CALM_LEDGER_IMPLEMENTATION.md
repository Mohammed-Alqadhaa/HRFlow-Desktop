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
| `calm_ar_*` | 1500×920, dark | Compare files sources, matching, wage-rule review, reason required, next case with list, Inbox, closing checks, closing review, Today, a tool, Settings |
| `calm_en_light_*` | 1500×920, light | same |
| `calm_ar_small_*`, `calm_en_light_small_*` | 1280×720 | same |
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

## Verification

Final run on the WP9 commit (pytest repeated after the CI fix):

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
