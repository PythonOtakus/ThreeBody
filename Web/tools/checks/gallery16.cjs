const {chromium}=require('playwright'),assert=require('node:assert/strict')
const path=require('path'),ROOT='file:///'+path.resolve(__dirname,'../..').replace(/\\/g,'/')+'/'
;(async()=>{
const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true})
try{
 const p=await browser.newPage({viewport:{width:1260,height:900}})
 const issues=[]
 p.on('pageerror',e=>issues.push(e.message))
 p.on('requestfailed',r=>issues.push(r.url().slice(0,180)))
 p.on('console',m=>{if(m.type()==='error')issues.push(m.text().slice(0,400))})
 await p.context().setOffline(true)
 await p.goto(ROOT+'docs/光影对比.html')
 await p.locator('input').fill('51')
 await p.click('summary')
 await p.screenshot({path:'tools/out/gallery16.jpg',quality:94,fullPage:true})
 for(let i=0;i<10;i++){
 await p.locator('nav button').nth(i).click()
 await p.evaluate(async()=>{await Promise.all([...document.images].map(i=>i.decode()))})
 assert.ok((await p.locator('#stats').textContent()).includes('三角形'))
 }
 await p.setViewportSize({width:390,height:844})
 await p.click('#next')
 assert.equal(await p.locator('h2').textContent(),'联合国广场')
 assert.equal(await p.evaluate(()=>document.body.scrollWidth),390)
 await p.click('#prev')
 await p.setViewportSize({width:1024,height:576})
 await p.click('a[href="../index.html"]')
 await p.waitForURL('**/index.html')
 await p.evaluate(()=>{save.name='海人';save.xyz=[0,-17,0];play(4,3,true);frameJob=null})
 await p.waitForFunction(()=>Array.from(vault.values()).every(t=>t.image?.complete))
 const status=await p.evaluate(()=>{
 const calls=[],draw=renderer.render.bind(renderer)
 renderer.render=(scene,cam)=>{
 const target=renderer.getRenderTarget()
 if(target?.isWebGLCubeRenderTarget)calls.push(renderer.getActiveCubeFace())
 return draw(scene,cam)
 }
 for(let i=0;i<14;i++){time+=.11;updateRPG(.11)}
 const full=calls.splice(0)
 quality=0;realm.graphics()
 for(let i=0;i<5;i++)updateRPG(.11)
 renderer.render=draw
 const low=calls.length
 quality=1
 save.xyz=[0,70,0];play(0,0,true);frameJob=null;updateRPG(.01);updateRPG(.01)
 const far=team[0].distant
 hero.node.position.z=54;updateRPG(.02)
 const near=!team[0].distant&&team[0].hip.visible
 save.xyz=[-14,-20,0];play(0,8,true);frameJob=null
 key={KeyW:true};nextStep=0;updateRPG(.05);updateRPG(.07)
 const splashed=realm.tracks.splashes.some(v=>v.w>0)
 return {full,low,far,near,splashed,invalid:renderer.getContext().getError()}
 })
 console.log(status,issues)
 assert.equal(status.invalid,0);assert.equal(status.low,0);assert.equal(new Set(status.full).size,6)
 assert.ok(status.near&&status.far&&status.splashed)
 assert.deepEqual(issues,[])
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)})
