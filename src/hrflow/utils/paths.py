"""File-system safety: path validation, safe output names and atomic writes."""

from __future__ import annotations

import contextlib
import os
import re
import secrets
from collections.abc import Callable, Iterable, Iterator
from datetime import datetime
from pathlib import Path

from hrflow.core.errors import UnsafePathError

_WINDOWS_RESERVED = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

INPUT_EXTENSIONS = {".xlsx", ".xlsm", ".xls", ".csv", ".txt"}
OUTPUT_EXTENSIONS = {".xlsx", ".csv", ".pdf", ".json"}


def sanitize_filename(name: str, default: str = "output") -> str:
    """Make a string safe to use as a single file name on Windows."""
    cleaned = _INVALID_CHARS.sub("_", name).strip().rstrip(".")
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        cleaned = default
    stem = cleaned.split(".")[0].upper()
    if stem in _WINDOWS_RESERVED:
        cleaned = "_" + cleaned
    return cleaned[:150]


def _is_device_path(raw: str) -> bool:
    r = raw.replace("/", "\\")
    return r.startswith(("\\\\.\\", "\\\\?\\")) or bool(re.match(r"^\\\\\?\\GLOBALROOT", r, re.I))


def validate_input_path(path: str | os.PathLike[str], max_bytes: int | None = None) -> Path:
    """Validate a user-selected input file. Raises :class:`UnsafePathError`."""
    raw = os.fspath(path)
    if not raw or "\x00" in raw or _is_device_path(raw):
        raise UnsafePathError("err.path_invalid", file=raw)
    p = Path(raw)
    if p.suffix.lower() not in INPUT_EXTENSIONS:
        raise UnsafePathError("err.unsupported_type", file=p.name, ext=p.suffix or "-")
    try:
        resolved = p.resolve(strict=True)
    except (FileNotFoundError, OSError) as exc:
        raise UnsafePathError("err.file_not_found", file=p.name) from exc
    if not resolved.is_file():
        raise UnsafePathError("err.file_not_found", file=p.name)
    if max_bytes is not None and resolved.stat().st_size > max_bytes:
        raise UnsafePathError(
            "err.file_too_large",
            file=p.name,
            size_mb=resolved.stat().st_size // (1024 * 1024),
            limit_mb=max_bytes // (1024 * 1024),
        )
    return resolved


def validate_output_path(
    path: str | os.PathLike[str], protected: Iterable[str | os.PathLike[str]] = ()
) -> Path:
    """Validate an export destination.

    * the directory must exist,
    * the extension must be one HRFlow writes,
    * the file name must be valid on Windows,
    * it must never be one of the imported source files (originals are never overwritten).
    """
    raw = os.fspath(path)
    if not raw or "\x00" in raw or _is_device_path(raw):
        raise UnsafePathError("err.path_invalid", file=raw)
    p = Path(raw)
    if p.suffix.lower() not in OUTPUT_EXTENSIONS:
        raise UnsafePathError("err.unsupported_output", file=p.name)
    if sanitize_filename(p.name) != p.name:
        raise UnsafePathError("err.path_invalid", file=p.name)
    parent = p.parent.resolve()
    if not parent.is_dir():
        raise UnsafePathError("err.folder_missing", folder=str(parent))
    target = parent / p.name
    for src in protected:
        try:
            if Path(src).resolve() == target:
                raise UnsafePathError("err.overwrite_source", file=p.name)
            if target.exists() and Path(src).exists() and os.path.samefile(src, target):
                raise UnsafePathError("err.overwrite_source", file=p.name)
        except OSError:
            continue
    return target


def suggest_output_name(source_label: str, task_label: str, ext: str, when: datetime | None = None) -> str:
    when = when or datetime.now()
    stem = Path(source_label.split(" [")[0]).stem if source_label else "HRFlow"
    return sanitize_filename(f"{stem} - {task_label} - {when:%Y%m%d-%H%M}") + ext


def unique_path(path: Path) -> Path:
    """Return ``path`` or ``path (2)``... so that an existing file is never replaced silently."""
    if not path.exists():
        return path
    i = 2
    while True:
        candidate = path.with_name(f"{path.stem} ({i}){path.suffix}")
        if not candidate.exists():
            return candidate
        i += 1


@contextlib.contextmanager
def atomic_write_path(target: Path) -> Iterator[Path]:
    """Yield a temporary path in the destination folder; move it over ``target`` on success.

    If writing fails (or is cancelled) the temporary file is removed and ``target`` is
    left untouched, so a half-written report can never replace a good one.
    """
    target = Path(target)
    tmp = _create_temp(target)
    try:
        yield tmp
        try:
            os.replace(tmp, target)
        except PermissionError as exc:  # target open in Excel / read-only
            raise UnsafePathError("err.file_in_use", file=target.name) from exc
    except BaseException:
        with contextlib.suppress(OSError):
            tmp.unlink()
        raise


def _create_temp(target: Path, attempts: int = 20) -> Path:
    """Create an empty temporary file next to ``target``.

    ``tempfile.mkstemp`` is not used: on Windows it retries up to ``TMP_MAX`` (2**31) times
    when the folder denies writing, which hangs the export instead of failing.
    """
    for _ in range(attempts):
        tmp = target.parent / f".~hrflow-{secrets.token_hex(6)}{target.suffix}.tmp"
        try:
            fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600)
        except FileExistsError:
            continue
        except PermissionError as exc:
            raise UnsafePathError("err.folder_not_writable", folder=str(target.parent)) from exc
        os.close(fd)
        return tmp
    raise UnsafePathError("err.folder_not_writable", folder=str(target.parent))


def atomic_write(target: Path, writer: Callable[[Path], object]) -> Path:
    with atomic_write_path(target) as tmp:
        writer(tmp)
    return target
