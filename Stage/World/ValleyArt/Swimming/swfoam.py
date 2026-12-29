import unreal as u,json
E=u.EditorAssetLibrary
L=u.MaterialEditingLibrary
root='/Game/Chaoge/SurfaceNext/Materials/'
def node(k,x,y):return L.create_material_expression(m,k,x,y)
def connect(a,o,b,i):
 if not L.connect_material_expressions(a,o,b,i):raise ValueError(i)
def prop(a,o,p):
 if not L.connect_material_property(a,o,p):raise ValueError(str(p))
m=u.load_asset(root+'M_ShoreWake') if E.does_asset_exist(root+'M_ShoreWake') else E.duplicate_asset(root+'M_ShoreSpray',root+'M_ShoreWake')
L.delete_all_material_expressions(m)
vc=node(u.MaterialExpressionVertexColor,-910,0)
prop(vc,'',u.MaterialProperty.MP_EMISSIVE_COLOR)
sample=node(u.MaterialExpressionTextureSample,-940,300)
sample.set_editor_property('texture',u.load_asset('/Water/Textures/Foam/T_WaterFlow_01_Foam_Tiled'))
c=node(u.MaterialExpressionCustom,-390,280)
c.set_editor_property('output_type',u.CustomMaterialOutputType.CMOT_FLOAT1)
inputs=[]
for key in ['Foam','Fade','Coord']:
 v=u.CustomInput()
 v.set_editor_property('input_name',key)
 inputs.append(v)
c.set_editor_property('inputs',inputs)
c.set_editor_property('code','float2 p=(Coord-float2(1024.5,.5))*2.; return Coord.x>=1024. ? Fade*saturate(1.-dot(p,p))*1.45 : saturate(Fade*(.095+1.07*Foam*Foam));')
connect(node(u.MaterialExpressionTextureCoordinate,-920,590),'',c,'Coord')
connect(sample,'R',c,'Foam')
connect(vc,'A',c,'Fade')
prop(c,'',u.MaterialProperty.MP_OPACITY)
L.recompile_material(m)
str((E.save_loaded_asset(m,False),m.get_editor_property('two_sided')) )
