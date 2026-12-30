#!/usr/bin/env python3
"""Reproducible mixed behavioral-SPICE and timing simulation; NOT hardware verification.

Requires libngspice (Ubuntu: libngspice0). No proprietary model files or Python packages.
See hardware/simulation/README.md for explicit models and requirements.
"""
import argparse
import ctypes as C
import ctypes.util
import csv
import itertools
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class Vector(C.Structure):
    _fields_ = [('name', C.c_char_p), ('kind', C.c_int), ('flags', C.c_short),
                ('real', C.POINTER(C.c_double)), ('complex', C.c_void_p),
                ('length', C.c_int)]

class Spice:
    def __init__(self):
        self.lib = C.CDLL(ctypes.util.find_library('ngspice') or 'libngspice.so.0')
        self.messages = []
        callback = C.CFUNCTYPE(C.c_int, C.c_char_p, C.c_int, C.c_void_p)
        self.callback = callback(self.message)
        self.lib.ngSpice_Init.argtypes = [callback] + [C.c_void_p]*6
        self.lib.ngSpice_Circ.argtypes = [C.POINTER(C.c_char_p)]
        self.lib.ngSpice_Command.argtypes = [C.c_char_p]
        self.lib.ngGet_Vec_Info.argtypes = [C.c_char_p]
        self.lib.ngGet_Vec_Info.restype = C.POINTER(Vector)
        self.lib.ngSpice_Init(self.callback, None, None, None, None, None, None)
        self.version = next((m for m in self.messages if 'ngspice-' in m), 'ngspice shared library')

    def message(self, message, ident, data):
        self.messages.append(message.decode(errors='replace'))
        return 0

    def run(self, deck, names):
        self.lib.ngSpice_Command(b'destroy all')
        self.messages.clear()
        lines = deck.strip().splitlines()
        arr = (C.c_char_p*(len(lines)+1))(*[x.encode() for x in lines], None)
        self.lib.ngSpice_Circ(arr)
        self.lib.ngSpice_Command(b'run')
        if any('error:' in m.lower() or 'timestep too small' in m.lower()
               or 'aborted' in m.lower() for m in self.messages):
            raise RuntimeError('\n'.join(self.messages))
        result = {}
        for name in names:
            ptr = self.lib.ngGet_Vec_Info(name.encode())
            if not ptr:
                raise RuntimeError(f'missing {name}: {self.messages}')
            v = ptr.contents
            result[name] = list(v.real[:v.length])
        return result


def switch_deck(position, fault, vdd, rpull):
    # Actual two linked poles per MN24 contact table. 3<->5 is external jumper.
    # On resistance 100 ohm intentionally pessimistic vs gold contact specification.
    # Logic thresholds fixed 2.0V/0.8V for screening, not a logic gate transistor model.
    pairs = {'U': [(2,1),(5,4)], 'M': [(2,3),(5,4)], 'D': [(2,3),(5,6)]}
    contacts = set(pairs[position])
    if fault == 'weld_to_mid':
        contacts = set(pairs['M'])
    wire = lambda name: 1e12 if fault == 'open_' + name else 1.0
    lines = ['SW1 MN24 six-terminal behavioral network', f'Vdd vdd 0 {vdd}',
             f'Rcom vdd p2 {wire("COM")}', f'Rbridge p3 p5 {wire("BRIDGE")}']
    for x,y in [(2,1),(2,3),(5,4),(5,6)]:
        lines.append(f'Rcontact{x}{y} p{x} p{y} {100 if (x,y) in contacts else 1e12}')
    for name,p in [('U',1),('M',4),('D',6)]:
        n = name.lower()
        lines += [f'Rwire{name} p{p} {n} {wire(name)}', f'Rpull{name} {n} 0 {rpull}',
                  f'Rgpio{name} {n} gp{n} 1000', f'Igpio{name} 0 gp{n} 1u']
        if fault == 'short_' + name:
            lines.append(f'Rshort{name} {n} vdd 1')
    lines += ['Bcenter center 0 V=3.3*u(v(m)-2.0)*u(0.8-v(u))*u(0.8-v(d))',
              '.op', '.end']
    return '\n'.join(lines)


