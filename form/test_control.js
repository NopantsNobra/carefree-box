'use strict';
const assert=require('node:assert/strict'), Panel=require('./control.js');
let n=0;
function eq(a,b){assert.equal(a,b);n++}
const p=new Panel(),r=p.rig;
eq(p.permitted(1000),false);
for(let mask=0;mask<8;mask++){
  for(const power of [false,true])for(const heart of [false,true]){
    const a=new Panel();a.lever('arm',0);
    a.contacts=mask;a.power=power;a.heart=heart;
    eq(a.permitted(350),mask===2&&power&&heart);
  }
}
p.lever('arm',5);
eq(p.permitted(354),false);
p.lever('off',354);eq(p.permitted(500),false);
for(const fault of ['open','conflict','heart','power']){
  p.lever('arm',0);eq(p.permitted(350),true);
  p.fault(fault);eq(p.permitted(400),false);
  p.fault('ok');p.lever('arm',500);eq(p.permitted(900),false);
  p.lever('cut',1000);
}
p.press('orange',false,0);eq(r.pc.meeting,true);
p.lever('arm',0);eq(p.permitted(350),true);eq(r.pc.meeting,true);
p.press('orange',false,500);eq(r.pc.meeting,false);eq(p.permitted(500),true);
p.reconnect();p.press('dial',false,600);eq(r.pc.playing,false);eq(p.permitted(600),false);
p.reconnect();p.press('orange',false,700);eq(r.pc.meeting,false);
p.read();eq(p.permitted(1200),false);
p.turn(1,0);eq(r.pc.vol,47);p.turn(-1,1);eq(r.pc.vol,42);
p.press('dial',true,2);p.turn(1,3);
eq(r.pc.projection,'internal');eq(p.projection(),'扩展');
p.press('dial',false,4);eq(r.pc.projection,'extend');eq(r.pc.playing,false);
p.press('dial',true,5);p.turn(1,6);
p.press('dial',false,5006);eq(r.pc.projection,'extend');eq(r.pc.playing,false);
p.press('dial',true,10);p.press('dial',true,11);eq(p.menu,null);
p.press('dial',false,12);eq(r.pc.playing,true);
r.cfg.external=false;p.press('dial',true,13);p.turn(1,14);p.press('dial',false,15);
eq(r.status,'failure');eq(r.pc.projection,'extend');
p.press('white',true,16);eq(r.pc.muted,true);
p.press('white',false,17);eq(r.pc.screen,'已请求熄屏');
p.press('white',true,18);eq(r.pc.screen,'已请求熄屏');
p.press('white',false,19);eq(r.pc.muted,true);eq(r.pc.screen,'已请求唤醒');
p.press('white',true,20);eq(r.pc.muted,false);
p.press('white',false,21);r.pc.endpoint++;
p.press('white',false,22);eq(r.pc.muted,true);
console.log('F virtual controls passed',n,'checks');
