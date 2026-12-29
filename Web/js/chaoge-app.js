'use strict'
// 三体 · 朝歌之路 — 交互入口（mode='chaoge'）。复用 index.html 的 renderer/composite/角色模型；独立于旧六章流程。
let cg=null, cgBound=false, cgKeyHandlers=false
const CG_SPAWN={A:[-704,204],B:[-492,90],C:[-281,152],D:[-60,22],E:[216,-104],F:[448,-50],G:[660,-140],H:[512,-268]}
const CG_SKY_ORDER=['dusk','night','heat','blue']

function cgStop(){
 if(!cg)return
 document.body.classList.remove('chaoge','cg-clean')
 try{cg.world?.dispose?.()}catch(e){}
 if(realm===cg.world)realm=null
 if(hero===cg.world?.hero)hero=null
 team=[]
 cg=null
}

function startChaoge(regionId='A'){
 if(cg)return cgGo(regionId)
 try{initGPU()}catch(e){console.error(e);dialog('无法启动 3D 场景','<p class="copy">当前浏览器无法创建 WebGL 上下文。请在启用图形加速的 Edge 或 Chrome 中打开。</p>');return}
 if(realm&&!realm.__cg){try{disposeRealm()}catch(e){};realm=null}
 realmID=''
 change('chaoge','rpg')
 document.body.classList.add('rpg','chaoge')
 const world=buildChaoge(); world.__cg=true
 realm=world; hero=world.hero; team=world.team
 const id=CG_REGIONS[regionId]?regionId:'A', start=CG_REGIONS[id], sp=CG_SPAWN[id]||[start.x,start.z]
 const next=CG_ROUTES.gold.pts[1], dirx=next[0]-sp[0], dirz=next[1]-sp[1]
 cg={world,x:sp[0],z:sp[1],aim:Math.atan2(-dirx,-dirz),pitch:.20,zoom:7.4,dy:world.floor(sp[0],sp[1]),lift:0,vSpeed:0,vel:new V(),cam:new V(),
  time:0,keys:{},state:'dusk',fly:false,flyPos:new V(),mapOpen:false,region:id,visited:new Set([id]),hudT:0,toastT:0,lastSky:'',sprint:0,fov:55}
 // 初始面向 A→B 方向（沿路）
 cg.aim=Math.atan2(-dirx,-dirz)
 world.hero.node.position.set(cg.x,cg.dy,cg.z); world.hero.node.rotation.y=cg.aim
 for(const npc of world.team){npc.node.position.y=world.floor(npc.node.position.x,npc.node.position.z)}
 cgBuildUi(); cgBindInput(); cgSnapCamera(); cgUpdateCard(true)
 frameJob=cgUpdate; worldTime=0
 return cg
}

function cgGo(id){
 if(!cg||!CG_REGIONS[id])return
 const sp=CG_SPAWN[id]||[CG_REGIONS[id].x,CG_REGIONS[id].z]
 cg.x=sp[0]; cg.z=sp[1]; cg.dy=cg.world.floor(cg.x,cg.z); cg.lift=0; cg.vSpeed=0; cg.vel.set(0,0,0)
 cg.region=null; cg.visited.add(id); cg.fly=false
 cgSnapCamera(); cgUpdateCard(true); toast('抵达 '+id+' · '+CG_REGIONS[id].name)
 if(cg.mapOpen)cgToggleMap(false)
}
function cgSetSky(state){ if(!cg)return; cg.state=CG_SKY_STATES[state]?state:'dusk'; cg.lastSky=''; cgUpdateCard(true); toast('天象 · '+CG_SKY_STATES[cg.state].label) }
function cgCycleSky(){ if(!cg)return; cgSetSky(CG_SKY_ORDER[(CG_SKY_ORDER.indexOf(cg.state)+1)%CG_SKY_ORDER.length]) }

