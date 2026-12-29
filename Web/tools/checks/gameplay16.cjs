const {chromium}=require('playwright'),fs=require('fs'),assert=require('node:assert/strict')
const path=require('path'),ROOT='file:///'+path.resolve(__dirname,'../..').replace(/\\/g,'/')+'/'
;(async()=>{
const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true})
try{
const p=await browser.newPage({viewport:{width:1280,height:720}})
const errors=[]
p.on('pageerror',e=>errors.push(e.message));p.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,600))})
await p.context().setOffline(true)
await p.goto(ROOT+'index.html')
const result={}
for(const [name,c,s,x,z] of [['approach',0,0,.2,75],['formation',3,3,0,10],['plaza',4,1,1,8],['swing',4,3,2,-6]]){
 await p.evaluate(([c,s,x,z])=>{save.name='海人';save.xyz=[x,z,0];play(c,s,true);frameJob=null;updateRPG(.01)},[c,s,x,z])
 await p.waitForFunction(()=>[...vault.values(),...Object.values(_headTextures)].every(t=>t.image?.complete))
 const stats=await p.evaluate(async()=>{
 const frame=()=>new Promise(r=>requestAnimationFrame(r))
 for(let j=0;j<10;j++){await frame();time+=.016;updateRPG(.016)}
 const head=hero.node.position.z;key={KeyW:true,ShiftLeft:true}
 let t0=performance.now(),now=t0,elapsed=[];const prevJob=frameJob;frameJob=dt=>{const stamp=performance.now();elapsed.push(stamp-now);now=stamp;updateRPG(dt)}
 while(now-t0<3600){
 await frame()
 }
 frameJob=prevJob;key={}
 elapsed.sort((a,b)=>a-b)
 return {maxMs:Math.round(elapsed.at(-1)),fps:+(elapsed.length*1000/(now-t0)).toFixed(1),p95ms:+elapsed[Math.floor(.95*elapsed.length)].toFixed(1),moved:head-hero.node.position.z,w:renderer.domElement.width,h:renderer.domElement.height,quality,gl:renderer.getContext().getError()}
 })
 console.log(name,stats);result[name]=stats;assert.ok(stats.moved>5&&stats.gl===0)
 if(false){
 await p.evaluate(()=>{for(let i=0;i<18;i++)updateRPG(.05);photoMode();frameCharacter(0);document.body.classList.add('photoClean');photoFrame()})
 await p.screenshot({path:'tools/out/portrait15.jpg',quality:95})
 await p.evaluate(()=>leavePhoto())
 }
}
fs.writeFileSync('tools/out/gameplay16.json',JSON.stringify(result,null,2))
assert.deepEqual(errors,[])
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)})
