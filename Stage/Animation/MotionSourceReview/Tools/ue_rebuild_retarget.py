#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Resident UE 5.9 tool: rebuild clean UEFN AnimSequences from JSON bundles and
retarget them to SK_Mannequin using the existing RTG_UEFN_to_Manny retargeter.

IMPORTANT:
  * Run ONLY inside the already-running resident UE editor (same PID), with
    PIE=false and no dirty Content/Map packages.  Do not run it from a standalone
    Python host.
  * This tool is provided for a LATER user-authorized UE session.  The
    MotionSourceReview offline stage never imports/executes it inside UE.
  * It NEVER loads original packages under
    /Game/Characters/UEFN_Mannequin/Animations/... (raw keys come exclusively
    from the verified JSON bundles in Stage/Animation/MotionSourceReview/Data/bundles).
  * All writes are guarded: new assets only under
    /Game/Guard/MotionSourceReview/_Src and /Game/Guard/MotionSourceReview/Anims
    (or a narrower path under /Game/Guard/MotionSourceReview/), plus Stage
    reports/ledgers.  Existing live Content/Guard/MotionTransfer assets are
    read-only inputs (retargeter) or untouched.
  * Modes (environment variable MSR_MODE, default "preflight"):
      preflight - read-only checks; writes Reports/resident_preflight_<tag>.json
      apply     - create clean sources, retarget in small batches, postprocess,
                  verify, clean owned temp sources; writes ledger + reports
      promote   - explicit optional copy of the two jump/land outputs to the
                  runtime candidate paths already referenced by
                  Source/ThreeBody/ThreeBodyHeroGait.inl (refuses existing dst)
      cleanup   - delete ONLY ledger-owned assets under guarded roots
  * Optional environment variables:
      MSR_ONLY=clip_id,clip_id     subset of selection_manifest clips
      MSR_OUTPUT_ROOT=/Game/Guard/MotionSourceReview/Anims
      MSR_SOURCE_ROOT=/Game/Guard/MotionSourceReview/_Src
      MSR_BATCH_SIZE=2             retarget batch size (1..2 recommended)
      MSR_KEEP_SOURCES=0           1 to keep temporary clean UEFN sources
      MSR_POLICY_OVERRIDE=...      "remove_root_zero_lock" or "preserve_root"
      MSR_FULL_JUMPLAND=0          1 to emit full official 0..115 land clip
      MSR_RUN_TAG=...              suffix for reports/ledger
      MSR_LEDGER=path              explicit ledger for cleanup mode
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
REPO = HERE.parents[3]
MANIFEST_PATH = STAGE / "Selection" / "selection_manifest.json"
INDEX_PATH = STAGE / "Data" / "bundle_index.json"
REPORT_DIR = STAGE / "Reports"
RUNS_DIR = STAGE / "Runs"
ALLOWED_GUARD_ROOT = "/Game/Guard/MotionSourceReview/"
FORBIDDEN_SOURCE_ANIM_PREFIX = "/Game/Characters/UEFN_Mannequin/Animations"


# --------------------------------------------------------------------------- generic helpers

def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def _sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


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
    pkg = pkg.strip().split(".")[0]
    if pkg.startswith("/Game/"):
        return "Content/" + pkg[len("/Game/"):] + ".uasset"
    return ""


def _record_asset_file(pkg: str) -> Dict[str, Any]:
    rel = _pkg_file_rel(pkg)
    p = REPO / rel if rel else None
    if p is not None and p.exists():
        return {"file_rel": rel, "file_exists": True, "bytes": p.stat().st_size, "sha256": _sha256_file(p)}
    return {"file_rel": rel, "file_exists": False}


def _write_json(path: pathlib.Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, indent=1) + "\n"
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(str(tmp), str(path))
    except Exception:
        try:
            if tmp.exists():
                tmp.unlink()
        except Exception:
            pass
        path.write_text(text, encoding="utf-8")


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
    fn_cls = getattr(u, "FrameNumber", None)
    if fn_cls is not None:
        try:
            return fn_cls(value=int(value))
        except Exception:
            try:
                return fn_cls(int(value))
            except Exception:
                pass
    return int(value)


def _enum(root_lock_cls: Any, lock_name: str) -> Any:
    key = (lock_name or "").split("::")[-1].lower()
    if key == "zero":
        cands = ("ZERO",)
    elif key in ("animfirstframe", "anim_first_frame"):
        cands = ("ANIM_FIRST_FRAME",)
    else:
        cands = ("REF_POSE",)
    for c in cands:
        if hasattr(root_lock_cls, c):
            return getattr(root_lock_cls, c)
    for c in ("REF_POSE", "ZERO"):
        if hasattr(root_lock_cls, c):
            return getattr(root_lock_cls, c)
    raise RuntimeError(f"RootMotionRootLock enum attr missing for {lock_name}")


def _load_asset(u: Any, pkg: str) -> Any:
    p = pkg.strip().split(".")[0]
    if p.startswith(FORBIDDEN_SOURCE_ANIM_PREFIX):
        raise RuntimeError(f"refusing to load original/dirty source animation package: {pkg}")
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
    try:
        return bool(u.EditorAssetLibrary.does_asset_exist(_obj_path(pkg)))
    except Exception:
        try:
            return bool(u.EditorAssetLibrary.does_asset_exist(pkg))
        except Exception:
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


def _refresh_registry(u: Any, paths: Sequence[str]) -> bool:
    try:
        ar = u.AssetRegistryHelpers.get_asset_registry()
        if ar is None:
            return False
        for args in ((list(paths), False, True), (list(paths), False), (list(paths),)):
            try:
                ar.scan_paths_synchronous(*args)
                return True
            except TypeError:
                continue
            except Exception:
                continue
    except Exception:
        pass
    return False


def _class_name(obj: Any) -> str:
    try:
        return str(obj.get_class().get_name())
    except Exception:
        return ""


def _al(u: Any) -> Any:
    al = getattr(u, "AnimationLibrary", None)
    if al is None:
        raise RuntimeError("unreal.AnimationLibrary unavailable")
    return al


# --------------------------------------------------------------------------- plan / config

def _load_plan() -> Tuple[Dict[str, Any], Dict[str, Any]]:
    if not MANIFEST_PATH.exists() or not INDEX_PATH.exists():
        raise RuntimeError("selection_manifest.json or bundle_index.json missing; run build_bundles.py first")
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    index = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    return manifest, index


def _cfg(manifest: Dict[str, Any]) -> Dict[str, Any]:
    paths = manifest["paths"]
    mode = os.environ.get("MSR_MODE", "preflight").strip().lower()
    only = [x.strip() for x in os.environ.get("MSR_ONLY", "").split(",") if x.strip()]
    out_root = os.environ.get("MSR_OUTPUT_ROOT", paths["output_package_root"]).strip().rstrip("/")
    src_root = os.environ.get("MSR_SOURCE_ROOT", paths["temp_source_package_root"]).strip().rstrip("/")
    override = os.environ.get("MSR_POLICY_OVERRIDE", "").strip()
    try:
        batch_size = int(os.environ.get("MSR_BATCH_SIZE", "2") or "2")
    except Exception:
        batch_size = 2
    return {
        "mode": mode, "only": only, "output_root": out_root, "source_root": src_root,
        "batch_size": max(1, min(2, batch_size)),
        "keep_sources": os.environ.get("MSR_KEEP_SOURCES", "0").strip() in ("1", "true", "True"),
        "policy_override": override if override in ("remove_root_zero_lock", "preserve_root") else "",
        "full_jumpland": os.environ.get("MSR_FULL_JUMPLAND", "0").strip() in ("1", "true", "True"),
        "run_tag": os.environ.get("MSR_RUN_TAG", "").strip(),
        "ledger": os.environ.get("MSR_LEDGER", "").strip(),
    }


