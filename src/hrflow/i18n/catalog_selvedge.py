"""Strings of the Selvedge / النسيج interface (labels from the approved prototype)."""

from __future__ import annotations

UI_SELVEDGE: dict[str, tuple[str, str]] = {
    # rail and chrome
    "nav.home": ("Dashboard", "لوحة المتابعة"),
    "nav.inbox": ("Inbox", "الوارد"),
    "nav.reconcile": ("Compare files", "مقارنة الملفات"),
    "nav.review": ("Employee review", "مراجعة الموظف"),
    "nav.operations": ("Monthly closing", "الإقفال الشهري"),
    "nav.tools": ("Tools", "الأدوات"),
    "nav.settings": ("Settings", "الإعدادات"),
    "rail.group.reconciliation": ("Reconciliation", "المطابقة"),
    "rail.group.period": ("Period control", "إدارة الفترة"),
    "rail.group.workspace": ("Workspace", "مساحة العمل"),
    "rail.firm_title": ("Local workspace", "مساحة عمل محلية"),
    "rail.firm_sub": ("No job open yet", "لا يوجد عمل مفتوح بعد"),
    "rail.collapse": ("Collapse navigation", "طي القائمة"),
    "rail.expand": ("Expand navigation", "توسيع القائمة"),
    "rail.reviewer": ("Reviewer on this PC", "المراجِع على هذا الجهاز"),
    "nav.offline_title": ("Works offline", "يعمل دون اتصال"),
    "nav.offline_sub": ("Files stay on this PC", "الملفات تبقى على هذا الجهاز"),
    "chrome.brand": ("Selvedge", "النسيج"),
    "chrome.light": ("Light", "فاتح"),
    "chrome.dark": ("Dark", "داكن"),
    "chrome.to_light": ("Switch to the light appearance", "التبديل إلى المظهر الفاتح"),
    "chrome.to_dark": ("Switch to the dark appearance", "التبديل إلى المظهر الداكن"),
    "chrome.to_language": ("Switch the interface language", "تغيير لغة الواجهة"),
    "foot.local": ("Local workspace", "مساحة عمل محلية"),
    # evidence popovers
    "probe.close": ("Close details", "إغلاق التفاصيل"),
    "probe.suggestion": ("Suggested next step", "الخطوة المقترحة"),
    # tools directory
    "tools.eyeline": ("Local workspace · {n} tools", "مساحة عمل محلية · {n} أدوات"),
    "tools.directory": ("Tools directory", "دليل الأدوات"),
    "tools.family.prepare": ("Prepare records", "تهيئة السجلات"),
    "tools.family.connect": ("Connect files", "ربط الملفات"),
    "tools.family.time": ("Time and validity", "الحضور والصلاحية"),
    "tools.family.pay": ("Pay and reporting", "الرواتب والتقارير"),
    "tools.sub.inspect": ("Column profile", "ملف تعريف الأعمدة"),
    "tools.sub.validate": ("Rule findings", "نتائج فحص القواعد"),
    "tools.sub.clean": ("Formatting proofs", "مراجعة التنسيق"),
    "tools.sub.compare": ("Keyed differences", "الفروقات حسب المفتاح"),
    "tools.sub.monthly": ("Movement between registers", "الحركة بين سجلي الشهرين"),
    "tools.sub.merge": ("Source register", "سجل مصادر الصفوف"),
    "tools.sub.attendance": ("Punch chronology", "تسلسل البصمات"),
    "tools.sub.leave": ("Leave intersections", "تداخل فترات الإجازة"),
    "tools.sub.payroll": ("Amount comparison and checks", "مقارنة المبالغ وفحصها"),
    "tools.sub.contracts": ("Contract horizon", "مواعيد انتهاء العقود"),
    "tools.sub.documents": ("Document expiry index", "فهرس صلاحية الوثائق"),
    "tools.sub.department": ("Records by department", "السجلات حسب القسم"),
    "tools.last_run": ("Last run {when}", "آخر تشغيل {when}"),
    "tools.never_run": ("Not run yet", "لم تُشغَّل بعد"),
}

