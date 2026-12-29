const sky=document.querySelector('#sky'), ctx=sky.getContext('2d')
let w,h,px,fx='',time=0,ambient=0,quality=1,targets=[],meter=0,pendX=.555,pendY=.206
const tau=2*Math.PI, {sin,cos,sqrt}=Math, clamp=(n,l=0,r=1)=>Math.min(r,Math.max(l,n))
function fit(){
 w=innerWidth;h=innerHeight;px=Math.min(devicePixelRatio,quality?2:1)
 sky.width=w*px;sky.height=h*px;ctx.setTransform(px,0,0,px,0,0)
}
window.addEventListener('resize',fit);fit()
function disk(x,y,r,color){
 ctx.fillStyle=color;ctx.beginPath();ctx.arc(x,y,r,0,tau);ctx.fill()
}
function light(x,y,r,c,a=1){
 const g=ctx.createRadialGradient(x,y,0,x,y,r)
 g.addColorStop(0,c);g.addColorStop(1,'transparent')
 ctx.save();ctx.globalAlpha*=a;ctx.globalCompositeOperation='lighter';disk(x,y,r,g);ctx.restore()
}
function star(x,y,r,c='#ffd486'){
 light(x,y,10*r,c,.26);light(x,y,3*r,c,.75);disk(x,y,r,'#fff')
 ctx.fillStyle=c;ctx.beginPath()
 for(let i=0;i<8;i++){
 const a=i*Math.PI/4,b=r*(i%2?.32:i%4===0?6:4)
 ctx.lineTo(x+cos(a)*b,y+sin(a)*b)}
 ctx.fill()
}
const dust=Array.from({length:1200},()=>Array.from({length:4},Math.random))
function particles(t,snow,fire){
 const count=(snow?620:fire?285:88)*(quality?1:.38)
 for(let i=0;i<count;i++){
 const [u,v,z,k]=dust[i],r=.35+z*z*(snow?2.3:1.25)
 const x=((u+t*(.007+z*.016)+.02*sin(k*62+t*.45))%1)*w
 const y=((v+t*(.01+k*.035)*(snow?2.7:fire?-2:-.6)%1+1)%1)*h
 ctx.globalAlpha=(.5+.44*sin(i+t*1.45))*(snow?.85:fire?.95:.68)
 if(!snow&&y<h*.33)continue
 if(z>.77&&!snow&&quality)light(x,y,r*5,'#ff8b24',.43)
 disk(x,y,r,snow?'#daeaff':i%2?'#ffb044':'#ffe1a6')
 }
 ctx.globalAlpha=1
}
function skyDust(t,full){
 ctx.fillStyle='#050913'
 if(full)ctx.fillRect(0,0,w,h)
 for(let i=0;i<(full?1100:160);i++){
 const [x,y,r]=dust[i]
 ctx.globalAlpha=.36+.32*sin(i+t)
 disk(x*w,y*h*(full?1:.32),r+.22,'#ffeed5')
 }
 ctx.globalAlpha=1
}
// Kick-drift-kick leapfrog, dimensionless equal masses, slight softening at close approaches.
class Orbit{
 constructor(mode=0,offset=0){
 this.mode=mode;this.offset=offset;this.t=0;this.yaw=.03;this.pitch=.48;this.scale=1;this.paused=false;this.speed=1
 let state=[[-.97000436,.24308753,0,.466203685,.43236573,0],[.97000436,-.24308753,0,.466203685,.43236573,0],[0,0,0,-.93240737,-.86473146,0]]
 if(mode===1)state=state.map((_,i)=>{let a=i*tau/3,s=3**(-.25);return [cos(a),sin(a),0,-s*sin(a),s*cos(a),0]})
 if(mode===2)state=[[-.8,-.32,.1,.22,-.49,.01],[.94,-.18,0,.19,.63,.02],[-.14,.5,-.1,-.41,-.14,-.03]]
 state[0][3]+=offset;state[1][3]-=offset
 this.items=state.map((q,i)=>({p:q.slice(0,3),v:q.slice(3),trail:[],color:['#ffc765','#e67842','#96caff'][i]}))
 }
 kick(dt){
 for(let i=0;i<3;i++)for(let j=i+1;j<3;j++){
 const a=this.items[i],b=this.items[j],d=b.p.map((x,n)=>x-a.p[n])
 const impulse=dt/(.00012+d[0]**2+d[1]**2+d[2]**2)**1.5
 for(let k=0;k<3;k++){a.v[k]+=d[k]*impulse;b.v[k]-=d[k]*impulse}
 }}
 step(dt){
 if(this.paused)return
 const n=Math.ceil(dt*this.speed*240),s=dt*this.speed*.53/n
 for(let i=0;i<n;i++){
 this.kick(s/2)
 for(let a of this.items)for(let j=0;j<3;j++)a.p[j]+=a.v[j]*s
 this.kick(s/2)
 if(Math.floor((this.t+s)*60)>Math.floor(this.t*60)){
 for(const a of this.items){a.trail.push(a.p.slice());if(a.trail.length>380)a.trail.shift()}}
 this.t+=s
 }}
 draw(model){
 const extent=Math.max(1.17,...this.items.map(a=>Math.hypot(...a.p)))
 const dim=Math.min(w*.43,h*(model?.235:.32))/extent*this.scale,cy=h*(model?.36:.43)
 const project=([x,y,z])=>{
 let X=x*cos(this.yaw)-y*sin(this.yaw),Y=x*sin(this.yaw)+y*cos(this.yaw)
 let Z=Y*sin(this.pitch)+z*cos(this.pitch),D=dim/(1-Z/extent*.12)
 return [w/2+D*X,cy+D*(Y*cos(this.pitch)-z*sin(this.pitch)),D/dim]
 }
 ctx.strokeStyle='#9bb3db24';ctx.lineWidth=.7
 for(let n=1;n<=6;n++){
 ctx.beginPath()
 for(let i=0;i<=128;i++){const a=i*tau/128;ctx.lineTo(...project([n*.28*cos(a),n*.28*sin(a),0]).slice(0,2))}
 ctx.stroke()}
 for(const a of this.items){
 ctx.strokeStyle=a.color;ctx.lineWidth=1.55
 let prev
 a.trail.forEach((p,i)=>{
 const xy=project(p)
 if(prev){ctx.beginPath();ctx.globalAlpha=(i+1)/a.trail.length*.87;ctx.moveTo(prev[0],prev[1]);ctx.lineTo(xy[0],xy[1]);ctx.stroke()}
 prev=xy})
 ctx.globalAlpha=1
 const [x,y,f]=project(a.p),r=clamp(dim*.067,6,24)*f
 light(x,y,r*6,a.color,.22);light(x,y,r*2.5,a.color,.88)
 const g=ctx.createRadialGradient(x-r*.2,y-r*.3,0,x,y,r)
 g.addColorStop(0,'white');g.addColorStop(.68,'#fff6d9');g.addColorStop(1,a.color)
 disk(x,y,r,g)
 }
 }}
