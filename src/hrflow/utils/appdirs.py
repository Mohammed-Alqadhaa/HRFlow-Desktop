"""Per-user application folders (no administrator rights needed)."""

from __future__ import annotations

import os
from pathlib import Path

_OVERRIDE_ENV = "HRFLOW_HOME"


def app_data_dir() -> Path:
    """Folder for settings and profiles: ``%APPDATA%\\HRFlow`` (or ``$HRFLOW_HOME``)."""
    override = os.environ.get(_OVERRIDE_ENV)
    base = (
        Path(override)
        if override
        else Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "HRFlow"
    )
    base.mkdir(parents=True, exist_ok=True)
    return base


def log_dir() -> Path:
    override = os.environ.get(_OVERRIDE_ENV)
    if override:
        base = Path(override) / "logs"
    else:
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "HRFlow" / "logs"
    base.mkdir(parents=True, exist_ok=True)
    return base


def profiles_dir() -> Path:
    d = app_data_dir() / "profiles"
    d.mkdir(parents=True, exist_ok=True)
    return d