UI_SELVEDGE.update(
    {
        # dashboard
        "dash.flow_title": ("Reconciliation flow", "مسارات المطابقة"),
        "dash.flow_aria": (
            "The source files meet by employee ID; cleared and open employees are counted at the end.",
            "تلتقي الملفات المصدرية عبر الرقم الوظيفي، ويظهر في النهاية عدد الموظفين الجاهزين والمفتوحين.",
        ),
        "dash.stage.sources": ("Source registers", "السجلات المصدرية"),
        "dash.stage.identity": ("Employee ID", "الرقم الوظيفي"),
        "dash.stage.fields": ("Field match", "مطابقة الحقول"),
        "dash.stage.review": ("Review", "المراجعة"),
        "dash.cleared_word": ("cleared", "جاهزة"),
        "dash.open_word": ("open", "مفتوحة"),
        "dash.v.cleared": ("Cleared for closing", "جاهزة للإقفال"),
        "dash.v.open": ("Awaiting a decision", "بانتظار قرار"),
        "dash.v.variance": ("Open payroll variance", "فرق الرواتب قيد المراجعة"),
        "dash.of_n": ("of {n}", "من {n}"),
        "dash.of_lead": ("{a} of {b} employees", "{a} من {b} موظفًا"),
        "dash.endpoints": ("Endpoints count employees", "الأرقام تمثّل عدد الموظفين"),
        "dash.legend.exceptions": ("Exceptions", "الفروقات"),
        "dash.priorities": ("Review priorities", "أولوية المراجعة"),
        "dash.all_cases": ("All cases", "كل الحالات"),
        "dash.activity": ("Activity", "سجل النشاط"),
        "dash.review_next": ("Review next case", "مراجعة الحالة التالية"),
        "dash.empty_flow_title": ("No comparison yet", "لا توجد مقارنة بعد"),
        "dash.empty_flow_sub": (
            "Compare two employee files and the flow of your registers appears here.",
            "قارن ملفين للموظفين وستظهر هنا مسارات سجلاتك.",
        ),
        "dash.queue_clear": ("Queue clear", "القائمة خالية"),
        "dash.queue_clear_sub": ("No open cases in this job.", "لا توجد حالات مفتوحة في هذا العمل."),
        "dash.no_activity": ("Nothing yet", "لا شيء بعد"),
        "dash.no_activity_sub": (
            "Files you check or compare appear here.",
            "تظهر هنا الملفات التي تفحصها أو تقارنها.",
        ),
        "unit.sar": ("SAR", "ر.س"),
        "th.employee": ("Employee", "الموظف"),
        "th.field": ("Field", "الحقل"),
        "th.difference": ("Difference", "الفرق"),
        "act.file": ("File received", "استلام ملف"),
        "act.run": ("Files compared", "اكتمال المقارنة"),
        "act.run_detail": ("{n} findings", "{n} نتيجة"),
        "act.decision": ("Decision recorded", "تسجيل قرار"),
        # evidence popovers
        "ev.source": ("Source register", "سجل مصدري"),
        "ev.rows": ("Rows", "الصفوف"),
        "ev.registered": ("Received", "تاريخ الاستلام"),
        "ev.thread": ("Thread", "الخيط"),
        "ev.tone.sec": ("Employees", "الموظفون"),
        "ev.tone.iris": ("Payroll", "الرواتب"),
        "ev.tone.gold": ("Attendance", "الحضور"),
        "ev.tone.key": ("Exceptions", "الفروقات"),
        "ev.no_job": ("No job open yet", "لا يوجد عمل مفتوح بعد"),
        "ev.found": ("Employees found", "الموظفون الموجودون"),
        "ev.in_all": ("In every full register", "في كل السجلات الكاملة"),
        "ev.with_open": ("With open cases", "لديهم حالات مفتوحة"),
        "ev.matched_at": ("Matched", "وقت المطابقة"),
        "ev.amount_cases": ("Amount differences", "فروقات المبالغ"),
        "ev.other_cases": ("Other findings", "نتائج أخرى"),
        "ev.critical": ("Critical", "حرجة"),
        "ev.resolved": ("Already decided", "حُسمت"),
        "ev.largest": ("Largest open difference", "أكبر فرق مفتوح"),
        "ev.largest_who": ("Employee", "الموظف"),
        "ev.employee": ("Employee", "الموظف"),
        "ev.row_n": ("row {n}", "صف {n}"),
        "ev.state": ("State", "الحالة"),
        "ev.open_case": ("Open this case", "فتح الحالة"),
        "ev.suggest_review": (
            "Compare both source rows, then record which value is right.",
            "قارن صفي المصدرين ثم سجّل القيمة الصحيحة.",
        ),
    }
)

UI_SELVEDGE.update(
    {
        "dash.stage.checks": ("Checks", "الفحوصات"),
        "dash.decided_word": ("decided", "حُسمت"),
        "dash.v.decided": ("Decided cases", "حالات حُسمت"),
        "dash.v.changes": ("Open pay changes", "تغييرات الرواتب المفتوحة"),
        "dash.endpoints_cases": ("Endpoints count cases", "الأرقام تمثّل عدد الحالات"),
        "ev.change_pct": ("Change against the previous value", "التغيّر مقارنة بالقيمة السابقة"),
        "rail.open_cases": ("{n} open cases", "الحالات المفتوحة: {n}"),
        "rail.no_open_cases": ("No open cases", "لا توجد حالات مفتوحة"),
    }
)

UI_SELVEDGE.update(
    {
        "inbox.open_decisions": ("Open decisions · {n}", "القرارات المفتوحة · {n}"),
        "inbox.selected_case": ("Selected case", "الحالة المحددة"),
        "inbox.review_case": ("Review case", "مراجعة الحالة"),
        "inbox.col.difference": ("Difference", "الفرق"),
        "inbox.col.employee": ("Employee", "الموظف"),
        "inbox.col.state": ("Decision", "القرار"),
    }
)

UI_SELVEDGE.update(
    {
        "focus.decision_head": ("Review decision", "قرار المراجعة"),
    }
)

