import unreal as u,json
import pathlib
p=u.load_asset('/Game/Guard/Characters/Guard/SKEL_Guard').get_reference_pose()
out={}
for n in p.get_bone_names():
 t=p.get_bone_pose(n,u.AnimPoseSpaces.WORLD)
 out[str(n)]=[t.translation.to_tuple(),t.rotation.to_tuple()]
pathlib.Path('E:/Projects/ThreeBody/Saved/Stride/guardref.json').write_text(json.dumps(out))
str([(n,out[n][0]) for n in ['pelvis','head','hand_l','foot_r','ball_r','upperarm_l']])
