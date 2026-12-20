const {chromium}=require('playwright')
const path=require('path'),ROOT='file:///'+path.resolve(__dirname,'../..').replace(/\\/g,'/')+'/'
const assert=require('node:assert/strict')
;(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true})
 try{
 const page=await browser.newPage({viewport:{width:930,height:550}})
 const issues=[]
 page.on('pageerror',e=>issues.push(e.message));page.on('console',m=>{if(m.type()==='error')issues.push(m.text().slice(0,320))})
 await page.context().setOffline(true)
 const root=ROOT
 await page.goto(root+'index.html')
 const old=await page.evaluate(()=>{save.name='观测员';save.done=5;play(0,10);frameJob=null
 hero.node.position.set(-13,0,-32);food=3;warmth=77;checkpoint();return localStorage.tbRPG})
 await page.goto(root+'index.html')
 await page.evaluate(v=>localStorage.tbRPG=v,old);await page.reload()
 await page.click('[data-do=start]')
 await page.waitForFunction(()=>worldTime>.13)
 const loaded=await page.evaluate(()=>{frameJob=null;return [c,s,food,hero.node.position.z,save.name,save.done]})
 assert.deepEqual(loaded,[0,10,3,-28.45,'观测员',5])
 console.log('1.5 save loaded, location adjusted, supplies and unlocks retained')
 for(let q of [0,1]){
 const result=await page.evaluate(q=>{
 settings();const option=document.querySelector('#quality');option.value=q;option.dispatchEvent(new Event('change'));modal.close()
 updateRPG(.04)
 return [realm.scene.children.find(o=>o.isDirectionalLight).shadow.mapSize.x,renderer.domElement.width]
 },q)
 assert.equal(result[0],q?2048:1024);console.log('quality',q,result)
 }
 const safe=await page.evaluate(()=>{
 for(let [ch,n,x,z] of [[1,1,-3,-33],[1,2,4,-34],[4,2,-11,10]]){
 save.xyz=[x,z,0];play(ch,n,true);frameJob=null;updateRPG(.03)
 const p=hero.node.position
 if(!valid(p.x,p.z,false,p)||!Number.isFinite(p.y))return false
 }
 return true
 })
 assert.ok(safe)
 await page.evaluate(()=>{save.xyz=[7,-21,0];play(4,2,true);frameJob=null;updateRPG(.02);use()
 const draw=renderer.render.bind(renderer);renderer.render=()=>{}
 let maxJump=0,prev=0
 for(let n=0;n<560;n++){
 time+=.025;updateRPG(.025)
 const current=realm.swings[0].rotation.z
 maxJump=Math.max(maxJump,Math.abs(prev-current));prev=current
 }
 renderer.render=draw
 if(maxJump>.01||s!==3||document.body.classList.contains('watching'))throw Error('winch jump '+maxJump+' step '+s)
 updateRPG(.04)
 })
 assert.deepEqual(issues,[])
 console.log('safe positions, immediate winch activation, return to controls passed')
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)})