UI_SELVEDGE.update(
    {
        # monthly closing: the period loom
        "period.status": ("Period status", "حالة الفترة"),
        "period.state.0": ("Awaiting source files", "بانتظار الملفات المصدرية"),
        "period.state.1": ("Checks to run", "الفحوصات بانتظار التشغيل"),
        "period.state.2": ("Awaiting review", "بانتظار المراجعة"),
        "period.state.3": ("Ready to close", "جاهزة للإقفال"),
        "period.state.4": ("Period closed", "الفترة مقفلة"),
        "period.checks_of": ("{n} of {total} checks complete", "اكتمل {n} من {total}"),
        "period.step.files": ("Receive sources", "استلام المصادر"),
        "period.step.checks": ("Run the checks", "تشغيل الفحوصات"),
        "period.step.resolve": ("Resolve cases", "حسم الحالات"),
        "period.step.signoff": ("Sign off", "الاعتماد"),
        "period.note.files": ("{have} of {need} required files", "{have} من {need} ملفات مطلوبة"),
        "period.note.findings": ("{n} findings", "{n} نتيجة"),
        "period.note.not_run": ("Not run yet", "لم تُشغَّل بعد"),
        "period.note.decided": ("{a} of {b} decided", "حُسم {a} من {b}"),
        "period.note.prepared": ("Package prepared", "تم إعداد الحزمة"),
        "period.note.after": ("After all decisions are recorded", "بعد تسجيل جميع القرارات"),
        "period.word.complete": ("Complete", "مكتملة"),
        "period.word.current": ("In progress", "قيد التنفيذ"),
        "period.word.ahead": ("Not started", "لم تبدأ"),
        "period.where": ("Now", "الآن"),
        "period.blocking": ("Cases blocking closing", "حالات تمنع الإقفال"),
        "period.review_complete": ("Review complete", "اكتملت المراجعة"),
        "period.open_n": ("{n} · open", "{n} · مفتوحة"),
        "period.see_all": ("All {n} open cases", "كل الحالات المفتوحة ({n})"),
        "period.ready_title": ("Ready for final approval", "جاهزة للاعتماد النهائي"),
        "period.ready_sub": ("Every case has a recorded decision.", "سُجّل قرار لكل حالة."),
        "period.balance": ("Closing balance", "رصيد الإقفال"),
        "period.k.decided": ("Decided cases", "الحالات المحسومة"),
        "period.k.critical": ("Critical still open", "حرجة ما زالت مفتوحة"),
        "period.k.pending": ("Waiting for acceptance", "بانتظار القبول"),
        "period.k.packages": ("Closing packages", "حزم الإقفال"),
    }
)

UI_SELVEDGE.update(
    {
        "settings.eyeline": ("Workspace preferences", "تفضيلات مساحة العمل"),
        "settings.appearance": ("Appearance", "المظهر"),
        "settings.theme": ("Light and dark", "الفاتح والداكن"),
        "settings.theme_sub": ("Workspace surfaces", "أسطح مساحة العمل"),
        "settings.language": ("Display language", "لغة العرض"),
        "settings.language_sub": ("Reading and layout direction", "اتجاه القراءة والتخطيط"),
        "settings.text_size": ("Text size", "حجم النص"),
        "settings.motion": ("Interaction motion", "حركة التفاعل"),
        "settings.motion_sub": ("Navigation, charts and decisions", "التنقل والرسوم والقرارات"),
        "settings.motion.full": ("Full", "كاملة"),
        "settings.motion.reduced": ("Reduced", "مخففة"),
        "settings.motion.off": ("Off", "متوقفة"),
        "settings.stars": ("Workspace stars", "نجوم مساحة العمل"),
        "settings.stars_sub": ("Across screens and theme previews", "عبر الشاشات ومعاينات المظهر"),
        "settings.stars.soft": ("Soft motion", "حركة هادئة"),
        "settings.stars.static": ("Static", "ثابتة"),
        "settings.stars.off": ("Off", "متوقفة"),
        "settings.preview_cap": ("Appearance preview · {finish}", "معاينة المظهر · {finish}"),
        "settings.preview_title": ("Your records", "سجلاتك"),
        "settings.preview_note": (
            "Once a job has open cases, this preview shows one of them in the chosen finish.",
            "عند وجود حالات مفتوحة في عمل ما، تعرض هذه المعاينة إحداها بالمظهر المختار.",
        ),
        "settings.preview_still": ("Motion is reduced: the threads rest.", "الحركة مخففة: الخيوط ثابتة."),
    }
)

UI_SELVEDGE.update(
    {
        "settings.text_preview": (
            "Sample line · 1,234.50 SAR · 26 November",
            "سطر للمعاينة · 1,234.50 ر.س · 26 نوفمبر",
        ),
    }
)

UI_SELVEDGE.update(
    {
        "desk.your_files": ("Your files", "ملفاتك"),
        "desk.local_note": (
            "Opened read-only on this PC; the original files are never changed.",
            "تُفتح للقراءة فقط على هذا الجهاز، ولا تُعدَّل الملفات الأصلية أبدًا.",
        ),
        "plate.change": ("Change between the two values", "التغيّر بين القيمتين"),
        "plate.today": ("today", "اليوم"),
        "plate.days_left": ("{n} days left", "متبقٍ {n} يومًا"),
        "plate.days_ago": ("{n} days ago", "قبل {n} يومًا"),
        "plate.date": ("Date on the record", "التاريخ في السجل"),
        "plate.rule": ("What the check found", "ما وجده الفحص"),
        "plate.value": ("Value", "القيمة"),
        "plate.previous": ("Previous", "السابق"),
        "plate.current": ("Current", "الحالي"),
        "plate.old": ("Before", "قبل"),
        "plate.new": ("After", "بعد"),
        "plate.before": ("Before", "قبل"),
        "plate.after": ("After", "بعد"),
        "plate.expected": ("Expected", "المتوقع"),
        "plate.found": ("Found", "الموجود"),
        "plate.source": ("Source", "المصدر"),
    }
)

