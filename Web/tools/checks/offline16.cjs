const {chromium}=require('playwright');
const path=require('path'),ROOT='file:///'+path.resolve(process.env.GAME_ROOT||path.join(__dirname,'../..')).replace(/\\/g,'/')+'/'
;(async()=>{
let browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
try{
let page=await browser.newPage({viewport:{width:1440,height:900}})
page.on('pageerror',e=>console.error(e))
page.on('console',m=>{if(m.type()==='error')console.error(m.text())})
const issues=[]
page.on('pageerror',e=>issues.push(e.message))
page.on('console',m=>{if(m.type()==='error')issues.push(m.text())})
page.on('requestfailed',r=>issues.push(r.url().slice(0,90)))
await page.context().setOffline(true)
await page.goto(ROOT+'index.html')
let shot=async id=>{await page.waitForTimeout(960);await page.screenshot({path:'tools/out/'+id+'.jpg',quality:86})}

const assert=require('node:assert/strict')
await page.locator('[data-do=start]').click()
await page.locator('[data-do=register]').click()
await page.locator('[data-do=login]').click()
await page.waitForFunction(()=>worldTime>.25 && Array.from(vault.values()).every(t=>t.image?.complete))
await page.keyboard.down('w')
await page.keyboard.down('Shift')
await page.waitForFunction(()=>nearby)
await page.keyboard.up('w')
await page.keyboard.up('Shift')
await page.keyboard.press('e')
await page.waitForSelector('#lines'); for(let i=0;i<8;i++)await page.keyboard.press('e');await page.waitForFunction(()=>s===1)
await page.keyboard.press('Escape')
await page.locator('dialog [data-do=settings]').click()
await page.selectOption('#quality','0')
await page.keyboard.press('Escape')
await page.keyboard.press('Escape')
await page.setViewportSize({width:390,height:844})
await shot('mobile16')
await page.reload()
await page.locator('[data-do=start]').click()
await page.waitForFunction(()=>worldTime>.5)
assert.equal(await page.evaluate(()=>s),1)
assert.equal(await page.evaluate(()=>quality),0)
assert.deepEqual(issues,[])
console.log('offline archive launch, movement, NPC interaction, low quality, mobile viewport, loading saved quest passed')
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)})



