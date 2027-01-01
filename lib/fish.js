// Fish populations layer for the viewer (index.html): where common fish species live, from AquaMaps (CC BY-NC 3.0, https://www.aquamaps.org).
// Loaded only when its panel is opened; one small file per species (data/fish, scripts/build_fish.py), fetched when it is checked. (c) 2026 David Jarvis, MIT License.
window.FISH=function(V){
"use strict";
const {S,FI,el,esc}=V, FISHV='?v=202701011200', R=Math.PI/180, NX=720, NY=360;
const page=s=>`https://www.aquamaps.org/preMap2.php?cache=1&SpecID=${s.id}`;   // the source page of a species' map: AquaMaps asks for a link back to it
let list=null, sel=new Set(['halibut_pacific']), files=new Map(), run=0, tex=null, G=null, failed=false;
const need=k=>{ if(!files.has(k)) files.set(k,V.getBuf(`data/fish/${k}.bin.gz${FISHV}`).then(V.cols).catch(e=>{ files.delete(k); throw e; })); return files.get(k); };
const say=t=>{ el('fiSay').textContent=t; };
async function update(){ const id=++run, keys=[...sel]; marks(); if(!FI.on||!keys.length){ tex=null; say(FI.on?'Check a species.':''); V.redraw(); return; }
  say('Loading…'); let D; try{ D=await Promise.all(keys.map(need)); }catch(e){ console.warn('fish:',e); if(id===run) say('Could not load. Uncheck and check it again to retry.'); return; } if(id!==run) return;
  const a=new Uint8Array(NX*NY); for(const d of D){ let c=0; for(let k=0;k<d.i.length;k++){ c+=d.i[k]; if(d.p[k]>a[c]) a[c]=d.p[k]; } }   // several species: the highest value in each square
  const px=new Uint8Array((NX+2)*NY); for(let y=0;y<NY;y++) for(let x=-1;x<=NX;x++){ const p=a[y*NX+(x+NX)%NX]; px[y*(NX+2)+x+1]=p?Math.round(255*(.15+.85*p/100)):0; }
  tex={px,fresh:true}; say(''); V.redraw(); }

// ---------- drawing: for every pixel the graphics chip works out the place, looks it up in the grid and colors it (as lib/density.js does)
const CSS='linear-gradient(90deg,rgba(20,92,110,.7),rgb(30,160,140) 45%,rgb(120,220,120) 75%,rgb(235,255,170))';
function init(){ const c=document.createElement('canvas'), gl=c.getContext('webgl',{alpha:true,antialias:false,premultipliedAlpha:true}); if(!gl) return null;
  const sh=(t,s)=>{ const o=gl.createShader(t); gl.shaderSource(o,s); gl.compileShader(o); if(!gl.getShaderParameter(o,gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(o)); return o; }, p=gl.createProgram();
  gl.attachShader(p,sh(gl.VERTEX_SHADER,'attribute vec2 a; void main(){ gl_Position=vec4(a,0.,1.); }'));
  gl.attachShader(p,sh(gl.FRAGMENT_SHADER,`precision highp float; uniform sampler2D tex; uniform float H,k,mode,ang; uniform vec2 c,rot; const float PI=3.141592653589793;
   vec3 ramp(float t){ vec3 a=vec3(.08,.36,.43),b=vec3(.12,.63,.55),c=vec3(.47,.86,.47),d=vec3(.92,1.,.67); return t<.45?mix(a,b,t/.45):t<.75?mix(b,c,(t-.45)/.3):mix(c,d,(t-.75)/.25); }
   void main(){ vec2 p=vec2(gl_FragCoord.x,H-gl_FragCoord.y); float X=(p.x-c.x)/k, Y=-(p.y-c.y)/k, ca=cos(ang), sa=sin(ang), X0=X*ca+Y*sa, Y0=Y*ca-X*sa, lon, lat, e=1.;
    if(mode<.5){ float r2=X*X+Y*Y; if(r2>=1.) discard; float z=sqrt(1.-r2), cb=cos(rot.y), sb=sin(rot.y); vec3 v=vec3(z*cb+Y0*sb,X0,-z*sb+Y0*cb); lon=atan(v.y,v.x)-rot.x; lat=asin(clamp(v.z,-1.,1.)); e=smoothstep(0.,.25,z); }
    else { lon=X0; lat=Y0; if(abs(lat)>PI/2.||abs(lon)>PI) discard; lon-=rot.x; }
    float t=texture2D(tex,vec2((fract(lon/(2.*PI)+.5)*${NX}.+1.)/${NX+2}.,lat/PI+.5)).r; if(t<.05) discard;
    float al=smoothstep(.05,.17,t)*mix(.5,.8,t)*e; gl_FragColor=vec4(ramp(clamp((t-.15)/.85,0.,1.))*al,al); }`));
  gl.linkProgram(p); if(!gl.getProgramParameter(p,gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p)); gl.useProgram(p);
  gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,1,1]),gl.STATIC_DRAW); const a=gl.getAttribLocation(p,'a'); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a,2,gl.FLOAT,false,0,0);
  gl.bindTexture(gl.TEXTURE_2D,gl.createTexture()); for(const [k,v] of [[gl.TEXTURE_MIN_FILTER,gl.LINEAR],[gl.TEXTURE_MAG_FILTER,gl.LINEAR],[gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE],[gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D,k,v); gl.pixelStorei(gl.UNPACK_ALIGNMENT,1);
  const U={}; for(const n of ['H','k','mode','ang','c','rot']) U[n]=gl.getUniformLocation(p,n);
  c.addEventListener('webglcontextlost',e=>{ e.preventDefault(); G=null; }); c.addEventListener('webglcontextrestored',()=>{ if(tex) tex.fresh=true; V.redraw(); }); return {gl,c,U}; }
FI.draw=x=>{ if(!FI.on||!tex||failed) return; if(!G){ try{ G=init(); }catch(e){ console.warn('fish:',e); } if(!G){ failed=true; say('This browser cannot draw this layer (no WebGL).'); return; } tex.fresh=true; }
  const {gl,c,U}=G, W=V.W(), H=V.H(), w=Math.round(W), h=Math.round(H), P=V.projection(), q=P.translate(); if(c.width!==w||c.height!==h){ c.width=w; c.height=h; }
  if(tex.fresh){ gl.texImage2D(gl.TEXTURE_2D,0,gl.LUMINANCE,NX+2,NY,0,gl.LUMINANCE,gl.UNSIGNED_BYTE,tex.px); tex.fresh=false; }
  gl.viewport(0,0,w,h); gl.clearColor(0,0,0,0); gl.clear(gl.COLOR_BUFFER_BIT); gl.uniform1f(U.H,h); gl.uniform1f(U.k,P.scale()); gl.uniform1f(U.mode,S.proj==='globe'?0:1); gl.uniform1f(U.ang,S.bear*R); gl.uniform2f(U.c,q[0],q[1]); gl.uniform2f(U.rot,S.rot[0]*R,S.proj==='globe'?S.rot[1]*R:0);
  gl.drawArrays(gl.TRIANGLE_STRIP,0,4); x.drawImage(c,0,0,W,H); };

// ---------- the panel
{ const st=document.createElement('style'); st.textContent=`#fiBody .m{color:var(--muted);font-size:10.5px;line-height:1.35} #fiBody a{color:var(--accent)} #fiBody label{display:flex;align-items:center;gap:5px;cursor:pointer} #fiBody .fg{display:flex;align-items:baseline;justify-content:space-between;margin-top:5px;font-weight:600;color:var(--muted)} #fiBody .fg a{cursor:pointer;font-weight:400;font-size:11px}
 #fiBar{height:9px;border-radius:4px;background:${CSS}} #fiNum{display:flex;justify-content:space-between} #fiBody [hidden]{display:none} html.phone #fiBody label{padding:3px 0} html.phone #fiBody .fg a{padding:4px 6px;font-size:13px}`; document.head.appendChild(st); }
function marks(){ el('fiOn').checked=FI.on; el('fiBar').parentNode.hidden=!FI.on; if(!list) return; el('fiRows').querySelectorAll('input').forEach(i=>{ i.checked=sel.has(i.dataset.k); });
  el('fiRows').querySelectorAll('a[data-g]').forEach(a=>{ a.textContent=list.filter(s=>s.group===a.dataset.g).every(s=>sel.has(s.k))?'none':'all'; });
  const on=list.filter(s=>sel.has(s.k)); el('fiSrc').innerHTML=on.length?'Source maps: '+on.map(s=>`<a href="${page(s)}" target="_blank" rel="noopener" title="${esc(s.sci)} on AquaMaps (opens in a new tab)">${esc(s.name)}</a>`).join(', ')+'.':''; }
el('fiBody').innerHTML=`<label><input type="checkbox" id="fiOn"> Show fish populations <span id="fiSay" class="m" role="status"></span></label>
 <div hidden><div id="fiBar"></div><div id="fiNum" class="m"><span>less likely</span><span>most likely to live here</span></div></div>
 <div class="m">A computer model of where each species can live, in half-degree squares. It is not a count of fish and does not show seasons. With several checked, each square shows the highest.</div>
 <div id="fiRows"></div><div id="fiSrc" class="m"></div>
 <div class="cr">Fish ranges: Kaschner, K., et al. (2019), <i>AquaMaps: Predicted range maps for aquatic species</i>, October 2019, <a href="https://www.aquamaps.org" target="_blank" rel="noopener">aquamaps.org</a>; <a href="https://creativecommons.org/licenses/by-nc/3.0/" target="_blank" rel="noopener">CC BY-NC 3.0</a> (non-commercial). <a href="key.html#fish" target="_blank" rel="noopener">What this means</a></div>`;
el('fiOn').onchange=e=>{ FI.on=e.target.checked; update(); };
el('fiRows').onchange=e=>{ const k=e.target.dataset.k; if(e.target.checked){ sel.add(k); FI.on=true; } else sel.delete(k); update(); };
el('fiRows').onclick=e=>{ const g=e.target.dataset.g; if(!g) return; const ks=list.filter(s=>s.group===g).map(s=>s.k), all=ks.every(k=>sel.has(k)); for(const k of ks) if(all) sel.delete(k); else sel.add(k); if(!all) FI.on=true; update(); };
marks();
return V.getJSON('data/fish/index.json'+FISHV).then(d=>{ list=d; let g=''; el('fiRows').innerHTML=d.map(s=>(s.group!==g?`<div class="fg"><span>${esc(g=s.group)}</span>${d.filter(x=>x.group===g).length>1?`<a class="kb" role="button" tabindex="0" data-g="${esc(g)}" aria-label="All or none: ${esc(g)}">all</a>`:''}</div>`:'')+`<label title="${esc(s.sci)}"><input type="checkbox" data-k="${s.k}">${esc(s.name)}</label>`).join(''); marks();
  return {get:()=>({on:FI.on,sel:[...sel]}), set(s){ sel=new Set(s.sel); FI.on=s.on!==false; update(); }}; });   // get, set: for the tours (lib/guide.js)
};
