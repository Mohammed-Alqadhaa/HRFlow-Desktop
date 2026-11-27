"""Side-by-side fidelity sheets: the approved prototype's screen (left) and HRFlow's real screen (right).

Run:  python qa/ux/selvedge_compare.py PROTO_DIR APP_DIR OUT_DIR
      PROTO_DIR holds headless-Edge renders of the prototype at 1500x920 (p0_en.png ...),
      APP_DIR the selvedge gallery shots (sv_en_dashboard.png ...).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))

from PySide6.QtCore import QRect, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

PAIRS = [
    ("dashboard", "p0_en", "sv_en_dashboard"),
    ("dashboard_ar", "p0_ar", "sv_ar_dashboard"),
    ("inbox", "p1_en", "sv_en_inbox"),
    ("compare", "p2_en", "sv_en_compare_matching"),
    ("compare_ar", "p2_ar", "sv_ar_compare_matching"),
    ("review", "p3_en", "sv_en_review"),
    ("review_light", "p3_en_light", "sv_en_light_review"),
    ("closing", "p4_en", "sv_en_closing"),
    ("tools", "p5_en", "sv_en_tools"),
    ("settings", "p6_en", "sv_en_settings"),
    ("desk_inspect", "tool_inspect", "sv_en_desk_inspect"),
    ("desk_validate", "tool_validate", "sv_en_desk_validate"),
    ("desk_clean", "tool_clean", "sv_en_desk_clean"),
    ("desk_compare", "tool_compare", "sv_en_desk_compare"),
    ("desk_monthly", "tool_monthly", "sv_en_desk_monthly"),
    ("desk_merge", "tool_merge", "sv_en_desk_merge"),
    ("desk_attendance", "tool_attendance", "sv_en_desk_attendance"),
    ("desk_leave", "tool_leave", "sv_en_desk_leave"),
    ("desk_payroll", "tool_payroll", "sv_en_desk_payroll"),
    ("desk_contracts", "tool_contracts", "sv_en_desk_contracts"),
    ("desk_documents", "tool_documents", "sv_en_desk_documents"),
    ("desk_department", "tool_department", "sv_en_desk_department"),
    ("desk_payroll_ar", "tool_payroll_ar", "sv_ar_desk_payroll"),
]


def sheet(proto: QImage, app: QImage, title: str) -> QImage:
    w = 1500
    h = 920
    gap = 24
    head = 54
    out = QImage(w * 2 + gap * 3, h + head + gap, QImage.Format.Format_RGB32)
    out.fill(QColor("#101012"))
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    f = QFont("Segoe UI", 15)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("#f2efe7"))
    p.drawText(QRect(gap, 0, w, head), Qt.AlignmentFlag.AlignVCenter, f"Prototype · {title}")
    p.drawText(
        QRect(gap * 2 + w, 0, w, head),
        Qt.AlignmentFlag.AlignVCenter,
        f"HRFlow 1.3.0.dev5 (real engine, synthetic files) · {title}",
    )
    p.drawImage(
        QRect(gap, head, w, h),
        proto.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation),
    )
    p.drawImage(
        QRect(gap * 2 + w, head, w, h),
        app.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation),
    )
    p.end()
    return out.scaledToWidth(2000, Qt.TransformationMode.SmoothTransformation)


def main() -> None:
    proto_dir, app_dir, out_dir = (Path(a) for a in sys.argv[1:4])
    out_dir.mkdir(parents=True, exist_ok=True)
    _app = QApplication.instance() or QApplication(sys.argv[:1])
    for name, proto, app in PAIRS:
        a, b = proto_dir / f"{proto}.png", app_dir / f"{app}.png"
        if not (a.exists() and b.exists()):
            print("skip", name)
            continue
        sheet(QImage(str(a)), QImage(str(b)), name).save(str(out_dir / f"compare_{name}.png"))
        print("sheet", name)


if __name__ == "__main__":
    main()
