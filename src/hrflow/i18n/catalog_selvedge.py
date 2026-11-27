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
