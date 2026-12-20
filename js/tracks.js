'use strict'
// Local pools for footprints, loose grit, and dust. No objects are allocated per particle per frame.
function trail(scene,surface){
 const total=32,dummy=new T.Object3D(),prints=new T.InstancedMesh(new T.PlaneGeometry(1,1,3,6),new T.ShaderMaterial({
 transparent:true,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-3,
 vertexShader:`varying vec2 pt;void main(){pt=uv;gl_Position=projectionMatrix*modelViewMatrix*instanceMatrix*vec4(position,1.);}`,
 fragmentShader:`varying vec2 pt;void main(){
 vec2 q=pt-.5;
 float r=length(q*vec2(1.22+.17*sin(7.*q.y),1.));
 float edge=1.-smoothstep(.31,.48,r);
 float heel=smoothstep(.02,.09,abs(q.y+.126));
 float grain=.8+.2*sin(q.y*103.);
 gl_FragColor=vec4(.013,.007,.004,edge*grain*(.28+.47*heel));
 }`}),total)
 prints.frustumCulled=false;prints.count=0;scene.add(prints)
 const geo=new T.BufferGeometry(),v=new Float32Array(total*12*3),q=new Float32Array(total*12*4)
 geo.setAttribute('position',new T.BufferAttribute(v,3))
 geo.setAttribute('eventData',new T.BufferAttribute(q,4))
 const mat=new T.ShaderMaterial({uniforms:{now:{value:0},sky:{value:0}},transparent:true,depthWrite:false,
 vertexShader:`attribute vec4 eventData;uniform float now;varying float fade;varying float dust;
 void main(){
 float t=now-eventData.x;
 vec3 p=position;
 dust=step(.45,eventData.w);fade=(1.-smoothstep(.04,.78,t))*step(.001,eventData.x);
 p.xz+=eventData.yz*t;
 if(eventData.w<0.){
 dust=-1.;p.y+=t*(-eventData.w*1.48)-4.9*t*t;
 fade*=1.-smoothstep(.18,.53,t);
 }else p.y+=dust>.5?t*.46:max(0.,t*1.71-5.*t*t);
 vec4 view=modelViewMatrix*vec4(p,1.);
 gl_Position=projectionMatrix*view;
 gl_PointSize=clamp(mix(dust<0.?19.:12.,59.+218.*t,max(0.,dust))/max(1.,-view.z),1.,114.);
 }`,
 fragmentShader:`uniform float sky;varying float fade,dust;
 void main(){float a=length(gl_PointCoord-.5);
 vec3 col=mix(vec3(.21,.27,.39),vec3(.74,.416,.15),sky);
 if(dust<0.)gl_FragColor=vec4(vec3(.77,.84,.93),(1.-smoothstep(.13,.5,a))*fade*.83);
 else gl_FragColor=vec4(col*(.38+.62*dust),(1.-smoothstep(.04,.5,a))*fade*mix(.91,.152,dust));
 }`})
 const grit=new T.Points(geo,mat);grit.frustumCulled=false;scene.add(grit)
 const splashes=Array.from({length:4},()=>new T.Vector4())
 let idx=0
 function step(hero,t){
 const side=idx%2?1:-1,a=hero.rotation.y
 const x=hero.position.x+side*.12*cos(a),z=hero.position.z-side*.12*sin(a),y=surface(x,z)
 const wet=c<2&&y<-.485&&Math.hypot(x+20,(z+20)*1.24)<13.65
 if(wet&&hero.position.y>=-.48)return
 if(wet)splashes[idx%4].set(x,z,t,.83)
 const n=new V(surface(x-.06,z)-surface(x+.06,z),.12,surface(x,z-.06)-surface(x,z+.06)).normalize()
 dummy.position.set(x,y+.03,z)
 dummy.quaternion.setFromUnitVectors(new V(0,1,0),n);dummy.rotateY(a-.081*side);dummy.rotateX(-Math.PI*.5)
 dummy.scale.set(.212,.369,1);dummy.updateMatrix();prints.setMatrixAt(idx,dummy.matrix)
 prints.count=Math.min(total,prints.count+1);prints.instanceMatrix.needsUpdate=true
 for(let i=0;i<12;i++){
 const j=idx*12+i
 geo.attributes.position.setXYZ(j,x,wet?-.467:y+.049,z)
 geo.attributes.eventData.setXYZW(j,t,sin(a)*.75+Math.random()*1.06-.37,cos(a)*.75+Math.random()-.5,wet?-1-Math.random():Math.random())
 }
 idx=(idx+1)%total
 geo.attributes.position.needsUpdate=geo.attributes.eventData.needsUpdate=true
 }
 function update(t,sky){
 mat.uniforms.now.value=t;mat.uniforms.sky.value=sky
 }
 function reset(){for(const v of splashes)v.w=0;idx=prints.count=0;q.fill(0);geo.attributes.eventData.needsUpdate=true}
 return {step,update,reset,splashes}
}
function soundscape(t,p,inside,lamps,swings){
 if(!audio||!prefs.sound)return
 if(t<soundscape.last)soundscape.last=t
 if(t-soundscape.last<.12)return
 soundscape.last=t
 const ctx=audio,clock=ctx.currentTime
 const cold=weather==='snow'
 wind.frequency.setTargetAtTime(inside?122:(cold?1340:476)+128*sin(t*.46),clock,.46)
 let fire=Infinity
 for(const l of lamps)if(l.userData.brightness>.1&&l.userData.size>.25&&l.userData.style!=='spire')fire=Math.min(fire,l.position.distanceToSquared(p))
 if(fire<23&&Math.random()>.44){
 const src=ctx.createBufferSource(),buffer=ctx.createBuffer(1,Math.round(ctx.sampleRate*.08),ctx.sampleRate),b=buffer.getChannelData(0)
 for(let j=0;j<b.length;j++)b[j]=(Math.random()-.5)*Math.exp(-j/b.length*26)
 const gain=ctx.createGain();gain.gain.value=.48/(1+fire*.29)
 src.buffer=buffer;src.connect(gain).connect(master);src.start()
 }
 const phase=swings[0]?.userData.phase
 if(phase==null){soundscape.beat=undefined;return}
 const swing=Math.floor(phase/Math.PI)
 if(swing===soundscape.beat)return
 if(soundscape.beat===undefined){soundscape.beat=swing;return}
 soundscape.beat=swing
 const amount=clamp(1-Math.min(...swings.map(g=>Math.hypot(g.position.x-p.x,g.position.z-p.z)))/43)
 if(!amount)return
 // The air rush follows the nadir, where angular speed peaks.
 const rush=ctx.createBufferSource(),band=ctx.createBiquadFilter(),amp=ctx.createGain()
 const sample=ctx.createBuffer(1,Math.floor(ctx.sampleRate*1.68),ctx.sampleRate),wave=sample.getChannelData(0)
 for(let j=0;j<wave.length;j++)wave[j]=Math.random()*2-1
 rush.buffer=sample
 band.type='lowpass';band.frequency.value=swings.length===1?312:179
 band.frequency.exponentialRampToValueAtTime(47,clock+1.57)
 amp.gain.value=.00001
 amp.gain.exponentialRampToValueAtTime(.85*amount,clock+.18)
 amp.gain.exponentialRampToValueAtTime(.00001,clock+1.65)
 rush.connect(band).connect(amp).connect(master);rush.start()
 if(swings.length===1)return
 for(const hz of [39,52,76,111]){
 const tone=ctx.createOscillator(),g=ctx.createGain()
 tone.frequency.setValueAtTime(hz*1.49,clock);tone.frequency.exponentialRampToValueAtTime(hz,clock+.59)
 g.gain.value=.00001;g.gain.exponentialRampToValueAtTime(.14*amount,clock+.135)
 g.gain.exponentialRampToValueAtTime(.00001,clock+1.75)
 tone.connect(g).connect(master);tone.start();tone.stop(clock+1.8)
 }
}
soundscape.last=0
