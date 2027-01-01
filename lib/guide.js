// Story mode and Getting started for the viewer (index.html): one card with Back, Next and Exit that drives the viewer's own controls.
// Loaded when one of the two buttons is pressed. The story's text is in lib/story.js. On Exit the viewer goes back to how it was. (c) 2026 David Jarvis, MIT License.
window.GUIDE=function(V){
"use strict";
const {S,el,esc}=V, q=s=>document.querySelector(s), T=iso=>Date.parse(iso+'Z')/1000-V.T0, calm=matchMedia('(prefers-reduced-motion: reduce)'), STORYV='?v=202701011200';
const sleep=ms=>new Promise(r=>setTimeout(r,ms)), until=async(f,ms=15000)=>{ for(const t=performance.now();performance.now()-t<ms;){ const v=f(); if(v) return v; await sleep(100); } return null; };

// ---------- driving the viewer: its own checkboxes and menus are set, so that they always show what is on
function set(id,v){ const n=el(id), k=n.type==='checkbox'?'checked':'value'; if(n[k]===v) return; n[k]=v; n.dispatchEvent(new Event('change',{bubbles:true})); }
const CHECKS=['unid','iss','follow','spin','skip','hollow','heading','sea','lnOn','ezOn','ezHl','mdCharts','mdClouds','mdStates','mdCities'], MENUS=['speed','trail','persist','unidWin','wlZone'];
const PANELS={legend:'legendHead',fence:'gfHead',dens:'dnHead',fish:'fiHead',dlog:'dlHead',surveys:'svHead',mapd:'mdHead',lanes:'lnHead',eez:'ezHead',watch:'wlHead'};
const isOpen=id=>!el(id).classList.contains('collapsed'), panel=(id,on)=>{ if(isOpen(id)!==on) el(PANELS[id]).click(); };
const cats=()=>[...document.querySelectorAll('#legendItems .crow>label>input')], setCats=f=>cats().forEach((c,k)=>{ if(c.checked!==f(k)) c.click(); });
const box=k=>V[k==='dens'?'DN':'FI'], layer=async(k,s)=>{ if(s||box(k).on){ const m=await V.load[k](); m.set(s||{...m.get(),on:false}); } };
const insOpen=on=>{ if(V.INS.open!==on) el('insBtn').click(); }, insTab=t=>q(`#insTabs [data-t=${t}]`).click();
function find(txt){ const n=el('q'); if(n.value===txt) return; n.value=txt; n.dispatchEvent(new Event('input')); }
async function survey(id,ok){ await V.svPick(id); V.storyClose(); if(ok()) return true;   // else it arrived after the visitor had moved on
  const w=kind&&steps[at].survey; if(V.SV.cur&&w!==id){ if(w) await V.svPick(w); else V.exitSurvey(); V.storyClose(); } return false; }
async function clear(){ V.stopFly(); V.setPlaying(false); V.closeSheets(); V.closeInfo(); V.storyClose(); if(V.SV.cur) V.exitSurvey(); insOpen(false); find(''); shape(false);
  for(const id of ['unid','follow','spin','ezHl','lnOn','ezOn','mdClouds','mdStates','mdCities','skip']) set(id,false); set('wlZone',''); set('speed','3600'); set('trail','21600'); set('persist','0'); set('iss',true);
  await Promise.all([layer('dens'),layer('fish')]); }

let kept=null;
async function keep(){ if(V.SV.cur) V.exitSurvey(); const o={v:{}}; for(const id of CHECKS) o.v[id]=el(id).checked; for(const id of MENUS) o.v[id]=el(id).value;
  for(const k of ['t','scale','tx','ty','bear','selected','playing','sunlit','night']) o[k]=S[k]; o.rot=S.rot.slice(); o.proj=S.proj; o.surface=S.surface; o.cats=cats().map(c=>c.checked); o.q=el('q').value;
  o.ins=[V.INS.open,V.INS.tab]; o.panels=Object.keys(PANELS).filter(isOpen); o.ez=V.EZ.sel&&V.EZ.sel.slice(); for(const k of ['dens','fish']) if(box(k).mod) o[k]=await box(k).mod.then(m=>m.get(),()=>null); return o; }
async function giveBack(o){ await clear(); set('surface',o.surface); set('proj',o.proj); S.sunlit=o.sunlit; S.night=o.night; el('night').checked=o.surface==='earth'?o.sunlit:o.night; setCats(k=>o.cats[k]);
  V.INS.tab=o.ins[1]; V.INS.mark=null; if(o.ins[0]){ insOpen(true); if(V.INS.d) V.insRender(); } for(const k of ['dens','fish']) if(o[k]) await layer(k,o[k]);
  for(const id in o.v) set(id,o.v[id]); if(V.EZ.sel){ if(o.ez) V.EZ.sel.set(o.ez); else if(!o.v.wlZone) V.EZ.sel.fill(1); V.ezRedo(); } find(o.q);
  for(const id in PANELS) if(!o.panels.includes(id)) panel(id,false); for(const id of o.panels) panel(id,true);
  V.stopFly(); for(const k of ['t','scale','tx','ty','bear']) S[k]=o[k]; S.rot=o.rot; if(o.selected>=0) V.selectShip(o.selected); V.redraw(); if(o.playing) V.setPlaying(true); }

// ---------- the card, and the frame around the control that is being explained
{ const st=document.createElement('style'); st.textContent=`
#gdCard{position:fixed;z-index:520;display:none;flex-direction:column;background:rgba(14,21,38,.97);border:1px solid #3a5078;border-radius:12px;box-shadow:0 10px 34px rgba(0,0,0,.6);padding:12px 14px;width:330px;max-width:calc(100vw - 16px);font-size:14px;line-height:1.5}
#gdCard.on{display:flex} #gdCard.story{width:410px;font-size:15px} #gdTop{color:var(--muted);font-size:12px}
#gdCard h2{margin:3px 0 1px;font-size:17px;line-height:1.3;color:#fff} #gdCard.story h2{font-size:20px} #gdCard h2:focus{outline:none} #gdWhen{color:#e7b65a;font-size:13px;font-weight:600} #gdWhen:empty{display:none}
#gdText{overflow-y:auto;min-height:0;margin:6px 0 2px;padding-right:4px;overscroll-behavior:contain} #gdText p{margin:0 0 9px} #gdText .src{font-size:12px;color:var(--muted)} #gdText a{color:var(--accent)}
#gdChaps{display:flex;gap:4px;margin:0 0 8px;flex:none} #gdChaps:empty{display:none} #gdChaps button{flex:1 1 0;min-width:0;padding:4px 2px;font-size:11.5px;line-height:1.2;border-radius:6px} #gdChaps button[aria-current]{background:#21365c;border-color:var(--accent);color:#fff}
#gdBar{height:3px;border-radius:2px;background:var(--line);margin:4px 0 10px;flex:none} #gdBar i{display:block;height:100%;border-radius:2px;background:var(--accent);transition:width .3s}
#gdBtns{display:flex;gap:8px;flex-wrap:wrap;flex:none} #gdBtns button{padding:7px 13px} #gdBack{margin-left:auto} #gdBtns [hidden]{display:none}
#gdSpot{position:fixed;z-index:510;display:none;pointer-events:none;border-radius:10px;outline:3px solid #ffd24a;box-shadow:0 0 0 9999px rgba(4,8,16,.5);transition:box-shadow 1s} #gdSpot.on{display:block} #gdSpot.soft{box-shadow:0 0 0 9999px rgba(4,8,16,.06)}
#gdShape{position:fixed;z-index:505;pointer-events:none;display:none} #gdShape.on{display:block} #gdShape path{fill:rgba(255,210,74,.14);stroke:#ffd24a;stroke-width:3;stroke-dasharray:900;animation:gdDraw 3s ease-out both} @keyframes gdDraw{from{stroke-dashoffset:900;fill-opacity:0}to{stroke-dashoffset:0;fill-opacity:1}}
html.gd-story :is(#rightcol,#leftcol,#layerBtn,#insBtn,#storyBtn,#guideBtn,#zoombox,#insPanel,#storyPanel,#info,#svExit,#help,#wfPop,#wfClose,#wfStoryBtn,#gapnote){visibility:hidden} html.gd-story:not(.phone) #wf:not(.pop){right:12px}
html.phone #gdCard{width:auto;font-size:15px;padding:10px 12px} html.phone #gdCard.story{max-width:none;border-radius:0;box-shadow:none} html.phone #gdCard.story #gdText{flex:1 1 auto} html.phone #gdCard.story h2{font-size:18px} html.phone #gdCard:not(.story):not(.side){left:8px!important;right:8px!important} html.phone #gdCard.side{width:min(376px,52vw)} @media (max-width:380px),(orientation:landscape) and (max-width:740px){ html.phone #gdBtns{gap:4px} html.phone #gdBtns button{padding:9px 6px;font-size:13px;min-width:0} html.phone #gdNext{padding:9px 14px!important} } html.phone.gd-up #menuPanel{bottom:var(--gdh);max-height:calc(100% - var(--gdh) - 4px);border-radius:12px} html.phone.gd-up #info{max-height:calc(100% - var(--gdh) - 50px);overflow-y:auto} html.phone.gd-side :is(#menuPanel,#insPanel){right:calc(min(376px,52vw) + 16px)} html.phone.gd-side #info{left:4px;right:auto;width:auto;max-width:calc(100vw - min(376px,52vw) - 28px);max-height:calc(100% - 40px);overflow-y:auto} html.phone #gdBtns{gap:6px} html.phone #gdBtns button{padding:9px 11px;min-height:42px}
@media (prefers-reduced-motion:reduce){ #gdShape path{animation:none} #gdSpot,#gdBar i{transition:none} }`; document.head.appendChild(st); }
const card=document.createElement('div'); card.id='gdCard'; card.setAttribute('role','dialog'); card.setAttribute('aria-labelledby','gdTitle');
card.innerHTML=`<div id="gdTop"></div><h2 id="gdTitle" tabindex="-1"></h2><div id="gdWhen"></div><div id="gdText"></div><div id="gdBar"><i></i></div><div id="gdChaps"></div><div id="gdBtns"><button id="gdExit">Exit</button><button id="gdSay" hidden aria-pressed="false">Read aloud</button><button id="gdSee" hidden></button><button id="gdBack">Back</button><button id="gdNext" class="primary">Next</button></div>`;
const spot=document.createElement('div'); spot.id='gdSpot'; const demo=document.createElement('div'); demo.id='gdShape'; demo.setAttribute('aria-hidden','true'); demo.innerHTML='<svg width="260" height="200" viewBox="0 0 260 200"><path d="M30 60L140 18L236 78L196 178L70 166Z"/></svg>';
document.body.append(demo,spot,card);
function shape(on){ demo.classList.toggle('on',on); if(on){ const b=el('stage').getBoundingClientRect(); demo.style.left=b.left+b.width/2-130+'px'; demo.style.top=b.top+b.height/2-100+'px'; } }   // an example outline for the geofence step; nothing is saved
let cut=''; const aside=(on,up)=>{ document.documentElement.classList.toggle('gd-side',on); document.documentElement.classList.toggle('gd-up',!!up); if(up) document.documentElement.style.setProperty('--gdh',card.offsetHeight+16+'px'); };   // phones: the menu and Insights end where the card begins, beside it or (upright) above it
const split=m=>{ if(m!==cut) el('stage').style.margin=cut=m; };   // the part of the stage's room that the card takes
function seen(n){ const r=n.getBoundingClientRect(), m=n.closest('#menuBody'); if(!m) return r; const b=m.getBoundingClientRect(), top=Math.max(r.top,b.top), bottom=Math.min(r.bottom,b.bottom); return {left:r.left,right:r.right,top,bottom,width:bottom>top?r.width:0}; }   // the part of a control that is not scrolled out of the menu
function place(){ if(!kind) return; demo.style.visibility=el('menuPanel').classList.contains('open')&&V.isPhone()?'hidden':''; const ph=V.isPhone(), vw=innerWidth, vh=innerHeight, b=el('stage').getBoundingClientRect(), c=card.style;
  if(kind==='story'){ card.classList.remove('side'); aside(false); spot.classList.remove('on'); if(ph){ const side=vw>vh; split(side?'0 46vw 0 0':'0 0 '+Math.round(vh*.44)+'px 0'); const s=el('stage').getBoundingClientRect(); c.top=(side?s.top:s.bottom)+'px'; c.left=side?s.right+'px':'0px'; c.right='0px'; c.bottom='auto'; c.maxHeight='none'; c.height=(side?s.height:Math.round(vh*.44))+'px'; } else { split(''); c.height=c.right=''; c.bottom='auto'; c.left=b.left+12+'px'; c.top=b.top+12+'px'; c.maxHeight=b.height-24+'px'; } return; }
  const s=target&&q(target), r=s&&s.offsetParent!==null&&seen(s), on=!!r&&r.width>0&&getComputedStyle(s).visibility!=='hidden'; spot.classList.toggle('on',on); card.classList.toggle('side',ph&&vw>vh); aside(ph&&vw>vh,ph&&vw<=vh); c.bottom='auto'; c.height=c.right=''; split(''); const sheetUp=ph&&vw<=vh&&el('menuPanel').classList.contains('open'); c.maxHeight=ph&&vw>vh?b.height-16+'px':Math.round(vh*(ph?.5:.8))+'px';
  const w=card.offsetWidth, h=card.offsetHeight, put=(x,y)=>{ c.left=Math.round(Math.max(8,Math.min(vw-w-8,x)))+'px'; c.top=Math.round(Math.max(8,Math.min(vh-h-8,y)))+'px'; };
  if(!on){ if(ph) put(vw>vh&&steps[at].panel?vw-w-8:8,b.bottom-h-8); else put(b.left+b.width/2-w/2,b.bottom-h-50); return; }
  const g=4, x0=Math.max(2,r.left-g), y0=Math.max(2,r.top-g), x1=Math.min(vw-2,r.right+g), y1=Math.min(vh-2,r.bottom+g); for(const [k,v] of [['left',x0],['top',y0],['width',x1-x0],['height',y1-y0]]) spot.style[k]=v+'px';
  if(ph&&vw>vh){ put((x0+x1)/2>vw*.55?8:vw-w-8,b.bottom-h-8); return; }   // a phone on its side: a narrow card away from the control
  if(sheetUp){ put(8,b.bottom-h-8); return; }
  if(ph){ const top=y0-h-10; if(top>=8&&top>=b.top-30) put(8,Math.min(top,b.top+8)); else put(8,y1+10+h<vh-8?Math.max(y1+10,b.bottom-h-8):b.bottom-h-8); return; }   // phones: above the control if there is room, else at the bottom, so that the control's top stays in sight
  if(x0>Math.max(w+20,vw*.3)&&y1-y0<vh*.95&&y0<vh*.7) put(x0-w-14,Math.max(b.top+8,y0)); else if(y0>vh*.7) put((x0+x1)/2-w/2,y0-h-14); else if(x1<vw*.55&&y1>b.top) put(x1+14,Math.max(b.top+8,y0)); else put((x0+x1)/2-w/2,y1+14); }

// ---------- reading aloud: only with a voice that is on this device, so that the text goes nowhere
const voice=()=>{ const v=window.speechSynthesis?speechSynthesis.getVoices().filter(x=>x.localService&&/^en/i.test(x.lang)):[]; return v.find(x=>/en[-_]US/i.test(x.lang))||v[0]; };
let aloud=false; if(window.speechSynthesis&&speechSynthesis.addEventListener) speechSynthesis.addEventListener('voiceschanged',()=>{ el('gdSay').hidden=kind!=='story'||!voice(); });
function speak(){ if(!window.speechSynthesis) return; speechSynthesis.cancel(); const v=voice(); if(!aloud||kind!=='story'||!v) return; const s=steps[at]; for(const t of [s.title,...s.text]){ const u=new SpeechSynthesisUtterance(t.replace(/<[^>]+>/g,'')); u.voice=v; u.lang=v.lang; speechSynthesis.speak(u); } }

// ---------- the steps
let kind=null, steps=null, at=0, tok=0, target=null, back=null, ticker=0, busy=false, CH=[];
const mine=()=>{ const id=tok; return ()=>id===tok&&!!kind; };   // still on this step?
function show(){ const s=steps[at], st=kind==='story', n=steps.length; card.classList.toggle('story',st); el('gdTop').textContent=st?`Chapter ${s.ch+1} of ${CH.length}: ${CH[s.ch]} · stop ${at+1} of ${n}`:`Getting started · ${at+1} of ${n}`;
  el('gdTitle').textContent=s.title; el('gdWhen').textContent=s.when||''; el('gdText').innerHTML=s.text.map(t=>`<p>${t}</p>`).join('')+(s.src?`<p class="src">From: ${s.src.map(([t,u])=>u?`<a href="${u}" target="_blank" rel="noopener">${esc(t)}</a>`:esc(t)).join(', ')}</p>`:''); el('gdText').scrollTop=0;
  q('#gdBar i').style.width=(at+1)/n*100+'%'; el('gdBack').disabled=at===0; el('gdNext').textContent=at===n-1?'Finish':'Next'; el('gdSay').hidden=!st||!voice(); el('gdSee').hidden=true;
  el('gdChaps').innerHTML=st?CH.map((c,k)=>`<button data-c="${k}"${k===s.ch?' aria-current="step"':''}>${esc(c)}</button>`).join(''):''; speak(); }
async function go(k){ if(!kind||k<0) return; if(k>=steps.length) return exit(); tok++; at=k; const s=steps[k], ok=mine(); target=null; show(); place(); el('gdTitle').focus({preventScroll:true});
  try{ await clear(); if(!ok()) return; setCats(()=>true); if(kind==='story') await stop(s,ok); else await step(s,ok); }catch(e){ console.warn('tour:',e); } }
async function open(k,list,names,btn){ if(busy) return; busy=true; try{ if(kind) await exit(); back=btn; CH=names; steps=list; kept=await keep(); kind=k; document.documentElement.classList.toggle('gd-story',k==='story');
  set('proj','globe'); set('surface','earth'); S.sunlit=false; el('night').checked=false; card.classList.add('on'); clearInterval(ticker); ticker=setInterval(place,120); } finally{ busy=false; } go(0); }   // daylight everywhere, so that every stop can be seen
async function exit(){ if(!kind) return; tok++; kind=null; target=null; clearInterval(ticker); if(window.speechSynthesis) speechSynthesis.cancel(); card.classList.remove('on'); spot.classList.remove('on'); document.documentElement.classList.remove('gd-story'); split(''); aside(false);
  const o=kept; kept=null; await giveBack(o); if(back&&back.offsetParent) back.focus({preventScroll:true}); }
el('gdNext').onclick=()=>go(at+1); el('gdBack').onclick=()=>go(at-1); el('gdExit').onclick=exit;
el('gdSay').onclick=()=>{ aloud=!aloud; el('gdSay').setAttribute('aria-pressed',aloud); el('gdSay').textContent=aloud?'Stop reading':'Read aloud'; speak(); };
el('gdChaps').onclick=e=>{ const c=e.target.dataset.c; if(c!=null) go(steps.findIndex(s=>s.ch===+c)); };
window.addEventListener('keydown',e=>{ if(!kind||e.ctrlKey||e.altKey||e.metaKey) return; if(e.key==='Escape'){ e.preventDefault(); e.stopPropagation(); exit(); return; }
  if(/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)||e.target.id==='timeline') return; const d={ArrowRight:1,ArrowLeft:-1}[e.key]; if(d){ e.preventDefault(); e.stopPropagation(); if(at+d>=0&&at+d<steps.length) go(at+d); } },true);

