// Geofence search for the viewer (index.html): draw shapes, list the ships with received positions inside them, filter, save, share.
// Loaded only when its panel is opened or a shared link is. Everything runs in the browser; no service is asked.
// (c) 2026 David Jarvis, MIT License.
// Shapes: corners in whole 1/10000 degrees [lon, lat], joined by great circles, inside = the smaller side. Positions come from the
// squares in data/g (scripts/build_fix_tiles.py) that the shape touches or, for a short time over a large area, from the
// time slices in data/s, whichever is less to load. The choice depends only on the shape and the times, so a shared link gives everyone the same list.
window.GEOFENCE=function(V){
"use strict";
const {S,GF,el,esc,CATS,catColor,VTYPES,VM,NM,SHIPS,CATI,START,T,LAT,LON,SOG,SLT,NS,T0}=V, FIXV='?v=202612281500', KEY='glass.geofences.v1', U=1e4, R=Math.PI/180;
const COL=['#ffe14d','#4dffd2','#ff7ad9','#ffa04d','#8dff4d','#6fb7ff','#ff6b6b','#c7a6ff'], MAXP=200, MAXS=50, FULL=360*U;
const COARSE=matchMedia('(pointer:coarse)').matches, T0M=Math.floor(T0/60);   // times inside this file: whole minutes since 1970, UTC
const FREE=()=>navigator.connection&&navigator.connection.saveData?500:V.isPhone()?2500:7000;   // kB a search may load without asking
const mod=(a,n)=>((a%n)+n)%n, iso=u=>new Date(u*60000).toISOString().slice(0,16), day=u=>new Date(u*60000).toUTCString().slice(5,16), hm=u=>iso(u).slice(11);
const M0=T0M, M1=T0M+Math.ceil(V.tEnd/60);

// ---------- geometry
function norm(p){ let lo=mod(Math.round(p[0])+180*U,FULL)-180*U, la=Math.max(-899000,Math.min(899000,Math.round(p[1]))); return [lo,la]; }
function clean(pts){ const o=[]; for(const p of pts){ const q=norm(p), l=o[o.length-1]; if(l&&l[0]===q[0]&&l[1]===q[1]) continue; if(l&&mod(q[0]-l[0],FULL)===FULL/2) q[0]=norm([q[0]+1,0])[0]; o.push(q); }
  const a=o[0], b=o[o.length-1]; if(o.length>1&&a[0]===b[0]&&a[1]===b[1]) o.pop(); else if(o.length>1&&mod(a[0]-b[0],FULL)===FULL/2) b[0]=norm([b[0]+1,0])[0]; return o; }
const vec=p=>{ const a=p[1]/U*R, o=p[0]/U*R; return [Math.cos(a)*Math.cos(o),Math.cos(a)*Math.sin(o),Math.sin(a)]; };
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]], dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
function meet(a,b,c,d){ const n=cross(a,b), m=cross(c,d), acb=-dot(n,c), bda=dot(n,d), cbd=-dot(m,b), dac=dot(m,a); return acb*bda>0&&acb*cbd>0&&acb*dac>0; }   // do the arcs AB and CD cross?
function tangled(pts,open){ const v=pts.map(vec), n=v.length, m=open?n-1:n; for(let i=0;i<m;i++) for(let j=i+2;j<m;j++){ if(!open&&i===0&&j===n-1) continue; if(meet(v[i],v[(i+1)%n],v[j],v[(j+1)%n])) return true; } return false; }
function geoOf(pts){ const r=pts.map(p=>[p[0]/U,p[1]/U]); r.push(r[0]); let g={type:'Polygon',coordinates:[r]}; if(d3.geoArea(g)>2*Math.PI) g={type:'Polygon',coordinates:[r.slice().reverse()]}; return g; }
function build(pts){   // the shape made ready for testing many points: every edge from its west end w, e wide
  const n=pts.length, E=[]; let turn=0;
  for(let i=0;i<n;i++){ let a=pts[i], b=pts[(i+1)%n], d=mod(b[0]-a[0]+FULL/2,FULL)-FULL/2; turn+=d; if(d<0){ [a,b]=[b,a]; d=-d; }
    const q={w:a[0],e:d,A:Math.tan(a[1]/U*R),B:Math.tan(b[1]/U*R),lo:Math.min(a[1],b[1]),hi:Math.max(a[1],b[1])};
    if(d){ q.s=Math.sin(d/U*R); q.top=null; let u=Math.atan2(q.B-q.A*Math.cos(d/U*R),q.A*q.s)/R*U; for(const x of [u,u+FULL/2,u-FULL/2]) if(x>0&&x<d){ q.top=x; const l=latAt(q,x); q.lo=Math.min(q.lo,l); q.hi=Math.max(q.hi,l); } }
    E.push(q); }
  const geo=geoOf(pts), pole=Math.abs(turn)>FULL/2&&d3.geoContains(geo,[0,89.99999]);
  return {E,geo,pole}; }
function latAt(q,u){ return Math.atan((q.A*Math.sin((q.e-u)/U*R)+q.B*Math.sin(u/U*R))/q.s)/R*U; }   // latitude of the great circle, u east of its west end
function inside(G,la,lo){ let c=G.pole; for(const q of G.E){ const u=mod(lo-q.w,FULL); if(u>=q.e) continue; if(la<q.lo) c=!c; else if(la<=q.hi&&la<latAt(q,u)) c=!c; } return c; }   // crossings on the way to the north pole
function edgeInBox(G,b){   // does the outline touch the box [south, west, north, east]?
  for(const q of G.E){ if(q.hi<b[0]||q.lo>b[2]) continue;
    for(const k of [-FULL,0,FULL]){ const x0=Math.max(0,b[1]+k-q.w), x1=Math.min(q.e,b[3]+k-q.w); if(x0>x1) continue; if(!q.e) return true;
      let l=latAt(q,x0), h=latAt(q,x1); if(l>h) [l,h]=[h,l]; if(q.top!==null&&q.top>x0&&q.top<x1){ const t=latAt(q,q.top); l=Math.min(l,t); h=Math.max(h,t); }
      if(h>=b[0]&&l<=b[2]) return true; } }
  return false; }

// ---------- which positions are inside
let IDX=null;
const index=()=>IDX||(IDX=V.getBuf('data/g/index.bin.gz'+FIXV).then(V.cols).catch(e=>{ IDX=null; throw e; }));
async function plan(sh){ const I=await index(), G=sh.G, L=[]; let kb=0;
  for(let k=0;k<I.n.length;k++){ const b=[I.s[k]*100,I.w[k]*100,I.N[k]*100,I.e[k]*100], cut=edgeInBox(G,b); if(cut||inside(G,(b[0]+b[2])/2,mod((b[1]+b[3])/2+180*U,FULL)-180*U)){ L.push([k,!cut]); kb+=I.kb[k]; } }
  if(sh.f.t){ const a=(sh.f.t[0]-T0M)*60, z=(sh.f.t[1]-T0M+1)*60, D=[]; let sk=0; for(let k=0;k+1<SLT.length;k++) if(SLT[k]<z&&SLT[k+1]>=a){ D.push(k); sk+=I.skb[k]; }
    if(sk<kb) return {kind:'s',L:D,kb:sk,key:'s'+D.join()}; }
  return {kind:'g',L,kb,key:'g'}; }
