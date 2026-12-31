"""SEN0526 screen. Equivalent rails, static logic, no vendor transient model."""
from itertools import product
from pathlib import Path
import argparse
import json
from simulate_bench import Spice, mic_deck


def rail(spice, value, tol, vin, cap, loss, leakage):
    # Isolate the supply and command substitutions from SPICE timing constants.
    r = value * tol
    net = mic_deck(cap, loss, leakage, r).replace("3.3", str(vin))
    # Worst active DC mic load, intentionally NO help with off discharge.
    net = net.replace(".tran", """Bmic out 0 I=0.001*u(v(en)-0.5)*min(1,max(0,v(out)/1.6))
.tran""")
    vec = spice.run(net, ["time", "v(out)", "i(vdc)"])
    t, v = vec["time"], vec["v(out)"]
    assert t[-1] >= .074
    on = min(x for ts, x in zip(t, v) if .010 <= ts < .029)
    off = max(x for ts, x in zip(t, v) if ts >= (.070 if loss else .035))
    peak = -min(vec["i(vdc)"])*1000
    assert 3.0 <= on <= 3.6 and 0 <= off and peak < 100
    return on, off, peak


def sweep(spice, nominal):
    rows = []
    for tol, vin, cap, loss, leak in product((.99, 1.01), (3.135, 3.3, 3.465),
                                              (8, 10.2, 13), (False, True), (0, 30, 100)):
        on, off, peak = rail(spice, nominal, tol, vin, cap, loss, leak)
        rows.append(dict(factor=tol, vin=vin, uF=cap, lost=loss, uA=leak,
                         on=on, off=off, peak=peak))
    w = max(rows, key=lambda x: x['off'])
    return dict(ohm=nominal, runs=len(rows), fails=sum(r["off"] >= .1 for r in rows),
                max_qod_5ms_mV=round(max(r["off"] for r in rows if not r["lost"])*1000, 3),
                max_loss_40ms_mV=round(max(r["off"] for r in rows if r["lost"])*1000, 3),
                max_start_mA=round(max(r["peak"] for r in rows), 3),
                min_on_V=round(min(r["on"] for r in rows), 5),
                bleed_at_3V3_mA=round(3300/nominal, 3),
                worst_case={k:w[k] for k in ('factor','vin','uF','lost','uA')})


def check():
    sp = Spice()
    cases = [sweep(sp, r) for r in (1000, 680, 560)]
    # Regression: a weak bleed can pass the previous 0.3V screen but fail AXC.
    assert cases[0]['fails'] and cases[0]['max_loss_40ms_mV'] < 300
    assert cases[1]['fails'] and not cases[2]['fails']
    enabled = []
    for u, m, d, ok, qr, qf, valid, pg in product((0, 1), repeat=8):
        en = ((not u) and m and (not d)) and (qr and qf and valid) and ok
        noe = not (en and pg)
        if not noe:
            enabled.append([u, m, d, ok, qr, qf, valid, pg])
    assert enabled == [[0,1,0,1,1,1,1,1]]
    # Full-temperature static worst case for the switched rail's supervisor.
    # This is an additional supervisor, not a change to watchdog supervision.
    rise = {part:round(vit*1.015*1.025, 5) for part, vit in
            (("TPS3808G33", 3.07), ("TPS3808G30", 2.79))}
    assert rise['TPS3808G30'] < cases[-1]['min_on_V'] < rise['TPS3808G33']
    # MSM261S4030H0R rev 1.7 lists two different VOL bounds without
    # an unambiguous loading condition. Keep both, never select by optimism.
    margins = {str(f):round(.8 - f*3.3, 3) for f in (.1, .3)}
    assert margins["0.3"] < 0 < margins["0.1"]
    return dict(sd_low_margin_V_at_3V3_by_VOL_fraction=margins,
                evidence_level="circuit_behavioral_simulation", engine=sp.version,
                scope="SEN0526 switched rail only. Not IC ramp behavior, audio or hardware proof.",
                off_limit_mV_strict=100, cases=cases, max_release_budget_V=rise,
                permitted_states_U_M_D_OK_Qr_Qf_VALID_PG=enabled,
                unresolved=["SD low-level margin requires vendor clarification or redesign",
                            "Main 3V3 G33 supervision may inhibit startup at low input",
                            "Physical ramps, timing, faults, leakage and acoustic tests required"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    report = json.dumps(check(), indent=2, ensure_ascii=False) + "\n"
    if args.out:
        args.out.write_text(report, encoding="utf-8")
    print(report, end="")
