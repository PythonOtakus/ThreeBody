// Runtime audit for the PBR/IBL pass: texture cache, draw calls, frame pacing, low quality, interiors.
const path=require('path'),ROOT='file:///'+path.resolve(__dirname,'..').replace(/\\/g,'/')+'/'
const {chromium}=require('playwright')
;(async()=>{
 const b=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',args:['--use-angle=default']})
 try{
  const p=await b.newPage({viewport:{width:1280,height:720}}),issues=[]
  p.on('pageerror',e=>{issues.push(e.message);console.log('PAGEERR',e.message)})
  p.on('console',m=>{if(m.type()==='error'||m.type()==='warning'){const t=m.text().slice(0,200);if(/warn/i.test(m.type()))console.log('WARN',t);else issues.push(t)}})
  await p.context().setOffline(true)
  await p.goto(ROOT+'index.html')
  await p.waitForFunction(()=>typeof play==='function'&&typeof vault!=='undefined'&&typeof PBR!=='undefined')
  const info=await p.evaluate(()=>({pbr:Object.keys(PBR).map(k=>k+':'+Math.round((PBR[k].n.length+(PBR[k].o?PBR[k].o.length:0))*0.75/1024)+'KB'+(PBR[k].o?'':'/n')),vault:typeof vault!=='undefined'?vault.size:0}))
  console.log('PBR sets',info.pbr.join(' '))
  const run=async(id,label)=>{
   await p.evaluate(id=>{
    save.name='海人';const [ch,n]=id.split('.').map(Number),[x,z]=quest[ch][n];save.xyz=[x,z+1.85,0];play(ch,n,true);frameJob=null
    for(let i=0;i<24;i++)updateRPG(.08)
   },id)
   await p.waitForFunction(()=>[...vault.values()].every(t=>t.image?.complete))
   const r=await p.evaluate(async()=>{
    for(let i=0;i<6;i++)updateRPG(.05)
    const gl=renderer.getContext(),ri=renderer.info
    ri.autoReset=false;ri.reset();updateRPG(.016);ri.autoReset=true
    const env={tex:!!realm.scene.environment,mapping:realm.scene.environment?.mapping,pbrMaps:[...vault.keys()].filter(k=>k.startsWith('pbr-')).length}
    // sample material env intensities
    const mats=new Set();realm.scene.traverse(o=>{if(o.material&&o.material.isMeshStandardMaterial)mats.add(o.material)})
    let k=0,sum=0,withEnv=0;mats.forEach(m=>{k++;sum+=m.envMapIntensity;if(m.envMapIntensity>0)withEnv++})
    const calls=ri.render.calls,tris=ri.render.triangles,progs=ri.programs.length,tex=ri.memory.textures,geo=ri.memory.geometries
    // frame pacing over 90 rAF ticks
    const t0=performance.now();let n=0;await new Promise(res=>{const f=()=>{if(++n>=90)res();else requestAnimationFrame(f)};requestAnimationFrame(f)});const ms=(performance.now()-t0)/n
    return JSON.stringify({calls,tris,progs,tex,geo,env,stdMats:k,avgEnv:+(sum/k).toFixed(2),frameMs:+ms.toFixed(1)})
   })
   console.log(label,r)
  }
  await run('0.0','exterior 0.0')
  await run('2.2','interior 2.2')
  await run('5.0','formation 5.0')
  const q=await p.evaluate(async()=>{
   quality=0;realm.graphics();fitGame()
   for(let i=0;i<8;i++)updateRPG(.05)
   const ri=renderer.info
   ri.autoReset=false;ri.reset();updateRPG(.016);ri.autoReset=true
   const calls=ri.render.calls,tris=ri.render.triangles,err=renderer.getContext().getError()
   quality=1;realm.graphics();fitGame();for(let i=0;i<3;i++)updateRPG(.05)
   return JSON.stringify({lowCalls:calls,lowTris:tris,err,glErr:renderer.getContext().getError()})
  })
  console.log('quality toggle',q)
  console.log('issues',issues)
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exit(1)})
