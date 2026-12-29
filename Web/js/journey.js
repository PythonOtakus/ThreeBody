'use strict'
// x,z are metres in the playable world. Each goal has an interaction radius, prop and consequence.
const quest=[
 [
 [0,53,'追上周文王','交谈','周文王　「冷啊。」我正赶往朝歌，给纣王献一部万年历。','wen'],
 [0,53,'查看木箱中的五层沙漏','翻转沙漏','周文王　每八小时漏完一次。在乱纪元，太阳可不能用来计时。','glass'],
 [-2,19,'到篝火旁抵御严寒','添柴','沙漏翻转六次，过去了两天。曙光退去，太阳仍未升起。','camp'],
 [2,12,'照看断粮的追随者','收起脱水的追随者','周文王　我答应过，一定要把他带到朝歌。','skin'],
 [2,-10,'穿过伏羲的巨摆阵','在篝火旁休息','周文王　巨摆的节律是为了催眠太阳。现在，轮到我的六十四卦了。','camp'],
 [0,-34,'进入朝歌王宫','进入金字塔','纣王　让我看看你的万年历。','enter'],
 [-2,-5,'陪周文王觐见纣王','呈上万年历','周文王　四十一日乱，五日恒，二十三日乱，十八日恒，八日乱。此后是三年零九个月的长恒纪元。','divine',true],
 [0,-14,'等待长恒纪元','加速时间','二十天的日照分毫不差。纣王下令，浸泡！','leave',true],
 [-11,-21,'将追随者带到湖边','浸泡复活','追随者在水中渐渐舒展开来。八天之后，整个朝歌都复活了。','soak'],
 [-5,-15,'登岸观察夜空','标记三颗飞星','纣王　脱水——','stars'],
 [-13,-28.3,'暴雪降临，返回干仓','将脱水者送入干仓','雪埋住了金字塔。水、干冰，最后连空气也化成淡蓝色的雪。','snow']
 ],
 [
 [0,-5,'前往削平的金字塔','检查石阶','原来的洞门已被封死。沿着新凿的石阶登上观星台。','base'],
 [-3,-31.43,'登上观星台，找到墨子','查看双层铜球','墨子　宇宙是悬浮在火海中的空心球。透过球壳，火光就成了日月星辰。','orb'],
 [4,-34,'用望远镜观测太阳','装入烟熏滤镜','在半透明的气态外层里，藏着一颗明亮致密的日核。','scope'],
 [4,-34,'追踪飞星','取下滤镜','你记录了十多天的天象。飞星与日核何其相似。','twins'],
 [0,-30,'回到平台边缘，等待日出','观测地平线','第十七天，一道银弧越过地平线。那是太阳的边缘。','burn']
 ],
 [
 [0,19,'以哥白尼的身份重新登录','整理观测记录','三颗飞星出现，长夜就会来临。飞星是远方的太阳。','notes'],
 [0,-34,'进入教廷','进入大殿','教皇　你是不是也带了份万年历？','enter'],
 [-4,-11,'向伽利略展示观测记录','解释飞星','哥白尼　当气态外层变得透明，我们只能看见那颗发光的日核。','report',true],
 [0,-15,'在长桌前揭示三体模型','演示引力运动','亚里士多德　那么，为什么没人同时见过三颗太阳？','model',true],
 [0,12,'热浪涌入，逃离大殿','冲出大殿','三日凌空！','leave',true],
 [0,-17,'在三日凌空中寻找干仓','发出脱水警报','第三颗太阳也出现在天空。没有人来得及脱水。','triple']
 ],
 [
 [-1,18,'寻找牛顿与冯·诺伊曼','听取运算方案','冯·诺伊曼　白旗为零，黑旗为一。每三名士兵就能组成一个门。','talk'],
 [3,9,'检验与门','指挥输出旗','两名输入士兵都举黑旗，输出才是黑旗。','and'],
 [-3,3,'检验或门','指挥输出旗','只要有人举黑旗，输出就应为黑旗。','or'],
 [0,-22,'启动秦一号人列计算机','传令计算','一年零四个月后，长恒纪元如期而至。马匹却开始漂浮。','compute'],
 [0,-32,'向秦始皇报告引力异常','仰望三日连珠','三颗太阳排在同一方向。整座金字塔分崩离析。','align']
 ],
 [
 [-3,18,'寻找拉小提琴的老人','与爱因斯坦交谈','爱因斯坦　所有人都在参加单摆启动仪式。','talk'],
 [3,-8,'向秘书长询问巨月的来历','追溯大撕裂','秘书长　三次近掠把行星撕成两半。九千万年过去了，才有了我们的文明。','moon'],
 [7,-22,'抵达三体纪念碑','松开绞车','巨月改变了重力。摆锤的周期时刻都在变化。','swing'],
 [0,-11,'回到纪念碑前','记录摆动周期','十一颗行星已经被吞噬。三体文明将飞向宇宙，寻找新的家园。','observe']
 ],
 [
 [0,15,'最后一次登录','询问身旁的人','伟大的哥白尼，你怎么来得这样晚？三轮文明都过去了。','talk'],
 [0,-10,'穿过人群，前往观礼处','寻找星阵','一千艘战舰在同步轨道上列阵。目的地是四光年外的恒星。','formation'],
 [0,-15,'见证舰队启航','目送远征','千里之行始于足下，关键是要找对目标。','depart']
 ]
]
let boom=4.38,glassCam=0,composite,renderer,realm,hero,camera,realmID='',worldTime=0,daylight=.21,weather='',aim=0,pitch=.108,zoom=4.28,
 velocity=new V(),lift=0,vSpeed=0,stamina=100,warmth=100,energy=0,gesture=0,nearby=false,
 key={},stick=[0,0],pad=null,pan=null,doing='',waitUntil=0,subtitleUntil=0,saveTime=0,virtualRun=false,stage=0,
 team=[],wrapped,roll,heroShade,moonShot=0,gamePaused=false
