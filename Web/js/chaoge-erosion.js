'use strict'
// Erosion features are sampled from the actual triangulated surface. All
// randomness is local so rebuilding a patch cannot change the quest props.
function chaogeErosion(root,ground,clear,stone){
 let seed=781238
 const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296)
 const range=(a,b)=>a+(b-a)*rand()
 const pieces=new Map(),stamp=new T.Object3D()
 function emit(kind,x,y,z,w,h,d,yaw,tilt,tone){
  const key=kind+'/'+Math.floor(x/192)+'/'+Math.floor(z/192)
  if(!pieces.has(key))pieces.set(key,{kind,items:[]})
  stamp.position.set(x,y,z)
  stamp.scale.set(w,h,d)
  stamp.rotation.set(tilt,yaw,range(-.12,.12),'YXZ')
  stamp.updateMatrix()
  pieces.get(key).items.push([stamp.matrix.clone(),tone])
 }
 // Angular, chipped strata with offset bedding faces and broken corners.
 function shard(){
  const pos=[],rings=[]
  const points=[[-1,-.66],[-.65,-1],[.47,-.94],[1,-.54],[.88,.81],[.28,1],[-.84,.75]]
  for(const [height,r] of [[-1,.84],[-.37,1],[.25,.93],[.33,.84],[.8,.91],[1,.69]]){
   const ring=points.map(([x,z])=>[x*r+range(-.09,.09)+.12*height,height+.09*x+range(-.07,.07),z*r+range(-.09,.09)])
   const prev=rings.at(-1)
   if(prev)for(let i=0;i<7;i++){
    const j=(i+1)%7
    pos.push(...prev[i],...ring[i],...prev[j],...ring[i],...ring[j],...prev[j])
   }
   rings.push(ring)
  }
  for(let i=1;i<6;i++)pos.push(...rings[5][0],...rings[5][i+1],...rings[5][i],...rings[0][0],...rings[0][i],...rings[0][i+1])
  const g=new T.BufferGeometry()
  g.setAttribute('position',new T.Float32BufferAttribute(pos,3));g.computeVertexNormals()
  return g
 }
 const blades=[]
 for(let i=0;i<19;i++){
  const a=i*2.4,r=range(.04,.59),x=Math.sin(a)*r,z=Math.cos(a)*r
  const h=range(.45,1.12),w=.024,dx=w*Math.cos(a),dz=-w*Math.sin(a)
  const l=[x-dx,-.1,z-dz],b=[x+dx,-.1,z+dz],m=[x*1.36,h*.59,z*1.36],p=[m[0]+dx,m[1],m[2]+dz]
  blades.push(...l,...b,...m,...m,...b,...p,...m,...p,x*2+.19,h,z*2)
 }
 const tuft=new T.BufferGeometry()
 tuft.setAttribute('position',new T.Float32BufferAttribute(blades,3));tuft.computeVertexNormals()
 const straw=new T.MeshStandardMaterial({color:0x907754,side:T.DoubleSide,roughness:1})
 // Cluster culling preserves instance colours without per-frame matrix compaction.
 const shapes=[shard(),new T.BufferGeometry().copy(new T.IcosahedronGeometry(1,0)),tuft]
 // Bias toward the edges of walkable corridors, not a grid of isolated rocks.
 const paths=CG_ALL_ROUTES.map(r=>r.pts)
 for(let i=0;i<11600;i++){
  let x=range(-756,756),z=range(-375,375)
  if(i<3600){
   const route=paths[i%3===0?Math.floor(rand()*paths.length):0]
   const k=Math.floor(rand()*(route.length-1)),a=route[k],b=route[k+1],t=rand()
   x=a[0]+(b[0]-a[0])*t+range(-23,23)
   z=a[1]+(b[1]-a[1])*t+range(-23,23)
  }
  if(!clear(x,z,2.1))continue
  const y=ground(x,z),dx=(ground(x-3,z)-ground(x+3,z))/6,dz=(ground(x,z-3)-ground(x,z+3))/6
  const slope=Math.hypot(dx,dz),yaw=Math.atan2(dx,dz)
  const ux=Math.sin(yaw),uz=Math.cos(yaw)
  const patch=_vnoise(.033*x+4,.039*z-3)
  if(slope>.66&&patch>.24&&clear(x,z,7)){
   // A joint set follows the contour, with adjacent columns leaning together.
   const width=range(1.2,3.6),height=Math.min(6.2,width*(.28+slope*.56))
   for(let j=-1;j<=1;j++){
    const xx=x+uz*j*width*.97,zz=z-ux*j*width*.97
    if(!clear(xx,zz,width*1.55))continue
    const depth=width*range(.54,.95),top=ground(xx,zz)
    const foot=ground(xx+ux*depth,zz+uz*depth)
    const span=Math.max(height,top-foot+.36*height)
    emit(0,xx,top+.24*height-span,zz,width*range(.64,1.12),span,depth,yaw+range(-.29,.29),range(-.35,-.17),range(1.06,1.64))
    if(j!==0&&top-foot>.65){
     const bx=xx+ux*depth,bz=zz+uz*depth
     emit(0,bx,foot-.41*height,bz,width*.82,height*.67,depth*.97,yaw+.28,-.38,range(.95,1.32))
    }
   }
   x+=ux*width*1.7;z+=uz*width*1.7
  }else if(patch<.56||rand()>.39)continue
  if(!clear(x,z,2.1))continue
  const extent=range(1,5),n=range(5,18)
  for(let j=0;j<n;j++){
   const t=j/n,down=t*extent*2,side=range(-1,1)*extent*(.29+t*.78)
   const xx=x+ux*down+uz*side,zz=z+uz*down-ux*side
   const size=extent*(.013+.19*(1-t)**3)*range(.46,1.18)
   if(!clear(xx,zz,1.1+size))continue
   emit(size>.38?0:1,xx,ground(xx,zz)-size*.09,zz,size,size*range(.24,.64),size*range(.56,.96),yaw+range(-.88,.88),.18,range(.62,1.36))
  }
  const damp=Math.min(cgLakeQ(CG_WATER.hot,x,z),cgLakeQ(CG_WATER.soak,x,z))
  if(slope>.43||y>49||rand()>(damp<1.48?.69:.12))continue
  for(let k=0;k<range(3,9);k++){
   const xx=x+range(-1.9,1.9),zz=z+range(-1,1),h=range(.14,.49)
   if(clear(xx,zz,1.48))emit(2,xx,ground(xx,zz),zz,h,h,h,range(-.68,.68),.08,range(.47,.95))
  }
 }
 // Small, locally sorted deposits break up the edges of the travelled paths.
 for(const {pts} of CG_ALL_ROUTES){
  for(let i=1;i<pts.length;i++){
   const [x,z]=pts[i-1],dx=pts[i][0]-x,dz=pts[i][1]-z,len=Math.hypot(dx,dz)
   if(!len)continue
   for(let u=range(1,4);u<len;u+=range(2,9)){
    const side=rand()<.5?-1:1, offset=range(1.38,4.7)*side
    const cx=x+(dx*u-dz*offset)/len,cz=z+(dz*u+dx*offset)/len
    if(!clear(cx,cz,1.1)||_vnoise(cx*.065,cz*.057)<.31)continue
    const weight=range(.13,.37)
    for(let j=0;j<26;j++){
     const xx=cx+range(-1,1)*(1+j*.062),zz=cz+range(-1,1)
     if(!clear(xx,zz,.86))continue
     const size=.017+weight*rand()**2*(1-j/26)
     emit(1,xx,ground(xx,zz)+size*.08,zz,size*1.33,size*range(.24,.56),size,range(-2,2),.18,range(.45,1.31))
    }
    if(rand()<.19&&ground(cx,cz)<43&&cgRouteDist(cx,cz)>2){
     const count=range(2,6)
     for(let j=0;j<count;j++){
      const xx=cx+range(-.64,.64),zz=cz+range(-.52,.52),h=range(.14,.38)
      emit(2,xx,ground(xx,zz),zz,h,h,h,range(-.62,.62),.09,range(.65,1.22))
     }
    }
   }
  }
 }
 // Sample actual water level along radial transects. The mesh does not
 // intersect the water plane precisely on the nominal ellipse.
 for(const lake of Object.values(CG_WATER)){
  for(const [ex,ez] of cgLakeOutline(lake,1.34,320)){
   const dx=ex-lake.x,dz=ez-lake.z,angle=Math.atan2(dx,dz)
   let lo=0,hi=1
   if(ground(ex,ez)<lake.y)continue
   for(let k=0;k<10;k++){
    const t=(lo+hi)*.5
    if(ground(lake.x+dx*t,lake.z+dz*t)<lake.y)lo=t
    else hi=t
   }
   const x=lake.x+dx*hi,z=lake.z+dz*hi
   const density=_vnoise(x*.09,z*.09)
   // A narrow washed gravel line persists even between large talus fans.
   const bearing=Math.atan2(ground(x+.6,z)-ground(x-.6,z),ground(x,z+.6)-ground(x,z-.6))
   const nx=Math.sin(bearing),nz=Math.cos(bearing)
   for(let k=0;k<17;k++){
    const along=range(-1.18,1.18),across=range(-.35,.84)
    const xx=x+nx*across+nz*along,zz=z+nz*across-nx*along
    const r=.032+rand()**3*(.19+.13*density),yy=ground(xx,zz)
    if(yy<lake.y-r*.29||yy>lake.y+.76||cgRouteDist(xx,zz)<1.48)continue
    emit(1,xx,yy,zz,r*1.28,r*range(.38,.82),r*.78,bearing+range(-.58,.58),-.22,range(.56,1.72))
   }
   if(density<.29)continue
   const reach=density*3.8
   for(let k=0;k<29*density;k++){
    const xx=x+range(-reach,reach),zz=z+range(-reach,reach),y=ground(xx,zz)
    const r=range(.055,.21)+rand()**4*density*.71
    if(y<lake.y-r*.32||y>lake.y+2.7||cgRouteDist(xx,zz)<1.4)continue
    emit(r>.37?0:1,xx,y,zz,r*1.19,r*range(.36,.76),r*.76,angle+range(-.57,.57),.18,range(.56,1.36))
   }
  }
 }
 const batches=[]
 for(const {kind,items} of pieces.values()){
  const m=new T.InstancedMesh(shapes[kind],kind===2?straw:stone,items.length)
  m.name=['cg-fracture','cg-talus','cg-grass'][kind]
  items.forEach(([matrix,tint],i)=>{m.setMatrixAt(i,matrix);m.setColorAt(i,new T.Color(tint,tint,tint))})
  m.receiveShadow=true
  m.castShadow=kind===0
  m.computeBoundingSphere()
  root.add(m)
  batches.push([m,kind])
 }
 return {
  update(cam){
   for(const [m,k] of batches){
    const s=m.boundingSphere
    m.visible=cam.position.distanceToSquared(s.center)<(s.radius+(k===0?1500:k===1?125:91))**2
   }
  },
  dispose(){for(const [m] of batches)m.dispose();straw.dispose()}
 }
}
