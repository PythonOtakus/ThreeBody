# -*- coding: utf-8 -*-
"""FabScene UE 脚本离线 mock 干跑自测（不打开 UE、不联网、不改工程目录）。

在系统临时目录构建最小假工程与假 unreal 模块，真实执行 fab_scene_ue.py 的：
probe / apply（已落地回退 + 目标包候选）/ 重复 apply 幂等 / status / rollback / 无 PIE 拒绝与陈旧状态清理。
所有临时文件位于 tempfile.TemporaryDirectory 内，脚本结束自动删除。

用法：
    python -B Tools\\FabScene\\mock_ue_selftest.py
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import importlib.util
import pathlib
import shutil
import tempfile
import types

_HERE = pathlib.Path(__file__).resolve().parent
_PROJECT = _HERE.parents[1]


class _Check:
    def __init__(self):
        self.passed = 0

    def __call__(self, cond, msg):
        if not cond:
            raise AssertionError(msg)
        self.passed += 1
        print("[MOCK PASS] " + msg)


class Vec:
    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x, self.y, self.z = x, y, z


class Rot:
    def __init__(self, pitch=0.0, yaw=0.0, roll=0.0):
        self.pitch, self.yaw, self.roll = pitch, yaw, roll


class Lin:
    def __init__(self, r=0.0, g=0.0, b=0.0, a=1.0):
        self.r, self.g, self.b, self.a = r, g, b, a


class Name(str):
    pass


class Transform:
    def __init__(self, **kw):
        if "location" in kw or "translation" in kw:
            self.translation = kw.get("location", kw.get("translation"))
            self.rotation = kw.get("rotation", Rot())
            self.scale3d = kw.get("scale", kw.get("scale3d"))
        else:
            self.translation, self.rotation, self.scale3d = Vec(), Rot(), Vec(1, 1, 1)

    def set_editor_property(self, k, v):
        mapping = {"location": "translation", "scale": "scale3d", "translation": "translation", "rotation": "rotation", "scale3d": "scale3d"}
        if k not in mapping:
            raise AttributeError(k)
        setattr(self, mapping[k], v)


class Bounds:
    def __init__(self, bottom, top):
        self.origin = Vec(0, 0, (top + bottom) / 2.0)
        self.box_extent = Vec(50, 50, (top - bottom) / 2.0)


class MaterialInterface:
    pass


class MaterialInstanceDynamic(MaterialInterface):
    def __init__(self, parent):
        self.parent = parent
        self.vectors = {}
        self.scalars = {}

    def set_vector_parameter_value(self, n, v):
        self.vectors[str(n)] = v

    def set_scalar_parameter_value(self, n, v):
        self.scalars[str(n)] = v


class StaticMesh:
    def __init__(self, path, tris, bottom=-50.0, slots=1):
        self.path = path
        self.tris = tris
        self.slots = slots
        self._bounds = Bounds(bottom, 50.0)

    def get_num_triangles(self, lod=0):
        return self.tris

    def get_bounds(self):
        return self._bounds

    def get_editor_property(self, prop):
        if prop == "static_materials":
            return [None] * self.slots
        raise AttributeError(prop)


class NiagaraSystem:
    def __init__(self, path):
        self.path = path


class StaticMeshComponent:
    def __init__(self):
        self.mesh = None
        self.materials = {}
        self.collision = None
        self.overlap = None
        self.shadow = None

    def set_static_mesh(self, m):
        self.mesh = m
        return True

    def set_material(self, i, m):
        self.materials[i] = m

    def get_num_materials(self):
        return max(1, self.mesh.slots if self.mesh else 1)

    def set_collision_enabled(self, x):
        self.collision = x

    def set_generate_overlap_events(self, b):
        self.overlap = b

    def set_cast_shadow(self, b):
        self.shadow = b

    def set_receives_decals(self, b):
        self.decals = b


class NiagaraComponent:
    def __init__(self):
        self.asset = None
        self.paused = None
        self.collision = None
        self.overlap = None
        self.shadow = None
        self.activated = False

    def set_asset(self, a):
        self.asset = a

    def set_paused(self, b):
        self.paused = b

    def activate(self, b=False):
        self.activated = True

    def set_collision_enabled(self, x):
        self.collision = x

    def set_generate_overlap_events(self, b):
        self.overlap = b

    def set_cast_shadow(self, b):
        self.shadow = b

    def set_receives_decals(self, b):
        self.decals = b


class Actor:
    def __init__(self, world, cls, transform):
        self.world = world
        self.cls = cls
        self.transform = transform
        self.tags = []
        self.collision_enabled = True
        self.hidden = False
        self.name = "%s_%d" % (cls.__name__, len(world.actors))

    def set_editor_property(self, k, v):
        if k == "tags":
            self.tags = list(v)
        elif k in ("static_mesh_component", "niagara_component"):
            if not hasattr(self, k):
                raise AttributeError(k)
        else:
            raise AttributeError(k)

    def set_actor_enable_collision(self, b):
        self.collision_enabled = b

    def set_actor_hidden_in_game(self, b):
        self.hidden = b

    def get_path_name(self):
        return "/Game/PIE/" + self.name

    def get_component_by_class(self, cls):
        for attr in ("static_mesh_component", "niagara_component"):
            if hasattr(self, attr) and isinstance(getattr(self, attr), cls):
                return getattr(self, attr)
        return None

    def destroy_actor(self):
        if self in self.world.actors:
            self.world.actors.remove(self)


class StaticMeshActor(Actor):
    def __init__(self, world, transform):
        super().__init__(world, StaticMeshActor, transform)
        self.static_mesh_component = StaticMeshComponent()


class NiagaraActor(Actor):
    def __init__(self, world, transform):
        super().__init__(world, NiagaraActor, transform)
        self.niagara_component = NiagaraComponent()


class World:
    def __init__(self, name):
        self.name = name
        self.actors = []

    def get_path_name(self):
        return self.name


class GameplayStatics:
    @staticmethod
    def begin_deferred_actor_spawn_from_class(world, cls, transform, handling):
        actor = cls(world, transform)
        world.actors.append(actor)
        return actor

    @staticmethod
    def finish_spawning_actor(actor, transform):
        actor.transform = transform
        return actor

    @staticmethod
    def get_all_actors_with_tag(world, tag):
        t = str(tag)
        return [a for a in world.actors if any(str(x) == t for x in a.tags)]


class KismetMaterialLibrary:
    @staticmethod
    def create_dynamic_material_instance(world, parent):
        return MaterialInstanceDynamic(parent)


class ClassPath:
    def __init__(self, name):
        self.asset_name = name


class AssetData:
    def __init__(self, pkg, cls):
        self.package_name = pkg
        self.asset_class_path = ClassPath(cls)
        self.asset_class = cls


class Registry:
    def __init__(self, entries):
        self.entries = entries

    def get_assets_by_path(self, path, recursive=True, include_only_on_disk_assets=True):
        return list(self.entries)


class AssetRegistryHelpers:
    entries = []

    @staticmethod
    def get_asset_registry():
        return Registry(AssetRegistryHelpers.entries)


class Subsystem:
    def __init__(self, world):
        self.world = world

    def get_game_world(self):
        return self.world


class UnrealEditorSubsystem:
    pass


class FakeUnreal:
    def __init__(self, tmp_root):
        self.world = None
        self.tmp_root = str(tmp_root)
        self.StaticMesh = StaticMesh
        self.NiagaraSystem = NiagaraSystem
        self.StaticMeshActor = StaticMeshActor
        self.NiagaraActor = NiagaraActor
        self.StaticMeshComponent = StaticMeshComponent
        self.NiagaraComponent = NiagaraComponent
        self.MaterialInterface = MaterialInterface
        self.UnrealEditorSubsystem = UnrealEditorSubsystem
        self.Vector = Vec
        self.Rotator = Rot
        self.LinearColor = Lin
        self.Transform = Transform
        self.Name = Name
        self.GameplayStatics = GameplayStatics
        self.KismetMaterialLibrary = KismetMaterialLibrary
        self.AssetRegistryHelpers = AssetRegistryHelpers
        self.CollisionEnabled = types.SimpleNamespace(NO_COLLISION="NO_COLLISION")
        self.SpawnActorCollisionHandlingMethod = types.SimpleNamespace(ALWAYS_SPAWN="ALWAYS_SPAWN")
        self.Paths = types.SimpleNamespace(project_dir=lambda: self.tmp_root)
        self.logs = []

    def log(self, m):
        self.logs.append(str(m))

    def log_warning(self, m):
        self.logs.append("WARN " + str(m))

    def log_error(self, m):
        self.logs.append("ERR " + str(m))

    def get_editor_subsystem(self, cls):
        return Subsystem(self.world)

    def load_asset(self, path):
        p = str(path)
        if "BasicShapes/Cube" in p:
            return StaticMesh(p, 12)
        if "BasicShapes/Sphere" in p:
            return StaticMesh(p, 108)
        if "M_ChaogeTerrain_PBR" in p:
            return MaterialInterface()
        if "SM_Mountain_Rock_A" in p:
            return StaticMesh(p, 400, bottom=-10.0, slots=2)
        if "SM_Mountain_Cliff_B" in p:
            return StaticMesh(p, 800, bottom=0.0, slots=1)
        if "SM_Rock_Heavy" in p:
            return StaticMesh(p, 99999)
        if "NS_Campfire_Medium" in p:
            return NiagaraSystem(p)
        if "NS_Fire_Big_01" in p or "NS_Fire_Floor_01" in p:
            return NiagaraSystem(p)
        return None


def main():
    check = _Check()
    with tempfile.TemporaryDirectory(prefix="fabscene_mock_") as tmp:
        root = pathlib.Path(tmp)
        (root / "Tools" / "FabScene").mkdir(parents=True)
        (root / "Content" / "Data").mkdir(parents=True)
        (root / "Content" / "Fab" / "MountainTops").mkdir(parents=True)
        (root / "Content" / "Fab" / "PerfectFireVFX").mkdir(parents=True)
        (root / "ThreeBody.uproject").write_text("{}", encoding="utf-8")
        for name in ("chaoge-world.json", "chaoge-terrain.bin"):
            shutil.copy2(_PROJECT / "Content" / "Data" / name, root / "Content" / "Data" / name)
        for name in ("fab_scene_core.py", "fab_scene_manifest.json"):
            shutil.copy2(_HERE / name, root / "Tools" / "FabScene" / name)
        for rel in (
            "Fab/MountainTops/SM_Mountain_Rock_A.uasset",
            "Fab/MountainTops/SM_Mountain_Cliff_B.uasset",
            "Fab/MountainTops/SM_Rock_Heavy.uasset",
            "Fab/PerfectFireVFX/NS_Fire_Big_01.uasset",
            "Fab/PerfectFireVFX/NS_Fire_Floor_01.uasset",
            "Fab/PerfectFireVFX/NS_Campfire_Medium.uasset",
        ):
            (root / "Content" / rel).write_bytes(b"mock")

        fake = FakeUnreal(root)
        sys.modules["unreal"] = fake
        spec = importlib.util.spec_from_file_location("fab_scene_ue", str(_HERE / "fab_scene_ue.py"))
        ue_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ue_mod)

        r = ue_mod.run_command("apply")
        check(r["ok"] is False and "PIE" in r["error"], "无 PIE 时 apply 被拒绝")

        fake.world = World("UEDPIE_0_Entry")
        r = ue_mod.run_command("apply")
        check(r["ok"] and r["rocks"]["source"] == "landed_engine_basic_shapes_fallback", "目标包缺失：回退已落地 BasicShapes + PBR")
        check(r["rocks"]["instances"] == 24 and r["created_actors"] == 24, "生成 24 个岩块临时 Actor")
        check(
            r["campfire"]["status"] == "prepared_only_missing_target_package"
            and r["rocks"]["material_override"] == "landed_pbr_mid",
            "营火仅准备状态；岩块复用已落地 PBR MID",
        )
        check(
            len(fake.world.actors) == 24
            and all(a.collision_enabled is False for a in fake.world.actors)
            and all(
                a.static_mesh_component.collision == "NO_COLLISION"
                and a.static_mesh_component.overlap is False
                and a.static_mesh_component.shadow is False
                for a in fake.world.actors
            ),
            "全部岩块无碰撞、无重叠事件、无投影",
        )
        check((root / "Saved" / "FabScene" / "fab_scene_state.json").is_file(), "状态只写入临时根 Saved/FabScene")
        r = ue_mod.run_command("status")
        check(r["ok"] and r["pie_running"] and r["managed_actor_count"] == 24, "status 报告 24 个管理 Actor")
        r = ue_mod.run_command("apply")
        check(
            r["ok"] and r["previous_managed_removed"]["destroyed"] == 24 and len(fake.world.actors) == 24,
            "重复 apply 幂等：旧 24 清除后新建 24",
        )

        AssetRegistryHelpers.entries = [
            AssetData("/Game/Fab/MountainTops/SM_Mountain_Rock_A", "StaticMesh"),
            AssetData("/Game/Fab/MountainTops/SM_Mountain_Cliff_B", "StaticMesh"),
            AssetData("/Game/Fab/MountainTops/SM_Rock_Heavy", "StaticMesh"),
            AssetData("/Game/Fab/PerfectFireVFX/NS_Fire_Big_01", "NiagaraSystem"),
            AssetData("/Game/Fab/PerfectFireVFX/NS_Fire_Floor_01", "NiagaraSystem"),
            AssetData("/Game/Fab/PerfectFireVFX/NS_Campfire_Medium", "NiagaraSystem"),
        ]
        r = ue_mod.run_command("probe")
        check(
            r["ok"] and r["read_only"] and len(r["rock_selected"]) == 2
            and r["fire_selected"][0]["object_path"].endswith("NS_Campfire_Medium"),
            "probe 只读筛选：跳过超重网格/Big/Floor，选中型营火",
        )
        r = ue_mod.run_command("apply")
        check(r["ok"] and r["rocks"]["source"] == "discovered_staticmesh_candidates", "目标包候选模式生效")
        check(
            r["rocks"]["instances"] == 24 and r["rocks"]["est_instanced_triangles"] == 14400,
            "24 实例三角面估计 = 14400（不超过 288000 预算）",
        )
        check(
            r["campfire"]["status"] == "spawned"
            and r["campfire"]["resolved"] == "unlit"
            and r["campfire"]["hidden_in_game"] is True,
            "B 营火 auto 解析为未点燃（隐藏并暂停）",
        )
        check(len(fake.world.actors) == 25, "24 岩块 + 1 营火 Actor")
        fire_actor = [a for a in fake.world.actors if isinstance(a, NiagaraActor)][0]
        check(
            fire_actor.niagara_component.asset.path.endswith("NS_Campfire_Medium")
            and fire_actor.niagara_component.paused is True,
            "营火挂载真实候选 Niagara 系统并暂停",
        )
        r = ue_mod.run_command("apply", campfire_state="lit")
        check(r["ok"] and r["campfire"]["resolved"] == "lit" and r["campfire"]["hidden_in_game"] is False, "显式 lit 状态显示营火")
        fire_actor = [a for a in fake.world.actors if isinstance(a, NiagaraActor)][0]
        check(fire_actor.niagara_component.paused is False, "显式 lit 状态取消暂停")

        r = ue_mod.run_command("rollback")
        check(
            r["ok"] and r["destroyed"] == 25 and r["remaining"] == 0 and len(fake.world.actors) == 0,
            "rollback 清除全部 25 个管理 Actor",
        )
        check(not (root / "Saved" / "FabScene" / "fab_scene_state.json").exists(), "rollback 删除状态文件")

        fake.world = None
        (root / "Saved" / "FabScene").mkdir(parents=True, exist_ok=True)
        (root / "Saved" / "FabScene" / "fab_scene_state.json").write_text("{}", encoding="utf-8")
        r = ue_mod.run_command("rollback")
        check(r["ok"] and r["destroyed"] == 0 and r["stale_state_cleared"] is True, "无 PIE 时 rollback 清理陈旧状态文件")

    print("[MOCK] 全部通过: %d 项；临时目录已自动清理" % check.passed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
