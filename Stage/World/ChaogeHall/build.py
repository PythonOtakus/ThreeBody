import bpy, math, random, pathlib
from math import pi,cos,sin
from mathutils import Vector
root=pathlib.Path(__file__).parent
random.seed(137)
bpy.ops.wm.read_factory_settings(use_empty=True)
mats=[bpy.data.materials.new("M_Palace_"+n) for n in ("Basalt","Aged","Bronze","Floor","Core","Tunnel")]
def add(mat):
 o=bpy.context.object
 o.data.materials.append(mats[mat])
 return o
def box(pos,size,mat=0,angle=0):
 bpy.ops.mesh.primitive_cube_add(size=1,location=pos)
 o=add(mat)
 for v in o.data.vertices:
  for i in range(3):v.co[i]*=size[i]
 o.rotation_euler.z=angle
 return o
def ring(pos,r,d,mat=2,vertical=False):
 bpy.ops.mesh.primitive_torus_add(major_radius=r,minor_radius=d,major_segments=64,minor_segments=8,location=pos,rotation=(0,pi/2 if vertical else 0,0))
 return add(mat)
def urn(x,y,z,s):
 def lathe(profile,material):
  vs=[];fs=[]
  for j,(r,h) in enumerate(profile):
   for k in range(64):
    a=k*pi/32
    vs.append((x+s*r*cos(a),y+s*r*sin(a),z+s*h))
    if j:
     b=(j-1)*64;t=(k+1)%64
     fs.append((b+k,b+t,b+t+64,b+k+64))
  me=bpy.data.meshes.new("RitualBronze");me.from_pydata(vs,[],fs);me.materials.append(mats[material])
  ob=bpy.data.objects.new("Ding",me);bpy.context.collection.objects.link(ob)
 lathe([(.01,.23),(.32,.32),(.5,.48),(.57,.62),(.59,.81),(.64,.83),(.64,.9),(.55,.9),(.48,.54),(.01,.5)],2)
 for h,r in [(.54,.54),(.74,.59),(.81,.61)]:ring((x,y,z+h*s),r*s,.018*s)
 for k in range(3):
  a=k*pi*2/3
  bpy.ops.mesh.primitive_cone_add(vertices=20,radius1=.07*s,radius2=.11*s,depth=.55*s,location=(x+.35*s*cos(a),y+.35*s*sin(a),z+.27*s))
  add(2)
 for q in [-1,1]:
  for i in [-1,1]:box((x+i*.13*s,y+q*.565*s,z+1.02*s),(.05*s,.07*s,.33*s),2)
  box((x,y+q*.565*s,z+1.19*s),(.31*s,.07*s,.067*s),2)
 for k in range(32):
  a=k*pi/16
  box((x+.577*s*cos(a),y+.577*s*sin(a),z+.65*s),(.04*s,.085*s,.126*s),2,a)
def stone(a,b,z,length,depth,h,angle=0,mat=1):
 box((a,b,z),(length-.012,depth-.01,h-.009),mat,angle)
def export(name):
 bpy.ops.object.select_all(action="SELECT")
 bpy.context.view_layer.objects.active=next(iter(bpy.context.selected_objects))
 bpy.ops.object.join()
 o=bpy.context.object;o.name=name
 bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
 mod=o.modifiers.new("Worn arrises","BEVEL");mod.width=.016;mod.segments=2;mod.use_clamp_overlap=False;mod.angle_limit=.68
 bpy.ops.object.modifier_apply(modifier=mod.name)
 me=o.data;uv=me.uv_layers.active or me.uv_layers.new()
 for p in me.polygons:
  ax=max(range(3),key=lambda i:abs(p.normal[i]))
  for j in p.loop_indices:
   v=me.vertices[me.loops[j].vertex_index].co
   uv.data[j].uv=(v[(ax+1)%3]*.42,v[(ax+2)%3]*.42)
 bpy.ops.wm.save_as_mainfile(filepath=str(root/(name+'.blend')))
 bpy.ops.export_scene.fbx(filepath=str(root/(name+'.fbx')),use_selection=True,global_scale=1,apply_unit_scale=True,apply_scale_options='FBX_SCALE_UNITS',axis_forward='-Y',axis_up='Z',use_space_transform=False,bake_space_transform=False,mesh_smooth_type='FACE',bake_anim=False,path_mode='STRIP')
 bpy.ops.object.delete(use_global=False)
# Hall floor at 30 cm, 46 m beyond the portal.
for i in range(8):
 for j in range(8):stone(46.85+1.7*i,-5.95+j*1.7,.14,1.70,1.7,.32,mat=3)
