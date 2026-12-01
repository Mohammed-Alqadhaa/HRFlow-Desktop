function strandPlate(k,v){
 if(!v||!v.label)return "";
 const row=(v.values||[]).map(safe);const i=v.variant;
 const tempos={inspect:4.1,validate:5.3,clean:3.8,compare:4.8,monthly:5.8,merge:4.6,attendance:6.1,leave:5.4,payroll:5.6,contracts:6.8,documents:6.4,department:5.2};
 let strandIndex=0;
 const p=(d,c='')=>{
  const path='<path pathLength="1" class="'+c+'" d="'+d+'"/>';
  if(c!=='woven'||reduced)return path;
  const offset=(performance.now()/1000+strandIndex++*.37)%tempos[k];
  return path+'<path aria-hidden="true" pathLength="1" class="threadLight" style="--cycle:'+tempos[k]+'s;animation-delay:-'+offset+'s" d="'+d+'"/>';
 },dot=(x,y,open=false)=>'<circle class="'+(open?'hollow':'knot')+'" cx="'+x+'" cy="'+y+'" r="4"/>',txt=(x,y,s)=>'<text x="'+x+'" y="'+y+'">'+s+'</text>',line=(x,y,X,Y,c)=>p('M'+x+' '+y+'L'+X+' '+Y,c);
 let drawing='',legend='',axis='';const text=v=>v;
 switch(k){
 case 'inspect':for(let j=0;j<3;j++)drawing+=p('M'+(45+j*72)+' 17v45m8-45v45','faint')+p('M'+(23+j*72)+' 33h48m-48 12h48',j===i?'woven':'faint');legend=safe(v.label);break;
 case 'validate':drawing=p('M10 30h90l18 9 18-9h105','faint')+p(i?'M10 54h80q18 0 27-13t24-13h102':'M10 32h92l16 23 17-23h108','woven')+dot(118,i?40:55,true);legend=safe(v.label);break;
 case 'clean':drawing=txt(54,49,row[1])+txt(202,49,row[2])+p('M94 44q12-9 23 0t24 0h12m-8-5 8 5-8 5','woven');legend=safe(v.label);break;
 case 'compare':drawing=p('M14 24h70c23 0 20 18 42 18h20','faint')+p('M14 60h70c23 0 20-18 42-18h20','woven')+p('M146 42q21 0 34-15t65-5M146 42q21 0 34 15t65 5','woven')+dot(136,42,true);legend=safe(v.label);break;
 case 'monthly':drawing=p('M50 12v55M207 12v55','faint')+(i!==1?dot(50,44):'')+(i!==2?dot(207,32):'')+p(['M50 44h51l49-12h57','M117 50q18-18 42-18h48','M50 44h62l25 12'][i],'woven');legend=safe(v.label);axis=safe(v.axis||"");break;
 case 'merge':drawing=p('M12 22h61c28 0 31 21 60 21h112M12 61h61c28 0 31-18 60-18','faint')+p(i<2?'M12 22h61c28 0 31 21 60 21h112':'M12 61h61c28 0 31-18 60-18h112','woven')+dot(230,43);legend=safe(v.label);break;
 case 'attendance':drawing=p('M24 45h206','faint')+p(i?'M24 45h72':'M24 45h206','woven')+dot(24,45)+dot(230,45,!!i)+txt(26,68,row[1])+txt(227,68,row[2]);legend=safe(v.label);break;
 case 'leave':{let [a,b,c]=v.positions;let x=d=>14+228*d;drawing=p('M10 46h231','faint')+p('M'+x(a)+' 36v12h'+(x(b)-x(a))+'V36','woven')+line(x(c),18,x(c),62)+dot(x(c),48)+txt(x(c),78,safe(v.pointLabel??""));legend=safe(v.label);axis=safe(v.axis||"");break}
 case 'payroll':{let diff=v.direction;let y=diff>0?22:diff<0?58:42;drawing=p('M12 42h230','faint')+p('M12 42h86c49 0 50 '+(y-42)+' 96 '+(y-42)+'h48','woven')+dot(237,y);legend=safe(v.label);break}
 case 'contracts':{let x=d=>14+d*228;drawing=p('M14 45h228','faint')+p('M14 45H'+x(v.position),'woven')+dot(x(v.position),45);(v.ticks||[]).forEach(t=>drawing+=line(x(t.position),53,x(t.position),57,'faint')+txt(x(t.position),74,safe(t.label)));legend=safe(v.label);break}
 case 'documents':{let x=d=>14+228*d;drawing=p('M13 46h229','faint')+line(x(v.reference),16,x(v.reference),65,'faint')+p('M'+x(v.reference)+' 46H'+x(v.position),'woven')+dot(x(v.position),46)+txt(x(v.reference),78,safe(v.referenceLabel??""));legend=safe(v.label);break}
 case 'department':for(let j=0;j<Math.min(6,v.count);j++)drawing+=p('M18 '+(18+j*8)+'h58C105 '+(18+j*8)+' 110 39 148 39H236', 'woven');legend=safe(v.label);break;
 }
 return '<figure class="plate"'+probe(v.evidenceId)+'><svg dir="ltr" viewBox="0 0 256 82" aria-hidden="true">'+drawing+'</svg><figcaption><bdi>'+legend+'</bdi> <small>'+axis+'</small></figcaption></figure>'
}