function cgSnapCamera(){
 const cg0=cg; const f=new V(-Math.sin(cg0.aim),0,-Math.cos(cg0.aim)), sd=new V(Math.cos(cg0.aim),0,-Math.sin(cg0.aim))
 const center=new V(cg0.x,cg0.dy+cg0.lift+1.46,cg0.z).addScaledVector(sd,.42), dist=cg0.zoom
 const d=center.clone().addScaledVector(f,-dist*Math.cos(cg0.pitch)); d.y+=.3+dist*Math.sin(cg0.pitch)
 const gy=cg0.world.floor(d.x,d.z)+.55; if(d.y<gy)d.y=gy
 cg0.cam.copy(d)
}

function cgBuildUi(){
 ui.innerHTML=`<section class="cg-hud" id="cgHud">
  <div class="cg-card">
   <span class="cg-kicker">三体 · 朝歌之路 <i>CH0 MAP</i></span>
   <div class="cg-region"><b id="cgLetter">A</b><div><strong id="cgName">灰白曙光</strong><small id="cgSub"></small></div></div>
   <p id="cgDesc"></p>
   <div class="cg-meta"><span id="cgCoord"></span><span id="cgSkyLabel"></span></div>
  </div>
  <div class="cg-compass" title="方位"><span>北</span><i id="cgArrow"></i></div>
  <div class="cg-btns">
   <button type="button" data-cg="map">地图 / 地标 <kbd>M</kbd></button>
   <button type="button" data-cg="sky">转换天象 <kbd>T</kbd></button>
   <button type="button" data-cg="fly">飞行观景 <kbd>V</kbd></button>
  </div>
  <div class="cg-hints"><kbd>WASD</kbd> 移动　<kbd>Shift</kbd> 奔跑　<kbd>空格</kbd> 跳跃　拖动视角　滚轮缩放　<kbd>1</kbd>–<kbd>8</kbd> 地标跳转　<kbd>M</kbd> 地图　<kbd>T</kbd> 天象　<kbd>V</kbd> 飞行　<kbd>H</kbd> 隐藏界面</div>
  <div class="cg-toast" id="cgToast"></div>
  <div class="cg-fly" id="cgFly">飞行观景　·　W/S 前后　A/D 平移　空格 上升　C 下降　Shift 加速</div>
 </section>
 <div class="cg-map" id="cgMap" hidden></div>`
 for(const b of document.querySelectorAll('#cgHud .cg-btns button'))b.onclick=()=>{const a=b.dataset.cg;if(a==='map')cgToggleMap();else if(a==='sky')cgCycleSky();else if(a==='fly')cgToggleFly()}
 // 顶栏工具条（替代旧章的暂停/地图）
 tools.innerHTML=ico('sound',prefs.sound?'sound':'mute',prefs.sound?'关闭声音':'开启声音')+ico('full',document.fullscreenElement?'shrink':'full',document.fullscreenElement?'退出全屏':'全屏')+ico('home','back','返回主菜单')
 tools.querySelectorAll('button').forEach((b,i)=>b.onclick=()=>{ if(i===0){prefs.sound=!prefs.sound;if(typeof enableAudio==='function')enableAudio();if(typeof volume==='function')volume();storeData();b.innerHTML=ico(prefs.sound?'sound':'mute',prefs.sound?'关闭声音':'开启声音')}
  else if(i===1){document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen().catch(()=>{})}
  else home() })
}

function toast(t){
 const el=document.getElementById('cgToast'); if(!el||!cg)return
 el.textContent=t; el.classList.add('show'); clearTimeout(cg.toastT); cg.toastT=setTimeout(()=>el.classList.remove('show'),2200)
}

