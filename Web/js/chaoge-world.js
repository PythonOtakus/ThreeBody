'use strict'
// 三体 · 朝歌之路 — 程序化大地图场景（1536 × 768 m）。依赖 models/materials/hearth/pendula/scenery/reflection 等模块。
// 所有坐标使用引擎坐标（x 东，z 南，y 标高），高程来自 js/chaoge-data.js 的 chaogeY。
const CG_SKY_STATES={
 dusk:{label:'乱纪元 · 暮', day:.27, twilight:.16, azure:0, sunCol:0xffe2c2, sunInt:4.45, hemiCol:0xa4bbe0, hemiGnd:0x6e5d4c, hemiInt:.74,
  fogCol:0x66788c, fogDen:.00034, sunDir:[-.77,.47,-.51], lens:'', count:1, veil:.34},
 night:{label:'寒夜', day:-.2, twilight:0, azure:0, sunCol:0x93aee8, sunInt:.9, hemiCol:0x6d82ad, hemiGnd:0x262a33, hemiInt:.5,
  fogCol:0x0d1524, fogDen:.0007, sunDir:[-0.3,.6,-0.7], lens:'', count:1, veil:.5},
 heat:{label:'大太阳 · 酷热', day:.46, twilight:0, azure:0, sunCol:0xff9d5e, sunInt:4.5, hemiCol:0xffd0a0, hemiGnd:0x6b4a36, hemiInt:1.0,
  fogCol:0x5e4636, fogDen:.00095, sunDir:[-0.2,.95,-0.26], lens:'triple', count:1, veil:.85},
 blue:{label:'恒纪元 · 蓝日', day:.2, twilight:0, azure:1.0, sunCol:0x9fc6ff, sunInt:2.35, hemiCol:0xa8c4f0, hemiGnd:0x3c4658, hemiInt:.9,
  fogCol:0x2e4664, fogDen:.00055, sunDir:[0.36,.42,-0.83], lens:'', count:1, veil:.42}
}

