'use strict'
// 三体 · 朝歌之路 — 首章 1536 × 768 m 外景设计数据与高程场（不依赖 THREE，可用于 Node 校验）。
// 设计坐标：East 0..1536（西→东），North 0..768（南→北），y = 标高（米）。
// 引擎坐标：x = East - 768，z = 384 - North，y = 标高。朝歌室内使用单独局部坐标。
const CHAOGE_BOUNDS={minX:-756,maxX:756,minZ:-378,maxZ:378}
const CG_WATER={hot:{x:34,z:-66,rx:94,rz:42,rot:-0.06,y:26.0,floor:22.8},soak:{x:404,z:-291,rx:102,rz:43,rot:0.08,y:12.5,floor:8.9}}
const CG_PYRAMID={x:676,z:-208,base:37.8,apex:37.8+84,half:58,corners:[[661.5,-151.9],[619.9,-222.5],[690.5,-264.1],[732.1,-193.5]],ground:37.6}

// 地标：A–H（设计坐标系坐标 + 引擎坐标 + 标高 + 交互半径）
const CG_REGION_LIST=[
 {id:'A',key:'dawn', name:'灰白曙光', east:64, north:180, elev:12, r:52, sub:'初生石坡 · 两人剪影',
  desc:'顺着冻土上的脚印与两道剪影，追上周文王与追随者。风里只有薄薄的天光和远处的雷声。'},
 {id:'B',key:'tree', name:'枯树火场', east:272, north:292, elev:24, r:48, sub:'枯树 · 熄灭的火塘',
  desc:'半人高的木箱里，细沙正一层层漏过五层方格。枯树下还剩一塘余烬，拾柴、打火，暖一暖冻僵的手。'},
 {id:'C',key:'rock', name:'缩影岩', east:484, north:228, elev:7, r:56, sub:'低岩投影 · 岩后两条足迹',
  desc:'低岩只遮得住一面。太阳爬过岩顶前，先选好新的影子——岩后留着两条脚印，通向断层上下两路。'},
 {id:'D',key:'camp', name:'石窗营地', east:712, north:360, elev:31, r:58, sub:'石窗后的火点 · 避热湖浅滩',
  desc:'天然石窗框住营火，也框住崖下的冰沟。上路贴壁横移，下路沿冰沟绕行，两条路都看得见石窗里的火光。'},
 {id:'E',key:'stars', name:'双星台地', east:988, north:486, elev:62, r:60, sub:'一对移动星盘 · 风蚀鞍部',
  desc:'台地高踞湖东，风蚀鞍部把风声拉成长鸣。把两次观测叠在同一块石刻基线上——固定星点重合，两个亮盘已经移位。'},
 {id:'F',key:'pendulum', name:'巨摆外环', east:1220, north:438, elev:26, r:70, sub:'塔脚甲士 · 塔影间的宫门火点',
  desc:'十余座巨塔立于同一片洼地，石球以同一节律掠过地面。号子、绳响与摆锤回程共用相位，八秒一轮，四秒一隙。'},
 {id:'G',key:'gate', name:'王宫洞门', east:1430, north:538, elev:38, r:54, sub:'矮洞门 · 黑暗中的鼎火 · 正午湖光',
  desc:'金字塔南角的门洞低得需要俯身。穿过长隧，黑暗尽头是青铜鼎火；殿顶方孔会在正午漏下一束湖光。'},
 {id:'H',key:'store', name:'干仓湖岸', east:1280, north:656, elev:16, r:58, sub:'湖岸石仓 · 庆典 · 雪埋金字塔',
  desc:'浸泡湖东岸的长仓与坡道，庆典的火盆一晚比一晚密。八天之后，雪会从水、干冰一路埋到金字塔顶。'}
]
const CG_REGIONS={}
for(const r of CG_REGION_LIST){
 r.x=r.east-768; r.z=384-r.north
 CG_REGIONS[r.id]=r
}
const CG_CE=(east,north)=>[east-768,384-north]

// 路线（设计坐标 East/North），折线节点与设计图 route.svg 一致。
const CG_ROUTES={
 gold:{color:0xd6b16a,width:2.5,points:[
  [64,180],[112,201],[158,280],[230,258],[272,292],[332,344],[382,280],[430,277],[484,228],[506,311],
  [601,368],[648,339],[712,360],[762,390],[832,380],[927,453],[988,486],[1032,431],[1105,440],[1162,391],
  [1220,438],[1291,476],[1356,461],[1430,538],[1366,577],[1342,640],[1280,656]]},
 altLower:{color:0x8fc7d4,width:1.9,ice:true,points:[[484,228],[558,175],[644,217],[678,300],[712,360]]},
 altRidge:{color:0x8fa6b4,width:1.9,points:[[712,360],[633,468],[782,538],[865,575],[988,486]]},
 altPatrol:{color:0x8fa6b4,width:1.9,points:[[1220,438],[1260,345],[1379,381],[1430,538]]},
 unlockLadder:{color:0xede8d8,width:1.4,dash:true,points:[[643,218],[611,275],[600,357]]},
 unlockRidge:{color:0xede8d8,width:1.4,dash:true,points:[[861,568],[747,496],[694,477],[682,429],[709,389]]},
 unlockTransport:{color:0xede8d8,width:1.4,dash:true,points:[[1280,656],[1171,613],[1130,527],[1209,447]]}
}
for(const k in CG_ROUTES){CG_ROUTES[k].pts=CG_ROUTES[k].points.map(([e,n])=>CG_CE(e,n))}
const cgGold=CG_ROUTES.gold.pts

// 裂谷：悬崖边缘折线（引擎坐标，方向 C → D；北侧为上层台地，南侧为下层冰沟）
const CG_RIFT_LINE=[[-284,156],[-245,128],[-200,120],[-158,108],[-118,88],[-84,62],[-56,24]]

// 巨摆阵：外环 + 内阵（与主线、巡道、运卷道保持间距）
const CG_PENDULUMS=[
 [416,-72,17.5],[438,-96,19.0],[474,-102,19.5],[512,-110,18.0],[563,-118,19.0],[604,-128,18.0],
 [472,-150,20.5],[518,-162,21.0],[566,-172,20.0],[420,-128,18.0],[446,-174,17.0],
 [530,-206,16.5],[552,-224,17.5]
]

