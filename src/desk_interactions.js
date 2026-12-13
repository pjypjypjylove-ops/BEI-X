/* Additive desk interaction layer. Uses the original artwork and coordinate system. */
(()=>{'use strict';
const KEY='beix-desk-effects-v1', reduced=matchMedia('(prefers-reduced-motion: reduce)');
let settings={sound:true,volume:.38,motion:true,blind:0};
try{const v=JSON.parse(localStorage.getItem(KEY)||'null');if(v&&typeof v==='object'){settings.sound=v.sound!==false;settings.motion=v.motion!==false;settings.volume=Number.isFinite(v.volume)?Math.min(1,Math.max(0,v.volume)):.38;settings.blind=[0,1,2].includes(v.blind)?v.blind:0;}}catch{}
function save(){try{localStorage.setItem(KEY,JSON.stringify(settings))}catch{}}
const ns='http://www.w3.org/2000/svg', svg=(tag)=>document.createElementNS(ns,tag), canvas=(w,h)=>{const c=document.createElement('canvas');c.width=w;c.height=h;return c}, ctx=c=>{const x=c.getContext('2d',{willReadFrequently:true});x.imageSmoothingEnabled=false;return x};
let ac=null,lastSound=-Infinity,serial=0,master=null;
const samples=new Map();
// Mechanical impact model: filtered noise, housing resonance and key return.
// No pitched oscillator or repeating musical note. Original synthesis.
function mechanicalSample(rate,group,variant){
 const key=['key','space','wide'].includes(group),space=group==='space',wide=group==='wide';
 let seed=(0x9e3779b9^((variant+1)*0x45d9f3b)^((group.length+1)*0x27d4eb2d))>>>0;
 const rnd=()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296};
 const a=new Float32Array(Math.ceil(rate*(key?.088:group==='wheel'?.020:.036)));
 function band(hz,q){const w=2*Math.PI*Math.min(hz,rate*.42)/rate,alpha=Math.sin(w)/(2*q),d=1+alpha,b=alpha/d,c=-2*Math.cos(w)/d,e=(1-alpha)/d;let x1=0,x2=0,y1=0,y2=0;return x=>{const y=b*(x-x2)-c*y1-e*y2;x2=x1;x1=x;y2=y1;y1=y;return y}}
 function impact(at,level,returning=false){
  const jitter=.94+rnd()*.12;
  const body=band((space?260:wide?410:group==='key'?540:group==='wheel'?1250:1050)*jitter,space?1.05:.85);
  const shell=band((space?960:wide?1250:group==='key'?1650:group==='wheel'?2450:2850)*jitter,1.05);
  const edge=band((key?3500:5100)*jitter,.8);
  const offset=Math.round(at*rate),n=Math.min(a.length-offset,Math.ceil(rate*(key?.034:.018)));
  for(let i=0;i<n;i++){
   const t=i/rate,noise=rnd()*2-1,attack=Math.min(1,t/.00018),end=Math.min(1,(n-i)/(rate*.002));
   const strike=noise*attack*Math.exp(-t/(key?.00155:.00072));
   const low=body(strike),mid=shell(strike),high=edge(strike);
   const tick=(key?.17:.39)*strike;
   a[offset+i]+=level*end*(tick+(key?(returning?.37:.85):.19)*low+(key?.67:.78)*mid+(key?.34:.65)*high);
  }
 }
 impact(.0015,1);
 if(key){impact(.0055+rnd()*.002,space?.27:wide?.21:.13);impact(.043+rnd()*.014,space?.48:.38,true)}
 else if(group!=='wheel')impact(.016+rnd()*.005,.28,true);
 let peak=0;for(const v of a)peak=Math.max(peak,Math.abs(v));
 const gain=(key?.72:.57)/Math.max(.001,peak);for(let i=0;i<a.length;i++)a[i]*=gain;
 return a;
}
function sound(kind='key',code=''){
 if(!settings.sound||settings.volume<=0||document.hidden)return;
 try{
  const AC=window.AudioContext||window.webkitAudioContext;if(!AC)return;
  if(!ac){ac=new AC();master=ac.createDynamicsCompressor();master.threshold.value=-18;master.knee.value=12;master.ratio.value=4;master.attack.value=.002;master.release.value=.045;master.connect(ac.destination)}
  if(ac.state==='suspended')ac.resume().catch(()=>{});
  const now=ac.currentTime;if(now-lastSound<.008)return;lastSound=now;
  const group=kind!=='key'?kind:code==='Space'?'space':/^(Enter|Backspace|Shift|NumpadEnter)/.test(code)?'wide':'key';
  const v=serial++%8,k=group+':'+v;let buffer=samples.get(k);
  if(!buffer){const a=mechanicalSample(ac.sampleRate,group,v);buffer=ac.createBuffer(1,a.length,ac.sampleRate);buffer.getChannelData(0).set(a);samples.set(k,buffer)}
  const src=ac.createBufferSource(),g=ac.createGain();src.buffer=buffer;g.gain.value=settings.volume*(kind==='key'?.48:.39);src.connect(g);g.connect(master);src.start();src.onended=()=>{src.disconnect();g.disconnect()};
 }catch{}
}
const keyMap=new Map(), pressedTimers=new WeakMap();
function pulse(el,kind){if(!el)return;sound(kind,el.dataset.control);el.classList.add('desk-pressed');clearTimeout(pressedTimers.get(el));pressedTimers.set(el,setTimeout(()=>el.classList.remove('desk-pressed'),115));}
function mapFor(name){const b=box(name),el=svg('svg');el.classList.add('desk-hit-map');el.setAttribute('viewBox',`0 0 ${b[2]} ${b[3]}`);el.setAttribute('role','group');el.setAttribute('aria-label',name==='keyboard'?'책상 키보드 개별 키':'책상 마우스 개별 버튼');pos(el,b);el.style.zIndex=String(Number(layers[name].style.zIndex)+1);S.append(el);return el;}
function region(parent,points,label,code,kind){const p=svg('polygon');p.setAttribute('points',points.map(v=>v.join(',')).join(' '));p.classList.add('desk-hit');p.setAttribute('role','button');p.setAttribute('tabindex','0');p.setAttribute('aria-label',label);p.dataset.control=code;parent.append(p);p.addEventListener('click',e=>{e.stopPropagation();pulse(p,kind)});p.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();e.stopPropagation();pulse(p,kind)}});p.addEventListener('contextmenu',e=>e.preventDefault());return p;}
const kb=mapFor('keyboard');
// Visible cap boundaries traced from the 233×53 approved keyboard; no new keyboard art.
const rows=[
 {y:4,h:7,x:[22,35,45,56,66,77,88,99,110,121,132,143,154,165,176,187,199,210,223],codes:['Escape','Digit1','Digit2','Digit3','Digit4','Digit5','Digit6','Digit7','Digit8','Digit9','Digit0','Minus','Equal','Backspace','F1','F2','Insert','Delete']},
 {y:11,h:6,x:[20,35,46,57,68,79,90,101,112,123,134,145,156,167,178,199,211,224],codes:['Tab','KeyQ','KeyW','KeyE','KeyR','KeyT','KeyY','KeyU','KeyI','KeyO','KeyP','BracketLeft','BracketRight','Backslash','Home','PageUp','End']},
 {y:17,h:7,x:[18,36,48,59,70,81,92,103,114,125,136,147,158,169,180,200,212,225],codes:['CapsLock','KeyA','KeyS','KeyD','KeyF','KeyG','KeyH','KeyJ','KeyK','KeyL','Semicolon','Quote','Enter','F3','PageDown','Numpad7','Numpad8']},
 {y:24,h:7,x:[15,39,51,62,73,84,95,106,117,128,139,150,161,172,188,201,213,226],codes:['ShiftLeft','KeyZ','KeyX','KeyC','KeyV','KeyB','KeyN','KeyM','Comma','Period','Slash','ShiftRight','ArrowUp','Numpad4','Numpad5','Numpad6','Numpad9']},
 {y:31,h:8,x:[12,27,39,50,63,135,150,163,177,190,202,215,228],codes:['ControlLeft','MetaLeft','AltLeft','Fn','Space','AltRight','ControlRight','ArrowLeft','ArrowDown','ArrowRight','Numpad0','NumpadEnter']}
];
for(const r of rows)for(let i=0;i<r.x.length-1;i++){const a=r.x[i]+.8,b=r.x[i+1]-.8,code=r.codes[i]||`Row${r.y}-${i}`;const p=region(kb,[[a,r.y+.5],[b,r.y+.5],[b+.6,r.y+r.h-.7],[a-.9,r.y+r.h-.7]],`키 ${code}`,code,'key');keyMap.set(code,p)}
const mouse=mapFor('mouse');
const left=region(mouse,[[2,6],[7,2],[15,1],[20,7],[17,10],[8,13],[3,10]],'마우스 왼쪽 버튼','left','left');
const right=region(mouse,[[20,1],[27,2],[34,8],[25,9],[23,6]],'마우스 오른쪽 버튼','right','right');
const wheel=region(mouse,[[15,1],[18,1],[25,7],[23,9],[17,4]],'마우스 휠 클릭','wheel','wheel');
mouse.addEventListener('wheel',e=>{if(!mouse.contains(e.target))return;e.preventDefault();pulse(wheel,'wheel')},{passive:false});
right.addEventListener('pointerdown',e=>{if(e.button===2){e.preventDefault();pulse(right,'right')}});
document.addEventListener('keydown',e=>{if(e.defaultPrevented||e.repeat||e.isComposing||e.ctrlKey||e.metaKey||e.altKey||document.querySelector('.beix-entrance')||e.target?.closest?.('.desk-hit')||e.target?.matches?.('input[type=password]'))return;if(e.key?.length===1||['Enter','Backspace','Tab','Escape','ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)){const k=keyMap.get(e.code);if(k&&!screen.classList.contains('expand'))pulse(k,'key');else sound('key',e.code)}},false);
// The outer prop remains available for its original accessible name; caps/buttons handle their own clicks.
const originalFx=playClickFx;playClickFx=function(n){if(['keyboard','mouse','blind_cord','shelf_dome','shelf_orrery'].includes(n))return;return originalFx(n)};
// Actual descending slats, textured from a fixed strip of the original wall; preserve window frame and pull cord.
const blind=document.createElement('div');blind.className='desk-blind';blind.setAttribute('aria-hidden','true');pos(blind,[620,51,185,116]);blind.style.zIndex='2';S.insertBefore(blind,cord);const bc=canvas(185,116);blind.append(bc);const bx=ctx(bc);
function paintBlind(){bx.clearRect(0,0,185,116);const wall=layers.background.firstChild;for(let y=0;y<116;y+=6){bx.drawImage(wall,620,38,185,6,0,y,185,6);}bx.fillStyle='#393347';bx.fillRect(0,114,185,2);}
function setBlind(n){settings.blind=n;blind.style.clipPath=`inset(0 0 ${[100,50,0][n]}% 0)`;cordEl.setAttribute('aria-label','블라인드 줄');cordEl.setAttribute('aria-description',['열림','반쯤 닫힘','닫힘'][n]);cordEl.dataset.blind=String(n);save()}
cordEl.addEventListener('click',()=>{if(!editMode&&!preview){setBlind((settings.blind+1)%3);msg('블라인드 · '+['열림','반쯤 닫힘','닫힘'][settings.blind])}});
const load=im=>im.complete&&im.naturalWidth?Promise.resolve():im.decode().catch(()=>{});
load(layers.background.firstChild).then(()=>{if(layers.background.firstChild.naturalWidth)paintBlind()});setBlind(settings.blind);
// Derived pixel animation frames: fixed dome, wings only; fixed stand/outer rings, inner disc only.
function art(name){const el=layers[name],im=el.firstChild,b=box(name),c=canvas(b[2],b[3]);c.className='desk-art-motion';c.hidden=true;c.setAttribute('aria-hidden','true');el.append(c);return {el,im,c,x:ctx(c),w:b[2],h:b[3]}}
const dome=art('shelf_dome'),orrery=art('shelf_orrery');
function polygonMask(w,h,pts){const c=canvas(w,h),x=ctx(c);x.fillStyle='#fff';x.beginPath();pts.forEach(([a,b],i)=>i?x.lineTo(a,b):x.moveTo(a,b));x.closePath();x.fill();return x.getImageData(0,0,w,h).data;}
function copyPixel(dst,di,src,si){for(let k=0;k<4;k++)dst[di+k]=src[si+k]}
function wingsFrames(a){const {w,h,im}=a,source=canvas(w,h),sx=ctx(source);sx.drawImage(im,0,0);const orig=sx.getImageData(0,0,w,h),d=orig.data;
 const shapes=[{cx:25,pts:[[17,12],[20,12],[24,17],[25,20],[25,24],[22,26],[19,25],[17,20]]},{cx:25,pts:[[25,20],[28,15],[32,12],[34,13],[34,17],[32,21],[30,25],[27,26],[25,24]]},{cx:25,pts:[[14,26],[19,26],[23,29],[25,32],[25,38],[22,41],[19,41],[17,38],[17,34],[15,31]]},{cx:25,pts:[[25,33],[29,29],[32,26],[36,26],[36,30],[34,34],[33,37],[33,40],[31,41],[28,41],[26,38]]}];
 const masks=shapes.map(s=>polygonMask(w,h,s.pts));const union=new Uint8Array(w*h);for(const m of masks)for(let i=0;i<w*h;i++)if(m[i*4+3]>128)union[i]=1;
 const frames=[];for(const factor of [1,.82,.60,.38,.60,.82,1]){const c=canvas(w,h),x=ctx(c);x.putImageData(orig,0,0);if(factor===1){frames.push(c);continue}const bg=x.getImageData(0,0,w,h);for(let y=0;y<h;y++)for(let px=0;px<w;px++){const j=y*w+px;if(!union[j])continue;let l=px,r=px;while(l>0&&union[y*w+l])l--;while(r<w-1&&union[y*w+r])r++;const t=r===l?0:(px-l)/(r-l);for(let k=0;k<3;k++)bg.data[j*4+k]=Math.round(d[(y*w+l)*4+k]*(1-t)+d[(y*w+r)*4+k]*t);}
 x.putImageData(bg,0,0);for(let q=0;q<shapes.length;q++){const wing=canvas(w,h),wx=ctx(wing),wd=wx.createImageData(w,h);for(let i=0;i<w*h;i++)if(masks[q][i*4+3]>128)copyPixel(wd.data,i*4,d,i*4);wx.putImageData(wd,0,0);x.save();x.translate(shapes[q].cx,0);x.scale(factor,1);x.translate(-shapes[q].cx,0);x.drawImage(wing,0,0);x.restore()}
 frames.push(c)}return frames;}
function orbitFrames(a){const {w,h,im}=a,source=canvas(w,h),sx=ctx(source);sx.drawImage(im,0,0);const orig=sx.getImageData(0,0,w,h),d=orig.data,cx=29,cy=23,rx=17,ry=17;
 const inner=(x,y)=>((x-cx)/rx)**2+((y-cy)/ry)**2<1;
 // Front metallic orbital ring remains in front of rotating internal spokes.
 const front=(x,y)=>Math.abs(y-(31-.005*(x-10)**2-.065*(x-10)))<=2.7;
 const cleaned=sx.getImageData(0,0,w,h);for(let y=0;y<h;y++)for(let x=0;x<w;x++){if(!inner(x,y)||!front(x,y))continue;let u=y,v=y;while(u>0&&front(x,u))u--;while(v<h-1&&front(x,v))v++;const t=(y-u)/Math.max(1,v-u);for(let k=0;k<3;k++)cleaned.data[(y*w+x)*4+k]=Math.round(d[(u*w+x)*4+k]*(1-t)+d[(v*w+x)*4+k]*t);}
 const frames=[];for(let i=0;i<32;i++){const c=canvas(w,h),x=ctx(c);x.putImageData(orig,0,0);if(i===0){frames.push(c);continue}const out=x.getImageData(0,0,w,h),t=i*Math.PI*2/32,cs=Math.cos(t),sn=Math.sin(t);for(let y=0;y<h;y++)for(let px=0;px<w;px++){if(!inner(px,y)||front(px,y))continue;const dx=px-cx,dy=y-cy,ox=Math.round(cx+dx*cs+dy*sn),oy=Math.round(cy-dx*sn+dy*cs);if(inner(ox,oy)&&ox>=0&&ox<w&&oy>=0&&oy<h)copyPixel(out.data,(y*w+px)*4,cleaned.data,(oy*w+ox)*4)}x.putImageData(out,0,0);frames.push(c)}return frames;}
let wings=[],orbits=[],wingTimer=0,orbitIndex=0;
function showFrame(a,f){if(!f)return;a.x.clearRect(0,0,a.w,a.h);a.x.drawImage(f,0,0);a.c.hidden=false;a.im.style.visibility='hidden'}
function reset(a){a.c.hidden=true;a.im.style.visibility=''}
function motionAllowed(){return settings.motion&&!reduced.matches&&!document.hidden&&!screen.classList.contains('expand')&&!preview&&!editMode;}
function flap(){if(!motionAllowed()||!wings.length)return;clearTimeout(wingTimer);let i=0;function next(){if(!motionAllowed()||i>=wings.length){reset(dome);return}showFrame(dome,wings[i++]);wingTimer=setTimeout(next,90)}next()}
function rotate(){if(!motionAllowed()||!orbits.length){reset(orrery);return}showFrame(orrery,orbits[orbitIndex++%orbits.length]);}
Promise.all([load(dome.im),load(orrery.im)]).then(()=>{if(dome.im.naturalWidth)wings=wingsFrames(dome);if(orrery.im.naturalWidth)orbits=orbitFrames(orrery);});
setInterval(flap,6800);setInterval(rotate,560);dome.el.addEventListener('click',flap);orrery.el.addEventListener('click',rotate);reduced.addEventListener('change',()=>{if(reduced.matches){clearTimeout(wingTimer);reset(dome);reset(orrery)}});document.addEventListener('visibilitychange',()=>{if(document.hidden){clearTimeout(wingTimer);reset(dome);reset(orrery)}});
// Compact, in-scene controls instead of the prototype's external header/footer.
const controls=document.createElement('div');controls.className='desk-shortcuts';const button=(label,fn)=>{const b=document.createElement('button');b.type='button';b.textContent=label;b.addEventListener('click',fn);controls.append(b);return b};button('CRT 확대',()=>{if(power)screen.classList.toggle('expand')});button('전체 화면',async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else if(document.documentElement.requestFullscreen)await document.documentElement.requestFullscreen()}catch{msg('브라우저 전체 화면 미지원')}});S.append(controls);
S.addEventListener('dragstart',e=>{if(e.target instanceof HTMLImageElement&&!e.target.closest('.app'))e.preventDefault()});
function settingsUI(parent){const panel=document.createElement('section');panel.className='panel';const title=document.createElement('h3');title.textContent='데스크 소리 및 움직임';panel.append(title);function checkbox(text,key){const l=document.createElement('label'),i=document.createElement('input');i.type='checkbox';i.checked=settings[key];i.addEventListener('change',()=>{settings[key]=i.checked;save();if(key==='motion'&&!i.checked){clearTimeout(wingTimer);reset(dome);reset(orrery)}});l.append(i,document.createTextNode(' '+text));panel.append(l)}checkbox('키보드·마우스 소리','sound');const l=document.createElement('label'),v=document.createElement('input');l.textContent='소품 소리 볼륨';v.type='range';v.min='0';v.max='1';v.step='.05';v.value=String(settings.volume);v.addEventListener('input',()=>{settings.volume=Number(v.value);save()});l.append(v);panel.append(l);checkbox('나비·천체 장식 움직임','motion');const b=document.createElement('label'),s=document.createElement('select');b.textContent='블라인드';['열림','반쯤 닫힘','닫힘'].forEach((t,i)=>s.add(new Option(t,String(i))));s.value=String(settings.blind);s.addEventListener('change',()=>setBlind(Number(s.value)));b.append(s);panel.append(b);parent.append(panel)}
window.BEIX_DESK={settings:settingsUI};
})();