function buildChaoge(){
 const scene=new T.Scene()
 const struct=group(scene), city=group(scene), nature=group(scene)
 const objects=[], swings=[], banners=[], iceMeshes=[]; let rockUpgrade=null
 let seed=90210; const rnd=()=>{seed=seed*16807%2147483647;return seed/2147483647}
 const rr=(a,b)=>a+(b-a)*rnd()
 const climate={value:new V(0,0,0)}

 // ---------- 地形网格与地面采样 ----------
 const NX=512,NZ=256,STEPX=1536/NX,STEPZ=768/NZ,GX=NX+1,GZ=NZ+1
 const geo=new T.PlaneGeometry(1536,768,NX,NZ); geo.rotateX(-Math.PI/2)
 const pos=geo.attributes.position, col=new Float32Array(pos.count*4), ext=new Float32Array(pos.count*4)
 const HGRID=new Float32Array(GX*GZ)
 const pyr=CG_PYRAMID
 // 地表权重（R 暖赭砂岩 / G 冷灰板岩 / B 霜雪）：西暖、东北与高处冷灰，雪成片贴冷区缓坡与脊线
 function cgWeights(x,z,y,slope,ndl){
  const east=_smoothstep(-340,360,x),north=_smoothstep(-80,240,-z),hi=_smoothstep(38,96,y)
  const se=_smoothstep(15,215,z)*_smoothstep(-400,80,x)
  const cf=(typeof cgCold==='function'?cgCold(x,z,y):0)
  let cool=Math.min(1,Math.max(0,east*.34+north*.10+hi*.22+se*.40+cf*.22-.10))
  cool=_smoothstep(.22,.56,cool)
  const flat=_smoothstep(1.35,.42,slope)
  const sN=_vnoise(x*.018+1.8,z*.023-5.3)
  const sN2=_vnoise(x*.051+z*.018,z*.062)
  const band=_smoothstep(.38,.64,sN*.62+sN2*.38)
  const coldS=Math.min(1,Math.max(0,cf*.25+se*.36+hi*.34+north*.09+.018))
  const highBel=_smoothstep(.34,.70,coldS)
  // 背光/阴坡积雪权重（ndl 为近似 N·L）
  const lee=ndl===undefined?1:.55+.70*_smoothstep(.78,.18,ndl)
  let snow=highBel*( .13+.74*band)*(.44+.56*flat)*lee
  if(snow>1.05)snow=1.05
  if(typeof cgRockiness==='function'&&x>=-768&&x<=768&&z>=-384&&z<=384)snow*=1-.45*cgRockiness(x,z)
  if(hi>.62)snow+=(hi-.62)*cool*band*.34
  const nq0=Math.min(cgLakeQ(CG_WATER.hot,x,z),cgLakeQ(CG_WATER.soak,x,z))
  if(nq0<1.34){
   const shore=(1-_smoothstep(1.0,1.3,nq0))*_smoothstep(.86,.995,nq0)
   snow=Math.max(snow,shore*.78); cool=Math.min(1,cool+shore*.35)
   if(nq0<0.86){const u=1-nq0/.86; snow*=(1-u); cool=Math.min(1,cool+u*.45)}
  }
  if(typeof _segDist==='function'){
   const dIce=_segDist(CG_ROUTES.altLower.pts,x,z).d
   if(dIce<22){const t=1-_smoothstep(3,22,dIce); snow=Math.max(snow,t*.52); cool=Math.min(1,cool+t*.42)}
  }
  snow=Math.min(.92,snow)
  // 界外远山：去掉周期性雪带，改为灰蓝底 + 低频团块状雪斑
  if(x<-768||x>768||z<-384||z>384){
   const f1=typeof _fbm3==='function'?_fbm3(x*.011+7.7,z*.011-4.4):.5
   const f2=typeof _vnoise==='function'?_vnoise(x*.028-2.1,z*.028+6.6):.5
   const fade=_smoothstep(12,125,Math.max(Math.abs(x)-768,Math.abs(z)-384))
   cool+=(Math.min(1,Math.max(cool,.34)+f2*.22)-cool)*fade
   snow+=(Math.max(0,Math.min(.62,highBel*(f2-.52)*1.7+Math.max(0,f1-.58)*1.3))-snow)*fade
  }
  return [(1-cool)*(1-snow),cool*(1-snow*.88),snow]
 }
 for(let i=0;i<pos.count;i++){
  const x=pos.getX(i),z=pos.getZ(i),y=chaogeY(x,z)
  pos.setY(i,y)
  const ix=i%GX,iz=(i-ix)/GX
  HGRID[iz*GX+ix]=y
  const hl=ix>0?HGRID[iz*GX+ix-1]:y,hu=iz>0?HGRID[(iz-1)*GX+ix]:y
  const dxs=(y-hl)/STEPX,dzs=(y-hu)/STEPZ
  const slope=Math.max(Math.abs(dxs),Math.abs(dzs))
  // 背阴坡/缓坡更易积雪（太阳方向约 [-.77,.47,-.51]）
  const ndl=(0.77*dxs+0.47+0.51*dzs)/Math.sqrt(1+dxs*dxs+dzs*dzs)
  const wt=cgWeights(x,z,y,slope,ndl)
  col[i*4]=wt[0]; col[i*4+1]=wt[1]; col[i*4+2]=wt[2]
  // 贴图混合掩码 aCg：x=崖带/岩石度，y=湖岸湿带，z=台地陡壁强度
  const qm=Math.min(cgLakeQ(CG_WATER.hot,x,z),cgLakeQ(CG_WATER.soak,x,z))
  const rkw=1-_smoothstep(-430,-235,x)
  ext[i*4]=Math.min(1,_smoothstep(.30,1.18,slope)*.92+rkw*.30)
  ext[i*4+1]=qm<1.36?1-_smoothstep(1.07,1.36,qm):0
  ext[i*4+2]=Math.min(1,_smoothstep(.40,1.02,slope)*.92)
  ext[i*4+3]=0
 }
 const skyRays=[[1,0],[0,1],[-1,0],[0,-1],[1,1],[1,-1],[-1,1],[-1,-1]]
 // 腔体 AO（存入顶点色 alpha）：4m/8m 拉普拉斯，凹地/沟谷/崖脚变暗，凸脊变亮
 for(let i=0;i<pos.count;i++){
  const ix=i%GX,iz=(i-ix)/GX,i0=iz*GX+ix,y=HGRID[i0]
  const l=ix>0?HGRID[i0-1]:y,r=ix<NX?HGRID[i0+1]:y,u=iz>0?HGRID[i0-GX]:y,d=iz<NZ?HGRID[i0+GX]:y
  const l2=ix>1?HGRID[i0-2]:y,r2=ix<NX-1?HGRID[i0+2]:y,u2=iz>1?HGRID[i0-2*GX]:y,d2=iz<NZ-1?HGRID[i0+2*GX]:y
  const c1=(l+r+u+d)*.25-y,c2=(l2+r2+u2+d2)*.25-y
  let horizon=0
  for(const [sx,sz] of skyRays){
   let rise=0
   for(let k=3;k<=24;k*=2){
    const xx=ix+k*sx,zz=iz+k*sz
    if(xx<0||xx>NX||zz<0||zz>NZ)break
    rise=Math.max(rise,(HGRID[zz*GX+xx]-y)/(STEPX*k))
   }
   horizon+=rise/(1+rise)
  }
  let ao=.79-.086*horizon-.17*Math.tanh(c1*.75)-.14*Math.tanh(c2*.32)
  // Dusk horizon in the direction of the key light. Sample between rows
  // to avoid stair steps along the penumbra. No additional render pass.
  let shade=0
  const light=CG_SKY_STATES.dusk.sunDir
  for(let k=2;k<=Math.min(52,ix);k++){
   const v=iz-k*light[2]/light[0]
   if(v<0)break
   const j=Math.floor(v),a=j*GX+ix-k
   const blocker=HGRID[a]+(HGRID[a+GX]-HGRID[a])*(v-j)
   const run=k*STEPX
   shade=Math.max(shade,_smoothstep(-.095,.11,(blocker-y-.64)/run+light[1]/light[0]))
   if(shade>=1)break
  }
  ext[i*4+3]=shade
  col[i*4+3]=ao<.12?.12:ao>1?1:ao
 }
 geo.setAttribute('color',new T.BufferAttribute(col,4)); geo.setAttribute('aCg',new T.BufferAttribute(ext,4)); geo.computeVertexNormals()
 const landMat=typeof chaogeGroundMaterial==='function'?chaogeGroundMaterial():relief('land',climate)
 if(!landMat.vertexColors)landMat.vertexColors=true
 landMat.userData.envK=.36
 const earth=new T.Mesh(geo,landMat); earth.receiveShadow=true; earth.name='chaoge_terrain'; scene.add(earth)
 // Extend the same relief through the map edge, then fade into distant ridges.
 {
  const X0=-768,X1=768,Z0=-384,Z1=384,EX=700,EZ=740,NX2=70,NZ2=70
  function apronY(x,z){
   const d=Math.hypot(Math.max(0,Math.abs(x)-768),Math.max(0,Math.abs(z)-384))
   const base=d<123?chaogeY(x,z):0
   const u=Math.min(1,d/640),rise=u*u*(3-2*u)
   const r1=typeof _vnoise==='function'?_vnoise(x*.0032+3.1,z*.0032-1.7):.5
   const r2=typeof _vnoise==='function'?_vnoise(x*.0064-4.2,z*.0064+6.3):.5
   const n1=typeof _vnoise==='function'?_vnoise(x*.0108+1.3,z*.0108-2.7):.5
   const blend=_smoothstep(18,116,d+12*(n1-.5))
   const strike=z*.006+x*.0032+.71*r1+.33*r2
   const fold=1-Math.abs(2*_vnoise(x*.0036-.001*z+.34*r2,strike)-1)
   const cut=1-Math.abs(2*_vnoise(x*.014-z*.005+.47*n1,strike*1.63+.26*r2)-1)
   const ridge=fold*(25+35*r1)+n1*19+cut*cut*(6+12*fold)+_smoothstep(.47,.63,fold)*8
   const west=1-_smoothstep(-640,-180,x)
   return base*(1-blend)+blend*(23+24*r1+16*r2+ridge)*(1-.37*west)+rise*(49+43*r1)
  }
  function strip(xs,zs){
   const C=xs.length,R=zs.length,ps=new Float32Array(C*R*3),cs=new Float32Array(C*R*4),es=new Float32Array(C*R*4),idx=new Uint32Array((C-1)*(R-1)*6)
   let k=0,c4=0,t=0
   for(let j=0;j<R;j++)for(let i=0;i<C;i++){
    const x=xs[i],z=zs[j]
    if(x>=X0&&x<=X1&&z>=Z0&&z<=Z1){
     const index=(z-Z0)/STEPZ*GX+(x-X0)/STEPX
     ps[k]=x;ps[k+1]=HGRID[index];ps[k+2]=z
     cs.set(col.subarray(index*4,index*4+4),c4)
     es.set(ext.subarray(index*4,index*4+4),c4)
     k+=3;c4+=4
     continue
    }
    const y=apronY(x,z)
    ps[k]=x;ps[k+1]=y;ps[k+2]=z
    k+=3;c4+=4
   }
   for(let j=0;j<R;j++)for(let i=0;i<C;i++){
    const a=j*C+i,x=xs[i],z=zs[j],y=ps[a*3+1]
    c4=a*4
    if(x>=X0&&x<=X1&&z>=Z0&&z<=Z1)continue
    const l=i?i-1:i,r=i<C-1?i+1:i,u=j?j-1:j,v=j<R-1?j+1:j
    const sl=Math.hypot((ps[(j*C+r)*3+1]-ps[(j*C+l)*3+1])/(xs[r]-xs[l]),(ps[(v*C+i)*3+1]-ps[(u*C+i)*3+1])/(zs[v]-zs[u]))
    const wt=cgWeights(x,z,y,sl); cs[c4]=wt[0]; cs[c4+1]=wt[1]; cs[c4+2]=wt[2]; cs[c4+3]=.72
    es[c4]=Math.min(1,_smoothstep(.28,1.1,sl)*.9+.35); es[c4+1]=0; es[c4+2]=Math.min(1,_smoothstep(.36,1.0,sl)); es[c4+3]=0
   }
   for(let j=0;j<R-1;j++)for(let i=0;i<C-1;i++){
    const a=j*C+i,b=a+1,c=a+C,d=c+1
    idx[t++]=a;idx[t++]=c;idx[t++]=b;idx[t++]=b;idx[t++]=c;idx[t++]=d
   }
   const g=new T.BufferGeometry()
   g.setAttribute('position',new T.BufferAttribute(ps,3)); g.setAttribute('color',new T.BufferAttribute(cs,4)); g.setAttribute('aCg',new T.BufferAttribute(es,4)); g.setIndex(new T.BufferAttribute(idx,1)); g.computeVertexNormals()
   for(let i=0;i<ps.length;i+=3){
    const x=ps[i],z=ps[i+2]
    if(x<X0||x>X1||z<Z0||z>Z1)continue
    const index=(z-Z0)/STEPZ*GX+(x-X0)/STEPX
    g.attributes.normal.copyAt(i/3,geo.attributes.normal,index)
   }
   const m=new T.Mesh(g,landMat); m.receiveShadow=true; m.castShadow=false; m.name='chaoge_apron'; scene.add(m)
   return m
  }
  const xMain=[],zMain=[]
  for(let i=0;i<GX;i++)xMain.push(X0+i*STEPX)
  for(let j=0;j<GZ;j++)zMain.push(Z0+j*STEPZ)
  // 外扩步距：首圈 4m（精确边界→平滑剖面过渡带仅一窄条），其后均匀铺到 EX/EZ
  const xOff=[4,9,12],zOff=[4,9,12]
  for(let i=1;i<NX2;i++)xOff.push(12+(EX-12)*(i/(NX2-1))**1.26)
  for(let j=1;j<NZ2;j++)zOff.push(12+(EZ-12)*(j/(NZ2-1))**1.26)
  const xLo=xOff.slice().reverse().map(d=>X0-d),xHi=xOff.map(d=>X1+d)
  const zLo=zOff.slice().reverse().map(d=>Z0-d),zHi=zOff.map(d=>Z1+d)
  strip(xLo.concat(xMain,xHi),zLo.concat([Z0]))
  strip(xLo.concat(xMain,xHi),[Z1].concat(zHi))
  strip(xLo.concat([X0]),zMain)
  strip([X1].concat(xHi),zMain)
 }
 function groundY(x,z){
  // 与 PlaneGeometry 的三角剖分（对角线 b–d）完全一致的插值，使路线带/道具严格贴合渲染地形
  const u=Math.min(NX-1e-4,Math.max(0,(x+768)/STEPX)),v=Math.min(NZ-1e-4,Math.max(0,(z+384)/STEPZ))
  const ix=Math.floor(u),iz=Math.floor(v),fx=u-ix,fz=v-iz,i0=iz*GX+ix
  const h00=HGRID[i0],h10=HGRID[i0+1],h01=HGRID[i0+GX],h11=HGRID[i0+GX+1]
  return fx+fz<=1?h00+(h10-h00)*fx+(h01-h00)*fz:h11+(h01-h11)*(1-fx)+(h10-h11)*(1-fz)
 }

 // ---------- 材质 ----------
 const masonry=relief('wall',climate); masonry.userData.envK=.42
 const towerStone=relief('wall',climate); towerStone.color.setRGB(.28,.27,.28); towerStone.roughness=.86; towerStone.userData.envK=.34
 const basalt=relief('wall',climate); basalt.color.setRGB(.073,.076,.093); basalt.roughness=.8; basalt.userData.envK=.34
 const basaltDark=relief('wall',climate); basaltDark.color.setRGB(.003,.003,.006); basaltDark.roughness=.95; basaltDark.userData.envK=.08
 const rockMat=relief('cliff',climate); rockMat.color.setRGB(.42,.41,.395); rockMat.roughness=.94; rockMat.flatShading=true; rockMat.userData.envK=.30
 const cliffMat=relief('cliff',climate); cliffMat.userData.envK=.45
 const cliffWarmMat=relief('cliff',climate); cliffWarmMat.color.setRGB(.62,.34,.18); cliffWarmMat.userData.envK=.42
 const snowMat=new T.MeshStandardMaterial({color:0xdfe9f2,roughness:.78,metalness:0}); snowMat.userData.envK=.5
 const brass=bronzeTrim(); brass.userData.envK=.9
 const bark=relief('rock',climate); bark.color.setRGB(.44,.33,.25); bark.roughness=.96; bark.userData.envK=.25
 const darkWood=paint(0x2a1d15), redWood=paint(0x4a2519), ironMat=paint(0x2f2c2a)

 // ---------- 天空与光照 ----------
 const skyM=skydome(0)
 skyM.uniforms.lower.value=1
 skyM.uniforms.count.value=1
 const dome=new T.Mesh(new T.SphereGeometry(540,52,30),skyM); dome.frustumCulled=false; dome.renderOrder=-2; scene.add(dome)
 const sun=new T.DirectionalLight(0xffb970,2.5), hemi=new T.HemisphereLight(0xaac4ff,0x4a3f3f,.8)
 scene.add(sun,sun.target,hemi); sun.castShadow=true
 sun.shadow.mapSize.set(quality?2048:1024,quality?2048:1024)
 Object.assign(sun.shadow.camera,{left:-54,right:54,top:54,bottom:-54,near:1,far:260})
 sun.shadow.bias=-.00055; sun.shadow.normalBias=.035
 scene.fog=new T.FogExp2(0x66788c,.00034)

 // ---------- 湖面：避热湖（青绿开放水面 + 浮冰）、浸泡湖（青蓝冰湖，可解冻） ----------
 const CG_LK=CG_WATER
 const water=typeof buildChaogeWater==='function'?buildChaogeWater(scene,{floesHot:40,floesSoak:54,hotQ:1.19,soakQ:1.19,seed:4242}):null
 const hotLake=water?water.hotLake:null, soakLake=water?water.soakLake:null
 // 湖岸冰缘/冰沟/冰瀑共用的淡青冰材质
 const iceMat=new T.MeshStandardMaterial({color:0xb7d5e6,roughness:.16,metalness:.08,transparent:true,opacity:.86,envMapIntensity:1.25})
 iceMat.userData.envK=1.05
 function dashedRibbon(pts,width,yOff=.1,dash=1.7,gap=2.3){
  // 解锁捷径：断续石块带（按沿程距离相位切小段，杜绝沿线段外推）
  const g=group(struct)
  const mat=new T.MeshStandardMaterial({color:0xe9e2d0,roughness:.86,side:T.DoubleSide,polygonOffset:true,polygonOffsetFactor:-2,polygonOffsetUnits:-2})
  const segs=[],period=dash+gap,hw=width*.5
  let acc=0
  for(let i=1;i<pts.length;i++){
   const [ax,az]=pts[i-1],[bx,bz]=pts[i],L=Math.hypot(bx-ax,bz-az)
   if(L<1e-5)continue
   const tx=(bx-ax)/L,tz=(bz-az)/L,nx=-tz,nz=tx,n=Math.max(1,Math.ceil(L/.55))
   for(let j=0;j<n;j++){
    const d0=acc+j*L/n
    if(d0%period>=dash)continue
    const f0=j/n,f1=(j+1)/n,x0=ax+(bx-ax)*f0,z0=az+(bz-az)*f0,x1=ax+(bx-ax)*f1,z1=az+(bz-az)*f1
    const y0=groundY(x0,z0)+yOff,y1=groundY(x1,z1)+yOff
    segs.push(x0-nx*hw,y0,z0-nz*hw, x0+nx*hw,y0,z0+nz*hw, x1+nx*hw,y1,z1+nz*hw,
              x0-nx*hw,y0,z0-nz*hw, x1+nx*hw,y1,z1+nz*hw, x1-nx*hw,y1,z1-nz*hw)
   }
   acc+=L
  }
  if(segs.length){const gg=new T.BufferGeometry();gg.setAttribute('position',new T.Float32BufferAttribute(segs,3));gg.computeVertexNormals();const m=new T.Mesh(gg,mat);m.receiveShadow=true;m.frustumCulled=false;g.add(m)}
  return g
 }
 // 土路和冰沟直接烘入地表材质，消除悬空与穿插。
 // 解锁路径（石块虚线）
 for(const k of ['unlockRidge','unlockTransport']) dashedRibbon(CG_ROUTES[k].pts,1.15)

 // 浸泡湖解冻接口（0..1）：由水体模块把冰面逐步过渡为开放水面
 function setThaw(v){ water?.setThaw(T.MathUtils.clamp(v,0,1)) }

 // ---------- 岩石 / 砂砾 / 崖壁 ----------
 function keepClear(x,z,r){
  if(x<-760||x>760||z<-378||z>378)return false
  if(cgRouteDist(x,z)<r)return false
  for(const k of ['hot','soak']){if(cgLakeQ(CG_LK[k],x,z)<1.08)return false}
  if(Math.hypot(x-pyr.x,z-pyr.z)<64)return false
  return true
 }
 const erosion=chaogeErosion(nature,groundY,keepClear,rockMat)

 // 远景大岩块（高海拔/边界山脊上的粗粝露头，低密度点缀）
 {
  const big=new T.IcosahedronGeometry(1,2),a=big.attributes.position
  for(let i=0;i<a.count;i++){const x=a.getX(i),y=a.getY(i),z=a.getZ(i),f=1+.18*Math.sin(6*x+7*y)*Math.cos(z*8+4*x)+.08*Math.sin(21*z)*Math.sin(13*y);a.setXYZ(i,x*f+y*.16,y*f,z*f)}
  big.computeVertexNormals()
  const bigMat=relief('cliff',climate); bigMat.color.setRGB(.42,.41,.395); bigMat.roughness=.94; bigMat.flatShading=true; bigMat.userData.envK=.30
  const mesas=new T.InstancedMesh(big,bigMat,120),st=new T.Object3D(); let mi=0
  for(let i=0;i<1600&&mi<mesas.count;i++){
   const x=rr(-756,756),z=rr(-376,376),y=chaogeY(x,z)
   if(y<46||cgRouteDist(x,z)<22||cgLakeAt(x,z))continue
   if(Math.hypot(x-pyr.x,z-pyr.z)<118)continue
   let nearR=false; for(const rg of CG_REGION_LIST){if(Math.hypot(x-rg.x,z-rg.z)<rg.r+30){nearR=true;break}}
   if(nearR)continue
   const s=rr(4,12)*(0.75+rnd())*0.9
   st.position.set(x,y+s*.10,z); st.scale.set(s*(1.0+rnd()*.5),s*(.36+rnd()*.42),s*(.85+rnd()*.45)); st.rotation.set((rnd()-.5)*.3,rnd()*tau,(rnd()-.5)*.22); st.updateMatrix(); mesas.setMatrixAt(mi++,st.matrix)
  }
  mesas.count=mi; mesas.castShadow=true; mesas.receiveShadow=true; mesas.frustumCulled=false; nature.add(mesas)
 }

 // 裂谷崖壁：沿崖线堆叠崖石块，形成可见的 12–16 m 落差
 {
  const line=CG_RIFT_LINE,pts=[]
  for(let i=1;i<line.length;i++){
   const [ax,az]=line[i-1],[bx,bz]=line[i],L=Math.hypot(bx-ax,bz-az),n=Math.max(1,Math.round(L/4.2))
   for(let j=0;j<n;j++){const t=j/n;pts.push([ax+(bx-ax)*t,az+(bz-az)*t,Math.atan2(bx-ax,bz-az),i-1+t,n])}
  }
  const blocks=[]
  for(let i=0;i<pts.length;i++){
   const [x,z,ang]=pts[i]
   // 桥面法向：取崖线两侧各 6m 的地面落差
   const nx=Math.cos(ang),nz=-Math.sin(ang) // 垂直于切线
   const ys=groundY(x+nx*7+ (nx>0?5:-5)*0, z+nz*7)
   const yn=groundY(x-nx*7,z-nz*7)
   // 北侧（台地）更高：朝北方向为 -z 方向分量
   const north=groundY(x - nx*Math.sign(nx||1)*0 , z-5)
   const high=Math.max(ys,yn),low=Math.min(ys,yn)
   const h=high-low
   if(h<5||i<3||i>pts.length-4)continue
   blocks.push([x,z,ang,h,low])
  }
  const wallGeo=new T.BoxGeometry(1,1,1)
  const wall=new T.InstancedMesh(wallGeo,cliffMat,blocks.length*3+8),st=new T.Object3D(); let wi=0
  for(const [x,z,ang,h,low] of blocks){
   for(let k=0;k<2;k++){
    const w=rr(4.2,6.4),hh=h+rr(.5,2.2),dep=rr(2.4,3.8)
    st.position.set(x+rr(-.9,.9), low+hh*.5-.5, z+rr(-.5,.5)); st.scale.set(w,hh,dep); st.rotation.set(rr(-.05,.05),ang+rr(-.12,.12),rr(-.06,.06)); st.updateMatrix(); wall.setMatrixAt(wi++,st.matrix)
   }
   // 崖顶外挑的岩檐
   const w=rr(3.2,5.2); st.position.set(x,low+h+.35,z); st.scale.set(w,1.3,rr(3.2,4.4)); st.rotation.set(0,ang+rr(-.2,.2),rr(-.04,.04)); st.updateMatrix(); wall.setMatrixAt(wi++,st.matrix)
  }
  wall.count=wi; wall.castShadow=true; wall.receiveShadow=true; wall.frustumCulled=false; nature.add(wall)
  // 裂隙中的冰棱与碎冰
  const shard=new T.InstancedMesh(new T.IcosahedronGeometry(1,0),iceMat,150),st2=new T.Object3D(); let si=0
  for(let i=0;i<420&&si<shard.count;i++){
   const [x,z]=CG_ROUTES.altLower.pts[0], ptsL=CG_ROUTES.altLower.pts
   const seg=Math.floor(rnd()*(ptsL.length-1)),a=ptsL[seg],b=ptsL[seg+1],t=rnd()
   const px=a[0]+(b[0]-a[0])*t+rr(-5,5),pz=a[1]+(b[1]-a[1])*t+rr(-4,4)
   if(cgRouteDist(px,pz)<.9)continue
   const s=rr(.16,.62)
   st2.position.set(px,groundY(px,pz)+s*.25,pz); st2.scale.set(s*1.1,s*rr(.6,1.5),s); st2.rotation.set(rr(-.4,.4),rnd()*tau,rr(-.4,.4)); st2.updateMatrix(); shard.setMatrixAt(si++,st2.matrix)
  }
  shard.count=si; shard.castShadow=true; shard.receiveShadow=true; nature.add(shard)
  // 裂谷冰瀑：沿 C→D 崖线中段垂挂的冰棱与冰帘（青蓝冰晶自上层台地边缘泻入下层冰沟）
  {
   const iceCrystal=new T.MeshStandardMaterial({color:0xb9e2f2,roughness:.2,metalness:.04,transparent:true,opacity:.93,envMapIntensity:1.3}); iceCrystal.userData.envK=1.0
   const cascade=new T.InstancedMesh(new T.IcosahedronGeometry(1,0),iceCrystal,96),st=new T.Object3D(); let ciI=0
   for(let k=0;k<17;k++){
    const t=k/16,x=-236+t*80,z=126-t*19+rr(-1.4,1.4)
    const topY=groundY(x,z-8),botY=Math.min(groundY(x,z+10),groundY(x-3,z+10)),h=Math.max(3,topY-botY+1.6)
    st.position.set(x+rr(-.7,.7),botY+h*.46,z+rr(.4,1.4)); st.scale.set(rr(.4,.9),h*.48,rr(.35,.7)); st.rotation.set(rr(-.12,.12),rr(0,6),rr(-.2,.2)); st.updateMatrix(); cascade.setMatrixAt(ciI++,st.matrix)
    if(k%2===0){
     st.position.set(x+rr(-1.1,1.1),topY-h*.24,z+1.8+rr(0,1.2)); st.scale.set(rr(.8,1.7),h*.32,rr(.35,.6)); st.rotation.set(rr(-.06,.06),rr(0,6),rr(-.1,.1)); st.updateMatrix(); cascade.setMatrixAt(ciI++,st.matrix)
    }
   }
   cascade.count=ciI; cascade.castShadow=false; cascade.receiveShadow=true; cascade.frustumCulled=false; nature.add(cascade)
  }
  // 实例化层状崖壁/方山、风化巨石、碎石与冷区雪帽（独立模块 js/chaoge-rocks.js）
  if(typeof chaogeRocksUpgrade==='function'){
   rockUpgrade=chaogeRocksUpgrade({
    scene,nature,groundY,rnd,rr,seed:1337,rockMat,cliffMat,cliffWarmMat,snowMat,iceMat,
    pyramid:{x:pyr.x,z:pyr.z},routeClear:3.6,landmarkMargin:2,objects,
    coldFn:(x,z,y)=>typeof cgCold==='function'?cgCold(x,z,y):.5
   })
   // 巨石材质压暗：暖区灰褐、冷区蓝灰（贴近参考图岩石明度，不抢雪与湖水）
   nature.traverse(o=>{
    if(!o.isInstancedMesh||!o.material||!o.material.color)return
    const n=o.name||''
    if(n==='chaoge_boulders_warm'){o.material.color.setRGB(.34,.24,.16);o.material.needsUpdate=true}
    else if(n==='chaoge_boulders_cool'){o.material.color.setRGB(.19,.23,.29);o.material.needsUpdate=true}
    else if(n==='chaoge_snowcaps'){o.material.color.setRGB(.72,.77,.82);o.material.needsUpdate=true}
   })
  }
 }

 // ---------- 枯树（B 枯树火场及荒原零星） ----------
 {
  const trees=group(nature)
  function limb(at,heading,len,width,order,depth=0){
   const n=order>1?6:4; let p=at.clone(),v=heading.clone().normalize()
   for(let i=0;i<n;i++){
    const f=i/n
    v.add(new V((rnd()-.36)*.52,(rnd()-.33)*.44,(rnd()-.5)*.49)).normalize()
    const dest=p.clone().addScaledVector(v,len/n)
    const delta=dest.clone().sub(p),rd=width*(1-.69*f)
    const br=tube(trees,bark,...p.clone().lerp(dest,.5).toArray(),rd,delta.length()+rd*.86,'tusk')
    br.quaternion.setFromUnitVectors(new V(0,1,0),delta.normalize())
    if(order>0&&i>=2&&(i%2===0||order>=3)&&depth<4){
     const side=(i%2===1?1:-1)*(rnd()>.5?1:-1)
     limb(dest,v.clone().add(new V(side*(.55+rnd()*1.05),rnd()-.62,(rnd()-.5)*2)),len*(.32+rnd()*.34),rd*.61,order-1,depth+1)
    }
    p=dest
   }
  }
  const treeSpots=[[-486,106,10.5],[-506,112,5.2],[-522,96,4.6],[-476,84,4.2],[-536,114,3.8],[-470,116,3.4],
   [-668,176,4.2],[-640,206,3.6],[-316,186,3.8],[-238,166,3.2],[-44,42,3.6],[560,-236,3.8],[390,-236,3.2]]
  for(const [x,z,h] of treeSpots){
   const base=new V(x,groundY(x,z)-.25,z)
   objects.push([x,z,h*.045])
   limb(base,new V(-.42+rnd()*.49,1,0),h,.042*h,3)
   for(let i=0;i<5;i++)limb(base.clone().add(new V(0,.48,0)),new V(cos(i*1.26),-.62,sin(i*1.26)),h*.27,h*.024,0)
  }
  batch(trees)
 }
 // ---------- 火光 / 火盆 / 火炬 ----------
 const glowCanvas=document.createElement('canvas'); glowCanvas.width=glowCanvas.height=128
 {
  const gg=glowCanvas.getContext('2d'),gr=gg.createRadialGradient(64,64,0,64,64,64)
  gr.addColorStop(0,'#fffdf2');gr.addColorStop(.085,'#ff9e3896');gr.addColorStop(.26,'#ff67291c');gr.addColorStop(.46,'#fa451101');gr.addColorStop(1,'#fa5a1400')
  gg.fillStyle=gr;gg.fillRect(0,0,128,128)
 }
 const glowMat=new T.SpriteMaterial({map:new T.CanvasTexture(glowCanvas),blending:T.AdditiveBlending,transparent:true,depthWrite:false})
 const {fire,lamps,ignite}=hearths(scene,city,groundY,brass,glowMat,false)

 // ---------- 岩石几何（缩略岩 / 独石） ----------
 const boulderGeo=(()=>{
  const g=new T.IcosahedronGeometry(1,10),a=g.attributes.position
  for(let i=0;i<a.count;i++){const x=a.getX(i),y=a.getY(i),z=a.getZ(i),f=1+.088*(_fbm3(x*7+y*3,z*6-y*4)-.5)+.13*Math.sin(5*x+4*y)+.08*Math.sin(7*z+3*x);a.setXYZ(i,x*f+y*.18,y*f,z*f*.9)}
  g.computeVertexNormals();return g
 })()

 // ---------- 通用皮卷捆（D 营火旁 / H 干仓外） ----------
 const cgHideMat=new T.MeshStandardMaterial({color:0xc6ab8b,roughness:.9}); cgHideMat.userData.envK=.3
 const cgBandMat=paint(0x36251a)
 function bundle(x,y,z,yaw,sc=1){const g=group(struct,x,y,z);g.rotation.y=yaw;const roll=tube(g,cgHideMat,0,0,0,.2*sc,1.35*sc);roll.rotation.z=Math.PI/2;for(const sd of [-.47,.47]){const b=tube(g,cgBandMat,sd*sc,0,0,.214*sc,.085*sc);b.rotation.z=Math.PI/2}return g}

 // ---------- A：脚印、初生石坡路标 ----------
 {
  const mat=new T.MeshStandardMaterial({color:0x241e1a,roughness:1,transparent:true,opacity:.58,polygonOffset:true,polygonOffsetFactor:-2,polygonOffsetUnits:-2})
  const foot=new T.InstancedMesh(new T.CylinderGeometry(1,1,1,8),mat,150), st=new T.Object3D()
  let n=0,acc=0,onLeft=true
  const g=CG_ROUTES.gold.pts
  outer: for(let i=1;i<g.length;i++){
   const [ax,az]=g[i-1],[bx,bz]=g[i],L=Math.hypot(bx-ax,bz-az),steps=Math.ceil(L/.92)
   for(let j=0;j<steps;j++){
    const t=j/steps,x=ax+(bx-ax)*t,z=az+(bz-az)*t
    if(acc>150||n>=foot.count)break outer
    if(acc<4){acc+=L/steps;continue}
    let tx=bx-ax,tz=bz-az;const tl=Math.hypot(tx,tz)||1;tx/=tl;tz/=tl
    const side=onLeft?1:-1,ox=-tz*side*.3,oz=tx*side*.3
    st.position.set(x+ox,groundY(x+ox,z+oz)+.05,z+oz)
    st.rotation.set(0,Math.atan2(-tx,-tz),0); st.scale.set(.085,.02,.19); st.updateMatrix(); foot.setMatrixAt(n++,st.matrix)
    onLeft=!onLeft; acc+=L/steps
   }
  }
  foot.count=n; foot.receiveShadow=false; scene.add(foot)
 }

 // ---------- 路线石堆路标 ----------
 {
  const cairns=group(nature)
  const spots=[...CG_ROUTES.gold.pts.slice(1,24),...CG_ROUTES.altRidge.pts.slice(1),...CG_ROUTES.altPatrol.pts.slice(1)]
  for(let i=0;i<spots.length;i++){
   const [x,z]=spots[i],a=CG_ROUTES.gold.pts,prev=a[Math.max(0,Math.min(a.length-1,i-1))],next=a[Math.min(a.length-1,i+1)]
   let tx=next[0]-prev[0],tz=next[1]-prev[1];const l=Math.hypot(tx,tz)||1;tx/=l;tz/=l
   const s=(i%2?1:-1)*2.4, px=x-tz*s, pz=z+tx*s, gy=groundY(px,pz)
   if(cgLakeAt(px,pz))continue
   for(let k=0;k<3;k++){const w=.52-k*.13;const b=block(cairns,rockMat,px+rr(-.1,.1),gy+w*.5+k*.38,pz+rr(-.1,.1),w*2.2,w*1.3,w*1.9);b.rotation.y=rnd()*3;b.rotation.z=rr(-.12,.12)}
   objects.push([px,pz,.45])
  }
  batch(cairns)
 }

 // ---------- B：枯树火场（火塘、焦土、碎柴） ----------
 {
  const fx=-503,fz=86
  fire(fx,fz,0,'camp')
  const scorch=new T.Mesh(new T.CircleGeometry(5.4,28),new T.MeshStandardMaterial({color:0x120e0b,transparent:true,opacity:.55,roughness:1,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-1}))
  scorch.rotation.x=-Math.PI/2; scorch.position.set(fx,groundY(fx,fz)+.05,fz); scene.add(scorch)
  const by=groundY(-491,82)
  for(let i=0;i<6;i++){const a=i*1.13; rod(struct,darkWood,[-491+cos(a)*.55,by+.12+i*.07,82+sin(a)*.55],[-491+cos(a)*.55+1.4*cos(a+1.2),by+.12+i*.07,82+sin(a)*.55+1.4*sin(a+1.2)],.1)}
  fire(-487,84,1.5,'torch')
 }

 // ---------- C：缩影岩 ----------
 {
  const cg=group(nature,-297,groundY(-297,149),149)
  const main=piece(cg,boulderGeo,rockMat,-1.5,3.3,0,10.8,6.9,8.4); main.rotation.set(.05,.5,-.15)
  const b2=piece(cg,boulderGeo,rockMat,5.4,1.0,2.8,4.4,2.3,3.5); b2.rotation.set(.1,1.2,.1)
  const b3=piece(cg,boulderGeo,rockMat,-6.4,.65,-4.9,3.8,1.7,3.0); b3.rotation.set(0,2.1,0)
  objects.push([-298,149,5.4],[-291,152,2.3],[-302,144,2.1])
 }

 // ---------- D：石窗营地（石窗拱、皮帐、木箱、营火） ----------
 {
  const arch=group(struct,-41,groundY(-41,7),7); arch.rotation.y=-.58
  // 天然石窗：变形巨石沿半圆垒成拱（内空约 3.6 m 宽 × 5 m 高）
  for(let k=-5;k<=5;k++){
   const a=k/5*1.34,R=3.45+(Math.abs(k)%2)*.14,x=Math.sin(a)*R,y=Math.cos(a)*R*1.08+.5
   const b=piece(arch,boulderGeo,rockMat,x,y,rr(-.35,.35),1.6+rr(-.12,.15),1.48+rr(-.1,.14),1.38+rr(-.12,.12))
   b.rotation.set(rr(-.3,.3),rr(-.5,.5),-a+rr(-.08,.08))
  }
  for(const s of [-1,1]){
   const b=piece(arch,boulderGeo,rockMat,s*4.15,.7,rr(-.25,.25),1.85,1.55,1.7); b.rotation.set(rr(-.1,.1),rr(-.5,.5),s*.2)
   const b2=piece(arch,boulderGeo,rockMat,s*4.65,1.9,.5,1.2,1.25,1.25); b2.rotation.set(0,rr(0,1),s*.08)
   block(arch,brass,s*2.62,1.85,-1.15,.34,.2,.08); block(arch,brass,s*2.1,3.9,-1.02,.28,.16,.08)
  }
  // 石窗拱脚处的余火（暖光框住窗洞）
  fire(-44.2,3.2,0,'camp')
  // 皮帐（D 西侧）
  const tentMat=new T.MeshStandardMaterial({color:0x6a5240,roughness:.96,side:T.DoubleSide}); tentMat.userData.envK=.3
  const tg=group(struct,-69,groundY(-69,12),12); tg.rotation.y=.62
  const rr1=block(tg,tentMat,0,1.45,-.78,5.2,.06,2.5); rr1.rotation.x=-.74
  const rr2=block(tg,tentMat,0,1.45,.78,5.2,.06,2.5); rr2.rotation.x=.74
  for(const sx of [-2.35,2.35]){rod(tg,darkWood,[sx,0,-1.3],[sx,2.42,0],.06);rod(tg,darkWood,[sx,0,1.3],[sx,2.42,0],.06)}
  rod(tg,darkWood,[-2.48,2.42,0],[2.48,2.42,0],.055)
  objects.push([-69,12,2.1])
  // 木箱
  function crate(x,z,s,yaw){const gy=groundY(x,z),g=group(struct,x,gy+s*.5,z);g.rotation.y=yaw;block(g,darkWood,0,0,0,s,s,s);block(g,redWood,0,s*.5-.02,0,s*1.03,.08,s*1.03);for(const sd of [-1,1])block(g,brass,sd*s*.51,0,0,.05,s*1.02,s*.2);objects.push([x,z,s*.55]);return g}
  crate(-62,22,.95,.4); crate(-60.6,24.1,.72,-.2)
  // 皮卷卷轴（D 与 H 通用）
  const hideMat=new T.MeshStandardMaterial({color:0xc6ab8b,roughness:.9}); hideMat.userData.envK=.3
  const bandMat=paint(0x36251a)
  function bundle(x,y,z,yaw,sc=1){const g=group(struct,x,y,z);g.rotation.y=yaw;const roll=tube(g,hideMat,0,0,0,.2*sc,1.35*sc);roll.rotation.z=Math.PI/2;for(const sd of [-.47,.47]){const b=tube(g,bandMat,sd*sc,0,0,.214*sc,.085*sc);b.rotation.z=Math.PI/2}return g}
  bundle(-64.4,groundY(-64.4,20.4)+.22,20.4,.5,.9)
  fire(-64.5,27.5,0,'camp')
  fire(-41.5,4.4,1.7,'torch'); fire(-58,34,1.55,'torch')
 }

 // ---------- E：双星台地观测台 ----------
 {
  const gy=groundY(224,-110)
  piece(struct,new T.CylinderGeometry(10.4,11.6,.86,30),masonry,224,gy+.09,-110,1,1,1)
  const ring1=piece(struct,new T.TorusGeometry(8.0,.1,6,54),brass,224,gy+.54,-110,1,1,1); ring1.rotation.x=Math.PI/2
  const ring2=piece(struct,new T.TorusGeometry(3.3,.08,6,42),brass,224,gy+.54,-110,1,1,1); ring2.rotation.x=Math.PI/2
  const starMat=new T.MeshStandardMaterial({color:0xdcecff,emissive:0x86b8ff,emissiveIntensity:1.9,roughness:.3,side:T.DoubleSide}); starMat.userData.envK=.2
  for(const [rx,rz,rot] of [[-7.3,3.1,-.17],[6.5,-3.9,.15]]){
   const mx=224+rx,mz=-110+rz,mgy=groundY(mx,mz)
   const m=piece(struct,boulderGeo,rockMat,mx,mgy+2.5,mz,1.85,3.1,1.3); m.rotation.y=.42; m.rotation.z=rot
   const dirx=-rx,dirz=-rz; const dl=Math.hypot(dirx,dirz)
   const dx=mx+dirx/dl*2.15,dz=mz+dirz/dl*2.15,dy=mgy+3.35
   const d=piece(struct,new T.CircleGeometry(.84,28),starMat,dx,dy,dz,1,1,1); d.rotation.y=Math.atan2(dirx,dirz)
   const halo=piece(struct,new T.TorusGeometry(1.04,.06,6,30),brass,dx,dy,dz,1,1,1); halo.rotation.y=Math.atan2(dirx,dirz)
   objects.push([mx,mz,1.25])
  }
  const slab=block(struct,masonry,228,groundY(228,-108)+.46,-108,4.0,.24,1.9); slab.rotation.y=-.3; slab.rotation.x=.12
  const slabTrim=block(struct,brass,228,groundY(228,-108)+.62,-108,3.4,.07,.5); slabTrim.rotation.y=-.3
  fire(208,-92,1.75,'torch'); fire(239,-108,1.75,'torch')
 }

 // ---------- 旗帜立杆 / 门柱 ----------
 function pole(x,z,h,span,len){
  const gy=groundY(x,z)
  tube(struct,darkWood,x,gy+h*.5,z,.1,h)
  ball(struct,brass,x,gy+h+.18,z,.16,.2,.16)
  banners.push([x,gy+h-.35,z,span,len])
  objects.push([x,z,.3])
 }

 // ---------- F：巨摆外环（13 座同步巨摆） ----------
 function pillarAt(x,z,H,width){
  const gy=groundY(x,z)
  block(city,towerStone,x,gy+H*.5-.35,z,width,H+.9,width)
  for(const i of [.07,.17,.86,.96])block(city,brass,x,gy+i*H,z,width*1.18,.22,width*1.18)
  objects.push([x,z,width*.62])
 }
 function pendulum(x,z,H){
  const gy=groundY(x,z)
  for(const s of [-1,1])pillarAt(x+s*H*.28,z,H,H*.09)
  block(city,towerStone,x,gy+H,z,H*.72,H*.08,H*.094)
  const g=group(scene,x,gy+H,z)
  suspension(city,g,x,z,H,towerStone,brass)
  banners.push([x-Math.sign(x)*H*.28,gy+H-.61,z+1,1.34,4.38])
  swings.push(g)
 }
 for(const [x,z,H] of CG_PENDULUMS) pendulum(x,z,H*1.08)
 pole(432,-44,8.2,1.5,4.8); pole(470,-66,8.2,1.5,4.8); pole(584,-114,7.6,1.35,4.2)
 for(const [x,z,h] of [[426,-30,1.8],[478,-60,1.8],[524,-86,1.8],[572,-66,1.8],[610,-98,1.85],[644,-126,1.9]]) fire(x,z,h,'torch')

 // ---------- G：朝歌王宫 · 金字塔与洞门 ----------
 const pout=[-0.25,.9683]
 const gPortal=[pyr.corners[0][0],pyr.corners[0][1]]
 {
  // 八角石台基
  const plinth=piece(struct,new T.CylinderGeometry(79,86,2.8,8),masonry,pyr.x,pyr.ground-1.42,pyr.z,1,1,1); plinth.rotation.y=Math.PI/8
  const trim=piece(struct,new T.TorusGeometry(78.2,.26,6,64),brass,pyr.x,pyr.base-.06,pyr.z,1,1,1); trim.rotation.x=Math.PI/2
  // 阶梯金字塔：8 层收分 + 外挑檐口（塔高 104 m，参考图黑色巨构）
  const P=[],Nrm=[],Idx=[]; const levels=[1,.865,.735,.61,.49,.375,.265,.16,.07,0]
  const apexY=pyr.ground+104
  const corners=pyr.corners.map(([cx,cz])=>[cx-pyr.x,cz-pyr.z])
  const yAt=s=>apexY-(apexY-pyr.base)*s
  function addTri(a,b,c){const ux=b[0]-a[0],uy=b[1]-a[1],uz=b[2]-a[2],vx=c[0]-a[0],vy=c[1]-a[1],vz=c[2]-a[2];const nx=uy*vz-uz*vy,ny=uz*vx-ux*vz,nz=ux*vy-uy*vx;const mx=(a[0]+b[0]+c[0])/3,mz=(a[2]+b[2]+c[2])/3;const outward=nx*mx+nz*mz;const base=P.length/3;if(outward>=0){P.push(...a,...b,...c)}else{P.push(...a,...c,...b)}Idx.push(base,base+1,base+2);Nrm.push(nx,ny,nz,nx,ny,nz,nx,ny,nz)}
  for(let k=0;k<levels.length-1;k++){
   const s0=levels[k],s1=levels[k+1],y0=yAt(s0),y1=yAt(s1),lip=s0*1.018
   const r0=corners.map(([cx,cz])=>[cx*s0,y0,cz*s0]),r1=corners.map(([cx,cz])=>[cx*Math.max(0,s1),y1,cz*Math.max(0,s1)])
   for(let i=0;i<4;i++){
    const j=(i+1)%4
    // 每层下缘的外挑檐口
    const ly=y0-.55
    const l0=[r0[i][0]*1.018,ly,r0[i][2]*1.018],l1=[r0[j][0]*1.018,ly,r0[j][2]*1.018]
    addTri(l0,r0[i],r0[j]); addTri(l0,r0[j],l1)
    if(s1<=0.0001){addTri(r0[i],r0[j],[0,y1,0])}
    else{addTri(r0[i],r0[j],r1[j]);addTri(r0[i],r1[j],r1[i])}
   }
  }
  const pyrGeo=new T.BufferGeometry()
  pyrGeo.setAttribute('position',new T.Float32BufferAttribute(P,3)); pyrGeo.setAttribute('normal',new T.Float32BufferAttribute(Nrm,3)); pyrGeo.setIndex(Idx); pyrGeo.computeVertexNormals()
  const pyrMesh=new T.Mesh(pyrGeo,basalt); pyrMesh.position.set(pyr.x,0,pyr.z); pyrMesh.castShadow=false; pyrMesh.receiveShadow=true; pyrMesh.frustumCulled=false; struct.add(pyrMesh)
  // 洞门
  const portal=group(struct,gPortal[0],pyr.base-.05,gPortal[1]); portal.rotation.y=Math.atan2(pout[0],pout[1])
  for(const s of [-1,1]){
   block(portal,basalt,s*2.5,2.55,.55,1.95,5.1,2.9)
   for(let k=0;k<3;k++)block(portal,brass,s*2.5,1.15+k*1.28,2.02,.28,.36,.1)
   block(portal,brass,s*2.5,4.86,2.03,.95,.22,.12)
  }
  block(portal,basalt,0,5.46,.55,7.9,1.5,3.3)
  block(portal,basalt,0,6.5,.78,9.3,.68,4.0)
  block(portal,brass,0,5.46,2.23,5.8,.34,.1)
  block(portal,basaltDark,0,2.36,.12,3.05,4.55,.55)
  for(let k=0;k<3;k++)block(portal,masonry,0,-.02+k*.1,2.65+k*.8,8.8+k*.7,.34,1.2)
  block(portal,masonry,0,-.62,2.9,9.8,1.5,4.4)
  // 门内暖光（参考图：黑色塔基上一扇橙色发光矮门）
  piece(portal,new T.PlaneGeometry(2.75,4.0),new T.MeshBasicMaterial({color:0xff8a34}),0,2.38,.44,1,1,1)
  piece(portal,new T.PlaneGeometry(1.7,3.0),new T.MeshBasicMaterial({color:0xffc271}),0,2.25,.46,1,1,1)
  fire(gPortal[0]+pout[0]*2.2,gPortal[1]+pout[1]*2.2,1.25,'bowl')
  fire(gPortal[0]+pout[0]*4.3-2.0,gPortal[1]+pout[1]*4.3+.5,1.9,'torch')
  fire(gPortal[0]+pout[0]*4.3+2.0,gPortal[1]+pout[1]*4.3-.5,1.9,'torch')
  pole(gPortal[0]+pout[0]*5.0+2.9,gPortal[1]+pout[1]*5.0+.75,8.0,1.5,4.8)
  pole(gPortal[0]+pout[0]*5.0-2.9,gPortal[1]+pout[1]*5.0-.75,8.0,1.5,4.8)
 }

 // ---------- H：干仓湖岸（长仓、石阶码头、广场、皮卷堆） ----------
 {
  const wx=533,wz=-272,gy=groundY(wx,wz)
  const hall=group(struct,wx,gy,wz)
  block(hall,masonry,0,-.35,0,13.4,2.1,29.4)
  for(const s of [-1,1]){
   block(hall,masonry,0,3.3,s*12.6,11.6,6.6,1.1)
   block(hall,masonry,s*5.3,3.3,0,1.1,6.6,26.0)
  }
  // 西立面：门洞居中，两侧石墩
  for(const s of [-1,1])block(hall,masonry,-5.3,3.3,s*9.05,1.15,6.6,7.1)
  block(hall,masonry,-5.3,6.0,0,1.25,1.25,11.2)
  block(hall,basaltDark,-3.64,3.1,0,.14,5.6,11.2)
  for(const s of [-1,1]){block(hall,brass,-5.28,3.3,s*5.55,.36,6.2,.36);block(hall,brass,-5.3,6.0,s*4.1,1.34,.2,.36)}
  block(hall,brass,-5.32,5.35,0,1.3,.3,6.8)
  // 叠涩石屋顶，脊线沿 z
  for(let j=0;j<9;j++){const w=13.7-j*.88;block(hall,j%3===1?brass:masonry,0,6.72+j*.42,0,w,.42,29.9-j*.82)}
  const ridge=tube(hall,brass,0,10.95,0,.17,23.2); ridge.rotation.x=Math.PI/2
  for(const sx of [-1,1])for(const sz of [-1,1]){block(hall,masonry,sx*5.55,3.45,sz*12.85,1.55,6.9,1.55);block(hall,brass,sx*5.55,7.02,sz*12.85,1.88,.42,1.88)}
  hall.scale.set(1.22,1.26,1.22)
  // 广场石台
  const plazaTop=15.86+.42
  piece(struct,new T.CylinderGeometry(10.6,11.4,.84,26),masonry,512,15.86,-272,1,1,1)
  const pr=piece(struct,new T.TorusGeometry(8.9,.075,6,54),brass,512,plazaTop+.02,-272,1,1,1); pr.rotation.x=Math.PI/2
  // 广场到湖岸的宽石阶（向西入水）
  for(let k=0;k<6;k++){
   const sx=509.0-k*2.05, sy=groundY(508,-272)-k*.5
   block(struct,masonry,sx,sy-.12,-272,2.45,.56,10.4)
  }
  for(const s of [-1,1]){const bx=511.8,bz=-272+s*5.6,by=groundY(bx,bz); block(struct,masonry,bx,by+.65,bz,1.1,1.5,1.1); ball(struct,brass,bx,by+1.5,bz,.32,.36,.32)}
  // 仓外皮卷堆（南墙外一排）
  for(let i=0;i<10;i++){
   const bx=521.2+i*2.1, bz=-252.2+rr(-.3,.3), by=groundY(bx,bz)
   bundle(bx,by+.23+((i%3===1)?.4:0),bz,rr(-.08,.08),.95)
  }
  const hg=group(struct,507,groundY(507,-262),-262)
  fire(506,-264,.5,'camp'); fire(518,-282,.5,'camp')
  fire(500.5,-277.5,1.55,'torch'); fire(505.5,-266.5,1.7,'torch'); fire(523,-260.2,1.6,'torch')
  pole(497,-257.5,6.4,1.2,3.8); pole(498,-288,6.4,1.2,3.8)
 }

 // ---------- 汇总静态几何 + 火光/拉绳队/旗帜 ----------
 batch(city); batch(struct)
 const workers=ropeTeams(scene,swings.filter((_,i)=>i%2===0),groundY)
 const wave=standards(scene,banners)
 // hearths.ignite 是一次性工厂：创建 3 盏点光池与火焰层并返回每帧更新闭包，只能在火源全部登记后调用一次
 const igniteFn=ignite()

 // ---------- 角色：主角（海人）、周文王与追随者（A）、纣王（G）、甲士（H） ----------
 const hero=adventurer(scene,0)
 hero.node.position.set(-704,groundY(-704,204),204); hero.node.rotation.y=-1.16
 const npcTeam=[]
 function spawnNpc(style,x,z,yaw){const a=adventurer(scene,style);a.node.position.set(x,groundY(x,z),z);a.node.rotation.y=yaw;npcTeam.push(a);return a}
 spawnNpc(1,-692,195,2.05); // 周文王
 spawnNpc(3,-686,198,2.35); // 追随者
 { const dx=gPortal[0]+pout[0]*9.5,dz=gPortal[1]+pout[1]*9.5; spawnNpc(2,dx,dz,Math.atan2(-pout[0],-pout[1])) } // 纣王立于洞门外
 spawnNpc(2,502,-265,-2.3) // 干仓甲士
 const contact=grounded(scene,[hero,...npcTeam],groundY)
 const detail=gravelRange(scene)

 // ---------- 天空 / 时间状态与每帧更新 ----------
 const envState={key:''},_cgFogCol=new T.Color(),_cgSunV=new T.Vector3(),_cgFwd=new T.Vector3()
 function update(t,dt,p,cam,state){
  erosion.update(cam)
  if(landMat.userData.sunShade)landMat.userData.sunShade.value=state==='dusk'?1:0
  const st=CG_SKY_STATES[state]||CG_SKY_STATES.dusk
  const u=skyM.uniforms,sd=st.sunDir
  u.clock.value=t; u.sun.value.set(sd[0],sd[1],sd[2]).normalize()
  u.twilight.value=st.twilight; u.azure.value=st.azure; u.count.value=st.count
  dome.position.copy(cam.position)
  sun.color.set(st.sunCol); sun.intensity=st.sunInt
  const hl=Math.hypot(sd[0],sd[2])||1
  // 俯瞰/飞行时阴影焦点跟随镜头落点（而非悬在空中的相机），让崖壁、巨摆与金字塔的投影落入 108m 阴影盒
  let sx=p.x,sy=p.y,sz=p.z
  const sc=sun.shadow.camera
  if(p.y>105){
   _cgFwd.set(0,0,-1).applyQuaternion(cam.quaternion)
   const tt=Math.min(760,Math.max(12,(p.y-40)/Math.max(.20,-_cgFwd.y)))
   sx=Math.min(724,Math.max(-724,p.x+_cgFwd.x*tt)); sz=Math.min(356,Math.max(-356,p.z+_cgFwd.z*tt))
   sy=Math.max(8,Math.min(112,chaogeY(sx,sz)))
  }
  const hr=p.y>105?260:54,hf=p.y>105?560:260
  if(sc.right!==hr){sc.left=-hr;sc.right=hr;sc.top=hr;sc.bottom=-hr;sc.far=hf;sc.updateProjectionMatrix()}
  sun.position.set(sx+sd[0]/hl*92,sy+Math.max(16,sd[1]*105),sz+sd[2]/hl*92)
  sun.target.position.set(sx,sy,sz); sun.target.updateMatrixWorld()
  hemi.color.set(st.hemiCol); hemi.groundColor.set(st.hemiGnd); hemi.intensity=st.hemiInt
  scene.fog.color.set(st.fogCol); scene.fog.density=st.fogDen*(cam.position.y>100?.46:1)
  _cgFogCol.set(st.fogCol).multiplyScalar(.82); skyM.uniforms.lowerCol.value.set(_cgFogCol.r,_cgFogCol.g,_cgFogCol.b)
  if(water){_cgSunV.set(sd[0],sd[1],sd[2]).normalize(); water.tick(t,_cgSunV,scene.fog.color,scene.fog.density)}
  for(const g of swings){g.userData.phase=t*.784;g.rotation.z=sin(g.userData.phase)*.197}
  wave(t); workers?.(); igniteFn?.(t,dt,p,false,0)
  envState.key=state+'|'+Math.round(st.twilight*20)+'|'+Math.round(st.azure*20)+'|'+st.count
 }
 function graphics(){
  const n=quality?2048:1024
  if(sun.shadow.mapSize.x!==n){sun.shadow.dispose();sun.shadow.map=sun.shadow.mapPass=null;sun.shadow.mapSize.set(n,n)}
 }
 function dispose(){
  water?.dispose()
  erosion.dispose()
  landMat.dispose()
  scene.traverse(o=>{if(o.geometry)o.geometry.dispose();if(o.material){const ms=Array.isArray(o.material)?o.material:[o.material];for(const m of ms){if(!m.userData?.shared){m.map?.dispose?.();m.dispose?.()}}}})
 }

 // 材质共享标记，避免切换场景时误释放材质库贴图
 for(const m of [landMat,masonry,basalt,basaltDark,towerStone,rockMat,cliffMat,cliffWarmMat,snowMat,brass,bark,iceMat]){m.userData.shared=true}

 return {scene,hero,team:npcTeam,objects,swings,lamps,floor:groundY,surface:groundY,detail,contact,reflection:null,graphics,dispose,
  environment:{sky:skyM,get key(){return envState.key}},skyState:'dusk',update,setThaw,
  bounds:CHAOGE_BOUNDS,pyr,portal:gPortal,hotLake,soakLake,workers,wave,ignite:igniteFn,water,rockUpgrade}
}
