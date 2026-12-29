#!/usr/bin/env python3
"""Lightweight offline verifier + placement/manifest generator (no Blender, no UE, no network)."""
from __future__ import annotations
import datetime as dt
import hashlib
import json
import math
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]       # Stage/World/PalaceArt
PROJECT = ROOT.parents[2]                         # E:\Projects\ThreeBody


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT)).replace("\\", "/")


# ---- source-of-truth runtime anchors ----
PORTAL = (661.5, -151.9)
CENTER = (676.0, -208.0)
GROUND = 37.6
APEX_Z = 141.6
dx, dz = CENTER[0] - PORTAL[0], CENTER[1] - PORTAL[1]
D = math.hypot(dx, dz)
inward = (dx / D, dz / D)
lateral = (-inward[1], inward[0])   # runtime LatX=OutZ, LatZ=-OutX ; +X dominant
if lateral[0] < 0:
    lateral = (-lateral[0], -lateral[1])
yaw_rad = math.atan2(inward[1], inward[0])
yaw_deg = math.degrees(yaw_rad)
UP = (0.0, 0.0, 1.0)
ORIGIN_WORLD = (PORTAL[0], PORTAL[1], GROUND)
ORIGIN_UE_CM = (round(PORTAL[0] * 100, 3), round(PORTAL[1] * 100, 3), round(GROUND * 100, 3))


def local_to_world(x, y, z):
    return (ORIGIN_WORLD[0] + x * inward[0] + y * lateral[0],
            ORIGIN_WORLD[1] + x * inward[1] + y * lateral[1],
            ORIGIN_WORLD[2] + z)


# Parse generated C++ corners and constants (read-only)
cpp = (PROJECT / "Source" / "ThreeBody" / "Generated" / "ThreeBodyWorldData.cpp").read_text(encoding="utf-8-sig", errors="replace")
m = re.search(r"PyramidCorners\[4\]\s*=\s*\{(.*?)\};", cpp, re.S)
corners_cpp = [(float(a), float(b)) for a, b in re.findall(r"\{\s*([-0-9.]+)f?\s*,\s*([-0-9.]+)f?\s*\}", m.group(1))] if m else []
corners_local = [(0.0, 0.0), (D, -D), (2 * D, 0.0), (D, D)]
corners_calc_world = [(round(local_to_world(x, y, 0.2)[0], 3), round(local_to_world(x, y, 0.2)[1], 3)) for x, y in corners_local[:]]  # z world irrelevant for x/z check
# local z=0.2 corresponds to tier-1 base height 37.8, same plan position as official corners
corner_match = []
for (cx, cz), (ox, oz) in zip(corners_calc_world, corners_cpp):
    err = math.hypot(cx - ox, cz - oz)
    corner_match.append({"computed_xz": [cx, cz], "official_xz": [ox, oz], "error_m": round(err, 6)})

consts = {}
for key in ["PyramidCenterX", "PyramidCenterZ", "PyramidGround", "PortalX", "PortalZ", "PortalNormalX", "PortalNormalZ"]:
    mm = re.search(r"const float " + key + r"\s*=\s*([-0-9.]+)f;", cpp)
    consts[key] = float(mm.group(1)) if mm else None
apex_world = local_to_world(D, 0, 104.0)
apex_ok = abs(apex_world[0] - CENTER[0]) < 1e-4 and abs(apex_world[1] - CENTER[1]) < 1e-4 and abs(apex_world[2] - APEX_Z) < 1e-4

# ---- baseline / protected file verification ----
baseline = json.loads((ROOT / "Governance" / "baseline_hashes.json").read_text(encoding="utf-8"))
protected_checked = protected_changed = protected_missing = 0
changed_list = []
for r, exp in baseline["protected_files_before"].items():
    p = PROJECT / r
    if exp.get("missing"):
        continue
    if not p.exists():
        protected_missing += 1; changed_list.append({"path": r, "state": "missing"}); continue
    protected_checked += 1
    got = sha256(p)
    if got != exp["sha256"]:
        protected_changed += 1; changed_list.append({"path": r, "state": "changed", "expected": exp["sha256"], "got": got})