// ---------- 高程场：增广高斯 RBF 锚点 + 多层台地/陡崖/冲沟/山脊 + 湖盆 / 裂谷 / 局部噪声 ----------
// [engineX, engineZ, elevation]
const CG_ANCHORS=[
 // 主线 A→H（控制全线可走的纵坡）
 ...[[-704,204,12],[-656,183,13.5],[-610,104,17],[-538,126,20.5],[-496,92,24],[-436,40,22.5],[-386,104,17.5],
    [-338,107,13],[-284,156,7],[-262,73,24.5],[-167,16,29.5],[-120,45,30],[-56,24,31],[-6,-6,29.5],[64,4,30.5],
    [110,-28,32.5],[159,-69,40],[186,-82,48.5],[205,-93,55],[220,-102,62],[264,-47,50],[337,-56,39],[394,-7,31],[452,-54,26],[523,-92,27],[588,-77,31],
    [662,-154,38],[598,-193,34],[574,-256,24],[512,-272,16]],
 // 旧仓脊线（北侧高路）
 [-135,-84,35],[14,-154,42],[97,-191,39],
 // 避摆巡道（F→G 南侧外环）
 [492,39,25],[611,3,31],[636,-76,34],
 // 解锁连接：运卷道、湖西回营、绳梯上层
 [403,-229,22],[362,-143,24],[441,-63,25],
 [-21,-112,36],[-74,-93,34],[-86,-45,31.5],[-59,-5,29.5],
 // 双湖岸线（保证岸高于水位）
 [-70,-30,30.5],[140,-52,36],[-64,-104,32],[100,-24,31.5],[330,-248,24],[560,-248,20],[470,-210,24],[150,-130,38],
 [90,-116,31],[118,-98,33.5],[136,-82,35.5],
 // 王宫金字塔基座平台
 [676,-208,37.6],[620,-222,37.2],[732,-193,37.2],[690,-264,37.2],
 // 远景山脊与边界围合（不可达的背景地形）
 [-690,-290,86],[-500,-310,68],[-740,-80,60],[-250,-330,68],[-30,-310,62],[150,-335,58],[620,-350,52],
 [-560,330,55],[-300,340,48],[30,340,52],[300,315,72],[560,330,86],[700,300,92],
 [752,-60,60],[752,70,64],[-750,120,55],[-720,330,50],[-120,-250,58],[250,-250,40],[340,180,46],
 [-420,250,38],[-200,300,34],[140,240,44],[420,140,42]
]
function _solveLinear(A,b){
 const n=b.length
 for(let i=0;i<n;i++){
  let p=i
  for(let j=i+1;j<n;j++)if(Math.abs(A[j][i])>Math.abs(A[p][i]))p=j
  if(p!==i){const t=A[i];A[i]=A[p];A[p]=t;const tb=b[i];b[i]=b[p];b[p]=tb}
  const d=A[i][i]||1e-12
  for(let j=i+1;j<n;j++){
   const f=A[j][i]/d
   if(!f)continue
   for(let k=i;k<n;k++)A[j][k]-=f*A[i][k]
   b[j]-=f*b[i]
  }
 }
 const x=new Array(n).fill(0)
 for(let i=n-1;i>=0;i--){
  let s=b[i]
  for(let k=i+1;k<n;k++)s-=A[i][k]*x[k]
  x[i]=s/(A[i][i]||1e-12)
 }
 return x
}
function _makeRBF(anchors,sigma=66){
 const n=anchors.length,N=n+3,SC=100
 const M=Array.from({length:N},()=>new Array(N).fill(0)),rhs=new Array(N).fill(0)
 const phi=(i,j)=>{const dx=(anchors[i][0]-anchors[j][0])/SC,dz=(anchors[i][1]-anchors[j][1])/SC;return Math.exp(-(dx*dx+dz*dz)/(2*(sigma/SC)**2))}
 for(let i=0;i<n;i++){
  for(let j=0;j<n;j++)M[i][j]=phi(i,j)
  M[i][n]=1;M[i][n+1]=anchors[i][0]/SC;M[i][n+2]=anchors[i][1]/SC
  rhs[i]=anchors[i][2]
  M[n][i]=1;M[n+1][i]=anchors[i][0]/SC;M[n+2][i]=anchors[i][1]/SC
 }
 const sol=_solveLinear(M,rhs)
 // 预打平锚点与权重；每点仅一次 1/SC 除法，避免循环内嵌套取数组
 const w=new Float64Array(n),ax=new Float64Array(n),az=new Float64Array(n)
 for(let i=0;i<n;i++){w[i]=sol[i];ax[i]=anchors[i][0]/SC;az[i]=anchors[i][1]/SC}
 const c0=sol[n],c1=sol[n+1],c2=sol[n+2],inv=1/(2*(sigma/SC)**2)
 return (x,z)=>{
  const u=x/SC,v=z/SC
  let h=c0+c1*u+c2*v
  for(let i=0;i<n;i++){
   const dx=u-ax[i],dz=v-az[i]
   h+=w[i]*Math.exp(-(dx*dx+dz*dz)*inv)
  }
  return h
 }
}
const _cgBase=_makeRBF(CG_ANCHORS,68)

