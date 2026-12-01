'use strict';
const mount=document.getElementById('mount');
const routes=['dashboard','inbox','compare','review','closing','tools','settings'];
const labels=['Dashboard|لوحة المتابعة','Inbox|الوارد','Compare files|مقارنة الملفات','Employee review|مراجعة الموظف','Monthly closing|الإقفال الشهري','Tools|الأدوات','Settings|الإعدادات'];
const operations=new Set(['selectFiles','configureSource','mapColumns','runTool','runComparison','getEvidence','saveDecision','checkClosing','closePeriod','prepareExport','exportFile','savePreferences','cancelJob']);
let ar=true,air='soft',reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
let route='dashboard',tool=null,model=null,message='',loading=false,generation=0,host=null,writing=false,fold=false;
const T=(en,arabic)=>ar?arabic:en;
const L=s=>String(s).split('|')[ar?1:0]??String(s);
const N=n=>new Intl.NumberFormat(ar?'ar-SA-u-nu-latn':'en-GB').format(n);
const safe=s=>String(s??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function preferences(p={}){
  ar=p.locale!=='en';air=['soft','static','off'].includes(p.stars)?p.stars:'soft';
  const root=document.documentElement;root.style.setProperty('--additional-scale',String([130,150].includes(p.textScale)?p.textScale/115:1));light=p.appearance==='light';
  const theme=finishes.find(f=>f[0]===p.theme)||finishes[0];
  const mode=p.motion|| (matchMedia('(prefers-reduced-motion: reduce)').matches?'reduced':'full');
  reduced=mode!=='full';root.lang=ar?'ar':'en';root.dir=ar?'rtl':'ltr';root.dataset.motion=mode;root.dataset.finish=theme[0];
  root.toggleAttribute('data-light',light);root.toggleAttribute('data-still',reduced);
  surfaceKeys.forEach((k,i)=>{const v=theme[light?3:2][i];if(v)root.style.setProperty('--'+k,v);else root.style.removeProperty('--'+k)});
}
function table(t){
  if(!t?.columns?.length)return '';
  return '<div class="tablewrap"><table class="ledger"><thead><tr>'+t.columns.map(c=>'<th scope="col">'+safe(c.label)+'</th>').join('')+'</tr></thead><tbody>'+t.rows.map(r=>'<tr>'+t.columns.map(c=>'<td><bdi>'+safe(r[c.id])+'</bdi></td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}
function controls(fields=[]){
  return fields.map(f=>'<label class="filetab">'+safe(f.label)+(f.options?'<select '+(f.multiple?'multiple ':'')+'data-field="'+safe(f.id)+'">'+f.options.map(o=>'<option value="'+safe(o.id)+'" '+((f.multiple?(Array.isArray(f.value)&&f.value.includes(o.id)):o.id===f.value)?'selected':'')+'>'+safe(o.label)+'</option>').join('')+'</select>':'<input data-field="'+safe(f.id)+'" value="'+safe(f.value??'')+'" '+(f.required?'required':'')+' aria-invalid="'+Boolean(f.error)+'">')+(f.error?'<small role="alert">'+safe(f.error)+'</small>':'')+'</label>').join('');
}
function content(){
  let html='<h1>'+safe(tool?L(realInventory[tool].title):L(labels[routes.indexOf(route)]))+'</h1>';
  if(route==='tools'&&!tool)html+='<div class="instruments">'+Object.entries(realInventory).map(([id,v])=>'<button class="instrumentLink" data-tool="'+id+'">'+emblem(id)+'<span><b>'+safe(L(v.title))+'</b><small>'+safe(L(v.description))+'</small></span></button>').join('')+'</div>';
  if(loading)return html+'<p role="status">'+T('Loading workspace…','جارٍ تحميل مساحة العمل…')+'</p>';
  if(message)return html+'<p role="status">'+safe(message)+'</p>'+(host?'<button data-retry>'+T('Refresh','تحديث')+'</button>':'');
  if(!model)return html;
  return operational();
}
function syncAnswer(){
 const answer=mount.querySelector('[data-field="decision.answer"]');
 if(!answer)return;
 answer.required=true;
 const option=model?.data?.case?.answers?.find(a=>a.id===answer.value);
 const value=mount.querySelector('[data-field="decision.value"]'),reason=mount.querySelector('[data-field="decision.reason"]');
 if(value){value.closest('label').hidden=!option?.valueKind;value.disabled=!option?.valueKind;value.required=!!option?.valueKind}
 if(reason)reason.required=!!option?.requiresReason;
}
function paint(){
  hideEvidence();
  const p=model?.preferences;
  mount.innerHTML='<div class="desktop '+(p?.largeText?'large':'')+'"><aside class="rail"><div class="logo">'+monogram+'<span>HRFlow</span></div>'+workspaceIdentity()+'<nav aria-label="'+T('Navigation','التنقل')+'">'+routes.map((id,i)=>navGroup(i)+'<button data-route="'+id+'" '+(id===route?'class="sel" aria-current="page"':'')+'>'+navGlyph(i)+'<span class="txt">'+safe(L(labels[i]))+'</span>'+(id===route?navThread():'')+'</button>').join('')+'</nav></aside><div class="main"><div class="chrome">'+safe(model?.period??T('Local workspace','مساحة عمل محلية'))+particlesFor('workspaceair',4)+'</div><main class="content"><div class="pagestage">'+content()+'</div></main></div></div>';bindMotion();
  const desktop=mount.querySelector('.desktop');desktop.classList.toggle('fold',fold);
  const rail=desktop.querySelector('.rail');rail.insertAdjacentHTML('beforeend','<div class="railfoot"><button data-fold aria-expanded="'+!fold+'" aria-label="'+T('Toggle navigation','طي القائمة أو توسيعها')+'">'+navGlyph(0)+'<span class="txt">'+(fold?T('Expand navigation','توسيع القائمة'):T('Collapse navigation','طي القائمة'))+'</span></button></div>');
  syncAnswer();wireSourceTargets();(mount.querySelector('.samplebar')||mount.querySelector('.pagestage h1')||mount.querySelector('.pagestage')).insertAdjacentHTML('afterend','<div class="jobstatus" role="status"></div>');
}
let query={},pending=null,eventTimer=0,eventSequence=0,modified=false;
function fieldValues(){
 return Object.fromEntries([...mount.querySelectorAll('[data-field]')].map(f=>[
  f.dataset.field,f.multiple?Array.from(f.selectedOptions,o=>o.value):f.value
 ]));
}
function notifyUser(text,field){
 let status=mount.querySelector('.jobstatus');
 if(!status)return;
 status.textContent=text;
 if(field){
  const control=[...mount.querySelectorAll('[data-field]')].find(e=>e.dataset.field===field);
  control?.setAttribute('aria-invalid','true');control?.focus();
 }
}
function workEvents(event){
 if(event.job?.operation==='loadSources'&&['failed','cancelled'].includes(event.job.state)){
  if(event.job.error&&['compare','review'].includes(route))notifyUser(event.job.error.message);
  return;
 }
 if(event.type==='revision'&&(event.route!==route||(event.tool||null)!==tool))return;
 if(!['revision','job'].includes(event.type)||event.type==='revision'&&event.revision===model?.revision)return;
 if(eventTimer)return;
 const token=generation,sequence=++eventSequence;
 eventTimer=setTimeout(async()=>{
  eventTimer=0;
  if(token!==generation||loading||!model)return;
  try{
   const fresh=await host.read({version:1,route,tool,...query});
   if(token!==generation||loading||sequence!==eventSequence)return;
   if(writing){
    const cancel=fresh.actions?.find(a=>a.operation==='cancelJob'&&!a.disabled);
    const bar=mount.querySelector('.jobstatus');
    if(!bar)return;
    const status=fresh.status||fresh.sections?.findLast(s=>s.note)?.note||'';
    bar.textContent=status;
    if(cancel&&!pending?.cancelling){
     const b=document.createElement('button');b.dataset.cancel=cancel.id;b.textContent=cancel.label;bar.append(b);
    }
   }else if(fresh.revision!==model.revision||event.job?.operation==='loadSources'||fresh.status!==model.status){
    if(modified){
     notifyUser(T('Workspace changed. Refresh before saving.','تغيرت مساحة العمل. حدّث البيانات قبل الحفظ.'));
     const b=document.createElement('button');b.dataset.retry='';b.textContent=T('Refresh','تحديث');mount.querySelector('.jobstatus')?.append(b);
    }else{model=fresh;preferences(fresh.preferences);paint()}
   }
  }catch(err){if(token===generation)notifyUser(err.message)}
 },65);
}
mount.addEventListener('input',()=>{modified=true});
async function load(cursor=null,filters={},operation=null){
  const token=++generation;modified=false;query={cursor,filters,...(operation?{operation}:{})};
  if(!host){message=T('Waiting for the HRFlow desktop connection.','بانتظار اتصال تطبيق HRFlow المكتبي.');paint();return}
  loading=true;message='';paint();
  try{const m=await host.read({version:1,route,tool,...query});if(token!==generation)return;
    if(m?.version!==1||m.contract!=='1.2'||typeof m.revision!=='string')throw Error(T('Unsupported workspace response','استجابة مساحة العمل غير مدعومة'));
    model=m;choice=m.review?.selected===1?1:0;activeRow=0;preferences(m.preferences);
  }catch(e){if(token===generation)message=e.message}finally{if(token===generation){loading=false;paint()}}
}
mount.addEventListener('click',async e=>{
  const b=e.target.closest('button');if(!b)return;
  if(b.hasAttribute('data-cancel')){
   const work=pending;if(!work||work.cancelling)return;
   work.cancelling=true;b.disabled=true;
   try{
    const reply=await host.act({...work.request,id:b.dataset.cancel,operation:'cancelJob',fields:{}});
    // The injected adapter settles this promise on the original job's terminal event.
    if(reply.job)work.finish(reply);
   }catch(err){
    if(err.code==='cancelled'||err.code==='engine_error'||err.code==='io_error')work.fail(err);
    else{work.cancelling=false;notifyUser(err.message)}
   }
   return;
  }
  if(writing)return;
  if(b.hasAttribute('data-closing-cases')){
   const operation=model.data.operation.id;route='inbox';tool=null;model=null;
   await load(null,{'inbox.operation':operation,'inbox.view':'all','inbox.search':'','inbox.critical':'false'});return;
  }
  if(b.hasAttribute('data-open-case')||b.hasAttribute('data-case-id')){
   const id=b.dataset.caseId||model.results.rows[activeRow].id;route='review';tool=null;model=null;await load(null,{case:id});return;
  }
  if(b.hasAttribute('data-fold')){fold=!fold;const desktop=mount.querySelector('.desktop');desktop.classList.toggle('fold',fold);b.setAttribute('aria-expanded',String(!fold));b.querySelector('.txt').textContent=fold?T('Expand navigation','توسيع القائمة'):T('Collapse navigation','طي القائمة');return}
  if(b.hasAttribute('data-filter')){await load(null,Object.fromEntries([...mount.querySelectorAll('[data-field]')].map(f=>[f.dataset.field,f.value])));return}
  if(b.dataset.route||b.dataset.tool){
    const navigate=async()=>{route=b.dataset.route||'tools';tool=b.dataset.tool||null;activeSlot=0;model=null;await load()};
    if(!reduced&&document.startViewTransition)document.startViewTransition(navigate);else await navigate();return
  }
  if(b.hasAttribute('data-row')||b.hasAttribute('data-slot')){
    const key=b.hasAttribute('data-row')?'row':'slot',index=Number(b.dataset[key]);
    const draft=fieldValues();
    if(key==='row')activeRow=index;else activeSlot=index;
    paint();
    mount.querySelectorAll('[data-field]').forEach(f=>{
     if(!Object.hasOwn(draft,f.dataset.field)||(key==='slot'&&f.dataset.field.startsWith('map.')))return;
     const value=draft[f.dataset.field];
     if(f.multiple)Array.from(f.options).forEach(o=>{o.selected=value.includes(o.value)});
     else f.value=value;
    });
    mount.querySelector('[data-'+key+'="'+index+'"]')?.focus({preventScroll:true});return;
  }
  if(b.dataset.theme){modified=true;mount.querySelector('[data-field="theme"]').value=b.dataset.theme;mount.querySelectorAll('[data-theme]').forEach(x=>x.setAttribute('aria-pressed',x===b));return}
  if(b.hasAttribute('data-next')||b.hasAttribute('data-retry')){await load(b.hasAttribute('data-next')?model.nextCursor:query.cursor,b.hasAttribute('data-next')&&route==='review'?{}:query.filters,query.operation);return}
  const a=b.hasAttribute('data-save-export')&&tool&&model?.export?{operation:'exportFile',id:'exportFile'}:model?.actions?.[b.dataset.action];if(!a||!operations.has(a.operation)||a.disabled)return;
  if(['runTool','saveDecision','configureSource','mapColumns','savePreferences','exportFile'].includes(a.operation)&&![...mount.querySelectorAll('input,select')].every(f=>f.reportValidity()))return;
  const basis=model;
  if(a.confirm&&(!await confirmAction(a)||basis!==model||writing))return;
  const fields=a.operation==='cancelJob'?{}:fieldValues();
  if(mount.querySelector('[data-field="decision.value"]')?.disabled)delete fields['decision.value'];
  const check=model.data?.mappingReview;
  if(a.operation==='runTool'&&check?.needsConfirmation){
   if(check.blocked||!mount.querySelector('[data-mapping-consent]')?.checked){
    notifyUser(T('Review the payroll column check before running.','راجع أعمدة الرواتب قبل التشغيل.'));return;
   }
   fields.confirmMapping=check.fingerprint;
  }
  if(tool)fields.slot=activeSlot;
  if(model.review?.sources?.[choice])fields.sourceId=model.review.sources[choice].id;
  if(tool&&model.results?.rows?.[activeRow]?.id!=null)fields.recordId=model.results.rows[activeRow].id;
  const caseId=model.review?.id;
  const request={version:1,route,tool,revision:model.revision,id:a.id,operation:a.operation,fields};
  const token=generation;
  writing=true;b.disabled=true;b.setAttribute('aria-busy','true');
  let finish,fail;
  const terminal=new Promise((resolve,reject)=>{finish=resolve;fail=reject});
  pending={request,finish,fail,cancelling:false};
  try{
   const reply=await Promise.race([host.act(request),terminal]);
   if(token!==generation||!reply?.accepted)return;
   writing=false;if(caseId&&a.operation==='saveDecision')await load(null,{case:caseId});else await load(query.cursor,query.filters,query.operation);
   if(!message&&((a.operation==='saveDecision'&&caseId&&model.review?.id===caseId&&model.review.committed)||(a.operation==='closePeriod'&&model.closed)))decisionSeal();
  }catch(err){
   if(token!==generation)return;
   if(err.code==='stale_revision'||err.code==='cancelled'){writing=false;await load(query.cursor,query.filters,query.operation)}
   notifyUser(err.code==='cancelled'&&a.operation==='exportFile'?T('Export cancelled. A file may already exist at the selected destination.','أُلغي التصدير. قد يكون الملف موجودًا في الوجهة المختارة.'):err.message,err.field);
  }finally{writing=false;pending=null;b.disabled=false;b.removeAttribute('aria-busy');mount.querySelector('[data-cancel]')?.remove()}
});
function confirmAction(a){
 const d=document.getElementById('confirmDialog');d.returnValue='cancel';d.querySelector('h2').textContent=a.label;d.querySelector('p').textContent=a.confirm;
 d.querySelector('[value="cancel"]').textContent=T('Cancel','إلغاء');d.querySelector('[value="confirm"]').textContent=T('Confirm','تأكيد');d.showModal();
 return new Promise(resolve=>{
   const finish=value=>{d.onsubmit=null;d.oncancel=null;d.close();resolve(value)};
   d.onsubmit=e=>{e.preventDefault();finish(e.submitter?.value==='confirm')};
   d.oncancel=e=>{e.preventDefault();finish(false)};
 });
}
mount.addEventListener('change',e=>{
 if(e.target.hasAttribute('data-dash-operation')){load(null,{},e.target.value);return}
 if(e.target.dataset.field==='decision.answer'){syncAnswer();return}
 if(!e.target.hasAttribute('data-choice'))return;
 choice=Number(e.target.dataset.choice);const old=mount.querySelector('.pathfolio');if(!old)return;
 const previous=[...old.querySelectorAll('.fiber')].map(p=>[p.getAttribute('d'),Number(p.getAttribute('opacity'))]);
 const previousSvg=old.querySelector('svg');silkObserver?.unobserve(previousSvg);activeWeaves.delete(previousSvg);
 hideEvidence();old.outerHTML=decisionPath(model.review,choice);wireSourceTargets();
 const svg=mount.querySelector('.pathpair svg');if(reduced)return;
 const nodes=[...svg.querySelectorAll('.fiber')],end=nodes.map(p=>[p.getAttribute('d'),Number(p.getAttribute('opacity'))]);
 const numbers=/-?\d+(?:\.\d+)?/g,starts=previous.map(([d])=>d.match(numbers).map(Number)),begin=performance.now();
 function morph(now){
  if(!svg.isConnected)return;
  const t=Math.min(1,(now-begin)/580),f=t*t*(3-2*t);
  nodes.forEach((node,i)=>{let j=0;node.setAttribute('d',end[i][0].replace(numbers,v=>{const a=starts[i][j++];return (a+(Number(v)-a)*f).toFixed(2)}));node.setAttribute('opacity',previous[i][1]+(end[i][1]-previous[i][1])*f)});
  if(t<1)requestAnimationFrame(morph);else setLivingWeave(svg);
 }
 svg.closest('.pathfolio').classList.add('source-shift');morph(begin);
});
// Called once by the trusted desktop bootstrap after transport negotiation.
window.attachHRFlow=adapter=>{
  if(host||adapter?.version!==1||adapter.contract!=='1.2'||typeof adapter.subscribe!=='function'||typeof adapter.read!=='function'||typeof adapter.act!=='function')throw Error('Unsupported HRFlow adapter');
  host=adapter;const unsubscribe=adapter.subscribe(workEvents);window.addEventListener('pagehide',()=>{generation++;clearTimeout(eventTimer);unsubscribe()},{once:true});return load();
};
preferences();load();
