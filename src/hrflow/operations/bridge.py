"""HRFlow Bridge: deterministic, template-driven conversion of a validated dataset into a destination layout.

A :class:`BridgeProfile` lists the destination columns in order. Each column takes its value from one
source column, a documented concatenation of source columns, a constant, or stays blank, then applies
an explicit type and format (text with optional zero padding, integer, decimal with fixed places,
date, time) and optional value mapping. Nothing is guessed silently:

* a source value that cannot be converted is an error on that row (never dropped or rounded);
* a decimal that would need rounding to fit the destination's places is an error;
* the transformer never removes records - exclusions happen only through accepted cases before;
* financially sensitive columns mapped to a different money role (e.g. gross pay into a basic
  salary column) are reported and need explicit confirmation.

There is no expression language: only the column operations listed above.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import re
import uuid
from dataclasses import asdict, dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import polars as pl
import xlsxwriter

from hrflow.core.models import ROW_COL
from hrflow.core.roles import match_score
from hrflow.utils.paths import atomic_write
from hrflow.utils.sanitize import is_formula_like
from hrflow.validation import values as V

DATE_FORMATS = {
    "YYYY-MM-DD": "%Y-%m-%d",
    "DD/MM/YYYY": "%d/%m/%Y",
    "MM/DD/YYYY": "%m/%d/%Y",
    "YYYY/MM/DD": "%Y/%m/%d",
    "DD-MM-YYYY": "%d-%m-%Y",
    "DD.MM.YYYY": "%d.%m.%Y",
    "YYYYMMDD": "%Y%m%d",
}
TIME_FORMATS = {"HH:MM": "%H:%M", "HH:MM:SS": "%H:%M:%S", "HHMM": "%H%M"}
TYPES = ("text", "number", "integer", "decimal", "date", "time")
"""``number``: any exact amount, written unchanged (no rounding, no fixed places)."""
KINDS = ("column", "concat", "constant", "blank")
MONEY_ROLES = ("salary", "gross", "net", "housing", "transport", "other_allowance", "overtime_amount")
EXCEL_MAX_CELL = 32_767


@dataclass
class DestColumn:
    name: str
    kind: str = "column"
    source: str = ""
    parts: list[str] = field(default_factory=list)
    separator: str = " "
    constant: str = ""
    type: str = "text"
    fmt: str = ""
    required: bool = False
    default: str | None = None
    value_map: dict[str, str] = field(default_factory=dict)
    map_strict: bool = False
    pad: int = 0

    def sources(self) -> list[str]:
        if self.kind == "column":
            return [self.source] if self.source else []
        if self.kind == "concat":
            return [p for p in self.parts if p]
        return []


@dataclass
class BridgeProfile:
    name: str
    destination: str = ""
    columns: list[DestColumn] = field(default_factory=list)
    key_columns: list[str] = field(default_factory=list)
    source_columns: list[str] = field(default_factory=list)
    output: str = "xlsx"  # "xlsx" | "csv"
    sheet_name: str = "Data"
    csv_delimiter: str = ","
    csv_bom: bool = True
    date_input_format: str = "auto"
    numbers_as_numbers: bool = True
    confirmed_roles: list[str] = field(
        default_factory=list
    )  # destination columns whose role mismatch was confirmed
    id: str = field(default_factory=lambda: "bp-" + uuid.uuid4().hex[:10])
    version: int = 1

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("version", None)
        return d

    @staticmethod
    def from_dict(d: dict[str, Any], version: int = 1) -> BridgeProfile:
        cols = [DestColumn(**c) for c in d.get("columns", [])]
        rest = {k: v for k, v in d.items() if k not in ("columns", "version")}
        return BridgeProfile(columns=cols, version=version, **rest)

    def fingerprint(self) -> str:
        return hashlib.sha256(
            json.dumps(self.to_dict(), sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()


# ---------------------------------------------------------------------------- issues
@dataclass
class BridgeIssue:
    level: str  # "block" | "confirm" | "info"
    code: str
    column: str | None = None
    row: int | None = None  # source row number (as in the original file)
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class BridgeResult:
    df: pl.DataFrame  # destination layout, all text; ROW_COL kept for traceability (not exported)
    issues: list[BridgeIssue]
    source_rows: int
    output_rows: int
    money_check: list[tuple[str, str, str]]  # (destination column, source total, output total)

    @property
    def blocks(self) -> list[BridgeIssue]:
        return [i for i in self.issues if i.level == "block"]

    @property
    def confirmations(self) -> list[BridgeIssue]:
        return [i for i in self.issues if i.level == "confirm"]

    @property
    def ok(self) -> bool:
        return not self.blocks and not self.confirmations

    def export_frame(self) -> pl.DataFrame:
        return self.df.drop(ROW_COL) if ROW_COL in self.df.columns else self.df


def _money_role(header: str) -> str | None:
    """The money meaning of a header (deterministic synonym match), or None."""
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", header).replace("_", " ")
    best, role = 0, None
    for r in MONEY_ROLES:
        s = max(match_score(r, header), match_score(r, spaced))
        if s > best:
            best, role = s, r
    return role if best >= 46 else None


def check_profile(profile: BridgeProfile, source_columns: list[str]) -> list[BridgeIssue]:
    """Structural checks that do not need the data: names, sources, types, money roles."""
    issues: list[BridgeIssue] = []
    names = [c.name.strip() for c in profile.columns]
    if not names:
        issues.append(BridgeIssue("block", "bridge.no_columns"))
    for n in {n for n in names if names.count(n) > 1}:
        issues.append(BridgeIssue("block", "bridge.duplicate_name", n))
    if any(not n for n in names):
        issues.append(BridgeIssue("block", "bridge.empty_name"))
    for k in profile.key_columns:
        if k not in names:
            issues.append(BridgeIssue("block", "bridge.key_unknown", k))
    missing_src = [s for s in profile.source_columns if s not in source_columns]
    if missing_src:
        issues.append(
            BridgeIssue("block", "bridge.schema_changed", params={"columns": ", ".join(missing_src)})
        )
    for c in profile.columns:
        if c.kind not in KINDS:
            issues.append(BridgeIssue("block", "bridge.bad_kind", c.name))
            continue
        if c.type not in TYPES:
            issues.append(BridgeIssue("block", "bridge.bad_type", c.name))
        if c.type == "date" and c.fmt not in DATE_FORMATS:
            issues.append(BridgeIssue("block", "bridge.bad_format", c.name, params={"format": c.fmt}))
        if c.type == "time" and c.fmt not in TIME_FORMATS:
            issues.append(BridgeIssue("block", "bridge.bad_format", c.name, params={"format": c.fmt}))
        if c.type == "decimal" and not (c.fmt.isdigit() and 0 <= int(c.fmt) <= 6):
            issues.append(BridgeIssue("block", "bridge.bad_places", c.name))
        if c.kind == "column" and not c.source:
            issues.append(BridgeIssue("block", "bridge.no_source", c.name))
        if c.kind == "concat" and len(c.sources()) < 2:
            issues.append(BridgeIssue("block", "bridge.concat_parts", c.name))
        if c.kind == "concat" and c.type in ("integer", "decimal", "number"):
            issues.append(BridgeIssue("block", "bridge.concat_numeric", c.name))
        for s in c.sources():
            if s not in source_columns:
                issues.append(BridgeIssue("block", "bridge.source_missing", c.name, params={"source": s}))
        if (
            c.kind == "constant"
            and c.constant
            and is_formula_like(c.constant)
            and V.parse_decimal(c.constant) is None
        ):
            issues.append(BridgeIssue("block", "bridge.formula_value", c.name))
        # money roles: never let a gross amount fill a basic-salary column (or similar) silently
        if c.kind == "column" and c.source:
            dst, src = _money_role(c.name), _money_role(c.source)
            if dst and src and dst != src and c.name not in profile.confirmed_roles:
                issues.append(
                    BridgeIssue(
                        "confirm",
                        "bridge.money_role_mismatch",
                        c.name,
                        params={"source": c.source, "src_role": f"mrole.{src}", "dst_role": f"mrole.{dst}"},
                    )
                )
            if (
                dst
                and c.type not in ("decimal", "integer", "number")
                and c.name not in profile.confirmed_roles
            ):
                issues.append(BridgeIssue("confirm", "bridge.money_as_text", c.name))
    return issues


# ---------------------------------------------------------------------------- conversion
def _convert(col: DestColumn, raw: str | None, date_fmt: str) -> tuple[str | None, str | None]:
    """(value, error code) for one cell."""
    v = None if raw is None else str(raw)
    if v is not None and not v.strip():
        v = None
    if v is not None and col.value_map:
        if v.strip() in col.value_map:
            v = col.value_map[v.strip()]
        elif col.map_strict:
            return None, "bridge.unmapped_value"
    if v is None and col.default is not None and col.default != "":
        v = col.default
    if v is None:
        return None, "bridge.required_missing" if col.required else None
    s = v.strip()
    if col.type == "text":
        out = v if col.kind == "constant" else s
        if col.pad and s.isdigit():
            out = s.zfill(col.pad)
        if is_formula_like(out) and V.parse_decimal(out) is None:
            return None, "bridge.formula_value"
        if len(out) > EXCEL_MAX_CELL:
            return None, "bridge.too_long"
        return out, None
    if col.type == "number":
        d = V.parse_decimal(s)
        if d is None:
            return None, "bridge.not_number"
        return format(d, "f"), None
    if col.type == "integer":
        d = V.parse_decimal(s)
        if d is None or d != d.to_integral_value():
            return None, "bridge.not_integer"
        return str(int(d)), None
    if col.type == "decimal":
        d = V.parse_decimal(s)
        if d is None:
            return None, "bridge.not_number"
        places = int(col.fmt or "2")
        q = Decimal(1).scaleb(-places)
        r = d.quantize(q, rounding=ROUND_HALF_UP)
        if r != d:
            return None, "bridge.would_round"
        return f"{r:.{places}f}", None
    if col.type == "date":
        d8 = V.parse_date_value(s, date_fmt)
        if d8 is None:
            return None, "bridge.not_date"
        return d8.strftime(DATE_FORMATS[col.fmt]), None
    if col.type == "time":
        m = V.parse_time_value(s)
        if m is None or not 0 <= m < 24 * 60:
            return None, "bridge.not_time"
        return dt.time(m // 60, m % 60).strftime(TIME_FORMATS[col.fmt]), None
    return None, "bridge.bad_type"


def transform(df: pl.DataFrame, profile: BridgeProfile, max_issue_rows: int = 500) -> BridgeResult:
    """Apply ``profile`` to ``df`` (text columns + ``ROW_COL``) and validate the result."""
    source_columns = [c for c in df.columns if c != ROW_COL]
    issues = check_profile(profile, source_columns)
    n = df.height
    rows = df[ROW_COL].to_list() if ROW_COL in df.columns else list(range(2, n + 2))
    if any(i.level == "block" for i in issues):
        empty = pl.DataFrame({ROW_COL: rows}, schema={ROW_COL: pl.Int64})
        return BridgeResult(empty, issues, n, 0, [])
    out: dict[str, list[str | None]] = {}
    per_code: dict[tuple[str, str], int] = {}
    money: list[tuple[str, str, str]] = []
    for col in profile.columns:
        if col.kind == "column":
            src = df[col.source].to_list()
        elif col.kind == "concat":
            parts = [df[p].to_list() for p in col.parts]
            src = [
                None
                if all(p[i] in (None, "") for p in parts)
                else col.separator.join(str(p[i]).strip() for p in parts if p[i] not in (None, ""))
                for i in range(n)
            ]
        elif col.kind == "constant":
            src = [col.constant] * n
        else:
            src = [None] * n
        vals: list[str | None] = []
        for i, raw in enumerate(src):
            v, err = _convert(col, raw, profile.date_input_format)
            if err:
                k = (col.name, err)
                per_code[k] = per_code.get(k, 0) + 1
                if per_code[k] <= max_issue_rows:
                    issues.append(
                        BridgeIssue("block", err, col.name, rows[i], {"value_present": raw not in (None, "")})
                    )
            vals.append(v)
        out[col.name] = vals
        # exactness of money: the converted values must add up to exactly the source values
        if col.type in ("decimal", "number") and col.kind == "column":
            src_total = sum(
                (V.parse_decimal(str(x)) or Decimal(0) for x in src if x not in (None, "")), Decimal(0)
            )
            out_total = sum((Decimal(x) for x in vals if x is not None), Decimal(0))
            money.append((col.name, str(src_total), str(out_total)))
            if src_total != out_total and not any(k[0] == col.name for k in per_code):
                issues.append(
                    BridgeIssue(
                        "block",
                        "bridge.total_changed",
                        col.name,
                        params={"source": str(src_total), "output": str(out_total)},
                    )
                )
    for (name, err), count in per_code.items():
        if count > max_issue_rows:
            issues.append(
                BridgeIssue("block", "bridge.more_rows", name, params={"code": err, "count": count})
            )
    frame = pl.DataFrame(
        {ROW_COL: rows, **out}, schema={ROW_COL: pl.Int64, **{c.name: pl.String for c in profile.columns}}
    )
    # destination keys must be unique
    if profile.key_columns and n:
        keyed = frame.select(ROW_COL, *profile.key_columns)
        dup = keyed.filter(pl.struct(profile.key_columns).is_duplicated())
        for r in dup[ROW_COL].to_list()[:max_issue_rows]:
            issues.append(BridgeIssue("block", "bridge.duplicate_key", ", ".join(profile.key_columns), r))
        blank_keys = keyed.filter(pl.any_horizontal(pl.col(k).is_null() for k in profile.key_columns))
        for r in blank_keys[ROW_COL].to_list()[:max_issue_rows]:
            issues.append(BridgeIssue("block", "bridge.key_blank", ", ".join(profile.key_columns), r))
    if frame.height != n:
        issues.append(
            BridgeIssue("block", "bridge.record_count", params={"source": n, "output": frame.height})
        )
    return BridgeResult(frame, issues, n, frame.height, money)


# ---------------------------------------------------------------------------- export
def _is_exact_number(s: str) -> bool:
    """True when Excel's double stores this decimal text and reads it back unchanged."""
    if not re.match(r"^-?\d+(\.\d+)?$", s):
        return False
    digits = len(s.replace("-", "").replace(".", "").lstrip("0"))
    return digits <= 15 and Decimal(repr(float(s))) == Decimal(s)


