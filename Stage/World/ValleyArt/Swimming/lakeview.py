import unreal as u,json
E=u.EditorAssetLibrary
L=u.MaterialEditingLibrary
root='/Game/Chaoge/SurfaceNext/Materials'
name='M_LakeSubmerged'
m=u.load_asset(root+'/'+name) if E.does_asset_exist(root+'/'+name) else u.AssetToolsHelpers.get_asset_tools().create_asset(name,root,u.Material,u.MaterialFactoryNew())
L.delete_all_material_expressions(m)
m.set_editor_property('material_domain',u.MaterialDomain.MD_POST_PROCESS)
m.set_editor_property('blendable_location',u.BlendableLocation.BL_SCENE_COLOR_AFTER_TONEMAPPING)
def node(n,y,**props):
 x=L.create_material_expression(m,getattr(u,'MaterialExpression'+n),-980,y)
 for k,v in props.items():x.set_editor_property(k,v)
 return x
lake=node('VectorParameter',0,parameter_name='Lake',default_value=u.LinearColor(34,-66,26,-.06))
pins={'Basin':(lake,''),'Turn':(lake,'A'),'Axes':(node('VectorParameter',230,parameter_name='Axes',default_value=u.LinearColor(94,42,0,0)),''),'Eye':(node('CameraPositionWS',460),''),'HitPos':(node('WorldPosition',640),''),'Image':(node('SceneTexture',840,scene_texture_id=u.SceneTextureId.PPI_POST_PROCESS_INPUT0),''),'Clock':(node('Time',1100),''),'Waves':(node('TextureObject',1260,texture=u.load_asset('/Water/Textures/Normals/T_Water_TilingNormal_Waves_02'),sampler_type=u.MaterialSamplerType.SAMPLERTYPE_NORMAL),'')}
c=L.create_material_expression(m,u.MaterialExpressionCustom,-360,400)
c.set_editor_property('output_type',u.CustomMaterialOutputType.CMOT_FLOAT3)
inputs=[]
for k in pins:
 v=u.CustomInput()
 v.set_editor_property('input_name',k)
 inputs.append(v)
c.set_editor_property('inputs',inputs)
c.set_editor_property('code',"""float3 cam=Eye.xyz*.01;
float h=Basin.z-cam.z;
float2 d=cam.xy-Basin.xy;
float2 uv=float2(dot(d,float2(cos(Turn),-sin(Turn))),dot(d,float2(sin(Turn),cos(Turn))))/Axes.xy;
float a=atan2(uv.y,uv.x);
float rim=1.+.085*sin(3.*a+.7+Basin.x*.01)+.045*sin(5.*a+1.9)+.028*sin(2.*a-.6);
float fade=smoothstep(0.,.095,h)*(1.-smoothstep(.98,1.02,length(uv)/rim));
if(fade<=0.)return Image.rgb;
float3 ray=(HitPos.xyz-Eye.xyz)*.01;
float dist=max(.001,length(ray));
float3 v=ray/dist;
float plane=h/max(.0001,v.z);
float path=min(dist,plane);
float3 base=Image.rgb;
if(v.z>0. && plane<dist){
 float2 q=cam.xy+v.xy*plane;
 float2 n=Texture2DSampleLevel(Waves,WavesSampler,q*.27+Clock*float2(.026,.013),0).rg*2.-1.;
 n+=.48*(Texture2DSampleLevel(Waves,WavesSampler,q.yx*.71-Clock*float2(.04,.021),1).rg*2.-1.);
 float t=saturate(dot(v,normalize(float3(n*.36,1.))));
 float window=smoothstep(.615,.72,t);
 float3 reflected=lerp(float3(.018,.105,.125),float3(.13,.38,.39),t);
 base=lerp(reflected,base*float3(.66,.9,.97)+float3(.07,.14,.16),lerp(.36*exp(-.8*(dist-plane)),1.,window));
 base+=float3(.24,.38,.39)*pow(t,14.)+.045*n.y;
}
float3 trans=exp(-float3(.35,.165,.125)*path);
float3 haze=lerp(float3(.015,.10,.124),float3(.048,.245,.287),saturate(.52+v.z*.55))*exp(-.12*h);
return lerp(Image.rgb,base*trans+haze*(1.-trans),fade);""")
for k,(x,o) in pins.items():
 if not L.connect_material_expressions(x,o,c,k):raise ValueError(k)
assert L.connect_material_property(c,'',u.MaterialProperty.MP_EMISSIVE_COLOR)
L.recompile_material(m)
str(E.save_loaded_asset(m,False))
