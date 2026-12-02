"""Presentation adapter: engine results -> the view model Astra's frontend renders (VISUAL-BINDINGS.md).

This module only translates. Every number, date, name and status comes from the engine's ``TaskResult``
(through the same record extraction the native desk uses, ``hrflow.ui.plates``); the only arithmetic here
is mapping engine values onto the 0..1 positions the frontend's diagrams ask for (dates on a window,
days on a 90-day horizon), documented per tool below. Nothing is invented: a record without the data a
diagram needs gets no ``visual`` (the frontend then shows the table only).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from hrflow.i18n import tr
from hrflow.ui import plates as P


def _evidence(rec: P.Record, result: Any) -> dict[str, Any]:
    ev = P.evidence(rec, "thread", result)
    return {"title": ev.title, "value": ev.lead, "facts": [[a, b] for a, b in ev.facts],
            "suggestion": ev.suggestion or None}  # fmt: skip


def _facts(rec: P.Record, result: Any) -> list[dict[str, str]]:
    d = P.detail(rec, result)
    if d is None:
        return []
    if d.kind == "pair":
        return [{"label": d.a_label, "value": d.a_value}, {"label": d.b_label, "value": d.b_value}]
    if d.kind == "date":
        return [{"label": d.a_label, "value": d.a_value}, {"label": tr("ev.employee"), "value": d.b_label}]
    if d.kind == "rule":
        return [
            {"label": tr("plate.evidence"), "value": d.a_value},
            {"label": tr("plate.rule_name"), "value": d.b_value},
        ]
    return [
        {"label": tr("plate.source"), "value": d.a_value},
        {"label": tr("plate.source_row"), "value": d.b_value},
    ]


def visual(rec: P.Record, result: Any) -> dict[str, Any] | None:
    """The tool's ``visual`` for one record, or None when the record has no shape of its own."""
    t, r = rec.task, rec
    drawing = P.draw(rec)  # None for findings told in words
    if drawing is None:
        return None
    v: dict[str, Any] = {"label": drawing.legend, "values": []}
    if drawing.axis:
        v["axis"] = drawing.axis
    if t == "inspect":
        names = list(r.get("names", []) or [str(r.get("column"))])
        col = str(r.get("column"))
        i = names.index(col) if col in names else 0
        start = max(0, min(i - 1, len(names) - 3))
        v.update(variant=i - start, values=names[start : start + 3])
    elif t == "validate":
        v.update(variant=1 if r.kind == "duplicate" else 0, values=["", P.rule_evidence(r)])
    elif t == "clean":
        after = P.visible_spaces(r.get("after")) if r.kind == "format" else tr("plate.needs_person")
        v.update(variant=0, values=["", P.visible_spaces(r.get("before")), after])
    elif t == "compare":
        v.update(variant=0, values=["", str(r.get("old_value", "")), str(r.get("new_value", ""))])
    elif t == "monthly":
        v.update(variant={"changed": 0, "new": 1, "missing": 2}[r.kind],
                 values=["", str(r.get("previous") or ""), str(r.get("current") or "")])  # fmt: skip
    elif t == "merge":
        files = list(r.get("files", []) or [])
        idx = files.index(r.get("file")) if r.get("file") in files else 0
        v.update(variant=0 if idx == 0 else 2, values=files[:2])  # upper source 0, lower source 2
    elif t == "attendance":
        first = P.minutes(r.get("first_in")) or P.minutes(r.get("time"))
        last = P.minutes(r.get("last_out"))
        missing = str(r.get("code")) == "MISSING_CHECK_OUT" or (first is not None and last is None)
        v.update(variant=1 if missing else 0, values=["", P.hhmm(first), P.hhmm(last)])
    elif t == "leave":
        # the window: two days either side of the leave and the attendance day; positions are days / span
        a, b, c = P.day(r.get("leave_start")), P.day(r.get("leave_end")), P.day(r.get("date"))
        if a is None or b is None or c is None:
            return None
        lo = min(a, c) - dt.timedelta(days=2)
        hi = max(b, c) + dt.timedelta(days=2)
        span = max(12, (hi - lo).days)
        pos = [(a - lo).days / span, ((b - lo).days + 1) / span, ((c - lo).days + 0.5) / span]
        v.update(positions=[round(min(1.0, max(0.0, x)), 4) for x in pos], pointLabel=str(c.day),
                 values=[str(a), str(b), str(c)])  # fmt: skip
    elif t == "payroll":
        diff = P.dec(r.get("difference"))
        if diff is None:
            a_, b_ = P.dec(r.get("previous") or r.get("approved")), P.dec(r.get("current") or r.get("paid"))
            diff = b_ - a_ if a_ is not None and b_ is not None else None
        before = str(r.get("previous") or r.get("approved") or "")
        after = str(r.get("current") or r.get("paid") or "")
        v.update(direction=0 if not diff else (1 if diff > 0 else -1), values=["", before, after])
    elif t == "contracts":
        days = int(str(r.get("days_remaining")))
        v.update(position=round(min(1.0, max(0.0, days / 90)), 4),
                 ticks=[{"position": d / 90, "label": str(d)} for d in (0, 30, 60, 90)],
                 values=[str(r.get("contract_end") or r.get("value") or "")])  # fmt: skip
    elif t == "documents":
        days = int(str(r.get("days_remaining")))
        ref = r.get("ref")
        # the reference date at 25 % of the line; 120 days fill the future side, 60 the past side
        reference = 0.25
        at = reference + (0.75 * min(days, 120) / 120 if days >= 0 else 0.25 * max(days, -60) / 60)
        v.update(position=round(at, 4), reference=reference,
                 referenceLabel=ref.isoformat() if isinstance(ref, dt.date) else tr("plate.today"),
                 values=[str(r.get("expiry_date") or r.get("value") or "")])  # fmt: skip
    elif t == "department":
        v.update(count=int(str(r.get("records"))), values=[str(r.get("group"))])
    return v


