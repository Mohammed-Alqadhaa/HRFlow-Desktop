"""Local operational state in SQLite (standard library ``sqlite3``; no server, no network).

What is stored: operations, references to imported files (path, sheet, size, SHA-256, column
names - never their rows), column mappings, processing runs (finding counts), resolution cases
with the minimal values needed to review them (the original cell value and a proposed value),
the decision history, Bridge profiles, generated packages and an audit log.

Privacy: the database lives in the user's own profile folder (``%APPDATA%\\HRFlow\\operations``),
protected by the Windows account like the user's other documents. It is not encrypted. Case
values (for example a salary that was flagged) are stored because a correction cannot be reviewed
without them. Deleting an operation removes all of its rows; generated packages are ordinary files
in the folder the user chose and are not deleted.

Decisions and audit events are append-only: triggers refuse UPDATE and DELETE except when the
whole operation is purged.
"""

from __future__ import annotations

import contextlib
import json
import sqlite3
import threading
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from hrflow.core.errors import HRFlowError
from hrflow.operations.model import (
    Case,
    ClosingState,
    Decision,
    Operation,
    OperationKind,
    Package,
    Run,
    SourceFile,
    now_iso,
)
from hrflow.utils.appdirs import app_data_dir

SCHEMA_VERSION = 2

