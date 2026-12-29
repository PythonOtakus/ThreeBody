'use strict'
const $=s=>document.querySelector(s),ui=$('#ui'),tools=$('#tools'),world=$('#world'),modal=$('#modal')
const paths={
 play:'<path d="M6 3 21 12 6 21Z"/>',
 book:'<path d="M2 4Q7 2 12 6Q17 2 22 4V20Q17 18 12 21Q7 18 2 20Z M12 6V21"/>',
 atom:'<ellipse cx="12" cy="12" rx="11" ry="4.4" transform="rotate(-36 12 12)"/><ellipse cx="12" cy="12" rx="11" ry="4.4" transform="rotate(51 12 12)"/><circle cx="12" cy="12" r="1.4" fill="currentColor"/>',
 gear:'<path d="m10 2-.6 2.2-2 .9-2.1-1L2.8 8l1.8 1.7v4.6L2.8 16l2.5 3.9 2.1-1 2 .9L10 22h4l.6-2.2 2-.9 2.1 1 2.5-3.9-1.8-1.7V9.7L21.2 8l-2.5-3.9-2.1 1-2-.9L14 2Z"/><circle cx="12" cy="12" r="3.5"/>',
 sound:'<path d="M3 9H7L12 5V19L7 15H3Z M15.5 8Q19.5 12 15.5 16 M18 5Q25 12 18 19"/>',
 mute:'<path d="M3 9H7L12 5V19L7 15H3Z M16 9L22 15 M16 15L22 9"/>',
 full:'<path d="M9 4H4V9 M15 4H20V9 M4 15V20H9 M15 20H20V15"/>',
 shrink:'<path d="M4 9H9V4 M20 9H15V4 M9 20V15H4 M20 15H15V20"/>',
 pause:'<path d="M8 5V19M16 5V19" stroke-width="3"/>',
 close:'<path d="M5 5L19 19M5 19L19 5"/>',
 left:'<path d="M15 4L7 12L15 20"/>',right:'<path d="M9 4L17 12L9 20"/>',
 back:'<path d="M10 4L2 12L10 20M3 12H22"/>',
 sun:'<circle cx="12" cy="12" r="5"/><path d="M12 1V4 M12 20V23 M1 12H4 M20 12H23 M4 4L6 6M18 18L20 20M4 20L6 18M18 6L20 4"/>',
 lock:'<rect x="5" y="10" width="14" height="11" rx="1"/><path d="M8 10V7a4 4 0 0 1 8 0V10"/>',
 reset:'<path d="M3 3V10H10M3 10A9 9 0 1 1 4 16"/>'
}
const icon=n=>'<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round">'+paths[n]+'</svg>'
const btn=(label,id,cl='',sym='')=>'<button class="action '+cl+'" data-do="'+id+'">'+(sym?icon(sym):'')+label+'</button>'
const ico=(id,sym,label,cl='round')=>'<button class="'+cl+'" data-do="'+id+'" title="'+label+'" aria-label="'+label+'">'+icon(sym)+'</button>'
const mark=$('#logo').innerHTML
let mode='',art='',gallery=0,c=0,s=0,selected=0,notice,frameJob=null,dialogBack=null
let prefs={sound:true,volume:42,quality:1},save={name:'',chapter:0,step:0,done:0}
try{Object.assign(prefs,JSON.parse(localStorage.tbOptions));}catch{}
try{Object.assign(save,JSON.parse(localStorage.tbRPG))}catch{}
const replayId=new URLSearchParams(location.search).get('replay')
function storeData(){if(replayId)return;try{localStorage.tbRPG=JSON.stringify(save);localStorage.tbOptions=JSON.stringify(prefs)}catch{toast('浏览器已限制本地存储，本次进度仅在当前页面有效。')}}
quality=prefs.quality;fit()
function toast(t){clearTimeout(notice);$('#toast').textContent=t;$('#toast').className='show';notice=setTimeout(()=>$('#toast').className='',2600)}
// Synthesized wind, low strings and resonant metal overtones.
let audio,master,wind
function volume(){if(master)master.gain.setTargetAtTime(prefs.sound&&!document.hidden?prefs.volume/100:0,audio.currentTime,.08)}
function enableAudio(){
 if(!prefs.sound)return
 if(audio){if(audio.state==='suspended')audio.resume();return}
 if(!window.AudioContext)return
 audio=new AudioContext();master=audio.createGain();master.connect(audio.destination);master.gain.value=0;volume()
 for(const f of [55,82.4,110.15,164.8,220]){
 const osc=audio.createOscillator(),gain=audio.createGain(),pulse=audio.createOscillator(),depth=audio.createGain()
 osc.frequency.value=f;gain.gain.value=.047;pulse.frequency.value=.034+Math.random()*.07;depth.gain.value=.038
 pulse.connect(depth).connect(gain.gain);osc.connect(gain).connect(master);osc.start();pulse.start()
 }
 const noise=audio.createBuffer(1,audio.sampleRate*5,audio.sampleRate),d=noise.getChannelData(0)
 for(let i=0;i<d.length;i++)d[i]=Math.random()*.38-.19
 const src=audio.createBufferSource();src.buffer=noise;src.loop=true;wind=audio.createBiquadFilter();wind.frequency.value=440
 src.connect(wind).connect(master);src.start()
}
function ring(freq=440){
 if(!audio||!prefs.sound)return
 for(const m of [1,1.5,2.01]){
 let osc=audio.createOscillator(),g=audio.createGain(),t=audio.currentTime
 osc.frequency.value=freq*m;g.gain.value=.0001;g.gain.exponentialRampToValueAtTime(.105/m,t+.015);g.gain.exponentialRampToValueAtTime(.0001,t+1.9)
 osc.connect(g).connect(master);osc.start();osc.stop(t+2)
 }}
