#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Resident UE 5.9 official-API asset tool for Stage/Animation/ContactMotion.

Run ONLY inside the already-running resident ThreeBody UE editor (same PID), with
embedded PIE stopped, via the official local editor MCP execute_python. This script
never launches/restarts/kills any process or window and never edits Source/Config/Tools.

Modes (environment variable CM_MODE, default "preflight"):
  preflight : read-only checks; writes Stage/Animation/ContactMotion/Runs/preflight_<tag>.json
  apply     : creates isolated assets under /Game/Guard/ContactMotion/ only:
                Rigs/IK_Guard_ContactMotion (FBIK root pelvis -> PinToInput)
                Rigs/RTG_Guard_ContactMotion (target rig -> IK_Guard_ContactMotion)
                Blueprints/ABP_Guard_ContactMotion (RetargetPoseFromMesh -> RTG_Guard_ContactMotion)
                Rigs/RTG_UEFN_to_Manny_ContactMotion (keep Pelvis Motion+FK Chains+Remap Curves only)
                Anims/CM_M_Neutral_Crouch_Idle_Loop, CM_M_Neutral_Crouch_Loop_F,
                      CM_M_Relaxed_Transition_Stand_to_Crouch, CM_M_Relaxed_Transition_Crouch_to_Stand
              builds clean UEFN sources from verified JSON bundles, retargets in batches <=2,
              postprocesses rootless (root track removed, lock ZERO, HasRootMotion=false),
              verifies, deletes temp sources, writes ledger/report under Stage/Animation/ContactMotion/Runs/.
  verify    : read-only verification of already-created CM assets; writes report under Runs/.
  rollback  : deletes ONLY ledger-owned assets under /Game/Guard/ContactMotion/ after hash checks.

This tool never patches Content/Data/threebody-hero-next.json or Saved/GaitStudio/runtime_tuning.json;
use Stage/Animation/ContactMotion/Tools/apply_patch.py on the host for those text patches.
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

import unreal  # type: ignore

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
PLAN_PATH = STAGE / "Data" / "asset_plan.json"
RUNS = STAGE / "Runs"
ALLOWED_ROOT = "/Game/Guard/ContactMotion/"
FORBIDDEN_ANIM_PREFIX = "/Game/Characters/UEFN_Mannequin/Animations"


