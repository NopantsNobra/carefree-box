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
PORT = {'A':-31,'B':-34.5,'C':-34.5,'F':12}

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

# F dimensions are provisional millimetres. Coordinates below refer to the deck,
# not the floor projection. Only the lid slopes. The rear port stays horizontal.
F_TILT=6
F_HEIGHT=30
F_SWITCH=-45
F_DIAL=35
F_KEY=-10

def deck(s):
    return s.rotate((0,0,0),(1,0,0),F_TILT).translate((0,0,F_HEIGHT))

def sloping_shell():
    def trim(w,d,r,z,offset):
        blank=block(0,0,z,w,d,46,r)
        return blank.cut(deck(block(0,0,offset,200,160,60)))
    outer=trim(132,80,10,4.7,0)
    edges=[e for e in outer.Edges() if e.BoundingBox().zmin>20 or e.BoundingBox().zmax<5]
    return outer.fillet(1.75,edges).cut(trim(128,76,8,3,-2.4))

def hybrid(cover,add):
    # One lever on the left. Spindle is separate from the fixed socket.
    x=F_SWITCH
    cover=cover.cut(deck(disk(x,0,-5,4,7)))
    def top(name,part,mat):
        add(name,deck(part),mat)
    top('seal',disk(x,0,0,9,.9,.3).cut(disk(x,0,-1,3,4)),'seam')
    top('bezel',disk(x,0,.9,7.8,2.4,.38).cut(disk(x,0,0,3.4,5)),'aluminium')
    top('socket',disk(x,0,3.3,6,1.7,.36).cut(disk(x,0,2,3.3,5)),'dark')
    top('stem',disk(x,0,3.5,2,10,.18),'silver')
    top('toggle',disk(x,0,13.5,3.7,9.5,1.25),'frost')
    for i,y in enumerate([-13,13]):
        cover=cover.cut(deck(block(F_KEY,y,-5,20,20,8,4)))
        top('well%d'%i,block(F_KEY,y,-3,19.9,19.9,1.65,3.96,.16),'seam')
        top('key%d'%i,block(F_KEY,y,-1.35,18,18,5.35,3.25,1.35),'orange' if i else 'frost')
    top('ridge',block(F_KEY,7.2,4,5.5,1,.5,.49,.22),'orange')
    cover=cover.cut(deck(disk(F_DIAL,0,-5,4.2,8)))
    top('dial_base',disk(F_DIAL,0,0,22,1.2,.44),'seam')
    top('passive_trim',disk(F_DIAL,0,1.2,21.2,.4,.15).cut(disk(F_DIAL,0,1,20.25,1)),'rim')
    top('dial_neck',disk(F_DIAL,0,1.2,16,.8,.2),'orange')
    top('grip',fluted(F_DIAL,2),'aluminium')
    top('crown',disk(F_DIAL,0,12.4,18.61,1.6,.58),'rim')
    return cover

def fluted(x,z):
    outline=[]
    for i in range(96):
        for a,rad in [(0,19),(.46,19),(.72,18.62)]:
            angle=math.tau*(i+a)/96
            outline.append((x+math.cos(angle)*rad,math.sin(angle)*rad))
    grip=cq.Workplane('XY').polyline(outline).close().extrude(10.4).val()
    return grip.translate((0,0,z))

