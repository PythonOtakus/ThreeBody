const {chromium}=require('playwright'),assert=require('node:assert/strict')
const path=require('path'),ROOT='file:///'+path.resolve(__dirname,'../..').replace(/\\/g,'/')+'/'
;(async()=>{const b=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'})
try{
const p=await b.newPage({viewport:{width:1120,height:630}}),issues=[]
p.on('pageerror',e=>{issues.push(e.message);console.log(e.message)})
p.on('console',m=>{if(m.type()==='error')issues.push(m.text().slice(0,300))})
await p.context().setOffline(true)
await p.goto(ROOT+'index.html')
for(const id of await p.evaluate(()=>Object.keys(exchanges))){
 await p.evaluate(id=>{save.name='海人';const [ch,n]=id.split('.').map(Number),[x,z]=quest[ch][n];save.xyz=[x,z+1.85,0];play(ch,n,true);frameJob=null;updateRPG(.02);if(!nearby)throw Error('far '+id);use()},id)
 await p.waitForFunction(()=>[...vault.values(),...Object.values(_headTextures)].every(t=>t.image?.complete))
 await p.evaluate(id=>{for(let i=0;i<(id==='4.1'?17:9);i++)updateRPG(.106)},id)
 await p.waitForTimeout(275)
 await p.screenshot({path:'docs/media/scene21-'+id+'.jpg',quality:92})
 await p.keyboard.press("e")
 if(['0.0','0.6','2.2','4.0'].includes(id)){
 await p.evaluate(()=>{for(let i=0;i<13;i++)updateRPG(.094)})
 await p.screenshot({path:'tools/out/reply21-'+id+'.jpg',quality:92})
 }
 const r=await p.evaluate(()=>{
 if(exchange.at!==1)throw Error('advance')
 const draw=renderer.render.bind(renderer);renderer.render=()=>{}
 const n=exchange.lines.length
 for(let j=0;j<420&&exchange;j++)updateRPG(.14)
 renderer.render=draw;updateRPG(.016)
 return [n,s,doing,!!exchange,renderer.getContext().getError()]
 })
 console.log(id,r);assert.ok(!r[3]&&!r[4])
}
assert.deepEqual(issues,[])
}finally{await b.close()}})().catch(e=>{console.error(e);process.exit(1)})
