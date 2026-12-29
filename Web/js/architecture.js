'use strict'
function outskirts(scene,stone,material,height,rnd,level){
 // Multiple weathered, asymmetric outcrops separated by gravel. The central route remains clear.
 const geo=new T.IcosahedronGeometry(1,3),pts=geo.attributes.position
 for(let i=0;i<pts.count;i++){
 const x=pts.getX(i),y=pts.getY(i),z=pts.getZ(i)
 const f=1+.146*sin(7*x+8*y)*cos(z*9+5*x)+.09*sin(31*z)*sin(17*y)
 pts.setXYZ(i,x*f+y*.22,y*f,z*f)
 }
 geo.computeVertexNormals()
 const set=new T.InstancedMesh(geo,material,640)
 const stamp=new T.Object3D()
 let j=0
 for(let n=0;n<80;n++){
 let sign=n%2?1:-1
 const x=sign*(7+rnd()**1.3*60),z=rnd()*142-55
 for(let i=0;i<8;i++){
 const px=x+rnd()*6-3,pz=z+rnd()*8-4
 const r0=(.42+rnd()**2*2.6)*(1-i*.103)*Math.min(3.8,Math.abs(px)/15)
 const r=(level===0&&pz<24&&Math.abs(px)<46||level===3&&pz<12||level===5&&pz<12)?r0*.087:r0
 stamp.scale.set(r*1.36,r*(.25+rnd()*.46),r)
 stamp.rotation.set(.11+rnd()*.5,rnd()*6,.32*rnd()-.14)
 stamp.position.set(px,height(px,pz)-.3*r,pz);stamp.updateMatrix()
 set.setMatrixAt(j++,stamp.matrix)
 }}
 set.receiveShadow=set.castShadow=true;scene.add(set)
 const gravel=new T.InstancedMesh(new T.IcosahedronGeometry(1,0),material,4200)
 for(let i=0;i<4200;i++){
 const z=74-rnd()*108,x=(i%2?1:-1)*(1.56+1.31*sin(z*.52)+rnd()**1.4*6)
 const r=.012+rnd()**5*.185*clamp(Math.abs(x)*.46)
 stamp.position.set(x,height(x,z)-r*.17,z)
 stamp.scale.set(r*1.41,r*(.5+rnd()*.41),r*.78)
 stamp.rotation.set(rnd()*.44,6*rnd(),rnd()*.56)
 stamp.updateMatrix();gravel.setMatrixAt(i,stamp.matrix)
 }
 gravel.receiveShadow=gravel.castShadow=true;scene.add(gravel)
 // Streambeds collect light in the ash.
 if(level>=4)return
 for(let n=0;n<44;n++){
 const x=(n%2?1:-1)*(2+8*rnd()),z=81-rnd()*111
 const r=.28+rnd()**2*.79
 piece(stone,'rock',material,x,height(x,z)-r*.19,z,r,.43*r,r*.76).rotation.z=.16
 }
}
function carvings(root,x,z,h,w,y,masonry,bronze){
 const cap=group(root,x,y,z)
 for(let a of [.23,.65,h-.46,h-.74])block(cap,masonry,0,a,0,w*1.4,.215,w*1.4)
 for(let j=0;j<4;j++){
 const panel=group(cap);panel.rotation.y=j*Math.PI*.5
 for(let i=0;i<3;i++){
 block(panel,bronze,0,1.6*w+i*w,.509*w,w*.84,w*.84,.062)
 }
 for(let side of [-1,1])block(panel,masonry,side*.426*w,h*.5,.51*w,.14*w,h*.81,.14*w)
 block(panel,bronze,0,h-1.42*w,.529*w,w*.77,w*.77,.069)
 }
}
function citadel(root,wall,brass,glow){
 const inn=new T.MeshStandardMaterial({color:0xffb153,emissive:0xff812e,emissiveIntensity:3.6})
 const dark=0x271c14
 const fin=0x513625
 const beacon=new T.Sprite(glow)
 for(let j=0;j<=114;j++){
 let r=j/114
 block(root,wall,0,5.96+r*31.66,-39.18-23.5*r,10.8-r*4,.31,.39)
 }
 for(let s of [-1,1]){
 for(let j=0;j<17;j++){
 const r=j/16,x=(6.1-r*2.18)*s,z=-39.73-r*23.8,y=6.38+31.6*r
 block(root,wall,x,y,z,1.24,2,1.24)
 block(root,brass,x,y+.89,z,1.31,.39,1.31)
 tube(root,dark,x,y+1.54,z,.11,1.38)
 tube(root,inn,x,y+2.19,z,.126,.55,'cone')
 const spark=beacon.clone();spark.position.set(x,y+2.15,z);spark.scale.setScalar(2.54);root.add(spark)
 }
 for(let j=0;j<6;j++){
 const n=7+j*4.64
 const H=4+(5-j)*2.17
 block(root,wall,s*n,H*.5,-36.5-4,2.7,H,4)
 block(root,brass,s*n,H,-40.5,2.89,.62,4.25)
 }
 for(let j=0;j<5;j++)block(root,brass,s*1.685,.55+j*.98,-35.39,.35,.93,.31)
 }
 block(root,brass,0,5.1,-35.4,3.37,.62,.36)
 // A two-tier timber watch pavilion with swept hip ridges, many roof courses and lit lattice.
 const palace=group(root,0,37.5,-70)
 block(palace,wall,0,0,0,16,.97,15)
 for(let tier=0;tier<2;tier++){
 const y=tier*4.77
 const a=6.74-tier*1.36
 block(palace,dark,0,1.86+y,0,a*1.39,3.54,a*1.25)
 for(let i=-3;i<=3;i++){
 block(palace,dark,i*a*.26,1.85+y,a*.69,.32,3.61,.32)
 if(i<3)for(let j=0;j<5;j++)block(palace,inn,(i+.16+j*.165)*a*.26,2.12+y,a*.648,.053,1.55,.15)
 }
 for(let n of [-1,1]){
 block(palace,dark,n*a,1.67+y,a*.74,.24,3.55,.24)
 for(let j=0;j<5;j++)block(palace,fin,n*a,2.94+j*.15+y,a*.74,1.14+j*.27,.136,.82)
 }
 for(let j=0;j<20;j++){
 const r=j/20
 block(palace,0x201911,0,y+3.45+2.21*r*r,0,a*(2.69-1.25*r),.21,a*(2.03-1.92*r))
 }
 for(let s of [-1,1])for(let side of [-1,1]){
 let last=[s*a*.68,y+5.72,0]
 for(let j=1;j<=13;j++){
 const f=j/13
 const point=[s*a*(.68+.78*f),y+3.61+2.15*(1-f)**2+1.01*f**8,a*side*f*1.1]
 rod(palace,fin,last,point,.143)
 if(j>8)block(palace,dark,...[point[0]-.33*s,point[1]-.36,point[2]],.79,.72,.62)
 last=point
 }
 tube(palace,fin,last[0],last[1]+.34,last[2],.21,1.05,'cone')
 }}
}
