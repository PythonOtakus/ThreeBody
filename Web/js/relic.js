'use strict'
function sandClock(chest){
 const pivot=group(chest,0,.25,.3),body=group(pivot),door=group(pivot,.145,0,.117)
 const wood=pbr(new T.MeshStandardMaterial({map:imageMap("bronze"),color:0xb98756,roughness:.76}),'bronze',{normal:.85,metal:false,rough:false,env:.5}),ore=bronzeTrim()
 block(body,wood,0,0,-.094,.309,1.02,.062)
 for(let side of [-1,1]){
 block(body,wood,.142*side,0,0,.026,1.01,.207)
 block(body,gold,.141*side,0,.105,.018,.99,.018)
 for(let i=0;i<6;i++)ball(body,metal,.142*side,i*.195-.486,.115,.011,.009,.008)
 }
 for(let j=0;j<6;j++){
 const y=j*.195-.487
 block(body,wood,0,y,0,.318,.025,.219)
 block(body,gold,0,y,.11,.32,.009,.008)
 block(door,gold,-.148,y,.02,.311,.021,.011)
 }
 block(door,wood,-.148,0,0,.294,.991,.023)
 for(let i=-2;i<=2;i++)block(door,ore,-.148,.195*i,.015,.247,.162,.012)
 // An axle on the back lets the case turn without twisting the wrist.
 rod(body,metal,[0,0,-.097],[0,0,-.223],.022)
 for(let h of [-.143,-.221])rod(body,gold,[0,0,h],[0,0,h-.01],.039)
 batch(body);batch(door)
 const falling=new T.MeshBasicMaterial({color:0xffdb90})
 const heaps=[],flow=[],sand=new T.MeshStandardMaterial({color:0xffc97c,emissive:0x8f4d0f,emissiveIntensity:.36,map:imageMap("shale"),bumpMap:imageMap("shale",false),bumpScale:.0003})
 for(let j=0;j<5;j++){
 const y=j*.195-.487
 const cone=tube(pivot,sand,0,y+.037,.019,.109,.059,'cone')
 cone.scale.z=.074;heaps.push(cone)
 flow.push(tube(pivot,falling,0,y+.105,.019,.0019,.154))
 }
 const grains=new T.InstancedMesh(forms.rock,falling,150),stamp=new T.Object3D()
 grains.frustumCulled=false
 pivot.add(grains)
 let amount=0,turn=0,flips=0
 function update(dt,t){
 const inspecting=c===0&&s===1
 amount+=((inspecting?1:0)-amount)*(1-Math.exp(-dt*6))
 if(inspecting)flips=stage
 else if(amount<.05){flips=0;turn=0}
 else flips=3
 turn+=(flips*Math.PI-turn)*(1-Math.exp(-dt*8))
 pivot.rotation.set(0,Math.PI*amount,turn-.065*(1-amount),'YXZ')
 pivot.position.set(-.521*amount-.182*sin(Math.PI*amount),.25+.038*amount,.31-.692*amount)
 door.rotation.y=(2.22+.72*(1-cos(turn)))*amount
 for(let j=0;j<5;j++){
 const q=(j*.19+t*.175)%1,h=.034+.079*q
 heaps[j].scale.y=h
 const upside=cos(turn)<0
 heaps[j].rotation.x=upside?Math.PI:0
 heaps[j].position.y=j*.195-.487+(upside?.181-h*.5:.014+h*.5)
 flow[j].scale.x=.0014+.0005*sin(t*31+j)
 for(let i=0;i<30;i++){
 const f=(t*2.6+i*.1337)%1
 stamp.position.set(.006*sin(73*i+t*19),j*.195-.487+.096+(upside?1:-1)*(.156*f*f-.078),.027+.004*cos(i*8))
 stamp.scale.set(.0013,.0024,.0016);stamp.updateMatrix()
 grains.setMatrixAt(j*30+i,stamp.matrix)
 }
 }
 grains.visible=inspecting
 grains.instanceMatrix.needsUpdate=true
 return amount
 }
 function reach(upper,fore){
 const grip=new V(0,0,-.179).applyQuaternion(pivot.quaternion).add(pivot.position)
 const axis=grip.sub(upper.position),length=clamp(axis.length(),.105,.633)
 axis.normalize()
 const projection=(.316**2-.327**2+length**2)/(2*length)
 const pole=new V(-.21,-1,.69)
 pole.addScaledVector(axis,-pole.dot(axis)).normalize()
 const elbow=axis.clone().multiplyScalar(projection).addScaledVector(pole,Math.sqrt(Math.max(0,.316**2-projection**2)))
 const wrist=axis.multiplyScalar(length).sub(elbow)
 const down=new V(0,-1,0),q=new T.Quaternion().setFromUnitVectors(down,elbow.normalize())
 const k=T.MathUtils.smoothstep(amount,.4,.93)
 upper.quaternion.slerp(q,k)
 const hand=new T.Quaternion().setFromUnitVectors(down,wrist.normalize())
 fore.quaternion.slerp(q.invert().multiply(hand),k)
 }
 return {pivot,update,reach}
}
