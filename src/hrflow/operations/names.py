"""Names of the employees in an operation's cases, read from its loaded files.

The owner approved keeping these names in the local operations file so that lists and search can show
people instead of row numbers. Limits:

* only employees that appear in a case, and only when the case is tied to an employee number (a record
  matched by its identifier), never a row without one;
* the name as written in the first loaded file that has a name column; never used to match records;
* kept in the operations file on this PC, removed with the operation, never written to the log;
* the user can switch it off and clear what is kept (Settings > Privacy).
"""

from __future__ import annotations

from typing import Any

from hrflow.core.models import Dataset

ID_KEYS = ("employee_id", "national_id")


def _columns(mapping: dict[str, Any] | None) -> tuple[list[str], str | None]:
    """(identifier columns, name column) of a stored mapping (reconciliation or monthly closing)."""
    if not mapping:
        return [], None
    ids: list[str] = []
    name = None
    if isinstance(mapping.get("ids"), dict):  # reconciliation: {"ids": {...}, "fields": {"name": ...}}
        ids = [c for c in mapping["ids"].values() if isinstance(c, str) and c]
        raw = mapping.get("fields")
        fields: dict[str, Any] = raw if isinstance(raw, dict) else {}
        name = fields.get("name") if isinstance(fields.get("name"), str) else None
    else:  # monthly closing: {"employee_id": ..., "name": ...}
        ids = [mapping[k] for k in ID_KEYS if isinstance(mapping.get(k), str) and mapping.get(k)]
        name = mapping.get("name") if isinstance(mapping.get("name"), str) else None
    return ids, name


def collect(
    keys: set[str], datasets: dict[str, Dataset], mappings: dict[str, dict[str, Any] | None]
) -> dict[str, str]:
    """Employee number -> name for ``keys``, from the first file that has both columns."""
    out: dict[str, str] = {}
    want = {k.strip() for k in keys if k}
    for role, ds in datasets.items():
        id_cols, name_col = _columns(mappings.get(role))
        if not name_col or name_col not in ds.df.columns:
            continue
        names = ds.df[name_col].to_list()
        for col in id_cols:
            if col not in ds.df.columns:
                continue
            for k, v in zip(ds.df[col].to_list(), names, strict=False):
                key = "" if k is None else str(k).strip()
                if key in want and key not in out and v not in (None, ""):
                    out[key] = str(v).strip()
    return out
