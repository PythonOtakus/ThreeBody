from pathlib import Path
import bpy,math,random
from math import pi,sin,cos
root=Path(__file__).parent
bpy.ops.wm.read_factory_settings(use_empty=True)
mats=[bpy.data.materials.new('M_Palace_'+x) for x in ['Floor','Basalt','Bronze','Aged','Tunnel']]
random.seed(414)
vertices=[];faces=[];slots=[]
def piece(r1,r2,z0,z1,a,b,mat):
 n=len(vertices)
 for z in [z0,z1]:
  for angle,r in [(a,r1),(a,r2),(b,r2),(b,r1)]:
   vertices.append((r*cos(angle),r*sin(angle),z))
 for face in [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]:
  faces.append(tuple(n+i for i in face));slots.append(mat)
def course(inner,outer,z0,z1,count,offset,ms):
 for j in range(count):
  a=(j+offset)*pi*2/count
  gap=.004/outer
  piece(inner,outer,z0,z1,a+gap,a+2*pi/count-gap,random.choice(ms))
for j in range(11):
 r=11-j
 count=max(12,int(2*pi*r/1.15))
 course(max(.018,r-1.05),r,-.32,.0,count,random.random(),[0,0,0,3,1])
for j in range(9):
 course(9.6,11.0+j*.04,-.82-j*.51,-.32-j*.51,48,j*.5,[1,1,3,4])
for r in [1.3,2.6,4.55,7.74,8.15,10.5]:
 course(r-.049,r+.049,-.055,.018,112,0,[2])
for j in range(56):
 a=j*pi/28
 piece(6.93 if j%7==0 else 7.26,7.63,-.032,.025,a-.006,a+.006,2)
me=bpy.data.meshes.new('Paving');me.from_pydata(vertices,[],faces)
for mat in mats:me.materials.append(mat)
for p,m in zip(me.polygons,slots):p.material_index=m
o=bpy.data.objects.new('SM_ChaogeTerrace',me);bpy.context.collection.objects.link(o)
o.select_set(True);bpy.context.view_layer.objects.active=o
mod=o.modifiers.new('Worn ashlar','BEVEL');mod.width=.013;mod.segments=2;mod.use_clamp_overlap=False
bpy.ops.object.modifier_apply(modifier=mod.name)
me=o.data;uv=me.uv_layers.new()
for p in me.polygons:
 ax=max(range(3),key=lambda i:abs(p.normal[i]))
 for j in p.loop_indices:
  v=me.vertices[me.loops[j].vertex_index].co
  uv.data[j].uv=(v[(ax+1)%3]*.37,v[(ax+2)%3]*.37)
bpy.ops.wm.save_as_mainfile(filepath=str(root/'Terrace.blend'))
bpy.ops.export_scene.fbx(filepath=str(root/'SM_ChaogeTerrace.fbx'),use_selection=True,global_scale=1,apply_unit_scale=True,apply_scale_options='FBX_SCALE_UNITS',axis_forward='-Y',axis_up='Z',use_space_transform=False,bake_space_transform=False,mesh_smooth_type='FACE',bake_anim=False,path_mode='STRIP')
