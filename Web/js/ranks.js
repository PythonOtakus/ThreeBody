'use strict'
// One indexed body per LOD. The same per-person transform is used for the
// body, uniform, and face, keeping a formation cheap as the camera moves.
function ranks(scene,level,surface){
 const qin=level===3,figures=[],timer={value:0},cheer={value:0}
 function material(map,color){
 const m=pbr(new T.MeshStandardMaterial({map:imageMap(map),color,roughness:.77,side:T.DoubleSide}),map,{normal:map==='portraits'?.45:.8,rough:false,env:map==='portraits'?.4:.5})
 m.onBeforeCompile=shader=>{
 shader.uniforms.pulse=timer
 shader.vertexShader='uniform float pulse;\n'+shader.vertexShader.replace('#include <begin_vertex>',`
 #include <begin_vertex>
 float id=instanceMatrix[3].x*7.3+instanceMatrix[3].z;
 float breath=sin(id+pulse*1.7);
 float turn=smoothstep(1.50,1.594,position.y)*(.224*sin(id*2.)+.089*sin(.68*pulse+id));
 float dip=smoothstep(1.47,1.60,position.y)*(.055*sin(id*3.3+pulse*1.31)+.044*sin(id*.71+pulse*.54));
 transformed.yz=mat2(cos(dip),sin(dip),-sin(dip),cos(dip))*(transformed.yz-vec2(1.52,0.))+vec2(1.52,0.);
 transformed.xz=mat2(cos(turn),sin(turn),-sin(turn),cos(turn))*transformed.xz;
 transformed.y+=smoothstep(.83,1.72,position.y)*.009*breath;
 transformed.x+=smoothstep(.55,1.7,position.y)*.011*sin(id+pulse*.96);
 `)
 }
 return m
 }
 const uniforms=material(qin?'armour':'regalia',qin?0xbfc9d6:0xc3bab0),faces=material('portraits',0xdeb99d)
 varyFaces(faces)
 if(!qin){
 const fabric=uniforms.onBeforeCompile
 uniforms.customProgramCacheKey=()=>'spectators'
 uniforms.onBeforeCompile=shader=>{
 fabric(shader)
 shader.uniforms.cheer=cheer
 shader.vertexShader='attribute float hand;uniform float cheer;\n'+shader.vertexShader.replace('#include <beginnormal_vertex>',`
 #include <beginnormal_vertex>
 float person=sin(instanceMatrix[3].x*29.+instanceMatrix[3].z*17.);
 float reach=max(0.,hand)*smoothstep(.08+.056*person,.29+.074*person,cheer);
 float angle=reach*(2.69+.13*person+.116*sin(pulse*4.+person));
 mat2 arc=mat2(cos(angle),sin(angle),-sin(angle),cos(angle));
 objectNormal.yz=arc*objectNormal.yz;
 `).replace('#include <begin_vertex>',`
 #include <begin_vertex>
 transformed.yz=arc*(transformed.yz-vec2(1.425,0.))+vec2(1.425,0.);
 transformed.x+=sign(position.x)*reach*max(0.,1.49-position.y)*(.21+.11*person);
 `)
 }
 }
 const face=rankMask()
 const dummy=new T.Object3D()
 for(let j=0;j<57;j++)for(let i=0;i<100;i++){
 const x=(i-49.5)*1.1,z=10-j*1.02
 if(Math.abs(x)<4.9||qin&&z<-34)continue
 const y=surface(x,z),d=new T.Object3D(),p=(i*31+j*47)%113
 d.position.set(x,y,z);d.rotation.y=(qin?.06:.25)*sin(p)
 d.scale.set(.97+.106*sin(p*7),.963+.053*cos(p*8),.994+.072*sin(1.23*p));d.updateMatrix()
 const tint=new T.Color().setHSL(.05+.57*(p%3===0),.09+(qin?.1:.26),.56+.31*Math.abs(cos(p)))
 figures.push({x,z,matrix:d.matrix,tint})
 if(qin&&i%4===0){
 figures.at(-1).flag={color:new T.Color(i%16?0x211c1c:0xc6c0af),y}
 }
 }

 function pool(geometry,material,limit,shadow){
 const m=new T.InstancedMesh(geometry,material,limit)
 m.castShadow=shadow;m.receiveShadow=true;m.frustumCulled=false;scene.add(m)
 m.instanceMatrix.setUsage(T.DynamicDrawUsage)
 return m
 }
 const operation={value:-1}
 const banner=new T.MeshStandardMaterial({color:0xffffff,roughness:.89})
 banner.onBeforeCompile=sh=>{
 sh.uniforms.tick=timer;sh.uniforms.operation=operation
 sh.vertexShader='varying float ripple;uniform float tick,operation;\n'+sh.vertexShader.replace('#include <begin_vertex>',`
 #include <begin_vertex>
 vec3 base=instanceMatrix[3].xyz;
 float wave=sin(tick*8.+base.x*.85+base.z*1.25);
 ripple=step(.0,operation)*smoothstep(.0,.39,operation+.24-.009*abs(base.x))*wave;
 transformed.z+=(position.x+.5)*(.86*sin(tick*2.7+base.x+position.x*5.+position.y)+ripple*4.);
 transformed.y+=ripple*(position.x+.5)*.56;
 `)
 sh.fragmentShader='varying float ripple;\n'+sh.fragmentShader.replace('#include <opaque_fragment>',`
 outgoingLight=mix(outgoingLight,vec3(.81,.706,.49),smoothstep(.09,.85,ripple));
 outgoingLight*=1.-.95*smoothstep(.02,.77,-ripple);
 #include <opaque_fragment>`)
 }
 const poles=qin?pool(forms.cyl,paint(0x4c4135),1500,false):null
 const cloth=qin?pool(new T.BoxGeometry(1,1,1,5,2,1),banner,1500,false):null
 const distant=pool(rankGeometry(qin,false),uniforms,figures.length,false),close=pool(rankGeometry(qin,true),uniforms,850,true),heads=pool(face,faces,850,false)
 const middle=pool(rankGeometry(qin,false,true),uniforms,figures.length,false)
 const view=new T.Frustum(),vp=new T.Matrix4(),lastQ=new T.Quaternion()
 let lastX=-999,lastZ=-999,lastCamX=-999,lastCamZ=-999
 return (t,p,cam)=>{
 timer.value=t;cheer.value=doing==='depart'?time/8.18:0;operation.value=doing==='compute'?time/4:-1
 const e=cam.position
 if(Math.abs(lastX-p.x)+Math.abs(lastZ-p.z)+Math.abs(lastCamX-e.x)+Math.abs(lastCamZ-e.z)<.24&&Math.abs(cam.quaternion.dot(lastQ))>.99995&&cam.fov===vp.userFOV)return
 lastQ.copy(cam.quaternion);vp.userFOV=cam.fov
 view.setFromProjectionMatrix(vp.multiplyMatrices(cam.projectionMatrix,cam.matrixWorldInverse))
 lastX=p.x;lastZ=p.z;lastCamX=e.x;lastCamZ=e.z
 const dx=e.x-p.x,dz=e.z-p.z,L=dx*dx+dz*dz+.001
 function hidden(x,z){
 const a=x-p.x,b=z-p.z,f=clamp((a*dx+b*dz)/L)
 return (a-f*dx)**2+(b-f*dz)**2<.51
 }
 if(qin)poles.count=cloth.count=0
 middle.count=distant.count=close.count=heads.count=0
 next:for(const f of figures){
 const d2=(e.x-f.x)**2+(e.z-f.z)**2
 const near=d2<(quality?109:64)
 if(!near||d2>29){
 for(const plane of view.planes){
 const n=plane.normal
 if(n.x*f.x+n.y*(f.matrix.elements[13]+1.21)+n.z*f.z+plane.constant < (near?-4.1:-2.68))continue next
 }}
 if(d2<.13)continue
 if(near&&hidden(f.x,f.z))continue
 if(f.flag){
 const {color,y}=f.flag
 dummy.position.set(f.x+.24,y+1.29,f.z-.195);dummy.scale.set(.018,2.26,.018);dummy.updateMatrix()
 poles.setMatrixAt(poles.count++,dummy.matrix)
 dummy.position.set(f.x+.457,y+2.247,f.z-.195);dummy.scale.set(.43,.305,.025);dummy.updateMatrix()
 cloth.setMatrixAt(cloth.count,dummy.matrix);cloth.setColorAt(cloth.count++,color)
 }
 const inst=near?close:d2<(quality?640:265)?middle:distant
 inst.setMatrixAt(inst.count,f.matrix);inst.setColorAt(inst.count++,f.tint)
 if(near)heads.setMatrixAt(heads.count++,f.matrix)
 }
 for(const m of [distant,middle,close,heads,poles,cloth]){
 if(!m)continue
 m.instanceMatrix.needsUpdate=true
 if(m.instanceColor)m.instanceColor.needsUpdate=true
 }
 }
}

 function rankGeometry(qin,near,mid=false){
 const points=[],uv=[],index=[],hands=[]
 let hand=0
 const n=near?12:mid?8:5
 const dark=qin?islands[2]:pattern[1],coat=qin?islands[1]:pattern[1],trim=qin?islands[3]:pattern[3]
 function add(profile,rect,steps=n){
 const start=points.length/3
 for(let j=0;j<profile.length;j++){
 const [y,rx,rz,x=0,z=0]=profile[j],v=j/(profile.length-1)
 for(let i=0;i<=steps;i++){
 const u=i/steps,a=u*tau,b=start+j*(steps+1)+i
 points.push(x+sin(a)*rx,y,z+cos(a)*rz);hands.push(hand)
 uv.push(rect[0]+u*(rect[2]-rect[0]),1-rect[1]-v*(rect[3]-rect[1]))
 if(i<steps&&j>0)index.push(b-steps-1,b,b+1,b+1,b-steps,b-steps-1)
 }}
 }
 for(let s of [-1,1]){
 hand=-1
 const x=s*.114
 if(near){
 add([[.77,.088,.096,x],[.58,.085,.089,x],[.47,.071,.083,x,-.016],[.408,.067,.081,x],[.25,.065,.069,x,.016],[.09,.049,.054,x]],dark)
 add([[.408,.071,.084,x],[.381,.071,.084,x]],trim)
 }else add([[.73,.085,.086,x],[.36,.069,.084,x],[.056,.05,.052,x]],dark)
 if(near){
 add([[.128,.055,.061,x],[.078,.056,.137,x,-.063],[.01,.057,.144,x,-.061],[.007,0,0,x]],dark)
 hand=1
 add([[1.53,0,0,.18*s],[1.505,.073,.082,.196*s],[1.454,.091,.115,.211*s],[1.341,.083,.092,.23*s],[1.19,.065,.068,.25*s,-.012]],coat)
 add([[1.384,.09,.106,.224*s],[1.36,.09,.106,.224*s]],trim)
 if(qin){
 // Overlapping pauldrons flare away from the upper arm.
 for(let j=0;j<3;j++){
 const y=1.498-j*.052,x=s*(.203+j*.014)
 add([[y,.074,.091,x],[y-.051,.102,.121,x+s*.01],[y-.064,.104,.122,x+s*.011]],coat,9)
 add([[y-.051,.103,.121,x+s*.01],[y-.065,.105,.123,x+s*.011]],trim,9)
 }
 add([[1.171,.073,.08,.251*s,-.035],[1.117,.066,.079,.254*s,-.073],[.978,.049,.056,.245*s,-.15]],coat,8)
 add([[.972,.05,.055,.244*s,-.153],[.948,.048,.053,.243*s,-.156]],trim,8)
 add([[.947,.039,.047,.24*s,-.166],[.892,.041,.043,.24*s,-.182],[.856,.022,.035,.24*s,-.176],[.854,0,0,.24*s,-.174]],dark,8)
 }
 add([[1.216,.07,.075,.25*s,-.011],[1.064,.059,.071,.251*s,-.092],[.96,.04,.043,.241*s,-.16],[.895,.037,.034,.234*s,-.168],[.87,0,0,.234*s,-.168]],dark)
 }else {
 if(mid)add([[.123,.058,.071,x],[.067,.063,.138,x,-.057],[.01,.061,.132,x,-.061]],dark)
 hand=1
 if(mid)add([[1.493,.067,.079,.191*s],[1.405,.104,.112,.222*s],[1.319,.095,.112,.246*s]],coat)
 add([[1.51,.07,.075,.185*s],[1.13,.075,.079,.242*s],[.88,.043,.045,.23*s,-.16]],dark)}
 hand=0
 }
 add([[1.56,.098,.091],[1.475,.211,.143],[1.33,.198,.146],[1.12,.158,.127],[1.01,.187,.155],[qin?.683:.43,.226,.185]],coat)
 if(near){
 add([[1.163,.176,.151],[1.066,.191,.155]],trim)
 if(qin){
 add([[1.158,.18,.153],[1.137,.184,.156]],dark)
 add([[1.025,.194,.165],[.93,.218,.171],[.914,.224,.181]],coat)
 add([[.709,.229,.187],[.682,.23,.187]],trim)
 add([[1.445,.213,.152],[1.414,.214,.154]],dark)
 for(const s of [-1,1]){
 add([[1.464,.026,.068,s*.119,.112],[1.335,.019,.066,s*.093,.113],[1.15,.017,.054,s*.067,.1]],dark,5)
 add([[1.111,.047,.033,s*.13,.119],[1.076,.046,.033,s*.13,.119]],trim,6)
 }
 }
 }
 if(near){
 add([[1.786,0,0],[1.76,.078,.095],[1.685,.088,.102,0,.009],[1.622,.082,.091,0,.006],[1.559,.067,.078,0,.014],[1.495,.076,.081]],dark)
 add([[1.579,.092,.094],[1.535,.139,.12],[1.481,.163,.138]],trim)
 if(qin){
 // Separate the nape guard and cheek pieces from the helmet bowl.
 add([[1.711,.103,.062,0,.059],[1.642,.098,.055,0,.073],[1.59,.087,.049,0,.088],[1.572,.076,.033,0,.102]],coat)
 for(const s of [-1,1])add([[1.706,.031,.076,s*.086,.01],[1.628,.026,.061,s*.086,-.005],[1.597,.022,.041,s*.08,-.028]],dark,6)
 }
 }else add([[1.794,0,0],[1.752,.092,.104],[1.552,.085,.073],[1.485,.082,.082]],dark)
 if(mid){
 add([[1.159,.176,.15],[1.072,.19,.155]],trim)
 add([[1.587,.088,.101],[1.506,.144,.124]],trim)
 if(qin){
 add([[1.88,.028,.034,0,.072],[1.847,.044,.071,0,.078],[1.788,.029,.036,0,.043]],dark)
 add([[1.822,.023,.036],[1.779,.089,.102],[1.721,.11,.126],[1.704,.111,.124]],coat)
 }else add([[1.834,.025,.036],[1.754,.092,.107]],dark)
 }
 if(near&&qin){
 add([[1.884,.011,.02,0,.119],[1.874,.044,.07,0,.089],[1.85,.046,.06,0,.071],[1.832,.024,.025,0,.048]],dark,8)
 add([[1.85,.031,.031,0,.042],[1.809,.033,.034,0,.04]],trim,8)
 add([[1.826,0,0],[1.805,.063,.072],[1.779,.089,.102],[1.735,.104,.119],[1.718,.109,.125]],coat)
 add([[1.743,.105,.122],[1.717,.112,.13],[1.71,.108,.124]],trim)
 add([[1.81,.013,.079],[1.769,.012,.113],[1.735,.012,.124]],trim,6)
 }else if(near)add([[1.837,.022,.026],[1.795,.07,.084],[1.73,.092,.112]],dark)
 const geo=new T.BufferGeometry()
 geo.setAttribute('position',new T.Float32BufferAttribute(points,3))
 geo.setAttribute('uv',new T.Float32BufferAttribute(uv,2))
 geo.setAttribute('hand',new T.Float32BufferAttribute(hands,1))
 geo.setIndex(index);geo.computeVertexNormals()
 return geo
 }

