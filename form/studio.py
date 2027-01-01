"""Blender 4.3, CPU Cycles. Add illustrative legends to the CAD faces."""
import bpy, bmesh
import json, math, sys
from pathlib import Path
from mathutils import Vector
from math import radians, cos, sin, tau

folder, code, width, samples = sys.argv[sys.argv.index('--')+1:]
folder=Path(folder)
width=int(width)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
scene.render.engine='CYCLES'
scene.cycles.samples=int(samples)
scene.cycles.use_denoising=False
scene.cycles.max_bounces=5
scene.cycles.diffuse_bounces=3
scene.render.resolution_percentage=100
scene.render.resolution_x=width
scene.render.resolution_y=round(width*.75)
scene.view_settings.view_transform='AgX'
scene.view_settings.look='AgX - Medium High Contrast'
scene.world=bpy.data.worlds.new('Sky')
scene.world.use_nodes=True
bg=scene.world.node_tree.nodes['Background']
bg.inputs[0].default_value=(.55,.6,.66,1)
bg.inputs[1].default_value=.45
def color(s):
    return [((int(s[i:i+2],16)/255+.055)/1.055)**2.4 for i in (0,2,4)]+[1]
def obj(name,data):
    o=bpy.data.objects.new(name,data)
    scene.collection.objects.link(o)
    return o
def paint(name,hexvalue):
    m=bpy.data.materials.new(name)
    m.diffuse_color=color(hexvalue)
    m.use_nodes=True
    p=m.node_tree.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value=m.diffuse_color
    metal=name in ('silver','aluminium','rim')
    p.inputs['Metallic'].default_value=.84 if metal else 0
    p.inputs['Roughness'].default_value=.31 if metal else .48
    if name=='lens':
        p.inputs['Emission Color'].default_value=(.12,1,.68,1)
        p.inputs['Emission Strength'].default_value=2
    # Fine matte finish, limited to the studio lighting pass.
    if name in ('shell','teal','frost','orange','dark','rim'):
        nodes=m.node_tree.nodes
        link=m.node_tree.links.new
        noise=nodes.new('ShaderNodeTexNoise')
        coord=nodes.new('ShaderNodeTexCoord')
        noise.inputs['Scale'].default_value=540
        link(coord.outputs['Object'],noise.inputs['Vector'])
        noise.inputs['Detail'].default_value=1.5
        bump=nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value=.19
        bump.inputs['Distance'].default_value=.00065
        link(noise.outputs['Fac'],bump.inputs['Height'])
        link(bump.outputs['Normal'],p.inputs['Normal'])
    return m
source=json.loads((folder/(code+'.json')).read_text())
source['finish']['rim']='adafa9'
mats={name:paint(name,h) for name,h in source['finish'].items()}
def world(p):return Vector(p)*.01

def solid(name,m,pts,tri):
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata([world(p) for p in pts],[],tri)
    bm=bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm,verts=list(bm.verts),dist=.0000008)
    bm.normal_update()
    face_normal=Vector((0,-sin(radians(6)),cos(radians(6))))
    for f in bm.faces:
        # Preserve the planar deck around holes instead of blending into bevels.
        f.smooth=not (code=='F' and name=='cover' and f.normal.dot(face_normal)>.999999)
    for e in bm.edges:
        e.smooth=e.calc_face_angle(1)<.55
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mats[m])
    obj(name,mesh)
for s in source['mesh']:
    solid(*s)

fontfile=Path('/usr/share/fonts/truetype/open-sans/OpenSans-Bold.ttf')
font=bpy.data.fonts.load(str(fontfile)) if fontfile.exists() else bpy.data.fonts[0] if len(bpy.data.fonts) else None
def label(txt,x,y,z,size,ink='dark',tracking=1.12,front=False):
    t=bpy.data.curves.new('ink','FONT')
    if font:t.font=font
    t.body=txt
    t.align_x='CENTER'
    t.align_y='CENTER'
    t.size=size*.01
    t.space_character=tracking
    t.resolution_u=4
    t.materials.append(mats[ink])
    o=obj('ink_'+txt,t)
    o.location=world((x,y,z))
    if front:o.rotation_euler.x=math.pi/2

def ink(points,m='dark',r=.36):
    data=bpy.data.curves.new('mark','CURVE')
    data.dimensions='3D'
    data.bevel_depth=.01*r
    data.bevel_resolution=2
    data.use_fill_caps=True
    path=data.splines.new('POLY')
    path.points.add(len(points)-1)
    for a,p in zip(path.points,points):
        a.co=(*world(p),1)
    data.materials.append(mats[m])
    o=obj('mark',data)
    # Printed stripes lie on the surface, even for thick graphics.
    o.scale.z=.012
    o.location.z=points[0][2]*.01*(1-o.scale.z)