function initGPU(){
 if(renderer)return
 renderer=new T.WebGLRenderer({antialias:true,alpha:false,powerPreference:'high-performance'})
 composite=cinema(renderer)
 renderer.domElement.id='realm';document.body.insertBefore(renderer.domElement,$('#shade'))
 renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap
 camera=new T.PerspectiveCamera(57,1,.045,610);camera.rotation.order='YXZ'
 fitGame();addEventListener('resize',fitGame)
 const el=renderer.domElement
 el.onpointerdown=e=>{if(mode!=='play')return;el.setPointerCapture(e.pointerId);pan=[e.pointerId,e.clientX,e.clientY]}
 el.onpointermove=e=>{if(pan&&pan[0]===e.pointerId){
 if(shotMode){
 shotMode.yaw-=(e.clientX-pan[1])*.005
 shotMode.tilt=clamp(shotMode.tilt+(e.clientY-pan[2])*.004,-.85,1.41)
 pan=[e.pointerId,e.clientX,e.clientY];return
 }
 aim-=(e.clientX-pan[1])*.005;pitch=clamp(pitch+(e.clientY-pan[2])*.004,-.53,.88);pan=[e.pointerId,e.clientX,e.clientY]}}
 el.onlostpointercapture=()=>pan=null
 el.onwheel=e=>{
 if(shotMode)shotMode.length=clamp(shotMode.length+e.deltaY*.002,.64,10)
 else zoom=clamp(zoom+e.deltaY*.004,2.35,7)
 }
 el.oncontextmenu=e=>e.preventDefault()
}
function fitGame(){
 if(!renderer)return
 renderer.setPixelRatio(Math.min(devicePixelRatio,quality?1.5:.82,Math.sqrt((quality?2700000:940000)/(w*h))))
 realm?.graphics();renderer.setSize(w,h);camera.aspect=w/h;camera.fov=w<h?68:57;camera.updateProjectionMatrix()
}
function disposeRealm(){
 if(!realm)return
 realm.monument?.dispose();realm.reflection?.dispose()
 const keep=new Set(Object.values(forms)),shared=new Set([...paints.values(),metal,gold])
 realm.scene.traverse(m=>{
 if(m.shadow)m.shadow.dispose();if(m.geometry&&!keep.has(m.geometry))m.geometry.dispose()
 if(m.isSkinnedMesh)m.skeleton.dispose()
 if(m.isInstancedMesh)m.dispose()
 if(m.material&&!shared.has(m.material)){if(!m.material.map?.userData.shared)m.material.map?.dispose();m.material.dispose()}
 })
}
function loadWorld(inside){
 const id=c+'-'+inside
 if(realmID===id)return
 disposeRealm();realmID=id;realm=landscape(c,inside)
 hero=adventurer(realm.scene)
 if(realm.monument)hero.reflected=travellerLOD(hero,0)
 heroShade=group(realm.scene)
 team=[]
 function person(x,z,kind=1,angle=Math.PI){
 const npc=adventurer(realm.scene,kind);npc.node.position.set(x,floorAt(x,z),z);npc.node.rotation.y=angle;team.push(npc);return npc
 }
 if(inside){
 person(0,-17,2).node.position.y=.86;if(c===0)royalAudience(team[0]);else seatActor(team[0]);person(c===2?2.32:-2,-5,1);person(-4,-11,3)
 }else if(!c){
 person(0,53,1,0);person(1.72,53,3,0)
 wrapped=group(realm.scene,2,floorAt(2,12)+.2,12)
 tube(wrapped,leatherBrown,0,0,0,.18,.98).rotation.z=Math.PI/2
 for(let x of [-.3,.3])tube(wrapped,gold,x,0,0,.19,.05).rotation.z=Math.PI/2
 }else if(c===1)person(-.95,-33,1)
 else if(c===3){person(-1,18,3);person(1,18,2);person(0,-32,1)}
 else if(c===4){const player=person(-3,18);player.perform=streetPlayer(player);person(3,-8,3)}
 else if(c===5)person(-1.18,15,2)
 realm.contact=grounded(realm.scene,[hero,...team],floorAt)
}
function floorAt(x,z){
 if(c===4)return 0
 if(c===0&&!realmID.endsWith('true')&&(s<8||s===10)&&Math.hypot(x+20,(z+20)*1.24)<13)return Math.max(-.48,terrainY(x,z))
 if(realmID.endsWith('true')){
 const rise=clamp((-z-14.74)*.487)*clamp((5.44-Math.abs(x))*.73)
 return .03+.82*rise*clamp((z+21.26)*1.57)
 }
 if(c===1&&Math.abs(x)<2.66&&z<-6.7&&z>-29.2)return Math.max(0,(-z-6.7)*.492)
 if(c===1&&z<=-29&&z>-41&&Math.abs(x)<11)return 11.1
 return terrainY(x,z)
}
function clearKeys(){key={};stick=[0,0];virtualRun=false;pan=null;pad=null}
function goal(){return quest[c][s]}
let food=2,found=[],carried=false
function checkpoint(){
 if(mode!=='play'||!hero||!goal())return
 save.supplies={food,found,warmth,stamina}
 save.chapter=c;save.step=s;save.xyz=[hero.node.position.x,hero.node.position.z,aim];storeData()
}
function play(ch,n,resume=false){
 clearExchange()
 try{initGPU()}catch(e){console.error(e);dialog('无法启动 3D 场景','<p class="copy">当前浏览器无法创建 WebGL 上下文。请在启用图形加速的 Edge 或 Chrome 中打开。</p>');return}
 c=ch;s=n;const inside=!!goal()[6]
 change('play','rpg');document.body.classList.add('rpg')
 fitGame();loadWorld(inside);clearKeys();doing='';worldTime=0;saveTime=0;stamina=warmth=100;gesture=lift=vSpeed=0;velocity.set(0,0,0)
 stage=0;nextStep=0;realm.tracks?.reset()
 if(!n&&!resume||resume&&!save.xyz){food=2;found=[]}
 if(resume&&save.xyz&&save.supplies)({food,found,warmth,stamina}=save.supplies)
 let [x,z,a]=resume&&save.xyz?save.xyz:inside?[0,13,0]:s>0?[0,-31,Math.PI]:[0,c===0?69:39,0]
 // Saved positions may predate the warehouse, the telescope or the UN steps.
 if(resume&&!inside){
 if(c===0&&Math.abs(x+13)<4.93&&z<-29.47){z=-28.45;a=0}
 if(c===4&&x<-4.68&&x>-21.3&&z>5&&z<16.2){x=-3.84;z=16.28;a=0}
 if(c===1&&Math.hypot(x+3,z+33)<1.82){z=-30.96;a=0}
 if(c===1&&Math.hypot(x-4,z+34)<.9){z=-32.72;a=0}
 }
 boom=4.38;glassCam=0;hero.node.position.set(x,floorAt(x,z),z);hero.node.rotation.y=aim=a;pitch=inside?.04:-.112;zoom=4.38
 daylight=c===0&&s>=2&&s<8||c>=4?-.16:.235
 ui.innerHTML=`<div class="vignette"></div><div class="objective"><div class="qtitle"></div><div id="goal"></div></div>
 <div class="compass"><span>北</span><b>◇</b></div>
 <div class="waypoint"><b></b><span></span></div>
 <div class="crosshair"></div><div class="subtitles"></div>
 <button id="use" data-do="use"></button>
 <div class="vitals"><div class="who"></div><div class="bars"><i></i><i></i></div><small></small></div>
 <div class="hints"><button data-do="photo"><kbd>P</kbd> 拍照</button>　<kbd>WASD</kbd> 移动　<kbd>Shift</kbd> 奔跑　<kbd>空格</kbd> 跳跃　拖动视角　<kbd>E</kbd> 互动</div>
 <div id="stick"><i></i></div><button class="touch jump" data-do="jump">跃</button><button class="touch sprint" data-do="run">跑</button>`
 const padEl=$('#stick')
 padEl.onpointerdown=e=>{padEl.setPointerCapture(e.pointerId);pad=e.pointerId;padEl.onpointermove(e)}
 padEl.onpointermove=e=>{
 if(pad!==e.pointerId)return
 const r=padEl.getBoundingClientRect(),dx=e.clientX-r.x-r.width*.5,dy=e.clientY-r.y-r.height*.5
 const m=Math.max(33,Math.hypot(dx,dy));stick=[dx/m,dy/m];$('#stick i').style.transform='translate('+stick[0]*33+'px,'+stick[1]*33+'px)'}
 padEl.onlostpointercapture=()=>{pad=null;stick=[0,0];if($('#stick i'))$('#stick i').style.transform=''}
 ui.insertAdjacentHTML('beforeend','<button id="bag" data-do="bag" title="地图与行囊 (M)" aria-label="地图与行囊">'+icon('book')+'<small>M</small></button>')
 mission();frameJob=updateRPG
}
function mission(){
 const [x,z,label,action,words,kind,inside]=goal()
 $('.qtitle').textContent=(c===5?'远征':'第 '+chapters[c].civil+' 号文明')+'　/　'+(inside?(c===2?'教廷':'王宫'):['朝歌','观星台','教廷','秦一号','联合国','戈壁'][c])
 $('#goal').textContent=label;$('.who').textContent=c>1?'哥白尼':save.name
 $('#use').classList.toggle("clockAction",kind==='glass')
 $('#use').innerHTML='<kbd>E</kbd>'+action
 weather=!c&&s<2?'dawn':kind==='snow'?'snow':kind==='triple'?'triple':kind==='observe'?'swing':''
 carried=c===0&&s>=4&&s<=8
 if(!c&&!inside){
 wrapped.visible=kind==='skin'
 if(wrapped.visible){wrapped.position.set(2,floorAt(2,12)+.2,12);wrapped.scale.setScalar(1)}
 for(let j=0;j<2;j++){
 const m=team[j].node
 m.visible=s<3||(!j&&s<6)||(j===1&&s===9)
 if(s===0){m.position.x=j*1.72;m.position.z=53;m.rotation.y=0}
 if(s===1&&worldTime===0){m.position.x=hero.node.position.x+(j?2.71:0);m.position.z=hero.node.position.z-2.03;m.rotation.y=Math.PI}
 if(!j&&s>=3&&s<6)m.position.set(-1.4,0,s===3?11:s===4?-10:-32)
 if(j===1&&s===9){m.rotation.x=0;m.position.set(-11,terrainY(-11,-21),-21)}
 }}
 if(kind==='stars'||kind==='twins'||kind==='formation')daylight=-.23
 if(kind==='triple')daylight=.5
 checkpoint();nearby=false
}
function talk(text,dur=4){
 $('.subtitles').textContent=text;subtitleUntil=worldTime+dur
}
function pass(){
 const old=goal();s++
 doing='';stage=0;targets=[];fx='rpg';time=0;$('#trial')?.remove()
 if(!goal()){ending();return}
 if(!!old[6]!==!!goal()[6]){
 play(c,s);if(!(c===2&&old[5]==='enter'))talk(old[4],6)
 }else mission()
}
function use(){
 if(exchange)return nextLine()
 if(doing||!nearby||modal.open)return
 const [x,z,label,action,words,kind]=goal()
 ring(246)
 const lines=exchanges[c+'.'+s]
 if(lines)return beginExchange(lines)
 performInteraction()
}
function performInteraction(){
 const [x,z,label,action,words,kind]=goal()
 gesture=1
 if(['scope','model','and','or','stars','twins','moon','depart','align','compute'].includes(kind))return trial(kind)
 if(kind==='glass'){
 stage++;doing='turnGlass';waitUntil=worldTime+.65
 return talk('沙漏翻转　'+stage+' / 3　·　已过去 '+stage*8+' 小时',2)
 }
 if(kind==='camp'||kind==='soak'){warmth=100;stamina=100}
 if(kind==='soak'){
 doing=kind;waitUntil=worldTime+4.35;velocity.set(0,0,0)
 const m=team[1].node
 m.visible=true;m.rotation.y=-2.29
 m.position.set(-13.67,-2.56,-21.31)
 }
 if(kind==='camp'&&!found.includes(s)){food++;found.push(s);toast('篝火补给　·　鱼干 +1')}
 if(kind==='swing'){weather='hoist';doing=kind;waitUntil=worldTime+5.6+(1-(realm.swings[0].userData.rise??0))/.44;velocity.set(0,0,0)}
 if(kind==='leave'||kind==='enter'){
 doing='cross';waitUntil=worldTime+.64
 document.body.classList.add('crossing')
 return
 }
 talk(words,5.2)
 if(kind==='snow'||kind==='triple'||kind==='burn'||kind==='observe'){
 doing='finish';waitUntil=worldTime+4;if(kind==='burn')weather='inferno';return}
 if(!doing&&['skin','camp','notes','base','formation'].includes(kind)){
 doing='reach';waitUntil=worldTime+1.06
 }
 if(!doing)pass()
}
function trial(kind){
 if(kind==='compute'||kind==='depart'){
 camera.userData.entry={eye:camera.position.clone(),rotation:camera.quaternion.clone()}
 }
 doing=kind;time=0;meter=0;stage=0;fx=kind;targets=[];velocity.set(0,0,0)
 ui.insertAdjacentHTML('beforeend','<section id="trial"></section>')
 const el=$('#trial')
 if(kind==='stars'||kind==='twins'){
 background('waste');document.body.classList.add('movie');el.innerHTML='<div class="trialmsg">捕捉飞星　<span>0 / '+(kind==='stars'?3:2)+'</span></div>'
 for(let i=0;i<(kind==='stars'?3:2);i++){
 const b=document.createElement('button');b.className='target';b.setAttribute('aria-label','飞星 '+(i+1));b.dataset.do='catch';el.appendChild(b);targets.push(b)}
 }else if(kind==='and'||kind==='or'){
 el.className='backdrop';el.innerHTML='<div class="trialmsg"></div>';flagTask()
 }else if(kind==='scope'){
 el.innerHTML='<div class="trialmsg">旋转调焦环，让日核清晰可见<input type="range" min="0" max="100" value="10" aria-label="调焦"></div>'
 el.querySelector('input').oninput=e=>{meter=Math.abs(e.target.value-74)<7?1:0;if(meter&&!$('#trial button'))el.querySelector('.trialmsg').insertAdjacentHTML('beforeend',btn('记录日核','finish','hot'))}
 }else if(kind==='model'){orbit=new Orbit(2);el.innerHTML='<div class="trialmsg">'+btn('呈交三体模型','finish','hot')+'</div>'}
 else if(kind==='depart'){fx='rpg';waitUntil=worldTime+8.3;el.innerHTML='<div class="trialmsg">'+goal()[4]+'</div>'}
 else if(kind==='compute'){fx='rpg';waitUntil=worldTime+4;el.innerHTML='<div class="trialmsg">秦一号正在运算　<span></span></div>'}
 else{
 background(({moon:'moon',align:'alignment'}[kind]));document.body.classList.add('movie')
 el.className='cutscene';el.innerHTML='<div class="trialmsg">'+goal()[4]+'</div>';waitUntil=worldTime+4.6
 }
}
function flagTask(){
 const [x,y]=[[1,0],[1,1],[0,0]][stage]
 $('#trial .trialmsg').innerHTML=(doing==='and'?'与门 · 同为黑旗时输出黑旗':'或门 · 任一黑旗时输出黑旗')+'　'+(stage+1)+' / 3<div class="flags">'+[x,y].map(b=>'<i style="background:'+(b?'#08090a':'#f4ebd4')+'"></i>').join('')+'</div><div class="actions">'+btn('白旗　0','white')+btn('黑旗　1','black')+'</div>'
}
function finishTrial(){
 delete camera.userData.entry
 document.body.classList.remove('movie')
 talk(goal()[4],5);pass()
 }
