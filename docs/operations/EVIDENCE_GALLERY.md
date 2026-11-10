# Evidence gallery — HRFlow Reconcile and the Operations Inbox

Screenshots of Monthly Operations (1.2) are listed in `evidence/GALLERY.md`.

## Screenshots (real application window)

Captured by `qa/reconcile/gui_reconcile.py` from HRFlow's own `MainWindow`, rendered off-screen with the
Windows fonts, working through the synthetic Najd Meridian company (1,000 employees, five files) with the
page's own controls. Each name exists in three versions in `evidence/`: `recon_<name>.png` (English, dark),
`arabic_recon_<name>.png` (Arabic, right-to-left), `recon_<name>_light.png` (English, light). The facts
recorded during each run are in `results/recon_gui_<lang>.json`.

| Screenshot | What it shows |
|---|---|
| `list_empty` | Data Reconciliation before the first reconciliation |
| `create_form` | Create form: month, workspace folder, name |
| `sources_columns` | A source card: name, kind of system, maintained by, coverage, data-as-of date, fingerprint; the suggested columns of the insurance-style export (wage offered as *registered wage*, not basic salary) |
| `sources_wrong_column_warning` | Net pay chosen as basic salary: the column check says so at the top of the card, before anything is compared |
| `sources_confirmed` | Every source verified and its columns confirmed |
| `matching_before_run` | Linking rules: identifiers allowed, export-date and "left" rules, the optional wage rule (off) |
| `matching_result` | 1,010 employees identified, held identity questions, repeated identifiers, per-source counts |
| `matching_matrix_gaps` | Where each employee was found, filtered to those missing from a source that should list them |
| `review_list` | All differences with filters and categories |
| `review_pay_difference` | Basic salary 500 apart: both sources with date, column and row; why they were compared; what happens after acceptance |
| `review_pay_accepted_history` | The same case after *Propose* and *Accept*, with its history |
| `review_status_external_action` | Status conflict addressed to the external source: becomes an action-list item; follow-up label and due date |
| `review_missing_with_hint` | Employee missing from the payroll; hint that the same number without leading zeros exists (not linked) |
| `review_identity_question` | Held identity question with shortened identifiers; *same person* / *different people* |
| `review_duplicate` | Identifier repeated in a source: choose the record to keep |
| `review_wording_equivalence` | "Human Resources" vs "HR": *Always treat these wordings as the same* |
| `matching_stale` | After an identity decision and an equivalence: the run is marked outdated |
| `deliverables_interim` | Checklist with open items; an interim package can be prepared |
| `deliverables_interim_package` | Interim package written and verified, with its files and verification steps |
| `review_pinned_from_checklist` | "Show N" from the checklist pins those cases in the review list |
| `inbox` | Operations Inbox: the same cases in the shared queue |
| `inbox_search_follow_up` | Searching by follow-up label |
| `inbox_batch` | Safe batch actions on a selection (critical cases are refused) |
| `deliverables_ready` | Everything concluded: the package will be final |
| `deliverables_final_package` | Final package next to the interim one |
| `overview` | Overview: progress, figures from recorded data, recent activity |
| `list` | The reconciliation in the list with its state |
| `home_with_new_navigation` | Dashboard with the new sidebar entries |

## Generated packages (synthetic data only)

`outputs/reconcile/` holds three packages written by `qa/reconcile/run_validation.py`:

| Folder | Content |
|---|---|
| `interim/` | Written while 90 critical cases were open: findings, proposals (one rejected), three action lists, corrected copies of the master and the payroll, unresolved list, decision history, PDF, manifest |
| `final/` | After the second insurance export and with every case concluded |
| `final_arabic/` | The final package in Arabic (right-to-left sheets and PDF) |

Files in each: `Reconciliation_Findings.xlsx`, `Correction_Proposals.xlsx`, `Action_List_<n>_<source>.xlsx`,
`Corrected_<n>_<source>.xlsx`, `Unresolved_Exceptions.xlsx`, `Decision_History.csv`,
`Reconciliation_Summary.pdf`, `Package_Manifest.json`.

## Result files

| File | Content |
|---|---|
| `results/reconcile_validation.json` | 52 independent checks with details, cases by type, timings |
| `results/recon_bench.json` | 100 to 50,000 employees on two performance cores, plus the window measurement taken before the responsiveness fix |
| `results/recon_bench_window.json` | 10,000 employees and the window measurement after the fix |
| `results/recon_bench_ecores.json` | 1,000 to 50,000 employees on two efficiency cores (low-end proxy) |
| `results/recon_gui_en.json`, `recon_gui_ar.json`, `recon_gui_en_light.json` | What each screenshot run did and found |

## Synthetic inputs

`qa/reconcile/data/` — six files of the fictional company; `qa/reconcile/expected/ground_truth.json` — the
expected cases and the planting plan. The three "export" files carry `FICTIONAL` in their names: their
layouts were invented and are not formats of any real platform.
