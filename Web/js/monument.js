'use strict'
// The probe follows the bob. Prioritize the floor during movement.
// Keep moving parts out of the capture, so the bob never reflects itself.
function memorial(scene,city,objects,swings,glass,dome,earth){
 const lit=new T.MeshBasicMaterial({color:0xa3dcff}),red=new T.MeshBasicMaterial({color:0xff6239})
 const edge=new T.MeshStandardMaterial({color:0x99acbc,metalness:.51,roughness:.29})
 const dark=0x19232e,z=-24,H=36,L=28.7
 for(const side of [-1,1]){
 const x=side*11.7
 objects.push([x,z,2.68])
 for(let j=0;j<3;j++)block(city,dark,x,.25+j*.47,z,6-j*.48,.49,6-j*.48)
 for(let j=0;j<=12;j++){
 const r=2.2-j*.102,y=1.45+j*2.88
 block(city,metal,x,y,z,r*2+.35,.22,r*2+.35)
 if(j%3===0)block(city,lit,x,y+.128,z,r*2+.21,.058,r*2+.21)
 if(j===12)break
 for(let k=0;k<4;k++){
 const a=k*Math.PI/2+Math.PI/4
 const leg=(a,h,b)=>[x+Math.SQRT2*b*cos(a),h,z+Math.SQRT2*b*sin(a)]
 rod(city,edge,leg(a,y,r),leg(a,y+2.88,r-.102),.155)
 for(let d of [-1,1])rod(city,metal,leg(a,y,r),leg(a+d*Math.PI/2,y+2.88,r-.102),.074)
 }}
 block(city,metal,x,H+.68,z,3,1.17,3)
 tube(city,edge,x,H+2,z,.04,2.43);ball(city,red,x,H+3.22,z,.11,.14,.11)
 for(let j=0;j<14;j++){
 const pz=40-j*4.7,px=side*6.52
 block(city,metal,px,.32,pz,.26,.64,.26)
 block(city,lit,px,.67,pz,.25,.09,.25)
 }
 for(let dx of [4.92,5.28,14.6])block(city,edge,side*dx,.008,7,.054,.016,101)
 }
 for(const dz of [-.99,.99]){
 for(const dy of [0,1.23])block(city,edge,0,H+dy,z+dz,23.4,.16,.17)
 for(let j=0;j<24;j++){
 const x=-11.7+.975*j
 rod(city,edge,[x,H+1.23*(j%2),z+dz],[x+.975,H+1.23*(1-j%2),z+dz],.063)
 }}
 block(city,dark,0,H+.52,z,24,.91,1.82)
 block(city,lit,0,H-.055,z+1,21,.043,.045)
 for(let i=0;i<3;i++){
 const r=4.5+i*.24
 piece(city,new T.TorusGeometry(r,.025,6,112),i===1?lit:metal,0,.016,z,1,1,1).rotation.x=Math.PI/2
 }
 // Black glass slab, vertical fins, portico and steps.
 block(city,glass,-13,16,10,16,32,9)
 for(let i=-21;i<=-5;i++)block(city,metal,i,16,14.61,.127,32,.28)
 for(let j=0;j<6;j++)block(city,edge,-11,.064+j*.128,16.85-j*.43,14,.13,4.9-j*.77)
 for(let i=0;i<5;i++){
 block(city,edge,-6.25-2.5*i,2.13,17,.25,4.26,.25)
 block(city,lit,-6.25-2.5*i,4.02,16,.26,.069,1.85)
 }
 block(city,dark,-12,4.43,15.5,14,.45,4.43)
 for(let j=0;j<4;j++)objects.push([-7-j*3.8,10,3])
 // Mirrored storage towers in the distance break up the skyline.
 for(let i=0;i<24;i++){
 const a=(i-11.5)*6.94,depth=-72-6.1*cos(i*9),h=4.3+7.1*(.5+.5*sin(i*7.24))
 const store=group(city,a,0,depth)
 store.rotation.y=i*.78
 block(store,glass,0,h/2,0,5,h,6)
 for(const side of [-1,1])block(store,edge,side*2.5,h/2,3,.12,h,.12)
 }
 const g=group(scene,0,H,z);swings.push(g)
 rod(g,edge,[0,0,0],[0,-L,0],.025)
 tube(g,edge,0,-L+1.72,0,.16,.24)
 const rt=new T.WebGLCubeRenderTarget(256,{generateMipmaps:false,minFilter:T.LinearFilter})
 const probe=new T.CubeCamera(.24,560,rt);probe.position.set(0,H-L,z)
 const chrome=new T.ShaderMaterial({
 uniforms:{sky:{value:rt.texture}},
 vertexShader:`varying vec3 n,p;
 void main(){p=(modelMatrix*vec4(position,1.)).xyz;n=normalize((vec4(normalMatrix*normal,0.)*viewMatrix).xyz);
 gl_Position=projectionMatrix*viewMatrix*vec4(p,1.);}`,
 fragmentShader:`varying vec3 n,p;uniform samplerCube sky;
 void main(){
 vec3 i=normalize(p-cameraPosition),N=normalize(n);
 vec3 d=reflect(i,N);
 vec3 col=textureCube(sky,d).rgb;
 float rim=pow(1.-clamp(dot(-i,N),0.,1.),3.);
 float strip=exp(-abs(d.y-.036)*39.);
 vec3 glint=vec3(1.,.79,.5)*pow(max(0.,dot(d,normalize(vec3(-.42,.21,-1.)))),124.);
 gl_FragColor=vec4(col*vec3(1.42,1.53,1.71)+vec3(.038,.052,.074)*(.52+rim*3.+strip)+glint*1.6,1.);
 }`})
 const bob=piece(g,new T.SphereGeometry(1,80,48),chrome,0,-L,0,3.13,1.72,1.84)
 bob.name='Chrome pendulum'
 const reel=group(scene,11.66,14,z+1.04)
 tube(reel,metal,0,0,0,.69,1.03).rotation.x=Math.PI/2
 for(let sign of [-1,1])tube(reel,edge,0,0,.56*sign,.82,.14).rotation.x=Math.PI/2
 for(let i=0;i<8;i++)rod(reel,dark,[0,0,.65],[.77*cos(i*tau/8),.77*sin(i*tau/8),.65],.046)
 const line=tube(scene,edge,0,0,0,.029,1)
 const up=new V(0,1,0),lead=new V(),anchor=new V(),delta=new V()
 // Freestanding console beside the winch.
 block(city,dark,7,.65,-22,.92,1.3,.58)
 block(city,lit,7,1.32,-22,.74,.052,.37)
 rod(city,metal,[7,1.33,-22],[7.23,1.67,-22],.053)
 ball(city,red,7.23,1.67,-22,.09,.09,.09)
 let release=null,last=Infinity,baked=false
 let faceIndex=0,refresh=-1
 const saved=new V(),cycle=[4,0,5,1,2],lastProbe=new V(),lastHero=new V()
 function reflect(gl,view,t){
 if(!Array.from(vault.values()).every(tex=>tex.image?.complete))return
 bob.getWorldPosition(probe.position)
 const d=view.position.distanceToSquared(probe.position)
 const shift=lastProbe.distanceToSquared(probe.position)
 const tracking=shift>.000035||lastHero.distanceToSquared(hero.node.position)>.001
 if(baked&&(!quality||d>38*38||t===refresh||!tracking&&t>=refresh&&t-refresh<.08))return
 const sweep=!baked||shift>1.4||t<refresh
 lastProbe.copy(probe.position);lastHero.copy(hero.node.position)
 const old=gl.getRenderTarget(),shadows=gl.shadowMap.autoUpdate
 const hidden=scene.children.filter(o=>o.visible&&(o===g||o===line||o===reel||o.isPoints||(!quality&&o!==city&&o!==earth&&o!==dome&&!o.isLight)))
 const standIn=hero.reflected
 if(standIn){
 standIn.position.y=hero.hip.position.y
 standIn.rotation.copy(hero.chest.rotation)
 for(let i=0;i<2;i++){
 standIn.userData.legs[i].quaternion.copy(hero.legs[i].thigh.quaternion)
 standIn.userData.sleeves[i].quaternion.copy(hero.arms[i].upper.quaternion)
 }
 standIn.updateMatrixWorld(true);standIn.visible=true;hero.hip.visible=false
 }
 gl.shadowMap.autoUpdate=false;saved.copy(dome.position)
 hidden.forEach(o=>o.visible=false);dome.position.copy(probe.position);dome.updateMatrixWorld()
 try{
 if(sweep){probe.update(gl,scene);baked=true}
 else{
 probe.updateMatrixWorld(true)
 // Keep the moving foreground current. During a swing refresh every
 // lateral view within three frames; catch up all faces after a discontinuity.
 const count=tracking?(shift>.000035&&d<26*26?3:2):1
 for(let j=0;j<count;j++){
 const index=tracking&&j===0?3:cycle[faceIndex++%cycle.length]
 gl.setRenderTarget(rt,index)
 gl.render(scene,probe.children[index])
 }
 }
 refresh=t
 }finally{
 if(standIn){standIn.visible=false;hero.hip.visible=true}
 gl.setRenderTarget(old);hidden.forEach(o=>o.visible=true)
 dome.position.copy(saved);dome.updateMatrixWorld();gl.shadowMap.autoUpdate=shadows
 }
 }
 function update(t,weather,dt){
 const moving=weather==='swing'
 if(!moving||t<last)release=null
 if(moving&&release===null)release=s===3?0:t
 last=t
 const elapsed=moving?t-release:0
 const phase=.65*elapsed+.34*sin(elapsed*.32)
 const hoist=s<2?0:1
 if(!moving)g.userData.rise=hoist?Math.min(1,(t<last?0:g.userData.rise??0)+dt*.44):0
 const a=moving?1:g.userData.rise
 g.rotation.z=.197*(moving?cos(phase):a*a*(3-2*a))
 g.userData.phase=moving?phase+Math.PI*.5:null
 line.visible=elapsed<.68
 if(line.visible){
 anchor.set(2.98,-L+.43,0).applyQuaternion(g.quaternion).add(g.position)
 lead.copy(reel.position);lead.y+=.63
 anchor.lerp(lead,clamp(elapsed/.68)**1.6)
 delta.subVectors(lead,anchor)
 line.position.copy(anchor).lerp(lead,.5);line.scale.y=delta.length()
 line.quaternion.setFromUnitVectors(up,delta.normalize())
 reel.rotation.z=elapsed*12+a*8
 }
 }
 return {update,reflect,dispose:()=>rt.dispose()}
}