// one number per position inside: its number in the data set, minute and speed, so that sorting them puts them in ship and time order
const P29=2**29, packed=(j,t,v)=>j*P29+t*1024+v;
class Bag{ constructor(){ this.a=new Float64Array(4096); this.n=0; } add(x){ if(this.n===this.a.length){ const b=new Float64Array(2*this.n); b.set(this.a); this.a=b; } this.a[this.n++]=x; } }
function addTile(c,G,full,out){ const n=c.len.length; let j0=0, la0=0, lo0=0, o=0, d=0;
  for(let r=0;r<n;r++){ j0+=c.j0[r]; la0+=c.la0[r]; lo0+=c.lo0[r]; let j=j0, t=c.t0[r], la=la0, lo=lo0;
    for(let m=c.len[r], x=0;x<m;x++,o++){ if(x){ j+=c.dj[d]; t+=c.dt[d]; la+=c.dla[d]; lo+=c.dlo[d]; d++; } if(full||inside(G,la,lo)) out.add(packed(j,t,c.sog[o])); } } }
async function collect(sh,p,alive){ const out=new Bag(); let done=0, next=0;
  await V.trackList();
  const one=async()=>{ while(next<p.L.length&&alive()){ const q=p.L[next++];
    if(p.kind==='g'){ const c=V.cols(await V.getBuf(`data/g/${String(q[0]).padStart(3,'0')}.bin.gz${FIXV}`)); if(!alive()) return; addTile(c,sh.G,q[1],out); }
    else { if(!await V.part('s',q)) throw new Error('slice '+q); if(!alive()) return; const s=V.partOf('s',q); for(let m=0;m<s.ids.length;m++) for(let j=s.at[m],e=j+s.len[m];j<e;j++) if(inside(sh.G,Math.round(LAT[j]*U),Math.round(LON[j]*U))) out.add(packed(j,Math.floor(T[j]/60),SOG[j])); }
    done++; sh.note=`Loading ${done} of ${p.L.length}…`; showState(sh); } };
  await Promise.all([one(),one(),one(),one()]);
  return out.a.slice(0,out.n).sort(); }

// ---------- filters. Types: 'G' government, 'c<group>' a whole vessel type, 's<code>' one detailed AIS type (its first code)
const GOV=[35,51,55], SUB=new Map(), OFF=new Map(); CATS.forEach((c,k)=>{ if((VTYPES[c]||[]).length>1) for(const [codes,lab] of VTYPES[c]) SUB.set('s'+codes[0],{c:k,codes,lab}); });
const BARE='s254'; SUB.set(BARE,{c:CATS.indexOf('Special/Service'),codes:[254],lab:'Special/Service, no detail'});   // 254: typed by the original software only, so whether it is a government ship is not known
const blank=()=>({y:[],l:[],t:null,q:'',v:null,n:1,h:0});
let FLG=null;
function flagKeys(){ if(FLG||!VM.d) return FLG; FLG={by:new Map(),key:[]}; VM.flags.forEach((f,k)=>{ const id=k===VM.none?'none':k===VM.unalloc?'una':String(Math.min(...f.mids)); FLG.key[k]=id; FLG.by.set(id,k); }); return FLG; }
const typeOK=(f,i)=>{ if(!f.y.length) return true; const c=CATI[i]; let code=-1; for(const y of f.y){ if(y[0]==='c'){ if(+y.slice(1)===c) return true; continue; } if(code<0) code=V.codeOf(+SHIPS[i][0]); if(y==='G'){ if(GOV.includes(code)) return true; } else { const s=SUB.get(y); if(s&&s.c===c&&s.codes.includes(code)) return true; } } return false; };
function filter(sh){ const f=sh.f, a=sh.raw, out=[], n=a.length, K=flagKeys(), flags=f.l.length?new Set(f.l.map(x=>K.by.get(x))):null, q=f.q.trim().toUpperCase();
  let i=0, x=0;
  while(x<n){ const j0=Math.floor(a[x]/P29); { let lo=i, hi=NS-1; while(lo<hi){ const m=(lo+hi+1)>>1; if(START[m]<=j0) lo=m; else hi=m-1; } i=lo; }
    const end=START[i+1]*P29; let y=x; { let lo=x+1, hi=n; while(lo<hi){ const m=(lo+hi)>>1; if(a[m]<end) lo=m+1; else hi=m; } y=lo; }
    const s=SHIPS[i], okShip=typeOK(f,i)&&(!flags||flags.has(V.flagOf(i)))&&(!q||(s[1]||'').toUpperCase().includes(q)||String(s[0]).includes(q)||(s[5]||'').includes(q)||(s[4]||'').toUpperCase().includes(q));
    if(okShip){ const st=[]; let cur=null, pj=-9, pt=0, cnt=0;   // a stay ends when the ship is heard outside, or not at all for a week
      for(let k=x;k<y;k++){ const j=Math.floor(a[k]/P29), r=a[k]-j*P29, t=T0M+Math.floor(r/1024), v=r%1024; if(j!==pj+1||t-pt>10080) cur=null; pj=j; pt=t;
        if(f.t&&(t<f.t[0]||t>f.t[1])) continue; if(f.v&&(v===1023||v<f.v[0]*10-.01||v>f.v[1]*10+.01)) continue;
        cnt++; if(cur){ cur[1]=t; cur[3]++; } else st.push(cur=[t,t,j,1]); }
      const long=st.reduce((m,z)=>Math.max(m,z[1]-z[0]),0); if(cnt&&cnt>=f.n&&long>=f.h*60) out.push({i,n:cnt,st,long}); }
    x=y; i=Math.min(i+1,NS-1); }
  return out; }

// ---------- shapes: saved on this computer, or come with a link
let shapes=[], cur=null, canSave=true, linkN=0;
function make(o){ return Object.assign({id:Math.random().toString(36).slice(2,9),label:'',col:COL[0],on:true,f:blank(),link:false,raw:null,res:null,run:0,state:'',note:''},o,{G:build(o.pts)}); }
function newCol(){ return COL.map((c,k)=>[shapes.filter(s=>s.col===c).length,k]).sort((a,b)=>a[0]-b[0]||a[1]-b[1])[0][1]; }
function newLabel(){ let k=1; while(shapes.some(s=>s.label==='Shape '+k)) k++; return 'Shape '+k; }
const num=(x,a,b)=>typeof x==='number'&&isFinite(x)&&x>=a&&x<=b;
function check(o){   // a shape read from a link or from storage: anything odd in it is dropped, and a broken shape is refused
  if(!o||!Array.isArray(o.p)||o.p.length<6||o.p.length>2*MAXP||o.p.length%2||!o.p.every(x=>num(x,-FULL,FULL)&&Number.isInteger(x))) return null;
  const pts=[]; let x=0, y=0; for(let k=0;k<o.p.length;k+=2){ x+=o.p[k]; y+=o.p[k+1]; if(Math.abs(y)>90*U||Math.abs(x)>4*FULL) return null; pts.push([x,y]); }
  const c=clean(pts); if(c.length<3||tangled(c)) return null;
  const f=blank(), i=o.f&&typeof o.f==='object'?o.f:{}, text=(s,n)=>String(typeof s==='string'?s:'').replace(/[\u0000-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2066-\u2069]/g,' ').slice(0,n);
  if(Array.isArray(i.y)) f.y=[...new Set(i.y.filter(t=>t==='G'||SUB.has(t)||(/^c\d\d?$/.test(t)&&+t.slice(1)<CATS.length)))];
  if(Array.isArray(i.l)) f.l=[...new Set(i.l.filter(t=>typeof t==='string'&&/^(\d{3}|none|una)$/.test(t)))].slice(0,400);
  if(Array.isArray(i.t)&&num(i.t[0],M0-1e6,M1+1e6)&&num(i.t[1],i.t[0],M1+1e6)) f.t=[Math.floor(i.t[0]),Math.floor(i.t[1])];
  if(Array.isArray(i.v)&&num(i.v[0],0,103)&&num(i.v[1],i.v[0],103)) f.v=[i.v[0],i.v[1]];
  if(num(i.n,1,1e5)) f.n=Math.floor(i.n); if(num(i.h,0,1e4)) f.h=i.h; f.q=text(i.q,40);
  return {pts:c,label:text(o.n,60).trim()||'Shape',col:COL[num(o.c,0,COL.length-1)?Math.floor(o.c):0],f,on:o.on!==0}; }