// Pick a tile from a stable actor identity even while LOD buckets reorder.
function varyFaces(mat,lane=false){
 const base=mat.onBeforeCompile
 mat.customProgramCacheKey=()=>lane?'lane-portrait':'formation-portrait'
 mat.onBeforeCompile=shader=>{
 base.call(mat,shader)
 shader.vertexShader=(lane?'attribute float identity;\n':'')+shader.vertexShader.replace('#include <uv_vertex>',`
 #include <uv_vertex>
 float tile=${lane?'identity':'floor(4.*fract(dot(instanceMatrix[3].xz,vec2(.381966,.7243))))'};
 vec2 offset=vec2(mod(tile,2.)-1.,1.-floor(tile*.5))*.5;
 vMapUv+=offset;
 #ifdef USE_NORMALMAP
 vNormalMapUv+=offset;
 #endif
 `)
 }
}
function rankMask(){
 const face=new T.PlaneGeometry(1,1,20,16),a=face.attributes
 for(let i=0;i<a.position.count;i++){
 const u=a.uv.getX(i),v=1-a.uv.getY(i),b=(u-.5)*2.6
 const chin=clamp((v-.7)*3)
 const socket=Math.exp(-(((Math.abs(b)-.41)/.21)**2+((v-.36)/.095)**2))
 const ridge=Math.exp(-((b*b*26+(v-.46)**2*38)))
 const lips=Math.exp(-((b*b*9+(v-.72)**2*212)))
 a.position.setXYZ(i,-sin(b)*(.08-.023*chin),1.731-.173*v,-.066-.068*cos(b)-.019*ridge+.006*socket-.005*lips)
 a.uv.setXY(i,.75+.201*sin(b),.486-v*.465)
 }
 face.computeVertexNormals()
 return face
}
