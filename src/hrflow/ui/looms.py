"""Purpose-specific woven drawings, ported from the approved prototype and fed with real data.

``reconciliation_flow`` is the dashboard's loom (prototype ``loom()``): the source registers enter as
bands of threads (one colour per source, thread count in proportion to its rows), cross through the
Employee ID and Field match stages, and leave as cleared employees; every employee with an open case
leaves the Field match stage as its own exception thread (key colour) towards "open". The end numbers
are real counts from ``operations.summary``.

``source_ribbon``, ``decision_path`` and ``theme_fabric`` are the smaller weaves of Compare files,
Employee review and the Settings finishes.
"""

from __future__ import annotations

import math

from hrflow.i18n import tr
from hrflow.operations.summary import WorkSummary
from hrflow.ui.weave import Fiber, Mark, Probe

LOOM_VIEW = (1030.0, 222.0)
_BANDS = ((47, 89, 56), (104, 123, 68), (163, 150, 82))  # y0, ym, ye per band (prototype)


def fmt_int(n: int | None) -> str:
    return "—" if n is None else f"{n:,}"


def reconciliation_flow(s: WorkSummary, mirror: bool = False) -> tuple[list[Fiber], list[Mark], list[Probe]]:
    fibers: list[Fiber] = []
    marks: list[Mark] = []
    probes: list[Probe] = []
    # the dotted warp grid
    for x in range(25, 1020, 23):
        for y in range(22, 208, 20):
            marks.append(Mark("dot", x, y, tone="line", opacity=0.48, radius=0.8))
    sources = s.sources[:3]
    biggest = max([src.rows for src in sources] + [1])

    def flow(x: float, y: float) -> str:
        return f"{x:.2f} {y:.2f}"

    order = 0
    for b, src in enumerate(sources):
        y0, ym, ye = _BANDS[b]
        n = max(5, min(17, round(17 * math.sqrt(src.rows / biggest)))) if src.rows else 5
        mid = n // 2
        for j in range(n):
            t = j / max(1, n - 1)
            q = (t - 0.5) * 22
            wave = math.sin(t * math.pi) * 22
            d = (
                f"M{flow(38, y0 + q)} C{flow(151, y0 + q)} {flow(164, ym + wave + q)} {flow(264, ym + q)} "
                f"S{flow(390, 62 + (2 - b) * 23 + q - wave)} {flow(475, 83 + b * 18 + q)} "
                f"S{flow(635, 148 - b * 18 + wave + q)} {flow(706, 109 + b * 5 + q)} "
                f"S{flow(839, ye + q * 0.5)} {flow(910, ye + q * 0.46)}"
            )
            fibers.append(Fiber(d, src.tone, 1.15, 0.44 + 0.4 * t, order=j + 4 * b, tracer=j == mid))
            if j == mid:
                probes.append(Probe(f"band:{b}", src.name, d=d, width=19))
            order += 1
    shown = s.open_cases[:40]
    keyed: list[str] = []
    for c in shown:  # one thread per open employee, in the order the cases are listed
        k = c.employee_key or c.id
        if k not in keyed:
            keyed.append(k)
    for j, k in enumerate(keyed):
        dy = j * 2 * (5 / max(5, len(keyed)))
        d = (
            f"M{flow(470, 104 + dy)} C{flow(566, 104 + dy)} {flow(628, 98 + dy)} {flow(701, 135 + dy)} "
            f"S{flow(822, 171 + dy * 1.4)} {flow(910, 171 + dy * 1.4)}"
        )
        fibers.append(Fiber(d, "key", 1.5, 0.88, order=j + 18, tracer=j == 0, key_thread=True))
        probes.append(Probe(f"case:{k}", k, d=d, width=6))
    third = "dash.stage.fields" if s.kind == "reconcile" else "dash.stage.checks"
    for x, key in (
        (38, "dash.stage.sources"),
        (264, "dash.stage.identity"),
        (475, third),
        (706, "dash.stage.review"),
    ):
        marks.append(Mark("rule", x, 28, x2=x, y2=192, tone="line", dash=(2, 5)))
        marks.append(Mark("text", 78 if x == 38 else x, 211, tr(key), tone="muted", size=13))
    if s.counts_employees:
        top, top_word, bottom = s.cleared, tr("dash.cleared_word"), s.open_employees
    else:  # closing checks: decided and open cases
        top, top_word, bottom = s.resolved, tr("dash.decided_word"), s.open_count
    marks.append(Mark("text", 967, 62, fmt_int(top), tone="text", size=26))
    marks.append(Mark("text", 967, 83, top_word, tone="sec", size=13))
    marks.append(Mark("text", 967, 170, fmt_int(bottom if s.op else None), tone="key", size=26))
    marks.append(Mark("text", 967, 191, tr("dash.open_word"), tone="key", size=13))
    probes.append(Probe("ready", tr("dash.v.cleared"), rect=(916, 34, 104, 55)))
    probes.append(Probe("pending", tr("dash.v.open"), rect=(916, 145, 104, 55)))
    return fibers, marks, probes


def source_ribbon(tones: tuple[str, str] = ("sec", "iris")) -> tuple[list[Fiber], list[Mark], list[Probe]]:
    """intakeRibbon(): six threads meeting in the middle (the Compare files bridge, 100 x 50)."""
    fibers = []
    for v in range(6):
        d = f"M0 {8 + v * 5} C32 {8 + v * 5} 42 {40 - v * 4} 60 {26 - v * 1.3} S80 {12 + v * 3} 100 {12 + v * 3}"
        fibers.append(Fiber(d, tones[1] if v % 2 else tones[0], 1.5, 1.0, order=v, tracer=v == 1))
    return fibers, [], []


def theme_fabric(colors: list[str]) -> list[Fiber]:
    """themeFabric(): four threads in a finish's own colours (110 x 32)."""
    out = []
    for k, col in enumerate(colors):
        d = f"M2 {5 + k * 6} C32 {5 + k * 6} 36 {22 - k * 4} 57 {11 + k * 2} S84 {7 + k * 3} 107 {7 + k * 3}"
        out.append(Fiber(d, col, 1.0, 1.0, order=k))
    return out


def decision_path(
    chosen: int, n_sources: int = 2, tones: tuple[str, ...] = ("sec", "iris", "gold")
) -> list[Fiber]:
    """decisionPath(): the sources' threads run in; the chosen one carries on to the decision (510 x 92)."""
    out = []
    ys = [24 + i * (44 / max(1, n_sources - 1)) for i in range(n_sources)] if n_sources > 1 else [46]
    for i, y in enumerate(ys):
        on = i == chosen
        mid = 46 + (y - 46) * 0.4
        end_x, end_y = (500, 46.0) if on else (330, 46 + (y - 46) * 0.2)
        d = f"M10 {y:.1f} C120 {y:.1f} 170 {y:.1f} 250 {mid:.1f} S380 46 {end_x} {end_y:.1f}"
        out.append(
            Fiber(
                d,
                "key" if on else tones[i % len(tones)],
                2.2 if on else 1.3,
                1.0 if on else 0.45,
                order=i,
                tracer=on,
                key_thread=on,
            )
        )
    return out
