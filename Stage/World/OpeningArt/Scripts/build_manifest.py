#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build Stage/World/OpeningArt/manifest.json from the delivered files and evidence reports.

Offline only (no Unreal Editor, no MCP). Hashes, PNG sizes, GLB bounds and triangle counts are
measured from disk; import specs (TEXTURES / MESHES / MI_SPECS) are parsed from the AST of
Scripts/import_opening_art_ue.py without executing it.
"""
from __future__ import annotations

import ast
import datetime as _dt
import hashlib
import json
import pathlib
import struct

from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
TEX_DIR = STAGE / "SourceAssets" / "Textures"
MESH_DIR = STAGE / "SourceAssets" / "Meshes"
EVIDENCE = STAGE / "Evidence"

# Original uasset mapping (read-only source; matches Scripts/extract_meshes.py).
SOURCE_ASSETS = {
    "Crate": "Stage/Fab/DarkRuinsSample/Content/MS/3D/Old_Wooden_Crate_vkgrchzga/SM_Old_Wooden_Crate_vkgrchzga_01_N1.uasset",
    "CrateLid": "Stage/Fab/DarkRuinsSample/Content/MS/3D/Old_Wooden_Crate_vkgrchzga/SM_Old_Wooden_Crate_vkgrchzga_02_N1.uasset",
    "BranchA": "Stage/Fab/DarkRuinsSample/Content/MS/3D/Tree_Branch_pcsvQ/SM_Tree_Branch_pcsvQ_00_N1.uasset",
    "BranchB": "Stage/Fab/DarkRuinsSample/Content/MS/3D/Tree_Branch_pbbau/SM_Tree_Branch_pbbau_00_N1.uasset",
    "DeadTreeA": "Stage/Fab/DarkRuinsSample/Content/MS/3D/Dead_Tree_qlEtl/SM_Dead_Tree_qlEtl_01_N1.uasset",
    "DeadTreeB": "Stage/Fab/DarkRuinsSample/Content/MS/3D/Dead_Tree_rlthg/SM_Dead_Tree_rlthg_01_N1.uasset",
    "GrassA": "Stage/Fab/DarkRuinsSample/Content/MS/3D/Dry_Grass_tbbqejqr/SM_Dry_Grass_tbbqejqr_01_N1.uasset",
    "GrassB": "Stage/Fab/DarkRuinsSample/Content/MS/3D/Dry_Grass_tbbqejqr/SM_Dry_Grass_tbbqejqr_02_N1.uasset",
    "GrassC": "Stage/Fab/DarkRuinsSample/Content/MS/3D/Dry_Grass_tbbqejqr/SM_Dry_Grass_tbbqejqr_03_N1.uasset",
    "GrassD": "Stage/Fab/DarkRuinsSample/Content/MS/3D/Dry_Grass_tbbqejqr/SM_Dry_Grass_tbbqejqr_04_N1.uasset",
}
SOURCE_LOD = {
    "Crate": "LOD0 (payload 0, original scan ~1,000,000 tris)",
    "CrateLid": "LOD0 (payload 0, original scan ~1,000,000 tris)",
    "BranchA": "LOD0 (payload 0, original scan ~1,000,000 tris)",
    "BranchB": "LOD0 (payload 0, original scan ~1,000,000 tris)",
    "DeadTreeA": "LOD0 (original scan 29,734 tris, no decimation)",
    "DeadTreeB": "LOD0 (original scan 38,507 tris, no decimation)",
    "GrassA": "LOD1 (original payload 1, 1,106 tris)",
    "GrassB": "LOD1 (original payload 1, 851 tris)",
    "GrassC": "LOD1 (original payload 1, 412 tris)",
    "GrassD": "LOD1 (original payload 1, 488 tris)",
}
MESH_ROLE = {
    "SM_OpeningArt_CrateShell": "opening five-layer sand crate outer shell (lower crate x2 stacked + plank lid, front aperture cut, interior clutter cleared); attached to Box BodyRoot",
    "SM_OpeningArt_DeadTreeA": "12 outlying dead trees (ISM)",
    "SM_OpeningArt_DeadTreeB": "B hero dead tree index 0 (ISM, 10.5 m target height)",
    "SM_OpeningArt_BranchA": "B dry branch cluster ISM + wood pickup pieces",
    "SM_OpeningArt_BranchB": "B dry branch cluster ISM + wood pickup piece",
    "SM_OpeningArt_GrassA": "A-B dry grass variant A (ISM, ~230 instances across 4 variants)",
    "SM_OpeningArt_GrassB": "A-B dry grass variant B (ISM)",
    "SM_OpeningArt_GrassC": "A-B dry grass variant C (ISM)",
    "SM_OpeningArt_GrassD": "A-B dry grass variant D (short clump, ISM)",
    "SM_OpeningArt_Crate": "source scan lower crate body LOD (used x2 inside CrateShell; NOT imported to UE)",
    "SM_OpeningArt_CrateLid": "source scan plank lid LOD (used inside CrateShell; NOT imported to UE)",
}
OPERATION = {
    "SM_OpeningArt_Crate": "weld + Blender Decimate(Collapse) 1,000,000 -> 7,999 tris (original scan LOD optimization only, UV preserved, sharp angle 42 deg)",
    "SM_OpeningArt_CrateLid": "weld + Blender Decimate(Collapse) 1,000,000 -> 2,600 tris (original scan LOD optimization only, UV preserved, sharp angle 42 deg)",
    "SM_OpeningArt_CrateShell": "assembled from two transformed copies of SM_OpeningArt_Crate + SM_OpeningArt_CrateLid in existing procedural crate local coordinates; front aperture triangles cut (|Y|<39.5cm, 13.1<Z<88.5cm, X>15cm) and interior scan shelf/battens inside the sand-tray volume cleared (all-vertex cavity test); no new geometry",
    "SM_OpeningArt_DeadTreeA": "original scan LOD0 welded/re-exported, 29,734 tris unchanged (sharp angle 78 deg)",
    "SM_OpeningArt_DeadTreeB": "original scan LOD0 welded/re-exported, 38,507 tris unchanged (sharp angle 78 deg)",
    "SM_OpeningArt_BranchA": "weld + Blender Decimate(Collapse) 999,897 -> 3,200 tris (UV preserved, sharp angle 70 deg)",
    "SM_OpeningArt_BranchB": "weld + Blender Decimate(Collapse) 999,928 -> 2,400 tris (UV preserved, sharp angle 70 deg)",
    "SM_OpeningArt_GrassA": "original scan LOD1 re-exported, 1,106 tris unchanged",
    "SM_OpeningArt_GrassB": "original scan LOD1 re-exported, 851 tris unchanged",
    "SM_OpeningArt_GrassC": "original scan LOD1 re-exported, 412 tris unchanged",
    "SM_OpeningArt_GrassD": "original scan LOD1 re-exported, 488 tris unchanged",
}


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_import_specs():
    src = (HERE / "import_opening_art_ue.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    found = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in ("TEXTURES", "MESHES", "MI_SPECS"):
                found[name] = ast.literal_eval(node.value)
    missing = [k for k in ("TEXTURES", "MESHES", "MI_SPECS") if k not in found]
    if missing:
        raise RuntimeError("import script missing spec constants: %s" % missing)
    return found["TEXTURES"], found["MESHES"], found["MI_SPECS"]


def read_glb_stats(path: pathlib.Path):
    data = path.read_bytes()
    magic, ver, total = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67 or ver != 2:
        raise ValueError("not a GLB v2: %s" % path)
    off = 12
    js = None
    blob = b""
    while off < len(data):
        clen, ctype = struct.unpack_from("<II", data, off)
        off += 8
        chunk = data[off:off + clen]
        off += clen
        if ctype == 0x4E4F534A:
            js = json.loads(chunk.decode("utf-8"))
        elif ctype == 0x004E4942:
            blob = chunk
    tris = 0
    verts = 0
    mn = [1e30, 1e30, 1e30]
    mx = [-1e30, -1e30, -1e30]
    for mesh in js.get("meshes", []):
        for prim in mesh["primitives"]:
            tris += int(js["accessors"][prim["indices"]]["count"]) // 3
            pa = js["accessors"][prim["attributes"]["POSITION"]]
            verts += int(pa["count"])
            for k in range(3):
                mn[k] = min(mn[k], float(pa["min"][k]))
                mx[k] = max(mx[k], float(pa["max"][k]))
    # glTF (X, Y up, Z) -> UE game metres (X, Y=glTF Z, Z=glTF Y)
    ue_min = [round(mn[0], 5), round(mn[2], 5), round(mn[1], 5)]
    ue_max = [round(mx[0], 5), round(mx[2], 5), round(mx[1], 5)]
    return {
        "triangles": tris,
        "vertices_gltf": verts,
        "ue_bounds_m_min": ue_min,
        "ue_bounds_m_max": ue_max,
        "ue_size_m": [round(ue_max[i] - ue_min[i], 5) for i in range(3)],
        "attributes": sorted(js["meshes"][0]["primitives"][0]["attributes"].keys()),
        "has_materials": bool(js.get("materials")),
    }


def main() -> int:
    tex_specs, mesh_specs, mi_specs = parse_import_specs()
    tex_report = json.loads((EVIDENCE / "texture_source_report.json").read_text(encoding="utf-8"))
    tex_src_by_name = {t["out"]: t for t in tex_report["textures"]}
    export_report = json.loads((EVIDENCE / "source_mesh_export_report.json").read_text(encoding="utf-8"))
    export_by_id = {it["id"]: it for it in export_report["items"]}
    anchors = json.loads((EVIDENCE / "patch_anchors.json").read_text(encoding="utf-8"))
    validation = json.loads((EVIDENCE / "validation_report.json").read_text(encoding="utf-8"))

    textures = []
    for asset_name, fn, kind, expected_px in tex_specs:
        p = TEX_DIR / fn
        with Image.open(p) as im:
            size = [int(im.size[0]), int(im.size[1])]
            mode = im.mode
        src = tex_src_by_name.get(asset_name, {})
        decode = src.get("decode", {})
        textures.append({
            "ue_asset": "/Game/Chaoge/OpeningArt/Textures/" + asset_name,
            "file": "SourceAssets/Textures/" + fn,
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
            "size": size,
            "mode": mode,
            "kind": kind,
            "ue_compression": {"D": "TC_DEFAULT, sRGB=True, TEXTUREGROUP_WORLD",
                               "N": "TC_NORMALMAP, sRGB=False, TEXTUREGROUP_WORLD_NORMAL_MAP, FlipGreenChannel=False, normalize_normals=True",
                               "R": "TC_MASKS, sRGB=False, TEXTUREGROUP_WORLD"}[kind],
            "virtual_texture_streaming": False,
            "source_asset": src.get("source_asset", "derived from T_OpeningArt_Crate_D.png (original scan albedo)"),
            "decode": decode.get("mode") if isinstance(decode, dict) else decode,
        })

    meshes = []
    for asset_name, fn, expected_tris in mesh_specs:
        p = MESH_DIR / fn
        stats = read_glb_stats(p)
        sid = asset_name.replace("SM_OpeningArt_", "")
        exp = export_by_id.get(sid, {})
        meshes.append({
            "ue_asset": "/Game/Chaoge/OpeningArt/Meshes/" + asset_name,
            "file": "SourceAssets/Meshes/" + fn,
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
            "imported_to_ue": True,
            "role": MESH_ROLE.get(asset_name, ""),
            "source_asset": SOURCE_ASSETS.get(sid),
            "source_lod": SOURCE_LOD.get(sid),
            "source_triangles": exp.get("pre_tris"),
            "operation": OPERATION.get(asset_name, ""),
            "expected_triangles": expected_tris,
            **stats,
        })
    # Source-only intermediates not imported to UE (kept for reproducible shell rebuild).
    for asset_name, fn in (("SM_OpeningArt_Crate", "SM_OpeningArt_Crate.glb"), ("SM_OpeningArt_CrateLid", "SM_OpeningArt_CrateLid.glb")):
        p = MESH_DIR / fn
        stats = read_glb_stats(p)
        sid = asset_name.replace("SM_OpeningArt_", "")
        exp = export_by_id.get(sid, {})
        meshes.append({
            "ue_asset": None,
            "file": "SourceAssets/Meshes/" + fn,
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
            "imported_to_ue": False,
            "role": MESH_ROLE.get(asset_name, ""),
            "source_asset": SOURCE_ASSETS.get(sid),
            "source_lod": SOURCE_LOD.get(sid),
            "source_triangles": exp.get("pre_tris"),
            "operation": OPERATION.get(asset_name, ""),
            **stats,
        })

    patches = []
    for pf, key in (("OpeningArt_GameModeBox.patch", "ThreeBodyGameModeBox.inl"),
                    ("OpeningArt_WorldDirector.patch", "ThreeBodyWorldDirector.cpp")):
        p = STAGE / "Patches" / pf
        patches.append({
            "file": "Patches/" + pf,
            "target": anchors[key]["rel"],
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
            "base_sha256": anchors[key]["base_sha256"],
            "patched_sha256": anchors[key]["patched_sha256"],
            "base_bytes": anchors[key]["base_bytes"],
            "replacements": anchors[key]["replacements"],
            "git_apply_check": "pass (verified offline against current Source baselines)",
            "reverse_command": "git apply -R Stage/World/OpeningArt/" + pf,
        })

    inl = STAGE / "Source" / "ThreeBody" / "ThreeBodyOpeningArt.inl"
    evidence_files = []
    for p in sorted(EVIDENCE.rglob("*")):
        if p.is_file():
            evidence_files.append({"file": str(p.relative_to(STAGE)).replace("\\", "/"),
                                   "bytes": p.stat().st_size, "sha256": sha256_file(p)})

    docs = {}
    for name in ("README.md", "CREDITS.md", "VALIDATION.md"):
        p = STAGE / name
        if p.is_file():
            docs[name] = {"file": name, "bytes": p.stat().st_size, "sha256": sha256_file(p)}

    manifest = {
        "schema": 1,
        "generated_at_utc": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "project": "ThreeBody (Unreal Engine 5.9, ThreeBody.uproject)",
        "stage": "OpeningArt",
        "title": "Chaoge opening visual upgrade - original Megascans scans replace low-poly visible props (offline-prepared merge pack)",
        "status": "offline_ready_pending_resident_editor_import_and_live_coding",
        "workspace_scope": {
            "owned_dir": "Stage/World/OpeningArt/",
            "new_source_file": "Source/ThreeBody/ThreeBodyOpeningArt.inl (to be copied by integration session)",
            "patched_source_files": ["Source/ThreeBody/ThreeBodyGameModeBox.inl", "Source/ThreeBody/ThreeBodyWorldDirector.cpp"],
            "untouched_by_design": ["Source/ThreeBody/ThreeBodyLandscape.cpp", "Source/ThreeBody/ThreeBodyLandscape.h",
                                     "Content/", "Config/", "Tools/", "ThreeBody.uproject", "Source/ThreeBody/ThreeBody.Build.cs",
                                     "any other Stage/* folder"],
            "reflection_changes": "none (no new UCLASS/USTRUCT/UPROPERTY/UFUNCTION; existing persisted layouts untouched)",
        },
        "ue_assets": {
            "root": "/Game/Chaoge/OpeningArt",
            "textures_dir": "/Game/Chaoge/OpeningArt/Textures",
            "materials_dir": "/Game/Chaoge/OpeningArt/Materials",
            "meshes_dir": "/Game/Chaoge/OpeningArt/Meshes",
            "texture_assets": [t["ue_asset"] for t in textures],
            "mesh_assets": [m["ue_asset"] for m in meshes if m["imported_to_ue"]],
            "parent_materials": ["M_OpeningArt_UV", "M_OpeningArt_Foliage", "M_OpeningArt_Trim"],
            "material_instances": [mi["name"] for mi in mi_specs],
            "total_assets": len(textures) + sum(1 for m in meshes if m["imported_to_ue"]) + 3 + len(mi_specs),
            "import_script": "Scripts/import_opening_art_ue.py",
            "import_report_expected_from_real_ue": "import_report.json (absent until resident UE session runs the script; Evidence/mock_import_report.json is an offline mock only)",
        },
        "source_assets": {"textures": textures, "meshes": meshes},
        "materials": {
            "parents": {
                "M_OpeningArt_UV": {"samples": "D/N/R (Tex_D, Tex_N, Tex_R)", "params": ["Tint", "UVScale", "Brightness", "NormalStrength", "RoughnessScale", "Specular"],
                                     "two_sided": False, "used_with_instanced_static_meshes": True},
                "M_OpeningArt_Foliage": {"samples": "D/N/R (Tex_D, Tex_N, Tex_R)", "params": ["Tint", "UVScale", "Brightness", "NormalStrength", "RoughnessScale", "Specular"],
                                          "two_sided": True, "used_with_instanced_static_meshes": True},
                "M_OpeningArt_Trim": {"samples": "triplanar D/R (6 samples, no normal map); UV = (WorldPosition - ObjectPositionWS) * UVScale * 0.01; weights = |VertexNormalWS|^4 renormalized",
                                       "params": ["Tint", "UVScale", "Brightness", "RoughnessScale", "Specular"],
                                       "two_sided": False, "used_with_instanced_static_meshes": True,
                                       "purpose": "procedural front frame columns / bottom beam / door panels / interior shelves and side boxes (previously flat-colour wood)"},
            },
            "instances": mi_specs,
        },
        "cplusplus": {
            "new_inl": {"file": "Source/ThreeBody/ThreeBodyOpeningArt.inl", "bytes": inl.stat().st_size, "sha256": sha256_file(inl),
                         "design": "inline functions only; NewObject components tagged OpeningArtManaged, owned by Host/Director, Reset() destroys tagged components at BuildWorld start; no static UObject cache, no static destructors"},
            "hooks": {
                "crate_shell": "ThreeBodyGameModeBox.inl::EnsureWorld -> AttachCrateShell(Host, Body, OutTrimMat); on success skip procedural top lid/straps/brass studs, replace WoodLight/Mid/Dark/Edge with MID of MI_OpeningArt_CrateTrim, widen front columns to |Y|=37..47cm, bottom beam to Z=5.5..13.2cm / width 94cm, orientation mark Z=100.1cm",
                "branch_cluster": "ThreeBodyWorldDirector.cpp 6.2 -> BuildDryBranchCluster(this) before old procedural branch builder (old builder kept as fallback)",
                "dead_trees": "ThreeBodyWorldDirector.cpp 6.8 -> original hidden trunk collision loop unchanged; BuildDeadTrees(this) replaces only visible procedural tree mesh (old builder kept as fallback)",
                "wood_pickups": "ThreeBodyWorldDirector.cpp CreateBundleRoot -> non-scroll branch tries AttachWoodPickup(this, Root, ExtraLiftM, Scale); scroll branch untouched; old cylinder bundle kept as fallback",
                "dry_grass": "ThreeBodyWorldDirector.cpp BuildWorld end -> ThreeBodyOpeningArt::Build(this) builds scanned dry-grass ISMs and clears+hides the 4 legacy cube-grass ISMs matched by their BasicShapeMaterial Color (0xA8946A/0xBFAF86/0x7C7252/0x6B6048), without destroying them (InstancedRoots stays valid)",
            },
            "collision_and_gameplay": {
                "crate": "five-layer sand state machine, door hinge, shoulder straps, lock, close-up camera, interaction radius, base and orientation mark logic unchanged; shell is visual only (NoCollision)",
                "trees": "original hidden cylinder collision components per tree unchanged (position/radius/height/channel)",
                "branch_cluster_and_grass": "visual ISM only, NoCollision, no overlap events, no navigation influence, no decals; old procedural branch avoids blocking route",
                "wood_pickups": "scan branches attached under existing pickup Root, inherit SetPickupVisible()/position/yaw/scale/interaction distance; scroll pickup geometry untouched",
                "fallback": "any missing/abnormally sized asset returns false/0 and leaves original procedural visuals previewable; no softlock",
            },
            "cull_distances_cm": {
                "crate_shell_component": 14000,
                "pickup_piece_components": 9000,
                "grass_ism_start_end": [2600, 11000],
                "branch_cluster_ism_start_end": [4500, 22000],
                "dead_tree_a_ism_start_end": [8000, 22000],
                "dead_tree_b_ism_start_end": [28000, 42000],
            },
            "grass_scatter": {
                "seed": "0x0A71A27",
                "max_instances": 230,
                "regions": ["A spawn / Wenwang / follower halo (R~26m, avoids spawn, Wenwang, follower, crate, trail, routes)",
                            "A->B gold-line corridor shoulders (4 segments, 2.3-8.0m lateral)",
                            "B dead-tree fire clearing (R~27m, avoids fire pits, trees, wood pickups, route, B spawn)"],
                "filters": "ThreeBody::LakeQMin>=1.28, SlopeAt<=0.36, RouteDist>=2.10, ThreeBodyLand::DistanceToTrail>=0.72, tree CollideRadius+0.45, wood pickups r>=1.0, fires r 2.25/1.20, key actors/spawns/crate",
                "grounding": "ThreeBodyLand::VisualHeightM * 100 - 1.6 cm",
            },
        },
        "budget": validation.get("budgets", {}),
        "validation": {
            "validator": "Scripts/validate_opening_art.py",
            "report": "Evidence/validation_report.json",
            "summary": validation.get("summary", {}),
            "real_ue_import": "NOT RUN in this offline pass; run Scripts/import_opening_art_ue.py inside the resident UE 5.9 editor via official MCP execute_python",
            "mock_import_self_test": "Scripts/mock_import_test.py -> Evidence/mock_import_report.json (marked mock=True; fake unreal module)",
        },
        "patches": patches,
        "apply_and_revert": {
            "apply": [
                "git apply --check Stage/World/OpeningArt/Patches/OpeningArt_GameModeBox.patch",
                "git apply --check Stage/World/OpeningArt/Patches/OpeningArt_WorldDirector.patch",
                "Copy-Item Stage/World/OpeningArt/Source/ThreeBody/ThreeBodyOpeningArt.inl Source/ThreeBody/ThreeBodyOpeningArt.inl",
                "git apply Stage/World/OpeningArt/Patches/OpeningArt_GameModeBox.patch",
                "git apply Stage/World/OpeningArt/Patches/OpeningArt_WorldDirector.patch",
            ],
            "revert": [
                "git apply -R Stage/World/OpeningArt/Patches/OpeningArt_GameModeBox.patch",
                "git apply -R Stage/World/OpeningArt/Patches/OpeningArt_WorldDirector.patch",
                "Remove-Item Source/ThreeBody/ThreeBodyOpeningArt.inl",
                "Delete only /Game/Chaoge/OpeningArt content folder (textures/meshes/materials created by import script)",
            ],
            "baseline_guard": "Patches were generated against the SHA-256 baselines recorded in patches[*].base_sha256 / Evidence/patch_anchors.json. If another pass edits the two target files first, merge the hunks from Reference/Patched/* manually; do not force-overwrite other passes' changes.",
        },
        "evidence": evidence_files,
        "docs": docs,
        "credits": "CREDITS.md",
        "pending_integration_steps": [
            "Copy ThreeBodyOpeningArt.inl and apply both patches in the resident UE 5.9 session; verify git apply -R --check after applying.",
            "Run Scripts/import_opening_art_ue.py inside the resident editor via official MCP execute_python; confirm import_report.json status=ok (18 textures, 9 meshes, 3 parent materials, 7 material instances) and no errors/warnings from [OpeningArtUE].",
            "Trigger Live Coding (prefer live coding; do not auto-restart the editor) and check [OpeningArt] logs in PIE.",
            "PIE Selected Viewport review against Saved/ResidentReview/portrait_light_final/screenshots/01_default_spawn_hud_B_on.png: A spawn view, crate close-up layers/door/orientation mark, B fire/trees/branch/pickups/grass, A-side trees/grass, fallback test.",
            "Tune MI_OpeningArt_* Brightness/Tint/RoughnessScale/Specular (and Trim UVScale = tiles per metre) only if screenshot review requires it; keep VT off and 2K/1K textures.",
        ],
    }
    out = STAGE / "manifest.json"
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", out, out.stat().st_size, "bytes; textures=%d meshes=%d patches=%d evidence=%d" % (
        len(textures), len(meshes), len(patches), len(evidence_files)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