function interact(id,b){
 if(id==='continue')return play(c+1,0)
 if(mode!=='play')return
 if(id==='photo')return photoMode()
 if(id==='take')return takePhoto()
 if(shotMode)return
 if(id==='bag')return journal(modal.open)
 if(id==='eat'){
 if(!food)return
 food--;warmth=clamp(warmth+45,0,100);stamina=100;checkpoint();modal.close();talk('吃下一份鱼干，体温回升，耐力恢复。')
 return
 }
 if(id==='use')use()
 if(id==='jump')jump()
 if(id==='run'){virtualRun=!virtualRun;b.classList.toggle('active',virtualRun)}
 if(id==='finish')finishTrial()
 if(id==='catch'){
 b.classList.add('done');b.disabled=true;stage++;ring(530)
 if(stage===targets.length)finishTrial()
 else $('#trial span').textContent=stage+' / '+targets.length
 }
 if(id==='black'||id==='white'){
 let expected=(doing==='and'?[0,1,0]:[1,1,0])[stage]
 if(Number(id==='black')!==expected)return toast('输出错误，请核对两面输入旗。')
 if(++stage===3)finishTrial();else flagTask()
 }}
function jump(){if(mode==='play'&&!doing&&lift===0&&stamina>12){vSpeed=5.3;stamina-=12}}
function ending(){
 const a=chapters[c]
 change('end','');document.body.classList.add('arriving');background(a.art,'dim');ring(110);clearKeys()
 save.done=Math.max(save.done,c+1);save.chapter=(c+1)%6;save.step=0;save.xyz=null;storeData()
 ui.innerHTML='<section class="ending"><span class="kicker">'+(c===5?'三体 · 终章':'第 '+a.civil+' 号文明')+'</span><h2>'+a.end+'</h2><p>'+a.summary+'</p><div class="actions">'+
 (c<5?btn(c===2?'登录第二级':c===4?'最后一次登录':'再次登录','continue','hot'):btn('文明档案','archive','hot'))+btn('返回主菜单','home')+'</div></section>'
}
function valid(x,z,inside,p){
 if(!inside&&c===0&&Math.abs(x+13)<4.83&&z<-29.48)return false
 if(inside)return !(c===0&&Math.hypot(x+3,z+9)<1.26)&&Math.abs(x)<9.9&&z<17&&z>-20&&!(c===2&&Math.abs(x)<2&&Math.abs(z+7)<5.5)
 if(Math.abs(x)>54||z>83||z<(c===1?-38:c>=4?-43:-35))return false
 if(c===4&&x<-4.89&&x>-21.1&&z>5.34&&z<15.1)return false
 if(c===1&&floorAt(x,z)-p.y>1.04)return false
 return true
}
function updateRPG(dt){
 if(shotMode)return photoFrame()
 const [gx,gz,label,action,words,kind,inside]=goal()
 worldTime+=dt;gesture=Math.max(0,gesture-dt*1.65)
 const body=hero.node,p=body.position
 if(directExchange(dt))return
 if(doing&&$('#trial')){
 if(doing==='depart'||doing==='compute')watchEvent(doing,dt,p)
 if(doing==='compute')$('#trial span').textContent=Math.min(100,Math.floor(time*25))+' %'
 if(['compute','moon','align','depart'].includes(doing)&&worldTime>=waitUntil)finishTrial()
 return}
 if(doing&&worldTime>=waitUntil){
 if(doing==='turnGlass'&&stage<3){doing='';nearby=true;return}
 const crossed=doing==='cross'
 pass()
 if(crossed)document.body.classList.add('arriving')
 return
 }
 if(doing==='reach'||doing==='cross')gesture=sin(Math.PI*clamp((waitUntil-worldTime)/(doing==='reach'?1.06:.64)))
 if(doing==='reach'&&kind==='skin'){
 const fold=T.MathUtils.smoothstep(worldTime,waitUntil-.64,waitUntil-.12)
 wrapped.position.y=floorAt(2,12)+.2+.69*fold
 wrapped.position.x=2+(p.x-2)*fold;wrapped.position.z=12+(p.z-12)*fold
 wrapped.scale.setScalar(1-.97*fold)
 }
 const dx=(key.KeyD||key.ArrowRight?1:0)-(key.KeyA||key.ArrowLeft?1:0)+stick[0],
 dz=(key.KeyS||key.ArrowDown?1:0)-(key.KeyW||key.ArrowUp?1:0)+stick[1]
 if(!doing)aim+=dt*((key.KeyQ?1:0)-(key.KeyR?1:0))*2.3
 const moving=!doing&&Math.abs(dx)+Math.abs(dz)>.01
 const sprint=(key.ShiftLeft||key.ShiftRight||virtualRun)&&moving&&stamina>1
 stamina=clamp(stamina+dt*(sprint?-10:13),0,100)
 const speed=(sprint?7.3:3.85)*(warmth<8?.58:1)*(carried?.86:1)
 const dir=new V(dx,0,dz).clampLength(0,1).applyAxisAngle(new V(0,1,0),aim)
 velocity.lerp(dir.multiplyScalar(doing?0:speed),1-Math.exp(-dt*12))
 let nx=p.x+velocity.x*dt,nz=p.z+velocity.z*dt
 for(let [x,z,r] of realm.objects){
 const len=Math.hypot(nx-x,nz-z)
 if(len<r+.23&&len>.001){nx=x+(nx-x)*(r+.23)/len;nz=z+(nz-z)*(r+.23)/len}}
 for(const npc of team){
 if(!npc.node.visible)continue
 const v=npc.node.position,dx=nx-v.x,dz=nz-v.z,r=Math.hypot(dx,dz)
 if(r<.69&&r>.001&&Math.abs(v.y-p.y)<1.5){
 nx=v.x+dx*.69/r;nz=v.z+dz*.69/r
 }
 }
 if(valid(nx,p.z,inside,p))p.x=nx
 if(valid(p.x,nz,inside,p))p.z=nz
 if(!exchange&&velocity.lengthSq()>.15){
 let dy=Math.atan2(-velocity.x,-velocity.z)-body.rotation.y
 body.rotation.y+=Math.atan2(sin(dy),cos(dy))*Math.min(1,dt*12)}
 vSpeed-=dt*14;lift=Math.max(0,lift+vSpeed*dt);if(!lift)vSpeed=0
 const floor=floorAt(p.x,p.z)
 p.y=floor+lift;heroShade.position.set(p.x,floor+.04,p.z);heroShade.visible=lift<.15
 hero.reach=doing==='reach'&&(kind==='camp'||kind==='skin')?gesture:0
 hero.animate(worldTime,dt,velocity.length(),clamp(lift*2),gesture,floorAt)
 team.forEach((npc,i)=>{
 let pace=npc.cue?.stride||0,m=npc.node
 if(!m.visible)return
 if(i===1&&doing==='soak'){
 const elapsed=worldTime-waitUntil+4.35
 const rise=T.MathUtils.smoothstep(elapsed,.29,2.28)
 const stride=T.MathUtils.smoothstep(elapsed,1.92,4.24)
 m.position.x=-13.67+2.67*stride;m.position.z=-21.31+.31*stride
 m.position.y=floorAt(m.position.x,m.position.z)-1.23*(1-rise)
 m.rotation.x=.68*(1-rise);pace=stride>0&&stride<1?1.19:0
 }
 if(!c&&!inside&&s===1&&i===0)m.rotation.y+=Math.atan2(sin(Math.PI-m.rotation.y),cos(Math.PI-m.rotation.y))*(1-Math.exp(-5*dt))
 if(!c&&!inside&&s<6){
 if(!s&&!exchange&&m.position.z>45){m.position.z-=dt*.7;pace=.7}
 if(s===2&&m.position.z>12){
 pace=4.5;m.position.z-=dt*pace
 m.position.x=T.MathUtils.damp(m.position.x,i?1.63:-1.3,2,dt)
 m.rotation.y=T.MathUtils.damp(m.rotation.y,0,6,dt)}
 if(s>2&&i===0&&!exchange)m.rotation.y+=Math.atan2(sin(Math.PI-m.rotation.y),cos(Math.PI-m.rotation.y))*(1-Math.exp(-dt*5))
 m.position.y=floorAt(m.position.x,m.position.z)}
 npc.animate(worldTime+i,dt,pace,0,0,floorAt);npc.perform?.(worldTime)})
 const forward=new V(-sin(aim),0,-cos(aim)),side=new V(cos(aim),0,-sin(aim))
 let offset=w<h?.28:.8
 const center=p.clone().addScaledVector(side,offset);center.y+=1.41
 let distance=zoom
 for(let [x,z,r] of realm.objects){
 const rel=new V(x-center.x,0,z-center.z),depth=-rel.dot(forward)
 const width=r+.24,lateral=rel.dot(side)
 if(depth>0&&depth<distance+width&&Math.abs(lateral)<width)
 distance=Math.min(distance,Math.max(1.03,(depth-Math.sqrt(width*width-lateral*lateral))/Math.max(.4,cos(pitch))))}
 // Pull in immediately on contact. Ease out when a pillar leaves the boom.
 boom=Math.min(distance,T.MathUtils.damp(boom,distance,7.4,dt))
 distance=boom
 const baseFov=w<h?68:57
 const fov=T.MathUtils.damp(camera.fov,baseFov+3.6*T.MathUtils.smoothstep(velocity.length(),3.95,7.2),6,dt)
 if(Math.abs(fov-camera.fov)>.001){camera.fov=fov;camera.updateProjectionMatrix()}
 const eye=center.clone().addScaledVector(forward,-distance*cos(pitch));eye.y+=distance*sin(pitch)+.48
 if(c<4&&!inside&&c!==1)eye.z=Math.max(-35.15,eye.z)
 if(inside){eye.x=clamp(eye.x,-9.84,9.84);eye.z=Math.max(eye.z,-21.6)}
 eye.y=Math.max(eye.y,floorAt(eye.x,eye.z)+.39)
 glassCam+=((kind==='glass'&&!pan&&Math.hypot(p.x-team[0].node.position.x,p.z-team[0].node.position.z)<2.55&&!moving?1:0)-glassCam)*(1-Math.exp(-dt*5))
 if(glassCam>.001){
 const box=team[0].node.position
 eye.lerp(box.clone().add(new V(.477,1.46,1.84)),glassCam)
 center.lerp(box.clone().add(new V(.365,1.29,.12)),glassCam)
 }
 if(doing==='swing'&&weather==='hoist'&&worldTime>=waitUntil-5.6){realm.swings[0].userData.rise=1;weather='swing'}
 document.body.classList.toggle('watching',doing==='swing'||doing==='soak'||weather==='inferno'||doing==='finish'&&kind==='triple')
 if(doing==='soak'){
 const elapsed=worldTime-waitUntil+4.35
 const f=T.MathUtils.smoothstep(elapsed,0,.8)*T.MathUtils.smoothstep(waitUntil-worldTime,0,.65)
 eye.lerp(new V(-9.3,1.22,-16.83),f)
 center.lerp(new V(-13.14+.41*elapsed,.111,-21.3),f)
 }
 if(doing==='finish'&&kind==='triple'){
 const f=T.MathUtils.smoothstep(worldTime-waitUntil+4,0,.83)
 eye.lerp(new V(p.x+1,3.54,p.z-6.38),f)
 center.lerp(new V(0,7.44,p.z+16),f)
 }
 if(c===1&&weather==='inferno'){
 const f=clamp((4+worldTime-waitUntil)*1.7)
 eye.lerp(new V(-.6,13.18,-29.21),f);center.lerp(new V(0,18,5),f)
 }
 if(c===4&&doing==='swing'){
 const f=T.MathUtils.smoothstep(worldTime-waitUntil+5.6,0,.81)*T.MathUtils.smoothstep(waitUntil-worldTime,0,.81)
 eye.lerp(new V(5,5,-4),f);center.lerp(new V(0,8.54,-24),f)
 }
 dialogueCamera(eye,center)
 camera.userData.focus=glassCam>.48?1.89:Math.max(1.1,distance-.13)
 camera.position.copy(eye);camera.lookAt(center);camera.updateMatrixWorld()
 if(inside)daylight=-.16
 else {
 if(!c&&s===2)weather=p.z<39&&p.z>24?'blue':''
 if(!c&&s===3)weather=''
 daylight+=((kind==='stars'||kind==='twins'||kind==='snow'||(s===2||s>3&&s<6)&&c===0||c>=4?-.2:kind==='burn'?-.099:.198)-daylight)*dt
 }
 realm.update(worldTime,dt,body,camera,daylight,weather)
 const cold=(daylight<-.08||weather==='dawn')&&!inside&&c===0
 const safe=realm.lamps.some(m=>m.position.distanceToSquared(p)<10)
 if(moving&&velocity.length()>1&&lift===0&&worldTime>nextStep){
 const stride=1.48+clamp((velocity.length()-1)/2.85)*.88+clamp((velocity.length()-3.8)/3.5)*1.07
 nextStep=worldTime+clamp(.5*stride/velocity.length(),.21,.44)
 const wading=!inside&&c<2&&p.y<-.485&&Math.hypot(p.x+20,(p.z+20)*1.24)<13.65
 footfall(inside,wading);if(c!==1||p.z>-6.6||wading)realm.tracks?.step(body,worldTime)
 }
 warmth=clamp(warmth+dt*(cold&&!safe?(weather==='snow'?-3:-1.55):8),0,100)
 if(warmth===0){const fire=realm.lamps.reduce((a,b)=>a.position.distanceToSquared(p)<b.position.distanceToSquared(p)?a:b);p.copy(fire.position);p.x+=1;warmth=50;talk('严寒使你失去了意识。你在最近的火堆旁醒来。')}
 composite(realm.scene,camera,worldTime,daylight,weather,!!inside)
 const target=new V(gx,floorAt(gx,gz)+2.32,gz)
 if(kind==='wen'||kind==='glass'){target.x=team[0].node.position.x;target.z=team[0].node.position.z;target.y=team[0].node.position.y+2.32}
 const dist=Math.hypot(p.x-target.x,p.z-target.z)
 nearby=dist<3.12&&Math.abs(p.y-target.y+2.32)<2.8&&!doing
 const rel=target.clone().sub(camera.position),behind=rel.dot(forward)<0
 target.project(camera)
 const wp=$('.waypoint')
 wp.style.left=(behind?(rel.dot(side)>0?94:6):clamp(50+50*target.x,6,94))+'%'
 wp.style.top=(behind?46:clamp(50-50*target.y,19,66))+'%'
 wp.querySelector('span').textContent=Math.ceil(dist)+' m'
 wp.style.opacity=nearby||doing?'0':'1'
 $('#use').style.display=nearby?'flex':'none'
 $('.subtitles').style.opacity=worldTime<subtitleUntil?'1':'0'
 $('.compass span').textContent='北西南东'[Math.round(aim/Math.PI*2+4000)%4]
 $('.compass b').style.left=50+clamp(rel.dot(side)/(dist||1),-1,1)*49+'%'
 $('.bars i').style.width=warmth+'%';$('.bars i:last-child').style.width=stamina+'%'
 $('.vitals small').textContent=(inside?'宫殿':cold?'严寒':daylight<0?'寒夜':c===1?'恒纪元':'乱纪元')+'　·　体温 '+Math.round(warmth)+'　耐力 '+Math.round(stamina)+(carried?'　负重':'')
 if(worldTime-saveTime>2){checkpoint();saveTime=worldTime}
}
window.addEventListener('keydown',e=>{
 if(mode!=='play'||modal.open||e.target.matches('input,select'))return
 key[e.code]=true
 if(e.repeat)return
 if(e.code==='KeyE'){e.preventDefault();use()}
 if(e.code==='KeyH'&&!doing)document.body.classList.toggle('clearview')
 if(e.code==='KeyM'||e.code==='Tab'){e.preventDefault();journal(false)}
 if(e.code==='Space'){e.preventDefault();jump()}
})
window.addEventListener('keyup',e=>key[e.code]=false)
window.addEventListener('blur',clearKeys)
window.addEventListener('pagehide',checkpoint)
let nextStep=0
function footfall(inside,wet){
 if(!audio||!prefs.sound)return
 const t=audio.currentTime,len=Math.floor(audio.sampleRate*.16)
 const sample=audio.createBuffer(1,len,audio.sampleRate),wave=sample.getChannelData(0)
 for(let i=0;i<len;i++)wave[i]=(Math.random()*2-1)*Math.exp(-i/len*6)
 const source=audio.createBufferSource(),filter=audio.createBiquadFilter(),gain=audio.createGain()
 source.buffer=sample;source.playbackRate.value=.9+Math.random()*.21
 filter.frequency.value=inside?430:980;gain.gain.value=.46
 if(wet){
 filter.type='bandpass';filter.frequency.setValueAtTime(2430,t)
 filter.frequency.exponentialRampToValueAtTime(640,t+.17)
 source.playbackRate.value=.53+Math.random()*.14;gain.gain.value=.36
 }
 source.connect(filter).connect(gain).connect(master);source.start(t)
}
function journal(back){
 if(!goal())return
 clearKeys()
 const [x,z,title,action,line,kind,inside]=goal()
 let entries=quest[c].slice(0,s).reverse().map(item=>'<p>'+item[4]+'</p>').join('')
 const tail=food?'':' disabled'
 const bag='<div class="provisions"><span>鱼干 × '+food+'</span><button class="action compact" data-do="eat"'+tail+'>食用</button></div>'
 const item=carried?'脱水的追随者　·　负重使移动速度降低 14%':'兽皮长袍　·　青铜短剑'
 dialog('行旅手记','<div class="goalname">◇　'+title+'</div><canvas id="map" width="840" height="480"></canvas><div class="small">蓝色箭头为当前位置，金色菱形为目标。'+(c===0?'靠近火堆可以取暖。':'')+'</div>'+bag+'<div class="small">'+item+'</div>'+(entries?'<details><summary>观测记录　'+s+'</summary>'+entries+'</details>':''),back?pause:null)
 const g=$('#map').getContext('2d')
 g.scale(2,2)
 const k=inside?5.2:1.76,point=(a,b)=>[210+a*k,(inside?132:83)+b*k]
 g.fillStyle='#0b0d10';g.fillRect(0,0,420,240);g.strokeStyle='#cec29d15'
 for(let i=-12;i<=12;i++){
 g.beginPath();g.moveTo(...point(i*10,-120));g.lineTo(...point(i*10,120));g.moveTo(...point(-120,i*10));g.lineTo(...point(120,i*10));g.stroke()}
 function label(a,b,text,col='#ccb792'){
 g.fillStyle=col;g.font='12px Microsoft YaHei';g.textAlign='center';g.fillText(text,...point(a,b))
 }
 if(inside){
 g.strokeStyle='#e8bc7355';g.strokeRect(...point(-11,-22),22*k,39*k);label(0,-18,'高台')
 }else{
 if(c<4){label(0,-38,c===1?'观星台':c===2?'教廷':'金字塔')
 if(c<2){g.fillStyle='#2f4756';g.beginPath();g.ellipse(...point(-20,-20),21,16,0,0,tau);g.fill();label(-44,-18,'湖泊')}
 }else label(-24,-26,c===4?'三体纪念碑':'观礼处')
 if(!c){label(-13,-32,'干仓');label(0,80,'荒原');label(30,-7,'巨摆阵')}
 }
 label(inside?33:98,inside?-18:-29,'↑ 北')
 for(let [a,b,r] of realm.objects){g.fillStyle='#9f8c6c66';g.fillRect(...point(a-r,b-r),2*r*k,2*r*k)}
 for(let fire of realm.lamps){if(fire.userData.brightness<.01||fire.userData.style==='spire')continue;g.fillStyle='#d89040';g.beginPath();g.arc(...point(fire.position.x,fire.position.z),2,0,tau);g.fill()}
 const p=hero.node.position,A=point(p.x,p.z),B=point(x,['wen','glass'].includes(kind)?team[0].node.position.z:z)
 g.strokeStyle='#f2ce7c';g.beginPath();g.setLineDash([3,3]);g.moveTo(...A);g.lineTo(...B);g.stroke()
 g.save();g.translate(...B);g.rotate(.785);g.setLineDash([]);g.strokeRect(-6,-6,12,12);g.restore()
 g.translate(...A);g.rotate(-aim);g.fillStyle='#9ce7ff';g.beginPath();g.moveTo(0,-8);g.lineTo(6,6);g.lineTo(0,3);g.lineTo(-6,6);g.fill()
}



