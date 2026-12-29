'use strict'
// One index buffer per patch. Reuse the deformed positions, normals and UVs
// at every resolution, including in photo mode and during skeletal motion.
function adaptiveCostume(actor,style){
 const standIn=style&&!actor.role?travellerLOD(actor,style):null
 const patches=[],fibres=[],ornaments=[]
 actor.node.traverse(m=>{
 if(!m.isMesh||m.isInstancedMesh)return
 const geo=m.geometry,params=geo.parameters
 if(m.castShadow&&!m.userData.dynamic&&geo.type==='BufferGeometry'){
 if(!geo.boundingSphere)geo.computeBoundingSphere()
 if(geo.boundingSphere.radius*Math.max(m.scale.x,m.scale.y,m.scale.z)<.095)m.castShadow=false
 }
 if(m.userData.fibres){
 fibres.push(m);m.castShadow=false
 }else if(geo.isBufferGeometry&&geo.type==='PlaneGeometry'&&params.widthSegments>=12&&params.heightSegments>=9){
 const w=params.widthSegments,h=params.heightSegments
 const indices=Array.from(geo.index.array)
 const levels=[[0,indices.length]]
 for(const step of [2,4]){
 const first=indices.length
 const stride=Math.max(1,Math.min(step,Math.floor(Math.min(w,h)/6)))
 for(let y=0;y<h;y+=stride)for(let x=0;x<w;x+=stride){
 const i=y*(w+1)+x,j=Math.min(y+stride,h)*(w+1)+x,d=Math.min(stride,w-x)
 indices.push(i,j,i+d,j,j+d,i+d)
 }
 levels.push([first,indices.length-first])
 }
 geo.setIndex(indices);geo.setDrawRange(0,levels[0][1]);patches.push({geo,levels})
 }
 if(m.geometry===forms.bead||m.geometry===forms.cyl&&Math.max(m.scale.x,m.scale.y,m.scale.z)<.035){
 m.castShadow=false
 if(!m.children.length)ornaments.push(m)
 }
 })
 let previous=-1
 const centre=new V()
 return camera=>{
 centre.copy(actor.node.position);centre.y+=1.23
 const pixels=renderer.domElement.height/(2*Math.tan(camera.fov*Math.PI/360)*Math.max(.2,centre.distanceTo(camera.position)))
 // Upload companion geometry with the initial scene. Delaying the first
 // upload until players enter conversation range causes a long frame.
 const far=previous>=0&&standIn&&!actor.perform&&!actor.cue&&pixels<(quality?(actor.distant?39:34):(actor.distant?47:41))
 if(standIn){
 actor.distant=!!far;actor.hip.visible=!far;standIn.visible=!!far
 if(far){
 standIn.position.y=actor.hip.position.y
 standIn.rotation.copy(actor.chest.rotation)
 for(let i=0;i<2;i++){
 standIn.userData.legs[i].rotation.x=actor.legs[i].thigh.rotation.x-actor.chest.rotation.x
 standIn.userData.sleeves[i].quaternion.copy(actor.arms[i].upper.quaternion)
 }
 standIn.userData.cape.rotation.x=-.14-.083*sin(worldTime*2.1+style)
 standIn.userData.cape.rotation.z=.083*sin(worldTime*1.8+style)
 return
 }}
 actor.updateClothes?.()
 const band=pixels>285?0:pixels>81?1:2
 if(previous===band)return
 previous=band
 for(const {geo,levels} of patches)geo.setDrawRange(...levels[band])
 for(const m of fibres){
 m.visible=band<2
 const strands=m.geometry.index.count/30
 m.geometry.setDrawRange(0,30*Math.ceil(strands*(band===0?1:.38)))
 }
 for(const m of ornaments)m.visible=band!==2
 }
}
// Below ~80 screen pixels a second travelling costume preserves each
// walker’s stride and baggage without submitting every joint and rivet.
function travellerLOD(actor,style){
 const g=group(actor.node),cloth=[0x762320,0x625143,0x453936,0x28303f][style],boots=0x2c1c13
 const body=group(g),hair=0x211919,border=0x85603c
 const ovoid=(...args)=>piece(body,'bead',...args)
 const skirt=piece(body,'tusk',cloth,0,-.139,.048,.242,.626,.209)
 skirt.rotation.x=-.096
 ovoid(cloth,0,.291,0,.223,.361,.181)
 ovoid(hair,0,.683,0,.113,.153,.123)
 ovoid(0xa07056,0,.663,-.084,.083,.109,.071)
 ovoid(hair,0,.824,.042,.06,.069,.058)
 piece(body,'cyl',boots,0,.085,0,.207,.099,.184)
 piece(body,'cyl',border,0,.521,0,.221,.037,.181)
 g.userData.sleeves=[-1,1].map(s=>{
 const arm=group(g,s*.195,.526)
 piece(arm,'bead',cloth,0,-.138,0,.089,.203,.109)
 piece(arm,'bead',boots,0,-.424,-.061,.065,.162,.078).rotation.x=.39
 piece(arm,'cyl',border,0,-.272,0,.083,.023,.088)
 forge(arm);return arm
 })
 const cape=g.userData.cape=group(g,0,.511,.165)
 piece(cape,'tusk',cloth,0,-.55,.021,.331,1.122,.091)
 piece(cape,'cyl',border,0,-1.103,.023,.334,.019,.094)
 forge(cape)
 if(actor.pack){
 block(body,0x764326,0,.31,.274,.38,.553,.234)
 for(let y of [.044,.57])block(body,boots,0,y,.274,.408,.046,.263)
 }
 forge(body)
 g.userData.legs=[-1,1].map(s=>{
 const l=group(g,s*.103)
 piece(l,'tusk',boots,0,-.597,0,.075,.583,.084)
 piece(l,'bead',boots,0,-.896,-.052,.069,.061,.131)
 forge(l);return l
 })
 g.visible=false
 return g
}
// Cull static gravel by projected size. A guard band avoids rebuilding
// instance lists for every mouse movement and preserves close shadow casters.
function gravelRange(root){
 const sets=[]
 root.traverse(m=>{
 if(!m.isInstancedMesh||m.geometry.type!=='IcosahedronGeometry'||m.count<90)return
 const data=m.instanceMatrix.array.slice(),span=new Float32Array(m.count)
 for(let i=0;i<span.length;i++){
 const j=i*16
 span[i]=Math.max(Math.hypot(data[j],data[j+1],data[j+2]),Math.hypot(data[j+8],data[j+9],data[j+10]))
 }
 m.frustumCulled=false
 m.instanceMatrix.setUsage(T.DynamicDrawUsage)
 m.userData.tiny=span.every(r=>r<.31)
 sets.push({m,data,span})
 })
 let scale=0
 const prev=new V(1e3,0,0),view=new T.Quaternion(),frustum=new T.Frustum(),mat=new T.Matrix4()
 return cam=>{
 const e=cam.position
 const factor=renderer.domElement.height/Math.tan(cam.fov*Math.PI/360)
 if(prev.distanceToSquared(e)<.144&&Math.abs(view.dot(cam.quaternion))>.99975&&scale===factor)return
 prev.copy(e);view.copy(cam.quaternion);scale=factor
 frustum.setFromProjectionMatrix(mat.multiplyMatrices(cam.projectionMatrix,cam.matrixWorldInverse))
 for(const {m,data,span} of sets){
 const a=m.instanceMatrix.array
 let size=0
 loop:for(let i=0;i<span.length;i++){
 const j=i*16,x=data[j+12],y=data[j+13],z=data[j+14],r=span[i]
 const d2=(e.x-x)**2+(e.y-y)**2+(e.z-z)**2
 if(d2>(r*factor/(quality?2.12:3.3))**2)continue
 if(d2>144||!m.castShadow){
 const pad=r*1.62+1+.078*Math.sqrt(d2)
 for(const plane of frustum.planes){
 const n=plane.normal
 if(n.x*x+n.y*y+n.z*z+plane.constant < -pad)continue loop
 }}
 for(let k=0;k<16;k++)a[size*16+k]=data[j+k]
 size++
 }
 m.count=size
 if(size){m.instanceMatrix.addUpdateRange(0,size*16);m.instanceMatrix.needsUpdate=true}
 }
 }
}
// A soft penumbra for each foot follows the ground tangent and fades
// as that foot lifts. No character casts a dark disc across the lake.
function grounded(scene,actors,floor){
 const geo=new T.PlaneGeometry(1,1)
 const opacity=new T.InstancedBufferAttribute(new Float32Array(actors.length*3),1)
 geo.setAttribute('strength',opacity)
 const mat=new T.ShaderMaterial({transparent:true,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-2,side:T.DoubleSide,forceSinglePass:true,
 vertexShader:`attribute float strength;varying float weight;varying vec2 st;
 void main(){st=uv-.5;weight=strength;gl_Position=projectionMatrix*modelViewMatrix*instanceMatrix*vec4(position,1.);}`,
 fragmentShader:`varying float weight;varying vec2 st;
 void main(){float d=dot(st,st);gl_FragColor=vec4(.002,.001,.003,weight*(exp(-17.*d)-.014));}`})
 const shadow=new T.InstancedMesh(geo,mat,actors.length*3),d=new T.Object3D()
 shadow.frustumCulled=false;scene.add(shadow)
 const foot=new V(),up=new V(0,1,0),normal=new V()
 function mark(x,z,y,yaw,width,length,alpha){
 normal.set(floor(x-.12,z)-floor(x+.12,z),.24,floor(x,z-.12)-floor(x,z+.12)).normalize()
 d.position.set(x,y+.027,z);d.quaternion.setFromUnitVectors(up,normal)
 d.rotateY(yaw);d.rotateX(-Math.PI*.5);d.scale.set(width,length,1);d.updateMatrix()
 opacity.setX(shadow.count,alpha);shadow.setMatrixAt(shadow.count++,d.matrix)
 }
 return ()=>{
 shadow.count=0
 for(const actor of actors){
 const p=actor.node.position
 if(!actor.node.visible||p.y<-.57)continue
 const f=floor(p.x,p.z),a=actor.node.rotation.y
 mark(p.x,p.z,f,a,1.48,1.31,.51*clamp(1-(p.y-f)*1.32))
 for(const leg of actor.legs){
 foot.set(0,-.077,-.057);leg.boot.localToWorld(foot)
 const y=floor(foot.x,foot.z)
 mark(foot.x,foot.z,y,a,.33,.59,.86*clamp(1-(foot.y-y)*5.7))
 }
 }
 opacity.needsUpdate=true;shadow.instanceMatrix.needsUpdate=true
 }
}