function cgUpdateCard(force){
 if(!cg)return
 const r=CG_REGIONS[cg.region]||null
 const letter=r?r.id:'◇', name=r?r.name:'朝歌荒原', sub=r?r.sub:'沿金线土路前往下一处地标'
 const desc=r?r.desc:'从西南灰白曙光出发，经枯树火场、缩影岩、石窗营地、双星台地、巨摆外环，抵达王宫洞门与干仓湖岸。'
 const set=(id,v)=>{const e=document.getElementById(id);if(e&&e.textContent!==v)e.textContent=v}
 set('cgLetter',letter); set('cgName',name); set('cgSub',sub); set('cgDesc',desc)
 if(r&&r.id!==cg.region){cg.region=r.id}
 if(r&&!cg.visited.has(r.id)){cg.visited.add(r.id);toast('抵达 '+r.id+' · '+r.name)}
 const gy=cg.world.floor(cg.x,cg.z), sy=CG_SKY_STATES[cg.state]
 set('cgCoord','E '+Math.round(cg.x+768)+'　N '+Math.round(384-cg.z)+'　标高 '+Math.round(gy)+' m')
 set('cgSkyLabel',sy.label+(cg.fly?'　·　飞行观景':''))
 const fl=document.getElementById('cgFly'); if(fl)fl.classList.toggle('show',cg.fly)
 const fb=document.querySelector('#cgHud [data-cg=fly]'); if(fb)fb.classList.toggle('on',cg.fly)
}

function cgToggleFly(){ if(!cg)return; cg.fly=!cg.fly; if(cg.fly){const dir=cgCamDir(); cg.flyPos.copy(camera.position); cg.vel.set(0,0,0)} else cgSnapCamera(); cgUpdateCard(true); toast(cg.fly?'飞行观景　WASD 移动镜头，Space/C 升降':'返回随行镜头') }
function cgCamDir(){ const cp=Math.cos(cg.pitch),sp=Math.sin(cg.pitch); return new V(-Math.sin(cg.aim)*cp,-sp,-Math.cos(cg.aim)*cp) }

function cgToggleMap(force){
 if(!cg)return
 const open=force===undefined?!cg.mapOpen:!!force
 if(open===cg.mapOpen)return
 cg.mapOpen=open
 const el=document.getElementById('cgMap')
 if(open){
  el.hidden=false
  el.innerHTML='<div class="cg-map-panel"><header><div><span class="cg-kicker">朝歌之路 · 地形与路线</span><strong>1536 × 768 m　首章外景总览</strong></div><button type="button" class="cg-map-close">收起地图 <kbd>M</kbd></button></header><div class="cg-map-body"><canvas id="cgCanvas" width="1220" height="620"></canvas><aside id="cgMapSide"></aside></div><footer><span><i class="lg gold"></i>建议首通</span><span><i class="lg alt"></i>替代路线</span><span><i class="lg unlock"></i>解锁捷径</span><span><i class="lg cliff"></i>裂谷崖线</span><span><i class="lg tower"></i>巨摆</span><span class="tip">点击右侧地标或按 1–8 直接前往</span></footer></div>'
  const side=el.querySelector('#cgMapSide')
  side.innerHTML=CG_REGION_LIST.map(r=>'<button type="button" data-region="'+r.id+'"><b>'+r.id+'</b><div><strong>'+r.name+'</strong><small>'+r.sub+'</small></div><em>+'+r.elev+' m</em></button>').join('')
  side.querySelectorAll('button').forEach(b=>b.onclick=()=>cgGo(b.dataset.region))
  el.querySelector('.cg-map-close').onclick=()=>cgToggleMap(false)
  el.onclick=e=>{if(e.target===el)cgToggleMap(false)}
  cgDrawMap()
 }else{el.hidden=true;el.innerHTML=''}
}

