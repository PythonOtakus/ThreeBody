import unreal as u
E=u.EditorAssetLibrary
L=u.MaterialEditingLibrary
root='/Game/Chaoge/SurfaceNext/Materials'
name='M_ShelfIce'
m=u.load_asset(root+'/'+name) if E.does_asset_exist(root+'/'+name) else u.AssetToolsHelpers.get_asset_tools().create_asset(name,root,u.Material,u.MaterialFactoryNew())
L.delete_all_material_expressions(m)
m.set_editor_property('two_sided',True)
m.set_editor_property('blend_mode',u.BlendMode.BLEND_TRANSLUCENT)
m.set_editor_property('translucency_pass',u.MaterialTranslucencyPass.MTP_BEFORE_DOF)
m.set_editor_property('translucency_lighting_mode',u.TranslucencyLightingMode.TLM_SURFACE)
m.set_editor_property('disable_depth_test',False)
def node(n,x,y,**props):
 a=L.create_material_expression(m,getattr(u,'MaterialExpression'+n),x,y)
 for k,v in props.items():a.set_editor_property(k,v)
 return a
def tex(k,t,y):
 a=u.load_asset('/Game/Fab/Megascans/Surfaces/Frozen_Lake_tcbkdcfr/Medium/tcbkdcfr_tier_2/Textures/T_tcbkdcfr_2K_'+k)
 return node('TextureSample',-1200,y,texture=a,sampler_type=getattr(u.MaterialSamplerType,'SAMPLERTYPE_'+t))
def param(k,y,v=0):return node('ScalarParameter',-1200,y,parameter_name=k,default_value=v)
n=tex('N','NORMAL',-520)
pins={'SurfaceUV':node('TextureCoordinate',-1200,200),'EyeDir':node('CameraVectorWS',-1200,1890),'Albedo':tex('B','COLOR',-860),'Grain':tex('ORM','MASKS',-180),'Lens':tex('T','LINEAR_COLOR',420),'Progress':param('Progress',800),'Edge':node('VertexColor',-1200,1000),'ImpactX':param('ImpactX',1200),'ImpactY':param('ImpactY',1400)}

def custom(x,y,inputs,code,size=4):
 a=node("Custom",x,y,output_type=getattr(u.CustomMaterialOutputType,"CMOT_FLOAT"+str(size)),code=code)
 args=[]
 for key in inputs:
  v=u.CustomInput();v.set_editor_property('input_name',key);args.append(v)
 a.set_editor_property('inputs',args)
 for key,b in inputs.items():assert L.connect_material_expressions(b,'',a,key),key
 return a
# Distances are centimetres. The upper surface sits seven cm above SLW.
ray=custom(-910,2200,dict(V=pins['EyeDir'],Bump=n,Sheet=pins['Edge'],Freeze=pins['Progress'],IOR=param("IceIOR",2150,1.31)), """
float3 xyz=GetTranslatedWorldPosition(Parameters);
float3 ng=normalize(cross(ddy(xyz),ddx(xyz))+float3(0,0,1e-9));
ng*=dot(ng,V)<0?-1.:1.;
float3 ns=normalize(ng+float3(Bump.xy*.32,0.));
float3 inside=refract(-V,ns,1./max(1.,IOR));
float thick=Sheet.b>.01?Sheet.b*16.:lerp(1.,7.,saturate(Freeze));
return float4(inside,thick/max(.22,-dot(inside,ng)));
""")
pins["Ray"]=ray
pins['Cut']=node('VectorParameter',-1160,2550,parameter_name='Cut',default_value=u.LinearColor(0,0,0,1))
for j,key in enumerate(['Stamp','Previous']+['Site%d'%i for i in range(30)]):
 pins[key]=node('VectorParameter',-1410,3000+175*j,parameter_name=key,default_value=u.LinearColor(0,0,0,1))
project=custom(-570,1730,dict(Ray=ray),"""
float2 uv=GetViewportUV(Parameters);
float3 bottom=GetTranslatedWorldPosition(Parameters)+Ray.xyz*Ray.w;
float4 h=mul(float4(bottom,1.),ResolvedView.TranslatedWorldToClip);
float2 hit=h.xy/max(1.,h.w)*float2(.5,-.5)+.5;
float2 border=min(hit,1.-hit);
return lerp(uv,hit,smoothstep(.001,.034,min(border.x,border.y)));
""",2)
def sample_at(kind,coord,x,y):
 a=node(kind,x,y,input_mode=u.MaterialSceneAttributeInputMode.COORDINATES)
 assert L.connect_material_expressions(coord,'',a,'')
 return a
