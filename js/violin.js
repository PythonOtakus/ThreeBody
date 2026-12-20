'use strict'
// The bow and both hands share the violin frame in chest coordinates.
function streetPlayer(actor){
 const {node,chest,hip,arms,legs,head}=actor
 const instrument=group(chest,-.086,.562,-.193),bow=group(instrument)
 instrument.rotation.y=.821
 const varnish=new T.MeshStandardMaterial({color:0x9f4218,roughness:.33,metalness:.09})
 const ebony=0x1c130f,ivory=0xefcc8c
 const points=[]
 for(let sign of [-1,1]){
 const side=[[0,.158],[.066,.146],[.099,.11],[.102,.063],[.072,.022],[.053,0],[.071,-.041],[.09,-.072],[.074,-.132],[.05,-.16],[0,-.168]]
 for(const [x,z] of sign<0?side:side.reverse())points.push(new T.Vector2(sign*x,z))
 }
 const shape=new T.Shape(new T.SplineCurve(points).getPoints(112))
 const body=new T.ExtrudeGeometry(shape,{depth:.049,bevelSize:.004,bevelThickness:.004,bevelSegments:3})
 body.rotateX(Math.PI/2)
 piece(instrument,body,varnish,0,.022,0,1,1,1)
 block(instrument,ebony,0,.033,-.226,.044,.034,.343)
 block(instrument,ivory,0,.042,.027,.074,.033,.006)
 block(instrument,ebony,0,.044,.12,.046,.017,.071)
 ball(instrument,ebony,.058,.04,.117,.054,.018,.04)
 ball(instrument,varnish,0,.033,-.412,.026,.029,.046)
 for(const side of [-1,1]){
 for(let j=0;j<2;j++)rod(instrument,ebony,[0,.024,-.341-.041*j],[side*.052,.034,-.341-.041*j],.008)
 rod(instrument,ebony,[side*.035,.025,.066],[side*.04,.025,-.009],.003)
 }
 for(let i=0;i<4;i++)rod(instrument,ivory,[i*.011-.016,.061,.131],[i*.007-.01,.059,-.384],.00115)
 rod(bow,ivory,[-.672,0,0],[0,0,0],.0035)
 rod(bow,0x6e341e,[-.675,.014,0],[.046,.014,0],.0043)
 block(bow,ebony,0,.009,0,.067,.019,.016)
 const seat=group(node,0,0,.086)
 block(seat,0x404854,0,.212,0,.71,.43,.5)
 block(seat,0x96969a,0,.452,0,.76,.068,.55)
 const hat=group(node,-.49,0,-.83)
 tube(hat,0x231916,0,.068,0,.126,.126,'tusk').rotation.x=Math.PI
 tube(hat,0x231916,0,.128,0,.194,.018)
 tube(hat,0x070608,0,.14,0,.116,.012)
 for(let i=0;i<7;i++)tube(hat,i%3?gold:metal,.065*sin(i*2),.149+i*.0006,.069*cos(i*4),.016,.003)
 batch(hat)
 const down=new V(0,-1,0)
 function grip(arm,at){
 const {upper,fore,sign}=arm
 const dir=at.sub(upper.position),length=clamp(dir.length(),.08,.63)
 dir.normalize()
 const h=(.316**2-.327**2+length**2)/(2*length)
 const pole=new V(sign*.43,-1,.14)
 pole.addScaledVector(dir,-dir.dot(pole)).normalize()
 const elbow=dir.clone().multiplyScalar(h).addScaledVector(pole,sqrt(Math.max(.0,.316**2-h*h)))
 const wrist=dir.multiplyScalar(length).sub(elbow)
 upper.quaternion.setFromUnitVectors(down,elbow.normalize())
 fore.quaternion.setFromUnitVectors(down,wrist.normalize()).premultiply(upper.quaternion.clone().invert())
 }
 let lastBeat=-1
 function phrase(t){
 const beat=Math.floor(t*2.32)
 if(beat===lastBeat||!audio||!prefs.sound)return
 lastBeat=beat
 const range=node.position.distanceTo(hero.node.position)
 const pitch=[0,7,5,4,2,4,0,null,0,4,9,7,5,4,2,null][beat%16]
 if(range>14||pitch===null)return
 const hz=293.66*2**(pitch/12),at=audio.currentTime
 const source=audio.createOscillator(),volume=audio.createGain(),filter=audio.createBiquadFilter()
 source.type='sawtooth';filter.frequency.value=1270
 for(let j=0;j<=24;j++)source.frequency.setValueAtTime(hz*(1+.0038*sin(j*.71)+.0018*cos(beat)),at+j*.018)
 volume.gain.setValueAtTime(.0001,at)
 volume.gain.linearRampToValueAtTime(.089*(1-range/14),at+.079)
 volume.gain.exponentialRampToValueAtTime(.0001,at+.49)
 source.connect(filter).connect(volume).connect(master);source.start();source.stop(at+.5)
 }
 return t=>{
 hip.position.y=.551
 for(const {thigh,calf,boot,sign} of legs){
 thigh.rotation.set(1.51,-.152*sign,0);calf.rotation.set(-1.58,0,0);boot.rotation.x=.07
 }
 chest.rotation.y=.054*sin(t*1.3)
 head.rotation.z=.18-.074*(actor.cue?.speech??0);head.rotation.x=-.19+(actor.cue?.nod??0)
 bow.position.set(.326+.129*cos(t*2.32*Math.PI),.065,-.027)
 bow.rotation.z=.108
 const local=v=>v.applyQuaternion(instrument.quaternion).add(instrument.position)
 grip(arms[0],local(new V(0,.012,-.302+.019*sin(t*5))))
 grip(arms[1],local(bow.position.clone()))
 phrase(t)
 }
}
