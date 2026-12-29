'use strict'
// Cut garments around the articulated joint chain. Offset the lapels and
// collar from the chest, keeping elbows and knees on the shared skin weights.
function periodDress(role,head,chest,arms,legs){
 const pope=role==='pontiff',player=role==='violin',historic=role==='philosopher'||role==='astronomer'
 const pale=0xe6ddc4,hide=role==='delegate'?0x724333:player?0xb27856:0xc88a69
 const wool=new T.MeshStandardMaterial({map:imageMap('wardrobe'),bumpMap:imageMap('wardrobe',false),bumpScale:.00038,side:T.DoubleSide,roughness:.82})
 const tailor=player||role==='philosopher'?pattern[1]:pope?pattern[2]:pattern[0]
 const piped=pope?pattern[3]:tailor
 const jacket=[[.627,.084,.078],[.565,.187,.123],[.515,.222,.133],[.452,.203,.152,-.009],[.332,.183,.149,-.007],[.155,.163,.126],[.013,.193,.156],[-.106,.203,.165]]
 cut(chest,wool,jacket,tailor,.004,48,42)
 cut(chest,pale,[[.662,.079,.082],[.608,.081,.094],[.546,.096,.124]],pattern[0],0,24,8)
 for(const s of [-1,1]){
 const point=tailored(chest,paint(pale),12,16,(u,v)=>{
 const x=(.072-.062*v)*u
 return [s*x,.598-v*.287,-.144-.037*sin(v*Math.PI*.88)+x*x*.8]
 })
 point.material.side=T.DoubleSide
 const lapel=tailored(chest,wool,14,30,(u,v)=>{
 const x=.077*(1-v)+u*(.053+.012*sin(v*6))*(1-v**3)+.023*Math.exp(-(((v-.28)/.026)**2))
 return [s*x,.584-v*.332,-.144-.047*sin(v*Math.PI*.94)+x*x*1.59-.009*u]
 },piped)
 if(pope)lapel.position.z-=.038
 }
 if(pope){
 const robe=cut(chest,wool,[[.63,.101,.102],[.586,.223,.161],[.51,.298,.19],[.435,.312,.211],[.246,.311,.23]],pattern[3],.007,52,28)
 const front=robe.geometry.attributes.position
 for(let i=0;i<front.count;i++){
 const neckline=T.MathUtils.smoothstep(-front.getZ(i),.062,.162)*T.MathUtils.smoothstep(front.getY(i),.29,.56)
 front.setY(i,front.getY(i)-.061*neckline)
 }
 fabricNormals(robe.geometry)
 robe.rotation.y=.04
 cut(head,wool,[[.347,.005,.036],[.288,.058,.072],[.19,.108,.119],[.091,.104,.117],[.061,.102,.116]],pattern[2],.002,48,30)
 for(const y of [.072,.094])cut(head,gold,[[y+.008,.106,.121],[y,.106,.121]],pattern[0],0,34,3)
 block(head,gold,0,.172,-.121,.009,.116,.008)
 block(head,gold,0,.198,-.12,.072,.009,.008)
 for(let j=0;j<26;j++){
 const a=j/25*2-1
 ball(chest,gold,a*.108,.342+.258*Math.abs(a)**1.36,-.243+.076*a*a,.005,.006,.005)
 }
 block(chest,gold,0,.294,-.248,.018,.123,.012)
 block(chest,gold,0,.318,-.249,.077,.018,.012)
 }else{
 const tie=role==='delegate'?0x792c23:0x242126
 if(historic||player){
 for(let s of [-1,1])ball(chest,historic?pale:tie,s*.039,.543,-.17,.049,.025,.017).rotation.z=s*.18
 if(historic)for(let i=0;i<4;i++)ball(chest,pale,0,.505-.031*i,-.179-i*.005,.072-i*.006,.037,.019)
 }else{
 cut(chest,tie,[[.594,.016,.01,-.155],[.566,.026,.015,-.166],[.535,.013,.014,-.178],[.398,.03,.012,-.192],[.29,.011,.007,-.167]],pattern[0],0,14,18)
 block(chest,pale,-.121,.401,-.143,.072,.012,.014).rotation.z=-.068
 }
 for(let j=0;j<3;j++)ball(chest,0x26180e,.011,.191-j*.092,-.137-.015*j,.009,.009,.005)
 for(let s of [-1,1])block(chest,0x171719,s*.123,.077,-.105,.111,.016,.016).rotation.y=-s*.54
 }
 for(const {upper,fore,sign} of arms){
 sleeve(upper,fore,cut(upper,wool,[[.071,.012,.012],[.048,.064,.068],[-.023,.085,.098],[-.14,.075,.081],[-.27,.059,.069],[-.323,.066,.061],[-.39,.063,.062],[-.546,.047,.049],[-.556,.047,.049]],piped,.0034,28,36))
 cut(fore,pale,[[-.23,.043,.045],[-.255,.042,.045]],pattern[0],0,20,4)
 for(let j=0;j<3;j++)ball(fore,pope?gold:0x201b1a,.047*sign,-.171-j*.022,0,.005,.008,.008)
 gauntlet(fore,sign,paint(hide),paint(hide))
 }
 for(const {thigh,calf,boot} of legs){
 sleeve(thigh,calf,cut(thigh,wool,[[.037,.094,.114],[-.181,.098,.105],[-.358,.089,.097],[-.452,.075,.088],[-.551,.081,.082],[-.712,.074,.078],[-.832,.069,.078]],tailor,.004,32,42))
 const shoe=player?0x33241c:0x181418
 ball(boot,shoe,0,.003,-.045,.07,.075,.125)
 ball(boot,shoe,0,-.023,-.126,.071,.043,.096)
 ball(boot,0x110f0e,0,-.061,-.073,.073,.021,.154)
 for(let i=0;i<4;i++)block(boot,0x4b3931,0,.052-.005*i,-.065-.016*i,.077,.005,.006)
 }
}
