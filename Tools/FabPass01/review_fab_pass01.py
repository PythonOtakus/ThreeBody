# -*- coding: utf-8 -*-
"""Fab Pass01 in-PIE read-only inspection + deterministic camera captures."""
import argparse, hashlib, json, math, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ResidentReview"))
from resident_mcp import ResidentMcpClient, get_pie_world, extract_png_bytes, ensure_dir, iso_now, add_common_args

TS_CAPTURE = "SceneCaptureToolset.SceneCaptureToolset"

_POSITION_AND_SHOOT = r'''
import unreal, json, math

def hit_ground(w, x, y):
    hit = unreal.SystemLibrary.line_trace_single(w, unreal.Vector(x=x,y=y,z=60000), unreal.Vector(x=x,y=y,z=-5000),
        unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True, [], unreal.DrawDebugTrace.NONE, True)
    if hit is None: return 1000.0
    try:
        d = hit.to_dict(); v = d.get('location') or d.get('impact_point')
        if isinstance(v, dict): return float(v['z'])
    except Exception: pass
    return 1000.0

w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None: w = unreal.EditorLevelLibrary.get_game_world()
if w is None: raise RuntimeError('no PIE world')
pc = unreal.GameplayStatics.get_player_controller(w, 0)
hero = unreal.GameplayStatics.get_player_character(w, 0)
mode = '__MODE__'
params = __PARAMS__
info = {}

# find Bo actor & director & niagara actor & rock components
all_actors = unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor)
bo = None; nia = None; director = None
for a in all_actors:
    cn = a.get_class().get_name()
    an = a.get_name()
    if 'BP_Bo_UE_Optimized_Low' in cn or 'BP_Bo_UE_Optimized_Low' in an: bo = a
    if 'NiagaraActor' in cn or 'NiagaraActor' in an: nia = a
    if 'ThreeBodyWorldDirector' in cn: director = a
info['boActor'] = bo.get_name() if bo else None
info['niagaraActor'] = nia.get_name() if nia else None
info['director'] = director.get_name() if director else None

# collect Fab runtime components owned by director
if director:
    comps = director.get_components_by_class(unreal.SceneComponent)
    boxes = [c for c in comps if 'BoxComponent' in c.get_class().get_name()]
    smcs = [c for c in comps if 'StaticMeshComponent' in c.get_class().get_name()]
    fab_smcs = []
    for c in smcs:
        try:
            mesh = c.get_editor_property('static_mesh')
            if mesh and ('Iceland_Environment' in mesh.get_path_name()):
                fab_smcs.append({'comp': c.get_name(), 'mesh': mesh.get_path_name(), 'collision': str(c.get_editor_property('body_instance').get_collision_enabled()) if c.get_editor_property('body_instance') else 'none'})
        except Exception as e: pass
    box_info=[]
    for b in boxes:
        try:
            box_info.append({'name': b.get_name(), 'extent': [round(b.get_unscaled_box_extent().x,1), round(b.get_unscaled_box_extent().y,1), round(b.get_unscaled_box_extent().z,1)],
                'collision': str(b.get_editor_property('body_instance').get_collision_enabled()) if b.get_editor_property('body_instance') else None})
        except Exception as e:
            box_info.append({'name': b.get_name(), 'err': str(e)})
    info['fabStaticMeshes'] = fab_smcs
    info['boxCount'] = len(boxes)
    info['boxes'] = box_info
    info['ismCount'] = len([c for c in comps if 'InstancedStaticMeshComponent' in c.get_class().get_name() and c.get_editor_property('static_mesh') and 'Iceland' in c.get_editor_property('static_mesh').get_path_name()])
if nia:
    ncomps=[]
    for c in nia.get_components_by_class(unreal.SceneComponent):
        d={'name':c.get_name(),'class':c.get_class().get_name(),'visible':bool(c.is_visible())}
        try:
            p=c.get_editor_property('asset')
            d['asset']=p.get_path_name() if p else None
        except Exception: pass
        try: d['paused']=bool(c.get_editor_property('paused')) if c.get_editor_property('paused') is not None else None
        except Exception: pass
        ncomps.append(d)
    info['niagaraComponents']=ncomps
if bo:
    bo_comps=[]
    for c in bo.get_components_by_class(unreal.SceneComponent):
        d={'name':c.get_name(),'class':c.get_class().get_name(),'visible':bool(c.is_visible())}
        cn=c.get_class().get_name()
        if 'Groom' in cn:
            try: d['hair_len_scale']=float(c.get_editor_property('hair_length_scale'))
            except Exception: pass
            try: d['hair_len_enabled']=bool(c.get_is_hair_length_scale_enabled())
            except Exception: pass
            try:
                ga=c.get_editor_property('groom_asset'); d['groom_asset']=ga.get_path_name() if ga else None
            except Exception: pass
        if 'SkeletalMesh' in cn:
            try:
                sm=c.get_editor_property('skeletal_mesh_asset'); d['mesh']=sm.get_path_name() if sm else None
            except Exception: pass
            try: d['forced_lod']=int(c.get_editor_property('forced_lod_model'))
            except Exception: pass
        if 'ProceduralMesh' in cn:
            try: d['materials']=[c.get_material(i).get_path_name() for i in range(c.get_num_sections()) if c.get_material(i)]
            except Exception: pass
        bo_comps.append(d)
    info['boComponents']=bo_comps
    try:
        loc=bo.get_actor_location(); rot=bo.get_actor_rotation()
        info['boWorldLocation']=[round(loc.x,1),round(loc.y,1),round(loc.z,1)]
        info['boWorldRotation']=[round(rot.pitch,2),round(rot.yaw,2),round(rot.roll,2)]
    except Exception: pass

# camera positioning modes
if pc is not None and hero is not None:
    if mode == 'bo_front':
        # put hero in front of Bo and aim at Bo
        bx,by,bz = params['bo_xyz']
        dx,dy = params['look_dx'], params['look_dy']
        hx,hy = bx + dx, by + dy
        hz = hit_ground(w,hx,hy) + 92.0
        hero.set_actor_location(unreal.Vector(x=hx,y=hy,z=hz),False,True)
        hero.set_actor_rotation(unreal.Rotator(pitch=0,yaw=math.degrees(math.atan2(by-hy,bx-hx)),roll=0),True)
        pc.set_control_rotation(unreal.Rotator(pitch=params.get('pitch',-4.0), yaw=math.degrees(math.atan2(by-hy,bx-hx)), roll=0))
    elif mode == 'hero_xyz':
        hx,hy = params['hero_xy']; yaw=params['yaw']; pitch=params.get('pitch',-8.0)
        hz = hit_ground(w,hx,hy) + 92.0
        hero.set_actor_location(unreal.Vector(x=hx,y=hy,z=hz),False,True)
        hero.set_actor_rotation(unreal.Rotator(pitch=0,yaw=yaw,roll=0),True)
        pc.set_control_rotation(unreal.Rotator(pitch=pitch,yaw=yaw,roll=0))
    elif mode == 'decoupled':
        # hero actor keeps actor_yaw (controls companion follow target); camera control uses cam_yaw
        hx,hy = params['hero_xy']; ayaw=params['actor_yaw']; cyaw=params['cam_yaw']; pitch=params.get('pitch',-8.0)
        hz = hit_ground(w,hx,hy) + 92.0
        hero.set_actor_location(unreal.Vector(x=hx,y=hy,z=hz),False,True)
        hero.set_actor_rotation(unreal.Rotator(pitch=0,yaw=ayaw,roll=0),True)
        pc.set_control_rotation(unreal.Rotator(pitch=pitch,yaw=cyaw,roll=0))
    elif mode == 'cam_only':
        pc.set_control_rotation(unreal.Rotator(pitch=params.get('pitch',-6.0), yaw=params['cam_yaw'], roll=0))
    elif mode == 'bo_close':
        bx,by = params['bo_xy']; dx,dy = params['offset_xy']; pitch=params.get('pitch',-3.0); yaw=params.get('yaw', None)
        hx,hy = bx+dx, by+dy
        hz = hit_ground(w,hx,hy) + 92.0
        if yaw is None: yaw = math.degrees(math.atan2(by-hy, bx-hx)) + params.get('yaw_offset', 0.0)
        if params.get('arm_cm'):
            try:
                for sc in hero.get_components_by_class(unreal.SpringArmComponent):
                    sc.set_editor_property('target_arm_length', float(params['arm_cm']))
            except Exception as e:
                info['arm_err'] = str(e)
        hero.set_actor_location(unreal.Vector(x=hx,y=hy,z=hz),False,True)
        hero.set_actor_rotation(unreal.Rotator(pitch=0,yaw=yaw,roll=0),True)
        pc.set_control_rotation(unreal.Rotator(pitch=pitch,yaw=yaw,roll=0))
    elif mode == 'hold':
        pass
    loc=hero.get_actor_location(); cr=pc.get_control_rotation()
    info['heroLocation']=[round(loc.x,1),round(loc.y,1),round(loc.z,1)]
    info['controlYaw']=round(cr.yaw,2)
json.dumps(info, ensure_ascii=False)
'''

