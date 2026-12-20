// Captures photo-mode face close-ups (hero style 0 and Zhou Wenwang style 1) for face sculpt comparison.
// Usage: node tools/pbr-face.cjs <tag>   -> docs/media/pbr/pbr-<tag>-face-hero.jpg / -face-wen.jpg
const path=require('path'),ROOT='file:///'+path.resolve(__dirname,'..').replace(/\\/g,'/')+'/'
const {chromium}=require('playwright')
const tag=process.argv[2]||'face'
;(async()=>{
 const b=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',args:['--use-angle=default']})
 try{
  const p=await b.newPage({viewport:{width:1100,height:900}}),issues=[]
  p.on('pageerror',e=>{issues.push(e.message);console.log('PAGEERR',e.message)})
  p.on('console',m=>{if(m.type()==='error'){issues.push(m.text().slice(0,240));console.log('CONSOLE',m.text().slice(0,240))}})
  await p.context().setOffline(true)
  await p.goto(ROOT+'index.html')
  await p.waitForFunction(()=>typeof play==='function'&&typeof vault!=='undefined')
  await p.evaluate(()=>{save.name='海人';save.xyz=[-1,19.85,0];play(3,0,true);frameJob=null
   const draw=renderer.render.bind(renderer);renderer.render=()=>{}
   for(let i=0;i<70;i++)updateRPG(.05)
   renderer.render=draw;for(let i=0;i<4;i++)updateRPG(.03)
   photoMode();frameCharacter(0);document.body.classList.add('photoClean');photoFrame()
  })
  await p.waitForFunction(()=>[...vault.values()].every(t=>t.image?.complete))
  await p.evaluate(()=>photoFrame())
  await p.waitForTimeout(220)
  await p.screenshot({path:`docs/media/pbr/pbr-${tag}-face-hero.jpg`,quality:93})
  await p.evaluate(()=>{leavePhoto();save.xyz=[0,54.9,0];play(0,0,true);frameJob=null
   const draw=renderer.render.bind(renderer);renderer.render=()=>{}
   for(let i=0;i<60;i++)updateRPG(.05)
   renderer.render=draw;for(let i=0;i<4;i++)updateRPG(.03)
   glassCam=.6;photoMode();frameCharacter(0);document.body.classList.add('photoClean');photoFrame()
  })
  await p.evaluate(()=>photoFrame())
  await p.waitForTimeout(220)
  await p.screenshot({path:`docs/media/pbr/pbr-${tag}-face-wen.jpg`,quality:93})
  console.log('face shots',tag,'issues',issues.length)
  if(issues.length)process.exitCode=2
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exit(1)})
