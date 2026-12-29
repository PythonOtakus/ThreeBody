// Deterministic A–B height edit, in metres. Keep the traversable road and authored sites.
const route=[[-704,204],[-656,183],[-610,104],[-538,126],[-496,92],[-436,40]];
const clamp=t=>Math.max(0,Math.min(1,t));
function smooth(a,b,x){const t=clamp((x-a)/(b-a));return t*t*(3-2*t);}
function sculpt(x,y,h){
 if(x< -741||x> -424||y<25||y>298||h<=15)return h;
 let road=Infinity;
 for(let i=1;i<route.length;i++){
  const [a,b]=route[i-1],dx=route[i][0]-a,dy=route[i][1]-b;
  const t=clamp(((x-a)*dx+(y-b)*dy)/(dx*dx+dy*dy));
  road=Math.min(road,Math.hypot(x-a-t*dx,y-b-t*dy));
 }
 if(road<8)return h;
 const s=(x+704)*.88-(y-204)*.475;
 const lateral=(x+704)*.475+(y-204)*.88;
 const field=smooth(-741,-680,x)*smooth(-424,-496,x)*smooth(25,87,y)*smooth(298,239,y)*smooth(8,12,road);
 if(field===0)return h;
 const stratum=Math.sin(.124*x+.057*y)+.55*Math.sin(.21*y-.19*x)+.3*Math.cos(.46*x+.17*y);
 const rib=Math.abs(lateral+7*Math.sin(s*.072)+stratum*3);
 const wall=smooth(26,132,rib);
 const cap=14.85+Math.max(s,0)*.045+wall*(37+7*stratum)+(.7+wall*2)*stratum;
 // Smooth minimum rounds the junction with the original valley floor.
 const cut=Math.max(h-cap,0)+Math.pow(Math.max(0,5-Math.abs(h-cap)),2)/20;
 return +(h-field*cut*smooth(15,24,h)).toFixed(4);
}
module.exports=sculpt;
if(require.main===module){
 const data=require('node:fs').readFileSync(0);
 if(data.length!==513*257*4)throw Error('Unexpected terrain dimensions');
 for(let i=0;i<data.length/4;i++){
  const x=i%513*3-768,y=Math.floor(i/513)*3-384;
  data.writeFloatLE(sculpt(x,y,data.readFloatLE(i*4)),i*4);
 }
 process.stdout.write(data);
}