def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def _sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_json(path: pathlib.Path, obj: Any) -> None:
    path = pathlib.Path(path)
    # Guarded outputs: only Stage/Animation/ContactMotion/Runs or Reports
    try:
        path.resolve().relative_to(STAGE.resolve())
    except Exception:
        raise RuntimeError("refusing to write outside Stage/Animation/ContactMotion: %s" % path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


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


def _class_name(obj: Any) -> str:
    try:
        return str(obj.get_class().get_name())
    except Exception:
        return ""


def _pkg_root(pkg: str) -> str:
    p = (pkg or "").strip()
    leaf = p.rsplit("/", 1)[-1]
    if "." in leaf:
        return p.split(".", 1)[0]
    return p


def _obj_path(pkg: str) -> str:
    p = (pkg or "").strip()
    leaf = p.rsplit("/", 1)[-1]
    return p if "." in leaf else p + "." + leaf


def _pkg_file_rel(pkg: str) -> str:
    root = _pkg_root(pkg)
    if root.startswith("/Game/"):
        return "Content/" + root[len("/Game/"):] + ".uasset"
    return ""


def _record_asset_file(pkg: str) -> Dict[str, Any]:
    rel = _pkg_file_rel(pkg)
    p = REPO / rel if rel else None
    if p is not None and p.exists():
        return {"file_rel": rel, "file_exists": True, "bytes": p.stat().st_size, "sha256": _sha256_file(p)}
    return {"file_rel": rel, "file_exists": False}


def _assert_guard(pkg: str) -> None:
    if not _pkg_root(pkg).startswith(ALLOWED_ROOT):
        raise RuntimeError("asset path outside guarded root %s: %s" % (ALLOWED_ROOT, pkg))


def _asset_exists(pkg: str) -> bool:
    try:
        return bool(unreal.EditorAssetLibrary.does_asset_exist(_obj_path(pkg)))
    except Exception:
        try:
            return bool(unreal.EditorAssetLibrary.does_asset_exist(_pkg_root(pkg)))
        except Exception:
            return False


def _load_asset(pkg: str) -> Any:
    root = _pkg_root(pkg)
    if root.startswith(FORBIDDEN_ANIM_PREFIX):
        raise RuntimeError("refusing to load original MotionSample package: %s" % pkg)
    last = None
    for fn in (lambda: unreal.load_asset(_obj_path(pkg)), lambda: unreal.EditorAssetLibrary.load_asset(_obj_path(pkg)),
               lambda: unreal.EditorAssetLibrary.load_asset(root)):
        try:
            a = fn()
            if a is not None:
                return a
        except Exception as e:  # noqa: BLE001
            last = e
    if last is not None:
        raise last
    return None


def _save_loaded(asset: Any, pkg: str = "") -> bool:
    try:
        if bool(unreal.EditorAssetLibrary.save_loaded_asset(asset, False)):
            return True
    except Exception:
        pass
    try:
        if bool(unreal.EditorAssetLibrary.save_loaded_asset(asset)):
            return True
    except Exception:
        pass
    if pkg:
        try:
            if bool(unreal.EditorAssetLibrary.save_asset(_pkg_root(pkg), False)):
                return True
        except Exception:
            pass
    return False


def _refresh_registry(paths: Sequence[str]) -> None:
    try:
        ar = unreal.AssetRegistryHelpers.get_asset_registry()
        for args in ((list(paths), False, True), (list(paths), False), (list(paths),)):
            try:
                ar.scan_paths_synchronous(*args)
                return
            except TypeError:
                continue
    except Exception:
        pass


def _duplicate_asset(src: str, dst: str) -> Any:
    _assert_guard(dst)
    last = None
    for fn in (lambda: unreal.EditorAssetLibrary.duplicate_asset(_pkg_root(src), _pkg_root(dst)),
               lambda: unreal.EditorAssetLibrary.duplicate_asset(_obj_path(src), _pkg_root(dst)),
               lambda: unreal.EditorAssetLibrary.duplicate_asset(_obj_path(src), _obj_path(dst))):
        try:
            a = fn()
            if a is not None:
                return a
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError("duplicate_asset failed %s -> %s: %r" % (src, dst, last))


def _delete_asset(pkg: str) -> bool:
    _assert_guard(pkg)
    for path in (_pkg_root(pkg), _obj_path(pkg)):
        try:
            if bool(unreal.EditorAssetLibrary.delete_asset(path)):
                return True
        except Exception:
            pass
    return not _asset_exists(pkg)


def _pie_running() -> bool:
    try:
        sub = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
        return sub is not None and sub.get_game_world() is not None
    except Exception:
        return False


def _al() -> Any:
    al = getattr(unreal, "AnimationLibrary", None)
    if al is None:
        raise RuntimeError("unreal.AnimationLibrary unavailable")
    return al


def _enum_val(enum_names: Sequence[str], attr_names: Sequence[str]) -> Any:
    for en in enum_names:
        cls = getattr(unreal, en, None)
        if cls is None:
            continue
        for a in attr_names:
            if hasattr(cls, a):
                return getattr(cls, a)
    raise RuntimeError("enum value not found: %s.%s" % (enum_names, attr_names))


def _retarget_st(u: Any, which: str) -> Any:
    return _enum_val(("RetargetSourceOrTarget", "ERetargetSourceOrTarget"), (which.upper(), which.capitalize()))


def _root_lock(u: Any, lock_name: str) -> Any:
    key = (lock_name or "").split("::")[-1].upper()
    if key == "ZERO":
        return _enum_val(("RootMotionRootLock", "ERootMotionRootLock"), ("ZERO",))
    return _enum_val(("RootMotionRootLock", "ERootMotionRootLock"), ("REF_POSE", "RefPose"))


def _make_frame_rate(num: int, den: int) -> Any:
    try:
        return unreal.FrameRate(numerator=int(num), denominator=int(den))
    except Exception:
        return unreal.FrameRate(int(num), int(den))


def _make_frame_number(v: int) -> Any:
    try:
        return unreal.FrameNumber(value=int(v))
    except Exception:
        try:
            return unreal.FrameNumber(int(v))
        except Exception:
            return int(v)


def _load_plan() -> Dict[str, Any]:
    if not PLAN_PATH.exists():
        raise RuntimeError("missing asset_plan.json: %s" % PLAN_PATH)
    return json.loads(PLAN_PATH.read_text(encoding="utf-8"))


def _load_bundle(clip: Dict[str, Any], errors: List[str]) -> Optional[Dict[str, Any]]:
    p = STAGE / clip["bundle_file"]
    if not p.exists():
        errors.append("bundle missing: %s" % p)
        return None
    sha = _sha256_file(p)
    if sha != clip.get("bundle_sha256"):
        errors.append("%s bundle sha mismatch %s != %s" % (clip["clip_id"], sha, clip.get("bundle_sha256")))
        return None
    try:
        b = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        errors.append("%s bundle json error %r" % (clip["clip_id"], e))
        return None
    if b.get("kind") != "msr_clean_source_bundle" or len(b.get("bones", [])) != 93:
        errors.append("%s unexpected bundle schema/bones" % clip["clip_id"])
        return None
    keys = int(b["timing"]["source_keys"])
    for bone in b["bones"]:
        if len(bone.get("positions", [])) != keys or len(bone.get("rotations", [])) != keys or len(bone.get("scales", [])) != keys:
            errors.append("%s bone %s key length mismatch" % (clip["clip_id"], bone.get("name")))
            return None
    return b


def _api_preflight() -> Tuple[Dict[str, bool], List[str]]:
    checks: Dict[str, bool] = {}
    errors: List[str] = []
    classes = ["EditorAssetLibrary", "AssetToolsHelpers", "AnimSequence", "AnimSequenceFactory", "AnimationLibrary",
               "IKRetargetBatchOperation", "IKRetargetBatchOperationInputs", "IKRetargeterController",
               "IKRigSolverToolset", "IKRetargetOpToolset", "AnimPoseExtensions", "AnimPoseEvaluationOptions",
               "AnimDataEvalType", "AnimPoseSpaces", "RootMotionRootLock", "RawCurveTrackTypes", "FrameRate",
               "FrameNumber", "Vector", "Quat", "BlueprintEditorLibrary"]
    for c in classes:
        ok = hasattr(unreal, c)
        checks["class:" + c] = ok
        if not ok:
            errors.append("missing unreal.%s" % c)
    al_methods = ["add_curve", "add_float_curve_keys", "remove_all_animation_notify_tracks", "remove_bone_animation",
                  "set_root_motion_enabled", "set_is_root_motion_lock_forced", "set_root_motion_lock_type",
                  "is_root_motion_enabled", "is_root_motion_lock_forced", "get_root_motion_lock_type",
                  "get_num_frames", "get_animation_curve_names", "get_float_keys", "get_animation_notify_track_names",
                  "get_animation_notify_events", "get_animation_track_names", "extract_root_track_transform",
                  "get_nodes_of_class"]
    al = getattr(unreal, "AnimationLibrary", None)
    for m in al_methods:
        ok = bool(al is not None and hasattr(al, m))
        checks["AnimationLibrary." + m] = ok
        if not ok:
            errors.append("missing unreal.AnimationLibrary.%s" % m)
    if getattr(unreal, "IKRetargetBatchOperation", None) is None or not hasattr(unreal.IKRetargetBatchOperation, "run_batch_retarget_with_results"):
        errors.append("missing IKRetargetBatchOperation.run_batch_retarget_with_results")
    ctrl = getattr(unreal, "IKRetargeterController", None)
    for m in ("get_controller", "validate_retargeter", "set_ik_rig", "get_ik_rig", "assign_ik_rig_to_all_ops",
              "get_num_retarget_ops", "get_op_name", "get_retarget_op_enabled", "set_retarget_op_enabled"):
        ok = bool(ctrl is not None and hasattr(ctrl, m))
        checks["IKRetargeterController." + m] = ok
        if not ok:
            errors.append("missing IKRetargeterController.%s" % m)
    solver = getattr(unreal, "IKRigSolverToolset", None)
    for m in ("get_full_body_ik_solver_settings", "set_full_body_ik_solver_settings"):
        ok = bool(solver is not None and hasattr(solver, m))
        checks["IKRigSolverToolset." + m] = ok
        if not ok:
            errors.append("missing IKRigSolverToolset.%s" % m)
    opt = getattr(unreal, "IKRetargetOpToolset", None)
    for m in ("get_pelvis_motion_op_settings", "set_pelvis_motion_op_settings"):
        ok = bool(opt is not None and hasattr(opt, m))
        checks["IKRetargetOpToolset." + m] = ok
        if not ok:
            errors.append("missing IKRetargetOpToolset.%s" % m)
    if _retarget_node_class() is None:
        errors.append("AnimGraphNode_RetargetPoseFromMesh class unavailable in Python")
    for en, attrs in ((("RootMotionRootLock", "ERootMotionRootLock"), ("REF_POSE", "ZERO")),
                      (("RawCurveTrackTypes",), ("RCT_FLOAT",)),
                      (("AnimDataEvalType",), ("COMPRESSED", "RAW")),
                      (("AnimPoseSpaces",), ("WORLD",)),
                      (("RetargetSourceOrTarget", "ERetargetSourceOrTarget"), ("TARGET", "SOURCE"))):
        for a in attrs:
            ok = False
            for e in en:
                c = getattr(unreal, e, None)
                if c is not None and hasattr(c, a):
                    ok = True
            checks["enum:%s.%s" % (en[0], a)] = ok
            if not ok:
                errors.append("missing enum %s.%s" % (en, a))
    return checks, errors


def _retarget_node_class() -> Any:
    cls = getattr(unreal, "AnimGraphNode_RetargetPoseFromMesh", None)
    if cls is not None:
        return cls
    try:
        cls = unreal.load_class(None, "/Script/IKRigDeveloper.AnimGraphNode_RetargetPoseFromMesh")
        if cls is not None:
            return cls
    except Exception:
        pass
    try:
        return unreal.load_object(None, "/Script/IKRigDeveloper.Default__AnimGraphNode_RetargetPoseFromMesh")
    except Exception:
        return None


def _op_summary(ctrl: Any) -> List[Dict[str, Any]]:
    out = []
    for i in range(int(ctrl.get_num_retarget_ops())):
        try:
            name = str(ctrl.get_op_name(i))
        except Exception as e:  # noqa: BLE001
            name = "<err:%r>" % (e,)
        try:
            en = bool(ctrl.get_retarget_op_enabled(i))
        except Exception:
            en = None
        out.append({"index": i, "name": name, "enabled": en})
    return out


def _validation_dict(rep: Any) -> Dict[str, Any]:
    return {"is_ready": bool(_get(rep, ["is_ready", "b_is_ready"], False)),
            "ops_that_cannot_run": [str(x) for x in (_get(rep, ["ops_that_cannot_run"], []) or [])],
            "errors": [str(x) for x in (_get(rep, ["errors"], []) or [])],
            "warnings": [str(x) for x in (_get(rep, ["warnings"], []) or [])]}


def _record_created(ledger: Dict[str, Any], kind: str, pkg: str, clip_id: Optional[str] = None) -> None:
    _assert_guard(pkg)
    ledger["created_assets"].append({"package": _pkg_root(pkg), "kind": kind, "owned": True,
                                     "clip_id": clip_id, "created_at": _now()})
    _save_ledger(ledger)


def _refresh_created(ledger: Dict[str, Any], pkg: str) -> None:
    for rec in reversed(ledger["created_assets"]):
        if _pkg_root(rec.get("package", "")) == _pkg_root(pkg):
            rec.update(_record_asset_file(pkg))
            rec["updated_at"] = _now()
            break


def _save_ledger(ledger: Dict[str, Any], ledger_path: Optional[pathlib.Path] = None) -> None:
    if ledger_path is None:
        ledger_path = ledger.get("_ledger_path")
    if not ledger_path:
        return
    ledger["updated_at"] = _now()
    tmp = dict(ledger)
    tmp.pop("_ledger_path", None)
    _write_json(pathlib.Path(ledger_path), tmp)


def _preflight(u: Any, plan: Dict[str, Any], mode: str) -> Dict[str, Any]:
    errors: List[str] = []
    warnings: List[str] = []
    if not plan.get("guarded_root", "").startswith(ALLOWED_ROOT):
        errors.append("plan guarded_root invalid")
    for key in ("source_root", "output_root", "rig_root", "abp_root"):
        if not plan.get(key, "").startswith(ALLOWED_ROOT):
            errors.append("plan %s outside guarded root" % key)
    api_checks, api_errs = _api_preflight()
    errors.extend(api_errs)
    if mode in ("apply", "rollback") and _pie_running():
        errors.append("PIE is running; refusing write mode (stop own PIE first, never restart editor)")
    # input assets exist
    inputs_present = {}
    for k, pkg in plan["inputs"].items():
        ex = _asset_exists(pkg)
        inputs_present[k] = ex
        if not ex:
            errors.append("missing input asset %s=%s" % (k, pkg))
    # derived collisions / presence
    derived_state = {}
    for k, pkg in plan["derived"].items():
        if k.endswith("_class"):
            continue
        ex = _asset_exists(pkg)
        derived_state[k] = ex
    if mode in ("preflight", "apply"):
        existing = [k for k, v in derived_state.items() if v]
        if existing:
            errors.append("derived target already exists (refusing to touch): %s" % existing)
    if mode == "verify":
        missing = [k for k, v in derived_state.items() if not v]
        if missing:
            errors.append("derived asset missing: %s" % missing)
    # bundles
    bundles: Dict[str, Dict[str, Any]] = {}
    for clip in plan["clips"]:
        b = _load_bundle(clip, errors)
        if b is not None:
            bundles[clip["clip_id"]] = b
    # read-only inspection of existing pipeline assets (only if present)
    details: Dict[str, Any] = {}
    try:
        ik = _load_asset(plan["inputs"]["ik_guard"]) if inputs_present.get("ik_guard") else None
        if ik is not None and hasattr(unreal, "IKRigSolverToolset"):
            st = unreal.IKRigSolverToolset.get_full_body_ik_solver_settings(ik, int(plan["settings"]["ik_guard_cm"]["solver_index"]))
            details["ik_guard_root_behavior_before"] = str(_get(st, ["root_behavior", "RootBehavior"], None))
            details["ik_guard_root_bone_before"] = str(_get(st, ["root_bone", "RootBone"], None))
        rtg_u = _load_asset(plan["inputs"]["rtg_uefn_to_manny"]) if inputs_present.get("rtg_uefn_to_manny") else None
        if rtg_u is not None:
            c = unreal.IKRetargeterController.get_controller(rtg_u)
            details["rtg_uefn_to_manny_ops_before"] = _op_summary(c)
        rtg_g = _load_asset(plan["inputs"]["rtg_guard"]) if inputs_present.get("rtg_guard") else None
        if rtg_g is not None:
            c2 = unreal.IKRetargeterController.get_controller(rtg_g)
            details["rtg_guard_ops_before"] = _op_summary(c2)
        abp = _load_asset(plan["inputs"]["abp_guard"]) if inputs_present.get("abp_guard") else None
        if abp is not None:
            cls = _retarget_node_class()
            nodes = unreal.AnimationLibrary.get_nodes_of_class(abp, cls) if cls is not None else []
            details["abp_guard_retarget_node_count"] = len(list(nodes or []))
            if len(list(nodes or [])) < 1:
                errors.append("ABP_Guard has no AnimGraphNode_RetargetPoseFromMesh node")
    except Exception as e:  # noqa: BLE001
        errors.append("read-only pipeline inspection failed: %r" % (e,))
    report = {
        "schema": 1, "kind": "contact_motion_resident_preflight", "generated_at": _now(), "mode": mode,
        "ok": not errors, "errors": errors, "warnings": warnings, "api_checks": api_checks,
        "inputs_present": inputs_present, "derived_state": derived_state,
        "bundles": {k: {"timing": b["timing"], "curves": [c["name"] for c in b["curves"]]} for k, b in bundles.items()},
        "pipeline_details": details,
    }
    return report


def _make_ik_guard_cm(u: Any, plan: Dict[str, Any], ledger: Dict[str, Any]) -> Dict[str, Any]:
    src = plan["inputs"]["ik_guard"]
    dst = plan["derived"]["ik_guard_cm"]
    _assert_guard(dst)
    if _asset_exists(dst):
        raise RuntimeError("target already exists: " + dst)
    _duplicate_asset(src, dst)
    _record_created(ledger, "ik_rig", dst)
    _refresh_registry([plan["rig_root"]])
    ik = _load_asset(dst)
    if ik is None or _class_name(ik) != "IKRigDefinition":
        raise RuntimeError("duplicated IK rig not loadable: " + dst)
    idx = int(plan["settings"]["ik_guard_cm"]["solver_index"])
    tool = unreal.IKRigSolverToolset
    before = tool.get_full_body_ik_solver_settings(ik, idx)
    before_root = str(_get(before, ["root_behavior", "RootBehavior"], None))
    pin = _enum_val(("PBIKRootBehavior", "EPBIKRootBehavior"), ("PIN_TO_INPUT", "PinToInput"))
    ok_set = _set(before, ["root_behavior", "RootBehavior"], pin)
    if not ok_set:
        raise RuntimeError("could not set root_behavior on FIKRigFBIKSettings")
    tool.set_full_body_ik_solver_settings(ik, idx, before)
    if not _save_loaded(ik, dst):
        raise RuntimeError("save IK_Guard_ContactMotion failed")
    _refresh_created(ledger, dst)
    ik2 = _load_asset(dst)
    after = tool.get_full_body_ik_solver_settings(ik2, idx)
    after_root = str(_get(after, ["root_behavior", "RootBehavior"], None))
    if "PIN_TO_INPUT" not in after_root.upper() and "PINTOINPUT" not in after_root.upper():
        raise RuntimeError("root_behavior readback not PinToInput: %s" % after_root)
    return {"package": dst, "root_behavior_before": before_root, "root_behavior_after": after_root,
            "root_bone": str(_get(after, ["root_bone", "RootBone"], None)),
            "iterations": _get(after, ["iterations", "Iterations"], None),
            "file": _record_asset_file(dst)}


def _make_rtg_guard_cm(u: Any, plan: Dict[str, Any], ledger: Dict[str, Any]) -> Dict[str, Any]:
    src = plan["inputs"]["rtg_guard"]
    dst = plan["derived"]["rtg_guard_cm"]
    ik_cm = plan["derived"]["ik_guard_cm"]
    _assert_guard(dst)
    if _asset_exists(dst):
        raise RuntimeError("target already exists: " + dst)
    _duplicate_asset(src, dst)
    _record_created(ledger, "ik_retargeter", dst)
    _refresh_registry([plan["rig_root"]])
    rtg = _load_asset(dst)
    if rtg is None or _class_name(rtg) != "IKRetargeter":
        raise RuntimeError("duplicated RTG not loadable: " + dst)
    ik = _load_asset(ik_cm)
    if ik is None:
        raise RuntimeError("IK_Guard_ContactMotion missing")
    ctrl = unreal.IKRetargeterController.get_controller(rtg)
    target_enum = _retarget_st(u, "TARGET")
    before_ops = _op_summary(ctrl)
    ctrl.set_ik_rig(target_enum, ik)
    ctrl.assign_ik_rig_to_all_ops(target_enum, ik)
    if not _save_loaded(rtg, dst):
        raise RuntimeError("save RTG_Guard_ContactMotion failed")
    _refresh_created(ledger, dst)
    rtg2 = _load_asset(dst)
    ctrl2 = unreal.IKRetargeterController.get_controller(rtg2)
    got_ik = ctrl2.get_ik_rig(target_enum)
    got_ik_path = got_ik.get_path_name() if got_ik is not None else ""
    if _pkg_root(got_ik_path) != _pkg_root(ik_cm):
        raise RuntimeError("RTG target IK rig readback mismatch: %s" % got_ik_path)
    src_mesh = _load_asset(plan["settings"]["rtg_guard_cm"]["validate_source_mesh"])
    tgt_mesh = _load_asset(plan["settings"]["rtg_guard_cm"]["validate_target_mesh"])
    val = _validation_dict(ctrl2.validate_retargeter(src_mesh, tgt_mesh))
    if not val["is_ready"]:
        raise RuntimeError("RTG_Guard_ContactMotion validate not ready: %s" % json.dumps(val, ensure_ascii=False))
    return {"package": dst, "target_ik_rig": got_ik_path, "ops_before": before_ops,
            "ops_after": _op_summary(ctrl2), "validation": val, "file": _record_asset_file(dst)}


def _make_abp_guard_cm(u: Any, plan: Dict[str, Any], ledger: Dict[str, Any]) -> Dict[str, Any]:
    src = plan["inputs"]["abp_guard"]
    dst = plan["derived"]["abp_guard_cm"]
    rtg_cm = plan["derived"]["rtg_guard_cm"]
    _assert_guard(dst)
    if _asset_exists(dst):
        raise RuntimeError("target already exists: " + dst)
    _duplicate_asset(src, dst)
    _record_created(ledger, "anim_blueprint", dst)
    _refresh_registry([plan["abp_root"]])
    abp = _load_asset(dst)
    if abp is None or _class_name(abp) != "AnimBlueprint":
        raise RuntimeError("duplicated ABP not loadable: " + dst)
    rtg = _load_asset(rtg_cm)
    if rtg is None:
        raise RuntimeError("RTG_Guard_ContactMotion missing")
    node_cls = _retarget_node_class()
    nodes = list(unreal.AnimationLibrary.get_nodes_of_class(abp, node_cls) or [])
    if len(nodes) != 1:
        raise RuntimeError("expected 1 RetargetPoseFromMesh node in ABP_Guard, found %d" % len(nodes))
    node = nodes[0]
    st = node.get_editor_property("node")
    before = str(_get(st, ["ik_retargeter_asset", "IKRetargeterAsset"], None))
    if not _set(st, ["ik_retargeter_asset", "IKRetargeterAsset"], rtg):
        raise RuntimeError("could not set node.ik_retargeter_asset")
    node.set_editor_property("node", st)
    compiled = bool(unreal.BlueprintEditorLibrary.compile_blueprint(abp))
    if not compiled:
        raise RuntimeError("compile_blueprint failed for ABP_Guard_ContactMotion")
    if not _save_loaded(abp, dst):
        raise RuntimeError("save ABP_Guard_ContactMotion failed")
    _refresh_created(ledger, dst)
    abp2 = _load_asset(dst)
    nodes2 = list(unreal.AnimationLibrary.get_nodes_of_class(abp2, node_cls) or [])
    if len(nodes2) != 1:
        raise RuntimeError("readback node count %d" % len(nodes2))
    st2 = nodes2[0].get_editor_property("node")
    rtg2 = _get(st2, ["ik_retargeter_asset", "IKRetargeterAsset"], None)
    after = rtg2.get_path_name() if rtg2 is not None else ""
    if _pkg_root(after) != _pkg_root(rtg_cm):
        raise RuntimeError("ABP retargeter readback mismatch: %s" % after)
    cls_path = plan["derived"]["abp_guard_cm_class"]
    gen_cls = None
    try:
        gen_cls = unreal.load_class(None, cls_path)
    except Exception:
        pass
    if gen_cls is None:
        try:
            gen_cls = unreal.EditorAssetLibrary.load_blueprint_class(_pkg_root(dst))
        except Exception:
            pass
    if gen_cls is None:
        raise RuntimeError("generated class not loadable: " + cls_path)
    return {"package": dst, "retargeter_before": before, "retargeter_after": after,
            "generated_class": gen_cls.get_path_name(), "file": _record_asset_file(dst)}


def _make_rtg_uefn_cm(u: Any, plan: Dict[str, Any], ledger: Dict[str, Any]) -> Dict[str, Any]:
    src = plan["inputs"]["rtg_uefn_to_manny"]
    dst = plan["derived"]["rtg_uefn_to_manny_cm"]
    _assert_guard(dst)
    if _asset_exists(dst):
        raise RuntimeError("target already exists: " + dst)
    _duplicate_asset(src, dst)
    _record_created(ledger, "ik_retargeter", dst)
    _refresh_registry([plan["rig_root"]])
    rtg = _load_asset(dst)
    if rtg is None or _class_name(rtg) != "IKRetargeter":
        raise RuntimeError("duplicated RTG_UEFN_to_Manny_ContactMotion not loadable")
    ctrl = unreal.IKRetargeterController.get_controller(rtg)
    keep = set(plan["settings"]["rtg_uefn_to_manny_cm"]["keep_ops"])
    before_ops = _op_summary(ctrl)
    for rec in before_ops:
        idx = int(rec["index"])
        nm = rec["name"]
        want = nm in keep
        if not bool(ctrl.set_retarget_op_enabled(idx, want)):
            raise RuntimeError("set_retarget_op_enabled failed for op %d %s" % (idx, nm))
    # Pelvis Motion: remove legacy -1cm global offset for clean ground contact
    try:
        opt = unreal.IKRetargetOpToolset
        ps = opt.get_pelvis_motion_op_settings(rtg, "Pelvis Motion")
        off = plan["settings"]["rtg_uefn_to_manny_cm"]["pelvis_translation_offset_global"]
        _set(ps, ["translation_offset_global", "TranslationOffsetGlobal"], unreal.Vector(float(off[0]), float(off[1]), float(off[2])))
        opt.set_pelvis_motion_op_settings(rtg, "Pelvis Motion", ps)
    except Exception as e:  # noqa: BLE001
        raise RuntimeError("set Pelvis Motion settings failed: %r" % (e,))
    if not _save_loaded(rtg, dst):
        raise RuntimeError("save RTG_UEFN_to_Manny_ContactMotion failed")
    _refresh_created(ledger, dst)
    rtg2 = _load_asset(dst)
    ctrl2 = unreal.IKRetargeterController.get_controller(rtg2)
    after_ops = _op_summary(ctrl2)
    enabled = sorted(x["name"] for x in after_ops if x["enabled"])
    if set(enabled) != keep:
        raise RuntimeError("clean retargeter enabled ops %r != expected %r" % (enabled, sorted(keep)))
    src_mesh = _load_asset(plan["settings"]["rtg_uefn_to_manny_cm"]["validate_source_mesh"])
    tgt_mesh = _load_asset(plan["settings"]["rtg_uefn_to_manny_cm"]["validate_target_mesh"])
    val = _validation_dict(ctrl2.validate_retargeter(src_mesh, tgt_mesh))
    if not val["is_ready"]:
        raise RuntimeError("RTG_UEFN_to_Manny_ContactMotion validate not ready: %s" % json.dumps(val, ensure_ascii=False))
    return {"package": dst, "ops_before": before_ops, "ops_after": after_ops,
            "enabled_ops": enabled, "validation": val, "file": _record_asset_file(dst)}


# --------------------------------------------------------------------------- clean source / retarget / postprocess

def _sample_pose(seq: Any, frame: int, bones: Sequence[str]) -> Dict[str, Any]:
    ext = unreal.AnimPoseExtensions
    pose = None
    mode = "COMPRESSED"
    for mt_name in ("COMPRESSED", "RAW"):
        try:
            opt = unreal.AnimPoseEvaluationOptions()
            _set(opt, ["evaluation_type"], getattr(unreal.AnimDataEvalType, mt_name))
            _set(opt, ["should_retarget"], False)
            _set(opt, ["extract_root_motion"], False)
            _set(opt, ["incorporate_root_motion_into_pose"], False)
            _set(opt, ["evaluate_curves"], True)
            pose = ext.get_anim_pose_at_frame(seq, int(frame), opt)
            if pose is not None and bool(ext.is_valid(pose)):
                mode = mt_name
                break
            pose = None
        except Exception:
            pose = None
    if pose is None:
        raise RuntimeError("invalid pose at frame %d" % frame)
    space = unreal.AnimPoseSpaces.WORLD
    out = {"frame": int(frame), "eval_type": mode, "bones": {}}
    for bn in bones:
        tr = ext.get_bone_pose(pose, bn, space)
        loc = _get(tr, ["translation"], None)
        out["bones"][bn] = [float(loc.x), float(loc.y), float(loc.z)] if loc is not None else None
    return out


def _verify_clean_source(bundle: Dict[str, Any], seq: Any) -> Dict[str, Any]:
    al = _al()
    nframes = int(bundle["timing"]["source_frames"])
    fps = bundle["timing"]["fps"][0] / float(bundle["timing"]["fps"][1])
    exp_len = nframes / fps
    errs: List[str] = []
    out: Dict[str, Any] = {"expected_frames": nframes, "expected_length_sec": round(exp_len, 6)}
    try:
        length = float(seq.get_play_length())
        nf = int(al.get_num_frames(seq))
        out["length_sec"] = round(length, 6)
        out["frames"] = nf
        if abs(length - exp_len) > 0.01:
            errs.append("length mismatch %s vs %s" % (length, exp_len))
        if nf != nframes:
            errs.append("frame count mismatch %s vs %s" % (nf, nframes))
        names = [str(x) for x in al.get_animation_curve_names(seq, unreal.RawCurveTrackTypes.RCT_FLOAT)]
        exp_curves = [c["name"] for c in bundle["curves"]]
        out["curves_actual"] = names
        out["curves_expected"] = exp_curves
        if sorted(x.lower() for x in names) != sorted(x.lower() for x in exp_curves):
            errs.append("curve set mismatch")
        pc = bundle.get("output_pose_checks")
        if pc:
            out["pose_checks"] = []
            for idx, ofi in enumerate(pc["frames"]):
                sp = _sample_pose(seq, int(ofi), ["root", "pelvis", "foot_l", "foot_r", "ball_l", "ball_r", "head"])
                root_world = sp["bones"].get("root") or [0.0, 0.0, 0.0]
                diffs = {}
                for bn, arr in pc["bones"].items():
                    if bn == "root" or bn not in sp["bones"] or sp["bones"][bn] is None:
                        continue
                    got_rel = [sp["bones"][bn][i] - root_world[i] for i in range(3)]
                    diffs[bn] = round(math.dist(arr[idx], got_rel), 3)
                mx = max(diffs.values()) if diffs else 0.0
                out["pose_checks"].append({"frame": int(ofi), "max_pos_diff_cm": mx, "diffs": diffs})
                if mx > 0.5:
                    errs.append("clean source pose mismatch at frame %d: %.3fcm" % (ofi, mx))
    except Exception as e:  # noqa: BLE001
        errs.append("verify exception: %r" % (e,))
    out["errors"] = errs
    out["ok"] = not errs
    return out


def _create_clean_source(u: Any, plan: Dict[str, Any], clip: Dict[str, Any], bundle: Dict[str, Any],
                         ledger: Dict[str, Any], skeleton: Any, source_mesh: Any) -> Tuple[Any, Dict[str, Any]]:
    al = _al()
    src_pkg = plan["source_root"] + "/" + bundle["source"]["asset_name"]
    _assert_guard(src_pkg)
    if _asset_exists(src_pkg):
        raise RuntimeError("clean source target already exists: " + src_pkg)
    nframes = int(bundle["timing"]["source_frames"])
    fps_n, fps_d = bundle["timing"]["fps"]
    factory = unreal.AnimSequenceFactory()
    if not _set(factory, ["target_skeleton", "TargetSkeleton"], skeleton):
        raise RuntimeError("could not set AnimSequenceFactory.target_skeleton")
    _set(factory, ["preview_skeletal_mesh", "PreviewSkeletalMesh"], source_mesh)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    seq = tools.create_asset(bundle["source"]["asset_name"], plan["source_root"], unreal.AnimSequence, factory)
    if seq is None:
        raise RuntimeError("create_asset returned None for " + src_pkg)
    _record_created(ledger, "clean_source", src_pkg, clip["clip_id"])
    _refresh_registry([plan["source_root"]])
    ctrl = _get(seq, ["controller", "Controller"], None)
    if ctrl is None:
        raise RuntimeError("created AnimSequence has no controller")
    ctrl.open_bracket("ContactMotion clean source " + clip["clip_id"], False)
    try:
        ctrl.set_frame_rate(_make_frame_rate(int(fps_n), int(fps_d)), False)
        ctrl.set_number_of_frames(_make_frame_number(nframes), False)
        for bone in bundle["bones"]:
            bn = bone["name"]
            pos = [unreal.Vector(float(p[0]), float(p[1]), float(p[2])) for p in bone["positions"]]
            rot = [unreal.Quat(float(q[0]), float(q[1]), float(q[2]), float(q[3])) for q in bone["rotations"]]
            scl = [unreal.Vector(float(s[0]), float(s[1]), float(s[2])) for s in bone["scales"]]
            if not bool(ctrl.add_bone_curve(bn, False)):
                raise RuntimeError("add_bone_curve(%s) returned False" % bn)
            if not bool(ctrl.set_bone_track_keys(bn, pos, rot, scl, False)):
                raise RuntimeError("set_bone_track_keys(%s) returned False" % bn)
    finally:
        ctrl.close_bracket(False)
    for c in bundle["curves"]:
        keys = list(c.get("output_keys", []))
        if not keys:
            continue
        cname = c["name"]
        try:
            al.add_curve(seq, cname, unreal.RawCurveTrackTypes.RCT_FLOAT, False)
        except TypeError:
            al.add_curve(seq, cname)
        al.add_float_curve_keys(seq, cname, [float(k["time"]) for k in keys], [float(k["value"]) for k in keys])
    rf = bundle["source"]["root_flags"]
    al.set_root_motion_lock_type(seq, _root_lock(u, rf["root_motion_root_lock"]))
    al.set_is_root_motion_lock_forced(seq, bool(rf["force_root_lock"]))
    al.set_root_motion_enabled(seq, bool(rf["enable_root_motion"]))
    try:
        seq.modify()
    except Exception:
        pass
    if not _save_loaded(seq, src_pkg):
        raise RuntimeError("save clean source failed: " + src_pkg)
    _refresh_created(ledger, src_pkg)
    reloaded = _load_asset(src_pkg)
    verify = _verify_clean_source(bundle, reloaded if reloaded is not None else seq)
    rec = {"clip_id": clip["clip_id"], "clean_source_package": src_pkg, "saved": True, "verify": verify,
           "original_loaded_in_ue": False}
    ledger.setdefault("clean_sources", {})[clip["clip_id"]] = rec
    _save_ledger(ledger)
    if not verify["ok"]:
        raise RuntimeError("clean source verify failed: %s" % json.dumps(verify["errors"], ensure_ascii=False))
    return (reloaded if reloaded is not None else seq), rec


def _asset_data_for(pkg: str) -> Any:
    for fn in (lambda: unreal.EditorAssetLibrary.find_asset_data(_obj_path(pkg)),
               lambda: unreal.EditorAssetLibrary.find_asset_data(_pkg_root(pkg))):
        try:
            ad = fn()
            if ad is not None:
                return ad
        except Exception:
            pass
    raise RuntimeError("find_asset_data failed: " + pkg)


def _run_batch(u: Any, plan: Dict[str, Any], assets_data: List[Any], source_mesh: Any, target_mesh: Any, retargeter: Any) -> List[Dict[str, Any]]:
    inputs = unreal.IKRetargetBatchOperationInputs()
    fields = {
        "assets_to_retarget": (["assets_to_retarget", "assetsToRetarget"], assets_data),
        "source_mesh": (["source_mesh", "sourceMesh"], source_mesh),
        "target_mesh": (["target_mesh", "targetMesh"], target_mesh),
        "ik_retarget_asset": (["ik_retarget_asset", "ikRetargetAsset"], retargeter),
        "target_path": (["target_path", "targetPath"], plan["output_root"]),
        "prefix": (["prefix"], "CM_"),
    }
    missing = []
    for k, (names, val) in fields.items():
        if not _set(inputs, names, val):
            missing.append(k)
    if missing:
        raise RuntimeError("could not set IKRetargetBatchOperationInputs: %s" % missing)
    _set(inputs, ["suffix"], "")
    _set(inputs, ["search"], "")
    _set(inputs, ["replace"], "")
    _set(inputs, ["use_source_path", "b_use_source_path", "bUseSourcePath"], False)
    _set(inputs, ["include_referenced_assets", "b_include_referenced_assets", "bIncludeReferencedAssets"], False)
    _set(inputs, ["overwrite_existing_files", "b_overwrite_existing_files", "bOverwriteExistingFiles"], False)
    raw = unreal.IKRetargetBatchOperation.run_batch_retarget_with_results(inputs)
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


def _postprocess_and_verify(u: Any, plan: Dict[str, Any], clip: Dict[str, Any], bundle: Dict[str, Any],
                            seq: Any, out_pkg: str, ledger: Dict[str, Any], run_dir: pathlib.Path) -> Dict[str, Any]:
    al = _al()
    nframes = int(bundle["timing"]["source_frames"])
    fps = bundle["timing"]["fps"][0] / float(bundle["timing"]["fps"][1])
    exp_len = nframes / fps
    info: Dict[str, Any] = {"clip_id": clip["clip_id"], "out_pkg": out_pkg, "policy": clip["root_policy"]}
    length = float(seq.get_play_length())
    try:
        tr = al.extract_root_track_transform(seq, 0.0)
        loc = _get(tr, ["translation"], None)
        info["pre_root_first"] = [float(loc.x), float(loc.y), float(loc.z)] if loc is not None else None
    except Exception:
        info["pre_root_first"] = None
    try:
        al.remove_all_animation_notify_tracks(seq)
    except Exception as e:  # noqa: BLE001
        info["notify_clean_error"] = repr(e)
    al.remove_bone_animation(seq, "root", False, True)
    al.set_root_motion_lock_type(seq, _root_lock(u, "ZERO"))
    al.set_is_root_motion_lock_forced(seq, True)
    al.set_root_motion_enabled(seq, False)
    try:
        seq.modify()
    except Exception:
        pass
    if not _save_loaded(seq, out_pkg):
        raise RuntimeError("save postprocessed output failed: " + out_pkg)
    reloaded = _load_asset(out_pkg)
    seq2 = reloaded if reloaded is not None else seq
    errs: List[str] = []
    v: Dict[str, Any] = {"out_pkg": out_pkg, "policy": clip["root_policy"]}
    try:
        length = float(seq2.get_play_length())
        nf = int(al.get_num_frames(seq2))
        v["length_sec"] = round(length, 6)
        v["frames"] = nf
        if abs(length - exp_len) > 0.02:
            errs.append("length mismatch %s vs %s" % (length, exp_len))
        if nf != nframes:
            errs.append("frames mismatch %s vs %s" % (nf, nframes))
        v["root_motion_enabled"] = bool(al.is_root_motion_enabled(seq2))
        v["root_motion_lock_forced"] = bool(al.is_root_motion_lock_forced(seq2))
        v["root_motion_lock_type"] = str(al.get_root_motion_lock_type(seq2))
        if v["root_motion_enabled"] or not v["root_motion_lock_forced"] or "ZERO" not in v["root_motion_lock_type"].upper():
            errs.append("rootless flags not disabled/forced ZERO")
        try:
            nt = [str(x) for x in al.get_animation_notify_track_names(seq2)]
            ne = [str(x) for x in al.get_animation_notify_events(seq2)]
            v["notify_tracks_after"] = nt
            v["notify_events_after"] = ne
            if len(nt) > 1 or ne:
                errs.append("notify traces remain: tracks=%s events=%s" % (nt, ne))
        except Exception as e:  # noqa: BLE001
            errs.append("notify inspect failed: %r" % (e,))
        names = [str(x) for x in al.get_animation_curve_names(seq2, unreal.RawCurveTrackTypes.RCT_FLOAT)]
        exp_curves = [c["name"] for c in bundle["curves"]]
        v["curves_actual"] = names
        v["curves_expected"] = exp_curves
        if sorted(x.lower() for x in names) != sorted(x.lower() for x in exp_curves):
            errs.append("curve set mismatch after retarget")
        try:
            track_names = [str(x) for x in al.get_animation_track_names(seq2)]
            v["track_count"] = len(track_names)
            has_root = any(x.lower() == "root" for x in track_names)
            v["has_root_bone_track"] = has_root
            if has_root:
                errs.append("root bone track still present")
        except Exception:
            v["track_count"] = None
        sample_frames = sorted(set([0, nframes // 2, nframes]))
        bones = ["root", "pelvis", "head", "thigh_l", "calf_l", "foot_l", "ball_l",
                 "thigh_r", "calf_r", "foot_r", "ball_r", "hand_l", "hand_r"]
        v["pose_samples"] = []
        root_max = 0.0
        for fr in sample_frames:
            sp = _sample_pose(seq2, fr, bones)
            v["pose_samples"].append(sp)
            rp = sp["bones"].get("root") or [0.0, 0.0, 0.0]
            root_max = max(root_max, max(abs(x) for x in rp))
        v["root_pose_max_abs_cm"] = round(root_max, 5)
        if root_max > 0.05:
            errs.append("root pose not zero: %.4fcm" % root_max)
        # Sanity pose ranges (not exact PIE thresholds; real PIE verifier checks strict criteria)
        for sp in v["pose_samples"]:
            b = sp["bones"]
            if b.get("root") is None or b.get("pelvis") is None:
                errs.append("missing root/pelvis pose")
                continue
            rz = b["root"][2]
            pel = b["pelvis"][2] - rz
            if pel < 25.0 or pel > 110.0:
                errs.append("implausible pelvis height %.2f at frame %d" % (pel, sp["frame"]))
            for bn in ("calf_l", "calf_r"):
                if b.get(bn) and (b[bn][2] - rz) < -3.0:
                    errs.append("%s below root by %.2fcm at frame %d" % (bn, rz - b[bn][2], sp["frame"]))
    except Exception as e:  # noqa: BLE001
        errs.append("verify exception: %r" % (e,))
    v["errors"] = errs
    v["ok"] = not errs
    info["verify"] = v
    info["file"] = _record_asset_file(out_pkg)
    _write_json(run_dir / (clip["clip_id"] + ".verify.json"), info)
    if not v["ok"]:
        raise RuntimeError("output verify failed: %s" % json.dumps(errs, ensure_ascii=False))
    return info


def run_preflight(u: Any) -> Dict[str, Any]:
    plan = _load_plan()
    rep = _preflight(u, plan, "preflight")
    tag = time.strftime("%Y%m%d_%H%M%S")
    out = RUNS / ("preflight_%s.json" % tag)
    _write_json(out, rep)
    print("CM_PREFLIGHT ok=%s errors=%d report=%s" % (rep["ok"], len(rep["errors"]), out))
    if rep["errors"]:
        print("CM_PREFLIGHT_ERRORS", json.dumps(rep["errors"][:8], ensure_ascii=False))
    return rep


def run_apply(u: Any) -> Dict[str, Any]:
    plan = _load_plan()
    tag = time.strftime("%Y%m%d_%H%M%S")
    run_dir = RUNS / tag
    run_dir.mkdir(parents=True, exist_ok=True)
    ledger_path = run_dir / "ledger.json"
    pre = _preflight(u, plan, "apply")
    _write_json(run_dir / "preflight.json", pre)
    ledger: Dict[str, Any] = {"schema": 1, "kind": "contact_motion_apply_ledger", "run_id": tag,
                              "created_at": _now(), "updated_at": _now(), "mode": "apply",
                              "guarded_root": plan["guarded_root"], "created_assets": [],
                              "clean_sources": {}, "outputs": {}, "batches": [], "cleanup": {},
                              "errors": [], "ok": False, "_ledger_path": str(ledger_path)}
    _save_ledger(ledger, ledger_path)
    summary: Dict[str, Any] = {"schema": 1, "kind": "contact_motion_apply_summary", "run_id": tag,
                               "started": _now(), "preflight_ok": pre["ok"], "derived": {}, "outputs": {},
                               "failed": [], "ok": False, "ledger": str(ledger_path), "report_dir": str(run_dir)}
    if not pre["ok"]:
        summary["errors"] = pre["errors"]
        _write_json(run_dir / "summary.json", summary)
        print("CM_APPLY_ABORT preflight failed:", json.dumps(pre["errors"][:8], ensure_ascii=False))
        return summary
    try:
        # 1) isolated retarget chain assets
        summary["derived"]["ik_guard_cm"] = _make_ik_guard_cm(u, plan, ledger)
        print("CM_ASSET_OK IK_Guard_ContactMotion root_behavior=%s" % summary["derived"]["ik_guard_cm"]["root_behavior_after"])
        summary["derived"]["rtg_guard_cm"] = _make_rtg_guard_cm(u, plan, ledger)
        print("CM_ASSET_OK RTG_Guard_ContactMotion")
        summary["derived"]["abp_guard_cm"] = _make_abp_guard_cm(u, plan, ledger)
        print("CM_ASSET_OK ABP_Guard_ContactMotion class=%s" % summary["derived"]["abp_guard_cm"]["generated_class"])
        summary["derived"]["rtg_uefn_to_manny_cm"] = _make_rtg_uefn_cm(u, plan, ledger)
        print("CM_ASSET_OK RTG_UEFN_to_Manny_ContactMotion ops=%s" % summary["derived"]["rtg_uefn_to_manny_cm"]["enabled_ops"])
        _save_ledger(ledger, ledger_path)

        # 2) load support assets
        skeleton = _load_asset(plan["inputs"]["sk_uefn"])
        source_mesh = _load_asset(plan["inputs"]["skm_uefn"])
        target_mesh = _load_asset(plan["inputs"]["skm_manny"])
        clean_retargeter = _load_asset(plan["derived"]["rtg_uefn_to_manny_cm"])
        if skeleton is None or source_mesh is None or target_mesh is None or clean_retargeter is None:
            raise RuntimeError("support assets missing for clean retarget")

        # 3) create clean UEFN source AnimSequences from JSON bundles
        bundles: Dict[str, Dict[str, Any]] = {}
        clean_seqs: Dict[str, Any] = {}
        for clip in plan["clips"]:
            errs: List[str] = []
            b = _load_bundle(clip, errs)
            if b is None:
                raise RuntimeError("bundle load failed: %s" % errs)
            bundles[clip["clip_id"]] = b
            seq, rec = _create_clean_source(u, plan, clip, b, ledger, skeleton, source_mesh)
            clean_seqs[clip["clip_id"]] = seq
            summary["outputs"].setdefault(clip["clip_id"], {})["clean_source"] = rec
            print("CM_SOURCE_OK %s pkg=%s frames=%s" % (clip["clip_id"], rec["clean_source_package"], rec["verify"].get("frames")))

        # 4) retarget in batches <= 2 using clean retargeter
        todo = list(plan["clips"])
        for bi in range(0, len(todo), 2):
            chunk = todo[bi:bi + 2]
            bdata = []
            for clip in chunk:
                src_pkg = plan["source_root"] + "/" + bundles[clip["clip_id"]]["source"]["asset_name"]
                bdata.append((clip, _asset_data_for(src_pkg)))
            rec_batch = {"chunk": [c["clip_id"] for c, _ in bdata], "results": [], "error": None}
            results: List[Dict[str, Any]] = []
            try:
                results = _run_batch(u, plan, [ad for _, ad in bdata], source_mesh, target_mesh, clean_retargeter)
            except Exception as e:  # noqa: BLE001
                rec_batch["error"] = repr(e)
                ledger["errors"].append("batch %d: %r" % (bi // 2, e))
                for clip, ad in bdata:
                    try:
                        results.extend(_run_batch(u, plan, [ad], source_mesh, target_mesh, clean_retargeter))
                    except Exception as e2:  # noqa: BLE001
                        ledger["errors"].append("%s singleton batch: %r" % (clip["clip_id"], e2))
            rec_batch["results"] = results
            ledger["batches"].append(rec_batch)
            _save_ledger(ledger, ledger_path)
        _refresh_registry([plan["output_root"]])

        # 5) postprocess + verify outputs, cleanup temp sources
        for clip in plan["clips"]:
            cid = clip["clip_id"]
            b = bundles[cid]
            out_pkg = plan["output_root"] + "/" + clip["output_asset_name"]
            src_pkg = plan["source_root"] + "/" + b["source"]["asset_name"]
            _assert_guard(out_pkg)
            if not _asset_exists(out_pkg):
                raise RuntimeError("retarget output missing: " + out_pkg)
            _record_created(ledger, "output_anim", out_pkg, cid)
            seq = _load_asset(out_pkg)
            if seq is None or _class_name(seq) != "AnimSequence":
                raise RuntimeError("output not loadable as AnimSequence: " + out_pkg)
            info = _postprocess_and_verify(u, plan, clip, b, seq, out_pkg, ledger, run_dir)
            _refresh_created(ledger, out_pkg)
            summary["outputs"].setdefault(cid, {}).update({
                "status": "verified", "output_package": out_pkg, "verify": info["verify"],
                "file": info["file"], "policy": clip["root_policy"]})
            ledger["outputs"][cid] = summary["outputs"][cid]
            _save_ledger(ledger, ledger_path)
            print("CM_OUTPUT_OK %s pkg=%s frames=%s" % (cid, out_pkg, info["verify"].get("frames")))
            if _asset_exists(src_pkg):
                if not _delete_asset(src_pkg):
                    raise RuntimeError("could not delete temp clean source: " + src_pkg)
                ledger["cleanup"][src_pkg] = {"deleted": not _asset_exists(src_pkg), "at": _now()}
                _save_ledger(ledger, ledger_path)

        ledger["ok"] = True
        summary["ok"] = True
        summary["finished"] = _now()
        _save_ledger(ledger, ledger_path)
        _write_json(run_dir / "summary.json", summary)
        print("CM_APPLY_OK run_id=%s assets=%d" % (tag, len(ledger["created_assets"])))
        return summary
    except Exception as e:  # noqa: BLE001
        summary["failed"].append({"error": repr(e), "traceback": traceback.format_exc()})
        summary["errors"] = [repr(e)]
        ledger["errors"].append(repr(e))
        # rollback owned assets created this run (only under guarded root)
        deleted = []
        for rec in reversed(list(ledger["created_assets"])):
            pkg = rec.get("package", "")
            if rec.get("owned") and _pkg_root(pkg).startswith(ALLOWED_ROOT) and _asset_exists(pkg):
                try:
                    if _delete_asset(pkg):
                        deleted.append(pkg)
                except Exception as de:
                    ledger["errors"].append("cleanup delete failed %s: %r" % (pkg, de))
        ledger["cleanup"]["failed_run_deleted"] = deleted
        _save_ledger(ledger, ledger_path)
        _write_json(run_dir / "summary.json", summary)
        print("CM_APPLY_FAILED", json.dumps(summary["errors"], ensure_ascii=False))
        return summary


def run_verify(u: Any) -> Dict[str, Any]:
    plan = _load_plan()
    pre = _preflight(u, plan, "verify")
    tag = time.strftime("%Y%m%d_%H%M%S")
    out = RUNS / ("verify_%s.json" % tag)
    report: Dict[str, Any] = {"schema": 1, "kind": "contact_motion_verify", "generated_at": _now(),
                              "ok": False, "preflight": pre, "details": {}, "errors": list(pre["errors"])}
    if pre["ok"]:
        try:
            ik = _load_asset(plan["derived"]["ik_guard_cm"])
            st = unreal.IKRigSolverToolset.get_full_body_ik_solver_settings(ik, int(plan["settings"]["ik_guard_cm"]["solver_index"]))
            rb = str(_get(st, ["root_behavior", "RootBehavior"], None))
            report["details"]["ik_guard_cm_root_behavior"] = rb
            if "PIN_TO_INPUT" not in rb.upper() and "PINTOINPUT" not in rb.upper():
                report["errors"].append("IK_Guard_ContactMotion root_behavior not PinToInput: %s" % rb)
            rtg = _load_asset(plan["derived"]["rtg_guard_cm"])
            ctrl = unreal.IKRetargeterController.get_controller(rtg)
            got = ctrl.get_ik_rig(_retarget_st(u, "TARGET"))
            got_path = got.get_path_name() if got is not None else ""
            report["details"]["rtg_guard_cm_target_ik_rig"] = got_path
            if _pkg_root(got_path) != _pkg_root(plan["derived"]["ik_guard_cm"]):
                report["errors"].append("RTG_Guard_ContactMotion target IK rig mismatch")
            abp = _load_asset(plan["derived"]["abp_guard_cm"])
            nodes = list(unreal.AnimationLibrary.get_nodes_of_class(abp, _retarget_node_class()) or [])
            if len(nodes) != 1:
                report["errors"].append("ABP_Guard_ContactMotion node count %d" % len(nodes))
            else:
                st2 = nodes[0].get_editor_property("node")
                rtg2 = _get(st2, ["ik_retargeter_asset", "IKRetargeterAsset"], None)
                p2 = rtg2.get_path_name() if rtg2 is not None else ""
                report["details"]["abp_guard_cm_retargeter"] = p2
                if _pkg_root(p2) != _pkg_root(plan["derived"]["rtg_guard_cm"]):
                    report["errors"].append("ABP_Guard_ContactMotion retargeter mismatch")
            rtg_u = _load_asset(plan["derived"]["rtg_uefn_to_manny_cm"])
            cu = unreal.IKRetargeterController.get_controller(rtg_u)
            ops = _op_summary(cu)
            report["details"]["rtg_uefn_to_manny_cm_ops"] = ops
            enabled = sorted(x["name"] for x in ops if x["enabled"])
            if set(enabled) != set(plan["settings"]["rtg_uefn_to_manny_cm"]["keep_ops"]):
                report["errors"].append("clean retargeter enabled ops mismatch: %r" % enabled)
            for clip in plan["clips"]:
                pkg = plan["output_root"] + "/" + clip["output_asset_name"]
                seq = _load_asset(pkg)
                if seq is None:
                    report["errors"].append("missing output anim " + pkg)
                    continue
                errs: List[str] = []
                b = _load_bundle(clip, errs)
                if b is None:
                    report["errors"].extend(errs)
                    continue
                al = _al()
                nframes = int(b["timing"]["source_frames"])
                fps = b["timing"]["fps"][0] / float(b["timing"]["fps"][1])
                v = {"length_sec": round(float(seq.get_play_length()), 6), "frames": int(al.get_num_frames(seq)),
                     "root_motion_enabled": bool(al.is_root_motion_enabled(seq)),
                     "root_motion_lock_forced": bool(al.is_root_motion_lock_forced(seq)),
                     "root_motion_lock_type": str(al.get_root_motion_lock_type(seq)),
                     "curves": [str(x) for x in al.get_animation_curve_names(seq, unreal.RawCurveTrackTypes.RCT_FLOAT)]}
                if abs(float(seq.get_play_length()) - nframes / fps) > 0.02:
                    report["errors"].append("%s length mismatch" % clip["clip_id"])
                if v["root_motion_enabled"] or not v["root_motion_lock_forced"] or "ZERO" not in v["root_motion_lock_type"].upper():
                    report["errors"].append("%s root flags not rootless ZERO" % clip["clip_id"])
                exp_curves = [c["name"] for c in b["curves"]]
                if sorted(x.lower() for x in v["curves"]) != sorted(x.lower() for x in exp_curves):
                    report["errors"].append("%s curve set mismatch" % clip["clip_id"])
                report["details"].setdefault("outputs", {})[clip["clip_id"]] = v
            for clip in plan["clips"]:
                src_pkg = plan["source_root"] + "/" + clip["source_asset_name"]
                if _asset_exists(src_pkg):
                    report["errors"].append("temp clean source still exists: " + src_pkg)
        except Exception as e:  # noqa: BLE001
            report["errors"].append("verify exception: %r" % (e,))
    report["ok"] = not report["errors"]
    _write_json(out, report)
    print("CM_VERIFY ok=%s errors=%d report=%s" % (report["ok"], len(report["errors"]), out))
    return report


def run_rollback(u: Any) -> Dict[str, Any]:
    plan = _load_plan()
    if _pie_running():
        raise RuntimeError("PIE is running; refusing rollback")
    ledger_env = os.environ.get("CM_LEDGER", "").strip()
    if ledger_env:
        ledger_path = pathlib.Path(ledger_env)
    else:
        cands = sorted(RUNS.glob("*/ledger.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not cands:
            raise RuntimeError("no ledger found under Stage/Animation/ContactMotion/Runs")
        ledger_path = cands[0]
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    force = os.environ.get("CM_FORCE_ROLLBACK", "0").strip() in ("1", "true", "True")
    report = {"schema": 1, "kind": "contact_motion_rollback", "generated_at": _now(),
              "ledger": str(ledger_path), "ok": False, "deleted": [], "skipped": [], "errors": []}
    # hash protection for owned assets recorded after apply
    for rec in ledger.get("created_assets", []):
        pkg = rec.get("package", "")
        if not rec.get("owned") or not _pkg_root(pkg).startswith(ALLOWED_ROOT):
            report["skipped"].append({"package": pkg, "reason": "not_owned_or_outside_guard"})
            continue
        if not _asset_exists(pkg):
            report["skipped"].append({"package": pkg, "reason": "absent"})
            continue
        fi = _record_asset_file(pkg)
        if rec.get("sha256") and fi.get("sha256") and rec["sha256"] != fi["sha256"] and not force:
            report["errors"].append("hash mismatch after apply for %s; refusing (set CM_FORCE_ROLLBACK=1 to override)" % pkg)
            continue
        if _delete_asset(pkg):
            report["deleted"].append(pkg)
        else:
            report["errors"].append("delete failed: " + pkg)
    report["remaining_derived"] = {k: _asset_exists(v) for k, v in plan["derived"].items() if not k.endswith("_class")}
    report["ok"] = not report["errors"] and not any(report["remaining_derived"].values())
    out = ledger_path.parent / "rollback_report.json"
    _write_json(out, report)
    print("CM_ROLLBACK ok=%s deleted=%d errors=%d report=%s" % (report["ok"], len(report["deleted"]), len(report["errors"]), out))
    return report


def run(mode: Optional[str] = None) -> Dict[str, Any]:
    mode = (mode or os.environ.get("CM_MODE", "preflight")).strip().lower()
    if mode == "preflight":
        return run_preflight(unreal)
    if mode == "apply":
        return run_apply(unreal)
    if mode == "verify":
        return run_verify(unreal)
    if mode == "rollback":
        return run_rollback(unreal)
    raise RuntimeError("unknown CM_MODE: " + mode)


if __name__ == "__main__":
    run()
