"""Identify spreadsheet files by content (not just extension) and reject unsafe archives."""

from __future__ import annotations

import zipfile
from pathlib import Path

from hrflow.core.errors import FileImportError

ZIP_MAGIC = b"PK\x03\x04"
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

MAX_UNCOMPRESSED_BYTES = 2 * 1024**3
MAX_COMPRESSION_RATIO = 200
MAX_ZIP_ENTRIES = 10_000


def sniff_type(path: Path) -> str:
    """Return ``"xlsx"``, ``"xlsm"``, ``"xls"`` or ``"csv"`` based on file content.

    The extension must agree with the content, so a renamed executable or archive is
    rejected instead of being passed to a parser.
    """
    ext = path.suffix.lower()
    with path.open("rb") as fh:
        head = fh.read(8192)
    if not head:
        raise FileImportError("err.empty_file", file=path.name)
    if head.startswith(ZIP_MAGIC):
        if ext not in (".xlsx", ".xlsm"):
            raise FileImportError("err.content_mismatch", file=path.name)
        _check_ooxml(path)
        return ext.lstrip(".")
    if head.startswith(OLE_MAGIC):
        if ext in (".xlsx", ".xlsm") and _is_encrypted_ooxml(path):
            # Excel stores a password-protected .xlsx inside an OLE container
            raise FileImportError("err.encrypted_workbook", file=path.name)
        if ext != ".xls":
            raise FileImportError("err.content_mismatch", file=path.name)
        return "xls"
    if ext in (".xlsx", ".xlsm", ".xls"):
        raise FileImportError("err.corrupted", file=path.name)
    if b"\x00" in head and not head.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise FileImportError("err.binary_csv", file=path.name)
    if head.startswith(b"MZ"):
        raise FileImportError("err.content_mismatch", file=path.name)
    return "csv"


def _is_encrypted_ooxml(path: Path) -> bool:
    """True for an OLE container holding an encrypted workbook (``EncryptedPackage`` stream)."""
    marker = "EncryptedPackage".encode("utf-16-le")
    tail = b""
    with path.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            if marker in tail + chunk:
                return True
            tail = chunk[-len(marker) :]
    return False


def _check_ooxml(path: Path) -> None:
    """Validate the workbook archive before parsing (zip-bomb and structure checks)."""
    try:
        with zipfile.ZipFile(path) as zf:
            infos = zf.infolist()
            if len(infos) > MAX_ZIP_ENTRIES:
                raise FileImportError("err.unsafe_archive", file=path.name)
            names = {i.filename for i in infos}
            if "[Content_Types].xml" not in names or not any(n.startswith("xl/") for n in names):
                raise FileImportError("err.corrupted", file=path.name)
            total = 0
            for info in infos:
                if info.filename.startswith("/") or ".." in info.filename.split("/"):
                    raise FileImportError("err.unsafe_archive", file=path.name)
                total += info.file_size
                if (
                    info.compress_size
                    and info.file_size / info.compress_size > MAX_COMPRESSION_RATIO
                    and info.file_size > 10 * 1024 * 1024
                ):
                    raise FileImportError("err.unsafe_archive", file=path.name)
            if total > MAX_UNCOMPRESSED_BYTES:
                raise FileImportError("err.unsafe_archive", file=path.name)
    except zipfile.BadZipFile as exc:
        raise FileImportError("err.corrupted", file=path.name) from exc


def has_macros(path: Path) -> bool:
    """True when an .xlsx/.xlsm archive contains a VBA project (never executed by HRFlow)."""
    try:
        with zipfile.ZipFile(path) as zf:
            return any(n.lower().endswith("vbaproject.bin") for n in zf.namelist())
    except zipfile.BadZipFile:
        return False


def has_external_links(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as zf:
            return any(n.startswith("xl/externalLinks/") for n in zf.namelist())
    except zipfile.BadZipFile:
        return False
