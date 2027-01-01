// Traffic density layer for the viewer (index.html): where ships of each type were heard most, over the whole data set.
// Loaded only when its panel is opened; one small file per ship type (data/d, scripts/build_density.py). (c) 2026 David Jarvis, MIT License.
window.DENSITY=function(V){
"use strict";
const {S,DN,el,esc,CATS}=V, DENSV='?v=202612281500', R=Math.PI/180, F=CATS.indexOf('Fishing');
// rows of the list: what is shown, its file, its grids (null: the grid picked under "Count")
const ROWS=CATS.flatMap((c,k)=>k===F?[['fa','Fishing: active',k,['fa']],['fs','Fishing: not making way',k,['fs']],['ft','Fishing: making way or unclear',k,['ft','fu']]]:[[String(k),c,k,null]]);
const PRE=[['Tanker traffic',[String(CATS.indexOf('Tanker'))],'m'],['Active fishing',['fa'],null],['Fishing boats not making way',['fs'],null],['Pleasure boats',[String(CATS.indexOf('Sailing/Pleasure'))],'a'],['All traffic',ROWS.map(r=>r[0]).filter(r=>r!=='fs'),'m']];
let cities=null, askedC=false;
function place(la,lo){ if(!cities) return ''; let b=null, bd=1e9; for(const c of cities){ const dy=c[1]-la; if(Math.abs(dy)>12) continue; const d=d3.geoDistance([lo,la],[c[2],c[1]])*6371; if(d<bd){ bd=d; b=c[0]; } } return !b||bd>900?'':bd<150?'near '+b:`${Math.round(bd/50)*50} km from ${b}`; }   // the nearest city of the map's own list (Natural Earth)
let sel=new Set(PRE[0][1]), cnt='m', files=new Map(), run=0, tex=null, top=[], range=null, G=null;
const need=k=>{ if(!files.has(k)) files.set(k,V.getBuf(`data/d/${k}.bin.gz${DENSV}`).then(V.cols).catch(e=>{ files.delete(k); throw e; })); return files.get(k); };
async function update(){ const id=++run, rows=ROWS.filter(r=>sel.has(r[0])); marks(); if(!DN.on||!rows.length){ tex=null; top=[]; range=null; say(DN.on?'Check a ship type.':''); legend(); V.redraw(); return; }
  say('Loading…'); let D; try{ D=await Promise.all(rows.map(r=>need(r[2]))); }catch(e){ console.warn('density:',e); if(id===run){ say('Could not load. Uncheck and check it again to retry.'); } return; } if(id!==run) return;
  const st=D[0].step[0]/100, nx=Math.round(360/st), ny=Math.round(180/st), a=new Float32Array(nx*ny);
  rows.forEach((r,m)=>{ for(const g of r[3]||[cnt]){ const I=D[m][g+'_i'], W=D[m][g+'_v']; let c=0; for(let k=0;k<I.length;k++){ c+=I[k]; a[c]+=W[k]; } } });
  const v=[]; for(let y=0;y<ny;y++){ const km2=(111.195*st)**2*Math.cos((-90+(y+.5)*st)*R)/1e4; for(let x=0;x<nx;x++){ const k=y*nx+x; if(a[k]){ a[k]/=km2; v.push(a[k]); } } }   // per 10,000 km2, so that squares near the poles compare fairly
  v.sort((p,q)=>p-q); const hi=Math.max(v[Math.floor((v.length-1)*.995)],1), lo=Math.min(v[Math.floor(v.length*.25)],hi/8), LG=Math.log(hi/lo); range=[lo,hi];
  const px=new Uint8Array((nx+2)*ny); for(let y=0;y<ny;y++) for(let x=-1;x<=nx;x++){ const d=a[y*nx+(x+nx)%nx]; px[y*(nx+2)+x+1]=d?Math.round(255*Math.max(.1,Math.min(1,.1+.9*Math.log(d/lo)/LG))):0; }
  tex={px,w:nx+2,h:ny,nx,fresh:true};
  // the busiest places, at least 6 degrees apart
  const ord=[]; for(let k=0;k<a.length;k++) if(a[k]) ord.push(k); ord.sort((p,q)=>a[q]-a[p]); top=[]; for(const k of ord){ const la=-90+(Math.floor(k/nx)+.5)*st, lo=-180+(k%nx+.5)*st; if(top.every(t=>d3.geoDistance([t[1],t[0]],[lo,la])>6*R)){ top.push([la,lo,a[k]]); if(top.length===6) break; } }
  say(''); legend(); V.redraw();
  if(!askedC&&!(navigator.connection&&navigator.connection.saveData)){ askedC=true; fetch('data/geo/cities.json?v=202612280200').then(r=>r.json()).then(c=>{ cities=c; legend(); }).catch(()=>{ askedC=false; }); } }

// ---------- drawing: for every pixel the graphics chip works out the place, looks it up in the grid and colors it
const RAMP='vec3 ramp(float t){ vec3 a=vec3(.27,.12,.50),b=vec3(.74,.21,.47),c=vec3(.98,.52,.20),d=vec3(1.,.95,.62); return t<.4?mix(a,b,t/.4):t<.75?mix(b,c,(t-.4)/.35):mix(c,d,(t-.75)/.25); }', CSS='linear-gradient(90deg,rgba(69,31,128,.55),rgb(189,54,120) 40%,rgb(250,133,51) 75%,rgb(255,242,158))';
function init(){ const c=document.createElement('canvas'), gl=c.getContext('webgl',{alpha:true,antialias:false,premultipliedAlpha:true}); if(!gl) return null;
  const sh=(t,s)=>{ const o=gl.createShader(t); gl.shaderSource(o,s); gl.compileShader(o); if(!gl.getShaderParameter(o,gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(o)); return o; }, p=gl.createProgram();
  gl.attachShader(p,sh(gl.VERTEX_SHADER,'attribute vec2 a; void main(){ gl_Position=vec4(a,0.,1.); }'));
  gl.attachShader(p,sh(gl.FRAGMENT_SHADER,`precision highp float; uniform sampler2D tex; uniform float H,k,mode,ang,nx; uniform vec2 c,rot; const float PI=3.141592653589793; ${RAMP}
   void main(){ vec2 p=vec2(gl_FragCoord.x,H-gl_FragCoord.y); float X=(p.x-c.x)/k, Y=-(p.y-c.y)/k, ca=cos(ang), sa=sin(ang), X0=X*ca+Y*sa, Y0=Y*ca-X*sa, lon, lat, e=1.;   // the same projections as the satellite layer of index.html
    if(mode<.5){ float r2=X*X+Y*Y; if(r2>=1.) discard; float z=sqrt(1.-r2), cb=cos(rot.y), sb=sin(rot.y); vec3 v=vec3(z*cb+Y0*sb,X0,-z*sb+Y0*cb); lon=atan(v.y,v.x)-rot.x; lat=asin(clamp(v.z,-1.,1.)); e=smoothstep(0.,.25,z); }
    else { lon=X0; lat=Y0; if(abs(lat)>PI/2.||abs(lon)>PI) discard; lon-=rot.x; }
    float t=texture2D(tex,vec2((fract(lon/(2.*PI)+.5)*nx+1.)/(nx+2.),lat/PI+.5)).r; if(t<.03) discard;
    float al=smoothstep(.03,.14,t)*mix(.42,.88,t)*e; gl_FragColor=vec4(ramp(t)*al,al); }`));
  gl.linkProgram(p); if(!gl.getProgramParameter(p,gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p)); gl.useProgram(p);
  gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,1,1]),gl.STATIC_DRAW); const a=gl.getAttribLocation(p,'a'); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a,2,gl.FLOAT,false,0,0);
  gl.bindTexture(gl.TEXTURE_2D,gl.createTexture()); for(const [k,v] of [[gl.TEXTURE_MIN_FILTER,gl.LINEAR],[gl.TEXTURE_MAG_FILTER,gl.LINEAR],[gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE],[gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D,k,v); gl.pixelStorei(gl.UNPACK_ALIGNMENT,1);
  const U={}; for(const n of ['H','k','mode','ang','nx','c','rot']) U[n]=gl.getUniformLocation(p,n);
  c.addEventListener('webglcontextlost',e=>{ e.preventDefault(); G=null; }); c.addEventListener('webglcontextrestored',()=>{ if(tex) tex.fresh=true; V.redraw(); }); return {gl,c,U}; }
let failed=false;
DN.draw=x=>{ if(!DN.on||!tex||failed) return; if(!G){ try{ G=init(); }catch(e){ console.warn('density:',e); } if(!G){ failed=true; say('This browser cannot draw this layer (no WebGL).'); return; } tex.fresh=true; }
  const {gl,c,U}=G, W=V.W(), H=V.H(), w=Math.round(W), h=Math.round(H), P=V.projection(); if(c.width!==w||c.height!==h){ c.width=w; c.height=h; }   // one dot per CSS pixel is plenty for a smooth layer
  if(tex.fresh){ gl.texImage2D(gl.TEXTURE_2D,0,gl.LUMINANCE,tex.w,tex.h,0,gl.LUMINANCE,gl.UNSIGNED_BYTE,tex.px); tex.fresh=false; }
  const q=P.translate(); gl.viewport(0,0,w,h); gl.clearColor(0,0,0,0); gl.clear(gl.COLOR_BUFFER_BIT); gl.uniform1f(U.H,h); gl.uniform1f(U.k,P.scale()); gl.uniform1f(U.mode,S.proj==='globe'?0:1); gl.uniform1f(U.ang,S.bear*R); gl.uniform1f(U.nx,tex.nx); gl.uniform2f(U.c,q[0],q[1]); gl.uniform2f(U.rot,S.rot[0]*R,S.proj==='globe'?S.rot[1]*R:0);
  gl.drawArrays(gl.TRIANGLE_STRIP,0,4); x.drawImage(c,0,0,W,H); };

// ---------- the panel
{ const st=document.createElement('style'); st.textContent=`#dnBody .m{color:var(--muted);font-size:10.5px;line-height:1.35} #dnBody a{color:var(--accent)} #dnPre{display:flex;flex-wrap:wrap;gap:4px} #dnPre button{font:inherit;font-size:11.5px;padding:3px 7px} #dnPre button.on{border-color:var(--accent);color:#fff;background:#1c2a45} #dnBody [hidden]{display:none!important} #dnBody label{display:flex;align-items:center;gap:5px}
 #dnBar{height:9px;border-radius:4px;background:${CSS}} #dnNum{display:flex;justify-content:space-between} #dnCnt{background:#0d1526;color:var(--text);border:1px solid var(--line);border-radius:5px;font:inherit;padding:2px 4px} #dnTop{display:flex;flex-direction:column;gap:1px} html.phone #dnTop a{padding:4px 0} #dnTop a{cursor:pointer}
 html.phone #dnPre button{font-size:13px;padding:7px 10px} html.phone #dnBody label{padding:3px 0} html.phone #dnCnt{font-size:16px}`; document.head.appendChild(st); }
el('dnBody').innerHTML=`<label><input type="checkbox" id="dnOn"> Show traffic density <span id="dnSay" class="m" role="status"></span></label>
 <div class="m">Heard from space: mostly open ocean. Near busy coasts the satellite misses many ships, so thin color there does not mean few ships.</div>
 <div id="dnPre">${PRE.map((p,k)=>`<button data-k="${k}">${p[0]}</button>`).join('')}</div>
 <div id="dnLeg" hidden><div id="dnBar"></div><div id="dnNum" class="m"></div><div class="m">ship-days per 10,000 km², Sep 2016 – Jun 2017</div></div>
 <div id="dnRows">${ROWS.map(r=>`<label><input type="checkbox" data-r="${r[0]}">${esc(r[1])}</label>`).join('')}</div>
 <label><span>Count (not for fishing)</span><select id="dnCnt"><option value="m">moving ships</option><option value="s">ships not making way</option><option value="a">all ships</option></select></label>
 <div id="dnTopBox" hidden><div class="m">Busiest places for this choice, click to fly there:</div><div id="dnTop"></div></div>
 <div class="m">Active fishing = 1.5 to 4.5 knots and turning. Not making way = under 1 knot (at anchor, waiting, drifting). Making way = traveling: faster, or slow on a straight course. This is a rule of thumb, not a record of fishing. Ship types are self-reported. <a href="key.html#density" target="_blank" rel="noopener">How it is worked out</a></div><div class="cr">Ships: GLASS payload, 2016–17. City names: Natural Earth.</div>`;
const say=t=>{ el('dnSay').textContent=t; }, fmt=v=>v<10?v.toFixed(1).replace(/\.0$/,''):Number(v.toPrecision(2)).toLocaleString();
function marks(){ el('dnOn').checked=DN.on; el('dnRows').querySelectorAll('input').forEach(i=>{ i.checked=sel.has(i.dataset.r); }); el('dnCnt').value=cnt; el('dnPre').querySelectorAll('button').forEach((b,k)=>{ const p=PRE[k], on=DN.on&&p[1].length===sel.size&&p[1].every(r=>sel.has(r))&&(!p[2]||p[2]===cnt); b.classList.toggle('on',on); b.setAttribute('aria-pressed',on); }); }
function legend(){ el('dnLeg').hidden=!range; el('dnTopBox').hidden=!top.length; if(!range) return; const [a,b]=range; el('dnNum').innerHTML=`<span>≤ ${fmt(a)}</span><span>${fmt(Math.sqrt(a*b))}</span><span>≥ ${fmt(b)}</span>`;
  el('dnTop').innerHTML=top.map((t,k)=>`<a class="kb" role="button" tabindex="0" data-k="${k}" title="${fmt(t[2])} ship-days per 10,000 km²">${Math.abs(t[0]).toFixed(1)}° ${t[0]<0?'S':'N'}, ${Math.abs(t[1]).toFixed(1)}° ${t[1]<0?'W':'E'}${place(t[0],t[1])?`<span class="m"> · ${esc(place(t[0],t[1]))}</span>`:''}</a>`).join(''); }
el('dnOn').onchange=e=>{ DN.on=e.target.checked; update(); };
el('dnPre').onclick=e=>{ const p=PRE[e.target.dataset.k]; if(!p) return; sel=new Set(p[1]); if(p[2]) cnt=p[2]; DN.on=true; update(); };
el('dnRows').onchange=e=>{ const r=e.target.dataset.r; if(e.target.checked) sel.add(r); else sel.delete(r); if(e.target.checked) DN.on=true; update(); };
el('dnCnt').onchange=e=>{ cnt=e.target.value; DN.on=true; update(); };
el('dnTop').onclick=e=>{ const a=e.target.closest('a'), t=a&&top[a.dataset.k]; if(!t) return; V.flyTo(t[1],t[0],6,null); if(V.isPhone()) V.setMenu(false); };
marks(); return {get:()=>({on:DN.on,sel:[...sel],cnt}), set(s){ sel=new Set(s.sel||PRE[s.pre][1]); cnt=s.cnt||(s.pre!=null&&PRE[s.pre][2])||cnt; DN.on=s.on!==false; update(); }};   // get, set: for the tours (lib/guide.js); pre: one of the buttons
};