def led_deck(cap_uf, limit, pulse_a, frequency, rise_ms, resistance, vdd=5.0, loss=False):
    # Model calibrated to TPS22918's typical 10–90% ramp. Current limit belongs to
    # independent source, not load switch. Foldback below 3.5V is an assumption.
    # 20ms firmware wait before PWM begins. On from 1ms to 81ms.
    full_rise = rise_ms/0.8
    end_ramp = 1+full_rise
    period = 1/frequency
    supply = f'PWL(0 {vdd} 0.081 {vdd} 0.081001 0)' if loss else str(vdd)
    en_end = '0.29 1' if loss else '0.081 1 0.081001 0'
    leak = '10u' if loss else '0'
    # Supply removed while MCU is powered and EN stays asserted. No QOD credit.
    # Conservative: no LED load after source loss, just passive bleed and leakage.
    return f"""LED power branch model
Vdc supply 0 {supply}
Vcmd command 0 PWL(0 0 0.001 0 {end_ramp/1000:.9f} {vdd} 0.081 {vdd} 0.081001 0)
Von en 0 PWL(0 0 0.000999 0 0.001 1 {en_end})
Vpwm pwm 0 PULSE(0 1 0.021 1u 1u {period*0.6:.10f} {period:.10f})
Bfeed supply out I=min({limit},max(0,(min(v(supply),v(command))-v(out))/{resistance}))*u(v(en)-0.5)
Cload out 0 {cap_uf}u
Rbleed out 0 1000
Bqod out 0 I=v(out)/30*u(0.5-v(en))*u(v(supply)-1.0)
Bload out 0 I=({pulse_a}*v(pwm)*u(v(en)-0.5)+0.008)*min(1,max(0,v(out)/3.5))*u(v(supply)-1.0)
Ileak 0 out {leak}
.tran 5u 0.29 0 5u
.end
"""


def mic_deck(cap_uf, supply_loss, leakage_ua, bleed=1000):
    # Equivalent rail only; three I2S paths aggregated as current leakage.
    # The actual 1T45 switching/turnoff over a supply ramp is UNMODELED.
    vin = 'PWL(0 3.3 0.030 3.3 0.030001 0)' if supply_loss else '3.3'
    return f"""MIC rail model - no actual microphone
Vdc supply 0 {vin}
Von en 0 PWL(0 0 0.000999 0 0.001 1 0.030 1 0.030001 0)
Vcmd command 0 PWL(0 0 0.001 0 0.0031 3.3 0.030 3.3 0.030001 0)
Bfeed supply out I=min(0.1,max(0,(min(v(supply),v(command))-v(out))/0.15))*u(v(en)-0.5)
Cload out 0 {cap_uf}u
Rbleed out 0 {bleed}
Bqod out 0 I=v(out)/35*u(0.5-v(en))*u(v(supply)-1.0)
Ileak 0 out {leakage_ua}u
.tran 5u 0.075 0 5u
.end
"""


def summarize_rail(vec, start, end, after, cap=None):
    t, v, i = vec['time'], vec['v(out)'], [-x for x in vec['i(vdc)']]
    on = [p for p,x in enumerate(t) if start <= x <= end]
    off = next(p for p,x in enumerate(t) if x >= after)
    met = {'min_on_V': round(min(v[p] for p in on), 5),
           'peak_input_mA': round(max(i)*1000, 4), 'off_V': round(v[off], 5)}
    if cap is not None:
        met['capacitance_uF'] = cap
    return met