for k in range(9):
 for sign in [-1,1]:
  for i in range(6):stone(47.17+i*2.34,sign*6.95,.39+.79*k,2.34,.66,.79,mat=random.choice([0,1,5]))
  for i in range(3):stone(46.16,sign*(3.12+i*1.55),.39+.79*k,1.55,.54,.79,pi/2,0)
 for i in range(6):stone(59.8,-5.85+i*2.34,.39+.79*k,2.34,.73,.79,pi/2,5)
for sign in [-1,1]:
 for i in range(3):
  x=48.55+i*4.5
  for z,w,h,m in [(.55,1.35,.49,0),(.88,1,.17,2),(3.55,.84,5.24,1),(6.25,1.18,.21,2),(6.63,1.44,.55,0)]:
   box((x,sign*4.89,z),(w,w,h),m)
  for z in [1.25,1.42,5.85]:box((x,sign*4.89,z),(.9,.9,.066),2)
 box((53,sign*4.12,7.21),(14,5.85,.49),5)
 box((53+sign*4.1,0,7.21),(5.82,2.48,.49),5)
 for k in range(3):box((53,sign*(1.3+k*.24),6.97-k*.16),(14,.25,.18),2 if k==0 else 0)
 urn(54.7,sign*3.48,.31,1.42)
# Bronze calendar and contrasting inlays
for r in [1.84,1.95,2.19,2.34]:ring((53,0,.314),r,.025)
for j in range(64):
 a=j*pi/32;box((53+2.08*cos(a),2.08*sin(a),.318),(.19 if j%4==0 else .105,.045,.032),2,a)
for i in range(2):
 vs=[];fs=[]
 for k in range(97):
  a=pi*k/96
  y=-1.8*cos(a); v=sin(a)*1.8
  mid=math.copysign(math.sqrt(max(0,.81-(abs(y)-.9)**2)),y)
  vs.extend([(53+t,y,.327) for t in ((-v,mid) if i==0 else (mid,v))])
  if k:fs.append((2*k-2,2*k-1,2*k+1,2*k))
 me=bpy.data.meshes.new('Inlay');me.from_pydata(vs,[],fs);me.materials.append(mats[4 if i else 2])
 bpy.context.collection.objects.link(bpy.data.objects.new("Inlay",me))
 bpy.ops.mesh.primitive_cylinder_add(vertices=48,radius=.21,depth=.04,location=(53,(1 if not i else -1)*.9,.349));add(2 if i else 4)
for r in [1.35,1.51,1.75,2.24]:ring((59.34,0,3.56),r,.046,2,True)
for j in range(24):
 a=j*pi/12
 o=box((59.33,1.96*cos(a),3.56+1.96*sin(a)),(.09,.33,.092),2)
 o.rotation_euler.x=a
for j in range(3):box((58+j*.34,0,.39+.18*j),(2.48-j*.64,6-j*.6,.18),0)
export("SM_ChaogeHall")
# Lake storehouse. Same physical footprint as the game's masonry and open west door.
for j in range(10):
 z=1.24+j*.76
 for sign in [-1,1]:
  for i in range(5):stone(-5.72+2.86*i,sign*15.45,z,2.86,1.27,.76,mat=random.choice([0,5]))
  for i in range(4):stone(-6.47,sign*(4.25+3.04*i),z,3.04,1.3,.76,pi/2,1)
 for i in range(10):stone(6.47,-13.95+i*3.1,z,3.1,1.26,.76,pi/2,0)
 if j>6:stone(-6.47,0,z,5.5,1.35,.76,pi/2,1)
for j in range(9):
 for i in range(9):
  stone(0,(i-4)*(4.05-j*.10),8.48+j*.53,16.72-j*1.05,4.05-j*.10,.53,mat=0 if j%3 else 5)
for sign in [-1,1]:
 for j in [-1,1]:
  box((sign*6.77,j*15.6,4.5),(1.93,1.93,8),1)
  for z in [1.25,7.9,8.32]:box((sign*6.77,j*15.6,z),(2.06,2.06,.23),2)
 for i in range(13):
  box((sign*7.45,(i-6)*2.62,8.23),(1.67,.48,.54),1)
box((-6.5,0,6.74),(1.82,8.8,.43),2)
for j in [-1,1]:
 box((-6.6,2.94*j,3.69),(1.56,.75,5.72),0)
 for z in [1.35,5.89]:box((-6.6,2.94*j,z),(1.68,.88,.26),2)
export("SM_ChaogeStore")

