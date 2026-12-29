import unreal as u,json
import pathlib
base=pathlib.Path('E:/Projects/ThreeBody')
root='/Game/Chaoge/SurfaceNext/'
e=u.EditorAssetLibrary
at=u.AssetToolsHelpers.get_asset_tools()
me=u.MaterialEditingLibrary
se=u.get_editor_subsystem(u.StaticMeshEditorSubsystem)
def imp(f,folder):
 path=root+folder+'/'+f.stem
 if f.name=="SM_CrewWrap.fbx":
  t=u.AssetImportTask()
  t.filename=str(f)
  t.destination_path=root+folder
  t.automated=True
  t.replace_existing=True
  t.save=True
  if f.suffix=='.fbx':
   opt=u.FbxImportUI()
   opt.import_materials=False
   opt.import_textures=False
   opt.import_as_skeletal=False
   opt.static_mesh_import_data.set_editor_property('combine_meshes',True)
   opt.static_mesh_import_data.set_editor_property('auto_generate_collision',False)
   t.options=opt
  at.import_asset_tasks([t])
 a=e.load_asset(path)
 if not a:raise ValueError(path)
 return a
m=imp(base/'Stage/World/ValleyArt/SM_CrewWrap.fbx','Meshes')
m.set_material(0,u.load_asset(root+'Materials/M_ValleyDarkHide'))
e.save_loaded_asset(m,False)
str((m.get_bounds().origin,m.get_bounds().box_extent))