def _run_tag(cfg: Dict[str, Any]) -> str:
    base = time.strftime("%Y%m%d_%H%M%S")
    return base + ("_" + cfg["run_tag"] if cfg["run_tag"] else "")


def _selected(manifest: Dict[str, Any], index: Dict[str, Any], cfg: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[str]]:
    errors: List[str] = []
    idx = {c["clip_id"]: c for c in index.get("clips", [])}
    entries = manifest["clips"]
    if cfg["only"]:
        want = set(cfg["only"])
        known = {e["clip_id"] for e in entries}
        miss = sorted(want - known)
        if miss:
            errors.append(f"MSR_ONLY contains unknown clip ids: {miss}")
        entries = [e for e in entries if e["clip_id"] in want]
    out = []
    for e in entries:
        ic = idx.get(e["clip_id"])
        if ic is None:
            errors.append(f"clip {e['clip_id']} missing from bundle_index.json")
            continue
        rec = dict(e)
        rec["_index"] = ic
        rec["_policy"] = cfg["policy_override"] or e["root_policy"]
        out.append(rec)
    return out, errors


def _bundle_path(entry: Dict[str, Any]) -> pathlib.Path:
    return REPO / entry["_index"]["bundle_file"]


def _load_bundle(entry: Dict[str, Any], errors: List[str]) -> Optional[Dict[str, Any]]:
    p = _bundle_path(entry)
    if not p.exists():
        errors.append(f"{entry['clip_id']}: bundle missing {p}")
        return None
    sha = _sha256_file(p)
    if sha != entry["_index"]["bundle_sha256"]:
        errors.append(f"{entry['clip_id']}: bundle sha mismatch")
        return None
    try:
        b = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        errors.append(f"{entry['clip_id']}: bundle JSON error {e!r}")
        return None
    if b.get("kind") != "msr_clean_source_bundle" or len(b.get("bones", [])) != 93:
        errors.append(f"{entry['clip_id']}: unexpected bundle schema/bone count")
        return None
    keys = int(b["timing"]["source_keys"])
    for bone in b["bones"]:
        n = len(bone.get("positions", []))
        if n != keys or len(bone.get("rotations", [])) != keys or len(bone.get("scales", [])) != keys:
            errors.append(f"{entry['clip_id']}: bone {bone.get('name')} key array length mismatch")
            return None
    return b


def _clip_range(bundle: Dict[str, Any], cfg: Dict[str, Any]) -> Tuple[int, int, bool]:
    t = bundle["timing"]
    trim = t.get("trim")
    if cfg["full_jumpland"] and bundle["clip_id"] == "Jump_Land_Core":
        return 0, int(t["source_frames"]), True
    if trim:
        return int(trim["start_frame"]), int(trim["end_frame"]), False
    return 0, int(t["source_frames"]), False


def _curve_keys_for_apply(curve: Dict[str, Any], bundle: Dict[str, Any], sf: int, ef: int, override_full: bool) -> List[Dict[str, Any]]:
    if not override_full:
        return list(curve.get("output_keys", []))
    if curve.get("output_keys"):
        raise RuntimeError(f"{bundle['clip_id']}: MSR_FULL_JUMPLAND override with non-empty curves is not supported")
    return []


# --------------------------------------------------------------------------- UE API checks

def _api_preflight(u: Any) -> Tuple[Dict[str, Any], List[str]]:
    checks: Dict[str, Any] = {}
    errors: List[str] = []
    classes = ["EditorAssetLibrary", "AssetToolsHelpers", "AnimSequence", "AnimSequenceFactory", "AnimationLibrary",
               "IKRetargetBatchOperation", "IKRetargetBatchOperationInputs", "IKRetargeterController",
               "AnimPoseExtensions", "AnimPoseEvaluationOptions", "AnimDataEvalType", "AnimPoseSpaces",
               "RootMotionRootLock", "RawCurveTrackTypes", "FrameRate", "FrameNumber", "Vector", "Quat"]
    for c in classes:
        ok = hasattr(u, c)
        checks[f"class:{c}"] = ok
        if not ok:
            errors.append(f"missing unreal.{c}")
    al_methods = ["add_curve", "add_float_curve_keys", "remove_all_animation_notify_tracks", "remove_bone_animation",
                  "set_root_motion_enabled", "set_is_root_motion_lock_forced", "set_root_motion_lock_type",
                  "is_root_motion_enabled", "is_root_motion_lock_forced", "get_root_motion_lock_type",
                  "get_num_frames", "get_animation_curve_names", "get_float_keys", "get_animation_notify_track_names",
                  "get_animation_notify_events", "get_animation_notify_event_names", "get_animation_track_names",
                  "extract_root_track_transform", "get_bone_pose_for_frame"]
    al_cls = getattr(u, "AnimationLibrary", None)
    for m in al_methods:
        ok = bool(al_cls is not None and hasattr(al_cls, m))
        checks[f"AnimationLibrary.{m}"] = ok
        if not ok:
            errors.append(f"missing unreal.AnimationLibrary.{m}")
    eal_methods = ["does_asset_exist", "load_asset", "find_asset_data", "save_loaded_asset", "delete_asset", "duplicate_asset"]
    eal_cls = getattr(u, "EditorAssetLibrary", None)
    for m in eal_methods:
        ok = bool(eal_cls is not None and hasattr(eal_cls, m))
        checks[f"EditorAssetLibrary.{m}"] = ok
        if not ok:
            errors.append(f"missing unreal.EditorAssetLibrary.{m}")
    batch_cls = getattr(u, "IKRetargetBatchOperation", None)
    ok = bool(batch_cls is not None and hasattr(batch_cls, "run_batch_retarget_with_results"))
    checks["IKRetargetBatchOperation.run_batch_retarget_with_results"] = ok
    if not ok:
        errors.append("missing IKRetargetBatchOperation.run_batch_retarget_with_results")
    ctrl_cls = getattr(u, "IKRetargeterController", None)
    for m in ("get_controller", "validate_retargeter"):
        ok = bool(ctrl_cls is not None and hasattr(ctrl_cls, m))
        checks[f"IKRetargeterController.{m}"] = ok
        if not ok:
            errors.append(f"missing IKRetargeterController.{m}")
    for enum_cls, attrs in ((getattr(u, "RootMotionRootLock", None), ("REF_POSE", "ZERO")),
                            (getattr(u, "RawCurveTrackTypes", None), ("RCT_FLOAT",)),
                            (getattr(u, "AnimDataEvalType", None), ("COMPRESSED", "RAW")),
                            (getattr(u, "AnimPoseSpaces", None), ("WORLD",))):
        for a_name in attrs:
            ok = bool(enum_cls is not None and hasattr(enum_cls, a_name))
            checks[f"enum:{a_name}"] = ok
            if not ok:
                errors.append(f"missing enum value {a_name}")
    pose_cls = getattr(u, "AnimPoseExtensions", None)
    for m in ("get_anim_pose_at_frame", "is_valid", "get_bone_pose"):
        ok = bool(pose_cls is not None and hasattr(pose_cls, m))
        checks[f"AnimPoseExtensions.{m}"] = ok
        if not ok:
            errors.append(f"missing AnimPoseExtensions.{m}")
    at_cls = getattr(u, "AssetToolsHelpers", None)
    has_tools = bool(at_cls is not None and hasattr(at_cls, "get_asset_tools"))
    checks["AssetToolsHelpers.get_asset_tools"] = has_tools
    if not has_tools:
        errors.append("missing AssetToolsHelpers.get_asset_tools")
    return checks, errors


def _validation_dict(rep: Any) -> Dict[str, Any]:
    return {"is_ready": bool(_get(rep, ["is_ready", "b_is_ready"], False)),
            "ops_that_cannot_run": [str(x) for x in (_get(rep, ["ops_that_cannot_run"], []) or [])],
            "errors": [str(x) for x in (_get(rep, ["errors"], []) or [])],
            "warnings": [str(x) for x in (_get(rep, ["warnings"], []) or [])]}


