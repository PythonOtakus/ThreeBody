'use strict'
// Negative slot is the traveller. Other slots reference the chapter's cast.
const exchanges={
 '0.0':[
 [0,'周文王','冷啊。'],[-1,'','是，真冷。'],[0,'周文王','这是战国时代，我是周文王。'],
 [-1,'','周文王不是战国时代的人吧？'],[1,'追随者','他一直活到现在呢，纣王也活着。我是周文王的追随者。'],
 [-1,'','您背的是什么？'],[0,'周文王','沙漏，八小时漏完一次，颠倒三次就是一天。'],[0,'周文王','不过我常常忘了颠倒，要靠追随者提醒。']],
 '0.4':[[0,'周文王','我将为纣王献上一份精确的万年历。'],[-1,'','可这一路上，没看到你有这种能力。'],[0,'周文王','对太阳运行规律的预测只能在朝歌做出，因为那里是阴阳的交汇点。'],[0,'周文王','只有在那里取的卦才是准确的。']],
 '0.7':[[0,'纣王','我们首先需要证实一下你前面的预测。'],[0,'纣王','姬昌啊，我将为你树起一座丰碑，比这座宫殿还要高大。'],[1,'周文王','我的大王，让您的王朝苏醒吧，繁荣吧！'],[0,'纣王','浸泡——']],
 '0.6':[[0,'纣王','姬昌坐下，一会儿就开宴。'],[1,'周文王','愚蠢的巫术。'],[0,'纣王','你对太阳悟出了什么？'],[1,'周文王','太阳不是大神，太阳是阳，黑夜是阴。'],[1,'周文王','世界是在阴阳平衡中运转的。'],[1,'周文王','四十一日乱，五日恒，二十三日乱，十八日恒，再有八日乱。'],[1,'周文王','大王，您所期待的长恒纪元就到来了。这个恒纪元将持续三年零九个月。']],
 '1.1':[[0,'墨子','你好，我是墨子。'],[-1,'','我是{name}，你好。'],[0,'墨子','啊，我知道你！在137号文明中，你追随过周文王。'],[-1,'','我是同他一起到过这里，但从不相信他的理论。'],[0,'墨子','你是对的。'],[0,'墨子','宇宙是一个空心球，悬浮在火海中。'],[-1,'','那么太阳呢？'],[0,'墨子','透过球壳上的孔洞，我们就看到了火海。']],
 '2.2':[[0,'教皇','你是不是也带了份万年历？'],[-1,'','我没有万年历，只带来了以观测数据为基础而建立的宇宙模型。'],[2,'伽利略','很好，哥白尼，很好。'],[0,'教皇','说说看吧。'],[-1,'','太阳的运行之所以没有规律，是因为我们的世界有三颗太阳。'],[0,'教皇','烧死他。'],[-1,'','总得让我把话说完吧！'],[-1,'','飞星就是远方的太阳。我们看到的是它的日核。']],
 '2.3':[[1,'亚里士多德','那么，为什么没人同时见过三颗太阳？'],[-1,'','三颗太阳同时出现在天空，会发生什么？'],[-1,'','那样的灾难，又有谁能活下来记载它呢？']],
 '3.0':[[0,'冯·诺伊曼','我们不会用数学家的，我们用普通人，普通劳动力。'],[0,'冯·诺伊曼','但需要的数量巨大，最少要三千万人！'],[-1,'','普通人？三千万？！'],[-1,'','您要找三千万个懂微积分的？'],[0,'冯·诺伊曼','能听懂最简单的口令就行。'],[0,'冯·诺伊曼','白旗表示零，黑旗表示一。三名士兵就能组成一个门。']],
 '4.0':[[0,'老人','尊敬的哥白尼，停一停您匆忙的脚步吧。'],[0,'老人','这样您欣赏一曲莫扎特，我也就有了午饭。'],[-1,'','如果我没认错——'],[0,'爱因斯坦','您没认错，我是爱因斯坦，一个对上帝充满信仰却被他抛弃的可怜人。'],[-1,'','刚才那个大月亮是怎么回事？我前几次来没有见过它。'],[0,'爱因斯坦','它已经凉下来了。'],[-1,'','谁？'],[0,'爱因斯坦','大月亮啊，我小时候它还热着，升到中天时能看到核心平原上的红光。'],[0,'爱因斯坦','里面没有人，参加这届联大的所有人都在大厦后面参加单摆启动仪式。']],
 '4.1':[[1,'秘书长','啊，哥白尼，跨越五个时代的人！'],[1,'秘书长','您是在那战国时代亲眼见过单摆的人！'],[-1,'','是的，我见过，可为什么现在又建起这东西？'],[1,'秘书长','这要从大撕裂说起。'],[-1,'','大撕裂？'],[1,'秘书长','毁灭上一轮文明的大灾难。当时，三颗飞星同时静止。'],[1,'秘书长','那轮巨月就是较小的一半，上面有191号文明留下的废墟。']],
 '5.0':[[0,'身旁的男人','啊，伟大的哥白尼，你怎么来得这样晚？整整过去了三轮文明！'],[-1,'','那是什么？'],[0,'身旁的男人','那是伟大的三体星际舰队，马上就要起航远征了。'],[-1,'','这么说，三体文明已经具备了星际远航的能力？'],[0,'身旁的男人','是的，那些宏伟的飞船都能达到十分之一光速。'],[-1,'','但对于星际航行来说，还是慢了些。'],[0,'身旁的男人','千里之行始于足下，关键是要找对目标。'],[-1,'','舰队的目的地是哪里呢？'],[0,'身旁的男人','四光年外的一颗带有行星的恒星，那是距三体世界最近的恒星。']]
}
let exchange=null
function clearExchange(){
 exchange=null
 document.body.classList.remove('speaking','crossing')
 document.querySelector('#lines')?.remove()
 for(const a of [hero,...team])if(a)a.cue=null
}
function beginExchange(lines){
 clearKeys()
 document.body.classList.remove("clearview")
 doing='exchange';waitUntil=Infinity
 const panel=document.createElement('section')
 panel.id='lines'
 panel.innerHTML='<div aria-live="polite"><strong></strong><span></span></div><button type="button">E　下一句</button>'
 ui.append(panel);panel.querySelector('button').onclick=nextLine
 document.body.classList.add('speaking')
 const primary=team[lines.find(l=>l[0]>=0)[0]]
 const axis=primary.node.position.clone().sub(hero.node.position);axis.y=0;axis.normalize()
 const across=new V(-axis.z,0,axis.x)
 if(across.dot(camera.position.clone().sub(hero.node.position))<0)across.negate()
 exchange={lines,panel,primary,across,axis,at:-1,start:worldTime,weight:0,focus:primary.node.position.clone()}
 nextLine()
}
function nextLine(){
 const e=exchange
 if(!e||e.end||modal.open)return
 if(++e.at===e.lines.length){e.end=worldTime;e.panel.style.opacity=0;return}
 const [i,name,raw]=e.lines[e.at],line=raw.replace('{name}',()=>save.name)
 e.speaker=i<0?hero:team[i]
 if(i>=0)e.partner=e.speaker
 e.line=line;e.since=worldTime;e.duration=1.12+.155*line.length
 const box=e.panel.querySelector('div')
 box.querySelector('strong').textContent=name||(c>1?'哥白尼':save.name)
 box.querySelector('span').textContent=line
 e.panel.querySelector('button').textContent=e.at===e.lines.length-1?'E　继续':'E　下一句'
 box.animate([{opacity:.05,transform:'translateY(5px)'},{opacity:1,transform:'none'}],{duration:240})
}
function directExchange(dt){
 const e=exchange
 if(!e)return
 const smooth=T.MathUtils.smoothstep
 if(!e.end&&worldTime-e.since>e.duration)nextLine()
 e.weight=smooth(worldTime-e.start,0,.82)*(1-smooth(worldTime-(e.end??worldTime),0,.72))
 if(e.end&&worldTime-e.end>=.72){
 clearExchange();doing=''
 const kind=goal()[5]
 if(kind==='model')trial(kind)
 else if(kind==='leave'){doing='cross';waitUntil=worldTime+.64;document.body.classList.add('crossing')}
 else if(kind==='camp')performInteraction()
 else pass()
 return true
 }
 const age=worldTime-e.since,u=age/e.duration
 const ch=e.line[Math.floor(clamp((age-.1)/(e.duration-.42))*e.line.length)]
 const voice=ch&&!/[？！。…，、——]/.test(ch)?1:0
 const other=e.partner||e.primary
 for(const a of [hero,...team]){
 if(a!==hero&&!e.lines.some(l=>team[l[0]]===a))continue
 const target=a===hero?other:hero,talking=e.speaker===a
 const delta=target.node.position.clone().sub(a.node.position)
 const yaw=Math.atan2(-delta.x,-delta.z)-a.node.rotation.y
 if(!a.perform)a.node.rotation.y+=Math.atan2(sin(yaw),cos(yaw))*(1-Math.exp(-dt*4.3))
 const cue=a.cue??={speech:0,arm:0,brow:0,nod:0}
 cue.touch=null;cue.stride=0;cue.grip=0
 cue.target=target.node
 cue.look=.55*sin(yaw)
 cue.warmth=talking&&/[好谢啊伟]/.test(e.line)?.63:0
 const power=talking?e.weight:0
 cue.bow=T.MathUtils.damp(cue.bow||0,power*(c===0&&s===7&&a===team[1]?sin(Math.PI*clamp(u)):0),7,dt)
 cue.speech=T.MathUtils.damp(cue.speech,power*voice,21,dt)
 cue.arm=T.MathUtils.damp(cue.arm,power*(.42+.31*sin(e.at*4.2))*smooth(u,0,.31)*(1-smooth(u,.55,.95)),8,dt)
 cue.brow=T.MathUtils.damp(cue.brow,power*(e.line.includes('？')?1:e.line.includes('！')?-1:.28),6,dt)
 cue.nod=T.MathUtils.damp(cue.nod,e.weight*(talking?.058*sin(age*5.7):.095*Math.exp(-(((u-.78)*10)**2))),9,dt)
 }
 welcome(dt)
 e.focus.lerp(e.speaker.node.position,1-Math.exp(-dt*3))
}
function dialogueCamera(eye,center){
 const e=exchange
 if(!e)return
 const p=hero.node.position,q=e.primary.node.position
 const mid=p.clone().lerp(q,.56),span=p.distanceTo(q)
 const at=mid.clone().lerp(e.focus,.24);at.y+=e.primary.perform?1.25:1.46
 const shot=mid.clone().addScaledVector(e.across,Math.max(1.65,span*.53)*(w<h?1.48:1)).addScaledVector(e.axis,-.88-.27*span)
 shot.y=Math.max(floorAt(shot.x,shot.z)+.54,mid.y+1.56)
 // Blend between a two-shot and closer shots, staying on the same side of the eyeline.
 const inside=!!goal()[6],a=e.speaker,b=a===hero?e.partner:hero
 const face=a.node.position.clone();face.y+=a.seated?1.18+(a.rise||0)*.39:a.perform?1.12:1.515
 const dir=b.node.position.clone().sub(a.node.position);dir.y=0;dir.normalize()
 const cross=new V(-dir.z,0,dir.x)
 if(cross.dot(e.across)<0)cross.negate()
 const distance=inside?1.68:1.19
 const close=face.clone().addScaledVector(dir,distance*.78).addScaledVector(cross,distance*.68)
 close.y+=.108
 if(inside&&a===team[0])close.set(.85,2.56,-15.16)
 if(inside&&a===team[1]&&c===0)close.set(-.42,1.64,-4.43)
 if(c===1&&a!==hero)close.set(-1.16,12.82,-31.43)
 if(a.seated){
 const rise=a.rise||0
 close.set(.726-.31*rise,2.214+.38*rise,-15.84+.64*rise)
 face.z-=.35*rise
 }
 else if(a.perform)close.set(-2.19,1.35,19.18)
 const push=inside||c===1?1:T.MathUtils.smoothstep(worldTime-e.start,1.14,2.65)*.89
 const focusMix=push*(1-(e.grip||0))
 shot.lerp(close,focusMix);at.lerp(face,focusMix)
 if(!e.eye){e.eye=shot.clone();e.atPoint=at.clone()}
 const follow=1-Math.exp(-6*Math.min(.08,Math.max(0,worldTime-(e.last??worldTime))))
 e.last=worldTime
 e.eye.lerp(shot,follow);e.atPoint.lerp(at,follow)
 eye.lerp(e.eye,e.weight);center.lerp(e.atPoint,e.weight)
 if(inside)eye.y+=sin(e.weight*Math.PI)*1.75
}

