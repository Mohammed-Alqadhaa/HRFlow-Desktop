"""Render benchmarks/results/*.json as the tables used in docs/BENCHMARKS.md."""

from __future__ import annotations

import json
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"
STEPS = [
    ("import_xlsx", "Import XLSX (15 cols)"),
    ("import_csv", "Import CSV (15 cols)"),
    ("import_attendance_xlsx", "Import punch log XLSX"),
    ("inspect", "Inspect"),
    ("clean", "Clean"),
    ("validate", "Logical validation"),
    ("compare", "Compare (5 % changed)"),
    ("attendance_audit", "Attendance audit (30 days)"),
    ("export_xlsx_clean", "Export Excel report"),
    ("export_csv_clean", "Export CSV"),
    ("export_pdf_clean", "Export PDF summary"),
]


def table(report: dict) -> str:
    rows = report["engine"]
    head = "| Step | " + " | ".join(f"{r['rows']:,} rows" for r in rows) + " |"
    sep = "|---|" + "---:|" * len(rows)
    lines = [head, sep]
    for key, label in STEPS:
        lines.append(f"| {label} | " + " | ".join(f"{r['timings_s'][key]:.2f} s" for r in rows) + " |")
    lines.append(
        "| **Peak memory (process)** | " + " | ".join(f"{r['peak_memory_mb']:.0f} MB" for r in rows) + " |"
    )
    ui = report.get("ui") or []
    if ui:
        lines += [
            "",
            "| UI responsiveness (clean task in background) | "
            + " | ".join(f"{u['rows']:,} rows" for u in ui)
            + " |",
            "|---|" + "---:|" * len(ui),
        ]
        lines.append("| Longest event-loop gap | " + " | ".join(f"{u['max_gap_ms']} ms" for u in ui) + " |")
        lines.append("| 95th percentile gap | " + " | ".join(f"{u['p95_gap_ms']} ms" for u in ui) + " |")
    return "\n".join(lines)


def main() -> None:
    for f in sorted(RESULTS.glob("benchmarks_*.json")):
        rep = json.loads(f.read_text(encoding="utf-8"))
        print(f"### {rep.get('profile', f.stem)}\n")
        print(
            f"CPU affinity {rep.get('cpu_affinity')}, Polars runtime: {rep.get('polars_runtime')}, "
            f"machine: {rep['machine']['cpu']} ({rep['machine']['ram_gb']} GB RAM), {rep['date']}\n"
        )
        print(table(rep))
        print()


if __name__ == "__main__":
    main()