# ---- outputs & FBX headers ----
build = json.loads((ROOT / "Build" / "build_report.json").read_text(encoding="utf-8"))
fbx_files = sorted((ROOT / "Exports").glob("*.fbx")) + sorted((ROOT / "Exports" / "Collision").glob("*.fbx"))
fbx_info = []
for f in fbx_files:
    head = f.open("rb").read(23)
    fbx_info.append({"path": rel(f), "bytes": f.stat().st_size, "sha256": sha256(f), "fbx_binary_header": head.startswith(b"Kaydara FBX Binary")})
all_fbx_ok = all(x["fbx_binary_header"] for x in fbx_info)

tex_manifest = json.loads((ROOT / "Exports" / "Textures" / "texture_manifest.json").read_text(encoding="utf-8"))
tex_missing = []
for mid, entry in tex_manifest["stone"].items():
    for k, v in entry["maps"].items():
        if isinstance(v, dict) and v.get("path"):
            pp = ROOT / v["path"]
            if not pp.exists(): tex_missing.append(str(pp))
for sid, entry in tex_manifest["scans"].items():
    for k, v in entry["outputs"].items():
        if not (ROOT / v).exists(): tex_missing.append(v)
for f in ["T_Palace_Bronze_BC.png", "T_Palace_Bronze_R.png", "T_Palace_Bronze_M.png", "T_Palace_Bronze_AO.png", "T_Palace_Bronze_N_DX.png", "T_Palace_Bronze_N_GL.png"]:
    if not (ROOT / "Exports" / "Textures" / "Bronze" / f).exists(): tex_missing.append("Bronze/" + f)

# ---- budget arithmetic ----
a = build["assets"]
lod_tris = {
    "BlackPyramid": [a[f"SM_Palace_BlackPyramid_LOD{i}"]["tris"] for i in range(4)],
    "GateTunnel": [a[f"SM_Palace_GateTunnel_LOD{i}"]["tris"] for i in range(3)],
    "GateFlanks": [a[f"SM_Palace_GateFlanks_LOD{i}"]["tris"] for i in range(3)],
}
lod0_total = lod_tris["BlackPyramid"][0] + lod_tris["GateTunnel"][0] + lod_tris["GateFlanks"][0]
lod1_total = lod_tris["BlackPyramid"][1] + lod_tris["GateTunnel"][1] + lod_tris["GateFlanks"][1]
lod2_total = lod_tris["BlackPyramid"][2] + lod_tris["GateTunnel"][2] + lod_tris["GateFlanks"][2]

