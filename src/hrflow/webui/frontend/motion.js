function waveShape(d,phase,group,strand,amplitude){
 const re=/-?\d+(?:\.\d+)?/g,coords=d.match(re).map(Number),last=coords.length-2,span=coords[last]-coords[0];let index=0;
 if(Math.abs(span)<1)return d;
 return d.replace(re,n=>{
  const i=index++;if(i%2===0||i===1||i===last+1)return n;
  const x=(coords[i-1]-coords[0])/span,envelope=Math.sin(Math.PI*x);
  const ripple=Math.sin(phase-7.8*x+group*.48+strand*.055)+.29*Math.sin(2*phase-12*x+group*.73-strand*.023);
  return (+n+amplitude*envelope*ripple).toFixed(2)
 })
}

function silkPaint(now){
 const clock=(now-silkOrigin)/1000;
 for(const [svg,record] of activeWeaves){
  if(!svg.isConnected){activeWeaves.delete(svg);continue}
  if(!record.visible)continue;
  for(const fiber of record.fibers){
   const mix=Math.min(1,Math.max(0,(now-record.born)/380));const pos=((clock/fiber.period%1+1)%1)*24,k=Math.floor(pos)%24,w=pos-Math.floor(pos),a=fiber.frames[k],b=fiber.frames[k+1];
   let d='';for(let i=0;i<a.length;i++)d+=fiber.parts[i]+(fiber.rest[i]+(a[i]+(b[i]-a[i])*w-fiber.rest[i])*mix).toFixed(2);d+=fiber.parts[a.length];
   fiber.path.setAttribute('d',d);if(fiber.glint)fiber.glint.setAttribute('d',d)
  }
 }
}

function silkTick(now){
 silkFrame=0;if(reduced||document.hidden)return;
 if(now-lastPaint>=1000/36){silkPaint(now);lastPaint=now}
 if([...activeWeaves.values()].some(r=>r.visible))silkFrame=requestAnimationFrame(silkTick)
}

function wakeSilk(){if(!silkFrame&&!reduced&&!document.hidden)silkFrame=requestAnimationFrame(silkTick)}

function setLivingWeave(svg){
 if(!svg||reduced||svg.dataset.silk)return;svg.dataset.silk='1';
 const width=svg.viewBox.baseVal.width||300,amp=Math.min(11,Math.max(3.2,width*.011)),groups=new Map(),fibers=[];
 svg.querySelectorAll('.tracer').forEach(p=>p.remove());
 for(const path of [...svg.querySelectorAll('path')]){
  const base=path.getAttribute('d');if(path.closest('.probeLayer')||!base?.includes('C'))continue;
  const color=path.getAttribute('stroke');if(!groups.has(color))groups.set(color,{id:groups.size,n:0});
  const lane=groups.get(color),strand=lane.n++,period=7.6+lane.id*1.31,pattern=/-?\d+(?:\.\d+)?/g;
  const frames=Array.from({length:24},(_,j)=>waveShape(base,j*2*Math.PI/24,lane.id,strand,amp).match(pattern).map(Number));frames.push(frames[0]);
  let glint=null;if(strand===1){glint=path.cloneNode(false);glint.removeAttribute('style');glint.setAttribute('class','silk-light');glint.setAttribute('pathLength','1');glint.setAttribute('opacity','.38');glint.setAttribute('stroke-width','2.1');glint.style.setProperty('--travel',(4.5+lane.id*.81)+'s');glint.style.setProperty('--drift',-((performance.now()-silkOrigin)/1000+lane.id*1.2)+'s');svg.append(glint)}
  fibers.push({path,glint,period,parts:base.split(pattern),rest:base.match(pattern).map(Number),frames})
 }
 activeWeaves.set(svg,{visible:true,born:performance.now(),fibers});silkObserver?.observe(svg);wakeSilk()
}

function syncCrystals(field){field.querySelectorAll('i').forEach(p=>p.getAnimations().forEach(a=>{if(a.playState==='finished')return;document.hidden||field.dataset.visible==='no'?a.pause():a.play()}))}

function starSlot(field,stagger){
 if(!field.isConnected||air==='off')return;
 const point=document.createElement('i'),size=1.1+Math.random()*2.4,alpha=.28+Math.random()*.35;
 point.style.cssText='left:'+Math.random()*98+'%;top:'+(8+Math.random()*76)+'%;width:'+size+'px;height:'+size+'px;opacity:0;animation:none;inset-inline-start:auto;';
 point.style.left=Math.random()*98+'%';field.append(point);
 if(air==='static'||reduced){point.style.opacity=String(alpha*.62);return}
 const dx=(Math.random()-.5)*9,dy=(Math.random()-.5)*4;
 const a=point.animate([{opacity:0,transform:'translate(0,0) rotate(45deg) scale(.6)'},{opacity:alpha,offset:.45,transform:'translate('+dx*.45+'px,'+dy*.45+'px) rotate(45deg) scale(1)'},{opacity:0,transform:'translate('+dx+'px,'+dy+'px) rotate(45deg) scale(.72)'}],{duration:3200+Math.random()*5500,delay:stagger?Math.random()*1800:200+Math.random()*1500,easing:'ease-in-out',fill:'both'});
 if(document.hidden||field.dataset.visible==='no')a.pause();a.onfinish=()=>{point.remove();if(field.isConnected)starSlot(field,false)}
}

function editionStarBindings(){
 crystalObserver?.disconnect();
 const fields=[...mount.querySelectorAll('.airspace')];
 crystalObserver=new IntersectionObserver(entries=>entries.forEach(({target,isIntersecting})=>{target.dataset.visible=isIntersecting?'yes':'no';syncCrystals(target)}));
 fields.forEach(field=>{field.replaceChildren();const count=Number(field.dataset.stars||8);for(let i=0;i<count;i++)starSlot(field,true);crystalObserver.observe(field)})
}
const activeWeaves=new Map(),silkOrigin=performance.now();
let silkFrame=0,lastPaint=0,silkObserver,crystalObserver;
function bindMotion(){
  silkObserver?.disconnect();
  cancelAnimationFrame(silkFrame);silkFrame=0;activeWeaves.clear();
  silkObserver=new IntersectionObserver(entries=>{for(const entry of entries){const w=activeWeaves.get(entry.target);if(w){w.visible=entry.isIntersecting;if(w.visible)wakeSilk()}}});
  if(!reduced)mount.querySelectorAll('svg.loom,svg.sourceweave,.pathpair svg').forEach(setLivingWeave);
  editionStarBindings();
}
document.addEventListener('visibilitychange',()=>{mount.querySelectorAll('.airspace').forEach(syncCrystals);if(!document.hidden)wakeSilk()});
