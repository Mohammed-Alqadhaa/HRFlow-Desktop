# HRFlow UI reset — design review and implementation spec

Status: **for review, nothing implemented.** The application code is unchanged.

Canvas with every board: https://claude.ai/artifact/J3zgQ9i4TfgofjStcgEnkk (private to the owner's account).

The boards are designs, drawn as live HTML on a design canvas. They are not screenshots of a running
build. The "Before" row is the only part that shows the real application (captures from
`docs/operations/evidence/`). All names, numbers and files are synthetic.

## 1. What is on the canvas

Each column is one screen; read down a column to compare today's app, Concept A and Concept B.

| Screen | Before | A (EN, dark) | A (AR, light) | B (EN, dark) | B (AR, light) |
|---|---|---|---|---|---|
| Today | yes | yes | yes | yes | yes |
| Inbox | yes | yes | – | yes | – |
| Compare files: add files | – | yes | – | yes | – |
| Compare files: check columns | yes | yes | – | yes | – |
| Review one employee | yes | yes | yes | yes | yes |
| Monthly closing | yes | yes | yes | yes | yes |
| Final package | – | yes | – | yes | – |
| Single-file tool (Payroll check) | yes | yes | – | yes | – |
| Settings | – | yes | – | yes | – |

Every design board has a Tweaks switch for dark/light, so all 24 design boards can be seen in both
themes. Arabic was drawn for three screens per concept, not all nine.

## 2. The two concepts

### Concept A — Premium Minimal
- One calm column of content (max 960 px) beside a plain sidebar. Hairlines separate rows; almost no boxes.
- Near-black ground, one violet accent. IBM Plex Sans + IBM Plex Sans Arabic. Base text 16 px, titles 34 px.
- Every screen is a sentence and one obvious button: "Which two files do you want to compare?",
  "9 of 412 employees need a look."
- A bottom bar that never moves: a hint on one side, the single primary button at the far end.
- Trade-off: shows less at once. An experienced user sees one employee and no queue, and Today lists
  only three waiting cases.

### Concept B — Operations Workspace
- Top bar with a breadcrumb, a counted rail, panels and tables. Graphite-blue ground, teal accent.
  Inter + Noto Sans Arabic. Base text 15 px, titles 26 px.
- Count tiles that filter (7 need your decision / 2 in progress / 5 finished), a five-stage tracker with
  a line of status under each stage, a full closing checklist with totals, a queue beside the employee
  being reviewed, number keys for decisions.
- Trade-off: more on screen to learn. Tables get tight at 1280 px or 150% scaling, and the Review screen
  has two regions to read. Teal is a break from the violet HRFlow has used so far.

## 3. Journeys (counted on the designs; file dialogs not counted)

| Journey | Concept A | Concept B |
|---|---|---|
| A. Import two files, confirm columns, compare, decide one case, save results | 8 clicks | 8 clicks (decision can be 2 keys) |
| B. Today → pay case → understand → decide → back to the queue | 3 clicks | 1 click + 2 keys, or 3 clicks |
| C. Monthly closing with 4 open cases and a missing reviewer name → package | 13 clicks | 13 clicks |
| D. Open a tool, check one file, read the result, save it | 5 clicks | 5 clicks |

The click counts are nearly the same. The difference is reading load:
- **A** asks the user to read one thing per screen. Lowest clutter, best for a first-time or older user.
  Weaker for overview: to see all checks or all cases you open a list.
- **B** answers "where does everything stand" without a click (Today, Closing), and is faster for someone
  clearing twenty cases. It costs more attention per screen.
- Confidence before consequential actions is equal: both say what will be saved, both keep
  "Prepare package" disabled with the reason written beside it.

Click counts for today's app were not measured, so no before/after number is claimed.

## 4. Recommendation

**Build Concept A, and take three things from B:**
1. Number keys 1 / 2 / 3 and Enter on the Review screen (invisible to those who do not use them).
2. B's values table (payroll / bank / difference, with file and row) as the content of A's
   "Show every value in both files".
3. B's five-stage tracker with a status line under each stage on the Monthly closing screen only,
   where "3 files read · 8 checks run · 4 left" is worth the space.

Reasons: the stated audience is older and non-technical HR staff, and A is the one a first-time user
can read without being taught. It keeps the black-and-violet identity. It also has fewer tables and
fixed-width regions, so it survives 125–150% Windows scaling and Arabic line lengths with less risk.

