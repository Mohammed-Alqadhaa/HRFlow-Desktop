"""The frontend/backend contract between Astra's Selvedge frontend and the HRFlow engine (revision 1.3, wire level 1.2).

Everything that crosses the boundary is plain JSON (dicts, lists, strings, numbers, booleans, null). The
frontend sends a request; the backend validates every field against this module before anything runs.
Nothing here executes code, opens arbitrary paths or reaches the network.

Value encoding: every datum the frontend shows or measures is a ``Value``::

    {"kind": "money", "raw": "8500.00", "display": "8,500", "unit": "SAR"}

``raw`` is exact (decimals as strings, never floats; integers as numbers; dates ISO 8601; null when the
cell is empty) and is what geometry may be computed from. ``display`` is the validated text to show.
A value the engine could not read keeps its original text in ``display`` with ``kind`` "invalid" and
``raw`` null: it is never turned into zero.
"""

from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal, InvalidOperation
from typing import Any

CONTRACT_VERSION = 1
CONTRACT_REVISION = "1.2"  # the wire level (`contract`) the delivered frontend checks: unchanged
CONTRACT_ADDITIONS = "1.4"  # `contractRevision`: backward-compatible additions since 1.2 (1.3, then 1.4)

ROUTES = ("dashboard", "inbox", "compare", "review", "closing", "tools", "settings")
TOOLS = (
    "inspect", "validate", "clean", "compare", "monthly", "merge",
    "attendance", "leave", "payroll", "contracts", "documents", "department",
)  # fmt: skip
OPERATIONS = (
    "selectFiles", "configureSource", "mapColumns", "runTool", "runComparison", "getEvidence",
    "saveDecision", "checkClosing", "closePeriod", "prepareExport", "exportFile", "savePreferences",
    "cancelJob",
)  # fmt: skip
JOB_STATES = ("queued", "running", "completed", "failed", "cancelled")
PAGE_SIZE = 200
MAX_PAGE_SIZE = 500

ERROR_CODES = (
    "bad_request",  # malformed envelope or field type
    "unsupported_version",
    "unknown_route",
    "unknown_tool",
    "unknown_operation",
    "not_permitted",  # operation not allowed on this route/tool
    "invalid_field",  # one field failed validation (see "field")
    "missing_input",  # a required file or column is not given
    "unknown_file",  # an opaque file token the host does not know
    "stale_revision",  # the request was built from an older state: read again
    "job_active",  # the same scope already has a running job
    "unknown_job",
    "not_cancellable",
    "not_implemented",  # declared in the contract, not wired in this build
    "engine_error",  # the engine refused the input (localized message from the engine)
    "io_error",
    "cancelled",
)


class ContractError(Exception):
    """A request the backend refuses; ``to_json`` is what the frontend's promise rejects with."""

    def __init__(self, code: str, message: str, field: str | None = None, retryable: bool = False) -> None:
        super().__init__(message)
        assert code in ERROR_CODES, code
        self.code = code
        self.message = message
        self.field = field
        self.retryable = retryable

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {"code": self.code, "message": self.message, "retryable": self.retryable}
        if self.field:
            out["field"] = self.field
        return out


# ------------------------------------------------------------------------------------------- validation
_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")
_TOKEN = re.compile(r"^f-[0-9a-f]{16}$")
_CURSOR = re.compile(r"^[0-9]{1,9}$")


# fields in one action: the page sends every field on screen (a comparison with four sources shows about 90);
# the request itself is capped at 256 KB by the channel, and each handler validates the fields it reads
MAX_FIELDS = 512


def engine_text(exc: BaseException) -> str:
    """The engine's localized message for the page, with any file path reduced to the file's name (the
    frontend never sees a path; some engine messages name the file they refer to)."""
    import ntpath

    from hrflow.i18n import tr

    key, params = getattr(exc, "key", None), getattr(exc, "params", None)
    if not isinstance(key, str) or not isinstance(params, dict):
        return tr("webhost.engine_failed")
    clean = {k: (ntpath.basename(v.rstrip("\\/")) if isinstance(v, str) and _is_path(v) else v)
             for k, v in params.items()}  # fmt: skip
    return tr(key, None, **clean)


def _is_path(v: str) -> bool:
    import ntpath
    import posixpath

    return ntpath.isabs(v) or posixpath.isabs(v) or ("\\" in v and ":" in v)


def need(obj: dict[str, Any], key: str, kind: type | tuple[type, ...], field: str | None = None) -> Any:
    if key not in obj:
        raise ContractError("bad_request", f"'{key}' is required", field or key)
    v = obj[key]
    if isinstance(v, bool) and kind in (int, (int,)):
        raise ContractError("invalid_field", f"'{key}' must be a number", field or key)
    if not isinstance(v, kind):
        raise ContractError("invalid_field", f"'{key}' has the wrong type", field or key)
    return v