UI_SELVEDGE.update(
    {
        "match.key_title": ("Employee ID match", "المطابقة بالرقم الوظيفي"),
        "match.ready": ("Sources ready", "المصادر جاهزة"),
        "match.ready_text": (
            "Each file has its columns confirmed; matching links employees by their identifiers.",
            "أُكّدت أعمدة كل ملف؛ وتربط المطابقة الموظفين بأرقامهم.",
        ),
        "match.need_two": ("Two files needed", "يلزم ملفان"),
        "match.need_two_text": ("Add a second source on the Files step.", "أضف مصدرًا ثانيًا في خطوة الملفات."),
        "match.rows": ("{n} rows", "{n} صف"),
    }
)

# dev5: the twelve tool plates (prototype strandPlate / recordDetail / sampleEvidence, real values)
UI_SELVEDGE.update(
    {
        "plate.accessible": ("Drawing of the selected record", "رسم السجل المحدد"),
        "plate.added": ("Added", "مضاف"),
        "plate.removed": ("Removed", "محذوف"),
        "plate.fields_changed": ("{n} fields changed", "تغيّر {n} حقول"),
        "plate.in_n_files": ("in {n} files", "في {n} ملفات"),
        "plate.minutes": ("{n} min", "{n} دقيقة"),
        "plate.approved_hours": ("Approved hours", "الساعات المعتمدة"),
        "plate.paid_hours": ("Paid hours", "الساعات المدفوعة"),
        "plate.approved_leave": ("Approved leave", "إجازة معتمدة"),
        "plate.attendance": ("Attendance", "الحضور"),
        "plate.attendance_in_leave": ("Attendance during approved leave", "حضور أثناء إجازة معتمدة"),
        "plate.blank": ("(blank)", "(فارغ)"),
        "plate.blank_fields": ("Fields with blanks", "حقول فيها قيم فارغة"),
        "plate.change_of": ("{column} change", "تغيّر {column}"),
        "plate.changed": ("Changed", "تغيّر"),
        "plate.changed_fields": ("Changed fields", "الحقول المتغيرة"),
        "plate.check_in": ("Check-in", "الدخول"),
        "plate.check_out": ("Check-out", "الخروج"),
        "plate.combined_row": ("Row in the combined file", "صف في الملف المدمج"),
        "plate.current_entry": ("Current month entry", "سجل الشهر الحالي"),
        "plate.current_value": ("Current value", "القيمة الحالية"),
        "plate.days_remaining": ("{n} days remaining", "{n} يومًا حتى الانتهاء"),
        "plate.days_remaining_label": ("Days remaining", "الأيام المتبقية"),
        "plate.difference": ("Difference", "الفرق"),
        "plate.end_date": ("End date", "تاريخ الانتهاء"),
        "plate.evidence": ("Evidence", "الدليل"),
        "plate.expired_ago": ("Ended {n} days ago", "انتهى قبل {n} يومًا"),
        "plate.expiry": ("Expiry", "تاريخ الانتهاء"),
        "plate.formatted": ("Formatted", "بعد التنسيق"),
        "plate.hint.duplicate": ("Compare the rows that carry this ID.", "قارن الصفوف التي تحمل هذا الرقم."),
        "plate.hint.leave": (
            "Check the attendance entry against the approved leave interval.",
            "طابق تاريخ الحضور مع فترة الإجازة المعتمدة.",
        ),
        "plate.hint.missing": (
            "Check the missing record against the current register.",
            "تحقق من السجل المفقود في ملف الشهر الحالي.",
        ),
        "plate.hint.punches": (
            "Check the original punch log for this day.",
            "راجع سجل البصمات الأصلي لهذا اليوم.",
        ),
        "plate.hint.rule": (
            "Check the original entry in the source file.",
            "راجع القيمة الأصلية في ملف المصدر.",
        ),
        "plate.hours": ("h", "ساعة"),
        "plate.in_files": ("Files with this ID", "ملفات تحمل هذا الرقم"),
        "plate.inspect_axis": ("Filled · valid", "مكتمل · صالح"),
        "plate.invalid": ("Invalid values", "قيم غير صحيحة"),
        "plate.leave": ("Leave", "الإجازة"),
        "plate.leave_type": ("Leave type", "نوع الإجازة"),
        "plate.matched_field": ("Compared field", "حقل المقارنة"),
        "plate.matched_key": ("Matched by key", "المطابقة بالمفتاح"),
        "plate.minutes_label": ("Minutes", "الدقائق"),
        "plate.missing_of": ("Missing (of {n})", "مفقودة (من {n})"),
        "plate.missing_record": ("Missing this month", "غير موجود هذا الشهر"),
        "plate.months_axis": ("Previous · current", "السابق · الحالي"),
        "plate.needs_person": ("needs a decision", "يحتاج إلى قرار"),
        "plate.new_record": ("New this month", "جديد هذا الشهر"),
        "plate.original": ("Original", "قبل التنسيق"),
        "plate.paired": ("Paired punches", "بصمتا الدخول والخروج"),
        "plate.previous_entry": ("Previous month entry", "سجل الشهر السابق"),
        "plate.records": ("{n} records", "{n} سجلات"),
        "plate.records_label": ("Records", "السجلات"),
        "plate.ref_date": ("Reference date {date}", "تاريخ المرجع {date}"),
        "plate.reference_date": ("Reference date", "تاريخ المرجع"),
        "plate.reference_line": ("Reference date line", "خط تاريخ المرجع"),
        "plate.rows_from_source": ("Rows from this file", "صفوف من هذا الملف"),
        "plate.rule_name": ("Rule", "القاعدة"),
        "plate.share": ("Share of all records", "من إجمالي السجلات"),
        "plate.shift": ("Shift", "الوردية"),
        "plate.source_row": ("Source row", "الصف الأصلي"),
        "plate.state": ("State", "الحالة"),
        "plate.status": ("Status", "الحالة"),
        "plate.threshold": ("Review threshold", "حد المراجعة"),
        "plate.type": ("Detected type", "النوع المكتشف"),
        "plate.unique": ("Distinct values", "القيم المختلفة"),
        "plate.unrecorded": ("Not recorded", "غير مسجلة"),
        "plate.worked": ("Recorded time", "الوقت المسجل"),
        "plate.month.1": ("January", "يناير"),
        "plate.month.2": ("February", "فبراير"),
        "plate.month.3": ("March", "مارس"),
        "plate.month.4": ("April", "أبريل"),
        "plate.month.5": ("May", "مايو"),
        "plate.month.6": ("June", "يونيو"),
        "plate.month.7": ("July", "يوليو"),
        "plate.month.8": ("August", "أغسطس"),
        "plate.month.9": ("September", "سبتمبر"),
        "plate.month.10": ("October", "أكتوبر"),
        "plate.month.11": ("November", "نوفمبر"),
        "plate.month.12": ("December", "ديسمبر"),
        "desk.result.inspect": ("Column profile", "ملف تعريف الأعمدة"),
        "desk.result.validate": ("Rule findings", "نتائج فحص القواعد"),
        "desk.result.clean": ("Formatting proofs", "مراجعة التنسيق"),
        "desk.result.compare": ("Keyed differences", "الفروقات حسب المفتاح"),
        "desk.result.monthly": ("Movement between registers", "الحركة بين سجلي الشهرين"),
        "desk.result.merge": ("Source register", "سجل مصادر الصفوف"),
        "desk.result.attendance": ("Punch chronology", "تسلسل البصمات"),
        "desk.result.leave": ("Leave intersections", "تداخل فترات الإجازة"),
        "desk.result.payroll": ("Amount comparison", "مقارنة المبالغ"),
        "desk.result.contracts": ("Contract horizon", "مواعيد انتهاء العقود"),
        "desk.result.documents": ("Document expiry index", "فهرس صلاحية الوثائق"),
        "desk.result.department": ("Records by department", "السجلات حسب القسم"),
    }
)