# ---- placement.json ----
junction_local = (46.0, 0.0, 0.30)
junction_world = local_to_world(*junction_local)
placement = {
    "schema": "palaceart_placement_v1",
    "source_basis": {
        "generated_data": "Source/ThreeBody/Generated/ThreeBodyWorldData.cpp/.h",
        "director": "Source/ThreeBody/ThreeBodyWorldDirector.cpp::BuildPyramidAndGate (read-only reference)",
        "caster_reference": "docs/UE5/CAST_REFERENCE.md",
        "chapter8_local_only": "reference/三体(电子书)/第8章 三体、周文王、长夜(2).txt (read locally, never copied)",
        "arrival_concept": "Web/docs/media/chaoge/arrival.png (visual reference only, never copied)",
    },
    "runtime_anchors_m": {
        "portal_center_xz": list(PORTAL), "pyramid_center_xz": list(CENTER), "pyramid_ground_z": GROUND,
        "pyramid_apex_abs_z": APEX_Z, "corner_radius_at_tier1_base_m": round(D, 6),
        "inward_xz": [inward[0], inward[1]], "lateral_xz": [lateral[0], lateral[1]],
        "yaw_deg_ue_local_x_to_inward": round(yaw_deg, 4), "yaw_rad": yaw_rad,
    },
    "local_frame": {
        "origin_runtime_world_m": list(ORIGIN_WORLD),
        "origin_world_ue_cm": list(ORIGIN_UE_CM),
        "ue_local_axes": {"+X": "inward (portal -> pyramid centre) = workspace inward", "+Y": "lateral = runtime (LatX, LatZ) = (0.9683, 0.25)", "+Z": "up"},
        "blender_to_ue_numeric": "identical local numeric values (metres -> centimetres x100); FBX export axis_forward=-Y, axis_up=Z, FBX_SCALE_UNITS, no space transform",
    },
    "actor_transform_ue": {
        "location_cm": list(ORIGIN_UE_CM), "rotation_roll_pitch_yaw_deg": [0.0, 0.0, round(yaw_deg, 4)], "scale": [1.0, 1.0, 1.0],
        "note": "All three mesh classes share this exact transform. LOD0 of each class occupies the same local origin.",
    },
    "assets": {
        "pyramid": {"ue_path_suggestion": "/Game/Chaoge/PalaceArt/Meshes/SM_Palace_BlackPyramid", "lods": {"LOD0": "Exports/SM_Palace_BlackPyramid_LOD0.fbx", "LOD1": "Exports/SM_Palace_BlackPyramid_LOD1.fbx", "LOD2": "Exports/SM_Palace_BlackPyramid_LOD2.fbx", "LOD3": "Exports/SM_Palace_BlackPyramid_LOD3.fbx"}},
        "gate_tunnel": {"ue_path_suggestion": "/Game/Chaoge/PalaceArt/Meshes/SM_Palace_GateTunnel", "lods": {"LOD0": "Exports/SM_Palace_GateTunnel_LOD0.fbx", "LOD1": "Exports/SM_Palace_GateTunnel_LOD1.fbx", "LOD2": "Exports/SM_Palace_GateTunnel_LOD2.fbx"}},
        "gate_flanks": {"ue_path_suggestion": "/Game/Chaoge/PalaceArt/Meshes/SM_Palace_GateFlanks", "lods": {"LOD0": "Exports/SM_Palace_GateFlanks_LOD0.fbx", "LOD1": "Exports/SM_Palace_GateFlanks_LOD1.fbx", "LOD2": "Exports/SM_Palace_GateFlanks_LOD2.fbx"}},
        "collision": {"pyramid": "Exports/Collision/SM_Palace_BlackPyramid_Col.fbx", "gate_tunnel": "Exports/Collision/SM_Palace_GateTunnel_Col.fbx", "recommended_setup": "Use Complex As Simple on the imported low-poly collision meshes; keep them non-rendering"},
    },
    "tunnel_handoff": {
        "junction_plane_local_x_m": 46.0, "junction_floor_center_local_m": list(junction_local),
        "junction_world_m": [round(v, 4) for v in junction_world], "junction_world_ue_cm": [round(v * 100, 2) for v in junction_world],
        "clear_opening_at_junction_m": {"width": 3.05, "height": 2.35, "floor_local_z": 0.30},
        "note": "Far end is open; attach the future palace-hall interior segment at local X=46.0. No geometry closes the opening; Preview_TunnelEnd_Black is render-only and excluded from every FBX.",
    },
    "clearance_m_and_walkability": {
        "threshold_floor_local_z": 0.30, "portal_low_opening": {"x_local": [0.0, 1.34], "lateral_y": [-1.525, 1.525], "z_local": [0.30, 1.98], "clear_width_m": 3.05, "clear_height_m": 1.68},
        "inner_tunnel": {"x_local": [1.34, 46.30], "half_width_to_z_2p10": 1.525, "corbel_1": {"z": [2.10, 2.36], "half_width": 1.425}, "corbel_2": {"z": [2.36, 2.65], "half_width": 1.325}, "max_center_height_above_floor_m": 2.35},
        "steps_local_tops_z": {"forecourt": 0.025, "step2": 0.10, "step1": 0.20, "landing_threshold": 0.30, "max_riser_m": 0.10},
        "nematic_clear_corridor_test": build["clearance_check"]["pass"], "clear_test_violations": build["clearance_check"]["violation_count"],
        "clear_test_boxes_local_m": build["clearance_check"]["boxes"],
        "note": "Clearances verified against LOD0 placed block AABBs. Collision meshes preserve the same portal/tunnel envelope. Three.js/UE capsule radius should be <=0.45 m; low portal requires crouch (1.68 m clear height).",
    },
    "torch_light_sockets_suggested_only": {
        "note": "Preview point-light coordinates used to light the offline renders; not exported geometry. Formal G-zone fires (ThreeBodyWorldData::Fires[14..16]) remain authoritative in project. Mount positions are on/facing the facade or tunnel walls, never inside the 3.05 m clear width below 2.05 m except a 0.10 m wall sconce margin.",
        "exterior": [{"id": "Torch_Ext_L", "preview_light_local_m": [-1.45, 3.65, 1.80], "suggested_mount_local_m": [-0.76, 3.32, 1.72], "facing": [-1, 0, 0]},
                     {"id": "Torch_Ext_R", "preview_light_local_m": [-1.45, -3.65, 1.80], "suggested_mount_local_m": [-0.76, -3.32, 1.72], "facing": [-1, 0, 0]}],
        "interior": [{"id": "Torch_In_01", "local_m": [8.0, 1.35, 1.60], "wall": "+Y"}, {"id": "Torch_In_02", "local_m": [16.0, -1.35, 1.72], "wall": "-Y"},
                     {"id": "Torch_In_03", "local_m": [24.0, 1.35, 1.72], "wall": "+Y"}, {"id": "Torch_In_04", "local_m": [32.0, -1.35, 1.72], "wall": "-Y"},
                     {"id": "Torch_In_05", "local_m": [40.0, 1.35, 1.72], "wall": "+Y"}],
    },
    "lod_policy_suggestion": {
        "pyramid": {"screen_sizes": [1.0, 0.30, 0.10, 0.025], "cull_distance_cm": 200000, "tris": lod_tris["BlackPyramid"]},
        "gate_tunnel": {"screen_sizes": [1.0, 0.22, 0.055], "cull_distance_cm": 12000, "tris": lod_tris["GateTunnel"], "note": "load lazily only near G; LOD0 required within 14 m of the portal"},
        "gate_flanks": {"screen_sizes": [1.0, 0.22, 0.055], "cull_distance_cm": 16000, "tris": lod_tris["GateFlanks"]},
        "totals_lod0_lod1_lod2_lod3": [lod0_total, lod1_total, lod2_total, lod_tris["BlackPyramid"][3]],
        "note": "Screen sizes are starting points for UE LOD settings; verify on target hardware.",
    },
    "dependency_and_workflow": {
        "blender_source_scene": "Blender/Chaoge_PalaceArt.blend (editable, relative texture paths, render-only helpers in collection 90_RenderOnly_HiddenInExport)",
        "formal_ue_workflow": "See Docs/UE_IMPORT_PLAN.md and Patches/README.md; nothing was merged or run in UE.",
        "no_new_runtime_plugins": True, "no_new_libraries": True, "no_external_services_at_runtime": True,
    },
}
(ROOT / "Exports" / "placement.json").write_text(json.dumps(placement, ensure_ascii=False, indent=2), encoding="utf-8")

