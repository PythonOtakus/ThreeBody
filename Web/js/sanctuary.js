'use strict'
// The bronze cauldron and the cut marks belong to the first audience only.
function divination(scene,city,brass,stone,fire){
 const diagram=group(scene,0,.081,-6.6)
 const cutMark=new T.MeshStandardMaterial({color:0xf4c784,metalness:.28,roughness:.52,emissive:0x5d310c})
 const disc=new T.ShaderMaterial({vertexShader:`
 varying vec2 st;void main(){st=uv*2.-1.;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
 fragmentShader:`varying vec2 st;
 void main(){
 vec2 a=st-vec2(0.,.5),b=st+vec2(0.,.5);
 float ink=step(st.x,0.);
 ink=mix(ink,1.,1.-smoothstep(.495,.505,length(a)));
 ink=mix(ink,0.,1.-smoothstep(.495,.505,length(b)));
 ink=mix(ink,0.,1.-smoothstep(.091,.1,length(a)));
 ink=mix(ink,1.,1.-smoothstep(.091,.1,length(b)));
 float nick=sin(st.y*184.+cos(st.x*37.))*sin(st.x*254.);
 gl_FragColor=vec4(mix(vec3(.038,.018,.012),vec3(.89,.48,.19),ink)*(.85+.14*nick),.84);
 }`,transparent:true,depthWrite:false})
 piece(diagram,new T.CircleGeometry(1.235,100),disc,0,.002,0,1,1,1).rotation.x=-Math.PI/2
 for(const r of [1.27,1.44,2.24,2.285]){
 piece(diagram,new T.TorusGeometry(r,.014,6,100),cutMark,0,0,0,1,1,1).rotation.x=Math.PI/2
 }
 for(let i=0;i<64;i++){
 const angle=i*tau/64
 const rune=group(diagram);rune.rotation.y=angle
 for(let j=0;j<6;j++){
 const z=1.54+j*.119
 if(i&(1<<j))block(rune,cutMark,0,0,z,.122,.011,.047)
 else for(let s of [-1,1])block(rune,cutMark,s*.041,0,z,.04,.011,.047)
 }}
 batch(diagram)
 const pot=group(city,-3,0,-9)
 for(let i=0;i<3;i++){
 const a=i*tau/3
 rod(pot,brass,[.63*cos(a),.89,.63*sin(a)],[.866*cos(a),0,.866*sin(a)],.106)
 }
 const profile=[[.01,.66],[.47,.66],[.86,.78],[1,1.17],[.98,1.36],[1.08,1.42],[1.08,1.51],[.99,1.51],[.93,1.41],[.88,.96]]
 piece(pot,new T.LatheGeometry(profile.map(v=>new T.Vector2(...v)),64),brass,0,0,0,1,1,1)
 for(let side of [-1,1])piece(pot,new T.TorusGeometry(.19,.044,9,28),brass,side,1.55,0,1,1.47,1).rotation.y=Math.PI/2
 const soup=new T.MeshStandardMaterial({color:0x442019,roughness:.23,metalness:.19})
 tube(pot,soup,0,1.292,0,.962,.05)
 const bubbles=new T.InstancedMesh(forms.sphere,soup,38),stamp=new T.Object3D();scene.add(bubbles)
 fire(-3,-9,0,'bowl',.078)
 // Four stone slabs leave a square aperture in the roof.
 for(const side of [-1,1]){
 block(city,stone,side*6.94,12,-7,11.13,1,56)
 block(city,stone,0,12,-7+side*14.69,2.76,1,26.62)
 }
 const cover=block(scene,stone,0,12.56,-7,2.95,.42,2.96)
 const lidGlow=new T.PointLight(0x9ecaff,0,15);lidGlow.position.set(0,10.6,-7);scene.add(lidGlow)
 return (t,dt)=>{
 const stage=s===7?1:0
 cover.position.x=T.MathUtils.damp(cover.position.x,stage*3.35,1.35,dt)
 lidGlow.intensity=cover.position.x*24
 diagram.visible=!!stage
 for(let i=0;i<bubbles.count;i++){
 const life=(t*(.8+.39*sin(i))+i*.618)%1,r=.74*sqrt((i+.5)/bubbles.count)
 stamp.position.set(-3+cos(i*17)*r,1.288+.031*life,-9+sin(i*17)*r)
 stamp.scale.setScalar(.008+.066*sin(life*Math.PI));stamp.updateMatrix();bubbles.setMatrixAt(i,stamp.matrix)
 }
 bubbles.instanceMatrix.needsUpdate=true
 }
}
function basilica(scene,city,stone,fire){
 const silver=new T.MeshStandardMaterial({color:0xc4c6cf,metalness:.68,roughness:.26})
 const marble=new T.MeshStandardMaterial({color:0xd8d2c4,roughness:.29,metalness:.088})
 marble.onBeforeCompile=sh=>{
 sh.vertexShader='varying vec3 stoneP;\n'+sh.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nstoneP=position;')
 sh.fragmentShader='varying vec3 stoneP;\n'+sh.fragmentShader.replace('#include <map_fragment>',`
 vec2 p=stoneP.xz*vec2(3.4,10.);
 float f=sin(2.1*p.x+p.y+sin(4.*p.x+2.*p.y)+.23*sin(22.*p.x-6.*p.y)+.075*sin(77.*p.y));
 diffuseColor.rgb*=.89-.27*pow(abs(f),12.)-.16*pow(abs(f),82.);`)
 }
 block(city,marble,0,1.04,-7,3.4,.17,10)
 block(city,marble,0,.94,-7,3.23,.12,9.87)
 for(let z of [-3.6,-7,-10.4]){
 block(city,stone,0,.45,z,1.7,.88,.54)
 for(let side of [-1,1])block(city,marble,0,side*.375+.472,z,2.38,.13,.72)
 }
 for(let z of [-4.35,-9.65]){
 for(let [h,r,len] of [[.04,.204,.08],[.12,.123,.094],[.31,.042,.41],[.46,.082,.13],[.54,.165,.045]])tube(city,silver,0,1.13+h,z,r,len)
 tube(city,0xe8d6a8,0,1.846,z,.053,.336)
 tube(city,0x332016,0,2.024,z,.008,.045)
 fire(0,z,0,'candle',2.024)
 const candle=new T.PointLight(0xffad55,4.4,7)
 candle.position.set(0,2.1,z);scene.add(candle)
 }
 for(let z of [-5.8,-8.9]){
 block(city,0xc9a46f,.76,1.134,z,.63,.015,.4).rotation.y=z
 for(let a of [-1,1])rod(city,0xbc8e5b,[-1,1.18,z+a*.28],[-.57,1.18,z+a*.28],.059)
 }
 for(let side of [-1,1]){
 for(let j=0;j<7;j++){
 const z=12-5.6*j
 for(let k=0;k<4;k++){
 const v=k*.095
 const a=new T.CatmullRomCurve3([[6.2,6.62],[5.77,8.3],[4.58,9.78],[2.38,10.91],[0,11.51]].map(([x,y])=>new V(side*x,y-v,z+v)))
 piece(city,new T.TubeGeometry(a,16,.121,7,false),stone,0,0,0,1,1,1)
 }}
 for(let z of [6.4,12]){
 const figure=group(city,side*4.86,0,z)
 block(figure,stone,0,.59,0,1.1,1.13,1.16)
 tube(figure,0x302e2b,0,2,0,.47,1.8,'tusk')
 ball(figure,0x38342f,-side*.07,3.133,0,.242,.315,.227)
 rod(figure,0x302e2b,[0,2.71,0],[-side*.67,2.59,.03],.151)
 rod(figure,0x302e2b,[-side*.67,2.59,.03],[-side*.99,3.29,.06],.121)
 rod(figure,metal,[-side*.99,3.1,.06],[-side*1.14,3.69,.06],.066)
 fire(side*3.72,z+.06,0,'bowl',3.68)
 }
 }
}
function spires(city,stone){
 const lit=new T.MeshStandardMaterial({color:0xc78847,emissive:0xfe8136,emissiveIntensity:1.65})
 const arch=group(city,0,0,-35.06)
 for(let i=0;i<4;i++){
 const scale=1+i*.108
 for(let sign of [-1,1]){
 const pts=[[1.76,.2],[1.76,3.65],[1.41,4.66],[.81,5.52],[0,6.13]].map(([x,y])=>new V(sign*scale*x,scale*y,i*.119))
 piece(arch,new T.TubeGeometry(new T.CatmullRomCurve3(pts),24,.095,7,false),stone,0,0,0,1,1,1)
 }}
 const rose=group(city,0,11.24,-40.25)
 for(let r of [1.06,2.92,3.16])piece(rose,new T.TorusGeometry(r,.142,7,64),stone,0,0,0,1,1,1)
 for(let i=0;i<16;i++){
 const a=i*tau/16
 rod(rose,lit,[cos(a)*.52,sin(a)*.52,0],[cos(a)*2.95,sin(a)*2.95,0],.058)
 piece(rose,new T.TorusGeometry(.35,.07,6,24),lit,cos(a)*1.94,sin(a)*1.94,0,1.96,1,1).rotation.z=a
 }
 for(let side of [-1,1])for(let j=0;j<5;j++){
 const x=side*(5.78+j*5.36),h=21-j*3
 const tower=group(city,x,0,-40.1)
 block(tower,stone,0,h*.5,0,3.6,h,4.7)
 for(let k of [-1,0,1]){
 block(tower,lit,.56*k,h-3.85,2.411,.207,4.58,.083)
 tube(tower,stone,k*1.75,h+1.5,1.79,.42,6,'cone')
 }
 for(let sign of [-1,1])block(tower,stone,sign*1.51,h*.475,2.69,.52,h*.95,.981)
 tube(tower,0x292427,0,h+4.3,0,2.36,9,'cone')
 }}
