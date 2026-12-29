'use strict'
const T=THREE, V=T.Vector3
function group(parent,x=0,y=0,z=0){
 const node=new T.Group();node.position.set(x,y,z);parent.add(node);return node
}
const forms={block:new T.BoxGeometry(),bead:new T.SphereGeometry(1,8,6),sphere:new T.SphereGeometry(1,18,14),cyl:new T.CylinderGeometry(1,1,1,14),cone:new T.CylinderGeometry(.04,1,1,9),rock:new T.DodecahedronGeometry(1,0),tusk:new T.CylinderGeometry(.78,1,1,14)}
const paints=new Map()
function paint(color){
 if(color.isMaterial)return color
 if(!paints.has(color))paints.set(color,new T.MeshStandardMaterial({color,roughness:.87}))
 return paints.get(color)
}
function piece(root,shape,color,x,y,z,a,b,d){
 const m=new T.Mesh(typeof shape==='string'?forms[shape]:shape,paint(color))
 m.position.set(x,y,z);m.scale.set(a,b,d);m.castShadow=m.receiveShadow=true;root.add(m);return m
}
const block=(p,col,...v)=>piece(p,'block',col,...v)
const ball=(p,col,...v)=>piece(p,Math.max(v[3],v[4],v[5])<.043?'bead':'sphere',col,...v)
const tube=(p,col,x,y,z,r,l,s='cyl')=>piece(p,s,col,x,y,z,r,l,r)
function rod(p,col,a,b,r){
 const v=new V(...a),u=new V(...b),m=tube(p,col,...v.clone().lerp(u,.5).toArray(),r,v.distanceTo(u))
 m.quaternion.setFromUnitVectors(new V(0,1,0),u.sub(v).normalize());return m
}
const gold=new T.MeshStandardMaterial({color:0xbb8040,roughness:.36,metalness:.55})
const metal=new T.MeshStandardMaterial({color:0x57544f,roughness:.32,metalness:.6})
// Batch repeated elements into one draw per material and geometry.
function batch(root){
 root.updateWorldMatrix(true,true)
 const inv=root.matrixWorld.clone().invert(),by=new Map()
 root.traverse(m=>{
 if(!m.isMesh||m.isInstancedMesh||m.userData.dynamic)return
 const k=m.geometry.uuid+m.material.uuid
 if(!by.has(k))by.set(k,[])
 by.get(k).push(m)
 })
 for(let list of by.values()){
 if(list.length<3)continue
 let first=list[0],inst=new T.InstancedMesh(first.geometry,first.material,list.length)
 inst.castShadow=first.castShadow;inst.receiveShadow=first.receiveShadow
 list.forEach((m,i)=>{inst.setMatrixAt(i,new T.Matrix4().multiplyMatrices(inv,m.matrixWorld));m.removeFromParent()})
 root.add(inst)
 }}