depth=sample_at('SceneDepth',project,-310,1800)
lookup=custom(-50,1700,dict(HitUV=project,Behind=depth,Front=node('PixelDepth',-310,2010)), """
// Reject samples on characters, exposed shoreline or stones in front of the slab.
return lerp(GetViewportUV(Parameters),HitUV,smoothstep(.01,2.,Behind-Front));
""",2)
lake=sample_at('SceneColor',lookup,175,1650)
c=custom(-530,0,pins,"""
struct IceField {
 float value(float2 i){
  float3 a=frac(i.xyx*float3(.1031,.1030,.0973));
  a+=dot(a,a.yzx+33.33);
  return frac((a.x+a.y)*a.z);
 }
 float sampleField(float2 q){
  float2 i=floor(q),t=frac(q);
  t=t*t*(3.-2.*t);
  return lerp(lerp(value(i),value(i+float2(1,0)),t.x),lerp(value(i+float2(0,1)),value(i+1.),t.x),t.y);
 }
 float crack(float x,float width){
  float aa=max(.001,fwidth(x));
  return (1.-smoothstep(width*.28,width+aa,abs(x)))*saturate(3.*width/aa);
 }
};
IceField field;
float2 p=SurfaceUV.xy*8.90;
float2 q=float2(.82*p.x-.57*p.y,.57*p.x+.82*p.y);
float big=field.sampleField(q*.086);
float mid=field.sampleField(p*.48+big);
float fine=field.sampleField(q*3.7);
float grain=dot(Albedo.rgb,float3(.28,.62,.10));
float n=big*.50+mid*.32+fine*.10+grain*.08;
float bank=smoothstep(.60,.96,Edge.r+.26*(n-.48));
float limit=clamp(.68*(1.-Edge.r)+.48*(n-.25)+.035*Grain.g,.025,.946);
float cover=max(Edge.g,smoothstep(limit,limit+.016,Progress));
float frost=smoothstep(.34,.76,n+.17*bank+.08*Lens.r);
float2 axis=float2(.24,.84);
float2 warp=q+axis*((mid-.5)*.75+(fine-.5)*.14+.056*grain);
float2 op=warp*float2(.134,.36);
// Break up the smooth noise contour into stepped stress planes.
op+=float2(.012,-.008)*(abs(fine-.46)+.38*grain);
float fracture=field.sampleField(op)-.49;
// Follow the bent ray through three depths of the fissure.
float2 shift=Ray.xy*Ray.w*.01;
float2 along=float2(.82*shift.x-.57*shift.y,.57*shift.x+.82*shift.y);
float2 path=along*float2(.134,.36);
float buried=field.sampleField(op+path)-.49;
float middle=field.sampleField(op+path*.48)-.49;
float vein=field.crack(fracture,.0045);
float strata=.65*field.crack(buried,.006)+.45*field.crack(middle,.007);
strata+=.56*saturate(-fracture*buried*210000.);
float2 air=(p+shift*.68)*37.;
float2 cell=floor(air);
float2 pos=frac(air)-.25-.5*float2(field.value(cell),field.value(cell+29.));
float bubble=(1.-smoothstep(.042,.121+fwidth(air.x),length(pos)))*smoothstep(.77,.98,field.value(cell+14.));
bubble*=1.-smoothstep(.11,.52,max(fwidth(air.x),fwidth(air.y)));
float branch=field.crack(field.sampleField(warp.yx*.56)-.53,.005)*saturate(1.-abs(fracture)*9.);
float3 ice=lerp(float3(.018,.062,.086),float3(.225,.395,.46),saturate(.28*mid+.86*frost));
ice=lerp(ice,float3(.74,.835,.87),saturate((grain*.85+.17*Lens.r)*(.52+.63*frost)+.21*bank));
ice+=float3(.46,.65,.71)*(.32*vein+.15*strata+.34*branch)*smoothstep(.04,.38,big);
ice+=bubble*.52;
// Compressed wet ice, pulverized lip and secondary cracks persist after release.
float2 local=p-Cut.xy;
float radial=length(local);
float gap=2.2*(length(float2((local.x-.1262*local.y)/2.38,local.y/2.06))-.966)+.15*(fine-.5)+.1*(grain-.36);
float rubble=field.sampleField(q*11.);
float lip=(1.-smoothstep(.008,.13,abs(gap+.086*(rubble-.5))))*smoothstep(.25,.82,.52*fine+.48*rubble);
float halo=1.-smoothstep(.06,.65,abs(gap));
// Resolve the closest two cell centres only within a loaded footprint.
// The exact bisector distance is independent of the cell size.
float2 activeDelta=p-Stamp.xy;
float2 oldDelta=p-Previous.xy;
float2 delta=activeDelta;
float load=Stamp.z;
if(Previous.z>0 && (load<=0 || dot(oldDelta,oldDelta)<dot(delta,delta))){
 delta=oldDelta;load=Previous.z;
}
if(Cut.z>0 && radial<3.16 && (load<=0 || radial<length(delta))){
 delta=local;load=1.;
}
float radius=length(delta);
float stressLines=0.;
float aa=clamp(length(fwidth(p))*.28,.001,.038);
[branch] if(load>.001 && radius<3.18){
 float2 sites[30]={""" + ','.join('Site%d.xy'%j for j in range(30)) + """};
 float2 test=delta+float2(rubble-.5,fine-.5)*.023+float2(.005,-.004)*grain;
 float2 first=0.,second=0.;
 float d1=dot(test,test),d2=999.;
 [unroll] for(int j=0;j<30;++j){
  float2 b=sites[j];
  float dd=dot(test-b,test-b);
  if(dd<d1){d2=d1;second=first;d1=dd;first=b;}
  else if(dd<d2){d2=dd;second=b;}
 }
 float seam=(d2-d1)/max(.001,2.*length(first-second));
 float advance=pow(saturate(load),.74)*2.85+.14*(fine-.5)+.32*(mid-.5);
 float reached=(1.-smoothstep(advance-.12,advance+.06,radius))*smoothstep(.002,.055,load);
 float opened=smoothstep(.05,.96,load);
 float wide=.0026+.006*opened+.003*rubble;
 float bright=(1.-smoothstep(.0,wide+aa,seam))*saturate(wide*2.8/aa);
 float cavity=(1.-smoothstep(.0,.003+aa*.42,seam))*opened;
 float crushed=(1.-smoothstep(.0,.032+aa,seam))*rubble;
 float taper=1.-smoothstep(2.16,2.34+.74*mid,radius);
 float weight=reached*taper*(.27+.73*fine)*(.45+.55*smoothstep(.04,.56,rubble+opened*.42));
 ice*=1.-weight*cavity*.68;
 stressLines=weight*(bright*.78+crushed*.29)*(1.-cavity*.84);
}
ice=ice*(1.-.33*halo*Cut.z)+Cut.z*(lip*(.12+.24*rubble)+.16*halo*grain);
// White microfractures on fresh shard edges.
ice+=Edge.g*smoothstep(.84,.98,Edge.r)*(.048+.20*rubble);
return float4(ice+.62*stressLines+.13*(1.-cover),cover);
""")

