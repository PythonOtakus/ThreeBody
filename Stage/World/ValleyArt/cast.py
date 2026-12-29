import bpy,math,pathlib
from mathutils import Vector
root=pathlib.Path(__file__).resolve().parent
b=bpy.ops
b.wm.read_factory_settings(use_empty=True)
for f in ['SK_Guard','SK_Guard_Head']:
 b.import_scene.fbx(filepath=str(root.parents[2]/'Saved/Stride'/(f+'.fbx')),use_anim=False,ignore_leaf_bones=False)
from mathutils import Matrix, Quaternion
import sys
variant=int(sys.argv[-1])
def point(rig,name):
 return rig.matrix_world@rig.pose.bones[name].head
def rotate(rig,name,q):
 p=rig.pose.bones[name]
 x=rig.matrix_world@p.matrix
 loc=x.translation.copy()
 p.matrix=rig.matrix_world.inverted()@Matrix.Translation(loc)@q.to_matrix().to_4x4()@Matrix.Translation(-loc)@x
 bpy.context.view_layer.update()
def aim(rig,a,b,target):
 v=point(rig,b)-point(rig,a)
 rotate(rig,a,v.rotation_difference(Vector(target)-point(rig,a)))
objs=list(bpy.context.scene.objects)
for rig in objs:
 if rig.type!='ARMATURE':continue
 rotate(rig,'spine_03',Quaternion((1,0,0),-.26-.09*variant))
 rotate(rig,'neck_01',Quaternion((1,0,0),.18))
 for sign,suf in [(-1,'_r'),(1,'_l')]:
  aim(rig,'upperarm'+suf,'lowerarm'+suf,(sign*.24,-.16,1.17))
  aim(rig,'lowerarm'+suf,'hand'+suf,(sign*.048,-.39+sign*.095,1.075))
  rotate(rig,'thigh'+suf,Quaternion((1,0,0),sign*(.17+variant*.055)))
  rotate(rig,'foot'+suf,Quaternion((1,0,0),-sign*(.17+variant*.055)))
rig=next(x for x in objs if x.type=='ARMATURE')
head=point(rig,'head')
print('head hand',head,point(rig,'hand_l'),point(rig,'hand_r'))
b.object.select_all(action='DESELECT')
meshes=[]
for obj in objs:
 if obj.type!='MESH':continue
 bpy.context.view_layer.objects.active=obj;obj.select_set(True)
 b.object.convert(target='MESH')
 b.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
 b.object.transform_apply(location=True,rotation=True,scale=True)
 for i,m in enumerate(obj.data.materials):m.name=('Face' if 'Head' in obj.name else 'Body')+str(i)
 obj.select_set(False);meshes.append(obj)
# Fitted folded head wrap with alternating edges, over the exported head.
from math import cos,sin,tau
v=[];faces=[];uv=[]
for j,(r,z) in enumerate([(1.01,.06),(1.09,.065),(1.1,.079),(1.08,.09),(1.12,.094),(1.11,.112),(1.05,.119),(.96,.148),(.75,.174),(.41,.19),(.01,.195)]):
 for i in range(48):
  a=tau*i/48
  v.append(head+Vector((.103*r*cos(a),.118*r*sin(a)+.004,z+.016*sin(a)+.006*sin(2*a+j*.61))))
  if j:
   k=(j-1)*48+i;l=(j-1)*48+(i+1)%48
   faces.append((k,l,l+48,k+48))
   uv.extend([((i+x)/48,(j+y)/10) for x,y in [(0,-1),(1,-1),(1,0),(0,0)]])
d=bpy.data.meshes.new('Wrap');d.from_pydata(v,[],faces);d.update()
t=d.uv_layers.new()
for i,x in enumerate(uv):t.data[i].uv=x
for f in d.polygons:f.use_smooth=True
cap=bpy.data.objects.new('Wrap',d);bpy.context.collection.objects.link(cap);d.materials.append(bpy.data.materials.new('DarkHide' if variant else 'Blood'))
meshes.append(cap)
for o in meshes:o.select_set(True)
bpy.context.view_layer.objects.active=meshes[0];b.object.join()
o=bpy.context.object;o.name='SM_Hauler'+str(variant)
b.object.editmode_toggle();b.mesh.select_all(action='SELECT');b.mesh.remove_doubles(threshold=.00002);b.object.editmode_toggle()
print(o.name,len(o.data.polygons),o.dimensions[:])
dec=o.modifiers.new('Crowd reduction','DECIMATE');dec.ratio=.42
b.object.modifier_apply(modifier=dec.name)
b.export_scene.fbx(filepath=str(root/(o.name+'.fbx')),use_selection=True,apply_scale_options='FBX_SCALE_UNITS',axis_forward='-Y',axis_up='Z',use_space_transform=False,mesh_smooth_type='FACE',bake_anim=False,path_mode='STRIP')