function _smoothstep(a,b,x){const t=Math.min(1,Math.max(0,(x-a)/(b-a)));return t*t*(3-2*t)}
function _segDist(pts,x,z){
 // 返回 {d: 距离, t: 沿折线归一化参数(按弧长), sd: 切向 × (p-a) 的符号距离（左正右负）}
 // 无临时数组分配（世界着色/校验会高频调用）
 let tot=0
 for(let i=1;i<pts.length;i++){const ex=pts[i][0]-pts[i-1][0],ez=pts[i][1]-pts[i-1][1];tot+=Math.sqrt(ex*ex+ez*ez)}
 let best=1e18,tb=0,sb=0,acc=0
 for(let i=1;i<pts.length;i++){
  const ax=pts[i-1][0],az=pts[i-1][1],ex=pts[i][0]-ax,ez=pts[i][1]-az,L2=ex*ex+ez*ez,L=Math.sqrt(L2)
  let u=((x-ax)*ex+(z-az)*ez)/L2;u=u<0?0:u>1?1:u
  const dx=x-(ax+ex*u),dz=z-(az+ez*u),d2=dx*dx+dz*dz
  if(d2<best){best=d2;tb=(acc+u*L)/tot;sb=(ex*dz-ez*dx)>=0?1:-1}
  acc+=L
 }
 const d=Math.sqrt(best)
 return {d,t:tb,sd:sb*d}
}
// 所有道路（主线 + 支线 + 解锁路）用于保留走廊与 1.5 km 路线校验
const CG_ALL_ROUTES=[CG_ROUTES.gold,CG_ROUTES.altLower,CG_ROUTES.altRidge,CG_ROUTES.altPatrol,CG_ROUTES.unlockLadder,CG_ROUTES.unlockRidge,CG_ROUTES.unlockTransport]
// 预打平路线段（无分配、轻量求最近走廊距离；与逐段 _segDist 等价）
const _CG_SEGS=(()=>{
 const ax=[],az=[],ex=[],ez=[],il2=[]
 for(const rt of CG_ALL_ROUTES)for(let i=1;i<rt.pts.length;i++){
  const a=rt.pts[i-1],b=rt.pts[i],dx=b[0]-a[0],dz=b[1]-a[1],l2=dx*dx+dz*dz
  if(l2<1e-9)continue
  ax.push(a[0]);az.push(a[1]);ex.push(dx);ez.push(dz);il2.push(1/l2)
 }
 return {n:ax.length,ax:Float64Array.from(ax),az:Float64Array.from(az),ex:Float64Array.from(ex),ez:Float64Array.from(ez),il2:Float64Array.from(il2)}
})()
function cgRouteDist(x,z){
 const ax=_CG_SEGS.ax,az=_CG_SEGS.az,ex=_CG_SEGS.ex,ez=_CG_SEGS.ez,il2=_CG_SEGS.il2,n=_CG_SEGS.n
 let best=1e18
 for(let i=0;i<n;i++){
  const dx0=x-ax[i],dz0=z-az[i]
  let u=(dx0*ex[i]+dz0*ez[i])*il2[i]
  if(u<0)u=0;else if(u>1)u=1
  const dx=dx0-ex[i]*u,dz=dz0-ez[i]*u,d=dx*dx+dz*dz
  if(d<best)best=d
 }
 return Math.sqrt(best)
}
// 裂谷折线预计算（供高程场沿程参数 t 与有符号距离查询，不分配临时数组）
const _CG_RIFT=(()=>{
 const ax=[],az=[],ex=[],ez=[],il2=[],len=[],cum=[]
 let total=0
 for(let i=1;i<CG_RIFT_LINE.length;i++){
  const a=CG_RIFT_LINE[i-1],b=CG_RIFT_LINE[i],dx=b[0]-a[0],dz=b[1]-a[1],l=Math.hypot(dx,dz)
  ax.push(a[0]);az.push(a[1]);ex.push(dx);ez.push(dz);len.push(l);cum.push(total);il2.push(1/(l*l));total+=l
 }
 return {n:ax.length,ax:Float64Array.from(ax),az:Float64Array.from(az),ex:Float64Array.from(ex),ez:Float64Array.from(ez),len:Float64Array.from(len),cum:Float64Array.from(cum),il2:Float64Array.from(il2),total}
})()
const _cgRiftTmp={d:0,t:0,sd:0}
function _riftInfo(x,z){
 const R=_CG_RIFT,ax=R.ax,az=R.az,ex=R.ex,ez=R.ez,il2=R.il2,len=R.len,cum=R.cum
 let best=1e18,bt=0,bs=0
 for(let i=0;i<R.n;i++){
  const dx0=x-ax[i],dz0=z-az[i]
  let u=(dx0*ex[i]+dz0*ez[i])*il2[i]
  if(u<0)u=0;else if(u>1)u=1
  const dx=dx0-ex[i]*u,dz=dz0-ez[i]*u,d=dx*dx+dz*dz
  if(d<best){best=d;bt=(cum[i]+u*len[i])/R.total;bs=(ex[i]*dz-ez[i]*dx)>=0?1:-1}
 }
 const d=Math.sqrt(best)
 _cgRiftTmp.d=d;_cgRiftTmp.t=bt;_cgRiftTmp.sd=bs*d
 return _cgRiftTmp
}
// 湖面归一化距离 q（<1 湖内，1 湖岸）；内层函数复用预计算旋转量，避免每次重建三角函数
const _CG_HR=CG_WATER.hot.rot||0,_CG_HC=Math.cos(_CG_HR),_CG_HS=Math.sin(_CG_HR)
const _CG_SR=CG_WATER.soak.rot||0,_CG_SC=Math.cos(_CG_SR),_CG_SS=Math.sin(_CG_SR)
function _lakeQPre(lk,c,s,x,z){
 const dx=x-lk.x,dz=z-lk.z
 const u=(dx*c-dz*s)/lk.rx,v=(dx*s+dz*c)/lk.rz
 const a=Math.atan2(v,u),r=Math.sqrt(u*u+v*v)
 const wobble=1+0.085*Math.sin(3*a+0.7+lk.x*0.01)+0.045*Math.sin(5*a+1.9)+0.028*Math.sin(2*a-0.6)
 return r/wobble
}
function cgLakeQ(lk,x,z){
 const rot=lk.rot||0
 return _lakeQPre(lk,Math.cos(rot),Math.sin(rot),x,z)
}
function cgLakeAt(x,z){
 const qh=cgLakeQ(CG_WATER.hot,x,z),qs=cgLakeQ(CG_WATER.soak,x,z)
 if(qh<=1.32&&qh<=qs)return {key:'hot',q:qh}
 if(qs<=1.32)return {key:'soak',q:qs}
 return null
}