function royalAudience(king){
 const hide=new T.MeshStandardMaterial({color:0x8e6848,map:imageMap('shale'),side:T.DoubleSide,roughness:.93})
 hide.onBeforeCompile=sh=>{
 sh.fragmentShader=sh.fragmentShader.replace('#include <map_fragment>',`
 vec3 fibre=texture2D(map,vMapUv*vec2(2.,.6)).rgb;
 vec2 p=vMapUv*vec2(53.,13.);
 p+=vec2(sin(p.y*1.3+p.x*.76),cos(p.x*.85-p.y*1.6))*.29+.21*fibre.rg;
 vec2 cell=floor(p);
 vec2 delta=fract(p)-.5;
 float seed=sin(dot(cell,vec2(17.1,3.8)));
 float edge=length(delta+.11*vec2(seed,cos(seed*18.)))+.032*sin(42.*delta.x+seed);
 float spot=(1.-smoothstep(.21,.39,edge+seed*.108))*(.74+.26*sin(53.*seed));
 spot*=.64+.36*smoothstep(.13,.23,edge);
 vec3 hair=texture2D(map,vMapUv*vec2(1.8,.56)).rgb;
 diffuseColor.rgb*=mix(vec3(.94,.84,.71),vec3(.075,.058,.05),spot)*(.39+hair*2.7)*(.78+.22*sin(p.y*64.+p.x*2.+fibre.r*12.));
 `)
 }
 const cape=cut(king.chest,hide,[[.634,.131,.148],[.608,.262,.194],[.554,.336,.214],[.506,.364,.228],[.431,.359,.218],[.386,.35,.205]],pattern[0],.009,84,28)
 const a=cape.geometry.attributes.position
 for(let i=0;i<a.count;i++){
 const u=(i%85)/84,v=Math.floor(i/85)/28
 a.setY(i,a.getY(i)-.064*T.MathUtils.smoothstep(-a.getZ(i),.055,.142)*(1-v*.63)-v*v*(.048*sin(u*16.)+.018*cos(39*u)+.012*sin(348*u))+.031*cos(u*tau*2)*v)
 }
 fabricNormals(cape.geometry)
 for(const sign of [-1,1])ball(king.chest,gold,sign*.104,.512,-.211,.022,.022,.012)
 seatActor(king)
}
function seatActor(king){
 king.seated=true
 king.perform=t=>{
 const a=exchange?.speaker===king?king.cue?.arm||0:0
 if(s!==7)king.standAt=null
 if(s===7&&exchange?.at===3)king.standAt??=t
 const rise=king.rise=T.MathUtils.smoothstep(t-(king.standAt??t),0,1.02)
 const open=T.MathUtils.smoothstep(t-(king.standAt??t),.36,1.23)
 king.chest.rotation.x-=.19*sin(Math.PI*rise)
 king.hip.position.y=.544+.394*rise+.003*sin(t*1.9)
 king.hip.position.z=-.35*rise
 for(const {thigh,calf,boot,sign} of king.legs){
 thigh.rotation.set(1.49-1.37*rise,-.24*sign,0);calf.rotation.set(-1.52+1.26*rise,0,0);boot.rotation.x=.035+.11*rise
 }
 for(const {upper,fore,sign} of king.arms){
 upper.rotation.x=.16+(sign>0?a*.68:0)
 const sweep=sign<0?open:open*open
 upper.rotation.z+=sign*sweep*(.91+.063*sign)
 upper.rotation.x+=sweep*(.48+.19*sign)
 upper.rotation.y-=sign*sweep*.48
 fore.rotation.x=1.25-.36*sweep+(sign>0?a*.35:0)
 fore.rotation.z=sign*sweep*.27
 }
 }
}
function carvedSeat(city,stone,brass,church){
 const frame=group(city,0,.84,-17.19)
 const fabric=richCloth(church?0xa15e73:0x865839)
 block(frame,stone,0,.204,0,1.58,.41,.91)
 block(frame,fabric,0,.427,0,1.46,.066,.86)
 block(frame,stone,0,1.32,-.512,1.63,2.62,.28)
 block(frame,fabric,0,1.47,-.344,1.32,2.04,.094)
 for(const sign of [-1,1]){
 block(frame,brass,.735*sign,1.34,-.327,.123,2.73,.165)
 block(frame,stone,.69*sign,.607,.041,.192,.358,.825)
 block(frame,brass,.69*sign,.815,.041,.228,.068,.887)
 ball(frame,brass,.735*sign,2.74,-.32,.13,.157,.13)
 for(let i=0;i<9;i++)ball(frame,gold,.61*sign,.598+i*.225,-.274,.027,.027,.027)
 }
 for(let j=0;j<3;j++)block(frame,brass,0,2.59+j*.091,-.39,1.86-.26*j,.091,.31)
 if(church){block(frame,gold,0,2.16,-.265,.061,.57,.06);block(frame,gold,0,2.22,-.265,.33,.06,.06)}
 else for(let r of [.241,.29])piece(frame,new T.TorusGeometry(r,.014,6,42),brass,0,2.12,-.266,1,1,1)
}
