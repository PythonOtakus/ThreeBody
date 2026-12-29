"""Blender 5.2 background authoring, normalised 1 m bed, origin at centre."""
import bpy,math
from mathutils import noise,Vector
from pathlib import Path
bpy.ops.wm.read_factory_settings(use_empty=True)
n,m=64,112
verts=[];faces=[];uv=[]
for j in range(m+1):
    for i in range(n+1):
        x,y=i/n-.5,j/m-.5
        a,b=x*43,y*76
        d=math.hypot(a-11,b)
        r=noise.noise(Vector((a*.16,b*.16,1)))
        z=.5+.20*math.exp(-d*d/57)+.029*r+.009*noise.noise(Vector((a,b,2)))+.022*noise.noise(Vector((a*.07,b*.09,3)))
        z-=.12*max(0,(max(abs(x),abs(y))-.46)/.04)**2
        # Avalanche face falls toward the front retaining lip on the X axis.
        edge=max(0,min(1,(x-.235+.018*noise.noise(Vector((0,b*.1,8)))+.006*r)/.265))
        z=z*(1-edge**1.32)+(-.30+.045*r)*edge**1.32
        verts.append((x,y,z));uv.append((a/19,b/19))
        k=len(verts)-1
        if i and j:faces.append((k-n-2,k-n-1,k,k-1))
ring=list(range(n))+[j*(n+1)+n for j in range(m)]+[m*(n+1)+i for i in range(n,0,-1)]+[j*(n+1) for j in range(m,0,-1)]
base=len(verts)
for k in ring:
    x,y,z=verts[k];verts.append((x,y,-.5));uv.append((x*2.3+y*4,-.5))
for i,k in enumerate(ring):
    j=(i+1)%len(ring)
    faces.append((k,base+i,base+j,ring[j]))
faces.append(tuple(reversed(range(base,len(verts)))))
mesh=bpy.data.meshes.new('SM_HourglassBed')
mesh.from_pydata(verts,[],faces);mesh.update()
layer=mesh.uv_layers.new()
for f in mesh.polygons:
    f.use_smooth=f.index<n*m
    for idx in f.loop_indices:
        x,y,z=verts[mesh.loops[idx].vertex_index]
        layer.data[idx].uv=uv[mesh.loops[idx].vertex_index] if f.use_smooth else (x*2.3+y*4,z*.4)
obj=bpy.data.objects.new(mesh.name,mesh)
bpy.context.collection.objects.link(obj)
bpy.ops.export_scene.fbx(filepath=str(Path(__file__).resolve().parents[1]/'Saved/SM_HourglassBed.fbx'),mesh_smooth_type='FACE',bake_anim=False)