// 水面轮廓：返回归一化 q 等值线上的 [x,z] 点列（rot 旋转 → rx/rz 缩放 → 起伏）
function cgLakeOutline(lk,q=1.26,segments=80,inward=1){
 const out=[],c=Math.cos(lk.rot||0),s=Math.sin(lk.rot||0)
 for(let i=0;i<segments;i++){
  const a=i/segments*Math.PI*2
  const wob=1+0.085*Math.sin(3*a+0.7+lk.x*0.01)+0.045*Math.sin(5*a+1.9)+0.028*Math.sin(2*a-0.6)
  const r=q*wob*inward,u=r*Math.cos(a),v=r*Math.sin(a)
  out.push([lk.x+c*u*lk.rx+s*v*lk.rz, lk.z-s*u*lk.rx+c*v*lk.rz])
 }
 return out
}
function _noise2(x,z){
 return .52*Math.sin(x*.043+z*.031+1.2)+.28*Math.sin(x*.097-z*.061+0.4)+.14*Math.sin(x*.211+z*.173+2.3)+.06*Math.sin(x*.47-z*.39)
}
// 轻量值噪声与三倍频 fbm（无分配；供台地量化、冲沟与山脊使用）
function _hash2(ix,iz){
 let n=Math.imul(ix|0,374761393)+Math.imul(iz|0,668265263)
 n=Math.imul(n^(n>>>13),1274126177)
 return ((n^(n>>>16))>>>0)/4294967295
}
function _vnoise(x,z){
 const ix=Math.floor(x),iz=Math.floor(z),fx=x-ix,fz=z-iz
 const ux=fx*fx*(3-2*fx),uz=fz*fz*(3-2*fz)
 const a=_hash2(ix,iz),b=_hash2(ix+1,iz),c=_hash2(ix,iz+1),d=_hash2(ix+1,iz+1)
 return a+(b-a)*ux+(c-a)*uz+(a-b-c+d)*ux*uz
}
function _fbm3(x,z){
 return .55*_vnoise(x,z)+.28*_vnoise(x*2.03+13.7,z*2.03-7.1)+.17*_vnoise(x*4.07-5.3,z*4.07+9.2)
}
// 台地量化：一段平顶 + 一段 smoothstep 陡壁（edge 为每个台阶中陡壁所占比例）
function _terrace(f,step,edge){
 const u=f/step,k=Math.floor(u),fr=u-k
 return (k+_smoothstep(1-edge,1,fr))*step
}
// 变厚度倾斜地层量化：s 为地层坐标，T 为局部层厚，返回量化后的地层坐标 ts（h += w*(ts-s)）
function _terraceVar(s,T,edge){
 const u=s/T,k=Math.floor(u),fr=u-k
 return (k+_smoothstep(1-edge,1,fr))*T
}
// 倾斜地层参数：主层厚 5.2–10.8m、次层厚 2.1–4.9m；倾角约 4.2°（0.072,-0.043）
const _CG_T1_MIN=5.2,_CG_T1_SPAN=5.6,_CG_T1_EDGE=.055
const _CG_T2_MIN=2.1,_CG_T2_SPAN=2.8,_CG_T2_EDGE=.072
const _CG_TILT1X=.072,_CG_TILT1Z=-.043,_CG_TILT2X=.048,_CG_TILT2Z=.028
const _CG_LM=CG_REGION_LIST.map(r=>[r.x,r.z,r.r])

