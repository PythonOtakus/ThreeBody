import unreal as u,json
src='/Game/FreeSampleAnimationSet/Animations/PullSet/Mannequin/RootMotion/Rope/2H/01/A_Pull_Rope_2H_01_Loop'
u.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(['/Game/FreeSampleAnimationSet'],True)
a=u.load_asset('/Game/Guard/GaitStudio/A_Guard_Haul')
e=u.AnimPoseExtensions
opt=u.AnimPoseEvaluationOptions()
length=a.get_play_length()
import pathlib
s=a.get_editor_property('skeleton')
g=s.get_reference_pose()
bones=[str(b) for b in g.get_bone_names() if str(b).startswith(('spine','head','pelvis','neck','upperarm','lowerarm','hand','clavicle','index','middle','pinky','ring','thumb','foot','ball','thigh','calf')) and 'corrective' not in str(b)]
raw=[]
for k in range(125):
 p=e.get_anim_pose_at_time(a,length*k/125,opt)
 f={}
 for b in bones:
  if b not in e.get_bone_names(p):continue
  def val(space):
   t=e.get_bone_pose(p,b,space)
   return [t.translation.to_tuple(),t.rotation.to_tuple()]
  f[b]=[val(u.AnimPoseSpaces.LOCAL),val(u.AnimPoseSpaces.WORLD)]
 raw.append(f)
pathlib.Path(u.Paths.project_saved_dir(),'Stride','haulraw.json').write_text(json.dumps(raw))
str(len(raw[0]))