def _load_pipeline_assets(u: Any, manifest: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    out: Dict[str, Any] = {}
    errors: List[str] = []
    p = manifest["paths"]
    wanted = {"skeleton": p["source_skeleton_asset"], "source_mesh": p["source_mesh"],
              "target_mesh": p["target_mesh"], "retargeter": p["retargeter"]}
    for key, pkg in wanted.items():
        if not _asset_exists(u, pkg):
            errors.append(f"required existing asset missing: {key}={pkg}")
            continue
        try:
            obj = _load_asset(u, pkg)
        except Exception as e:  # noqa: BLE001
            errors.append(f"load failed: {key}={pkg}: {e!r}")
            continue
        if obj is None:
            errors.append(f"load returned None: {key}={pkg}")
            continue
        out[key] = obj
    if all(k in out for k in ("source_mesh", "target_mesh", "retargeter")) and hasattr(u, "IKRetargeterController"):
        try:
            ctrl = u.IKRetargeterController.get_controller(out["retargeter"])
            rep = ctrl.validate_retargeter(out["source_mesh"], out["target_mesh"])
            v = _validation_dict(rep)
            out["retargeter_validation"] = v
            if not v["is_ready"]:
                errors.append("existing retargeter validation not ready: " + json.dumps(v, ensure_ascii=False))
        except Exception as e:  # noqa: BLE001
            errors.append(f"retargeter validate failed: {e!r}")
    return out, errors


def _preflight(u: Any, manifest: Dict[str, Any], index: Dict[str, Any], entries: List[Dict[str, Any]], cfg: Dict[str, Any],
               bundles: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    errors: List[str] = []
    warnings: List[str] = []
    if not (cfg["source_root"] + "/").startswith(ALLOWED_GUARD_ROOT):
        errors.append(f"MSR_SOURCE_ROOT outside guarded stage root: {cfg['source_root']}")
    if not (cfg["output_root"] + "/").startswith(ALLOWED_GUARD_ROOT):
        errors.append(f"MSR_OUTPUT_ROOT outside guarded stage root: {cfg['output_root']}")
    if cfg["mode"] == "apply" and cfg["batch_size"] > 2:
        cfg["batch_size"] = 2
    api_checks, api_errs = _api_preflight(u)
    errors.extend(api_errs)
    assets, asset_errs = _load_pipeline_assets(u, manifest)
    errors.extend(asset_errs)
    idx_sha = _sha256_file(INDEX_PATH)
    if index.get("selection_sha256") and mu_sha_manifest() != index["selection_sha256"]:
        errors.append("selection_manifest.json changed after bundle build (bundle_index.selection_sha256 mismatch); rerun build_bundles.py")
    collisions: Dict[str, List[str]] = {"source_exists": [], "output_exists": []}
    plan = []
    for e in entries:
        b = bundles.get(e["clip_id"])
        if b is None:
            continue
        sf, ef, override_full = _clip_range(b, cfg)
        nkeys = ef - sf + 1
        out_frames = nkeys - 1
        fps_n, fps_d = b["timing"]["fps"]
        src_pkg = cfg["source_root"] + "/" + b["source"]["asset_name"]
        out_asset_name = b["output"]["asset_name"]
        if not out_asset_name.startswith("MSR_"):
            errors.append(f"{e['clip_id']}: output asset name must start with MSR_")
        out_pkg = cfg["output_root"] + "/" + out_asset_name
        if _asset_exists(u, src_pkg):
            collisions["source_exists"].append(src_pkg)
        if _asset_exists(u, out_pkg):
            collisions["output_exists"].append(out_pkg)
        plan.append({"clip_id": e["clip_id"], "role": e["role"], "source_asset": b["source"]["asset_name"],
                     "source_bundle": str(_bundle_path(e).relative_to(REPO)).replace("\\", "/"),
                     "bundle_sha256": e["_index"]["bundle_sha256"],
                     "source_sha256": b["source"]["sha256"], "source_package_original": b["source"]["package"],
                     "original_loaded_in_ue": False,
                     "clean_source_package": src_pkg, "output_package": out_pkg,
                     "output_asset_name": out_asset_name, "root_policy": e["_policy"],
                     "source_copy_rel": _pkg_file_rel(src_pkg), "output_copy_rel": _pkg_file_rel(out_pkg),
                     "trim_start_frame": sf, "trim_end_frame": ef, "override_full_jumpland": override_full,
                     "out_frames": out_frames, "out_keys": nkeys, "out_length_sec": round(out_frames / (fps_n / float(fps_d)), 6),
                     "fps": [fps_n, fps_d], "curves": [c["name"] for c in b["curves"]],
                     "source_root_flags": b["source"]["root_flags"],
                     "runtime_candidate_path": e.get("runtime_candidate_path")})
    if cfg["mode"] in ("apply", "preflight"):
        if collisions["source_exists"] or collisions["output_exists"]:
            errors.append("target asset collisions; refusing to touch existing assets: " +
                          json.dumps(collisions, ensure_ascii=False))
    report = {
        "schema": 1, "kind": "msr_resident_preflight", "generated_at": _now(), "mode": cfg["mode"],
        "stage": "MotionSourceReview", "ue_module": bool(u is not None),
        "ok": not errors, "errors": errors, "warnings": warnings,
        "api_checks": api_checks,
        "pipeline_assets": {k: {"loaded": (k in assets), "validation": assets.get("retargeter_validation") if k == "retargeter" else None}
                            for k in ("skeleton", "source_mesh", "target_mesh", "retargeter")},
        "collisions": collisions, "plan": plan, "guarded_roots": [cfg["source_root"], cfg["output_root"]],
        "note": "Preflight is read-only for assets. Host must ensure resident editor PIE=false and no dirty Content/Map before apply.",
    }
    return report


def mu_sha_manifest() -> str:
    return _sha256_file(MANIFEST_PATH)


# --------------------------------------------------------------------------- build clean source

def _set_root_flags(u: Any, al: Any, seq: Any, enabled: bool, forced: bool, lock_name: str) -> None:
    al.set_root_motion_lock_type(seq, _enum(u.RootMotionRootLock, lock_name))
    al.set_is_root_motion_lock_forced(seq, bool(forced))
    al.set_root_motion_enabled(seq, bool(enabled))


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
    mode = "COMPRESSED"
    pose = None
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
    space = u.AnimPoseSpaces.WORLD
    out = {"frame": int(frame), "eval_type": mode, "bones": {}}
    for bn in bones:
        tr = ext.get_bone_pose(pose, bn, space)
        loc = _get(tr, ["translation"], None)
        out["bones"][bn] = [float(loc.x), float(loc.y), float(loc.z)] if loc is not None else None
    return out


def _root_track_motion(u: Any, al: Any, seq: Any, nframes: int, length: float, max_samples: int = 90) -> Dict[str, Any]:
    step = max(1, int(math.ceil(max(1, nframes) / float(max_samples))))
    frames = list(range(0, nframes + 1, step))
    if frames[-1] != nframes:
        frames.append(nframes)
    samples = []
    for fr in frames:
        t = (length * fr / float(nframes)) if nframes > 0 else 0.0
        try:
            tr = al.extract_root_track_transform(seq, float(t))
            loc = _get(tr, ["translation"], None)
            if loc is None:
                continue
            samples.append({"frame": int(fr), "t": round(t, 5), "loc": [round(float(loc.x), 4), round(float(loc.y), 4), round(float(loc.z), 4)]})
        except Exception:
            continue
    if not samples:
        return {"samples": 0}
    p0 = samples[0]["loc"]; pn = samples[-1]["loc"]
    path = sum(math.hypot(samples[i + 1]["loc"][0] - samples[i]["loc"][0], samples[i + 1]["loc"][1] - samples[i]["loc"][1])
               for i in range(len(samples) - 1))
    return {"samples": len(samples), "first": p0, "last": pn,
            "net_xyz_cm": [round(pn[i] - p0[i], 4) for i in range(3)],
            "path_xy_cm": round(path, 4), "avg_speed_cm_s": round(path / length, 2) if length > 0 else 0.0,
            "z_min_cm": round(min(s["loc"][2] for s in samples), 4), "z_max_cm": round(max(s["loc"][2] for s in samples), 4)}


def _verify_clean_source(u: Any, bundle: Dict[str, Any], seq: Any, sf: int, ef: int, override_full: bool) -> Dict[str, Any]:
    al = _al(u)
    nframes = ef - sf
    fps_n, fps_d = bundle["timing"]["fps"]
    exp_len = nframes / (fps_n / float(fps_d))
    errs: List[str] = []
    out: Dict[str, Any] = {"expected_frames": nframes, "expected_length_sec": round(exp_len, 6)}
    try:
        length = float(seq.get_play_length())
        nf = int(al.get_num_frames(seq))
        out["length_sec"] = round(length, 6); out["frames"] = nf
        if abs(length - exp_len) > 0.01:
            errs.append(f"length mismatch {length} vs {exp_len}")
        if nf != nframes:
            errs.append(f"frame count mismatch {nf} vs {nframes}")
        # curves
        names = [str(x) for x in al.get_animation_curve_names(seq, u.RawCurveTrackTypes.RCT_FLOAT)]
        exp_curves = [c["name"] for c in bundle["curves"]]
        out["curves_actual"] = names; out["curves_expected"] = exp_curves
        if sorted(x.lower() for x in names) != sorted(x.lower() for x in exp_curves):
            errs.append("curve set mismatch")
        out["curve_key_counts"] = {}
        for c in bundle["curves"]:
            try:
                res = al.get_float_keys(seq, c["name"])
                times, vals = res[0], res[1] if isinstance(res, tuple) and len(res) == 2 else ([], [])
                out["curve_key_counts"][c["name"]] = [len(times), len(vals)]
                exp_n = len(c["output_keys"])
                if not override_full and len(times) != exp_n:
                    errs.append(f"curve {c['name']} key count {len(times)} vs {exp_n}")
            except Exception as e:  # noqa: BLE001
                errs.append(f"get_float_keys({c['name']}): {e!r}")
        # root net from written clean source
        exp_root = bundle["output_pose_checks"].get("frames") if bundle.get("output_pose_checks") else None
        if not override_full and bundle.get("output_pose_checks"):
            pc = bundle["output_pose_checks"]
            out["pose_checks"] = []
            for idx, ofi in enumerate(pc["frames"]):
                sp = _sample_pose(u, seq, int(ofi), ["pelvis", "foot_l", "foot_r", "ball_l", "ball_r", "head"])
                diffs = {}
                for bn, arr in pc["bones"].items():
                    if bn == "root" or bn not in sp["bones"]:
                        continue
                    exp = arr[idx]
                    got = sp["bones"][bn]
                    diffs[bn] = round(math.dist(exp, got), 3)
                mx = max(diffs.values()) if diffs else 0.0
                out["pose_checks"].append({"frame": int(ofi), "eval_type": sp["eval_type"], "max_pos_diff_cm": mx, "diffs": diffs})
                if mx > 0.5:
                    errs.append(f"clean source pose mismatch at frame {ofi}: {mx}cm")
        # track names check (root must exist in clean source since official clips have root track)
        try:
            track_names = [str(x) for x in al.get_animation_track_names(seq)]
            out["track_count"] = len(track_names)
            out["has_root_track"] = any(x.lower() == "root" for x in track_names)
        except Exception:
            out["track_count"] = None
    except Exception as e:  # noqa: BLE001
        errs.append(f"verify exception: {e!r}")
    out["errors"] = errs
    out["ok"] = not errs
    return out


def _create_clean_source(u: Any, bundle: Dict[str, Any], entry: Dict[str, Any], cfg: Dict[str, Any],
                         assets: Dict[str, Any], ledger: Dict[str, Any]) -> Tuple[Optional[Any], Dict[str, Any]]:
    al = _al(u)
    src_pkg = cfg["source_root"] + "/" + bundle["source"]["asset_name"]
    rec: Dict[str, Any] = {"clip_id": bundle["clip_id"], "source_package": bundle["source"]["package"],
                           "original_loaded_in_ue": False, "clean_source_package": src_pkg}
    if _asset_exists(u, src_pkg):
        raise RuntimeError(f"clean source target already exists: {src_pkg}")
    sf, ef, override_full = _clip_range(bundle, cfg)
    nkeys = ef - sf + 1; nframes = nkeys - 1
    fps_n, fps_d = bundle["timing"]["fps"]
    factory = u.AnimSequenceFactory()
    if not _set(factory, ["target_skeleton", "TargetSkeleton"], assets["skeleton"]):
        raise RuntimeError("could not set AnimSequenceFactory.target_skeleton")
    _set(factory, ["preview_skeletal_mesh", "PreviewSkeletalMesh"], assets["source_mesh"])
    asset_name = bundle["source"]["asset_name"]
    tools = u.AssetToolsHelpers.get_asset_tools()
    seq = tools.create_asset(asset_name, cfg["source_root"], u.AnimSequence, factory)
    if seq is None:
        raise RuntimeError(f"create_asset returned None for {src_pkg}")
    _record_created(ledger, "clean_source", src_pkg, bundle["clip_id"])
    _refresh_registry(u, [cfg["source_root"]])
    ctrl = _get(seq, ["controller", "Controller"], None)
    if ctrl is None:
        raise RuntimeError("created AnimSequence has no controller")
    ctrl.open_bracket(f"MSR rebuild {bundle['clip_id']}", False)
    try:
        ctrl.set_frame_rate(_make_frame_rate(u, fps_n, fps_d), False)
        ctrl.set_number_of_frames(_make_frame_number(u, nframes), False)
        for bone in bundle["bones"]:
            bn = bone["name"]
            pos = [u.Vector(float(p[0]), float(p[1]), float(p[2])) for p in bone["positions"][sf:ef + 1]]
            rot = [u.Quat(float(q[0]), float(q[1]), float(q[2]), float(q[3])) for q in bone["rotations"][sf:ef + 1]]
            scl = [u.Vector(float(s[0]), float(s[1]), float(s[2])) for s in bone["scales"][sf:ef + 1]]
            if not bool(ctrl.add_bone_curve(bn, False)):
                raise RuntimeError(f"add_bone_curve({bn}) returned False")
            if not bool(ctrl.set_bone_track_keys(bn, pos, rot, scl, False)):
                raise RuntimeError(f"set_bone_track_keys({bn}) returned False")
    finally:
        ctrl.close_bracket(False)
    for c in bundle["curves"]:
        keys = _curve_keys_for_apply(c, bundle, sf, ef, override_full)
        if not keys:
            continue
        cname = c["name"]
        try:
            al.add_curve(seq, cname, u.RawCurveTrackTypes.RCT_FLOAT, False)
        except TypeError:
            al.add_curve(seq, cname)
        al.add_float_curve_keys(seq, cname, [float(k["time"]) for k in keys], [float(k["value"]) for k in keys])
    rf = bundle["source"]["root_flags"]
    _set_root_flags(u, al, seq, bool(rf["enable_root_motion"]), bool(rf["force_root_lock"]), rf["root_motion_root_lock"])
    try:
        seq.modify()
    except Exception:
        pass
    if not _save_loaded(u, seq, src_pkg):
        raise RuntimeError(f"save clean source failed: {src_pkg}")
    _refresh_created_file(ledger, src_pkg)
    # Reload from disk for verification / retarget so stale in-memory anomalies are visible early.
    reloaded = _load_asset(u, src_pkg)
    verify = _verify_clean_source(u, bundle, reloaded if reloaded is not None else seq, sf, ef, override_full)
    rec.update({"saved": True, "verify": verify, "override_full_jumpland": override_full,
                "trim_start_frame": sf, "trim_end_frame": ef})
    ledger["clean_sources"][bundle["clip_id"]] = rec
    if not verify["ok"]:
        raise RuntimeError("clean source verify failed: " + json.dumps(verify["errors"], ensure_ascii=False))
    return (reloaded if reloaded is not None else seq), rec


# --------------------------------------------------------------------------- ledger helpers

def _record_created(ledger: Dict[str, Any], kind: str, pkg: str, clip_id: str, extra: Optional[Dict[str, Any]] = None) -> None:
    rec = {"package": pkg, "kind": kind, "owned": True, "clip_id": clip_id, "created_at": _now()}
    if extra:
        rec.update(extra)
    ledger["created_assets"].append(rec)


def _refresh_created_file(ledger: Dict[str, Any], pkg: str) -> None:
    for rec in reversed(ledger["created_assets"]):
        if rec.get("package") == pkg:
            rec.update(_record_asset_file(pkg))
            rec["updated_at"] = _now()
            break


def _save_ledger(ledger: Dict[str, Any], ledger_path: pathlib.Path) -> None:
    ledger["updated_at"] = _now()
    _write_json(ledger_path, ledger)


# --------------------------------------------------------------------------- retarget

def _asset_data_for(u: Any, pkg: str) -> Any:
    for fn in (lambda: u.EditorAssetLibrary.find_asset_data(_obj_path(pkg)), lambda: u.EditorAssetLibrary.find_asset_data(pkg)):
        try:
            ad = fn()
            if ad is not None:
                nm = _get(ad, ["asset_name", "assetName"], None)
                if nm is not None and str(nm):
                    return ad
        except Exception:
            continue
    raise RuntimeError(f"find_asset_data failed for {pkg}")


def _make_batch_inputs(u: Any, assets_data: List[Any], assets: Dict[str, Any], manifest: Dict[str, Any], cfg: Dict[str, Any]) -> Any:
    p = manifest["paths"]
    inputs = u.IKRetargetBatchOperationInputs()
    fields = {
        "assets_to_retarget": (["assets_to_retarget", "assetsToRetarget"], assets_data),
        "source_mesh": (["source_mesh", "sourceMesh"], assets["source_mesh"]),
        "target_mesh": (["target_mesh", "targetMesh"], assets["target_mesh"]),
        "ik_retarget_asset": (["ik_retarget_asset", "ikRetargetAsset"], assets["retargeter"]),
        "target_path": (["target_path", "targetPath"], cfg["output_root"]),
        "prefix": (["prefix"], "MSR_"),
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
    return inputs


def _run_batch_once(u: Any, assets_data: List[Any], assets: Dict[str, Any], manifest: Dict[str, Any], cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    inputs = _make_batch_inputs(u, assets_data, assets, manifest, cfg)
    raw = u.IKRetargetBatchOperation.run_batch_retarget_with_results(inputs)
    out = []
    for r in (raw or []):
        sad = _get(r, ["source_asset", "sourceAsset"], None)
        rad = _get(r, ["retargeted_asset", "retargetedAsset"], None)
        out.append({
            "source_name": str(_get(sad, ["asset_name", "assetName"], "") or ""),
            "source_package": str(_get(sad, ["package_name", "packageName", "package_path", "packagePath"], "") or ""),
            "retargeted_asset_path": str(_get(r, ["retargeted_asset_path", "retargetedAssetPath"], "") or ""),
            "retargeted_asset_name": str(_get(rad, ["asset_name", "assetName"], "") or ""),
            "status": str(_get(r, ["status"], "") or ""),
            "reason": str(_get(r, ["reason"], "") or ""),
        })
    return out


def _retargeted_ok(res: Dict[str, Any], out_pkg: str) -> bool:
    s = (res.get("status") or "").upper()
    if "RETARGETED" in s and "NOT" not in s:
        return True
    rp = (res.get("retargeted_asset_path") or "").split(".")[0]
    return bool(rp) and rp == out_pkg.split(".")[0]


# --------------------------------------------------------------------------- postprocess / verify output

def _verify_postprocessed_output(u: Any, bundle: Dict[str, Any], seq: Any, policy: str, out_pkg: str,
                                  expected_frames: int, pre_root: Dict[str, Any], sf: int, ef: int) -> Dict[str, Any]:
    al = _al(u)
    errs: List[str] = []
    fps_n, fps_d = bundle["timing"]["fps"]
    fps = fps_n / float(fps_d)
    nframes = expected_frames
    exp_len = nframes / fps
    v: Dict[str, Any] = {"policy": policy, "out_pkg": out_pkg}
    try:
        length = float(seq.get_play_length()); nf = int(al.get_num_frames(seq))
        v["length_sec"] = round(length, 6); v["frames"] = nf; v["expected_frames"] = nframes; v["expected_length_sec"] = round(exp_len, 6)
        if abs(length - exp_len) > 0.02:
            errs.append(f"length mismatch {length} vs {exp_len}")
        if nf != nframes:
            errs.append(f"frames mismatch {nf} vs {nframes}")
        v["root_motion_enabled"] = bool(al.is_root_motion_enabled(seq))
        v["root_motion_lock_forced"] = bool(al.is_root_motion_lock_forced(seq))
        v["root_motion_lock_type"] = str(al.get_root_motion_lock_type(seq))
        if policy == "remove_root_zero_lock":
            if v["root_motion_enabled"] or not v["root_motion_lock_forced"] or "ZERO" not in v["root_motion_lock_type"].upper():
                errs.append("rootless output flags not disabled/forced ZERO")
        else:
            if not v["root_motion_enabled"] or not v["root_motion_lock_forced"] or "REF_POSE" not in v["root_motion_lock_type"].upper():
                errs.append("preserve_root output flags not enabled/forced REF_POSE")
        try:
            nt = [str(x) for x in al.get_animation_notify_track_names(seq)]
            ne = [str(x) for x in al.get_animation_notify_events(seq)]
            v["notify_tracks_after"] = nt; v["notify_events_after"] = ne
            if len(nt) > 1 or ne:
                errs.append(f"notify traces remain: tracks={nt} events={ne}")
        except Exception as e:  # noqa: BLE001
            errs.append(f"notify inspect failed: {e!r}")
        # curves
        names = [str(x) for x in al.get_animation_curve_names(seq, u.RawCurveTrackTypes.RCT_FLOAT)]
        exp_curves = [c["name"] for c in bundle["curves"]]
        v["curves_actual"] = names; v["curves_expected"] = exp_curves
        if sorted(x.lower() for x in names) != sorted(x.lower() for x in exp_curves):
            errs.append("curve set mismatch after retarget/postprocess")
        v["curve_key_counts"] = {}
        for cn in names:
            try:
                res = al.get_float_keys(seq, cn)
                v["curve_key_counts"][cn] = [len(res[0]), len(res[1])] if isinstance(res, tuple) and len(res) == 2 else None
            except Exception:
                pass
        # track names
        try:
            track_names = [str(x) for x in al.get_animation_track_names(seq)]
            v["track_count"] = len(track_names)
            has_root_track = any(x.lower() == "root" for x in track_names)
            v["has_root_bone_track"] = has_root_track
            if policy == "remove_root_zero_lock" and has_root_track:
                errs.append("root bone track still present in rootless output")
        except Exception:
            v["track_count"] = None
        # pose samples
        sample_frames = sorted(set([0, nframes // 2, nframes]))
        v["pose_samples"] = []
        root_max_abs = 0.0
        for fr in sample_frames:
            sp = _sample_pose(u, seq, fr, ["root", "pelvis", "foot_l", "foot_r", "ball_l", "ball_r"])
            rp = sp["bones"].get("root") or [0.0, 0.0, 0.0]
            root_max_abs = max(root_max_abs, max(abs(x) for x in rp))
            v["pose_samples"].append(sp)
        v["root_pose_max_abs_cm"] = round(root_max_abs, 5)
        if policy == "remove_root_zero_lock" and root_max_abs > 0.05:
            errs.append(f"root pose not zero: max {root_max_abs}cm")
        # preserve-root expected motion check
        if policy == "preserve_root":
            exp_root = bundle["expected_output_metrics"]["root"]
            exp_net = exp_root["net_xyz_cm"]
            got_net = pre_root.get("net_xyz_cm", [0, 0, 0])
            exp_xy = math.hypot(exp_net[0], exp_net[1]); got_xy = math.hypot(got_net[0], got_net[1])
            v["pre_root_motion"] = pre_root
            if exp_xy > 1.0:
                ratio = got_xy / exp_xy
                v["root_net_ratio_vs_source"] = round(ratio, 4)
                if ratio < 0.90 or ratio > 1.20:
                    errs.append(f"root net XY {got_xy}cm far from source expectation {exp_xy}cm (ratio {ratio:.3f}); UE retarget scaling tolerance 10-20%")
                dot = (got_net[0] * exp_net[0] + got_net[1] * exp_net[1]) / max(1e-6, got_xy * exp_xy)
                v["root_direction_dot_vs_source"] = round(dot, 4)
                if dot < 0.95:
                    errs.append(f"root direction dot {dot:.3f} < 0.95 (direction changed)")
            exp_yaw = exp_root.get("yaw_change_deg", 0.0)
            v["expected_root_yaw_change_deg"] = exp_yaw
            if abs(exp_yaw) > 5.0:
                # compare actual pre-root rotation change via sampling first/last root transform rotation
                try:
                    tr0 = al.extract_root_track_transform(seq, 0.0)
                    tr1 = al.extract_root_track_transform(seq, length)
                    r0 = _get(tr0, ["rotation"], None); r1 = _get(tr1, ["rotation"], None)
                    def _yaw(q):
                        x, y, z, w = float(q.x), float(q.y), float(q.z), float(q.w)
                        return math.degrees(math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z)))
                    dy = ((_yaw(r1) - _yaw(r0) + 180.0) % 360.0) - 180.0
                    v["root_yaw_change_actual_deg"] = round(dy, 2)
                    if abs(abs(dy) - abs(exp_yaw)) > 15.0 or (dy * exp_yaw < 0):
                        errs.append(f"root yaw change {dy:.1f} vs source expectation {exp_yaw:.1f}")
                except Exception as e:  # noqa: BLE001
                    errs.append(f"root yaw sample failed: {e!r}")
    except Exception as e:  # noqa: BLE001
        errs.append(f"verify exception: {e!r}")
    v["errors"] = errs
    v["ok"] = not errs
    return v


def _postprocess_output(u: Any, bundle: Dict[str, Any], entry: Dict[str, Any], cfg: Dict[str, Any],
                        seq: Any, out_pkg: str, sf: int, ef: int, report_dir: pathlib.Path) -> Dict[str, Any]:
    al = _al(u)
    policy = entry["_policy"]
    nframes = ef - sf
    fps_n, fps_d = bundle["timing"]["fps"]
    fps = fps_n / float(fps_d)
    length = float(seq.get_play_length())
    info: Dict[str, Any] = {"clip_id": bundle["clip_id"], "out_pkg": out_pkg, "policy": policy}
    # Capture root before any modification
    info["pre_root_motion"] = _root_track_motion(u, al, seq, nframes, length)
    try:
        al.remove_all_animation_notify_tracks(seq)
    except Exception as e:  # noqa: BLE001
        info["notify_clean_error"] = repr(e)
    if policy == "remove_root_zero_lock":
        try:
            al.remove_bone_animation(seq, "root", False, True)
        except Exception as e:  # noqa: BLE001
            info["root_remove_error"] = repr(e)
            raise
        _set_root_flags(u, al, seq, False, True, "ERootMotionRootLock::Zero")
    else:
        _set_root_flags(u, al, seq, True, True, "ERootMotionRootLock::RefPose")
    try:
        seq.modify()
    except Exception:
        pass
    saved = _save_loaded(u, seq, out_pkg)
    info["saved"] = bool(saved)
    if not saved:
        raise RuntimeError(f"save postprocessed output failed: {out_pkg}")
    reloaded = _load_asset(u, out_pkg)
    verify = _verify_postprocessed_output(u, bundle, reloaded if reloaded is not None else seq, policy, out_pkg, nframes,
                                          info["pre_root_motion"], sf, ef)
    info["verify"] = verify
    _write_json(report_dir / f"{bundle['clip_id']}.verify.json", info)
    if not verify["ok"]:
        raise RuntimeError("output verify failed: " + json.dumps(verify["errors"], ensure_ascii=False))
    return info


# --------------------------------------------------------------------------- modes

def run_preflight(u: Any) -> Dict[str, Any]:
    manifest, index = _load_plan()
    cfg = _cfg(manifest)
    entries, errs = _selected(manifest, index, cfg)
    bundles: Dict[str, Dict[str, Any]] = {}
    for e in entries:
        b = _load_bundle(e, errs)
        if b is not None:
            bundles[e["clip_id"]] = b
    rep = _preflight(u, manifest, index, entries, cfg, bundles)
    rep["errors"] = errs + rep["errors"]
    rep["ok"] = not rep["errors"]
    tag = _run_tag(cfg)
    out = REPORT_DIR / f"resident_preflight_{tag}.json"
    rep["report_path"] = str(out)
    _write_json(out, rep)
    print("MSR_PREFLIGHT ok=%s clips=%d errors=%d report=%s" % (rep["ok"], len(entries), len(rep["errors"]), out))
    if rep["errors"]:
        print("MSR_PREFLIGHT_ERRORS", json.dumps(rep["errors"][:8], ensure_ascii=False))
    return rep


def run_apply(u: Any) -> Dict[str, Any]:
    manifest, index = _load_plan()
    cfg = _cfg(manifest)
    tag = _run_tag(cfg)
    report_dir = REPORT_DIR / f"resident_{tag}"
    report_dir.mkdir(parents=True, exist_ok=True)
    ledger_path = RUNS_DIR / f"resident_{tag}_ledger.json"
    entries, errs = _selected(manifest, index, cfg)
    bundles: Dict[str, Dict[str, Any]] = {}
    for e in entries:
        b = _load_bundle(e, errs)
        if b is not None:
            bundles[e["clip_id"]] = b
    pre = _preflight(u, manifest, index, entries, cfg, bundles)
    pre["errors"] = errs + pre["errors"]
    pre["ok"] = not pre["errors"]
    _write_json(report_dir / "preflight.json", pre)
    ledger: Dict[str, Any] = {"schema": 1, "kind": "msr_resident_apply_ledger", "run_id": tag, "created_at": _now(),
                              "updated_at": _now(), "mode": "apply", "manifest_sha256": mu_sha_manifest(),
                              "guarded_roots": [cfg["source_root"], cfg["output_root"]],
                              "created_assets": [], "clean_sources": {}, "outputs": {}, "batches": [],
                              "cleanup": {}, "errors": [], "ok": False}
    _save_ledger(ledger, ledger_path)
    summary: Dict[str, Any] = {"schema": 1, "kind": "msr_resident_apply_summary", "run_id": tag, "started": _now(),
                               "preflight_ok": pre["ok"], "outputs": {}, "failed": [], "ok": False,
                               "ledger": str(ledger_path), "report_dir": str(report_dir), "config": cfg}
    if not pre["ok"]:
        summary["errors"] = pre["errors"]
        _write_json(report_dir / "summary.json", summary)
        print("MSR_APPLY_ABORT preflight failed:", json.dumps(pre["errors"][:8], ensure_ascii=False))
        return summary
    assets, aerrs = _load_pipeline_assets(u, manifest)
    if aerrs:
        summary["errors"] = aerrs
        _write_json(report_dir / "summary.json", summary)
        return summary
    try:
        # 1) build clean source AnimSequences
        clean_seqs: Dict[str, Any] = {}
        for e in entries:
            cid = e["clip_id"]; b = bundles[cid]
            try:
                seq, rec = _create_clean_source(u, b, e, cfg, assets, ledger)
                _save_ledger(ledger, ledger_path)
                if seq is None:
                    raise RuntimeError("clean source None")
                clean_seqs[cid] = seq
                summary["outputs"].setdefault(cid, {})["clean_source"] = rec
                print(f"MSR_SOURCE_OK {cid} pkg={rec['clean_source_package']} frames={rec['verify'].get('frames')}")
            except Exception as ex:  # noqa: BLE001
                ledger["errors"].append(f"{cid}: source: {ex!r}")
                summary["outputs"].setdefault(cid, {})["status"] = "failed_clean_source"
                summary["outputs"][cid]["error"] = repr(ex)
                summary["failed"].append({"clip_id": cid, "stage": "clean_source", "error": repr(ex)})
                _save_ledger(ledger, ledger_path)
                traceback.print_exc()
        # 2) retarget in small batches
        todo = [e for e in entries if e["clip_id"] in clean_seqs]
        bs = cfg["batch_size"]
        for bi in range(0, len(todo), bs):
            chunk = todo[bi:bi + bs]
            bdata = []
            for e in chunk:
                cid = e["clip_id"]
                src_pkg = cfg["source_root"] + "/" + bundles[cid]["source"]["asset_name"]
                try:
                    bdata.append((cid, _asset_data_for(u, src_pkg)))
                except Exception as ex:  # noqa: BLE001
                    ledger["errors"].append(f"{cid}: asset_data: {ex!r}")
                    summary["failed"].append({"clip_id": cid, "stage": "asset_data", "error": repr(ex)})
            if not bdata:
                continue
            batch_rec: Dict[str, Any] = {"chunk": [c for c, _ in bdata], "results": [], "error": None}
            results: List[Dict[str, Any]] = []
            try:
                results = _run_batch_once(u, [ad for _, ad in bdata], assets, manifest, cfg)
            except Exception as ex:  # noqa: BLE001
                batch_rec["error"] = repr(ex)
                ledger["errors"].append(f"batch {bi // bs}: {ex!r}")
                # singleton fallback with official API
                for cid, ad in bdata:
                    try:
                        results.extend(_run_batch_once(u, [ad], assets, manifest, cfg))
                    except Exception as ex2:  # noqa: BLE001
                        ledger["errors"].append(f"{cid}: singleton batch: {ex2!r}")
            batch_rec["results"] = results
            ledger["batches"].append(batch_rec)
            _save_ledger(ledger, ledger_path)
        _refresh_registry(u, [cfg["output_root"]])
        # 3) postprocess + verify outputs, cleanup temp source after each verified output
        for e in todo:
            cid = e["clip_id"]; b = bundles[cid]
            sf, ef, override_full = _clip_range(b, cfg)
            out_pkg = cfg["output_root"] + "/" + b["output"]["asset_name"]
            src_pkg = cfg["source_root"] + "/" + b["source"]["asset_name"]
            out_rec = summary["outputs"].setdefault(cid, {})
            if not _asset_exists(u, out_pkg):
                out_rec["status"] = "failed_no_output_asset"; out_rec["output_package"] = out_pkg
                summary["failed"].append({"clip_id": cid, "stage": "retarget", "error": f"output asset not found: {out_pkg}"})
                continue
            _record_created(ledger, "output", out_pkg, cid)
            _save_ledger(ledger, ledger_path)
            try:
                seq = _load_asset(u, out_pkg)
                if seq is None or _class_name(seq) != "AnimSequence":
                    raise RuntimeError(f"output not loadable as AnimSequence: {out_pkg}")
                info = _postprocess_output(u, b, e, cfg, seq, out_pkg, sf, ef, report_dir)
                _refresh_created_file(ledger, out_pkg)
                out_rec.update({"status": "verified", "output_package": out_pkg, "verify": info["verify"],
                                "pre_root_motion": info["pre_root_motion"], "policy": e["_policy"], "file": _record_asset_file(out_pkg)})
                ledger["outputs"][cid] = out_rec
                _save_ledger(ledger, ledger_path)
                print(f"MSR_OUTPUT_OK {cid} pkg={out_pkg} policy={e['_policy']} frames={info['verify'].get('frames')}")
                # cleanup temp clean source after output verified
                if not cfg["keep_sources"]:
                    try:
                        before = _asset_exists(u, src_pkg)
                        deleted = bool(u.EditorAssetLibrary.delete_asset(src_pkg)) if before else True
                        after = _asset_exists(u, src_pkg)
                        c_rec = {"package": src_pkg, "before": before, "deleted": deleted, "after": after, "kept": False}
                        if before and after:
                            # cleanup failed; ledger keeps record, overall failed
                            ledger["errors"].append(f"{cid}: temp source still exists after delete_asset")
                            out_rec["temp_source_cleanup_failed"] = c_rec
                            summary["failed"].append({"clip_id": cid, "stage": "cleanup", "error": f"temp source still exists: {src_pkg}"})
                        else:
                            for ar in reversed(ledger["created_assets"]):
                                if ar.get("package") == src_pkg:
                                    ar["deleted_via_editor_delete_asset"] = bool(before and deleted)
                                    ar["final_file_exists"] = after
                                    ar["updated_at"] = _now()
                                    break
                        ledger["cleanup"][src_pkg] = c_rec
                    except Exception as ex:  # noqa: BLE001
                        ledger["errors"].append(f"{cid}: temp source cleanup: {ex!r}")
                        summary["failed"].append({"clip_id": cid, "stage": "cleanup", "error": repr(ex)})
                _save_ledger(ledger, ledger_path)
            except Exception as ex:  # noqa: BLE001
                ledger["errors"].append(f"{cid}: postprocess/verify: {ex!r}")
                out_rec["status"] = "failed_postprocess_or_verify"; out_rec["error"] = repr(ex)
                summary["failed"].append({"clip_id": cid, "stage": "postprocess/verify", "error": repr(ex)})
                _save_ledger(ledger, ledger_path)
                traceback.print_exc()
        # optional empty temp _Src directory cleanup (only if empty)
        try:
            src_dir = REPO / _pkg_file_rel(cfg["source_root"] + "/x")
            src_dir = src_dir.parent
            if src_dir.exists() and not any(src_dir.iterdir()):
                src_dir.rmdir()
        except Exception:
            pass
    except Exception as ex:  # noqa: BLE001
        ledger["errors"].append(f"fatal: {ex!r}")
        traceback.print_exc()
    ok_outputs = sum(1 for cid, r in summary["outputs"].items() if r.get("status") == "verified")
    summary["counts"] = {"requested": len(entries), "verified_outputs": ok_outputs, "failed": len(summary["failed"])}
    summary["ok"] = (ok_outputs == len(entries) and not summary["failed"] and not ledger["errors"])
    summary["finished"] = _now()
    ledger["ok"] = summary["ok"]
    _save_ledger(ledger, ledger_path)
    _write_json(report_dir / "summary.json", summary)
    print("MSR_APPLY_DONE ok=%s verified=%d/%d failed=%d report=%s" % (summary["ok"], ok_outputs, len(entries), len(summary["failed"]), report_dir))
    return summary


def run_promote(u: Any) -> Dict[str, Any]:
    manifest, index = _load_plan()
    cfg = _cfg(manifest)
    tag = _run_tag(cfg)
    report_dir = REPORT_DIR / f"resident_promote_{tag}"
    report_dir.mkdir(parents=True, exist_ok=True)
    ledger_path = RUNS_DIR / f"resident_promote_{tag}_ledger.json"
    errs: List[str] = []; warnings: List[str] = []
    api_checks, api_errs = _api_preflight(u); errs.extend(api_errs)
    assets, aerrs = _load_pipeline_assets(u, manifest); errs.extend(aerrs)
    src_root = manifest["paths"]["output_package_root"].rstrip("/")
    pmap = manifest.get("promotion_map", {})
    plan = []
    for src_pkg, dst_pkg in pmap.items():
        src_exists = _asset_exists(u, src_pkg); dst_exists = _asset_exists(u, dst_pkg)
        plan.append({"src": src_pkg, "dst": dst_pkg, "src_exists": src_exists, "dst_exists": dst_exists})
        if not src_exists:
            errs.append(f"promotion source missing: {src_pkg}")
        if dst_exists:
            errs.append(f"promotion destination already exists (refusing overwrite): {dst_pkg}")
    report: Dict[str, Any] = {"schema": 1, "kind": "msr_resident_promote", "generated_at": _now(), "tag": tag,
                              "plan": plan, "errors": errs, "promoted": {}, "ok": False, "ledger": str(ledger_path)}
    if errs:
        _write_json(report_dir / "summary.json", report)
        print("MSR_PROMOTE_ABORT", json.dumps(errs[:8], ensure_ascii=False))
        return report
    ledger: Dict[str, Any] = {"schema": 1, "kind": "msr_resident_promote_ledger", "run_id": tag, "created_at": _now(),
                              "created_assets": [], "promoted": {}, "ok": False}
    for item in plan:
        src_pkg, dst_pkg = item["src"], item["dst"]
        try:
            dup = None
            try:
                dup = u.EditorAssetLibrary.duplicate_asset(src_pkg, dst_pkg)
            except Exception:
                dup = None
            if dup is None:
                try:
                    dup = u.EditorAssetLibrary.duplicate_asset(_obj_path(src_pkg), _obj_path(dst_pkg))
                except Exception:
                    dup = None
            if dup is None:
                raise RuntimeError("duplicate_asset returned None")
            _record_created(ledger, "promoted_output", dst_pkg, dst_pkg.rsplit("/", 1)[-1])
            if not _save_loaded(u, dup, dst_pkg):
                raise RuntimeError("save duplicated asset failed")
            _refresh_created_file(ledger, dst_pkg)
            _refresh_registry(u, [dst_pkg.rsplit("/", 1)[0]])
            seq = _load_asset(u, dst_pkg)
            al = _al(u)
            checks = {
                "class": _class_name(seq), "length_sec": round(float(seq.get_play_length()), 6),
                "frames": int(al.get_num_frames(seq)),
                "root_motion_enabled": bool(al.is_root_motion_enabled(seq)),
                "root_motion_lock_forced": bool(al.is_root_motion_lock_forced(seq)),
                "root_motion_lock_type": str(al.get_root_motion_lock_type(seq)),
                "notify_events": [str(x) for x in al.get_animation_notify_events(seq)],
                "curves": [str(x) for x in al.get_animation_curve_names(seq, u.RawCurveTrackTypes.RCT_FLOAT)],
            }
            bad = []
            if checks["class"] != "AnimSequence": bad.append("class")
            if checks["root_motion_enabled"] or not checks["root_motion_lock_forced"] or "ZERO" not in checks["root_motion_lock_type"].upper():
                bad.append("root_flags")
            if checks["notify_events"]: bad.append("notify_events")
            report["promoted"][dst_pkg] = {"src": src_pkg, "checks": checks, "errors": bad, **_record_asset_file(dst_pkg)}
            ledger["promoted"][dst_pkg] = report["promoted"][dst_pkg]
            if bad:
                errs.append(f"promoted verification failed {dst_pkg}: {bad}")
            else:
                print(f"MSR_PROMOTED {dst_pkg}")
        except Exception as ex:  # noqa: BLE001
            errs.append(f"{dst_pkg}: {ex!r}")
            traceback.print_exc()
        _save_ledger(ledger, ledger_path)
    report["errors"] = errs
    report["ok"] = not errs and all(k in report["promoted"] for k in pmap.values())
    ledger["ok"] = report["ok"]
    _save_ledger(ledger, ledger_path)
    _write_json(report_dir / "summary.json", report)
    print("MSR_PROMOTE_DONE ok=%s promoted=%d errors=%d" % (report["ok"], len(report["promoted"]), len(errs)))
    return report


def run_cleanup(u: Any) -> Dict[str, Any]:
    manifest, index = _load_plan()
    cfg = _cfg(manifest)
    tag = _run_tag(cfg)
    report_dir = REPORT_DIR / f"resident_cleanup_{tag}"
    report_dir.mkdir(parents=True, exist_ok=True)
    ledger_path = pathlib.Path(cfg["ledger"]) if cfg["ledger"] else None
    if ledger_path is None:
        cands = sorted(RUNS_DIR.glob("resident_*_ledger.json"), key=lambda p: p.stat().st_mtime)
        if not cands:
            out = {"schema": 1, "kind": "msr_resident_cleanup", "ok": False, "errors": ["no ledger found"], "generated_at": _now()}
            _write_json(report_dir / "summary.json", out); print("MSR_CLEANUP no ledger"); return out
        ledger_path = cands[-1]
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    errs: List[str] = []
    results: Dict[str, Any] = {}
    for rec in ledger.get("created_assets", []):
        pkg = rec.get("package", "")
        if not rec.get("owned") or rec.get("kind") not in ("clean_source", "output", "promoted_output"):
            continue
        if not (pkg + "/").startswith(ALLOWED_GUARD_ROOT) and pkg not in set(manifest.get("promotion_map", {}).values()):
            errs.append(f"refusing out-of-guard package: {pkg}")
            continue
        try:
            before = _asset_exists(u, pkg)
            deleted = None
            if before:
                deleted = bool(u.EditorAssetLibrary.delete_asset(pkg))
            after = _asset_exists(u, pkg)
            results[pkg] = {"kind": rec.get("kind"), "before": before, "deleted": deleted, "after": after}
            if after:
                errs.append(f"still exists: {pkg}")
        except Exception as ex:  # noqa: BLE001
            errs.append(f"{pkg}: {ex!r}")
    out = {"schema": 1, "kind": "msr_resident_cleanup", "generated_at": _now(), "ledger": str(ledger_path),
           "results": results, "errors": errs, "ok": not errs}
    _write_json(report_dir / "summary.json", out)
    print("MSR_CLEANUP_DONE ok=%s assets=%d errors=%d" % (out["ok"], len(results), len(errs)))
    return out


# --------------------------------------------------------------------------- entry point

def run(mode: Optional[str] = None) -> Dict[str, Any]:
    try:
        import unreal as u  # type: ignore
    except Exception:
        u = None
    if u is None:
        raise RuntimeError("unreal module unavailable; ue_rebuild_retarget.py must run inside the resident UE editor")
    manifest, _ = _load_plan()
    cfg = _cfg(manifest)
    m = (mode or cfg["mode"] or "preflight").strip().lower()
    cfg["mode"] = m
    if m == "preflight":
        return run_preflight(u)
    if m == "apply":
        return run_apply(u)
    if m == "promote":
        return run_promote(u)
    if m == "cleanup":
        return run_cleanup(u)
    raise RuntimeError(f"unknown MSR_MODE={m!r}; expected preflight|apply|promote|cleanup")


if __name__ == "__main__":
    RUN_RESULT = run()
    if isinstance(RUN_RESULT, dict):
        print("MSR_RESULT ok=", RUN_RESULT.get("ok"))
