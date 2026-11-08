"""Recent work: a small local log of completed runs that powers the dashboard.

Each record keeps what is needed to reopen a run - task, input file paths and sheets,
column mapping, options, finding counts and summary figures. It never stores cell
values or employee records. The list is capped, can be disabled in Settings and is
cleared from Settings.
"""

from __future__ import annotations

import datetime as dt
import json
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from hrflow.core.models import Severity, TaskResult
from hrflow.profiles.store import _json_safe
from hrflow.utils.appdirs import app_data_dir
from hrflow.utils.paths import atomic_write

MAX_RECORDS = 40
EXPIRY_KEYS = ("expiry.expired", "expiry.within:30", "expiry.within:60", "expiry.within:90", "expiry.missing")


@dataclass
class InputRef:
    slot: str
    path: str
    sheet: str | None = None
    encoding: str | None = None
    header_row: int | None = None
    label: str = ""


@dataclass
class RunRecord:
    task: str
    inputs: list[InputRef]
    counts: dict[str, int]
    stats: dict[str, int] = field(default_factory=dict)
    expiry: dict[str, int] = field(default_factory=dict)
    mapping: dict[str, Any] = field(default_factory=dict)
    options: dict[str, Any] = field(default_factory=dict)
    extra: dict[str, Any] = field(default_factory=dict)
    profile_id: str | None = None
    exported: str | None = None
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    when: str = field(default_factory=lambda: dt.datetime.now().isoformat(timespec="seconds"))
    codes: dict[str, int] = field(default_factory=dict)  # finding code -> count (never values)

    @property
    def unresolved(self) -> int:
        return self.counts.get("error", 0) + self.counts.get("review", 0)

    @property
    def files_label(self) -> str:
        names = [i.label or Path(i.path).name for i in self.inputs]
        return names[0] + (f" +{len(names) - 1}" if len(names) > 1 else "") if names else "-"

    def missing_files(self) -> list[str]:
        return [i.label or Path(i.path).name for i in self.inputs if not Path(i.path).exists()]


def record_from_result(
    task: str,
    result: TaskResult,
    inputs: list[InputRef],
    mapping: dict[str, Any],
    options: dict[str, Any],
    extra: dict[str, Any] | None = None,
    profile_id: str | None = None,
) -> RunRecord:
    counts = {s.value: result.count(s) for s in Severity}
    expiry = {k: int(v) for k, v in result.extra_stats if k in EXPIRY_KEYS and isinstance(v, int)}
    codes: dict[str, int] = {}
    for f in result.findings:
        if f.severity in (Severity.ERROR, Severity.REVIEW, Severity.WARNING):
            codes[f.code] = codes.get(f.code, 0) + 1
    return RunRecord(
        task,
        inputs,
        counts,
        dict(result.stats),
        expiry,
        _json_safe(mapping),
        _json_safe(options),
        _json_safe(extra or {}),
        profile_id,
        codes=codes,
    )


class History:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (app_data_dir() / "history.json")

    def load(self) -> list[RunRecord]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            out = []
            known = set(RunRecord.__dataclass_fields__)
            for r in raw:
                r["inputs"] = [InputRef(**i) for i in r.get("inputs", [])]
                out.append(RunRecord(**{k: v for k, v in r.items() if k in known}))
            return out
        except (OSError, ValueError, TypeError):
            return []

    def _save(self, records: list[RunRecord]) -> None:
        data = json.dumps([asdict(r) for r in records[:MAX_RECORDS]], ensure_ascii=False, indent=1)
        atomic_write(self.path, lambda tmp: tmp.write_text(data, encoding="utf-8"))

    def add(self, record: RunRecord) -> RunRecord:
        records = [r for r in self.load() if r.id != record.id]
        records.insert(0, record)
        self._save(records)
        return record

    def mark_exported(self, record_id: str, path: str) -> None:
        records = self.load()
        for r in records:
            if r.id == record_id:
                r.exported = path
        self._save(records)

    def get(self, record_id: str) -> RunRecord | None:
        return next((r for r in self.load() if r.id == record_id), None)

    def clear(self) -> None:
        if self.path.exists():
            self.path.unlink()

    def latest_by_task(self, tasks: tuple[str, ...]) -> RunRecord | None:
        return next((r for r in self.load() if r.task in tasks), None)