alignment = {
    "schema": "palaceart_alignment_check_v1",
    "generated_source_values": consts,
    "portal_xz": list(PORTAL), "center_xz": list(CENTER), "ground_z": GROUND,
    "D_corner_radius_m": D, "inward": inward, "lateral": lateral, "yaw_deg": yaw_deg,
    "official_corners_xz": corners_cpp, "computed_corners_xz": corners_calc_world,
    "corner_max_error_m": max(c["error_m"] for c in corner_match), "corner_matches": corner_match,
    "apex_world_m": apex_world, "apex_abs_error_m": [abs(apex_world[0] - CENTER[0]), abs(apex_world[1] - CENTER[1]), abs(apex_world[2] - APEX_Z)],
    "apex_ok": apex_ok,
    "portal_axis_dot_check": (inward[0] * (-consts["PortalNormalX"]) + inward[1] * (-consts["PortalNormalZ"])) / math.hypot(consts["PortalNormalX"], consts["PortalNormalZ"]),
    "tiers_local_z_relative_to_ground": build["assets"]["SM_Palace_BlackPyramid_LOD0"]["bounds_local_m"],
    "pendulums_and_formal_project": "not modified; protected files (including ThreeBodyWorldData.cpp/.h and ThreeBodyWorldDirector.cpp) hash-verified unchanged",
    "pass": (max(c["error_m"] for c in corner_match) < 1e-3 and apex_ok and protected_changed == 0 and protected_missing == 0),
}
(ROOT / "Exports" / "alignment_check.json").write_text(json.dumps(alignment, ensure_ascii=False, indent=2), encoding="utf-8")

