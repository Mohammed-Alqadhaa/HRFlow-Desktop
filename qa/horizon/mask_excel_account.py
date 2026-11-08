"""Mask the signed-in Office account name in the Excel title bar of captured screenshots.

The Excel captures (excel_screenshots.ps1) show the window exactly as Excel draws it, including the
account name at the right of the title bar. That is personal data unrelated to the evidence, so it
is covered before the images are committed. Usage: python qa/horizon/mask_excel_account.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

EVID = Path(__file__).resolve().parents[2] / "docs" / "qa" / "evidence"

for png in sorted(EVID.glob("excel_*.png")):
    img = Image.open(png).convert("RGB")
    w, _ = img.size
    bar = img.getpixel((w // 2 + 400, 8))  # title-bar background colour
    ImageDraw.Draw(img).rectangle([w - 520, 0, w - 170, 50], fill=bar)
    img.save(png)
    print("masked", png.name)
