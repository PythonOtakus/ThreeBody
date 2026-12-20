'use strict'
// Tangent-frame normals use the full fabric grid regardless of render LOD.
// Computing once per vertex also avoids accumulating normals for unused indices.
function fabricNormals(geo){
 const w=geo.parameters.widthSegments+1,h=geo.parameters.heightSegments+1
 const a=geo.attributes.position.array,n=geo.attributes.normal,ar=n.array
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){
 const k=(y*w+x)*3,l=x?k-3:k,r=x<w-1?k+3:k,t=y?k-w*3:k,b=y<h-1?k+w*3:k
 const dx=a[b]-a[t],dy=a[b+1]-a[t+1],dz=a[b+2]-a[t+2]
 const u=a[r]-a[l],v=a[r+1]-a[l+1],s=a[r+2]-a[l+2]
 const X=dy*s-dz*v,Y=dz*u-dx*s,Z=dx*v-dy*u
 const f=1/Math.sqrt(X*X+Y*Y+Z*Z+1e-20)
 ar[k]=X*f;ar[k+1]=Y*f;ar[k+2]=Z*f
 }
 n.needsUpdate=true
}
// Split coat tails: each side follows its own thigh. The inner edges overlap
// at rest and slide apart when the player lifts a knee.
function coatTails(chest,legs,style){
 const robes=style===1||style===3,parts=[]
 const mantle=richCloth(style===3?0x556984:style===1?0x8a7663:0xcfa999)
 const cloth=garment(0xe1c9ac)
 for(const s of [-1,1]){
 for(const outer of [false,true]){
 const geo=new T.PlaneGeometry(1,1,18,25)
 const uv=geo.attributes.uv
 for(let i=0;i<uv.count;i++){
 const u=uv.getX(i),v=uv.getY(i)
 if(outer)uv.setXY(i,s===1?u*.266:1-u*.266,v*.85)
 else uv.setXY(i,.51+.48*u,.51+.48*v)
 }
 const mesh=piece(chest,geo,outer?mantle:cloth,0,0,0,1,1,1)
 mesh.frustumCulled=false;mesh.userData.dynamic=true
 parts.push({s,outer,geo})
 }}
 return (t,dt,run,pace,lean)=>{
 const left=legs[0].thigh.rotation.x+chest.rotation.x,right=legs[1].thigh.rotation.x+chest.rotation.x
 for(const {s,outer,geo} of parts){
 const pos=geo.attributes.position
 const angle=(s<0?left:right)-chest.rotation.x*1.86
 for(let j=0;j<=25;j++){
 const v=j/25,turn=clamp(angle,-.18,1.42)
 for(let i=0;i<=18;i++){
 const u=i/18,d=(1-u)**2
 const spread=Math.abs(left-right)*.067*v
 const len=v*((robes?.663:.48)+(outer?-.044:.025)+s*.031-.085*u*u+.018*cos(u*7+s))
 const f=clamp((angle+.26)*.66)
 const x=s*((outer?.01:-.026)+u*(outer?.108:.135)+v*(.064*u+spread)+.012*cos(5*v+9*u+t)*v)-lean*.056*v*v
 const fold=.012*sin(10*u+v*1.6+t*.7)+.008*sin(15*u-2*v)+.009*sin(4*v+4*u+2*t)
 const y=.082-len*(.04+.96*cos(turn))+v*v*(.021*sin(9*t+s+v)*pace+.009*run+.012*f)
 const z=-.175-.023*outer-.013*v+fold+.026*u*u-len*Math.max(-.064,sin(turn))-.017*f-.003*d
 pos.setXYZ(j*19+i,x,y,z)
 }}
 pos.needsUpdate=true;fabricNormals(geo)
 }
 }
}
function windCape(chest,wrap,style){
 const geo=new T.PlaneGeometry(1,1,68,48),cape=piece(chest,geo,wrap,0,0,0,1,1,1)
 cape.frustumCulled=false;cape.userData.dynamic=true
 if(style){
 const uv=geo.attributes.uv
 for(let i=0;i<uv.count;i++)uv.setXY(i,.505+uv.getX(i)*.49,.505+uv.getY(i)*.49)
 }
 const hem=Array.from({length:69},(_,i)=>.012+.021*(.5+.5*cos(27*i))+(i%11===0?.066:0))
 const prev=new Float32Array(49),turns=new Float32Array(49)
 const pos=geo.attributes.position
 // Keep longitudinal transport independent of display cadence. All columns
 // share each row's wind phase; cache the angular basis of the folds.
 const basis=Array.from({length:69},(_,i)=>{
 const u=i/34-1
 return {u,d:Math.abs(u),c18:cos(u*18),s18:sin(u*18),s35:sin(u*35),c35:cos(u*35),s7:sin(u*7),c7:cos(u*7)}
 })
 function update(t,dt,run,pace,lean,back){
 prev[0]=run;turns[0]=lean
 const advance=Math.min(48,dt*72),steps=Math.max(1,Math.ceil(advance)),speed=advance/steps
 for(let k=0;k<steps;k++)for(let j=48;j>0;j--){
 prev[j]+=(prev[j-1]-prev[j])*speed
 turns[j]+=(turns[j-1]-turns[j])*speed
 }
 for(let j=0;j<=48;j++){
 const v=j/48,delay=.57*prev[j]+.43*run,swing=turns[j]
 const sweep=.1+.127*sin(1.71*t-v*4.4)+.052*sin(4.4*t-v*3.2)+.35*swing
 const a=v+.54*sin(6*v+t*1.8),b=3*v,k=t*1.07-4*v
 const A=.021*cos(a),B=-.021*sin(a),C=.009*cos(b),D=-.009*sin(b),E=.019*cos(k),F=-.019*sin(k)
 const trail=.126+.475*delay+.054*sin(t*3.65-v*4)+pace*.078*back
 const lift=T.MathUtils.smoothstep(v,.35,.92)
 const fall=.039*v*pace*sin(t*9-v*4)
 const bend=.186+.023*sin(v*3.14)
 for(let i=0;i<=68;i++){
 const {u,d,c18,s18,s35,c35,s7,c7}=basis[i]
 const len=v*(1.266-hem[i]*v*v-.134*d**2)
 const flex=A*c18+B*s18+C*s35+D*c35+E*c7+F*s7
 const x=u*(.209+v*.221)+v*v*sweep+fall
 const y=.563-len*(1-.211*delay)+v*v*(.043*sin(u*7+t*3.6)+.043*cos(t*3.3+2*u))
 const under=bend+flex*.73-.081*u*u
 const z=under+v*v*trail+pace*lift*(.286+.046*back)
 // Keep the panel below the harness, fan it out behind moving heels.
 const pin=.19+v*.062-.056*d*d
 pos.setXYZ(j*69+i,x,y,z+(Math.min(pin,z)-z)*(1-T.MathUtils.smoothstep(v,.335,.614)))
 }}
 pos.needsUpdate=true;fabricNormals(geo)
 }
 return update
}
