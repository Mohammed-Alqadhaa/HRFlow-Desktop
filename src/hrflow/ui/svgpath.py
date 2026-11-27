"""A small SVG path reader for the woven drawings (M L H V C S Q T Z, absolute and relative).

The woven charts are written the way the approved prototype writes them, as path strings in a
view box, so their geometry can be compared line by line. Paths are normalised to absolute
commands; a path made only of point pairs (M L C S Q T) can then be "waved": every interior y
value moves with the prototype's ``waveShape`` ripple, which keeps both endpoints still.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from PySide6.QtCore import QPointF
from PySide6.QtGui import QPainterPath

_TOKEN = re.compile(r"[MmLlHhVvCcSsQqTtZz]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_ARITY = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "Z": 0}


@dataclass
class Path:
    """Absolute commands; ``nums`` is the flat list of every coordinate in order."""

    cmds: list[tuple[str, int]]  # (command, number of values)
    nums: list[float]

    @property
    def pairs_only(self) -> bool:
        return all(c in "MLCSQT" for c, _n in self.cmds)

    def with_nums(self, nums: list[float]) -> Path:
        return Path(self.cmds, nums)


def parse(d: str) -> Path:
    tokens = _TOKEN.findall(d)
    cmds: list[tuple[str, int]] = []
    nums: list[float] = []
    i, cmd = 0, ""
    cx = cy = sx = sy = 0.0
    while i < len(tokens):
        t = tokens[i]
        if t.isalpha():
            cmd = t
            i += 1
            if cmd in "Zz":
                cmds.append(("Z", 0))
                cx, cy = sx, sy
                continue
        if not cmd:
            raise ValueError(f"path starts without a command: {d[:30]}")
        up = cmd.upper()
        n = _ARITY[up]
        vals = [float(v) for v in tokens[i : i + n]]
        if len(vals) < n:
            break
        i += n
        rel = cmd.islower()
        if up == "H":
            x = vals[0] + (cx if rel else 0)
            cmds.append(("L", 2))
            nums += [x, cy]
            cx = x
        elif up == "V":
            y = vals[0] + (cy if rel else 0)
            cmds.append(("L", 2))
            nums += [cx, y]
            cy = y
        else:
            pts = []
            for k in range(0, n, 2):
                x, y = vals[k], vals[k + 1]
                if rel:
                    x, y = x + cx, y + cy
                pts += [x, y]
            cmds.append((up, n))
            nums += pts
            cx, cy = pts[-2], pts[-1]
            if up == "M":
                sx, sy = cx, cy
                cmd = "l" if rel else "L"  # extra pairs after a move are lines
    return Path(cmds, nums)


def to_qpath(path: Path, transform=None) -> QPainterPath:
    """Build a QPainterPath; ``transform`` maps (x, y) view-box points to widget points."""
    out = QPainterPath()
    nums = path.nums
    k = 0
    cx = cy = 0.0
    last_c2: tuple[float, float] | None = None  # for S
    last_q: tuple[float, float] | None = None  # for T

    def tp(x: float, y: float) -> QPointF:
        if transform is None:
            return QPointF(x, y)
        return transform(x, y)

    for c, n in path.cmds:
        v = nums[k : k + n]
        k += n
        if c == "M":
            out.moveTo(tp(v[0], v[1]))
            cx, cy = v[0], v[1]
            last_c2 = last_q = None
        elif c == "L":
            out.lineTo(tp(v[0], v[1]))
            cx, cy = v[0], v[1]
            last_c2 = last_q = None
        elif c == "C":
            out.cubicTo(tp(v[0], v[1]), tp(v[2], v[3]), tp(v[4], v[5]))
            last_c2 = (v[2], v[3])
            cx, cy = v[4], v[5]
            last_q = None
        elif c == "S":
            c1 = (2 * cx - last_c2[0], 2 * cy - last_c2[1]) if last_c2 else (cx, cy)
            out.cubicTo(tp(*c1), tp(v[0], v[1]), tp(v[2], v[3]))
            last_c2 = (v[0], v[1])
            cx, cy = v[2], v[3]
            last_q = None
        elif c == "Q":
            out.quadTo(tp(v[0], v[1]), tp(v[2], v[3]))
            last_q = (v[0], v[1])
            cx, cy = v[2], v[3]
            last_c2 = None
        elif c == "T":
            q = (2 * cx - last_q[0], 2 * cy - last_q[1]) if last_q else (cx, cy)
            out.quadTo(tp(*q), tp(v[0], v[1]))
            last_q = q
            cx, cy = v[0], v[1]
            last_c2 = None
        elif c == "Z":
            out.closeSubpath()
            last_c2 = last_q = None
    return out


def wave(path: Path, phase: float, group: int, strand: int, amplitude: float) -> list[float]:
    """The prototype's ``waveShape``: interior y values ripple, endpoints and every x stay put."""
    nums = path.nums
    if not path.pairs_only or len(nums) < 4:
        return list(nums)
    last = len(nums) - 2
    x0 = nums[0]
    span = nums[last] - x0
    if abs(span) < 1:
        return list(nums)
    out = list(nums)
    for i in range(1, len(nums), 2):
        if i in (1, last + 1):
            continue
        x = (nums[i - 1] - x0) / span
        envelope = math.sin(math.pi * x)
        ripple = math.sin(phase - 7.8 * x + group * 0.48 + strand * 0.055) + 0.29 * math.sin(
            2 * phase - 12 * x + group * 0.73 - strand * 0.023
        )
        out[i] = nums[i] + amplitude * envelope * ripple
    return out