function cgDrawMap(){
 const cv=document.getElementById('cgCanvas'); if(!cv||!cg)return
 const g=cv.getContext('2d'),W=cv.width,H=cv.height
 g.clearRect(0,0,W,H)
 const k=W/1600, ox=20*k, oy=10*k, mw=1536*k, mh=768*k
 const MX=x=>(x+768)*k+ox, MY=z=>(z+384)*k+oy
 const grad=g.createLinearGradient(0,0,W,H); grad.addColorStop(0,'#191a20'); grad.addColorStop(.55,'#13202b'); grad.addColorStop(1,'#0f1a25')
 g.fillStyle=grad; g.fillRect(0,0,W,H)
 // 地形高程晕渲
 const cols=96,rows=48
 for(let iy=0;iy<rows;iy++)for(let ix=0;ix<cols;ix++){
  const x=-768+(ix+.5)*16,z=-384+(iy+.5)*16,y=chaogeY(x,z)
  let t=Math.max(0,Math.min(1,(y-5)/70))
  let rr0=34+t*44+8*Math.sin(x*.05)*Math.cos(z*.04), gg0=40+t*44+7*Math.sin(x*.03+z*.05), bb0=52+t*38
  if(Math.hypot(x-CG_PYRAMID.x,z-CG_PYRAMID.z)<95){const d=1-Math.hypot(x-CG_PYRAMID.x,z-CG_PYRAMID.z)/95;rr0*=1-.42*d;gg0*=1-.42*d;bb0*=1-.35*d}
  g.fillStyle='rgb('+(rr0|0)+','+(gg0|0)+','+(bb0|0)+')'
  g.fillRect(MX(x)-8*k,MY(z)-8*k,16*k+.6,16*k+.6)
 }
 g.strokeStyle='#8dada81f'; g.lineWidth=1
 for(let i=0;i<=12;i++){g.beginPath();g.moveTo(MX(-768+i*128),MY(-384));g.lineTo(MX(-768+i*128),MY(384));g.stroke()}
 for(let i=0;i<=6;i++){g.beginPath();g.moveTo(MX(-768),MY(-384+i*128));g.lineTo(MX(768),MY(-384+i*128));g.stroke()}
 // 湖面
 for(const key of ['hot','soak']){
  const lk=CG_WATER[key],pts=cgLakeOutline(lk,1.0,72)
  g.beginPath(); pts.forEach(([x,z],i)=>{i?g.lineTo(MX(x),MY(z)):g.moveTo(MX(x),MY(z))}); g.closePath()
  g.fillStyle=key==='hot'?'#1f4d60':'#2a5870'; g.fill(); g.strokeStyle='#9fd0df'; g.lineWidth=1.4; g.stroke()
 }
 // 裂谷崖线
 g.strokeStyle='#0c131b'; g.lineWidth=9*k*1.7; g.lineCap='round'; g.lineJoin='round'
 g.beginPath(); CG_RIFT_LINE.forEach(([x,z],i)=>{i?g.lineTo(MX(x),MY(z)):g.moveTo(MX(x),MY(z))}); g.stroke()
 g.strokeStyle='#6b8b98'; g.lineWidth=2; g.setLineDash([7*k,7*k]); g.stroke(); g.setLineDash([])
 // 金字塔
 g.beginPath(); CG_PYRAMID.corners.forEach(([x,z],i)=>{i?g.lineTo(MX(x),MY(z)):g.moveTo(MX(x),MY(z))}); g.closePath(); g.fillStyle='#0b1017'; g.fill(); g.strokeStyle='#94a2a8'; g.lineWidth=2; g.stroke()
 const cx=MX(CG_PYRAMID.x),cy=MY(CG_PYRAMID.z); g.strokeStyle='#7c8a8f'; g.lineWidth=1.2
 for(const [px,pz] of CG_PYRAMID.corners){g.beginPath();g.moveTo(cx,cy);g.lineTo(MX(px),MY(pz));g.stroke()}
 // 巨摆
 for(const [x,z] of CG_PENDULUMS){g.fillStyle='#0f1a24'; g.beginPath(); g.arc(MX(x),MY(z),4.2*k*1.7,0,tau); g.fill(); g.strokeStyle='#c6d1d6'; g.lineWidth=1.5; g.stroke(); g.beginPath(); g.moveTo(MX(x)+2, MY(z)-7); g.lineTo(MX(x)+2, MY(z)+4); g.stroke()}
 // 路线
 function poly(pts,color,width,dash){g.strokeStyle=color; g.lineWidth=width; g.setLineDash(dash||[]); g.lineCap='round'; g.lineJoin='round'; g.beginPath(); pts.forEach(([x,z],i)=>{i?g.lineTo(MX(x),MY(z)):g.moveTo(MX(x),MY(z))}); g.stroke(); g.setLineDash([])}
 poly(CG_ROUTES.altLower.pts,'#83d5e5',3,[8,7]); poly(CG_ROUTES.altRidge.pts,'#83d5e5',3,[8,7]); poly(CG_ROUTES.altPatrol.pts,'#83d5e5',3,[8,7])
 poly(CG_ROUTES.unlockLadder.pts,'#f2ecdc',2.4,[2,6]); poly(CG_ROUTES.unlockRidge.pts,'#f2ecdc',2.4,[2,6]); poly(CG_ROUTES.unlockTransport.pts,'#f2ecdc',2.4,[2,6])
 poly(CG_ROUTES.gold.pts,'#f6bf66',4.2)
 // 地标
 g.textAlign='center'
 for(const r of CG_REGION_LIST){
  const px=MX(r.x),py=MY(r.z)
  g.beginPath(); g.arc(px,py,12.5,0,tau); g.fillStyle='#10202b'; g.fill(); g.strokeStyle='#f9ce87'; g.lineWidth=2; g.stroke()
  g.fillStyle='#f8ce84'; g.font='bold 15px "Microsoft YaHei",sans-serif'; g.fillText(r.id,px,py+5)
  g.fillStyle='#f1eee1'; g.font='13px "Microsoft YaHei",sans-serif'
  const ly=py+(r.z<-250?22:30), name=r.name
  g.fillText(name+'  +'+r.elev,px,ly)
 }
 // 路线注记
 g.font='12px "Microsoft YaHei",sans-serif'; g.fillStyle='#9fc7d4'; g.textAlign='left'
 const lab=(x,z,t,col)=>{g.fillStyle=col||'#9fc7d4';const w=g.measureText(t).width;g.fillStyle='rgba(10,18,26,.72)';g.fillRect(MX(x)-3,MY(z)-11,w+6,15);g.fillStyle=col||'#b3d7de';g.fillText(t,MX(x),MY(z))}
 lab(-135,-190,'旧仓脊线'); lab(-70,-46,'避热湖'); lab(330,-262,'浸泡湖'); lab(430,-180,'巨摆阵'); lab(640,-262,'王宫金字塔'); lab(95,-250,'上层 · 贴壁'); lab(-205,182,'下层 · 冰沟'); lab(-130,150,'绳梯'); lab(505,-150,'运卷道')
 // 玩家
 const hx=MX(cg.fly?cg.flyPos.x:cg.x),hy=MY(cg.fly?cg.flyPos.z:cg.z)
 g.save(); g.translate(hx,hy); g.rotate(-cg.aim)
 g.fillStyle='#9ce7ff'; g.strokeStyle='#062231'; g.lineWidth=1.5; g.beginPath(); g.moveTo(0,-11); g.lineTo(7.5,8); g.lineTo(0,4.2); g.lineTo(-7.5,8); g.closePath(); g.fill(); g.stroke(); g.restore()
 g.fillStyle='#d9edf4'; g.textAlign='center'; g.font='12px "Microsoft YaHei",sans-serif'; g.fillText('你的位置',hx,hy+22)
 // 比例尺 & 指北
 g.save(); g.translate(MX(560),MY(360)); g.strokeStyle='#e5e2d6'; g.lineWidth=2; g.beginPath(); g.moveTo(0,0); g.lineTo(128*k,0); g.moveTo(0,-5); g.lineTo(0,5); g.moveTo(128*k,-5); g.lineTo(128*k,5); g.stroke(); g.fillStyle='#e5e2d6'; g.font='11px sans-serif'; g.fillText('128 m',64*k,16); g.restore()
 g.fillStyle='#f6e7c4'; g.font='bold 14px "Microsoft YaHei",sans-serif'; g.textAlign='left'; g.fillText('↑ 北',MX(-742),MY(-356))
 // 边框
 g.strokeStyle='#d6b27255'; g.lineWidth=1.5; g.strokeRect(ox,oy,mw,mh)
}

