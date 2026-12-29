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
 // MPFB hair meshes cover the scalp (the hero's high ponytail is part of the hair asset), so the head only
 // gets the ancient top-knot bun with its gilt band and pin, seated on top of the new 3D crown.
 const bun=new T.MeshStandardMaterial({color:old?0xcfc8bb:0x1b1613,roughness:.62,metalness:0})
 bun.userData.envK=.4
 const knot=group(head,0,.168,.012)
 tailored(knot,bun,82,26,(u,v)=>{
  const a=tau*u+v*2.4,r=(.039+.002*cos(11*a+19*v))*sin(v*Math.PI)**.52
  return [r*sin(a),.047-.073*v,r*cos(a)*1.1]})
 const band=smith(0xffdf9e)
 tailored(knot,band,62,10,(u,v)=>[.043*sin(tau*u),.005-.037*v,.045*cos(tau*u)],islands[3])
 for(let y of [.006,-.03])tube(knot,gold,0,y,0,.046,.003)
 rod(knot,gold,[-.106,-.024,0],[.091,.009,0],.0032)
 ball(knot,gold,.093,.009,0,.006,.006,.007)
 return ()=>{}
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