function chaogeY(x,z){
 let h=_cgBase(x,z)
 const corridor=cgRouteDist(x,z)
 const qh=_lakeQPre(CG_WATER.hot,_CG_HC,_CG_HS,x,z),qs=_lakeQPre(CG_WATER.soak,_CG_SC,_CG_SS,x,z),qmin=qh<qs?qh:qs
 // 1) 细碎地表起伏：路线走廊 8→20m 外渐入，湖区略减
 let amp=_smoothstep(8,20,corridor)
 if(amp>0){
  if(qh<=1.32||qs<=1.32)amp*=.35
  h+=amp*(4.2*(_fbm3(x*.031+1.1,z*.036-4.9)-.5)+1.1*(_vnoise(x*.109,z*.094)-.5))
 }
 // 裂谷几何（沿程参数 t、有符号距离 sd：北侧上层为正）
 const r=_riftInfo(x,z),rt=r.t,shelfSide=-r.sd
 const envRift=_smoothstep(.05,.11,rt)*(1-_smoothstep(.955,.995,rt))
 const dPyr=Math.hypot(x-CG_PYRAMID.x,z-CG_PYRAMID.z)
 // 2) 崎岖地貌：护栏（走廊 8→20m；地标 r+19→r+53m；双湖 q1.07→1.16；金字塔 100→116m；巨摆椭圆 1.06→1.22）
 {
  const corrG=_smoothstep(8,20,corridor)
  const lakeG=_smoothstep(1.07,1.16,qmin)
  const pyrG=_smoothstep(100,116,dPyr)
  const pendG=_smoothstep(1.06,1.22,Math.hypot((x-510)/100,(z+148)/84)) // 巨摆阵外环留白
  let commonG=0
  if(corrG>0&&lakeG>0&&pyrG>0&&pendG>0){
   let cl=1e9
   for(let i=0;i<_CG_LM.length;i++){const a=_CG_LM[i],d=Math.hypot(x-a[0],z-a[1])-a[2]-19;if(d<cl)cl=d}
   commonG=_smoothstep(0,34+26*_vnoise(x*.032,z*.031),cl)*lakeG*pyrG*pendG
  }
  if(commonG>0){
   const riftG=1-envRift*(1-Math.max(_smoothstep(14,24,shelfSide),_smoothstep(96,116,-shelfSide)))
   const guard=corrG*commonG*riftG
   // 共用低频噪声基元（复用生成：地层厚度/露头/山脊/山体/冲积扇）
   const nA=_vnoise(x*.0038+1.3,z*.0042-2.7)
   const nB=_vnoise(x*.0062-5.1,z*.0058+3.6)
   const nC=_vnoise(x*.0105+2.8,z*.0112-6.4)
   const nD=_vnoise(x*.0185-7.3,z*.0198+4.1)
   const nE=_vnoise(x*.0340+4.6,z*.0358-1.9)
   const nF=_vnoise(x*.0640-2.5,z*.0665+7.7)
   // 域扭曲区域权重（去掉 wHotBench 环湖带；边界距离也加入起伏扰动）
   const rx=x+36*Math.sin(z*.0063+1.1)+15*Math.sin(z*.0141-x*.0047)
   const rz=z+34*Math.sin(x*.0054-2.2)+14*Math.sin(x*.0128+z*.0052)
   const edgeD=Math.min(x+768,768-x,z+384,384-z)
   const edgeDw=edgeD+26*Math.sin(x*.012+1.4)*Math.cos(z*.0141-.7)+11*Math.sin(x*.029+z*.023+2.1)
   const wWest=1-_smoothstep(-445,-225,rx)
   const wRiftN=(1-_smoothstep(-390,-300,x))*(1-_smoothstep(-15,30,x))*_smoothstep(14,24,shelfSide)*(1-_smoothstep(90,150,shelfSide+8*(nC-.5)))
   const wRiftS=(1-_smoothstep(-430,-330,x))*(1-_smoothstep(-35,20,x))*_smoothstep(96,116,-shelfSide)*(1-_smoothstep(200,270,-shelfSide))
   const wNorth=_smoothstep(-320,-180,rx)*(1-_smoothstep(260,370,rx))*(1-_smoothstep(-150,-102,rz))
   const wNE=_smoothstep(250,350,rx)*(1-_smoothstep(-105,-40,rz))
   const wNEHigh=_smoothstep(280,400,rx)*(1-_smoothstep(-235,-155,rz))
   const wSouth=_smoothstep(75,190,rz)
   const wSE=_smoothstep(330,450,rx)*_smoothstep(30,125,rz)
   const wEdge=1-_smoothstep(16,110,edgeDw)
   const reg=1-(1-wWest)*(1-wRiftN)*(1-wRiftS)*(1-wNorth)*(1-wNE)*(1-wSouth)*(1-wSE)*(1-wEdge)
   // 分支冲沟场（域扭曲后 abs(fbm-0.5) 细谷线；冲积扇沿沟口/宽谷分布）
   const cx=x+22*Math.sin(z*.011+1.7)+9*Math.sin(z*.027-x*.008+.6)
   const cz=z+20*Math.sin(x*.009-2.3)+8*Math.sin(x*.023+z*.011-1.4)
   const g1=_vnoise(cx*.0102+3.7,cz*.0116-2.4),g2=_vnoise(cx*.0225-7.1,cz*.0253+5.2)
   const gDist=Math.abs(.66*g1+.34*g2-.5)
   const ch=1-_smoothstep(.0025,.034,gDist)       // 分支沟壑中心线（宽约 4–12m）
   const chWide=1-_smoothstep(.01,.085,gDist)     // 沟口/宽谷（冲积扇定位）
   const fanN=.58*nD+.42*nE
   const fanMask=_smoothstep(.52,.66,fanN)*(.25+.75*chWide) // 冲积扇/碎石裙斑块（约 15–30m 宽）
   // 多频 ridged 山脊 + 碎石坡纹理（尺度约 120/55/28/16m）
   const rm=1-Math.abs(2*(.62*nB+.38*nC)-1)
   const jg=1-Math.abs(2*(.58*nC+.42*nD)-1)
   const jd=1-Math.abs(2*(.55*nD+.45*nE)-1)
   const js=1-Math.abs(2*(.55*nE+.45*nF)-1)
   const mt=Math.max(wSouth,wSE,wNEHigh,wEdge*.9)
   const rn1=1-Math.abs(2*nE-1),rn2=1-Math.abs(2*nF-1)
   const rub=rn1*rn1*(3-2*rn1)+.7*rn2*rn2*(3-2*rn2)
   const ridgeSmall=(1-.72*fanMask)*(.95*jg*jg+.65*jd*jd+.42*js*js+.38*rub)
   const ridgeMtn=mt*(3.2*rm*rm+2.9*jg*jg+1.8*jd*jd+1.2*js*js)
   const ridgeW=guard*(.32+.68*reg)
   // 错断的主脊与次生冲沟。保护带内不改变道路、湖盆及交互标高。
   const strike=cx*.012+cz*.004+.38*nC
   const fold=1-Math.abs(2*_vnoise(strike,cz*.012+nB*.65)-1)
   const rib=1-Math.abs(2*_vnoise(4.3*strike+.27*nE,cz*.022+fold*.34)-1)
   const cap=_smoothstep(.48,.64,fold*.69+rm*.31)
   const fault=cap*(5+12*fold*rm+4*jg)+rib**2*(2+5*fold)-chWide*(3+4*cap)
   // Long tilted shelves intersected by shorter cross-cutting gullies.
   const bedding=_vnoise(cx*.0034-.001*cz,cz*.009+cx*.004+.28*nC)
   const ledge=_smoothstep(.38,.52,bedding)*12+_smoothstep(.56,.61,bedding)*6
   const harsh=Math.max(mt,wNorth*.68,wWest*.43)
   h+=ridgeW*(ridgeSmall+ridgeMtn*.78+harsh*(fault+ledge-ch*2)+cap*(jd-.62)*3)
   // 域扭曲山体抬升（雪岭/南山东北山；取代规则边界与 NE 台阶）
   const upN=.60*nA+.40*nC,upN2=.50*nB+.50*nD
   const upliftCore=6.5+30.0*_smoothstep(.28,.72,upN)+10.0*upN2
   const uplift=mt*upliftCore*(1+.55*wNEHigh)+wNEHigh*3.0*_smoothstep(.35,.7,upN2)
   h+=guard*uplift
   // 横穿抬升坡的岩肋与剥落面，坡脚保持原高程。
   const gate=corrG*lakeG*pyrG*pendG*riftG
   const flutes=_vnoise(cx*.088+cz*.026,cz*.051+nE*.28)
   const scarp=4*guard*(1-guard)
   const fracture=_smoothstep(.42,.63,flutes*.64+.36*nF)
   h+=gate*scarp*(fracture-.48)*(4.8+mt*7.4)
   h+=ridgeW*harsh*(2.1*(nF-.5)+3.2*(fracture-.5)*cap)
   // 倾斜地层阶地（cuesta/hogback）：量化地层坐标 s，台阶面为缓倾岩层而非水平等高圈
   const lakeOuter=_smoothstep(1.26,1.40,qmin) // q≤1.26 湖环内不做下切（保环线高差）
   const oc1=_smoothstep(.47,.61,.64*nA+.36*nC)
   const oc2=_smoothstep(.45,.59,.58*nD+.42*nB)
   const fanDamp=1-.68*fanMask
   const T1=_CG_T1_MIN+_CG_T1_SPAN*nB
   const warp1=12*Math.sin(x*.0067+z*.0049+1.1)+7*Math.sin(z*.0103-x*.0056+.4)+9*(nC*2-1)+4*(nD*2-1)
   const s1=h+_CG_TILT1X*x+_CG_TILT1Z*z+warp1
   const ts1=_terraceVar(s1,T1,_CG_T1_EDGE)
   const w1=guard*reg*oc1*fanDamp*lakeOuter
   h+=w1*(ts1-s1)
   // 次级倾斜岩阶（2.1–4.9m 厚，独立倾角与域扭曲）
   const T2=_CG_T2_MIN+_CG_T2_SPAN*nD
   const warp2=7*Math.sin(x*.0121+z*.0073+2.3)+4.5*Math.sin(z*.0161-x*.0094+.9)+5*(nE*2-1)
   const s2=h+_CG_TILT2X*x+_CG_TILT2Z*z+warp2
   const ts2=_terraceVar(s2,T2,_CG_T2_EDGE)
   const w2=guard*reg*oc2*fanDamp*.72*lakeOuter
   h+=w2*(ts2-s2)
   // 顺坡冲沟：沿下坡/域扭曲谷线刻蚀（深 3–9m，宽 4–12m；西侧略深），切穿台地形成缺口
   const gd=Math.min(9.0,3.0+3.6*nD+2.4*nE+1.0*wWest)
   const gGate=guard*(.35+.65*reg)*(1-.62*fanMask)*lakeOuter
   h-=gGate*ch*gd
   // 冲积扇/碎石裙：扇体内已抑制崖/沟，此处平滑抬升 1.8–4.0m
   h+=guard*reg*fanMask*(1.8+2.2*fanN)
   // 湖岸缓丘状岸缘（平滑 1.6–3.2m + 边界 ±0.20q 噪声断裂，非阶梯环带）
   const rimN=.6*nD+.4*nE
   const rA=_smoothstep(1.05,1.16,qh)*(1-_smoothstep(1.40,1.62,qh+.20*(nC*2-1)))
   const rB=_smoothstep(1.05,1.16,qs)*(1-_smoothstep(1.40,1.62,qs+.20*(nD*2-1)))
   h+=guard*(1.6+1.6*rimN)*Math.max(rA,rB)
  }
 }
 // 3) 裂谷：C→D 北侧上层台面（崖缘落差约 18–22m）+ 下层冰沟（陡崖式过渡，近 D 处坡道回升）
 {
  const corridorG=_smoothstep(8,20,corridor)
  const ramp=19.0*_smoothstep(.70,.985,rt)
  const floorBase=11.2+0.55*Math.sin(x*.19+z*.13)+0.4*Math.sin(x*.073-z*.117+.8)
  // 北侧上层台面：替换基础/地层结果，使崖壁从沟底平滑升至 台面≈沟底+19.4m；18→36m 回接外围高阶地
  const shelfW=envRift*_smoothstep(-2.3,-1.4,shelfSide)*(1-_smoothstep(18,36,shelfSide))*corridorG
  if(shelfW>0){const shelfTop=floorBase+19.4;h=h*(1-shelfW)+shelfTop*shelfW}
  const notDitch=_smoothstep(-2.4,2.0,shelfSide)          // 0 冰沟 → 1 台地
  const farSouth=_smoothstep(52,96,-shelfSide)             // 远离冰沟后回到基础地形
  const ditchMask=envRift*(1-notDitch)*(1-farSouth)
  if(ditchMask>0){
   const floor=floorBase+ramp
   h=h*(1-ditchMask)+floor*ditchMask
  }
 }
 // 4) 双湖盆地（混合带收窄，岸线由地形与水面自然相交；q<1.08 盆底覆盖）
 const shoreCut=qmin<1.19?_smoothstep(8,22,corridor)*(.103*(_vnoise(x*.069,z*.082)-.5)+.048*(_vnoise(x*.18,z*.17)-.5)):0
 if(qh+shoreCut<1.08){
  const lk=CG_WATER.hot,t=1-_smoothstep(.78,1.08,qh+shoreCut)
  const fl=lk.floor+0.6*Math.sin(x*.11+z*.14)+0.35*Math.sin(x*.23-z*.19+1.1)
  h=h*(1-t)+fl*t
 }
 if(qs+shoreCut<1.08){
  const lk=CG_WATER.soak,t=1-_smoothstep(.78,1.08,qs+shoreCut)
  const fl=lk.floor+0.6*Math.sin(x*.11+z*.14)+0.35*Math.sin(x*.23-z*.19+1.1)
  h=h*(1-t)+fl*t
 }
 // 5) 王宫台地：基座周围取平；外圈半径加入 ±15m 噪声域扭曲，打散环带
 if(dPyr<122){
  let pn=0
  if(dPyr>60){
   const pf=_smoothstep(60,88,dPyr)
   pn=pf*(15*(_vnoise(x*.019+7.1,z*.023-3.4)*2-1)+5*(_vnoise(x*.048-2.2,z*.052+5.6)*2-1))
  }
  const w=1-_smoothstep(52,92,dPyr+pn)
  if(w>0)h=h*(1-w)+CG_PYRAMID.ground*w
 }
 // 6) 双星台地 E：峰顶压成半径约 15 m 的平台（承托观测台与两座星碑）
 {
  const d=Math.hypot(x-221,z+104)
  const w=1-_smoothstep(13,27,d)
  h=h*(1-w)+61.6*w
 }
 // 7) 谷底软下限（仅 h<5.5m 生效，平滑收束到约 4.35m，避免地层/冲沟下切出过深坑）
 if(h<5.5){const v=h-4.35;h=4.35+.5*(v+Math.sqrt(v*v+.04))}
 return h
}
// 坡度（弧度制），用于行走限制与校验
function chaogeSlope(x,z){
 const e=1.5
 const dx=(chaogeY(x+e,z)-chaogeY(x-e,z))/(2*e)
 const dz=(chaogeY(x,z+e)-chaogeY(x,z-e))/(2*e)
 return Math.hypot(dx,dz)
}
// 两点之间是否被水或过陡地形阻挡（步行判定用）
function cgWalkable(x,z,fromY){
 if(x<CHAOGE_BOUNDS.minX+4||x>CHAOGE_BOUNDS.maxX-4||z<CHAOGE_BOUNDS.minZ+4||z>CHAOGE_BOUNDS.maxZ-4)return false
 const y=chaogeY(x,z)
 for(const key of ['hot','soak']){
  const lk=CG_WATER[key]
  if(cgLakeQ(lk,x,z)<1.32&&y<lk.y-0.30)return false
 }
 if(chaogeSlope(x,z)>1.35)return false
 if(fromY!==undefined&&Math.abs(y-fromY)>1.35)return false
 return true
}
// 寒冷/覆雪权重（0..1）：东侧、北侧与高海拔更冷，西侧 A/B 暖荒原接近 0；可选传入已算好的 y 免重复求高程
function cgCold(x,z,y){
 if(y===undefined)y=chaogeY(x,z)
 const east=_smoothstep(-360,430,x),north=1-_smoothstep(-90,280,z),high=_smoothstep(42,90,y)
 const c=.60*east+.24*north+.46*high-.10
 return c<0?0:c>1?1:c
}
// 岩石/崖带强度（0..1）：轻量出露指标（倾斜地层露头、西部荒原、山脊带）；不求 RBF，供覆雪权重与着色
function cgRockiness(x,z){
 const corridor=cgRouteDist(x,z),corrG=_smoothstep(8,20,corridor)
 if(corrG<=0)return 0
 const qh=_lakeQPre(CG_WATER.hot,_CG_HC,_CG_HS,x,z),qs=_lakeQPre(CG_WATER.soak,_CG_SC,_CG_SS,x,z)
 const qmin=qh<qs?qh:qs,lakeG=_smoothstep(1.04,1.12,qmin)
 if(lakeG<=0)return 0
 const nA=_vnoise(x*.0038+1.3,z*.0042-2.7),nB=_vnoise(x*.0062-5.1,z*.0058+3.6)
 const nC=_vnoise(x*.0105+2.8,z*.0112-6.4),nD=_vnoise(x*.0185-7.3,z*.0198+4.1)
 const nE=_vnoise(x*.0340+4.6,z*.0358-1.9),nF=_vnoise(x*.0640-2.5,z*.0665+7.7)
 const rx=x+36*Math.sin(z*.0063+1.1)+15*Math.sin(z*.0141-x*.0047)
 const rz=z+34*Math.sin(x*.0054-2.2)+14*Math.sin(x*.0128+z*.0052)
 const edgeD=Math.min(x+768,768-x,z+384,384-z)
 const edgeDw=edgeD+26*Math.sin(x*.012+1.4)*Math.cos(z*.0141-.7)+11*Math.sin(x*.029+z*.023+2.1)
 const west=1-_smoothstep(-445,-225,rx)
 const south=_smoothstep(75,190,rz),se=_smoothstep(330,450,rx)*_smoothstep(30,125,rz)
 const neHigh=_smoothstep(280,400,rx)*(1-_smoothstep(-235,-155,rz))
 const edge=1-_smoothstep(16,110,edgeDw)
 const mt=Math.max(south,se,neHigh,edge*.9)
 const jg=1-Math.abs(2*(.58*nC+.42*nD)-1),jd=1-Math.abs(2*(.55*nD+.45*nE)-1),js=1-Math.abs(2*(.55*nE+.45*nF)-1)
 const oc=Math.max(_smoothstep(.47,.61,.64*nA+.36*nC),_smoothstep(.45,.59,.58*nD+.42*nB)*.8)
 const r=Math.max(oc*.68,west*.56,mt*(.32+.42*(.45*jg*jg+.30*jd*jd+.25*js*js)))
 return Math.min(1,Math.max(0,r*corrG*lakeG))
}
// 台地/陡崖带影响强度（0..1）：崖缘/露头带≈1、台面 0.25–0.55；与倾斜地层坐标 s、露头遮罩及冲积扇抑制对齐；护栏内为 0
function cgMesa(x,z){
 const corridor=cgRouteDist(x,z),corrG=_smoothstep(8,20,corridor)
 if(corrG<=0)return 0
 const qh=_lakeQPre(CG_WATER.hot,_CG_HC,_CG_HS,x,z),qs=_lakeQPre(CG_WATER.soak,_CG_SC,_CG_SS,x,z)
 const qmin=qh<qs?qh:qs,lakeG=_smoothstep(1.07,1.16,qmin)
 if(lakeG<=0)return 0
 const dPyr=Math.hypot(x-CG_PYRAMID.x,z-CG_PYRAMID.z),pyrG=_smoothstep(100,116,dPyr)
 if(pyrG<=0)return 0
 const pendG=_smoothstep(1.06,1.22,Math.hypot((x-510)/100,(z+148)/84))
 if(pendG<=0)return 0
 let cl=1e9
 for(let i=0;i<_CG_LM.length;i++){const a=_CG_LM[i],d=Math.hypot(x-a[0],z-a[1])-a[2]-19;if(d<cl)cl=d}
 const lmG=_smoothstep(0,34,cl)
 if(lmG<=0)return 0
 const r=_riftInfo(x,z),rt=r.t,shelfSide=-r.sd
 const envRift=_smoothstep(.05,.11,rt)*(1-_smoothstep(.955,.995,rt))
 const riftG=1-envRift*(1-Math.max(_smoothstep(14,24,shelfSide),_smoothstep(96,116,-shelfSide)))
 const guard=corrG*lmG*lakeG*pyrG*pendG*riftG
 if(guard<=0)return 0
 // 与 chaogeY 相同的噪声基元、区域包络、冲沟/冲积扇与露头权重
 const nA=_vnoise(x*.0038+1.3,z*.0042-2.7)
 const nB=_vnoise(x*.0062-5.1,z*.0058+3.6)
 const nC=_vnoise(x*.0105+2.8,z*.0112-6.4)
 const nD=_vnoise(x*.0185-7.3,z*.0198+4.1)
 const nE=_vnoise(x*.0340+4.6,z*.0358-1.9)
 const nF=_vnoise(x*.0640-2.5,z*.0665+7.7)
 const rx=x+36*Math.sin(z*.0063+1.1)+15*Math.sin(z*.0141-x*.0047)
 const rz=z+34*Math.sin(x*.0054-2.2)+14*Math.sin(x*.0128+z*.0052)
 const edgeD=Math.min(x+768,768-x,z+384,384-z)
 const edgeDw=edgeD+26*Math.sin(x*.012+1.4)*Math.cos(z*.0141-.7)+11*Math.sin(x*.029+z*.023+2.1)
 const wWest=1-_smoothstep(-445,-225,rx)
 const wRiftN=(1-_smoothstep(-390,-300,x))*(1-_smoothstep(-15,30,x))*_smoothstep(14,24,shelfSide)*(1-_smoothstep(90,150,shelfSide+8*(nC-.5)))
 const wRiftS=(1-_smoothstep(-430,-330,x))*(1-_smoothstep(-35,20,x))*_smoothstep(96,116,-shelfSide)*(1-_smoothstep(200,270,-shelfSide))
 const wNorth=_smoothstep(-320,-180,rx)*(1-_smoothstep(260,370,rx))*(1-_smoothstep(-150,-102,rz))
 const wNE=_smoothstep(250,350,rx)*(1-_smoothstep(-105,-40,rz))
 const wNEHigh=_smoothstep(280,400,rx)*(1-_smoothstep(-235,-155,rz))
 const wSouth=_smoothstep(75,190,rz)
 const wSE=_smoothstep(330,450,rx)*_smoothstep(30,125,rz)
 const wEdge=1-_smoothstep(16,110,edgeDw)
 const reg=1-(1-wWest)*(1-wRiftN)*(1-wRiftS)*(1-wNorth)*(1-wNE)*(1-wSouth)*(1-wSE)*(1-wEdge)
 const cx=x+22*Math.sin(z*.011+1.7)+9*Math.sin(z*.027-x*.008+.6)
 const cz=z+20*Math.sin(x*.009-2.3)+8*Math.sin(x*.023+z*.011-1.4)
 const g1=_vnoise(cx*.0102+3.7,cz*.0116-2.4),g2=_vnoise(cx*.0225-7.1,cz*.0253+5.2)
 const chWide=1-_smoothstep(.01,.085,Math.abs(.66*g1+.34*g2-.5))
 const fanN=.58*nD+.42*nE,fanMask=_smoothstep(.52,.66,fanN)*(.25+.75*chWide)
 // 复算进入地层量化前的高度 hs（基底 + 细碎起伏 + 山脊/山体抬升）
 let hs=_cgBase(x,z)
 let amp=_smoothstep(8,20,corridor)
 if(amp>0){
  if(qh<=1.32||qs<=1.32)amp*=.35
  hs+=amp*(1.7*Math.sin(x*.117+z*.071+0.5)*Math.cos(z*.093-x*.029)+.9*Math.sin(x*.263-z*.171+1.3)+.55*_noise2(x*.7,z*.7))
 }
 const rm=1-Math.abs(2*(.62*nB+.38*nC)-1)
 const jg=1-Math.abs(2*(.58*nC+.42*nD)-1)
 const jd=1-Math.abs(2*(.55*nD+.45*nE)-1)
 const js=1-Math.abs(2*(.55*nE+.45*nF)-1)
 const mt=Math.max(wSouth,wSE,wNEHigh,wEdge*.9)
 const rn1=1-Math.abs(2*nE-1),rn2=1-Math.abs(2*nF-1),rub=rn1*rn1*(3-2*rn1)+.7*rn2*rn2*(3-2*rn2)
 const ridgeSmall=(1-.72*fanMask)*(.95*jg*jg+.65*jd*jd+.42*js*js+.38*rub)
 const ridgeMtn=mt*(3.2*rm*rm+2.9*jg*jg+1.8*jd*jd+1.2*js*js)
 hs+=guard*(.32+.68*reg)*(ridgeSmall+ridgeMtn)
 const upN=.60*nA+.40*nC,upN2=.50*nB+.50*nD
 hs+=guard*(mt*(6.5+30.0*_smoothstep(.28,.72,upN)+10.0*upN2)*(1+.55*wNEHigh)+wNEHigh*3.0*_smoothstep(.35,.7,upN2))
 const lakeOuter=_smoothstep(1.26,1.40,qmin)
 const oc1=_smoothstep(.47,.61,.64*nA+.36*nC),oc2=_smoothstep(.45,.59,.58*nD+.42*nB)
 const fanDamp=1-.68*fanMask
 // 主倾斜地层崖缘判定（frac 对准 _terraceVar 陡壁中段）
 const T1=_CG_T1_MIN+_CG_T1_SPAN*nB
 const warp1=12*Math.sin(x*.0067+z*.0049+1.1)+7*Math.sin(z*.0103-x*.0056+.4)+9*(nC*2-1)+4*(nD*2-1)
 const s1=hs+_CG_TILT1X*x+_CG_TILT1Z*z+warp1,u1=s1/T1,fr1=u1-Math.floor(u1),e1=_CG_T1_EDGE
 const cl1=_smoothstep(1-e1-.008,1-e1+e1*.25,fr1)*(1-_smoothstep(1-e1+e1*.75,1+e1*.1,fr1))
 const w1=guard*reg*oc1*fanDamp*lakeOuter
 const h1=hs+w1*(_terraceVar(s1,T1,e1)-s1)
 // 次级倾斜地层崖缘判定（基于主地层处理后的高度）
 const T2=_CG_T2_MIN+_CG_T2_SPAN*nD
 const warp2=7*Math.sin(x*.0121+z*.0073+2.3)+4.5*Math.sin(z*.0161-x*.0094+.9)+5*(nE*2-1)
 const s2=h1+_CG_TILT2X*x+_CG_TILT2Z*z+warp2,u2=s2/T2,fr2=u2-Math.floor(u2),e2=_CG_T2_EDGE
 const cl2=_smoothstep(1-e2-.008,1-e2+e2*.25,fr2)*(1-_smoothstep(1-e2+e2*.75,1+e2*.1,fr2))
 const w2=guard*reg*oc2*fanDamp*.72*lakeOuter
 const cliff=Math.max(w1*cl1,w2*cl2*.95)
 const bench=Math.max(w1*.42,w2*.27)*(1-.72*Math.max(w1*cl1,w2*cl2))
 return Math.min(1,Math.max(0,Math.max(cliff,bench)))
}
// JIT 类型反馈预热（1600 个确定性采样点）：避免首次 385×193 地形网格构建时在 Smi/浮点分支间反复反优化重编译
{
 let seed=20261221
 for(let i=0;i<1600;i++){
  seed=seed*16807%2147483647
  const x=-768+seed/2147483647*1536
  seed=seed*16807%2147483647
  const z=-384+seed/2147483647*768
  chaogeY(x,z);cgRockiness(x,z);cgMesa(x,z)
 }
}
if(typeof module!=='undefined')module.exports={CHAOGE_BOUNDS,CG_WATER,CG_PYRAMID,CG_REGION_LIST,CG_REGIONS,CG_ROUTES,CG_RIFT_LINE,CG_PENDULUMS,CG_CE,chaogeY,chaogeSlope,cgWalkable,cgLakeQ,cgLakeAt,cgLakeOutline,cgRouteDist,cgCold,cgRockiness,cgMesa,_segDist}
