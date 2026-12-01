let evidenceAnchor=null,evidencePinned=false,evidenceTimer=0;
const evidencePanel=document.createElement('aside');evidencePanel.id='selEvidence';evidencePanel.hidden=true;document.body.append(evidencePanel);

function evidenceFor(el){
  const fact=model?.evidence?.[el.dataset.probe] || {};
  return {title:safe(fact.title),lead:safe(fact.value),facts:(fact.facts||[]).map(([k,v])=>[safe(k),safe(v)]),suggestion:fact.suggestion?safe(fact.suggestion):''};
}
function probe(id){return id&&Object.hasOwn(model?.evidence||{},id)?' tabindex="0" role="button" data-probe="'+safe(id)+'" aria-label="'+safe(model.evidence[id].title)+'"':''}
function releaseDock(){
 if(!document.documentElement.hasAttribute('data-dock'))return;
 const offset=mount.scrollTop;document.documentElement.removeAttribute('data-dock');window.scrollTo(0,offset)
}
function positionEvidence(){
 if(!evidenceAnchor?.isConnected){hideEvidence();return}
 const root=document.documentElement,gap=10;
 if(!root.hasAttribute('data-dock')){
 const a=evidenceAnchor.getBoundingClientRect(),p=evidencePanel.getBoundingClientRect(),x=ar?a.right-p.width:a.left;
 const choices=[[x,a.bottom+gap],[x,a.top-gap-p.height],[a.left-gap-p.width,a.top],[a.right+gap,a.top]];
 const protectedRects=[...mount.querySelectorAll('table,.rail,.chrome,button,input,select,summary,.values,.plate,.pairedreads,.dateproof,.sourceproof,.queueprofile,.comparevals,.reviewimpact,.periodsteps,.matchstate,.deskMapping,h1,h2,p,.vcell,.periodnext,.manifest,.periodheading,.decisionbox,.pathpair,.deskheader,.instrumentIdle,.proofdesk>div,.foot,.under,.loomwrap,.chartfoot')].filter(e=>e.getClientRects().length).map(e=>e.getBoundingClientRect());
 for(const [left,top] of (evidencePinned?[]:choices)){const l=Math.max(gap,Math.min(innerWidth-p.width-gap,left)),r=l+p.width,b=top+p.height;
 if(top<gap||b>innerHeight-gap||protectedRects.concat(a).some(q=>q.right>l-3&&q.left<r+3&&q.bottom>top-3&&q.top<b+3))continue;
 evidencePanel.style.left=l+'px';evidencePanel.style.top=top+'px';return}
 const offset=window.scrollY;root.setAttribute('data-dock','');mount.scrollTop=offset;
 }
 evidencePanel.style.left='';evidencePanel.style.top='';
 root.style.setProperty('--dock-size',Math.ceil(evidencePanel.getBoundingClientRect().height)+'px');
}
function hideEvidence(){clearTimeout(evidenceTimer);evidenceAnchor?.classList.remove('probing');evidenceAnchor?.removeAttribute('aria-describedby');evidenceAnchor=null;evidencePinned=false;evidencePanel.hidden=true;releaseDock()}
function showEvidence(el,pin=false){
 if(evidencePinned&&!pin&&el!==evidenceAnchor)return;clearTimeout(evidenceTimer);
 if(el!==evidenceAnchor){evidenceAnchor?.classList.remove('probing');evidenceAnchor?.removeAttribute('aria-describedby')}
 evidenceAnchor=el;evidencePinned=pin||(evidencePinned&&el===evidenceAnchor);el.classList.add('probing');el.setAttribute('aria-describedby','selEvidenceBody');
 const d=evidenceFor(el),close=T('Close details','إغلاق التفاصيل');evidencePanel.dir=ar?'rtl':'ltr';
 evidencePanel.innerHTML='<div class="probeTop"><small>'+d.title+'</small>'+(evidencePinned?'<button data-dismiss aria-label="'+close+'">×</button>':'')+'</div><div id="selEvidenceBody"><strong>'+d.lead+'</strong><dl>'+(evidencePinned?d.facts:d.facts.slice(0,2)).map(([k,v])=>'<div><dt>'+k+'</dt><dd><bdi>'+v+'</bdi></dd></div>').join('')+'</dl>'+(evidencePinned&&d.suggestion?'<p><b>'+T('Suggested check','خطوة مقترحة')+'</b> '+d.suggestion+'</p>':'')+'</div>'+(evidencePinned&&d.action?'<button class="action" data-jump>'+d.label+'</button>':'');
 evidencePanel.setAttribute('role',evidencePinned?'dialog':'tooltip');evidencePanel.setAttribute('aria-label',d.title);evidencePanel.hidden=false;positionEvidence();
}
function scheduleHide(){clearTimeout(evidenceTimer);if(!evidencePinned)evidenceTimer=setTimeout(hideEvidence,170)}
document.addEventListener('pointerover',e=>{const el=e.target.closest('[data-probe]');if(el&&e.pointerType!=='touch'&&!(e.relatedTarget&&el.contains(e.relatedTarget)))showEvidence(el)});
document.addEventListener('pointerout',e=>{if(e.target.closest('[data-probe]')&&!evidencePanel.contains(e.relatedTarget))scheduleHide()});
document.addEventListener('focusin',e=>{const el=e.target.closest('[data-probe]');if(el&&!(evidencePinned&&el===evidenceAnchor)){hideEvidence();showEvidence(el)}else if(!el&&!evidencePanel.contains(e.target))hideEvidence()});
document.addEventListener('focusout',e=>{if(e.target.closest('[data-probe]')&&!evidencePanel.contains(e.relatedTarget))scheduleHide()});
document.addEventListener('click',e=>{const el=e.target.closest('[data-probe]');if(el){showEvidence(el,true);return}if(!evidencePanel.contains(e.target))hideEvidence()});
function dismissEvidence(){const anchor=evidenceAnchor;anchor?.focus({preventScroll:true});hideEvidence()}
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&evidenceAnchor){dismissEvidence();return}const el=e.target.closest('[data-probe]');if(el&&['Enter',' '].includes(e.key)){e.preventDefault();showEvidence(el,true);evidencePanel.querySelector('[data-jump],[data-dismiss]')?.focus()}});
evidencePanel.addEventListener('pointerenter',()=>clearTimeout(evidenceTimer));evidencePanel.addEventListener('pointerleave',scheduleHide);
evidencePanel.addEventListener('click',e=>{if(e.target.closest('[data-dismiss]'))dismissEvidence();else if(e.target.closest('[data-jump]')){const d=evidenceFor(evidenceAnchor);hideEvidence();d.action?.()}});
window.addEventListener('resize',()=>{if(evidenceAnchor)positionEvidence()});window.addEventListener('scroll',()=>{if(evidenceAnchor)positionEvidence()},true);