document.addEventListener('visibilitychange',volume)
function toolbar(){
 tools.innerHTML=ico('sound',prefs.sound?'sound':'mute',prefs.sound?'关闭声音':'开启声音')+
 ico('full',document.fullscreenElement?'shrink':'full',document.fullscreenElement?'退出全屏':'全屏')+
 (mode==='home'?'':mode==='sim'||mode==='intro'||mode==='id'||mode==='chaoge'?ico('home','back','返回主菜单'):ico('pause','pause','暂停游戏'))
}
document.onfullscreenchange=toolbar
function background(name,filter=''){
 world.className=filter
 if(art===name)return
 art=name
 const el=document.createElement('div');el.className='plate';el.style.backgroundImage='url(assets/'+name+'.png)'
 const prev=world.lastElementChild
 world.append(el);if(prev)setTimeout(()=>prev.remove(),850)
}
function change(next,effect=''){
 mode=next;document.body.className=next==='home'?'':next==='sim'?'sim':'play'
 fx=effect;time=0;meter=0;frameJob=null;targets=[];ui.replaceChildren();$('#toast').className='';toolbar()
 if(modal.open)modal.close()
}
const scenes=[['cover','朝歌','乱纪元'],['palace','巨摆阵','乱纪元'],['lake','浸泡','恒纪元'],['chapel','教廷','黎明'],['hall','王宫','乱纪元'],['night','荒原','乱纪元'],['mo','观星台','恒纪元'],['army','秦一号','恒纪元'],['moon','三体纪念碑','黎明'],['fleet','远征','黎明']]
function home(){
 if(typeof cg!=='undefined'&&cg&&typeof cgStop==='function')cgStop()
 change('home','menu');selected=0
 ui.innerHTML='<section class="home">'+mark+'<nav class="menu" aria-label="主菜单">'+
 [[save.name&&save.done<6?'继续游戏':'开始游戏','start','play'],['文明档案','archive','book'],['三体模拟','sim','atom'],['游戏设置','settings','gear']].map(([label,id,sym],i)=>'<button data-do="'+id+'" class="'+(!i?'selected':'')+'">'+icon(sym)+label+'<i></i></button>').join('')+'</nav>'
 +'<button class="cg-entry" data-do="chaoge" type="button">朝歌之路 · 箱庭试验场</button>'
 +'</section><footer><div class="ver">V 2.1.0</div><div class="gallery"><div class="inline"><span class="pin">'+icon('sun')+'</span><span id="era"></span></div><i class="rule"></i><span id="place"></span><div class="arrows">'+ico('prev','left','上一幅场景','arrow')+ico('next','right','下一幅场景','arrow')+'</div></div></footer>'
 Array.from(document.querySelectorAll('.menu button')).forEach((b,i)=>b.onpointerenter=b.onfocus=()=>selectMenu(i))
 showArt(0)
}
function selectMenu(i){
 selected=(i+4)%4;document.querySelectorAll('.menu button').forEach((b,j)=>b.classList.toggle('selected',j===selected))
}
function showArt(n){
 gallery=(gallery+n+scenes.length)%scenes.length;const [name,place,era]=scenes[gallery]
 background(name);$('#era').textContent=era;$('#place').textContent=place
}
function dialog(title,content,back=null){
 dialogBack=back
 modal.innerHTML=ico('close','close','关闭','close')+'<h2>'+title+'</h2>'+content
 if(!modal.open)modal.showModal()
}
function closeDialog(){if(dialogBack)dialogBack();else modal.close()}
modal.oncancel=e=>{e.preventDefault();closeDialog()}
modal.onclick=e=>{if(e.target===modal){const r=modal.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)closeDialog()}}
function settings(){
 dialog('游戏设置','<div class="row">环境音与音效'+btn(prefs.sound?'已开启':'已关闭','sound','compact')+'</div><label class="row">音量<input id="vol" type="range" value="'+prefs.volume+'"><output>'+prefs.volume+'%</output></label><label class="row">画面精度<select id="quality"><option value="1">高精度</option><option value="0">节能</option></select></label><p class="small">WASD 移动，Shift 奔跑，空格跳跃，拖动鼠标调整视角，滚轮缩放，E 互动，H 隐藏或显示界面，P 定格拍照，Esc 暂停，F 全屏。进度自动保存在当前浏览器。</p>',mode==='home'?null:pause)
 $('#vol').oninput=e=>{prefs.volume=+e.target.value;$('output').value=prefs.volume+'%';volume();storeData()}
 $('#quality').value=quality;$('#quality').onchange=e=>{prefs.quality=quality=+e.target.value;fit();fitGame();storeData()}
}
function archive(){
 dialog('文明档案',chapters.map((a,i)=>'<button class="archive" '+(i>save.done?'disabled':'')+' data-do="chapter'+i+'"><span>'+(i===5?'终章':'No. '+a.civil)+'</span><b>'+a.title+'</b>'+icon(i>save.done?'lock':'right')+'</button>').join('')+'<p class="small">完成每次登录，解锁下一段文明。重访已解锁的章节会更新续玩位置。</p>')
}
function pause(){ clearKeys();checkpoint()
 dialog('游戏暂停','<div class="stack">'+btn('继续游戏','close','hot')+(mode==='play'?btn('地图与行囊','bag'):'')+btn('本章重玩','restart')+btn('游戏设置','settings')+btn('返回主菜单','home')+'</div>')
}
function intro(){
 change('intro','intro');background('waste')
 ui.innerHTML='<div class="scene">'+btn('跳过序幕','register','compact')+'</div>'
 frameJob=()=>{if(time>4.1)register()}
}
function register(){
 change('id','');background('waste','dim')
 ui.innerHTML='<form class="intro">'+mark+'<label class="kicker" for="player">注册游戏身份</label><input type="text" id="player" maxlength="12" value="海人" autocomplete="off" required><div class="actions">'+btn('进入三体','login','hot')+'</div></form>'
 $('form').onsubmit=e=>{e.preventDefault();login()}
}
function login(){
 const name=$('#player').value.trim();if(!name)return toast('请填写你的游戏身份')
 save.name=name;play(0,0)
}
function heading(a,b){
 return '<div class="heading"><img src="assets/orbit.svg" alt=""><div><strong>'+a+'</strong><small>'+b+'</small></div></div>'
}
function sandbox(){
 change('sim','sim');orbit=new Orbit();background('waste','dim')
 ui.innerHTML=heading('三体模拟','等质量恒星 · 无量纲模型')+'<section class="simbar"><div class="small">拖动旋转视角　·　滚轮缩放　·　改变初速度将重新演算</div><div class="inline"><select id="pattern" aria-label="初始轨道"><option>八字轨道</option><option>等边三角形</option><option>混沌轨道</option></select><label class="inline">初速度扰动<input type="range" id="offset" value="0" min="-15" max="15"><output>0.00</output></label><select id="speed" aria-label="模拟速度"><option value=".25">0.25 ×</option><option value="1" selected>1 ×</option><option value="3">3 ×</option></select></div><div class="actions">'+btn('暂停','freeze','compact','pause')+btn('重置','reset','compact','reset')+'</div></section>'
 $('#speed').onchange=e=>orbit.speed=+e.target.value
 $('#pattern').onchange=$('#offset').oninput=resetOrbit
}
function resetOrbit(){
 orbit=new Orbit($('#pattern').selectedIndex,$('#offset').value/100);orbit.speed=+$('#speed').value
 $('output').value=orbit.offset.toFixed(2);$('[data-do=freeze]').innerHTML=icon('pause')+'暂停'
}
const actions={
 home,start:()=>save.name&&save.done<6?play(save.chapter,save.step,true):intro(),settings,archive,sim:sandbox,pause,register,login,
 prev:()=>showArt(-1),next:()=>showArt(1),close:closeDialog,restart:()=>play(c,0),
 sound:()=>{prefs.sound=!prefs.sound;enableAudio();volume();toolbar();storeData();if(modal.open)settings()},
 full:async()=>{try{document.fullscreenElement?await document.exitFullscreen():await document.documentElement.requestFullscreen()}catch{toast('此窗口不支持全屏，请在独立浏览器中打开。')}},
 freeze:()=>{orbit.paused=!orbit.paused;$('[data-do=freeze]').innerHTML=orbit.paused?icon('play')+'继续':icon('pause')+'暂停'},
 reset:resetOrbit
}
document.addEventListener('click',e=>{
 const b=e.target.closest('button');if(!b||b.disabled)return
 const id=b.dataset.do;if(!id)return
 e.preventDefault()
 if(id!=='sound')enableAudio()
 ring(id==='start'?146.8:330)
 if(id.startsWith('chapter')){save.name||='海人';play(+id.slice(7),0)}
 else if(actions[id])actions[id]()
 else interact(id,b)
})
document.addEventListener('keydown',e=>{
 if(modal.open||e.repeat)return
 const k=e.key
 if(k==='Escape'){e.preventDefault();if(mode==='play'||mode==='end')pause();else if(mode!=='home')home();return}
 if(e.target.matches('input,select')||mode==='play'&&k.toLowerCase()!=='f')return
 if(k.toLowerCase()==='f')return tools.querySelector('[data-do=full]').click()
 if(mode==='home'&&['ArrowUp','ArrowDown','ArrowRight','ArrowLeft','Enter'].includes(k)){
 if(k==='Enter'&&e.target.closest('button:not(.menu button)'))return
 e.preventDefault()
 if(k==='Enter')$('.menu .selected').click()
 else if(k==='ArrowUp'||k==='ArrowDown'){selectMenu(selected+(k==='ArrowUp'?-1:1));$('.menu .selected').focus()}
 else showArt(k==='ArrowLeft'?-1:1)
 }else if(mode==='sim'&&k===' '){e.preventDefault();actions.freeze()}
})
let last=0,nextFrame=0
function loop(now){
 requestAnimationFrame(loop)
 if(document.hidden||modal.open){last=now;nextFrame=0;return}
 // Retain the fractional interval across display refreshes (e.g. 144 Hz).
 // Drop missed frames on a stall instead of queuing simulation catch-up.
 const period=1000/(quality?60:30)
 if(now+.65<nextFrame)return
 nextFrame=(now-nextFrame>period?now:nextFrame)+period
 const dt=Math.min(.06,(now-last)/1000);last=now
 render(dt);if(frameJob)frameJob(dt)
}
home();requestAnimationFrame(loop)




