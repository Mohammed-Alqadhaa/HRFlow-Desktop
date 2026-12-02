"""QA only: side-by-side sheets, the approved Studio (left) and the production frontend (right), same
viewport, language, finish and still motion.

    python qa/integration/design_sheets.py STUDIO_DIR PROD_DIR OUT_DIR
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PAIRS = [("dashboard", "dashboard_attendance"), ("dashboard", "dashboard_payroll"), ("dashboard", "dashboard_reconcile"),
         ("inbox", "inbox"), ("compare", "compare"), ("review", "review"), ("closing", "closing"),
         ("tools", "tools"), ("settings", "settings")] + [
    (f"desk_{t}", f"desk_{t}") for t in ("inspect", "validate", "clean", "compare", "monthly", "merge", "attendance",
                                         "leave", "payroll", "contracts", "documents", "department")]  # fmt: skip


def main() -> None:
    studio, prod, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    try:
        font = ImageFont.truetype("segoeuib.ttf", 26)
    except OSError:
        font = ImageFont.load_default()
    made = 0
    for lang in ("ar", "en"):
        for s_state, p_state in PAIRS:
            a, b = studio / f"studio_{s_state}_{lang}.png", prod / f"prod_{p_state}_{lang}.png"
            if not (a.exists() and b.exists()):
                continue
            ia, ib = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
            w, h, gap, head = max(ia.width, ib.width), max(ia.height, ib.height), 24, 56
            sheet = Image.new("RGB", (w * 2 + gap * 3, h + head + gap), (16, 16, 18))
            d = ImageDraw.Draw(sheet)
            d.text((gap, 14), f"Approved Studio v8 — {s_state} ({lang})", fill=(242, 239, 231), font=font)
            d.text((w + gap * 2, 14), f"Installed app's frontend — {p_state} ({lang})", fill=(242, 239, 231), font=font)
            sheet.paste(ia, (gap, head))
            sheet.paste(ib, (w + gap * 2, head))
            sheet.save(out / f"sheet_{p_state}_{lang}.png")
            made += 1
    print(made, "sheets")


if __name__ == "__main__":
    main()
