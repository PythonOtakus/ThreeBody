'use strict'
function terrainY(x,z){
 const far=clamp((Math.abs(x)-6)/15)
 const terrace=1-.87*clamp((Math.abs(x)-5)/5)*clamp((26-z)/6)*clamp((z+35)/5)
 let shelf=clamp((z+35)/8)
 const bank=.67*sin(x*1.45+z*.71)+.42*sin(z*1.6-x*.91)+.66*cos(x*.78+z*.66)
 const lake=clamp((13.28+bank-Math.hypot(x+20,(z+20)*1.24))*.185)
 return (.28*sin(x*.42+z*.14)+.17*cos(z*.54)+.09*cos(x*1.57+z*.4)+.041*sin(z*2.25-x*.75)+far*(.61*sin(z*.28+x*.11)+.9*cos(x*.36)+.22*sin(z+x)))*shelf*terrace*(1-lake)-lake*1.46
}
function landscape(level,inside){
 const scene=new T.Scene(),stone=group(scene),city=group(scene),wall=0x47403b
 const objects=[],swings=[],banners=[]
 let seed=15391
 const random=()=>{seed=seed*16807%2147483647;return seed/2147483647}
 let monument,orrery,audience,stores
 const surface=inside||level===4?()=>0:terrainY
 const skyM=skydome(level)
 const dome=new T.Mesh(new T.SphereGeometry(460,40,24),skyM)
 scene.add(dome)
 const sun=new T.DirectionalLight(0xffb970,3),hemi=new T.HemisphereLight(0xffe7d1,0xa38a86,1.4)
 scene.add(sun,sun.target,hemi);sun.castShadow=!inside
 sun.shadow.mapSize.set(quality?2048:1024,quality?2048:1024);Object.assign(sun.shadow.camera,{left:-21,right:21,top:21,bottom:-21,near:.1,far:155})
 sun.shadow.normalBias=.016;sun.shadow.bias=-.00012
 scene.fog=new T.FogExp2(0xbb8265,.011)
 const climate={value:new V()}
 let envKey=''
 const surfaceMat=level===4?paving():inside?relief('wall',climate):relief('land',climate)
 const cuts=inside||level===4?2:332
 const geo=new T.PlaneGeometry(200,200,cuts,cuts);geo.rotateX(-Math.PI/2)
 const pos=geo.attributes.position,colors=[]
 for(let i=0;i<pos.count;i++){
 let x=pos.getX(i),z=pos.getZ(i),y=surface(x,z)
 pos.setY(i,y)
 const road=Math.exp(-.117*(x-1.45*sin(z*.166))**2),shade=.45+.27*random()+road*.46+.11*cos(.8*x+z*.52)
 colors.push(shade,shade*.93,shade*.88)}
 geo.setAttribute('color',new T.Float32BufferAttribute(colors,3));geo.computeVertexNormals()
 const earth=new T.Mesh(geo,surfaceMat);earth.receiveShadow=true;scene.add(earth)
 const masonry=relief('wall',climate),brass=bronzeTrim()
 function pillar(x,z,H,width=1.05,mat=masonry){
 const y=surface(x,z)
 if(level!==4)carvings(city,x,z,H,width,y,masonry,brass)
 block(city,mat,x,y+H/2-.35,z,width,H+.9,width)
 for(let i of [0,.08,.86,.97])block(city,i===.08||i===.86?gold:mat,x,y+i*H,z,width*1.23,.24,width*1.23)
 objects.push([x,z,width*.65])
 }
 function pendulum(x,z,H){
 for(const sign of [-1,1])pillar(x+sign*H*.28,z,H,H*.079)
 block(city,masonry,x,H,z,H*.72,H*.08,H*.094)
 const g=group(scene,x,H,z)
 suspension(city,g,x,z,H,masonry,brass)
 const side=Math.sign(x),sx=x-side*H*.28
 banners.push([sx,H-.61,z+1,1.34,4.38])
 swings.push(g)
 }
 const glowCanvas=document.createElement('canvas');glowCanvas.width=glowCanvas.height=128
 const gg=glowCanvas.getContext('2d'),gr=gg.createRadialGradient(64,64,0,64,64,64)
 gr.addColorStop(0,'#fffdf2');gr.addColorStop(.085,'#ff9e3896');gr.addColorStop(.26,'#ff67291c');gr.addColorStop(.46,'#fa451101');gr.addColorStop(1,'#fa5a1400')
 gg.fillStyle=gr;gg.fillRect(0,0,128,128)
 const glowMat=new T.SpriteMaterial({map:new T.CanvasTexture(glowCanvas),blending:T.AdditiveBlending,transparent:true,depthWrite:false})
 const {fire,lamps,ignite}=hearths(scene,city,surface,brass,glowMat,inside)
 if(!inside){
 if(level!==4){
 const crag=new T.IcosahedronGeometry(1,1),grain=new T.IcosahedronGeometry(1,0)
 const rockMat=relief('rock',climate)
 for(let i=0;i<7100;i++){
 let x=random()*158-79,z=random()*162-77
 const r=.025+random()**5*(Math.abs(x)<5?.082:Math.abs(x)>21?.74:.39)
 let a=piece(stone,r<.117?grain:crag,rockMat,x,surface(x,z)-.25*r,z,r*1.64,r*(.21+random()*.44),r*.97)
 a.rotation.set(random()*.4,random()*6,random()*.4);a.castShadow=r>=.117
 }
 const cliff=relief('cliff',climate)
 outskirts(scene,stone,cliff,surface,random,level)
 if(level<4)escarpments(scene,surface,random,cliff)
 if(level===0||level===1)winterTrees(scene,surface,random,objects)
 }
 if(level<4){
 for(let i=0;i<(level===1?13:41);i++){
 let side=68-i*1.31
 block(city,masonry,0,i*.92+.25,-70,side,1,side)
 if(i%4===0)block(city,masonry,0,i*.92+.8,-70,side+.36,.18,side+.36)
 }
 for(let x of [-2.1,2.1]){pillar(x,-35.8,5.3,.88);fire(x,-34.8,1.63)}
 block(city,masonry,0,5.5,-35.7,5.9,.89,2.4)
 block(city,0x090709,0,2.5,-35.72,3.5,5,.28)
 if(level===0||level===3)citadel(city,masonry,brass,glowMat)
 if(level===2){
 spires(city,masonry)
 for(let j=0;j<18;j++){
 const x=(j%2?1:-1)*(10.5+12*(1+sin(j*1.19))),z=6+j*3.45
 const base=surface(x,z)
 block(city,masonry,x,base+1.99,z,3.2,4.28,3.2)
 tube(city,wall,x,base+6.1,z,2.23,4.42,'cone')
 fire(x,z,0,'spire',base+6.84);objects.push([x,z,1.88])
 }
 for(let i=-4;i<=4;i++){
 const H=20-Math.abs(i)*3.5
 pillar(i*6,-52,H+13,3.4)
 tube(city,wall,i*6,H+18,-52,3,12,'cone')
 }}
 if(level===0)stores=warehouse(scene,city,masonry,brass,fire,objects)
 if(level===0)for(let j=0;j<5;j++)for(let n of [-1,1])pendulum(n<0&&j<3?-39:n*(13+j*1.96),-27+j*10,20.8)
 if(level===0||level===3){
 for(let side of [-1,1])for(let j=0;j<5;j++){
 const x=side*(6.25+1.38*j),z=-31+j*11
 const h=5.1+.42*Math.cos(z)
 tube(city,0x361e13,x,h*.5-.18,z,.061,h+.94)
 tube(city,gold,x,h+.53,z,.12,.64,'cone')
 banners.push([x,h,z+.067,1.18,3.07])
 }
 }
 for(let j=0;j<9;j++)for(let n of [-1,1])fire(n*4.5,-31+j*7,1.36)
 fire(-2,19);fire(2,-10)
 if(level===1){
 for(let i=0;i<44;i++)block(city,masonry,0,i*.255,-7-i*.516,5.3,.32,.587)
 block(city,masonry,0,10.6,-35,22,1,12)
 orrery=observatory(scene,city,masonry,brass,objects)
 for(let j=0;j<3;j++)block(city,masonry,0,10.2-j*.63,-35,23+j*1.5,.76,14+j*2)
 }
 }else if(level===4){
 const glass=cityGlass()
 monument=memorial(scene,city,objects,swings,glass,dome,earth)
 for(let i=0;i<72;i++){
 let sign=i%2===0?-1:1,x=sign*(29+random()*50),z=-72+random()*94,H=8+random()*49
 block(city,glass,x,H*.5,z,7,H,8)
 for(let j=1;j<H;j+=6)block(city,0x3d4853,x,j,z,7.12,.16,8.12)
 objects.push([x,z,5])}
 }
 }else{
 if(level===0){
 throneRoom(scene,city,level,brass,masonry,fire)
 for(let side of [-1,1])for(let j=0;j<6;j++)banners.push([side*6.2,9.25,12.99-5.6*j,1.7,5.6])
 audience=divination(scene,city,brass,masonry,fire)
 }else basilica(scene,city,masonry,fire)
 const daisLight=new T.PointLight(0xffbd72,level===2?11:73,22)
 daisLight.position.set(0,5,-16);scene.add(daisLight)
 const blue=new T.PointLight(0x9abcff,level===2?16:62,21)
 blue.position.set(0,6,-2);scene.add(blue)
 block(city,masonry,0,0,-18,50,.05,68)
 for(let n of [-1,1]){
 block(city,masonry,11*n,6,0,1,15,66)
 for(let i=0;i<7;i++){pillar(6.2*n,12-i*5.6,12,1.6);if(level===0&&i%2===0)fire(5*n,12-i*5.6,1.8)}
 }
 if(level===2)block(city,masonry,0,12,-7,25,1,56)
 block(city,masonry,0,5,-23,25,14,1)
 for(let j=0;j<4;j++)block(city,masonry,0,j*.23,-18,11-j,.3,6-j)
 carvedSeat(city,masonry,brass,level===2)

 }
 const launch=level===5?fleetLights(scene):null
 const flags=level===3?qinSignals(scene,city,brass,fire,surface):null
 const formation=!inside&&(level===3||level===5)?ranks(scene,level,surface):null
 const workers=level===0&&!inside?ropeTeams(scene,swings,surface):null
 const mist=inside||level===4?null:spindrift(scene,random),embers=ignite()
 const tracks=inside||level===4?null:trail(scene,surface)
 const wave=standards(scene,banners)
 const lake=new T.Mesh(new T.CircleGeometry(15.12,100),reflections(skyM.uniforms.clock,skyM.uniforms.sun))
 lake.rotation.x=-Math.PI/2;lake.position.set(-20,-.5,-20);lake.scale.y=.78
 const revival=level===0&&!inside?rehydration(scene):null
 const water=thaw(lake)
 lake.material.uniforms.rings={value:revival?.ripple??Array.from({length:6},()=>new T.Vector4())}
 lake.material.uniforms.steps={value:tracks?.splashes??Array.from({length:4},()=>new T.Vector4())}
 if(!inside&&level<2)scene.add(lake)
 batch(stone);batch(city)
 const detail=gravelRange(scene)
 const reflection=!inside&&(level<2||level===4)?reflectingPlane(scene,level===4?earth:lake,dome,level!==4):null
 // Adjust shadow resolution without reloading the chapter or touching its state.
 function graphics(){
 const n=quality?2048:1024
 if(sun.shadow.mapSize.x!==n){
 sun.shadow.dispose()
 sun.shadow.map=sun.shadow.mapPass=null
 sun.shadow.mapSize.set(n,n)
 }
 }
 const flecks=new T.BufferGeometry()
 const points=new Float32Array(850*3);for(let i=0;i<points.length;i++)points[i]=(random()-.5)*34
 flecks.setAttribute('position',new T.BufferAttribute(points,3))
 const motes=new T.Points(flecks,new T.PointsMaterial({color:0xffdb9b,size:.029,transparent:true,opacity:.68,depthWrite:false}))
 motes.material.onBeforeCompile=shader=>{
 shader.fragmentShader=shader.fragmentShader.replace('#include <opaque_fragment>',`
 diffuseColor.a*=1.-smoothstep(.12,.48,length(gl_PointCoord-.5));
 #include <opaque_fragment>
 `)
 }
 scene.add(motes)
 const eye=new T.PointLight(0xffdab6,3,6);scene.add(eye)
 function update(t,dt,hero,cam,day,weather){
 const p=hero.position
 const heat=weather==='triple'?clamp(.16+t*.24):0
 climate.value.set(weather==='snow'?clamp(.31+t*.051):0,heat,t);WEATHER.snow.value=climate.value.x
 const wetAim=!inside&&weather!=='snow'?clamp(1.45-Math.hypot(p.x+20,(p.z+20)*1.24)/10.2,0,1):0
 WEATHER.wet.value+=(wetAim-WEATHER.wet.value)*clamp(dt*.5)
 const progress=launch?.(t)??0
 const flash=T.MathUtils.smoothstep(progress,.02,.31)*(1-T.MathUtils.smoothstep(progress,.35,.87))
 flags?.()
 formation?.(t,p,cam);wave(t);orrery?.(t);audience?.(t,dt);stores?.(t,dt);revival?.update(t);water(p,dt)

 dome.position.copy(cam.position)
 const u=skyM.uniforms
 u.inferno.value=weather==='inferno'?clamp(1-(waitUntil-t)/4):0
 u.clock.value=t;u.sun.value.set(-.281,day,-1).normalize();u.count.value=weather==='triple'?3:1
 const k=clamp((day+.11)*4)
 tracks?.update(t,k)
 mist?.(t,k,weather==='snow');embers?.(t,dt,p,weather==='snow',level===3?(s>3?1:doing==='compute'?clamp(time*2.2):0):heat)
 const initialSky=weather==='dawn'?1:0
 u.twilight.value=t<.08?initialSky:T.MathUtils.damp(u.twilight.value,initialSky,2.8,dt)
 u.azure.value=weather==='blue'?clamp(Math.min((39-p.z)/4,(p.z-24)/4)):0
 sun.position.copy(p).add(new V(-17,14+4*k,-53));sun.target.position.copy(p)
 sun.intensity=inside?0:4.85*k+.92
 sun.color.set(0xb3d3ff).lerp(new T.Color(0xffaf52),k)
 hemi.intensity=inside?(level===2?.46:.82):.81+k*.16
 hemi.color.set(inside?0xffd3b4:0xaac4ff).lerp(new T.Color(0xffeee1),inside?0:k)
 scene.fog.color.set(inside?0x201516:0x263b5d).lerp(new T.Color(weather==='triple'?0xff5b21:0x613219),inside?0:k)
 scene.fog.density=inside?.037:weather==='snow'?.016:.0029
 if(weather==='snow'){
 surfaceMat.color.setRGB(1.21,1.42,1.72)
 scene.fog.color.set(0x8ca0b7)
 }else if(level===4){hemi.intensity=1.23;sun.intensity=2.6;scene.fog.density=.0059;u.twilight.value=.63;u.sun.value.y=.046}
 else surfaceMat.color.set(inside?0xe3d2b8:0xb5aca8)
 eye.position.copy(cam.position).add(new V(-1.35,.95,.36));eye.intensity=inside?(level===2?3.2:7.1):6
 if(weather==='dawn'||weather==='blue'){
 const blue=weather==='blue'
 sun.color.set(blue?0xa5caff:0xffc17e)
 sun.intensity=blue?1.95:3.7
 hemi.color.set(0xb4cefa);hemi.intensity=1.16
 if(blue)sun.position.x=p.x+26
 }
 if(level===5){
 u.twilight.value=.44;u.fleetGlow.value=flash
 hemi.intensity+=1.84*flash;sun.intensity+=7.6*flash
 sun.color.set(0xb3d9ff);scene.fog.color.lerp(new T.Color(0x8fb8f6),flash*.68)
 }
 if(heat){
 sun.position.copy(p).add(new V(-24,22,54))
 sun.intensity=4.2+heat*3;sun.color.set(0xff8d4f)
 scene.fog.density=.003+heat*.003
 }
 if(u.inferno.value>0){
 const burn=u.inferno.value
 sun.position.copy(p).add(new V(-3,12,58))
 sun.color.set(0xffe6b0);sun.intensity=5+burn*18
 hemi.color.set(0xffca84);hemi.intensity=1.2+4*burn
 scene.fog.color.set(0xffba74);scene.fog.density=.003+burn*.007
 }
 if(glassCam>.07)eye.intensity+=glassCam*8
 // Coarse state key: the environment probe is rebaked only when the sky meaningfully changes.
 envKey=[level,weather,Math.round(day*16),Math.round(u.twilight.value*5),Math.round(u.azure.value*5),Math.round(u.inferno.value*6),Math.round(u.fleetGlow.value*6),u.count.value].join(',')
 if(monument)monument.update(t,weather,dt)
 else for(const g of swings){
 g.userData.phase=t*.784
 g.rotation.z=sin(g.userData.phase)*.197
 }
 soundscape(t,p,inside,lamps,swings)
 workers?.()
 motes.position.copy(p)
 const snow=weather==='snow'
 motes.material.color.set(snow?0xffffff:0xffd79c);motes.material.size=snow?.118:.029
 for(let i=1;i<points.length;i+=3){
 points[i]-=dt*(snow?2.37+.77*sin(i):.27)
 if(snow){
 points[i-1]+=dt*(2.4+1.6*sin(t*2.43+i*.053))
 if(points[i-1]>16)points[i-1]-=32
 }
 if(points[i]<-15)points[i]+=32
 }
 flecks.attributes.position.needsUpdate=true
 }
 return {scene,reflection,detail,graphics,monument,formation,tracks,dome,surface,objects,update,lamps,city,swings,environment:{sky:skyM,get key(){return envKey}}}
}
const leatherBrown=0x62331e


