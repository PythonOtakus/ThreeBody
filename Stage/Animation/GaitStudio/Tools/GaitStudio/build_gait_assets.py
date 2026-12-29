#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Resident-editor UE 5.9 Python builder for Stage/Animation/GaitStudio assets.

RUN ONLY inside the already-open ThreeBody resident editor (official MCP Python or the editor
Python console). It never starts/stops UE or PIE, never compiles C++, never touches Source/Config
or .uproject, never calls MCP and never writes outside:
  * new assets under /Game/Guard/GaitStudio/          (only in apply mode)
  * reports / tuning under Saved/GaitStudio/          (only in apply/probe report mode)
  * a transient-created-asset ledger under Saved/GaitStudio/Runs/<run_id>/ledger.json

Mode via env GAITSTUDIO_MODE = probe (default) | apply | rollback.
  probe    : read-only against project assets; validates MotionTransfer outputs, BlendSpace
             samples plan, ABP factory/override APIs, and prints/writes a JSON report.
  apply    : optionally GAITSTUDIO_OVERWRITE=1; creates:
               /Game/Guard/GaitStudio/BS_GuardGaitStand  (duplicate of BS_Idle_Walk_Run + official
                  BlendSpaceScriptingLibrary/Controller setup with real MT_* samples)
               /Game/Guard/GaitStudio/ABP_GuardGaitSource (derived AnimBlueprint of ABP_Unarmed with
                  official AddNodeAssetOverride for BS_Idle_Walk_Run, MM_Idle, MM_Fall_Loop)
             and writes Saved/GaitStudio/runtime_tuning.json for the C++ runtime.
  rollback : GAITSTUDIO_RUN_ID=<run_id>; deletes only ledger-created assets under
             /Game/Guard/GaitStudio/ (pre-existing assets are never deleted).

Pipeline facts used (verified against local UE 5.9 headers):
  * UBlendSpaceScriptingLibrary::GetController / Setup, UBlendSpaceController::AddSample etc.
  * UAnimBlueprintFactory.ParentClass = ABP_Unarmed_C + TargetSkeleton = SK_Mannequin.
  * UAnimationBlueprintLibrary::AddNodeAssetOverride(ChildAnimBP, TargetAsset, OverrideAsset).
  * UBlueprintEditorLibrary::CompileBlueprint.
  * Derived AnimBlueprint compile copies parent AnimGraph node data and patches CDO overrides
    (FAnimBlueprintCompilerContext::CopyTermDefaultsToDefaultObject).
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import pathlib
import sys
import time
import traceback
from typing import Any, Dict, List, Optional, Tuple

try:  # present only inside Unreal Editor Python
    import unreal  # type: ignore
except Exception:  # pragma: no cover
    unreal = None  # type: ignore

TOOLS_DIR = pathlib.Path(__file__).resolve().parent
STAGE = pathlib.Path(__file__).resolve().parents[2]
REPO = STAGE.parents[2]
ASSET_MAP_PATH = STAGE / "Selection" / "gait_asset_map.json"
PROJECT_CONTENT = REPO / "Content"
SAVED_ROOT = REPO / "Saved" / "GaitStudio"
REPORTS_ROOT = SAVED_ROOT / "Reports"
RUNS_ROOT = SAVED_ROOT / "Runs"
MOTION_REPORTS_ROOT = REPO / "Saved" / "MotionTransfer" / "Reports"
TUNING_PATH = SAVED_ROOT / "runtime_tuning.json"

sys.path.insert(0, str(TOOLS_DIR))
import gait_plan  # noqa: E402

GAIT_DIR = "/Game/Guard/GaitStudio"
BS_TEMPLATE = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/BS_Idle_Walk_Run"
ABP_TEMPLATE = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed"
ABP_TEMPLATE_CLASS = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed.ABP_Unarmed_C"
OLD_IDLE = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle"
OLD_FALL = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/Jump/MM_Fall_Loop"
SK_MANNEQUIN = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin"
SKM_QUINN = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SKM_Quinn_Simple"
NEW_BS = GAIT_DIR + "/BS_GuardGaitStand"
NEW_ABP = GAIT_DIR + "/ABP_GuardGaitSource"
NEW_ABP_CLASS = NEW_ABP + ".ABP_GuardGaitSource_C"


def _now_stamp() -> str:
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def _utc_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _log(msg: str) -> None:
    line = "GaitStudio: " + msg
    try:
        if unreal is not None:
            unreal.log(line)
    except Exception:
        pass
    print(line)


def _warn(msg: str) -> None:
    line = "GaitStudio: " + msg
    try:
        if unreal is not None:
            unreal.log_warning(line)
    except Exception:
        pass
    print(line)


def _err(msg: str) -> None:
    line = "GaitStudio: " + msg
    try:
        if unreal is not None:
            unreal.log_error(line)
    except Exception:
        pass
    print(line)


