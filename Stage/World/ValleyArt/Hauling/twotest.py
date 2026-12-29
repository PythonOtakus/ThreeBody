import unreal as u,json
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
h=u.GameplayStatics.get_player_character(w,0)
a=next(a for a in u.GameplayStatics.get_all_actors_of_class(w,u.Actor) if a.get_class().get_name()=='ThreeBodyWorldDirector')
groups=[c for c in a.get_components_by_class(u.HierarchicalInstancedStaticMeshComponent) if c.component_has_tag('ChaogeRouteArt')]
def center(c,i):
 return c.get_instance_transform(i,True).transform_location(c.static_mesh.get_bounds().origin)
parts={x.get_name():x for x in a.get_components_by_class(u.SkeletalMeshComponent) if x.get_name().startswith("Crew_")}
links={x.get_name():x for x in a.get_components_by_class(u.StaticMeshComponent) if x.get_name().startswith(('PA_Rope','CrewGrip'))}
import pathlib
def run():
 crew=[(parts[f'Crew_0_{i}_Body'],parts[f'Crew_0_{i}_Face'],links[f'PA_RopeB_{i+1:02d}']) for i in range(4)]
 u.GameplayStatics.set_global_time_dilation(w,.14)
 allowed=["PA_RopeA_00"]+[f"PA_RopeB_{i+1:02d}" for i in range(4)]+[f"CrewGrip_0_{i}" for i in range(4)]
 start=u.GameplayStatics.get_time_seconds(w)
 data=[]
 def tick(dt):
  t=u.GameplayStatics.get_time_seconds(w)-start
  row=[]
  segs=[]
  for name,link in links.items():
   if not link.is_visible() or name not in allowed:continue
   bnd=link.static_mesh.get_bounds()
   mid=link.get_world_transform().transform_location(bnd.origin)
   half=link.get_up_vector()*link.get_world_scale().z*bnd.box_extent.z
   segs.append((mid-half,mid+half))
  def gap(p,a,b):
   d=b-a
   return (p-(a+d*max(0.,min(1.,(p-a).dot(d)/max(d.length_squared(),.01))))).length()
  for i,(b,h,link) in enumerate(crew):
   head=b.get_socket_location('head')
   hands=[(b.get_socket_location('middle_01_'+k)+b.get_socket_location('middle_03_'+k))*.5 for k in ['l','r']]
   row.append([round(b.get_position(),3),round((head-h.get_socket_location('head')).length(),3),round(head.z,1),*[round(min(gap(p,x,y) for x,y in segs),2) for p in hands],round(min(gap(b.get_socket_location(n),x,y) for n in ['pelvis','spine_01','spine_02','spine_03','spine_04','spine_05'] for x,y in segs),2)])
  data.append([t,row])
  if t<5.35:return
  u.GameplayStatics.set_global_time_dilation(w,1.)
  u.unregister_slate_post_tick_callback(cb)
  pathlib.Path(u.Paths.project_saved_dir(),'Stride','gripcycle.json').write_text(json.dumps(data))
 cb=u.register_slate_post_tick_callback(tick)
run()
