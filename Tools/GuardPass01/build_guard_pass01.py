#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build Content/Data/threebody-guard-pass01.json for the persisted ThreeBody guard integration.

Only references a small, explicitly chosen subset of the already installed
/Game/Guard packages (body, head, ABP, two bound grooms, one hidden source mesh
and a few demo animation sequences used as retarget sources). Never references
BP_Guard, demo cameras/input, ABP_Unarmed, demo maps or prototype props.
"""
from __future__ import annotations

import json
import math
import pathlib
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORLD = json.loads((ROOT / "Content/Data/chaoge-world.json").read_text(encoding="utf-8"))
TERRAIN_BIN = (ROOT / "Content/Data/chaoge-terrain.bin").read_bytes()
COLS, ROWS = 513, 257
HEIGHTS = list(struct.unpack("<%df" % (COLS * ROWS), TERRAIN_BIN))
ORIGIN_X, ORIGIN_Z, CELL = -768.0, -384.0, 3.0


def terrain_y(x: float, z: float) -> float:
    fx = max(0.0, min(COLS - 1.001, (x - ORIGIN_X) / CELL))
    fz = max(0.0, min(ROWS - 1.001, (z - ORIGIN_Z) / CELL))
    ix, iz = int(fx), int(fz)
    tx, tz = fx - ix, fz - iz
    h00 = HEIGHTS[iz * COLS + ix]
    h10 = HEIGHTS[iz * COLS + ix + 1]
    h01 = HEIGHTS[(iz + 1) * COLS + ix]
    h11 = HEIGHTS[(iz + 1) * COLS + ix + 1]
    return (h00 * (1 - tx) + h10 * tx) * (1 - tz) + (h01 * (1 - tx) + h11 * tx) * tz


def seg_dist(px: float, pz: float, ax: float, az: float, bx: float, bz: float) -> float:
    dx, dz = bx - ax, bz - az
    l2 = dx * dx + dz * dz
    t = 0.0 if l2 <= 1e-9 else max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / l2))
    return math.hypot(px - (ax + t * dx), pz - (az + t * dz))


def polyline_dist(x: float, z: float, pts) -> float:
    return min(seg_dist(x, z, *pts[i], *pts[i + 1]) for i in range(len(pts) - 1))


def asset_disk_path(game_path: str) -> pathlib.Path:
    assert game_path.startswith("/Game/"), game_path
    rel = game_path[len("/Game/"):]
    leaf = rel.rsplit("/", 1)[-1]
    obj = leaf.split(".", 1)[0]
    return ROOT / "Content" / (rel.rsplit("/", 1)[0] if "/" in rel else "") / (obj + ".uasset")


# ---- Only the minimal /Game/Guard subset needed for the gate guards ----
ASSETS = {
    "source_mesh": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SKM_Quinn_Simple.SKM_Quinn_Simple",
    "source_fallback_mesh": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SKM_Manny_Simple.SKM_Manny_Simple",
    "body_mesh": "/Game/Guard/Characters/Guard/SK_Guard.SK_Guard",
    "head_mesh": "/Game/Guard/Characters/Guard/SK_Guard_Head.SK_Guard_Head",
    "anim_blueprint": "/Game/Guard/Blueprints/ABP_Guard.ABP_Guard_C",
    "grooms": [
        {
            "name": "Groom1",
            "asset": "/Game/Guard/Characters/Guard/GRM_Guard1.GRM_Guard1",
            "binding": "/Game/Guard/Characters/Guard/GRM_Guard1_Binding.GRM_Guard1_Binding",
        },
        {
            "name": "Groom2",
            "asset": "/Game/Guard/Characters/Guard/GRM_Guard2.GRM_Guard2",
            "binding": "/Game/Guard/Characters/Guard/GRM_Guard2_Binding.GRM_Guard2_Binding",
        },
    ],
    "animations": {
        "idle": {
            "label": "站岗待机",
            "path": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle.MM_Idle",
            "loop": True,
            "rate": 1.0,
        },
        "walk": {
            "label": "巡行",
            "path": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/Walk/MF_Unarmed_Walk_Fwd.MF_Unarmed_Walk_Fwd",
            "loop": True,
            "rate": 1.0,
        },
        "jog": {
            "label": "疾行",
            "path": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/Jog/MF_Unarmed_Jog_Fwd.MF_Unarmed_Jog_Fwd",
            "loop": True,
            "rate": 1.0,
        },
        "attack": {
            "label": "戒备劈斩",
            "path": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/Attack/MM_Attack_01.MM_Attack_01",
            "loop": True,
            "rate": 1.0,
        },
    },
}

# ---- Walled gate geometry (kept in sync with ThreeBodyWorldDirector.cpp BuildPyramidAndGate) ----
PYR = WORLD["pyramid"]
PORTAL_X, PORTAL_Z = float(PYR["portal"]["x"]), float(PYR["portal"]["z"])
NX, NZ = float(PYR["portal"]["normalX"]), float(PYR["portal"]["normalZ"])
TX, TZ = -NZ, NX  # tangent; +lateral is 90 deg CCW from outward normal in (x,z)
NORMAL_YAW_DEG = math.degrees(math.atan2(NZ, NX))
PORTAL_BASE_Y = float(PYR["ground"]) + 0.20 - 0.05
# 门前平台（PortalBlock 9.8 x 1.5 x 4.4, Lx=0, Uy=-0.62, Dz=2.9）顶面：深 0.7..5.1 m，宽 +-4.9 m。
# 主金线斜穿台阶左半侧（局部横向约 +3.6 m），故双卫士分列洞门两侧平台前缘、避开金线走廊。
PLATFORM_TOP_Y = PORTAL_BASE_Y - 0.62 + 0.75  # 0.13 above portal base = 37.88 m
PLATFORM_HALF_W = 4.9
PLATFORM_DEPTH_MIN, PLATFORM_DEPTH_MAX = 0.7, 5.1
GUARD_DEPTH_M = 2.35
GUARD_LATERAL_M = 4.30
GUARD_INWARD_YAW_DEG = 12.0
MESH_YAW_OFFSET_DEG = -90.0  # same +Y skinned mesh convention as Bo; corrected only if PIE shows otherwise


def portal_point(depth_m: float, lateral_m: float) -> tuple[float, float]:
    return (PORTAL_X + NX * depth_m + TX * lateral_m, PORTAL_Z + NZ * depth_m + TZ * lateral_m)


GUARDS = []
for gid, role, lat, yaw_off, phase in (
    ("GuardGateL", "王宫洞门卫士·左", GUARD_LATERAL_M, -GUARD_INWARD_YAW_DEG, 0.0),
    ("GuardGateR", "王宫洞门卫士·右", -GUARD_LATERAL_M, GUARD_INWARD_YAW_DEG, 0.43),
):
    gx, gz = portal_point(GUARD_DEPTH_M, lat)
    GUARDS.append({
        "id": gid,
        "role": role,
        "x_cm": round(gx * 100.0, 2),
        "y_cm": round(gz * 100.0, 2),
        "z_cm": round(PLATFORM_TOP_Y * 100.0, 2),
        "yaw_deg": round(NORMAL_YAW_DEG + yaw_off, 2),
        "mesh_yaw_offset_deg": MESH_YAW_OFFSET_DEG,
        "scale": 1.0,
        "idle_phase": phase,
        "idle_anim": "idle",
        "surface": "wangong_portal_front_platform",
    })

# ---- Dedicated inspection camera (G) ----
CAM_DEPTH_M = 8.15
CAM_LATERAL_M = 0.0
cam_x, cam_z = portal_point(CAM_DEPTH_M, CAM_LATERAL_M)
cam_y = PLATFORM_TOP_Y + 1.52
LOOK_DEPTH_M = 2.65
LOOK_LATERAL_M = 0.0
look_x, look_z = portal_point(LOOK_DEPTH_M, LOOK_LATERAL_M)
look_y = PLATFORM_TOP_Y + 1.06
ENV_CENTER_DEPTH_M = 3.40
ENV_CENTER_M = (ENV_CENTER_DEPTH_M, 0.0)
ENV_CENTER_CM = [round(v * 100.0, 2) for v in (*portal_point(ENV_CENTER_DEPTH_M, 0.0), PLATFORM_TOP_Y + 1.15)]
ENV_ACTIVE_RADIUS_CM = 3200.0


def portal_cm(depth_m: float, lat_m: float, y_m: float) -> list[float]:
    x, z = portal_point(depth_m, lat_m)
    return [round(x * 100.0, 2), round(z * 100.0, 2), round(y_m * 100.0, 2)]


def guard_pt(g: dict, fwd_m: float, right_m: float, up_m: float) -> list[float]:
    """Approximate guard head (root + forward 0.11 m + 1.70 m) and offset in guard local forward/right/up (m)."""
    yr = math.radians(g["yaw_deg"])
    fx, fz = math.cos(yr), math.sin(yr)
    rx, rz = -math.sin(yr), math.cos(yr)
    gx, gz = g["x_cm"] / 100.0, g["y_cm"] / 100.0
    hx, hz = gx + fx * 0.11, gz + fz * 0.11
    hy = PLATFORM_TOP_Y + 1.70
    x = hx + fx * fwd_m + rx * right_m
    z = hz + fz * fwd_m + rz * right_m
    return [round(x * 100.0, 2), round(z * 100.0, 2), round((hy + up_m) * 100.0, 2)]


GUARD_R = next(g for g in GUARDS if g["id"] == "GuardGateR")
GUARD_L = next(g for g in GUARDS if g["id"] == "GuardGateL")
LIGHTS = [
    # Local portal environment lights (near G or preview only; no shadows).
    {"name": "EnvGateWarm", "mode": "environment", "role": "洞门火盆暖光·环境主光",
     "loc_cm": portal_cm(5.2, 0.0, 41.40), "intensity": 22000.0, "radius_cm": 3000.0,
     "color": [1.0, 0.60, 0.34], "source_radius_cm": 25.0, "specular_scale": 0.15, "pulse": 0.045, "phase": 0.0},
    {"name": "EnvGateCool", "mode": "environment", "role": "檐口天光冷辅",
     "loc_cm": portal_cm(6.4, 0.0, 43.60), "intensity": 9000.0, "radius_cm": 3600.0,
     "color": [0.50, 0.64, 0.95], "source_radius_cm": 40.0, "specular_scale": 0.06, "pulse": 0.015, "phase": 1.3},
    {"name": "EnvLintelWarm", "mode": "environment", "role": "洞门檐口/门柱暖补光",
     "loc_cm": portal_cm(3.6, 0.0, 42.50), "intensity": 6500.0, "radius_cm": 1200.0,
     "color": [1.0, 0.65, 0.42], "source_radius_cm": 18.0, "specular_scale": 0.12, "pulse": 0.035, "phase": 3.3},
    {"name": "EnvWallWashR", "mode": "environment", "role": "右翼岩壁洗墙·暖轮廓",
     "loc_cm": portal_cm(-1.10, -5.10, 40.90), "intensity": 9000.0, "radius_cm": 1500.0,
     "color": [0.92, 0.78, 0.62], "source_radius_cm": 20.0, "specular_scale": 0.10, "pulse": 0.030, "phase": 0.7},
    {"name": "EnvWallWashL", "mode": "environment", "role": "左翼岩壁洗墙·夕阳反弹",
     "loc_cm": portal_cm(-1.10, 5.10, 40.90), "intensity": 8000.0, "radius_cm": 1500.0,
     "color": [0.95, 0.72, 0.46], "source_radius_cm": 20.0, "specular_scale": 0.10, "pulse": 0.030, "phase": 2.1},
    # Preview-only beauty rig (G preview): face key / cool fill / hair-armor rim.
    {"name": "PreviewKeyR", "mode": "preview", "role": "右卫士面部主光（暖）",
     "loc_cm": guard_pt(GUARD_R, 1.15, 0.40, 0.30), "intensity": 1800.0, "radius_cm": 650.0,
     "color": [1.0, 0.86, 0.74], "source_radius_cm": 10.0, "specular_scale": 0.30, "pulse": 0.0, "phase": 0.0},
    {"name": "PreviewFillR", "mode": "preview", "role": "右卫士冷辅光（暗侧提亮）",
     "loc_cm": guard_pt(GUARD_R, 1.05, -0.85, -0.10), "intensity": 900.0, "radius_cm": 600.0,
     "color": [0.58, 0.70, 1.0], "source_radius_cm": 14.0, "specular_scale": 0.15, "pulse": 0.0, "phase": 0.0},
    {"name": "PreviewRimR", "mode": "preview", "role": "右卫士发丝/衣甲轮廓光",
     "loc_cm": guard_pt(GUARD_R, -0.55, 0.25, 0.95), "intensity": 850.0, "radius_cm": 450.0,
     "color": [1.0, 0.78, 0.58], "source_radius_cm": 8.0, "specular_scale": 0.50, "pulse": 0.0, "phase": 0.0},
    {"name": "PreviewFillL", "mode": "preview", "role": "左卫士阴影侧补光",
     "loc_cm": guard_pt(GUARD_L, 1.05, -0.72, 0.05), "intensity": 900.0, "radius_cm": 600.0,
     "color": [0.62, 0.74, 1.0], "source_radius_cm": 12.0, "specular_scale": 0.15, "pulse": 0.0, "phase": 0.0},
]

CONFIG = {
    "schema": 1,
    "pass": "GUARD_PASS01",
    "generated_by": "Tools/GuardPass01/build_guard_pass01.py",
    "naming": "ThreeBody",
    "truth": {
        "package": "Chinese Ancient Guard (ankagamestudio, personal licence, installed under /Game/Guard)",
        "role": "朝歌王宫洞门卫士（关隘/城门守卫）；G 键专属验收相机与 F 键动作循环，不进入 A–B 原著主线",
        "retarget": "ABP_Guard RetargetFrom=ParentSkeletalMeshComponent；隐藏源网格播放示例序列，守卫本体原地重定向",
        "low_spec": "仅在接近王宫洞门或按 G 进入验收时懒加载 12 个引用资产；关闭 ChaosCloth/Groom 模拟与 Groom 阴影，守卫仅 1 级 LOD 时自动钳制到 LOD0；范围外停 tick/隐藏，动作按需逐条加载",
        "cold_load_note": "首次在编辑器加载时派生数据/贴图压缩构建约 34s；DDC 与包缓存热后同一关卡按需加载 <1s",
        "lighting": "局部环境 5 灯（洞门火盆暖光 22000cd/3000cm、檐口冷天光 9000cd/3600cm、檐口暖补光 6500cd/1200cm、左右岩壁洗墙 9000/8000cd/1500cm）仅接近洞门或预览时启用；预览专用 4 灯（右主光 1800cd、右冷辅 900cd、右轮廓 850cd、左冷辅 900cd）；全部无阴影可移动点光，无后期曝光造假",
        "camera": "G 总览机位 depth 8.15m / 高 1.52m / FOV88 / 目标 depth 2.65m；近景机位由验收脚本按骨骼实时计算，优先卫士朝门一侧 3/4 机位避开纯黑金字塔墙面",
    },
    "assets": ASSETS,
    "performance": {
        "preload_radius_cm": 14000.0,
        "active_radius_cm": 14000.0,
        "body_forced_lod": 2,
        "head_forced_lod": 2,
        "body_cast_shadow": True,
        "head_cast_shadow": True,
        "groom_cast_shadow": False,
        "disable_cloth": True,
        "groom_simulation": False,
        "morph_expression": True,
        "blink_interval_sec": 5.2,
        "blink_seconds": 0.14,
        "stern_brow": 0.075,
        "stern_squint": 0.032,
        "stern_mouth_press": 0.038,
        "action_expression_gain": {
            "idle": 1.0,
            "walk": 0.55,
            "jog": 1.35,
            "attack": 2.65,
        },
    },
    "guards": GUARDS,
    "preview": {
        "trigger_key": "G",
        "action_key": "F",
        "hint": "G 进入/退出朝歌卫士验收预览 · F 切换动作",
        "camera_location_cm": [round(cam_x * 100.0, 2), round(cam_z * 100.0, 2), round(cam_y * 100.0, 2)],
        "camera_target_cm": [round(look_x * 100.0, 2), round(look_z * 100.0, 2), round(look_y * 100.0, 2)],
        "fov_deg": 88.0,
        "blend_seconds": 0.15,
        "env_center_cm": ENV_CENTER_CM,
        "env_active_radius_cm": ENV_ACTIVE_RADIUS_CM,
        "lights": LIGHTS,
        "actions": ["idle", "walk", "jog", "attack"],
    },
}

# ---- Offline validation ----
errors: list[str] = []
gold = [(float(p["x"]), float(p["z"])) for p in WORLD["routes"]["gold"]["points"]]
spawn_g = (float(WORLD["regions"][6]["x"]), float(WORLD["regions"][6]["z"]))
king = portal_point(9.5, 0.0)

for g in GUARDS:
    x, z = g["x_cm"] / 100.0, g["y_cm"] / 100.0
    depth = (x - PORTAL_X) * NX + (z - PORTAL_Z) * NZ
    lat = (x - PORTAL_X) * TX + (z - PORTAL_Z) * TZ
    if not (PLATFORM_DEPTH_MIN + 1.0 <= depth <= PLATFORM_DEPTH_MAX - 1.0):
        errors.append(f"{g['id']} depth {depth:.2f} outside platform usable band")
    if abs(lat) + 0.55 > PLATFORM_HALF_W + 1e-6:
        errors.append(f"{g['id']} lateral {lat:.2f} too close to platform edge")
    if abs(g["z_cm"] / 100.0 - PLATFORM_TOP_Y) > 1e-3:
        errors.append(f"{g['id']} feet not on front platform surface")
    route_d = polyline_dist(x, z, gold)
    if route_d < 1.45:
        errors.append(f"{g['id']} too close to gold route: {route_d:.2f} m")
    if math.hypot(x - king[0], z - king[1]) < 4.0:
        errors.append(f"{g['id']} too close to King figure")
    # Keep assignment of clearances inspectable in docs later.
    g["clearance_m"] = {
        "gold_route": round(route_d, 2),
        "king_figure": round(math.hypot(x - king[0], z - king[1]), 2),
        "g_spawn": round(math.hypot(x - spawn_g[0], z - spawn_g[1]), 2),
    }

if abs(portal_point(GUARD_DEPTH_M, GUARD_LATERAL_M)[0] - portal_point(GUARD_DEPTH_M, -GUARD_LATERAL_M)[0]) < 1e-6:
    errors.append("guard lateral degeneracy")

required = [ASSETS["source_mesh"], ASSETS["body_mesh"], ASSETS["head_mesh"], ASSETS["anim_blueprint"]]
required += [g["asset"] for g in ASSETS["grooms"]] + [g["binding"] for g in ASSETS["grooms"]]
required += [a["path"] for a in ASSETS["animations"].values()]
seen = set()
total_bytes = 0
for path in required:
    if path in seen:
        errors.append(f"duplicate asset reference {path}")
    seen.add(path)
    disk = asset_disk_path(path)
    if not disk.exists():
        errors.append(f"missing asset {path} -> {disk}")
    else:
        total_bytes += disk.stat().st_size
    if "/Demo/" in path and path not in (
        ASSETS["source_mesh"],
        *[a["path"] for a in ASSETS["animations"].values()],
    ):
        errors.append(f"unexpected demo dependency {path}")
    if "ABP_Unarmed" in path or "/BP_Guard." in path or "/Map/" in path:
        errors.append(f"forbidden heavyweight asset referenced: {path}")

fallback_disk = asset_disk_path(ASSETS["source_fallback_mesh"])
if not fallback_disk.exists():
    errors.append(f"missing fallback source mesh {ASSETS['source_fallback_mesh']}")

if len(ASSETS["grooms"]) != 2:
    errors.append("expected exactly two bound grooms")
if len(ASSETS["animations"]) != 4:
    errors.append("expected four on-demand animations")
if total_bytes > 70 * 1024 * 1024:
    errors.append(f"primary referenced asset bytes exceed 70MB budget: {total_bytes}")

if errors:
    print("ERRORS:")
    for e in errors:
        print(" -", e)
    sys.exit(1)

out = ROOT / "Content/Data/threebody-guard-pass01.json"
out.write_text(json.dumps(CONFIG, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"wrote {out.relative_to(ROOT)} bytes={out.stat().st_size}")
print(f"guards={len(GUARDS)} primary_assets={len(required)} primary_bytes={total_bytes} ({total_bytes/1048576:.2f} MiB) + optional_fallback={fallback_disk.stat().st_size}")
print(f"platform_top_y={PLATFORM_TOP_Y:.3f}m portal_base={PORTAL_BASE_Y:.3f}m normal_yaw={NORMAL_YAW_DEG:.2f}deg")
for g in GUARDS:
    print(f"  {g['id']} loc_cm=({g['x_cm']},{g['y_cm']},{g['z_cm']}) yaw={g['yaw_deg']} clear={g['clearance_m']}")
print(f"  preview_cam={CONFIG['preview']['camera_location_cm']} target={CONFIG['preview']['camera_target_cm']} fov={CONFIG['preview']['fov_deg']} lights={len(CONFIG['preview']['lights'])} env_radius={CONFIG['preview']['env_active_radius_cm']}")
for L in CONFIG["preview"]["lights"]:
    print(f"    light {L['name']} mode={L['mode']} I={L['intensity']:.0f} R={L['radius_cm']:.0f} loc={L['loc_cm']}")