def sym(x,y,kind,height=28):
    def line(pts):
        ink([(x+u,y+v+.6,height+.015) for u,v in pts],'seam',.39)
    if kind=='away':
        line([(1,-3.9),(-4,-3.9),(-4,3.9),(1,3.9)])
        line([(-1.4,0),(4,0)])
        line([(1.4,2.5),(4,0),(1.4,-2.5)])
    if kind=='back':
        line([(-3.8,1.5),(1.25,1.5)]+[(1.25+2.4*sin(i*math.pi/24),-.9+2.4*cos(i*math.pi/24)) for i in range(1,25)]+[(-1.3,-3.3)])
        line([(-1.2,4),(-3.8,1.5),(-1.2,-1)])
    if kind=='mic':
        line([(-1.6,1.5),(-1.6,2.6)]+[(-1.6*cos(i*math.pi/18),2.6+1.6*sin(i*math.pi/18)) for i in range(1,19)]+[(1.6,-.15)])
        line([(-3.5,.8),(-3.5,.3)]+[(-3.5*cos(i*math.pi/22),.3-3.5*sin(i*math.pi/22)) for i in range(1,16)])
        line([(3.1,-1.3),(3.5,.15),(3.5,.8)])
        line([(0,-3.05),(0,-4.4)])
        line([(-4.15,4.15),(4.15,-4.15)])
def brand(x,y,z,m):
    label('CAREFREE',x,y,z,3.6,m,1.26)
    ink([(x-17,y-1.32,z),(x-17,y+1.32,z)],'orange',.58)
    ink([(x-15.3,y-1.32,z),(x-15.3,y+1.32,z)],'orange',.58)
if code=='A':
    brand(-43,-18,58.03,'dark')
    label('BOX   /   05',52,-18,58.03,2.8,'dark')
    for i,(x,name) in enumerate(zip([-52,-26,0,26,52],['VOICE','LIGHT','DESK','CAST','POWER'])):
        label(name,x,-33.88,43,3.3,'frost',1.22,True)
        label('0'+str(i+1),x,-33.88,17,2.8,'orange' if i==0 else 'rim',1.12,True)
    for i in range(12):
        a=i*tau/12
        ink([(6+cos(a)*r,sin(a)*r,58.015) for r in [18.5,20]],'dim',.23)
    for x in [4.4,7.6]:
        ink([(x,-2.6,58.02),(x,2.6,58.02)],'frost',.85)
elif code=='F':
    # Printed marks lie in the sloping face plane, just above the relevant part.
    from mathutils import Matrix
    brand(-34,30,0.025,'frost')
    label('F    /    01',8,30,.025,3.05,'frost')
    label('PRIVACY',-45,-26,.024,3,'frost')
    label('OFF',-59,10,.024,2.65,'frost')
    label('CUT',-59,-10,.024,2.65,'frost')
    label('ARM',-59,0,.024,2.6,'frost')
    for y in [-10,0,10]:
        ink([(-35,y,.024),(-32 if y==0 else -33,y,.024)],'orange' if y==0 else 'rim',.4)
    ink([(-26,-23,.024),(-26,22,.024)],'dim',.18)
    sym(-10,-13,'away',4)
    sym(-10,13,'mic',4)
    ink([(35,11,14.02),(35,16.5,14.02)],'orange',.8)
    for i in range(21):
        a=radians(-40+i*13)
        ink([(35+cos(a)*r,sin(a)*r,.022) for r in (24,26.3 if i%5==0 else 25.15)],'frost',.18)
    label('MEDIA   /   CAST',35,-28,.025,2.8,'frost')
    bpy.context.view_layer.update()
    deck=Matrix.Translation((0,0,.30)) @ Matrix.Rotation(radians(6),4,'X')
    for o in scene.objects:
        if o.type in ('CURVE','FONT'):
            if o.type=='CURVE':
                p=o.data.splines[0].points[0].co
                if p.z>.1: o.name='pointer'
                elif p.z>.03: o.name='markkey1' if p.y>0 else 'markkey0'
                else: o.name='printing'
            else:
                o.name='printing'
            o.matrix_world=deck @ o.matrix_world
else:
    m='dark' if code=='B' else 'frost'
    brand(-22,27,24.025,m)
    if code=='B':label('BOX   /   03',33,27,24.025,2.8,m)
    if code=='B':
        for x,k in zip([-10,13,36],['away','mic','back']):
            sym(x,-4,k)
        for i,x in enumerate([-10,13,36]):
            label('0'+str(i+1),x,-21,24.025,2.9,'dim')
        for y in [-9,-6.5,-4,-1.5,1]:
            ink([(-41,y,24.02),(-35,y,24.02)],'dim',.39)
    if code=='C':
        sym(-10,-12,'away')
        sym(-10,12,'mic')
        ink([(23,11.4,38.02),(23,16.5,38.02)],'orange',.8)
        for i in range(21):
            a=radians(-40+i*13)
            ir=23.6
            outer=ir+(2.1 if i%5==0 else 1)
            ink([(23+cos(a)*r,sin(a)*r,24.02) for r in [ir,outer]],'rim',.19)
        label('PUSH     /     MEDIA',23,-27,24.02,2.65,'rim')
