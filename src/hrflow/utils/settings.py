"""Application settings stored as JSON in the user's profile folder."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from hrflow.utils.appdirs import app_data_dir
from hrflow.utils.paths import atomic_write

log = logging.getLogger(__name__)
TEXT_SCALES = (100, 115, 130, 150)
FINISH_NAMES = ("selvedge", "obsidian", "sapphire", "amethyst", "emerald", "copper")
MOTION_MODES = ("full", "reduced", "off")
STAR_MODES = ("soft", "static", "off")


@dataclass
class Settings:
    language: str = "en"  # "en" | "ar"
    theme: str = "dark"  # "dark" | "light"
    max_file_mb: int = 300
    default_output_dir: str = ""
    include_source_row: bool = True
    report_language: str = "auto"  # "auto" (= UI language) | "en" | "ar"
    write_numbers_as_numbers: bool = True
    confirm_before_export: bool = True
    reduce_motion: bool = False
    sidebar_collapsed: bool = False
    keep_history: bool = True
    reviewer_label: str = ""  # optional name shown with locally recorded decisions (not an identity check)
    text_scale: int = 100  # interface text size in percent: 100, 115, 130 or 150
    remember_names: bool = True  # keep the names of matched employees in the local operations file
    finish: str = "selvedge"  # appearance finish (Settings > Appearance)
    motion: str = ""  # interaction motion: "full" | "reduced" | "off" ("" = from reduce_motion)
    stars: str = "soft"  # workspace stars: "soft" (drifting) | "static" | "off"

    @property
    def max_file_bytes(self) -> int:
        return max(1, self.max_file_mb) * 1024 * 1024

    def validate(self) -> Settings:
        if self.language not in ("en", "ar"):
            self.language = "en"
        if self.theme not in ("dark", "light"):
            self.theme = "dark"
        if self.finish not in FINISH_NAMES:
            self.finish = "selvedge"
        if self.motion not in MOTION_MODES:
            self.motion = "reduced" if self.reduce_motion else "full"
        self.reduce_motion = self.motion != "full"  # older code reads the boolean
        if self.stars not in STAR_MODES:
            self.stars = "soft"
        if self.report_language not in ("auto", "en", "ar"):
            self.report_language = "auto"
        try:
            self.max_file_mb = int(self.max_file_mb)
        except (TypeError, ValueError):
            self.max_file_mb = 300
        self.max_file_mb = min(max(self.max_file_mb, 1), 4096)
        try:
            self.text_scale = int(self.text_scale)
        except (TypeError, ValueError):
            self.text_scale = 100
        if self.text_scale not in TEXT_SCALES:
            self.text_scale = min(TEXT_SCALES, key=lambda v: abs(v - self.text_scale))
        return self


def settings_path() -> Path:
    return app_data_dir() / "settings.json"


def load_settings(path: Path | None = None) -> Settings:
    path = path or settings_path()
    if not path.exists():
        return Settings()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log.warning("settings file unreadable; defaults used")
        return Settings()
    known = {f.name for f in fields(Settings)}
    values = {k: v for k, v in raw.items() if k in known} if isinstance(raw, dict) else {}
    try:
        return Settings(**values).validate()
    except TypeError:
        return Settings()


def save_settings(settings: Settings, path: Path | None = None) -> None:
    path = path or settings_path()
    data = json.dumps(asdict(settings.validate()), indent=2, ensure_ascii=False)
    atomic_write(path, lambda tmp: tmp.write_text(data, encoding="utf-8"))