_MIGRATIONS: dict[int, str] = {
    1: """
CREATE TABLE operations(
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  kind TEXT NOT NULL,
  period TEXT NOT NULL,
  period_start TEXT NOT NULL,
  period_end TEXT NOT NULL,
  workspace TEXT NOT NULL,
  options_json TEXT NOT NULL DEFAULT '{}',
  policy_version INTEGER NOT NULL DEFAULT 1,
  closing_state TEXT NOT NULL DEFAULT 'draft',
  last_step TEXT,
  profile_id TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE source_files(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  operation_id TEXT NOT NULL REFERENCES operations(id),
  role TEXT NOT NULL,
  path TEXT NOT NULL,
  sheet TEXT,
  header_row INTEGER,
  encoding TEXT,
  delimiter TEXT,
  file_name TEXT NOT NULL,
  size INTEGER NOT NULL,
  sha256 TEXT NOT NULL,
  rows INTEGER NOT NULL,
  columns_json TEXT NOT NULL,
  registered_at TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX ix_source_op ON source_files(operation_id, role, active);
CREATE TABLE mappings(
  operation_id TEXT NOT NULL REFERENCES operations(id),
  role TEXT NOT NULL,
  mapping_json TEXT NOT NULL,
  confirmed_fp TEXT,
  version INTEGER NOT NULL DEFAULT 1,
  updated_at TEXT NOT NULL,
  PRIMARY KEY(operation_id, role)
);
CREATE TABLE runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  operation_id TEXT NOT NULL REFERENCES operations(id),
  task TEXT NOT NULL,
  purpose TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT NOT NULL,
  inputs_json TEXT NOT NULL,
  mapping_fp TEXT,
  policy_version INTEGER NOT NULL,
  counts_json TEXT NOT NULL,
  findings INTEGER NOT NULL
);
CREATE TABLE cases(
  id TEXT PRIMARY KEY,
  operation_id TEXT NOT NULL REFERENCES operations(id),
  task TEXT NOT NULL,
  code TEXT NOT NULL,
  severity TEXT NOT NULL,
  category TEXT NOT NULL,
  role TEXT NOT NULL,
  source_label TEXT NOT NULL,
  employee_key TEXT,
  row INTEGER,
  column_name TEXT,
  rows_json TEXT NOT NULL DEFAULT '[]',
  day TEXT,
  original_value TEXT,
  params_json TEXT NOT NULL DEFAULT '{}',
  state TEXT NOT NULL,
  correction TEXT NOT NULL,
  critical INTEGER NOT NULL,
  proposed_value TEXT,
  retain_row INTEGER,
  exception_reason TEXT,
  note TEXT,
  version INTEGER NOT NULL DEFAULT 1,
  first_run INTEGER,
  last_run INTEGER,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX ix_cases_op ON cases(operation_id, task, state);
CREATE TABLE decisions(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  operation_id TEXT NOT NULL,
  case_id TEXT NOT NULL REFERENCES cases(id),
  action TEXT NOT NULL,
  from_state TEXT NOT NULL,
  to_state TEXT NOT NULL,
  proposed_value TEXT,
  previous_proposed TEXT,
  retain_row INTEGER,
  reason TEXT NOT NULL DEFAULT '',
  entered_by TEXT NOT NULL DEFAULT '',
  at TEXT NOT NULL,
  case_version INTEGER NOT NULL
);
CREATE INDEX ix_decisions_case ON decisions(case_id);
CREATE TABLE bridge_profiles(
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  definition_json TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  last_status TEXT,
  updated_at TEXT NOT NULL
);
CREATE TABLE packages(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  operation_id TEXT NOT NULL REFERENCES operations(id),
  version INTEGER NOT NULL,
  folder TEXT NOT NULL,
  created_at TEXT NOT NULL,
  status TEXT NOT NULL,
  dependency_fp TEXT NOT NULL,
  manifest_sha256 TEXT NOT NULL,
  verification_json TEXT NOT NULL
);
CREATE TABLE artifacts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  package_id INTEGER NOT NULL REFERENCES packages(id),
  file_name TEXT NOT NULL,
  kind TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  rows INTEGER
);
CREATE TABLE audit_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  operation_id TEXT NOT NULL,
  at TEXT NOT NULL,
  kind TEXT NOT NULL,
  entity TEXT NOT NULL,
  entity_id TEXT,
  before_json TEXT,
  after_json TEXT,
  reason TEXT NOT NULL DEFAULT '',
  entered_by TEXT NOT NULL DEFAULT ''
);
CREATE INDEX ix_audit_op ON audit_events(operation_id, id);
CREATE TABLE purge(operation_id TEXT PRIMARY KEY);
CREATE TRIGGER decisions_no_update BEFORE UPDATE ON decisions
BEGIN SELECT RAISE(ABORT, 'decision history is append-only'); END;
CREATE TRIGGER decisions_no_delete BEFORE DELETE ON decisions
WHEN NOT EXISTS (SELECT 1 FROM purge WHERE operation_id = OLD.operation_id)
BEGIN SELECT RAISE(ABORT, 'decision history is append-only'); END;
CREATE TRIGGER audit_no_update BEFORE UPDATE ON audit_events
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
CREATE TRIGGER audit_no_delete BEFORE DELETE ON audit_events
WHEN NOT EXISTS (SELECT 1 FROM purge WHERE operation_id = OLD.operation_id)
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
""",
    # v2 (HRFlow Reconcile, shared Operations Inbox): what a proposal is addressed to, the kind of
    # conclusion recorded, and an optional follow-up label and date. Existing rows keep NULL.
    2: """
ALTER TABLE cases ADD COLUMN target_role TEXT;
ALTER TABLE cases ADD COLUMN resolution TEXT;
ALTER TABLE cases ADD COLUMN assignee TEXT;
ALTER TABLE cases ADD COLUMN due_date TEXT;
ALTER TABLE decisions ADD COLUMN target_role TEXT;
ALTER TABLE decisions ADD COLUMN resolution TEXT;
CREATE INDEX ix_cases_state ON cases(state, operation_id);
""",
}


class StoreError(HRFlowError):
    pass


class StaleVersionError(StoreError):
    """The case changed since it was displayed (for example a double click): nothing was recorded."""


def default_db_path() -> Path:
    d = app_data_dir() / "operations"
    d.mkdir(parents=True, exist_ok=True)
    return d / "hrflow_operations.db"


class OperationStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.execute("PRAGMA synchronous = FULL")
        self._migrate()
        # Names of employees who appear in cases (shown next to their numbers). An extra table rather
        # than a schema version, so older builds of HRFlow still open this file and simply ignore it.
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS employee_names(operation_id TEXT NOT NULL, employee_key TEXT NOT NULL,"
            " name TEXT NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY(operation_id, employee_key))"
        )

    # ------------------------------------------------------------------ infrastructure
    def _migrate(self) -> None:
        current = self.conn.execute("PRAGMA user_version").fetchone()[0]
        if current > SCHEMA_VERSION:
            raise StoreError("err.ops_db_newer")
        for v in range(current + 1, SCHEMA_VERSION + 1):
            # one script = one transaction: a failed migration leaves the previous schema intact
            with self._lock:
                try:
                    self.conn.executescript(
                        f"BEGIN IMMEDIATE;{_MIGRATIONS[v]}PRAGMA user_version = {v};COMMIT;"
                    )
                except sqlite3.Error:
                    if self.conn.in_transaction:
                        self.conn.execute("ROLLBACK")
                    raise

    @contextlib.contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        """One atomic transaction (nested calls join the outer one)."""
        with self._lock:
            if self.conn.in_transaction:
                yield self.conn
                return
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield self.conn
            except BaseException:
                self.conn.execute("ROLLBACK")
                raise
            self.conn.execute("COMMIT")

    def close(self) -> None:
        with contextlib.suppress(sqlite3.Error):
            self.conn.close()

    def integrity_ok(self) -> bool:
        return self.conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

    def audit(
        self,
        operation_id: str,
        kind: str,
        entity: str,
        entity_id: str | None = None,
        before: Any = None,
        after: Any = None,
        reason: str = "",
        entered_by: str = "",
    ) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT INTO audit_events(operation_id, at, kind, entity, entity_id, before_json, after_json,"
                " reason, entered_by) VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    operation_id,
                    now_iso(),
                    kind,
                    entity,
                    entity_id,
                    None if before is None else json.dumps(before, ensure_ascii=False, sort_keys=True),
                    None if after is None else json.dumps(after, ensure_ascii=False, sort_keys=True),
                    reason,
                    entered_by,
                ),
            )

    def audit_events(self, operation_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM audit_events WHERE operation_id = ? ORDER BY id", (operation_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------ operations
    def create_operation(
        self,
        name: str,
        kind: OperationKind | str,
        period: str,
        period_start: str,
        period_end: str,
        workspace: str,
        options: dict[str, Any] | None = None,
        entered_by: str = "",
    ) -> Operation:
        op_id = "op-" + uuid.uuid4().hex[:10]
        ts = now_iso()
        with self.tx() as c:
            c.execute(
                "INSERT INTO operations(id, name, kind, period, period_start, period_end, workspace, options_json,"
                " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    op_id,
                    name,
                    str(kind),
                    period,
                    period_start,
                    period_end,
                    workspace,
                    json.dumps(options or {}, ensure_ascii=False, sort_keys=True),
                    ts,
                    ts,
                ),
            )
            self.audit(
                op_id,
                "operation.created",
                "operation",
                op_id,
                after={"name": name, "kind": str(kind), "period": period},
                entered_by=entered_by,
            )
        return self.operation(op_id)

    def operation(self, op_id: str) -> Operation:
        r = self.conn.execute("SELECT * FROM operations WHERE id = ?", (op_id,)).fetchone()
        if r is None:
            raise StoreError("err.ops_not_found")
        return Operation.from_row(r)

    def operations(self, kinds: tuple[str, ...] | None = None) -> list[Operation]:
        rows = self.conn.execute("SELECT * FROM operations ORDER BY period DESC, created_at DESC").fetchall()
        ops = [Operation.from_row(r) for r in rows]
        return ops if kinds is None else [o for o in ops if o.kind in kinds]

    def touch(self, op_id: str, last_step: str | None = None) -> None:
        with self.tx() as c:
            if last_step is None:
                c.execute("UPDATE operations SET updated_at = ? WHERE id = ?", (now_iso(), op_id))
            else:
                c.execute(
                    "UPDATE operations SET updated_at = ?, last_step = ? WHERE id = ?",
                    (now_iso(), last_step, op_id),
                )

    def set_closing_state(self, op_id: str, state: ClosingState) -> None:
        old = self.operation(op_id).closing_state
        if old == state:
            return
        with self.tx() as c:
            c.execute(
                "UPDATE operations SET closing_state = ?, updated_at = ? WHERE id = ?",
                (str(state), now_iso(), op_id),
            )
            self.audit(op_id, "closing.state", "operation", op_id, before=str(old), after=str(state))

    def set_options(self, op_id: str, options: dict[str, Any], entered_by: str = "") -> bool:
        """Store the policy options; a real change increments the policy version. Returns changed."""
        op = self.operation(op_id)
        new = json.loads(json.dumps(options, ensure_ascii=False, sort_keys=True, default=str))
        if new == op.options:
            return False
        with self.tx() as c:
            c.execute(
                "UPDATE operations SET options_json = ?, policy_version = policy_version + 1, updated_at = ?"
                " WHERE id = ?",
                (json.dumps(new, ensure_ascii=False, sort_keys=True), now_iso(), op_id),
            )
            self.audit(
                op_id,
                "policy.changed",
                "operation",
                op_id,
                before={"version": op.policy_version, "options": op.options},
                after={"version": op.policy_version + 1, "options": new},
                entered_by=entered_by,
            )
        return True

    def set_profile(self, op_id: str, profile_id: str | None, entered_by: str = "") -> None:
        op = self.operation(op_id)
        if op.profile_id == profile_id:
            return
        with self.tx() as c:
            c.execute(
                "UPDATE operations SET profile_id = ?, updated_at = ? WHERE id = ?",
                (profile_id, now_iso(), op_id),
            )
            self.audit(
                op_id,
                "bridge.profile_selected",
                "operation",
                op_id,
                op.profile_id,
                profile_id,
                entered_by=entered_by,
            )

    def delete_operation(self, op_id: str) -> None:
        """Remove every row of the operation (packages on disk are left alone)."""
        with self.tx() as c:
            c.execute("INSERT OR IGNORE INTO purge(operation_id) VALUES (?)", (op_id,))
            c.execute("DELETE FROM decisions WHERE operation_id = ?", (op_id,))
            c.execute("DELETE FROM audit_events WHERE operation_id = ?", (op_id,))
            c.execute(
                "DELETE FROM artifacts WHERE package_id IN (SELECT id FROM packages WHERE operation_id = ?)",
                (op_id,),
            )
            c.execute("DELETE FROM employee_names WHERE operation_id = ?", (op_id,))
            for table in ("packages", "cases", "runs", "mappings", "source_files"):
                c.execute(f"DELETE FROM {table} WHERE operation_id = ?", (op_id,))  # noqa: S608
            c.execute("DELETE FROM operations WHERE id = ?", (op_id,))
            c.execute("DELETE FROM purge WHERE operation_id = ?", (op_id,))

    # ------------------------------------------------------------------ source files
    def register_file(
        self,
        op_id: str,
        role: str,
        path: str,
        sheet: str | None,
        header_row: int | None,
        encoding: str | None,
        delimiter: str | None,
        size: int,
        sha256: str,
        rows: int,
        columns: list[str],
        entered_by: str = "",
    ) -> SourceFile:
        old = self.active_file(op_id, role)
        with self.tx() as c:
            c.execute("UPDATE source_files SET active = 0 WHERE operation_id = ? AND role = ?", (op_id, role))
            cur = c.execute(
                "INSERT INTO source_files(operation_id, role, path, sheet, header_row, encoding, delimiter, file_name,"
                " size, sha256, rows, columns_json, registered_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    op_id,
                    role,
                    path,
                    sheet,
                    header_row,
                    encoding,
                    delimiter,
                    Path(path).name,
                    size,
                    sha256,
                    rows,
                    json.dumps(columns, ensure_ascii=False),
                    now_iso(),
                ),
            )
            self.audit(
                op_id,
                "source_file.registered" if old is None else "source_file.replaced",
                "source_file",
                role,
                None if old is None else {"file": old.file_name, "sha256": old.sha256, "rows": old.rows},
                {"file": Path(path).name, "sheet": sheet, "sha256": sha256, "rows": rows},
                entered_by=entered_by,
            )
            c.execute("UPDATE operations SET updated_at = ? WHERE id = ?", (now_iso(), op_id))
        new_id = cur.lastrowid
        r = self.conn.execute("SELECT * FROM source_files WHERE id = ?", (new_id,)).fetchone()
        return SourceFile.from_row(r)

    def active_file(self, op_id: str, role: str) -> SourceFile | None:
        r = self.conn.execute(
            "SELECT * FROM source_files WHERE operation_id = ? AND role = ? AND active = 1", (op_id, role)
        ).fetchone()
        return SourceFile.from_row(r) if r else None

    def active_files(self, op_id: str) -> dict[str, SourceFile]:
        rows = self.conn.execute(
            "SELECT * FROM source_files WHERE operation_id = ? AND active = 1", (op_id,)
        ).fetchall()
        return {r["role"]: SourceFile.from_row(r) for r in rows}

    def remove_file(self, op_id: str, role: str, entered_by: str = "") -> None:
        old = self.active_file(op_id, role)
        if old is None:
            return
        with self.tx() as c:
            c.execute("UPDATE source_files SET active = 0 WHERE id = ?", (old.id,))
            self.audit(
                op_id,
                "source_file.removed",
                "source_file",
                role,
                {"file": old.file_name, "sha256": old.sha256},
                None,
                entered_by=entered_by,
            )

    def file_history(self, op_id: str) -> list[SourceFile]:
        rows = self.conn.execute(
            "SELECT * FROM source_files WHERE operation_id = ? ORDER BY id", (op_id,)
        ).fetchall()
        return [SourceFile.from_row(r) for r in rows]

    # ------------------------------------------------------------------ mappings
    def save_mapping(
        self,
        op_id: str,
        role: str,
        mapping: dict[str, Any],
        confirmed_fp: str | None = None,
        entered_by: str = "",
    ) -> bool:
        old = self.mapping(op_id, role)
        old_fp = self.confirmed_fp(op_id, role)
        mj = json.dumps(mapping, ensure_ascii=False, sort_keys=True)
        if (
            old is not None
            and json.dumps(old, ensure_ascii=False, sort_keys=True) == mj
            and old_fp == confirmed_fp
        ):
            return False
        with self.tx() as c:
            c.execute(
                "INSERT INTO mappings(operation_id, role, mapping_json, confirmed_fp, updated_at) VALUES (?,?,?,?,?)"
                " ON CONFLICT(operation_id, role) DO UPDATE SET mapping_json = excluded.mapping_json,"
                " confirmed_fp = excluded.confirmed_fp, version = version + 1, updated_at = excluded.updated_at",
                (op_id, role, mj, confirmed_fp, now_iso()),
            )
            self.audit(
                op_id,
                "mapping.saved",
                "mapping",
                role,
                old,
                {"mapping": mapping, "confirmed": bool(confirmed_fp)},
                entered_by=entered_by,
            )
        return True

    def mapping(self, op_id: str, role: str) -> dict[str, Any] | None:
        r = self.conn.execute(
            "SELECT mapping_json FROM mappings WHERE operation_id = ? AND role = ?", (op_id, role)
        ).fetchone()
        return json.loads(r[0]) if r else None

    def mappings(self, op_id: str) -> dict[str, dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT role, mapping_json FROM mappings WHERE operation_id = ?", (op_id,)
        ).fetchall()
        return {r["role"]: json.loads(r["mapping_json"]) for r in rows}

    def confirmed_fp(self, op_id: str, role: str) -> str | None:
        r = self.conn.execute(
            "SELECT confirmed_fp FROM mappings WHERE operation_id = ? AND role = ?", (op_id, role)
        ).fetchone()
        return r[0] if r else None

    def mapping_versions(self, op_id: str) -> dict[str, int]:
        rows = self.conn.execute(
            "SELECT role, version FROM mappings WHERE operation_id = ?", (op_id,)
        ).fetchall()
        return {r["role"]: r["version"] for r in rows}

    # ------------------------------------------------------------------ runs
    def add_run(
        self,
        op_id: str,
        task: str,
        purpose: str,
        started_at: str,
        inputs: dict[str, str],
        mapping_fp: str,
        policy_version: int,
        counts: dict[str, int],
        findings: int,
    ) -> Run:
        with self.tx() as c:
            cur = c.execute(
                "INSERT INTO runs(operation_id, task, purpose, started_at, finished_at, inputs_json, mapping_fp,"
                " policy_version, counts_json, findings) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    op_id,
                    task,
                    purpose,
                    started_at,
                    now_iso(),
                    json.dumps(inputs, sort_keys=True),
                    mapping_fp,
                    policy_version,
                    json.dumps(counts, sort_keys=True),
                    findings,
                ),
            )
            self.audit(
                op_id,
                f"run.{purpose}",
                "run",
                str(cur.lastrowid),
                after={"task": task, "findings": findings, "counts": counts},
            )
        r = self.conn.execute("SELECT * FROM runs WHERE id = ?", (cur.lastrowid,)).fetchone()
        return Run.from_row(r)

    def last_run(self, op_id: str, task: str, purpose: str = "source") -> Run | None:
        r = self.conn.execute(
            "SELECT * FROM runs WHERE operation_id = ? AND task = ? AND purpose = ? ORDER BY id DESC LIMIT 1",
            (op_id, task, purpose),
        ).fetchone()
        return Run.from_row(r) if r else None

    def runs(self, op_id: str) -> list[Run]:
        rows = self.conn.execute("SELECT * FROM runs WHERE operation_id = ? ORDER BY id", (op_id,)).fetchall()
        return [Run.from_row(r) for r in rows]

    # ------------------------------------------------------------------ cases
    def case(self, case_id: str) -> Case:
        r = self.conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        if r is None:
            raise StoreError("err.ops_case_not_found")
        return Case.from_row(r)

    def cases(self, op_id: str, task: str | None = None) -> list[Case]:
        if task is None:
            rows = self.conn.execute(
                "SELECT * FROM cases WHERE operation_id = ? ORDER BY task, rowid", (op_id,)
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM cases WHERE operation_id = ? AND task = ? ORDER BY rowid", (op_id, task)
            ).fetchall()
        return [Case.from_row(r) for r in rows]

    def assign(self, case_id: str, assignee: str | None, due_date: str | None, entered_by: str = "") -> Case:
        """Record who follows a case up and by when (labels only; no decision, no state change)."""
        case = self.case(case_id)
        assignee = (assignee or "").strip()[:80] or None
        due_date = (due_date or "").strip() or None
        if (case.assignee, case.due_date) == (assignee, due_date):
            return case
        with self.tx() as c:
            c.execute(
                "UPDATE cases SET assignee = ?, due_date = ?, updated_at = ? WHERE id = ?",
                (assignee, due_date, now_iso(), case_id),
            )
            self.audit(
                case.operation_id,
                "case.assigned",
                "case",
                case_id,
                {"assignee": case.assignee, "due": case.due_date},
                {"assignee": assignee, "due": due_date},
                entered_by=entered_by,
            )
        return self.case(case_id)

    def inbox(
        self,
        states: tuple[str, ...] | None = None,
        operation_id: str | None = None,
        text: str = "",
        critical_only: bool = False,
        limit: int = 5000,
    ) -> tuple[list[dict[str, Any]], int]:
        """Cases of every operation for the shared inbox: (rows newest first, total matching)."""
        where, args = ["1=1"], []
        if states:
            where.append("c.state IN ({})".format(",".join("?" * len(states))))
            args += list(states)
        if operation_id:
            where.append("c.operation_id = ?")
            args.append(operation_id)
        if critical_only:
            where.append("c.critical = 1")
        t = text.strip()
        if t:
            like = "%" + t.replace("%", "").replace("_", "") + "%"
            where.append(
                "(c.id LIKE ? OR c.employee_key LIKE ? OR c.code LIKE ? OR c.column_name LIKE ?"
                " OR c.assignee LIKE ? OR o.name LIKE ? OR n.name LIKE ?)"
            )
            args += [like] * 7
        cond = " AND ".join(where)
        base = (
            "FROM cases c JOIN operations o ON o.id = c.operation_id"
            " LEFT JOIN employee_names n ON n.operation_id = c.operation_id AND n.employee_key = c.employee_key"
            f" WHERE {cond}"
        )
        total = self.conn.execute(f"SELECT COUNT(*) {base}", args).fetchone()[0]
        rows = self.conn.execute(
            f"SELECT c.*, o.name AS op_name, o.kind AS op_kind, o.period AS op_period, n.name AS employee_name {base}"
            " ORDER BY c.critical DESC, c.updated_at DESC, c.rowid LIMIT ?",
            [*args, limit],
        ).fetchall()
        return [dict(r) for r in rows], int(total)

    # ------------------------------------------------------------------ employee names
    def set_names(self, op_id: str, names: dict[str, str]) -> None:
        """Replace the names kept for an operation (only employees that appear in its cases)."""
        ts = now_iso()
        with self.tx() as c:
            c.execute("DELETE FROM employee_names WHERE operation_id = ?", (op_id,))
            c.executemany(
                "INSERT INTO employee_names(operation_id, employee_key, name, updated_at) VALUES (?,?,?,?)",
                [(op_id, k, v[:120], ts) for k, v in names.items() if k and v],
            )

    def names(self, op_id: str) -> dict[str, str]:
        rows = self.conn.execute(
            "SELECT employee_key, name FROM employee_names WHERE operation_id = ?", (op_id,)
        ).fetchall()
        return {r[0]: r[1] for r in rows}

    def clear_names(self, op_id: str | None = None) -> int:
        """Forget kept names: of one operation, or of all (Settings > Privacy)."""
        with self.tx() as c:
            if op_id is None:
                return c.execute("DELETE FROM employee_names").rowcount
            return c.execute("DELETE FROM employee_names WHERE operation_id = ?", (op_id,)).rowcount

    def decisions(self, case_id: str) -> list[Decision]:
        rows = self.conn.execute(
            "SELECT * FROM decisions WHERE case_id = ? ORDER BY id", (case_id,)
        ).fetchall()
        return [_decision(r) for r in rows]

    def all_decisions(self, op_id: str) -> list[Decision]:
        rows = self.conn.execute(
            "SELECT * FROM decisions WHERE operation_id = ? ORDER BY id", (op_id,)
        ).fetchall()
        return [_decision(r) for r in rows]

    # ------------------------------------------------------------------ bridge profiles
    def save_profile(
        self, profile_id: str, name: str, definition: dict[str, Any], status: str | None = None
    ) -> int:
        dj = json.dumps(definition, ensure_ascii=False, sort_keys=True)
        r = self.conn.execute(
            "SELECT definition_json, version FROM bridge_profiles WHERE id = ?", (profile_id,)
        ).fetchone()
        with self.tx() as c:
            if r is None:
                c.execute(
                    "INSERT INTO bridge_profiles(id, name, definition_json, version, last_status, updated_at)"
                    " VALUES (?,?,?,?,?,?)",
                    (profile_id, name, dj, 1, status, now_iso()),
                )
                return 1
            version = r["version"] + (1 if r["definition_json"] != dj else 0)
            c.execute(
                "UPDATE bridge_profiles SET name = ?, definition_json = ?, version = ?, last_status = ?, updated_at = ?"
                " WHERE id = ?",
                (name, dj, version, status, now_iso(), profile_id),
            )
            return int(version)

    def set_profile_status(self, profile_id: str, status: str) -> None:
        with self.tx() as c:
            c.execute("UPDATE bridge_profiles SET last_status = ? WHERE id = ?", (status, profile_id))

    def profile_rows(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM bridge_profiles ORDER BY name").fetchall()
        return [dict(r) for r in rows]

    def profile_row(self, profile_id: str) -> dict[str, Any] | None:
        r = self.conn.execute("SELECT * FROM bridge_profiles WHERE id = ?", (profile_id,)).fetchone()
        return dict(r) if r else None

    def delete_profile(self, profile_id: str) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM bridge_profiles WHERE id = ?", (profile_id,))

    # ------------------------------------------------------------------ packages
    def add_package(
        self,
        op_id: str,
        folder: str,
        status: str,
        dependency_fp: str,
        manifest_sha256: str,
        verification: dict[str, Any],
        artifacts: list[tuple[str, str, str, int | None]],
    ) -> Package:
        with self.tx() as c:
            version = (
                c.execute(
                    "SELECT COALESCE(MAX(version), 0) FROM packages WHERE operation_id = ?", (op_id,)
                ).fetchone()[0]
                + 1
            )
            cur = c.execute(
                "INSERT INTO packages(operation_id, version, folder, created_at, status, dependency_fp,"
                " manifest_sha256, verification_json) VALUES (?,?,?,?,?,?,?,?)",
                (
                    op_id,
                    version,
                    folder,
                    now_iso(),
                    status,
                    dependency_fp,
                    manifest_sha256,
                    json.dumps(verification, ensure_ascii=False, sort_keys=True),
                ),
            )
            pid = cur.lastrowid
            c.executemany(
                "INSERT INTO artifacts(package_id, file_name, kind, sha256, rows) VALUES (?,?,?,?,?)",
                [(pid, n, k, h, rows) for n, k, h, rows in artifacts],
            )
            self.audit(
                op_id,
                "package.generated",
                "package",
                str(pid),
                after={
                    "version": version,
                    "folder": Path(folder).name,
                    "status": status,
                    "files": len(artifacts),
                },
            )
        r = self.conn.execute("SELECT * FROM packages WHERE id = ?", (pid,)).fetchone()
        return Package.from_row(r)

    def packages(self, op_id: str) -> list[Package]:
        rows = self.conn.execute(
            "SELECT * FROM packages WHERE operation_id = ? ORDER BY version DESC", (op_id,)
        ).fetchall()
        return [Package.from_row(r) for r in rows]

    def artifacts(self, package_id: int) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM artifacts WHERE package_id = ? ORDER BY id", (package_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def _decision(r: Any) -> Decision:
    return Decision(
        id=r["id"],
        case_id=r["case_id"],
        action=r["action"],
        from_state=r["from_state"],
        to_state=r["to_state"],
        proposed_value=r["proposed_value"],
        previous_proposed=r["previous_proposed"],
        retain_row=r["retain_row"],
        reason=r["reason"],
        entered_by=r["entered_by"],
        at=r["at"],
        case_version=r["case_version"],
        target_role=r["target_role"],
        resolution=r["resolution"],
    )
