"""Generate and validate a packaging study, never a tooling or drilling file."""
import argparse
from itertools import combinations
import json
import struct
from math import sin, cos, pi
from pathlib import Path

import cadquery as cq

W, FRONT, BACK, H = 148, 22, 88, 58
PITCH, Z, RING, LED_D = 26, 30, 22, 12
X = [W/2 + i*PITCH for i in range(-2, 3)]
LED = [(80+RING*cos(i*pi/4), 55+RING*sin(i*pi/4)) for i in range(8)]


def box(x, y, z, dx, dy, dz):
    return cq.Solid.makeBox(dx, dy, dz, (x, y, z))


def disc(x, y, z, radius, height):
    return cq.Solid.makeCylinder(radius, height, (x, y, z))


def shaft(x, y, z, radius, length):
    return cq.Solid.makeCylinder(radius, length, (x, y, z), (0, 1, 0))


def design():
    parts = {}
    assembly = cq.Assembly(name='Carefree_box_space_study')

    def add(name, shape, colour, opacity=1):
        assert shape.isValid() and len(shape.Solids()) == 1, name
        parts[name] = shape
        rgb = [int(colour[i:i+2], 16)/255 for i in (0, 2, 4)]
        assembly.add(shape, name=name, color=cq.Color(*rgb, opacity))

    case = box(0, FRONT, 0, W, BACK-FRONT, H-2).cut(
        box(2, FRONT+2, 2, W-4, BACK-FRONT-4, H))
    for i, x in enumerate(X, 1):
        case = case.cut(shaft(x, FRONT-1, Z, 3.8, 4))
        # Rear box includes solder tails, bend and local tool clearance.
        add('SW%d_body_budget' % i, box(x-10, 24, Z-11, 20, 32, 22),
            'cc5527' if i == 1 else '364b63')
        add('SW%d_bushing' % i, shaft(x, 15, Z, 3.5, 9), '9eacb7')
        # Conservative external occupied space, including the entire lever sweep.
        sweep = box(x-9, 0, Z-10, 18, FRONT, 20).cut(shaft(x, 14, Z, 3.6, 9))
        add('SW%d_sweep' % i, sweep, 'c1cddd', .24)
    case = case.cut(box(32, 85, 4, 22, 4, 14))
    add('housing', case, '9bb5c0', .24)
    lid = box(0, FRONT, H-2, W, BACK-FRONT, 2).cut(
        disc(80, 55, 55, 30.5, 4)).cut(disc(25, 69, 55, 3.5, 4))
    add('lid', lid, 'acbdc9', .23)
    add('light_guide', disc(80, 55, 51, 30, 7), '8ee4e0', .33)
    for i, (x, y) in enumerate(LED, 1):
        add('LED%d' % i, disc(x, y, 45, LED_D/2, 5), 'f2ac31')
    add('MIC_module', box(17, 63.5, 48, 16, 11, 6), 'b74579')
    add('MIC_duct_reserve', disc(25, 69, 54, 3, 4), 'e86899')
    add('carrier_reserve', box(6, 28, 3.4, 136, 56, 1.6), '547e72')
    add('Pico_H_stack', box(32.5, 33, 5, 21, 51, 10), '187e6c')
    add('USB_access', box(33, 84, 5, 20, 4, 12), '4872ba')
    add('power_logic_reserve', box(60, 32, 5, 75, 49, 10), '5d82b4')
    return assembly, parts


def gaps(parts):
    def adjacent(prefix, n):
        return min(parts[prefix(i)].distance(parts[prefix(i+1)]) for i in range(1, n))
    def cross(a, b):
        return min(v.distance(w) for k, v in parts.items() if a in k
                   for j, w in parts.items() if b in j)
    results = dict(switch_adjacent=adjacent(lambda i:f'SW{i}_body_budget', 5),
                   led_adjacent=adjacent(lambda i:f'LED{i}', 8),
                   switch_to_led=cross('body_budget', 'LED'),
                   switch_to_mcu=cross('body_budget', 'Pico'),
                   switch_to_logic=cross('body_budget', 'power_logic'),
                   mic_to_light=cross('MIC_module', 'light_guide'))
    assert min(results.values()) >= 3-1e-6
    return {k: round(v, 3) for k, v in results.items()}


def stress(p):
    # Each larger substitute violates a different constraint.
    led_gap = disc(*LED[0], 45, 7, 5).distance(disc(*LED[1], 45, 7, 5))
    tool_gap = box(X[0]-12, 24, 19, 24, 32, 22).distance(
        box(X[1]-12, 24, 19, 24, 32, 22))
    raised = box(32.5, 33, 5, 21, 51, 15).intersect(p['SW2_body_budget']).Volume()
    plug = box(31, 84, 5, 24, 4, 12).intersect(p['housing']).Volume()
    assert led_gap < 3 and tool_gap < 3 and raised > 0 and plug > 0
    return dict(led_14_gap_mm=round(led_gap, 3), tool_24_gap_mm=round(tool_gap, 3),
                mcu_stack_15_clash_mm3=round(raised, 3), plug_24_clash_mm3=round(plug, 3))


def export_preview(path, asm, parts):
    # CadQuery 2.7 passes numeric coordinates straight through. glTF uses
    # metres, so export separate scaled shapes. Keep STEP and checks in mm.
    preview = cq.Assembly(name=asm.name)
    for name, shape in parts.items():
        preview.add(shape.scale(.001), name=name, color=asm.objects[name].color)
    preview.export(str(path), tolerance=.00005)
    data = path.read_bytes()
    magic, version, length, size, kind = struct.unpack('<4sIII4s', data[:20])
    assert (magic, version, length, kind) == (b'glTF', 2, len(data), b'JSON')
    doc = json.loads(data[20:20+size])
    assert len(doc['meshes']) == len(parts)
    positions = [doc['accessors'][p['attributes']['POSITION']]
                 for mesh in doc['meshes'] for p in mesh['primitives']]
    span = [max(a['max'][i] for a in positions) - min(a['min'][i] for a in positions)
            for i in range(3)]
    assert [round(n*1000, 3) for n in span] == [W, BACK, H], span
    return [round(n, 6) for n in span]


def export(out):
    out.mkdir(parents=True, exist_ok=True)
    asm, parts = design()
    checks = 0
    for (a, u), (b, v) in combinations(parts.items(), 2):
        assert u.intersect(v).Volume() < 1e-6, (a, b)
        checks += 1
    report = dict(scope='Envelope study in mm, NOT production dimensions or tooling',
                  cadquery=cq.__version__, checked_pairs=checks, clashes=0,
                  clearance_mm=gaps(parts), rejected_substitutes=stress(parts))
    path = out/'carefree-box.step'
    asm.export(str(path))
    report['glb_span_m_before_rotation'] = export_preview(out/'carefree-box.glb', asm, parts)
    model = cq.importers.importStep(str(path))
    solids = model.solids().vals()
    assert len(solids) == len(parts) and all(s.isValid() for s in solids)
    assert abs(sum(s.Volume() for s in solids)-sum(p.Volume() for p in parts.values())) < .01
    bounds = cq.Compound.makeCompound(solids).BoundingBox()
    dims = [round(n, 4) for n in (bounds.xlen, bounds.ylen, bounds.zlen)]
    assert dims == [W, BACK, H] and all(a <= b for a, b in zip(dims, (150, 90, 60)))
    report.update(step_roundtrip_solids=len(solids), envelope_mm=dims)
    data = json.dumps(report, indent=2)+'\n'
    (out/'assembly.json').write_text(data, encoding='utf-8')
    print(data, end='')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    export(parser.parse_args().out)
