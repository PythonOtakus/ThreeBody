// Captures fixed gameplay/dialogue poses (outputs to docs/media/pbr) for material before/after comparison.
const path=require('path'),ROOT='file:///'+path.resolve(__dirname,'..').replace(/\\/g,'/')+'/'
// Usage: node tools/acting.cjs <tag> [chapter.step,...]
const {chromium}=require('playwright')
const tag=process.argv[2]||'before'
const ids=(process.argv[3]||'0.0,0.6,1.1,2.2,3.0,4.0,4.1,5.0').split(',')
;(async()=>{
 const b=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',args:['--use-angle=default']})
 try{
  const p=await b.newPage({viewport:{width:1120,height:630}}),issues=[]
  p.on('pageerror',e=>{issues.push(e.message);console.log('PAGEERR',e.message)})
  p.on('console',m=>{if(m.type()==='error'){issues.push(m.text().slice(0,300));console.log('CONSOLE',m.text().slice(0,300))}})
  await p.context().setOffline(true)
  await p.goto(ROOT+'index.html')
  await p.waitForFunction(()=>typeof play==='function'&&typeof vault!=='undefined')
  for(const id of ids){
   await p.evaluate(id=>{save.name='海人';const [ch,n]=id.split('.').map(Number),[x,z]=quest[ch][n];save.xyz=[x,z+1.85,0];play(ch,n,true);frameJob=null;updateRPG(.02);if(!nearby)throw Error('far '+id);use()},id)
   await p.waitForFunction(()=>[...vault.values()].every(t=>t.image?.complete))
   await p.evaluate(()=>{for(let i=0;i<17;i++)updateRPG(.106)})
   await p.waitForTimeout(320)
   await p.screenshot({path:`docs/media/pbr/pbr-${tag}-${id}.jpg`,quality:92})
   await p.keyboard.press('e')
   await p.evaluate(()=>{for(let i=0;i<13;i++)updateRPG(.094)})
   await p.waitForTimeout(120)
   if(['0.0','2.2','4.0'].includes(id))await p.screenshot({path:`docs/media/pbr/pbr-${tag}-reply-${id}.jpg`,quality:92})
   const r=await p.evaluate(()=>{
    const draw=renderer.render.bind(renderer);renderer.render=()=>{}
    for(let j=0;j<420&&exchange;j++)updateRPG(.14)
    renderer.render=draw;updateRPG(.016)
    return {err:renderer.getContext().getError(),wt:+worldTime.toFixed(2)}
   })
   console.log(id,r)
  }
  console.log('done',tag,'issues:',issues.length)
  if(issues.length)process.exitCode=2
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exit(1)})