let orbit=new Orbit(),drag=null
sky.onpointerdown=e=>{if(fx==='sim'){sky.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY]}}
sky.onpointermove=e=>{if(!drag)return;orbit.yaw+=(e.clientX-drag[0])*.008;orbit.pitch=clamp(orbit.pitch+(e.clientY-drag[1])*.008,-1.5,1.5);drag=[e.clientX,e.clientY]}
sky.onlostpointercapture=()=>drag=null
sky.onwheel=e=>{if(fx==='sim')orbit.scale=clamp(orbit.scale*Math.exp(-e.deltaY*.001),.35,3)}
function formation(){
 const p=fx==='depart'?clamp(time/8):0
 const r=Math.min(w*.58,h*.37)*(1-p**1.65)
 const x=w*(.47+.22*sin(p*Math.PI)-p*p*.32),y=h*(.31-.125*sin(p*3)+p*p*.18)
 const a=1-clamp((p-.91)*12)
 ctx.globalAlpha=a
 if(p)light(x,y,r*1.5+1,'#68aaff',sin(p*Math.PI)**2*.65)
 for(let i=0;i<1000;i++){
 const j=i%32,k=Math.floor(i/32)
 const X=x+(j-(k===31?3.5:15.5))*r/32,Y=y+(k-15.5)*r/32
 const size=(.65+p*2.7)*(.9+.16*sin(time*2+i))*(1-p)**.36
 if(quality&&p<.9)light(X,Y,size*4,'#70caff',.48)
 disk(X,Y,size,'#ddf6ff')
 }
 ctx.globalAlpha=1
}
function pendulum(){
 const len=Math.max(h,w*9/16),width=len*16/9
 const x=w/2+(pendX-.5)*width,y=h/2+(pendY-.5)*len
 const a=fx==='still'?.315:.315*cos(time*2+.38*sin(time*1.1))
 const X=x+sin(a)*len*.38,Y=y+cos(a)*len*.38,R=len*.038
 ctx.strokeStyle='#d9dfefbd';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(X,Y);ctx.stroke()
 const g=ctx.createLinearGradient(X,Y-R,X,Y+R)
 ;['#18232c','#92adce','#fff7d8','#162635','#060812','#9aafc3'].forEach((c,i)=>g.addColorStop(i/5,c))
 ctx.fillStyle=g;ctx.beginPath();ctx.ellipse(X,Y,R*1.63,R,a,0,tau);ctx.fill()
 light(X-R*.7,Y-R*.5,R*.6,'#e4f8ff',.6)
}
function telescope(){
 const x=w/2,y=h*.36,r=Math.min(w*.38,h*.235)
 ctx.fillStyle='#020307ed';ctx.fillRect(0,0,w,h)
 disk(x,y,r+3,'#b18e58');disk(x,y,r,'#100e0e')
 if(meter){
 light(x,y,r,'#cf5211')
 for(let i=0;i<12;i++){
 const a=i*2+time*.25
 light(x+r*.25*cos(a),y+r*.25*sin(a),r*(.42+.12*sin(a*3)),'#ff7325',.24)}
 star(x,y,.074*r,'#ffd288')
 }else light(x,y,r,'#857050',.26)
 ctx.strokeStyle='#dfc99d9c'
 ctx.beginPath()
 for(let i=0;i<72;i++){let a=i*tau/72;ctx.moveTo(x+r*cos(a),y+r*sin(a));let b=i%6?.96:.88;ctx.lineTo(x+b*r*cos(a),y+b*r*sin(a))}ctx.stroke()
}
function render(dt){
 time+=dt;ambient+=dt
 ctx.clearRect(0,0,w,h)
 if(fx==='sim'||fx==='model'){skyDust(ambient,true);orbit.step(dt);orbit.draw(fx==='model');return}
 if(fx==='scope'){telescope();return}
 if(fx==='hourglass'){
 ctx.save();ctx.translate(w*.5,h*.36)
 const k=Math.min(h/810,w/520)
 ctx.scale(k,k)
 ctx.rotate(meter?Math.PI*(meter-1+clamp(time*2.1)):0)
 ctx.fillStyle='#20150e';ctx.strokeStyle='#d8ab65';ctx.lineWidth=5
 ctx.fillRect(-68,-149,136,298);ctx.strokeRect(-68,-149,136,298)
 ctx.strokeStyle='#805b37';ctx.lineWidth=3
 for(let i=0;i<5;i++){
 const y=i*56-140
 ctx.strokeRect(-58,y,116,56)
 ctx.fillStyle='#e1af69';ctx.beginPath();ctx.moveTo(-49,y+54)
 ctx.lineTo(0,y+27+8*sin(i+time));ctx.lineTo(49,y+54);ctx.fill()
 for(let j=0;j<28;j++)disk(Math.sin(j+time*12),y+(time*72+j*1.5)%36,1,'#fed99a')
 }
 ctx.restore()
 }
 if(fx==='water'){
 for(let i=0;i<12;i++){
 const r=(time*65+i*47)%150
 ctx.strokeStyle='rgba(255,244,207,'+(.72-r/210)+')';ctx.beginPath()
 ctx.ellipse(w*(.25+.45*dust[i][0]),h*(.56+.08*dust[i][1]),r,r*.16,0,0,tau);ctx.stroke()
 }}
 if(fx==='intro'||fx==='heat'||fx==='burn'){
 const rise=fx==='intro',k=clamp(time/(rise?4:3)),Y=h*(rise?.6-.40*sin(k*Math.PI):.67-.38*k),R=h*(rise?.085:fx==='burn'?.05+1.16*k:.13)
 ctx.save();ctx.beginPath();ctx.rect(0,0,w,h*.6);ctx.clip()
 light(.5*w,Y,R*4,'#ff5e12',.75)
 disk(w*.5,Y,R,rise?'#ff6931':'#ffedaf');ctx.restore()
 light(w*.5,Y,R*4.2,'#ff5917',rise?sin(k*Math.PI)*.8:.4)
 }
 if(fx==='pendulum'||fx==='still'||fx==='swing')pendulum()
 if(fx==='formation'||fx==='depart')formation()
 if(fx==='menu'||fx==='intro'||fx==='stars'||fx==='twins')skyDust(ambient,false)
 if(fx==='stars'||fx==='twins'){
 targets.forEach((b,i)=>{
 let a=i*tau/targets.length+time*.25
 const x=w/2+Math.min(w*.28,h*.22)*cos(a),y=h*(.33+.13*sin(a))
 b.style.left=x+'px';b.style.top=y+'px';star(x,y,2.5,'#d3ebff')
 })}
 if(fx==='calendar'||fx==='boot'){
 ctx.fillStyle='rgba(0,0,6,'+(.2+.17*cos(time*(meter<41?7+sin(time):8)))+')';ctx.fillRect(0,0,w,h)}
 if(fx==='menu'||fx==='flames'||fx==='snow'||fx==='burn'||fx==='stars'||fx==='debris'||fx==='fire')
 particles(ambient,fx==='snow'||fx==='stars',fx==='flames'||fx==='burn'||fx==='fire')
 if(fx==='debris'){
 for(let i=0;i<46;i++){const [u,v,z]=dust[i];ctx.save();ctx.translate(u*w,h*((v+1-(ambient*(.02+z*.04))%1)%1));ctx.rotate(i+ambient*z*.75);ctx.fillStyle='#150f0b';ctx.fillRect(0,0,z*18,z*12);ctx.fillStyle='#deb574';ctx.fillRect(0,0,z*18,1);ctx.restore()}
 }
}
