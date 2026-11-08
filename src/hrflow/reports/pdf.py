"""PDF summary report (reportlab).

Arabic text is shaped (letter joining) and reordered for display with
``arabic-reshaper`` and ``python-bidi``. A Unicode font shipped with Windows
(Tahoma / Arial / Segoe UI) is used so Arabic glyphs render; nothing is downloaded.
"""

from __future__ import annotations

import datetime as dt
import os
import re
from collections import Counter
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from hrflow import APP_NAME, __version__
from hrflow.core.models import SEVERITY_ORDER, Severity, TaskResult
from hrflow.core.progress import NULL_PROGRESS, Progress
from hrflow.i18n import tr, value_text
from hrflow.reports.localize import localize_value
from hrflow.reports.review import build_review

_ARABIC = re.compile("[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]")
MAX_PDF_FINDINGS = 300
_FONT_CANDIDATES = [
    ("tahoma.ttf", "tahomabd.ttf"),
    ("arial.ttf", "arialbd.ttf"),
    ("segoeui.ttf", "segoeuib.ttf"),
]
_font_cache: tuple[str, str] | None = None


def _fonts() -> tuple[str, str]:
    global _font_cache
    if _font_cache:
        return _font_cache
    windir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    for regular, bold in _FONT_CANDIDATES:
        rp, bp = windir / regular, windir / bold
        if rp.exists():
            try:
                pdfmetrics.registerFont(TTFont("HRFlowSans", str(rp)))
                pdfmetrics.registerFont(TTFont("HRFlowSans-Bold", str(bp if bp.exists() else rp)))
                _font_cache = ("HRFlowSans", "HRFlowSans-Bold")
                return _font_cache
            except Exception:  # noqa: S112 - try next font
                continue
    _font_cache = ("Helvetica", "Helvetica-Bold")
    return _font_cache


# python-bidi implements explicit embeddings but not the newer isolates (it raises on them), and
# source cells copied from Windows or Word can contain them (QA-D16): map isolates to embeddings.
_LRE, _RLE, _PDF = "‪", "‫", "‬"
_STRONG_RTL = re.compile("[֐-ࣿיִ-﷿ﹰ-﻿]")
_STRONG_LTR = re.compile("[A-Za-zÀ-ɏ]")
# A signed number ("-250.00", "-146.73%") or an ISO date stays one left-to-right unit, so the minus
# sign is shown directly before the digits and dates read 2026-10-05 as in the Excel report, instead
# of "250.00-" and "05-10-2026" inside right-to-left text (QA-D17).
_SIGNED = re.compile(r"(?<![\w.])(\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2})?|[-−+]\d[\d,]*(?:\.\d+)?%?)")


def _embeddings(s: str) -> str:
    if not any(c in s for c in "⁦⁧⁨⁩"):
        return s
    out = []
    for i, c in enumerate(s):
        if c == "⁦":
            out.append(_LRE)
        elif c == "⁧":
            out.append(_RLE)
        elif c == "⁨":  # first strong isolate: direction of the first strong character after it
            rest = s[i + 1 :]
            r, left = _STRONG_RTL.search(rest), _STRONG_LTR.search(rest)
            out.append(_RLE if r and (not left or r.start() < left.start()) else _LRE)
        elif c == "⁩":
            out.append(_PDF)
        else:
            out.append(c)
    return "".join(out)


def shape(text: Any) -> str:
    s = "" if text is None else str(text)
    if _ARABIC.search(s):
        import arabic_reshaper
        from bidi.algorithm import get_display

        s = _SIGNED.sub(_LRE + r"\1" + _PDF, _embeddings(s))
        s = get_display(arabic_reshaper.reshape(s))
        s = s.translate({ord(_LRE): None, ord(_RLE): None, ord(_PDF): None})
    return s


