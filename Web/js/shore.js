'use strict'
function warehouse(scene,city,stone,brass,fire,objects){
 const x=-13,z=-32.95
 const barn=group(city,x,0,z)
 block(barn,stone,0,3.15,0,8.88,6.8,5.46)
 for(let j=0;j<8;j++)block(barn,stone,0,6.67+j*.38,0,9.97-j*1.03,.4,6.37)
 for(let side of [-1,1]){
 block(barn,brass,side*1.83,2.17,3.06,.38,4.52,.52)
 for(let k of [-2.5,.12,2.65])block(barn,stone,side*4.42,3.26,k,.85,6.8,.83)
 for(let j=0;j<4;j++)block(barn,stone,side*3.22,1+j*1.6,2.8,2.41,1.59,.41)
 fire(x+side*2.53,z+3.65,1.95)
 }
 block(barn,brass,0,4.45,3.06,4.09,.55,.57)
 block(barn,0x120f0c,0,2,2.78,3.4,4.16,.04)
 const door=block(scene,stone,x,2,z+2.96,3.32,4.29,.33)
 const bundles=group(scene,x,0,z+3.53)
 const hide=garment(0xd2b09a,0,.95)
 const coil=[]
 for(let i=0;i<=78;i++){
 const a=i*.262,r=.008+.00189*i
 coil.push(new V(r*cos(a),0,r*sin(a)))
 }
 const seam=new T.TubeGeometry(new T.CatmullRomCurve3(coil),78,.009,4,false)
 for(let side of [-1,1])for(let j=0;j<9;j++){
 const layer=Math.floor(j/3),rack=group(bundles,side*(.88+layer*.14),.18+.33*layer,.32*(j%3))
 rack.rotation.y=.06*sin(7*j+side);rack.rotation.x=.05*cos(3*j)
 tube(rack,hide,0,0,0,.168,1.19).rotation.z=Math.PI/2
 for(const end of [-1,1]){
 tube(rack,0x875735,end*.596,0,0,.158,.012).rotation.z=Math.PI/2
 piece(rack,seam,0x422d24,end*.606,0,0,1,1,1).rotation.z=Math.PI/2
 }
 for(let off of [-.35,.35])tube(rack,0x3a2717,off,0,0,.175,.062).rotation.z=Math.PI/2
 }
 batch(bundles)
 for(let i=-1;i<=1;i++)objects.push([x+i*2.56,z,2.49])
 // Cold-night shelters along the horizon.
 for(let i=0;i<9;i++){
 const sign=i%2?-1:1,a=sign*(44+i*3.2),b=26-i*6
 block(city,stone,a,4,b,8,9,9)
 for(let j=0;j<6;j++)block(city,stone,a,8.53+j*.6,b,9-j*1.42,.68,9.75)
 }
 return (t,dt)=>{
 const open=s>=8
 bundles.visible=open
 door.position.y=T.MathUtils.damp(door.position.y,open?5.78:2,2,dt)
 }
}
// Shallow rings follow the traveller. The ice seals them under the snow.
function thaw(lake){
 const u=lake.material.uniforms
 u.frost={value:0};u.foot={value:new T.Vector2()};u.speed={value:0}
 let lastX,lastZ
 return (p,dt)=>{
 const frozen=c===0&&(s<8||s===10)
 u.frost.value=T.MathUtils.damp(u.frost.value,frozen?1:0,1.24,dt)
 const wet=!frozen&&p.y<-.47
 if(doing==='soak'){
 const v=team[1].node.position
 u.foot.value.set(v.x,v.z);u.speed.value=1.72
 lastX=p.x;lastZ=p.z;return
 }
 const speed=wet&&lastX!==undefined?clamp(Math.hypot(p.x-lastX,p.z-lastZ)/(dt*3+.001)):0
 u.speed.value=T.MathUtils.damp(u.speed.value,speed,4.6,dt)
 if(wet)u.foot.value.set(p.x,p.z)
 lastX=p.x;lastZ=p.z
 }
}