def write_output(path: Path, result: BridgeResult, profile: BridgeProfile) -> Path:
    """Write the destination file atomically. Refuses a result that did not pass validation."""
    if not result.ok:
        raise ValueError("bridge result not validated")
    df = result.export_frame()
    types = {c.name: c.type for c in profile.columns}

    if profile.output == "csv":

        def write_csv(tmp: Path) -> None:
            with tmp.open("w", encoding="utf-8-sig" if profile.csv_bom else "utf-8", newline="") as fh:
                w = csv.writer(fh, delimiter=profile.csv_delimiter, quoting=csv.QUOTE_MINIMAL)
                w.writerow(df.columns)
                for row in df.iter_rows():
                    w.writerow(["" if v is None else v for v in row])

        return atomic_write(path, write_csv)

    def write_xlsx(tmp: Path) -> None:
        wb = xlsxwriter.Workbook(
            str(tmp), {"strings_to_formulas": False, "strings_to_numbers": False, "strings_to_urls": False}
        )
        ws = wb.add_worksheet(profile.sheet_name[:31] or "Data")
        head = wb.add_format({"bold": True})
        text = wb.add_format({"num_format": "@"})
        fmts: dict[str, Any] = {}
        for c in profile.columns:
            if c.type == "decimal":
                places = int(c.fmt or "2")
                fmts[c.name] = wb.add_format({"num_format": "0" + ("." + "0" * places if places else "")})
            elif c.type == "integer":
                fmts[c.name] = wb.add_format({"num_format": "0"})
            elif c.type == "number":
                fmts[c.name] = wb.add_format({"num_format": "General"})
        for j, name in enumerate(df.columns):
            ws.write_string(0, j, name, head)
            ws.set_column(j, j, min(max(len(name) + 2, 10), 40))
        for i, row in enumerate(df.iter_rows(), start=1):
            for j, v in enumerate(row):
                if v is None:
                    continue
                name = df.columns[j]
                if (
                    profile.numbers_as_numbers
                    and types[name] in ("decimal", "integer", "number")
                    and _is_exact_number(v)
                ):
                    ws.write_number(i, j, float(v), fmts[name])
                else:
                    ws.write_string(i, j, v, text)
        ws.freeze_panes(1, 0)
        wb.close()

    return atomic_write(path, write_xlsx)