def watchdog(hb, pg, mcu, center, timeout, short_delay, long_delay, single=False):
    """Discrete 1ms event model, including documented CLR-release trigger.
    Dual opposite-edge 1G123, and second supervisor delayed startup inhibition.
    No actual delay circuit, gate hazards, arbitrary pulses or real audio.
    """
    q_r = q_f = -1
    powered_since = None
    prev_clear = False
    prev_hb = False
    en = []
    for t,(h,p,ok,c) in enumerate(zip(hb,pg,mcu,center)):
        if not p:
            powered_since = None
        elif powered_since is None:
            powered_since = t
        clear = powered_since is not None and t-powered_since >= short_delay
        valid = powered_since is not None and t-powered_since >= long_delay
        if not clear:
            q_r = q_f = -1
        else:
            if not prev_clear:
                # TI: CLR release can trigger when A=0 and B=1.
                if h: q_r = t+timeout
                else: q_f = t+timeout
            if h and not prev_hb: q_r = t+timeout
            if not h and prev_hb: q_f = t+timeout
        if single:
            # original one-shot, no separate startup inhibit, illustrates failure.
            en.append(bool(c and ok and clear and t < q_r))
        else:
            en.append(bool(c and ok and valid and t < q_r and t < q_f))
        prev_clear,prev_hb = clear,h
    return en



def pio_cycles():
    # This loop deliberately has four instructions; parse actual delays and side bits.
    # Fail if the implementation changes without keeping this path interpreter current.
    pio = (ROOT/'firmware/pico/ws2812.pio').read_text()
    lines = [x.split(';')[0].strip() for x in pio.splitlines()]
    ops = [x for x in lines if re.match(r'^(out|jmp|nop)\b', x)]
    assert len(ops)==4 and ops[0].startswith('out x, 1') and ops[1].startswith('jmp !x bit_zero')
    assert ops[2].startswith('jmp bitloop') and ops[3].startswith('nop')
    side_delay=[tuple(map(int,re.search(r'side (\d) \[(\d+)\]', x).groups())) for x in ops]
    assert [x[0] for x in side_delay]==[0,1,1,0]
    c=[x[1]+1 for x in side_delay]
    source=(ROOT/'firmware/pico/main.c').read_text()
    hz=float(re.search(r'clock_get_hz\(clk_sys\)/(\d+\.\d+)f',source).group(1))
    periods=[(c[1]/hz,(c[0]+c[3])/hz),((c[1]+c[2])/hz,c[0]/hz)]
    return periods

def din_deck(high, low, resistance, capacitance, vdd=4.7):
    # Simple output resistance + board's 68ohm series, assumed line/input C.
    # Edges at 2ns, no reflections, actual translator drive and PCB SI not modeled.
    period=high+low
    return f"""WS2812B-V5/W DIN RC equivalent
Vdriver source 0 PULSE(0 {vdd} 100n 2n 2n {high-2e-9:.12g} {period:.12g})
Rserial source din {resistance}
Cline din 0 {capacitance}p
Rpull din 0 100k
.tran 0.5n {4*period+100e-9:.12g} 0 0.5n
.end
"""

def pulse_widths(vec, vdd):
    # Conservative measure: only count time guaranteed beyond the datasheet's VIH/VIL.
    t=vec['time']; v=vec['v(din)']
    high=[];low=[];start_h=start_l=None
    for i in range(1,len(t)):
        if v[i]>=.63*vdd and v[i-1]<.63*vdd: start_h=t[i]
        if v[i]<.63*vdd and v[i-1]>=.63*vdd and start_h is not None:
            high.append(t[i]-start_h);start_h=None
        if v[i]<=.7 and v[i-1]>.7: start_l=t[i]
        if v[i]>.7 and v[i-1]<=.7 and start_l is not None:
            low.append(t[i]-start_l);start_l=None
    return min(high)*1e9,max(high)*1e9,min(low)*1e9,max(low)*1e9