def desk_model(api: Any, tool: str, start: int) -> dict[str, Any]:
    """inputs, results (rows with display values, facts, visual), evidence, sections and actions."""
    from hrflow.app.tasks import TASKS

    spec, desk = TASKS[tool], api.desks[tool]
    inputs = []
    for s in spec.slots:
        dss = desk.datasets.get(s.id) or []
        cols = dss[0].columns if dss else []
        mapping = desk.mapping.get(s.id, {})
        name = api.files[desk.files[s.id][0]].name if desk.files.get(s.id) else None
        fields = [{"id": f"map.{r.id}", "label": tr(r.label), "value": mapping.get(r.id) or "",
                   "required": r.required, "options": [{"id": "", "label": "—"}] + [{"id": c, "label": c} for c in cols]}
                  for r in s.roles if not r.multi and cols]  # fmt: skip
        inputs.append({"label": tr(s.label), "name": name, "fields": fields})
    option_fields = [option_field(o, desk.options.get(o.id, o.default)) for o in spec.options]
    model: dict[str, Any] = {"inputs": inputs, "evidence": {}, "sections": [], "actions": []}
    if option_fields:
        model["sections"].append({"title": tr("step.options"), "fields": option_fields})
    missing = api._missing(desk)
    running = next(
        (j for j in api.jobs.values() if j.scope == f"tools:{tool}" and j.state in ("queued", "running")),
        None,
    )
    if running is not None:
        prog = running.to_json().get("progress")
        text = tr(f"webhost.job.{running.operation}")
        if prog:
            text += f" · {round(prog['fraction'] * 100)}%" + (f" · {prog['stage']}" if prog["stage"] else "")
        model["sections"].append({"title": tr("webhost.working"), "note": text})
    elif missing:
        model["sections"].append({"title": tr("webhost.needed"), "note": "; ".join(missing)})
    res = desk.result
    if res is not None:
        key = P.PROOF.get(tool)
        df = res.output(key) if key else None
        if key is not None and df is not None and df.height:
            page = df.slice(start, 200)
            tbl = api._table(desk, key, start)
            rows = []
            for i, raw in enumerate(page.iter_rows(named=True)):
                rid = start + i
                rec = P.from_row(tool, key, dict(raw), res)
                row: dict[str, Any] = {"id": f"row:{rid}"}
                row.update({c: cell["display"] for c, cell in tbl["rows"][i]["cells"].items()})
                if rec is not None:
                    row["facts"] = _facts(rec, res)
                    vis = visual(rec, res)
                    if vis is not None:
                        vis["evidenceId"] = f"row:{rid}"
                        vis["targets"] = [f"row:{rid}"]
                        row["visual"] = vis
                    model["evidence"][f"row:{rid}"] = _evidence(rec, res)
                rows.append(row)
            model["results"] = {"title": tbl["title"], "columns": [{"id": c["id"], "label": c["label"]} for c in tbl["columns"]],
                                "rows": rows, "empty": tr("webhost.no_rows")}  # fmt: skip
            if tbl["nextCursor"]:
                model["nextCursor"] = tbl["nextCursor"]
        else:
            fnd = res.findings[start : start + 200]
            rows = []
            for i, f in enumerate(fnd):
                rid = start + i
                rec = P.from_finding(tool, f, res)
                row = {"id": f"finding:{rid}", "severity": tr(f"sev.{f.severity.value}"), "finding": tr(f"code.{f.code}"),
                       "key": f.key or "—", "row": "" if f.row is None else str(f.row)}  # fmt: skip
                if rec is not None:
                    row["facts"] = _facts(rec, res)
                    vis = visual(rec, res)
                    if vis is not None:
                        vis["evidenceId"] = f"finding:{rid}"
                        vis["targets"] = [f"finding:{rid}"]
                        row["visual"] = vis
                    model["evidence"][f"finding:{rid}"] = _evidence(rec, res)
                rows.append(row)
            columns = [
                ("severity", "col.severity"),
                ("finding", "col.finding"),
                ("key", "ev.employee"),
                ("row", "plate.source_row"),
            ]
            model["results"] = {
                "title": tr(f"desk.result.{tool}"),
                "rows": rows,
                "empty": tr("ws.no_issues"),
                "columns": [{"id": c, "label": tr(k)} for c, k in columns],
            }
            if start + 200 < len(res.findings):
                model["nextCursor"] = str(start + 200)
    acts: list[dict[str, Any]] = [{"id": "choose", "operation": "selectFiles", "label": tr("file.browse")}]
    if any(i["fields"] for i in inputs):
        acts.append({"id": "map", "operation": "mapColumns", "label": tr("webhost.apply_columns")})
    acts.append(
        {
            "id": "run",
            "operation": "runTool",
            "label": tr("task.run"),
            "disabled": bool(missing) or running is not None,
        }
    )
    if running is not None and running.cancellable:
        acts.append({"id": "cancel", "operation": "cancelJob", "label": tr("common.cancel")})
    if res is not None:
        acts.append({"id": "export", "operation": "prepareExport", "label": tr("export.button_short")})
    if res is not None and desk.export_view is not None:  # the documented save action of the export view
        acts.append({"id": "exportFile", "operation": "exportFile", "label": tr("webhost.save_export"),
                     "disabled": running is not None})  # fmt: skip
    model["actions"] = acts
    if desk.export_view is not None:
        model["export"] = desk.export_view
    return model


