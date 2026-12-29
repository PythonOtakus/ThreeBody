"""Run through the resident UE Python editor. Only owns the two frost materials."""
import unreal as u
lib=u.MaterialEditingLibrary
e=u.EditorAssetLibrary
dest='/Game/Chaoge/SurfaceNext/Materials'
def create(name,sky):
    path=dest+'/'+name
    mat=u.find_object(None,path+"."+name) or (e.load_asset(path) if e.does_asset_exist(path) else u.AssetToolsHelpers.get_asset_tools().create_asset(name,dest,u.Material,u.MaterialFactoryNew()))
    lib.delete_all_material_expressions(mat)
    mat.set_editor_property('blend_mode',u.BlendMode.BLEND_TRANSLUCENT)
    mat.set_editor_property('shading_model',u.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property('two_sided',True)
    if sky: mat.set_editor_property('use_translucency_vertex_fog',False)
    def node(t,x,y):return lib.create_material_expression(mat,t,x,y)
    def scalar(name,value,y):
        a=node(u.MaterialExpressionScalarParameter,-970,y)
        a.set_editor_property('parameter_name',name)
        a.set_editor_property('default_value',value)
        return a
    def tex(path,y):
        t=node(u.MaterialExpressionTextureObject,-970,y)
        t.set_editor_property('texture',e.load_asset(path))
        return t
    def custom(inputs,code,typ,y):
        c=node(u.MaterialExpressionCustom,-480,y)
        args=[]
        for k in inputs:
            arg=u.CustomInput()
            arg.set_editor_property('input_name',k)
            args.append(arg)
        c.set_editor_property('inputs',args)
        c.set_editor_property('code',code)
        c.set_editor_property('output_type',typ)
        for k,v in inputs.items():assert lib.connect_material_expressions(v,'',c,k)
        return c
    if sky:
        opacity=scalar('Coverage',0,500)
        inputs=dict(Eye=node(u.MaterialExpressionCameraVectorWS,-970,0),Stars=tex('/Engine/EngineSky/T_Sky_Stars',140),Veil=tex('/Engine/EngineSky/T_Sky_Clouds_M',300),Night=scalar('Night',0,700))
        colour=custom(inputs,"""
float3 v=-normalize(Eye);
float h=saturate(v.z);
float2 uv=v.xy/(1.+h);
float3 s=Texture2DSample(Stars,StarsSampler,uv*6.3).rgb;
float cloud=Texture2DSample(Veil,VeilSampler,uv*.61+.34).r;
// Keep the box bearing. The pass looks further east, along the low saddle.
float2 az=v.xy*rsqrt(max(dot(v.xy,v.xy),1e-6));
float facing=saturate(dot(az,float2(.922,-.387)));
float saddle=saturate(dot(az,float2(.9695,-.2452)));
float wisps=Texture2DSample(Veil,VeilSampler,uv*float2(1.8,1.4)+h*float2(2.,4.)).r;
float rise=.085+.009*cloud+.004*wisps;
float offset=abs(h-rise);
float seam=exp2(-offset*156.)*pow(facing,52.);
float halo=exp2(-abs(h-rise-.014)*37.)*pow(saddle,28.);
float fall=exp(-h*8.);
float3 sky=lerp(float3(.0006,.002,.009),float3(.056,.131,.27),fall);
sky*=.69+.39*cloud+.18*wisps;
sky*=lerp(1.,.24,Night);
float3 glow=float3(.45,.48,.52)*seam+float3(.15,.23,.35)*halo;
sky+=glow*(.58+.42*cloud)*lerp(1.,.035,Night);
float visibility=smoothstep(.085,.29,h)*(.95-.43*cloud);
return sky+pow(saturate(s),1.55)*lerp(1.34,1.68,Night)*visibility;
""",u.CustomMaterialOutputType.CMOT_FLOAT3,0)
    else:
        colour=node(u.MaterialExpressionConstant3Vector,-400,-300)
        colour.set_editor_property('constant',u.LinearColor(.34,.46,.62,1))
        inputs=dict(Tex=node(u.MaterialExpressionTextureCoordinate,-970,0),Age=scalar('Age',0,180),Density=scalar('Density',0,350),Dust=tex('/Game/Vefects/Free_Fire/Shared/Textures/T_VFX_Dust_01',520))
        opacity=custom(inputs,"""
float2 d=Tex-.5;
float edge=saturate(1.-dot(d,d)*4.);
float cloud=Texture2DSample(Dust,DustSampler,Tex*.75+float2(.23-.21*Age,.1)).r;
return saturate(Density*edge*edge*(.13+.85*cloud)*exp(-abs(d.y)*4.));
""",u.CustomMaterialOutputType.CMOT_FLOAT1,0)
    lib.connect_material_property(colour,'',u.MaterialProperty.MP_EMISSIVE_COLOR)
    lib.connect_material_property(opacity,'',u.MaterialProperty.MP_OPACITY)
    lib.recompile_material(mat)
    e.save_loaded_asset(mat,False)
if __name__ == '__main__':
    create('M_FrostFirmament',True)
    create('M_FrostSpindrift',False)