def _write_json(path: pathlib.Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(path)


def _obj_path(pkg: str) -> str:
    pkg = pkg.strip()
    leaf = pkg.rsplit("/", 1)[-1]
    if "." in leaf:
        return pkg
    return pkg + "." + leaf


def _asset_exists(pkg: str) -> bool:
    if unreal is None or not pkg:
        return False
    for cand in (_obj_path(pkg), pkg):
        try:
            if bool(unreal.EditorAssetLibrary.does_asset_exist(cand)):
                return True
        except Exception:
            pass
    return False


def _load_asset(pkg: str) -> Any:
    if unreal is None:
        raise RuntimeError("unreal module unavailable (run inside UE Editor Python)")
    last: Optional[Exception] = None
    for fn in (lambda: unreal.load_asset(_obj_path(pkg)), lambda: unreal.EditorAssetLibrary.load_asset(pkg),
               lambda: unreal.EditorAssetLibrary.load_asset(_obj_path(pkg))):
        try:
            a = fn()
            if a is not None:
                return a
        except Exception as e:  # noqa: BLE001
            last = e
    if last:
        raise last
    return None


def _load_class(class_path: str) -> Any:
    if unreal is None:
        return None
    base_asset_path = class_path.split(".", 1)[0]
    candidates = [
        lambda: unreal.load_class(None, class_path),
        lambda: unreal.load_object(None, class_path),
        lambda: unreal.EditorAssetLibrary.load_blueprint_class(class_path.rsplit(".", 1)[0]),
        lambda: unreal.EditorAssetLibrary.load_blueprint_class(base_asset_path),
    ]
    for fn in candidates:
        try:
            c = fn()
            if c is not None:
                return c
        except Exception:
            pass
    return None


def _save_loaded(asset: Any) -> bool:
    for fn in (lambda: unreal.EditorAssetLibrary.save_loaded_asset(asset, False),
               lambda: unreal.EditorAssetLibrary.save_loaded_asset(asset),
               lambda: unreal.EditorAssetLibrary.save_asset(asset.get_path_name().split(".")[0], False)):
        try:
            if bool(fn()):
                return True
        except Exception:
            pass
    return False


def _get(obj: Any, names: List[str], default: Any = None) -> Any:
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


def _set(obj: Any, names: List[str], value: Any) -> bool:
    for n in names:
        try:
            obj.set_editor_property(n, value)
            return True
        except Exception:
            pass
    for n in names:
        try:
            setattr(obj, n, value)
            return True
        except Exception:
            pass
    return False


def _class_name(obj: Any) -> str:
    try:
        return str(obj.get_class().get_name())
    except Exception:
        try:
            return str(obj.get_editor_property("class").get_name())
        except Exception:
            return ""


def _api(name: str) -> Any:
    return getattr(unreal, name, None) if unreal is not None else None


def _anim_lib() -> Any:
    return _api("AnimationBlueprintLibrary") or _api("AnimationLibrary")


def _bs_lib() -> Any:
    return _api("BlendSpaceScriptingLibrary")


def _bp_lib() -> Any:
    return _api("BlueprintEditorLibrary")


def _refresh_asset_registry(paths: List[str]) -> bool:
    if unreal is None:
        return False
    try:
        ar = unreal.AssetRegistryHelpers.get_asset_registry()
        if ar is None:
            return False
        for args in ((paths, False, True), (paths, False), (paths,)):
            try:
                ar.scan_paths_synchronous(*args)
                return True
            except TypeError:
                continue
            except Exception:
                continue
        return False
    except Exception:
        return False


def _make_dir(pkg_dir: str) -> bool:
    try:
        return bool(unreal.EditorAssetLibrary.make_directory(pkg_dir))
    except Exception:
        return False


def _delete_asset(pkg: str) -> Dict[str, Any]:
    if not _asset_exists(pkg):
        return {"package": pkg, "deleted": False, "reason": "absent"}
    last = ""
    for path in (pkg, _obj_path(pkg)):
        try:
            if bool(unreal.EditorAssetLibrary.delete_asset(path)):
                return {"package": pkg, "deleted": True, "reason": ""}
            last = "delete_asset returned false"
        except Exception as e:  # noqa: BLE001
            last = repr(e)
    return {"package": pkg, "deleted": False, "reason": last}


def _call(obj: Any, name: str, *args: Any) -> Any:
    fn = getattr(obj, name, None)
    if fn is None:
        return None
    return fn(*args)


# --------------------------------------------------------------------------- motion reports
def collect_motion_reports() -> Tuple[Dict[str, Dict[str, Any]], List[str]]:
    summaries: List[Dict[str, Any]] = []
    dirs: List[pathlib.Path] = []
    if MOTION_REPORTS_ROOT.exists():
        cand_dirs = [p for p in MOTION_REPORTS_ROOT.iterdir() if p.is_dir() and (p / "motion_summary.json").exists()]
        cand_dirs.sort(key=lambda p: (p / "motion_summary.json").stat().st_mtime)
        for d in cand_dirs:
            try:
                summaries.append(json.loads((d / "motion_summary.json").read_text(encoding="utf-8")))
                dirs.append(d)
            except Exception as e:  # noqa: BLE001
                _warn(f"ignore unreadable motion_summary in {d}: {e!r}")
    reports = gait_plan.merge_motion_summaries(summaries)
    # Attach per-clip sample files (newest report dir that holds <clip_id>.json).
    for cid, rec in reports.items():
        p = rec.get("motion_report")
        cand = pathlib.Path(p) if p else None
        if not (cand and cand.exists()):
            for d in reversed(dirs):
                q = d / f"{cid}.json"
                if q.exists():
                    cand = q
                    break
        rec["motion_samples_path"] = str(cand) if cand and cand.exists() else None
    return reports, [str(d) for d in dirs]


def load_overlay_samples(reports: Dict[str, Dict[str, Any]], clip_id: Optional[str]) -> List[Dict[str, Any]]:
    if not clip_id:
        return []
    rec = reports.get(clip_id) or {}
    p = rec.get("motion_samples_path")
    if not p:
        return []
    try:
        doc = json.loads(pathlib.Path(p).read_text(encoding="utf-8"))
        samples = doc.get("samples")
        return samples if isinstance(samples, list) else []
    except Exception as e:  # noqa: BLE001
        _warn(f"could not read motion samples for {clip_id}: {e!r}")
        return []


# --------------------------------------------------------------------------- sequence validation
def validate_sequence(seq: Any, clip_id: str, package: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {"clip_id": clip_id, "package": package, "valid": False, "reasons": []}
    if seq is None:
        out["reasons"].append("load_failed")
        return out
    cls = _class_name(seq)
    out["class"] = cls
    if cls != "AnimSequence":
        out["reasons"].append(f"not_anim_sequence:{cls}")
        return out
    sk = _get(seq, ["skeleton"])
    sk_path = sk.get_path_name() if sk is not None else ""
    out["skeleton"] = sk_path
    if "SK_Mannequin" not in sk_path:
        out["reasons"].append("skeleton_not_SK_Mannequin")
    try:
        length = float(seq.get_play_length())
    except Exception:
        length = 0.0
    out["length_sec"] = round(length, 4)
    if length < 0.1:
        out["reasons"].append("play_length_too_short")
    lib = _anim_lib()
    en = None
    forced = None
    lock = None
    if lib is not None:
        try:
            en = lib.is_root_motion_enabled(seq)
        except Exception:
            pass
        try:
            forced = lib.is_root_motion_lock_forced(seq)
        except Exception:
            pass
        try:
            lock = lib.get_root_motion_lock_type(seq)
        except Exception:
            pass
    flags_known = (en is not None and forced is not None and lock is not None)
    out["root_motion_enabled"] = en
    out["root_motion_lock_forced"] = forced
    out["root_motion_lock_type"] = str(lock) if lock is not None else None
    if en is True:
        out["reasons"].append("root_motion_enabled")
    if forced is False:
        out["reasons"].append("root_motion_lock_not_forced")
    if lock is not None and "ZERO" not in str(lock).upper():
        out["reasons"].append("root_motion_lock_not_ZERO")
    if not flags_known:
        # Fallback: sample root bone drift directly when AnimationBlueprintLibrary flags are unavailable.
        drift = _sample_root_drift(seq)
        out["root_drift_xy_cm"] = drift
        if drift is not None and drift > 0.15:
            out["reasons"].append("root_drift_too_large")
        elif drift is None:
            out["reasons"].append("root_motion_unverified")
    out["root_flags_known"] = flags_known
    out["valid"] = len(out["reasons"]) == 0
    return out


def _sample_root_drift(seq: Any) -> Optional[float]:
    ext = _api("AnimPoseExtensions")
    if ext is None:
        return None
    try:
        opts = _api("AnimPoseEvaluationOptions")()
        et = _api("AnimDataEvalType")
        _set(opts, ["evaluation_type"], getattr(et, "COMPRESSED", None) if et else None)
        _set(opts, ["should_retarget"], False)
        _set(opts, ["extract_root_motion"], False)
        _set(opts, ["incorporate_root_motion_into_pose"], False)
        _set(opts, ["evaluate_curves"], False)
        n = int(seq.get_play_length() * 30.0)
        frames = sorted(set(max(0, min(n, int(round(n * i / 8.0)))) for i in range(9)))
        pts = []
        for fr in frames:
            pose = ext.get_anim_pose_at_frame(seq, fr, opts)
            if pose is None or not bool(ext.is_valid(pose)):
                continue
            tr = ext.get_bone_pose(pose, "root", _api("AnimPoseSpaces").WORLD)
            loc = tr.translation
            pts.append((float(loc.x), float(loc.y)))
        if len(pts) < 3:
            return None
        x0, y0 = pts[0]
        return max(((x - x0) ** 2 + (y - y0) ** 2) ** 0.5 for x, y in pts)
    except Exception:
        return None


def resolve_roles(asset_map: Dict[str, Any]) -> Dict[str, Any]:
    """Load & validate candidates in priority order; return resolved roles + validation details."""
    available: List[str] = []
    details: List[Dict[str, Any]] = []
    selected: Dict[str, Optional[Dict[str, Any]]] = {}
    for role, cands in (asset_map.get("roles") or {}).items():
        picked = None
        for c in cands:
            pkg = c["package"]
            if not _asset_exists(pkg):
                details.append({"role": role, "clip_id": c["clip_id"], "package": pkg, "status": "missing_output"})
                continue
            try:
                seq = _load_asset(pkg)
            except Exception as e:  # noqa: BLE001
                details.append({"role": role, "clip_id": c["clip_id"], "package": pkg, "status": "load_failed", "error": repr(e)})
                continue
            v = validate_sequence(seq, c["clip_id"], pkg)
            v["role"] = role
            v["status"] = "valid" if v["valid"] else "rejected"
            details.append(v)
            if v["valid"]:
                available.append(pkg)
                if picked is None:
                    picked = dict(c)
                    picked["validation"] = v
                    # First valid candidate wins; avoid loading lower-priority fallbacks (lighter on 4 GB GPU / 32 GB RAM).
                    break
        selected[role] = picked
    sel = gait_plan.select_roles(asset_map, available)
    # select_roles picks first available package independent of validation; align with our picks.
    sel["selected"] = selected
    sel["available"] = sorted(set(available))
    sel["details"] = details
    return sel


# --------------------------------------------------------------------------- asset creation helpers
def _create_or_load_blendspace(asset_map: Dict[str, Any], bs_plan: Dict[str, Any], overwrite: bool, ledger: Dict[str, Any]) -> Tuple[Any, Dict[str, Any]]:
    info: Dict[str, Any] = {"package": NEW_BS, "action": ""}
    bs_lib = _bs_lib()
    if bs_lib is None:
        raise RuntimeError("unreal.BlendSpaceScriptingLibrary missing")
    exists = _asset_exists(NEW_BS)
    if exists and not overwrite:
        info["action"] = "skipped_existing"
        info["pre_existing"] = True
        bs_existing = _load_asset(NEW_BS) if _asset_exists(NEW_BS) else None
        cnt = None
        try:
            cnt = int(bs_existing.get_number_of_blend_samples()) if bs_existing is not None else None
        except Exception:
            cnt = None
        info["sample_count_after"] = cnt
        info["success"] = bool(bs_existing is not None and (cnt is None or cnt > 0))
        return bs_existing, info
    if exists and overwrite:
        info["pre_existing"] = True
        dr = _delete_asset(NEW_BS)
        info["pre_delete"] = dr
        if not dr.get("deleted"):
            raise RuntimeError(f"could not delete pre-existing BlendSpace: {dr}")
    _make_dir(GAIT_DIR)
    bs = None
    try:
        bs = unreal.EditorAssetLibrary.duplicate_asset(BS_TEMPLATE, NEW_BS)
    except Exception as e:  # noqa: BLE001
        _warn(f"duplicate_asset({BS_TEMPLATE}) failed: {e!r}")
    if bs is None:
        factory = _api("BlendSpaceFactoryNew")()
        sk = _load_asset(SK_MANNEQUIN)
        _set(factory, ["target_skeleton"], sk)
        _set(factory, ["preview_skeletal_mesh"], _load_asset(SKM_QUINN))
        bs = unreal.AssetToolsHelpers.get_asset_tools().create_asset("BS_GuardGaitStand", GAIT_DIR, _api("BlendSpace"), factory)
    if bs is None:
        raise RuntimeError(f"could not create BlendSpace at {NEW_BS}")
    ledger.setdefault("created_assets", []).append({"package": NEW_BS, "kind": "blendspace", "pre_existing": bool(exists)})
    info["action"] = "created" if not exists else "recreated"

    ctrl = None
    try:
        if hasattr(bs, "get_controller"):
            ctrl = bs.get_controller()
    except Exception:
        ctrl = None
    if ctrl is None:
        ctrl = bs_lib.get_controller(bs)
    if ctrl is None:
        raise RuntimeError("BlendSpaceScriptingLibrary.get_controller returned None")
    axes_spec = (asset_map.get("blendspace") or {}).get("axes") or []
    axes = []
    for ax in axes_spec:
        axes.append(unreal.BlendParameter(
            display_name=str(ax["name"]), min=float(ax["min"]), max=float(ax["max"]),
            grid_num=int(ax["grid"]), snap_to_grid=bool(ax["snap"]), wrap_input=False))
    samples = []
    seq_cache: Dict[str, Any] = {}
    for s in bs_plan["samples"]:
        pkg = s["package"]
        seq = seq_cache.get(pkg)
        if seq is None:
            seq = _load_asset(pkg)
            if seq is None or _class_name(seq) != "AnimSequence":
                raise RuntimeError(f"blendspace sample animation unavailable: {pkg}")
            seq_cache[pkg] = seq
        samples.append(unreal.BlendSample(
            animation=seq,
            sample_value=unreal.Vector(x=float(s["direction"]), y=float(s["speed"]), z=0.0),
            rate_scale=float(s["rate_scale"]),
            mirror=False,
            use_single_frame_for_blending=False,
            frame_index_to_sample=0))
    n = bs_lib.setup(bs, axes, samples)
    if n is None or int(n) != len(samples):
        raise RuntimeError(f"BlendSpaceScriptingLibrary.setup returned {n}, expected {len(samples)}")
    _set(bs, ["loop", "b_loop"], True)
    if not _save_loaded(bs):
        raise RuntimeError("failed to save BlendSpace asset")
    count = None
    try:
        count = int(bs.get_number_of_blend_samples())
    except Exception:
        count = None
    info.update({"sample_count_requested": len(samples), "sample_count_after": count, "success": True})
    return bs, info


def _create_or_load_abp(asset_map: Dict[str, Any], selected: Dict[str, Optional[Dict[str, Any]]], new_bs: Any, overwrite: bool, ledger: Dict[str, Any]) -> Tuple[Any, Dict[str, Any]]:
    info: Dict[str, Any] = {"package": NEW_ABP, "action": ""}
    anim_lib = _anim_lib()
    bp_lib = _bp_lib()
    if anim_lib is None or bp_lib is None:
        raise RuntimeError("AnimationBlueprintLibrary/BlueprintEditorLibrary unavailable in this editor")
    exists = _asset_exists(NEW_ABP)
    if exists and not overwrite:
        info["action"] = "skipped_existing"
        info["pre_existing"] = True
        child_existing = _load_asset(NEW_ABP)
        existing_cls = _load_class(NEW_ABP_CLASS)
        info["generated_class_loadable"] = existing_cls is not None
        info["success"] = bool(child_existing is not None and existing_cls is not None)
        return child_existing, info
    if exists and overwrite:
        info["pre_existing"] = True
        dr = _delete_asset(NEW_ABP)
        info["pre_delete"] = dr
        if not dr.get("deleted"):
            raise RuntimeError(f"could not delete pre-existing AnimBlueprint: {dr}")
    _make_dir(GAIT_DIR)
    parent_class = _load_class(ABP_TEMPLATE_CLASS)
    if parent_class is None:
        raise RuntimeError(f"missing parent AnimBlueprint class: {ABP_TEMPLATE_CLASS}")
    factory = _api("AnimBlueprintFactory")()
    if factory is None:
        raise RuntimeError("unreal.AnimBlueprintFactory missing")
    _set(factory, ["parent_class", "parentClass"], parent_class)
    _set(factory, ["target_skeleton", "targetSkeleton"], _load_asset(SK_MANNEQUIN))
    _set(factory, ["preview_skeletal_mesh", "previewSkeletalMesh"], _load_asset(SKM_QUINN))
    _set(factory, ["template", "b_template", "bTemplate"], False)
    child = unreal.AssetToolsHelpers.get_asset_tools().create_asset("ABP_GuardGaitSource", GAIT_DIR, _api("AnimBlueprint"), factory)
    if child is None:
        raise RuntimeError(f"could not create AnimBlueprint at {NEW_ABP}")
    ledger.setdefault("created_assets", []).append({"package": NEW_ABP, "kind": "anim_blueprint", "pre_existing": bool(exists)})
    info["action"] = "created" if not exists else "recreated"

    overrides: List[Dict[str, Any]] = []
    old_bs = _load_asset(BS_TEMPLATE)
    if old_bs is not None and new_bs is not None:
        anim_lib.add_node_asset_override(child, old_bs, new_bs, True)
        overrides.append({"target": BS_TEMPLATE, "override": NEW_BS, "kind": "BlendSpace"})
    idle_sel = selected.get("idle")
    if idle_sel:
        old_idle = _load_asset(OLD_IDLE)
        new_idle = _load_asset(idle_sel["package"])
        if old_idle is not None and new_idle is not None:
            anim_lib.add_node_asset_override(child, old_idle, new_idle, True)
            overrides.append({"target": OLD_IDLE, "override": idle_sel["package"], "kind": "AnimSequence", "clip_id": idle_sel["clip_id"]})
    fall_sel = selected.get("fall")
    if fall_sel:
        old_fall = _load_asset(OLD_FALL)
        new_fall = _load_asset(fall_sel["package"])
        if old_fall is not None and new_fall is not None:
            anim_lib.add_node_asset_override(child, old_fall, new_fall, True)
            overrides.append({"target": OLD_FALL, "override": fall_sel["package"], "kind": "AnimSequence", "clip_id": fall_sel["clip_id"]})
    stored_overrides = _get(child, ["parent_asset_overrides", "parentAssetOverrides"])
    try:
        stored_count = len(stored_overrides) if stored_overrides is not None else None
    except Exception:
        stored_count = None
    if stored_count is not None and stored_count < len(overrides):
        raise RuntimeError(f"parent_asset_overrides count {stored_count} < planned {len(overrides)}; child AnimBlueprint is not deriving from ABP_Unarmed as expected")
    ok_compile = bp_lib.compile_blueprint(child)
    if not ok_compile:
        raise RuntimeError("BlueprintEditorLibrary.compile_blueprint(ABP_GuardGaitSource) returned False")
    if not _save_loaded(child):
        raise RuntimeError("failed to save ABP_GuardGaitSource")
    gen_cls = _get(child, ["generated_class", "generatedClass"])
    if gen_cls is None:
        try:
            gen_cls = bp_lib.generated_class(child)
        except Exception:
            gen_cls = None
    gen_name = None
    try:
        gen_name = gen_cls.get_path_name() if gen_cls is not None else None
    except Exception:
        gen_name = None
    loaded_cls = _load_class(NEW_ABP_CLASS)
    info.update({
        "overrides_planned": overrides,
        "parent_asset_overrides_count": stored_count,
        "compile_ok": bool(ok_compile),
        "generated_class": gen_name,
        "generated_class_loadable": loaded_cls is not None,
        "success": loaded_cls is not None,
    })
    if loaded_cls is None:
        raise RuntimeError("ABP_GuardGaitSource generated class not loadable after compile/save")
    return child, info


def build_tuning(asset_map: Dict[str, Any], selected: Dict[str, Optional[Dict[str, Any]]],
                 bs_plan: Dict[str, Any], reports: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    bs = asset_map.get("blendspace") or {}
    defaults = bs.get("default_natural_speeds_cm_s") or {}
    crouch_sel = selected.get("crouch_walk")
    crouch_speed = float(defaults.get("crouch_walk", 185.0))
    crouch_src = "default"
    if crouch_sel:
        ms, ms_src = gait_plan.measured_speed_for(crouch_sel["clip_id"], reports)
        if ms is not None:
            crouch_speed, crouch_src = ms, ms_src
    jump_sel = selected.get("jump_start")
    land_sel = selected.get("land")
    jump_doc = gait_plan.analyze_jump_takeoff_hold(load_overlay_samples(reports, jump_sel["clip_id"] if jump_sel else None), 0.14) \
        if jump_sel else {"ok": False, "hold_sec": None, "reason": "clip_missing"}
    land_doc = gait_plan.analyze_land_recovery_hold(load_overlay_samples(reports, land_sel["clip_id"] if land_sel else None), 0.25) \
        if land_sel else {"ok": False, "hold_sec": None, "reason": "clip_missing"}
    natural_speeds = {cid: {"natural_speed_cm_s": v["natural_speed_cm_s"], "speed_source": v["speed_source"]}
                      for cid, v in (bs_plan.get("clip_calibration") or {}).items()}
    tuning = {
        "schema": 1,
        "generated_by": "Stage/Animation/GaitStudio/Tools/GaitStudio/build_gait_assets.py",
        "generated_utc": _utc_iso(),
        "enabled": True,
        "assets": {
            "source_abp_asset": NEW_ABP,
            "source_abp_class": NEW_ABP_CLASS,
            "blendspace": NEW_BS,
            "crouch_idle_clip": selected.get("crouch_idle", {}).get("clip_id") if selected.get("crouch_idle") else None,
            "crouch_walk_clip": crouch_sel.get("clip_id") if crouch_sel else None,
            "jump_clip": jump_sel.get("clip_id") if jump_sel else None,
            "land_clip": land_sel.get("clip_id") if land_sel else None,
            "fall_clip": selected.get("fall", {}).get("clip_id") if selected.get("fall") else None,
            "idle_clip": selected.get("idle", {}).get("clip_id") if selected.get("idle") else None,
        },
        "crouch": {
            "walk_enter_speed_cm_s": 85.0,
            "walk_exit_speed_cm_s": 55.0,
            "switch_debounce_sec": 0.12,
            "walk_natural_speed_cm_s": round(crouch_speed, 2),
            "walk_play_rate_min": 0.65,
            "walk_play_rate_max": 1.35,
            "blend_in_sec": 0.24,
            "blend_out_sec": 0.28,
            "natural_speed_source": crouch_src,
        },
        # Optional overlays are only enabled when the real MotionTransfer motion report supports a safe timing.
        "jump_overlay": {
            "enabled": bool(jump_doc.get("ok")),
            "hold_sec": jump_doc.get("hold_sec") if jump_doc.get("ok") else 0.45,
            "blend_out_sec": 0.14,
            "analysis": jump_doc,
        },
        "land_overlay": {
            "enabled": bool(land_doc.get("ok")),
            "hold_sec": land_doc.get("hold_sec") if land_doc.get("ok") else 0.75,
            "blend_out_sec": 0.25,
            "analysis": land_doc,
        },
        "calibration": {
            "natural_speeds": natural_speeds,
            "clip_calibration": bs_plan.get("clip_calibration"),
            "bs_skipped_optional": bs_plan.get("skipped_optional"),
            "rate_scale_clamp": bs_plan.get("rate_scale_clamp"),
            "defaults": defaults,
            "report_clip_count": len(reports),
        },
    }
    return tuning


# --------------------------------------------------------------------------- rollback
def run_rollback(run_id: str) -> Dict[str, Any]:
    if unreal is None:
        raise RuntimeError("run_rollback must run inside UE Editor Python")
    ledger_path = RUNS_ROOT / run_id / "ledger.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    results = []
    for rec in ledger.get("created_assets", []):
        pkg = rec.get("package", "")
        if rec.get("pre_existing"):
            results.append({"package": pkg, "deleted": False, "reason": "pre-existing asset; use GAITSTUDIO_OVERWRITE rebuild/removal manually"})
            continue
        if not pkg.startswith(GAIT_DIR + "/"):
            results.append({"package": pkg, "deleted": False, "reason": "outside /Game/Guard/GaitStudio"})
            continue
        r = _delete_asset(pkg)
        r["kind"] = rec.get("kind")
        results.append(r)
    report = {"kind": "rollback", "utc": _utc_iso(), "run_id": run_id, "results": results}
    _write_json(RUNS_ROOT / run_id / "rollback.json", report)
    _log(f"rollback run={run_id} deleted={sum(1 for r in results if r.get('deleted'))} total={len(results)}")
    return report


# --------------------------------------------------------------------------- probe / apply
def run(mode: str, overwrite: bool = False, run_id: Optional[str] = None) -> Dict[str, Any]:
    if unreal is None:
        raise RuntimeError("build_gait_assets must run inside the Unreal Editor Python environment")
    asset_map = json.loads(ASSET_MAP_PATH.read_text(encoding="utf-8"))
    run_id = run_id or f"{_now_stamp()}_{mode}"
    report_dir = REPORTS_ROOT / run_id
    run_dir = RUNS_ROOT / run_id
    report_dir.mkdir(parents=True, exist_ok=True)
    if mode != "probe":
        run_dir.mkdir(parents=True, exist_ok=True)
    registry_ok = _refresh_asset_registry([GAIT_DIR, "/Game/Guard/MotionTransfer/Anims", "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins"])
    report: Dict[str, Any] = {
        "kind": mode,
        "run_id": run_id,
        "utc": _utc_iso(),
        "asset_map": str(ASSET_MAP_PATH),
        "registry_ok": registry_ok,
        "checks": {},
        "ok": True,
        "errors": [],
        "warnings": [],
    }
    errors: List[str] = report["errors"]
    warnings: List[str] = report["warnings"]
    ledger: Dict[str, Any] = {"schema": 1, "run_id": run_id, "utc": _utc_iso(), "mode": mode,
                              "created_assets": [], "overrides": [], "asset_map_sha256": hashlib.sha256(ASSET_MAP_PATH.read_bytes()).hexdigest()}
    ledger_path = run_dir / "ledger.json"
    try:
        report["checks"]["api_class_BlendSpaceScriptingLibrary"] = _bs_lib() is not None
        report["checks"]["api_class_AnimationBlueprintLibrary"] = _anim_lib() is not None
        report["checks"]["api_class_BlueprintEditorLibrary"] = _bp_lib() is not None
        report["checks"]["api_class_AnimBlueprintFactory"] = _api("AnimBlueprintFactory") is not None
        report["checks"]["api_class_BlendParameter"] = _api("BlendParameter") is not None
        report["checks"]["api_class_BlendSample"] = _api("BlendSample") is not None
        report["checks"]["api_add_node_asset_override"] = bool(_anim_lib() and hasattr(_anim_lib(), "add_node_asset_override"))
        report["checks"]["api_compile_blueprint"] = bool(_bp_lib() and hasattr(_bp_lib(), "compile_blueprint"))
        for k, v in report["checks"].items():
            if not v:
                errors.append(f"missing API check: {k}")

        for key, pkg in (("sk_mannequin", SK_MANNEQUIN), ("source_mesh", SKM_QUINN), ("abp_template", ABP_TEMPLATE),
                         ("abp_template_class", ABP_TEMPLATE_CLASS), ("bs_template", BS_TEMPLATE),
                         ("old_idle", OLD_IDLE), ("old_fall", OLD_FALL)):
            ex = _asset_exists(pkg) if not pkg.endswith("_C") else (_load_class(pkg) is not None)
            report["checks"]["base_asset_" + key] = bool(ex)
            if not ex:
                errors.append(f"missing base asset: {pkg}")

        reports, report_dirs = collect_motion_reports()
        report["motion_report_dirs"] = report_dirs
        report["motion_report_clip_count"] = len(reports)

        sel = resolve_roles(asset_map)
        selected = sel["selected"]
        report["available_outputs"] = len(sel.get("available") or [])
        report["validation_details"] = sel.get("details")
        report["selected_roles"] = {
            r: ({"clip_id": c["clip_id"], "package": c["package"], "tier": c.get("tier"),
                 "source": c.get("source"), "length_sec": c.get("length_sec")} if c else None)
            for r, c in selected.items()
        }
        if sel.get("problems"):
            warnings.extend(sel["problems"])
        bs_plan = gait_plan.build_bs_samples(asset_map, selected, reports)
        report["bs_plan"] = bs_plan
        if bs_plan.get("problems"):
            errors.extend(bs_plan["problems"])
        required_missing = [r for r in ("idle", "walk_f", "run_f", "sprint_f", "fall") if not selected.get(r)]
        if required_missing:
            errors.append("required BlendSpace roles missing: " + ",".join(required_missing))
        report["tuning_plan"] = build_tuning(asset_map, selected, bs_plan, reports)

        if errors:
            report["ok"] = False
            _write_json(report_dir / "report.json", report)
            return report

        if mode == "probe":
            report["existing_blendspace"] = {"exists": _asset_exists(NEW_BS), "valid": False}
            report["existing_anim_blueprint"] = {"exists": _asset_exists(NEW_ABP), "class_loadable": _load_class(NEW_ABP_CLASS) is not None}
            for key, pkg in (("existing_blendspace", NEW_BS), ("existing_anim_blueprint", NEW_ABP)):
                if report[key].get("exists"):
                    try:
                        a = _load_asset(pkg)
                        report[key]["class"] = _class_name(a)
                        if key == "existing_blendspace":
                            try:
                                report[key]["samples"] = int(a.get_number_of_blend_samples())
                                report[key]["valid"] = report[key]["samples"] > 0
                            except Exception:
                                pass
                        else:
                            report[key]["valid"] = _load_class(NEW_ABP_CLASS) is not None
                    except Exception as e:  # noqa: BLE001
                        report[key]["error"] = repr(e)
            report["ok"] = True
            _write_json(report_dir / "probe.json", report)
            _log(f"probe ok=True errors=0 warnings={len(warnings)} report={report_dir / 'probe.json'}")
            return report

        # ---------------- apply
        _write_json(ledger_path, ledger)
        bs_asset, bs_info = _create_or_load_blendspace(asset_map, bs_plan, overwrite, ledger)
        report["blendspace"] = bs_info
        abp_asset, abp_info = _create_or_load_abp(asset_map, selected, bs_asset, overwrite, ledger)
        report["anim_blueprint"] = abp_info
        ledger["overrides"] = abp_info.get("overrides_planned", [])
        _write_json(ledger_path, ledger)

        tuning = report["tuning_plan"]
        tuning["created_utc"] = _utc_iso()
        tuning["run_id"] = run_id
        _write_json(TUNING_PATH, tuning)
        report["runtime_tuning_path"] = str(TUNING_PATH)
        report["ok"] = bool(bs_info.get("success") and abp_info.get("success"))
        if not report["ok"]:
            errors.append("asset creation/validation incomplete")
        _write_json(report_dir / "build_report.json", report)
        _write_json(report_dir / "calibration.json", tuning.get("calibration") or {})
        _log(f"apply ok={report['ok']} bs={bs_info.get('action')} abp={abp_info.get('action')} tuning={TUNING_PATH} report={report_dir / 'build_report.json'}")
    except Exception as e:  # noqa: BLE001
        report["ok"] = False
        errors.append(repr(e))
        report["traceback"] = traceback.format_exc()
        _err(f"run mode={mode} failed: {e!r}")
    finally:
        if mode != "probe":
            try:
                _write_json(ledger_path, ledger)
            except Exception:
                pass
        try:
            _write_json(report_dir / ("probe.json" if mode == "probe" else "build_report.json"), report)
        except Exception:
            pass
    return report


def main() -> int:
    mode = os.environ.get("GAITSTUDIO_MODE", "probe").strip().lower()
    overwrite = os.environ.get("GAITSTUDIO_OVERWRITE", "0") == "1"
    run_id = os.environ.get("GAITSTUDIO_RUN_ID") or None
    if mode == "probe":
        r = run("probe", False, run_id)
        return 0 if r.get("ok") else 1
    if mode == "apply":
        r = run("apply", overwrite, run_id)
        return 0 if r.get("ok") else 1
    if mode == "rollback":
        if not run_id:
            raise SystemExit("GAITSTUDIO_RUN_ID is required for rollback")
        r = run_rollback(run_id)
        return 0 if all(x.get("deleted") or x.get("reason") for x in r.get("results", [])) else 1
    raise SystemExit(f"unknown GAITSTUDIO_MODE={mode}")


if __name__ == "__main__":
    raise SystemExit(main())
