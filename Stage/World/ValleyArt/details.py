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
panel((0,0,0),(1,1,1),'Wood',.041)
export('SM_Joinery')
lathe([(.001,-.499),(.446,-.5),(.48,-.49),(.5,-.465),(.5,.453),(.49,.478),(.44,.5),(.001,.5)],'Bronze',24)
export('SM_Ferrule')
lathe([(.49,-.50),(.47,-.47),(.415,-.38),(.31,-.17),(.235,.02),(.12,.27),(.08,.398),(.04,.468),(.001,.5)],'Stone',32)
export('SM_SandDrift')
for j in range(2):
 y=-.5
 for i in range(6):
  end=-.5+(i+1)/6+random.uniform(-.031,.031) if i<5 else .5
  panel((-.25+j*.5,(end+y)/2,-.015+random.uniform(-.009,.009)),(.498,end-y-.0015,.97),'Stone',.012)
  y=end
export('SM_WornSteps')
panel((0,0,-.045),(.90,.86,.81),'Stone',.06)
panel((0,0,.345),(1,.998,.25),'Stone',.04)
panel((0,0,.18),(.935,.913,.075),'Bronze',.025)
for i in range(12):
 for side in [-1,1]:
  panel((-.409+i*.0744,.433*side,-.145),(.039,.015,.33),'Bronze',.006)
export('SM_ObservatoryTable')
lathe([(.001,0),(.48,0),(.5,.018),(.48,.06),(.36,.073),(.34,.97),(.35,.99),(.001,1)],'Wood',20)
for z in [.084,.094,.906,.92,.93,.944]:
 lathe([(.349,z),(.398,z+.001),(.398,z+.004),(.349,z+.005)],'Bronze',20)
export('SM_BannerMast')
