'use strict'
const pattern=[[.005,.005,.495,.495],[.505,.005,.995,.495],[.005,.505,.495,.995],[.505,.505,.995,.995]]
function garment(color=0xffffff,metalness=.07,roughness=.74){
 const mat=pbr(new T.MeshStandardMaterial({map:imageMap('regalia'),color,side:T.DoubleSide}),'regalia',{normal:.9,env:.5})
 mat.onBeforeCompile=shader=>{
 shader.uniforms.snowAmt=WEATHER.snow
 shader.uniforms.wetAmt=WEATHER.wet
 shader.fragmentShader='uniform float snowAmt,wetAmt;\n'+SNOW_GLSL+shader.fragmentShader.replace('#include <map_fragment>',`
 #include <map_fragment>
 vec3 wN=inverseTransformDirection(normalize(vNormal),viewMatrix);
 float wSn=wNoise(vMapUv*vec2(27.,33.))*.64+wNoise(vMapUv*vec2(73.,61.)+3.7)*.36;\n float wSnow=snowAmt*smoothstep(.26,.84,wN.y+(wSn-.5)*.62);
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
  vec2 wuv=vMapUv*vec2(196.,232.);
  float fade=1.-smoothstep(.22,.62,length(fwidth(wuv)));
  float wh=(sin(wuv.x)*sin(wuv.y)+.35*sin(wuv.x*2.03+1.3)+.35*sin(wuv.y*2.01+.7))*fade*(1.-wSnow*.8);
  vec3 sx=dFdx(-vViewPosition),sy=dFdy(-vViewPosition);
  vec3 wx=cross(sy,normal),wy=cross(normal,sx);
  float wd=dot(sx,wx);
  vec3 wg=sign(wd)*(dFdx(wh)*wx+dFdy(wh)*wy);
  normal=normalize(abs(wd)*normal-wg*.0032);
 }
 `).replace('#include <opaque_fragment>',`
 float edge=pow(1.-abs(dot(normal,normalize(vViewPosition))),3.);
 vec3 worldN=inverseTransformDirection(normal,viewMatrix);
 float key=smoothstep(.03,.88,worldN.y);
 outgoingLight+=diffuseColor.rgb*(.06+vec3(.30,.25,.20)*key+vec3(.36,.21,.11)*edge);
 #include <opaque_fragment>
 `)
 }
 return mat
}
// Closed, non-circular sections with a separate front and back radius.
function cut(parent,mat,profile,rect,fold=0,segments=40,rows=25){
 return tailored(parent,mat,segments,rows,(u,v)=>{
 const [y,width,depth,z=0,dx=0]=section(profile,v)
 const a=u*tau,k=fold*(.41*sin(11*a+v*7)+.38*cos(v*42+4*sin(a*2+v*6))+.23*cos(23*a+v*14))
 return [dx+sin(a)*(width+k),y,z+cos(a)*(depth+k)]
 },rect)
}
function sleeve(top,lower,surface){
 const geo=surface.geometry,attr=geo.attributes.position,ids=[],weights=[]
 for(let i=0;i<attr.count;i++){
 const t=T.MathUtils.smoothstep(lower.position.y-attr.getY(i),-.086,.086)
 weights.push(1-t,t,0,0);ids.push(0,1,0,0)
 }
 geo.setAttribute('skinIndex',new T.Uint16BufferAttribute(ids,4))
 geo.setAttribute('skinWeight',new T.Float32BufferAttribute(weights,4))
 const m=new T.SkinnedMesh(geo,surface.material)
 surface.removeFromParent()
 top.add(m);top.updateWorldMatrix(true,true)
 m.bind(new T.Skeleton([top,lower]))
 m.frustumCulled=false
 m.castShadow=m.receiveShadow=true
 m.userData.dynamic=true
}
function collar(chest,fleece,style){
 const fur=group(chest,0,style===2?.492:.539,.018)
 // Two shaped halves meet above the collar bones and fall away at the back.
 function p(a,v){
 const d=Math.abs(sin(a)),f=Math.max(0,-cos(a))
 const split=T.MathUtils.smoothstep(f,.54,1)
 const l=.087+.205*v-.029*v*v
 const ridge=sin(Math.PI*v)**.74
 const flutter=(.007*sin(15*a+v)+.004*sin(33*a-3*v)+.003*sin(a*62))*v
 return [sin(a)*(l+.043*ridge+flutter),.086+.022*ridge-(.136-.119*split)*v*v-.036*d*v-.011*f+.031*cos(a)+flutter,
 cos(a)*(.096+.094*v+.032*ridge+flutter-.031*split*v)]
 }
 for(let j=0;j<6;j++)tailored(fur,fleece,34,22,(u,v)=>p((j+u)*tau/6,v),pattern[0])
 fineHair(fur,style?2350:4700,[0x594132,0x312119,0x1e1b19,0x715e4d,0x988168,0x302620],i=>{
 const a=i*2.39996,k=Math.random()*.93,w=Math.random()
 const start=new V(...p(a,k)),end=new V(...p(a+.08*sin(a*8+k),Math.min(1,k+.21)))
 end.y-=.008+w*.026
 end.x+=.017*sin(a)+.008*cos(i);end.z+=.012*cos(a)
 return [start,end,new V(.033*sin(a),.041,.043*cos(a)),.00055+Math.random()*.00068]
 })
}
function footgear(boot,calf,s,leather,brass,linen){
 // Sculpt the sole along heel, instep and toe, preserving the flat contact patch.
 const profile=[[.069,0,-.049],[.066,.023,.026],[.055,.041,.067],[.015,.047,.08],[-.047,.051,.075],[-.087,.054,.051],[-.146,.054,.039],[-.18,.046,.032],[-.198,.034,.026],[-.205,.019,.017],[-.21,0,-.046]]
 function shoe(u,v,sole){
 const [z,w,h]=section(profile,u),a=tau*v,r=cos(a),toe=.005*clamp((-z-.146)*15)**2
 const y=sole?-.071+.011*r*clamp(w*92): -.064+(h+.071)*Math.max(0,(1+r)*.5)**1.72
 return [sin(a)*(Math.max(0,w)*(sole?1.056:1))+.009*s*u,y+toe,z]
 }
 for(const bottom of [false,true])tailored(boot,bottom?paint(0x171311):leather,36,24,(u,v)=>shoe(u,v,bottom),islands[2])
 cut(calf,leather,[[-.076,.071,.083],[-.14,.073,.076,.012],[-.215,.066,.071,.016],[-.32,.049,.059],[-.37,.054,.059],[-.439,.052,.059]],islands[2],.004)
 for(const [y,r,z] of [[-.105,.079,.009],[-.242,.069,.014],[-.345,.058,0]]){
 cut(calf,brass,[[y,r,r+.006,z],[y-.023,r-.002,r+.005,z]],islands[3],.001,32,4)
 }
 for(let j=0;j<6;j++){
 const y=-.12-.035*j,r=.079-j*.004
 cut(calf,leather,[[y,r,r+.002,.009],[y-.013,r-.002,r+.001,.009]],islands[2],.0005,32,4)
 }
 const shield=(u,v)=>{
 const a=(u-.5)*2.37
 return [sin(a)*(.072-.028*v),-.081-.267*v-.024*sin(u*Math.PI),-cos(a)*(.082-.024*v)-.009]
 }
 tailored(calf,brass,18,14,shield,islands[1])
 tailored(calf,leather,20,14,(u,v)=>{
 const a=(u-.5)*2.9,k=Math.PI*v
 return [sin(a)*(.069+.009*sin(k)),.051-.137*v,-.073*cos(a)-.025*sin(k)]
 },islands[1])
 for(let j=0;j<3;j++){
 const band=group(boot,0,.041+j*.013,-.1+j*.017)
 band.rotation.x=.59
 for(const dir of [-1,1])rod(band,0x211912,[-.032,-.006,.008*dir],[.032,-.006,-.008*dir],.0035)
 }
}
function gauntlet(fore,s,leather,brass){
 const hand=group(fore,0,-.263,-.002)
 hand.rotation.z=-.11*s
 cut(hand,leather,[[.022,.034,.04],[0,.03,.035],[-.04,.027,.047],[-.079,.024,.044],[-.096,.017,.033]],islands[2],.002)
 for(let j=0;j<4;j++){
 const finger=group(hand,-s*.001,-.078,(j-1.4)*.021)
 const len=[.078,.086,.079,.062][j]
 finger.rotation.x=(1.6-j)*.07
 const profile=[]
 for(let i=0;i<=8;i++){
 const t=i/8,a=t*(1.4+j*.09)
 const r=.0114*(1-.24*t-.74*t**10)
 profile.push([-len*sin(a)*.72,r,r*.94,0,-s*len*(1-cos(a))*.62])
 }
 cut(finger,leather,profile,islands[2],.0009,12,12)
 ball(hand,0x513525,s*.018,-.073,(j-1.4)*.021,.009,.011,.009)
 }
 const thumb=group(hand,-.012*s,-.019,-.032)
 thumb.rotation.x=.37;thumb.rotation.z=-.48*s
 cut(thumb,leather,[[0,.012,.015],[-.02,.017,.016],[-.054,.013,.014],[-.074,.009,.01],[-.079,.002,.003]],islands[2],.001,14,14)
 tailored(hand,brass,15,12,(u,v)=>[s*(.026+.003*sin(u*Math.PI)),.001-v*.061,(u-.5)*(.058+.009*v)],islands[0])
 articulate(hand,fore,s)
}
function dress(chest,arms,legs,style){
 const scholar=style===1||style===3
 const cloth=garment(style===1?0xffdfc1:style===3?0x9ab5cf:0xf9e1c5)
 const sash=garment(style===1?0xbda584:0xffebd2)
 const leather=smith(0x93735d,.04),brass=smith(style?0xb69b7d:0xe8ca9b)
 const shell=garment(0xffedd0,.28,.43)
 const fleece=garment(style===1?0xb7ab9b:0xead9bf)
 const torso=[[.636,.071,.074],[.579,.144,.107],[.531,.207,.127],[.447,.193,.151,-.005],[.341,.181,.141,-.003],[.215,.152,.124],[.096,.157,.129],[-.027,.187,.139],[-.094,.182,.136]]
 cut(chest,cloth,torso,pattern[1],.008,56,52)
 cut(chest,cloth,[[.628,.083,.084],[.589,.098,.107],[.521,.117,.131]],pattern[1],.002)
 if(!scholar){
 tailored(chest,shell,46,34,(u,v)=>{
 const [y,w,d,z=0]=section(torso,.29+.376*v)
 const a=(u-.5)*2.94
 return [-sin(a)*(w+.011),y-.006,z-cos(a)*(d+.016)]
 },pattern[2])
 }else{
 for(let s of [-1,1])tailored(chest,sash,18,32,(u,v)=>{
 const [y,w,d,z=0]=section(torso,.13+v*.54)
 const x=s*(.125-v*.194+(u-.5)*.052)
 return [x,y,z-d*Math.sqrt(Math.max(0,1-(x/w)**2))-.013-.005*s]
 },pattern[3])
 }
 cut(chest,leather,[[.19,.172,.14],[.133,.171,.142],[.062,.181,.145]],islands[2])
 for(let j=0;j<5;j++){
 tailored(chest,sash,22,16,(u,v)=>{
 const a=(u-.5+j)*tau/5,r=.17+.012*v+.007*sin(Math.PI*v)
 return [-r*sin(a),.202-.151*v+.016*sin(a+.84),-(r-.026)*cos(a)]
 },j===0?pattern[3]:[.51,.51,.989,.661])
 }
  // Bias-cut scarf folds run from the throat over the collar.
 for(let i=0;i<(style===1?2:4);i++){
 tailored(chest,sash,50,10,(u,v)=>{
 const a=tau*u,r=(style===1?.077:style===2?.081:.095)+.011*i+.009*sin(v*Math.PI)
 return [sin(a)*r,(style===1?.591:style===2?.576:.649-.022*Math.max(0,-cos(a)))-.021*i-.044*v+.009*sin(a+i*1.84)+.021*cos(a),r*1.22*cos(a)-.014]
 },[.514,.509,.983,.648])
 }
 for(const {upper,fore,sign:s} of arms){
 const radius=scholar?1.22:1
 const sleeveShape=[[.068,.021,.028],[.038,.075,.085],[-.054,.082,.089],[-.17,.071,.079],[-.234,.063,.073],[-.276,.072,.069],[-.31,.061,.058],[-.342,.064,.059],[-.386,.058,.066],[-.48,.052,.05],[-.575,.036,.038]]
 sleeve(upper,fore,cut(upper,cloth,sleeveShape.map(([y,w,d])=>[y,w*radius,d*radius]),pattern[1],.008,32,44))
 if(!scholar){
 for(let j=0;j<3;j++){
 const plate=(u,v)=>{
 const a=(u-.5)*3.51,k=.14+1.47*v+j*.39,r=.103-j*.008
 return [s*(r*sin(k)*cos(a)+.019),.073*cos(k)-.052*j-.033*v+.02*(2*u-1)**2,.128*sin(a)*sin(k)]
 }
 tailored(upper,brass,36,18,plate,islands[j?1:0])
 tailored(upper,brass,36,4,(u,v)=>{
 const [x,y,z]=plate(u,.86+.14*v)
 return [x*1.022,y-.003,z*1.022]
 },islands[3])
 for(let u of [.12,.32,.5,.68,.88])ball(upper,gold,...plate(u,.94),.005,.005,.005)
 }
 cut(upper,leather,[[-.182,.079,.089],[-.209,.077,.083]],islands[2])
 }
 cut(fore,leather,[[-.056,.073,.075],[-.124,.064,.065],[-.209,.049,.049],[-.261,.041,.044]],islands[2],.0024)
 for(const [y,r] of [[-.062,.076],[-.216,.052],[-.246,.047]])cut(fore,brass,[[y,r,r+.002],[y-.018,r-.003,r]],islands[3],.001,26,4)
 tailored(fore,brass,20,20,(u,v)=>{
 const a=(u-.5)*2.71
 return [s*cos(a)*(.076-.026*v),-.081-.13*v,sin(a)*(.077-.026*v)]
 },islands[0])
 gauntlet(fore,s,leather,brass)
 }
 for(const {thigh,calf,boot,sign:s} of legs){
 sleeve(thigh,calf,cut(thigh,cloth,[[.047,.101,.107],[-.053,.103,.124],[-.197,.101,.119],[-.286,.091,.102],[-.375,.085,.089],[-.426,.071,.082],[-.49,.068,.072],[-.57,.064,.076],[-.644,.055,.061]],pattern[1],.009,36,44))
 for(let j=0;j<3;j++){
 const panel=group(thigh)
 panel.rotation.y=s*(2.66-j*1.12)
 const shape=(u,v)=>{
 const a=(u-.5)*1.21,r=.116+.014*v+.006*sin(13*u+v)
 return [r*sin(a),.074-(scholar?.558:.349-j*.049)*v+.022*v*(u*2-1)**4,(r+.032)*cos(a)]
 }
 tailored(panel,scholar?cloth:brass,20,23,shape,scholar?pattern[1]:islands[1])
 tailored(panel,scholar?leather:brass,20,6,(u,v)=>{
 const [x,y,z]=shape(u,.93+.07*v);return [x*1.019,y,z*1.019]},islands[3])
 }
 footgear(boot,calf,s,leather,brass,cloth)
 }
 collar(chest,fleece,style)
}
