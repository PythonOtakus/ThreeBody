'use strict'
// 朝歌地表多材质混合着色器（不改动旧场景的 relief('land')）：
// 顶点属性：color(R=暖赭权重, G=冷灰权重, B=霜雪权重, A=腔体AO)；aCg(x=崖带/岩石度, y=湖岸湿带, z=台地/陡壁, w=备用)
// 分层：暖层状砂岩(shale 贴图+法线) / 暖风积沙土 / 冷灰崖壁(mineral 左上象限+法线) /
//       冷高地冻土碎岩(mineral 右上象限) / Voronoi 岩块节理与砾石碎石坡 / 雪霜(风纹+闪粒) / 湿岸泥
// 各层按坡度、顶点权重、腔体、噪声混合，输出独立粗糙度与法线扰动。
function chaogeGroundMaterial(){
 const mat=new T.MeshStandardMaterial({color:0xffffff,roughness:.9,metalness:0,vertexColors:true})
 mat.userData.envK=.36
 mat.customProgramCacheKey=()=>'chaoge-ground-mt'
 const paths=document.createElement('canvas')
 paths.width=3072;paths.height=1536
 const ctx=paths.getContext('2d')
 ctx.fillRect(0,0,3072,1536);ctx.lineCap=ctx.lineJoin='round'
 for(const [id,width,ink] of [['altRidge',1.9,155],['altPatrol',1.9,155],['gold',2.5,224],['altLower',8.5,0]]){
  ctx.beginPath()
  for(const [x,z] of CG_ROUTES[id].pts)ctx.lineTo(2*(x+768),2*(z+384))
  for(const [size,a] of [[2,.17],[1.4,.29],[1,.52],[.58,.65]]){
   ctx.strokeStyle=ink?'rgba('+ink+',0,0,'+a+')':'rgba(0,0,255,'+a+')'
   ctx.lineWidth=width*2*size;ctx.stroke()
  }
 }
 // Green stores the distant dusk silhouettes beyond the live shadow camera.
 ctx.save()
 ctx.globalCompositeOperation='lighter'
 ctx.setTransform(2,0,0,2,1536,768)
 const [sx,sy,sz]=CG_SKY_STATES.dusk.sunDir
 const pyr=CG_PYRAMID
 ctx.fillStyle=ctx.strokeStyle='#00da00'
 ctx.filter='blur(1.6px)'
 for(let i=0;i<4;i++){
  ctx.beginPath()
  ctx.moveTo(...pyr.corners[i])
  ctx.lineTo(...pyr.corners[(i+1)%4])
  ctx.lineTo(pyr.x-sx*(pyr.apex-pyr.base)/sy,pyr.z-sz*(pyr.apex-pyr.base)/sy)
  ctx.fill()
 }
 for(const [x,z,h] of CG_PENDULUMS){
  const H=h*1.08,w=H*.28,dx=-sx*H/sy,dz=-sz*H/sy
  ctx.lineWidth=H*.115
  ctx.beginPath();ctx.moveTo(x-w,z);ctx.lineTo(x-w+dx,z+dz)
  ctx.lineTo(x+w+dx,z+dz);ctx.lineTo(x+w,z);ctx.stroke()
 }
 ctx.restore()
 const routes=new T.CanvasTexture(paths)
 routes.flipY=false
 mat.addEventListener('dispose',()=>routes.dispose())
 mat.userData.sunShade={value:1}
 mat.onBeforeCompile=sh=>{
  sh.uniforms.cgSunShade=mat.userData.sunShade
  sh.uniforms.cgPaths={value:routes}
  sh.uniforms.cgSurface={value:imageMap('chaogeSurface')}
  sh.uniforms.cgShale={value:imageMap('shale')}
  sh.uniforms.cgShaleN={value:pbrTex('shale','n')}
  sh.uniforms.cgMineral={value:imageMap('mineral')}
  sh.uniforms.cgMineralN={value:pbrTex('mineral','n')}
  sh.uniforms.cgPyr={value:new T.Vector2(CG_PYRAMID.x,CG_PYRAMID.z)}
  sh.vertexShader='attribute vec4 aCg;varying vec4 vCgExt;varying vec3 vCgWp;varying vec3 vCgN;\n'+sh.vertexShader.replace('#include <project_vertex>',`#include <project_vertex>
   vec4 cgWp=modelMatrix*vec4(transformed,1.0);
   vCgWp=cgWp.xyz;
   vCgN=normalize(mat3(modelMatrix)*objectNormal);
   vCgExt=aCg;
  `)
  sh.fragmentShader=`varying vec4 vCgExt;varying vec3 vCgWp;varying vec3 vCgN;
  uniform float cgSunShade;uniform sampler2D cgPaths,cgSurface;
  // 镜像缩进采样，显式导数避免跨象限与边界模糊。
  vec3 cgDetail(vec2 uv,vec2 cell){
   vec2 q=1.-abs(fract(uv*.5)*2.-1.);
   return textureGrad(cgSurface,cell+.016+.468*q,.468*dFdx(uv),.468*dFdy(uv)).rgb;
  }
  uniform sampler2D cgShale,cgShaleN,cgMineral,cgMineralN;uniform vec2 cgPyr;
  float cgH(vec2 p){vec3 q=fract(vec3(p.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
  float cgN2(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(cgH(i),cgH(i+vec2(1.,0.)),f.x),mix(cgH(i+vec2(0.,1.)),cgH(i+vec2(1.,1.)),f.x),f.y);}
  float cgFbm(vec2 p){float v=0.,w=.5;for(int i=0;i<4;i++){v+=cgN2(p)*w;p=mat2(1.63,1.11,-1.11,1.63)*p+7.1;w*=.5;}return v;}
  // 逐倍频抗锯齿 fbm：每级噪声按 6.283*freq*pxW 的像素周期衰减并归一化（远景自动退化为低频大形，无摩尔纹）
  float cgFbmA(vec2 q,float f0,float pxW){float v=0.,w=.5,ws=0.,f=f0;for(int i=0;i<3;i++){float k=w*(1.-smoothstep(.24,.62,6.283*f*pxW));v+=cgN2(q)*k;ws+=k;q=mat2(1.63,1.11,-1.11,1.63)*q+7.1;f*=2.03;w*=.5;}return ws>.001?v/ws:.5;}
  float cgN2A(vec2 q,float f0,float pxW){return mix(.5,cgN2(q),1.-smoothstep(.24,.62,6.283*f0*pxW));}
  float cgLum(vec3 c){return dot(c,vec3(.299,.587,.114));}
  // 屏幕足迹抗锯齿：freq 为角频率(rad/m)，pxW 为世界米/像素；图案周期不足 ~5–9px 时淡出
  float cgAA(float freq,float pxW){return 1.-smoothstep(.24,.62,freq*pxW);}
  // mineral 图集取象限（flipY 后：左上=崖壁层岩 (0,.5)，右上=灰坑岩 (.5,.5)）；法线图同图集
  vec3 cgAtl(sampler2D t,vec2 uv,vec2 off){return texture2D(t,uv*.5+off).rgb;}
  vec3 cgAtlN(sampler2D t,vec2 uv,vec2 off){return texture2D(t,uv*.5+off).xyz*2.-1.;}
  // 单尺度 Voronoi：xy=最近细胞随机值, z=最近距离, w=F2-F1
  vec4 cgPeb(vec2 p){
   vec2 g=floor(p),f=fract(p);float d1=9.,d2=9.;vec2 id1=vec2(.5);
   for(int j=-1;j<=1;j++)for(int i=-1;i<=1;i++){
    vec2 o=vec2(float(i),float(j));
    vec2 h=vec2(cgH(g+o),cgH(g+o+17.3));
    vec2 r=o+h-f;
    float d=length(r);
    if(d<d1){d2=d1;d1=d;id1=h;}else if(d<d2){d2=d;}
   }
   return vec4(id1,d1,d2-d1);
  }
  vec3 cgPalette(vec3 wp,vec3 wn,vec3 wgt,float ao,vec4 ext,out float cgBump,out float cgRough,out vec3 wPert){
   vec2 p=wp.xz;
   float warm=clamp(wgt.r,0.,1.),cool=clamp(wgt.g,0.,1.),snowW=clamp(wgt.b,0.,1.);
   float aoF=clamp(ao,0.,1.);
   float rk=clamp(ext.x,0.,1.),shore=clamp(ext.y,0.,1.),mesaW=clamp(ext.z,0.,1.);
   float camD=length(cameraPosition-wp);
   float nearF=1.-smoothstep(200.,850.,camD), midF=1.-smoothstep(520.,1700.,camD);
   float steep=1.-clamp(wn.y,0.,1.);
   float cliff=smoothstep(.045,.28,steep);
   // 屏幕空间足迹抗锯齿：freq(rad/m)*pxW(米/像素) 超过 ~2–8px 周期即淡出，消除远景摩尔纹
   float pxW=max(length(dFdx(wp.xz)),length(dFdy(wp.xz)));
   float aaB=cgAA(.52,pxW),aaL=cgAA(4.4,pxW),aaBlk=cgAA(.55,pxW);
   // ---------- 程序化噪声 ----------
   float n1=cgFbmA(p*.017+3.2,.017,pxW),n2=cgFbmA(p*.056+11.7,.056,pxW);
   float hn2=cgFbmA(p*.34+1.9,.34,pxW),hn3=cgFbmA(p*.55+4.4,.55,pxW),hn4=cgFbmA(p*.21+9.1,.21,pxW);
   // 中尺度岩石斑块（波长约 8–20m）：俯瞰不产生摩尔纹的主体岩色变化（rk2 单倍频省算力）
   float rk1=cgFbmA(p*.068+31.7,.068,pxW),rk2=cgN2A(p*.115+7.1,.115,pxW);
   float rkBig=.62*rk1+.38*rk2;
   float hn5F=cgFbmA(p*.26+2.7,.26,pxW),hn6F=cgFbmA(p*.37+6.2,.37,pxW),hn7F=cgFbmA(p*.52+8.8,.52,pxW);
   float hn3f=hn3;
   float speck=smoothstep(.52,.86,cgN2A(p*2.35+7.7,2.35,pxW));
   float rill=mix(.5,sin((p.x*.55+p.y*.22+8.*cgFbm(p*.021+4.4))*2.1)*.5+.5,cgAA(1.2,pxW));
   float ridge=mix(.55,1.-abs(2.*cgFbm(p*.032+5.1)-1.),cgAA(.45,pxW));
   float warp=(cgFbm(p*.014+2.3)-.5)*6.0;
   float dip=dot(p,vec2(.46,.34));
   float band=sin(wp.y*.46+dip*.42+warp*1.1+n2*1.3);
   float strata=mix(.5,smoothstep(-.4,.8,band),aaB);
   // 岩块节理（Voronoi 岩块，约 7–12m）：每块独立层理相位/明暗 + 块间暗缝，打散规则细丝纹
   vec4 blkP=cgPeb(vec2(dot(p,vec2(.72,.69))*.090, wp.y*.150+dip*.06)+vec2(4.7,1.9));
   float bJoint=mix(0.,(1.-smoothstep(.02,.12,blkP.w))*.38,aaBlk);
   float bTone=mix(1.,.82+.34*blkP.x,aaBlk);
   float bPhase=blkP.y*6.2831*aaBlk;
   float bandB=sin(wp.y*.50+dip*.44+warp*1.1+n2*1.3+bPhase);
   float strataB=mix(.5,smoothstep(-.42,.80,bandB),min(aaB,aaBlk));
   float lam=sin(wp.y*4.6+warp*2.2+n1*2.4)*.5+.5;
   lam=mix(.5,lam,aaL);
   float joint=cgFbmA(vec2(p.x*.31+p.y*.13,wp.y*.24+p.x*.07)+5.3,.34,pxW);
   float vj=smoothstep(.55,.76,cgFbmA(vec2((p.x+p.y)*.42,(p.y-p.x)*.42)+wp.y*.30+11.7,.52,pxW));
   float vj2=smoothstep(.60,.80,cgFbmA(vec2((p.x+p.y)*.17+3.1,(p.y-p.x)*.17-2.4)+wp.y*.12+7.3,.19,pxW));
   // ---------- 贴图采样：投影坐标 ----------
   mat2 R=mat2(.8,.6,-.6,.8);
   // 暖层状砂岩：缓坡顶投影、陡坡侧向投影（层理沿世界 Y + 地层倾角）
   vec2 uvShT=R*p*.046+vec2(.13,.21);
   vec2 uvShS=vec2(dot(p,vec2(.72,.69))*.050+warp*.010, wp.y*.104+dip*.055+warp*.008);
   vec3 shTop=texture2D(cgShale,uvShT).rgb, shSide=texture2D(cgShale,uvShS).rgb;
   vec3 shC=mix(shTop,shSide,clamp(cliff*.72,0.,1.));
   vec3 shNT=texture2D(cgShaleN,uvShT).xyz*2.-1., shNS=texture2D(cgShaleN,uvShS).xyz*2.-1.;
   // 冷灰崖壁（mineral 左上）/ 冷高地冻土（mineral 右上）
   vec2 uvMT=R*p*.034+vec2(.3,.17);
   vec2 uvMT2=R*p*.058+vec2(.51,.73);
   vec2 uvMS=vec2(dot(p,vec2(.72,.69))*.052+warp*.008, wp.y*.108+dip*.050+warp*.006);
   vec3 mTopTL=cgAtl(cgMineral,uvMT,vec2(0.,.5));
   vec3 mSideTL=cgAtl(cgMineral,uvMS,vec2(0.,.5));
   vec3 mCoolC=mix(mTopTL,mSideTL,clamp(cliff*.62,0.,1.));
   vec3 mFlat=cgAtl(cgMineral,uvMT2,vec2(.5,.5));
   vec3 mNT=cgAtlN(cgMineralN,uvMT,vec2(0.,.5));
   vec3 mNS=cgAtlN(cgMineralN,uvMS,vec2(0.,.5));
   vec3 mNF=cgAtlN(cgMineralN,uvMT2,vec2(.5,.5));
   // 近景细节贴图（4–6m 小尺度平铺，随相机距离淡出）：近距离清晰岩石/岩层微结构；远景分支跳过采样
   float nDet=1.-smoothstep(30.,180.,camD);
   float dW=1.,dC=1.,dF=1.;
   if(nDet>.004){
    vec3 shDet=texture2D(cgShale,R*p*.23+vec2(5.1,2.7)).rgb/vec3(.098,.058,.041);
    vec3 mDet=cgAtl(cgMineral,R*p*.17+vec2(1.9,8.3),vec2(0.,.5))/vec3(.051,.049,.047);
    vec3 mDetF=cgAtl(cgMineral,R*p*.20+vec2(6.2,0.9),vec2(.5,.5))/vec3(.126);
    dW=clamp((shDet.r+shDet.g+shDet.b)*.3333,.30,2.15);
    dC=clamp((mDet.r+mDet.g+mDet.b)*.3333,.30,2.2);
    dF=clamp((mDetF.r+mDetF.g+mDetF.b)*.3333,.30,2.15);
   }
   // 近景微颗粒（<12cm）与中细颗粒（~25cm），按 3D 足迹自动抗锯齿
   float micro=1.+(cgN2A(p*9.7+3.1,9.7,pxW)-.5)*.26*nDet;
   float meso=1.+(cgN2A(p*3.6+7.3,3.6,pxW)-.5)*.20*(.35+.65*nDet);
   // ---------- 暖区：风积沙土 + 层状砂岩 ----------
   vec3 wD=mix(vec3(.022,.013,.008),vec3(.06,.038,.024),clamp(.5+(hn2-.5)*1.5,0.,1.));
   vec3 warmDust=mix(wD,vec3(.198,.143,.108),clamp(.25+(hn2*.5+hn3f*.25+hn4*.25)*.8,0.,1.));
   warmDust=mix(warmDust,vec3(.50,.375,.275),clamp(ridge*.44+(n1-.45)*.38,0.,1.));
   warmDust*=mix(.60,1.32,hn2*.42+hn3f*.33+speck*.25);
   // 风积波痕与暗土/细砾斑块
   float ripple=mix(.5,sin((p.x*.85+p.y*.42+6.*cgFbm(p*.03+2.2))*2.3+hn4*3.)*.5+.5,cgAA(1.9,pxW));
   warmDust*=mix(1.,mix(.91,1.10,ripple*mix(.55,1.,hn2)),(1.-cliff)*(.55+.45*aaB));
   warmDust=mix(warmDust,vec3(.115,.08,.056)*(.75+.5*hn3f),smoothstep(.44,.72,hn2*.55+hn4*.45)*.56);
   warmDust=mix(warmDust,vec3(.30,.215,.15)*(.7+.5*hn4),smoothstep(.42,.72,hn4)*.30);
   warmDust=mix(warmDust,vec3(.07,.048,.035),smoothstep(.56,.82,hn7F)*.46);
   warmDust*=mix(.74,1.26,clamp(rkBig+.12*(hn2-.5)+.06,0.,1.));
   // 暖层状砂岩（shale 均值线性约 (.098,.058,.041)）
   vec3 shNorm=shC/vec3(.098,.058,.041);
   float shShade=clamp(.72+strataB*.40+.16*lam,0.,1.45);
   vec3 warmStrata=vec3(.19,.132,.098)*clamp(shNorm,.18,2.35)*shShade;
   warmStrata=mix(warmStrata,vec3(.64,.475,.34),clamp(strataB*.54+ridge*.40-.08,0.,1.)*clamp(cliff+.4,0.,1.)*.62);
   warmStrata*=mix(.68,1.12,strataB*.62+joint*.40)*bTone*mix(1.,.56,bJoint)*mix(.76,1.06,1.-vj*.68);
   warmStrata*=mix(.64,1.30,rkBig)*(.86+.28*ridge);
   // 陡坡以层状岩为主；平地也混入 24–58% shale 贴图层打破沙滩感；近景叠 4m 细节贴图+微颗粒
   float wStrata=clamp(cliff*.95+mesaW*.34+rk*.24+.24+.34*smoothstep(.40,.68,hn2*.6+hn4*.4)+(n2-.45)*.35,0.,1.);
   vec3 warmCol=mix(warmDust,warmStrata,wStrata);
   warmCol*=mix(1.,mix(1.,dW,.62),nDet)*micro*meso;
   // ---------- 冷区：高地冻土碎岩 + 层状崖壁 ----------
   vec3 mfN=mFlat/vec3(.126);
   vec3 coolFlat=vec3(.024,.040,.070)*clamp(pow(max(mfN,vec3(.02)),vec3(1.22)),.28,2.05);
   coolFlat*=mix(.60,1.38,hn2*.42+hn3f*.33+speck*.25);
   coolFlat=mix(coolFlat,vec3(.070,.100,.148)*(.75+.5*hn4),smoothstep(.45,.72,hn4)*.38);
   coolFlat=mix(coolFlat,vec3(.012,.019,.033),smoothstep(.52,.80,hn7F)*.50);
   coolFlat*=mix(1.,mix(.91,1.10,ripple*mix(.55,1.,hn2)),(1.-cliff));
   coolFlat*=mix(.66,1.32,rkBig+.08*(hn3f-.5));
   vec3 mcN=mCoolC/vec3(.051,.049,.047);
   vec3 coolCliff=vec3(.024,.042,.078)*clamp(mcN,.18,2.35)*(.60+strataB*.54+.22*joint)*bTone;
   coolCliff=mix(coolCliff,vec3(.105,.142,.205),clamp(strataB*.50+.20,0.,1.)*clamp(cliff+.15,0.,1.)*.42);
   coolCliff*=mix(1.,.52,bJoint)*mix(.58,1.10,1.-vj*.72)*mix(.76,1.06,1.-vj2*.55);
   coolCliff*=mix(.58,1.36,rkBig+.10*(hn2-.5))*(.84+.32*ridge);
   float cStrata=clamp(cliff*.92+mesaW*.32+rk*.22+.20+.30*smoothstep(.40,.68,hn2*.6+hn4*.4)+(n2-.5)*.32,0.,1.);
   vec3 coolCol=mix(coolFlat,coolCliff,cStrata);
   coolCol*=mix(1.,mix(1.,mix(dC,dF,1.-cStrata),.62),nDet)*micro*meso;
   // ---------- 合并暖/冷 ----------
   vec3 col=warmDust*warm*(1.-wStrata)+warmStrata*warm*wStrata+coolFlat*cool*(1.-cStrata)+coolCliff*cool*cStrata;
   float cliffShade=mix(.82,1.04,smoothstep(-.2,.7,strataB*.5+joint*.55))*.90+strataB*.10;
   col*=mix(1.04,cliffShade,cliff);
   // ---------- 碎石坡 / 砾石（Voronoi 卵石：凹地碎石堆 + 平地常驻细砾/碎石斑） ----------
   float talusBase=clamp(mesaW*.09+rk*.10+smoothstep(.56,.80,hn5F)*.52,0.,1.);
   float talusW=clamp(talusBase*smoothstep(.58,.30,aoF)+(1.-cliff)*smoothstep(.66,.86,hn6F)*.24,0.,.76);
   float gravelW=clamp((1.-cliff)*(.10+.34*smoothstep(.46,.72,hn5F)+.24*smoothstep(.55,.80,hn6F)),0.,.58);
   float pebW=clamp(talusW*.95+gravelW*(.42+.58*midF),0.,.86)*(.25+.75*cgAA(.80,pxW));
   float pGap=0.,pDome=0.,pGap2=0.,pDome2=0.;vec2 pId=vec2(.5,.5);
   if(pebW>0.01){
    vec2 pq=p*.72;
    vec4 pb=cgPeb(pq*1.6+vec2(3.7,8.1));
    pId=pb.xy;pDome=smoothstep(.62,.28,pb.z);pGap=smoothstep(.10,.30,pb.w);
    vec3 stoneTint=mix(vec3(.075,.060,.048),vec3(.21,.172,.135),pb.x);
    stoneTint=mix(stoneTint,vec3(.20,.165,.13),step(.72,pb.y)*.5);
    stoneTint=mix(stoneTint,vec3(.040,.050,.066)+pb.x*vec3(.045,.052,.062),cool); // 冷区偏蓝灰碎石
    vec3 pebCol=stoneTint*(.55+.78*pDome)*(.32+.68*pGap);
    vec2 pq2=p*2.3+vec2(11.,5.);
    float fn2=cgN2A(pq2+vec2(2.7,4.1),3.68,pxW);
    pGap2=smoothstep(.34,.64,fn2);pDome2=smoothstep(.72,.40,fn2);
    vec3 fine=stoneTint*(.5+.6*pDome2)*(.42+.58*pGap2)*(.8+.3*speck);
    float detailT=clamp(midF*.95+.05,0.,1.);
    vec3 talusCol=mix(col,mix(col*.60,pebCol*1.12,mix(.5,1.,detailT)),.55)*.70+pebCol*mix(.28,1.,detailT)*.58;
    talusCol=mix(talusCol,fine*.86+talusCol*.14,smoothstep(.55,.85,hn6F)*.58*detailT);
    col=mix(col,talusCol,pebW);
   }
   // ---------- 雪 / 霜 ----------
   float sRip=.5, sparkle=0.;
   {
    float sn1=cgFbmA(p*.11+wp.y*.17,.11,pxW),sn2=cgN2A(p*1.9+wp.y*.6,1.9,pxW);
    float sn3=smoothstep(.20,.80,sn1*.5+n2*.3+sn2*.2);
    vec3 sD=mix(vec3(.17,.23,.34),vec3(.28,.35,.46),sn2);
    vec3 snowCol=mix(sD,vec3(.80,.86,.95),sn3);
    // 风蚀雪纹（顺风向细沟）与闪粒
    sRip=mix(.5,sin((p.x*.42-p.y*.62+5.5*cgFbm(p*.06+1.7))*3.1+sn1*4.)*.5+.5,cgAA(2.0,pxW));
    snowCol*=mix(.92,1.05,mix(.5,sRip,1.));
    sparkle=smoothstep(.90,.985,cgN2A(p*7.3+wp.y*.9,7.3,pxW))*nearF;
    snowCol+=vec3(.5,.52,.55)*sparkle*.55;
    snowCol=mix(snowCol,vec3(.12,.15,.20),smoothstep(.55,.8,hn7F)*.45); // 露岩
    col=mix(col,snowCol,clamp(snowW,0.,1.));
   }
   // 露岩暗裂隙
   float crack=smoothstep(.82,.97,1.-ridge);
   col*=1.-.34*crack*cliff;
   col*=1.-.18*(1.-cliff)*smoothstep(.60,.9,hn6F);
   // ---------- 湿岸泥（近湖岸压暗、偏青灰、降低粗糙度） ----------
   {
    float wetW=shore*(.5+.5*smoothstep(.3,.7,hn4));
    col=mix(col,col*vec3(.56,.62,.64),wetW*.72);
    col=mix(col,vec3(.085,.10,.095),wetW*.18);
   }
   // ---------- 腔体 AO（高程） ----------
   col*=mix(.70,1.14,aoF);
   // ---------- 金字塔玄武岩裙台：暗化 + 浅砾石环 ----------
   float dp=length(p-cgPyr);
   col*=1.-.62*(1.-smoothstep(48.,84.,dp));
   float apron=smoothstep(54.,72.,dp)*(1.-smoothstep(92.,126.,dp));
   vec3 apronCol=vec3(.11,.102,.092)*(.75+.5*speck)*(.8+.4*hn2);
   col=mix(col,apronCol,apron*.55);
   // ---------- 细节凹凸标量（屏幕导数法线扰动） ----------
   float bumpWarm=mix(hn2*.22+rill*.10+ripple*.16,strataB*.30+joint*.24+hn3f*.2, wStrata)*warm;
   float bumpCool=mix(hn2*.24+speck*.22+mfN.r*.25,strataB*.30+joint*.22+vj*.26, cStrata)*cool;
   cgBump=(bumpWarm+bumpCool)*(1.-snowW*.55)+snowW*(sRip*.22+hn3*.16+sparkle*.05);
   cgBump+=pebW*(pDome*.35+pGap*.18+pDome2*.22);
   cgBump+=cliff*(bJoint*.22+bTone*.05);
   // ---------- 粗糙度 ----------
   float rWarm=mix(.95,.86,wStrata), rCool=mix(.92,.80,cStrata);
   float r=warm*rWarm+cool*rCool;
   r=mix(r,.88,pebW*.8);
   r=mix(r,.56,snowW);
   r=mix(r,.40,shore*.7);
   cgRough=clamp(r+.08*(1.-rk)-.05*snowW,.28,1.);
   // ---------- 法线微扰（贴图切空间 XY → 世界切向；主函数再转到视图空间） ----------
   vec3 pert=vec3(0.);
   float wSh=warm*wStrata;
   pert+=vec3(shNT.x,0.,shNT.y)*(wSh*(1.-cliff)*.24);
   pert+=vec3(shNS.x*.72,shNS.y,shNS.x*.69)*(wSh*cliff*.32);
   float cFl=cool*(1.-cStrata),cCl=cool*cStrata;
   pert+=vec3(mNF.x,0.,mNF.y)*(cFl*.26);
   pert+=vec3(mNT.x,0.,mNT.y)*(cCl*(1.-cliff)*.26);
   pert+=vec3(mNS.x*.72,mNS.y,mNS.x*.69)*(cCl*cliff*.36);
   // 卵石微凸法线
   pert+=vec3((pId.x-.5)*pGap,0.,(pId.y-.5)*pGap)*(pebW*midF*.35);
   // 雪面微弱风纹法线
   float sns=clamp(snowW,0.,1.);
   vec2 sdir=vec2(.42,-.62);
   float sdirL=length(sdir);
   float sw=sin((dot(p,sdir/sdirL)*6.4+5.5*cgFbm(p*.06+1.7))*3.1)*.5*cgAA(12.,pxW);
   pert+=vec3(sdir.x/sdirL,0.,sdir.y/sdirL)*(sw*sns*midF*.14);
   // 贴图法线微扰随纹理像素密度衰减（远景只保留大形）；近景叠加细节法线
   float texD=max(length(dFdx(uvShS))+length(dFdy(uvShS)),length(dFdx(uvMS))+length(dFdy(uvMS)));
   pert*=mix(.28,1.,1.-smoothstep(.018,.075,texD));
   if(nDet>.001){
    vec2 uvShDn=R*p*.23+vec2(5.1,2.7), uvMDn=R*p*.17+vec2(1.9,8.3);
    vec3 shDn=texture2D(cgShaleN,uvShDn).xyz*2.-1.;
    vec3 mDn=cgAtlN(cgMineralN,uvMDn,vec2(0.,.5));
    pert+=vec3(shDn.x,0.,shDn.y)*(warm*nDet*.30);
    pert+=(vec3(mDn.x,0.,mDn.y)*(cool*cStrata)+vec3(mDn.z*.35,mDn.y,mDn.x*.35)*(cool*cStrata*cliff))*nDet*.34;
   }
   vec3 tracks=texture2D(cgPaths,(p+vec2(768.,384.)+vec2(n1-.5,n2-.5)*1.8)/vec2(1536.,768.)).rgb;
   vec2 lanes=tracks.rb;
   float tread=lanes.x*(1.-cliff);
   float iceLane=smoothstep(.12,.8,lanes.y+.25*(n2-.5));
   col=mix(col,mix(vec3(.33,.198,.102),vec3(.235,.195,.155),cool),.56*tread);
   col=mix(col,vec3(.066,.185,.283)*(.64+.74*n2),iceLane);
   cgRough=mix(cgRough,.27,iceLane);
   float detailFade=1.-smoothstep(38.,225.+cliff*175.,camD);
   if(detailFade>0.){
    vec2 uv=p*.38+vec2(n1,n2)*.35;
    vec3 dirt=cgDetail(uv,vec2(0.,.5));
    vec3 stones=cgDetail(mat2(.8,.6,-.6,.8)*uv*1.29,vec2(0.));
    vec3 crust=cgDetail(uv*.84,vec2(.5,0.));
    vec3 plane=pow(abs(wn),vec3(4.));
    vec3 face=mix(cgDetail(wp.zy*.21,vec2(.5)),cgDetail(wp.xy*.21,vec2(.5)),plane.z/(plane.z+plane.x+.0001));
    float talus=smoothstep(.33,.78,n2*.54+rk*.4+(1.-aoF)*.56+steep*.62)*(1.-tread);
    vec3 grain=mix(dirt,stones,talus);
    grain=mix(grain,face,cliff);
    grain=mix(grain,crust,max(snowW,iceLane*.66));
    float height=dot(grain,vec3(.27,.58,.15));
    float grit=cgDetail(mat2(.6,.8,-.8,.6)*p*1.35,vec2(.0,.5)).g;
    float micro=1.-smoothstep(4.,22.,camD);
    grain*=1.+micro*clamp((grit-.19)*1.93,-.42,.48);
    height+=micro*(grit-.19)*.38;
    vec3 tone=mix(vec3(1.12,.88,.71),vec3(.73,.89,1.13),max(cool,snowW));
    vec3 mineral=grain*tone*(.84+.22*n2)*(.52+.67*aoF);
    mineral=mix(mineral,mineral*vec3(.46,.77,1.),iceLane);
    col=mix(col,mineral*(1.-.35*shore),detailFade*.88);
    cgBump=mix(cgBump,height*.105,detailFade*.96);
    cgRough=clamp(cgRough+detailFade*(height-.25)*.25,.18,1.);
   }
   wPert=pert*(1.-.76*detailFade);
   float above=wp.y-mix(26.,12.5,step(210.,p.x));
   float wet=shore*(1.-smoothstep(.08,1.14,above+.53*(n2-.5)));
   float salts=shore*(1.-smoothstep(.09,.58,abs(above-.59+.74*(n1-.5)+.53*(n2-.5))));
   col*=1.-.51*wet;
   col=mix(col,vec3(.56,.66,.72)*(.56+1.4*cgBump),salts*smoothstep(.33,.79,n2+.19*n1+cgBump*4.)*.45);
   cgRough=mix(cgRough,.21,wet);
   float west=1.-smoothstep(-510.,-90.,p.x+78.*(n1-.5));
   col*=mix(vec3(.92,.99,1.09),vec3(1.34,1.11,.91),west);
   col*=mix(vec3(1.),vec3(.39,.54,.73),max(ext.w,tracks.g*smoothstep(50.,115.,camD))*cgSunShade);
   return max(col,vec3(.004));
  }
  `+sh.fragmentShader
   .replace('#include <color_fragment>',`
   float cgBump,cgRough;vec3 cgWPert;
   vec3 cgCol=cgPalette(vCgWp,normalize(vCgN),vColor.rgb,vColor.a,vCgExt,cgBump,cgRough,cgWPert);
   vec3 planeN=normalize(cross(dFdx(vCgWp),dFdy(vCgWp)));
   float steepFac=1.-smoothstep(.32,.92,planeN.y);
   diffuseColor.rgb=cgCol*mix(1.,.9+.21*dot(planeN,normalize(vec3(-.77,.47,-.51))),steepFac);
   `)
   .replace('#include <roughnessmap_fragment>',`float roughnessFactor=cgRough;`)
   .replace('#include <normal_fragment_maps>',`
   normal=normalize(mix(normal,mat3(viewMatrix)*planeN,.62*steepFac));
   vec3 cgSx=dFdx(-vViewPosition),cgSy=dFdy(-vViewPosition);
   vec3 cgNx=cross(cgSy,normal),cgNy=cross(normal,cgSx);
   float cgDet=dot(cgSx,cgNx);
   vec3 cgGrad=sign(cgDet)*(dFdx(cgBump)*cgNx+dFdy(cgBump)*cgNy);
   normal=normalize(normal*max(.0001,abs(cgDet))-cgGrad*.061);
   // 贴图法线扰动（世界切向 → 视图空间）
   normal=normalize(normal+(viewMatrix*vec4(cgWPert,0.)).xyz);
   `)
 }
 return mat
}
