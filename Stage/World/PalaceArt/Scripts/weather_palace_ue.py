"""Run in UE Python after palace import. Preserve authored UVs, normal and roughness."""
import unreal as u

M = u.MaterialEditingLibrary
E = u.EditorAssetLibrary
BASE = u.MaterialProperty.MP_BASE_COLOR
TAG = 'Chaoge masonry weathering'
CODE = """
float3 p = Pcm * 0.01;
float2 uv = float2(dot(p.xy,float2(.79,.61)), p.z+.12*p.x-.17*p.y);
float3 dust = Texture2DSample(Stone,StoneSampler,uv/float2(29.,43.)).rgb;
float3 run = Texture2DSample(Stone,StoneSampler,(uv+float2(13.,7.))/float2(5.7,24.)).rgb;
float d = dot(dust,float3(.30,.59,.11));
float r = dot(run,float3(.30,.59,.11));
float damp = 1.-smoothstep(37.4,42.8+4.*r,p.z);
// Stagger courses in the palace frame. Keep the scan continuous across seams.
float2 plan = p.xy - float2(661.5,-151.9);
float2 local = float2(dot(plan,float2(.96818,.25024)),dot(plan,float2(.25024,-.96818)));
float course = floor((p.z-37.6)/.94);
float2 cell = floor(local/float2(2.95,3.1) + .5*frac(course*.5));
float3 hash = frac(float3(cell,course)*float3(.1031,.1030,.0973));
hash += dot(hash,hash.yzx+33.33);
float mineral = frac((hash.x+hash.y)*hash.z);
float oxide = smoothstep(.065,.31,d*.68+r*.32);
float3 patina = lerp(float3(.54,.59,.64),float3(1.04,.94,.82),oxide);
float3 rock = BlockRGB*patina*lerp(.83,1.14,smoothstep(.06,.42,r));
float luma = dot(rock,float3(.3,.59,.11));
float3 shale = lerp(rock,luma.xxx,.30)*lerp(.78,1.21,mineral);
shale = lerp(shale,shale*float3(.66,.73,.74),damp);
float wash = smoothstep(.19,.42,r)*smoothstep(.09,.34,d);
return shale + wash*float3(.024,.020,.015);
"""

def weather(name):
    mat = E.load_asset('/Game/Chaoge/PalaceArt/Materials/M_Palace_' + name)
    old = M.get_material_property_input_node(mat, BASE)
    if isinstance(old, u.MaterialExpressionCustom) and old.get_editor_property('desc') == TAG:
        node = old
    else:
        assert isinstance(old, u.MaterialExpressionTextureSample), name
        tex = E.load_asset('/Game/Chaoge/PalaceArt/Textures/T_Palace_Outcrop_BC')
        assert tex
        pos = M.create_material_expression(mat,u.MaterialExpressionWorldPosition,-850,570)
        scan = M.create_material_expression(mat,u.MaterialExpressionTextureObject,-850,810)
        scan.set_editor_property('texture',tex)
        node = M.create_material_expression(mat,u.MaterialExpressionCustom,-360,420)
        node.set_editor_property('desc',TAG)
        node.set_editor_property('output_type',u.CustomMaterialOutputType.CMOT_FLOAT3)
        for key,src,out in [('BlockRGB',old,'RGB'),('Stone',scan,''),('Pcm',pos,'')]:
            M.add_custom_input(node,key)
            if not M.connect_material_expressions(src,out,node,key):
                raise RuntimeError(key)
    node.set_editor_property('code',CODE)
    if not M.connect_material_property(node,'',BASE):
        raise RuntimeError(name)
    # Retain full scan detail around the entrance, suppress the distant diagonal repeat.
    prop = u.MaterialProperty.MP_NORMAL
    normal = M.get_material_property_input_node(mat,prop)
    if isinstance(normal,u.MaterialExpressionTextureSample):
        fade = M.create_material_expression(mat,u.MaterialExpressionCustom,-340,1060)
        fade.set_editor_property('desc',TAG+' normal')
        fade.set_editor_property('output_type',u.CustomMaterialOutputType.CMOT_FLOAT3)
        depth = M.create_material_expression(mat,u.MaterialExpressionPixelDepth,-800,1160)
        for key,src,out in [('ScanNormal',normal,'RGB'),('DepthCm',depth,'')]:
            M.add_custom_input(fade,key)
            if not M.connect_material_expressions(src,out,fade,key):
                raise RuntimeError(key)
    else:
        assert normal.get_editor_property('desc') == TAG+' normal'
        fade = normal
    fade.set_editor_property('code',
        'float w = 1.0 - 0.82*smoothstep(2400.,13500.,DepthCm);'
        'return normalize(float3(ScanNormal.xy*w,max(0.12,ScanNormal.z)));')
    if not M.connect_material_property(fade,'',prop):
        raise RuntimeError('Normal output')
    M.recompile_material(mat)
    if not E.save_loaded_asset(mat,False):
        raise RuntimeError('Save failed ' + name)
    u.log('Weathered palace ' + name)

for slot in ['Core','Basalt']:
    weather(slot)
