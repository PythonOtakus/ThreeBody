import unreal as u,json
w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world()
h=u.GameplayStatics.get_player_character(w,0)
a=next(a for a in u.GameplayStatics.get_all_actors_of_class(w,u.Actor) if a.get_class().get_name()=='ThreeBodyWorldDirector')
groups=[c for c in a.get_components_by_class(u.HierarchicalInstancedStaticMeshComponent) if c.component_has_tag('ChaogeRouteArt')]
def center(c,i):
 return c.get_instance_transform(i,True).transform_location(c.static_mesh.get_bounds().origin)
parts={x.get_name():x for x in a.get_components_by_class(u.SkeletalMeshComponent) if x.get_name().startswith("Crew_")}
links={x.get_name():x for x in a.get_components_by_class(u.StaticMeshComponent) if x.get_name().startswith(('PA_Rope','CrewGrip'))}
def evaluate(s):
 segs=[]
 allowed=[f"PA_RopeA_{s:02d}"]+[f"PA_RopeB_{4*s+i+1:02d}" for i in range(4)]+[f"CrewGrip_{s}_{i}" for i in range(4)]
 for name in allowed:
  link=links[name]
  if not link.is_visible():continue
  bnd=link.static_mesh.get_bounds()
  mid=link.get_world_transform().transform_location(bnd.origin)
  half=link.get_up_vector()*link.get_world_scale().z*bnd.box_extent.z
  segs.append((mid-half,mid+half))
 def gap(p,a,b):
  d=b-a
  return (p-(a+d*max(0.,min(1.,(p-a).dot(d)/max(d.length_squared(),.01))))).length()
 def dist(p):return min(gap(p,x,y) for x,y in segs)
 crew=[parts[f'Crew_{s}_{i}_Body'] for i in range(4)]
 return [s,len(segs),round(max(dist((b.get_socket_location('middle_01_'+k)+b.get_socket_location('middle_03_'+k))*.5) for b in crew for k in ['l','r']),2),round(min(dist(b.get_socket_location(n)) for b in crew for n in ['pelvis','spine_01','spine_02','spine_03','spine_04','spine_05']),2),sum(1 for b in crew if 'ALWAYS' in str(b.get_editor_property("visibility_based_anim_tick_option")))]
str([evaluate(s) for s in range(7)])