function fly(lon,lat,z,t){   // in the story the place is moved a little, so that it is not behind the card
  const W=V.W(), H=V.H(), k=Math.min(W,H)*.46*Math.max(1,z)*Math.PI/180; if(!V.isPhone()&&W<1150) lon-=Math.min(25,Math.min(W*.4,200)/k/Math.cos(lat*Math.PI/180)); V.flyTo(lon,lat,z,t); }
async function run(speed,hours,ok){ if(calm.matches) return; await sleep(1900); if(!ok()) return; const t1=S.t+hours*3600; set('speed',String(speed)); V.setPlaying(true); while(ok()&&S.playing&&S.t<t1) await sleep(200); if(ok()&&S.t>=t1) V.setPlaying(false); }
async function stop(s,ok){   // one stop of the story
  if(s.survey){ if(!await survey(s.survey,ok)) return; S.t=T(s.at); if(calm.matches) V.setPlaying(false); V.requestDraw(); return; }
  if(s.unid){ set('unidWin',s.unid); set('unid',true); } if(s.lanes) set('lnOn',true);
  if(s.dens) layer('dens',s.dens).catch(()=>{}); if(s.fish) layer('fish',{sel:s.fish}).catch(()=>{});
  fly(s.lon,s.lat,s.z,T(s.at)); if(s.follow) set('follow',true);
  if(s.eez){ set('ezOn',true); if(await until(()=>V.EZ.sel)&&ok()){ V.EZ.sel.fill(1); V.ezRedo(); } if(!ok()) return; }
  if(s.heat||s.dark!=null){ insOpen(true); if(!await until(()=>V.INS.d)||!ok()) return; insTab(s.heat||'dark'); if(s.dark!=null) V.INS.mark=V.INS.d.dark.items[s.dark]; V.redraw(); }
  if(s.play) await run(s.play[0],s.play[1],ok); }

