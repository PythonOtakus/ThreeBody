'use strict'
// Each lane has one porter and one returning traveller. A single skinned
// profile curls into a roll, unwinds on impact and regains its volume.
function rehydration(scene){
 const lanes=[[-11.73,-27.5,-11.66,-24.52],[-13.48,-27.84,-14.38,-23.37],[-15.33,-29.34,-16.75,-24.43],[-16.92,-29.67,-19.69,-23.82],[-18.54,-29.54,-21.53,-25.3],[-20.61,-29.34,-23.27,-24.02]]
 const count=lanes.length,root=group(scene)
 const parcels=new T.InstancedMesh(new T.CylinderGeometry(.152,.152,.644,16),new T.MeshStandardMaterial({color:0xba8149,roughness:.86}),count)
 parcels.frustumCulled=false;root.add(parcels)
 const face=rankMask(),mask=pbr(new T.MeshStandardMaterial({map:imageMap('portraits'),color:0xdeba99,side:T.DoubleSide}),'portraits',{normal:.45,metal:false,env:.4})
 const identity=new T.InstancedBufferAttribute(new Float32Array(count*2),1)
 face.setAttribute('identity',identity)
 varyFaces(mask,true)
 const heads=new T.InstancedMesh(face,mask,count*2)
 heads.frustumCulled=false;root.add(heads)
 function bodies(guards){
 const mat=pbr(new T.MeshStandardMaterial({map:imageMap(guards?'armour':'regalia'),side:T.DoubleSide,roughness:.76}),guards?'armour':'regalia',{normal:.8,env:.55})
 const geometry=rankGeometry(guards,true)
 const pose=new T.InstancedBufferAttribute(new Float32Array(count*4),4)
 geometry.setAttribute('pose',pose)
 mat.onBeforeCompile=shader=>{
 shader.vertexShader='attribute float hand;attribute vec4 pose;\n'+shader.vertexShader.replace('#include <begin_vertex>',`
 #include <begin_vertex>
 float side=sign(position.x);
 float angle=hand>.5?pose.x+side*pose.y:hand<-.5?-side*pose.y:0.;
 float pivot=hand>.5?1.446:.74;
 mat2 swing=mat2(cos(angle),sin(angle),-sin(angle),cos(angle));
 transformed.yz=swing*(transformed.yz-vec2(pivot,0.))+vec2(pivot,0.);
 float l=max(0.,transformed.y-pose.z),a=l*7.71;
 transformed.y-=l-.13*sin(a);
 transformed.z=transformed.z*pose.w+.13*(1.-cos(a));
 `)
 }
 const m=new T.InstancedMesh(geometry,mat,count)
 m.frustumCulled=false;m.receiveShadow=true;m.castShadow=guards
 for(let i=0;i<count;i++)m.setColorAt(i,new T.Color(guards?0xd6caba:[0xf2dbb9,0xc0c9ce,0xe7cabd,0xf1d392,0xd6afa5,0xf4dec7][i]))
 root.add(m)
 return {m,pose}
 }
 const porter=bodies(true),people=bodies(false),d=new T.Object3D()
 const ripple=Array.from({length:count},()=>new T.Vector4(0,0,-90,0))
 const smooth=T.MathUtils.smoothstep
 let base=null
 function set(body,index,x,y,z,yaw,tilt,scale,swing,gait,open=2,width=1){
 d.position.set(x,y,z);d.rotation.set(tilt,yaw,0,'YXZ');d.scale.setScalar(scale);d.updateMatrix()
 body.m.setMatrixAt(index,d.matrix);body.pose.setXYZW(index,swing,gait,open,width)
 if(open>1.86&&width>.56){identity.setX(heads.count,(index+(body===people?1:0))%4);heads.setMatrixAt(heads.count++,d.matrix)}
 }
 function update(t){
 root.visible=s===8||s===9
 if(!root.visible){base=null;return}
 if(base===null||t<base)base=t
 const clock=t-base
 heads.count=0
 for(let j=0;j<count;j++){
 const [bankX,bankZ,endX,endZ]=lanes[j]
 const phase=(clock+j*2.49)%14.97
 const walk=smooth(phase,0,1.47)-smooth(phase,8.56,13.24)
 const x=bankX+(1-walk)*Math.min(3.22,-13-bankX),z=bankZ-(1-walk)*.66
 const yaw=Math.atan2(x-endX,z-endZ)
 const turn=smooth(phase,7.85,8.54)-smooth(phase,13.65,14.97)
 const stride=.38*sin(phase*9.)*(1.-smooth(phase,1.21,1.54)+turn)
 const toss=smooth(phase,1.42,1.85)-smooth(phase,1.96,2.63)
 const arms=1.06*(1-smooth(phase,1.78,2.46))+.85*toss+1.06*smooth(phase,14.,14.97)
 const height=terrainY(x,z)
 set(porter,j,x,height,z,yaw+turn*Math.PI,-.17*toss,1,arms,stride)
 const air=clamp((phase-1.79)/.92)
 const age=phase-2.71
 const open=smooth(age,0,.68),rise=smooth(age,.58,2.19)
 const swim=smooth(age,1.84,6.95)
 const path=swim*(bankZ-endZ-1.47)
 const ox=x-.48*sin(yaw),oz=z-.48*cos(yaw)
 const leave=smooth(age,6.63,11.75)
 const px=ox+(endX-ox)*air+swim*(.86+bankX-endX)+leave*(-18.13-.4*j-bankX)
 const pz=oz+(endZ-oz)*air+path-9.6*leave
 const eddy=.035*sin(t*4+j*2.6)
 const py=(height+1.293+.38*toss)*(1-air)+(-.49+eddy)*air+4.2*air*(1-air)
 const growth=smooth(age,.22,1.37)
 const y=py+(terrainY(px,pz)-py)*rise-.31*sin(rise*Math.PI)
 const lean=1.571*(1-rise)+.105*sin(t*3.1+j)*rise-.066*swim
 const wading=smooth(age,1.88,2.55)
 const lift=.42*sin(age*4.21)*wading+1.24*growth*(1-smooth(age,2.,3.26))
 const scale=(.944+.06*sin(j*31.))*(1-smooth(age,11.75,12.24))
 const diameter=(1.-smooth(age,-.001,.31))*smooth(phase,0,.16)
 d.position.set(px,y-.051,pz)
 d.rotation.set(0,yaw,Math.PI/2,'YXZ');d.scale.setScalar(Math.max(.001,diameter));d.updateMatrix()
 parcels.setMatrixAt(j,d.matrix)
 set(people,j,px,y,pz,yaw-Math.sign(yaw)*Math.PI*smooth(age,.56,2.79)+.39*smooth(age,5.77,6.72),lean,scale*smooth(phase,0,.16),lift,.58*sin(t*6.7+j)*wading,open*2,.074+growth*.926)
 ripple[j].set(px,pz,t-age,age<0?0:(1-smooth(age,5.5,6.22)))
 }
 for(const b of [porter,people]){b.pose.needsUpdate=true;b.m.instanceMatrix.needsUpdate=true}
 identity.needsUpdate=parcels.instanceMatrix.needsUpdate=heads.instanceMatrix.needsUpdate=true
 }
 return {update,ripple}
}
