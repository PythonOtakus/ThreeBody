# -*- coding: utf-8 -*-
"""Create a project-local budget copy of the official UE Optimized/Low MetaHuman pipeline.

Run inside the resident UE 5.9 editor via Stage/Characters/AssemblyBudget/run_resident_script.py.
Creates ONLY new assets under /Game/Chaoge/Cast/AssemblyBudget/:
  * Wenwang_BodyBaking_2K_NoVT  (copy of BodyDefaultMaterialBakingSettings_sRGB, VT flags off)
  * Wenwang_FaceBaking_2K_NoVT  (copy of FaceDefaultMaterialBakingSettings_sRGB, VT flags off)
  * BP_Wenwang_BudgetLow2K      (copy of BP_DefaultLegacyPipeline_Low, editor pipeline overrides)

Budget overrides (all via official reflected properties; no engine/config/source edits):
  - every TextureGraphs[].OutputTextures[].bOutputsVirtualTexture = false
  - every settings-level BakedMaterials[].bOutputsMaterialWithVirtualTextures = false
    (in TryBakeMaterials both flags require settings flag && global bUseVirtualTextures, so
     false here forces non-VT baked textures/materials without touching the global setting)
  - Body TextureResolutionsOverrides:
      T_Body_BC=RES2048, T_Body_N=RES2048, T_Body_SRMF=RES2048, T_Body_Scatter=RES512
  - Face TextureResolutionsOverrides:
      T_Head_LOD5to7_BC/N/SRMF=RES1024, T_Head_LOD5to7_Scatter=RES256
      (existing eye/teeth low overrides preserved)
  - MaxTextureResolutions.Face: preserve lower values, cap any >2K at RES2048
  - bBakeMaterials and LODProperties preserved from official Low pipeline.

Before creating anything, writes an independent pre-change hash manifest to
Saved/AssemblyBudget/backup_manifest_pre_prepare_<stamp>.json. Refuses to overwrite any
existing budget/build path or to proceed if candidate/Bo protected hashes changed.
Does not open windows/previews; does not touch Bo, other characters or the saved candidate.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import time
import traceback

import unreal

PROJECT_ROOT = pathlib.Path(unreal.Paths.project_dir()).resolve()
OUT_DIR = PROJECT_ROOT / "Saved" / "AssemblyBudget"
STAMP = time.strftime("%Y%m%d_%H%M%S", time.localtime())
BACKUP_PATH = OUT_DIR / ("backup_manifest_pre_prepare_%s.json" % STAMP)
REPORT_PATH = OUT_DIR / "prepare_budget_pipeline_latest.json"

BUDGET_ROOT = "/Game/Chaoge/Cast/AssemblyBudget"
DEST_PIPELINE = BUDGET_ROOT + "/BP_Wenwang_BudgetLow2K"
DEST_BODY = BUDGET_ROOT + "/Wenwang_BodyBaking_2K_NoVT"
DEST_FACE = BUDGET_ROOT + "/Wenwang_FaceBaking_2K_NoVT"
SRC_PIPELINE = "/MetaHumanCharacter/BuildPipeline/BP_DefaultLegacyPipeline_Low"
SRC_BODY = "/MetaHumanCharacter/TextureGraphs/BodyDefaultMaterialBakingSettings_sRGB"
SRC_FACE = "/MetaHumanCharacter/TextureGraphs/FaceDefaultMaterialBakingSettings_sRGB"

BODY_OVERRIDES = {
    "T_Body_BC": 2048,
    "T_Body_N": 2048,
    "T_Body_SRMF": 2048,
    "T_Body_Scatter": 512,
}
FACE_OVERRIDES = {
    "T_Head_LOD5to7_BC": 1024,
    "T_Head_LOD5to7_N": 1024,
    "T_Head_LOD5to7_SRMF": 1024,
    "T_Head_LOD5to7_Scatter": 256,
}
FACE_MAX_SOURCE_CAP = 2048

CANDIDATE_DISK = PROJECT_ROOT / "Content/Chaoge/Cast/MHC_Wenwang_Candidate.uasset"
CANDIDATE_BYTES = 146662465
CANDIDATE_SHA = "b0309cc2347bdecb3e658c03d19be56fa00426eabbe10478faffd368305c3d09"
BO_CANDIDATE_DISK = PROJECT_ROOT / "Content/Chaoge/Cast/MHC_Bo_Candidate.uasset"
BO_CANDIDATE_SHA = "7b0078923378b8a19287b48d71cb36ed9af7f374a9e2d6f560283013e6963e5a"
BO_TREE_DISK = PROJECT_ROOT / "Content/Chaoge/Cast/MH_Bo_Optimized"
BUILD_ROOT_DISK = PROJECT_ROOT / "Content/Chaoge/Cast/MH_Wenwang_Optimized"
BUDGET_DISK = PROJECT_ROOT / "Content/Chaoge/Cast/AssemblyBudget"
BUDGET_FILES = [
    BUDGET_DISK / "BP_Wenwang_BudgetLow2K.uasset",
    BUDGET_DISK / "Wenwang_BodyBaking_2K_NoVT.uasset",
    BUDGET_DISK / "Wenwang_FaceBaking_2K_NoVT.uasset",
]


def sha256_file(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def obj_path(o):
    if o is None:
        return None
    try:
        return o.get_path_name()
    except Exception:
        return str(o)


def soft_matches(v, package_path):
    if v is None:
        return False
    try:
        p = v.get_path_name()
        if p and (p == package_path or p.startswith(package_path + ".")):
            return True
    except Exception:
        pass
    return package_path in str(v)


def safe_get(o, prop, default=None):
    try:
        return o.get_editor_property(prop)
    except Exception as exc:
        return "ERR:" + repr(exc)


def copy_struct(s):
    try:
        c = s.copy()
        if c is not None:
            return c
    except Exception:
        pass
    return s


def res_enum(res):
    E = getattr(unreal, "MetaHumanBuildTextureResolution", None)
    if E is None:
        raise RuntimeError("unreal.MetaHumanBuildTextureResolution unavailable")
    for name in ("RES%d" % res, "RES_%d" % res, "Res%d" % res):
        if hasattr(E, name):
            return getattr(E, name)
    for attr in dir(E):
        try:
            v = getattr(E, attr)
        except Exception:
            continue
        try:
            if int(v.value) == int(res):
                return v
        except Exception:
            pass
    raise RuntimeError("cannot resolve MetaHumanBuildTextureResolution %d" % res)


def enum_num(v):
    try:
        return int(v.value)
    except Exception:
        pass
    try:
        return int(v)
    except Exception:
        return None


def map_plain(m):
    out = {}
    try:
        for k, v in dict(m).items():
            n = enum_num(v)
            out[str(k)] = n if n is not None else str(v)
    except Exception as exc:
        return {"ERR": repr(exc)}
    return out


def save_asset(obj, package_path):
    eal = unreal.EditorAssetLibrary
    ok = False
    try:
        ok = bool(eal.save_loaded_asset(obj, only_if_is_dirty=False))
    except TypeError:
        try:
            ok = bool(eal.save_loaded_asset(obj))
        except Exception:
            ok = False
    except Exception:
        ok = False
    if not ok:
        try:
            ok = bool(eal.save_asset(package_path, only_if_is_dirty=False))
        except TypeError:
            try:
                ok = bool(eal.save_asset(package_path))
            except Exception:
                ok = False
        except Exception:
            ok = False
    return ok


def pkg_root(path):
    leaf = path.rsplit("/", 1)[-1]
    return path.split(".", 1)[0] if "." in leaf else path


def obj_path_for(path):
    pkg = pkg_root(path)
    return pkg + "." + pkg.rsplit("/", 1)[-1]


def duplicate_asset_robust(src_pkg, dst_pkg):
    src_root, dst_root = pkg_root(src_pkg), pkg_root(dst_pkg)
    eal = unreal.EditorAssetLibrary
    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    last = None
    def via_asset_tools():
        src_obj = eal.load_asset(src_root)
        if not src_obj:
            return None
        return asset_tools.duplicate_asset(dst_root.rsplit("/", 1)[-1], dst_root.rsplit("/", 1)[0], src_obj)
    for fn in (
        lambda: eal.duplicate_asset(src_root, dst_root),
        lambda: eal.duplicate_asset(obj_path_for(src_root), dst_root),
        lambda: eal.duplicate_asset(obj_path_for(src_root), obj_path_for(dst_root)),
        via_asset_tools,
    ):
        try:
            a = fn()
            if a is not None and str(a.get_path_name()).startswith(dst_root + "."):
                return a
        except Exception as exc:
            last = exc
    raise RuntimeError("duplicate_asset failed %s -> %s: %r" % (src_pkg, dst_pkg, last))


def protected_manifest():
    manifest = {
        "at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
        "purpose": "pre-change hash manifest before creating /Game/Chaoge/Cast/AssemblyBudget assets",
        "candidate": {
            "file": str(CANDIDATE_DISK),
            "exists": CANDIDATE_DISK.is_file(),
            "bytes": CANDIDATE_DISK.stat().st_size if CANDIDATE_DISK.is_file() else 0,
            "sha256": sha256_file(CANDIDATE_DISK) if CANDIDATE_DISK.is_file() else None,
        },
        "bo_candidate": {
            "file": str(BO_CANDIDATE_DISK),
            "exists": BO_CANDIDATE_DISK.is_file(),
            "bytes": BO_CANDIDATE_DISK.stat().st_size if BO_CANDIDATE_DISK.is_file() else 0,
            "sha256": sha256_file(BO_CANDIDATE_DISK) if BO_CANDIDATE_DISK.is_file() else None,
        },
        "config_files": {},
        "uproject": {},
        "open_editor_ps1": {},
        "paths_absent_before": {
            "budget_dir": not BUDGET_DISK.exists(),
            "build_dir": not BUILD_ROOT_DISK.exists(),
        },
    }
    for p in sorted((PROJECT_ROOT / "Config").rglob("*")) if (PROJECT_ROOT / "Config").is_dir() else []:
        if p.is_file():
            manifest["config_files"][p.relative_to(PROJECT_ROOT).as_posix()] = {
                "bytes": p.stat().st_size, "sha256": sha256_file(p)
            }
    for key, p in (
        ("uproject", PROJECT_ROOT / "ThreeBody.uproject"),
        ("open_editor_ps1", PROJECT_ROOT / "Tools/OpenEditor.ps1"),
    ):
        if p.is_file():
            manifest[key] = {
                "file": p.relative_to(PROJECT_ROOT).as_posix(),
                "bytes": p.stat().st_size,
                "sha256": sha256_file(p),
            }
    if BO_TREE_DISK.is_dir():
        ff = [x for x in BO_TREE_DISK.rglob("*") if x.is_file()]
        manifest["bo_tree"] = {
            "files": len(ff),
            "bytes": sum(x.stat().st_size for x in ff),
            "note": "full Bo tree hash intentionally not duplicated here; counts/bytes and candidate hash checked",
        }
    return manifest


def verify_disabled_vt(settings_obj, label):
    graphs = list(settings_obj.get_editor_property("TextureGraphs") or [])
    new_graphs = []
    vt_outputs_before = []
    vt_materials_before = []
    null_non_vt_materials = []
    for g in graphs:
        g2 = copy_struct(g)
        if safe_get(g2, "TextureGraphInstance") is None:
            raise RuntimeError("%s texture graph has null TextureGraphInstance" % label)
        outs = list(g2.get_editor_property("OutputTextures") or [])
        new_outs = []
        for o in outs:
            o2 = copy_struct(o)
            name = str(safe_get(o2, "OutputTextureName"))
            if safe_get(o2, "bOutputsVirtualTexture") is True:
                vt_outputs_before.append(name)
            o2.set_editor_property("bOutputsVirtualTexture", False)
            new_outs.append(o2)
        g2.set_editor_property("OutputTextures", new_outs)
        new_graphs.append(g2)
    settings_obj.set_editor_property("TextureGraphs", new_graphs)
    # BakedMaterials lives on UMetaHumanMaterialBakingSettings itself, not on each TextureGraph entry.
    mats = list(settings_obj.get_editor_property("BakedMaterials") or [])
    new_mats = []
    for m in mats:
        m2 = copy_struct(m)
        slot = str(safe_get(m2, "PrimaryMaterialSlotName"))
        if safe_get(m2, "bOutputsMaterialWithVirtualTextures") is True:
            vt_materials_before.append(slot)
        if safe_get(m2, "Material") is None:
            null_non_vt_materials.append(slot)
        m2.set_editor_property("bOutputsMaterialWithVirtualTextures", False)
        new_mats.append(m2)
    settings_obj.set_editor_property("BakedMaterials", new_mats)
    # readback verification
    verify_graphs = list(settings_obj.get_editor_property("TextureGraphs") or [])
    vt_out_after = []
    vt_mat_after = []
    out_names = []
    for g in verify_graphs:
        for o in list(safe_get(g, "OutputTextures") or []):
            out_names.append(str(safe_get(o, "OutputTextureName")))
            if safe_get(o, "bOutputsVirtualTexture") is True:
                vt_out_after.append(str(safe_get(o, "OutputTextureName")))
    for m in list(safe_get(settings_obj, "BakedMaterials") or []):
        if safe_get(m, "bOutputsMaterialWithVirtualTextures") is True:
            vt_mat_after.append(str(safe_get(m, "PrimaryMaterialSlotName")))
    if vt_out_after or vt_mat_after:
        raise RuntimeError("%s VT flags not fully cleared: outputs=%r materials=%r" % (label, vt_out_after, vt_mat_after))
    if null_non_vt_materials:
        raise RuntimeError("%s non-VT material source null for slots: %r" % (label, null_non_vt_materials))
    return {
        "texture_graph_count": len(verify_graphs),
        "output_texture_names": out_names,
        "vt_outputs_before": vt_outputs_before,
        "vt_materials_before": vt_materials_before,
        "vt_outputs_after": vt_out_after,
        "vt_materials_after": vt_mat_after,
    }


def merge_overrides(options_struct, additions, label):
    # UE 5.9 Python note: mutate the Map returned by get_editor_property IN PLACE and set the same
    # Map object back. Passing a freshly built dict nativizes enum entries incorrectly.
    orig_map = options_struct.get_editor_property("TextureResolutionsOverrides")
    orig_plain = map_plain(orig_map)
    existing_by_name = {str(k): k for k in orig_map.keys()}
    for name, res in additions.items():
        key = existing_by_name.get(name)
        if key is None:
            key = unreal.Name(name)
        orig_map[key] = res_enum(res)
    options_struct.set_editor_property("TextureResolutionsOverrides", orig_map)
    readback = map_plain(options_struct.get_editor_property("TextureResolutionsOverrides"))
    for name, res in additions.items():
        if readback.get(name) != int(res):
            raise RuntimeError("%s override %s expected %d got %r" % (label, name, res, readback.get(name)))
    return {"before": orig_plain, "after": readback}


out = {
    "started": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
    "success": False,
}


def main():
    global out
    out = {
        "started": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
        "project_root": str(PROJECT_ROOT),
        "creates_only_under": BUDGET_ROOT,
        "backup_manifest": str(BACKUP_PATH),
        "report_path": str(REPORT_PATH),
        "success": False,
        "steps": [],
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # 1) pre-change hashes + guards
    manifest = protected_manifest()
    BACKUP_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    out["backup_manifest_written"] = BACKUP_PATH.is_file()
    if manifest["candidate"].get("sha256") != CANDIDATE_SHA or manifest["candidate"].get("bytes") != CANDIDATE_BYTES:
        raise RuntimeError("candidate hash/bytes mismatch before prepare: %r" % manifest["candidate"])
    if manifest["bo_candidate"].get("sha256") != BO_CANDIDATE_SHA:
        raise RuntimeError("Bo candidate hash mismatch before prepare")
    if not manifest["paths_absent_before"]["budget_dir"] or not manifest["paths_absent_before"]["build_dir"]:
        raise RuntimeError("refusing to prepare: budget or build directory already exists")
    for p in BUDGET_FILES:
        if p.exists():
            raise RuntimeError("refusing to overwrite existing file: " + str(p))
    eal = unreal.EditorAssetLibrary
    for p in (DEST_PIPELINE, DEST_BODY, DEST_FACE):
        if eal.does_asset_exist(p):
            raise RuntimeError("refusing to overwrite existing registered asset: " + p)
    out["steps"].append({"step": "prechange_manifest_and_guards", "time": time.strftime("%H:%M:%S")})

    if not eal.does_directory_exist(BUDGET_ROOT):
        eal.make_directory(BUDGET_ROOT)
    # 2) duplicate baking settings
    body_asset = duplicate_asset_robust(SRC_BODY, DEST_BODY)
    face_asset = duplicate_asset_robust(SRC_FACE, DEST_FACE)
    if not body_asset or not face_asset:
        raise RuntimeError("duplicate_asset failed for body/face baking settings")
    out["steps"].append({"step": "duplicated_baking_settings", "time": time.strftime("%H:%M:%S")})
    out["body_settings_change"] = verify_disabled_vt(body_asset, "BodyBakingSettings")
    out["face_settings_change"] = verify_disabled_vt(face_asset, "FaceBakingSettings")
    # duplicate pipeline after settings exist (order does not matter; both created now)
    bp = duplicate_asset_robust(SRC_PIPELINE, DEST_PIPELINE)
    if not bp:
        raise RuntimeError("duplicate_asset failed for Low pipeline")
    out["steps"].append({"step": "duplicated_pipeline", "time": time.strftime("%H:%M:%S")})

    # 3) modify duplicated pipeline CDO editor pipeline
    gen_cls = bp.generated_class()
    if not gen_cls:
        raise RuntimeError("duplicated pipeline has no generated_class")
    cdo = unreal.get_default_object(gen_cls)
    if not cdo:
        raise RuntimeError("duplicated pipeline CDO unavailable")
    ep = cdo.get_editor_property("EditorPipeline")
    if not ep:
        raise RuntimeError("duplicated pipeline editor_pipeline unavailable")
    ep_path = obj_path(ep)
    if not ep_path or not ep_path.startswith(DEST_PIPELINE + "."):
        raise RuntimeError("duplicated pipeline EditorPipeline is not in destination package: %r" % (ep_path,))
    out["duplicated_editor_pipeline_path"] = ep_path
    if safe_get(ep, "bBakeMaterials") is not True:
        raise RuntimeError("official Low pipeline bake_materials unexpectedly not true")
    mbo = copy_struct(ep.get_editor_property("MaterialBakingOptions"))
    face_opts = copy_struct(mbo.get_editor_property("FaceBakingOptions"))
    body_opts = copy_struct(mbo.get_editor_property("BodyBakingOptions"))

    # soft pointers to project-local baking settings
    try:
        body_opts.set_editor_property("BakingSettings", body_asset)
    except Exception:
        body_opts.set_editor_property("BakingSettings", unreal.SoftObjectPath(DEST_BODY + "." + DEST_BODY.rsplit("/", 1)[-1]))
    try:
        face_opts.set_editor_property("BakingSettings", face_asset)
    except Exception:
        face_opts.set_editor_property("BakingSettings", unreal.SoftObjectPath(DEST_FACE + "." + DEST_FACE.rsplit("/", 1)[-1]))

    out["body_overrides"] = merge_overrides(body_opts, BODY_OVERRIDES, "Body")
    out["face_overrides"] = merge_overrides(face_opts, FACE_OVERRIDES, "Face")

    # cap MaxTextureResolutions.Face at 2K while preserving lower official Low values
    # (Map keys are FaceTextureType enum values; mutate the returned Map in place.)
    mtr = copy_struct(ep.get_editor_property("MaxTextureResolutions"))
    face_map = mtr.get_editor_property("Face")
    face_src_before = map_plain(face_map)
    face_changed = 0
    if face_map:
        key_by_name = {str(k): k for k in face_map.keys()}
        for k, v in list(dict(face_map).items()):
            n = enum_num(v)
            if n is not None and n > FACE_MAX_SOURCE_CAP:
                face_map[key_by_name[str(k)]] = res_enum(FACE_MAX_SOURCE_CAP)
                face_changed += 1
        if face_changed:
            mtr.set_editor_property("Face", face_map)
        out["max_texture_resolutions_face"] = {
            "before": face_src_before,
            "after": map_plain(mtr.get_editor_property("Face")),
            "changed_keys": face_changed,
        }
    else:
        out["max_texture_resolutions_face"] = {"before": {}, "after": {}, "note": "empty; left unchanged"}

    mbo.set_editor_property("FaceBakingOptions", face_opts)
    mbo.set_editor_property("BodyBakingOptions", body_opts)
    ep.set_editor_property("MaterialBakingOptions", mbo)
    ep.set_editor_property("MaxTextureResolutions", mtr)
    out["steps"].append({"step": "modified_pipeline_cdo", "time": time.strftime("%H:%M:%S")})

    # readback before save
    ep_chk = cdo.get_editor_property("EditorPipeline")
    mbo_chk = ep_chk.get_editor_property("MaterialBakingOptions")
    face_chk = mbo_chk.get_editor_property("FaceBakingOptions")
    body_chk = mbo_chk.get_editor_property("BodyBakingOptions")
    if not soft_matches(face_chk.get_editor_property("BakingSettings"), DEST_FACE):
        raise RuntimeError("face baking_settings readback does not point to budget copy")
    if not soft_matches(body_chk.get_editor_property("BakingSettings"), DEST_BODY):
        raise RuntimeError("body baking_settings readback does not point to budget copy")
    out["pipeline_readback"] = {
        "generated_class": gen_cls.get_path_name(),
        "editor_pipeline_class": ep_chk.get_class().get_name(),
        "bake_materials": safe_get(ep_chk, "bBakeMaterials"),
        "face_settings": obj_path(face_chk.get_editor_property("BakingSettings")) or str(face_chk.get_editor_property("BakingSettings")),
        "body_settings": obj_path(body_chk.get_editor_property("BakingSettings")) or str(body_chk.get_editor_property("BakingSettings")),
        "face_overrides": map_plain(face_chk.get_editor_property("TextureResolutionsOverrides")),
        "body_overrides": map_plain(body_chk.get_editor_property("TextureResolutionsOverrides")),
        "max_texture_resolutions_face": map_plain(ep_chk.get_editor_property("MaxTextureResolutions").get_editor_property("Face")),
        "face_lods": safe_get(ep_chk.get_editor_property("LODProperties"), "FaceLODs"),
        "body_lods": safe_get(ep_chk.get_editor_property("LODProperties"), "BodyLODs"),
    }

    # 4) save all 3 assets
    out["saved"] = {
        "body_settings": save_asset(body_asset, DEST_BODY),
        "face_settings": save_asset(face_asset, DEST_FACE),
        "pipeline": save_asset(bp, DEST_PIPELINE),
    }
    if not all(out["saved"].values()):
        raise RuntimeError("failed to save budget assets: %r" % out["saved"])
    out["steps"].append({"step": "saved_budget_assets", "time": time.strftime("%H:%M:%S")})
    out["disk_after_prepare"] = {
        p.relative_to(BUDGET_DISK).as_posix(): {
            "bytes": p.stat().st_size, "sha256": sha256_file(p)
        } for p in sorted(BUDGET_DISK.rglob("*")) if p.is_file()
    } if BUDGET_DISK.is_dir() else {}
    if len(out["disk_after_prepare"]) < 3:
        raise RuntimeError("expected at least 3 saved budget uasset files, got %r" % list(out["disk_after_prepare"].keys()))

    # 5) confirm protected hashes unchanged after prepare
    after = {
        "candidate_sha256": sha256_file(CANDIDATE_DISK) if CANDIDATE_DISK.is_file() else None,
        "bo_candidate_sha256": sha256_file(BO_CANDIDATE_DISK) if BO_CANDIDATE_DISK.is_file() else None,
        "config_files": {
            p.relative_to(PROJECT_ROOT).as_posix(): {
                "bytes": p.stat().st_size, "sha256": sha256_file(p)
            } for p in sorted((PROJECT_ROOT / "Config").rglob("*")) if p.is_file()
        } if (PROJECT_ROOT / "Config").is_dir() else {},
    }
    out["protected_after"] = after
    out["protected_unchanged"] = bool(
        after["candidate_sha256"] == manifest["candidate"].get("sha256")
        and after["bo_candidate_sha256"] == manifest["bo_candidate"].get("sha256")
        and after["config_files"] == manifest["config_files"]
    )
    if not out["protected_unchanged"]:
        raise RuntimeError("protected file hash changed during prepare")
    out["success"] = True


try:
    main()
except Exception:
    out["success"] = False
    out["error"] = traceback.format_exc()
out["finished"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
OUT_DIR.mkdir(parents=True, exist_ok=True)
REPORT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
unreal.log("WROTE_PREPARE_BUDGET_PIPELINE " + str(REPORT_PATH))
print(json.dumps({
    "success": out.get("success"),
    "report": str(REPORT_PATH),
    "backup_manifest": str(BACKUP_PATH),
    "saved": out.get("saved"),
    "disk_after_prepare": out.get("disk_after_prepare"),
    "error": out.get("error"),
}, ensure_ascii=False, default=str))
