'use strict'
// Dry, wind-bent timber. A single indexed mesh carries all the limbs of each tree.
function winterTrees(scene,ground,random,objects){
 const bark=relief('rock');bark.color.set(0x695140);bark.roughness=.98
 const tree=group(scene)
 for(const [x,z,h] of [[-4.3,20,4.9],[6.7,57,4.1],[-14,47,5.45],[-7.1,65,1.9],[14,46,2.7],[28,3,6.4],[-31,31,4],[8,3,3.25],[-8,-15,2.5]]){
 const base=new V(x,ground(x,z)-.21,z)
 objects.push([x,z,h*.045])
 function limb(at,heading,len,width,order){
 const n=order>1?6:4
 let pos=at.clone(),v=heading.clone().normalize()
 for(let i=0;i<n;i++){
 const p=i/n
 v.add(new V((random()-.36)*.52,(random()-.33)*.44,(random()-.5)*.49)).normalize()
 const dest=pos.clone().addScaledVector(v,len/n)
 const delta=dest.clone().sub(pos),r=width*(1-.69*p)
 const branch=tube(tree,bark,...pos.clone().lerp(dest,.5).toArray(),r,delta.length()+r*.86,'tusk')
 branch.quaternion.setFromUnitVectors(new V(0,1,0),delta.normalize())
 if(order>0&&i>=2&&(i%2===0||order>=3)){
 const side=(i%2===1?1:-1)*(random()>.5?1:-1)
 const fork=v.clone().add(new V(side*(.55+random()*1.05),random()-.62,(random()-.5)*2))
 limb(dest,fork,len*(.32+random()*.34),r*.61,order-1)
 }
 pos=dest
 }
 }
 limb(base,new V(-.42+random()*.49,1,0),h,.043*h,3)
 for(let i=0;i<6;i++)limb(base.clone().add(new V(0,.48,0)),new V(cos(i),-.61,sin(i)),h*.265,h*.022,0)
 }
 batch(tree)
}
function escarpments(scene,ground,random,mat){
 const geo=new T.IcosahedronGeometry(1,5),a=geo.attributes.position
 for(let j=0;j<a.count;j++){
 const x=a.getX(j),y=a.getY(j),z=a.getZ(j)
 const r=1+.073*sin(x*7+z*8+y*11)+.051*sin(23*z+15*y)*cos(x*17)+.019*sin(x*188+z*83+y*29)
 a.setXYZ(j,x*r+y*.31,y*r*.89+.1*sin(y*11+x*2)+.11*x,z*r)
 }
 geo.computeVertexNormals()
 const m=new T.InstancedMesh(geo,mat,300),dummy=new T.Object3D()
 let id=0
 for(let j=0;j<30;j++){
 const s=j%2===0?-1:1,z=74-j*3.9+random()*4
 const x=(j<6?13+random()*10:28+random()*17)*s
 for(let i=0;i<10;i++){
 const r=(.5+random()*1.6)*(1-i*.079)*(j<6?1.56:3.4)
 let px=x+random()*11-5,pz=z+random()*11-5
 if(pz<27&&Math.abs(px)<48)px=s*(49+i*.72)
 dummy.position.set(px,ground(px,pz)+r*.16,pz)
 dummy.rotation.set(random()*.48,random()*2,.44*random()-.22)
 dummy.scale.set(r*(.91+random()),r*(.4+random()*.83),r*1.3)
 dummy.updateMatrix();m.setMatrixAt(id++,dummy.matrix)
 }
 }
 m.castShadow=m.receiveShadow=true;scene.add(m)
}
// Depth-tested world-space dust sheets. Offset the billows by the prevailing wind.
function spindrift(scene,random){
 const geo=new T.PlaneGeometry(1,1)
 const uniforms={tick:{value:0},day:{value:1},ice:{value:0}}
 const dust=new T.ShaderMaterial({uniforms,transparent:true,depthWrite:false,side:T.DoubleSide,
 vertexShader:`varying vec2 st;varying vec3 wp; varying float depth;
 void main(){st=uv;vec4 w=modelMatrix*instanceMatrix*vec4(position,1.);wp=w.xyz;
 vec4 view=viewMatrix*w;depth=-view.z;gl_Position=projectionMatrix*view;}`,
 fragmentShader:`
 varying vec2 st;varying vec3 wp;varying float depth;uniform float tick,day,ice;
 float hash(vec2 p){vec3 r=fract(p.xyx*.1031);r+=dot(r,r.yzx+33.33);return fract((r.x+r.y)*r.z);}
 float noise(vec2 p){vec2 i=floor(p),u=fract(p);u=u*u*(3.-2.*u);
 return mix(mix(hash(i),hash(i+vec2(1.,0.)),u.x),mix(hash(i+vec2(0.,1.)),hash(i+1.),u.x),u.y);}
 void main(){
 vec2 p=vec2(wp.x*.29+wp.z*.19-tick*(.46+ice),wp.y*1.3+wp.z*.4);
 float n=noise(p)*.63+noise(p*2.32+tick*.11)*.23+noise(p*5.13)*.14;
 float m=smoothstep(.29,.8,n)*smoothstep(2.,11.,depth)*(1.-smoothstep(.05,.5,length(st-.5)));
 vec3 color=mix(vec3(.17,.25,.44),vec3(.92,.47,.15),day);
 gl_FragColor=vec4(mix(color,vec3(.53,.64,.78),ice),m*(.25+.49*ice));
 }`})
 const field=new T.InstancedMesh(geo,dust,86),stamp=new T.Object3D()
 for(let i=0;i<86;i++){
 const x=(random()-.5)*100,z=78-random()*137
 stamp.position.set(x,terrainY(x,z)+.62+random()*1.49,z)
 stamp.scale.set(12+random()*36,1.6+random()*6,1);stamp.rotation.y=(random()-.5)*2.2
 stamp.updateMatrix();field.setMatrixAt(i,stamp.matrix)
 }
 scene.add(field)
 return (t,k,snow)=>{uniforms.tick.value=t;uniforms.day.value=k;uniforms.ice.value=snow?1:0}
}
function firelight(scene,lamps){
 const geo=new T.BufferGeometry(),p=[],seeds=[],sizes=[]
 if(!lamps.length)return ()=>{}
 for(let i=0;i<lamps.length;i++){
 const a=lamps[i].position
 const {size,style}=lamps[i].userData
 for(let j=0;j<(style==='torch'?12:34);j++){p.push(a.x,a.y,a.z);seeds.push(Math.random(),Math.random(),Math.random());sizes.push(size,style==='signal'?1:0)}
 }
 geo.setAttribute('kind',new T.Float32BufferAttribute(sizes,2))
 geo.setAttribute('position',new T.Float32BufferAttribute(p,3));geo.setAttribute('seed',new T.Float32BufferAttribute(seeds,3))
 const mat=new T.ShaderMaterial({transparent:true,depthWrite:false,blending:T.AdditiveBlending,uniforms:{tick:{value:0},wind:{value:0},signal:{value:0}},
 vertexShader:`uniform float tick,wind,signal;attribute vec2 kind;attribute vec3 seed;varying float intensity;
 void main(){
 float life=fract(tick*(.38+seed.y*.37)+seed.x);
 float a=seed.z*38.+life*(4.+seed.x*6.);
 vec3 pos=position+kind.x*vec3((seed.z-.5)*.24+life*life*wind*.72+.059*sin(a),.16+life*(.88+seed.y*.99),.114*sin(seed.y*13.+life*3.)+.04*cos(a));
 vec4 v=modelViewMatrix*vec4(pos,1.);
 gl_Position=projectionMatrix*v;
 gl_PointSize=clamp(17./max(1.,-v.z),1.,7.);
 intensity=mix(1.,signal,kind.y)*smoothstep(.0,.16,life)*(1.-life)*(1.-smoothstep(8.,33.,-v.z));
 }`,fragmentShader:`varying float intensity;
 void main(){gl_FragColor=vec4(2.3,.57,.046,intensity*(1.-smoothstep(.06,.51,length(gl_PointCoord-.5))));}`})
 const sparks=new T.Points(geo,mat);scene.add(sparks)
 return (t,wind,signal)=>{mat.uniforms.tick.value=t;mat.uniforms.wind.value=wind;mat.uniforms.signal.value=signal}
}
