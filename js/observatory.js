'use strict'
// Two concentric shells on independent axes. The cutaway in the outer shell
// reveals perforations in the inner sphere when it turns toward the viewer.
function observatory(scene,city,stone,brass,objects){
 const center=group(scene,-3,13.29,-33)
 const shell=group(center),core=group(center),train=[]
 const bright=new T.MeshBasicMaterial({color:0xffd394})
 const band=new T.TorusGeometry(1,.015,8,96)
 const bronze=bronzeTrim()
 bronze.side=T.DoubleSide
 const outer=new T.SphereGeometry(1.09,80,48,0,tau,.54,Math.PI-.54)
 piece(shell,outer,bronze,0,0,0,1,1,1)
 piece(shell,band,gold,0,.934,0,.57,.57,.57).rotation.x=Math.PI/2
 for(let j=0;j<4;j++){
 const b=piece(shell,band,gold,0,0,0,1.098,1.098,1.098)
 b.rotation.set(j===0?Math.PI/2:0,j*Math.PI/4,0)
 }
 const inner=new T.MeshStandardMaterial({color:0x694326,roughness:.48,metalness:.15})
 piece(core,new T.SphereGeometry(.983,48,32),inner,0,0,0,1,1,1)
 for(let i=0;i<386;i++){
 const a=i*2.39996,v=(i+.5)/193-1,r=sqrt(1-v*v),d=i%7?.017:.031
 ball(core,bright,r*cos(a)*.982,v*.982,r*sin(a)*.982,d,d,d)
 }
 batch(core)
 for(let sign of [-1,1]){
 const x=-3+sign*1.26
 block(city,brass,x,12.38,-33,.176,2.28,.36)
 rod(city,gold,[x,13.29,-33],[x-sign*.24,13.29,-33],.129)
 }
 tube(city,brass,-3,11.36,-33,1.49,.5)
 for(let h of [11.23,11.51,11.89])tube(city,gold,-3,h,-33,1.53,.068)
 tube(city,metal,-3,12.04,-33,.42,.56)
 const wheel=group(scene,-3,11.72,-33)
 for(let i=0;i<48;i++){
 const a=i*tau/48
 block(wheel,gold,1.415*cos(a),0,1.415*sin(a),.24,.307,.119).rotation.y=-a
 }
 tube(wheel,metal,0,0,0,1.39,.33);batch(wheel)
 for(let j=-2;j<=2;j++){
 const r=j%2?.49:.354,x=-3+j*.926
 const gear=group(scene,x,11.77,-31.69)
 rod(city,metal,[x,11.77,-31.45],[x,11.77,-32.99],.085)
 block(city,brass,x,11.39,-31.89,.192,.57,.18)
 for(let f of [.92,1,.32])piece(gear,band,gold,0,0,0,r*f,r*f,r*f)
 for(let i=0;i<16;i++){
 const a=i*tau/16
 if(i%2===0)rod(gear,brass,[0,0,0],[r*cos(a),r*sin(a),0],.035)
 block(gear,gold,r*cos(a),r*sin(a),0,.126,.088,.112).rotation.z=a
 }
 batch(gear);train.push(gear)
 }
 // Smaller refractors, an armillary sphere and a case of smoked filters.
 for(let i=0;i<3;i++){
 const x=i===0?4:i===1?7.6:-7.7,z=i===0?-34:-31.6,r=i===0?1:.61
 const stand=group(city,x,11.1,z);stand.rotation.y=i===0?0:i===1?-1.13:2.43;stand.scale.setScalar(r)
 for(let k=0;k<3;k++)rod(stand,brass,[0,1.69,0],[cos(k*2.094),0,sin(k*2.094)],.073)
 const scope=group(stand,0,1.67,0);scope.rotation.x=i===2?-.19:.476
 for(let [y,r,len,mat] of [[-.55,.241,3.51,brass],[1.29,.11,.44,metal],[-2.37,.3,.17,gold],[-2.46,.27,.035,0x152432],[1.52,.122,.068,0x0d1527]]){
 tube(scope,mat,0,0,y,r,len).rotation.x=Math.PI/2
 }
 for(let k=0;k<7;k++)tube(scope,k%2?gold:metal,0,0,1.11-.53*k,.267,.065).rotation.x=Math.PI/2
 }
 block(city,0x442a1b,5.32,11.42,-32.18,.93,.62,.62)
 block(city,brass,5.32,11.85,-32.48,.93,.27,.036).rotation.x=-.26
 for(let i=0;i<3;i++)tube(city,0x140f0e,5.05+i*.27,11.759,-32.18,.113,.04)
 for(let x of [-7.4,7.4]){
 const ring=group(city,x,12.67,-36.86)
 for(let i=0;i<6;i++){
 const b=piece(ring,band,i%2?gold:brass,0,0,0,1.15,1.15,1.15);b.rotation.set(i*.674,i*.71,0)
 }
 tube(ring,metal,0,-1.33,0,.58,.48);ball(ring,gold,0,0,0,.18,.18,.18)
 }
 objects.push([-3,-33,1.54],[4,-34,.62],[5.32,-32.18,.39])
 for(let i=0;i<44;i++)for(const side of [-1,1]){
 if(i%4===0)block(city,stone,side*2.51,i*.255+.45,-7-i*.516,.37,1.32,.36)
 block(city,brass,side*2.51,i*.255+1.11,-7-i*.516,.256,.149,.64).rotation.x=.458
 }
 for(let i=0;i<8;i++)block(city,stone,0,i*.625+.34,-35.44,3.31,.609,.63)
 return t=>{
 const drive=t*.34+1.27*sin(t*.64)+.21*sin(t*1.77)
 shell.rotation.set(1.21+.46*sin(t*.53),drive*.68,.26*cos(t*.36))
 core.rotation.set(drive*.5,-drive,sin(t*.32))
 wheel.rotation.y=drive*.78
 train.forEach((g,i)=>g.rotation.z=drive*(i%2?-1.54:1.92)+i*.2)
 }
}
