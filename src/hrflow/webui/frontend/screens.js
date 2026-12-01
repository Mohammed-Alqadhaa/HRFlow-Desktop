'use strict';
let activeRow=0, activeSlot=0, choice=0,light=false,pair=false;
const small=value=>'<small>'+value+'</small>';
const sh=(title,extra='')=>'<div class="headstrip"><h2>'+title+'</h2>'+extra+'</div>';
const note=text=>'<p class="caption">'+safe(text)+'</p>';
function workspaceIdentity(){return model?.workspace?'<div class="firm"><b>'+safe(model.workspace.name)+'</b>'+safe(model.workspace.team||'')+'</div>':''}
const directories=[
 ['Prepare records|تهيئة السجلات','sec',['inspect','validate','clean']],
 ['Connect files|ربط الملفات','iris',['compare','monthly','merge']],
 ['Time and validity|الحضور والصلاحية','gold',['attendance','leave','contracts','documents']],
 ['Pay and reporting|الرواتب والتقارير','key',['payroll','department']]
];
function directory(){return '<div class="instruments">'+directories.map(([family,tone,ids])=>'<section style="--accent:var(--'+tone+')"><h2>'+L(family)+'</h2>'+ids.map(k=>'<button class="instrumentLink" data-tool="'+k+'">'+emblem(k)+'<span><b>'+safe(L(realInventory[k].title))+'</b><small>'+safe(L(realInventory[k].description))+'</small></span><i aria-hidden="true">›</i></button>').join('')+'</section>').join('')+'</div>'}
const facts=list=>(list||[]).map(f=>'<div class="krow"'+probe(f.evidenceId)+'><span>'+safe(f.label)+'</span><bdi>'+safe(f.value)+'</bdi></div>').join('');
function actionButtons(operation){
  return (model?.actions||[]).map((a,i)=>operations.has(a.operation)&&(!operation||operation===a.operation)?'<button class="action" data-action="'+i+'" '+((writing&&a.operation!=='cancelJob')||a.disabled?'disabled':'')+'>'+safe(a.label)+'</button>':'').join('');
}
function sections(items=model?.sections||[]){return items.map(s=>'<section>'+sh(safe(s.title))+controls(s.fields)+table(s.table)+(s.note?note(s.note):'')+'</section>').join('')}
function resultTable(t,selectable=false){
  if(!t?.rows?.length)return note(t?.empty||T('No records to display','لا توجد سجلات للعرض'));
  return '<div class="proofscroll tablewrap"><table class="ledger"><thead><tr>'+t.columns.map(c=>'<th scope="col">'+safe(c.label)+'</th>').join('')+'</tr></thead><tbody>'+t.rows.map((r,i)=>'<tr class="'+(i===activeRow&&selectable?'chosen':'')+'">'+t.columns.map((c,j)=>'<td>'+(selectable&&!j?'<button class="readrow" data-row="'+i+'" aria-pressed="'+(activeRow===i)+'">'+safe(r[c.id])+'</button>':'<bdi>'+safe(r[c.id])+'</bdi>')+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}
function validDiagram(k,v){
  const unit=x=>Number.isFinite(x)&&x>=0&&x<=1;
  if(!v||!v.label||!Array.isArray(v.values))return false;
  if(k==='leave')return v.positions?.length===3&&v.positions.every(unit);
  if(k==='payroll')return [-1,0,1].includes(v.direction);
  if(k==='department')return Number.isSafeInteger(v.count)&&v.count>=0;
  if(k==='contracts'||k==='documents')return unit(v.position)&&(k!=='documents'||unit(v.reference))&&(v.ticks||[]).every(t=>unit(t.position));
  return Number.isInteger(v.variant)&&v.variant>=0&&v.variant<=2;
}
function instrument(){
 const t=realInventory[tool],family=directories.find(group=>group[2].includes(tool));
 const slots=model.data?.slots||t.slots.map(s=>({...s,label:L(s.label)}));
 const file=model.inputs?.[activeSlot],row=model.results?.rows?.[activeRow],v=row?.visual;
 const tabs=slots.map((s,j)=>'<button data-slot="'+j+'" class="filetab" aria-pressed="'+(activeSlot===j)+'"><span>'+safe(s.label)+'</span>'+small(s.required?T('Required','مطلوب'):T('Optional','اختياري'))+'</button>').join('');
 const idle='<div class="instrumentIdle">'+emblem(tool)+'<strong>'+safe(model.results?.empty||T('No results yet','لا توجد نتائج بعد'))+'</strong></div>';
 const detail=row?.facts||[];
 const paired=['payroll','compare','monthly','clean'].includes(tool)&&detail.length===2;
 const values=paired?'<div class="pairedreads">'+detail.map(f=>'<div'+probe(f.evidenceId)+'>'+small(safe(f.label))+'<b><bdi>'+safe(f.value)+'</bdi></b></div>').join('<span aria-hidden="true">⋮</span>')+'</div>':facts(detail);
 const inputs='<aside class="sourcebook"><h2>'+T('Input files','ملفات الإدخال')+'</h2>'+tabs+'<div class="deskMapping"><b><bdi>'+safe(file?.name||slots[activeSlot]?.label)+'</bdi></b><details '+(row?'':'open')+'><summary>'+T('Column mapping','تعيين الأعمدة')+'</summary>'+controls(slotFields(file))+'</details></div></aside>';
 return '<article class="instrumentDesk" data-tool="'+tool+'" style="--accent:var(--'+family[1]+')"><button class="returnlink" data-route="tools">'+T('‹  Tools directory','دليل الأدوات  ›')+'</button><header class="deskheader">'+emblem(tool)+'<div>'+small(safe(L(family[0])))+'<h1 class="deskName" tabindex="-1">'+safe(L(t.title))+'</h1><p>'+safe(L(t.description))+'</p></div></header><div class="samplebar">'+actionButtons()+'</div><div class="deskbody">'+inputs+'<section class="proofdesk"><h2 class="resultTitle">'+safe(model.results?.title||T('Results','النتائج'))+'</h2>'+(row?((validDiagram(tool,v)?strandPlate(tool,v):'')+values+resultTable(model.results,true)+pagination()):idle)+mappingReview()+sections()+exportPanel()+'</section></div></article>';
}
function settingsPanel(){
 const p=model.preferences||{},select=(id,label,opts)=>controls([{id,label,value:String(p[id]??''),options:opts.map(([k,en,a])=>({id:k,label:T(en,a)}))}]);
 return '<div class="prefgrid"><section>'+sh(T('Appearance','المظهر'))+'<div class="themeshelf">'+finishes.map(f=>'<button data-theme="'+f[0]+'" class="themechoice" aria-pressed="'+(f[0]===(p.theme||finishes[0][0]))+'">'+themeFabric(f[light?3:2])+L(f[1])+'</button>').join('')+'</div><input type="hidden" data-field="theme" value="'+safe(p.theme||finishes[0][0])+'">'+select('appearance',T('Appearance','المظهر'),[['dark','Dark','داكن'],['light','Light','فاتح']])+select('locale',T('Language','اللغة'),[['ar','Arabic','العربية'],['en','English','الإنجليزية']])+select('textScale',T('Text size','حجم النص'),[['100','100%','100%'],['115','115%','115%'],['130','130%','130%'],['150','150%','150%']])+'</section><section>'+sh(T('Motion','الحركة'))+select('motion',T('Motion','الحركة'),[['full','Full','كاملة'],['reduced','Reduced','مخففة'],['off','Off','متوقفة']])+select('stars',T('Workspace stars','نجوم مساحة العمل'),[['soft','Living','متحركة'],['static','Static','ثابتة'],['off','Off','متوقفة']])+'</section></div>';
}
// Add stable, wider interaction paths only where the binder supplies evidence.
function wireSourceTargets(){
 const attach=(svg,paths,ids)=>{
  if(!svg)return;
  paths.forEach((p,i)=>{
   const id=ids?.[i];if(!id||!Object.hasOwn(model?.evidence||{},id))return;
   const h=document.createElementNS(svg.namespaceURI,'path');h.setAttribute('d',p.getAttribute('d'));h.setAttribute('class','probeHit');h.setAttribute('stroke-width','15');h.dataset.probe=id;h.tabIndex=0;h.setAttribute('role','button');h.setAttribute('aria-label',model.evidence[id].title);svg.removeAttribute('aria-hidden');svg.setAttribute('role','group');svg.append(h);
  })
 };
 const plate=mount.querySelector('.plate svg'),v=model?.results?.rows?.[activeRow]?.visual;
 if(plate&&v?.targets?.length){plate.parentElement.removeAttribute('data-probe');plate.parentElement.removeAttribute('tabindex');attach(plate,[...plate.querySelectorAll('.woven')],v.targets)}
 const decision=mount.querySelector('.pathpair svg');
 if(decision){const ps=decision.querySelectorAll('.fiber');attach(decision,[ps[2],ps[7]],model.review.sources.map(s=>s.evidenceId))}
 const loomSvg=mount.querySelector('.loom');
 if(loomSvg&&model?.flowTargets){const ps=loomSvg.querySelectorAll('.fiber');attach(loomSvg,[ps[8],ps[25],ps[42]],model.flowTargets)}
}
function operational(){
 if(tool)return instrument();
 let out='<h1>'+L(labels[routes.indexOf(route)])+'</h1>';
 const m=model;
 if(route==='settings')out+=settingsPanel();
 if(route==='tools')out+=directory();
 if(route==='dashboard'){
  if(m.data?.operations?.length)out+='<label class="filetab">'+T('Operation','العملية')+'<select data-dash-operation>'+m.data.operations.map(o=>'<option value="'+safe(o.id)+'" '+(o.id===m.data.operation?.id?'selected':'')+'>'+safe(o.name)+'</option>').join('')+'</select></label>';
  const valid=[m.cleared,m.unresolved].every(x=>Number.isSafeInteger(x)&&x>=0);
  out+='<section class="hero2">'+sh(T('Reconciliation flow','مسارات المطابقة'),particlesFor('dashboardair',8))+(valid?'<div class="loomwrap"'+probe(m.flowEvidenceId)+'>'+loom(m.cleared,m.unresolved)+'</div>':note(T('No reconciliation totals available','لا تتوفر حصيلة المطابقة')))+'<div class="values">'+(m.metrics||[]).map(f=>'<div class="vcell"'+probe(f.evidenceId)+'>'+small(safe(f.label))+'<strong>'+safe(f.value)+'</strong></div>').join('')+'</div></section>';
 }
 if(route==='dashboard'&&m.data?.operation){
  const rows=(m.data.priorities||[]).map(p=>'<tr><td><button class="readrow" data-case-id="'+safe(p.caseId)+'">'+safe(p.name||p.employee)+'</button></td><td>'+safe(p.field)+'</td><td><bdi>'+safe(p.difference?.display)+(p.difference?.raw!=null&&p.difference.unit?' '+safe(p.difference.unit):'')+'</bdi></td></tr>').join('');
  out+='<div class="under"><section>'+sh(T('Review priorities','أولوية المراجعة'))+(rows?'<div class="tablewrap"><table class="ledger"><thead><tr><th>'+T('Employee','الموظف')+'</th><th>'+T('Field','الحقل')+'</th><th>'+T('Difference','الفرق')+'</th></tr></thead><tbody>'+rows+'</tbody></table></div>':note(T('No open cases','لا توجد حالات مفتوحة')))+'</section><section>'+sh(T('Source registers','سجلات المصادر'))+facts((m.data.sources||[]).map((src,i)=>({label:src.file||src.name,value:src.rows?.display,evidenceId:'source:'+i})))+'</section></div>';
 }
 if(route==='inbox')out+=controls(m.filters)+(m.filters?.length?'<button data-filter>'+T('Apply filters','تطبيق التصفية')+'</button>':'')+'<div class="queuework">'+resultTable(m.results,true)+'<aside class="queueprofile">'+facts(m.results?.rows?.[activeRow]?.facts)+(m.results?.rows?.[activeRow]?'<button class="action" data-open-case>'+T('Review employee case','مراجعة حالة الموظف')+'</button>':'')+'</aside></div>';
 if(route==='compare')out+='<div class="matchsheet"><div class="manifest">'+(m.inputs||[]).map(f=>'<div class="manifestline"'+probe(f.evidenceId)+'><div>'+small(safe(f.label))+'<bdi>'+safe(f.name)+'</bdi></div></div>').join('')+'</div><div class="matchbridge">'+(m.inputs?.length>=2?intakeRibbon():'')+'</div><div class="matchstate">'+safe(m.status||'')+'</div></div>'+resultTable(m.results);
 if(route==='closing')out+='<section class="periodloom">'+sh(safe(m.status||T('Closing checks','فحوصات الإقفال')))+'<div class="periodsteps">'+(m.stages||[]).map(s=>'<div class="periodstep '+(['complete','current'].includes(s.state)?s.state:'pending')+'"'+probe(s.evidenceId)+'><div class="stepband">'+Array.from({length:6},(_,j)=>'<i style="--warp:'+j+'"></i>').join('')+'</div><b>'+safe(s.label)+'</b>'+small(safe(s.detail))+'</div>').join('')+'</div></section><div class="periodwork">'+resultTable(m.results)+'<aside class="periodnext">'+facts(m.metrics)+'</aside></div>';
 if(route==='closing'&&m.data?.operation?.id)out+='<button data-closing-cases>'+T('View closing cases','عرض حالات الإقفال')+'</button>';
 if(route==='review'&&m.review){
  const r=m.review;out+='<div class="reviewlayout patient-review"><section class="detailpane">'+sh(safe(r.name),small(safe(r.id)))+sections((m.sections||[]).filter(s=>!s.fields?.length))+(r.sources.length===2?'<div class="comparevals">'+r.sources.map(s=>'<div'+probe(s.evidenceId)+'>'+small(safe(s.label))+'<strong>'+safe(s.value)+'</strong><bdi>'+safe(s.file)+'</bdi></div>').join('')+'</div>'+decisionPath(r,choice):'')+'</section><aside class="decisionbox">'+sh(T('Review decision','قرار المراجعة'))+r.sources.map((s,i)=>'<label class="choice"><input type="radio" name="source" data-choice="'+i+'" '+(i===choice?'checked':'')+' '+(r.committed?'disabled':'')+'>'+safe(s.label)+'</label>') .join('')+sections((m.sections||[]).filter(s=>s.fields?.length))+'</aside></div>';
 }
 return out+(route==='review'&&m.review?'':sections())+actionButtons()+pagination();
}
function exportPanel(){
 const m=model;
 return m.export?'<section class="proofdesk">'+sh(safe(m.export.title))+controls(m.export.fields)+facts(m.export.summary)+resultTable(m.export.preview)+(!m.actions?.some(a=>a.operation==='exportFile')?'<button data-save-export class="action">'+T('Save export…','حفظ ملف التصدير…')+'</button>':'')+(m.export.receipt?'<p role="status">'+safe(m.export.receipt)+'</p>':'')+'</section>':'';
}
function pagination(){
 return model.nextCursor?'<button data-next>'+T('Next page','الصفحة التالية')+'</button>':'';
}
function slotFields(file){
 const fields=[...(file?.fields||[])];
 for(const role of model.data?.slots?.[activeSlot]?.roles||[]){
  if(role.multi&&role.columns?.length&&!fields.some(f=>f.id==='map.'+role.id))
   fields.push({id:'map.'+role.id,label:role.label,value:role.value||[],multiple:true,options:role.columns.map(c=>({id:c,label:c}))});
 }
 return fields;
}
function mappingReview(){
 const check=model.data?.mappingReview;
 if(!check)return '';
 return '<section>'+sh(T('Payroll column check','مراجعة أعمدة الرواتب'))+facts(check.summary?.map(v=>({label:v.label,value:v.text})))+
 (check.issues||[]).map(issue=>note(issue.message)).join('')+
 (check.needsConfirmation&&!check.blocked?'<label class="choice"><input type="checkbox" data-mapping-consent>'+T('I have reviewed these columns','راجعت هذه الأعمدة')+'</label>':'')+'</section>';
}