def check_hybrid(S,clashes):
    # Only body envelopes; contacts, harness, mounting posts are not included.
    proxies={'board':block(12,10.5,5,21,51,13),
             'switch':deck(block(F_SWITCH,0,-23,18,24,20.5)),
             'encoder':deck(block(F_DIAL,0,-20,20,20,17.5)),
             'lower':deck(block(F_KEY,-13,-19.5,18,18,16.5)),
             'upper':deck(block(F_KEY,13,-19.5,18,18,16.5))}
    for k,a in proxies.items():
        for n,b in S.items():
            assert not clashes(a,b),(k,n)
    for k,n in combinations(proxies,2):
        assert not clashes(proxies[k],proxies[n]),(k,n)
    # Mechanical observations along the requested throw, not position sensing.
    pivot=deck(cq.Vertex.makeVertex(F_SWITCH,0,5)).Center().toTuple()
    end=tuple(x+d for x,d in zip(pivot,(1,0,0)))
    heights=[]
    for angle in range(-24,25,3):
        for name in ('stem','toggle'):
            moving=S[name].rotate(pivot,end,angle)
            if name=='toggle':
                heights.append(moving.BoundingBox().zmax)
            for k,t in S.items():
                if k not in ('stem','toggle'):
                    assert not clashes(moving,t),(name,angle,k)
    assert max(heights)<54
    # A larger controller would hit the two key bodies. Confirm the detector.
    oversized=block(12,10.5,5,30,51,13)
    assert clashes(oversized,proxies['upper'])
    return dict(tilt_deg=F_TILT, lever_samples=len(heights),
                highest_sample_mm=round(max(heights),2),
                interior_proxies=len(proxies), rejected_board_width_mm=30,
                board_to_key_body_mm=round(proxies['board'].distance(proxies['upper']),2),
                key_gap_mm=round(S['key0'].distance(S['key1']),2),
                dial_to_key_mm=round(min(S['grip'].distance(S[k]) for k in ('key0','key1')),2))


def case(code):
    parts={}
    def add(name,shape,mat):
        assert shape.isValid() and len(shape.Solids())==1,name
        parts[name]=(shape,mat)
    classic=code=='A'
    w,d,h=(148,66,58) if classic else (102,76,24)
    if code=='F': w,d,h=132,80,30
    rear=d/2
    r=7 if classic else 10
    base='dark' if code not in 'CF' else 'seam'
    body='teal' if code in 'CF' else 'shell'
    px=PORT[code]
    for i,(a,b) in enumerate([(-1,-1),(-1,1),(1,-1),(1,1)]):
        add('foot%d'%i, disk(a*(w/2-11),b*(rear-10),0,4.5,1,.32),'pad')
    add('bottom',block(0,0,1,w-1,d-1,3,r-.5,.7),base)
    add('joint',block(0,0,4,w-2,d-2,.7,r-1),'seam')
    cover=sloping_shell() if code=='F' else block(0,0,4.7,w,d,h-4.7,r,1.85).cut(block(0,0,3,w-4,d-4,h-5.2,r-2))
    aperture=face(block(0,0,0,21,13.5,5,2.3),px,rear+1,11.5)
    cover=cover.cut(aperture)
    # Opening and inset represent tool access, not a USB connector footprint.
    insert=face(block(0,0,0,20.7,13.2,2.2,2.2,.18),px,rear-.5,11.5)
    insert=insert.cut(face(block(0,0,0,10,4.2,4,2),px,rear,11.5))
    add('port_trim',insert,base)
    add('port_shadow',face(block(0,0,0,9.95,4.15,.4,2),px,rear-2.6,11.5),'seam')
    add('tongue',face(block(0,0,0,7.6,.9,1.25,.44,.15),px,rear-1.35,11.5),'dim')
    if code=='F':
        cover=hybrid(cover,add)
    elif classic:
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
            add('grip',fluted(23,26),'aluminium')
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
    if code=='F':
        assert span[:2]==[132,80] and 53<=span[2]<54,span
    else:
        assert span==list(TARGET[code]),span
    def bbox(s):
        if s not in boxes:
            boxes[s]=s.BoundingBox()
        return boxes[s]
    def clashes(a,b):
        u=bbox(a)
        v=bbox(b)
        for axis in 'xyz':
            if (getattr(u,axis+'max')<=getattr(v,axis+'min')+1e-6 or
                getattr(v,axis+'max')<=getattr(u,axis+'min')+1e-6):
                return False
        return a.intersect(b).Volume()>1e-6
    for (k,a),(n,b) in combinations(shapes.items(),2):
        assert not clashes(a,b),(code,k,n)
    # 20 mm behind the rear face, only for a straight exit.
    plug=block(PORT[code],(33 if code=='A' else 40 if code=='F' else 38)+10,5.5,19,20,12)
    assert not any(clashes(plug,s) for s in shapes.values())
    checks={}
    if code=='F':
        checks=check_hybrid(shapes,clashes)
    elif code!='A':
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
    data={c:export(out,c) for c in 'FABC'}
    (out/'checks.json').write_text(json.dumps(data,indent=2)+'\n')
