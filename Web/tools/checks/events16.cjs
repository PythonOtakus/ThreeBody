const {chromium}=require('playwright')
const path=require('path'),ROOT='file:///'+path.resolve(__dirname,'../..').replace(/\\/g,'/')+'/'
const assert=require('node:assert/strict')
;(async()=>{
const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true})
try{
 const page=await browser.newPage({viewport:{width:1104,height:621}})
 const issues=[]
 page.on('console',m=>{if(m.type()==='error'){issues.push(m.text());console.log(m.text().slice(0,240))}})
 page.on('pageerror',e=>issues.push(e.message))
 await page.context().setOffline(true)
 const release=process.argv.includes('--packed')
 await page.goto(ROOT+'index.html')
 await page.evaluate(()=>{save.name='海人';play(0,0);frameJob=null})
 for (const [c,s,x,z,yaw,k,items] of [
 [0,2,-1.31,21,.3,'camp',[]],[0,8,-10.18,-20,1.39,'soak',[1.57,2.79,4.4]],[2,5,0,-17,Math.PI,'triple',[1.47,3.31]],[1,4,0,-31,Math.PI,'burn',[1.66,3.27]],[3,3,0,-21,0,'compute',[1.9,3.66]],[4,2,7,-21,0,'swing',[.19,2.13,4.3,5.76]],[5,2,0,-14,0,'depart',[.31,2.6,4.3,6.42,7.39]]]){
 await page.evaluate(([c,s,x,z,yaw])=>{save.xyz=[x,z,yaw];play(c,s,true);frameJob=null},[c,s,x,z,yaw])
 await page.waitForFunction(()=>Array.from(vault.values()).every(t=>t.image?.complete))
 await page.waitForTimeout(290)
 const result=await page.evaluate(()=>{
 time=worldTime=3
 const g=realm.swings[0]
 updateRPG(.04)
 if(c===4){realm.monument.update(worldTime+.1,weather,3);updateRPG(.14);window.before=g.rotation.z}
 if(!nearby)throw Error('goal unreachable')
 const what=goal()[5]
 if(what!=='camp')use()
 window.startTime=worldTime
 if(c===4){
 updateRPG(.001);if(Math.abs(g.rotation.z-window.before)>.00001)throw Error('discontinuous release')
 }
 return [what,doing,realm.scene.getObjectByName('Expedition')?.geometry.attributes.position.count]
 })
 console.log(k,result)
 assert.equal(result[0],k)
 if(k==='depart')assert.equal(result[2],1000)
 await page.screenshot({path:'tools/out/live16-'+k+'.jpg',quality:92})
 for(const t of items){
 const result=await page.evaluate(t=>{
 const dt=window.startTime+t-worldTime
 time=t;updateRPG(dt)
 let invalid=0;realm.scene.traverse(o=>{if(o.geometry?.attributes.position.array.some(x=>!Number.isFinite(x))||o.matrixWorld.elements.some(x=>!Number.isFinite(x)))invalid++})
 return {invalid,doing,s,angle:realm.swings[0]?.rotation.z}
 },t)
 assert.equal(result.invalid,0)
 if(k==='swing'&&t>5.6)assert.equal(result.s,3)
 if(k==='swing')console.log(t,result.angle)
 await page.screenshot({path:'tools/out/live16-'+k+t+'.jpg',quality:95})
 }
 }
 assert.deepEqual(issues,[])
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)})
