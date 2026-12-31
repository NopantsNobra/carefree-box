'use strict';
(() => {
const $=id=>document.getElementById(id), all=q=>Array.from(document.querySelectorAll(q));
const {keys,actions,profiles,defaults,read,Rig}=Lab;
const storageKey='carefree.study.', bank={};
let memory=false;
function load(key) {
  try {return localStorage.getItem(storageKey+key);}
  catch {memory=true; return bank[key]??null;}
}
function save(key,obj) {
  const data=JSON.stringify(obj);bank[key]=data;
  try {localStorage.setItem(storageKey+key,data);}
  catch {memory=true;}
  storage();
}
function storage(){
  $('storage').textContent=memory?'存储受限 · 关闭页面前请导出':'本机保存 · 无网络请求';
}
const initial=read(load('cfg')),rig=new Rig(initial.cfg);
let archive={needs:[],trials:[]};
try {
  const a=JSON.parse(load('history'));
  if(a && Array.isArray(a.needs) && Array.isArray(a.trials)) {
    for(const name of ['needs','trials']) archive[name]=a[name].filter(r=>r && keys.includes(r.action) && typeof r.date==='string' &&
      (name==='needs'?typeof r.method==='string'&&typeof r.friction==='string':
        Object.hasOwn(profiles,r.profile)&&Number.isFinite(r.ms)&&Number.isInteger(r.errors)&&typeof r.result==='string'));
  }
} catch {memory=true;}
if(initial.note==='migrated') save('cfg',rig.cfg);
if(initial.note==='recovered') $('saved').textContent='配置不兼容或损坏，已使用默认值。应用配置后才覆盖旧值。';
let tab='desk', index=0, menu=false, volume=false, trial=null, finished=null;
const selected=()=>keys[index], mode=()=>rig.cfg.profile;
const statuses={ready:'就绪',success:'模拟成功',partial:'部分完成',failure:'失败',pending:'已提交',offline:'离线',unknown:'结果未知'};
const cutNames={unknown:'未验证',off:'假设断开',on:'假设接通',fault:'异常 · 未知'};
function options(id,items){
  for(const value of items) $(id).add(new Option(actions[value],value));
}
for(const id of ['need','target','first','second']) options(id,keys.filter(k=>!['first','second'].includes(id)||k!=='restore'));
function form(){
  for(const id of ['first','second','speed']) $(id).value=rig.cfg[id];
  $('external').checked=rig.cfg.external;
}
function controls(){
  const root=$('controls');root.className=mode();root.replaceChildren();
  volume=false;$('direct').hidden=mode()!=='dial';
  menu=mode()==='dial';index=0;
  if(menu){
    root.innerHTML='<button id="ccw" aria-label="逆时针">−</button><button id="knob" aria-label="按下旋钮确认">按下确认</button><button id="cw" aria-label="顺时针">+</button>';
    $('ccw').onclick=()=>turn(-1);$('cw').onclick=()=>turn(1);$('knob').onclick=go;
    $('knob').onwheel=e=>{e.preventDefault();turn(e.deltaY>0?1:-1);};
  } else {
    const list=mode()==='keyboard'?keys:[rig.cfg.first,rig.cfg.second,'restore'];
    list.forEach((action,i)=>{
      const b=document.createElement('button');
      b.dataset.action=action;
      b.innerHTML='<kbd>'+((i+1)%10)+'</kbd>'+actions[action];
      b.onclick=()=>submit(action);
      root.append(b);
    });
  }
  $('strip').hidden=mode()==='dial';
  $('serial').textContent={keyboard:'A  /  KEYBOARD',keys:'B  /  DIRECT',dial:'C  /  DIAL'}[mode()];
  $('instructions').textContent={
    keyboard:'按 1 至 9 或 0 直达，也可点击。快捷键只在当前页面生效。',
    keys:'按 1、2、3 或点击按键。其余动作用电脑端菜单，M 打开，方向键选择，Enter 确认。',
    dial:'滚轮或方向键选择，按下确认。M 切换音量直调，直调时按下切换播放。'
  }[mode()];
  all('[data-profile]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.profile===mode()));
}
function line(root,label,value){
  const d=document.createElement('div');d.className='fact';
  const l=document.createElement('span'),v=document.createElement('b');
  l.textContent=label;v.textContent=value;d.append(l,v);root.append(d);
}
function render(){
  const p=rig.pc, known=rig.online&&rig.confirmed;
  const shown=v=>known?v:'待读回';
  $('led').textContent=rig.online?'●　已连接':'○　离线';
  $('hint').textContent=menu?'菜单 '+(index+1)+' / '+keys.length:'模拟显示区';
  $('readout').textContent=shown('VOL '+p.vol+'%');
  $('display').textContent=!rig.online?'设备已断开':rig.pending?'等待回执…':menu?actions[selected()]:
    !known?'状态待确认':p.muted?'扬声器已静音':p.meeting?'会议已静音':'桌面就绪';
  $('caption').textContent=menu?'◀ '+actions[keys[(index+keys.length-1)%keys.length]]+'　 /　'+actions[keys[(index+1)%keys.length]]+' ▶':
    '会议 '+shown(p.meeting?'静音':'未静音')+'　·　触点 '+cutNames[rig.cut];
  if($('knob')){
    $('direct').textContent=volume?'回到菜单　M':'直调音量　M';
    $('knob').textContent=volume?'播放 / 暂停':'按下确认';
    $('knob').setAttribute('aria-label',$('knob').textContent);
    $('knob').style.setProperty('--angle',(volume?p.vol*2.7-135:index*360/keys.length)+'deg');
    if(volume && rig.online){
      $('hint').textContent='音量直调';
      $('display').textContent=rig.pending?'等待回执…':shown('音量 '+p.vol+'%');
      $('caption').textContent=shown((p.playing?'播放中':'已暂停')+(p.muted?' · 扬声器仍静音':' · 按下切换播放'));
    }
  }
  const facts=$('facts');facts.replaceChildren();
  line(facts,'扬声器',shown((p.muted?'静音':'有声')+'　'+p.vol+'%'));
  line(facts,'会议软件',shown(p.meeting?'静音':'未静音'));
  line(facts,'麦克风触点',cutNames[rig.cut]);
  line(facts,'屏幕',shown(p.screen));
  line(facts,'投影',shown(actions[p.projection]));
  line(facts,'媒体',shown(p.playing?'播放中':'已暂停'));
  const fb=$('feedback');fb.replaceChildren();
  const b=document.createElement('b');b.textContent=statuses[rig.status];
  fb.append(b,rig.message);
  fb.classList.toggle('warn',['offline','unknown','partial','failure'].includes(rig.status));
  $('connect').textContent=rig.online?'断开连接':'重新连接';
  $('sync').disabled=!rig.online||!!rig.pending;
  $('reboot').disabled=!rig.online;
  $('go').disabled=!menu;
  $('version').textContent=rig.update;
  $('start').textContent=trial?'取消本轮':'开始一轮';
  $('target').disabled=!!trial;
  $('start').disabled=!trial && (!!rig.pending||!rig.online);
  if(tab==='bench') trace();
}
function trace(){
  $('trace').replaceChildren();
  if(!rig.trace.length) $('trace').textContent='尚无通信。先回试用台执行一个动作。';
  for(const t of rig.trace){
    const d=document.createElement('details'),s=document.createElement('summary'),p=document.createElement('pre');
    s.textContent=t.name+'　'+(t.frame.kind||t.frame.id||'');p.textContent=JSON.stringify(t.frame,null,2);
    d.append(s,p);$('trace').append(d);
  }
}
function turn(n){
  if(rig.pending||!rig.online)return;
  if(volume){submit(n>0?'louder':'softer');return;}
  menu=true;index=(index+n+keys.length)%keys.length;render();
}
function go(){if(volume)submit('play');else if(menu)submit(selected());}
function toggleMenu(){
  if(rig.pending)return;
  if(mode()==='dial'){volume=!volume;menu=!volume;}else menu=!menu;
  render();
}
$('direct').onclick=toggleMenu;
$('menu').onclick=toggleMenu;$('go').onclick=go;
$('prev').onclick=()=>turn(-1);$('next').onclick=()=>turn(1);
function history(){save('history',archive);}
function finishTrial(result) {
  if(!finished)return;
  archive.trials.push({...finished,result});history();
  $('trialStatus').textContent=actions[finished.action]+' · '+finished.ms+' ms · 误选 '+finished.errors+' 次 · '+(statuses[result]||result);
  finished=null;if(tab==='journal')journal();
}
function cancel(){
  if(!trial)return;
  finished={...trial,ms:Math.round(performance.now()-trial.begin)};delete finished.begin;
  trial=null;finishTrial('取消');
}
$('start').onclick=()=>{
  if(trial) cancel();
  else{
    if(window.innerWidth>860)document.querySelector('.station').scrollIntoView({block:'start'});
    if(window.innerWidth<=860)document.querySelector('.trial').scrollIntoView({block:'start'});
    trial={date:new Date().toISOString(),action:$('target').value,profile:mode(),begin:performance.now(),errors:0,speed:rig.cfg.speed,
      layout:[rig.cfg.first,rig.cfg.second],startAt:volume?'volume':selected(),fault:$('fault').value,external:rig.cfg.external};
    $('trialStatus').textContent='现在请执行「'+actions[trial.action]+'」，选错只计次。';
  }
  $('start').blur();render();
};
function submit(action){
  if(rig.pending || !rig.online)return;
  if(trial && trial.action!==action){
    trial.errors++;$('trialStatus').textContent='目标「'+actions[trial.action]+'」 · 已误选 '+trial.errors+' 次';return;
  }
  if(trial){
    finished={...trial,ms:Math.round(performance.now()-trial.begin)};delete finished.begin;trial=null;
  }
  const token=rig.begin(action,$('fault').value,performance.now());$('fault').value='none';
  menu=mode()==='dial'&&!volume; render();
  if(typeof token==='string'){finishTrial(token);return;}
  setTimeout(()=>{
    const result=rig.finish(token);if(result==='stale')return;
    finishTrial(result);render();
  },token.delay);
}
function link(on,reboot=false){
  cancel();if(rig.connect(on,reboot))finishTrial('unknown');
  volume=false;menu=mode()==='dial';index=0;render();
}
$('connect').onclick=()=>link(!rig.online);
$('reboot').onclick=()=>link(true,true);
$('sync').onclick=()=>{rig.sync();render();};
$('cut').onchange=()=>{rig.cut=$('cut').value;render();};
document.addEventListener('keydown',e=>{
  if(tab!=='desk'||e.repeat||e.altKey||e.ctrlKey||e.metaKey||e.target.matches('select,input,textarea'))return;
  const k=e.key;
  if(k==='Escape'){cancel();volume=false;menu=mode()==='dial';render();}
  else if(['ArrowRight','ArrowDown','+','='].includes(k))turn(1);
  else if(['ArrowLeft','ArrowUp','-'].includes(k))turn(-1);
  else if(k.toLowerCase()==='m')toggleMenu();
  else if(k==='Enter'&&(menu||volume))go();
  else if(/^\d$/.test(k)&&mode()!=='dial'){
    const list=mode()==='keyboard'?keys:[rig.cfg.first,rig.cfg.second,'restore'];
    const a=list[(Number(k)+9)%10];if(a)submit(a);
  }else return;
  e.preventDefault();
});
function apply(c){
  if(rig.pending||trial) return false;
  if(!Lab.valid(c))return false;
  if(!c.external)rig.pc.projection='internal';
  rig.cfg={...c};save('cfg',rig.cfg);form();controls();render();return true;
}
for(const b of all('[data-profile]')) b.onclick=()=>{
  if(mode()===b.dataset.profile)return;
  if(!apply({...rig.cfg,profile:b.dataset.profile}))$('trialStatus').textContent='请先结束本轮或等待回执。';
  b.blur();
};
$('save').onclick=()=>{
  const c={...rig.cfg,first:$('first').value,second:$('second').value,speed:$('speed').value,external:$('external').checked};
  $('saved').textContent=apply(c)?(memory?'已应用至本次会话':'配置已保存'):'确认两个直达键不同，并等待任务结束。';
};
$('defaults').onclick=()=>{$('saved').textContent=apply(defaults)?'已恢复默认配置':'请等待回执';};
for(const id of ['upgrade','fail','swap','externalMute']) $(id).onclick=()=>{
  if(rig.pending || !rig.online){$('faultMsg').textContent='请等待任务结束并确认已连接';return;}
  if(id==='upgrade'||id==='fail'){rig.upgrade(id==='fail');controls();}
  else{
    if(id==='swap'){rig.pc.endpoint++;rig.pc.muted=false;}
    else rig.pc.muted=!rig.pc.muted;
    rig.confirmed=false;rig.say('ready','模拟电脑已变化 · 请读回');
  }
  $('faultMsg').textContent=rig.message;render();
};
function table(root,labels,rows,empty){
  const t=document.createElement('table');root.replaceChildren();
  if(!rows.length){root.textContent=empty;return;}
  for(const [i,row] of [labels,...rows].entries()){
    const tr=t.insertRow();
    for(const value of row){
      const td=document.createElement(i?'td':'th');td.textContent=value;tr.append(td);
    }
  }
  root.append(t);
}
function medianOf(numbers) {
  const times=numbers.slice().sort((a,b)=>a-b),i=times.length>>1;
  return times.length?(times.length%2?times[i]:Math.round((times[i-1]+times[i])/2)):'—';
}
function journal(){
  const needs=[],stats=[];
  for(const a of keys){
    const list=archive.needs.filter(x=>x.action===a);
    if(list.length) {
      const timed=list.map(x=>x.baselineMs).filter(Number.isFinite);
      needs.push([actions[a],list.length,list.filter(x=>x.friction!=='现有方式够用').length,
        medianOf(timed),list.at(-1).friction]);
    }
    const groups=new Map();
    for(const t of archive.trials.filter(t=>t.action===a)){
      const label=[profiles[t.profile],t.speed,
        t.profile==='keys'&&Array.isArray(t.layout)?t.layout.map(x=>actions[x]).join(' / '):'',
        t.profile==='dial'?(t.startAt==='volume'?'音量直调':'起点 '+actions[t.startAt]):'',
        t.fault && t.fault!=='none'?'故障 '+t.fault:'',t.external===false?'无外屏':''].filter(Boolean).join(' · ');
      if(!groups.has(label))groups.set(label,[]);
      groups.get(label).push(t);
    }
    for(const [label,rows] of groups){
      const times=rows.filter(x=>x.result!=='取消').map(x=>x.ms);
      const tally=k=>rows.filter(x=>x.result===k).length;
      stats.push([actions[a],label,medianOf(times),rows.reduce((s,x)=>s+x.errors,0),
        [tally('success'),tally('partial'),times.length-tally('success')-tally('partial'),tally('取消')].join('/')]);
    }
  }
  table($('needs'),['需求','次数','有困难','原耗时中位数 / ms','最近反馈'],needs,'还没有真实需求记录。');
  table($('stats'),['任务','方式与条件','毫秒','误选','成/部/异/撤'],stats,'试用台的自由练习不会进入计时表。');
  $('undo').disabled=!archive.needs.length;
}
$('record').onclick=()=>{
  const action=$('need').value;
  const time=$('baseline');
  if(!time.reportValidity())return;
  archive.needs.push({date:new Date().toISOString(),action,baselineMs:time.value?Math.round(time.valueAsNumber*1000):null,method:$('method').value,friction:$('friction').value});
  time.value='';$('note').textContent='已记录「'+actions[action]+'」';history();journal();
};
$('undo').onclick=()=>{archive.needs.pop();history();journal();$('note').textContent='已撤销上一条需求';};
$('clear').onclick=()=>{
  if(!confirm('确定清除当前页面保存的全部需求和计时记录？'))return;
  archive={needs:[],trials:[]};history();journal();$('note').textContent='已清除';$('trialStatus').textContent='';
};
$('export').onclick=()=>{
  const data=JSON.stringify({version:1,scope:'manual_needs_and_simulated_trials',config:rig.cfg,...archive},null,2);
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([data],{type:'application/json'}));link.download='carefree-trials.json';
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
for(const b of all('[data-tab]')) b.onclick=()=>{
  if(b.dataset.tab!==tab)cancel();
  tab=b.dataset.tab;
  for(const id of ['desk','journal','bench','plan'])$(id).hidden=id!==tab;
  for(const h of all('nav button'))h.setAttribute('aria-pressed',h.dataset.tab===tab);
  if(tab==='journal')journal();
  if(tab==='bench')form();
  b.blur();render();window.scrollTo(0,0);
};
form();controls();storage();render();
})();
