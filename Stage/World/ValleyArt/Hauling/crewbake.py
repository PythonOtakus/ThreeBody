import unreal as u,json
src='/Game/FreeSampleAnimationSet/Animations/PullSet/Mannequin/RootMotion/Rope/2H/01/A_Pull_Rope_2H_01_Loop'
u.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(['/Game/FreeSampleAnimationSet'],True)
a=u.load_asset(src)
e=u.AnimPoseExtensions
opt=u.AnimPoseEvaluationOptions()
length=a.get_play_length()
import pathlib
s=u.load_asset('/Game/Guard/Characters/Guard/SKEL_Guard')
g=s.get_reference_pose()
p=e.get_anim_pose_at_time(a,0,opt)
bones=[str(b) for b in e.get_bone_names(p) if b in g.get_bone_names() and not str(b).startswith(('ik_','root','interaction','center_of_mass'))]
ref={b:g.get_bone_pose(b,u.AnimPoseSpaces.LOCAL).translation.to_tuple() for b in bones}
frames=[]
for k in range(125):
 p=e.get_anim_pose_at_time(a,length*k/125,opt)
 f={}
 for b in bones:
  x=e.get_bone_pose(p,b,u.AnimPoseSpaces.LOCAL)
  t=ref[b] if b!='pelvis' else tuple(v*1.097 for v in x.translation.to_tuple())
  f[b]=(t,x.rotation.to_tuple())
 frames.append(f)
frames.append(frames[0])
tracks={'A_Guard_Haul':frames}
factory=u.AnimSequenceFactory()
factory.set_editor_property('target_skeleton',s)
r=[]
for name,frames in tracks.items():
 d='/Game/Guard/GaitStudio'
 seq=u.load_asset(d+'/'+name) if u.EditorAssetLibrary.does_asset_exist(d+'/'+name) else u.AssetToolsHelpers.get_asset_tools().create_asset(name,d,u.AnimSequence,factory)
 c=seq.get_editor_property('controller')
 n=u.FrameNumber()
 n.set_editor_property('value',len(frames)-1)
 c.open_bracket('Retarget two-handed haul',False)
 try:
  c.remove_all_bone_tracks(False)
  c.set_frame_rate(u.FrameRate(30,1),False)
  c.set_number_of_frames(n,False)
  for b in ['root']+list(frames[0]):
   a=[f.get(b,[[0,0,0],[0,0,0,1]]) for f in frames]
   if not c.add_bone_curve(b,False) or not c.set_bone_track_keys(b,[u.Vector(*v[0]) for v in a],[u.Quat(*v[1]) for v in a],[u.Vector(1,1,1)]*len(a),False):raise ValueError(b)
 finally:c.close_bracket(False)
 r.append((name,u.EditorAssetLibrary.save_loaded_asset(seq,False),seq.get_play_length()))
str(r)