_READ_CONFIG = r'''
import unreal, json
w=unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
pc=unreal.GameplayStatics.get_player_controller(w,0); hero=unreal.GameplayStatics.get_player_character(w,0)
if pc is None or hero is None: raise RuntimeError('no PIE')
# Bo actor lookup
bo=None
for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor):
    if 'BP_Bo_UE_Optimized_Low' in a.get_class().get_name() or 'BP_Bo_UE_Optimized_Low' in a.get_name(): bo=a
out={'boActor':bo.get_name() if bo else None}
if bo:
    l=bo.get_actor_location(); r=bo.get_actor_rotation(); out['boLoc']=[round(l.x,1),round(l.y,1),round(l.z,1)]; out['boRot']=[round(r.pitch,2),round(r.yaw,2),round(r.roll,2)]
hl=hero.get_actor_location(); out['heroLoc']=[round(hl.x,1),round(hl.y,1),round(hl.z,1)]
json.dumps(out, ensure_ascii=False)
'''


def py(client, code):
    r = client.execute_python(code)
    if isinstance(r, dict) and set(r.keys()) == {"returnValue"}:
        r = r["returnValue"]
    if isinstance(r, str):
        try: return json.loads(r)
        except Exception: return r
    return r


def capture(client, ref, path):
    raw = client.call_toolset_raw(TS_CAPTURE, "CaptureGameViewport", {"world": {"refPath": ref}, "maxResolution": 1280})
    png = extract_png_bytes(raw)
    path.write_bytes(png)
    return {"file": str(path), "bytes": len(png), "sha256": hashlib.sha256(png).hexdigest()}


