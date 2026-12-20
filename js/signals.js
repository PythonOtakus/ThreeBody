'use strict'
// Green standards are raised in sequence by the front of the human computer.
function qinSignals(scene,city,brass,fire,surface){
 const flags=new T.InstancedMesh(forms.block,new T.MeshStandardMaterial({color:0x258852,emissive:0x166429}),38)
 const dummy=new T.Object3D()
 flags.frustumCulled=false;scene.add(flags)
 for(let j=0;j<38;j++){
 const x=(j-18.5)*1.24
 tube(city,metal,x,1.96,-29.3,.031,4.67)
 dummy.position.set(x+.43,3.67,-29.3)
 dummy.scale.set(1.04,.76,.035)
 dummy.rotation.y=.12*sin(j);dummy.updateMatrix();flags.setMatrixAt(j,dummy.matrix)
 }
 for(let side of [-1,1])for(let offset of [0,1]){
 const x=side*(5.63+offset*13.72),z=-33.05,y=surface(x,z)
 const ding=group(city,x,y,z)
 block(ding,brass,0,1.33,0,2.41,2.86,2.42)
 for(let y of [0,2.83,3.27])block(ding,gold,0,y,0,2.61,.14,2.61)
 for(let side of [-1,1])piece(ding,new T.TorusGeometry(.29,.055,8,20),brass,side*1.18,3.35,0,1,1.52,1).rotation.y=Math.PI/2
 fire(x,z,0,'signal',y+3.3)
 }
 return ()=>{flags.count=s>3?38:doing==='compute'?Math.floor(38*clamp(time/3.86)):0}
}
function fleetLights(scene){
 const geo=new T.BufferGeometry(),coords=[]
 // Preserve the outline of the 32 by 32 square and allow 24 gaps inside.
 for(let j=0;j<32;j++)for(let i=0;i<32;i++){
 if(i>0&&i<31&&j>0&&j<31&&j%5===0&&[5,12,19,26].includes(i))continue
 coords.push((i-15.5)/31,(j-15.5)/31,0)
 }
 geo.setAttribute('position',new T.Float32BufferAttribute(coords,3))
 const u={clock:{value:0},progress:{value:0},screen:{value:1},aspect:{value:1}}
 const mat=new T.ShaderMaterial({uniforms:u,blending:T.AdditiveBlending,transparent:true,depthWrite:false,
 vertexShader:`uniform float clock,progress,screen,aspect;varying float light,power;
 void main(){
 float p=progress;
 float travel=smoothstep(.19,.99,p);
 power=smoothstep(.018,.31,p)*(1.-smoothstep(.35,.87,p));
 float span=.348*min(1.,aspect*1.54)*(1.-smoothstep(.42,.946,p));
 vec2 q=position.xy*span;
 vec3 path=vec3(-.193+.032*sin(clock*.071)+travel*.824,.379+.261*sin(travel*3.14159)-travel*.16,-1.);
 vec3 right=normalize(cross(path,vec3(0.,1.,0.)));
 vec3 up=normalize(cross(right,path));
 vec3 star=normalize(path+right*q.x+up*q.y)*341.;
 gl_Position=projectionMatrix*vec4(mat3(viewMatrix)*star,1.);
 float size=clamp(screen*.0105,4.,18.);
 gl_PointSize=(size+power*size*.59)*(1.-.79*smoothstep(.61,.96,p));
 light=(1.21-position.x*.96+power*.99)*(1.-smoothstep(.86,.996,p));
 light/=1.+smoothstep(.76,.94,p)*26.;
 }`,
 fragmentShader:`varying float light,power;
 void main(){
 vec2 q=gl_PointCoord-.5;
 float r=length(q);
 float a=exp(-r*r*106.)+.15*exp(-r*r*24.);
 gl_FragColor=vec4(mix(vec3(.74,.87,1.2),vec3(.41,.89,1.69),power)*a*light*2.,1.);
 }`})
 const stars=new T.Points(geo,mat);stars.frustumCulled=false;stars.renderOrder=1
 stars.name='Expedition';scene.add(stars)
 return t=>{
 u.clock.value=t;u.progress.value=doing==='depart'?clamp(time/8.18):0
 u.screen.value=renderer.domElement.height;u.aspect.value=w/h
 return u.progress.value
 }
}
// Render these events through the same scene as walking and photography.
function watchEvent(kind,t,p){
 const departure=kind==='depart',f=clamp(time/(departure?8.18:4))
 if(departure){
 const a=T.MathUtils.smoothstep(f,.19,.99)
 camera.position.copy(p);camera.position.y+=2.38
 const look=camera.position.clone().add(new V(-.178+.804*a,.31+.236*sin(a*Math.PI)-.128*a,-1))
 camera.lookAt(look)
 }else{
 camera.position.set(3.6-7.2*f,10.2+12.6*f,-40.2-5*f)
 camera.lookAt(0,1.24,-23+8*f)
 }
 const entry=camera.userData.entry
 if(entry){
 const blend=T.MathUtils.smoothstep(time,0,departure?1.18:1.01)*(departure?1:1-T.MathUtils.smoothstep(time,3.1,4))
 camera.position.lerp(entry.eye,1-blend)
 camera.position.y+=sin(Math.PI*blend)*(departure?.32:5.1)
 camera.quaternion.slerp(entry.rotation,1-blend)
 }
 camera.userData.focus=26;camera.updateMatrixWorld()
 realm.update(worldTime,t,hero.node,camera,daylight,weather)
 composite(realm.scene,camera,worldTime,daylight,weather,false)
}
