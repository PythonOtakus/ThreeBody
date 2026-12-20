'use strict'
// Parametric surfaces with a rectangular UV island. Positions are in local bone space.
function tailored(parent,mat,columns,rows,shape,uvRect=[0,0,1,1]){
 const [l,t,r,b]=uvRect, geo=new T.PlaneGeometry(1,1,columns,rows)
 const {position,uv}=geo.attributes
 for(let j=0;j<=rows;j++)for(let i=0;i<=columns;i++){
 const u=i/columns,v=j/rows,k=j*(columns+1)+i
 position.setXYZ(k,...shape(u,v))
 uv.setXY(k,l+(r-l)*u,1-t-(b-t)*v)
 }
 geo.computeVertexNormals()
 return piece(parent,geo,mat,0,0,0,1,1,1)
}
const islands=[[.006,.006,.494,.494],[.507,.006,.994,.494],[.006,.507,.494,.994],[.506,.507,.995,.622]]
function smith(tint=0xffffff,iron=.41){
 // Per-pixel metalness comes from the armour ORM map: gilt relief is metallic, leather stays dielectric.
 const mat=pbr(new T.MeshStandardMaterial({color:tint,map:imageMap('armour'),side:T.DoubleSide}),'armour',{normal:.95,env:1})
 mat.onBeforeCompile=shader=>{
  shader.uniforms.snowAmt=WEATHER.snow
  shader.uniforms.wetAmt=WEATHER.wet
  shader.fragmentShader='uniform float snowAmt,wetAmt;\n'+SNOW_GLSL+shader.fragmentShader.replace('#include <map_fragment>',`
  #include <map_fragment>
  vec3 wN=inverseTransformDirection(normalize(vNormal),viewMatrix);
  float wSn=wNoise(vMapUv*vec2(27.,33.))*.64+wNoise(vMapUv*vec2(73.,61.)+3.7)*.36;\n  float wSnow=snowAmt*smoothstep(.26,.84,wN.y+(wSn-.5)*.62);
  diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.72,.83,.94)*(.8+.32*diffuseColor.b),wSnow);
  float wWet=wetAmt*(1.-wSnow)*(.5+.5*wNoise(vMapUv*vec2(19.,23.)+7.3));
  diffuseColor.rgb=mix(diffuseColor.rgb,diffuseColor.rgb*vec3(.6,.64,.72),wWet);
  `).replace('#include <roughnessmap_fragment>',`
  #include <roughnessmap_fragment>
  roughnessFactor=mix(roughnessFactor,.93,wSnow);
  roughnessFactor=mix(roughnessFactor,.16+.2*roughnessFactor,wWet*.88);
  `)
 }
 return mat
}
function swordDress(straps,scabbard){
 const m=smith()
 for(let j=0;j<6;j++)tailored(scabbard,m,12,16,(u,v)=>[(u-.5)*.079,.374-(j+v)*.166,.033+.006*sin(u*Math.PI)],islands[j%2?0:1])
 const leather=smith(0xa77d63,.06)
 const harness=(u,v)=>{
 const x=u-.5
 return [x*.613,.106+.286*x+(v-.5)*.061,.106-.192*(2*x)**2+.012*cos(x*6)]
 }
 tailored(straps,leather,46,9,harness,islands[2])
 for(let j=0;j<33;j++)for(let v of [.09,.91]){
 const [x,y,z]=harness(j/32,v)
 ball(straps,0xb88957,x,y,z+.003,.004,.002,.002)}
 const clasp=group(straps,-.088,.07,.112)
 clasp.rotation.z=.42
 for(let s of [-1,1]){
 block(clasp,gold,s*.041,0,0,.008,.079,.012)
 block(clasp,gold,0,s*.038,0,.087,.008,.012)}
 block(clasp,gold,0,0,.009,.008,.063,.009)
 
 for(let h of [-.55,-.23,.215,.375]){
 const plate=group(scabbard,0,h,.043)
 plate.rotation.z=Math.PI*.25
 block(plate,gold,0,0,0,.076,.076,.011)
 block(plate,0x1c302a,0,0,.007,.063,.063,.008)
 ball(plate,gold,0,0,.012,.019,.019,.01)}
 for(let x of [-.126,.126]){
 ball(scabbard,gold,x,.421,0,.023,.027,.046)
 ball(scabbard,0x35221a,x,.421,.039,.013,.015,.009)}
 tailored(scabbard,m,22,5,(u,v)=>[(u-.5)*.223,.434-v*.046,.05+.008*sin(u*Math.PI)],islands[3])

}
