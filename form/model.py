"""Carefree Box • external form studies. Axis +Y points to the cable. Units mm."""
from itertools import combinations
from pathlib import Path
import json
import math
import sys
import cadquery as cq

# Each finish is a visual reference, not a material specification.
COLORS = dict(shell='e6e2d7', frost='f7f5ed', teal='234846', dark='263334',
              seam='131e20', pad='252928', orange='ff6627', aluminium='b7b9b7',
              rim='dfded4', lens='98ffdd', dim='566061', silver='bac4c4')
LIMIT = (150,90,60)
TARGET = dict(A=(148,88,58), B=(102,76,28.5), C=(102,76,38))
PORT = {'A':-31,'B':-34.5,'C':-34.5}

def block(x,y,z,w,d,h,r=0,edge=0):
    p=cq.Workplane('XY').box(w,d,h,centered=(True,True,False))
    if r:
        p=p.edges('|Z').fillet(r)
    if edge:
        p=p.edges('not |Z').fillet(edge)
    return p.val().translate((x,y,z))

def disk(x,y,z,r,h,edge=0):
    p=cq.Workplane('XY').circle(r).extrude(h)
    if edge:
        p=p.edges('%Circle').fillet(edge)
    return p.val().translate((x,y,z))

def face(shape,x,y,z):
    return shape.rotate((0,0,0),(1,0,0),90).translate((x,y,z))

def case(code):
    parts={}
    def add(name,shape,mat):
        assert shape.isValid() and len(shape.Solids())==1,name
        parts[name]=(shape,mat)
    classic=code=='A'
    w,d,h=(148,66,58) if classic else (102,76,24)
    rear=d/2
    r=7 if classic else 10
    base='dark' if code!='C' else 'seam'
    body='teal' if code=='C' else 'shell'
    px=PORT[code]
    for i,(a,b) in enumerate([(-1,-1),(-1,1),(1,-1),(1,1)]):
        add('foot%d'%i, disk(a*(w/2-11),b*(rear-10),0,4.5,1,.32),'pad')
    add('bottom',block(0,0,1,w-1,d-1,3,r-.5,.7),base)
    add('joint',block(0,0,4,w-2,d-2,.7,r-1),'seam')
    cover=block(0,0,4.7,w,d,h-4.7,r,1.85).cut(block(0,0,3,w-4,d-4,h-5.2,r-2))
    aperture=face(block(0,0,0,21,13.5,5,2.3),px,rear+1,11.5)
    cover=cover.cut(aperture)
    # Opening and inset represent tool access, not a USB connector footprint.
    insert=face(block(0,0,0,20.7,13.2,2.2,2.2,.18),px,rear-.5,11.5)
    insert=insert.cut(face(block(0,0,0,10,4.2,4,2),px,rear,11.5))
    add('port_trim',insert,base)
    add('port_shadow',face(block(0,0,0,9.95,4.15,.4,2),px,rear-2.6,11.5),'seam')
    add('tongue',face(block(0,0,0,7.6,.9,1.25,.44,.15),px,rear-1.35,11.5),'dim')
    if classic:
        panel=face(block(0,0,0,132,39,.85,4,.32),0,-33,30)
        for i,x in enumerate([-52,-26,0,26,52]):
            hole=face(disk(0,0,0,3.9,7),x,-29,30)
            cover=cover.cut(hole)
            panel=panel.cut(hole)
            def front(label,rad,length,y,mat,f):
                add(label+str(i+1),face(disk(0,0,0,rad,length,f),x,-y,30),mat)
            front('washer',7.45,.95,33.85,'seam',.16)
            front('collar',6.7,2.45,34.8,'aluminium',.35)
            front('socket',5.45,1.55,37.25,'seam',.42)
            front('shaft',2.35,7.2,38.8,'rim',.25)
            front('tip',3.55,9,46,'orange' if i==0 else 'frost',1.25)
        add('plate',panel,'dark')
        # Ring is displayed as lit to explore emphasis. It implies no detected state.
        cover=cover.cut(disk(6,0,54,26.4,6))
        add('light_outer',disk(6,0,55.8,26.25,2.2,.38).cut(disk(6,0,55,24,5)),'dark')
        add('light',disk(6,0,56,24,1.97).cut(disk(6,0,55,22,6)),'lens')
        add('hub',disk(6,0,55.8,22,2.2,.33),'dark')
        for i in range(5):
            x=-56+i*2.35
            cover=cover.cut(disk(x,14,54,.72,6))
            add('grille%d'%i,disk(x,14,55,.7,1.5),'seam')
    else:
        keys=[(-10,-4),(13,-4),(36,-4)] if code=='B' else [(-10,-12),(-10,12)]
        for i,(x,y) in enumerate(keys):
            active=(i==1)
            cover=cover.cut(block(x,y,20,20,20,8,4))
            add('well%d'%i,block(x,y,21.5,19.9,19.9,1.15,3.96,.16),'seam')
            add('key%d'%i,block(x,y,22.65,18,18,5.35,3.25,1.35),'orange' if active else 'frost')
            if active:
                add('ridge',block(x,y-5.8,28,5.5,1,.5,.49,.22),'orange')
        if code=='C':
            cover=cover.cut(disk(23,0,20,4.2,6))
            add('dial_base',disk(23,0,24,21.6,1.2,.42),'seam')
            add('dial_neck',disk(23,0,25.2,16,.8,.2),'orange')
            # Straight flutes, nominal major diameter 38.
            outline=[]
            for i in range(96):
                for a,rad in [(0,19),(.46,19),(.72,18.62)]:
                    angle=math.tau*(i+a)/96
                    outline.append((23+math.cos(angle)*rad,math.sin(angle)*rad))
            flutes=cq.Workplane('XY').polyline(outline).close().extrude(10.4).val()
            add('grip',flutes.translate((0,0,26)),'aluminium')
            add('crown',disk(23,0,36.4,18.61,1.6,.58),'rim')
    add('cover',cover,body)
    return parts