function cgBindInput(){
 if(!cgBound){
  cgBound=true
  const el=()=>renderer.domElement
  let drag=null
  document.addEventListener('pointerdown',e=>{ if(!cg||e.target!==el())return; drag=[e.pointerId,e.clientX,e.clientY]; try{e.target.setPointerCapture(e.pointerId)}catch{} },true)
  document.addEventListener('pointermove',e=>{ if(!cg||!drag||drag[0]!==e.pointerId)return; cg.aim-=(e.clientX-drag[1])*.0042; cg.pitch=Math.max(-.35,Math.min(1.25,cg.pitch+(e.clientY-drag[2])*.0038)); drag=[e.pointerId,e.clientX,e.clientY] },true)
  document.addEventListener('pointerup',()=>{drag=null},true); document.addEventListener('pointercancel',()=>{drag=null},true)
  document.addEventListener('wheel',e=>{ if(!cg||e.target!==el())return; e.preventDefault(); if(cg.fly)return; cg.zoom=Math.max(2.6,Math.min(26,cg.zoom+e.deltaY*.006)) },{passive:false,capture:true})
  // 双指触控（移动端粗略支持）：单指拖动旋转已由 pointer 事件处理；两指捏合缩放
  document.addEventListener('contextmenu',e=>{if(cg&&e.target===el())e.preventDefault()},true)
 }
 if(!cgKeyHandlers){
  cgKeyHandlers=true
  window.addEventListener('keydown',e=>{
   if(!cg||modal.open)return
   if(e.target&&e.target.matches&&e.target.matches('input,select,textarea'))return
   if(e.code==='Escape'&&cg.mapOpen){cgToggleMap(false);e.preventDefault();e.stopImmediatePropagation();return}
   if(e.code==='Space')e.preventDefault()
   if(e.repeat)return
   if(e.code==='KeyM'||e.code==='Tab'){e.preventDefault();cgToggleMap();return}
   if(e.code==='KeyT'){cgCycleSky();return}
   if(e.code==='KeyV'){cgToggleFly();return}
   if(e.code==='KeyH'){document.body.classList.toggle('cg-clean');return}
   if(/^Digit[1-8]$/.test(e.code)){cgGo('ABCDEFGH'[+e.code.slice(5)-1]);return}
   if(e.code==='Space'&&!cg.fly&&!cg.mapOpen&&cg.lift<=0.01){cg.vSpeed=5.5}
  },true)
  window.addEventListener('keyup',e=>{ if(cg)delete cg.keys[e.code] },true)
  window.addEventListener('keydown',e=>{ if(cg&&!modal.open&&e.code!=='Escape'&&!(e.target&&e.target.matches&&e.target.matches('input,select')))cg.keys[e.code]=true },false)
  window.addEventListener('blur',()=>{ if(cg)cg.keys={} })
 }
}

