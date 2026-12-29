# -*- coding: utf-8 -*-
"""ThreeBody FabScene UE 5.9 编辑器内 Python 工具（需在已打开的常驻编辑器内执行）。

设计边界：
- 地图 /Engine/Maps/Entry 的世界完全由 C++ 在 PIE 运行时生成；本工具只在 PIE 游戏世界内生成临时（transient）视觉 Actor。
- 不保存/不新建/不删除任何资产或关卡，不修改工程源码/配置，不启动 UE、不联网、不读凭据。
- 所有生成 Actor 都带 FabSceneManaged_v1 标签，可实现幂等 apply 与 rollback；状态只写 Saved/FabScene/fab_scene_state.json。
- 石组/营火全部关闭碰撞、重叠事件与投影；预算（实例数/贴图/三角面/火系统数）严格按 fab_scene_manifest.json 校验。

在 UE 编辑器 Python（含官方本机 MCP 的 execute_python）里可这样调用：
    import runpy
    m = runpy.run_path(r"E:\\Projects\\ThreeBody\\Tools\\FabScene\\fab_scene_ue.py", run_name="fab_scene_ue")
    print(m["run_command"]("status"))
    print(m["run_command"]("probe"))
    print(m["run_command"]("apply", campfire_state="auto"))
    print(m["run_command"]("rollback"))

也可在编辑器 Python 命令行直接运行：
    py E:\\Projects\\ThreeBody\\Tools\\FabScene\\fab_scene_ue.py --command status
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import datetime as dt
import json
import pathlib
import traceback

try:
    import unreal  # type: ignore
except Exception:  # 离线编译/验证环境
    unreal = None


# ---------------------------------------------------------------------------
# 引导 / 基础工具
# ---------------------------------------------------------------------------
def _script_dir() -> pathlib.Path:
    try:
        here = pathlib.Path(__file__).resolve().parent
        if (here / "fab_scene_core.py").is_file():
            return here
    except Exception:
        pass
    if unreal is not None:
        try:
            here = pathlib.Path(unreal.Paths.project_dir()).resolve() / "Tools" / "FabScene"
            if (here / "fab_scene_core.py").is_file():
                return here
        except Exception:
            pass
    raise RuntimeError("无法定位 Tools/FabScene（请通过项目内绝对路径运行本脚本）")


def _load_core():
    here = _script_dir()
    if str(here) not in sys.path:
        sys.path.insert(0, str(here))
    import fab_scene_core as core  # noqa: E402

    return core


def _project_root(core) -> pathlib.Path:
    if unreal is not None:
        try:
            p = pathlib.Path(unreal.Paths.project_dir()).resolve()
            if (p / "ThreeBody.uproject").is_file() and core.manifest_path(p).is_file():
                return p
        except Exception:
            pass
    return core.find_project_root(_script_dir())


def _require_unreal():
    if unreal is None:
        raise RuntimeError("当前不在 UE 编辑器 Python 环境（unreal 模块不可用）")
    return unreal


def _now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _log(msg):
    text = "[FabScene] " + str(msg)
    if unreal is not None:
        try:
            unreal.log(text)
            return
        except Exception:
            pass
    print(text)


def _warn(msg):
    text = "[FabScene][WARN] " + str(msg)
    if unreal is not None:
        try:
            unreal.log_warning(text)
            return
        except Exception:
            pass
    print(text)


def _state_path(root, core) -> pathlib.Path:
    return core.ensure_safe_state_path(root, core.state_file_path(root))


def _read_state(root, core):
    try:
        path = _state_path(root, core)
        if path.is_file():
            return core.load_json(path)
    except Exception as exc:
        _warn("读取状态文件失败: %r" % (exc,))
    return {}


def _write_state(root, core, payload):
    path = _state_path(root, core)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _clear_state(root, core) -> bool:
    path = _state_path(root, core)
    if path.is_file():
        path.unlink()
        return True
    return False


def _get_game_world():
    ue = _require_unreal()
    sub = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
    if not sub:
        return None
    return sub.get_game_world()


def _world_path(world):
    if not world:
        return None
    try:
        return str(world.get_path_name())
    except Exception:
        return "<unknown-world>"


def _set_tags(ue, actor, tags):
    names = [ue.Name(str(t)) for t in tags]
    try:
        actor.set_editor_property("tags", names)
        return
    except Exception:
        pass
    try:
        actor.tags = names
        return
    except Exception:
        pass
    raise RuntimeError("无法为 Actor 设置 FabScene 管理标签")


def _make_transform(ue, loc, yaw_deg, scale_vec):
    loc_v = ue.Vector(x=float(loc[0]), y=float(loc[1]), z=float(loc[2]))
    rot = ue.Rotator(pitch=0.0, yaw=float(yaw_deg), roll=0.0)
    scl = ue.Vector(x=float(scale_vec[0]), y=float(scale_vec[1]), z=float(scale_vec[2]))
    # FTransform 字段在不同 UE Python 版本可能以 location/scale 或 translation/scale3d 暴露；逐级兼容。
    for loc_name, scl_name in (("location", "scale"), ("translation", "scale3d"), ("Translation", "Scale3D")):
        try:
            return ue.Transform(**{loc_name: loc_v, "rotation": rot, scl_name: scl})
        except Exception:
            pass
        try:
            t = ue.Transform()
            t.set_editor_property(loc_name, loc_v)
            t.set_editor_property("rotation", rot)
            t.set_editor_property(scl_name, scl)
            return t
        except Exception:
            pass
    raise RuntimeError("无法构造 unreal.Transform")


def _material_slot_count(comp, mesh) -> int:
    try:
        return max(1, int(comp.get_num_materials()))
    except Exception:
        pass
    try:
        return max(1, len(mesh.get_editor_property("static_materials")))
    except Exception:
        return 1


def _spawn_actor(ue, world, actor_class, loc, yaw_deg, scale_vec, tags):
    transform = _make_transform(ue, loc, yaw_deg, scale_vec)
    actor = ue.GameplayStatics.begin_deferred_actor_spawn_from_class(
        world, actor_class, transform, ue.SpawnActorCollisionHandlingMethod.ALWAYS_SPAWN
    )
    if not actor:
        raise RuntimeError("生成 Actor 失败: %s" % actor_class)
    actor = ue.GameplayStatics.finish_spawning_actor(actor, transform) or actor
    _set_tags(ue, actor, tags)
    actor.set_actor_enable_collision(False)
    return actor


def _load_asset(ue, path: str):
    obj = ue.load_asset(path)
    if obj is None and "/" in path and "." not in path.rsplit("/", 1)[-1]:
        leaf = path.rsplit("/", 1)[-1]
        obj = ue.load_asset(path + "." + leaf)
    return obj


def _asset_class_name(asset_data) -> str:
    try:
        return str(asset_data.asset_class_path.asset_name)
    except Exception:
        try:
            return str(asset_data.asset_class)
        except Exception:
            return ""


def _asset_disk_bytes(root: pathlib.Path, package_path: str):
    if not package_path.startswith("/Game/"):
        return None
    rel = package_path[len("/Game/"):]
    p = root.joinpath("Content", *rel.split("/")).with_suffix(".uasset")
    try:
        return p.stat().st_size if p.is_file() else None
    except OSError:
        return None


def _has_any(text: str, tokens) -> bool:
    low = str(text).lower()
    return any(str(t).lower() in low for t in tokens)


# ---------------------------------------------------------------------------
# 只读发现 / probe
# ---------------------------------------------------------------------------
def _registry_scan(ue, root, manifest):
    """只读 AssetRegistry 扫描 /Game：真实磁盘 uasset + 目标包 token 候选。"""
    ar = ue.AssetRegistryHelpers.get_asset_registry()
    assets = ar.get_assets_by_path("/Game", recursive=True, include_only_on_disk_assets=True)
    rock_tokens = manifest["target_packages"]["mountain_tops"]["discovery"]["path_or_name_tokens_any"]
    fire_tokens = manifest["target_packages"]["perfect_fire_vfx"]["discovery"]["path_or_name_tokens_any"]
    class_counts = {}
    rock_candidates = []
    fire_candidates = []
    for data in assets or []:
        cls = _asset_class_name(data)
        class_counts[cls] = class_counts.get(cls, 0) + 1
        pkg = str(data.package_name)
        disk_bytes = _asset_disk_bytes(root, pkg)
        if disk_bytes is None:
            continue  # 只使用工程主 Content 内真实落盘资产
        if cls == "StaticMesh" and _has_any(pkg, rock_tokens):
            mesh = _load_asset(ue, pkg)
            tris = None
            if mesh is not None:
                try:
                    tris = int(mesh.get_num_triangles(0))
                except Exception:
                    tris = None
            rock_candidates.append(
                {
                    "object_path": pkg,
                    "asset_class": cls,
                    "triangles": tris,
                    "bytes": disk_bytes,
                }
            )
        elif cls == "NiagaraSystem" and _has_any(pkg, fire_tokens):
            fire_candidates.append(
                {"object_path": pkg, "asset_class": cls, "bytes": disk_bytes}
            )
    return {
        "game_asset_count": len(assets or []),
        "class_counts": class_counts,
        "rock_candidates": sorted(rock_candidates, key=lambda x: x["object_path"]),
        "fire_candidates": sorted(fire_candidates, key=lambda x: x["object_path"]),
    }


def _resolve_rock_meshes(ue, root, manifest, core, reg, explicit_rock_mesh):
    budgets = manifest["budgets"]
    max_meshes = int(budgets["max_unique_rock_meshes"])
    max_tris = int(budgets["max_triangles_per_rock_mesh"])
    explicit = []
    if explicit_rock_mesh:
        raw = explicit_rock_mesh if isinstance(explicit_rock_mesh, (list, tuple)) else str(explicit_rock_mesh).split(",")
        explicit = [str(x).strip() for x in raw if str(x).strip()]
    if explicit:
        if len(explicit) > max_meshes:
            raise RuntimeError("显式 rock_mesh 数量 %d 超过预算上限 %d" % (len(explicit), max_meshes))
        entries = []
        for path in explicit:
            mesh = _load_asset(ue, path)
            if mesh is None or not isinstance(mesh, ue.StaticMesh):
                raise RuntimeError("显式 rock_mesh 不是有效 StaticMesh: %s" % path)
            tris = int(mesh.get_num_triangles(0))
            if tris <= 0 or tris > max_tris:
                raise RuntimeError("显式网格 %s 三角数 %d 超过预算 %d" % (path, tris, max_tris))
            entries.append({"object_path": path, "mesh": mesh, "triangles": tris, "source": "explicit_rock_mesh"})
        return entries, "explicit_rock_mesh"

    selected = core.select_rock_candidates(reg["rock_candidates"], manifest)
    if selected:
        entries = []
        for cand in selected:
            path = cand["object_path"]
            mesh = _load_asset(ue, path)
            if mesh is None or not isinstance(mesh, ue.StaticMesh):
                continue
            tris = int(mesh.get_num_triangles(0))
            if tris <= 0 or tris > max_tris:
                continue
            entries.append({"object_path": path, "mesh": mesh, "triangles": tris, "source": "discovered_staticmesh_candidate"})
        if entries:
            return entries, "discovered_staticmesh_candidates"

    # 回退：引擎内置真实网格（已落地 PBR 材质由 _create_rock_mids 处理）
    entries = []
    for path in manifest["placement"]["fallback_mesh_slots"]:
        mesh = _load_asset(ue, path)
        if mesh is None or not isinstance(mesh, ue.StaticMesh):
            raise RuntimeError("引擎内置回退网格缺失: %s" % path)
        tris = int(mesh.get_num_triangles(0))
        entries.append({"object_path": path, "mesh": mesh, "triangles": tris, "source": "landed_engine_basic_shapes_fallback"})
    return entries, "landed_engine_basic_shapes_fallback"


def _resolve_fire_system(ue, core, manifest, reg, explicit_fire_system):
    if explicit_fire_system:
        path = str(explicit_fire_system).strip()
        obj = _load_asset(ue, path)
        if obj is None or not isinstance(obj, ue.NiagaraSystem):
            raise RuntimeError("显式 fire_system 不是有效 NiagaraSystem: %s" % path)
        return obj, path, "explicit_fire_system"
    selected = core.select_fire_candidates(reg["fire_candidates"], manifest)
    if selected:
        path = selected[0]["object_path"]
        obj = _load_asset(ue, path)
        if obj is not None and isinstance(obj, ue.NiagaraSystem):
            return obj, path, "discovered_niagara_candidates"
        _warn("已选 Niagara 候选加载失败，按缺失处理: %s" % path)
    return None, None, "prepared_only_missing_target_package"


# ---------------------------------------------------------------------------
# 预览与临时材质
# ---------------------------------------------------------------------------
def _mesh_bottom_cm(mesh) -> float:
    try:
        b = mesh.get_bounds()
        return float(b.origin.z - b.box_extent.z)
    except Exception:
        return 0.0


def _make_pbr_mids(ue, world, manifest, parent_mat):
    mids = []
    for tone in manifest["rock_tones"]:
        mid = None
        try:
            mid = ue.KismetMaterialLibrary.create_dynamic_material_instance(world, parent_mat)
            if mid:
                tint = tone["tint"]
                mid.set_vector_parameter_value(
                    ue.Name("ZoneTint"), ue.LinearColor(float(tint[0]), float(tint[1]), float(tint[2]), float(tint[3]))
                )
                mid.set_scalar_parameter_value(ue.Name("TintStrength"), float(tone["tint_strength"]))
                mid.set_scalar_parameter_value(ue.Name("RockAmount"), float(tone["rock_amount"]))
                mid.set_scalar_parameter_value(ue.Name("NormalStrength"), float(tone["normal_strength"]))
                mid.set_scalar_parameter_value(ue.Name("RoughnessScale"), float(tone["roughness_scale"]))
        except Exception as exc:
            _warn("创建岩石 MID 失败(档位 %s): %r" % (tone.get("hex"), exc))
            mid = None
        mids.append(mid)
    return mids


def _set_component_visual_policy(ue, comp):
    try:
        comp.set_collision_enabled(ue.CollisionEnabled.NO_COLLISION)
    except Exception:
        pass
    try:
        comp.set_generate_overlap_events(False)
    except Exception:
        pass
    try:
        comp.set_cast_shadow(False)
    except Exception:
        pass
    try:
        comp.set_receives_decals(False)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# apply / rollback
# ---------------------------------------------------------------------------
def _managed_actors(ue, world, tag):
    if not world:
        return []
    try:
        found = ue.GameplayStatics.get_all_actors_with_tag(world, ue.Name(str(tag)))
        return list(found or [])
    except Exception as exc:
        _warn("按标签查找 Actor 失败: %r" % (exc,))
        return []


def _destroy_managed(ue, world, tag):
    actors = _managed_actors(ue, world, tag)
    destroyed = 0
    for actor in actors:
        try:
            actor.destroy_actor()
            destroyed += 1
        except Exception as exc:
            _warn("销毁 Actor 失败: %r" % (exc,))
    remaining = _managed_actors(ue, world, tag)
    return {
        "found": len(actors),
        "destroyed": destroyed,
        "remaining": len(remaining),
    }


def _plan_rocks(core, manifest, terrain, meshes, uniform_scale):
    budgets = manifest["budgets"]
    plan = []
    est_tris = 0
    for group in manifest["anchors"]["rock_groups"]:
        pieces = core.compute_rock_pieces(manifest, group, terrain, uniform_scale=uniform_scale)
        for pc in pieces:
            mesh_info = meshes[int(pc["mesh_slot"]) % len(meshes)]
            est_tris += int(mesh_info["triangles"])
            plan.append({"piece": pc, "group": group, "mesh_info": mesh_info})
    max_total = int(budgets["max_total_rock_triangles_instanced"])
    if len(plan) > int(budgets["max_rock_instances"]):
        raise RuntimeError("岩块实例数 %d 超过预算 %d" % (len(plan), int(budgets["max_rock_instances"])))
    if est_tris > max_total:
        raise RuntimeError("岩块实例三角面估计 %d 超过预算 %d" % (est_tris, max_total))
    return plan, est_tris


def _spawn_rocks(ue, world, manifest, core, plan, mids, created_actors, records):
    managed_tag = manifest["safety"]["managed_tag"]
    rock_tag = manifest["safety"]["component_tags"]["rock"]
    sink_m = float(manifest["placement"]["sink_m"])
    use_mids = [m for m in mids if m is not None]
    for item in plan:
        pc = item["piece"]
        group = item["group"]
        mesh_info = item["mesh_info"]
        mesh = mesh_info["mesh"]
        bottom_cm = _mesh_bottom_cm(mesh)
        aspect = pc["aspect"]
        sx = float(pc["scale"]) * float(aspect[0])
        sy = float(pc["scale"]) * float(aspect[1])
        sz = float(pc["scale"]) * float(aspect[2])
        yaw = (float(pc["yaw_deg"]) + float(group.get("yaw_deg", 0.0))) % 360.0
        loc_z_cm = float(pc["ground_m"]) * 100.0 - sink_m * 100.0 - bottom_cm * sz
        tags = [managed_tag, rock_tag, group["id"], "FabSceneRockSlot%d" % int(pc["mesh_slot"])]
        actor = _spawn_actor(
            ue, world, ue.StaticMeshActor,
            (float(pc["x_m"]) * 100.0, float(pc["z_m"]) * 100.0, loc_z_cm),
            yaw, (sx, sy, sz), tags,
        )
        created_actors.append(actor)
        try:
            comp = actor.get_editor_property("static_mesh_component")
        except Exception:
            comp = actor.get_component_by_class(ue.StaticMeshComponent)
        if comp is None:
            raise RuntimeError("StaticMeshActor 缺少 StaticMeshComponent")
        comp.set_static_mesh(mesh)
        _set_component_visual_policy(ue, comp)
        material_mode = "asset_default"
        if use_mids:
            mid = use_mids[int(pc["tone_index"]) % len(use_mids)]
            n_slots = _material_slot_count(comp, mesh)
            applied = 0
            for slot in range(max(1, n_slots)):
                try:
                    comp.set_material(slot, mid)
                    applied += 1
                except Exception:
                    break
            if applied > 0:
                material_mode = "landed_pbr_mid"
        records.append(
            {
                "kind": "rock",
                "id": pc["id"],
                "group_id": group["id"],
                "mesh_slot": int(pc["mesh_slot"]),
                "mesh_path": mesh_info["object_path"],
                "mesh_source": mesh_info["source"],
                "triangles": int(mesh_info["triangles"]),
                "material_mode": material_mode,
                "world_cm": [round(float(pc["x_m"]) * 100.0, 2), round(float(pc["z_m"]) * 100.0, 2), round(loc_z_cm, 2)],
                "actor_path": str(actor.get_path_name()),
            }
        )


def _spawn_campfire(ue, world, manifest, fire_obj, fire_path, fire_source, campfire_state, fire_scale):
    allowed = manifest["campfire_overlay"]["allowed_states"]
    if campfire_state not in allowed:
        raise RuntimeError("campfire_state 必须是 %s" % allowed)
    cf = manifest["anchors"]["campfire"]
    initially_lit = bool(cf["initially_lit"])
    resolved = ("lit" if initially_lit else "unlit") if campfire_state == "auto" else campfire_state
    if fire_obj is None:
        return None, {
            "status": "prepared_only_missing_target_package",
            "anchor_id": cf["id"],
            "state_mode": campfire_state,
            "would_resolve": resolved,
            "note": "未发现 Perfect Fire VFX Niagara System；不生成替代特效，现有已落地火焰材质保持不变。",
        }
    managed_tag = manifest["safety"]["managed_tag"]
    fire_tag = manifest["safety"]["component_tags"]["campfire"]
    tags = [managed_tag, fire_tag, cf["id"]]
    actor = _spawn_actor(
        ue, world, ue.NiagaraActor,
        (float(cf["x_m"]) * 100.0, float(cf["z_m"]) * 100.0, float(cf["ground_m"]) * 100.0),
        0.0, (float(fire_scale), float(fire_scale), float(fire_scale)), tags,
    )
    try:
        comp = actor.get_editor_property("niagara_component")
    except Exception:
        comp = actor.get_component_by_class(ue.NiagaraComponent)
    if comp is None:
        raise RuntimeError("NiagaraActor 缺少 NiagaraComponent")
    comp.set_asset(fire_obj)
    _set_component_visual_policy(ue, comp)
    unlit = resolved != "lit"
    actor.set_actor_hidden_in_game(unlit)
    try:
        comp.set_paused(unlit)
    except Exception:
        pass
    if not unlit:
        try:
            if hasattr(comp, "activate"):
                comp.activate(True)
        except Exception as exc:
            _warn("Niagara activate 失败: %r" % (exc,))
    return actor, {
        "status": "spawned",
        "anchor_id": cf["id"],
        "state_mode": campfire_state,
        "resolved": resolved,
        "system_path": fire_path,
        "system_source": fire_source,
        "scale": float(fire_scale),
        "hidden_in_game": unlit,
        "actor_path": str(actor.get_path_name()),
    }


def _cmd_status(ue, root, core, manifest):
    world = _get_game_world()
    managed_tag = manifest["safety"]["managed_tag"]
    actors = _managed_actors(ue, world, managed_tag)
    state = _read_state(root, core)
    return {
        "ok": True,
        "command": "status",
        "pie_running": bool(world),
        "game_world": _world_path(world),
        "managed_tag": managed_tag,
        "managed_actor_count": len(actors),
        "managed_actors": sorted(str(a.get_path_name()) for a in actors),
        "state_file_exists": _state_path(root, core).is_file(),
        "state_summary": {
            "updated_at": state.get("updated_at"),
            "rock_source": state.get("rocks", {}).get("source"),
            "rock_instances": state.get("rocks", {}).get("instances"),
            "campfire": state.get("campfire"),
        },
    }


def _cmd_probe(ue, root, core, manifest):
    world = _get_game_world()
    reg = _registry_scan(ue, root, manifest)
    rock_sel = core.select_rock_candidates(reg["rock_candidates"], manifest)
    fire_sel = core.select_fire_candidates(reg["fire_candidates"], manifest)
    landed = {}
    for entry in manifest.get("landed_assets", []):
        if entry.get("kind") == "project_asset":
            try:
                obj = _load_asset(ue, entry["ue_path"])
                landed[entry["id"]] = {"ue_path": entry["ue_path"], "loadable": obj is not None}
            except Exception as exc:
                landed[entry["id"]] = {"ue_path": entry["ue_path"], "loadable": False, "error": repr(exc)}
    return {
        "ok": True,
        "command": "probe",
        "read_only": True,
        "pie_running": bool(world),
        "game_world": _world_path(world),
        "game_asset_count": reg["game_asset_count"],
        "class_counts": reg["class_counts"],
        "rock_candidates": reg["rock_candidates"],
        "rock_selected": rock_sel,
        "fire_candidates": reg["fire_candidates"],
        "fire_selected": fire_sel,
        "landed_assets_loadable": landed,
    }


def _cmd_apply(ue, root, core, manifest, rock_mesh=None, fire_system=None, campfire_state="auto", fire_scale=1.0):
    errors = core.validate_manifest_structure(manifest) + core.validate_budgets(manifest)
    if errors:
        raise RuntimeError("manifest 校验失败: " + "; ".join(errors))
    if manifest["safety"]["managed_tag"] != "FabSceneManaged_v1":
        raise RuntimeError("manifest.managed_tag 与工具常量不一致")
    world = _get_game_world()
    if not world:
        raise RuntimeError("当前没有 PIE 游戏世界：请先在常驻编辑器启动 Selected Viewport PIE，再执行 apply")
    if float(fire_scale) <= 0.0 or float(fire_scale) > 2.0:
        raise RuntimeError("fire_scale 必须在 (0, 2] 内")

    terrain = core.TerrainData(root)
    reg = _registry_scan(ue, root, manifest)
    meshes, rock_source = _resolve_rock_meshes(ue, root, manifest, core, reg, rock_mesh)
    fire_obj, fire_path, fire_source = _resolve_fire_system(ue, core, manifest, reg, fire_system)
    uniform_scale = rock_source != "landed_engine_basic_shapes_fallback"
    plan, est_tris = _plan_rocks(core, manifest, terrain, meshes, uniform_scale)

    pbr_path = "/Game/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR.M_ChaogeTerrain_PBR"
    pbr_mat = _load_asset(ue, pbr_path)
    if pbr_mat is None or not isinstance(pbr_mat, ue.MaterialInterface):
        pbr_mat = None
        _warn("未找到已落地材质 %s，岩组将保留网格默认材质" % pbr_path)

    managed_tag = manifest["safety"]["managed_tag"]
    created_actors = []
    records = []
    try:
        # 幂等：先移除本工具之前生成的临时 Actor（不触碰其它 Actor）
        removed = _destroy_managed(ue, world, managed_tag)
        mids = _make_pbr_mids(ue, world, manifest, pbr_mat) if pbr_mat else []
        _spawn_rocks(ue, world, manifest, core, plan, mids, created_actors, records)
        fire_actor, campfire_info = _spawn_campfire(
            ue, world, manifest, fire_obj, fire_path, fire_source, campfire_state, float(fire_scale)
        )
        if fire_actor is not None:
            created_actors.append(fire_actor)

        rock_summary = {
            "source": rock_source,
            "instances": len(plan),
            "est_instanced_triangles": est_tris,
            "meshes": [
                {"object_path": m["object_path"], "triangles": m["triangles"], "source": m["source"]}
                for m in meshes
            ],
            "uniform_scale": uniform_scale,
            "material_override": "landed_pbr_mid" if pbr_mat else "asset_default",
            "material_parent": pbr_path if pbr_mat else None,
            "groups": [g["id"] for g in manifest["anchors"]["rock_groups"]],
        }
        state = {
            "schema": 1,
            "updated_at": _now_iso(),
            "transient": True,
            "saved_assets": False,
            "saved_levels": False,
            "world": _world_path(world),
            "managed_tag": managed_tag,
            "previous_managed_removed": removed,
            "rocks": rock_summary,
            "campfire": campfire_info,
            "actors": records,
            "campfire_actor": campfire_info.get("actor_path"),
            "budgets": manifest["budgets"],
        }
        state_path = _write_state(root, core, state)
        _log(
            "apply 完成: rocks=%s(%d 实例, 三角面估计 %d) campfire=%s 状态=%s"
            % (rock_source, len(plan), est_tris, campfire_info.get("status"), campfire_info.get("resolved", campfire_info.get("would_resolve")))
        )
        return {
            "ok": True,
            "command": "apply",
            "pie_running": True,
            "game_world": _world_path(world),
            "rocks": rock_summary,
            "campfire": campfire_info,
            "previous_managed_removed": removed,
            "created_actors": len(created_actors),
            "state_path": str(state_path),
            "saved_assets": False,
            "saved_levels": False,
        }
    except Exception:
        # 失败时回滚本次已创建的临时 Actor，不留下半成品
        for actor in created_actors:
            try:
                actor.destroy_actor()
            except Exception:
                pass
        try:
            _clear_state(root, core)
        except Exception:
            pass
        raise


def _cmd_rollback(ue, root, core, manifest):
    world = _get_game_world()
    managed_tag = manifest["safety"]["managed_tag"]
    if not world:
        had_state = _clear_state(root, core)
        return {
            "ok": True,
            "command": "rollback",
            "pie_running": False,
            "found": 0,
            "destroyed": 0,
            "remaining": 0,
            "stale_state_cleared": had_state,
            "note": "当前无 PIE 游戏世界；临时 Actor 不可能跨 PIE 存活，已清理遗留状态文件（若有）。",
        }
    removed = _destroy_managed(ue, world, managed_tag)
    cleared = _clear_state(root, core)
    _log("rollback 完成: found=%d destroyed=%d remaining=%d" % (removed["found"], removed["destroyed"], removed["remaining"]))
    return {
        "ok": removed["remaining"] == 0,
        "command": "rollback",
        "pie_running": True,
        "game_world": _world_path(world),
        "found": removed["found"],
        "destroyed": removed["destroyed"],
        "remaining": removed["remaining"],
        "state_file_cleared": cleared,
        "saved_assets": False,
        "saved_levels": False,
    }


def run_command(command="status", rock_mesh=None, fire_system=None, campfire_state="auto", fire_scale=1.0):
    """UE 编辑器内可调用的统一入口；任何情况下都返回 JSON 可序列化 dict。"""
    cmd = str(command or "").strip().lower()
    try:
        ue = _require_unreal()
        core = _load_core()
        root = _project_root(core)
        manifest = core.load_manifest(root)
        if cmd == "status":
            return _cmd_status(ue, root, core, manifest)
        if cmd == "probe":
            return _cmd_probe(ue, root, core, manifest)
        if cmd == "apply":
            return _cmd_apply(
                ue, root, core, manifest,
                rock_mesh=rock_mesh, fire_system=fire_system,
                campfire_state=campfire_state, fire_scale=fire_scale,
            )
        if cmd == "rollback":
            return _cmd_rollback(ue, root, core, manifest)
        return {"ok": False, "command": cmd, "error": "未知命令，可用: status / probe / apply / rollback"}
    except Exception as exc:
        tb = traceback.format_exc()
        _warn("%s 失败: %s" % (cmd, exc))
        if unreal is not None:
            try:
                unreal.log_error("[FabScene] " + tb)
            except Exception:
                pass
        return {"ok": False, "command": cmd, "error": str(exc), "traceback": tb}


def main(argv=None):
    parser = argparse.ArgumentParser(description="ThreeBody FabScene UE 编辑器内工具")
    parser.add_argument("--command", default="status", choices=["status", "probe", "apply", "rollback"])
    parser.add_argument("--rock-mesh", default=None, help="显式 StaticMesh 对象路径，多个用逗号分隔（最多 2 个）")
    parser.add_argument("--fire-system", default=None, help="显式 NiagaraSystem 对象路径")
    parser.add_argument("--campfire-state", default="auto", choices=["auto", "lit", "unlit"])
    parser.add_argument("--fire-scale", type=float, default=1.0)
    args = parser.parse_args(argv)
    result = run_command(
        args.command, rock_mesh=args.rock_mesh, fire_system=args.fire_system,
        campfire_state=args.campfire_state, fire_scale=args.fire_scale,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
