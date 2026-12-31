/* Only virtual state. No network, OS, capture or HID APIs. */
'use strict';
const Lab = (() => {
  const actions = {
    away:'离席', restore:'恢复', mute:'扬声器静音', mic:'会议静音',
    softer:'音量 −', louder:'音量 +', play:'播放 / 暂停',
    extend:'扩展', clone:'复制', internal:'仅电脑'
  };
  const keys = Object.keys(actions);
  const profiles = {keyboard:'快捷键', keys:'三键直达', dial:'旋钮菜单'};
  const limits = {
    normal:{latency:130, bytes:2048, budget:1200},
    slow:{latency:850, bytes:512, budget:1200},
    tiny:{latency:320, bytes:192, budget:1200},
    stalled:{latency:1800, bytes:2048, budget:1200}
  };
  const defaults = {version:2, profile:'keys', first:'away', second:'mic', speed:'normal', external:true};
  const own = (o,k) => typeof k==='string' && Object.prototype.hasOwnProperty.call(o,k);
  const valid = c => c && c.version===2 && own(profiles,c.profile) && own(limits,c.speed) &&
    typeof c.external==='boolean' && keys.includes(c.first) && keys.includes(c.second) &&
    ![c.first,c.second].includes('restore') && c.first!==c.second;
  function read(raw) {
    if (raw===null) return {cfg:{...defaults}, note:'default'};
    try {
      let c=JSON.parse(raw), note='loaded';
      if (c.version===1 && own(profiles,c.mode)) {
        c={...defaults, profile:c.mode}; note='migrated';
      }
      if (valid(c)) return {cfg:Object.fromEntries(Object.keys(defaults).map(k=>[k,c[k]])), note};
    } catch {}
    return {cfg:{...defaults}, note:'recovered'};
  }
  // Candidate actions outside DBX-JSONL-1 never enter the real protocol.
  const dbx = {
    mute:['windows_audio',{action:'set_mute',muted:true,save_previous:true}],
    away:['windows_display',{action:'set_display_power',power:'off',mute:true,save_previous:true}],
    audioOnly:['windows_audio',{action:'restore_audio'}],
    restore:['windows_display',{action:'restore_session',power:'on',restore_audio:true}],
    ...Object.fromEntries(['extend','clone','internal'].map(m=>[m,['windows_projection',{action:'set_projection',mode:m}]]))
  };
  function envelope(boot,seq,action,now,kind='device.task.submit',payload) {
    const [cap,data]=action==='boot' ? ['device_power',{firmware:'study-only'}] : dbx[action];
    const id='lab-'+boot+'-'+seq;
    return {protocol_version:'1.0',project_id:'desk-box-pro-v30',device_id:'dbx-study',
      boot_id:'trial-'+boot,request_id:id,event_id:id+'-'+kind,revision:kind==='device.result.applied'?5:1,
      kind,capability:cap,payload:payload||data,result_source:'unknown',sent_at:null,uptime_ms:now};
  }
  const bytes = f => new TextEncoder().encode(JSON.stringify(f)+'\n').length;
  class Rig {
    constructor(cfg=defaults) {
      if(!valid(cfg)) throw Error('bad config');
      this.cfg={...cfg}; this.seq=0; this.boot=1; this.online=true; this.pending=null;
      this.pc={muted:false,meeting:false,vol:42,playing:false,screen:'未请求',projection:'internal',endpoint:1};
      this.saved=null; this.cut='unknown'; this.seen=new Set(); this.trace=[]; this.calls=0;
      this.status='ready'; this.message='等待操作'; this.confirmed=true; this.update='A';
    }
    say(status,message) { this.status=status; this.message=message; return status; }
    event(name,f) {this.trace.unshift({name,frame:f});this.trace.length=Math.min(this.trace.length,40);}
    connect(on, reboot=false) {
      const lost=this.pending;
      this.pending=null; this.online=on; this.confirmed=false;
      if (on) {
        this.boot++; this.seen.clear();
        this.event('新会话',envelope(this.boot,0,'boot',0,'device.boot'));
        this.say(lost?'unknown':'ready', (reboot?'设备已重启':'连接已恢复')+' · 未重放，待读回');
      } else this.say(lost?'unknown':'offline',lost?'连接中断 · 结果未知':'已断开 · 禁止发送');
      return !!lost;
    }
    sync() {
      if (!this.online || this.pending) return false;
      this.confirmed=true; this.event('读取模拟主机状态',{...this.pc});
      this.say('ready','已读回模拟值 · 屏幕仍需目视确认'); return true;
    }
    upgrade(fail) {
      if(this.pending || !this.online) return false;
      const previous=this.update;
      this.connect(true,true);
      if(fail) this.say('failure','升级中断 · 保留版本 '+previous);
      else {this.update=previous==='A'?'B':'A';this.say('ready','切换至版本 '+this.update+' · 待读回');}
      return true;
    }
    begin(action, fault='none', now=0) {
      if (!own(actions,action)) return this.say('failure','不支持的动作');
      if (!this.online) return this.say('offline','未连接 · 未执行');
      if (this.pending) return 'busy';
      const seq=++this.seq, boot=this.boot, limit=limits[this.cfg.speed];
      const route=action==='restore' && this.pc.screen!=='已请求熄屏'?'audioOnly':action;
      const frame=own(dbx,action)?envelope(boot,seq,route,Math.max(0,Math.floor(now))):
        {lab_only:true,action,request_id:'lab-'+boot+'-'+seq};
      const size=bytes(frame);
      if(size>limit.bytes) {
        this.event('超出收发缓冲',{size,max:limit.bytes});
        return this.say('failure','帧长 '+size+' B 超过 '+limit.bytes+' B，未执行');
      }
      const timeout=fault==='timeout' || limit.latency>limit.budget;
      this.pending={boot,seq,frame,action,route,fault,timeout,delay:timeout?limit.budget:limit.latency};
      this.event(frame.lab_only?'本地演示':'提交',frame);
      this.say('pending','等待模拟主机 · '+size+' B');
      return this.pending;
    }
    execute(a) {
      const p=this.pc;
      const result=(status,msg)=>({status,msg});
      if (a==='mute'||a==='away') {
        if(this.saved && this.saved.endpoint!==p.endpoint) return result('failure','输出设备已变更，未覆盖');
        if(!this.saved) this.saved={endpoint:p.endpoint,muted:p.muted};
        p.muted=true;
        if(a==='away') {
          p.screen='已请求熄屏';
          return result('partial','已静音 · 熄屏待确认，未锁屏');
        }
        return result('success','扬声器已静音 · 用「恢复」还原');
      }
      if(a==='restore') {
        const wake=p.screen==='已请求熄屏';
        if(wake) p.screen='已请求唤醒';
        if(!this.saved || this.saved.endpoint!==p.endpoint)
          return result(wake?'partial':'failure',(wake?'已请求唤醒 · ':'')+(this.saved?'设备已变更，未覆盖':'没有可恢复的状态'));
        const changed=!p.muted;
        if(!changed) p.muted=this.saved.muted;
        this.saved=null;
        return result(wake?'partial':'success',(changed?'保留手动音量状态':'已恢复原静音状态')+(wake?' · 亮屏待确认':''));
      }
      if(['extend','clone','internal'].includes(a)){
        if (a!=='internal'&&!this.cfg.external) return result('failure','找不到外接屏');
        p.projection=a;return result('success','拓扑读回 · '+actions[a]);
      }
      if(a==='mic') {
        p.meeting=!p.meeting;
        return result('success',p.meeting?'会议已静音 · 硬件独立':'会议已解除静音 · 硬件独立');
      }
      if(a==='play') {
        p.playing=!p.playing; return result('success',p.playing?'模拟播放':'模拟暂停');
      }
      p.vol=Math.max(0,Math.min(100,p.vol+(a==='louder'?5:-5)));
      return result('success','音量 '+p.vol+'%'+(p.muted?' · 扬声器仍静音':''));
    }
    finish(token) {
      if(!token || token!==this.pending || token.boot!==this.boot || !this.online) return 'stale';
      this.pending=null;
      const {frame,action,fault,timeout}=token;
      const id=frame.request_id;
      if(timeout){
        this.confirmed=false;this.event('超时',{id});
        return this.say('unknown','回执超时 · 请读回，不自动重试');
      }
      if(fault==='reject') return this.say('failure','主机拒绝 · 未执行');
      const once=()=>{
        if(this.seen.has(id)) return;
        this.seen.add(id); this.calls++;
        return this.execute(action);
      };
      const r=once();
      if(fault==='duplicate'){once();this.event('重复已抑制',{id});}
      if(fault==='lost'){
        this.connect(false);this.event('回传丢失',{id});
        return this.say('unknown','回传中断 · 重连后读回');
      }
      this.confirmed=true;
      this.event('模拟返回',{id,status:r.status,result_source:'software_simulation'});
      if(!frame.lab_only) this.event('设备回执',envelope(this.boot,token.seq,token.route,
        frame.uptime_ms+token.delay,'device.result.applied',{status:r.status}));
      return this.say(r.status,r.msg+(fault==='duplicate'?' · 已去重':''));
    }
  }
  return {actions,keys,profiles,limits,defaults,valid,read,dbx,envelope,bytes,Rig};
})();
if (typeof module!=='undefined') module.exports=Lab;
