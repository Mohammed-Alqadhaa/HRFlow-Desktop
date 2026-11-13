"""Build docs/operations/evidence/gallery.html: the real screenshots, labelled, with before/after pairs.

Every picture is a capture of the application's own window (see qa/reconcile/gui_reconcile.py,
qa/operations/gui_operations.py and qa/ux/gui_tools.py), with synthetic data only. Nothing is drawn or
mocked here; this script only lays the files out. Missing files are skipped.

Run:  python qa/ux/make_gallery.py
"""

from __future__ import annotations

import html
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVID = ROOT / "docs" / "operations" / "evidence"

# (section, [(title, file stem without language prefix, "before" stem or None, note)])
SECTIONS: list[tuple[str, str, list[tuple[str, str, str | None, str]]]] = [
    (
        "Today",
        "The start screen. A Continue card names the work in progress and opens it.",
        [
            (
                "Today — continue where you stopped",
                "recon_home_continue",
                "recon_home_with_new_navigation",
                "",
            ),
            ("Today — after a single-file check", "tool_today_after_a_check", None, ""),
            ("Sidebar with “All tools” opened", "recon_home_all_tools_open", None, ""),
        ],
    ),
    (
        "Inbox",
        "Everything waiting for a decision, from every operation. Tabs with counts; taller rows.",
        [("Inbox", "recon_inbox", "recon_inbox", "")],
    ),
    (
        "Compare files",
        "Steps across the top show a tick when done. Each file shows how its columns are read.",
        [
            ("Files — how the columns are read", "recon_sources_confirmed", "recon_sources_confirmed", ""),
            ("Match — result", "recon_matching_result", None, ""),
        ],
    ),
    (
        "Review",
        "One case at a time: the values side by side, an answer in words, one button.",
        [
            ("Review — a pay difference", "recon_review_focus_pay", "recon_review_pay_difference", ""),
            ("Review — the queue", "recon_review_focus_queue", None, ""),
            ("Review — the table view is still there (“List”)", "recon_review_list", None, ""),
        ],
    ),
    (
        "Finish",
        "What is in order is one line; only what still needs someone is listed.",
        [
            ("Finish — items still open", "recon_deliverables_interim", "recon_deliverables_interim", ""),
            ("Finish — final package prepared", "recon_deliverables_final_package", None, ""),
        ],
    ),
    (
        "Monthly closing",
        "The same step buttons with ticks (the second row of steps is gone); passed checks fold away.",
        [
            ("Overview", "ops_overview", "ops_overview", ""),
            ("Files", "ops_files", "ops_files", ""),
            ("Review", "ops_resolve_center", "ops_resolve_center", ""),
            ("Finish — things still to settle", "ops_closing_blocked", "ops_closing_blocked", ""),
            ("Finish — ready", "ops_closing_ready", None, ""),
        ],
    ),
    (
        "Single-file tools",
        "Example: Payroll Check. Plain wording, and a sentence that says what to do next.",
        [
            ("Empty", "tool_payroll_empty", None, ""),
            ("File added — “Press Run”", "tool_payroll_file_added", None, ""),
            ("Result — “Press Export”", "tool_payroll_result", "tool_payroll_result", ""),
        ],
    ),
]
SMALL = [
    ("Today", "recon_home_continue"),
    ("Inbox", "recon_inbox"),
    ("Review", "recon_review_focus_pay"),
    ("Finish", "recon_deliverables_interim"),
    ("Monthly closing — Finish", "ops_closing_blocked"),
    ("Payroll Check — result", "tool_payroll_result"),
]
VARIANTS = [
    ("English · dark", "", ""),
    ("English · light", "", "_light"),
    ("Arabic · dark", "arabic_", ""),
    ("Arabic · light", "arabic_", "_light"),
]