UI_SELVEDGE.update(
    {
        "desk.inputs": ("Input files", "ملفات الإدخال"),
        "desk.required": ("Required", "مطلوب"),
        "desk.optional": ("Optional", "اختياري"),
    }
)

# dev5: woven decision preview and the confirmation seal (prototype decisionPath / decisionSeal)
UI_SELVEDGE.update(
    {
        "decision.preview": ("Decision preview", "معاينة القرار"),
        "decision.pending": ("Pending confirmation", "بانتظار التأكيد"),
        "decision.recorded": ("Recorded", "تم الاعتماد"),
        "decision.proposed": ("Recorded · awaiting acceptance", "مسجّل · بانتظار القبول"),
        "decision.title.recorded": ("Recorded value", "القيمة المعتمدة"),
        "decision.title.proposed": ("Proposed correction", "التصحيح المقترح"),
        "decision.no_value": ("No value chosen yet", "لم تُختر قيمة بعد"),
        "decision.no_source": ("No source value carried", "لا تُعتمد قيمة مصدر"),
        "decision.typed": ("Value you entered", "القيمة التي أدخلتها"),
        "decision.sealed": ("Decision recorded", "تم تسجيل القرار"),
        "decision.ev.source": ("Source", "المصدر"),
        "decision.ev.value": ("Value in this source", "القيمة في هذا المصدر"),
        "decision.ev.difference": ("Difference from the other source", "الفرق عن المصدر الآخر"),
        "decision.ev.carried": ("Carried by the chosen answer", "تعتمده الإجابة المختارة"),
        "decision.ev.not_carried": ("Not carried by the chosen answer", "لا تعتمده الإجابة المختارة"),
        "decision.ev.none": ("No answer chosen yet", "لم تُختر إجابة بعد"),
        "decision.ev.state": ("State", "الحالة"),
    }
)

UI_SELVEDGE.update(
    {
        "recon.map.alignment": ("Column alignment", "مطابقة الأعمدة"),
    }
)

UI_SELVEDGE.update(
    {
        "period.checks_of_tail": ("of {total} checks complete", "من {total} خطوات مكتملة"),
        "period.step_state.complete": ("complete", "مكتملة"),
        "period.step_state.current": ("current step", "الخطوة الحالية"),
        "period.step_state.ahead": ("not started", "لم تبدأ"),
    }
)

