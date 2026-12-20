'use strict'
// Strands follow a continuous swept surface. Only the silhouette needs separate fibres.
function filament(old=false){
 const mat=new T.MeshStandardMaterial({color:old?0xb2a898:0x201a19,roughness:.62,side:T.DoubleSide})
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
 const old=style===1
 // Topknot bun with gilt band and pin. All other hair (hairline, crown, temples, back of skull) is
 // sampled from the regenerated portrait plates, so there is no separate wig shell.
 // Scalp dome closes the open crown ring of the face mesh and blends into the painted hair below.
 const swD=imageMap(old?'hairWhite':'hairDark').clone();swD.needsUpdate=true;swD.repeat.set(2.8,1);swD.wrapS=swD.wrapT=T.RepeatWrapping
 const domeMat=new T.MeshStandardMaterial({map:swD,color:old?0xe7e0d4:0xffffff,roughness:.58,metalness:0,side:T.DoubleSide})
 domeMat.userData.envK=.4
 const dome=new T.Mesh(new T.SphereGeometry(1,48,14,0,tau,0,Math.PI/2),domeMat)
 dome.scale.set(.0735,.034,.0835);dome.position.set(0,.078,-.006);dome.castShadow=false;dome.receiveShadow=false;head.add(dome)
 const bun=new T.MeshStandardMaterial({color:old?0xcfc8bb:0x1b1613,roughness:.62,metalness:0})
 bun.userData.envK=.4
 const knot=group(head,0,.100,.006)
 tailored(knot,bun,82,26,(u,v)=>{
  const a=tau*u+v*2.4,r=(.039+.002*cos(11*a+19*v))*sin(v*Math.PI)**.52
  return [r*sin(a),.047-.073*v,r*cos(a)*1.1]})
 const band=smith(0xffdf9e)
 tailored(knot,band,62,10,(u,v)=>[.043*sin(tau*u),.006-.037*v,.045*cos(tau*u)],islands[3])
 for(let y of [.006,-.03])tube(knot,gold,0,y,0,.046,.003)
 rod(knot,gold,[-.106,-.024,0],[.091,.009,0],.0032)
 ball(knot,gold,.093,.009,0,.006,.006,.007)

 if(style===1||style===2){
  // Textured beard fall below the chin, continuing the painted beard on the new face plates.
  const long=style===1
  const sw=imageMap(long?'hairWhite':'hairDark').clone();sw.needsUpdate=true;sw.repeat.set(long?1.25:1.9,long?1.75:1.25);sw.wrapS=sw.wrapT=T.RepeatWrapping
  const mat=new T.MeshStandardMaterial({map:sw,color:long?0xfff5e8:0xffffff,roughness:.64,metalness:0,side:T.DoubleSide})
  mat.userData.envK=.45
  const L=long?.112:.036
  tailored(head,mat,40,26,(u,v)=>{
   const a=(u-.5)*tau,r=(1-v**1.75)*(long?.037:.04)+.002
   return [r*sin(a)+.006*sin(v*5)*v,-.072-L*v+.018*cos(a)*(1-v),-.069-.02*v+.012*cos(a)*(1-v)-.016*v+r*cos(a)*.42]
  })
  const cols=long?[0xd9d1c4,0xbfb6a6,0xece6db,0xa79e8f]:[0x1d1815,0x2b221c,0x120e0b,0x3a2e25]
  fineHair(head,long?150:90,cols,i=>{
   const x=Math.random()*2-1,k=Math.random()
   return [new V(x*.05,-.072+.02*x*x,-.087+.04*x*x),new V(x*(.012+.015*k),-.078-L*(.5+.6*k)+.022*x*x,-.112-.035*k+.022*x*x),new V(.005*sin(i),-.008,-.03),.00046]
  })
 }
 if(style)return ()=>{}
 // Hero's ponytail: strands mapped with the cropped hair swatch.
 const sw=imageMap('hairDark').clone();sw.needsUpdate=true;sw.repeat.set(1.6,.85);sw.wrapS=sw.wrapT=T.RepeatWrapping
 const hair=new T.MeshStandardMaterial({map:sw,roughness:.58,metalness:0,side:T.DoubleSide})
 hair.userData.envK=.4
 const tail=group(head,0,.132,.055)
 for(let i=0;i<11;i++){
  const a=i*2.4,x=sin(a)*.023,z=.015*cos(a),length=.315+.122*(.5+sin(7*a)*.5)
  tailored(tail,hair,24,25,(u,v)=>{
   const b=tau*u+v*.85,k=(1-v**2.7)**.66
   return [x*(1+1.04*v)+.014*sin(8*v+a)+.018*sin(b)*k,-length*v,.082*sin(v*2.36)+.096*v+z+.019*cos(b)*k]})
 }
 const loose=[0x191615,0x241d18,0x382721,0x110e0c]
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