CSS = """
:root{--bg:#f6f6f8;--card:#fff;--text:#16161d;--muted:#5d5d6b;--line:#dcdce4;--accent:#6b4eff}
@media (prefers-color-scheme: dark){
:root{--bg:#101014;--card:#1a1a21;--text:#f1f1f5;--muted:#a3a3b3;--line:#2c2c36;--accent:#a493ff}
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:16px/1.5 "Segoe UI",system-ui,sans-serif}
header,main{max-width:1500px;margin:0 auto;padding:16px}
h1{font-size:28px;margin:8px 0 4px}
h2{font-size:22px;margin:36px 0 2px;padding-top:12px;border-top:1px solid var(--line)}
h3{font-size:17px;margin:22px 0 8px}
p{margin:4px 0;color:var(--muted)}
nav{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0 0}
nav a{padding:8px 14px;border:1px solid var(--line);border-radius:999px;background:var(--card);color:var(--text)}
nav a{text-decoration:none}
nav a:hover{border-color:var(--accent)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,520px),1fr));gap:14px}
figure{margin:0;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}
figure img{display:block;width:100%;height:auto}
figcaption{padding:8px 12px;font-size:14px;color:var(--muted);display:flex;gap:8px;align-items:center}
.tag{font-size:12px;font-weight:600;padding:2px 8px;border-radius:999px;border:1px solid var(--line);color:var(--text)}
.tag.before{background:#fde8e8;color:#8a1c1c;border-color:#f3bcbc}
.tag.after{background:#e3f6e8;color:#14602b;border-color:#b3e0c0}
"""


def figure(path: Path, caption: str, tag: str = "") -> str:
    rel = path.relative_to(EVID).as_posix()
    badge = f'<span class="tag {tag}">{tag.capitalize()}</span>' if tag else ""
    return (
        f'<figure><a href="{html.escape(rel)}" target="_blank"><img loading="lazy" src="{html.escape(rel)}" '
        f'alt="{html.escape(caption)}"></a><figcaption>{badge}{html.escape(caption)}</figcaption></figure>'
    )


def build() -> tuple[str, int]:
    out: list[str] = []
    count = 0
    links = "".join(f'<a href="#s{i}">{html.escape(s[0])}</a>' for i, s in enumerate(SECTIONS))
    links += '<a href="#small">Small window</a>'
    out.append(
        "<header><h1>HRFlow — screens, as they are now</h1>"
        "<p>Every picture is a capture of the real application window with synthetic data — not a mock-up. "
        "Click a picture to open it full size. “Before” pictures are the same screens before the "
        "simplification work.</p>"
        f"<nav>{links}</nav></header><main>"
    )
    for i, (name, intro, screens) in enumerate(SECTIONS):
        out.append(f'<h2 id="s{i}">{html.escape(name)}</h2><p>{html.escape(intro)}</p>')
        for title, stem, before, _note in screens:
            figs: list[str] = []
            for label, prefix, suffix in VARIANTS:
                old = EVID / "before" / f"{prefix}{before}{suffix}.png" if before else None
                new = EVID / f"{prefix}{stem}{suffix}.png"
                if old is not None and old.is_file() and new.is_file():
                    figs.append(figure(old, label, "before"))
                    figs.append(figure(new, label, "after"))
                    count += 2
                elif new.is_file():
                    figs.append(figure(new, label))
                    count += 1
            if figs:
                out.append(f"<h3>{html.escape(title)}</h3><div class='grid'>{''.join(figs)}</div>")
    out.append(
        '<h2 id="small">Small window (1280 × 720)</h2><p>The size of a small laptop screen, and what a '
        "1920 × 1080 screen gives at 150% Windows scaling. The sidebar folds to icons.</p>"
    )
    figs = []
    for title, stem in SMALL:
        for label, prefix in (("English", ""), ("Arabic", "arabic_")):
            f = EVID / f"{prefix}{stem}_1280x720.png"
            if f.is_file():
                figs.append(figure(f, f"{title} · {label}"))
                count += 1
    out.append(f"<div class='grid'>{''.join(figs)}</div></main>")
    page = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>HRFlow screens</title><style>{CSS}</style></head><body>{''.join(out)}</body></html>"
    )
    return page, count


if __name__ == "__main__":
    page, n = build()
    (EVID / "gallery.html").write_text(page, encoding="utf-8", newline="\n")
    print(f"gallery.html: {n} pictures")
