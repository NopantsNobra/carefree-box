"""Feasibility screen for a fallback 3-key module. No order, PCB or real ratings."""
import argparse
from itertools import product, combinations
from pathlib import Path
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))

PINS={'away':2, 'meeting_request':3, 'restore':4}
HEADER={2:4,3:5,4:6,5:7,6:9,7:10,8:11,9:12,10:14,11:15,12:16,
        13:17,14:19,15:20,16:21,17:22,18:24,19:25,20:26,21:27,22:29,
        26:31,27:32,28:34,0:1,1:2}

def rules(pins, rail, pull, series):
    errors=[]
    if set(pins)!=set(PINS) or not set(pins.values())<=set(HEADER): errors.append('missing_or_reserved')
    if len(pins)!=len(set(pins.values())): errors.append('collision')
    if rail!='3V3_OUT': errors.append('unsafe_pullup_domain')
    if pull<9900 or series<990: errors.append('missing_current_limit')
    return errors


def electrical():
    from simulate_bench import Spice
    sp=Spice()
    assert not rules(PINS,'3V3_OUT',10000,1000)
    for pins,rail,rp,rs in [(dict(PINS,restore=2),'3V3_OUT',10000,1000),
                              (dict(PINS,away=23),'3V3_OUT',10000,1000),
                              (PINS,'VBUS',10000,1000),(PINS,'3V3_OUT',0,1000),(PINS,'3V3_OUT',10000,0)]:
        assert rules(pins,rail,rp,rs)
    tests=[]
    for v, pull, series, contact, leak, pf in product((3.135,3.465),(9900,10100),
                (990,1010),(1,100),(-5,5),(50,500)):
        net=f"""Momentary switch, internal pulls disabled
Vrail rail 0 {v}
Rpull rail pin {pull}
Rs pin tip {series}
Ileak pin 0 {leak}u
Cstray pin 0 {pf}p
Vpress ctl 0 PULSE(0 1 100u 10n 10n 200u 1m)
S1 tip 0 ctl 0 contact
.model contact SW(Ron={contact} Roff=1e10 Vt=0.5 Vh=0.1)
.tran 0.2u 410u 0 0.2u
.end
"""
        vec=sp.run(net,['time','v(pin)','i(vrail)'])
        t=vec['time']
        assert t[-1]>.0004
        high=min(x for x,s in zip(vec['v(pin)'],t) if s<.00009 or s>.00035)
        low=max(x for x,s in zip(vec['v(pin)'],t) if .00015<s<.00029)
        peak=-min(vec['i(vrail)'])*1000
        assert high>.8*v and low<.2*v and peak<.4
        tests.append((high,low,peak))
    ma=3*max(x[2] for x in tests)
    # A planning ceiling, NOT a USB current claim. Ignore conversion benefit.
    budget=100
    options={name:round(budget-60-ma-extra,2) for name,extra in
             [('keys',0),('plus_screen',30),('plus_screen_rgb',30+8*36)]}
    assert options['keys']>20 and options['plus_screen']<20 and options['plus_screen_rgb']<0
    return dict(engine=sp.version, pins={k:dict(gp=v,physical=HEADER[v]) for k,v in PINS.items()},
                bad_cases_rejected=5, runs=len(tests),worst_high_V=round(min(x[0] for x in tests),4),
                worst_low_V=round(max(x[1] for x in tests),4),three_key_pullup_peak_mA=round(ma,4),
                assumed_current_remaining_mA=options,
                assumptions='MCU + USB reserved 60mA, ceiling 100mA at input equivalent, reserve target 20mA. Not measured.')


def mechanical(out):
    import cadquery as cq
    def box(x,y,z,w,d,h):
        return cq.Solid.makeBox(w,d,h,(x,y,z))
    B={'floor':box(0,0,0,102,76,2),'module':box(6,21,5,21,51,13),
       'plug_access':box(7,72,5,19,24,12),'wire_channel':box(32,8,5,64,8,8)}
    for i,x in enumerate([41,64,87]):
        B[f'key{i+1}']=box(x-9,25,4,18,18,24)
    # Cover apertures and connector/service slots intentionally oversized.
    case=box(0,0,2,102,76,23).cut(box(2,2,1,98,72,25)).cut(box(5,73,3,23,4,16))
    lid=box(0,0,25,102,76,2)
    for x in (41,64,87):
        lid=lid.cut(box(x-10,24,24,20,20,6))
    B.update(case=case,lid=lid)
    for a,b in combinations(B,2):
        assert B[a].intersect(B[b]).Volume()<1e-6,(a,b)
    def blocked_by(part,name):
        return [k for k,v in B.items() if k!=name and part.intersect(v).Volume()>1e-6]
    assert not blocked_by(B['lid'].translate((0,0,5)),'lid')
    # Lift module straight out after removing lid, unplugging cable and harness.
    swept=box(6,21,5,21,51,50)
    obstacles=[k for k in blocked_by(swept,'module') if k not in ('lid','plug_access')]
    assert not obstacles,obstacles
    assert 'lid' in blocked_by(box(30,23,4,22,22,24),'key1')
    assert 'case' in blocked_by(box(4,72,5,25,24,12),'plug_access')
    asm=cq.Assembly(name='Conditional_key_module')
    for k,v in B.items():
        color=(.15,.45,.40) if k=='module' else (.92,.56,.27) if k.startswith('key') else (.45,.57,.63)
        asm.add(v,name=k,color=cq.Color(*color,.3 if k in ('case','lid') else 1.))
    path=out/'three-key-study.step'
    asm.export(str(path))
    imported=cq.importers.importStep(str(path)).solids().vals()
    assert len(imported)==len(B) and all(x.isValid() for x in imported)
    return dict(solids=len(B),pairs=len(list(combinations(B,2))),collisions=0,
                shell_mm=[102,76,27], with_key_tops_mm=[102,76,28], including_cable_space_mm=[102,96,28],
                key_gap_mm=round(B['key1'].distance(B['key2']),2), rejected=['22mm key','25mm plug'],
                limits='No switch SKU, cable bend, fasteners or pin-stack tolerance validated.')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('kind',choices=['mechanical','electrical'])
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    result=mechanical(args.out) if args.kind=='mechanical' else electrical()
    data=json.dumps(dict(scope='alternative only / procurement paused',**result),indent=2)+'\n'
    (args.out/f'three-key-{args.kind}.json').write_text(data,encoding='utf-8')
    print(data,end='')
