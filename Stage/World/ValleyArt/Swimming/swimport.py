import unreal as u,json
import pathlib
s=u.load_asset('/Game/Guard/Characters/Guard/SKEL_Guard')
tracks=json.loads(pathlib.Path('E:/Projects/ThreeBody/Saved/Stride/swimtracks.json').read_text())
factory=u.AnimSequenceFactory()
factory.set_editor_property('target_skeleton',s)
r=[]
for name,frames in tracks.items():
 d='/Game/Guard/GaitStudio'
 seq=u.load_asset(d+'/'+name) if u.EditorAssetLibrary.does_asset_exist(d+'/'+name) else u.AssetToolsHelpers.get_asset_tools().create_asset(name,d,u.AnimSequence,factory)
 c=seq.get_editor_property('controller')
 n=u.FrameNumber()
 n.set_editor_property('value',len(frames)-1)
 c.open_bracket('Retarget swim',False)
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
