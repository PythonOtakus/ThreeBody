import bpy,math,pathlib,random
from math import sin,cos,pi,tau
from mathutils import Vector
b=bpy.ops
root=pathlib.Path(__file__).resolve().parent
b.wm.read_factory_settings(use_empty=True)
random.seed(7)
mats={n:bpy.data.materials.new(n) for n in ['Stone','Bronze','Iron','Wood','Rope','Hide','DarkHide','Blood','Brass']}
def mat(n):
 o=bpy.context.object;o.data.materials.append(mats[n]);return o
def bevel(o,r):
 mod=o.modifiers.new('Edge wear','BEVEL');mod.width=r;mod.segments=3
 b.object.modifier_apply(modifier=mod.name)
def panel(p,d,n,w=.01):
 b.mesh.primitive_cube_add(location=p);o=mat(n);o.dimensions=d;b.object.transform_apply(location=False,rotation=False,scale=True);bevel(o,w);return o
def lathe(points,n,count=48,tilt=0):
 verts=[];faces=[];uvs=[]
 for i,(r,z) in enumerate(points):
  for j in range(count):
   a=tau*j/count
   verts.append((r*cos(a),r*sin(a),z))
   if i:
    base=(i-1)*count;k=(j+1)%count
    faces.append((base+j,base+k,base+count+k,base+count+j))
    uvs.extend([(j/count,(i-1)/len(points)),((j+1)/count,(i-1)/len(points)),((j+1)/count,i/len(points)),(j/count,i/len(points))])
 o=mesh(verts,faces,uvs,n);o.rotation_euler.x=tilt
 return o
def mesh(v,f,uv,n):
 d=bpy.data.meshes.new(n);d.from_pydata(v,[],f);d.update()
 t=d.uv_layers.new()
 for i,x in enumerate(uv):t.data[i].uv=x
 for poly in d.polygons:poly.use_smooth=True
 o=bpy.data.objects.new(n,d);bpy.context.collection.objects.link(o);d.materials.append(mats[n]);return o
def ring(p,r,t,n,rot=(0,0,0)):
 b.mesh.primitive_torus_add(location=p,rotation=rot,major_radius=r,minor_radius=t,major_segments=48,minor_segments=8);mat(n)
def export(n):
 b.object.select_all(action='SELECT');bpy.context.view_layer.objects.active=bpy.context.selected_objects[0]
 b.object.join();b.object.transform_apply(location=True,rotation=True,scale=True);bpy.context.object.name=n
 b.wm.save_as_mainfile(filepath=str(root/(n+'.blend')))
 b.export_scene.fbx(filepath=str(root/(n+'.fbx')),use_selection=True,apply_scale_options='FBX_SCALE_UNITS',axis_forward='-Y',axis_up='Z',use_space_transform=False,mesh_smooth_type='FACE',bake_anim=False,path_mode='STRIP')
 b.object.delete()
lathe([(.001,-.05),(.46,-.05),(.48,-.04),(.49,.015),(.464,.032),(.42,.035),(.416,.01),(.01,.01)],'Bronze',72)
for r in [.1,.18,.31,.405,.46]:ring((0,0,.04),r,.009,'Brass')
for j in range(48):
 a=tau*j/48
 o=panel((.36*cos(a),.36*sin(a),.029),(.085 if j%4==0 else .044,.012,.025),'Brass',.004);o.rotation_euler.z=a
for j in range(8):
 a=tau*j/8
 o=panel((.245*cos(a),.245*sin(a),.031),(.078,.048,.03),'Iron',.007);o.rotation_euler.z=a+pi/4
lathe([(.001,.01),(.09,.01),(.086,.043),(.068,.071),(.03,.085),(.001,.086)],'Brass')
export('SM_SolarDial')
lathe([(.001,0),(.39,0),(.41,.04),(.4,.125),(.32,.15),(.305,.2),(.305,.25),(.235,.3),(.23,.77),(.29,.82),(.29,.88),(.34,.9),(.34,.97),(.001,.97)],'Stone',12)
lathe([(.001,.94),(.27,.94),(.28,1),(.36,1.04),(.45,1.17),(.48,1.28),(.5,1.29),(.49,1.34),(.44,1.34),(.4,1.18),(.31,1.09),(.001,1.06)],'Bronze')
for z,r in [(.33,.234),(.74,.23),(.97,.28),(1.25,.48),(1.32,.5)]:ring((0,0,z),r,.017,'Brass')
for x in [-.49,.49]:ring((x,0,1.24),.109,.02,'Bronze',(0,pi/2,0))
for j in range(12):
 a=tau*j/12;o=panel((.227*cos(a),.227*sin(a),.536),(.018,.044,.31),'Bronze',.007);o.rotation_euler.z=a
export('SM_CourtBrazier')
for j in range(3):
 z=.085 if j==0 else -.065
 x=0 if j==0 else (.097 if j==1 else -.097)
 o=lathe([(.003,-.55),(.078,-.55),(.088,-.54),(.094,.43),(.088,.545),(.003,.545)],'Hide' if j!=1 else 'DarkHide',32,pi/2);o.location=(x,j*.034,z)
 for y in [-.55,.55]:
  for r in [.022,.041,.06,.077]:ring((x,y+j*.034,z),r,.004,'DarkHide',(pi/2,0,0))
for y in [-.35,.35]:
 for i in range(4):ring((0,y+.014*i,0),.184,.01,'Rope',(pi/2,0,0))
 panel((0,y+.02,.192),(.095,.06,.018),'Bronze')
export('SM_BoundRolls')
for z in [.02,.985]:panel((0,0,z),(1.04,.086,.03),'Wood')
v=[];f=[];uv=[]
for j in range(49):
 t=j/48
 for i in range(25):
  a=i/24
  v.append((a-.5,.045*sin(11*a+4*t)*sin(pi*t)+.018*sin(24*a+9*t)*t,1-t+.028*t**6*(sin(10*a)+random.uniform(-.8,.8))))
  if i*j:
   k=j*25+i;f.append((k-26,k-25,k,k-1));uv.extend([((i+dx)/24,(j+dy)/48) for dx,dy in [(-1,-1),(0,-1),(0,0),(-1,0)]])
o=mesh(v,f,uv,'Blood');bpy.context.view_layer.objects.active=o;o.select_set(True);mod=o.modifiers.new('Skins','SOLIDIFY');mod.thickness=.005;b.object.modifier_apply(modifier=mod.name)
export('SM_HideBanner')