function pack1(s){ const p=[]; let x=0, y=0; for(const q of s.pts){ p.push(q[0]-x,q[1]-y); x=q[0]; y=q[1]; }
  const f={}, g=s.f; if(g.y.length) f.y=g.y; if(g.l.length) f.l=g.l; if(g.t) f.t=g.t; if(g.q.trim()) f.q=g.q.trim(); if(g.v) f.v=g.v; if(g.n>1) f.n=g.n; if(g.h) f.h=g.h;
  return {n:s.label,c:COL.indexOf(s.col),p,f}; }
let saveT=0; function save(){ clearTimeout(saveT); saveT=setTimeout(saveNow,250); }
function saveNow(){ clearTimeout(saveT); saveT=0; try{ const m=shapes.filter(s=>!s.link); if(m.length) localStorage.setItem(KEY,JSON.stringify({v:1,s:m.map(s=>Object.assign(pack1(s),{id:s.id,on:s.on?1:0}))})); else localStorage.removeItem(KEY); canSave=true; }catch(e){ canSave=false; } GF.count(); }
function readSaved(){ try{ const d=JSON.parse(localStorage.getItem(KEY)||'null'); return d&&Array.isArray(d.s)?d.s.slice(0,MAXS).map(o=>{ const c=check(o); return c&&make(Object.assign(c,typeof o.id==='string'?{id:o.id.slice(0,12)}:{})); }).filter(Boolean):[]; }catch(e){ canSave=e instanceof SyntaxError; return []; } }
window.addEventListener('pagehide',()=>{ if(saveT) saveNow(); });
window.addEventListener('storage',e=>{ if(e.key!==KEY||saveT||draw) return; const keep=new Map(shapes.map(s=>[s.id,s])), now=readSaved().map(s=>{ const o=keep.get(s.id); return o&&!o.link&&JSON.stringify(pack1(o))===JSON.stringify(pack1(s))?o:s; });   // changed in another tab
  shapes=now.concat(shapes.filter(s=>s.link)); if(!shapes.includes(cur)) cur=null; render(); runAll(); });

// ---------- links: everything after the # stays in the browser; it is never sent to the web server
const b64=u=>{ let s=''; for(const x of u) s+=String.fromCharCode(x); return btoa(s).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,''); };
async function linkOf(list){ const tx=new TextEncoder().encode(JSON.stringify({v:1,g:GF.gray?1:0,s:list.map(pack1)}));
  const z=new Uint8Array(await new Response(new Blob([tx]).stream().pipeThrough(new CompressionStream('deflate'))).arrayBuffer()); return location.origin+location.pathname+'#g='+b64(z); }
async function readLink(h){ const m=/^#g=([\w-]{8,60000})$/.exec(h); if(!m) return null;
  const bin=atob(m[1].replace(/-/g,'+').replace(/_/g,'/')), u=Uint8Array.from(bin,c=>c.charCodeAt(0)), rd=new Blob([u]).stream().pipeThrough(new DecompressionStream('deflate')).getReader(), parts=[]; let n=0;
  for(;;){ const {done,value}=await rd.read(); if(done) break; n+=value.length; if(n>400000){ rd.cancel(); throw new Error('link too large'); } parts.push(value); }
  const d=JSON.parse(await new Blob(parts).text()); if(!d||d.v!==1||!Array.isArray(d.s)) return null;
  const s=d.s.slice(0,MAXS).map(check).filter(Boolean); return s.length?{gray:d.g!==0,s,lost:d.s.length-s.length}:null; }
async function openLink(h){ let d=null; try{ d=await readLink(h); }catch(e){ console.warn('shared link:',e); }
  if(!d){ V.toast('This shared link is damaged or incomplete, so its shapes could not be read.'); return; }
  cancelDraw(); for(const s of shapes) if(!s.link) s.on=false; shapes=shapes.filter(s=>!s.link); gray(d.gray);
  const L=d.s.map(o=>make(Object.assign(o,{link:true,on:true}))); shapes=L.concat(shapes); linkN=L.length; cur=L[0]; V.startShips(); render(); zoomTo(L); if(d.lost) V.toast(d.lost+' of the shapes in this link could not be read.');
  bar(); await Promise.all(L.map(s=>run(s))); bar();
  let t=Infinity; for(const s of L) if(s.f.t) t=Math.min(t,(s.f.t[0]-T0M)*60); if(t===Infinity) for(const s of L) for(const r of s.res||[]) t=Math.min(t,T[r.st[0][2]]||(r.st[0][0]-T0M)*60+59);
  if(t<Infinity&&!S.playing&&!moved){ S.t=Math.max(0,Math.min(V.tEnd,t)); V.requestDraw(); } }
