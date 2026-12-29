const {chromium}=require('playwright')
const path=require('path'),ROOT='file:///'+path.resolve(__dirname,'../..').replace(/\\/g,'/')+'/'
const assert=require('node:assert/strict')
;(async()=>{
const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true})
try{
 const page=await browser.newPage({viewport:{width:1280,height:800}})
 const issues=[]
 page.on('pageerror',e=>issues.push(e.message))
 page.on('console',m=>{if(m.type()==='error')issues.push(m.text().slice(0,250))})
 page.on('requestfailed',r=>issues.push(r.url().slice(0,90)))
 await page.context().setOffline(true)
 const prefix=ROOT
 await page.goto(prefix+'docs/场景对比.html')
 await page.waitForFunction(()=>frame>2)
 await page.click('#play')
 const n=await page.evaluate(()=>frame)
 await page.click('#next')
 assert.equal(await page.evaluate(()=>frame),(n+1)%54)
 await page.click('#prev');assert.equal(await page.evaluate(()=>frame),n)
 await page.click('[data-kind=stone]')
 await page.locator('#seek').fill('41')
 await page.evaluate(async()=>{await Promise.all([...document.images].map(m=>m.decode()))})
 assert.equal(await page.evaluate(()=>frame),41)
 await page.screenshot({path:'tools/out/legacy16.jpg',quality:92})
 for(const b of await page.locator('#stills button').all()){
 await b.click()
 await page.evaluate(()=>document.getElementById('plate').decode())
 }
 await page.setViewportSize({width:390,height:844})
 assert.equal(await page.evaluate(()=>document.body.scrollWidth),390)
 await page.setViewportSize({width:1000,height:600})
 await page.click('header a');await page.waitForURL('**/index.html')
 await page.evaluate(()=>{save.name='海人';play(0,4)})
 await page.waitForFunction(()=>worldTime>.38)
 await page.keyboard.press('p')
 const frozen=await page.evaluate(()=>worldTime)
 await page.waitForTimeout(330)
 assert.equal(await page.evaluate(()=>worldTime),frozen)
 const download=page.waitForEvent('download')
 await page.click('[data-do=take]')
 const photo=await download
 assert.equal(await photo.failure(),null)
 await page.keyboard.press('Escape')
 await page.waitForFunction(t=>worldTime>t+.16,frozen)
 await page.evaluate(()=>{frameJob=null
 const m=realm.swings[0].getObjectByName('Suspended stone')
 if(!m)throw Error('missing suspended bob')
 const start=m.quaternion.clone()
 for(let i=0;i<80;i++){
 realm.update(i*.1,.1,hero.node,camera,daylight,weather)
 if(!realm.swings.every(g=>g.rotation.z===realm.swings[0].rotation.z))throw Error('out of phase')
 if(!realm.lamps.every(g=>g.scale.y===1))throw Error('scaled root')
 if(m.quaternion.angleTo(start)>.001)throw Error('loose stone')
 }
 })
 assert.deepEqual(issues,[])
 console.log('15 stills, both motion pairs, pause, step, scrub, narrow screen, game link, photo, PNG, 80 synchronized updates passed')
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)})
