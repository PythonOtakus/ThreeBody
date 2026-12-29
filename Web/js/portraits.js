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
// Landmarks measured on the regenerated (Doubao) portrait tiles, as fractions of one tile from the top.
// ey = eye line, hy = front hairline, ht = top of hair, my = mouth line, cy = chin/beard bottom, px = pupil offset, mx = face centre x.
const FACE=[
 {ey:.418,hy:.172,ht:.020,my:.750,cy:.935,px:.1438,mx:.495},
 {ey:.430,hy:.190,ht:.045,my:.708,cy:.935,px:.1074,mx:.496},
 {ey:.447,hy:.200,ht:.025,my:.744,cy:.935,px:.1184,mx:.494},
 {ey:.422,hy:.170,ht:.025,my:.752,cy:.945,px:.1347,mx:.497},
]
function livingSkin(style,expression){
 const F=FACE[style]
 const mat=pbr(new T.MeshStandardMaterial({map:imageMap('portraits'),side:T.DoubleSide}),'portraits',{normal:.72,metal:false,env:.45})
 mat.customProgramCacheKey=()=> 'living-skin'
 mat.onBeforeCompile=shader=>{
 shader.uniforms.expression={value:expression}
 shader.uniforms.features={value:new V(style%2*.5,Math.floor(style/2)*.5,F.ey)}
 shader.uniforms.marks={value:new T.Vector4(F.px,.05,.019,F.my)}
 shader.vertexShader="varying float cheek;\n"+shader.vertexShader.replace("#include <begin_vertex>","#include <begin_vertex>\n cheek=0.;")
 shader.fragmentShader='varying float cheek;uniform vec4 expression;uniform vec4 marks;uniform vec3 features;\n'+shader.fragmentShader.replace('#include <map_fragment>',`
 vec2 tile=features.xy;
 vec2 face=(vec2(vMapUv.x,1.-vMapUv.y)-tile)*2.;
 float x=abs(face.x-.5),y=face.y;
 float eyeY=features.z;
 vec2 pupil=vec2((x-marks.x)/marks.y,(y-eyeY)/marks.z);
 float mask=1.-smoothstep(.68,1.,length(pupil));
 float blink=expression.x*(1.-smoothstep(.65,1.22,abs(pupil.x)));
 float lid=eyeY+.020-(1.-blink)*.043*sqrt(max(0.,1.-min(1.,pupil.x*pupil.x)));
 float closed=blink*(1.-smoothstep(lid-.004,lid+.004,y)) * smoothstep(eyeY-.075,eyeY-.018,y);
 float shift=(1.-smoothstep(.014,.052,abs(y-eyeY)))*.006*expression.z;
 vec2 coord=face+vec2(mask*expression.y*.006,shift);
 coord.y-=expression.w*.008*smoothstep(marks.w-.105,marks.w-.02,y);
 vec2 base=tile+.5*coord;
 vec3 original=texture2D(map,vec2(base.x,1.-base.y)).rgb;
 vec3 cover=texture2D(map,vec2(base.x,1.-tile.y-(eyeY-.05+y*.014)*.5)).rgb;
 vec3 tone=mix(original,cover*.94,closed);
 // The roots, brow and underside of the jaw receive less skylight.
 float rootLine=.025+.73*x*x+.012*sin(39.*x)+.004*cos(97.*x);
 float fringe=1.-smoothstep(-.028,.052,y-rootLine);
 float growth=.63+.31*cos(1041.*x+21.*y);
 tone*=1.-fringe*(.42+.31*growth);
 tone*=1.-.25*smoothstep(.86,.99,y);
 float cavity=exp(-3.6*(pupil.y+.72)*(pupil.y+.72))*(1.-smoothstep(.5,1.3,abs(pupil.x)));
 tone*=1.-.15*cavity;
 tone*=1.-.56*blink*exp(-((y-lid)*(y-lid)*91204.));
 float lip=exp(-pow(abs((y-marks.w)/(.0042+.011*expression.w)),2.))*(1.-smoothstep(.05,.09,x));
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
// ---- 3D heads generated with MakeHuman/MPFB2 + Blender (tools/mpfb-build-heads.py), packed into assets/heads.js ----
// Each part is an embedded parallel-array mesh plus a WebP colour texture (HEADTEX id). Hair, brows, lashes and
// beard cards are alpha-tested cut-outs; the skin is a baked head-only atlas with a matte finish.
function _b64bytes(s){const b=atob(s),u=new Uint8Array(b.length);for(let i=0;i<b.length;i++)u[i]=b.charCodeAt(i);return u}
const _headTextures={}
function headTexture(id){
 if(_headTextures[id])return _headTextures[id]
 const img=new Image(),tex=new T.Texture(img)
 tex.colorSpace=T.SRGBColorSpace;tex.flipY=false;tex.wrapS=tex.wrapT=T.ClampToEdgeWrapping;tex.anisotropy=8
 tex.userData.shared=true
 img.onload=()=>{
 tex.needsUpdate=true
 // A distant actor can already have switched to the low-detail rig.
 // Upload during load so approaching them won't stall on a batch of maps.
 renderer?.initTexture(tex)
 }
 img.src=HEADTEX[id]
 _headTextures[id]=tex
 return tex
}
function headModel(head,style,role){
 const rig=performanceRig(head,style,role)
 const parts=HEADS[style].parts
 for(const d of parts){
  const geo=new T.BufferGeometry()
  geo.setAttribute('position',new T.BufferAttribute(new Float32Array(_b64bytes(d.p).buffer),3))
  geo.setAttribute('normal',new T.BufferAttribute(new Float32Array(_b64bytes(d.n).buffer),3))
  geo.setAttribute('uv',new T.BufferAttribute(new Float32Array(_b64bytes(d.u).buffer),2))
  const raw=_b64bytes(d.x)
  geo.setIndex(new T.BufferAttribute(d.idx32?new Uint32Array(raw.buffer):new Uint16Array(raw.buffer),1))
  geo.computeBoundingSphere()
  const cut=d.a>0,k=d.k
  const mat=new T.MeshStandardMaterial({map:headTexture(d.m),roughness:d.r,metalness:d.mt,side:d.s?T.DoubleSide:T.FrontSide,
   alphaTest:cut?d.a:0,transparent:false,depthWrite:true})
  mat.userData.envK=k==='skin'?.52:k==='eyes'?.78:k==='beardfill'?.42:.46
  const mesh=new T.Mesh(geo,mat)
  mesh.castShadow=k==='skin'||k==='eyes'
  mesh.receiveShadow=k==='skin'||k==='beardfill'
  mesh.frustumCulled=false
  rig.bind(mesh,k)
  head.add(mesh)
 }
 if(!role)groom(head,style)
 return rig.update
}
function portrait(head,style,role){
 if(typeof HEADS!=='undefined'&&HEADS[style])return headModel(head,style,role)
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
 // Base mask volumes plus anatomical forms: brow ridge, lids over the eyeballs, cheekbones, lips, chin and creases.
 const nose=.014*g(0,.366,.125,.16)+.019*g(0,.462,.154,.052)+.004*g(0,.496,.085,.032)+.011*g(.155,.485,.092,.036)
 const mouth=.004*g(0,.618,.338,.056)+.004*g(0,.681,.26,.027)-.004*g(0,.719,.236,.032)
 const form=nose+mouth+.006*g(.45,.183,.41,.048)+.007*g(.59,.378,.32,.085)-.0066*eye+.007*g(0,.803,.4,.061)
  +.0052*g(.42,.176,.32,.034)
  +.0030*g(0,.192,.14,.036)
  -.0028*g(.155,.222,.08,.028)
  +.0072*g(.56,.435,.21,.056)
  -.0042*g(.60,.565,.19,.062)
  -.0020*g(.31,.555,.075,.05)
  -.0022*g(.20,.495,.05,.022)
  -.0022*g(0,.578,.055,.04)
  +.0062*g(0,.634,.20,.026)
  +.0072*g(0,.688,.17,.028)
  -.0032*g(0,.662,.22,.0095)
  -.0028*g(.175,.662,.07,.022)
  +.0062*g(0,.775,.19,.046)
  +.0022*g(.44,.333,.24,.03)
  +.0052*g(.44,.229,.32,.020)
  +.0028*g(.44,.300,.28,.014)
 z-=front*form
 y+=Math.min(0,cos(a))*(-j*.92)
 return [x,y,z]
 }
 const face=tailored(head,mat,112,100,sculpt)
 const {uv,position}=face.geometry.attributes
 let lastMouth=0
 const rest=position.array.slice()
 // Piecewise mapping: eyeballs align with px exactly (hw = px/.44), forehead spans hy..ey, crown spans ht..hy.
 // The back of the skull blends into the hair region of the same plate so no separate wig shell is needed.
 const F=FACE[style],hw=F.px/.44,hs=hw/.33
 const kn=[[0,F.ht],[.09,F.hy],[.264,F.ey],[.52,F.ey+(F.my-F.ey)*.69],[.66,F.my],[.95,F.cy],[1,F.cy+.012]]
 const vmap=v=>{for(let k=1;k<kn.length;k++)if(v<=kn[k][0]){const a=kn[k-1],b=kn[k];return a[1]+(b[1]-a[1])*(v-a[0])/(b[0]-a[0])}return kn[kn.length-1][1]}
 const bandEnd=Math.max(F.ht+.05,F.hy-.035)
 for(let i=0;i<uv.count;i++){
  const a=(uv.getX(i)-.5)*tau,v=1-uv.getY(i),q=sin(a),c=cos(a)
  const jaw=clamp((v-.601)/.332)
  const uF=F.mx+q*(hw-.061*hs*T.MathUtils.smoothstep(v,.366,.498)-.075*hs*jaw*jaw)
  const bn=1-T.MathUtils.smoothstep(c,-.36,.16)
  const uB=.5+q*hw
  const yB=F.ht+(bandEnd-F.ht)*clamp(v/.55)
  const yF=vmap(v),u=uF+(uB-uF)*bn,ym=yF+(yB-yF)*bn
  uv.setXY(i,ox+u*.5,1-oy-.5*clamp(ym,.004,.996))
 }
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