previews_expected = ["01_day_side_3q.png", "02_night_side_3q.png", "03_portal_close_dusk.png", "04_tunnel_interior.png"]
previews = {}
previews_ok = True
import struct
for fn in previews_expected:
    pp = ROOT / "Exports" / "Previews" / fn
    if not pp.exists():
        previews[fn] = {"exists": False}; previews_ok = False; continue
    raw = pp.open("rb").read(24)
    w, h = struct.unpack(">II", raw[16:24]) if raw[:8] == b"\x89PNG\r\n\x1a\n" else (0, 0)
    previews[fn] = {"exists": True, "width": w, "height": h, "bytes": pp.stat().st_size, "sha256": sha256(pp)}
    if (w, h) != (1440, 900):
        previews_ok = False

verify = {
    "schema": "palaceart_verify_report_v1",
    "ran_local": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    "memory_recovery_context_at_verify": {
        "saved_recoverywen_restored_md_exists": (PROJECT / "Saved" / "RecoveryWen" / "RESTORED.md").exists(),
        "stage_assemblybudget_assembly_active_flag_exists": (PROJECT / "Stage" / "Characters" / "AssemblyBudget" / "ASSEMBLY_ACTIVE.flag").exists(),
        "note": "Offline verifier only checks marker existence; no UE or process interaction.",
    },
    "checks": {
        "protected_files_checked": protected_checked, "protected_changed": protected_changed, "protected_missing": protected_missing,
        "protected_changes": changed_list,
        "alignment_pass": alignment["pass"],
        "fbx_files": len(fbx_info), "fbx_all_valid_binary_headers": all_fbx_ok,
        "textures_missing": len(tex_missing), "texture_missing_list": tex_missing,
        "clearance_pass": build["clearance_check"]["pass"], "clearance_violations": build["clearance_check"]["violation_count"],
        "previews_present": sorted([p.name for p in (ROOT / "Exports" / "Previews").glob("*.png")]) if (ROOT / "Exports" / "Previews").exists() else [],
        "previews_final_ok": previews_ok, "previews": previews,
        "no_c_drive_stage_residue": not Path("C:/Stage").exists(),
    },
    "budget": {"triangles": lod_tris, "lod_totals": {"LOD0": lod0_total, "LOD1": lod1_total, "LOD2": lod2_total, "LOD3_pyramid_only": lod_tris["BlackPyramid"][3]},
               "collision_tris": {"gate_tunnel": build["collision"]["SM_Palace_GateTunnel_Col"]["tris"], "pyramid": build["collision"]["SM_Palace_BlackPyramid_Col"]["tris"]}},
    "fbx": fbx_info,
    "alignment": alignment,
}
verify["pass"] = all([protected_changed == 0, protected_missing == 0, alignment["pass"], all_fbx_ok, len(tex_missing) == 0, build["clearance_check"]["pass"], not Path("C:/Stage").exists(), previews_ok])
(ROOT / "Build" / "verify_report.json").write_text(json.dumps(verify, ensure_ascii=False, indent=2), encoding="utf-8")
print("verify pass:", verify["pass"])
print("protected", protected_checked, "changed", protected_changed, "missing", protected_missing)
print("fbx", len(fbx_info), "all_ok", all_fbx_ok, "tex_missing", len(tex_missing))
print("alignment corner max err", alignment["corner_max_error_m"], "yaw_deg", round(yaw_deg, 4), "D", round(D, 6))
print("cross dot", round(alignment["portal_axis_dot_check"], 6), "apex", [round(x, 4) for x in apex_world])
print("lod totals", lod0_total, lod1_total, lod2_total, lod_tris["BlackPyramid"][3])