def dashboard_model(data: dict[str, Any], prefs: dict[str, Any]) -> dict[str, Any]:
    """cleared / unresolved for the loom, the value cells, evidence for the three bands and the cells."""
    op = data.get("operation")
    if not op:
        return {
            "workspace": {"name": tr("webhost.local"), "team": tr("webhost.no_job")},
            "metrics": [],
            "evidence": {},
        }
    out: dict[str, Any] = {"period": op["name"], "workspace": {"name": op["name"], "team": tr(f"ops.kind.{op['kind']}")},
                           "evidence": {}, "metrics": []}  # fmt: skip
    if data["cleared"]["raw"] is not None:
        out["cleared"] = data["cleared"]["raw"]
        out["unresolved"] = data["unresolved"]["raw"]
    # the three value cells of the native dashboard (1.4): ready of all, waiting, money (where it applies)
    for k in data.get("kpis") or []:
        val = k["value"]
        disp = val["display"] + (f" {tr('unit.sar')}" if val.get("unit") and val["raw"] is not None else "")
        cell = {"label": k["label"], "value": disp, "evidenceId": f"metric:{k['id']}"}
        if k.get("ofLabel"):
            cell["detail"] = k["ofLabel"]
        out["metrics"].append(cell)
        out["evidence"][f"metric:{k['id']}"] = {
            "title": k["label"],
            "value": disp + (f" {k['ofLabel']}" if k.get("ofLabel") else ""),
            "facts": [[tr("webhost.job_name"), op["name"]]],
        }
    targets = []
    for i, src in enumerate(data["sources"][:3]):
        eid = f"source:{i}"
        targets.append(eid)
        out["evidence"][eid] = {"title": src["name"], "value": src["rows"]["display"] + " " + tr("export.rows_word"),
                                "facts": [[tr("plate.source"), src["file"]]]}  # fmt: skip
    if len(targets) == 3:
        out["flowTargets"] = targets
    return out


def option_field(o: Any, val: Any) -> dict[str, Any]:
    """An engine option as a form field (``opt.<id>``), with the value as the user reads it."""
    fld: dict[str, Any] = {
        "id": f"opt.{o.id}",
        "label": tr(o.label),
        "value": "" if val is None else str(val),
    }
    if o.kind == "days" and val:
        from hrflow.webhost.api import days_text

        fld["value"] = days_text(val)
    if o.choices:
        fld["options"] = [{"id": c[0], "label": tr(c[1])} for c in o.choices]
    elif o.kind == "bool":
        fld["value"] = "true" if val else "false"
        fld["options"] = [
            {"id": "true", "label": tr("common.yes")},
            {"id": "false", "label": tr("common.no")},
        ]
    return fld


def settings_model() -> dict[str, Any]:
    """The settings panel renders its own controls from ``preferences``; the backend supplies the save action."""
    return {
        "sections": [],
        "evidence": {},
        "actions": [{"id": "save", "operation": "savePreferences", "label": tr("settings.save")}],
    }


def file_label(path: str) -> str:
    return Path(path).name
