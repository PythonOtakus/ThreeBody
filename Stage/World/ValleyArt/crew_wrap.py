import bpy,math,pathlib
from mathutils import Vector
root=pathlib.Path(__file__).resolve().parent
b=bpy.ops
b.wm.read_factory_settings(use_empty=True)
head=Vector((0,0,0))
variant=1
meshes=[]
# Fitted folded head wrap with alternating edges, over the exported head.
from math import cos,sin,tau
v=[];faces=[];uv=[]
for j,(r,z) in enumerate([(1.01,.06),(1.09,.065),(1.1,.079),(1.08,.09),(1.12,.094),(1.11,.112),(1.05,.119),(1.02,.148),(.87,.177),(.64,.198),(.36,.211),(.10,.214),(.001,.214)]):
 for i in range(48):
  a=tau*i/48
  v.append(head+Vector((.103*r*cos(a),.118*r*sin(a)+.004,z+min(1.,r*1.4)*(.016*sin(a)+.006*sin(2*a+j*.61)))))
  if j:
   k=(j-1)*48+i;l=(j-1)*48+(i+1)%48
   faces.append((k,l,l+48,k+48))
   uv.extend([((i+x)/48,(j+y)/12) for x,y in [(0,-1),(1,-1),(1,0),(0,0)]])
d=bpy.data.meshes.new('Wrap');d.from_pydata(v,[],faces);d.update()
t=d.uv_layers.new()
for i,x in enumerate(uv):t.data[i].uv=x
for f in d.polygons:f.use_smooth=True
cap=bpy.data.objects.new('Wrap',d);bpy.context.collection.objects.link(cap);d.materials.append(bpy.data.materials.new('DarkHide' if variant else 'Blood'))
meshes.append(cap)
cap.select_set(True)
bpy.context.view_layer.objects.active=cap
cap.name='SM_CrewWrap'
o=cap
b.export_scene.fbx(filepath=str(root/(o.name+'.fbx')),use_selection=True,apply_scale_options='FBX_SCALE_UNITS',axis_forward='-Y',axis_up='Z',use_space_transform=False,mesh_smooth_type='FACE',bake_anim=False,path_mode='STRIP')