def read_back(path: Path, profile: BridgeProfile) -> tuple[list[str], list[list[str | None]]]:
    """Re-open a written destination file and return its header and rows as text (numbers exact)."""
    if path.suffix.lower() == ".csv":
        enc = "utf-8-sig" if profile.csv_bom else "utf-8"
        with path.open(encoding=enc, newline="") as fh:
            rows = list(csv.reader(fh, delimiter=profile.csv_delimiter))
        csv_rows: list[list[str | None]] = [[None if v == "" else v for v in r] for r in rows[1:]]
        return rows[0], csv_rows
    from python_calamine import CalamineWorkbook

    wb = CalamineWorkbook.from_path(str(path))
    try:
        it = iter(wb.get_sheet_by_index(0).to_python(skip_empty_area=False))
        header = [str(v) for v in next(it)]
        places = {c.name: int(c.fmt or "2") for c in profile.columns if c.type == "decimal"}
        numbers = {c.name for c in profile.columns if c.type == "number"}
        body: list[list[str | None]] = []
        for r in it:
            out: list[str | None] = []
            for name, v in zip(header, r, strict=False):
                if v is None or v == "":
                    out.append(None)
                elif isinstance(v, float | int) and not isinstance(v, bool):
                    d = Decimal(repr(v)) if isinstance(v, float) else Decimal(v)
                    if name in places:
                        out.append(f"{d:.{places[name]}f}")
                    elif name in numbers:
                        out.append(format(d, "f"))
                    else:
                        out.append(str(int(d)))
                else:
                    out.append(str(v))
            body.append(out)
        return header, body
    finally:
        wb.close()


def suggest_profile(name: str, source_columns: list[str]) -> BridgeProfile:
    """A starting profile that copies the source columns as text (the user edits it; nothing is assumed)."""
    return BridgeProfile(
        name=name,
        columns=[DestColumn(name=c, source=c) for c in source_columns],
        source_columns=list(source_columns),
    )
