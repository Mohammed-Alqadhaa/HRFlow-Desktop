"""Saved file profiles (Feature 7).

A profile stores how a recurring file should be processed: expected column
names, column mappings, matching keys, date formats and task options. It never
stores employee records - only header names and settings. Profiles are JSON files
in the user's application-data folder.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from hrflow.core.errors import ConfigError
from hrflow.utils.appdirs import profiles_dir
from hrflow.utils.paths import atomic_write
from hrflow.utils.text import normalize_header

PROFILE_VERSION = 1
MAX_PROFILE_BYTES = 256 * 1024
MATCH_THRESHOLD = 0.6


@dataclass
class Profile:
    name: str
    task: str
    expected_columns: dict[str, list[str]] = field(default_factory=dict)  # slot -> header names
    mappings: dict[str, dict[str, Any]] = field(default_factory=dict)  # slot -> role -> column(s)
    options: dict[str, Any] = field(default_factory=dict)
    description: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created: str = field(default_factory=lambda: dt.datetime.now().isoformat(timespec="seconds"))
    updated: str = ""
    version: int = PROFILE_VERSION


@dataclass
class ProfileMatch:
    profile: Profile
    score: float
    missing: list[str]
    unexpected: list[str]

    @property
    def exact(self) -> bool:
        return not self.missing and not self.unexpected


def _json_safe(value: Any) -> Any:
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, set | tuple):
        return [_json_safe(v) for v in value]
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if value is None or isinstance(value, str | int | float | bool):
        return value
    return str(value)


class ProfileStore:
    def __init__(self, directory: Path | None = None) -> None:
        self.dir = directory or profiles_dir()
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, profile_id: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{6,32}", profile_id):
            raise ConfigError("err.profile_invalid")
        return self.dir / f"{profile_id}.json"

    def profiles(self, task: str | None = None) -> list[Profile]:
        out = []
        for p in sorted(self.dir.glob("*.json")):
            try:
                prof = self._read(p)
            except ConfigError:
                continue
            if task is None or prof.task == task:
                out.append(prof)
        return sorted(out, key=lambda x: x.name.casefold())

    def _read(self, path: Path) -> Profile:
        if path.stat().st_size > MAX_PROFILE_BYTES:
            raise ConfigError("err.profile_invalid")
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return Profile(
                name=str(raw["name"]),
                task=str(raw["task"]),
                expected_columns={
                    str(k): [str(c) for c in v] for k, v in raw.get("expected_columns", {}).items()
                },
                mappings={str(k): dict(v) for k, v in raw.get("mappings", {}).items()},
                options=dict(raw.get("options", {})),
                description=str(raw.get("description", "")),
                id=str(raw.get("id") or path.stem),
                created=str(raw.get("created", "")),
                updated=str(raw.get("updated", "")),
                version=int(raw.get("version", 1)),
            )
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ConfigError("err.profile_invalid") from exc

    def get(self, profile_id: str) -> Profile:
        return self._read(self._path(profile_id))

    def save(self, profile: Profile) -> Profile:
        if not profile.name.strip():
            raise ConfigError("err.profile_name")
        profile.updated = dt.datetime.now().isoformat(timespec="seconds")
        data = json.dumps(_json_safe(asdict(profile)), ensure_ascii=False, indent=2)
        if len(data.encode("utf-8")) > MAX_PROFILE_BYTES:
            raise ConfigError("err.profile_too_large")
        atomic_write(self._path(profile.id), lambda tmp: tmp.write_text(data, encoding="utf-8"))
        return profile

    def delete(self, profile_id: str) -> None:
        p = self._path(profile_id)
        if p.exists():
            p.unlink()

    def export_to(self, profile_id: str, target: Path) -> None:
        data = self._path(profile_id).read_text(encoding="utf-8")
        atomic_write(target, lambda tmp: tmp.write_text(data, encoding="utf-8"))

    def import_from(self, source: Path) -> Profile:
        prof = self._read(source)
        prof.id = uuid.uuid4().hex[:12]
        return self.save(prof)

    def match(self, task: str, slot: str, columns: list[str]) -> list[ProfileMatch]:
        """Profiles of ``task`` whose expected columns resemble ``columns`` (best first)."""
        have = {normalize_header(c): c for c in columns}
        results: list[ProfileMatch] = []
        for prof in self.profiles(task):
            expected = prof.expected_columns.get(slot)
            if not expected:
                continue
            exp = {normalize_header(c): c for c in expected}
            common = set(have) & set(exp)
            union = set(have) | set(exp)
            score = len(common) / len(union) if union else 0.0
            if score >= MATCH_THRESHOLD:
                results.append(
                    ProfileMatch(
                        prof,
                        score,
                        missing=[exp[k] for k in exp if k not in have],
                        unexpected=[have[k] for k in have if k not in exp],
                    )
                )
        return sorted(results, key=lambda m: -m.score)