# Export a compact, indexed mesh for offline orbit and glTF.
bpy.ops.object.select_all(action='SELECT')
bpy.context.view_layer.objects.active=next(iter(scene.objects))
bpy.ops.object.convert(target='MESH')
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
bpy.ops.object.select_all(action='DESELECT')
def write_mesh():
    import struct
    by_material={}
    for o in scene.objects:
        if o.type!='MESH':continue
        mesh=o.data
        mesh.calc_loop_triangles()
        material=mesh.materials[0].name
        # Keep movable controls separate without changing the neutral GLB geometry.
        group=''
        if code=='F':
            name=o.name.split('.')[0]
            if name in ('stem','toggle'):group='lever'
            elif name in ('grip','crown','pointer'):group='dial'
            elif name in ('key0','markkey0'):group='white'
            elif name in ('key1','markkey1','ridge'):group='orange'
            elif name=='printing':group='print'
        points,idx,lookup=by_material.setdefault((material,group),([],[],{}))
        if bpy.app.version < (4,1,0):
            mesh.calc_normals_split()
            normals=None
        else:
            normals=mesh.corner_normals
        vertices=mesh.vertices
        for tri in mesh.loop_triangles:
            for vi,li in zip(tri.vertices,tri.loops):
                x,y,z=o.matrix_world@vertices[vi].co
                n=normals[li].vector if normals is not None else mesh.loops[li].normal
                # Metres, Y up. No transforms required in the portable viewer.
                key=struct.pack('<6f',x/10,z/10,-y/10,n.x,n.z,-n.y)
                if key not in lookup:
                    lookup[key]=len(points)
                    points.append(key)
                idx.append(lookup[key])
    chunks=bytearray()
    doc=dict(asset=dict(version='2.0',generator='Carefree Box / Form'),
             scene=0,scenes=[dict(nodes=[0])],nodes=[dict(mesh=0,name='Carefree '+code)],
             meshes=[dict(primitives=[])],materials=[],bufferViews=[],accessors=[])
    for (mat,group),(verts,idx,_) in by_material.items():
        if not idx:continue
        mid=len(doc['materials'])
        doc['materials'].append(dict(name=mat,pbrMetallicRoughness=dict(
           baseColorFactor=color(source['finish'][mat]),metallicFactor=.82 if mat in ('rim','aluminium','silver') else 0,
           roughnessFactor=.33 if mat in ('rim','aluminium','silver') else .51),doubleSided=True))
        offset=len(chunks)
        chunks.extend(b''.join(verts))
        view=len(doc['bufferViews'])
        doc['bufferViews'].append(dict(buffer=0,byteOffset=offset,byteLength=len(verts)*24,byteStride=24,target=34962))
        doc['bufferViews'].append(dict(buffer=0,byteOffset=len(chunks),byteLength=len(idx)*4,target=34963))
        chunks.extend(struct.pack('<%dI'%len(idx),*idx))
        ai=len(doc['accessors'])
        xyz=list(zip(*(struct.unpack_from('<3f',v) for v in verts)))
        doc['accessors'].extend([
             dict(bufferView=view,componentType=5126,count=len(verts),type='VEC3',min=list(map(min,xyz)),max=list(map(max,xyz))),
             dict(bufferView=view,byteOffset=12,componentType=5126,count=len(verts),type='VEC3'),
             dict(bufferView=view+1,componentType=5125,count=len(idx),type='SCALAR')])
        doc['meshes'][0]['primitives'].append(dict(attributes=dict(POSITION=ai,NORMAL=ai+1),indices=ai+2,material=mid,extras=dict(control=group)))
    doc['buffers']=[dict(byteLength=len(chunks))]
    txt=json.dumps(doc,separators=(',',':')).encode()
    txt+=b' '*((-len(txt))%4)
    (folder/(code+'.glb')).write_bytes(struct.pack('<4sIII4s',b'glTF',2,28+len(txt)+len(chunks),len(txt),b'JSON')+
                                      txt+struct.pack('<I4s',len(chunks),b'BIN\0')+chunks)
write_mesh()

bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,-.0001))
bpy.context.object.data.materials.append(paint('backdrop','b1b3ab'))
target=Vector((0,-.05 if code=='A' else 0,.24 if code=='A' else .165 if code=='F' else .116))
def point(o,p):
    o.location=p
    o.rotation_euler=(target-o.location).to_track_quat('-Z','Y').to_euler()
def light(p,size,power,tint):
    l=bpy.data.lights.new('Softbox','AREA')
    l.energy=power
    l.shape='DISK'
    l.size=size
    l.color=tint
    point(obj('Softbox',l),p)
light((-2.6,-2.3,4.2),3.3,235,(1,.955,.87))
light((2.4,-.3,2.8),2.5,65,(.89,.94,1))
light((-.6,3,2.2),2,83,(1,.98,.95))
cam=obj('Camera',bpy.data.cameras.new('Ortho'))
scene.camera=cam
cam.data.type='ORTHO'
cam.data.ortho_scale=2.15 if code=='A' else 1.91 if code=='F' else 1.68
direction=Vector((-.40 if code in 'CF' else .48,-1,.79 if code=='A' else .98))
point(cam,target+direction*4)
scene.render.filepath=str(folder/(code+'.png'))
bpy.ops.render.render(write_still=True)
