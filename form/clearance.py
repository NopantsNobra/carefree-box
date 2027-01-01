"""Compare F with an optional 4 mm open spacer. No fasteners or wiring model."""
from pathlib import Path
import json
import sys

import cadquery as cq
from model import case, block, deck, COLORS, F_SWITCH, F_DIAL, F_KEY, PORT


def test(out):
    parts=case('F')
    floor=parts['joint'][0]
    # Maintain the relation between board, control panel and USB aperture.
    rise=4
    ring=block(0,0,4.7,130,78,rise,9).cut(block(0,0,4,126,74,5,7))
    assert ring.isValid() and len(ring.Solids())==1
    def bodies(extension):
        def slanted(x,y,w,d,low,high):
            return deck(block(x,y,low-extension,w,d,high-low+extension))
        return {'board':block(PORT['F'],10.5,5-extension,21,51,13+extension),
                'switch':slanted(F_SWITCH,0,18,24,-23,-2.5),
                'upper':slanted(F_KEY,13,18,18,-19.5,-3),
                'lower':slanted(F_KEY,-13,18,18,-19.5,-3),
                'encoder':slanted(F_DIAL,0,20,20,-20,-2.5)}
    # Probe full-width extensions along each module's local downward axis.
    results={}
    extended=bodies(3)
    for name,s in bodies(0).items():
        gap=s.distance(floor)
        r=extended[name]
        bare_collision=r.intersect(floor).Volume()>1e-6
        shifted=r.translate((0,0,rise))
        assert shifted.intersect(ring).Volume()<1e-6
        assert shifted.intersect(floor).Volume()<1e-6
        results[name]={'base_mm':round(gap,3),'raised_mm':round(gap+rise,3),
                       'base_plus_3_clash':bare_collision,
                       'raised_plus_3_clearance_mm':round(shifted.distance(floor),3)}
    assert {n for n,r in results.items() if r['base_plus_3_clash']}=={'board','switch'}
    assert min(v["raised_plus_3_clearance_mm"] for v in results.values())>1
    assembly=cq.Assembly(name='F_optional_spacer')
    parts['spacer']=(ring,'dark')
    for name,(s,material) in parts.items():
        fixed=name.startswith('foot') or name in ('bottom','joint','spacer')
        if not fixed:
            s=s.translate((0,0,rise))
        if name!='spacer':
            assert s.intersect(ring).Volume()<1e-6
        rgb=[int(COLORS[material][i:i+2],16)/255 for i in (0,2,4)]
        assembly.add(s,name=name,color=cq.Color(*rgb))
    path=out/'F-spacer-study.step'
    assembly.export(str(path))
    imported=cq.importers.importStep(str(path)).solids().vals()
    assert len(imported)==len(parts) and all(s.isValid() for s in imported)
    assert max(s.BoundingBox().zmax for s in imported)<58
    data=dict(scope='Optional vertical space only. Assume bottom contacts; no harness, fasteners or bend radius.',
              spacer_mm=rise,extension_mm=3,clearances=results)
    (out/'F-clearance.json').write_text(json.dumps(data,indent=2)+'\n')
    print(data)

if __name__=='__main__':
    test(Path(sys.argv[1]))
