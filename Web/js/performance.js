'use strict'
// Rest-pose landmarks in millimetres. Morph deltas stay in local space;
// Three applies the same targets in the shaded pass and the shadow pass.
function performanceRig(head,style,role){
 const [eyeX,eyeY,lipY]=[[35,15,-68],[33,13,-66],[36,14,-73],[33,15,-64]][style]
 const smooth=T.MathUtils.smoothstep
 // Per-role jaw width, chin drop, cheek width and nose projection in mm.
 // Warp all layers in the same space so the facial hair follows the skin.
 const sculpt={
 '0.2':[5,1,2,2],'0.3':[-3,-2,-2,-1],'1.1':[-5,4,-3,3],
 '2.1':[3,-2,3,2],'2.2':[1,5,-2,5],'2.3':[3,3,2,4],
 '3.1':[6,-3,3,-1],'3.2':[-5,4,-2,2],'3.3':[2,-3,4,1],
 '4.1':[-3,-2,2,4],'4.3':[5,4,3,-2],'5.2':[-3,-4,1,-1]
 }[c+'.'+style]
 const driven=[]
 let cheek,faceMesh
 // The exported beard shell contains geometry outside the jaw silhouette.
 // Rebuild the visible mask on the actual skin, including its morph weights.
 function fitWhiskers(mesh){
 const {geo,channels}=faceMesh,source=mesh.geometry
 const src=source.attributes.position,st=source.attributes.uv
 let top=0,bottom=0
 for(let i=1;i<src.count;i++){
 if(src.getY(i)>src.getY(top))top=i
 if(src.getY(i)<src.getY(bottom))bottom=i
 }
 const slope=(st.getY(top)-st.getY(bottom))/(src.getY(top)-src.getY(bottom))
 const {position:p,normal:n}=geo.attributes
 const points=[],normals=[],uv=[],indices=[],remap=new Map()
 const keys=[0,3,4],deltas=keys.map(()=>[])
 function vertex(i){
 if(remap.has(i))return remap.get(i)
 const j=remap.size
 remap.set(i,j)
 const x=p.getX(i),y=p.getY(i),z=p.getZ(i)
 const r=.00085+.00072*smooth(-y,.034,.076)
 points.push(x+r*n.getX(i),y+r*n.getY(i),z+r*n.getZ(i))
 normals.push(n.getX(i),n.getY(i),n.getZ(i))
 uv.push(.5+Math.atan2(x,Math.max(-z-.02,.012))/(.8*Math.PI),st.getY(top)+(y-src.getY(top))*slope)
 keys.forEach((key,k)=>{const d=channels[key];deltas[k].push(d[i*3],d[i*3+1],d[i*3+2])})
 return j
 }
 const idx=geo.index.array
 for(let i=0;i<idx.length;i+=3){
 const a=idx[i],b=idx[i+1],d=idx[i+2]
 const y=(p.getY(a)+p.getY(b)+p.getY(d))/3
 const z=(p.getZ(a)+p.getZ(b)+p.getZ(d))/3
 if(y>.017||y<-.119||z>-.034)continue
 indices.push(vertex(a),vertex(b),vertex(d))
 }
 const g=mesh.geometry=new T.BufferGeometry()
 source.dispose()
 g.setAttribute('position',new T.Float32BufferAttribute(points,3))
 g.setAttribute('normal',new T.Float32BufferAttribute(normals,3))
 g.setAttribute('uv',new T.Float32BufferAttribute(uv,2))
 g.setIndex(indices);g.morphTargetsRelative=true
 g.morphAttributes.position=deltas.map(a=>new T.Float32BufferAttribute(a,3))
 mesh.updateMorphTargets()
 driven.push({mesh,ids:keys})
 }
 // Bin skin triangles by height. For each beard root use the foremost
 // barycentric hit, including the same three speech deltas as its skin.
 function jawSurface(geo,channels){
 const pos=geo.attributes.position.array,idx=geo.index.array,rows=new Map()
 for(let i=0;i<idx.length;i+=3){
 const a=3*idx[i],b=3*idx[i+1],d=3*idx[i+2]
 const x=pos[a],y=pos[a+1],bx=pos[b]-x,by=pos[b+1]-y,dx=pos[d]-x,dy=pos[d+1]-y
 const det=bx*dy-by*dx
 if(Math.abs(det)<1e-12||y>.012||pos[a+2]>0)continue
 const tri={a,b,d,x,y,bx,by,dx,dy,det}
 for(let k=Math.floor(Math.min(y,y+by,y+dy)*200);k<=Math.floor(Math.max(y,y+by,y+dy)*200);k++){
 if(!rows.has(k))rows.set(k,[])
 rows.get(k).push(tri)
 }
 }
 return (px,py)=>{
 let z=0,weights
 for(const {a,b,d,x,y,bx,by,dx,dy,det} of rows.get(Math.floor(py*200))||[]){
 const v=((px-x)*dy-(py-y)*dx)/det,w=((py-y)*bx-(px-x)*by)/det,u=1-v-w
 if(Math.min(u,v,w)<-1e-5)continue
 const depth=pos[a+2]*u+pos[b+2]*v+pos[d+2]*w
 if(depth>=z)continue
 z=depth
 weights=(key,axis)=>{const f=channels[key];return f[a+axis]*u+f[b+axis]*v+f[d+axis]*w}
 }
 return weights?{z,weights}:null
 }
 }
 function bind(mesh,part){
 const g=mesh.geometry,m=mesh.material,p=g.attributes.position
 const skin=part==='skin',eyes=part==='eyes',brow=part==='brows',lashes=part==='lashes',hair=part==='hair'
 if(part==='beardfill'&&faceMesh)fitWhiskers(mesh)
 const beard=part.startsWith('beard')
 const buffers=[]
 function channel(i,x,y,z){
 const f=buffers[i]??=new Float32Array(p.count*3)
 f[3*j]=x*.001;f[3*j+1]=y*.001;f[3*j+2]=z*.001
 }
 let j
 if(part!=='beardfill'||!faceMesh){
 for(j=0;j<p.count;j++){
 const x=p.getX(j)*1000,y=p.getY(j)*1000,z=p.getZ(j)*1000
 const u=Math.abs(x),h=y-lipY,w=u-eyeX
 const front=smooth(-z,48,94)
 if(sculpt){
 const [width,drop,cheek,bridge]=sculpt
 const low=smooth(-y,17,87)*smooth(-z,-5,62)
 const side=smooth(u,10,63)
 const malar=smooth(-y,2,27)*(1-smooth(-y,29,66))*front
 const nose=front*(1-smooth(u,5,22))*smooth(-y,0,24)*(1-smooth(-y,34,52))
 p.setXYZ(j,(x+Math.sign(x)*side*(width*low+cheek*malar))*.001,(y-drop*low)*.001,(z-bridge*nose)*.001)
 }
 if(skin||beard||part==='mustache'){
 const hinge=smooth(-z,6,111)*smooth(-h,-1.2,2.2)*(1-smooth(u,25,75)*.7)
 const mouth=(1-smooth(u,10,32))*front
 channel(0,0,-10.5*hinge+1.02*mouth*Math.exp(-(((h-4)/6)**2)),hinge*2.1)
 const corner=Math.exp(-(((u-22)/13)**2+(h/11)**2))*front
 channel(3,Math.sign(x)*corner*2.6,corner*3.6,-corner*.62)
 const round=front*(1-smooth(Math.abs(h),5,17))*(1-smooth(u,12,31))
 channel(4,-x*.137*round,0,-round*2.9)
 }
 if(skin||lashes||brow){
 const ey=y-eyeY-.052*w
 const edge=front*(1-smooth(Math.abs(w),8,21))
 const lid=lashes?1:edge*(1-smooth(Math.abs(ey),6,14))
 channel(1,0,-ey*lid,-1.85*lid)
 const arch=brow?1:front*(1-smooth(Math.abs(u-34),13,44))*Math.exp(-(((ey-17)/11)**2))
 channel(2,-Math.sign(x)*arch*.58,arch*(3.2-.03*w),-arch*.73)
 }
 if(eyes){
 channel(5,-(z+91)*.125,0,(x-Math.sign(x)*eyeX)*.125)
 channel(1,0,-(y-eyeY)*.42,6.2)
 }
 if(part==='beardfall'){
 // Group the beard into locks, taper inward and break the straight edge.
 const tip=smooth(-y,89,229),lock=sin(.19*x+.041*y)
 p.setX(j,p.getX(j)*(1-.105*tip)+tip*(.0036*lock+.0015*cos(.087*y)))
 p.setY(j,p.getY(j)+tip*(.005*sin(x*.41)+.002*lock))
 p.setZ(j,p.getZ(j)-.011*smooth(-y,95,191)+tip*(.003*cos(x*.23)+.004*sin(y*.055)))
 }

 if(cheek&&(part==='beardfall'||part==='mustache')){
 const v=g.attributes.uv.getY(j),moustache=part==='mustache'
 // Draw the outer locks down and inward instead of flaring away from the jaw.
 const side=smooth(u,22,55)
 const px=p.getX(j)*(1-side*(moustache?.08:.34)*v)
 const py=p.getY(j),edge=-.098+.46*Math.abs(px)
 const loose=smooth(edge-py,0,.068)
 const hit=cheek(px,Math.max(edge,py))||cheek(px,Math.max(edge+.012,py))
 p.setX(j,px)
 if(hit){
 const gap=.0012+(moustache?.0023:.0037)*v
 const fall=loose*(1-.77*side)
 const base=hit.z-gap-.007*loose
 p.setZ(j,base+(p.getZ(j)-base)*fall)
 for(const key of [0,3,4])for(let axis=0;axis<3;axis++){
 const i=3*j+axis
 buffers[key][i]=T.MathUtils.lerp(hit.weights(key,axis),buffers[key][i],loose)
 }
 }
 }
 if(hair||part==='beardfall'){
 const f=hair?smooth(z,92,202)*smooth(-y,0,169):smooth(-y,98,211)
 channel(6,22*f,2*f,(hair?1:-1)*6*f)
 }
 }
 if(skin&&(style===1||style===2)){cheek=jawSurface(g,buffers);faceMesh={geo:g,channels:buffers}}
 if(sculpt&&skin||part==='beardfall'||part==='mustache')g.computeVertexNormals()
 g.computeBoundingSphere()
 const ids=[]
 g.morphTargetsRelative=true;g.morphAttributes.position=[]
 buffers.forEach((v,i)=>{if(v){ids.push(i);g.morphAttributes.position.push(new T.BufferAttribute(v,3))}})
 if(ids.length){mesh.updateMorphTargets();driven.push({mesh,ids})}else delete g.morphAttributes.position
 }
 if(skin){
 m.color.set(role==='delegate'?0x826e68:0xa0bec9)
 m.roughness=.68
 const F=FACE[style]
 m.onBeforeCompile=sh=>{
 sh.uniforms.atlas={value:imageMap('portraits')}
 sh.uniforms.beardShade={value:style===2?.56:0}
 sh.uniforms.landmark={value:new T.Vector4(eyeX,eyeY,lipY,F.px)}
 sh.uniforms.uvLandmark={value:new T.Vector4(style%2*.5+F.mx*.5,1-Math.floor(style/2)*.5-F.ey*.5,(F.my-F.ey)*.5,role==='delegate'?.0:.84)}
 sh.vertexShader='varying vec3 restFace;\n'+sh.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nrestFace=position*1000.;')
 sh.fragmentShader='uniform float beardShade;uniform vec4 landmark,uvLandmark;uniform sampler2D atlas;varying vec3 restFace;\n'+sh.fragmentShader.replace('#include <map_fragment>',`
 #include <map_fragment>
 vec3 pt=restFace;
 float x=abs(pt.x),y=pt.y-landmark.y,h=pt.y-landmark.z;
 vec2 eye=vec2(x-landmark.x,y);
 float socket=exp(-dot(eye*vec2(.044,.084),eye*vec2(.044,.084)));
 float side=1.-smoothstep(47.,79.,x);
 float mask=smoothstep(61.,97.,-pt.z)*side*(1.-smoothstep(49.,73.,y))*(1.-smoothstep(14.,30.,-h));
 vec2 st=uvLandmark.xy+vec2(-pt.x*landmark.w*.5/landmark.x,y*uvLandmark.z/(landmark.y-landmark.z));
 vec3 detail=texture2D(atlas,st).rgb;
 float browPatch=smoothstep(6.,14.,y)*(1.-smoothstep(26.,37.,y))*smoothstep(6.,21.,x);
 detail=mix(detail,texture2D(atlas,vec2(st.x,uvLandmark.y+.073)).rgb,browPatch);
 
 float keep=1.-smoothstep(.32,.73,socket);
 float lip=exp(-pow(abs(h)*.146,2.))*(1.-smoothstep(16.,25.,x));
 float crease=exp(-pow(abs(h)*.68,2.))*(1.-smoothstep(14.,24.,x));
 vec3 pigment=mix(diffuseColor.rgb,detail*vec3(.78,1.04,1.27),uvLandmark.w*mask*keep);
 float stubble=(1.-smoothstep(-66.,-38.,pt.y))*(1.-lip);
 pigment*=1.-.14*stubble;
 float beardZone=(1.-smoothstep(-64.,-43.,pt.y-.52*x))*(1.-smoothstep(-22.,2.,pt.y))*(1.-lip);
 pigment*=1.-beardZone*beardShade;
 pigment*=1.-.25*smoothstep(51.,79.,pt.y);
 float pores=fract(sin(dot(floor(pt.xy*2.13),vec2(12.989,78.23)))*43758.54)-.5;
 pigment*=1.+.27*pores*(1.-smoothstep(.23,1.,length(fwidth(pt))));
 pigment*=1.-mask*(.66*socket+.69*crease);
 pigment*=mix(vec3(1.),vec3(.87,.57,.58),lip*mask);
 diffuseColor.rgb=pigment;
 `).replace('#include <opaque_fragment>',`
 // A warm bounce in deep shade preserves the eye sockets in backlight.
 float shade=1.-smoothstep(.015,.19,dot(outgoingLight,vec3(.2126,.7152,.0722)));
 outgoingLight+=shade*diffuseColor.rgb*vec3(.155,.105,.086);
 outgoingLight+=diffuseColor.rgb*vec3(.29,.091,.045)*pow(1.-clamp(dot(normal,normalize(vViewPosition)),0.,1.),3.);
 #include <opaque_fragment>`)
 }
 }else if(eyes){m.roughness=.22;m.emissive.set(0x0e0b09);m.color.set(0xb5b6b9)}
 else if(lashes){m.alphaTest=Math.max(m.alphaTest,.8);m.color.set(0x57433f)}
 else if(hair||brow||beard||part==='mustache'){
 m.roughness=brow?.81:.68
 if(style===1)m.color.set(0xa7aba9)
 if(beard||brow||part==='mustache'){m.alphaTest=brow?.16:.205;m.alphaToCoverage=true}
 // Fade high-frequency strands before they shimmer at gameplay distances.
 m.onBeforeCompile=sh=>{
 sh.vertexShader='varying vec3 strandRoot;\n'+sh.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nstrandRoot=position*1000.;')
 sh.fragmentShader='varying vec3 strandRoot;\n'+sh.fragmentShader.replace('#include <map_fragment>',`
 #include <map_fragment>
 float across=${brow?'strandRoot.y-.42*abs(strandRoot.x)':hair?'atan(strandRoot.x,strandRoot.z)*78.+.12*strandRoot.y':'strandRoot.x+.14*strandRoot.y'};
 float root=mix(.54,1.,smoothstep(-9.,54.,-strandRoot.y));
 diffuseColor.rgb*=${brow?'0.88':hair?'0.90':'root*(.83+.13*sin(across*.53+strandRoot.y*.061))'};
 float strand=across*4.9+sin(across*.83)*2.;
 float fiber=.24*sin(strand)+.19*cos(strand*.451);
 diffuseColor.rgb*=1.+fiber*(1.-smoothstep(1.,6.,fwidth(strand)));
 `)
 }
 m.customProgramCacheKey=()=>brow?'archFiber':hair?'hairFiber':'beardFiber'
 }
 }
 let blinkAt=1.21+.38*style,last=-1,look=0,jaw=0,arch=0,round=0,smile=0,drift=0
 const v=new Float32Array(7)
 function update(t,dt,moving,voice,brow,cue,lean){
 if(t<last||t>blinkAt+.25)blinkAt=t+1.83+1.36*(1+sin(9.47*t+style))
 last=t
 const age=t-blinkAt
 v[1]=smooth(age,0,.067)*(1-smooth(age,.09,.212))
 const damp=(a,b,k)=>T.MathUtils.damp(a,b,k,dt)
 const ph=t*22+sin(t*5.8)+style
 v[0]=jaw=damp(jaw,voice*(.48+.33*sin(ph)+.153*cos(ph*1.61)),33)
 v[2]=arch=damp(arch,brow+.16*sin(2.1*t)+.12*jaw,10)
 v[3]=smile=damp(smile,(cue?.warmth||0)+.19*jaw,8)
 v[4]=round=damp(round,jaw*(.52+.48*sin(ph*.4)),18)
 v[5]=look=damp(look,(cue?.look||0)+.22*sin(2.88*Math.floor(t*1.35)+style),17)
 v[6]=drift=damp(drift,.34*sin(t*2.7)+moving*.38*sin(t*8.3)-lean,5)
 for(const {mesh,ids} of driven)for(let i=0;i<ids.length;i++)mesh.morphTargetInfluences[i]=v[ids[i]]
 }
 return {bind,update}
}