UI_SELVEDGE.update(
    {
        "ops.chk.th.finding": ("Finding", "النتيجة"),
        "ops.chk.th.cases": ("Cases", "الحالات"),
        "ops.chk.th.open": ("Open", "مفتوحة"),
        "ops.chk.th.tag": ("Tag", "الوسم"),
    }
)

UI_SELVEDGE.update({"export.rows_word": ("rows", "صفًا")})

UI_SELVEDGE.update(
    {
        "inbox.group": ("{kind} · {n}", "{kind} · {n}"),
        "inbox.kind.reconcile": ("Record comparisons", "مقارنات السجلات"),
        "inbox.kind.payroll": ("Payroll checks", "فحوصات الرواتب"),
        "inbox.kind.attendance": ("Attendance checks", "فحوصات الحضور"),
    }
)

# frontend host (webhost): messages the backend returns across the contract
UI_SELVEDGE.update(
    {
        "webhost.not_wired": (
            "This part is not connected in this build yet.",
            "هذا الجزء غير موصول في هذا الإصدار بعد.",
        ),
        "webhost.closing": ("HRFlow is closing.", "يُغلق HRFlow الآن."),
        "webhost.stale": (
            "The workspace changed. Read it again before retrying.",
            "تغيّرت مساحة العمل. أعد قراءتها قبل المحاولة.",
        ),
        "webhost.not_here": ("This action is not available here.", "هذا الإجراء غير متاح هنا."),
        "webhost.files_needed": ("Choose the file first.", "اختر الملف أولًا."),
        "webhost.unknown_role": ("Unknown column role.", "دور عمود غير معروف."),
        "webhost.unknown_column": ("That column is not in the file.", "هذا العمود غير موجود في الملف."),
        "webhost.bad_options": (
            "An option has a value this tool does not accept.",
            "قيمة أحد الخيارات غير مقبولة لهذه الأداة.",
        ),
        "webhost.no_result": ("Run the tool first.", "شغّل الأداة أولًا."),
        "webhost.unknown_output": ("Unknown result table.", "جدول نتائج غير معروف."),
        "webhost.bad_format": ("Choose Excel, PDF or CSV.", "اختر Excel أو PDF أو CSV."),
        "webhost.bad_language": ("Choose English or Arabic.", "اختر الإنجليزية أو العربية."),
        "webhost.unknown_preference": ("Unknown preference.", "تفضيل غير معروف."),
        "webhost.bad_preference": ("That preference value is not available.", "قيمة التفضيل هذه غير متاحة."),
        "webhost.job_active": (
            "This tool is already working. Wait for it or cancel it.",
            "الأداة تعمل الآن. انتظر انتهاءها أو ألغِها.",
        ),
        "webhost.engine_failed": ("The file could not be processed.", "تعذّرت معالجة الملف."),
        "webhost.unknown_job": ("Unknown job.", "مهمة غير معروفة."),
        "webhost.not_cancellable": ("This job can no longer be cancelled.", "لم يعد ممكنًا إلغاء هذه المهمة."),
        "webhost.unknown_slot": ("Unknown input.", "مُدخل غير معروف."),
        "webhost.role_required": ("Choose the {role} column of {slot}.", "اختر عمود {role} في {slot}."),
        "webhost.unknown_file": (
            "That file is no longer available. Choose it again.",
            "الملف لم يعد متاحًا. اختره مرة أخرى.",
        ),
        "webhost.bad_row": ("Unknown row.", "صف غير معروف."),
    }
)

UI_SELVEDGE.update({"webhost.unknown_operation": ("Unknown job.", "عملية غير معروفة.")})

UI_SELVEDGE.update(
    {
        "webhost.working": ("Working", "قيد المعالجة"),
        "webhost.needed": ("Still needed", "ما زال مطلوبًا"),
        "webhost.job.configureSource": ("Reading the file", "قراءة الملف"),
        "webhost.job.runTool": ("Running the tool", "تشغيل الأداة"),
        "webhost.job.exportFile": ("Writing the export", "كتابة ملف التصدير"),
        "webhost.no_rows": ("No records in this result", "لا توجد سجلات في هذه النتيجة"),
        "webhost.apply_columns": ("Apply columns", "تطبيق الأعمدة"),
        "webhost.local": ("Local workspace", "مساحة عمل محلية"),
        "webhost.no_job": ("No job open yet", "لا يوجد عمل مفتوح بعد"),
        "webhost.open_cases": ("Open cases", "الحالات المفتوحة"),
        "webhost.job_name": ("Job", "العمل"),
        "webhost.saved": ("Saved {file}", "حُفظ {file}"),
    }
)