def simulate(output, netlists=None, wave=None):
    sp = Spice()
    cases = []
    def check(name, passes, values, expected_failure=False):
        result = 'pass' if (not bool(passes) if expected_failure else bool(passes)) else 'fail'
        cases.append({'case':name, 'result':result,
                      'expected_failure_demonstrated':expected_failure, 'values':values})

    # 3 real lever positions x 10 AS-WIRED conditions, 4 supply/resistance corners.
    # Stuck-to-mid is the explicitly UNRESOLVED mechanical fault.
    for pos, fault, (vdd,rpull) in itertools.product(
        'UMD', ['normal','open_COM','open_BRIDGE','open_U','open_M','open_D',
                 'short_U','short_M','short_D','weld_to_mid'],
        [(3.0,9900),(3.0,10100),(3.6,9900),(3.6,10100)]):
        data=sp.run(switch_deck(pos,fault,vdd,rpull), ['v(u)','v(m)','v(d)','v(center)'])
        u,m,d,out=(data[k][0] for k in ['v(u)','v(m)','v(d)','v(center)'])
        allow=out>2
        # Middle position is allowed only while active line/COM/bridge stays intact
        # and neither outer input conflicts. Inactive-wire opens do not create permission.
        expected=(pos=='M' and fault in ['normal','open_U','open_D','short_M','weld_to_mid'])
        if fault=='weld_to_mid' and pos!='M':
            check(f'sw_{pos}_{fault}_{vdd}_{rpull}',not allow,{'U':u,'M':m,'D':d},True)
        else:
            # Short M in UP/DOWN must conflict with outer line; not authorize.
            check(f'sw_{pos}_{fault}_{vdd}_{rpull}',allow==expected,
                  {'U':round(u,5),'M':round(m,5),'D':round(d,5),'authorize':allow})
    # Historical design: 400mA at 400 Hz with all eight PWM channels aligned.
    samples = {}
    for name,cap,lim,peak,freq,tr,r,vdd,loss,expected_bad in [
      ('old_400mA_47uF',47,.4,.48,400,2.54,.15,5,False,True),
      ('old_400mA_47uF_2kHz',47,.4,.48,2000,2.54,.15,5,False,True),
      ('new_nominal_400Hz',47,.65,.48,400,2.54,.15,5,False,False),
      ('new_nominal_2kHz',47,.65,.48,2000,2.54,.15,5,False,False),
      ('new_corner_400Hz',58,.65,.60,400,2.032,.25,4.85,False,False),
      ('new_corner_2kHz',38,.65,.60,2000,3.048,.25,4.85,False,False),
      ('production_budget_candidate_V5W',58,.408,.36,2000,2.032,.25,4.85,False,False),
      ('new_external_loss',58,.65,.60,400,2.032,.25,4.85,True,False),
      ('single_pixel_100mA',11,.10,.075,400,2.032,.25,4.85,False,False),
      ('old_470uF_QOD',470,.65,.48,400,2.54,.15,5,False,True)]:
        deck=led_deck(cap,lim,peak,freq,tr,r,vdd,loss)
        vec=sp.run(deck,['time','v(out)','i(vdc)'])
        # verify complete transient, not partial integration
        assert vec['time'][-1] >= .289
        met=summarize_rail(vec,.025,.080, .281 if loss else .101,cap)
        met['current_limit_mA']=lim*1000
        met['startup_peak_mA']=round(max(-i for t,i in zip(vec['time'],vec['i(vdc)']) if t<.021)*1000,4)
        met['qod_cap_limit_ok']=cap <= 200
        # A power-good screening floor; 4.5V is a design target, not a WS2812 spec.
        good=met['min_on_V']>=4.5 and met['peak_input_mA']<=lim*1000+.1 and met['off_V']<=.3 and cap<=200
        check(name,good,met,expected_bad)
        if name in ('old_400mA_47uF','new_corner_400Hz','new_external_loss'):
            samples[name]=vec
            if netlists:
                (netlists/f'{name}.cir').write_text(deck)
    # V5/W data sheet V6.1: note T1L >=580ns, unlike some older revisions.
    # Reproduce original code's 875/375ns '1'; demonstrate mismatch.
    periods=pio_cycles()
    old_din=sp.run(din_deck(.875e-6,.375e-6,98,15),['time','v(din)'])
    oh0,oh1,ol0,ol1=pulse_widths(old_din,4.7)
    check('old_PIO_V5W_T1L',ol0>=580 and ol1<=1000,{'T1L_min_ns':round(ol0,3)},True)
    for bit,(high,low) in enumerate(periods):
        for clock,rs,cap in itertools.product([.99,1,1.01],[78,98],[15,100]):
            deck=din_deck(high/clock,low/clock,rs,cap)
            vec=sp.run(deck,['time','v(din)'])
            h0,h1,l0,l1=pulse_widths(vec,4.7)
            lim_h=(220,380) if bit==0 else (580,1000)
            check(f'din_{bit}_{clock}_{rs}_{cap}',h0>=lim_h[0] and h1<=lim_h[1] and l0>=580 and l1<=1000,
                  {'high_min_ns':round(h0,3),'high_max_ns':round(h1,3),'low_min_ns':round(l0,3),'low_max_ns':round(l1,3)})
            if netlists and clock==1 and rs==98 and cap==100: (netlists/f'din_bit{bit}.cir').write_text(deck)
    # 192 bits (8x24) plus >280us reset before 20ms next frame.
    frame_us=192*max(sum(x) for x in periods)*1e6/.99
    check('pio_frame_reset',20000-frame_us>280,{'frame_us':frame_us,'reset_min_us':20000-frame_us})
    # Three paths (up to 10uA each model); 100uA aggregate additional stress.
    for cap,loss,leak in itertools.product([1,10,12],[False,True],[0,30,100]):
        name=f'mic_{cap}uF_loss{loss}_{leak}uA'
        deck=mic_deck(cap,loss,leak)
        vec=sp.run(deck,['time','v(out)','i(vdc)'])
        assert vec['time'][-1]>=.074
        met=summarize_rail(vec,.006,.029,.070 if loss else .035,cap)
        check(name,met['min_on_V']>=3.0 and met['off_V']<=.3,met)
        if name=='mic_12uF_lossTrue_100uA' and netlists:
            (netlists/f'{name}.cir').write_text(deck)
    # Supervisor min/typ/max delay per TPS3808, watchdog timeout engineering range.
    n=800
    normal=[t%20<10 for t in range(n)]
    ones=[True]*n
    zeros=[False]*n
    for timeout,short,long in itertools.product([30,47,70],[12,20,28],[180,300,420]):
        def run(hb,pg=ones,mcu=ones,center=ones,old=False):
            return watchdog(hb,pg,mcu,center,timeout,short,long,old)
        tag=f'{timeout}_{short}_{long}'
        for hb,desc in [(ones,'stuck_high'),(zeros,'stuck_low')]:
            check(f'wd_{desc}_{tag}',not any(run(hb)),{})
        for state in [False,True]:
            h=normal[:600]+[state]*(n-600)
            out=run(h)
            check(f'wd_freeze{state}_{tag}',all(out[long+20:590]) and not any(out[670:]),{})
        out=run(normal,center=ones[:600]+zeros[600:])
        check(f'wd_switch_{tag}',not any(out[600:]) and all(out[long+20:590]),{})
        out=run(normal,mcu=ones[:600]+zeros[600:])
        check(f'wd_mcu_reset_{tag}',not any(out[600:]) and all(out[long+20:590]),{})
        out=run(normal,pg=ones[:500]+zeros[500:520]+ones[520:])
        check(f'wd_brownout_{tag}',not any(out[500:min(n,520+long)]),{})
    old=watchdog(ones,ones,ones,ones,47,20,20,True)
    check('old_watchdog_CLR_release_static_high',not any(old),
          {'first_authorized_ms':next((i for i,v in enumerate(old) if v),None)},True)
    # False positive/abuse boundary: unfiltered pair of edges can pass two one-shots.
    glitches=[600<=t<601 for t in range(n)]
    o=watchdog(glitches,ones,ones,ones,47,20,300,False)
    check('dual_edge_unfiltered_short_glitch',not any(o),
          {'first_authorized_ms':next((i for i,v in enumerate(o) if v),None)},True)
    # Physical RC filter: 33k/100nF, Schmitt trigger threshold bracket.
    # Threshold bracket includes pessimistic +/-5uA input current, and R/C tolerances.
    for supply,tau,leak,threshold in itertools.product([3.0,3.6],[2.6,4.4],[-5,5],[(1.48,1.2),(2.4,.89)]):
        r=33000
        pulse=f"""Heartbeat RC filter
Vhb source 0 PWL(0 0 0.599999 0 0.600 {supply} 0.601 {supply} 0.601001 0)
Rfilter source filt {r}
Cfilter filt 0 {tau/1000/r:.12g}
Iinput 0 filt {leak}u
.tran 0.1m 0.8 0 0.1m
.end
"""
        vec=sp.run(pulse,['time','v(filt)'])
        vmax=max(vec['v(filt)'])
        check(f'hb_glitch_{supply}_{tau}_{leak}_{threshold}',vmax<threshold[0],
              {'peak_V':round(vmax,5),'threshold_V':threshold[0]})
        steady=pulse.replace(f'PWL(0 0 0.599999 0 0.600 {supply} 0.601 {supply} 0.601001 0)',
                              f'PULSE(0 {supply} 0 1u 1u 9.998m 20m)')
        vec=sp.run(steady,['time','v(filt)'])
        # Feed actual ngspice RC waveform into discrete Schmitt + watchdog.
        hb=[];state=False;j=0
        for t in range(n):
            while j+1<len(vec['time']) and vec['time'][j+1]<=t/1000: j+=1
            v=vec['v(filt)'][j]
            state = v>threshold[1] if state else v>=threshold[0]
            hb.append(state)
        o=watchdog(hb,ones,ones,ones,30,28,420,False)
        check(f'hb_valid_{supply}_{tau}_{leak}_{threshold}',all(o[450:]),
              {'filtered_rising_edges':sum(b and not a for a,b in zip(hb,hb[1:]))})
    # A valid-width but isolated pulse still creates bounded authorization.
    # This is not a full frequency-window/safety-certified watchdog.
    long_noise=[600<=t<610 for t in range(n)]
    o=watchdog(long_noise,ones,ones,ones,47,20,300,False)
    check('watchdog_valid_width_spurious_pulse_boundary',not any(o),
          {'first_authorized_ms':next(i for i,x in enumerate(o) if x),'latest_permitted_ms':max(i for i,x in enumerate(o) if x)},True)

    if wave:
        with wave.open('w',newline='',encoding='utf-8') as f:
            writer=csv.writer(f,lineterminator='\n')
            writer.writerow(['scenario','time_ms','rail_V','input_mA'])
            for name,vec in samples.items():
                for i in range(0,len(vec['time']),200):
                    writer.writerow([name,round(vec['time'][i]*1000,4),
                                     round(vec['v(out)'][i],6),round(-vec['i(vdc)'][i]*1000,4)])
    if netlists:
        (netlists/'sw1_normal_mid.cir').write_text(switch_deck('M','normal',3.3,10000)+'\n')
    summary={'evidence_level':'circuit_behavioral_simulation','simulator':sp.version,
             'status':'pass' if all(c['result']=='pass' for c in cases) else 'fail',
             'model_scope':'ngspice DC/linear behavioral transient models + discrete timing model; not vendor macromodel, hardware or UAC',
             'case_count':len(cases),'expected_counterexamples':sum(c['expected_failure_demonstrated'] for c in cases),
             'unresolved_counterexamples':['SW1 mechanical stuck-to-mid cannot be distinguished from actual MID', 'valid-width false heartbeat pulse may briefly authorize; not a frequency-window detector', 'vendor semiconductor power-off transients and actual acoustic capture not modeled'],
             'cases':cases}
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
    for c in cases:
        if c['result']=='fail' or c['case'].startswith(('old_','new_','single_','dual_edge')):
            print(c)
    print(f"{summary['status'].upper()}: {len(cases)} checks including {summary['expected_counterexamples']} expected counterexamples")
    return summary['status']=='pass'


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,default=ROOT/'evidence/verification-bench-simulation.json')
    parser.add_argument('--emit-netlists',type=Path)
    parser.add_argument('--waveforms',type=Path)
    args=parser.parse_args()
    if args.emit_netlists: args.emit_netlists.mkdir(parents=True,exist_ok=True)
    raise SystemExit(not simulate(args.out,args.emit_netlists,args.waveforms))