function cgUpdate(dt){
 if(!cg||mode!=='chaoge')return
 const w=cg.world, k=cg.keys, st=CG_SKY_STATES[cg.state], p=w.hero.node.position
 cg.time+=dt
 if(cg.mapOpen&&false)return
 // ---- 移动 ----
 let dx=0,dz=0
 if(!cg.mapOpen){ dx=(k.KeyD||k.ArrowRight?1:0)-(k.KeyA||k.ArrowLeft?1:0); dz=(k.KeyS||k.ArrowDown?1:0)-(k.KeyW||k.ArrowUp?1:0) }
 if(cg.fly){
  const cp=Math.cos(cg.pitch),sp=Math.sin(cg.pitch), fw=new V(-Math.sin(cg.aim)*cp,-sp,-Math.cos(cg.aim)*cp), sd=new V(Math.cos(cg.aim),0,-Math.sin(cg.aim))
  const spd=(k.ShiftLeft||k.ShiftRight)?34:13
  const mv=new V(); mv.addScaledVector(fw,-dz).addScaledVector(sd,dx)
  const up=(k.Space?1:0)-(k.KeyC||k.ControlLeft?1:0)
  mv.y+=up
  if(mv.lengthSq()>0)cg.flyPos.addScaledVector(mv.normalize(),spd*dt)
  if(cg.flyPos.y<w.floor(cg.flyPos.x,cg.flyPos.z)+1.2)cg.flyPos.y=w.floor(cg.flyPos.x,cg.flyPos.z)+1.2
  const fwdV=cgCamDir(); cg.cam.copy(cg.flyPos)
  camera.position.copy(cg.flyPos); camera.fov=55; camera.far=2200; camera.updateProjectionMatrix(); camera.lookAt(cg.flyPos.clone().add(fwdV)); camera.updateMatrixWorld()
 }else{
  const sprint=(k.ShiftLeft||k.ShiftRight)&&(dx||dz)
  cg.sprint+=((sprint?1:0)-cg.sprint)*(1-Math.exp(-dt*8))
  const spd=4.35+3.75*cg.sprint
  const dv=new V(dx,0,dz); if(dv.lengthSq()>1)dv.normalize()
  dv.applyAxisAngle(new V(0,1,0),cg.aim).multiplyScalar(spd)
  cg.vel.lerp(dv,1-Math.exp(-dt*11))
  if(cg.vel.lengthSq()<.0004)cg.vel.set(0,0,0)
  const curY=p.y
  let nx=cg.x+cg.vel.x*dt, nz=cg.z+cg.vel.z*dt
  for(const [ox,oz,r] of w.objects){const ddx=nx-ox,ddz=nz-oz,len=Math.hypot(ddx,ddz);if(len<r+.3&&len>.001){nx=ox+ddx*(r+.3)/len;nz=oz+ddz*(r+.3)/len}}
  if(cgWalkable(nx,cg.z,curY))cg.x=nx; else cg.vel.x=0
  if(cgWalkable(cg.x,nz,curY))cg.z=nz; else cg.vel.z=0
  // 跳跃
  if(cg.lift>0||cg.vSpeed>0){cg.lift+=cg.vSpeed*dt;cg.vSpeed-=15*dt;if(cg.lift<=0){cg.lift=0;cg.vSpeed=0}}
  cg.dy=w.floor(cg.x,cg.z)
  // 角色朝向
  if(cg.vel.lengthSq()>.3){const ty=Math.atan2(-cg.vel.x,-cg.vel.z);const d=Math.atan2(Math.sin(ty-w.hero.node.rotation.y),Math.cos(ty-w.hero.node.rotation.y));w.hero.node.rotation.y+=d*Math.min(1,dt*10)}
  p.set(cg.x,cg.dy+cg.lift,cg.z)
  w.hero.animate(cg.time,dt,cg.vel.length(),Math.min(1,cg.lift*2.2),0,w.floor)
  // 相机
  const f=new V(-Math.sin(cg.aim),0,-Math.cos(cg.aim)), sd=new V(Math.cos(cg.aim),0,-Math.sin(cg.aim))
  const center=new V(cg.x,cg.dy+cg.lift+1.46,cg.z).addScaledVector(sd,.42), dist=cg.zoom
  const desired=center.clone().addScaledVector(f,-dist*Math.cos(cg.pitch)); desired.y+=.3+dist*Math.sin(cg.pitch)
  const gy=w.floor(desired.x,desired.z)+.6; if(desired.y<gy)desired.y=gy
  cg.cam.lerp(desired,1-Math.exp(-dt*12))
  cg.fov+=(55+3.4*cg.sprint-cg.fov)*(1-Math.exp(-dt*6))
  camera.position.copy(cg.cam); camera.fov=cg.fov; camera.far=620; camera.updateProjectionMatrix(); camera.lookAt(center); camera.updateMatrixWorld()
 }
 // NPC 待机呼吸/微动
 if(!cg.fly){for(let i=0;i<w.team.length;i++){const n=w.team[i];n.animate(cg.time+i*1.7,dt,0,0,0,w.floor)}}
 else{for(let i=0;i<w.team.length;i++){const n=w.team[i];n.animate(cg.time+i*1.7,dt,0,0,0,w.floor)}}
 // 世界更新 & 合成
 const focus=cg.fly?cg.flyPos:p
 w.update(cg.time,dt,focus,camera,cg.state)
 composite(w.scene,camera,cg.time,st.day,st.lens,false,st.veil??.5)
 // 区域与 HUD
 let best=null,bd=1e9; for(const r of CG_REGION_LIST){const d=Math.hypot(cg.x-r.x,cg.z-r.z);if(d<bd){bd=d;best=r}}
 const inR=best&&bd<=best.r?best.id:null
 if(inR!==cg.region){cg.region=inR;cgUpdateCard(true)}
 cg.hudT+=dt; if(cg.hudT>.15){cg.hudT=0;cgUpdateCard(false)}
 const arrow=document.getElementById('cgArrow'); if(arrow)arrow.style.transform='rotate('+(-cg.aim)+'rad)'
 if(cg.skyChanged){cg.lastSky=cg.state;cg.skyChanged=false}
}

