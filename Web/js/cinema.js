'use strict'
// Image sources live in assets/tex and load as plain <img> elements so relative file:// paths work
// without the crossOrigin restrictions of THREE.ImageLoader.
const vault=new Map()
function loadTex(url,cs,repeat=true){
 const img=new Image(),tex=new T.Texture(img)
 tex.colorSpace=cs
 if(repeat)tex.wrapS=tex.wrapT=T.RepeatWrapping
 tex.anisotropy=8;tex.userData.shared=true
 img.onload=()=>{tex.needsUpdate=true}
 img.src=url
 return tex
}
// Weather drivers shared by character/prop materials: snow settles on up-facing surfaces in blizzards,
// wet darkens and glosses clothing near the lake or after wading.
const WEATHER={snow:{value:0},wet:{value:0}}
const SNOW_GLSL="float wHash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}\nfloat wNoise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(wHash(i),wHash(i+vec2(1.,0.)),f.x),mix(wHash(i+vec2(0.,1.)),wHash(i+vec2(1.,1.)),f.x),f.y);}\n"
function imageMap(id,decode=true){
 const key=id+(decode?'-rgb':'-raw')
 if(vault.has(key))return vault.get(key)
 const sky=id==='horizon'||id==='nightfall'
 const map=loadTex(artwork[id],decode?T.SRGBColorSpace:T.NoColorSpace,!sky)
 vault.set(key,map)
 return map
}
// Derived PBR maps from assets/pbr.js: n = tangent normal, o = ORM (AO / roughness / metallic).
function pbrTex(id,kind){
 const key='pbr-'+id+'-'+kind
 if(vault.has(key))return vault.get(key)
 const src=typeof PBR!=='undefined'&&PBR[id]?PBR[id][kind]:null
 if(!src)return null
 const tex=loadTex(src,T.NoColorSpace,true)
 vault.set(key,tex)
 return tex
}
// Attach the derived maps to a standard material. ORM drives roughness/metalness per pixel,
// so the scalar factors are raised to 1 unless the caller opts out.
function pbr(mat,id,{normal=.85,rough=true,metal=true,ao=true,env=.7}={}){
 const n=pbrTex(id,'n'),o=pbrTex(id,'o')
 if(n){mat.normalMap=n;mat.normalScale=new T.Vector2(normal,normal)}
 if(o){
  if(rough){mat.roughnessMap=o;mat.roughness=1}
  if(metal){mat.metalnessMap=o;mat.metalness=1}
  if(ao)mat.aoMap=o
 }
 mat.userData.envK=env
 mat.needsUpdate=true
 return mat
}
const filmVertex=`
 varying vec2 uv0;
 void main(){uv0=uv; gl_Position=vec4(position.xy,0.,1.);}
`
function cinema(gl){
 const hdr=gl.extensions.has('EXT_color_buffer_float')&&gl.capabilities.isWebGL2
 const main=new T.WebGLRenderTarget(1,1,{type:hdr?T.HalfFloatType:T.UnsignedByteType,depthTexture:new T.DepthTexture(1,1,T.UnsignedIntType),samples:hdr?2:0})
 const haze=[1,2].map(()=>new T.WebGLRenderTarget(1,1,{depthBuffer:false,type:main.texture.type}))
 const view=new T.OrthographicCamera(-1,1,1,-1,0,1),flat=new T.Scene()
 const quad=new T.Mesh(new T.PlaneGeometry(2,2));flat.add(quad)
 function pass(uniforms,shader){
 return new T.ShaderMaterial({depthTest:false,depthWrite:false,uniforms:Object.fromEntries(Object.entries(uniforms).map(([k,v])=>[k,{value:v}])),vertexShader:filmVertex,fragmentShader:'varying vec2 uv0;\n'+shader})
 }
 const blur=pass({source:null,axis:new T.Vector2(),first:false},`
 uniform sampler2D source; uniform vec2 axis;uniform bool first;
 vec3 sampleAt(float n){
 vec3 v=texture2D(source,uv0+axis*n).rgb;
 if(first)return min(v,vec3(3.5))*smoothstep(.21,1.45,dot(v,vec3(.29,.61,.10)));
 return v;
 }
 void main(){
 vec3 val=sampleAt(0.)*.20;
 for(int i=1;i<=4;i++){
 float s=float(i)*1.36;
 val+=(sampleAt(s)+sampleAt(-s))*(.18-.032*float(i));}
 gl_FragColor=vec4(val,1.);
 }`)
 const lens=pass({frame:main.texture,depth:main.depthTexture,bloom:haze[1].texture,inv:new T.Vector2(),sunPos:new T.Vector2(),power:1,indoor:false,frozen:false,hot:false,time:0,viewUp:new V(),tanX:1,tanY:1,focus:4,aperture:0,exposure:1,veilK:1},`
 uniform sampler2D frame,depth,bloom;
 uniform vec2 inv,sunPos;
 uniform float power,time,tanX,tanY,focus,aperture,exposure,veilK;uniform vec3 viewUp;
 uniform bool indoor,frozen,hot;
 float dist(vec2 uv){return .045/(1.-texture2D(depth,uv).x*.99992623);}
 float noise(vec2 p){return fract(52.982*fract(dot(p,vec2(.06711056,.00583715))));}
 void main(){
 vec2 uv=uv0;
 vec2 off=(uv-sunPos)*vec2(tanX,tanY);
 float glare=exp(-length(off)*5.);
 float z=dist(uv);
 vec3 lin=texture2D(frame,uv).rgb;
 vec3 b=texture2D(bloom,uv).rgb;
 // Thin-lens defocus. Reject foreground samples when blurring the background.
 float coc=min(10.,aperture*abs(1./max(z,.28)-1./focus));
 if(coc>.55){
 float theta=noise(gl_FragCoord.xy)*6.28;
 vec2 dir=vec2(cos(theta),sin(theta));float total=1.;
 vec3 sum=lin;
 for(int j=0;j<16;j++){
 dir=mat2(-.737,.675,-.675,-.737)*dir;
 vec2 st=uv+dir*inv*coc*sqrt((float(j)+.5)/16.);
 float w=smoothstep(-.04,.12,dist(st)-min(z,focus));
 sum+=texture2D(frame,st).rgb*w;total+=w;
 }
 lin=mix(lin,sum/total,smoothstep(.55,1.5,coc));
 }
 // Screen-space ambient occlusion from reconstructed view positions and derivative normals.
 if(z<46.){
  vec3 P0=vec3((uv*2.-1.)*vec2(tanX,tanY)*z,-z);
  vec3 N0=normalize(cross(dFdx(P0),dFdy(P0)));
  if(N0.z<0.)N0=-N0;
  if(N0.z>.12){
   vec3 std=abs(N0.y)<.92?vec3(0.,1.,0.):vec3(1.,0.,0.);
   vec3 T0=normalize(cross(std,N0)),B0=cross(N0,T0);
   float seed=noise(gl_FragCoord.xy)*6.28318;
   float occ=0.;
   float R=.36;
   for(int j=0;j<12;j++){
    float a=seed+float(j)*2.39996,rr=sqrt((float(j)+.5)/12.);
    vec3 dir=normalize(T0*cos(a)+B0*sin(a)+N0*.55);
    vec3 Ps=P0+dir*R*(.25+.75*rr);
    float zs=-Ps.z;
    vec2 suv=.5+.5*vec2(Ps.x/(tanX*zs),Ps.y/(tanY*zs));
    if(suv.x<.003||suv.x>.997||suv.y<.003||suv.y>.997)continue;
    float diff=zs-dist(suv);
    occ+=smoothstep(.004,.05,diff)*(1.-smoothstep(R*.7,R*1.6,diff));
   }
   lin*=1.-.46*(occ/12.)*(1.-smoothstep(24.,46.,z));
  }
 }
 if(!indoor){
 // Integrate light through the layer of windblown dust near the ground.
 float rayY=dot(viewUp,vec3((uv*2.-1.)*vec2(tanX,tanY),-1.));
 float height=rayY*z;
 float sky=1.-smoothstep(300.,390.,z);
 float drift=sin(time*.24+uv.x*12.+rayY*38.)*.14+sin(time*.21+uv.x*7.-rayY*27.)*.18;
 float veil=smoothstep(6.,72.,z)*exp(-max(0.,height)*.126)*sky*(.88+drift);
 float day=power;
 vec3 scatter=mix(vec3(.095,.17,.28),vec3(.58,.24,.062),day);
 scatter+=vec3(1.,.47,.102)*glare*day*1.4;
 if(frozen)scatter=vec3(.43,.55,.66);
 if(hot)scatter=vec3(1.2,.19,.034);
 lin=mix(lin,scatter,clamp(veil*(frozen?.72:.25)*veilK,0.,1.));
 float shaft=0.;
 if(power>0.01 && sunPos.x>-.2 && sunPos.x<1.2 && sunPos.y>-.1 && sunPos.y<1.3){
 vec2 d=(sunPos-uv)*.038;
 for(int i=0;i<12;i++){
 shaft+=texture2D(bloom,uv+d*(float(i)+noise(gl_FragCoord.xy))).r*(1.-float(i)*.067);
 }}
 lin+=vec3(1.,.52,.17)*power*(shaft*.009+glare*.014);
 }
 lin+=b*(indoor?.17:.122);
 // Luminance shoulder keeps detail in the sun and firelight.
 lin*=1.14*exposure;
 lin=lin*(1.+lin*.17)/(1.+lin*.94);
 lin=max(lin-vec3(.0046,.0028,.0013),vec3(0.));
 vec3 col=pow(lin,vec3(.465));
 float grey=dot(col,vec3(.23,.67,.1));
 col=mix(vec3(grey),col,1.096);
 col+=vec3(.01,.021,.035)*(1.-smoothstep(.04,.3,grey));
 col+=vec3(.032,.014,.005)*smoothstep(.52,1.,grey);
 col+=.014*(noise(gl_FragCoord.xy+floor(time*17.))-.5);
 gl_FragColor=vec4(col,1.);
 }`)
 const prepared=new WeakSet()
 let previous=0
 // Image-based lighting baked from the live sky shader (PMREM) whenever the sky state changes.
 let envSky=null,envScene=null,envRT=null,envPmrem=null,envKey='',envApplied=''
 function updateEnvironment(scene,env,inside){
  if(!env||!env.sky)return
  if(env.sky!==envSky){
   envSky=env.sky;envScene=new T.Scene()
   envScene.add(new T.Mesh(new T.SphereGeometry(1,48,24),envSky))
   envKey='';envApplied=''
   if(envRT){envRT.dispose();envRT=null}
  }
  if(env.key!==envKey){
   envKey=env.key
   if(!envPmrem)envPmrem=new T.PMREMGenerator(gl)
   const old=envRT
   envRT=envPmrem.fromScene(envScene,0,.1,10)
   if(old)old.dispose()
   envApplied=''
  }
  const tag=envKey+'|'+(inside?1:0)+'|'+(quality?1:0)
  if(tag!==envApplied||scene.environment!==envRT.texture){
   envApplied=tag;scene.environment=envRT.texture
   // Interior sets keep only a dim ambient probe; cloth and skin take less IBL than metal.
   const k=(inside?.34:1)*(quality?1:.9)
   scene.traverse(o=>{
    const m=o.material
    if(m&&m.isMeshStandardMaterial)m.envMapIntensity=(m.userData.envK??1)*k
   })
  }
 }
 function draw(scene,cam,t,day,weather,inside,veilK){
 const W=gl.domElement.width,H=gl.domElement.height
 const div=quality?4:7
 if(previous!==div||W!==main.width||H!==main.height){
 previous=div;main.samples=hdr&&quality?2:0;main.setSize(W,H)
 for(const rt of haze)rt.setSize(Math.ceil(W/div),Math.ceil(H/div))
 }
 if(realm?.scene===scene){
 realm.detail(cam);hero.detail(cam)
 for(const npc of team)if(npc.node.visible)npc.detail(cam)
 realm.contact()
 updateEnvironment(scene,realm.environment,!!inside)
 // Reuse world matrices across the main view, mirror and probe faces.
 if(realm.reflection&&quality||realm.monument){
 scene.updateMatrixWorld()
 const automatic=scene.matrixWorldAutoUpdate
 scene.matrixWorldAutoUpdate=false
 try{
 realm.monument?.reflect(gl,cam,t)
 realm.reflection?.update(gl,cam)
 }finally{scene.matrixWorldAutoUpdate=automatic}
 }
 }
 gl.setRenderTarget(main)
 // Prepare joint materials in the same HDR target and light configuration
 // as gameplay before a distant companion first switches to a close-up.
 if(!prepared.has(scene)){
 prepared.add(scene)
 gl.compile(scene,cam)
 }
 gl.render(scene,cam)
 quad.material=blur
 for(let i=0;i<2;i++){
 const p=blur.uniforms
 p.source.value=i===0?main.texture:haze[0].texture
 p.first.value=i===0
 p.axis.value.set(i?0:1/haze[0].width,i?1/haze[0].height:0)
 gl.setRenderTarget(haze[i]);gl.render(flat,view)
 }
 quad.material=lens
 const u=lens.uniforms
 u.inv.value.set(1/W,1/H);u.hot.value=weather==='triple';u.indoor.value=inside;u.frozen.value=weather==='snow';u.time.value=t;u.veilK.value=veilK??1
 const cfg=cam.userData
 u.focus.value=cfg.focus??1.66
 u.aperture.value=cfg.aperture??(quality?glassCam*8.6+clamp((3.45-zoom)*.95)*4.5:0)
 u.exposure.value=cfg.exposure??1
 const v=(weather==='triple'?new V(-.445,.322,1):weather==='inferno'?new V(0,.083,1):new V(-.281,weather==='dawn'?.053:day,-1)).normalize().transformDirection(cam.matrixWorldInverse)
 u.power.value=v.z>=0?0:clamp((day+.13)*3.8)
 v.applyMatrix4(cam.projectionMatrix);u.sunPos.value.set(.5+.5*v.x,.5+.5*v.y)
 u.tanY.value=Math.tan(cam.fov*Math.PI/360);u.tanX.value=u.tanY.value*cam.aspect
 const e=cam.matrixWorld.elements;u.viewUp.value.set(e[1],e[5],e[9])
 gl.setRenderTarget(null);gl.render(flat,view)
 }
 return draw
}