def measure(code,parts):
    shapes={n:s for n,(s,m) in parts.items()}
    boxes={s:s.BoundingBox() for s in shapes.values()}
    span=[round(max(getattr(b,axis+'max') for b in boxes.values())-
                min(getattr(b,axis+'min') for b in boxes.values()),3) for axis in 'xyz']
    assert all(a<=b for a,b in zip(span,LIMIT)),span
    # Tactile ridge included in the key height.
    assert span==list(TARGET[code]),span
    def clashes(a,b):
        u=boxes.get(a) or a.BoundingBox()
        v=boxes.get(b) or b.BoundingBox()
        for axis in 'xyz':
            if (getattr(u,axis+'max')<=getattr(v,axis+'min')+1e-6 or
                getattr(v,axis+'max')<=getattr(u,axis+'min')+1e-6):
                return False
        return a.intersect(b).Volume()>1e-6
    for (k,a),(n,b) in combinations(shapes.items(),2):
        assert not clashes(a,b),(code,k,n)
    # 20 mm behind the rear face, only for a straight exit.
    plug=block(PORT[code],(33 if code=='A' else 38)+10,5.5,19,20,12)
    assert not any(clashes(plug,s) for s in shapes.values())
    checks={}
    if code!='A':
        module=block(-34.5,8.5,5,21,51,13)
        assert not any(clashes(module,s) for s in shapes.values())
        # A possible push switch body, centred, excludes pins and the harness.
        for name,key in shapes.items():
            if name.startswith('key'):
                p=boxes[key].center
                sw=block(p.x,p.y,5,18,18,16.5)
                assert not clashes(module,sw)
                assert not any(clashes(sw,s) for s in shapes.values())
        checks['side_clearance_mm']=round(shapes['key0'].distance(shapes['key1']),3)
        if code=='C':
            checks['dial_to_key_mm']=round(min(shapes['grip'].distance(shapes[k])
                                                for k in ('key0','key1')),3)
            encoder=block(23,0,5,20,20,16.5)
            assert not any(clashes(encoder,s) for s in shapes.values())
    return dict(envelope_mm=span, with_straight_exit_mm=span[1]+20,
                solids=len(shapes),pairs=len(shapes)*(len(shapes)-1)//2,
                intersections=0,**checks)

def export(folder,code):
    parts=case(code)
    result=measure(code,parts)
    asm=cq.Assembly(name='Carefree_'+code)
    meshes=[]
    for name,(s,m) in parts.items():
        rgb=[int(COLORS[m][i:i+2],16)/255 for i in (0,2,4)]
        asm.add(s,name=name,color=cq.Color(*rgb))
        pts,tri=s.tessellate(.03,.28)
        meshes.append([name,m,[[round(x,5) for x in p.toTuple()] for p in pts],tri])
    path=folder/(code+'.step')
    asm.export(str(path))
    imported=cq.importers.importStep(str(path)).solids().vals()
    assert len(imported)==len(parts) and all(s.isValid() for s in imported)
    (folder/(code+'.json')).write_text(json.dumps(dict(finish=COLORS,mesh=meshes)))
    print(code,result,flush=True)
    return result

if __name__=='__main__':
    out=Path(sys.argv[1])
    out.mkdir(exist_ok=True,parents=True)
    data={c:export(out,c) for c in 'ABC'}
    (out/'checks.json').write_text(json.dumps(data,indent=2)+'\n')