# Astra's operational screens on the web host (inbox, employee review, compare files, monthly closing)
UI_SELVEDGE.update(
    {
        "webhost.answer": ("Answer", "الإجابة"),
        "webhost.answer_section": ("Your answer", "إجابتك"),
        "webhost.answer_gone": (
            "That answer is no longer available for this case. Read it again.",
            "لم تعد هذه الإجابة متاحة لهذه الحالة. اعرضها من جديد.",
        ),
        "webhost.as_of": ("Data as of", "البيانات بتاريخ"),
        "webhost.bad_field": ("A value in the request is not valid.", "قيمة في الطلب غير صالحة."),
        "webhost.bad_period": (
            "Enter the month as year-month, for example 2026-10.",
            "أدخل الشهر بصيغة السنة-الشهر، مثل 2026-10.",
        ),
        "webhost.check": ("Check", "الفحص"),
        "webhost.choose_answer": ("Choose an answer…", "اختر إجابة…"),
        "webhost.choose_source_file": ("Choose file for {source}…", "اختر ملف {source}…"),
        "webhost.close_confirm": (
            "Prepare the closing package of {operation}? HRFlow writes the package into {folder}, verifies it and records it. The input files are not changed.",
            "هل تريد إعداد حزمة إقفال {operation}؟ يكتب HRFlow الحزمة في {folder} ويتحقق منها ويسجلها. لا تتغير ملفات الإدخال.",
        ),
        "webhost.closing_not_checked": (
            "{operation}: run the closing checks to see what is left.",
            "{operation}: شغّل فحوصات الإقفال لمعرفة ما تبقى.",
        ),
        "webhost.closing_state": ("Closing state", "حالة الإقفال"),
        "webhost.columns_blocked": (
            "{source}: the column check found a problem to fix in HRFlow's Compare files screen.",
            "{source}: وجد فحص الأعمدة مشكلة يجب إصلاحها في شاشة مقارنة الملفات في HRFlow.",
        ),
        "webhost.columns_confirmed": ("{source}: columns confirmed.", "{source}: تم تأكيد الأعمدة."),
        "webhost.columns_to_confirm": (
            "{source}: check the suggested columns, then confirm them.",
            "{source}: راجع الأعمدة المقترحة ثم أكّدها.",
        ),
        "webhost.comparison_name": ("Name (optional)", "الاسم (اختياري)"),
        "webhost.confirm_columns": ("Confirm columns of {source}", "تأكيد أعمدة {source}"),
        "webhost.confirm_first": ("Confirm the columns of every source first.", "أكّد أعمدة كل مصدر أولًا."),
        "webhost.count": ("Count", "العدد"),
        "webhost.critical_note": (
            "This case blocks closing the month until it is decided.",
            "تمنع هذه الحالة إقفال الشهر حتى يُتخذ فيها قرار.",
        ),
        "webhost.critical_open": ("Critical open", "حرجة مفتوحة"),
        "webhost.detail": ("Detail", "التفاصيل"),
        "webhost.finding": ("Finding", "النتيجة"),
        "webhost.loading_files": ("Loading the source files…", "جارٍ تحميل ملفات المصادر…"),
        "webhost.match_results": ("Matching results", "نتائج المطابقة"),
        "webhost.matched_line": ("Matched {when}: {n} findings.", "تمت المطابقة {when}: {n} نتيجة."),
        "webhost.measure": ("Measure", "المقياس"),
        "webhost.need_two_sources": (
            "Choose at least two source files ({n} chosen).",
            "اختر ملفي مصدر على الأقل (تم اختيار {n}).",
        ),
        "webhost.new_comparison_note": (
            "Starts a new comparison for the month; the existing ones are kept.",
            "يبدأ مقارنة جديدة للشهر؛ وتبقى المقارنات الحالية كما هي.",
        ),
        "webhost.no_case": ("No case is open in the review.", "لا توجد حالة مفتوحة في المراجعة."),
        "webhost.no_file": ("No file yet", "لا يوجد ملف بعد"),
        "webhost.no_monthly": ("No monthly closing yet", "لا يوجد إقفال شهري بعد"),
        "webhost.no_monthly_note": (
            "Monthly closings (payroll or attendance) are started in HRFlow's Monthly closing screen; they appear here once they exist.",
            "يبدأ الإقفال الشهري (الرواتب أو الحضور) من شاشة الإقفال الشهري في HRFlow، ويظهر هنا بعد إنشائه.",
        ),
        "webhost.no_reconciliation": (
            "No comparison yet. Create one to choose the source files.",
            "لا توجد مقارنة بعد. أنشئ مقارنة لاختيار ملفات المصادر.",
        ),
        "webhost.not_checked": ("Not checked yet", "لم يُفحص بعد"),
        "webhost.nothing_to_record": (
            "There are no open non-critical cases to record.",
            "لا توجد حالات غير حرجة مفتوحة لتسجيلها.",
        ),
        "webhost.priority": ("Priority", "الأولوية"),
        "webhost.proposed_waiting": ("Corrections waiting", "تصحيحات بانتظار القرار"),
        "webhost.ready_to_match": ("Ready to match.", "جاهزة للمطابقة."),
        "webhost.reason_label": (
            "Reason (required for corrections, deferrals and critical cases)",
            "السبب (مطلوب للتصحيحات والتأجيل والحالات الحرجة)",
        ),
        "webhost.result": ("Result", "النتيجة"),
        "webhost.review_done": (
            "No case is waiting in {operation}.",
            "لا توجد حالة بانتظار المراجعة في {operation}.",
        ),
        "webhost.review_recon_only": (
            "This screen reviews comparison cases; open payroll and attendance cases in Monthly closing.",
            "تراجع هذه الشاشة حالات المقارنة؛ افتح حالات الرواتب والحضور من الإقفال الشهري.",
        ),
        "webhost.review_title": ("Employee review", "مراجعة الموظف"),
        "webhost.row_word": ("Row", "الصف"),
        "webhost.rows": ("Rows", "الصفوف"),
        "webhost.save_decision": ("Save decision", "حفظ القرار"),
        "webhost.sheet": ("Sheet", "الورقة"),
        "webhost.slot": ("Slot", "الخانة"),
        "webhost.sources_loading": (
            "The source files are loading; try again in a moment.",
            "يجري تحميل ملفات المصادر؛ أعد المحاولة بعد لحظة.",
        ),
        "webhost.unknown_case": ("Unknown case.", "حالة غير معروفة."),
        "webhost.value": ("Value", "القيمة"),
        "webhost.job.loadSources": ("Loading the files", "تحميل الملفات"),
        "webhost.job_active_screen": (
            "HRFlow is still working on this screen ({job}). Wait for it to finish or cancel it.",
            "ما زال HRFlow يعمل على هذه الشاشة ({job}). انتظر حتى ينتهي أو ألغِه.",
        ),
        "webhost.job.selectFiles": ("Reading the file", "قراءة الملف"),
        "webhost.job.runComparison": ("Matching the sources", "مطابقة المصادر"),
        "webhost.job.checkClosing": ("Checking the closing gates", "فحص شروط الإقفال"),
        "webhost.job.closePeriod": ("Writing and verifying the package", "كتابة الحزمة والتحقق منها"),
    }
)

