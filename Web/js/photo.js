'use strict'
let shotMode=null
function photoMode(){
 if(shotMode)return leavePhoto()
 if(mode!=='play'||doing||modal.open||!hero)return
 clearKeys()
 const center=hero.node.position.clone()
 center.y+=1.14
 const initial=glassCam>.5?team[0].node.position.clone().add(new V(.31,1.32,.2)):center
 const delta=camera.position.clone().sub(initial)
 const length=delta.length()
 shotMode={target:initial,yaw:Math.atan2(delta.x,delta.z),tilt:Math.asin(delta.y/length),length,
 height:0,fov:camera.fov,ev:0,focus:0,blur:4,clean:document.body.classList.contains('clearview')}
 document.body.classList.remove('clearview')
 document.body.classList.add('photograph')
 const panel=document.createElement('section');panel.id='photo'
 panel.innerHTML='<header>定 格　<small> P　返回</small></header><p>拖动环视　滚轮推拉　H 隐藏面板</p><div class="lenses"><button data-lens="0">面部</button><button data-lens="1">全身</button><button data-lens="2">背影</button></div>'+
 [['fov','视角',18,78,1],['height','机位高度',-.9,3,.01],['focus','对焦距离',0,32,.1],['blur','景深强度',0,22,.5],['ev','曝光补偿',-2,2,.05]].map(([id,label,min,max,step])=>
 '<label>'+label+'<output></output><input data-setting="'+id+'" type="range" min="'+min+'" max="'+max+'" step="'+step+'" value="'+shotMode[id]+'"></label>').join('')+
 '<footer><button data-do="take">保存照片</button><button data-do="photo">返回游戏</button></footer>'
 ui.appendChild(panel)
 for(const button of panel.querySelectorAll("[data-lens]"))button.onclick=()=>frameCharacter(+button.dataset.lens)
 panel.querySelectorAll('input').forEach(input=>{
 input.oninput=()=>{
 const id=input.dataset.setting,val=+input.value
 shotMode[id]=val
 input.previousElementSibling.value=id==='focus'&&!val?'自动':val+(id==='height'||id==='focus'?' m':id==='fov'?'°':'')
 }
 input.oninput()
 })
}
function frameCharacter(id){
 if(!shotMode)return
 const subject=glassCam>.5?team[0]:hero
 const body=subject.node
 const [yaw,height,dist,fov,blur]=[[2.64,.411,1.65,26,7],[3.09,-.17,4.25,30,4],[-.27,.075,2.94,36,3]][id]
 const center=body.position.clone();center.y+=1.14
 const narrow=camera.aspect<1
 Object.assign(shotMode,{target:center,yaw:yaw+body.rotation.y,height,length:dist*(narrow?1.23:1),fov:fov+(narrow?7:0),blur,tilt:.054,focus:0})
 for(const el of document.querySelectorAll('#photo input')){
 el.value=shotMode[el.dataset.setting];el.oninput()
 }
}
function leavePhoto(){
 if(!shotMode)return
 document.body.classList.toggle('clearview',shotMode.clean);document.body.classList.remove('photograph','photoClean')
 shotMode=null;$('#photo')?.remove();camera.userData={};fitGame();clearKeys()
}
function photoFrame(){
 const cfg=shotMode,at=cfg.target.clone()
 at.y+=cfg.height
 const r=cfg.length*cos(cfg.tilt)
 camera.position.set(at.x+sin(cfg.yaw)*r,at.y+cfg.length*sin(cfg.tilt),at.z+cos(cfg.yaw)*r)
 const eye=camera.position
 if(goal()[6]){eye.x=clamp(eye.x,-9.98,9.98);eye.z=clamp(eye.z,-21,17)}
 else if(c<4)eye.z=Math.max(-35.15,eye.z)
 eye.y=Math.max(eye.y,floorAt(eye.x,eye.z)+.18)
 camera.fov=cfg.fov;camera.updateProjectionMatrix();camera.lookAt(at);camera.updateMatrixWorld()
 camera.userData={focus:cfg.focus||Math.max(.4,eye.distanceTo(at)-.12),aperture:cfg.blur,exposure:2**cfg.ev}
 realm.formation?.(worldTime,hero.node.position,camera)
 realm.dome.position.copy(eye)
 composite(realm.scene,camera,worldTime,daylight,weather,!!goal()[6])
}
function takePhoto(){
 if(!shotMode)return
 photoFrame()
 renderer.domElement.toBlob(blob=>{
 if(!blob)return toast('图片保存失败')
 const url=URL.createObjectURL(blob),a=document.createElement('a')
 a.href=url;a.download='三体-'+(chapters[c].civil||'远征')+'-'+Date.now()+'.png'
 a.click();setTimeout(()=>URL.revokeObjectURL(url),30000)
 })
}
addEventListener('keydown',e=>{
 if(mode!=='play'||modal.open||doing||e.repeat)return
 if(e.code==='KeyP'||(shotMode&&e.code==='Escape')){
 e.preventDefault();e.stopImmediatePropagation();photoMode()
 }else if(shotMode){
 if(e.code==='KeyH')document.body.classList.toggle('photoClean')
 if(e.code!=='KeyF')e.stopImmediatePropagation()
 }
},true)
window.addEventListener('pointerdown',e=>{
 if(shotMode&&document.body.classList.contains('photoClean')&&e.pointerType==='touch')document.body.classList.remove('photoClean')
})
