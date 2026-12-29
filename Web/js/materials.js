'use strict'
function skydome(level){
 const uniforms={mineral:{value:imageMap('mineral')},fleetGlow:{value:0},inferno:{value:0},twilight:{value:0},azure:{value:0},clock:{value:0},sun:{value:new V()},count:{value:1},moon:{value:level>=4?1:0},dusk:{value:imageMap('horizon')},midnight:{value:imageMap('nightfall')},lower:{value:0},lowerCol:{value:new V(.055,.07,.095)}}
 return new T.ShaderMaterial({side:T.BackSide,depthWrite:false,uniforms,
 vertexShader:`varying vec3 dir; void main(){dir=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
 fragmentShader:`
 varying vec3 dir;uniform vec3 sun,lowerCol;uniform float fleetGlow,inferno,clock,count,moon,twilight,azure,lower;
 uniform sampler2D dusk,midnight,mineral;
 float hash(vec2 p){vec3 p3=fract(vec3(p.xyx)*.1031);p3+=dot(p3,p3.yzx+33.33);return fract((p3.x+p3.y)*p3.z);}
 float noise(vec2 p){vec2 ip=floor(p),u=fract(p);u=u*u*(3.-2.*u);return mix(mix(hash(ip),hash(ip+vec2(1,0)),u.x),mix(hash(ip+vec2(0,1)),hash(ip+1.),u.x),u.y);}
 float fbm(vec2 p){float v=0.,w=.5;for(int i=0;i<6;i++){v+=noise(p)*w;p=mat2(1.72,1.1,-1.1,1.72)*p;w*=.505;}return v;}
 void main(){
 vec3 d=normalize(dir);
 float day=smoothstep(-.14,.19,sun.y);
 float az=atan(d.x,-d.z)+.274;
 float el=asin(d.y);
 float u=.5+asin(sin(az))/3.1415926;
 float v=.14+max(el,0.)*1.261;
 vec3 lowerBase=texture2D(midnight,vec2(u,.12+max(el,0.)*1.1)).rgb;
 vec3 daySky=texture2D(dusk,vec2(u,v)).rgb;
 vec3 darkSky=texture2D(midnight,vec2(u,v*.77-.039)).rgb;
 float dirLight=smoothstep(-.62,1.,cos(az));
 daySky*=mix(vec3(.17,.21,.31),vec3(1.22,1.27,1.05),dirLight);
 vec3 col=mix(darkSky*1.27,daySky,day);
 col=mix(col,vec3(.005,.008,.013),smoothstep(.65,1.06,el));
 col+=vec3(1.1,1.,.8)*smoothstep(.28,.73,el)*step(.9986,hash(floor(d.xz*620.)))*.42;
 float cloud=fbm(d.xy*vec2(6.,35.)+vec2(clock*.01,0.));
 vec3 baseSky=col;
 if(twilight>.001||azure>.001){
 float morning=twilight;
 float dir=azure*.74;
 float glow=length(vec2(sin((az-dir)*.5)*1.6,el*.99));
 float horizon=exp(-glow*3.1);
 float factor=morning*(1.-smoothstep(.05,.48,el))*(.23+.77*smoothstep(-.08,1.,cos(az)));
 col=mix(darkSky*1.21,daySky*vec3(.95,.945,1.25),factor);
 col+=mix(vec3(.092,.21,.42),vec3(1.83,1.05,.56),morning)*horizon*horizon;
 if(azure>.001){
 float r=distance(d,normalize(vec3(.122,.058+azure*.479,-1.)));
 col+=vec3(.56,1.48,3.11)*((1.-smoothstep(.047,.048,r))+.45*exp(-r*15.));
 }
 col=mix(baseSky,col,max(twilight,azure));
 }
 for(int i=0;i<3;i++){
 if(inferno>0.||twilight>.001||azure>.001||float(i)>=count)break;
 vec3 s=sun;
 if(count>1.)s=normalize(vec3(-.445,.322,1.));
 if(i==1)s=normalize(vec3(.375,.252,1.));
 if(i==2)s=normalize(vec3(.014,.534,1.));
 float r=i==0?.208:.116;
 float dist=distance(d,s)/r;
 float disk=1.-smoothstep(.995,1.005,dist);
 float trans=smoothstep(.0,.145,d.y)*day;
 vec3 corona=vec3(1.,.36,.062)*(exp(-dist*1.8)*1.72+.46*exp(-abs(dist-1.)*10.));
 col+=corona*trans;
 float filterLight=clamp(.46+dot(daySky,vec3(.45,.45,.1))+.4*cloud,0.,1.);
 vec3 photosphere=vec3(3.35,2.,.792)*(.89+.17*cloud)*(.53+.47*sqrt(max(.0,1.-dist*dist)))*filterLight;
 float layer=clamp((cloud-.36)*2.5,0.,1.);
 vec3 wisps=mix(photosphere,vec3(1.,.49,.1)*max(daySky.r,.34),layer*layer*.74);
 col=mix(col,wisps,disk*trans*(1.-.67*smoothstep(.52,.81,cloud)));
 }
 if(inferno>0.){
 // The arc overtakes the southern horizon on the seventeenth day.
 float edge=el+.53*(1.-d.z)+.057-.37*inferno*inferno-.142*inferno;
 float veil=exp(-abs(edge)*4.)*smoothstep(-.2,.96,d.z);
 float smoke=smoothstep(.42,.76,fbm(vec2(d.x*17.+clock*.1,el*5.-clock*.24)))*(1.-smoothstep(.015,.185,el));
 vec3 flare=vec3(1.,.78,.56)*(.86+inferno*3.1);
 col+=flare*veil*.29;
 col=mix(col,flare*(1.1+.3*cloud),smoothstep(.08,.45,d.z)*(1.-smoothstep(-.001,.003,edge))*smoothstep(.0,.048,el));
 col*=1.-.82*smoke;
 }
 if(moon>.5&&d.z<0.){
 vec3 axis=normalize(vec3(.27,.222,-1.));
 vec3 east=normalize(cross(axis,vec3(0.,1.,0.)));
 vec2 uv=vec2(dot(d,east),dot(d,cross(east,axis)))/.238;float r=length(uv);
 if(r<1.){
 vec3 norm=vec3(uv,sqrt(1.-r*r));
 vec3 solar=normalize(vec3(-.83,.56,.21));
 vec2 site=vec2(.75)+vec2(-uv.x,uv.y)*(.183+.061*(1.-norm.z));
 float regolith=texture2D(mineral,site).r;
 float hills=texture2D(mineral,site+solar.xy*.00078).r;
 float ndl=smoothstep(-.13,.72,dot(norm,solar)+(hills-regolith)*.94);
 float terrain=pow(max(.001,regolith),.69);
 vec3 lunar=(vec3(.51,.676,.882)*(.41+1.21*terrain)*(.056+.84*ndl));
 lunar+=vec3(.145,.335,.61)*pow(r,16.)*(.32+.84*ndl+fleetGlow);
 lunar+=vec3(.41,.66,1.)*fleetGlow*max(0.,uv.y)*terrain;
 col=mix(col,lunar,(1.-smoothstep(.992,1.,r))*smoothstep(.045,.193,d.y));}}
 col+=fleetGlow*vec3(.11,.32,.78)*(.26+exp(-2.8*distance(d,normalize(vec3(.05,.45,-1.)))));
 if(lower>.5){
  float below=1.-smoothstep(-.035,.012,el);
  col=mix(col,lowerCol,below);
 }
 gl_FragColor=vec4(col,1.);}
 `})
}
// World-space relief: albedo tile plus derived tangent-space normal map (TBN from screen derivatives).
// The moving stone keeps its gradient relief in its own coordinate frame.
function relief(kind,climate=null){
 const land=kind==='land',rock=kind==='rock',bob=kind==='bob',cliff=kind==='cliff',wall=!land&&!rock&&!bob&&!cliff
 const mat=new T.MeshStandardMaterial({color:land?0xbbaf9f:0xd1c1af,roughness:land?.68:.76,vertexColors:land})
 mat.customProgramCacheKey=()=>kind
 mat.onBeforeCompile=shader=>{
 shader.uniforms.climate=climate||{value:new V()}
 shader.uniforms.stoneTex={value:imageMap(cliff?'mineral':land||rock||bob?'shale':'masonry')}
 shader.uniforms.stoneNrm={value:pbrTex(cliff?'mineral':land||rock||bob?'shale':'masonry','n')}
 shader.vertexShader='varying vec3 wp; varying vec3 wn;\n'+shader.vertexShader.replace('#include <project_vertex>',`
 #include <project_vertex>
 ${bob?`wp=transformed;wn=normal;`:`wp=(modelMatrix*
 #ifdef USE_INSTANCING
 instanceMatrix*
 #endif
 vec4(transformed,1.)).xyz;
 wn=inverseTransformDirection(transformedNormal,viewMatrix);`}
 `)
 shader.fragmentShader='uniform vec3 climate;uniform sampler2D stoneTex,stoneNrm;varying vec3 wp;varying vec3 wn;\n'+SNOW_GLSL+shader.fragmentShader
 const tbn=uv=>`
 vec3 dP1=dFdx(-vViewPosition),dP2=dFdy(-vViewPosition);
 vec2 du1=dFdx(${uv}),du2=dFdy(${uv});
 vec3 t2=cross(dP2,normal),t1=cross(normal,dP1);
 vec3 T=t2*du1.x+t1*du2.x,B=t2*du1.y+t1*du2.y;
 float ti=inversesqrt(max(dot(T,T),dot(B,B)));
 normal=normalize(mat3(T*ti,B*ti,normal)*normalize(nT));`
 shader.fragmentShader=shader.fragmentShader.replace('#include <map_fragment>',`
 vec2 P=wp.xz;
 ${land?`
 vec2 uvA=P*.149;
 vec3 sampleA=texture2D(stoneTex,uvA).rgb;
 vec3 sampleB=texture2D(stoneTex,mat2(.714,.7,-.7,.714)*P*.104).rgb;
 float patches=sin(wp.x*.84+sin(wp.z*.725))*cos(wp.z*.94+wp.x*.31);
 vec3 albedo=mix(sampleA,sampleB,.26+.22*patches);
 float wet=1.-smoothstep(-.24,-.12,wp.y+.17*patches+.023*sin(P.x*5.)+.41*albedo.r);
 diffuseColor.rgb*=pow(albedo*1.4,vec3(1.25))*mix(1.99,.74,wet);
 float rime=climate.x*smoothstep(.024,.72,.52+patches*.35+wn.y*.49-albedo.g*.33);
 `:`
 ${cliff?`
 vec3 axis=pow(abs(wn),vec3(3.2));
 axis/=max(.001,dot(axis,vec3(1.)));
 vec3 p=wp*vec3(.168,.2,.168)+.067*vec3(sin(wp.x*.65+wp.y*.38),sin(wp.z*.84+wp.x*.63),sin(wp.x*.7-wp.z*.56));
 vec3 q=.009+.482*abs(fract(p*.5)*2.-1.);
 vec3 albedo=texture2D(stoneTex,q.zy+vec2(0.,.5)).rgb*axis.x
 +texture2D(stoneTex,q.xz+vec2(0.,.5)).rgb*axis.y
 +texture2D(stoneTex,q.xy+vec2(0.,.5)).rgb*axis.z;
 albedo*=vec3(1.56,1.33,1.07)*(.75+.35*smoothstep(-.5,.64,wn.y));
 `:bob?`
 vec3 weights=pow(abs(wn),vec3(4.));
 weights/=max(.0001,dot(weights,vec3(1.)));
 vec3 local=wp*1.27;
 vec3 albedo=texture2D(stoneTex,local.zy).rgb*weights.x+texture2D(stoneTex,local.xz).rgb*weights.y+texture2D(stoneTex,local.xy).rgb*weights.z;
 float vein=wp.y*14.+sin(wp.x*3.+wp.z*2.)+.54*sin(wp.z*4.1)+albedo.r*1.8;
 albedo*=1.04+.19*cos(vein)+.13*sin(2.1*vein);
 albedo+=vec3(.14,.115,.095)*(1.-smoothstep(.0,.17,abs(sin(vein*.43))))*smoothstep(.0,.62,albedo.r);
 `:`
 vec3 axis=abs(wn);
 P=axis.y>max(axis.x,axis.z)?wp.xz:axis.x>axis.z?wp.zy:wp.xy;
 vec3 albedo=texture2D(stoneTex,P*${rock?'.76':'.144'}).rgb;`}
 float wet=.0;
 diffuseColor.rgb*=albedo*1.32;
 float rn=wNoise(wp.xz*1.35)*.62+wNoise(wp.xz*4.3+2.1)*.38;\n float rime=climate.x*smoothstep(.42,.9,wn.y+(rn-.5)*.56)*.88${cliff?'*(.55+.45*smoothstep(-.2,.5,wn.y))':''};
 `}
 diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.71,.83,.94)*(.82+.36*albedo.b),rime);
 ${land?'wet*=1.-rime;':''}
 float ht=dot(albedo,vec3(.32,.53,.15));
 `).replace('#include <roughnessmap_fragment>',`
 #include <roughnessmap_fragment>
 roughnessFactor=mix(clamp(roughnessFactor+.15-.33*ht-wet*.51,.19,.94),.93,rime);
 `).replace('#include <normal_fragment_maps>',`
 vec3 sx=dFdx(-vViewPosition),sy=dFdy(-vViewPosition);
 vec3 nx=cross(sy,normal),ny=cross(normal,sx);
 float det=dot(sx,nx);
 vec3 reliefGrad=sign(det)*(dFdx(ht)*nx+dFdy(ht)*ny);
 ${land?`
 vec3 nA=texture2D(stoneNrm,uvA).xyz*2.-1.;
 vec3 nB=texture2D(stoneNrm,mat2(.714,.7,-.7,.714)*P*.104).xyz*2.-1.;
 vec2 nxy=mix(nA.xy,mat2(.714,-.7,.7,.714)*nB.xy,.26+.22*patches)*(1.42*(1.-wet*.55)*(1.-rime*.35));
 vec3 nT=normalize(vec3(nxy,1.));
 ${tbn('uvA')}
 `:rock?`
 vec2 nuv=P*.76;
 vec3 nT=normalize(vec3((texture2D(stoneNrm,nuv).xy*2.-1.)*1.15,1.));
 ${tbn('nuv')}
 `:wall?`
 vec2 nuv=P*.144;
 vec3 nT=normalize(vec3((texture2D(stoneNrm,nuv).xy*2.-1.),1.));
 ${tbn('nuv')}
 `:`
 normal=normalize(normal*max(.0000001,abs(det))-reliefGrad*.027);
 `}
 `).replace('#include <opaque_fragment>',`
 ${land?`
 vec3 toward=normalize(wp-cameraPosition);
 vec3 reflected=reflect(toward,inverseTransformDirection(normal,viewMatrix));
 float sunBand=pow(max(dot(normalize(vec3(-.28,.2,-1.)),reflected),0.),25.);
 float skyFresnel=pow(1.-max(0.,dot(-toward,inverseTransformDirection(normal,viewMatrix))),4.);
 if(climate.y>.0){
 vec2 h=wp.xz;
 vec2 q=h+vec2(sin(h.y*.86+sin(h.x*.44)*2.),sin(h.x*.69))*1.6;
 float a=sin(q.x*.71+q.y*.14)+.35*sin(h.y*2.82);
 float b=sin(q.y*.418-q.x*.19)+.27*cos(2.*h.x);
 float fissure=min(abs(a),abs(b))+.059*sin(h.x*12.+h.y*6.)-.117*albedo.r;
 float river=1.-smoothstep(.0,.075+fwidth(fissure)*.75,fissure);
 float glow=exp(-abs(fissure)*6.);
 float pulse=.88+.12*sin(q.x+climate.z*2.7);
 outgoingLight+=climate.y*(vec3(.46,.024,.003)*(.38+1.55*albedo.r)+vec3(1.1,.093,.012)*glow+vec3(2.86,.68,.024)*river*pulse);
 }
 outgoingLight+=wet*(vec3(.04,.061,.103)*(.15+skyFresnel)+vec3(1.,.53,.18)*(.019+.75*sunBand)*smoothstep(.04,.12,fogColor.r));
 `:''}
 #include <opaque_fragment>
 `)
 }
 return mat
}
function bronzeTrim(){
 return pbr(new T.MeshStandardMaterial({map:imageMap('bronze')}),'bronze',{normal:.95,env:1})
}