async function step(s,ok){   // one step of Getting started. On phones the panels are in the menu sheet, which covers the globe: first the control is shown, then its effect
  const sheetStep=V.isPhone()&&s.panel, see=el('gdSee'), sheet=on=>{ V.setMenu(on); target=on?'#'+s.panel:null; place(); see.textContent=on?'See the globe':'See the control'; if(on) el(s.panel).scrollIntoView({block:'start'}); place(); };
  let touched=false; if(s.panel in PANELS) panel(s.panel,true);
  if(sheetStep){ sheet(true); see.hidden=false; see.onclick=()=>{ touched=true; sheet(!el('menuPanel').classList.contains('open')); }; } else target=V.isPhone()&&s.phone||s.sel; place();
  spot.classList.remove('soft'); setTimeout(()=>{ if(ok()) spot.classList.add('soft'); },1800);
  if(s.run) await s.run(ok); if(sheetStep&&!s.stay){ await sleep(3500); if(ok()&&!touched) sheet(false); } }

const DAY='2016-11-07T12:00', TOUR=[
 {title:'Welcome',text:['This walk shows what each part of the viewer does. The yellow frame marks the control; watch the globe to see its effect.','Use <b>Next</b> and <b>Back</b>, or the ← and → keys. <b>Exit</b> or Esc stops at any time, and the viewer goes back to how you had it.'],run(){ V.flyTo(-20,15,1,T(DAY)); }},
 {title:'Play and pause',sel:'#play',text:['Starts and stops the clock. Each dot is a ship heard from the space station, and the dots move as time passes.','The space bar does the same.'],async run(ok){ V.flyTo(-20,15,1,T(DAY)); await sleep(1700); if(ok()) V.setPlaying(true); }},
 {title:'Timeline',sel:'#timeline',text:['Click or drag to go to any day from September 2016 to June 2017. Taller bars mean more position reports.','Blue bars are raw messages, and brown ones come from the project’s processed files. The white marks along the bottom are spectrum surveys.'],async run(ok){ V.startShips(); for(const d of ['2016-10-20','2016-12-15','2017-02-15','2017-05-01']){ if(!ok()) return; S.t=T(d+'T12:00'); V.requestDraw(); await sleep(1300); } }},
 {title:'Speed',sel:'#speed',text:['Sets how fast the clock runs, from real time to one day per second.','It is running at 3 hours per second now.'],async run(ok){ V.flyTo(75,5,1.5,T(DAY)); await sleep(1700); if(ok()){ set('speed','10800'); V.setPlaying(true); } }},
 {title:'Move, zoom and turn',sel:'#zoombox',text:['Drag the globe to turn it. Scroll, pinch or use + and − to zoom. Right-drag, or twist two fingers, to tilt north away from the top.','The compass turns north up again, and ⟲ resets the view.'],async run(ok){ V.flyTo(103.5,2,7,T(DAY)); await sleep(3500); if(ok()) V.flyTo(18,-34,4,null); }},
 {title:'Map style',sel:'#layerBtn',text:['Switches between the Earth from space, detailed satellite pictures and a plain map.','The small picture shows the style you get next.'],async run(ok){ V.flyTo(12,42,5,T(DAY)); for(const v of ['sat','map','earth']){ await sleep(2600); if(!ok()) break; set('surface',v); } if(!ok()&&kind) set('surface','earth'); }},
 {title:'Find a ship',sel:'#search',panel:'search',stay:true,text:['Type a name, MMSI, IMO number or call sign. Pick a result to fly to that ship.','“Maersk” is typed in as an example.'],async run(ok){ V.startShips(); if(await V.needNames()&&ok()) find('MAERSK'); }},
 {title:'Ship card and track',sel:'#info',text:['Clicking a ship opens its card and draws its whole track. The card gives its type, speed, course and where the position came from.','You can limit the track to certain dates or enlarge its position reports.'],async run(ok){ if(!await V.needNames()||!ok()) return; S.t=T(DAY); find('MAERSK'); el('q').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'})); await sleep(300); if(ok()) find(''); }},
 {title:'Vessel type',sel:'#legend',panel:'legend',text:['Shows or hides kinds of ships. The arrow beside each type opens finer types and flag countries.','Only fishing vessels are on now.'],run(){ V.flyTo(-165,52,2.5,T(DAY)); const f=V.CATS.indexOf('Fishing'); setCats(k=>k===f); }},
 {title:'Geofence search',sel:'#fence',panel:'fence',text:['Draw a shape on the globe to list every ship that reported a position inside it, filtered by type, flag, time, name or speed.','The yellow outline is only an example. Your own shapes stay in this browser, and you can share them as a link.'],run(ok){ V.flyTo(18,-36,5,T(DAY)); setTimeout(()=>{ if(ok()) shape(true); },1700); }},
 {title:'Traffic density',sel:'#dens',panel:'dens',text:['A heat map of where each kind of ship was heard most over the whole period.','This is tanker traffic. Pale yellow is the busiest.'],async run(){ V.flyTo(60,5,1.3,T(DAY)); await layer('dens',{pre:0}); }},
 {title:'Fish populations',sel:'#fish',panel:'fish',text:['Shows where common fish species are likely to live: halibut, salmon, tunas, cod and more. This is yellowfin tuna.','It is a computer model by AquaMaps, not a count of fish.'],async run(){ V.flyTo(-150,5,1,T(DAY)); await layer('fish',{sel:['tuna_yellowfin']}); }},
 {title:'GLASS Data Log',sel:'#dlog',panel:'dlog',text:['Positions the team logged without a ship ID, drawn as small squares. Each color is one of the receiver’s eight virtual radios.','They reach back to September 13, 2016, before the ship tracks begin.'],run(){ V.flyTo(-60,15,1,T('2016-09-20T12:00')); set('unidWin','86400'); set('unid',true); }},
 {title:'Spectrum surveys',sel:'#surveys',panel:'surveys',survey:'s18',text:['Recordings of the radio band itself. Picking one jumps to that pass of the space station and plays it in real time.','The colored ribbon and the scrolling waterfall show how busy the ship-tracking channels were. Each recording has its own story and analysis page.'],async run(ok){ if(V.isPhone()) await sleep(3500); if(ok()) await survey('s18',ok); }},
 {title:'Map details',sel:'#mapd',panel:'mapd',text:['Adds cities, state and province outlines, the clouds of the day, and nautical charts when you zoom in near a coast.','Cities and outlines are on now.'],run(){ V.flyTo(-85,38,3.5,T(DAY)); set('mdStates',true); set('mdCities',true); }},
 {title:'Shipping lanes',sel:'#lanes',panel:'lanes',text:['Draws the world’s main shipping lanes. The list flies to chokepoints such as the Panama Canal.'],run(){ V.flyTo(90,8,1.6,T(DAY)); set('lnOn',true); }},
 {title:'EEZ boundaries',sel:'#eez',panel:'eez',text:['An exclusive economic zone is the sea out to 200 nautical miles, where a country has rights over fishing and other resources.','Show them all or pick countries, and gray out the ships outside them.'],run(){ V.flyTo(150,-10,1.4,T(DAY)); set('ezOn',true); }},
 {title:'Watchlist',sel:'#watch',panel:'watch',text:['Pick a country’s zone to list ships there that are on today’s US sanctions list, or that went quiet for days. Matching ships get a ring.','A match means the ship is listed now. It does not mean it was listed, or did anything wrong, in 2016–17.'],async run(ok){ const z=await until(()=>[...el('wlZone').options].find(o=>o.text==='South Africa')); if(z&&ok()) set('wlZone',z.value); }},
 {title:'Insights',sel:'#insPanel',text:['Findings worked out from the data: ships that went dark, seas where signals clashed, and the busiest lanes.','Click a finding to fly to its place and time. This heat map shows the busiest lanes.'],async run(ok){ V.flyTo(40,0,1,T(DAY)); insOpen(true); if(await until(()=>V.INS.d)&&ok()) insTab('lanes'); }},
 {title:'Display options',sel:'#optsRow',panel:'optsRow',text:['Switch between globe and flat map, set how long ship trails are, shade day and night, or follow the space station.','Follow ISS is on now, with 24-hour trails.'],async run(ok){ V.flyTo(0,0,1.5,T(DAY)); set('trail','86400'); await sleep(1700); if(ok()){ set('follow',true); set('speed','300'); V.setPlaying(true); } }},
 {title:'Record a clip',sel:'#recBtn',text:['Saves the globe as a video, an animated GIF or a still picture, with the date and the credits on it.'],run(){ V.flyTo(-20,15,1,T(DAY)); }},
 {title:'Story mode',sel:'#storyBtn',text:['A guided tour of what GLASS collected, what turned up, what went wrong and what the data could be good for.']},
 {title:'Learn more',sel:'#pageLinks',phone:'#aboutBtn',text:['These pages explain the payload, the spectrum surveys and every symbol in the viewer. The <b>Key</b> is the place to look when something is unclear.','That is the whole tour. Press <b>Finish</b> and explore.']}];
return {
  story:()=>V.jsLoad('lib/story.js'+STORYV,'STORY').then(s=>open('story',s.stops,s.chapters,el('storyBtn'))),
  tour:()=>open('tour',TOUR,[],el('guideBtn')) };
};
