/* F control surface. Lab.Rig is the existing virtual host, with no OS access. */
'use strict';
const FPanel=(()=>{
  const sim=typeof module==='undefined'?Lab:require('../rethink/model.js');
  const MODES=['internal','extend','clone'];
  const masks={off:4,arm:2,cut:1};
  class Panel {
    constructor(){
      this.rig=new sim.Rig();
      this.pos='cut'; this.contacts=1; this.heart=true; this.power=true;
      this.armAfter=Infinity; this.menu=null; this.rotation=0;
      this.underAway=null; this.note='就绪 · 当前为模拟操作';
    }
    healthy(){
      return this.rig.online && this.rig.confirmed && this.heart && this.power;
    }
    permitted(now){
      return this.pos==='arm' && this.contacts===2 && this.healthy() && now>=this.armAfter;
    }
    lock(){this.armAfter=Infinity}
    lever(pos,now){
      if(!Object.hasOwn(masks,pos)||pos===this.pos)return;
      this.lock();
      this.pos=pos;
      if(this.contacts!==0 && this.contacts!==7)this.contacts=masks[pos];
      if(pos==='arm' && this.contacts===2 && this.healthy())this.armAfter=now+350;
      this.note='拨杆只影响模拟许可，不改变会议软件静音';
    }
    fault(mode){
      this.lock(); this.cancel();
      this.contacts=mode==='open'?0:mode==='conflict'?7:masks[this.pos];
      this.heart=mode!=='heart';this.power=mode!=='power';
      this.note=mode==='ok'?'故障已清除 · 重新拨入中位才可申请许可':'许可已撤销 · 故障模拟';
    }
    reconnect(){
      this.lock(); this.cancel();
      this.rig.connect(!this.rig.online);
      this.note=this.rig.message;
    }
    read(){
      if(this.rig.sync())this.note=this.rig.message;
    }
    gate(now){
      if(this.contacts!==masks[this.pos])return '触点异常 · 禁止';
      if(!this.heart||!this.power)return '心跳或供电异常 · 禁止';
      if(!this.healthy())return '未同步 · 禁止';
      if(this.pos!=='arm')return this.pos==='off'?'上位 · 禁止':'下位 · 禁止';
      if(this.armAfter===Infinity)return '请离开中位再拨回';
      return this.permitted(now)?'中位 · 模拟许可':'中位 · 等待稳定';
    }
    cancel(){this.menu=null}
    expire(now){
      if(this.menu && now>=this.menu.deadline){
        this.cancel();this.note='选择已超时 · 投影未改变';return true;
      }
      return false;
    }
    turn(delta,now){
      if(this.expire(now)||!this.healthyForPC()||!delta)return;
      const dir=Math.sign(delta);
      this.rotation+=dir*15;
      if(this.menu){
        this.menu.index=(this.menu.index+dir+MODES.length)%MODES.length;
        this.menu.deadline=now+5000;return;
      }
      this.send(dir>0?'louder':'softer',now);
    }
    healthyForPC(){
      if(this.rig.online&&this.rig.confirmed)return true;
      this.note=this.rig.online?'先读回状态，未执行':'离线 · 未执行';return false;
    }
    press(key,long,now){
      if(this.expire(now)&&key==='dial')return;
      if(!this.healthyForPC())return;
      if(key==='dial'){
        if(long){
          if(this.menu){this.cancel();this.note='取消投影选择';return}
          this.menu={index:MODES.indexOf(this.rig.pc.projection),deadline:now+5000};
          this.note='转动选模式，按下确认，5 秒无操作退出';return;
        }
        const a=this.menu?MODES[this.menu.index]:'play';
        this.cancel();this.send(a,now);return;
      }
      this.cancel();
      if(key==='orange'){this.send('mic',now);return}
      if(key!=='white')return;
      const away=this.rig.pc.screen==='已请求熄屏';
      if(long&&away){this.note='离席中 · 短按白键先恢复';return}
      this.send(long?(this.rig.saved?'restore':'mute'):(away?'restore':'away'),now);
    }
    send(action,now){
      // Keep an explicit speaker mute under the temporary leave/return session.
      const r=this.rig,previous=r.saved;
      const nested=action==='away'&&previous&&previous.endpoint===r.pc.endpoint;
      if(nested)r.saved=null;
      const token=r.begin(action,'none',now);
      if(token&&typeof token==='object')r.finish(token);
      if(nested){
        if(r.pc.screen==='已请求熄屏')this.underAway=previous;
        else r.saved=previous;
      }
      if(action==='restore' && this.underAway && !r.saved){
        r.saved=this.underAway;this.underAway=null;
      }
      this.note=r.message;
    }
    projection(){
      return sim.actions[this.menu?MODES[this.menu.index]:this.rig.pc.projection];
    }
  }
  return Panel;
})();
if(typeof module!=='undefined')module.exports=FPanel;
