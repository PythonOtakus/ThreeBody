'use strict'
function standards(root,anchors){
 const cloth=pbr(new T.MeshStandardMaterial({map:imageMap('mantle'),side:T.DoubleSide,color:0xd19b7d,roughness:.92}),'mantle',{normal:.75,metal:false,rough:false,env:.45})
 const flags=[]
 for(const [x,h,z,span,length] of anchors){
 const size=span/2
 rod(root,gold,[x-size-.14,h,z],[x+size+.14,h,z],.039)
 for(let dx of [-1,1])ball(root,gold,x+(size+.14)*dx,h,z,.082,.082,.082)
 const fabric=new T.PlaneGeometry(span,length,10,24)
 const m=piece(root,fabric,cloth,x,h,z,1,1,1)
 m.castShadow=false;m.frustumCulled=false
 flags.push({m,span,length})
 }
 return t=>{
 flags.forEach(({m,span,length},id)=>{
 const p=m.geometry.attributes.position
 for(let i=0;i<p.count;i++){
 const y=Math.floor(i/11)/24,u=i%11/10-.5
 const a=t*2.2+id*.1+u*3-y*6
 p.setXYZ(i,span*u+span*y*y*(.23+.2*sin(a)),-length*y+y*y*(.13*cos(17*u)+.25*sin(a)+.14*sin(31*i)),.045*cos(19*u)+y*(.21*sin(a)+.18*cos(11*u-y*8+t*1.8)))
 }
 p.needsUpdate=true;m.geometry.computeVertexNormals()
 })
 }
}
function throneRoom(scene,city,level,brass,wall,fire){
 const mat=pbr(new T.MeshStandardMaterial({map:imageMap('mantle'),color:0xae7e65,roughness:.86}),'mantle',{normal:.7,metal:false,rough:false,env:.4})
 block(city,mat,0,.042,-.12,4.68,.018,31)
  block(city,brass,0,6.1,-22.4,10.4,10.4,.46)
 for(let side of [-1,1]){
 for(let i=0;i<5;i++)block(city,brass,side*(1.55+i*.34),2.41+.3*i,-19.7, .36,3.5+.63*i,.57)
 for(let z of [-14,8]){
 let x=side*3.68
 const pot=group(city,x,0,z)
 for(let i=0;i<3;i++){
 const a=i*tau/3
 rod(pot,brass,[.28*cos(a),.66,.28*sin(a)],[.52*cos(a),.02,.52*sin(a)],.076)}
 ball(pot,brass,0,.83,0,.63,.414,.63)
 tube(pot,brass,0,.975,0,.63,.36)
 tube(pot,gold,0,1.13,0,.663,.042)
 for(let sign of [-1,1]){
 const ear=piece(pot,new T.TorusGeometry(.137,.033,8,24),gold,sign*.608,1.13,0,.8,1.44,1);ear.rotation.y=Math.PI/2}
 fire(x,z,1.14,'bowl')
 }
 }
 const light=new T.SpotLight(0xffe9c2,1500,23,.435,.62,1.75)
 light.position.set(1,11.4,-10.7);light.target.position.set(-1,.05,-6.6)
 light.castShadow=true;light.shadow.mapSize.set(1024,1024);light.shadow.bias=-.0006;light.shadow.normalBias=.02;light.shadow.camera.near=.5;light.shadow.camera.far=28
 scene.add(light,light.target)
 const shaft=new T.Mesh(new T.CylinderGeometry(1,3.25,12,36,1,true),new T.ShaderMaterial({
 transparent:true,depthWrite:false,blending:T.AdditiveBlending,
 vertexShader:`varying vec3 n,v;varying vec2 st;
 void main(){n=normalMatrix*normal;v=(modelViewMatrix*vec4(position,1.)).xyz;st=uv;gl_Position=projectionMatrix*vec4(v,1.);}`,
 fragmentShader:`varying vec3 n,v;varying vec2 st;
 void main(){float light=abs(dot(normalize(n),normalize(v)));
 gl_FragColor=vec4(vec3(.95,.78,.57),.084*light*light*smoothstep(.04,.58,st.y));}`}))
 shaft.position.set(.06,5.93,-8.75);shaft.quaternion.setFromUnitVectors(new V(0,1,0),new V(2,11.4,-4.1).normalize());scene.add(shaft)
}
function reflections(clock,sun){
 return new T.ShaderMaterial({uniforms:{clock,sun,horizon:{value:imageMap('horizon')},sky:{value:imageMap('nightfall')}},
 vertexShader:`varying vec3 point; void main(){point=(modelMatrix*vec4(position,1.)).xyz;
 gl_Position=projectionMatrix*viewMatrix*vec4(point,1.);}`,
 fragmentShader:`
 uniform sampler2D reflectedScene;uniform mat4 mirrorVP;uniform float reflectance;
 uniform float frost,speed;uniform vec2 foot;
 uniform vec4 rings[6],steps[4];
 vec3 ring(vec2 point,vec4 impact,float now){
 if(impact.w<.01)return vec3(0.);
 float age=now-impact.z;
 vec2 d=point-impact.xy;
 float r=length(d);
 if(r>3.5||age<0.)return vec3(0.);
 float front=r-age*1.72;
 float packet=exp(-13.*front*front-1.48*age);
 float foam=packet*smoothstep(-.36,.74,sin(front*28.));
 float current=sin(front*19.)*exp(-2.55*r)*smoothstep(.39,1.41,age);
 return vec3(d/max(r,.04)*(.41*current+.351*packet*cos(front*20.)),foam)*impact.w;
 }
 uniform float clock;uniform sampler2D horizon,sky;uniform vec3 sun;varying vec3 point;
 void main(){
 vec2 p=point.xz;
 vec2 slope=vec2(0.);
 for(int i=0;i<6;i++){
 float f=float(i);
 vec2 v=vec2(cos(f*1.83+.22),sin(f*1.83+.22));
 float phase=dot(p,v)*(2.15+f*f*1.14)+clock*(1.11+f*.55)+sin(p.x*1.4+p.y+f*1.71)+.31*cos(p.y*3.2-f);
 
 slope+=v*cos(phase)*(.0182-.0014*f);
 }
 float r=length(p-foot);
 float wake=cos(r*17.-clock*7.)*speed*exp(-r*1.65);
 slope+=.29*wake*(p-foot)/max(.05,r);
 vec3 wakes=vec3(0.);
 if(frost<.95){
 for(int i=0;i<6;i++)wakes+=ring(p,rings[i],clock);
 for(int i=0;i<4;i++)wakes+=ring(p,steps[i],clock);
 }
 slope+=wakes.xy;
 slope*=1.-.97*frost;
 vec3 n=normalize(vec3(slope.x,1.,slope.y));
 vec3 eye=normalize(point-cameraPosition);
 vec3 rd=reflect(eye,n);
 float day=smoothstep(-.14,.2,sun.y);
 float u=.5+asin(sin(atan(rd.x,-rd.z)+.274))/3.1415926;
 vec3 image=mix(texture2D(sky,vec2(u,rd.y)).rgb,texture2D(horizon,vec2(u,.13+rd.y*1.16)).rgb,day);
 if(reflectance>0.){
 vec4 projected=mirrorVP*vec4(point,1.);
 vec2 st=.5+.5*projected.xy/max(.0001,projected.w);
 vec2 bend=vec2(dot(slope,vec2(.43,.12)),dot(slope,vec2(-.23,.48)));
 vec3 world=texture2D(reflectedScene,clamp(st+bend,.001,.999),.23).rgb;
 image=mix(image,world,reflectance*(1.-.78*frost));
 }
 float reflection=pow(1.-max(0.,dot(n,-eye)),2.26);
 vec3 col=mix(vec3(.007,.021,.021),image,.24+.67*reflection);
 col+=vec3(1.9,1.15,.31)*day*pow(max(0.,dot(rd,sun)),128.);
 col+=vec3(.42,.52,.58)*wakes.z;
 vec2 fracture=p*1.3+sin(p.yx*.4);
 float vein=sin(fracture.x+.25*sin(fracture.y*3.))+cos(fracture.y*.81+sin(fracture.x*2.));
 float crack=(1.-smoothstep(.0,.028,abs(vein)))*smoothstep(-.65,.86,cos(p.y*3.+p.x));
 col=mix(col,vec3(.103,.178,.229)*(.7+.19*vein)+.56*col+vec3(.18)*crack,frost);
 gl_FragColor=vec4(col,1.);}`})
}
function cityGlass(){
 const windows=new T.MeshStandardMaterial({color:0x51647c,metalness:.49,roughness:.26})
 const tex=imageMap('mineral')
 windows.onBeforeCompile=shader=>{
 shader.uniforms.facade={value:tex}
 shader.uniforms.dawnMap={value:imageMap('horizon')}
 shader.uniforms.nightMap={value:imageMap('nightfall')}
 shader.vertexShader='varying vec3 loc;varying vec3 unit;\n'+shader.vertexShader.replace('#include <project_vertex>',`
 #include <project_vertex>
 unit=position;
 loc=(modelMatrix*
 #ifdef USE_INSTANCING
 instanceMatrix*
 #endif
 vec4(transformed,1.)).xyz;
 `)
 shader.fragmentShader='varying vec3 loc;varying vec3 unit;uniform sampler2D facade,dawnMap,nightMap;\n'+shader.fragmentShader.replace('#include <opaque_fragment>',`
 vec3 N=inverseTransformDirection(normal,viewMatrix);
 if(abs(N.y)<.71){
 vec2 tc=vec2(.5+unit.x+unit.z,loc.y/14.4);
 vec2 tile=.003+.494*abs(fract(tc*.5)*2.-1.);
 vec3 room=texture2D(facade,tile).rgb;
 vec3 I=normalize(loc-cameraPosition);
 vec3 R=reflect(I,N);
 float u=.5+asin(sin(atan(R.x,-R.z)+.274))*.31831;
 float v=asin(R.y);
 vec3 dusk=texture2D(dawnMap,vec2(u,.14+v*1.26)).rgb;
 vec3 midnight=texture2D(nightMap,vec2(u,.069+v*.97)).rgb;
 float dir=max(.0,dot(R,normalize(vec3(-.27,.03,-1.))));
 vec3 sky=mix(midnight,dusk,(.103+.56*dir)*(1.-smoothstep(.07,.55,v)));
 float fresnel=pow(1.-clamp(dot(-I,N),0.,1.),2.);
 vec2 frame=abs(fract(tc*vec2(12.,8.))-.5);
 float pane=1.-smoothstep(.439,.498,max(frame.x,frame.y));
 float interior=smoothstep(.08,.24,room.r-room.b*.58);
 vec3 glow=mix(room*vec3(.31,.44,.64),room*vec3(2.15,1.54,1.04),interior);
 outgoingLight=glow+outgoingLight*.16+sky*(.14+.64*fresnel)*pane;
 }
 #include <opaque_fragment>
 `)}
 return windows
}
