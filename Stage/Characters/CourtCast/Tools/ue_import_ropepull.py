#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CourtCast low-overhead UE 5.9 import/retarget program for CC_RopePull_Loop.

FOR A LATER USER-AUTHORIZED RESIDENT-EDITOR SESSION ONLY.
This stage does NOT execute it inside UE.

Precondition (host responsibility):
  * Run inside the single resident UE 5.9 editor (the existing PID), PIE=false, no dirty map.
  * No new editor/process is started by this script.

What it does (only under /Game/Guard/CourtCast/):
  1. Builds a temporary clean UEFN AnimSequence (RopePull_Loop) from the verified JSON bundle
     via AnimSequenceFactory + AnimationDataController (no original MotionSample packages loaded).
  2. Retargets it once to the existing SK_Mannequin skeleton with the existing
     /Game/Guard/MotionTransfer/Rigs/RTG_UEFN_to_Manny via IKRetargetBatchOperation (prefix CC_).
  3. Post-processes the output AnimSequence: removes notify tracks and root bone track, disables
     root motion, forces ZERO root lock, saves/reloads and verifies length/frames/poses/non-T-pose.
  4. Deletes its own temporary _Src asset after verification (unless CC_KEEP_SOURCE=1).
  5. Writes ledger/report JSON only under Stage/Characters/CourtCast/Reports/.

Environment variables:
  CC_MODE=preflight|apply|cleanup   (default preflight; apply requires explicit CC_MODE=apply)
  CC_KEEP_SOURCE=1                  keep temporary _Src/RopePull_Loop
  CC_LEDGER=<path>                  explicit ledger path for cleanup mode
  CC_RUN_TAG=<tag>                  suffix for report names