// Mixamo-derived swing curves (js/motion.js), sampled with wrap-around and blended walk -> run.
function motionAt(clip,joint,axis,ph){
 const f=clip.frames,a=(joint==='hipPos'?clip.hipPos:clip.joints[joint])[axis],x=(((ph%1)+1)%1)*f,i=Math.floor(x),u=x-i
 return a[i%f]*(1-u)+a[(i+1)%f]*u
}
function adventurer(root,style=0){
 const node=group(root),hip=group(node,0,.952),chest=group(hip),legs=[],arms=[]
 const dark=0x201914,leather=0x452b1c
 const wrap=style?garment(style===1?0xac9d81:style===2?0x968174:0x545268):richCloth()
 for(const sign of [-1,1]){
 const thigh=group(hip,sign*.094),calf=group(thigh,0,-.448),boot=group(calf,0,-.437)
 legs.push({thigh,calf,boot,sign})
 const upper=group(chest,sign*(style===1?.183:.204),.526),fore=group(upper,0,-.316)
 arms.push({upper,fore,sign})
 }
 const head=group(chest,0,.727,-.031)
 const role=!style?'':c===4?(style===1?'violin':'delegate'):c===2?['','philosopher','pontiff','astronomer'][style]:c===3&&style!==1?(style===2?'astronomer':'mathematician'):c===5?'witness':''
 const cadence=style?.9+.164*(.5+.5*cos(style*7.5+c*1.77)):1
 const expression=portrait(head,style,role)
 if(role)periodDress(role,head,chest,arms,legs)
 else dress(chest,arms,legs,style)
 const tails=role?()=>{}:coatTails(chest,legs,style),cape=role?()=>{}:windCape(chest,wrap,style)
 let blade=group(chest,-.192,.113,.035);blade.scale.setScalar(.78);blade.rotation.x=-.58;blade.rotation.z=-.07
 block(blade,0x211a14,0,-.395,0,.075,.79,.046)
 block(blade,gold,0,0,0,.186,.032,.075);tube(blade,leather,0,.133,0,.025,.25)
 for(let i=0;i<9;i++)tube(blade,i%3?dark:gold,0,.02+i*.031,0,.029,.012)
 ball(blade,gold,0,.263,0,.042,.035,.04)
 block(blade,gold,0,-.78,0,.08,.06,.05)
 if(role)blade.removeFromParent()
 let pack
 if(style===1&&c===0)pack=sandClock(chest)
 if(style===0){
 const straps=group(chest,-.016,.173,.207);straps.rotation.x=-.131;straps.scale.setScalar(.78)
 const scabbard=group(straps,.04,0,.039);scabbard.rotation.z=-.78
 block(scabbard,bronzeTrim(),0,-.115,0,.096,1.03,.055)
 for(let x of [-.042,.042])block(scabbard,gold,x,-.119,.029,.005,1.02,.006)
 for(let y of [-.635,-.594,-.21,.25,.37]){
 block(scabbard,gold,0,y,0,.105,.016,.068)
 block(scabbard,dark,0,y-.012,0,.108,.009,.071)
 ball(scabbard,gold,0,y,.037,.011,.013,.006)}
 for(let i=0;i<5;i++)block(scabbard,gold,0,.393+i*.009,0,.26-i*.031,.012,.071)
 for(let i=0;i<17;i++)tube(scabbard,i%6===0?gold:leather,0,.45+i*.016,0,.035,.007).rotation.z=.36
 block(scabbard,bronzeTrim(),0,.407,0,.244,.04,.09)
 cut(scabbard,smith(0xbc976f),[[.744,.033,.033],[.59,.031,.031],[.429,.034,.034]],islands[2])
 for(let j=0;j<10;j++)tube(scabbard,j%3?dark:gold,0,.457+j*.03,0,.035,.014)
 const ornament=smith()
 cut(scabbard,ornament,[[.795,.008,.008],[.788,.045,.045],[.776,.055,.055],[.754,.063,.063],[.727,.039,.039],[.705,.032,.032]],islands[3],0,40,14)
 tube(scabbard,gold,0,.758,0,.064,.007)
 tube(scabbard,gold,0,.732,0,.043,.007)
 swordDress(straps,scabbard)
 batch(straps)
 blade.removeFromParent()
 }
 // Flatten static details within each joint, preserving the independent pivots.
 for(const pivot of [...legs.flatMap(l=>[l.boot,l.calf,l.thigh]),...arms.flatMap(a=>[a.fore,a.upper]),chest]){
 const moving=pivot.children.filter(k=>k===head||k.userData.dynamic||k===pack?.pivot||legs.some(l=>l.boot===k||l.calf===k)||arms.some(a=>a.upper===k||a.fore===k))
 moving.forEach(k=>pivot.remove(k))
 forge(pivot);moving.forEach(k=>pivot.add(k))
 }
 let lastJump=0,landing=1,phase=0,pace=0,lag=0,prevYaw=0,lean=0,gaze=0,nod=0
 function animate(t,dt,speed,jump,gesture,ground){
 const run=clamp((speed-3.8)/3.5)
 pace+=(clamp(speed/1.35)-pace)*(1-Math.exp(-dt*18))
 const sway=node.rotation.y-prevYaw
 prevYaw=node.rotation.y
 lean+=(clamp(Math.atan2(sin(sway),cos(sway))*5,-1,1)*pace-lean)*clamp(dt*8)
 lag+=((run+.29*pace+.18*jump)-lag)*clamp(dt*6)
 const stride=1.48+clamp((speed-1)/2.85)*.88+run*1.07
 phase=(phase+dt*speed/stride)%1
 const gait=phase*tau,beat=sin(gait)
 // Mocap curves keep left-leg-forward at 0.25; our IK gait lands the left foot at phase 0.
 const mp=(phase+.25)%1
 const stance=.58-.17*run
 const breath=sin(2.13*t*cadence+style*1.38)
 if(lastJump>0&&jump===0)landing=0
 lastJump=jump;landing=Math.min(1,landing+dt*3.6)
 const absorb=sin(Math.PI*landing)*Math.exp(-1.28*landing)
 const low=.919-.145*absorb-.061*pace-.022*run-.032*jump+.0035*breath
 const reach=actor.reach||0
 // Mixamo Xbot curves: hips bob/sway, pelvis list/twist, thorax counter-rotation and arm swing.
 const mo=(j,a)=>motionAt(MOTION.walk,j,a,mp)*(1-run)+motionAt(MOTION.run,j,a,mp)*run
 const bob=mo('hipPos','y'),swayX=mo('hipPos','x'),hipAmp=pace*(1-.45*clamp(reach))
 hip.position.y=low-.27*reach+.019+.014*run+bob*pace*(1-.5*jump)
 const idle=1-pace
 const shift=idle*(.018+.012*sin(.86*t*cadence+style))
 hip.position.x=-swayX*pace+shift
 hip.rotation.set(-mo('hipRot','x')*hipAmp,mo('hipRot','y')*hipAmp*.92,-mo('hipRot','z')*hipAmp)
 const cue=actor.cue
 const watch=cue?.target??(style?hero?.node:team.find(n=>n.node.visible&&n.node.position.distanceToSquared(node.position)<19)?.node)
 let attention=0,vertical=0
 if(watch){
 const dx=watch.position.x-node.position.x,dz=watch.position.z-node.position.z,r=Math.hypot(dx,dz)
 const yaw=Math.atan2(-dx,-dz)-node.rotation.y,theta=Math.atan2(sin(yaw),cos(yaw))
 if((cue||r<5)&&Math.abs(theta)<1.51){
 attention=clamp(theta,-.75,.75)*(1-.63*pace)
 vertical=clamp(Math.atan2(watch.position.y-node.position.y,r),-.24,.24)
 }}
 gaze=T.MathUtils.damp(gaze,attention,6*cadence,dt);nod=T.MathUtils.damp(nod,vertical,6,dt)
 chest.rotation.set(-.021-.095*pace-.123*run-.126*gesture-.032*(style===1)-mo('chest','x')*hipAmp-.09*jump,mo('chest','y')*1.35*hipAmp+.022*breath+.136*idle+.18*gaze,-mo('chest','z')*1.25*hipAmp-.14*lean+shift*1.38)
 head.rotation.set(.025+.083*pace+.096*run-.086*gesture+.018*breath+nod-mo('head','x')*hipAmp,mo('head','y')*1.15*hipAmp+sin(t*.69*cadence+style)*.093*(.3+.7*idle)+.23*lean+gaze-.114*idle,-mo('head','z')*1.1*hipAmp-shift*.96)
 if(cue){
 head.rotation.x-=cue.nod+.034*cue.brow
 head.rotation.z+=.053*cue.brow
 chest.rotation.y-=cue.arm*.24
 chest.rotation.x-=cue.arm*.079+cue.bow*.61
 }
 chest.rotation.x-=.52*reach+.192*absorb
 head.rotation.x+=.17*reach
 const hold=pack?pack.update(dt,t):0
 if(hold){
 const glance=(1+sin(1.37*t))*.5
 head.rotation.y+=hold*(.149+.43*glance)
 head.rotation.x-=hold*(.09+.29*glance)
 }
 for(const {thigh,calf,boot,sign} of legs){
 const f=(phase+(sign>0?.5:0))%1,air=clamp((f-stance)/(1-stance))
 const swing=sin(air*Math.PI)
 const travel=f<stance?.5-f/stance:-.5*cos(air*Math.PI)-.15*sin(air*tau)
 const fore=travel*stride*stance*pace+sign*.081*(1-pace)+jump*sign*.22
 const lateral=sign*(.084+.036*(1-pace))
 thigh.position.x=lateral
 const a=node.rotation.y,p=node.position
 const d=ground?clamp(ground(p.x+cos(a)*lateral-sin(a)*fore,p.z-sin(a)*lateral-cos(a)*fore)-p.y,-.1,.14):0
 const height=hip.position.y-.081-d*(1-jump)-(.141+.142*run)*pace*swing*(1+.37*cos(air*Math.PI))-jump*(.26+.06*sign)
 const length=clamp(Math.hypot(height,fore),.141,.885)
 const bend=Math.acos(clamp((.448**2+length**2-.437**2)/(.896*length),-1,1))
 thigh.rotation.x=Math.atan2(fore,height)+bend
 calf.rotation.x=Math.acos(clamp((.448**2+.437**2-length**2)/(2*.448*.437),-1,1))-Math.PI
 const slope=ground?clamp((ground(p.x-sin(a)*.12,p.z-cos(a)*.12)-ground(p.x+sin(a)*.12,p.z+cos(a)*.12))/.24,-.36,.36):0
 boot.rotation.x=-thigh.rotation.x-calf.rotation.x+slope*(1-swing)*(1-jump)-pace*swing*(.29+.56*run)*(1+.6*cos(air*Math.PI))-jump*.35
 // heel strike (toe up) rolling through flat to toe-off (heel lifted) during stance
 if(f<stance)boot.rotation.x+=pace*(1-jump)*(.5-f/stance)*2*(.2-.05*run)
 boot.rotation.y=-sign*(.15-.09*pace)
 thigh.rotation.z=boot.rotation.z=0
 soleContact(legs[sign>0?1:0],node,hip,f,stance,pace,jump,ground)
 }
 for(const {upper,fore,sign} of arms){
 fore.rotation.set(0,0,0)
 const right=sign>0,side=right?1:-1
 const swing=motionAt(MOTION.walk,right?'armR':'armL','y',mp)*(1-run)*side+motionAt(MOTION.run,right?'armR':'armL','y',mp)*run*side
 const elbow=motionAt(MOTION.walk,right?'foreR':'foreL','y',mp)*(1-run)*side+motionAt(MOTION.run,right?'foreR':'foreL','y',mp)*run*side
 upper.rotation.x=.54*reach+swing*pace*(1-.3*clamp(reach))-.05*pace-.143*(1-pace)+.02*sign*(1-pace)+(sign===1?gesture*.91:0)
 fore.rotation.x=Math.max(-.05,.33*reach+.348+.028*breath+.054*sign*(1-pace)+.1*run+elbow*Math.min(1,pace))
 upper.rotation.z=sign*(.168+.149*pace+.41*jump+.017*breath)
 upper.rotation.y=sign*(.099+run*.096)
 if(jump>0){
 upper.rotation.x-=jump*(sign>0?.5:.28)
 upper.rotation.z+=sign*.22*jump
 fore.rotation.x+=jump*.42
 }
 if(cue&&sign===1){
 upper.rotation.x+=cue.arm*.76
 upper.rotation.z+=cue.arm*.37
 fore.rotation.x+=cue.arm*1.33
 fore.rotation.y-=cue.arm*.71
 }
 if(hold&&sign===-1)pack.reach(upper,fore)
 const present=sign===1?(cue?.arm||0):0
 const grip=sign===1?(cue?.grip||0):0
 fore.userData.grip?.(dt,role==='violin'?.43:.21+.43*pace-.56*present-.32*grip-.34*reach,.78*present-.23*pace)
 }
 if(cue?.touch)meetHands(actor,cue.touch,cue.grip)
 const voice=cue?.speech??0
  actor.updateClothes=()=>{
 expression(t,dt,pace,voice,cue?.brow??0,cue,lean)
 tails(t,dt,run,pace,lean)
 cape(t,dt,lag,pace,lean,Math.abs(beat))
 actor.updateClothes=null
 }
 if(!actor.distant||actor.perform||node.position.distanceToSquared(camera.position)<196)actor.updateClothes()
 }
 const actor={role,node,animate,pack,head,legs,arms,hip,chest}
 actor.detail=adaptiveCostume(actor,style)
 return actor
}
