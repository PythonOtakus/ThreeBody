// Close-up character shot (King Zhou replay) for material before/after comparison.
const path=require('path'),ROOT='file:///'+path.resolve(__dirname,'..').replace(/\\/g,'/')+'/'
const {chromium}=require('playwright')
const tag=process.argv[2]||'v1'
;(async()=>{
 const b=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',args:['--use-angle=default']})
 try{
  const p=await b.newPage({viewport:{width:1280,height:800}}),issues=[]
  p.on('pageerror',e=>{issues.push(e.message);console.log('PAGEERR',e.message)})
  p.on('console',m=>{if(m.type()==='error'){issues.push(m.text().slice(0,300));console.log('CONSOLE',m.text().slice(0,300))}})
  await p.context().setOffline(true)
  await p.goto(ROOT+'docs/演出回放.html')
  await p.evaluate(()=>Promise.all([...document.images].map(i=>i.decode())))
  await p.locator('section a').nth(3).click()
  await p.waitForSelector('#lines')
  await p.locator('#lines button').click()
  await p.waitForFunction(()=>exchange?.at===3&&team[0].rise>.94,{timeout:30000})
  await p.waitForTimeout(420)
  await p.screenshot({path:`docs/media/pbr/pbr-${tag}-king.jpg`,quality:92})
  console.log('king shot',tag,'issues',issues.length)
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exit(1)})