"""
from __future__ import annotations

import datetime
import hashlib
import json
import math
import os
import pathlib
import time
import traceback
from typing import Any, Dict, List, Optional, Sequence, Tuple

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
BUNDLE_PATH = STAGE / "Assets" / "Anims" / "CC_RopePull_Loop.bundle.json"
BUNDLE_SHA_PATH = STAGE / "Assets" / "Anims" / "CC_RopePull_Loop.bundle.sha256"
VALIDATION_PATH = STAGE / "Assets" / "Anims" / "CC_RopePull_Loop.validation.json"
REPORT_DIR = STAGE / "Reports"
ALLOWED_ROOT = "/Game/Guard/CourtCast/"
SRC_ROOT = "/Game/Guard/CourtCast/_Src"
OUT_ROOT = "/Game/Guard/CourtCast/Anims"
ASSET_NAME = "CC_RopePull_Loop"
SOURCE_NAME = "RopePull_Loop"
SRC_PKG = SRC_ROOT + "/" + SOURCE_NAME
OUT_PKG = OUT_ROOT + "/" + ASSET_NAME

PATHS = {
    "source_skeleton": "/Game/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin",
    "source_mesh": "/Game/Characters/UEFN_Mannequin/Meshes/SKM_UEFN_Mannequin",
    "target_mesh": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SKM_Manny_Simple",
    "target_skeleton": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin",
    "retargeter": "/Game/Guard/MotionTransfer/Rigs/RTG_UEFN_to_Manny",
}
EXPECTED_OUTPUT_PATH_HINT = "/Game/Guard/CourtCast/Anims/CC_RopePull_Loop"


def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def _sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_json(path: pathlib.Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _run_tag() -> str:
    return time.strftime("%Y%m%d_%H%M%S") + ("_" + os.environ.get("CC_RUN_TAG", "").strip() if os.environ.get("CC_RUN_TAG") else "")


def _get(obj: Any, names: Sequence[str], default: Any = None) -> Any:
    for n in names:
        try:
            return obj.get_editor_property(n)
        except Exception:
            pass
        try:
            return getattr(obj, n)
        except Exception:
            pass
    return default


def _set(obj: Any, names: Sequence[str], value: Any) -> bool:
    for n in names:
        try:
            obj.set_editor_property(n, value)
            return True
        except Exception:
            pass
        try:
            setattr(obj, n, value)
            return True
        except Exception:
            pass
    return False


def _obj_path(pkg: str) -> str:
    pkg = pkg.strip()
    if "." in pkg.rsplit("/", 1)[-1]:
        return pkg
    return pkg + "." + pkg.rsplit("/", 1)[-1]


def _pkg_file_rel(pkg: str) -> str:
    p = pkg.strip().split(".")[0]
    return ("Content/" + p[len("/Game/"):] + ".uasset") if p.startswith("/Game/") else ""


def _record_asset_file(pkg: str) -> Dict[str, Any]:
    rel = _pkg_file_rel(pkg)
    p = REPO / rel if rel else None
    if p is not None and p.exists():
        return {"file_rel": rel, "exists": True, "bytes": p.stat().st_size, "sha256": _sha256_file(p)}
    return {"file_rel": rel, "exists": False}


def _make_frame_rate(u: Any, num: int, den: int) -> Any:
    try:
        return u.FrameRate(numerator=int(num), denominator=int(den))
    except Exception:
        pass
    try:
        return u.FrameRate(int(num), int(den))
    except Exception:
        pass
    fr = u.FrameRate()
    _set(fr, ["numerator", "Numerator"], int(num))
    _set(fr, ["denominator", "Denominator"], int(den))
    return fr


def _make_frame_number(u: Any, value: int) -> Any:
    fn = getattr(u, "FrameNumber", None)
    if fn is not None:
        try:
            return fn(value=int(value))
        except Exception:
            try:
                return fn(int(value))
            except Exception:
                pass
    return int(value)


def _enum_zero(root_lock_cls: Any) -> Any:
    for c in ("ZERO", "Zero"):
        if hasattr(root_lock_cls, c):
            return getattr(root_lock_cls, c)
    for c in ("REF_POSE", "REF_Pose", "ANIM_FIRST_FRAME"):
        if hasattr(root_lock_cls, c):
            return getattr(root_lock_cls, c)
    raise RuntimeError("RootMotionRootLock has no usable enum value")


def _load_asset(u: Any, pkg: str) -> Any:
    p = pkg.strip().split(".")[0]
    last = None
    for fn in (lambda: u.load_asset(_obj_path(p)), lambda: u.EditorAssetLibrary.load_asset(p)):
        try:
            a = fn()
            if a is not None:
                return a
        except Exception as e:  # noqa: BLE001
            last = e
    if last is not None:
        raise last
    return None


def _asset_exists(u: Any, pkg: str) -> bool:
    p = pkg.strip().split(".")[0]
    for fn in (lambda: u.EditorAssetLibrary.does_asset_exist(p), lambda: u.EditorAssetLibrary.does_asset_exist(_obj_path(p))):
        try:
            if bool(fn()):
                return True
        except Exception:
            pass
    return False


def _save_loaded(u: Any, asset: Any, pkg: str = "") -> bool:
    try:
        if bool(u.EditorAssetLibrary.save_loaded_asset(asset, False)):
            return True
    except Exception:
        try:
            if bool(u.EditorAssetLibrary.save_loaded_asset(asset)):
                return True
        except Exception:
            pass
    if pkg:
        try:
            if bool(u.EditorAssetLibrary.save_asset(pkg, False)):
                return True
        except Exception:
            pass
    return False


def _refresh_registry(u: Any, paths: Sequence[str]) -> None:
    try:
        ar = u.AssetRegistryHelpers.get_asset_registry()
        if ar is not None:
            ar.scan_paths_synchronous(list(paths), False, True)
    except Exception:
        pass


def _al(u: Any) -> Any:
    al = getattr(u, "AnimationLibrary", None)
    if al is None:
        raise RuntimeError("unreal.AnimationLibrary unavailable")
    return al


def _load_bundle() -> Tuple[dict, dict]:
    errors: List[str] = []
    if not BUNDLE_PATH.exists():
        raise RuntimeError(f"bundle missing: {BUNDLE_PATH}")
    sha = _sha256_file(BUNDLE_PATH)
    expected = ""
    if BUNDLE_SHA_PATH.exists():
        expected = BUNDLE_SHA_PATH.read_text(encoding="utf-8").strip().split()[0]
        if sha != expected:
            errors.append(f"bundle sha mismatch got={sha} expected={expected}")
    b = json.loads(BUNDLE_PATH.read_text(encoding="utf-8"))
    if b.get("kind") != "msr_clean_source_bundle":
        errors.append("unexpected bundle kind")
    if b.get("clip_id") != ASSET_NAME:
        errors.append("unexpected clip_id")
    bones = b.get("bones", [])
    if len(bones) != 93:
        errors.append(f"expected 93 bones, got {len(bones)}")
    timing = b.get("timing", {})
    keys = int(timing.get("source_keys", 0))
    frames = int(timing.get("source_frames", 0))
    if _sha256_file(BUNDLE_PATH) == sha:
        pass
    if frames != 120 or keys != 121:
        errors.append(f"unexpected timing frames={frames} keys={keys}")
    for bone in bones:
        if not (len(bone.get("positions", [])) == keys == len(bone.get("rotations", [])) == len(bone.get("scales", []))):
            errors.append(f"bone {bone.get('name')} key length mismatch")
            break
    if b.get("source", {}).get("asset_name") != SOURCE_NAME:
        errors.append(f"source asset name expected {SOURCE_NAME}")
    if b.get("output", {}).get("asset_name") != ASSET_NAME:
        errors.append(f"output asset name expected {ASSET_NAME}")
    if errors:
        raise RuntimeError("; ".join(errors))
    meta = {"bundle_path": str(BUNDLE_PATH.relative_to(REPO)).replace("\\", "/"), "bundle_sha256": sha,
            "bundle_bytes": BUNDLE_PATH.stat().st_size, "keys": keys, "frames": frames,
            "fps": timing.get("fps"), "bones": len(bones)}
    return b, meta


def _cfg() -> dict:
    return {
        "mode": os.environ.get("CC_MODE", "preflight").strip().lower(),
        "keep_source": os.environ.get("CC_KEEP_SOURCE", "0").strip() in ("1", "true", "True"),
        "ledger": os.environ.get("CC_LEDGER", "").strip(),
    }


def _api_preflight(u: Any) -> Tuple[Dict[str, bool], List[str]]:
    checks: Dict[str, bool] = {}
    errors: List[str] = []
    for c in ["EditorAssetLibrary", "AssetToolsHelpers", "AnimSequence", "AnimSequenceFactory", "AnimationLibrary",
              "IKRetargetBatchOperation", "IKRetargetBatchOperationInputs", "IKRetargeterController",
              "AnimPoseExtensions", "AnimPoseEvaluationOptions", "AnimDataEvalType", "AnimPoseSpaces",
              "RootMotionRootLock", "RawCurveTrackTypes", "FrameRate", "FrameNumber", "Vector", "Quat"]:
        ok = hasattr(u, c)
        checks[c] = ok
        if not ok:
            errors.append(f"missing unreal.{c}")
    for c, methods in (
        ("AnimationLibrary", ["add_curve", "remove_all_animation_notify_tracks", "remove_bone_animation",
                              "set_root_motion_enabled", "set_is_root_motion_lock_forced", "set_root_motion_lock_type",
                              "is_root_motion_enabled", "is_root_motion_lock_forced", "get_root_motion_lock_type",
                              "get_num_frames", "get_animation_curve_names", "get_animation_notify_track_names",
                              "get_animation_notify_events", "get_animation_track_names"]),
        ("EditorAssetLibrary", ["does_asset_exist", "load_asset", "save_loaded_asset", "delete_asset", "find_asset_data"]),
        ("AnimPoseExtensions", ["get_anim_pose_at_frame", "is_valid", "get_bone_pose"]),
    ):
        cls = getattr(u, c, None)
        for m in methods:
            ok = bool(cls is not None and hasattr(cls, m))
            checks[f"{c}.{m}"] = ok
            if not ok:
                errors.append(f"missing unreal.{c}.{m}")
    batch_cls = getattr(u, "IKRetargetBatchOperation", None)
    for m in ("run_batch_retarget_with_results",):
        ok = bool(batch_cls is not None and hasattr(batch_cls, m))
        checks[f"IKRetargetBatchOperation.{m}"] = ok
        if not ok:
            errors.append(f"missing unreal.IKRetargetBatchOperation.{m}")
    ctrl_cls = getattr(u, "IKRetargeterController", None)
    for m in ("get_controller", "validate_retargeter"):
        ok = bool(ctrl_cls is not None and hasattr(ctrl_cls, m))
        checks[f"IKRetargeterController.{m}"] = ok
        if not ok:
            errors.append(f"missing unreal.IKRetargeterController.{m}")
    return checks, errors


def _load_pipeline_assets(u: Any) -> Tuple[Dict[str, Any], List[str]]:
    out: Dict[str, Any] = {}
    errors: List[str] = []
    for key, pkg in PATHS.items():
        if not _asset_exists(u, pkg):
            errors.append(f"required existing asset missing: {key}={pkg}")
            continue
        try:
            obj = _load_asset(u, pkg)
            if obj is None:
                errors.append(f"load returned None: {key}={pkg}")
            else:
                out[key] = obj
        except Exception as e:  # noqa: BLE001
            errors.append(f"load failed {key}={pkg}: {e!r}")
    if all(k in out for k in ("source_mesh", "target_mesh", "retargeter")) and hasattr(u, "IKRetargeterController"):
        try:
            ctrl = u.IKRetargeterController.get_controller(out["retargeter"])
            rep = ctrl.validate_retargeter(out["source_mesh"], out["target_mesh"])
            v = {"is_ready": bool(_get(rep, ["is_ready", "b_is_ready"], False)),
                 "errors": [str(x) for x in (_get(rep, ["errors"], []) or [])],
                 "ops_that_cannot_run": [str(x) for x in (_get(rep, ["ops_that_cannot_run"], []) or [])]}
            out["retargeter_validation"] = v
            if not v["is_ready"]:
                errors.append("retargeter not ready: " + json.dumps(v, ensure_ascii=False))
        except Exception as e:  # noqa: BLE001
            errors.append(f"retargeter validate failed: {e!r}")
    return out, errors


def _pose_options(u: Any, eval_type_name: str) -> Any:
    opt = u.AnimPoseEvaluationOptions()
    _set(opt, ["evaluation_type"], getattr(u.AnimDataEvalType, eval_type_name))
    _set(opt, ["should_retarget"], False)
    _set(opt, ["extract_root_motion"], False)
    _set(opt, ["incorporate_root_motion_into_pose"], False)
    _set(opt, ["evaluate_curves"], True)
    return opt


def _sample_pose(u: Any, seq: Any, frame: int, bones: Sequence[str]) -> Dict[str, Any]:
    ext = u.AnimPoseExtensions
    pose = None
    mode = "COMPRESSED"
    for mt in ("COMPRESSED", "RAW"):
        try:
            opt = _pose_options(u, mt)
            pose = ext.get_anim_pose_at_frame(seq, int(frame), opt)
            if pose is not None and bool(ext.is_valid(pose)):
                mode = mt
                break
            pose = None
        except Exception:
            pose = None
    if pose is None:
        raise RuntimeError(f"invalid pose at frame {frame}")
    out = {"frame": int(frame), "eval_type": mode, "bones": {}}
    space = u.AnimPoseSpaces.WORLD
    for bn in bones:
        tr = ext.get_bone_pose(pose, bn, space)
        loc = _get(tr, ["translation"], None)
        if loc is None:
            try:
                loc = tr.translation
            except Exception:
                loc = None
        out["bones"][bn] = [float(loc.x), float(loc.y), float(loc.z)] if loc is not None else None
    return out


def _preflight(u: Any) -> Dict[str, Any]:
    errors: List[str] = []
    warnings: List[str] = []
    api_checks, api_errs = _api_preflight(u)
    errors.extend(api_errs)
    assets, asset_errs = _load_pipeline_assets(u)
    errors.extend(asset_errs)
    try:
        bundle, meta = _load_bundle()
    except Exception as e:  # noqa: BLE001
        bundle, meta = None, {}
        errors.append(f"bundle: {e!r}")
    collisions = {"source_exists": _asset_exists(u, SRC_PKG), "output_exists": _asset_exists(u, OUT_PKG)}
    if collisions["source_exists"] or collisions["output_exists"]:
        errors.append("target asset collisions; refusing to overwrite: " + json.dumps(collisions, ensure_ascii=False))
    if not (SRC_PKG + "").startswith(ALLOWED_ROOT) or not (OUT_PKG + "").startswith(ALLOWED_ROOT):
        errors.append("guarded root violation")
    rep = {
        "schema": 1, "kind": "courtcast_ue_import_preflight", "generated_at": _now(),
        "stage": "CourtCast", "mode": "preflight", "ok": not errors, "errors": errors, "warnings": warnings,
        "api_checks": api_checks,
        "pipeline_assets": {k: {"loaded": k in assets, "path": PATHS[k],
                                "validation": assets.get("retargeter_validation") if k == "retargeter" else None}
                            for k in PATHS},
        "bundle": meta, "collisions": collisions,
        "guarded_roots": [SRC_ROOT, OUT_ROOT],
        "planned_temp_source": SRC_PKG, "planned_output": OUT_PKG,
        "note": "Preflight is read-only for assets. Host must ensure resident editor PIE=false before apply.",
    }
    return rep


def _set_root_flags(u: Any, al: Any, seq: Any, enabled: bool, forced: bool) -> None:
    al.set_root_motion_lock_type(seq, _enum_zero(u.RootMotionRootLock))
    al.set_is_root_motion_lock_forced(seq, bool(forced))
    al.set_root_motion_enabled(seq, bool(enabled))


def _create_clean_source(u: Any, bundle: dict, assets: Dict[str, Any], cfg: dict, ledger: dict) -> Any:
    al = _al(u)
    if _asset_exists(u, SRC_PKG):
        raise RuntimeError(f"temp source already exists: {SRC_PKG}")
    keys = int(bundle["timing"]["source_keys"])
    frames = int(bundle["timing"]["source_frames"])
    fps_n, fps_d = bundle["timing"]["fps"]
    factory = u.AnimSequenceFactory()
    if not _set(factory, ["target_skeleton", "TargetSkeleton"], assets["source_skeleton"]):
        raise RuntimeError("could not set AnimSequenceFactory.target_skeleton")
    _set(factory, ["preview_skeletal_mesh", "PreviewSkeletalMesh"], assets["source_mesh"])
    tools = u.AssetToolsHelpers.get_asset_tools()
    seq = tools.create_asset(SOURCE_NAME, SRC_ROOT, u.AnimSequence, factory)
    if seq is None:
        raise RuntimeError(f"create_asset returned None for {SRC_PKG}")
    ledger["created_assets"].append({"package": SRC_PKG, "kind": "clean_source", "owned": True, "created_at": _now()})
    _refresh_registry(u, [SRC_ROOT])
    ctrl = _get(seq, ["controller", "Controller"], None)
    if ctrl is None:
        raise RuntimeError("created AnimSequence has no controller")
    ctrl.open_bracket("CourtCast clean source RopePull_Loop", False)
    try:
        ctrl.set_frame_rate(_make_frame_rate(u, int(fps_n), int(fps_d)), False)
        ctrl.set_number_of_frames(_make_frame_number(u, frames), False)
        for bone in bundle["bones"]:
            bn = bone["name"]
            pos = [u.Vector(float(p[0]), float(p[1]), float(p[2])) for p in bone["positions"]]
            rot = [u.Quat(float(q[0]), float(q[1]), float(q[2]), float(q[3])) for q in bone["rotations"]]
            scl = [u.Vector(float(s[0]), float(s[1]), float(s[2])) for s in bone["scales"]]
            if not bool(ctrl.add_bone_curve(bn, False)):
                raise RuntimeError(f"add_bone_curve({bn}) returned False")
            if not bool(ctrl.set_bone_track_keys(bn, pos, rot, scl, False)):
                raise RuntimeError(f"set_bone_track_keys({bn}) returned False")
    finally:
        ctrl.close_bracket(False)
    _set_root_flags(u, al, seq, False, True)
    try:
        seq.modify()
    except Exception:
        pass
    if not _save_loaded(u, seq, SRC_PKG):
        raise RuntimeError(f"save clean source failed: {SRC_PKG}")
    _refresh_registry(u, [SRC_ROOT])
    reloaded = _load_asset(u, SRC_PKG)
    if reloaded is None:
        raise RuntimeError(f"clean source not reloadable: {SRC_PKG}")
    verify: Dict[str, Any] = {"ok": True, "errors": []}
    try:
        length = float(reloaded.get_play_length())
        nf = int(al.get_num_frames(reloaded))
        verify.update({"length_sec": round(length, 6), "frames": nf, "expected_length_sec": round(frames / (fps_n / float(fps_d)), 6)})
        if abs(length - frames / (fps_n / float(fps_d))) > 0.01 or nf != frames:
            verify["errors"].append("clean source length/frame mismatch")
        pc = bundle.get("output_pose_checks") or {}
        if pc:
            verify["pose_checks"] = []
            for idx, fr in enumerate(pc.get("frames", [])):
                sp = _sample_pose(u, reloaded, int(fr), list(pc["bones"].keys()))
                diffs = {}
                for bn, arr in pc["bones"].items():
                    got = sp["bones"].get(bn)
                    if got is None:
                        diffs[bn] = 999.0
                    else:
                        diffs[bn] = round(math.dist(arr[idx], got), 3)
                mx = max(diffs.values()) if diffs else 0.0
                verify["pose_checks"].append({"frame": int(fr), "max_pos_diff_cm": mx, "diffs": diffs})
                if mx > 0.5:
                    verify["errors"].append(f"clean source pose mismatch frame {fr}: {mx}cm")
    except Exception as e:  # noqa: BLE001
        verify["errors"].append(f"verify exception: {e!r}")
    verify["ok"] = not verify["errors"]
    ledger["clean_source"] = {"package": SRC_PKG, "verify": verify}
    if not verify["ok"]:
        raise RuntimeError("clean source verify failed: " + json.dumps(verify["errors"], ensure_ascii=False))
    return reloaded


def _asset_data_for(u: Any, pkg: str) -> Any:
    for fn in (lambda: u.EditorAssetLibrary.find_asset_data(_obj_path(pkg)), lambda: u.EditorAssetLibrary.find_asset_data(pkg)):
        try:
            ad = fn()
            if ad is not None and str(_get(ad, ["asset_name", "assetName"], "") or ""):
                return ad
        except Exception:
            continue
    raise RuntimeError(f"find_asset_data failed for {pkg}")


def _retarget(u: Any, assets: Dict[str, Any]) -> List[Dict[str, Any]]:
    inputs = u.IKRetargetBatchOperationInputs()
    fields = {
        "assets_to_retarget": (["assets_to_retarget", "assetsToRetarget"], [_asset_data_for(u, SRC_PKG)]),
        "source_mesh": (["source_mesh", "sourceMesh"], assets["source_mesh"]),
        "target_mesh": (["target_mesh", "targetMesh"], assets["target_mesh"]),
        "ik_retarget_asset": (["ik_retarget_asset", "ikRetargetAsset"], assets["retargeter"]),
        "target_path": (["target_path", "targetPath"], OUT_ROOT),
        "prefix": (["prefix"], "CC_"),
    }
    missing = []
    for k, (names, val) in fields.items():
        if not _set(inputs, names, val):
            missing.append(k)
    if missing:
        raise RuntimeError("could not set IKRetargetBatchOperationInputs fields: " + str(missing))
    _set(inputs, ["suffix"], "")
    _set(inputs, ["search"], "")
    _set(inputs, ["replace"], "")
    _set(inputs, ["use_source_path", "b_use_source_path", "bUseSourcePath"], False)
    _set(inputs, ["include_referenced_assets", "b_include_referenced_assets", "bIncludeReferencedAssets"], False)
    _set(inputs, ["overwrite_existing_files", "b_overwrite_existing_files", "bOverwriteExistingFiles"], False)
    raw = u.IKRetargetBatchOperation.run_batch_retarget_with_results(inputs)
    out = []
    for r in (raw or []):
        sad = _get(r, ["source_asset", "sourceAsset"], None)
        rad = _get(r, ["retargeted_asset", "retargetedAsset"], None)
        out.append({
            "source_name": str(_get(sad, ["asset_name", "assetName"], "") or ""),
            "retargeted_asset_path": str(_get(r, ["retargeted_asset_path", "retargetedAssetPath"], "") or ""),
            "retargeted_asset_name": str(_get(rad, ["asset_name", "assetName"], "") or ""),
            "status": str(_get(r, ["status"], "") or ""),
            "reason": str(_get(r, ["reason"], "") or ""),
        })
    return out


def _verify_output(u: Any, bundle: dict, seq: Any) -> Dict[str, Any]:
    al = _al(u)
    frames = int(bundle["timing"]["source_frames"])
    fps_n, fps_d = bundle["timing"]["fps"]
    exp_len = frames / (fps_n / float(fps_d))
    errs: List[str] = []
    v: Dict[str, Any] = {"ok": False, "errors": errs, "expected_frames": frames, "expected_length_sec": round(exp_len, 6)}
    try:
        length = float(seq.get_play_length())
        nf = int(al.get_num_frames(seq))
        v.update({"length_sec": round(length, 6), "frames": nf})
        if abs(length - exp_len) > 0.02 or nf != frames:
            errs.append("output length/frame mismatch")
        v["root_motion_enabled"] = bool(al.is_root_motion_enabled(seq))
        v["root_motion_lock_forced"] = bool(al.is_root_motion_lock_forced(seq))
        v["root_motion_lock_type"] = str(al.get_root_motion_lock_type(seq))
        if v["root_motion_enabled"] or not v["root_motion_lock_forced"] or "ZERO" not in v["root_motion_lock_type"].upper():
            errs.append("rootless flags not disabled/forced ZERO")
        nt = [str(x) for x in al.get_animation_notify_track_names(seq)]
        ne = [str(x) for x in al.get_animation_notify_events(seq)]
        v["notify_tracks_after"] = nt
        v["notify_events_after"] = ne
        if len(nt) > 1 or ne:
            errs.append("notify traces remain")
        curves = [str(x) for x in al.get_animation_curve_names(seq, u.RawCurveTrackTypes.RCT_FLOAT)]
        v["curves_after"] = curves
        if curves:
            errs.append("unexpected float curves after postprocess")
        tracks = [str(x) for x in al.get_animation_track_names(seq)]
        v["track_count"] = len(tracks)
        v["has_root_track"] = any(x.lower() == "root" for x in tracks)
        if v["has_root_track"]:
            errs.append("root bone track still present")
        sample_frames = [0, 25, 50, 75, 100, 120]
        bones = ["root", "pelvis", "spine_05", "head", "hand_l", "hand_r", "foot_l", "foot_r"]
        poses = {fr: _sample_pose(u, seq, fr, bones) for fr in sample_frames}
        root_max = 0.0
        for fr, sp in poses.items():
            rp = sp["bones"].get("root") or [0, 0, 0]
            root_max = max(root_max, max(abs(x) for x in rp))
        v["root_pose_max_abs_cm"] = round(root_max, 5)
        if root_max > 0.1:
            errs.append(f"root pose not zero: {root_max}cm")
        def bp(fr: int, bn: str) -> List[float]:
            p = poses[fr]["bones"].get(bn)
            return p if p is not None else [0.0, 0.0, 0.0]
        p0 = poses[0]["bones"]
        p50 = poses[50]["bones"]
        v["pose_samples"] = {str(fr): poses[fr]["bones"] for fr in sample_frames}
        # Non-T-pose and rope-pull motion sanity on retargeted SK_Mannequin (faces +Y).
        hl0, hr0, hl50, hr50 = bp(0, "hand_l"), bp(0, "hand_r"), bp(50, "hand_l"), bp(50, "hand_r")
        pv0, pv50 = bp(0, "pelvis"), bp(50, "pelvis")
        fl0, fr0 = bp(0, "foot_l"), bp(0, "foot_r")
        v["motion_checks"] = {
            "hand_height_cm_frame0": [round(hl0[2], 2), round(hr0[2], 2)],
            "hand_height_cm_frame50": [round(hl50[2], 2), round(hr50[2], 2)],
            "hand_l_ydelta_50_minus_0_cm": round(hl50[1] - hl0[1], 2),
            "pelvis_ydelta_50_minus_0_cm": round(pv50[1] - pv0[1], 2),
            "foot_height_cm_frame0": [round(fl0[2], 2), round(fr0[2], 2)],
        }
        if not (70.0 <= hl0[2] <= 130.0 and 70.0 <= hr0[2] <= 130.0):
            errs.append("retargeted hand height outside rope-grip range (possible retarget failure)")
        if abs(hl0[0] - hr0[0]) > 45.0:
            errs.append("hands too far apart laterally (possible T-pose)")
        if not (fl0[2] < 25.0 and fr0[2] < 25.0 and 55.0 < pv0[2] < 115.0):
            errs.append("retargeted ground/pelvis sanity failed")
        if not (hl50[1] - hl0[1] < -3.0):
            errs.append("pull stroke hand backward travel missing after retarget")
        if not (pv50[1] - pv0[1] < -2.0):
            errs.append("pull stroke pelvis backward shift missing after retarget")
    except Exception as e:  # noqa: BLE001
        errs.append(f"verify exception: {e!r}")
    v["ok"] = not errs
    return v


def _postprocess_output(u: Any, bundle: dict, seq: Any) -> Dict[str, Any]:
    al = _al(u)
    info: Dict[str, Any] = {"pre": {}}
    try:
        info["pre"]["length_sec"] = float(seq.get_play_length())
        info["pre"]["frames"] = int(al.get_num_frames(seq))
    except Exception:
        pass
    try:
        al.remove_all_animation_notify_tracks(seq)
    except Exception as e:  # noqa: BLE001
        info["notify_clean_error"] = repr(e)
    try:
        al.remove_bone_animation(seq, "root", False, True)
    except Exception as e:  # noqa: BLE001
        info["root_remove_error"] = repr(e)
        raise
    _set_root_flags(u, al, seq, False, True)
    try:
        seq.modify()
    except Exception:
        pass
    if not _save_loaded(u, seq, OUT_PKG):
        raise RuntimeError(f"save postprocessed output failed: {OUT_PKG}")
    _refresh_registry(u, [OUT_ROOT])
    reloaded = _load_asset(u, OUT_PKG)
    if reloaded is None:
        raise RuntimeError(f"output not reloadable: {OUT_PKG}")
    info["verify"] = _verify_output(u, bundle, reloaded)
    return info


def run_preflight(u: Any) -> Dict[str, Any]:
    rep = _preflight(u)
    tag = _run_tag()
    out = REPORT_DIR / f"ue_import_preflight_{tag}.json"
    rep["report_path"] = str(out.relative_to(REPO)).replace("\\", "/")
    _write_json(out, rep)
    print("CourtCast_IMPORT_PREFLIGHT ok=%s errors=%d report=%s" % (rep["ok"], len(rep["errors"]), out))
    if rep["errors"]:
        print("CourtCast_IMPORT_PREFLIGHT_ERRORS", json.dumps(rep["errors"][:8], ensure_ascii=False))
    return rep


def run_apply(u: Any) -> Dict[str, Any]:
    cfg = _cfg()
    tag = _run_tag()
    pre = _preflight(u)
    ledger_path = STAGE / "Reports" / f"ue_import_ledger_{tag}.json"
    ledger: Dict[str, Any] = {
        "schema": 1, "kind": "courtcast_ue_import_ledger", "run_id": tag, "created_at": _now(), "updated_at": _now(),
        "mode": "apply", "guarded_roots": [SRC_ROOT, OUT_ROOT], "created_assets": [], "clean_source": {}, "output": {},
        "batches": [], "cleanup": {}, "errors": [], "ok": False,
    }
    _write_json(ledger_path, ledger)
    summary: Dict[str, Any] = {
        "schema": 1, "kind": "courtcast_ue_import_summary", "run_id": tag, "started": _now(),
        "preflight_ok": pre["ok"], "preflight_errors": pre["errors"], "ledger": str(ledger_path.relative_to(REPO)).replace("\\", "/"),
        "output_package": OUT_PKG, "ok": False, "errors": [],
    }
    if not pre["ok"]:
        summary["errors"] = pre["errors"]
        out = REPORT_DIR / f"ue_import_apply_{tag}.json"
        _write_json(out, summary)
        print("CourtCast_IMPORT_ABORT preflight failed:", json.dumps(pre["errors"][:8], ensure_ascii=False))
        return summary
    bundle, meta = _load_bundle()
    assets, aerrs = _load_pipeline_assets(u)
    if aerrs:
        summary["errors"] = aerrs
        return summary
    try:
        seq_src = _create_clean_source(u, bundle, assets, cfg, ledger)
        ledger["updated_at"] = _now()
        _write_json(ledger_path, ledger)
        print("CourtCast_SOURCE_OK pkg=%s" % SRC_PKG)
        results = _retarget(u, assets)
        ledger["batches"].append({"chunk": [SOURCE_NAME], "results": results})
        _refresh_registry(u, [OUT_ROOT])
        _write_json(ledger_path, ledger)
        _refresh_registry(u, [OUT_ROOT])
        if not _asset_exists(u, OUT_PKG):
            raise RuntimeError(f"retarget output missing: {OUT_PKG}; batch={json.dumps(results, ensure_ascii=False)}")
        ledger["created_assets"].append({"package": OUT_PKG, "kind": "output", "owned": True, "created_at": _now(),
                                         "retarget_results": results})
        seq_out = _load_asset(u, OUT_PKG)
        if seq_out is None or str(_get(seq_out, ["get_class"], lambda: None)) == "None":
            # class name check is best-effort; load success is authoritative
            pass
        info = _postprocess_output(u, bundle, seq_out)
        ledger["output"] = {"package": OUT_PKG, "postprocess": info, "file": _record_asset_file(OUT_PKG)}
        summary["output"] = {"package": OUT_PKG, "verify": info["verify"], "file": _record_asset_file(OUT_PKG)}
        if not info["verify"]["ok"]:
            raise RuntimeError("output verify failed: " + json.dumps(info["verify"]["errors"], ensure_ascii=False))
        print("CourtCast_OUTPUT_OK pkg=%s frames=%s len=%s" % (OUT_PKG, info["verify"].get("frames"), info["verify"].get("length_sec")))
        if not cfg["keep_source"]:
            try:
                before = _asset_exists(u, SRC_PKG)
                deleted = bool(u.EditorAssetLibrary.delete_asset(SRC_PKG)) if before else True
                after = _asset_exists(u, SRC_PKG)
                ledger["cleanup"][SRC_PKG] = {"before": before, "deleted": deleted, "after": after, "kept": False}
                if after:
                    raise RuntimeError(f"temp source still exists after delete_asset: {SRC_PKG}")
                print("CourtCast_SOURCE_CLEANUP ok=1 pkg=%s" % SRC_PKG)
            except Exception as e:  # noqa: BLE001
                ledger["errors"].append(f"cleanup: {e!r}")
                summary["errors"].append(f"cleanup: {e!r}")
        summary["bundle"] = meta
        summary["output_file"] = _record_asset_file(OUT_PKG)
        summary["ok"] = not ledger["errors"] and not summary["errors"] and bool(info["verify"]["ok"])
    except Exception as e:  # noqa: BLE001
        ledger["errors"].append(repr(e))
        summary["errors"].append(repr(e))
        traceback.print_exc()
    ledger["ok"] = summary["ok"]
    ledger["updated_at"] = _now()
    summary["finished"] = _now()
    _write_json(ledger_path, ledger)
    out = REPORT_DIR / f"ue_import_apply_{tag}.json"
    summary["report_path"] = str(out.relative_to(REPO)).replace("\\", "/")
    _write_json(out, summary)
    print("CourtCast_IMPORT_APPLY ok=%s output=%s report=%s" % (summary["ok"], OUT_PKG, out))
    return summary


def run_cleanup(u: Any) -> Dict[str, Any]:
    cfg = _cfg()
    tag = _run_tag()
    ledger_path = pathlib.Path(cfg["ledger"]) if cfg["ledger"] else None
    errs: List[str] = []
    results: Dict[str, Any] = {}
    if ledger_path is None or not ledger_path.exists():
        raise RuntimeError("CC_LEDGER must point to a CourtCast ledger JSON created by apply")
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    created = ledger.get("created_assets", [])
    for rec in reversed(created):
        pkg = str(rec.get("package", ""))
        if not pkg.startswith(ALLOWED_ROOT) or not rec.get("owned"):
            errs.append(f"refusing non-owned/out-of-root package: {pkg}")
            continue
        try:
            before = _asset_exists(u, pkg)
            deleted = bool(u.EditorAssetLibrary.delete_asset(pkg)) if before else True
            after = _asset_exists(u, pkg)
            results[pkg] = {"kind": rec.get("kind"), "before": before, "deleted": deleted, "after": after}
            if after:
                errs.append(f"still exists: {pkg}")
        except Exception as e:  # noqa: BLE001
            errs.append(f"{pkg}: {e!r}")
    out = {"schema": 1, "kind": "courtcast_ue_import_cleanup", "generated_at": _now(), "ledger": str(ledger_path),
           "results": results, "errors": errs, "ok": not errs}
    _write_json(REPORT_DIR / f"ue_import_cleanup_{tag}.json", out)
    print("CourtCast_CLEANUP_DONE ok=%s assets=%d errors=%d" % (out["ok"], len(results), len(errs)))
    return out


def run(mode: Optional[str] = None) -> Dict[str, Any]:
    try:
        import unreal as u  # type: ignore
    except Exception:
        u = None
    if u is None:
        raise RuntimeError("unreal module unavailable; ue_import_ropepull.py must run inside the resident UE editor")
    cfg = _cfg()
    m = (mode or cfg["mode"] or "preflight").strip().lower()
    if m == "preflight":
        return run_preflight(u)
    if m == "apply":
        return run_apply(u)
    if m == "cleanup":
        return run_cleanup(u)
    raise RuntimeError(f"unknown CC_MODE={m!r}; expected preflight|apply|cleanup")


if __name__ == "__main__":
    RUN_RESULT = run()
    if isinstance(RUN_RESULT, dict):
        print("CourtCast_RESULT ok=", RUN_RESULT.get("ok"))