## 5. Design decisions worth knowing

- **Status is never colour alone.** Every state is icon + word ("Affects pay", "Check record", "In order").
- **Two kinds of case only.** "Affects pay" and "Check record" replace finer severity labels in lists.
- **One primary button per screen**, always at the end of the bottom bar (right in English, left in Arabic).
- **Sentences instead of labels.** The case is stated as a sentence; decisions are full sentences.
- **"What HRFlow noticed"** appears only when the engine has an objective fact (here: the difference
  equals one allowance). It never suggests which side is right. If the engine has no such fact for a
  case, the block is absent.
- **Privacy is visible**: ID and account numbers are partly hidden on every screen; "works offline" is
  stated in the frame.
- **Arabic**: full mirror, including the bottom bar and arrows. Numbers, amounts, employee numbers, file
  names and paths stay left-to-right in Western digits. Currency is written after the amount (ر.س).
  Terms used: مسير الرواتب, الإقفال الشهري, الوارد, الرقم الوظيفي, بدل النقل. Line height is larger in
  Arabic (1.7) and letter-spacing is off.

## 6. Design system (Concept A)

Colour tokens

| Token | Dark | Light | Use |
|---|---|---|---|
| bg | #0F0F12 | #FAFAF7 | window |
| surface | #17171C | #FFFFFF | hero block, inputs, value cells |
| raised | #202027 | #F0F0EA | selected nav item, neutral chip |
| line | #2C2C35 | #E2E2D9 | hairlines, input borders |
| text | #F3F3F6 | #17171C | |
| muted | #A8A8B6 | #5A5A66 | secondary text (≥ 6:1 on bg) |
| accent | #A094FF | #5B45E0 | primary button, links, focus ring |
| accent-ink | #14111F | #FFFFFF | text on accent |
| ok / warn / bad | #66D3A6 / #F1BB60 / #FF9288 | #17794E / #8A5A00 / #B3261E | text + icon on a 9–13% tint of itself |

Type: IBM Plex Sans and IBM Plex Sans Arabic (both OFL, to be bundled; no download at run time).
34/600 page title · 21 case sentence · 30/600 key value · 16.5/500 row title · 16 body ·
14.5 secondary · 13.5 chip. Nothing below 13 px.

Spacing and shape: 4 px grid. Page padding 56/48. Section gap 28. Row min-height 68, tool rows 60.
Radius: 18 hero, 16 value block and drop zone, 14 choice and note, 12 button and input, 10 nav item,
8 chip. No shadows, no gradients, no blur.

Targets: buttons 48 high, nav items and small buttons 44, choices 56–60. Focus ring 2 px accent, 2 px offset.

Components: sidebar · bottom action bar · step trail (numbered, tick when done) · list row
(chip, title, sentence, trailing text/arrow) · status chip · value block (two cells) · note ·
choice (radio row) · segmented control · drop zone · plain table · field · quiet button.

## 7. Implementation notes for PySide6 (after approval)

- Everything drawn is flat and achievable in Qt widgets + QSS: fills, 1 px lines, rounded rects.
  The selected-choice highlight uses a dynamic property, not a CSS-only trick.
- Scope is the presentation layer: `theme` tokens, shared components, `nav`, `dashboard`, `inbox_page`,
  `recon_*`, `ops_*`, `task_panel`, settings. Engines, store and exports are not touched.
- **Things on the boards that may not exist yet and need a decision, not just styling:**
  - Text size setting (Standard / Large / Extra large).
  - "Same as Windows" appearance option.
  - "What HRFlow noticed" — depends on which facts the engines already record per case.
  - Number-key shortcuts on Review.
  - The exact list and names of files in the closing package must follow what the app really writes.
- The decision sentences must map one-to-one onto the existing decision values; no new decision types.
- Verification after implementation: full test suite, GUI interaction tests, real captures in
  EN/AR × dark/light at 1500×920, 1366×768 and 1280×720, frozen build self-test, installer check in CI.

## 8. Not done in this round

- Arabic boards for Inbox, Compare, Package, Tool and Settings.
- Empty and error states beyond the empty second-file slot (first run, unreadable file, nothing to review).
- The "All tools" picker and dialogs.
- Small-window (1280×720) versions of the boards.
- No user testing; the journey table is an expert count, not measured behaviour.
