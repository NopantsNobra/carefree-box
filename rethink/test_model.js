'use strict';
const assert=require('node:assert/strict');
const {Rig, read, valid, limits, defaults, profiles, keys, dbx, envelope}=require('./model');
const make=(overrides={})=>new Rig({...defaults,...overrides});
let count=0;
const equal=(a,b)=>{assert.deepEqual(a,b);count++;};
function send(r,a,f) {const t=r.begin(a,f);return typeof t==='string'?t:r.finish(t);}
const stream=[];
for(const profile of Object.keys(profiles)){
  for(const speed of Object.keys(limits)){
    for(const external of [true,false]){
      for(const a of keys){
        const r=make({profile,speed,external}),t=r.begin(a);
        if(speed==='tiny'&&dbx[a]){equal(t,'failure');equal(r.calls,0);continue;}
        equal(r.begin(a),'busy');
        equal(t.delay,Math.min(limits[speed].latency,1200));
        const s=r.finish(t);
        equal(r.finish(t),'stale');
        if(speed==='stalled'){equal(s,'unknown');equal(r.confirmed,false);continue;}
        equal(s,(a==='restore'||(!external&&['extend','clone'].includes(a)))?'failure':a==='away'?'partial':'success');
        equal(r.calls,1);
      }
    }
  }
}
for(const a of keys){
  const r=make();
  equal(send(r,a,'timeout'),'unknown');equal(r.confirmed,false);equal(r.calls,0);
  equal(send(r,a,'reject'),'failure');equal(r.calls,0);
  send(r,a,'duplicate'); equal(r.calls,1);
  const t=r.begin(a);r.connect(true,true);equal(r.finish(t),'stale');equal(r.calls,1);
  equal(send(r,a,'lost'),'unknown');equal(r.online,false);equal(r.calls,2);
  equal(send(r,a),'offline');r.connect(true);equal(r.confirmed,false);r.sync();equal(r.calls,2);
}
for(const muted of [true,false]){
  const r=make();r.pc.muted=muted;
  send(r,'away');send(r,'away');equal(send(r,'restore'),'partial');equal(r.pc.muted,muted);
  send(r,'mute');r.pc.muted=false;send(r,'restore');equal(r.pc.muted,false);
  send(r,'mute');r.pc.endpoint++;r.pc.muted=false;
  equal(send(r,'restore'),'failure');equal(r.pc.muted,false);
}
for(const cut of ['on','off','unknown','fault']){
  const r=make();r.cut=cut;send(r,'mic');equal(r.cut,cut);equal(r.pc.muted,false);
  send(r,'mute');equal(r.pc.meeting,true);equal(r.cut,cut);
}
const r=make();
for(const a of ['louder','softer']){
  for(let i=0;i<30;i++)send(r,a);
  equal(r.pc.vol,a==='louder'?100:0);
}
equal(r.begin('restart'),'failure'); equal(r.begin('__proto__'),'failure');
equal(valid({...defaults,second:'away'}),false);
equal(read(JSON.stringify(defaults)).cfg,defaults);
equal(read('{"version":1,"mode":"dial"}').cfg.profile,'dial');
for(const raw of ['{','null','{"version":7}','{"version":1,"mode":"constructor"}'])equal(read(raw).note,'recovered');
r.upgrade(false);equal(r.update,'B');r.upgrade(true);equal(r.update,'B');equal(r.cfg,defaults);
const mid=r.begin('mute');equal(r.upgrade(false),false);r.finish(mid);
for(const scenario of ['normal','muted','no-display','changed-output','external-unmute']){
  const d=make({external:scenario!=='no-display'});
  d.pc.muted=scenario==='muted';
  const frames=[];
  for(const a of ['mute','restore','away','restore','extend','clone','internal','restore']){
    if(a==='restore' && scenario==='changed-output'){d.pc.endpoint++;d.pc.muted=false;}
    if(a==='restore' && scenario==='external-unmute') d.pc.muted=false;
    const t=d.begin(a),s=d.finish(t);
    frames.push({action:a,submit:t.frame,applied:d.trace[0].frame,status:s,muted:d.pc.muted,projection:d.pc.projection});
  }
  stream.push({scenario,frames,boot:envelope(1,0,'boot',0,'device.boot')});
}
console.log(JSON.stringify({assertions:count,model_cases:Object.keys(profiles).length*Object.keys(limits).length*2*keys.length,stream}));
