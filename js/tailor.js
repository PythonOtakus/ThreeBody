'use strict'
// Strands follow a continuous swept surface. Only the silhouette needs separate fibres.
function filament(old=false){
 const mat=new T.MeshStandardMaterial({color:old?0x70635a:0x201a19,roughness:.65,side:T.DoubleSide})
 mat.onBeforeCompile=shader=>{
 shader.vertexShader='varying vec2 hairUV;\n'+shader.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\n hairUV=uv;')
 shader.fragmentShader='varying vec2 hairUV;\n'+shader.fragmentShader.replace('#include <map_fragment>',`
 float h=hairUV.x+.002*sin(37.*hairUV.x+hairUV.y*4.)+.0012*sin(83.*hairUV.x-hairUV.y*7.);
 float locks=sin(247.*h)+.58*sin(391.*h+2.);
 float fine=sin(1529.*h+.52*sin(682.*h))*.19+.16*cos(h*2401.);
 float fibers=1.+.22*locks+fine*(1.-smoothstep(.001,.006,fwidth(h)));
 diffuseColor.rgb*=fibers*fibers;
 `).replace('#include <opaque_fragment>',`
 float band=pow(max(0.,1.-abs(dot(normal,normalize(vViewPosition))-.69)),12.);
 float sheen=pow(max(0.,1.-abs(dot(normal,normalize(vViewPosition)))),4.);
 outgoingLight+=vec3(.072,.051,.038)*(.49*band+.62*sheen)*fibers;
 #include <opaque_fragment>
 `)
 }
 return mat
}
function groom(head,style){
 const old=style===1,hair=filament(old)
 // Match the hairline to a receding temple, with a tapered nape.
 function root(a){
 const f=cos(a),k=Math.abs(sin(a))
 return new V(-.082*sin(a),.072-.029*k*k-.007*Math.exp(-((a-.41)**2)/.021)-.128*clamp((.6-f)/1.6)+.0016*sin(a*13)+.001*cos(5*a)+.00078*cos(42*a),
 f>0?-.096*Math.pow(f,.72):-.097*f)
 }
 function sweep(a,t){
 const r=root(a),b=a-.31*t-.17*sin(2.6*a)*t,back=clamp(-cos(a))
 const mid=new V(-.097*sin(b),.111-back*.103,-.102*cos(b)+.011)
 const top=new V(-.056*sin(b),.149,.022-.07*cos(b))
 const end=new V(-.03*sin(b),.136,.039-.032*cos(b))
 const k=1-t
 return r.multiplyScalar(k*k*k).addScaledVector(mid,3*k*k*t).addScaledVector(top,3*k*t*t).addScaledVector(end,t*t*t)
 }
 tailored(head,hair,144,35,(u,v)=>sweep((u-.5)*tau,1-v).toArray())
 // Loose hairs and wisps follow the temples rather than falling over the face.
 const loose=old?[0x827467,0x554f4b,0x959085,0x554939]:[0x191615,0x241d18,0x382721,0x110e0c]
 fineHair(head,850,loose,i=>{
 const a=i*2.39996,k=Math.random()*.28,v=Math.random()*.25+.28
 const p=sweep(a,k-.024),q=sweep(a,k+v)
 return [p,q,new V(-.019*sin(a),.013,-.022*cos(a)),.00017+Math.random()*.00028]
 })
 for(const s of [-1,1]){
 tailored(head,hair,20,20,(u,v)=>{
 const k=u-.5,h=v*(.077+.005*cos(8*u))
 return [s*(.077+.004*sin(v*3)+.002*sin(3*u)),.056-h,-.03+k*(.059-.041*v)-.018*v]})
 fineHair(head,58,loose,i=>{
 const k=Math.random(),l=Math.random()
 return [new V(s*.075,.061,-.042-.015*k),new V(s*(.077+.011*l),-.026-.061*l,-.017-.026*k),new V(s*.023,.004,-.013),.00033]})
 }
 fineHair(head,480,loose,i=>{
 const a=i*2.39996,k=Math.random()
 const p=root(a)
 p.y-=.006*k+.002*cos(17*a)
 return [p,sweep(a,.42),new V(-.035*sin(a),.019,-.035*cos(a)),.00023]
 })
 for(let s of [-1,1]){
 for(let i=0;i<3;i++){
 const offset=i*.003
 tailored(head,hair,10,21,(u,v)=>{
 const a=u*tau,r=(.0011+i*.00053)*(1-v**1.5)
 return [s*(.056+.025*v+offset+.008*sin(v*3.14)+r*sin(a)),.094-(.16+.008*i+.011*s)*v,-.044-.017*v+.007*sin(5*v)+offset+r*1.3*cos(a)]
 })
 }}
  // Freely falling side locks, with a few crossing the temple.
 for(const s of [-1,1]){
 fineHair(head,115,loose,i=>{
 const a=s*(.66+.335*Math.random()),k=Math.random()
 const start=sweep(a,.087)
 const end=new V(-s*(.079+.009*k),.003-.11*k,-.046+.025*k)
 return [start,end,new V(-.028*s,.063,-.099+.032*k),.00019]
 })
 }
 const knot=group(head,0,.161,.038)
 tailored(knot,hair,82,26,(u,v)=>{
 const a=tau*u+v*2.4,r=(.039+.002*cos(11*a+19*v))*sin(v*Math.PI)**.52
 return [r*sin(a),.047-.073*v,r*cos(a)*1.1]})
 const band=smith(0xffdf9e)
 tailored(knot,band,62,10,(u,v)=>[.043*sin(tau*u),.006-.037*v,.045*cos(tau*u)],islands[3])
 for(let y of [.006,-.03])tube(knot,gold,0,y,0,.046,.003)
 rod(knot,gold,[-.106,-.024,0],[.091,.009,0],.0032)
 ball(knot,gold,.093,.009,0,.006,.006,.007)
 if(style===2||style===3){
 const helm=smith(style===2?0xb39166:0x765f46)
 tailored(head,helm,64,12,(u,v)=>[.091*sin(tau*u),.106-.041*v-.029*cos(tau*u),.105*cos(tau*u)],islands[3])
 }
 if(style===1||style===2){
 const colors=old?[0x827468,0x5b5047,0xb3a598,0x867b6e]:loose
 const length=old?.124:.057
 tailored(head,hair,56,24,(u,v)=>{
 const a=(u-.5)*tau,r=(1-v**1.86)*(.047+.003*sin(13*a+3*v))
 return [r*sin(a),-.081-length*v+.029*cos(a)*(1-v),-.076-v*.079+r*cos(a)*.45]})
 fineHair(head,1200,colors,i=>{
 const x=Math.random()*2-1,k=Math.random()
 return [new V(x*.057,-.072+.024*x*x,-.09+.045*x*x),new V(x*(.017+.019*k),-.082-length*(.43+.65*k)+.027*x*x,-.122-.047*k+.025*x*x),new V(.006*sin(i),-.008,-.035),.00049]})
 }
 if(style)return ()=>{}
 const tail=group(head,0,.132,.055)
 for(let i=0;i<11;i++){
 const a=i*2.4,x=sin(a)*.023,z=.015*cos(a),length=.315+.122*(.5+sin(7*a)*.5)
 tailored(tail,hair,24,25,(u,v)=>{
 const b=tau*u+v*.85,k=(1-v**2.7)**.66
 return [x*(1+1.04*v)+.014*sin(8*v+a)+.018*sin(b)*k,-length*v,.082*sin(v*2.36)+.096*v+z+.019*cos(b)*k]})
 }
 fineHair(tail,470,loose,i=>{
 const a=i*2.4,x=sin(a)*.043
 return [new V(x*.6,0,.026*cos(a)),new V(x*1.48,-.297-Math.random()*.144,.152+.029*cos(a)),new V(.038*sin(i),.03,.104),.00038]})
 let drag=0
 return (t,dt,speed)=>{
 drag+=(speed-drag)*clamp(dt*8)
 tail.rotation.x=-.17-.39*drag+.05*sin(t*2.2)
 tail.rotation.z=-.18+.084*sin(t*2.48)+.078*drag*cos(10*t)
 }
}
// Tapered thread geometry with normals aligned to the volume, avoiding glitter at a distance.
function fineHair(parent,count,colors,sample){
 const verts=[],rgb=[],normals=[],index=[],palette=colors.map(c=>new T.Color(c))
 for(let i=0;i<count;i++){
 const [p,q,arc,w]=sample(i)
 const dir=q.clone().sub(p),side=new V(-dir.y,dir.x,.001).normalize()
 const shade=palette[i%palette.length]
 for(let j=0;j<=5;j++){
 const f=j/5,v=p.clone().lerp(q,f).addScaledVector(arc,f*(1-f))
 const n=new V(v.x,.029,v.z).normalize()
 for(const s of [-1,1]){
 const pt=v.clone().addScaledVector(side,s*w*(1-.97*f))
 verts.push(pt.x,pt.y,pt.z);rgb.push(shade.r,shade.g,shade.b);normals.push(n.x,n.y,n.z)}
 const b=i*12+j*2
 if(j<5)index.push(b,b+2,b+1,b+1,b+2,b+3)
 }}
 const g=new T.BufferGeometry()
 for(const [k,a] of Object.entries({position:verts,color:rgb,normal:normals}))g.setAttribute(k,new T.Float32BufferAttribute(a,3))
 g.setIndex(index)
 piece(parent,g,new T.MeshStandardMaterial({vertexColors:true,side:T.DoubleSide,roughness:.97}),0,0,0,1,1,1).userData.fibres=true
}
function richCloth(tint=0xffffff){
 const mat=pbr(new T.MeshPhysicalMaterial({color:tint,map:imageMap('mantle'),side:T.DoubleSide,sheen:.48,sheenColor:0x803e29,sheenRoughness:.72}),'mantle',{normal:.8,env:.5})
 mat.onBeforeCompile=shader=>{
 shader.uniforms.snowAmt=WEATHER.snow
 shader.uniforms.wetAmt=WEATHER.wet
 shader.fragmentShader='uniform float snowAmt,wetAmt;\n'+SNOW_GLSL+shader.fragmentShader.replace('#include <map_fragment>',`
 #include <map_fragment>
 vec3 wN=inverseTransformDirection(normalize(vNormal),viewMatrix);
 float wSn=wNoise(vMapUv*vec2(24.,29.))*.64+wNoise(vMapUv*vec2(61.,53.)+5.1)*.36;\n float wSnow=snowAmt*smoothstep(.26,.85,wN.y+(wSn-.5)*.62);
 diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.72,.83,.94)*(.8+.32*diffuseColor.b),wSnow);
 float wWet=wetAmt*(1.-wSnow)*(.5+.5*wNoise(vMapUv*vec2(19.,23.)+7.3));
 diffuseColor.rgb=mix(diffuseColor.rgb,diffuseColor.rgb*vec3(.6,.64,.72),wWet);
 `).replace('#include <roughnessmap_fragment>',`
 #include <roughnessmap_fragment>
 roughnessFactor=mix(roughnessFactor,.93,wSnow);
 roughnessFactor=mix(roughnessFactor,.16+.2*roughnessFactor,wWet*.88);
 `).replace('#include <normal_fragment_maps>',`
 #include <normal_fragment_maps>
 {
  vec2 wuv=vMapUv*vec2(240.,270.);
  float fade=1.-smoothstep(.22,.62,length(fwidth(wuv)));
  float wh=(sin(wuv.x)*sin(wuv.y)+.35*sin(wuv.x*2.03+1.3)+.35*sin(wuv.y*2.01+.7))*fade*(1.-wSnow*.8);
  vec3 sx=dFdx(-vViewPosition),sy=dFdy(-vViewPosition);
  vec3 wx=cross(sy,normal),wy=cross(normal,sx);
  float wd=dot(sx,wx);
  vec3 wg=sign(wd)*(dFdx(wh)*wx+dFdy(wh)*wy);
  normal=normalize(abs(wd)*normal-wg*.0032);
 }
 `).replace('#include <opaque_fragment>',`
 float rim=pow(1.-clamp(dot(normal,normalize(vViewPosition)),0.,1.),3.);
 outgoingLight+=diffuseColor.rgb*(.05+vec3(.42,.24,.12)*rim);
 #include <opaque_fragment>
 `)}
 return mat
}
