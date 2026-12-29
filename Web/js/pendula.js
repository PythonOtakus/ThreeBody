'use strict'
function suspension(city,g,x,z,h,wall,bronze){
 const timber=0x30231c,cord=0x5c412b
 const r=h*.28, topY=g.position.y
 for(let s of [-1,1]){
 const tower=group(city,x+s*r,topY,z)
 for(let j=0;j<5;j++){
 block(tower,j===2?bronze:wall,0,.58+j*.23,0,2.34-j*.16,.23,2.32-j*.16)
 }
 tube(tower,bronze,0,2.26,0,.33,1.83,'cone')
 for(let side of [-1,1]){
 for(let j=0;j<4;j++)block(tower,timber,-s*(.66+.32*j),-3.07+.54*j,side*.71,1.32+.54*j,.3,.35)
 rod(tower,timber,[-s*.56,-4.26,.73*side],[-s*3.96,-.65,.73*side],.15)
 block(tower,bronze,0,-3.72,side*.858,1.35,1.35,.11)
 }
 }
 for(let n of [-1,1]){
 block(city,timber,x,topY+.97,z+n*.87,r*2,.098,.098)
 for(let i=-10;i<=10;i++)
 block(city,timber,x+i*r/10,topY+.68,z+n*.87,.078,.62,.078)
 }
 const bob=-h*.772
 // Sample one chipped surface for the granite and its rope cradle.
 const shape=(x,y,z)=>1+.033*sin(7*x+4*y+2*z)+.021*sin(9*z-8*y+4*x)+.012*cos(19*x-16*z)
 const granite=relief('bob')
 granite.color.setRGB(1.26,1.11,.94)
 const rock=piece(g,new T.IcosahedronGeometry(1,11),granite,0,bob,0,h*.08,h*.075,h*.072)
 rock.name='Suspended stone'
 const pos=rock.geometry.attributes.position
 for(let i=0;i<pos.count;i++){
 const v=new V().fromBufferAttribute(pos,i)
 v.multiplyScalar(shape(v.x,v.y,v.z));pos.setXYZ(i,v.x,v.y,v.z)
 }
 rock.geometry.computeVertexNormals()
 function knot(a,b){
 const x=cos(a)*cos(b),y=sin(b),z=sin(a)*cos(b),r=shape(x,y,z)+.018
 return [x*r*h*.08,bob+y*r*h*.075,z*r*h*.072]
 }
 for(let i=0;i<12;i++){
 const a=i*tau/12
 let last=knot(a,.31)
 rod(g,cord,[.18*cos(a),-.57,.18*sin(a)],last,.04)
 for(let j=1;j<=15;j++){
 const next=knot(a,.31-j*1.88/15)
 rod(g,cord,last,next,.038);last=next
 }}
 for(const b of [.31,.24,-.42,-.49]){
 let last=knot(0,b)
 for(let j=1;j<=48;j++){
 const next=knot(j*tau/48,b)
 rod(g,cord,last,next,.046);last=next
 }}
 for(let i=0;i<4;i++)tube(g,bronze,0,-1.06-i*.24,0,.34,.153)
 g.userData.eye=new V(...knot(Math.PI/2,-.45))
 const ring=piece(g,new T.TorusGeometry(.126,.031,8,18),bronze,...g.userData.eye,1,1,1)
 ring.rotation.y=Math.PI/2
 batch(g)
}
// Fixed pulleys keep the line at hand height. Feet stay planted.
function ropeTeams(scene,swings,ground){
 const n=swings.length*4
 const parts=[]
 function set(form,mat,count=n){
 const mesh=new T.InstancedMesh(form,paint(mat),count)
 mesh.frustumCulled=false;mesh.castShadow=true;mesh.receiveShadow=true;scene.add(mesh)
 parts.push(mesh)
 return mesh
 }
 const body=set(forms.tusk,0x40332a),leg=set(forms.cyl,0x211c1b,n*2),helmet=set(forms.sphere,metal)
 const arms=set(forms.cyl,0x594331,n*4),plates=set(forms.tusk,bronzeTrim())
 const line=set(forms.cyl,0x674323,swings.length*2)
 const face=set(forms.sphere,0x855840),brim=set(forms.cyl,metal),skirt=set(forms.tusk,0x432d21)
 const shoulders=set(forms.sphere,metal,n*2),hands=set(forms.sphere,0x673d23,n*2),bases=group(scene)
 function place(mesh,i,a,x,y,z){
 dummy.position.copy(a);dummy.scale.set(x,y,z);dummy.quaternion.identity();dummy.updateMatrix();mesh.setMatrixAt(i,dummy.matrix)
 }
 const fixed=swings.map(({position:p})=>{
 const x=p.x+Math.sign(p.x)*1.62,z=p.z+3.84,y=ground(x,z)+1.12
 for(const side of [-1,1]){
 block(bases,0x472d1d,x+.157*side,y-.66,z,.105,1.44,.19)
 rod(bases,0x392014,[x+.157*side,y-.3,z],[x+.157*side,y-1.27,z+.48],.071)
 }
 tube(bases,metal,x,y-.132,z,.131,.39).rotation.z=Math.PI/2
 for(let j=0;j<4;j++)for(let d of [-1,1]){
 const px=x+.34+d*.1,pz=z+1+j*.99+d*.205
 ball(bases,0x261b15,px,ground(px,pz)+.077,pz,.071,.088,.153)
 }
 return new V(x,y,z)
 })
 batch(bases)
 const dummy=new T.Object3D(),up=new V(0,1,0)
 function link(mesh,i,a,b,width){
 const delta=b.clone().sub(a)
 dummy.position.copy(a).lerp(b,.5);dummy.scale.set(width,delta.length(),width)
 dummy.quaternion.setFromUnitVectors(up,delta.normalize());dummy.updateMatrix()
 mesh.setMatrixAt(i,dummy.matrix)
 }
 return ()=>{
 for(let k=0;k<swings.length;k++){
 const g=swings[k],p=g.position,start=fixed[k]
 const anchor=g.userData.eye.clone().applyQuaternion(g.quaternion).add(p)
 const end=new V(start.x,ground(start.x,start.z+4.6)+1.14,start.z+4.6)
 link(line,k*2,anchor,start,.035);link(line,k*2+1,start,end,.035)
 const pull=g.rotation.z*4.36*Math.sign(p.x)
 for(let j=0;j<4;j++){
 const i=4*k+j,at=start.clone().lerp(end,(.86+j*.99+pull*.14)/4.6),x=at.x+.34,z=start.z+1+j*.99
 const hip=new V(x,ground(x,z)+.879,z+.055*pull)
 const neck=hip.clone().add(new V(-.083,.568-.056*pull*pull,-.123+.24*pull))
 link(body,i,hip,neck,.19);link(plates,i,hip.clone().lerp(neck,.26),neck,.223)
 place(skirt,i,hip,.232,.39,.194)
 place(face,i,neck.clone().add(new V(0,.13,-.047)),.101,.141,.106)
 place(helmet,i,neck.clone().add(new V(0,.202,0)),.139,.119,.148)
 place(brim,i,neck.clone().add(new V(0,.174,-.012)),.151,.053,.151)
 for(let l=0;l<2;l++){
 const f=l?1:-1
 link(leg,i*2+l,new V(x+f*.1,ground(x+f*.1,z+f*.205)+.08,z+f*.205),hip.clone().add(new V(f*.097,0,0)),.081)
 const upper=neck.clone().add(new V(f*.192,-.063,0)),hand=at.clone().add(new V(0,0,f*.117))
 const mid=upper.clone().lerp(hand,.51).add(new V(.055*f,-.132,.117))
 link(arms,i*4+l*2,upper,mid,.071);link(arms,i*4+l*2+1,mid,hand,.061)
 place(shoulders,i*2+l,upper,.103,.116,.134);place(hands,i*2+l,hand,.054,.057,.077)
 }
 }
 }
 for(const p of parts)p.instanceMatrix.needsUpdate=true
 }
}
