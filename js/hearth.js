'use strict'
// A hearth has one fixed origin. The light, coals, smoke and individual plumes
// share a slow envelope. Turbulence advects upward from different fuel pockets.
function hearths(scene,city,surface,brass,glow,inside){
 const lamps=[],plumes=[],smoke=[],clock={value:0},gust={value:0}
 const char=paint(0x221813),ash=relief('rock'),coal=new T.MeshStandardMaterial({color:0x351406,roughness:1})
 coal.onBeforeCompile=sh=>{
 sh.uniforms.tick=clock
 sh.vertexShader='varying vec3 q;\n'+sh.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nq=position+instanceMatrix[3].xyz*3.2;')
 sh.fragmentShader='varying vec3 q; uniform float tick;\n'+sh.fragmentShader.replace('#include <opaque_fragment>',`
 float seam=sin(q.y*4.+q.x+sin(q.z*4.))+cos(q.z*5.+q.y*3.)*.56;
 outgoingLight+=vec3(2.3,.29,.012)*(.55+.33*sin(tick*2.+q.z*4.))*(.08+.92*smoothstep(.23,.93,seam));
 #include <opaque_fragment>`)
 }
 function fire(x,z,high=0,style=high?'torch':'camp',absolute=null){
 const y=absolute??surface(x,z)+high,torch=style==='torch',camp=style==='camp',wick=style==='candle'
 const spire=style==='spire'
 const size=spire?13+4.2*sin(x):wick?.148:camp?1.62:torch?.89:style==='signal'?2.4:1.06
 if(torch){
 tube(city,metal,x,y-high/2,z,.074,high)
 for(let r of [.11,.25,high-.16])tube(city,brass,x,y-r,z,.105,.086)
 tube(city,brass,x,y-.037,z,.21,.143,'tusk').rotation.x=Math.PI
 for(let i=0;i<6;i++)rod(city,metal,[x+.105*cos(i*1.047),y-.14,z+.105*sin(i*1.047)],[x+.257*cos(i*1.047),y+.183,z+.257*sin(i*1.047)],.019)
 }
 if(camp){
 for(let j=0;j<13;j++){
 const a=j*tau/13,px=x+.72*cos(a),pz=z+.72*sin(a)
 piece(city,'rock',ash,px,surface(px,pz)+.037,pz,.16,.104+.064*sin(a*8),.21).rotation.y=-a
 if(j%2===0){
 rod(city,char,[x+cos(a)*.62,y+.04,z+sin(a)*.62],[x-.18*cos(a),y+.33+.09*sin(j),z-.18*sin(a)],.073)
 rod(city,coal,[x+.4*cos(a),y+.131,z+.4*sin(a)],[x-.09*cos(a),y+.27,z-.09*sin(a)],.076)
 }}
 }
 if(!wick)for(let j=0;j<(camp?44:9);j++){
 const a=j*2.4,r=(camp?.073:.041)*Math.sqrt(j)
 piece(city,'rock',coal,x+r*cos(a),y+(camp?.118:.016)+.03*sin(j*9),z+r*sin(a),.093,.061,.074).rotation.y=a
 }
 const g=group(scene,x,y,z),phase=lamps.length*17.223+3.4
 const sprite=new T.Sprite(glow);sprite.position.y=size*.23;sprite.scale.setScalar(size*(wick?3:1.95));g.add(sprite)
 const data=g.userData={size,phase,style,sprite,brightness:1}
 lamps.push(g)
 const count=spire?2:wick?1:camp?8:4
 for(let j=0;j<count;j++){
 const a=j*2.4+phase,offset=j?(spire?.024:camp?.23:.114)*size:0
 plumes.push([x+cos(a)*offset,y+(camp?.121:-.012),z+sin(a)*offset,size*(j?.46+.24*(.5+.5*cos(a*3)):1),phase+j*4.59,spire?4:wick?0:j?1:2,data])
 }
 if(!wick)smoke.push([x,y+size*.32,z,size*2.24,phase,3,data])
 return g
 }
 const noise=`
 uniform float tick,wind;
 varying vec2 uv0; varying vec4 params;
 float hash(vec2 q){vec3 a=fract(q.xyx*vec3(.1031,.103,.0973));a+=dot(a,a.yzx+33.33);return fract((a.x+a.y)*a.z);}
 float n(vec2 p){
 vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f);
 return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);}
 `
 function layer(list,vapor){
 if(!list.length)return
 const geo=new T.PlaneGeometry(1,1,1,9)
 const info=new T.InstancedBufferAttribute(new Float32Array(list.length*4),4).setUsage(T.DynamicDrawUsage)
 geo.setAttribute('flame',info)
 const material=new T.ShaderMaterial({transparent:true,depthWrite:false,side:T.DoubleSide,forceSinglePass:true,
 blending:vapor?T.NormalBlending:T.AdditiveBlending,uniforms:{tick:clock,wind:gust},
 vertexShader:noise+`
 attribute vec4 flame;
 void main(){
 uv0=uv;params=flame;
 vec3 p=instanceMatrix[3].xyz;
 vec3 right=vec3(viewMatrix[0][0],0.,viewMatrix[2][0]);
 float h=uv.y;
 float draft=(.83+.17*sin(flame.x+tick*.8))*wind;
 float bend=h*h*draft*(flame.y>2.5?1.45:.36)*step(.5,flame.y);
 p+=flame.z*(right*position.x*(flame.y==4.?.32:1.)+vec3(bend,h,.21*bend));
 gl_Position=projectionMatrix*viewMatrix*vec4(p,1.);
 }`,
 fragmentShader:noise+(vapor?`
 void main(){
 float h=uv0.y;
 vec2 q=vec2(uv0.x-.5,h);
 vec2 p=q*vec2(4.,5.)+vec2(params.x,-tick*.86);
 float f=.63*n(p)+.26*n(p*2.31)+.11*n(p*5.3);
 float d=abs(q.x+(f-.5)*.32);
 float a=(1.-smoothstep(.018,.12+h*.47,d))*smoothstep(.0,.2,h)*(1.-smoothstep(.27,.98,h));
 a*=smoothstep(.21,.82,f)*(1.-smoothstep(.37,.5,abs(q.x)));
 gl_FragColor=vec4(mix(vec3(.32,.153,.065),vec3(.084,.083,.096),smoothstep(.0,.26,h)),a*.29*params.w);
 }`:`
 void main(){
 if(params.w<=.001)discard;
 float h=uv0.y,x=uv0.x-.5,id=params.x;
 float t=tick*(1.67+.32*sin(id*3.));
 vec2 p=vec2(x*4.2+id,h*3.5-t);
 float roll=n(p*vec2(.63,1.16)+id)-.5;
 float eddy=n(p*1.92+roll*1.73+vec2(.26*t,-.34*t))-.5;
 float curl=n(p*4.81+eddy*.99+roll*2.)-.5;
 float fine=n(p*9.17+vec2(1.6*eddy,.43*t))-.5;
 float wander=(roll*.59+eddy*.29+curl*.087)*(.11+1.18*h);
 float fuel=1.+.13*(params.w-1.)+.12*(n(vec2(t*.81,id))-.5);
 float r=abs(x+wander);
 float heat=.84-h/fuel-r*(2.86+.63*h)+(roll*.25+eddy*.57+curl*.28+fine*.13)*(.56+1.08*h);
 if(params.y<.5){
 r=abs(x+.032*sin(3.1*t+id)*h);
 heat=.86-h-r*(4.1+h)+.046*roll;
 }
 float a=smoothstep(-.04,.14,heat)*smoothstep(.0,.092,h)*(1.-smoothstep(.78,.99,h))*(1.-smoothstep(.36,.497,abs(x)));
 vec3 col=mix(vec3(.75,.042,.002),vec3(2.5,.47,.017),smoothstep(-.03,.31,heat));
 col=mix(col,vec3(3.45,2.11,.48),smoothstep(.26,.76,heat));
 col=mix(vec3(.38,.15,.21),col,smoothstep(.0,.124,h));
 if(params.y==4.)col=mix(vec3(.003,.25,.46),vec3(.52,3.24,2.04),smoothstep(.05,.58,heat));
 gl_FragColor=vec4(col,a*(params.y==1.?.62:1.)*params.w);
 }`)})
 const mesh=new T.InstancedMesh(geo,material,list.length)
 list.forEach(([x,y,z,size,id,k],i)=>{mesh.setMatrixAt(i,new T.Matrix4().makeTranslation(x,y,z));info.setXYZW(i,id,k,size,1)})
 mesh.renderOrder=vapor?1:2;mesh.frustumCulled=false;scene.add(mesh)
 return ()=>{for(let i=0;i<list.length;i++)info.setW(i,list[i][6].brightness);info.needsUpdate=true}
 }
 function ignite(){
 if(!lamps.length)return
 const flames=layer(plumes,false),haze=layer(smoke,true)
 const sparks=firelight(scene,lamps.filter(a=>a.userData.size>.2&&a.userData.style!=='spire'))
 // Keep each light at its source. Swap only after the old light has faded.
 const pool=Array.from({length:3},()=>{const light=new T.PointLight(0xff862e,0,10);scene.add(light);return light})
 let last=Infinity
 return (t,dt,p,snow,signal)=>{
 clock.value=t;gust.value=(inside?.09:snow?1.56:.57)+.14*sin(t*1.13)+.09*sin(t*2.16)
 const nearest=[]
 for(const g of lamps){
 const m=g.userData,{phase:a,sprite,size,style}=m
 const lit=style==='signal'||style==='spire'?signal:1
 const flicker=.099*sin(t*5.75+a+sin(t*1.3))+.046*sin(t*12.7+2*a)+.034*cos(t*19.54+3*a)
 m.brightness=lit*(1+flicker)
 sprite.visible=lit>.001&&style!=='spire'
 sprite.scale.setScalar(size*(size<.2?3:1.95)*(.96+flicker*.54))
 m.d2=g.position.distanceToSquared(p)
 if(m.d2<113&&lit>.01&&style!=='spire')nearest.push(g)
 }
 nearest.sort((a,b)=>a.userData.d2-b.userData.d2)
 const chosen=nearest.slice(0,3)
 for(const l of pool){
 const src=l.userData.source
 if(t<last||!chosen.includes(src)&&l.intensity<.05){l.intensity=0;l.userData.source=null}
 }
 for(const l of pool){
 const source=l.userData.source??=chosen.find(g=>!pool.some(b=>b.userData.source===g))
 if(!source)continue
 const {size,brightness}=source.userData
 l.position.copy(source.position);l.position.y+=size*.405
 const val=chosen.includes(source)?(size<.2?5.5:15.4*size)*brightness:0
 l.intensity=t<last?val:T.MathUtils.damp(l.intensity,val,17,dt)
 }
 last=t;flames();haze?.();sparks(t, gust.value,signal)
 }
 }
 return {fire,lamps,ignite}
}