let moved=false; el('timeline').addEventListener('pointerdown',()=>{ moved=true; }); 
function keepLink(yes){ if(yes) for(const s of shapes) s.link=false; else { shapes=shapes.filter(s=>!s.link); if(!shapes.includes(cur)) cur=null; }
  linkN=0; if(/^#g=/.test(location.hash)) history.replaceState(null,'',location.pathname+location.search); saveNow(); render(); marks(); bar(); if(yes) V.toast(canSave?'Saved in this browser.':'This browser does not allow saving.'); }

// ---------- running a search
async function run(sh,force){ const id=++sh.run, alive=()=>sh.run===id&&shapes.includes(sh); sh.res=null; sh.state='busy'; sh.note='Searching…'; showState(sh);
  try{ const p=await plan(sh); if(!alive()) return;
    if(!sh.raw||sh.rawKey!==p.key){ if(p.kb>FREE()&&!force&&!sh.okd){ sh.state='ask'; sh.kb=p.kb; sh.raw=null; showState(sh); marks(); return; }
      if(force) sh.okd=true; const a=await collect(sh,p,alive); if(!alive()) return; sh.raw=a; sh.rawKey=p.key; }
    const [nm]=await Promise.all([V.needNames(),meta()]); if(!alive()) return; if(!nm||!VM.d) throw new Error('ship list or type list missing');
    sh.res=filter(sh); sh.state='ok'; }
  catch(e){ if(!alive()) return; console.warn('geofence search:',e); sh.state='bad'; }
  showState(sh); marks(); if(sh===cur) results(); }
async function meta(){ while(VM.loading) await new Promise(r=>setTimeout(r,50)); if(!VM.d) await V.vmLoad(); }
const runAll=()=>{ for(const s of shapes) if(s.on&&!s.res&&s.state!=='busy'&&s.state!=='ask') run(s); marks(); };
let ruT=0; const again=sh=>{ clearTimeout(ruT); ruT=setTimeout(()=>run(sh),200); save(); };
function marks(){   // the ships to ring, in the color of the first shape shown that lists them
  let any=false; const h=new Uint8Array(NS), on=shapes.filter(s=>s.on); GF.col=COL; for(const s of on.reverse()) if(s.res){ any=true; const c=COL.indexOf(s.col)+1; for(const r of s.res) h[r.i]=c; }
  GF.hit=any?h:null; GF.busy=on.some(s=>!s.res); V.requestDraw(); }
function gray(v){ GF.gray=v; const b=el('gfGrey'); if(b) b.checked=v; V.requestDraw(); }

// ---------- drawing on the globe
let draw=null, grab=-1, mouse=null;
const scr=p=>V.visible(p[0]/U,p[1]/U)?V.projection()([p[0]/U,p[1]/U]):null;
function at(x,y){ const g=V.projection().invert([x,y]); if(!g||!isFinite(g[0])||!isFinite(g[1])||Math.abs(g[1])>90||!V.visible(g[0],g[1])) return null; const q=V.projection()(g); return q&&Math.hypot(q[0]-x,q[1]-y)<1.5?norm([g[0]*U,g[1]*U]):null; }
function hitPt(x,y){ let b=-1, bd=COARSE?24:11; draw.pts.forEach((p,k)=>{ const q=scr(p); if(!q) return; const d=Math.hypot(q[0]-x,q[1]-y); if(d<bd){ bd=d; b=k; } }); return b; }
function startDraw(sh){ if(!sh&&shapes.length>=MAXS){ V.toast(`At most ${MAXS} shapes. Delete one first.`); return; }
  draw={pts:sh?sh.pts.map(p=>p.slice()):[],sh,closed:!!sh}; grab=-1; mouse=null; GF.on=true; el('stage').classList.add('gfDraw'); if(V.isPhone()) V.setMenu(false); if(S.playing) V.setPlaying(false); if(sh) zoomTo([sh]); if(S.spin) el('spin').click(); if(S.follow) el('follow').click(); bar(); V.requestDraw(); }
function cancelDraw(){ if(!draw) return; draw=null; GF.on=false; el('stage').classList.remove('gfDraw'); bar(); V.requestDraw(); }
function finish(){ const p=clean(draw.pts); if(p.length<3) return say('A shape needs at least three corners.'); if(tangled(p)) return say('The outline crosses itself. Drag a corner, or undo.');
  let sh=draw.sh; if(sh){ sh.pts=p; sh.G=build(p); sh.raw=null; sh.okd=false; } else { sh=make({pts:p,label:newLabel(),col:COL[newCol()]}); shapes.unshift(sh); } cur=sh; sh.on=true; draw=null; GF.on=false; GF.done=performance.now(); el('stage').classList.remove('gfDraw');
  V.startShips(); saveNow(); render(); run(sh); if(V.isPhone()){ V.openPanel(); } else { V.openPanel(); const b=el('gfName'); if(b) b.select(); } bar(); }
let sayT=0; function say(t){ const n=el('gfMsg'); if(n){ n.textContent=t; clearTimeout(sayT); sayT=setTimeout(()=>bar(),4000); } }
GF.down=e=>{ if(grab>=0) return true; const k=hitPt(e.offsetX,e.offsetY); if(k<0||e.button>0) return false; grab=k; draw.moved=false; draw.from=[e.offsetX,e.offsetY]; draw.pid=e.pointerId; el('stage').setPointerCapture(e.pointerId); return true; };
GF.move=e=>{ mouse=e.pointerType==='mouse'?[e.offsetX,e.offsetY]:null; if(grab<0||e.pointerId!==draw.pid) { if(!e.buttons) V.requestDraw(); return !e.buttons; }
  if(!draw.moved&&Math.hypot(e.offsetX-draw.from[0],e.offsetY-draw.from[1])<(e.pointerType==='mouse'?8:14)) return true; draw.moved=true; const p=at(e.offsetX,e.offsetY); if(p) draw.pts[grab]=p; V.requestDraw(); return true; };
GF.up=e=>{ if(grab<0||e.pointerId!==draw.pid) return false; const k=grab; grab=-1; if(!draw.moved&&k===0&&draw.pts.length>2&&!draw.closed) finish(); else bar(); V.requestDraw(); return true; };
GF.dbl=()=>{ if(draw&&!draw.closed&&draw.pts.length>2) finish(); };
GF.tap=(x,y)=>{ if(draw.closed) return say('Drag a corner to move it, then press Finish shape.'); const p=at(x,y); if(!p) return say(S.proj==='globe'?`That is off the globe. ${TAP} on the globe itself.`:`That is off the map. ${TAP} on the map itself.`); if(draw.pts.length>=MAXP) return say(`At most ${MAXP} corners.`); const n=draw.pts.concat([p]); if(n.length>3&&tangled(n,true)) return say('That line would cross the outline.'); draw.pts=n; bar(); V.requestDraw(); };
document.addEventListener('keydown',e=>{ if(!draw||e.ctrlKey||e.altKey||e.metaKey||['SELECT','INPUT','TEXTAREA'].includes(e.target.tagName)) return; const b=e.target.closest&&e.target.closest('button,a,[role=button]');
  if(e.key==='Escape') cancelDraw(); else if(e.key==='Enter'&&!b) finish(); else if(e.key==='Backspace'&&!draw.closed){ draw.pts.pop(); bar(); V.requestDraw(); } else return; e.preventDefault(); e.stopPropagation(); },true);
GF.draw=x=>{ const path=V.path();
  for(const s of shapes){ if(!s.on||(draw&&draw.sh===s)) continue; x.beginPath(); path(s.G.geo); x.fillStyle=s.col+'1c'; x.fill(); x.strokeStyle='rgba(5,12,24,.7)'; x.lineWidth=s===cur?4.4:3.4; x.stroke(); x.strokeStyle=s.col; x.lineWidth=s===cur?2.4:1.5; x.stroke(); }
  x.font='600 12px system-ui,sans-serif'; x.textAlign='center'; x.lineWidth=3; for(const s of shapes){ if(!s.on||(draw&&draw.sh===s)) continue; let b=null; for(const p of s.pts){ const q=scr(p); if(q&&(!b||q[1]<b[1])) b=q; } if(b){ x.strokeStyle='rgba(5,12,24,.85)'; x.strokeText(s.label,b[0],b[1]-7); x.fillStyle=s.col; x.fillText(s.label,b[0],b[1]-7); } } x.textAlign='start';
  if(!draw) return; const c=draw.sh?draw.sh.col:COL[newCol()], P=draw.pts.map(p=>[p[0]/U,p[1]/U]), m=mouse&&!draw.closed&&grab<0?at(...mouse):null;
  if(P.length>2){ x.beginPath(); path(geoOf(draw.pts)); x.fillStyle=c+'22'; x.fill(); }
  const line=(L,dash)=>{ x.setLineDash(dash); x.beginPath(); path({type:'LineString',coordinates:L}); x.strokeStyle='rgba(5,12,24,.7)'; x.lineWidth=4; x.stroke(); x.strokeStyle=c; x.lineWidth=2; x.stroke(); x.setLineDash([]); };
  if(P.length>1) line(P,[]); if(P.length>2) line([P[P.length-1],P[0]],draw.closed?[]:[4,4]); if(m&&P.length) line([P[P.length-1],[m[0]/U,m[1]/U]],[2,4]);
  draw.pts.forEach((p,k)=>{ const q=scr(p); if(!q) return; x.beginPath(); x.arc(q[0],q[1],COARSE?8:5.5,0,7); x.fillStyle=k===0&&!draw.closed?c:'#0b1424'; x.fill(); x.lineWidth=2; x.strokeStyle=k===0&&!draw.closed?'#fff':c; x.stroke(); }); };
function zoomTo(L){ const pts=L.flatMap(s=>s.pts.map(p=>[p[0]/U,p[1]/U])), v=[0,0,0]; for(const s of L) for(const p of s.pts) vec(p).forEach((q,k)=>{ v[k]+=q; }); const la=Math.atan2(v[2],Math.hypot(v[0],v[1]))/R, lo=Math.atan2(v[1],v[0])/R; let r=0; for(const p of pts) r=Math.max(r,d3.geoDistance([lo,la],p)/R); r=Math.max(.05,r*1.2);
  V.flyTo(lo,la,S.proj==='globe'?Math.min(2000,.92/Math.sin(Math.min(r,89)*R)):Math.min(2000,.85*Math.min(V.W(),V.H())*360/(2*r*V.W())),null); }

// ---------- the strip over the globe: while drawing, and on a phone the way back to the list
const strip=document.createElement('div'); strip.id='gfBar'; strip.setAttribute('role','group'); strip.setAttribute('aria-label','Geofence drawing'); el('stage').appendChild(strip);
for(const ev of ['pointerdown','pointerup','pointermove','wheel','dblclick']) strip.addEventListener(ev,e=>e.stopPropagation());
let picked=false;
const TAP=COARSE?'Tap':'Click';
function bar(){ let h='';
  if(draw){ const n=draw.pts.length; h=`<span id="gfMsg" role="status">${draw.closed?'Drag any corner to move it, then press Finish shape.':n<1?`<b>${TAP} the ${S.proj==='globe'?'globe':'map'} to place the first corner of your shape.</b>`:n<3?`<b>${n} corner${n>1?'s':''} placed. ${TAP} where the next one goes.</b>`:`<b>${n} corners placed.</b> ${TAP} to add more, or press Finish shape to close it.`}<br><span class="s">To move the ${S.proj==='globe'?'globe':'map'}, ${COARSE?'drag with your finger':'hold the mouse button down and drag'}.</span></span><button data-b="ok" class="primary"${n<3?' disabled':''}>Finish shape</button>${draw.closed?'':`<button data-b="undo"${n?'':' disabled'}>Undo</button>`}<button data-b="no">Cancel</button>`; }
  else if(V.isPhone()&&(linkN||picked)){ const L=shapes.filter(s=>linkN?s.link:s===cur), ask=L.filter(s=>s.state==='ask'), busy=L.some(s=>s.state==='busy'), n=new Set(L.flatMap(s=>(s.res||[]).map(r=>r.i))).size;
    if(L.length) h=ask.length?`<span>${L.length>1?L.length+' shared shapes':esc(L[0].label)}</span><button data-b="go" class="primary">Search (${mb(ask.reduce((a,s)=>a+s.kb,0))})</button><button data-b="list">Details</button>`:`<span>${L.length>1?L.length+' shapes':esc(L[0].label)}: ${busy?'searching…':n.toLocaleString()+' ship'+(n===1?'':'s')}</span><button data-b="list" class="primary">List</button><button data-b="x" aria-label="Hide this strip">✕</button>`; }
  strip.innerHTML=h; strip.classList.toggle('open',!!h); strip.classList.toggle('top',!draw); }
strip.onclick=e=>{ const b=e.target.dataset.b; if(b==='ok') finish(); else if(b==='no') cancelDraw(); else if(b==='undo'){ draw.pts.pop(); bar(); V.requestDraw(); } else if(b==='x'){ picked=false; linkN=0; bar(); }
  else if(b==='go'){ Promise.all(shapes.filter(s=>s.state==='ask'&&s.on).map(s=>run(s,true))).then(bar); bar(); } else if(b==='list'){ V.openPanel(); } };

// ---------- the panel
const mb=kb=>kb<950?Math.max(1,Math.round(kb/100))*100+' kB':(kb/1000).toFixed(kb<9500?1:0)+' MB', plural=(n,w)=>`${n.toLocaleString()} ${w}${n===1?'':'s'}`;
{ const st=document.createElement('style'); st.textContent=`#gfBody a{color:var(--accent);cursor:pointer} #gfBody .m{color:var(--muted);font-size:10.5px;line-height:1.35} #gfBody .bt{display:flex;flex-wrap:wrap;gap:4px} #gfBody button,#gfBar button{font:inherit;font-size:12px;padding:3px 8px}
 #gfBody input[type=text],#gfBody input[type=search],#gfBody input[type=number],#gfBody input[type=datetime-local],#gfBody textarea,#gfBody select{background:#0d1526;color:var(--text);border:1px solid var(--line);border-radius:5px;font:inherit;padding:3px 4px;min-width:0;width:100%;box-sizing:border-box;color-scheme:dark}
 #gfBody input[type=number]{width:4.6em} #gfBody label{display:flex;align-items:center;gap:5px}
 .gfS{display:flex;align-items:center;gap:6px;padding:2px 4px;border-radius:4px} .gfS.on{background:#1c2a45} .gfS .nm{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap} .gfS .sw{width:10px;height:10px;border-radius:3px;flex:none}
 #gfEd{display:flex;flex-direction:column;gap:5px;border-top:1px solid var(--line);padding-top:6px} #gfEd details{border:1px solid var(--line);border-radius:5px;padding:3px 6px} #gfEd summary{cursor:pointer} #gfEd summary b{font-weight:600} #gfEd details>div{margin-top:4px;display:flex;flex-direction:column;gap:3px}
 #gfEd .bx{max-height:150px;overflow-y:auto;display:flex;flex-direction:column;gap:1px} #gfEd .sub{margin-left:20px} #gfEd .bx .sw{width:8px;height:8px;border-radius:50%;flex:none}
 #gfState{color:#9fe0ff} #gfList{display:flex;flex-direction:column;gap:1px;border:1px solid var(--line);border-radius:5px;padding:2px;max-height:46vh;overflow-y:auto;min-height:60px} #gfList:empty{display:none} #gfList .wr{padding:3px 5px;border-radius:4px;line-height:1.3} #gfList .wr:hover,#gfList .wr.on{background:#1c2a45} #gfList .wr>div{cursor:pointer}
 #gfLink{border:1px solid var(--accent);border-radius:5px;padding:5px 6px;display:flex;flex-direction:column;gap:4px} #gfUrl{display:flex;flex-direction:column;gap:3px}
 #gfBar{display:none;position:absolute;left:50%;top:10px;transform:translateX(-50%);z-index:6;background:rgba(18,27,46,.95);border:1px solid var(--accent);border-radius:8px;padding:6px 8px;gap:6px;align-items:center;font-size:12.5px;max-width:calc(100% - 20px);box-sizing:border-box} #gfBar.open{display:flex} #gfBar span{min-width:0} #gfBar .s{color:var(--muted);font-size:11.5px} #gfBar button{flex:none}
 #stage.gfDraw{cursor:crosshair!important} #stage.gfDraw #tip{display:none!important} html.phone #gfBar{top:auto;bottom:calc(var(--atb,0px) + 8px);width:max-content} #gfBody [hidden]{display:none!important} html.phone #gfBar.top{top:8px;bottom:auto;left:8px;transform:none;max-width:calc(100% - 130px);flex-wrap:wrap} html.phone #gfBar button,html.phone #gfBody button{font-size:13px;padding:7px 10px} html.phone .gfS{padding:6px 4px} html.phone #gfEd .bx label{padding:3px 0} html.phone #gfEd .bx{max-height:38vh}
 html.phone #gfBody input,html.phone #gfBody select,html.phone #gfBody textarea{font-size:16px}`; document.head.appendChild(st); }
el('gfBody').innerHTML=`<div class="m">Draw a shape and see which ships reported a position inside it.</div>
 <div class="bt"><button id="gfNew" class="primary">Draw a shape</button><button id="gfType" title="Type or paste the corners instead of drawing them">Type corners</button><button id="gfAll" title="One link with every checked shape, its filters and its times">Share all shown</button></div>
 <div id="gfTypeBox" hidden><textarea id="gfCo" rows="4" placeholder="One corner per line: latitude, longitude&#10;29.5, -95.2" aria-label="Corners, one per line: latitude, longitude"></textarea><div class="bt" style="margin-top:4px"><button id="gfCoOk">Make the shape</button></div><div class="m" id="gfCoMsg" role="status"></div></div>
 <div id="gfUrl" hidden></div><div id="gfLink" hidden></div><div id="gfShapes"></div><div id="gfEd" hidden></div>
 <label title="Ships that are in none of the checked shapes' lists turn gray"><input type="checkbox" id="gfGrey"> Gray out all other ships</label>
 <div class="m" id="gfNote"></div>`;
el('gfNew').onclick=()=>draw?cancelDraw():startDraw(null);
el('gfGrey').onchange=e=>gray(e.target.checked);
el('gfType').onclick=()=>{ const b=el('gfTypeBox'); b.hidden=!b.hidden; if(!b.hidden) el('gfCo').focus(); };
el('gfCoOk').onclick=()=>{ const msg=t=>{ el('gfCoMsg').textContent=t; }, rows=el('gfCo').value.split(/[\n;]+/).map(s=>s.trim()).filter(Boolean), pts=[];
  for(const r of rows){ const m=/^(-?\d+(?:\.\d+)?)\s*°?\s*([NS])?[\s,]+(-?\d+(?:\.\d+)?)\s*°?\s*([EW])?$/i.exec(r); if(!m) return msg(`Not understood: “${r.slice(0,40)}”`); const la=+m[1]*(/s/i.test(m[2]||'')?-1:1), lo=+m[3]*(/w/i.test(m[4]||'')?-1:1); if(Math.abs(la)>90||Math.abs(lo)>180) return msg(`Out of range: “${r.slice(0,40)}”`); pts.push([lo*U,la*U]); }
  const p=clean(pts); if(p.length<3) return msg('A shape needs at least three corners.'); if(p.length>MAXP) return msg(`At most ${MAXP} corners.`); if(tangled(p)) return msg('The outline crosses itself: check the order of the corners.'); if(shapes.length>=MAXS) return msg(`At most ${MAXS} shapes.`);
  msg(''); el('gfCo').value=''; el('gfTypeBox').hidden=true; const sh=make({pts:p,label:newLabel(),col:COL[newCol()]}); shapes.unshift(sh); cur=sh; V.startShips(); saveNow(); render(); zoomTo([sh]); run(sh); };
async function share(list){ if(!list.length) return; const u=await linkOf(list), n=list.length, box=el('gfUrl'); box.hidden=false; box.innerHTML=`<div>Link to ${n>1?n+' shapes':'“'+esc(list[0].label)+'”'}, with filters and times:</div><input type="text" readonly aria-label="Link to share"><div class="m" id="gfCp" role="status"></div><div class="bt"><button data-u="copy">Copy</button>${COARSE&&navigator.share?'<button data-u="send">Send…</button>':''}<button data-u="x">Close</button></div><div class="m">The link itself holds the shapes. Nothing is uploaded; whoever has it can read them.</div>`;
  const i=box.querySelector('input'), say=t=>{ el('gfCp').textContent=t; }; i.value=u; const copy=async()=>{ try{ await navigator.clipboard.writeText(u); say('Copied.'); }catch(e){ i.focus(); i.select(); let ok=false; try{ ok=document.execCommand('copy'); }catch(_){} say(ok?'Copied.':'Select the link and copy it.'); } };
  box.onclick=e=>{ const b=e.target.dataset.u; if(b==='copy') copy(); else if(b==='x') box.hidden=true; else if(b==='send') navigator.share({title:'Ships in '+(n>1?n+' shapes':list[0].label),url:u}).catch(()=>{}); }; copy(); box.scrollIntoView({block:'nearest'}); }
el('gfAll').onclick=()=>share(shapes.filter(s=>s.on));
function render(){ const link=shapes.filter(s=>s.link).length, b=el('gfLink'); b.hidden=!link;
  if(link) b.innerHTML=`<div><b>${plural(link,'shape')} from a shared link.</b> Not saved yet.</div><div class="bt"><button data-l="1" class="primary">Save here</button><button data-l="0">Discard</button></div>`;
  el('gfAll').hidden=shapes.length<2; el('gfNote').innerHTML=(canSave?'Your shapes are kept in this browser on this device only. ':'This browser does not allow saving, so your shapes are lost when the page closes. Keep a share link instead. ')+'<a href="key.html#geofence" target="_blank" rel="noopener">How it works and its limits</a>'; rows(); editor(); GF.count(); }
el('gfLink').onclick=e=>{ const l=e.target.dataset.l; if(l) keepLink(l==='1'); };
const short=s=>s.state==='ok'?s.res.length.toLocaleString():s.state==='busy'?'…':s.state==='ask'?'?':s.state==='bad'?'!':'';
function rows(){ el('gfShapes').innerHTML=shapes.map(s=>`<div class="gfS${s===cur?' on':''}" data-id="${s.id}"><input type="checkbox"${s.on?' checked':''} aria-label="Show ${esc(s.label)}"><span class="sw" style="background:${s.col}"></span><span class="nm kb" role="button" tabindex="0" aria-expanded="${s===cur}">${esc(s.label)}</span><span class="m" title="Ships found">${short(s)}</span></div>`).join(''); }
const byRow=e=>{ const r=e.target.closest('.gfS'); return r&&shapes.find(s=>s.id===r.dataset.id); };
el('gfShapes').onchange=e=>{ const s=byRow(e); if(!s) return; s.on=e.target.checked; if(s.on){ V.startShips(); runAll(); } marks(); save(); };
el('gfShapes').onclick=e=>{ const s=byRow(e); if(!s||e.target.tagName==='INPUT') return; cur=cur===s?null:s; if(cur&&!cur.on){ cur.on=true; save(); } V.startShips(); runAll(); render(); if(cur) zoomTo([cur]); };
function showState(sh){ const r=[...el('gfShapes').children].find(n=>n.dataset.id===sh.id); if(r) r.lastElementChild.textContent=short(sh); bar(); if(sh!==cur||!el('gfState')) return;
  el('gfState').innerHTML=sh.state==='busy'?esc(sh.note):sh.state==='ask'?`This search has to load about ${mb(sh.kb)}. <button data-e="go">Search</button><div class="m">A smaller shape or a shorter time needs less.</div>`:sh.state==='bad'?'The search could not load its data. <button data-e="go">Try again</button>':sh.res?`<b>${plural(sh.res.length,'ship')}</b>, ${plural(sh.res.reduce((a,r)=>a+r.n,0),'position')} inside`:'';
  if(sh.state!=='ok'){ el('gfList').innerHTML=''; el('gfSortRow').hidden=true; } }
// ----- the editor of the shape that is open
let openD={}, flagQ='';
const typeName=t=>t==='G'?'Government':t[0]==='c'?CATS[+t.slice(1)]:SUB.get(t).lab, brief=(L,n)=>L.length?L.slice(0,2).map(n).join(', ')+(L.length>2?` +${L.length-2}`:''):'all';
function sums(){ const f=cur.f, put=(k,t)=>{ const n=el('gfSum_'+k); if(n) n.textContent=t; }; put('y',brief(f.y,typeName)); put('l',brief(f.l,k=>flagKeys()?VM.flags[FLG.by.get(k)]?.name||k:k)); put('t',f.t?`${day(f.t[0])} – ${day(f.t[1])}`:'whole data set');
  const m=[]; if(f.q.trim()) m.push(`“${f.q.trim()}”`); if(f.v) m.push(`${f.v[0]}–${f.v[1]} kn`); if(f.n>1) m.push(`≥ ${f.n} positions`); if(f.h) m.push(`stay ≥ ${f.h} h`); put('m',m.join(', ')||'none'); }
function editor(){ const b=el('gfEd'); b.hidden=!cur; if(!cur){ b.innerHTML=''; return; } const s=cur, f=s.f, D=(k,t,h)=>`<details data-d="${k}"${openD[k]?' open':''}><summary><b>${t}:</b> <span id="gfSum_${k}"></span></summary><div>${h}</div></details>`;
  const ck=(t,lab,col,cls)=>`<label class="${cls||''}"><input type="checkbox" data-y="${t}"${f.y.includes(t)?' checked':''}>${col?`<span class="sw" style="background:${col}"></span>`:''}${esc(lab)}</label>`;
  b.innerHTML=`<label><span>Label</span><input type="text" id="gfName" maxlength="60" value="${esc(s.label)}"></label>
  <div class="bt"><button data-e="zoom">Zoom to</button><button data-e="edit">Move corners</button><button data-e="share">Share</button><button data-e="del">Delete</button></div>`
  +D('y','Vessel type',`<div class="m">Nothing checked: every type. Ship type is what the crew typed into the AIS set, so it can be blank or wrong. Government ships may give another type. The Coast Guard cutter Steadfast, for example, is here only as Special/Service with no detail, so Government alone misses it: check the box below it too.</div><div class="bx">${ck('G','Government: military, law enforcement, search and rescue','#fff')}${ck(BARE,'Special/Service with no detail (some are government ships)','#fff')}${CATS.map((c,k)=>{ const L=[...SUB].filter(([t,v])=>v.c===k&&t!==BARE); return ck('c'+k,c,catColor[k])+(L.length?`<details class="sub"${L.some(([t])=>f.y.includes(t))?' open':''}><summary class="m">detailed types</summary>${L.map(([t,v])=>ck(t,v.lab)).join('')}</details>`:''); }).join('')}</div>`)
  +D('l','Flag',`<input type="search" id="gfFq" placeholder="Find a flag…" aria-label="Find a flag country" value="${esc(flagQ)}"><div class="bx" id="gfFl"></div><div class="m">The country that issued the MMSI. Nothing checked: every flag.</div>`)
  +D('t','Time',`<label><input type="radio" name="gfT" value="0"${f.t?'':' checked'}> Whole data set (Sep 2016 – Jun 2017)</label><label><input type="radio" name="gfT" value="1"${f.t?' checked':''}> From – to, UTC</label><input type="datetime-local" id="gfT0" aria-label="From, UTC" min="${iso(M0)}" max="${iso(M1)}" value="${f.t?iso(f.t[0]):''}"><input type="datetime-local" id="gfT1" aria-label="To, UTC" min="${iso(M0)}" max="${iso(M1)}" value="${f.t?iso(f.t[1]):''}"><div class="bt"><button data-e="day">Day on the clock</button><button data-e="week">Week around it</button></div>`)
  +D('m','More',`<input type="search" id="gfQ" maxlength="40" placeholder="Name, MMSI, IMO or call sign has…" aria-label="Name, MMSI, IMO or call sign contains" value="${esc(f.q)}"><label>Speed <input type="number" id="gfV0" min="0" max="102" step="0.5" value="${f.v?f.v[0]:''}" aria-label="Lowest speed, knots"> to <input type="number" id="gfV1" min="0" max="102" step="0.5" value="${f.v&&f.v[1]<102.2?f.v[1]:''}" aria-label="Highest speed, knots"> knots</label><label>At least <input type="number" id="gfN" min="1" step="1" value="${f.n>1?f.n:''}" aria-label="Fewest positions inside"> positions inside</label><label>One stay of <input type="number" id="gfH" min="0" step="1" value="${f.h||''}" aria-label="Shortest stay, hours"> hours or more</label>`)
  +`<div id="gfState" role="status"></div><div id="gfSortRow" class="bt" hidden><select id="gfSort" style="width:auto;flex:1" aria-label="Sort the ships"><option value="t">First inside</option><option value="h">Longest stay</option><option value="n">Most positions</option><option value="a">Name</option></select><button data-e="csv" title="Download the whole list as a table (CSV)">CSV</button></div><div id="gfList"></div>
  <div class="m">Only received positions count, at most one per ship every 20 minutes and often hours apart. A ship that crossed between two of them is not listed.</div>`;
  el('gfSort').value=sortBy; sums(); flagList(); showState(s); results(); }
function flagList(){ const b=el('gfFl'); if(!b||!openD.l) return; if(!VM.d){ b.innerHTML='<span class="m">Loading…</span>'; meta().then(()=>{ if(VM.d) { flagList(); sums(); } else b.textContent='Could not load the flag list.'; }); return; }
  const K=flagKeys(), q=flagQ.trim().toLowerCase(), f=cur.f; b.innerHTML=VM.flags.map((x,k)=>[f.l.includes(K.key[k])?0:1,k<VM.unalloc?0:1,x.name,K.key[k],x.full]).filter(x=>!q||x[2].toLowerCase().includes(q)||x[4].toLowerCase().includes(q)).sort((a,b)=>a[0]-b[0]||a[1]-b[1]||a[2].localeCompare(b[2])).map(x=>`<label title="${esc(x[4])}"><input type="checkbox" data-l="${x[3]}"${x[0]?'':' checked'}>${esc(x[2])}</label>`).join('')||'<span class="m">No match</span>'; }
{ const b=el('gfEd'), toggle=(L,t,on)=>on?[...new Set(L.concat(t))]:L.filter(x=>x!==t);
  b.addEventListener('toggle',e=>{ const k=e.target.dataset.d; if(k){ openD[k]=e.target.open; if(k==='l') flagList(); } },true);
  const readT=()=>{ const g=id=>{ const v=el(id).value; const t=Date.parse(v+':00Z'); return isFinite(t)?Math.floor(t/60000):null; }; let a=g('gfT0'), z=g('gfT1'); if(a===null&&z===null) return null; if(a===null) a=M0; if(z===null) z=M1; return a<=z?[a,z]:[z,a]; };
  const setT=t=>{ cur.f.t=t; el('gfT0').value=t?iso(t[0]):''; el('gfT1').value=t?iso(t[1]):''; b.querySelector(`[name=gfT][value="${t?1:0}"]`).checked=true; sums(); again(cur); };
  b.addEventListener('change',e=>{ const t=e.target, f=cur&&cur.f; if(!f) return;
    if(t.dataset.y){ f.y=toggle(f.y,t.dataset.y,t.checked); } else if(t.dataset.l){ f.l=toggle(f.l,t.dataset.l,t.checked); }
    else if(t.name==='gfT'){ if(t.value==='0') return setT(null); const m=T0M+Math.floor(S.t/60); return setT(readT()||[m-m%1440,m-m%1440+1439]); }
    else if(t.id==='gfT0'||t.id==='gfT1'){ const r=readT(); f.t=r; b.querySelector(`[name=gfT][value="${r?1:0}"]`).checked=true; }
    else if(t.id==='gfV0'||t.id==='gfV1'){ const x=el('gfV0').value, y=el('gfV1').value; let p=x===''?0:Math.max(0,Math.min(102.2,+x)), q=y===''?102.2:Math.max(0,Math.min(102.2,+y)); if(p>q) [p,q]=[q,p]; f.v=x===''&&y===''?null:[p,q]; }
    else if(t.id==='gfN') f.n=Math.max(1,Math.min(1e5,Math.floor(+t.value)||1)); else if(t.id==='gfH') f.h=Math.max(0,Math.min(1e4,+t.value||0));
    else if(t.id==='gfSort'){ sortBy=t.value; results(); return; } else if(t.id==='gfName'){ cur.label=t.value.trim()||newLabel(); t.value=cur.label; rows(); save(); V.requestDraw(); return; } else return;
    sums(); again(cur); });
  b.addEventListener('input',e=>{ if(e.target.id==='gfFq'){ flagQ=e.target.value; flagList(); } else if(e.target.id==='gfQ'){ cur.f.q=e.target.value; sums(); again(cur); } else if(e.target.id==='gfName'){ cur.label=e.target.value.trim()||'Shape'; rows(); save(); V.requestDraw(); } });
  b.addEventListener('keydown',e=>{ if(e.target.id==='gfName'&&e.key==='Enter') e.target.blur(); });
  b.addEventListener('click',e=>{ const a=e.target.dataset.e, m=T0M+Math.floor(S.t/60), d=m-m%1440;
    if(a==='zoom'){ zoomTo([cur]); if(V.isPhone()){ picked=true; V.setMenu(false); bar(); } } else if(a==='edit') startDraw(cur); else if(a==='share') share([cur]); else if(a==='go') run(cur,true); else if(a==='day') setT([d,d+1439]); else if(a==='week') setT([d-3*1440,d+4*1440-1]); else if(a==='csv') csv();
    else if(a==='more'){ shown+=200; results(true); }
    else if(a==='del'){ if(e.target.dataset.sure){ shapes=shapes.filter(s=>s!==cur); cur=null; saveNow(); render(); marks(); bar(); } else { e.target.dataset.sure=1; e.target.textContent='Really delete?'; setTimeout(()=>{ if(e.target.isConnected){ delete e.target.dataset.sure; e.target.textContent='Delete'; } },4000); } }
    else { const r=e.target.closest('.wr'); if(r) pick(+r.dataset.i,e.target.closest('[data-j]')?.dataset.j); } }); }
// ----- the ships
let sortBy='t', shown=200;
const nameOf=i=>SHIPS[i][1]||'MMSI '+SHIPS[i][0], span=z=>{ const a=day(z[0]), b=day(z[1]); return z[3]<2?`${a} ${hm(z[0])}`:a===b?`${a} ${hm(z[0])}–${hm(z[1])}`:`${a} ${hm(z[0])} – ${b} ${hm(z[1])}`; };
function sorted(sh){ const L=sh.res.slice(), c={t:(a,b)=>a.st[0][0]-b.st[0][0],h:(a,b)=>b.long-a.long,n:(a,b)=>b.n-a.n,a:(a,b)=>nameOf(a.i).localeCompare(nameOf(b.i))}[sortBy]; return L.sort((a,b)=>c(a,b)||a.i-b.i); }
const typeOf=i=>{ const c=CATI[i], s=V.vmType(i); return CATS[c]+(s?s.replace(/&amp;/g,'&').replace(/&gt;/g,'>'):''); };
function results(more){ const b=el('gfList'); if(!b||!cur||cur.state!=='ok') return; if(!more) shown=200; const L=sorted(cur); el('gfSortRow').hidden=!L.length;
  b.innerHTML=L.slice(0,shown).map(r=>{ const s=SHIPS[r.i], more=r.st.length-3; return `<div class="wr${r.i===S.selected?' on':''}" data-i="${r.i}"><div class="kb" role="button" tabindex="0" data-j="${r.st[0][2]}" title="Select the ship and jump to its first position inside"><span class="sw" style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${catColor[CATI[r.i]]};margin-right:5px"></span><b>${esc(nameOf(r.i))}</b><br><span class="m">${esc(VM.flags[V.flagOf(r.i)].name)} · ${esc(typeOf(r.i))} · MMSI ${s[0]}</span></div><div class="m">${r.st.slice(0,3).map(z=>`<a class="kb" role="button" tabindex="0" data-j="${z[2]}" title="Jump to this time">${span(z)}</a> · ${plural(z[3],'position')}`).join('<br>')}${more>0?`<br>and ${more} more ${more===1?'stay':'stays'}, last ${span(r.st[r.st.length-1])}`:''}</div></div>`; }).join('')
   +(L.length>shown?`<button data-e="more">Show more (${(L.length-shown).toLocaleString()} left)</button>`:'')||'<div class="m" style="padding:3px 5px">No ship matches. Try a larger shape, a longer time or fewer filters.</div>'; }
function pick(i,j){ j=+j; el('gfList').querySelectorAll('.wr').forEach(n=>n.classList.toggle('on',+n.dataset.i===i)); if(!(j>=0)) return;
  V.needTrack(i).then(ok=>{ if(!ok){ V.toast('That ship’s track could not be loaded. Try again in a moment.'); return; } V.startShips(); V.selectShip(i); V.flyTo(LON[j],LAT[j],Math.max(S.scale,4),T[j]); if(V.isPhone()){ picked=true; V.setMenu(false); bar(); } }); }
function csv(){ const q=x=>{ x=String(x??''); if(/^[=+\-@\t\r]/.test(x)) x="'"+x; return '"'+x.replace(/"/g,'""')+'"'; }, L=[['Shape','Ship','MMSI','IMO','Call sign','Type','Flag','Stay','From (UTC)','To (UTC)','Positions']];
  for(const r of sorted(cur)) r.st.forEach((z,k)=>{ const s=SHIPS[r.i]; L.push([cur.label,s[1],s[0],s[5],s[4],typeOf(r.i).replace(' · ',': '),VM.flags[V.flagOf(r.i)].name,k+1,iso(z[0]).replace('T',' '),iso(z[1]).replace('T',' '),z[3]]); });
  const a=document.createElement('a'); a.href=URL.createObjectURL(new Blob(['\ufeff'+L.map(r=>r.map(q).join(',')).join('\r\n')],{type:'text/csv'})); a.download=(cur.label.replace(/[^\w-]+/g,'_')||'shape')+'.csv'; a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),5000); }

shapes=readSaved(); cur=shapes.find(s=>s.on)||null; gray(true); render();
window.addEventListener('hashchange',()=>{ if(/^#g=/.test(location.hash)) openLink(location.hash); });
return {openLink,opened(){ if(shapes.some(s=>s.on)) V.startShips(); runAll(); },test:{build,inside,edgeInBox,clean,plan}};
};