def prop(x,k):assert L.connect_material_property(x,'',getattr(u.MaterialProperty,'MP_'+k)),k
cover=node('ComponentMask',65,0,r=False,g=False,b=False,a=True)
assert L.connect_material_expressions(c,'',cover,'')
prop(cover,'OPACITY')
trans=custom(250,830,dict(Frost=c,Ray=ray,V=pins['EyeDir'],Sheet=pins['Edge']),"""
// Beer-Lambert attenuation with high extinction for snow and fracture faces.
float scatter=smoothstep(.115,.53,Frost.g);
float3 sigma=float3(.030,.014,.009)+lerp(.009,.235,scatter*scatter);
float incidence=saturate(abs(V.z));
float reflection=.018+.982*pow(1.-incidence,5.);
return exp(-sigma*Ray.w)*(1.-reflection)*(1.-.32*Sheet.g);
""",3)
ao=custom(215,440,dict(ST=pins['SurfaceUV'],X=pins['ImpactX'],Y=pins['ImpactY'],Contact=param('Contact',2720)), """
float2 d=ST.xy*8.90-float2(X,Y);
return 1.-Contact*(.39*exp(-dot(d,d)*11.)+.18*exp(-dot(d,d)*2.4));
""",1)
prop(custom(520,1250,dict(T=trans,Water=lake,Shade=ao),"return Water.rgb*T*Shade;",3),'EMISSIVE_COLOR')
prop(custom(540,380,dict(T=trans,Frost=c,Shade=ao),"return (1.-T)*Frost.rgb*Shade;",3),'BASE_COLOR')
prop(n,'NORMAL')
prop(custom(490,650,dict(Frost=c),"return .17+.43*smoothstep(.085,.59,Frost.g);",1),'ROUGHNESS')
L.recompile_material(m)
E.save_loaded_asset(m,False)
u.log("shelfQA volume saved")
