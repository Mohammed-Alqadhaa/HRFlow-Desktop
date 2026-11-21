"""UI strings added or reworded by the Calm Ledger redesign: key -> (English, Arabic).

Merged last, so an entry here replaces an earlier wording of the same key (one term per concept).
"""

# fmt: off
UI_UX: dict[str, tuple[str, str]] = {
    # Phase 0: trust fixes
    "focus.reason_required": ("Reason (required)", "السبب (مطلوب)"),
    "focus.reason_optional": ("Note or reason (optional)", "ملاحظة أو سبب (اختياري)"),
    "recon.map.changed_notice": (
        "{fields} changed, so the column check was withdrawn. Check the columns and confirm them again.",
        "تغيّر {fields}، فأُلغي تأكيد الأعمدة. راجِع الأعمدة وأكّدها من جديد.",
    ),
    "recon.map.undo": ("Undo", "تراجع"),
    "recon.map.undone": ("The previous columns are back and still confirmed.", "عادت الأعمدة السابقة وما زالت مؤكدة."),
    "common.ok": ("OK", "موافق"),
    "common.yes": ("Yes", "نعم"),
    "common.no": ("No", "لا"),
    "date.pick": ("Pick a date", "اختر تاريخًا"),
    "date.invalid": ("Type a date such as 31/10/2026", "اكتب تاريخًا مثل 31/10/2026"),
    "date.month": ("Month", "الشهر"),
    "date.year": ("Year", "السنة"),
    "files.written": ("Files written", "الملفات المكتوبة"),
    "files.open": ("Open", "فتح"),
    "files.show_in_folder": ("Show in folder", "إظهار في المجلد"),
    "files.kind.excel": ("Excel workbook", "ملف Excel"),
    "files.kind.csv": ("CSV file", "ملف CSV"),
    "files.kind.pdf": ("PDF summary", "ملخص PDF"),
    "files.kind.json": ("Package manifest", "بيان الحزمة"),
    "files.kind.other": ("File", "ملف"),
    # number agreement ({n:noun} chooses the right form of the noun; review finding D-23)
    "file.loaded": ("{file}: {rows:row} × {cols:column} (headers in row {header})", "{file}: {rows:row} × {cols:column} (العناوين في الصف {header})"),
    "file.rows_cols": ("{rows:row} · {cols:column}", "{rows:row} · {cols:column}"),
    "rep.more_in_excel": ("More are listed in the Excel report: {count:result}.", "في تقرير Excel نتائج إضافية: {count:result}."),
    "ops.files.info": ("{file} · {rows:row} · {cols:column} · SHA-256 {sha}… · {when}", "{file} · {rows:row} · {cols:column} · البصمة SHA-256 {sha}… · {when}"),
    "ops.chk.run_line": ("Last run {when}: {n:result}.", "آخر تشغيل {when}: {n:result}."),
    "ops.out.not_reconciled": ("Record counts do not reconcile ({n:problem}).", "أعداد السجلات غير متطابقة ({n:problem})."),
    "ops.out.recheck_result": ("Re-check: {findings:result} in the proposed output; critical issues not yet covered by a decision: {introduced}.", "إعادة الفحص: {findings:result} في المخرجات المقترحة؛ ومشكلات حرجة لا يغطيها قرار بعد: {introduced}."),
    "ops.br.profile_info": ("{dest} · {n:column} · {fmt} · version {version}", "{dest} · {n:column} · {fmt} · الإصدار {version}"),
    "ops.br.invalid": ("Blocking: {blocks:problem}; to confirm: {confirm}", "مانعة: {blocks:problem}؛ للتأكيد: {confirm}"),
    "ops.cl.blocked": ("{n:matter} to settle before the package can be prepared", "يجب حسم {n:matter} قبل إعداد الحزمة"),
    "ops.cl.d.processed": ("Checks are current ({n:result}).", "الفحص حديث ({n:result})."),
    "ops.cl.d.output_recheck": ("Critical issues in the corrected output not covered by a decision: {n}; accepted corrections that do not resolve their issue: {m}.", "مشكلات حرجة في المخرجات المصححة لا يغطيها قرار: {n}؛ وتصحيحات مقبولة لا تعالج مشكلتها: {m}."),
    "ops.cl.d.schema_bad": ("{profile}: blocking {blocks:problem}; to confirm {confirm}.", "{profile}: مانعة {blocks:problem}؛ للتأكيد {confirm}."),
    "recon.match.run_line": ("Last run {when}: {n:result} from {compared:comparison}. Not reported: absences of employees who left: {inactive}; differences explained by export dates: {timing}.", "آخر تشغيل {when}: {n:result} من {compared:comparison}. لم يُبلّغ عن: غياب من انتهت خدماتهم: {inactive}؛ وفروق تفسرها تواريخ التصدير: {timing}."),
    "recon.del.interim": ("Still open: {n:item} — an interim package can be prepared", "ما يزال مفتوحًا: {n:item} — يمكن إعداد حزمة مرحلية"),
    "recon.del.blocked": ("{n:matter} to fix before any package can be written", "يجب إصلاح {n:matter} قبل كتابة أي حزمة"),
    "recon.del.d.matched": ("Matching is current ({n:result}).", "المطابقة حديثة ({n:result})."),
    "recon.del.d.outstanding_recorded": ("Open, not critical: {n:item}.", "مفتوحة وغير حرجة: {n:item}."),
    "err.recon_not_ready": ("{count:matter} must be fixed before the package can be written.", "يجب إصلاح {count:matter} قبل كتابة الحزمة."),
    "recon.source.info_short": ("{file} · {rows:row}", "{file} · {rows:row}"),
    "files.info_short": ("{file} · {rows:row} · {cols:column}", "{file} · {rows:row} · {cols:column}"),
}
