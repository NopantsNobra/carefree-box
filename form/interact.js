const panel=new FPanel();
let trying=false,held=null,timer,oldHint=$('hint').textContent;
const now=()=>performance.now();
const angle=()=>panel.pos==='cut'?24:panel.pos==='off'?-24:0;
const pad=$('hits'), figure=document.querySelector('figure');
function refresh(){
 if(!trying)return;
 const r=panel.rig,pc=r.pc, menu=panel.menu, known=r.online&&r.confirmed;
 const val=s=>known?s:'未知';
 const details=[
  ['拨杆许可',panel.gate(now())],
  ['会议软件',val(pc.meeting?'静音':'未静音')],
  ['扬声器',val((pc.muted?'静音':'有声')+' · '+pc.vol+'%')],
  ['媒体 / 投影',val((pc.playing?'播放':'暂停')+' · '+Lab.actions[pc.projection])],
  ['显示器',val(pc.screen)]
 ];
 const badge=menu?'投影待选　'+panel.projection()+'　·　按下确认':known?
   '音量 '+pc.vol+'%　·　'+(pc.meeting?'会议静音':'会议未静音'):r.online?'未同步':'离线';
 $('badge').textContent=badge;
 $('status').replaceChildren();
 for(const [tag,label] of [['b',badge],['div',panel.note]]){
   const el=document.createElement(tag);el.textContent=label;$('status').append(el)
 }
 $('readout').replaceChildren();
 for(const [k,v] of details){
   const row=document.createElement('div'),dt=document.createElement('span'),dd=document.createElement('b');
   dt.textContent=k;dd.textContent=v;row.append(dt,dd);$('readout').append(row)
 }
 for(const el of document.querySelectorAll('#consoleF [data-pos]')){
   el.classList.toggle('on',el.dataset.pos===panel.pos);
   el.setAttribute('aria-pressed',el.dataset.pos===panel.pos)
 }
 $('link').textContent=r.online?'断开电脑':'重新连接';
 $('sync').disabled=!r.online;
 draw()
}
function pose(){
 if(!trying)return;
 $('mode').textContent=gl?'点击控件 · 左右拖动旋钮':'材质示意 · 请用下方按键';
 $('hint').textContent='1 / 2 / 3 选拨杆位置，M 会议静音，W 离席或恢复。← → 转动，回车按旋钮。长按 0.7 秒，Esc 取消投影。';
 if(gl){az=0;el=1.10;zoom=1;view='home';canvas.hidden=false;$('shot').hidden=true}
 refresh()
}
function release(){
 held=null;clearTimeout(timer)
}
function toggleTest(on){
 release();panel.cancel();trying=on;
 if(on && choice!=='F')choose('F');
 $('overview').hidden=on;$('consoleF').hidden=!on;$('views').hidden=on||!gl;
 $('hits').hidden=!on||!gl;$('badge').hidden=!on||!gl;
 $('try').classList.toggle('on',on);$('try').textContent=on?'返回外观':'试用 F';
 $('try').setAttribute('aria-pressed',on);
 if(on){paint='auto';locked=false;panel.note='仅模拟 · 试试按键和拨杆';pose()}
 else{$('hint').textContent=oldHint;show('photo')}
}
$('try').onclick=()=>toggleTest(!trying);
$('link').onclick=()=>{panel.reconnect();refresh()};
$('sync').onclick=()=>{panel.read();refresh()};
$('fault').onchange=e=>{panel.fault(e.target.value);refresh()};
$('monitor').onchange=e=>{panel.rig.cfg.external=e.target.checked};
function turn(d){panel.turn(d,now());refresh()}
function execKey(k,long=false){
 if(k==='more'||k==='less')return turn(k==='more'?1:-1);
 if(k==='sound'||k==='cast'){long=true;k=k==='cast'?'dial':'white'}
 panel.press(k,long,now());refresh()
}
for(const b of document.querySelectorAll('[data-pos]')){
 b.onclick=()=>{panel.lever(b.dataset.pos,now());refresh()}
}
function grab(k,x,pointer){
 if(held)return;
 held={k,x,pointer,done:false};
 if(k==='dial'||k==='white')timer=setTimeout(()=>{
   if(held&&!held.done){held.done=true;execKey(k,true)}
 },700);
}
function drop(pointer){
 if(!held||held.pointer!==pointer)return;
 const {done,k}=held;release();if(!done)execKey(k);
}
for(const b of document.querySelectorAll('[data-fn]')){
 const k=b.dataset.fn;
 b.oncontextmenu=e=>e.preventDefault();
 b.onpointerdown=e=>{
   if(e.button!==0||held)return;
   e.preventDefault();b.setPointerCapture(e.pointerId);
   grab(k,e.clientX,e.pointerId)
 };
 b.onpointermove=e=>{
   if(!held||e.pointerId!==held.pointer||k!=='dial')return;
   const delta=e.clientX-held.x;
   if(Math.abs(delta)>=13){
     clearTimeout(timer);held.done=true;held.x=e.clientX;turn(Math.sign(delta))
   }
 };
 b.onpointerup=e=>drop(e.pointerId);
 b.onpointercancel=b.onlostpointercapture=e=>{if(held?.pointer===e.pointerId)release()};
 b.onclick=e=>{if(e.detail===0)execKey(k)};
 if(k==='dial')b.onwheel=e=>{e.preventDefault();turn(-Math.sign(e.deltaY))}
}
window.addEventListener('blur',()=>{release();panel.cancel();refresh()});
window.addEventListener('keydown',e=>{
 if(!trying||e.ctrlKey||e.metaKey||e.altKey||e.target.matches('select,input'))return;
 const key=e.key.toLowerCase(),k={m:'orange',w:'white',enter:'dial'}[key];
 if(!k&&!['1','2','3','arrowleft','arrowright','escape'].includes(key))return;
 e.preventDefault();
 if(e.repeat)return;
 if(k)grab(k,0,key);
 else if(key==='escape'){panel.cancel();panel.note='已取消选择';refresh()}
 else if(key.startsWith('arrow'))turn(key==='arrowright'?1:-1);
 else{panel.lever(['off','arm','cut'][Number(key)-1],now());refresh()}
});
window.addEventListener('keyup',e=>drop(e.key.toLowerCase()));
let lastGate='';
setInterval(()=>{
 if(!trying)return;
 const gate=panel.gate(now());
 if(panel.expire(now())||gate!==lastGate){lastGate=gate;refresh()}
},100);
