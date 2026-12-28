/* Detailed geography and nautical charts for the globe viewer (index.html).
 *
 * Land: OpenStreetMap land polygons (c) OpenStreetMap contributors, ODbL 1.0, simplified to three levels (about 800, 150
 * and 40 m) and cut into cells; borders, states/provinces, lakes and cities: Natural Earth 1:10m (public domain).
 * Built offline into data/geo/. Finer files are fetched only for the part of the world on screen, and only
 * when the zoom can show them; until one arrives (or if it cannot be loaded) the coarser shape stays in place.
 * Charts: OpenSeaMap seamark tiles (worldwide) and NOAA's Chart Display Service (US waters; its electronic charts drawn in
 * traditional chart style), fetched only when zoomed in.
 *
 * makeGeo(env) -> {drawMap, drawLines, drawCities, drawCharts, credits, busy, ...}; env gives it the view and the loaders.
 */
(function(){
"use strict";
const RAD=Math.PI/180, STAMP='?v=202612280200', DIR='data/geo/';
const SUB=[0,20,5,1], FILE=[0,360,20,5];              // cell size and file size in degrees, by level

window.makeGeo=function(env){
  const {S,redraw,getBuf,getJSON,coarse}=env;
  const G={idx:null,q:null,L1:null,borders:null,states:null,lakes:null,cities:null,world:null,asked:{},files:new Map(),busy:0,frame:0,want:[]};
  const CAP={2:coarse?5:12,3:coarse?6:16};

  // ---------- the view: a fast copy of the d3 projection (orthographic or equirectangular)
  let V=null;
  function view(){
    const p=env.projection(), t=p.translate(), r=p.rotate(), a=r[0]*RAD, b=r[1]*RAD, [W,H,DPR]=env.size(), k=p.scale();
    const cr=Math.cos(a), sr=Math.sin(a), cb=Math.cos(b), sb=Math.sin(b), g=(S.bear||0)*RAD, c=Math.cos(g), s=Math.sin(g), yx=cr*sb, yy=-sr*sb;   // S.bear: the view turned, counterclockwise
    V={globe:S.proj==='globe',W,H,DPR,k,cx:t[0],cy:t[1],r0:r[0],
      c,s, xx:sr*c-yx*s,xy:cr*c-yy*s,xz:-cb*s, yx:sr*s+yx*c,yy:cr*s+yy*c,yz:cb*c, zx:cr*cb,zy:-sr*cb,zz:-sb,       // screen x = X.p, up = Y.p, toward the viewer = Z.p
      mpp:6371000/k/Math.min(DPR||1,2), web:Math.log2(2*Math.PI*k/256)};
    V.near=!V.globe||k>=0.625*Math.hypot(W,H);          // the horizon is well off the screen: no cell on screen reaches round it
    return V; }

  // ---------- file format: see build_geo.py (varints; zigzag; points as differences, in 1/q degree)
  function parse(buf,q,sub){
    const u=new Uint8Array(buf), items=[]; let o=0;
    const vi=()=>{ let s=0, v=0, b; do{ b=u[o++]; v+=(b&127)*2**s; s+=7; }while(b&128); return v; };
    const n=vi(), sq=sub*q, X0=180*q, Y0=90*q, YP=-84.9*q;
    for(let i=0;i<n;i++){ const it={a:vi(),b:vi(),rings:[]}, nr=vi();
      for(let r=0;r<nr;r++){ const m=vi(), p=new Int32Array(2*m), e=sub?new Uint8Array(m):null; let x=0, y=0, x0=1e9, y0=1e9, x1=-1e9, y1=-1e9;
        for(let k=0;k<m;k++){ let d=vi(); x+=d&1?-(d+1)/2:d/2; d=vi(); y+=d&1?-(d+1)/2:d/2; p[2*k]=x; p[2*k+1]=y;
          if(x<x0)x0=x; if(x>x1)x1=x; if(y<y0)y0=y; if(y>y1)y1=y;
          if(e) e[k]=((x+X0)%sq===0?1:0)|((y+Y0)%sq===0||y<YP?2:0); }
        // bounding ball of the ring on the unit sphere
        const cx=(x0+x1)/2/q, cy=(y0+y1)/2/q, c=unit(cx,cy); let rad=0;
        const kx=[x0,x1,(x0+x1)/2], ky=[y0,y1,(y0+y1)/2]; for(const a of kx) for(const b of ky){ const v=unit(a/q,b/q); rad=Math.max(rad,Math.hypot(v[0]-c[0],v[1]-c[1],v[2]-c[2])); }
        it.rings.push({m,p,e,q,c,rad:rad*1.02+1e-7,x0:x0/q,x1:x1/q,y0:y0/q,y1:y1/q,v:null}); }
      items.push(it); }
    return items; }
  function unit(lon,lat){ const a=lat*RAD, o=lon*RAD, c=Math.cos(a); return [c*Math.cos(o),c*Math.sin(o),Math.sin(a)]; }
  function vecs(r){   // unit vectors of a ring, made when the globe first needs them
    const v=new Float32Array(3*r.m), f=RAD/r.q; for(let k=0;k<r.m;k++){ const o=r.p[2*k]*f, a=r.p[2*k+1]*f, c=Math.cos(a); v[3*k]=c*Math.cos(o); v[3*k+1]=c*Math.sin(o); v[3*k+2]=Math.sin(a); }
    return r.v=v; }
  // is the ring on screen? On the flat map: the shifts (in degrees) at which it shows
  function onScreen(r){
    if(V.globe){ const c=r.c, z=V.zx*c[0]+V.zy*c[1]+V.zz*c[2]; if(z<-r.rad) return null;
      const x=V.cx+V.k*(V.xx*c[0]+V.xy*c[1]+V.xz*c[2]), y=V.cy-V.k*(V.yx*c[0]+V.yy*c[1]+V.yz*c[2]), R=r.rad*V.k+4;
      return x>-R&&y>-R&&x<V.W+R&&y<V.H+R?[0]:null; }
    const f=V.k*RAD, my=(r.y0+r.y1)/2, hx=(r.x1-r.x0)/2*f, hy=(r.y1-r.y0)/2*f, ac=Math.abs(V.c), as=Math.abs(V.s), ex=hx*ac+hy*as+4, ey=hx*as+hy*ac+4, out=[];
    for(const s of [-360,0,360]){ const a=r.x0+V.r0+s, b=r.x1+V.r0+s; if(b<=-180||a>=180) continue; const mx=(a+b)/2, x=V.cx+(mx*V.c-my*V.s)*f, y=V.cy-(mx*V.s+my*V.c)*f; if(x<-ex||x>V.W+ex||y<-ey||y>V.H+ey) continue; out.push(s); }
    return out.length?out:null; }
  // add a ring to the fill path, and its real coast (not the cuts between cells) to the line path
  function ring(r,fill,line){
    if(r.rad*V.k<.35) return; const on=onScreen(r); if(!on) return;
    const m=r.m, e=r.e, f=V.k*RAD/r.q;
    for(const s of on){
      let px=0, py=0, pe=0, sx=0, sy=0, se=0, pen=false; const v=V.globe?(r.v||vecs(r)):null, p=r.p, o0=(V.r0+s)*V.k*RAD;
      for(let k=0;k<m;k++){ let x,y; const ek=e?e[k]:0;
        if(v){ const a=v[3*k], b=v[3*k+1], c=v[3*k+2]; x=V.cx+V.k*(V.xx*a+V.xy*b+V.xz*c); y=V.cy-V.k*(V.yx*a+V.yy*b+V.yz*c); }
        else { const a=o0+p[2*k]*f, b=p[2*k+1]*f; x=V.cx+a*V.c-b*V.s; y=V.cy-a*V.s-b*V.c; }
        if(!k){ fill.moveTo(x,y); sx=x; sy=y; se=ek; }
        else { if(!ek && Math.abs(x-px)<.4 && Math.abs(y-py)<.4) continue;
          fill.lineTo(x,y);
          if(ek&pe) pen=false; else { if(!pen){ line.moveTo(px,py); pen=true; } line.lineTo(x,y); } }
        px=x; py=y; pe=ek; }
      fill.closePath(); if(!(se&pe)){ if(!pen) line.moveTo(px,py); line.lineTo(sx,sy); } } }
  function openLine(r,path){   // a border: broken where it goes round the back of the globe
    const on=onScreen(r); if(!on) return; const m=r.m, p=r.p, f=V.k*RAD/r.q, v=V.globe?(r.v||vecs(r)):null;
    for(const s of on){ let pen=false, px=0, py=0; const o0=(V.r0+s)*V.k*RAD;
      for(let k=0;k<m;k++){ let x,y;
        if(v){ const a=v[3*k], b=v[3*k+1], c=v[3*k+2]; if(V.zx*a+V.zy*b+V.zz*c<0){ pen=false; continue; } x=V.cx+V.k*(V.xx*a+V.xy*b+V.xz*c); y=V.cy-V.k*(V.yx*a+V.yy*b+V.yz*c); }
        else { const a=o0+p[2*k]*f, b=p[2*k+1]*f; x=V.cx+a*V.c-b*V.s; y=V.cy-a*V.s-b*V.c; }
        if(!pen){ path.moveTo(x,y); pen=true; } else { if(k<m-1 && Math.abs(x-px)<.5 && Math.abs(y-py)<.5) continue; path.lineTo(x,y); }
        px=x; py=y; } } }

  // ---------- loading
  function once(key,fn){ if(G.asked[key]) return; G.asked[key]=1; G.busy++;
    fn().then(()=>{ G.busy--; redraw(); }).catch(err=>{ G.busy--; console.warn('map detail: '+key,err); setTimeout(()=>{ G.asked[key]=0; },60000); }); }
  function loadIndex(){ once('index',async()=>{ const d=await getJSON(DIR+'index.json'+STAMP); G.q=d.q; G.idx={2:new Set(d.L2),3:new Set(d.L3)};
    G.world={type:'MultiPolygon',coordinates:d.lakes.map(p=>p.map(r=>d3.geoArea({type:'Polygon',coordinates:[r]})>2*Math.PI?r.slice().reverse():r))}; }); }
  function loadDetail(){ loadIndex();
    if(G.idx) once('land1',async()=>{ const m=new Map(); for(const it of parse(await getBuf(DIR+'land1.bin.gz'+STAMP),G.q[1],20)) m.set(it.a+'_'+it.b,it); G.L1=m; });
    once('borders',async()=>{ G.borders=parse(await getBuf(DIR+'borders.bin.gz'+STAMP),10000,0); });
    once('lakes',async()=>{ G.lakes=parse(await getBuf(DIR+'lakes.bin.gz'+STAMP),10000,0); }); }
  const loadStates=()=>once('states',async()=>{ G.states=parse(await getBuf(DIR+'states.bin.gz'+STAMP),10000,0); });
  const loadCities=()=>once('cities',async()=>{ G.cities=(await getJSON(DIR+'cities.json'+STAMP)).map(c=>({name:c[0],lat:c[1],lon:c[2],z:c[3],cap:c[5],v:unit(c[2],c[1]),w:0})); });
  function file(l,key){   // a loaded L2/L3 file, or null (and ask for it)
    if(!G.idx[l].has(key)) return null; const id=l+'/'+key; let f=G.files.get(id);
    if(f&&f.cells){ f.last=G.frame; return f; }
    if(!f||(f.failed&&performance.now()-f.failed>60000)){ G.want.push([l,key]); }
    return null; }
  function pump(){ let act=0; for(const f of G.files.values()) if(f.loading) act++;
    for(const [l,key] of G.want){ if(act>=3) break; const id=l+'/'+key; const f={loading:true,cells:null,last:G.frame,l}; G.files.set(id,f); act++; G.busy++;
      getBuf(DIR+'L'+l+'_'+key+'.bin.gz'+STAMP).then(b=>{ const m=new Map(); for(const it of parse(b,G.q[l],SUB[l])) m.set(it.a+'_'+it.b,it); f.cells=m; f.last=G.frame; })
        .catch(err=>{ f.failed=performance.now(); console.warn('map detail: '+id,err); })
        .finally(()=>{ f.loading=false; G.busy--; evict(l); redraw(); }); }
    G.want=[]; }
  function evict(l){ const a=[...G.files].filter(([,f])=>f.l===l&&f.cells); if(a.length<=CAP[l]) return;
    a.sort((x,y)=>x[1].last-y[1].last); for(const [id,f] of a.slice(0,a.length-CAP[l])) if(f.last<G.frame-1) G.files.delete(id); }

  // ---------- which cells to draw
  function cellSeen(ix,iy,s){ const x0=ix*s-180, y0=iy*s-90, y1=Math.min(90,y0+s), c=unit(x0+s/2,(y0+y1)/2); let rad=0;
    for(const a of [x0,x0+s/2]) for(const b of [y0,y1,(y0+y1)/2]){ const v=unit(a,b); rad=Math.max(rad,Math.hypot(v[0]-c[0],v[1]-c[1],v[2]-c[2])); }
    return !!onScreen({c,rad,x0,x1:x0+s,y0,y1}); }
  const lonOf=ix=>((ix%72)+72)%72;
  function detailed(){ return V.near && V.mpp<7500 && !!G.L1; }
  function landPaths(){
    const fill=new Path2D(), line=new Path2D(), lvl=V.mpp<130?3:V.mpp<750?2:1; let n=0;
    const draw=it=>{ if(it) for(const r of it.rings){ ring(r,fill,line); n++; } };
    for(let ix=0;ix<18;ix++) for(let iy=0;iy<9;iy++){ if(!cellSeen(ix,iy,20)) continue; const k1=ix+'_'+iy;
      const f2=lvl>1?file(2,k1):null, has2=G.idx[2].has(k1);
      if(!f2) draw(G.L1.get(k1));
      if(lvl<2||(lvl===2&&!f2)) continue;
      for(let jx=ix*4;jx<ix*4+4;jx++) for(let jy=iy*4;jy<Math.min(36,iy*4+4);jy++){ if(!cellSeen(jx,jy,5)) continue; const k2=jx+'_'+jy, f3=lvl>2&&(f2||!has2)?file(3,k2):null;
        if(!f3){ if(f2) draw(f2.cells.get(k2)); continue; }
        for(const it of f3.cells.values()) draw(it); } }
    pump(); G.level=lvl; return {fill,line}; }
  function clipFlat(ctx){ if(V.globe) return; const f=V.k*Math.PI; ctx.beginPath(); for(const [a,b] of [[-f,f/2],[f,f/2],[f,-f/2],[-f,-f/2]]) ctx.lineTo(V.cx+a*V.c-b*V.s,V.cy-a*V.s-b*V.c); ctx.closePath(); ctx.clip(); }

  // land, lakes: map surface. Returns false when the world-scale shapes (Natural Earth 1:50m, drawn by d3) should be used
  function drawMap(ctx){
    view(); G.frame++; const far=S.scale<1.6 && !G.L1; if(!far) loadDetail(); else if(!G.idx) loadIndex();
    if(!detailed()) return false;
    const {fill,line}=landPaths(); ctx.save(); clipFlat(ctx);
    ctx.fillStyle='#24344f'; ctx.fill(fill); ctx.strokeStyle=V.mpp<750?'#4a668f':'#425c84'; ctx.lineWidth=V.mpp<750?.9:.7; ctx.lineJoin='round'; ctx.stroke(line);
    if(G.lakes){ const lf=new Path2D(), ll=new Path2D(); for(const it of G.lakes) for(const r of it.rings) if(r.rad*V.k>1.2) ring(r,lf,ll);
      ctx.fillStyle='#0f2240'; ctx.fill(lf,'evenodd'); ctx.strokeStyle='#3b5276'; ctx.lineWidth=.6; ctx.stroke(ll); }
    ctx.restore(); return true; }
  // the coastline alone, over the picture of the Earth surface
  function drawCoast(ctx){
    view(); G.frame++; if(S.scale>=1.6||G.L1) loadDetail(); else if(!G.idx) loadIndex(); if(!detailed()) return false;
    const {line}=landPaths(); if(G.lakes) for(const it of G.lakes) for(const r of it.rings) if(r.rad*V.k>3) ring(r,new Path2D(),line);
    ctx.save(); clipFlat(ctx); ctx.lineJoin='round'; const near=Math.max(0,Math.min(1,(V.web-3.5)/3));
    ctx.strokeStyle=`rgba(4,10,20,${.35*near})`; ctx.lineWidth=2.4; ctx.stroke(line); ctx.strokeStyle=`rgba(205,228,255,${.28+.42*near})`; ctx.lineWidth=.8; ctx.stroke(line); ctx.restore(); return true; }
  // borders and state/province outlines, on the map and on satellite. Returns false if the 1:50m borders should be used
  function drawLines(ctx,sat){
    view(); if(sat&&S.scale>=1.6) loadDetail(); const fine=detailed()&&!!G.borders;
    ctx.save(); clipFlat(ctx); ctx.lineJoin='round';
    if(S.states){ loadStates(); if(G.states){ const p=new Path2D(), z=Math.max(26,(V.web+1)*10); for(const it of G.states) if(it.a<=z) openLine(it.rings[0],p);
      if(sat){ ctx.strokeStyle='rgba(10,14,24,.55)'; ctx.lineWidth=2.6; ctx.stroke(p); }
      ctx.strokeStyle=sat?'rgba(255,238,170,.9)':'rgba(190,205,150,.42)'; ctx.lineWidth=V.web>5||sat?1:.6; ctx.setLineDash(V.web>4.2?[4,2.5]:[]); ctx.stroke(p); ctx.setLineDash([]); } }
    if(fine){ const p=new Path2D(), d=new Path2D(); for(const it of G.borders) openLine(it.rings[0],it.b?d:p);
      ctx.strokeStyle=sat?'rgba(255,255,255,.45)':'rgba(165,188,225,.5)'; ctx.lineWidth=V.mpp<1500?1.1:.8; ctx.stroke(p); ctx.setLineDash([2,3]); ctx.stroke(d); ctx.setLineDash([]); }
    ctx.restore(); return fine; }

  // ---------- major cities
  function drawCities(ctx){
    if(!S.cities) return; loadCities(); if(!G.cities) return; view();
    const lim=V.web+(coarse?.1:.5), max=coarse?45:140, boxes=[], f=V.k*RAD; let n=0;
    ctx.save(); ctx.font='11px system-ui,-apple-system,"Segoe UI",Roboto,sans-serif'; ctx.textBaseline='middle'; ctx.lineJoin='round'; ctx.textAlign='left';
    const free=(a,b,c,d)=>{ for(const q of boxes) if(a<q[2]&&c>q[0]&&b<q[3]&&d>q[1]) return false; return true; };
    for(const pass of [2,0]) for(const c of G.cities){ if(c.z>lim||n>=max) break; if((c.cap===2)!==(pass===2)) continue; let x,y;
      if(V.globe){ const v=c.v; if(V.zx*v[0]+V.zy*v[1]+V.zz*v[2]<.08) continue; x=V.cx+V.k*(V.xx*v[0]+V.xy*v[1]+V.xz*v[2]); y=V.cy-V.k*(V.yx*v[0]+V.yy*v[1]+V.yz*v[2]); }
      else { let o=c.lon+V.r0; o-=360*Math.round(o/360); x=V.cx+(o*V.c-c.lat*V.s)*f; y=V.cy-(o*V.s+c.lat*V.c)*f; }
      if(x<2||y<6||x>V.W-2||y>V.H-6) continue;
      const w=c.w||(c.w=ctx.measureText(c.name).width); let tx=0, ty=0, ok=false;
      for(const [dx,dy] of [[6,0],[-6-w,0],[-w/2,-10],[-w/2,10]]){ tx=x+dx; ty=y+dy; if(tx>2&&tx+w<V.W-2&&free(tx-3,ty-7,tx+w+3,ty+7)&&free(x-4,y-4,x+4,y+4)){ ok=true; break; } }
      if(!ok) continue; boxes.push([tx-3,ty-7,tx+w+3,ty+7],[x-4,y-4,x+4,y+4]); n++;
      ctx.beginPath(); if(c.cap===2) ctx.rect(x-2.6,y-2.6,5.2,5.2); else ctx.arc(x,y,2,0,6.2832);
      ctx.fillStyle='#0b1220'; ctx.fill(); ctx.strokeStyle='#e8edf6'; ctx.lineWidth=1.1; ctx.stroke();
      ctx.strokeStyle='rgba(6,12,24,.85)'; ctx.lineWidth=3; ctx.strokeText(c.name,tx,ty); ctx.fillStyle=c.cap===2?'#ffffff':'#ccd6e8'; ctx.fillText(c.name,tx,ty); }
    ctx.restore(); G.nCities=n; }

  // ---------- nautical charts
  // US waters where NOAA publishes charts, [west, south, east, north]
  const US=[[-82.2,24,-66.5,45.5],[-98,23.8,-80,31.2],[-92.6,41.2,-74.5,49.2],[-128,32.2,-116.8,49.2],[-180,50.5,-129.5,73],[172,50.5,180,56],[-179,18,-154,29],[-68.3,17.2,-64,19.2],[144,13,146.5,21],[-171.5,-15,-168,-10.8]];
  const MX=20037508.342789244;   // half the width of the Web Mercator square, in meters
  const SRC={
    noaa:{par:2,wait:45000,settle:600,url:(z,x,y)=>{ const w=2*MX/2**z; return 'https://gis.charttools.noaa.gov/arcgis/rest/services/MCS/NOAAChartDisplay/MapServer/exts/MaritimeChartService/WMSServer?SERVICE=WMS&REQUEST=GetMap&VERSION=1.3.0&LAYERS=0,1,2,3,4,5,6,7&STYLES=&FORMAT=image/png&TRANSPARENT=true&CRS=EPSG:3857&WIDTH=1024&HEIGHT=1024&BBOX='+[x*w-MX,MX-(y+1)*w,(x+1)*w-MX,MX-y*w].map(v=>v.toFixed(3)).join(); }},
    sea:{par:6,wait:20000,settle:240,url:(z,x,y)=>`https://tiles.openseamap.org/seamark/${z}/${x}/${y}.png`}};
  for(const k in SRC) Object.assign(SRC[k],{id:k,tiles:new Map(),busy:0,want:[],keep:new Set(),fails:0,down:0,ok:0,used:false});
  const TCAP=coarse?80:240; let tTimer=0, off=null, tFrame=0, chartsOn=false, lastView='', lastMove=0;
  const lonT=(x,n)=>x/n*360-180, latT=(y,n)=>Math.atan(Math.sinh(Math.PI*(1-2*y/n)))/RAD;
  function inUS(z,x,y){ const n=2**z, w=lonT(x,n), e=lonT(x+1,n), t=latT(y,n), b=latT(y+1,n); return US.some(u=>e>u[0]&&w<u[2]&&t>u[1]&&b<u[3]); }
  function get(s,z,x,y){
    const key=z+'/'+x+'/'+y; s.keep.add(key); let t=s.tiles.get(key);
    if(!t||(t.failed&&performance.now()-t.failed>Math.min(120000,15000*2**(t.tries-1)))) s.want.push([z,x,y]);
    if(t) t.last=tFrame; if(t&&t.im) return {t,z,x,y};
    if(t&&t.empty) return null;
    for(let d=1;d<=4&&z-d>=7;d++){ const p=s.tiles.get((z-d)+'/'+(x>>d)+'/'+(y>>d)); if(p&&p.im){ p.last=tFrame; return {t:p,z:z-d,x:x>>d,y:y>>d}; } }   // a coarser tile meanwhile
    return null; }
  async function glow(b){   // a light edge round the sea marks, so that black and dark ones show on the dark map
    const im=await createImageBitmap(b), c=document.createElement('canvas'); c.width=im.width; c.height=im.height; const x=c.getContext('2d');
    x.shadowColor='rgba(235,242,255,.9)'; x.shadowBlur=2.5; x.drawImage(im,0,0); x.shadowColor='transparent'; x.drawImage(im,0,0); im.close(); return createImageBitmap(c); }
  function tilePump(s){
    if(s.down&&performance.now()-s.down<60000) return;   // not answering: one try a minute
    const par=s.down?1:s.par;
    while(s.busy<par&&s.want.length){ const [z,x,y]=s.want.shift(), key=z+'/'+x+'/'+y, old=s.tiles.get(key); if(old&&(old.loading||old.im)) continue;
      const t={z,x,y,im:null,empty:false,loading:true,failed:0,tries:old?old.tries:0,last:tFrame,ac:new AbortController()}; s.tiles.set(key,t); s.busy++; let late=false;
      const to=setTimeout(()=>{ late=true; t.ac.abort(); },s.wait);
      fetch(s.url(z,x,y),{signal:t.ac.signal,referrerPolicy:'strict-origin-when-cross-origin'}).then(async r=>{
        if(r.status===404||r.status===204){ t.empty=true; } else { if(!r.ok) throw new Error('HTTP '+r.status); const b=await r.blob();
          if(!/^image/.test(b.type)) throw new Error('not a picture'); if(s.id==='sea'&&b.size<400) t.empty=true; else t.im=await (s.id==='sea'?glow(b):createImageBitmap(b)); }
        s.ok++; s.fails=0; s.down=0; })
        .catch(()=>{ if(t.ac.signal.aborted&&!late){ s.tiles.delete(key); return; }   // moved away
          t.failed=performance.now(); t.tries++; s.fails++; if(s.fails>=3||s.down){ s.down=performance.now(); s.want=[]; setTimeout(redraw,61000); } })
        .finally(()=>{ clearTimeout(to); t.loading=false; s.busy--; tEvict(s); tilePump(s); status(); redraw(); }); } }
  function tEvict(s){ if(s.tiles.size<=TCAP) return; const a=[...s.tiles].filter(([k,t])=>!t.loading&&!s.keep.has(k)&&t.last<tFrame).sort((x,y)=>x[1].last-y[1].last);
    for(const [k,t] of a.slice(0,s.tiles.size-TCAP)){ if(t.im) t.im.close(); s.tiles.delete(k); } }
  function xy(lon,lat){ if(V.globe){ const v=unit(lon,lat); return [V.cx+V.k*(V.xx*v[0]+V.xy*v[1]+V.xz*v[2]),V.cy-V.k*(V.yx*v[0]+V.yy*v[1]+V.yz*v[2])]; }
    const o=lon+V.r0, f=V.k*RAD; return [V.cx+(o*V.c-lat*V.s)*f,V.cy-(o*V.s+lat*V.c)*f]; }
  function putTile(c,g,z,x,y,grow){   // draw tile z/x/y from picture g (itself or an ancestor), in pieces small enough to be flat
    const n=2**z, d=z-g.z, f=2**d, im=g.t.im, sw=im.width/f, ox=(x-g.x*f)*sw, oy=(y-g.y*f)*sw, m=2**Math.max(0,Math.min(3,11-z)), s=sw/m;
    let sh=0; if(!V.globe){ const mid=lonT(x+.5,n)+V.r0; sh=-360*Math.round(mid/360); }
    for(let i=0;i<m;i++) for(let j=0;j<m;j++){ const w=lonT(x+i/m,n)+sh, e=lonT(x+(i+1)/m,n)+sh, t=latT(y+j/m,n), b=latT(y+(j+1)/m,n);
      const p=xy(w,t), q=xy(e,t), r=xy(w,b), u=xy(e,b), ax=(q[0]-p[0]+u[0]-r[0])/2, ay=(q[1]-p[1]+u[1]-r[1])/2, bx=(r[0]-p[0]+u[0]-q[0])/2, by=(r[1]-p[1]+u[1]-q[1])/2, mx=(p[0]+q[0]+r[0]+u[0])/4, my=(p[1]+q[1]+r[1]+u[1])/4;
      c.save(); c.transform(ax/s,ay/s,bx/s,by/s,mx,my); const o=grow*s/Math.max(1,Math.hypot(ax,ay)); c.drawImage(im,ox+i*s,oy+j*s,s,s,-s/2-o,-s/2-o,s+2*o,s+2*o); c.restore(); } }
  function drawCharts(ctx){
    view(); const was=chartsOn, lat=Math.max(-80,Math.min(80,env.center()[1])), zr=V.web+Math.log2(Math.cos(lat*RAD));
    chartsOn=S.charts&&V.near&&zr>=8.7; for(const k in SRC){ SRC[k].used=false; SRC[k].want=[]; SRC[k].keep.clear(); }
    if(!chartsOn){ if(was){ cancel(); } status(); return; }
    tFrame++; const z=Math.max(9,Math.min(16,Math.round(zr+(V.DPR>1.4?.3:0)))), cover=[...env.cover(z,64).values()], mid=t=>Math.hypot((t.x0+t.x1-V.W)/2,(t.y0+t.y1-V.H)/2); cover.sort((a,b)=>mid(a)-mid(b));
    // NOAA pictures are 1024 px (few, large requests: its server is slow), so two zoom levels lower. Where there are any, sea marks and then charts go on a spare canvas first:
    // the charts hide the sea marks they repeat, and overlapping picture edges do not show through
    const N=SRC.noaa, O=SRC.sea, near=(a,b)=>mid(a)-mid(b), us=cover.some(t=>inUS(z,t.x,t.y))?[...env.cover(z-2,64).values()].filter(t=>inUS(z-2,t.x,t.y)).sort(near):[], pics=[];
    N.used=us.length>0; O.used=true; for(const t of us){ const g=get(N,z-2,t.x,t.y); if(g) pics.push([t,g]); }
    const marks=x=>{ for(const t of cover){ const g=get(O,z,t.x,t.y); if(g) putTile(x,g,z,t.x,t.y,0); } };
    if(!pics.length) marks(ctx);
    else { off=off||document.createElement('canvas'); const cw=ctx.canvas.width, ch=ctx.canvas.height; if(off.width!==cw||off.height!==ch){ off.width=cw; off.height=ch; }
      const c=off.getContext('2d'); c.setTransform(1,0,0,1,0,0); c.clearRect(0,0,cw,ch); c.setTransform(cw/V.W,0,0,ch/V.H,0,0); marks(c); for(const [t,g] of pics) putTile(c,g,z-2,t.x,t.y,.6);
      ctx.save(); ctx.globalAlpha=.86; ctx.drawImage(off,0,0,V.W,V.H); ctx.restore(); }
    // fetch once the view has settled for a moment; drop requests for tiles that have left the screen
    const vk=[V.k,V.cx,V.cy,V.r0,V.zz,V.s].map(v=>v.toFixed(3)).join(), now=performance.now(); if(vk!==lastView){ lastView=vk; lastMove=now; }
    clearTimeout(tTimer); const go=()=>{ const still=performance.now()-lastMove; for(const k in SRC){ const s=SRC[k]; if(still<s.settle) continue; for(const [key,t] of s.tiles) if(t.loading&&!s.keep.has(key)) t.ac.abort(); tilePump(s); } status(); };
    go(); if(now-lastMove<650) tTimer=setTimeout(()=>{ go(); tTimer=setTimeout(go,400); },250); status(); }
  function cancel(){ clearTimeout(tTimer); for(const k in SRC) for(const t of SRC[k].tiles.values()) if(t.loading) t.ac.abort(); }
  let lastTxt=''; function status(){ const N=SRC.noaa, O=SRC.sea; let s;
    if(!S.charts) s=''; else if(!chartsOn) s='Zoom in to a coast to see them.';
    else { const a=[]; a.push(O.down?'OpenSeaMap is not answering; trying again each minute.':O.busy||(O.want.length&&!O.ok)?'Seamarks: loading…':'Seamarks: OpenSeaMap.');
      if(N.used) a.push(N.down?'NOAA’s chart server is not answering; trying again each minute.':N.busy?'NOAA charts: loading…':'Charts: NOAA.'); s=a.join(' '); }
    if(s!==lastTxt){ lastTxt=s; env.status(s); } env.credits(); }

  return {drawMap,drawCoast,drawLines,drawCities,drawCharts,
    world:()=>G.world, prefetch:loadDetail, index:loadIndex,
    parts:()=>({detail:!!V&&detailed(),charts:chartsOn,noaa:chartsOn&&SRC.noaa.used}),
    busy:()=>G.busy>0||[...G.files.values()].some(f=>f.loading)||(chartsOn&&Object.values(SRC).some(s=>s.busy>0||(s.want.length>0&&!s.down))),
    dbg:{G,SRC,view:()=>V}}; };
})();
