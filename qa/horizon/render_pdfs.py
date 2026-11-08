"""Render the first two pages of each exported PDF to PNG with PyMuPDF (independent renderer)."""

from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
for f in sorted((ROOT / "docs" / "qa" / "outputs" / "gui").glob("*.pdf")):
    doc = pymupdf.open(f)
    for i in range(min(2, doc.page_count)):
        doc[i].get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5)).save(ROOT / "docs" / "qa" / "evidence" / f"pdf_{f.stem}_page{i + 1}.png")
    print(f.name, doc.page_count, "pages")
    doc.close()