def write_pdf(
    path: Path,
    result: TaskResult,
    lang: str = "en",
    progress: Progress = NULL_PROGRESS,
    generated: dt.datetime | None = None,
) -> None:
    generated = generated or dt.datetime.now()
    regular, bold = _fonts()
    align = TA_RIGHT if lang == "ar" else TA_LEFT
    st_title = ParagraphStyle("t", fontName=bold, fontSize=16, leading=20, alignment=align, spaceAfter=6)
    st_h = ParagraphStyle(
        "h",
        fontName=bold,
        fontSize=11.5,
        leading=15,
        alignment=align,
        spaceBefore=8,
        spaceAfter=4,
        textColor=colors.HexColor("#1F3A5F"),
    )
    st_p = ParagraphStyle("p", fontName=regular, fontSize=8.5, leading=11, alignment=align)
    st_cell = ParagraphStyle("c", fontName=regular, fontSize=7.5, leading=9.5, alignment=align)
    review = build_review(result)

    def P(text: Any, style: ParagraphStyle = st_p) -> Paragraph:
        return Paragraph(escape(shape(text)), style)

    def kv_table(rows: list[tuple[str, Any]], widths: tuple[float, float]) -> Table:
        data = [[P(k, st_cell), P(v, st_cell)] for k, v in rows]
        if lang == "ar":
            data = [list(reversed(r)) for r in data]
            widths = (widths[1], widths[0])
        t = Table(data, colWidths=list(widths))
        t.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#B8C2CC")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    (
                        "BACKGROUND",
                        (0 if lang != "ar" else 1, 0),
                        (0 if lang != "ar" else 1, -1),
                        colors.HexColor("#EEF2F6"),
                    ),
                ]
            )
        )
        return t

    page = landscape(A4)
    doc = SimpleDocTemplate(
        str(path),
        pagesize=page,
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title=tr("task." + result.task, lang),
        author=APP_NAME,
    )
    width = page[0] - 24 * mm
    story: list = [P(tr("task." + result.task, lang), st_title)]
    story.append(
        kv_table(
            [
                (tr("rep.generated", lang), generated.strftime("%Y-%m-%d %H:%M")),
                (tr("rep.application", lang), f"{APP_NAME} {__version__}"),
                (tr("rep.export_status", lang), tr(review.export_status, lang)),
            ],
            (60 * mm, width - 60 * mm),
        )
    )

    story.append(P(tr("rep.input_files", lang), st_h))
    story.append(
        kv_table(
            [
                (
                    tr("role." + i.role, lang) if i.role else tr("rep.file", lang),
                    f"{i.label} - {i.rows} {tr('rep.rows', lang)}, {i.columns} {tr('rep.columns', lang)}",
                )
                for i in result.inputs
            ]
            or [("-", "-")],
            (60 * mm, width - 60 * mm),
        )
    )

    story.append(P(tr("rep.key_figures", lang), st_h))
    figures = [
        (tr("stat." + k, lang), result.stats[k])
        for k in (
            "input_records",
            "output_records",
            "valid_records",
            "invalid_records",
            "duplicate_candidates",
            "missing_values",
            "proposed_changes",
            "unresolved",
        )
        if k in result.stats
    ]
    figures += [(localize_value(k, lang) or k, v) for k, v in result.extra_stats]
    figures += [(tr("sev." + s.value, lang), result.count(s)) for s in Severity]
    story.append(kv_table(figures, (90 * mm, width - 90 * mm)))

    story.append(P(tr("rep.rules", lang), st_h))
    story.append(
        kv_table(
            [
                (tr(k, lang), value_text(localize_value(v, lang) if isinstance(v, str) else v, lang))
                for k, v in result.rules
            ]
            or [("-", "-")],
            (90 * mm, width - 90 * mm),
        )
    )
    progress.update(0.4, "stage.exporting")

    notes = [*review.warnings_text, *result.notes]
    if notes:
        story.append(P(tr("rep.notes", lang), st_h))
        for n in notes:
            story.append(P("• " + tr(n, lang, errors=review.errors, reviews=review.reviews)))

    if result.findings:
        story.append(P(tr("rep.findings_by_type", lang), st_h))
        counts = Counter((f.severity, f.code) for f in result.findings)
        rows = sorted(counts.items(), key=lambda x: (SEVERITY_ORDER[x[0][0]], -x[1]))
        story.append(
            kv_table(
                [
                    (f"{tr('sev.' + s.value, lang)} - {localize_value('code.' + c, lang)}", n)
                    for (s, c), n in rows
                ],
                (150 * mm, width - 150 * mm),
            )
        )

        shown = sorted(result.findings, key=lambda f: (SEVERITY_ORDER[f.severity], f.source, f.row or 0))
        shown = [f for f in shown if f.severity != Severity.INFO][:MAX_PDF_FINDINGS]
        if shown:
            story.append(P(tr("rep.exceptions", lang), st_h))
            header = [
                tr("col.severity", lang),
                tr("col.source_row", lang),
                tr("col.record", lang),
                tr("col.column", lang),
                tr("col.explanation", lang),
            ]
            widths = [22 * mm, 18 * mm, 35 * mm, 40 * mm, width - 115 * mm]
            data = [[P(h, st_cell) for h in header]]
            for f in shown:
                data.append(
                    [
                        P(tr("sev." + f.severity.value, lang), st_cell),
                        P(f.row or "", st_cell),
                        P(f.key or "", st_cell),
                        P(f.column or "", st_cell),
                        P(f.message(lang), st_cell),
                    ]
                )
            if lang == "ar":
                data = [list(reversed(r)) for r in data]
                widths = list(reversed(widths))
            t = Table(data, colWidths=widths, repeatRows=1)
            t.setStyle(
                TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#B8C2CC")),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3A5F")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ]
                )
            )
            story.append(t)
            remaining = sum(1 for f in result.findings if f.severity != Severity.INFO) - len(shown)
            if remaining > 0:
                story.append(Spacer(1, 4))
                story.append(P(tr("rep.more_in_excel", lang, count=remaining)))
    progress.update(0.7, "stage.exporting")

    def footer(canvas, doc_) -> None:
        canvas.saveState()
        canvas.setFont(regular, 7)
        canvas.drawString(
            12 * mm, 6 * mm, f"{APP_NAME} {__version__} - {generated:%Y-%m-%d %H:%M} - {doc_.page}"
        )
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    progress.update(1.0, "stage.exporting", force=True)