def main():
    ap = argparse.ArgumentParser()
    add_common_args(ap)
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--mode", default="inspect")
    ap.add_argument("--params", default="{}")
    ap.add_argument("--params-file", default="")
    ap.add_argument("--shot", default="")
    ap.add_argument("--settle", type=float, default=1.2)
    a = ap.parse_args()
    params_text = Path(a.params_file).read_text(encoding="utf-8") if a.params_file else a.params
    client = ResidentMcpClient(a.url, a.expected_pid, max(a.timeout, 60)).connect()
    if not client.is_pie_running():
        print("REFUSED: no PIE", file=sys.stderr); return 2
    pie = get_pie_world(client); ref = pie["world"]["refPath"]
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = ensure_dir(Path(a.out_dir) if a.out_dir else Path(__file__).resolve().parents[2] / "Saved" / "ResidentReview" / ("fab_pass01_" + stamp))
    if a.mode == "inspect":
        code = _READ_CONFIG
    else:
        params_py = json.dumps(json.loads(params_text), ensure_ascii=False)
        code = _POSITION_AND_SHOOT.replace("__MODE__", a.mode).replace("__PARAMS__", params_py)
    info = py(client, code)
    if a.mode != "inspect" and a.mode not in ("hold",):
        time.sleep(max(0.0, a.settle))
        info["afterSettle"] = py(client, _READ_CONFIG)
    if a.shot:
        info["screenshot"] = capture(client, ref, out_dir / a.shot)
    (out_dir / ("result_%s_%s.json" % (a.mode, stamp))).write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(info, ensure_ascii=False, indent=2))
    print("OUT_DIR", out_dir)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
