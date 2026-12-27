// Band-label strip above the waterfall on the survey_*.html pages.
// A band's label sits inside the band if its full name or a short form fits. If not, it goes in a row above the
// strip with a leader line down to its band. Labels never overlap and no leader line runs through another label.
(function(){
'use strict';
const LAND=['Land mobile','Land'], COAST=['Coast stations','Coast'], IN=['Repeater inputs','Rptr in'], OUT=['Repeater outputs','Rptr out'];
// shorter forms, longest first; the part of a name in brackets is dropped before these are tried
const SHORT={
  'Marine VHF coast stations':COAST,'Coast stations':['Coast'],'Marine VHF ship side and simplex':['Ship side and simplex','Ship side','Ship'],
  'Land mobile radio':LAND,'Land mobile radio, base stations':['Land mobile, base','Land base','Base'],
  'Not a marine duplex block':['Not marine duplex','Non-marine'],'Mobile and mobile-satellite uplinks':['Mobile/sat uplinks','Uplinks'],
  'Satellite downlinks':['Sat downlinks','Sat down'],'Satellites':['Sats'],'Space communication':['Space comms','Space'],
  'CW and digital weak signal, moonbounce':['CW, digital, EME','CW/EME'],'CW and moonbounce':['CW/EME'],
  'SSB weak signal':['SSB'],'SSB and CW weak signal':['SSB and CW','SSB/CW'],'Propagation beacons':['Beacons'],
  'Digital communications':['Digital'],'FM repeater inputs':IN,'FM repeater outputs':OUT,'FM simplex':['Simplex'],
  'Satellite sub-band and new modes':['Satellite, new modes','Satellite','Sat'],'Satellite sub-band':['Satellite','Sat'],
  'Linear translator inputs':['Translator in','Transl. in'],'Linear translator outputs':['Translator out','Transl. out'],
  'Weak signal and FM simplex':['Weak signal, FM','Weak/FM'],'Miscellaneous and experimental modes':['Misc., experimental','Experimental','Misc.']};
function forms(name){
  const base=name.replace(/\s*\([^)]*\)/g,'');
  return [...new Set([name,base,...(SHORT[base]||[])])];
}
// Rows and positions for the labels above the strip. x: where each band is; w: width of each label; R rows; W px wide.
// Each label has a line dropping straight from it at d, then bending to x just above the strip. Going left to right, the
// drops stay in order (so lines never cross) and pass only through gaps in the rows below. Row 0 is nearest the strip.
// A beam search keeps the lines as straight as possible. Returns {cost,pos:[{r,l,h,d}]} or null if R rows are too few.
function place(x,w,R,W){
  let beam=[{cost:0,right:Array(R).fill(-7),drop:Array(R).fill(-3),pos:[]}];
  for(let i=0;i<x.length;i++){
    const next=[];
    for(const s of beam) for(let r=0;r<R;r++){
      let lo=s.right[r]+7, dmin=Math.max(1,...s.drop.map(d=>d+3));
      for(let q=0;q<R;q++) if(q>r) lo=Math.max(lo,s.drop[q]+3); else if(q<r) dmin=Math.max(dmin,s.right[q]+3);
      lo=Math.max(lo,dmin-w[i]);
      const tried=new Set();
      for(const a of [.5,0,1,null]){
        const l=a===null?lo:Math.max(lo,Math.min(W-w[i],x[i]-w[i]*a)), h=l+w[i];
        if(h>W||tried.has(l)) continue; tried.add(l);
        const d=Math.max(dmin,l,Math.min(h,x[i])); if(d>h||d>W-1) continue;
        const right=s.right.slice(), drop=s.drop.slice(); right[r]=h; drop[r]=d;
        next.push({cost:s.cost+Math.abs(d-x[i])+.15*Math.abs((l+h)/2-x[i])+r,right,drop,pos:[...s.pos,{r,l,h,d}]});
      }
    }
    if(!next.length) return null;
    // keep the straightest layouts, and those that leave the most room on the right
    next.sort((a,b)=>a.cost-b.cost); beam=next.slice(0,60);
    next.sort((a,b)=>Math.max(...a.right)-Math.max(...b.right)||a.cost-b.cost); beam.push(...next.slice(0,30));
    next.sort((a,b)=>a.right.reduce((m,v)=>m+v)-b.right.reduce((m,v)=>m+v)||a.cost-b.cost); beam=[...new Set([...beam,...next.slice(0,30)])];
  }
  return beam.reduce((m,s)=>s.cost<m.cost?s:m);
}
const ROW=16, NS='http://www.w3.org/2000/svg', ctx=document.createElement('canvas').getContext('2d');
window.bandStrip=function(strip,bands){          // bands: [{a,z: edges in %, name, color, d: hover/click data}]
  const over=document.createElement('div'); over.id='over'; strip.before(over);
  for(const b of bands){
    const n=b.n=document.createElement('div');
    n.style.left=b.a+'%'; n.style.width=(b.z-b.a)+'%'; n.style.background=b.color; n.title=b.name; n.__d=b.d; strip.appendChild(n);
  }
  const link=(p,q)=>{p.onmouseenter=()=>q&&q.classList.add('hov'); p.onmouseleave=()=>q&&q.classList.remove('hov');};
  function layout(){
    const W=strip.clientWidth; if(!W) return;
    const cs=getComputedStyle(bands[0].n); ctx.font=`${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
    const width=t=>Math.ceil(ctx.measureText(t).width)+1, out=[];
    over.textContent='';
    for(const b of bands){
      const fs=forms(b.name), room=(b.z-b.a)/100*W-7, t=fs.find(s=>width(s)<=room);
      b.n.textContent=t||''; b.n.__m=null; link(b.n,null); b.n.classList.remove('hov');
      if(!t){const f=fs.length>1&&fs[0].includes('(')?fs.slice(1):fs; out.push({b,fs:f,w:f.map(width)});}
    }
    if(!out.length){over.style.height='0';return;}
    const x=out.map(({b})=>Math.max(1,Math.min(W-1,(b.a+b.z)/200*W))), f=out.map(o=>o.fs.length-1), ws=()=>out.map((o,i)=>o.w[f[i]]);
    // start from the shortest forms: as few rows as give fairly straight lines; then lengthen labels where there is room
    let R=0, best=null;
    for(let k=1;k<=6;k++){const p=place(x,ws(),k,W); if(p&&(!best||p.cost+k*25<best.cost+R*25)){best=p;R=k;}}
    if(!best) return;
    const most=best.cost+12;
    for(let grew=true;grew;){grew=false;
      for(let i=0;i<out.length;i++) if(f[i]>0){f[i]--; const p=place(x,ws(),R,W); if(p&&p.cost<=most){best=p;grew=true;}else f[i]++;}}
    const pos=best.pos, bend=pos.some((p,i)=>Math.abs(p.d-x[i])>1)?13:5, H=R*ROW+bend;
    over.style.height=H+'px';
    const svg=document.createElementNS(NS,'svg'); svg.setAttribute('width',W); svg.setAttribute('height',H); over.appendChild(svg);
    out.forEach((o,i)=>{
      const p=pos[i], top=(R-1-p.r)*ROW, n=document.createElement('div'), k=document.createElementNS(NS,'polyline');
      n.textContent=o.fs[f[i]]; n.style.cssText=`left:${p.l}px;width:${p.h-p.l}px;top:${top}px`;
      k.setAttribute('points',`${p.d},${top+ROW-1} ${p.d},${H-bend+1} ${x[i]},${H}`); k.setAttribute('stroke',o.b.color); svg.appendChild(k);
      n.title=o.b.name; n.__d=o.b.d; over.appendChild(n);
      o.b.n.__m=n; n.__m=o.b.n; link(n,o.b.n); link(o.b.n,n);
      if(o.b.n.classList.contains('sel')) n.classList.add('sel');
    });
  }
  addEventListener('resize',layout); layout();
};
})();
