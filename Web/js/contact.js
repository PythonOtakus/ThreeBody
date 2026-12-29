'use strict'
// Rotate the fingertips about the knuckle line. One relative target per
// hand, so the fingers do not each need a draw call.
function articulate(hand,fore,sign){
 hand.userData.dynamic=true
 forge(hand)
 const fingers=[]
 for(const m of hand.children){
 if(!m.isMesh||m.geometry.type!=='BufferGeometry')continue
 const g=m.geometry,p=g.attributes.position
 const d=new Float32Array(p.count*3)
 for(let i=0;i<p.count;i++){
 const y=p.getY(i)+.078,x=p.getX(i),z=p.getZ(i)
 if(y>=0)continue
 const theta=-sign*(.67+z*3)*T.MathUtils.smoothstep(-y,0,.024)
 d[3*i]=x*cos(theta)-y*sin(theta)-x
 d[3*i+1]=x*sin(theta)+y*cos(theta)-y
 }
 g.morphTargetsRelative=true;g.morphAttributes.position=[new T.BufferAttribute(d,3)]
 m.updateMorphTargets();fingers.push(m)
 }
 let flex=0,turn=0
 fore.userData.grip=(dt,value,palm)=>{
 flex=T.MathUtils.damp(flex,value,16,dt);turn=T.MathUtils.damp(turn,palm,11,dt)
 hand.rotation.y=sign*turn
 hand.rotation.z=-sign*(.11+.105*flex)
 for(const m of fingers)m.morphTargetInfluences[0]=flex
 }
}
// Both wrists solve toward the same contact location, with mirrored
// elbow poles and a shared vertical impulse. Coordinates are chest-local.
function meetHands(actor,target,weight){
 const arm=actor.arms[1],u=arm.upper,v=arm.fore
 const d=actor.chest.worldToLocal(target.clone()).sub(u.position)
 const r=clamp(d.length(),.18,.633)
 d.normalize()
 const along=(.316**2-.319**2+r*r)/(2*r)
 const pole=new V(.78,-1,.07)
 pole.addScaledVector(d,-d.dot(pole)).normalize()
 const elbow=pole.multiplyScalar(Math.sqrt(Math.max(0,.316**2-along**2))).addScaledVector(d,along)
 const wrist=d.multiplyScalar(r).sub(elbow)
 const down=new V(0,-1,0)
 const q=new T.Quaternion().setFromUnitVectors(down,elbow.normalize())
 const k=new T.Quaternion().setFromUnitVectors(down,wrist.normalize())
 u.quaternion.slerp(q,weight)
 v.quaternion.slerp(q.invert().multiply(k),weight)
}
function welcome(dt){
 const e=exchange
 if(!e||c!==4||s!==1)return
 const smooth=T.MathUtils.smoothstep,t=worldTime-e.start
 const npc=e.primary,a=hero.node.position,b=npc.node.position
 const gap=a.distanceTo(b)
 if(!e.distance)e.distance=gap
 const arrive=.38+Math.abs(e.distance-1.01)*.87
 const step=smooth(t,.16,arrive)
 const next=e.distance+(1.01-e.distance)*step
 if(!e.end&&gap>.01){
 npc.cue.stride=Math.min(2.3,Math.abs(next-gap)/Math.max(.001,dt))
 b.lerp(a,1-next/gap)
 }
 const f=t-arrive
 e.grip=smooth(f,-.14,.34)*(1-smooth(f,1.12,1.66))*e.weight
 if(e.grip<.001)return
 const touch=a.clone().lerp(b,.5)
 touch.y+=1.14+.043*sin((f-.32)*10.4)*smooth(f,.26,.44)
 for(const person of [hero,npc]){
 if(!person.cue)continue
 const side=person===hero?1:-1
 person.cue.touch=touch.clone().addScaledVector(e.across,.021*side)
 person.cue.grip=e.grip
 }
}
// Compensate for hip sway during the planted part of each stride.
function soleContact(leg,node,hip,phase,stance,pace,jump,ground){
 const {thigh,calf,boot}=leg
 if(!ground||pace<.26||phase>=stance||jump>.02){leg.anchor=null;return}
 const foot=boot.getWorldPosition(new V())
 if(!leg.anchor||leg.anchor.distanceToSquared(foot)>.22**2){
 leg.anchor=foot.clone()
 leg.anchor.y=ground(foot.x,foot.z)+.081
 }
 const weight=pace*T.MathUtils.smoothstep(phase,0,.06)*(1-T.MathUtils.smoothstep(phase,stance*.67,stance))
 if(weight<.01)return
 const d=hip.worldToLocal(leg.anchor.clone()).sub(thigh.position)
 const len=clamp(d.length(),.21,.885)
 const bend=Math.acos(clamp((.448**2+len*len-.437**2)/(.896*len),-1,1))
 const knee=Math.acos(clamp((.448**2+.437**2-len*len)/(2*.448*.437),-1,1))-Math.PI
 const ankle=thigh.rotation.x+calf.rotation.x+boot.rotation.x
 thigh.rotation.x+=weight*(Math.atan2(-d.z,-d.y)+bend-thigh.rotation.x)
 thigh.rotation.z=weight*clamp(Math.atan2(d.x,-d.y),-.22,.22)
 calf.rotation.x+=weight*(knee-calf.rotation.x)
 boot.rotation.x=ankle-thigh.rotation.x-calf.rotation.x
 boot.rotation.z=-thigh.rotation.z-hip.rotation.z*weight
}
