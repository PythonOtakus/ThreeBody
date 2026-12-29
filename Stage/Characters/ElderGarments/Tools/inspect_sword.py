import bpy, numpy as np, sys
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments\SourceAssets\Base\Wardrobe\Bo_BronzeSword.glb")
for o in bpy.context.scene.objects:
    if o.type!="MESH": continue
    me=o.data; n=len(me.vertices); pos=np.array([o.matrix_world @ v.co for v in me.vertices])
    print("OBJ",o.name,"verts",n,"polys",len(me.polygons),"bbox",np.round(pos.min(0),3),np.round(pos.max(0),3))
    # components
    par=list(range(n))
    def find(x):
        while par[x]!=x: par[x]=par[par[x]]; x=par[x]
        return x
    for e in me.edges:
        a,b=find(e.vertices[0]),find(e.vertices[1])
        if a!=b: par[b]=a
    roots=np.array([find(i) for i in range(n)]); ur,cnt=np.unique(roots,return_counts=True)
    for idx in np.argsort(-cnt)[:15]:
        m=roots==ur[idx]; p=pos[m]
        print("  comp",int(cnt[idx]),"bbox",np.round(p.min(0),3),np.round(p.max(0),3),"ctr",np.round(p.mean(0),3))
