'use strict'
// Face in metres, origin between the ears. Angle zero faces local -Z.
// Sample a horizontal section through a sequence of control rings.
function section(profile,t){
 const f=clamp(t)*(profile.length-1),i=Math.min(profile.length-2,Math.floor(f)),s=f-i
 const a=profile[Math.max(0,i-1)],b=profile[i],c=profile[i+1],d=profile[Math.min(i+2,profile.length-1)]
 return Array.from({length:Math.max(a.length,b.length,c.length,d.length)},(_,j)=>{
 const p=a[j]??0,q=b[j]??0,r=c[j]??0,slope=d[j]??0
 return q+.5*s*(r-p+s*(2*p-5*q+4*r-slope+s*(3*(q-r)+slope-p)))
 })
}
function livingSkin(style,expression){
 const mat=pbr(new T.MeshStandardMaterial({map:imageMap('portraits'),side:T.DoubleSide}),'portraits',{normal:.55,metal:false,env:.45})
 mat.customProgramCacheKey=()=> 'living-skin'
 mat.onBeforeCompile=shader=>{
 shader.uniforms.expression={value:expression}
 shader.uniforms.features={value:new V(style%2*.5,Math.floor(style/2)*.5,[.287,.289,.285,.304][style])}
 shader.vertexShader="varying float cheek;\n"+shader.vertexShader.replace("#include <begin_vertex>","#include <begin_vertex>\n cheek=smoothstep(.016,.042,position.z);")
 shader.fragmentShader='varying float cheek;uniform vec4 expression;uniform vec3 features;\n'+shader.fragmentShader.replace('#include <map_fragment>',`
 vec2 tile=features.xy;
 vec2 face=(vec2(vMapUv.x,1.-vMapUv.y)-tile)*2.;
 float x=abs(face.x-.5),y=face.y;
 float eyeY=features.z;
 vec2 pupil=vec2((x-.18)/.1,(y-eyeY)/.036);
 float mask=1.-smoothstep(.68,1.,length(pupil));
 float blink=expression.x*(1.-smoothstep(.65,1.22,abs(pupil.x)));
 float lid=eyeY+.024-(1.-blink)*.065*sqrt(max(0.,1.-pupil.x*pupil.x));
 float closed=blink*(1.-smoothstep(lid-.004,lid+.004,y)) * smoothstep(eyeY-.086,eyeY-.033,y);
 float shift=(1.-smoothstep(.014,.052,abs(y-.208)))*.009*expression.z;
 vec2 coord=face+vec2(mask*expression.y*.006,shift);
 coord.y-=expression.w*.008*smoothstep(.62,.7,y);
 vec2 base=tile+.5*coord;
 vec3 original=texture2D(map,vec2(base.x,1.-base.y)).rgb;
 vec3 cover=texture2D(map,vec2(base.x,1.-tile.y-(eyeY-.05+y*.014)*.5)).rgb;
 vec3 tone=mix(original,cover*.94,closed);
 // The roots, brow and underside of the jaw receive less skylight.
 float rootLine=.025+.73*x*x+.012*sin(39.*x)+.004*cos(97.*x);
 float fringe=1.-smoothstep(-.028,.052,y-rootLine);
 float growth=.63+.31*cos(1041.*x+21.*y);
 tone*=1.-fringe*(.42+.31*growth);
 tone*=1.-.25*smoothstep(.822,.988,y);
 float cavity=exp(-3.6*(pupil.y+.72)*(pupil.y+.72))*(1.-smoothstep(.5,1.3,abs(pupil.x)));
 tone*=1.-.15*cavity;
 tone*=1.-.56*blink*exp(-((y-lid)*(y-lid)*91204.));
 float lip=exp(-pow(abs((y-.716)/(.005+.013*expression.w)),2.))*(1.-smoothstep(.065,.129,x));
 tone*=1.-.82*expression.w*lip;
 diffuseColor.rgb*=mix(tone,vec3(.105,.054,.032),cheek);
 `)
 .replace('#include <opaque_fragment>',`
 float facing=clamp(dot(normalize(vViewPosition),normal),0.,1.);
 float scatter=pow(1.-facing,3.);
 outgoingLight+=diffuseColor.rgb*(vec3(.045,.037,.034)+vec3(.30,.10,.045)*scatter);
 float highlight=1.-smoothstep(.026,.092,length(pupil+vec2(sign(face.x-.5)*.13,.31)));
 outgoingLight+=vec3(.16,.14,.10)*highlight*(1.-blink);
 #include <opaque_fragment>
 `)
 }
 return mat
}
// Equirect iris/sclera swatch for the glossy eyeballs (front pole sits at u=.25, v=.5).
const eyeWet=new Map(),eyeGeo=new T.SphereGeometry(.0125,22,14)
function eyePaint(style){
 if(eyeWet.has(style))return eyeWet.get(style)
 const c=document.createElement('canvas');c.width=256;c.height=128
 const g=c.getContext('2d')
 g.fillStyle='#b9a998';g.fillRect(0,0,256,128)
 const haze=g.createLinearGradient(0,0,0,128)
 haze.addColorStop(0,'rgba(44,28,20,.9)');haze.addColorStop(.30,'rgba(54,36,26,.28)')
 haze.addColorStop(.5,'rgba(54,36,26,.04)');haze.addColorStop(.7,'rgba(54,36,26,.28)');haze.addColorStop(1,'rgba(44,28,20,.92)')
 g.fillStyle=haze;g.fillRect(0,0,256,128)
 const [iris,limb,glow]=[['#5a3a20','#22130a','#946532'],['#66717a','#242b31','#a4aeb5'],['#3c2413','#1a0e07','#6f4826'],['#3a5870','#18242f','#7093ad']][style&3]
 const cx=64,cy=64
 const d=g.createRadialGradient(cx-4,cy-4,2,cx,cy,27)
 d.addColorStop(0,glow);d.addColorStop(.42,iris);d.addColorStop(.82,iris);d.addColorStop(1,limb)
 g.fillStyle=d;g.beginPath();g.ellipse(cx,cy,27,27,0,0,tau);g.fill()
 g.save();g.beginPath();g.ellipse(cx,cy,26,26,0,0,tau);g.clip()
 for(let i=0;i<56;i++){
  const a=i*2.39996,r0=9+((i*37)%11),r1=19+((i*13)%8)
  g.strokeStyle=i%2?'rgba(14,7,3,.30)':'rgba(255,232,200,.16)';g.lineWidth=.9
  g.beginPath();g.moveTo(cx+cos(a)*r0,cy+sin(a)*r0);g.lineTo(cx+cos(a)*r1,cy+sin(a)*r1);g.stroke()
 }
 g.restore()
 g.fillStyle='#060403';g.beginPath();g.ellipse(cx,cy,10,10,0,0,tau);g.fill()
 g.strokeStyle='rgba(6,4,2,.82)';g.lineWidth=2.8;g.beginPath();g.ellipse(cx,cy,27,27,0,0,tau);g.stroke()
 g.fillStyle='rgba(255,248,235,.55)';g.beginPath();g.ellipse(cx-10,cy-11,3.6,2.5,-.6,0,tau);g.fill()
 // Upper-lid cast shadow across the top of the sclera/iris.
 const lid=g.createLinearGradient(0,0,0,128)
 lid.addColorStop(.30,'rgba(20,10,6,.72)');lid.addColorStop(.5,'rgba(20,10,6,0)')
 g.fillStyle=lid;g.fillRect(0,0,256,128)
 const t=new T.CanvasTexture(c);t.colorSpace=T.SRGBColorSpace
 eyeWet.set(style,t);return t
}
function portrait(head,style){
 const expression=new T.Vector4()
 const mat=livingSkin(style,expression),ox=(style%2)*.5,oy=Math.floor(style/2)*.5
 // Each row holds elevation, half width, forward reach, back and jaw taper.
 const rings=[
 [.079,.071,.087,.074,0],[.061,.076,.092,.088,0],[.041,.078,.092,.096,0],
 [.022,.078,.089,.1,0],[.003,.08,.091,.102,0],[-.016,.079,.09,.098,0],
 [-.035,.075,.088,.09,.002],[-.054,.072,.087,.076,.008],
 [-.069,.068,.085,.046,.008],[-.085,.056,.082,.005,.011],
 [-.092,.037,.072,-.034,.009],[-.087,.026,.038,-.029,.002]]
 function sculpt(u,v){
 const [h,w,f,b,j]=section(rings,v)
 const a=(u-.5)*tau,q=Math.abs(sin(a)),front=Math.max(0,cos(a))
 let x=-sin(a)*w,y=h+j*q*q,z=-f*front**.77+b*Math.max(0,-cos(a))
 const g=(cx,cy,sx,sy)=>Math.exp(-(((q-cx)/sx)**2+((v-cy)/sy)**2))
 const eye=g(.44,.264,.26,.047)
 const nose=.014*g(0,.366,.125,.16)+.019*g(0,.462,.154,.052)+.011*g(.155,.485,.092,.036)-.006*g(0,.521,.25,.021)
 const mouth=.004*g(0,.618,.338,.056)+.004*g(0,.681,.26,.027)-.004*g(0,.719,.236,.032)
 z-=front*(nose+mouth+.006*g(.45,.183,.41,.048)+.007*g(.59,.378,.32,.085)-.007*eye+.007*g(0,.803,.4,.061))
 y+=Math.min(0,cos(a))*(-j*.92)
 return [x,y,z]
 }
 const face=tailored(head,mat,112,100,sculpt)
 const {uv,position}=face.geometry.attributes
 let lastMouth=0
 const rest=position.array.slice()
 for(let i=0;i<uv.count;i++){
 const a=(uv.getX(i)-.5)*tau,v=1-uv.getY(i),q=sin(a)
 const jaw=clamp((v-.601)/.332)
 const u=.5+q*(.416-.077*T.MathUtils.smoothstep(v,.366,.498)-.095*jaw*jaw)
 uv.setXY(i,ox+u*.5,1-oy-.5*clamp(v*1.087,.004,.989))
 }
 // Glossy eyeballs nested into the painted sockets; collapse on blink so the eyelid pass reads.
 const eyeMat=new T.MeshPhysicalMaterial({map:eyePaint(style),roughness:.16,clearcoat:.85,clearcoatRoughness:.06,metalness:0})
 eyeMat.userData.envK=1.15
 const eyes=[-1,1].map(sign=>{
  const e=new T.Mesh(eyeGeo,eyeMat)
  // Vertically compressed sphere: the face surface clips it into an almond-shaped opening.
  e.position.set(sign*.0343,.0222,-.0702);e.rotation.y=Math.PI;e.scale.set(1,.58,1);head.add(e);return e
 })
 const nape=pbr(new T.MeshStandardMaterial({color:0xcda78b,roughness:.89,map:imageMap("portraits")}),'portraits',{normal:.4,metal:false,rough:false,env:.4})
 // Neck joins the underside of the mandible and flares into the collar.
 tailored(head,nape,42,14,(u,v)=>{
 const a=u*tau,r=.052+.019*v*v
 return [sin(a)*r,-.047-.142*v-.018*cos(a),.011+cos(a)*r*1.12]},[ox+.325,oy+.169,ox+.379,oy+.25])
 for(const sign of [-1,1]){
 const ear=group(head,sign*.076,-.007,.001)
 ear.rotation.z=-sign*.19;ear.rotation.y=sign*.38
 tailored(ear,pbr(new T.MeshStandardMaterial({color:0xce9e86,map:imageMap("portraits"),roughness:.84,side:T.DoubleSide}),'portraits',{normal:.4,metal:false,rough:false,env:.4}),40,18,(u,v)=>{
 const a=tau*u,r=v*(1+.18*cos(a))
 const fold=.009*Math.exp(-(((v-.83)*9)**2))+.006*Math.exp(-(((v-.48)*9)**2))
 return [sign*(.004+fold+.002*cos(3*a)),.032*r*cos(a)-.003,.017*r*sin(a)+.006*cos(a)]},[ox+.33,oy+.168,ox+.39,oy+.243])
 ball(ear,0x6a3827,sign*.005,-.004,-.002,.003,.011,.007)
 }
 const locks=groom(head,style)
 let blinkAt=1.5+style*.63,look=0,jaw=0
 return (t,dt,moving,voice,brow)=>{
 if(t>blinkAt+.21||blinkAt-t>6)blinkAt=t+2.39+1.65*(.5+.5*sin(34.6*t))
 const blink=clamp(1-Math.abs(t-blinkAt-.078)/.086)
 look+=((.34*sin(.95*t)+.44*sin(Math.floor(t*1.41)*2.15))-look)*clamp(dt*18)
 const syllable=clamp(.46+.36*sin(t*22.6+sin(4.1*t))+.19*cos(t*38.7))
 jaw=T.MathUtils.damp(jaw,voice*syllable,32,dt)
 const mouth=jaw<.002?0:jaw
 expression.set(blink,look*(1-.77*voice),.34*sin(t*.86)+1.54*brow+.31*mouth,mouth)
 const lid=Math.max(.06,1-blink*.96),depth=Math.max(.1,1-blink*.93)
 for(const e of eyes){e.scale.set(1,.58*lid,depth);e.rotation.y=Math.PI+look*.2}
 // Blend the lower jaw and lips separately, preserving the upper face.
 if(lastMouth!==mouth){
 lastMouth=mouth
 for(let j=57;j<=100;j++){
 const w=clamp((j-65)/15)
 for(let i=0;i<=112;i++){
 const k=j*113+i
 const mid=Math.max(0,1-Math.abs(i-56)/14)
 position.setY(k,rest[k*3+1]-mouth*w*(.004+.006*mid))
 position.setZ(k,rest[k*3+2]+mouth*w*mid*.0028)
 }}
 position.needsUpdate=true
 fabricNormals(face.geometry)
 }
 locks(t,dt,moving)
 }
}
