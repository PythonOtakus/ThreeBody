// Check the rendered shell against its skin attachment through speech poses.
const fs=require('fs'),path=require('path'),assert=require('node:assert/strict')
const read=name=>fs.readFileSync(path.resolve(__dirname,'../..',name),'utf8')
const T=require('../../assets/three.min.js')
const HEADS=Function(read('assets/heads.js')+';return HEADS')()
const build=Function('T','c','FACE',read('js/performance.js')+';return performanceRig')
const raw=s=>Uint8Array.from(Buffer.from(s,'base64')).buffer
const vec=(attr,i)=>new T.Vector3().fromBufferAttribute(attr,i)
for(const [chapter,style] of [[0,1],[0,2],[1,1],[2,1],[2,2],[3,1],[3,2],[4,1],[5,2]]){
 const rig=build(T,chapter,[{},{},{}])(null,style,'')
 let skin,beard
 for(const part of HEADS[style].parts){
 if(!['skin','beardfill'].includes(part.k))continue
 const geo=new T.BufferGeometry()
 for(const [name,k,size] of [['position','p',3],['normal','n',3],['uv','u',2]])geo.setAttribute(name,new T.BufferAttribute(new Float32Array(raw(part[k])),size))
 geo.setIndex(new T.BufferAttribute(new (part.idx32?Uint32Array:Uint16Array)(raw(part.x)),1))
 const mesh=new T.Mesh(geo,new T.MeshStandardMaterial())
 rig.bind(mesh,part.k)
 if(part.k==='skin')skin=mesh.geometry
 else beard=mesh.geometry
 }
 const p=skin.attributes.position,n=skin.attributes.normal
 const map=new Map()
 for(let i=0;i<p.count;i++){
 const r=.00085+.00072*T.MathUtils.smoothstep(-p.getY(i),.034,.076)
 map.set(vec(p,i).addScaledVector(vec(n,i),r).toArray().map(Math.fround).join(),i)
 }
 let max=0
 for(let i=0;i<beard.attributes.position.count;i++){
 const q=vec(beard.attributes.position,i),j=map.get(q.toArray().join())
 assert.notEqual(j,undefined)
 for(const pose of [[0,0,0],[1,0,0],[.4,1,0],[.6,0,1]]){
 const a=q.clone(),b=vec(p,j)
 pose.forEach((w,k)=>{
 a.addScaledVector(vec(beard.morphAttributes.position[k],i),w)
 b.addScaledVector(vec(skin.morphAttributes.position[[0,3,4][k]],j),w)
 })
 const gap=a.distanceTo(b)*1000
 assert.ok(gap>.84&&gap<1.58)
 max=Math.max(max,gap)
 }
 }
 console.log(chapter,style,beard.attributes.position.count,'max gap mm',max.toFixed(3))
}
