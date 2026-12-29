'use strict'
// Combine rigid surfaces of one joint. Keep the original normals and UV islands;
// folding plain diffuse materials into vertex colours avoids a draw per rivet.
function forge(pivot){
 const plain=new T.MeshStandardMaterial({vertexColors:true,roughness:.81})
 const buckets=new Map(),inv=new T.Matrix4(),work=new T.Matrix4(),nmat=new T.Matrix3()
 const point=new V(),normal=new V()
 pivot.updateWorldMatrix(true,true)
 inv.copy(pivot.matrixWorld).invert()
 pivot.traverse(m=>{
 if(m.userData.dynamic||!m.isMesh||m.isInstancedMesh||m.material.vertexColors||m.geometry.attributes.position.count>5000)return
 const mat=paints.has(m.material.color.getHex())&&paints.get(m.material.color.getHex())===m.material?plain:m.material
 if(!buckets.has(mat))buckets.set(mat,[])
 buckets.get(mat).push(m)
 })
 for(const [mat,list] of buckets){
 if(list.length<2)continue
 const geo=new T.BufferGeometry(),p=[],n=[],uv=[],rgb=[],indices=[]
 for(const item of list){
 const g=item.geometry,base=p.length/3
 work.multiplyMatrices(inv,item.matrixWorld);nmat.getNormalMatrix(work)
 const a=g.attributes
 for(let i=0;i<a.position.count;i++){
 point.fromBufferAttribute(a.position,i).applyMatrix4(work)
 normal.fromBufferAttribute(a.normal,i).applyNormalMatrix(nmat)
 p.push(point.x,point.y,point.z);n.push(normal.x,normal.y,normal.z)
 uv.push(a.uv.getX(i),a.uv.getY(i))
 if(mat===plain){const c=item.material.color;rgb.push(c.r,c.g,c.b)}
 }
 if(g.index)for(const i of g.index.array)indices.push(base+i)
 else for(let i=0;i<a.position.count;i++)indices.push(base+i)
 item.removeFromParent()
 }
 geo.setAttribute('position',new T.Float32BufferAttribute(p,3));geo.setAttribute('normal',new T.Float32BufferAttribute(n,3))
 geo.setAttribute('uv',new T.Float32BufferAttribute(uv,2));geo.setIndex(indices)
 if(rgb.length)geo.setAttribute('color',new T.Float32BufferAttribute(rgb,3))
 piece(pivot,geo,mat,0,0,0,1,1,1)
 }
}
