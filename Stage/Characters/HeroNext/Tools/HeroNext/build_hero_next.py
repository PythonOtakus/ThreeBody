#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deterministic config generator for ThreeBody HeroNext (traveler = Guard finished asset variant).

Only writes Stage/Characters/HeroNext/Content/Data/threebody-hero-next.json when run in the
staged tree (never touches Source/, existing Content/Data, Config/ or .uproject).
Asset paths are verified on disk; no Unreal Editor / MCP / compilation is used.
"""
from __future__ import annotations

import json
import pathlib
import sys

SCHEMA = 1
PASS = "HERO_NEXT"


def detect_roots() -> tuple[pathlib.Path, pathlib.Path]:
    script = pathlib.Path(__file__).resolve()
    project = None
    for p in script.parents:
        if (p / "ThreeBody.uproject").exists():
            project = p
            break
    if project is None:
        raise SystemExit("cannot locate ThreeBody.uproject from script path")
    stage = None
    if len(script.parents) > 3 and script.parents[1].name == "Tools" and script.parents[2].parent.parent.name == "Stage":
        stage = script.parents[2]
    target_root = stage if stage is not None else project
    return project, target_root


def asset_disk_path(project: pathlib.Path, obj_path: str) -> pathlib.Path:
    rel = obj_path[len("/Game/"):]
    folder, leaf = rel.rsplit("/", 1)
    obj = leaf.split(".", 1)[0]
    return project / "Content" / folder / (obj + ".uasset")


def build_config() -> dict:
    guard = "/Game/Guard"
    demo = guard + "/Demo/ThirdPerson/Characters/Mannequins"
    anims = demo + "/Anims/Unarmed"
    assets = {
        "source_mesh": demo + "/Meshes/SKM_Quinn_Simple.SKM_Quinn_Simple",
        "source_fallback_mesh": demo + "/Meshes/SKM_Manny_Simple.SKM_Manny_Simple",
        "body_mesh": guard + "/Characters/Guard/SK_Guard.SK_Guard",
        "head_mesh": guard + "/Characters/Guard/SK_Guard_Head.SK_Guard_Head",
        "anim_blueprint": guard + "/Blueprints/ABP_Guard.ABP_Guard_C",
        "anim_blueprint_asset": guard + "/Blueprints/ABP_Guard.ABP_Guard",
        "grooms": [
            {
                "name": "Groom1",
                "asset": guard + "/Characters/Guard/GRM_Guard1.GRM_Guard1",
                "binding": guard + "/Characters/Guard/GRM_Guard1_Binding.GRM_Guard1_Binding",
            },
            {
                "name": "Groom2",
                "asset": guard + "/Characters/Guard/GRM_Guard2.GRM_Guard2",
                "binding": guard + "/Characters/Guard/GRM_Guard2_Binding.GRM_Guard2_Binding",
            },
        ],
        "animations": {
            "idle": {
                "label": "自然站立",
                "path": anims + "/MM_Idle.MM_Idle",
                "loop": True,
                "natural_speed_cm_s": 0.0,
            },
            "walk": {
                "label": "慢行/蹲行",
                "path": anims + "/Walk/MF_Unarmed_Walk_Fwd.MF_Unarmed_Walk_Fwd",
                "loop": True,
                "natural_speed_cm_s": 170.0,
            },
            "jog": {
                "label": "赶路/奔跑",
                "path": anims + "/Jog/MF_Unarmed_Jog_Fwd.MF_Unarmed_Jog_Fwd",
                "loop": True,
                "natural_speed_cm_s": 450.0,
            },
            "jump": {
                "label": "起跳",
                "path": anims + "/Jump/MM_Jump.MM_Jump",
                "loop": False,
                "natural_speed_cm_s": 0.0,
            },
            "fall": {
                "label": "滞空",
                "path": anims + "/Jump/MM_Fall_Loop.MM_Fall_Loop",
                "loop": True,
                "natural_speed_cm_s": 0.0,
            },
            "land": {
                "label": "落地缓冲",
                "path": anims + "/Jump/MM_Land.MM_Land",
                "loop": False,
                "natural_speed_cm_s": 0.0,
            },
        },
        "material_bases": {
            "Clo": guard + "/Materials/MI_Guard_Clo.MI_Guard_Clo",
            "Misc": guard + "/Materials/MI_Guard_Misc.MI_Guard_Misc",
            "Pants": guard + "/Materials/MI_Guard_Pants.MI_Guard_Pants",
            "Skirt": guard + "/Materials/MI_Guard_Skirt.MI_Guard_Skirt",
            "Head": guard + "/Materials/MI_Guard_Head.MI_Guard_Head",
            "Eyelashes": guard + "/Materials/MI_Guard_Face_Eyelashes.MI_Guard_Face_Eyelashes",
            "Hair": guard + "/Materials/MI_Guard_Hair.MI_Guard_Hair",
        },
    }

    config = {
        "schema": SCHEMA,
        "pass": PASS,
        "generated_by": "Tools/HeroNext/build_hero_next.py",
        "naming": "ThreeBody",
        "truth": {
            "role": "行旅者（海人）玩家外观独立变体：使用 /Game/Guard 的 Chinese Ancient Guard 成品（SK_Guard + SK_Guard_Head + 双 Groom + ABP_Guard 重定向），不是门卫实例",
            "identity": "保留 Bo 追随者（MetaHuman）、周文王、主线/守卫 Pass01 原样；不修改 /Game/Guard 与任何既有资产",
            "variant": "隐藏武器槽（海人不配青铜剑）；以真实 MI_Guard_* 为父级创建 MID，并在运行时用 RenderTarget 仅重着色 BaseColor（B）纹理，保留原始 N/ARM；发丝/眉眼/肤色使用真实材质参数微调；另加蒙皮兜帽与背负皮卷小配件承接 bHeadCovered / bCarryingScroll 状态",
            "animation": "不依赖 ABP_Unarmed / BP_Guard / ControlRig；复用 GuardPass01 已实机验证的原生单节点播放路径：隐藏源网格 SKM_Quinn_Simple（回退 SKM_Manny_Simple）用 SetAnimationMode(AnimationSingleNode)+PlayAnimation 播放 MM_Idle / MF_Unarmed_Walk_Fwd / MF_Unarmed_Jog_Fwd / MM_Jump / MM_Fall_Loop / MM_Land，由 ABP_Guard 通过 ParentSkeletalMeshComponent 重定向到 SK_Guard；不做手工姿态采样/混合、不写组件空间姿态、不做程序化姿态叠加或腿 IK",
            "loading": "BeginPlay 发起 FStreamableManager 异步加载，不含同步批量加载循环；未就绪时角色不显示旧几何体；离开 PIE 后无静态缓存/旧指针",
            "measured_offline_only": "所有资产/静态/补丁/模拟校验及离线 UBT/UAT 编译在本机离线完成；未启动或操作 UE，未运行 PIE，未做实机截图",
        },
        "assets": assets,
        "appearance": {
            "scale": 1.0,
            "source_mesh_yaw_offset_deg": -90.0,
            "component_prefix": "HeroNext",
            "materials": {
                "tint_enabled": True,
                "tint_resolution_default": 1024,
                "body_slots": [
                    {
                        "slot": "Guard_Clo",
                        "label": "Clo",
                        "base": "Clo",
                        "tint_color": [0.55, 1.35, 1.60],
                        "tint_resolution": 1024,
                    },
                    {
                        "slot": "Guard_Misc",
                        "label": "Misc",
                        "base": "Misc",
                        "tint_color": [1.15, 0.85, 0.65],
                        "tint_resolution": 1024,
                    },
                    {
                        "slot": "Guard_Pants",
                        "label": "Pants",
                        "base": "Pants",
                        "tint_color": [0.55, 0.65, 0.80],
                        "tint_resolution": 1024,
                    },
                    {
                        "slot": "Guard_Skirt",
                        "label": "Skirt",
                        "base": "Skirt",
                        "tint_color": [1.55, 0.75, 0.50],
                        "tint_resolution": 1024,
                    },
                ],
                "hidden_body_slots": [
                    {"slot": "Guard_Weapon", "label": "Weapon"},
                ],
                "head_slots": [
                    {
                        "slot": "Guard_Face_Eyelashes",
                        "label": "Eyelashes",
                        "base": "Eyelashes",
                        "scalars": {"HairMelanin": 0.90, "HairRedness": 0.15},
                        "vectors": {"HairColor": [0.050, 0.035, 0.025, 1.0]},
                    },
                    {
                        "slot": "Guard_Head",
                        "label": "Head",
                        "base": "Head",
                        "scalars": {
                            "Basecolor Global Value Post-Bake": 1.03,
                            "Basecolor Global Saturation Post-Bake": 0.95,
                            "HairMelanin": 0.92,
                            "HairRedness": 0.16,
                        },
                        "vectors": {},
                    },
                ],
                "hair_groom": {
                    "base": "Hair",
                    "scalars": {"RoughnessN": 0.38},
                    "vectors": {
                        "Color": [0.050, 0.036, 0.027, 1.0],
                        "colorn": [0.075, 0.055, 0.040, 1.0],
                    },
                },
                "accessories": {
                    "cowl": {
                        "base": "Misc",
                        "tint_color": [1.00, 0.78, 0.56],
                        "tint_resolution": 512,
                    },
                    "scroll_wrap": {
                        "base": "Clo",
                        "tint_color": [1.70, 1.45, 1.05],
                        "tint_resolution": 256,
                    },
                    "scroll_strap": {
                        "base": "Misc",
                        "tint_color": [0.70, 0.50, 0.35],
                        "tint_resolution": 256,
                    },
                },
            },
            "accessories": {
                "cowl": {
                    "bone": "head",
                    "pivot_offset_cm": [0.0, -1.0, 2.0],
                    "cast_shadow": False,
                },
                "scroll": {
                    "bone": "spine_04",
                    "pivot_offset_cm": [0.0, -16.0, 0.0],
                    "cast_shadow": True,
                },
            },
        },
        "performance": {
            "async_load": True,
            "body_forced_lod": 2,
            "head_forced_lod": 2,
            "body_cast_shadow": True,
            "head_cast_shadow": True,
            "groom_cast_shadow": False,
            "disable_cloth": True,
            "groom_simulation": False,
            "hide_until_ready": True,
            "max_tint_resolution": 1024,
        },
        "expression": {
            "enabled": True,
            "blink_interval_sec": 4.8,
            "blink_seconds": 0.13,
            "brow_down": 0.015,
            "eye_squint": 0.010,
            "mouth_press": 0.008,
            "action_gain": 1.8,
        },
        "animation": {
            "calibrate_samples": 24,
            "calibrate_stance_height_cm": 6.0,
            "walk_natural_speed_fallback": 170.0,
            "jog_natural_speed_fallback": 450.0,
            "natural_speed_min_cm_s": 60.0,
            "natural_speed_max_cm_s": 1100.0,
            "idle_speed_in_cm_s": 90.0,
            "walk_to_jog_speed_lo_cm_s": 250.0,
            "walk_to_jog_speed_hi_cm_s": 435.0,
            "walk_playrate_min": 0.60,
            "walk_playrate_max": 2.20,
            "jog_playrate_min": 0.65,
            "jog_playrate_max": 2.10,
            "jump_to_fall_velocity_cm_s": -60.0,
            "air_blend_rate": 12.0,
            "air_crossfade_sec": 0.12,
            "anim_speed_damp_rate": 10.0,
            "land_fade_start_ratio": 0.58,
            "land_fade_end_ratio": 0.95,
            "crouch_blend_rate": 10.0,
            "crouch_drop_cm": 54.0,
            "crouch_lean_deg": 48.0,
            "crouch_back_cm": 9.0,
            "crouch_widen_cm": 6.0,
            "max_crouch_drop_cm": 58.0,
            "pickup_drop_cm": 34.0,
            "pickup_lean_deg": 58.0,
            "pickup_duration": 0.85,
            "strike_drop_cm": 14.0,
            "strike_lean_deg": 24.0,
            "strike_duration": 0.70,
            "bow_lean_deg": 16.0,
            "bow_duration": 0.65,
            "cover_duration": 0.55,
            "action_blend_in": 0.14,
            "action_blend_out": 0.20,
        },
        "review": {
            "test_spot_cm": [-70400.0, 20400.0, 1200.73],
            "test_yaw_deg": 0.0,
            "front_arm_cm": 400.0,
            "back_arm_cm": 400.0,
            "near_arm_cm": 160.0,
            "far_arm_cm": 900.0,
            "wood_vantage_cm": [-49460.0, 9470.0, 2403.7],
            "wood_vantage_yaw_deg": 0.0,
            "talk_vantage_cm": [-69584.0, 19788.0, 1172.9],
            "talk_vantage_yaw_deg": -36.87,
            "headcover_vantage_cm": [-29000.0, 14900.0, 1200.0],
            "headcover_vantage_yaw_deg": 0.0,
        },
    }
    return config


def collect_asset_paths(config: dict) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    a = config["assets"]
    for key in ("source_mesh", "source_fallback_mesh", "body_mesh", "head_mesh", "anim_blueprint_asset"):
        out.append((key, a[key]))
    for g in a["grooms"]:
        out.append(("groom:" + g["name"], g["asset"]))
        out.append(("groom_binding:" + g["name"], g["binding"]))
    for k, v in a["animations"].items():
        out.append(("anim:" + k, v["path"]))
    for k, v in a["material_bases"].items():
        out.append(("material:" + k, v))
    return out


def main() -> int:
    project, target_root = detect_roots()
    config = build_config()
    missing = []
    total = 0
    for label, path in collect_asset_paths(config):
        disk = asset_disk_path(project, path)
        if not disk.exists():
            missing.append((label, path, str(disk)))
        else:
            total += disk.stat().st_size
    if missing:
        for label, path, disk in missing:
            print(f"[MISSING] {label}: {path} -> {disk}", file=sys.stderr)
        return 1
    out = target_root / "Content" / "Data" / "threebody-hero-next.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes((json.dumps(config, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(f"[OK] wrote {out}")
    print(f"[OK] verified {len(collect_asset_paths(config))} asset/object references, serialized asset bytes={total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
