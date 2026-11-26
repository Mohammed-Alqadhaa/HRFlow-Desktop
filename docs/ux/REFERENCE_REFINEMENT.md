# Reference-driven visual refinement (1.3.0.dev2)

Branch `feature/ux-calm-ledger`, 2026-11-26. This was a visual refinement of the existing PySide6 app. No new
features, no new dependencies, and no change to business logic, stored data or the installer's identity (same
AppId, upgrades in place).

## 1. What was studied

| Reference | What was looked at | Licence | How it was used |
| --- | --- | --- | --- |
| Linear | The product as shown on linear.app (sidebar, issue view, lists, boards). Two design posts: "How we redesigned the Linear UI (part II)" (28 Mar 2024) and "A calmer interface for a product in motion" (12 Mar 2026). | Proprietary | Principles only. No assets, code, icons or fonts were copied. |
| Windows / Fluent design | learn.microsoft.com pages on typography (type ramp, weights, minimum sizes), geometry (corner radii) and motion (durations, easing). | Documentation | Values: type ramp, 4/8 px radii, 83/167/250 ms, decelerating entrance. |
| Microsoft PowerToys | The GitHub repository and the Settings screenshots in its documentation. | MIT | Pattern only: a heading above a group of rows, each row a name, a description and a control. The project is C#/XAML, so no code applies. |
| WinUI Gallery | Referenced from the Fluent pages for controls and motion. | MIT | Pattern only. |
| Plane | README screenshots (work items, views). | AGPL-3.0 | Observed only: group headers with counts, outlined property chips. AGPL code cannot go into MIT-licensed HRFlow, and none was taken. |
| QFluentWidgets | README and interface screenshot (navigation, cards). | GPL-3.0 or commercial | Observed only. GPL code would bind HRFlow's MIT licence, and none was taken. |

HRFlow is MIT-licensed. The only third-party assets it ships are still IBM Plex Sans and IBM Plex Sans Arabic
(SIL Open Font License), unchanged.

## 2. What the references say, applied to HRFlow

1. **Recede the chrome** (Linear 2026: "Don't compete for attention you haven't earned"). The sidebar sits a
   step darker (dark theme) or greyer (light theme) than the work area. Idle menu icons are dimmer. The Inbox
   count is a neutral grey pill, not a violet one.
2. **Structure should be felt, not seen** (Linear 2026). A soft hairline token (`line`) separates rows and
   groups. Lists are one bordered group with hairlines between rows, never a card per row or a card inside a
   card. Control outlines (`stroke`) are a separate, stronger token, so fields stay easy to find.
3. **A neutral, timeless palette** (Linear 2024/2026). Greys are warm and low in chroma. Linear moved from
   cool blue-grey to a crisp warm grey and limited the hue mixed into its neutrals.
4. **One accent, used where it is earned.** Violet fills only the main button of a screen. It also marks the
   checked box, the chosen radio, focus and progress. Counts, filters, tags and chart bars are neutral or
   semantic. In the dark theme, accent words and icons use a lighter shade (`accent_fg`), so they read at
   7.4:1 instead of 3.3:1.
5. **Fluent type ramp.** Regular for text, semibold for titles, sentence case, nothing smaller than Fluent's
   minimums.
6. **Fluent geometry.** 6 px corners on controls, 8 px on containers and overlays, 4 px on tags, tooltips and
   menu items. Fluent itself uses 4 px on controls; 6 px sits between Fluent and Linear.
7. **Fluent motion.** Short and decelerating, with new content entering as one unit. No counting figures and
   no staggered cascades.
8. **PowerToys settings.** A heading, then a group of rows: the name and what it does at the start, its
   control at the end.

## 3. Critique of the previous screens and what changed

| Where | What read as generic or decorative | Change |
| --- | --- | --- |
| Today | "Good evening" in 29 px display type: a welcome heading, not information. | Page title "Today" like every other page; the date and what is waiting on one quiet line. |
| Today | Each job was a large filled card (16 px corners, 28 px padding) whose kind appeared twice ("Payroll closing / October 2026 — Payroll closing"). | All jobs in one group of rows; the name, then "kind · n to review"; the page's one primary button on the latest job. |
| Today | A filled red "Critical" pill on every row; three different list styles on one page. | Status as an icon and a word in the state's colour; every list is the same bordered group. |
| Sidebar | Violet count pill; 20 px icons; 44 px rows. | Neutral count; 18 px icons; 38 px rows; sidebar a step quieter than the content. |
| Inbox | 52 px table rows; the case facts as a run-on paragraph ("Employee: … October 2026 — … Updated … Reference …"). | 40 px rows; the facts as label / value pairs (the same helper now serves the Monthly closing panel). |
| Review | A 3 px coloured bar across each value tile; values in 33 px coloured type; "One at a time / List" on a row of its own. | A colour dot before each source's name; 26 px values, with the first group of equal values in the text colour; the view switch at the end of the stage tab row. |
| Settings | A filled card per section with a form inside it; the text-size sample floating without a label. | Headed groups of rows (PowerToys); the sample sits under "Text size" as its description. |
| Everywhere | 16 px corners, 18 px body text, 46 px buttons, an accent border on every hovered button, tinted gradient icon tiles, painted cards with drop shadows and gradients, count-up figures, staggered entrances, icons glued to their words ("⤓Export"). | 6 / 8 px corners, 16 px body text, 37 px buttons, neutral hover, plain line icons, flat cards, figures shown at once, one short entrance, 6 px of air between icon and words. |

