"""File intake for compare files and monthly closing, as the native file cards do it.

The host's own file dialog first; then, when a workbook has several data sheets, the sheet is asked for
before anything is imported; then the import runs as a job (hashed, imported and hashed again by
``operations.service.import_file``); a CSV file whose text encoding is ambiguous turns into an encoding
question instead of a dead end. Supported formats, size limits and path checks are the importer's own.

A pending question is kept per screen, job and slot until it is answered or the slot gets another file. The
sheet of a file already registered can be chosen again: the same file is imported again with that sheet.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from hrflow.i18n import tr
from hrflow.webhost.contract import ContractError, engine_text

Register = Callable[[Any, Any, int, str], None]  # (ImportRequest, Dataset, size, sha256) -> None


@dataclass
class Pending:
    path: str
    sheets: list[str] = field(default_factory=list)  # data sheets to choose from (empty: not a question)
    sheet: str | None = None
    candidates: dict[str, str] | None = None  # encoding -> the first lines decoded with it
    suggested: str | None = None


class Intake:
    def __init__(self, flow: Any) -> None:
        self.flow = flow
        self.pending: dict[tuple[str, str, str], Pending] = {}
        self._sheets: dict[tuple[str, int, int], list[str]] = {}

    # ------------------------------------------------------------------------------------------ helpers
    def data_sheets(self, path: str) -> list[str]:
        """The sheets that hold data (a CSV file has none to choose); cached per file version."""
        from hrflow.importers.loader import file_sheets

        st = os.stat(path)
        key = (path, st.st_size, st.st_mtime_ns)
        if key not in self._sheets:
            kind, sheets = file_sheets(path, self.flow.ops.max_bytes)
            self._sheets[key] = [s for s, has in sheets if has] if kind != "csv" else []
        return self._sheets[key]

    @staticmethod
    def _refuse(exc: BaseException) -> ContractError:
        return ContractError("invalid_field", engine_text(exc), "id")

    # ------------------------------------------------------------------------------------------ steps
    def begin(self, scope: str, op: Any, role: str, label: str, register: Register) -> dict[str, Any]:
        """The host's file dialog, then the sheet question or the import job."""
        paths = self.flow.api.picker(label, False)
        if not paths:
            return {"accepted": False, "cancelled": True}
        path = paths[0]
        try:
            sheets = self.data_sheets(path)
        except Exception as exc:  # unsupported type, too large, unreadable: the importer's own message
            raise self._refuse(exc) from exc
        key = (scope, op.id, role)
        if len(sheets) > 1:  # as the native card: the sheet is chosen before anything is imported
            self.pending[key] = Pending(path, sheets)
            self.flow.bump(scope)
            return {"accepted": True, "needs": "sheet"}
        self.pending.pop(key, None)
        return self.start(scope, op, role, path, sheets[0] if sheets else None, None, register)

    def start(self, scope: str, op: Any, role: str, path: str, sheet: str | None, encoding: str | None,
              register: Register) -> dict[str, Any]:  # fmt: skip
        from hrflow.core.errors import EncodingConfirmationRequired
        from hrflow.importers.loader import ImportRequest
        from hrflow.operations.service import import_file

        req = ImportRequest(path, sheet, encoding)
        key = (scope, op.id, role)
        max_bytes = self.flow.ops.max_bytes

        def job(progress: Any) -> tuple[Any, int, str]:
            return import_file(req, progress, max_bytes)

        def done(result: tuple[Any, int, str]) -> None:
            ds, size, sha = result
            self.pending.pop(key, None)
            register(req, ds, size, sha)
            self.flow.bump()

        def failed(exc: BaseException) -> None:
            if isinstance(exc, EncodingConfirmationRequired):
                self.pending[key] = Pending(path, [], sheet, dict(exc.candidates), exc.suggested)
                self.flow.bump(scope)  # a question now waits on the page

        return self.flow.api._start_scoped(scope, "selectFiles", job, done, on_failed=failed)

    def answer(self, scope: str, op: Any, aid: str, f: dict[str, Any], register: Register,
               registered_path: Callable[[str], tuple[str, str | None] | None]) -> dict[str, Any]:  # fmt: skip
        """``sheet:<slot>`` or ``encoding:<slot>``: import with the answer given in the page's field."""
        kind, _, role = aid.partition(":")
        key = (scope, op.id, role)
        pending = self.pending.get(key)
        if kind == "sheet":
            choice = f.get(f"intake.{role}.sheet")
            if pending is not None and pending.sheets:
                path, options = pending.path, pending.sheets
            else:  # a registered file: the same file again, with another sheet
                known = registered_path(role)
                if known is None:
                    raise ContractError("missing_input", tr("webhost.files_needed"), "id")
                path = known[0]
                options = self.data_sheets(path)
            if not isinstance(choice, str) or choice not in options:
                raise ContractError("invalid_field", tr("webhost.choose_sheet"), f"intake.{role}.sheet")
            return self.start(scope, op, role, path, choice, None, register)
        if kind == "encoding":
            choice = f.get(f"intake.{role}.encoding")
            if pending is None or not pending.candidates:
                raise ContractError("not_permitted", tr("webhost.not_here"), "id")
            if not isinstance(choice, str) or choice not in pending.candidates:
                raise ContractError("invalid_field", tr("webhost.choose_encoding"), f"intake.{role}.encoding")
            return self.start(scope, op, role, pending.path, pending.sheet, choice, register)
        raise ContractError("not_permitted", tr("webhost.not_here"), "id")

    # ------------------------------------------------------------------------------------------ view
    def sections(self, scope: str, op: Any, role: str, name: str,
                 registered: tuple[str, str | None] | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:  # fmt: skip
        """The questions for one slot (sheet, encoding) as sections and actions."""
        pending = self.pending.get((scope, op.id, role))
        sections: list[dict[str, Any]] = []
        actions: list[dict[str, Any]] = []
        if pending is not None and pending.candidates:
            options = [{"id": enc, "label": f"{enc} — {(preview or '').splitlines()[0][:60] if preview else ''}"}
                       for enc, preview in pending.candidates.items()]  # fmt: skip
            sections.append({"title": tr("webhost.encoding_title", source=name),
                             "note": tr("err.encoding_ambiguous", file=os.path.basename(pending.path)),
                             "fields": [{"id": f"intake.{role}.encoding", "label": tr("webhost.encoding"),
                                         "value": pending.suggested or next(iter(pending.candidates)),
                                         "options": options, "required": True}]})  # fmt: skip
            actions.append({"id": f"encoding:{role}", "operation": "configureSource",
                            "label": tr("webhost.read_with_encoding", source=name)})  # fmt: skip
            return sections, actions
        sheets = pending.sheets if pending is not None and pending.sheets else []
        current = None
        if not sheets and registered is not None:
            try:
                sheets = self.data_sheets(registered[0])
            except Exception:  # the registered file is missing or changed: the file state says so
                sheets = []
            current = registered[1]
        if len(sheets) > 1:
            note = tr("webhost.sheet_note", file=os.path.basename(pending.path if pending else registered[0]))  # type: ignore[index]
            sections.append({"title": tr("webhost.sheet_title", source=name), "note": note,
                             "fields": [{"id": f"intake.{role}.sheet", "label": tr("webhost.sheet"),
                                         "value": current or sheets[0], "required": True,
                                         "options": [{"id": s, "label": s} for s in sheets]}]})  # fmt: skip
            actions.append({"id": f"sheet:{role}", "operation": "configureSource",
                            "label": tr("webhost.read_sheet", source=name)})  # fmt: skip
        return sections, actions
