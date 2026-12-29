const {chromium}=require('playwright');
const path=require('path'),ROOT='file:///'+path.resolve(__dirname,'../..').replace(/\\/g,'/')+'/'
;(async()=>{
let browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
try{
let page=await browser.newPage({viewport:{width:1152,height:648}})
page.on('pageerror',e=>console.error(e))
page.on('console',m=>{if(m.type()==='error')console.error(m.text())})
await page.goto(ROOT+'index.html')
let shot=async id=>{await page.waitForTimeout(960);await page.screenshot({path:'tools/out/'+id+'.jpg',quality:86})}

await page.evaluate(()=>{save.name='海人';play(0,0)})
page.on('console',m=>{if(m.type()==='log')console.log(m.text())})
await page.evaluate(()=>{
 let draw=renderer.render.bind(renderer)
 renderer.render=()=>{}
 const step=()=>{time+=.06;updateRPG(.06)}
 function walk(x,z,r=1.35){
 for(let i=0;i<650;i++){
 let p=hero.node.position
 if(Math.hypot(p.x-x,p.z-z)<r){key={};step();return}
 aim=Math.atan2(p.x-x,p.z-z);key={KeyW:true,ShiftLeft:true};step()
 }
 throw Error('blocked '+c+' '+s+' '+JSON.stringify(hero.node.position))
 }
 for(let ch=0;ch<6;ch++){
 if(ch)play(ch,0)
 for(let j=0;j<quest[ch].length;j++){
 const [x,z,,,,type]=goal()
 console.log('go '+ch+' '+j+' '+type)
 if(ch===2&&j===2)walk(-4,4)
 if(ch===2&&j===3)walk(-4,-15)
 if(ch===2&&j===4){walk(4,-15);walk(4,6)}
 if(ch===1&&j===1)walk(0,-31)
 if(ch===1&&j===4)walk(0,-33)
 if(ch===0&&j===1)step();else if(type==='wen'){walk(0,50)}else walk(x,z)
 if(!nearby)throw Error('not near '+type)
 use()
 if(exchange){for(let i=0;i<16&&exchange&&!exchange.end;i++)nextLine();for(let i=0;i<20&&exchange;i++)step()}
 if(type==='glass'){for(let i=0;i<2;i++){while(doing)step();step();use()}}
 if(type==='stars'||type==='twins')for(let b of targets)interact('catch',b)
 if(type==='scope'||type==='model')interact('finish')
 if(type==='and'||type==='or')for(let color of [type==='and'?'white':'black','black','white'])interact(color)
 for(let t=0;t<160&&doing&&mode==='play';t++)step()
 if(mode==='play'&&s===j)throw Error('stuck '+type)
 }
 if(mode!=='end')throw Error('not done')
 }
 renderer.render=draw;console.log('ALL ROUTES OK')
})
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)})