Defects found while comparing:

- A button that switched from primary to plain kept its white icon, which vanished in the light theme
  ("Replace" on the Files step). Buttons now repaint their icon when the variant changes (`set_variant`).
- "MB 300" in Arabic is now "300 MB".
- "1 cases" is now "1 case" (counted noun).
- Latin values in the Arabic facts panel now sit on the reading-start side.

## 4. Tokens after the refinement

| Token | Dark | Light | Use |
| --- | --- | --- | --- |
| `sidebar` / `base` / `card` | #0F0F11 / #141416 / #1A1A1D | #F3F3F1 / #FBFBFA / #FFFFFF | Menu, page, group |
| `line` | #26262B | #E4E4E0 | Hairlines between rows and around groups |
| `stroke` | #4C4C54 | #AFAFA8 | Outlines of fields, buttons and check boxes |
| `text` / `text2` / `text3` | #ECECEE / #AEAEB6 / #8E8E97 | #19191D / #54545C / #6A6A72 | Body / secondary / meta |
| `accent` (fill) | #635AE0 | #5546D6 | Main button, selection marks |
| `accent_fg` (words, icons) | #A79EFF | #5546D6 | Links, accent icons |

Contrast (WCAG 2), measured from the tokens:

| Pair | Dark | Light |
| --- | --- | --- |
| text on page / on card | 15.6 / 14.7 | 16.9 / 17.5 |
| text2 on page / on card | 8.3 / 7.9 | 7.2 / 7.5 |
| text3 on page / on card | 5.7 / 5.3 | 5.2 / 5.4 |
| white on the accent button | 5.2 | 6.5 |
| accent words on card | 7.4 | 6.5 |
| error / review / success on card | 7.1 / 9.1 / 8.4 | 6.5 / 5.9 / 5.4 |
| control outline on page | 2.2 (was 1.8) | 2.1 (was 1.6) |

Type at 100 % Windows scaling:

| Role | Size and weight |
| --- | --- |
| body | 16 px |
| captions and section headings | 14 px |
| tables and menu | 15 px |
| card and employee titles | 19 px semibold |
| page titles | 26 px semibold |

**Settings > Text size** at 115 / 130 / 150 % still scales everything; 115 % gives the earlier 18 px body.

## 5. Verification

- Tests: 446 pass locally, including 7 new ones in `tests/ui/test_reference_refinement.py`.
  - `ruff check`, `ruff format --check` and `mypy` are clean.
  - The GUI walk-throughs finish in English and Arabic: `gui_reconcile` and `gui_operations` in each
    language, and `gui_tools`.
  - The frozen build passes its self-test (25/25).
- `qa/ux/calm_ledger_gallery.py` in ten combinations: English and Arabic, dark and light, 1500×920,
  1280×720, and 1920×1080 at 125 % and 150 %. The layout audit ran on every screen.
  - Every combination reported 0 layout problems.
  - Screens: `docs/ux/evidence/refined/refined_*.png`. English and Arabic, dark and light, at 1500×920 are
    kept; the small-screen and scaled sets were audited but not kept, to spare the repository.
  - Before / after pairs: `docs/ux/evidence/refined/compare_*.png`. The previous screens remain as
    `docs/ux/evidence/calm_*.png`.
- Visual comparison with the references, judged by eye from the screenshots above. Tests do not judge looks.
  - **Hierarchy:** one title per page, quiet meta lines and section headings, the work area brighter than
    the menu. This now matches Linear's inverted-L chrome more closely than before.
  - **Spacing and density:** rows of 38–62 px, close to Linear's lists and the PowerToys settings rows.
    Before, every element was padded for 18 px text.
  - **Controls:** 6 px corners, neutral hover and a single primary button, as in Fluent controls.
  - **Tables:** 40 px rows with hairlines and a muted header, as in Linear and Plane lists.
  - **Colour:** violet now appears at most two or three times per screen.

## 6. Limits, stated plainly

- All screens were rendered off-screen from HRFlow's real window code, with the bundled fonts. They were not
  re-checked on the owner's monitors, where Windows font smoothing may differ slightly.
- Linear does not publish its exact colours or sizes. Its look was matched by eye from its own product
  images and design posts, not copied.
- The default body text is smaller (18 → 16 px). Users who want the earlier size choose 115 % in Settings.
- Some areas were left as they were, apart from the shared tokens and components:
  - the single-file tools' result pages;
  - the Monthly closing step layouts;
  - the folded charts under "Your file checks".