// ---------- 与主框架衔接 ----------
if(typeof actions!=='undefined'){
 actions.chaoge=()=>startChaoge()
 const origHome=actions.home
 actions.home=()=>{ if(cg)cgStop(); return origHome&&origHome() }
}
// 通过 URL ?chaoge 直接进入（可带地标字母，如 ?chaoge=C）
try{
 const qp=new URLSearchParams(location.search)
 if(qp.has('chaoge')){ const rg=(qp.get('chaoge')||'A').toUpperCase(); requestAnimationFrame(()=>startChaoge(CG_REGIONS[rg]?rg:'A')) }
}catch(e){}
window.chaogeDebug={start:startChaoge,go:id=>cgGo(id),stop:()=>{if(cg){cgStop();home()}},sky:s=>cgSetSky(s),fly:()=>cgToggleFly(),map:()=>cgToggleMap(),
 state:()=>cg?{x:cg.x,z:cg.z,y:cg.world.floor(cg.x,cg.z),region:cg.region,sky:cg.state,fly:cg.fly,map:cg.mapOpen,cam:camera.position.toArray(),q:quality}:null,
 teleport:(x,z)=>{if(!cg)return;cg.x=x;cg.z=z;cg.dy=cg.world.floor(x,z);cg.lift=0;cg.vel.set(0,0,0);cgSnapCamera();cg.region=null;cgUpdateCard(true)},
 setCam:(x,y,z,tx,ty,tz)=>{if(!cg)return;cg.fly=true;cg.flyPos.set(x,y,z);const dx=tx-x,dy=ty-y,dz=tz-z;cg.aim=Math.atan2(-dx,-dz);cg.pitch=Math.asin(Math.max(-.99,Math.min(.99,-dy/Math.hypot(dx,dy,dz))));camera.position.set(x,y,z);camera.lookAt(tx,ty,tz);camera.updateMatrixWorld()},
 world:()=>cg?cg.world:null}