def ident(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID.match(value):
        raise ContractError("invalid_field", f"'{field}' is not a valid identifier", field)
    return value


def file_token(value: Any, field: str = "file") -> str:
    if not isinstance(value, str) or not _TOKEN.match(value):
        raise ContractError("invalid_field", "not a file token", field)
    return value


def cursor(value: Any) -> int:
    if value is None:
        return 0
    if not isinstance(value, str) or not _CURSOR.match(value):
        raise ContractError("invalid_field", "not a cursor", "cursor")
    return int(value)


def envelope(req: Any, mutation: bool) -> dict[str, Any]:
    """The common checks for read and act requests."""
    if not isinstance(req, dict):
        raise ContractError("bad_request", "request must be an object")
    if req.get("version") != CONTRACT_VERSION:
        raise ContractError("unsupported_version", f"contract version {CONTRACT_VERSION} is required")
    route = req.get("route")
    if route not in ROUTES:
        raise ContractError("unknown_route", "unknown route", "route")
    tool = req.get("tool")
    if tool is not None and tool not in TOOLS:
        raise ContractError("unknown_tool", "unknown tool", "tool")
    if mutation:
        op = req.get("operation")
        if op not in OPERATIONS:
            raise ContractError("unknown_operation", "operation is not in the allowlist", "operation")
        fields = req.get("fields", {})
        if not isinstance(fields, dict) or len(fields) > MAX_FIELDS:
            raise ContractError("bad_request", "fields must be an object", "fields")
        for k, v in fields.items():
            ident(k, "fields")
            if not isinstance(v, str | int | float | bool | list | dict | type(None)):
                raise ContractError("invalid_field", "unsupported value type", k)
            if isinstance(v, str) and len(v) > 4000:
                raise ContractError("invalid_field", "value too long", k)
        if not isinstance(req.get("revision"), str):
            raise ContractError("bad_request", "'revision' is required for a change", "revision")
    return req


# ------------------------------------------------------------------------------------------- values
def _dec(v: Any) -> Decimal | None:
    if v is None:
        return None
    text = str(v).strip().replace(",", "")
    if text in ("", "None", "—", "-"):
        return None
    try:
        d = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def grouped(d: Decimal) -> str:
    """Digits grouped, the value itself unchanged (no rounding): 12000.5 -> 12,000.5."""
    return f"{d:,f}"


def amount(d: Decimal) -> str:
    """An amount as every HRFlow screen writes it: grouped, two decimals with ".00" dropped, more decimals
    kept when the engine has them (never rounded), and a true minus sign (8,356.40 / 12,000 / −2,089.10)."""
    places = -int(d.as_tuple().exponent) if isinstance(d.as_tuple().exponent, int) else 0
    text = f"{abs(d):,.{max(2, places)}f}"
    if text.endswith(".00"):
        text = text[:-3]
    return ("−" if d < 0 else "") + text


def value(
    raw: Any, kind: str = "text", unit: str | None = None, display: str | None = None
) -> dict[str, Any]:
    """A ``Value`` for the frontend. ``kind``: text, id, int, decimal, money, percent, date, time, code."""
    if raw is None or (isinstance(raw, str) and raw.strip() in ("", "None")):
        return {"kind": kind, "raw": None, "display": display or "—"}
    if kind in ("decimal", "money", "percent"):
        d = _dec(raw)
        if d is None:  # unreadable: shown as written, never counted as zero
            return {"kind": "invalid", "raw": None, "display": str(raw)}
        out: dict[str, Any] = {"kind": kind, "raw": str(d), "display": display or amount(d)}
        if kind == "percent":
            out["display"] = display or f"{amount(d)}%"
        if unit:
            out["unit"] = unit
        return out
    if kind == "int":
        d = _dec(raw)
        if d is None or d != d.to_integral_value():
            return {"kind": "invalid", "raw": None, "display": str(raw)}
        return {"kind": "int", "raw": int(d), "display": display or f"{int(d):,}"}
    if kind == "date":
        if isinstance(raw, dt.datetime):
            raw = raw.date()
        text = raw.isoformat() if isinstance(raw, dt.date) else str(raw)
        try:
            iso = dt.date.fromisoformat(text[:10]).isoformat()
        except ValueError:
            return {"kind": "invalid", "raw": None, "display": text}
        return {"kind": "date", "raw": iso, "display": display or iso}
    return {"kind": kind, "raw": str(raw), "display": display or str(raw)}