# contract 1.3: source configuration, closing set-up, closing-case review, exports, dashboard
UI_SELVEDGE.update(
    {
        "webhost.bad_date": (
            "Enter the date as year-month-day, for example 2026-10-31.",
            "أدخل التاريخ بصيغة السنة-الشهر-اليوم، مثل 2026-10-31.",
        ),
        "webhost.choose_encoding": ("Choose one of the listed encodings.", "اختر أحد الترميزات المعروضة."),
        "webhost.choose_record": ("Choose the record to keep.", "اختر السجل الذي يبقى."),
        "webhost.choose_sheet": ("Choose one of the workbook's sheets.", "اختر إحدى أوراق المصنف."),
        "webhost.columns_of": ("{source}: description and columns", "{source}: الوصف والأعمدة"),
        "webhost.confirm_payroll": ("Confirm the payroll columns", "تأكيد أعمدة الرواتب"),
        "webhost.day": ("Day", "اليوم"),
        "webhost.encoding": ("Text encoding", "ترميز النص"),
        "webhost.encoding_title": ("{source}: text encoding", "{source}: ترميز النص"),
        "webhost.fact": ("Detail", "البيان"),
        "webhost.kept_record": ("Record kept", "السجل المعتمد"),
        "webhost.new_closing_note": (
            "Starts a monthly closing for the month in HRFlow's operations folder; existing closings are kept.",
            "يبدأ إقفالًا شهريًا للشهر في مجلد عمليات HRFlow؛ وتبقى عمليات الإقفال الحالية كما هي.",
        ),
        "webhost.not_mapped": ("— not in this file —", "— غير موجود في هذا الملف —"),
        "webhost.optional": ("Optional", "اختياري"),
        "webhost.payroll_check": ("Payroll column check", "فحص أعمدة الرواتب"),
        "webhost.payroll_confirmed": ("The payroll columns are confirmed.", "أعمدة الرواتب مؤكدة."),
        "webhost.read_sheet": ("Read the chosen sheet of {source}", "قراءة الورقة المختارة من {source}"),
        "webhost.read_with_encoding": ("Read {source} with this encoding", "قراءة {source} بهذا الترميز"),
        "webhost.recorded_value": ("Value in the file", "القيمة في الملف"),
        "webhost.required": ("Required", "مطلوب"),
        "webhost.save_columns": ("Save the columns of {source}", "حفظ أعمدة {source}"),
        "webhost.save_export": ("Save export…", "حفظ ملف التصدير…"),
        "webhost.sheet_note": (
            "{file} has several sheets with data. Choose the one to read.",
            "يحتوي {file} على عدة أوراق فيها بيانات. اختر الورقة المطلوب قراءتها.",
        ),
        "webhost.sheet_title": ("{source}: sheet", "{source}: الورقة"),
        "webhost.source_as_of": ("Data as of (year-month-day)", "البيانات بتاريخ (السنة-الشهر-اليوم)"),
        "webhost.source_coverage": ("Who the file lists", "من يشمل الملف"),
        "webhost.source_name": ("Source name", "اسم المصدر"),
        "webhost.source_name_needed": ("Give the source a name.", "اكتب اسمًا للمصدر."),
        "webhost.source_owner": ("Who maintains it", "الجهة التي تديره"),
        "webhost.source_system": ("What the file is", "نوع الملف"),
        "webhost.wrong_operation_kind": (
            "That job cannot be opened on this screen.",
            "لا يمكن فتح هذا العمل في هذه الشاشة.",
        ),
        "webhost.hist.at": ("When", "الوقت"),
        "webhost.hist.action": ("Decision", "القرار"),
        "webhost.hist.state": ("Status", "الحالة"),
        "webhost.hist.by": ("Recorded by", "سجّله"),
        "webhost.hist.detail": ("Detail", "التفاصيل"),
        "webhost.files.file": ("File", "الملف"),
        "webhost.files.name": ("Name", "الاسم"),
        "webhost.files.rows": ("Rows", "الصفوف"),
        "webhost.files.state": ("Status", "الحالة"),
    }
)
