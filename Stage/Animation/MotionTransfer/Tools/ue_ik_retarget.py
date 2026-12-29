#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MotionTransfer resident-editor UE 5.9 Python tool.

Runs ONLY inside the already-open resident ThreeBody UE editor (for example via
the official MCP Python execution). It never starts/stops the editor or PIE,
never compiles C++, never edits project source/config, and never calls MCP
itself. Default mode is a read-only probe; --apply style writes happen only when
MOTION_TRANSFER_MODE=apply or when run_apply() is called explicitly.

Pipeline (apply):
  1. Verify installed staged assets/hashes from Selection/manifest.json.
  2. Prepare a retargeter under /Game/Guard/MotionTransfer/Rigs by duplicating
     Epic's RTG_UEFN_to_UE5_Mannequin and re-pointing it at the project's
     IK_SKM_Manny_Simple (or IK_Guard for the direct-guard evaluation), then
     validate via IKRetargeterController.validate_retargeter and disable ops
     that cannot run (e.g. Run IK Rig when the project target IK Rig has no
     solver). Fallback: rebuild a default-ops retargeter with exact chain map
     and auto-aligned target pose.
  3. Create minimal AnimNotify Blueprint stubs at the exact /Game paths
     referenced by Tier A clips so source animations load without copying the
     GASP Blueprint/audio/MetaSound chain.
  4. For each selected clip (pilot by default): verify installed temp copy,
     load as AnimSequence (Tier B preflight gate; failures are skipped with
     fallback), strip notify tracks and save the sanitized temp source.
  5. Run official UIKRetargetBatchOperation.run_batch_retarget_with_results in
     small batches (default 4). On batch exception/short result, fall back to
     singleton batches. Per-asset status is recorded.
  6. Post-process every output sequence: capture source root motion, strip
     notify tracks, remove the root bone track, disable root motion, force root
     lock to ZERO, save. Then sample COMPRESSED (fallback RAW) AnimPose frames
     to extract root/pelvis/foot heights, contact curves/phases and speeds.
  7. Clean up temporary source copies + stubs (unless keep_temp), write a
     ledger + motion report under Saved/MotionTransfer/. run_rollback(run_id)
     deletes only ledger-recorded created assets.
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
from typing import Any, Dict, List, Optional, Tuple

try:  # only present inside the Unreal Editor Python environment
    import unreal  # type: ignore
except Exception:  # pragma: no cover - offline import for syntax/static checks
    unreal = None  # type: ignore

STAGE_DIR = pathlib.Path(r"E:/Projects/ThreeBody/Stage/Animation/MotionTransfer")
REPO_DIR = STAGE_DIR.parents[2]
PROJECT_CONTENT = REPO_DIR / "Content"
MANIFEST_PATH = STAGE_DIR / "Selection" / "manifest.json"
SAVED_ROOT = REPO_DIR / "Saved" / "MotionTransfer"
REPORTS_ROOT = SAVED_ROOT / "Reports"
RUNS_ROOT = SAVED_ROOT / "Runs"

BONES = ["root", "pelvis", "foot_l", "foot_r", "ball_l", "ball_r"]
CURVES = ["contact_l", "contact_r", "movedata_speed", "phase", "enable_warping"]
TEMP_SOURCE_ROOTS = ("/Game/Characters/UEFN_Mannequin/Animations/",)
STUB_ROOT = "/Game/Blueprints/AnimNotifies"


# --------------------------------------------------------------------------- utils
def _now_stamp() -> str:
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def _utc_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _log(msg: str) -> None:
    line = "MotionTransfer: " + msg
    try:
        if unreal is not None:
            unreal.log(line)
    except Exception:
        pass
    print(line)


def _warn(msg: str) -> None:
    line = "MotionTransfer: " + msg
    try:
        if unreal is not None:
            unreal.log_warning(line)
    except Exception:
        pass
    print(line)


def _err(msg: str) -> None:
    line = "MotionTransfer: " + msg
    try:
        if unreal is not None:
            unreal.log_error(line)
    except Exception:
        pass
    print(line)


def _sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_rel(rel: str) -> pathlib.Path:
    p = pathlib.PurePosixPath(rel)
    if p.is_absolute() or ".." in p.parts or not p.parts:
        raise ValueError(f"unsafe relative path: {rel}")
    return pathlib.Path(*p.parts)


def _write_json(path: pathlib.Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _obj_path(pkg: str) -> str:
    pkg = pkg.strip()
    if "." in pkg.rsplit("/", 1)[-1]:
        return pkg
    return pkg + "." + pkg.rsplit("/", 1)[-1]


def _asset_exists(pkg: str) -> bool:
    if unreal is None:
        return False
    try:
        return bool(unreal.EditorAssetLibrary.does_asset_exist(_obj_path(pkg)))
    except Exception:
        try:
            return bool(unreal.EditorAssetLibrary.does_asset_exist(pkg))
        except Exception:
            return False


def _load_asset(pkg: str) -> Any:
    if unreal is None:
        raise RuntimeError("unreal module unavailable (must run inside UE editor)")
    last = None
    for fn in (lambda: unreal.load_asset(_obj_path(pkg)), lambda: unreal.EditorAssetLibrary.load_asset(pkg)):
        try:
            a = fn()
            if a is not None:
                return a
        except Exception as e:  # noqa: BLE001
            last = e
    if last:
        raise last
    return None


def _save_loaded(asset: Any) -> bool:
    try:
        return bool(unreal.EditorAssetLibrary.save_loaded_asset(asset, False))
    except TypeError:
        try:
            return bool(unreal.EditorAssetLibrary.save_loaded_asset(asset))
        except Exception:
            return False
    except Exception:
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


def _enum(type_name: str, *member_names: str) -> Any:
    t = getattr(unreal, type_name, None)
    if t is None:
        raise RuntimeError(f"unreal.{type_name} missing")
    for m in member_names:
        if hasattr(t, m):
            return getattr(t, m)
    raise RuntimeError(f"unreal.{type_name} has none of {member_names}")


def _class_name(obj: Any) -> str:
    try:
        return str(obj.get_class().get_name())
    except Exception:
        try:
            return str(obj.get_editor_property("class").get_name())
        except Exception:
            return ""


def _vec3(v: Any) -> Tuple[float, float, float]:
    try:
        return (float(v.x), float(v.y), float(v.z))
    except Exception:
        try:
            return (float(v[0]), float(v[1]), float(v[2]))
        except Exception:
            return (0.0, 0.0, 0.0)


def _dist2(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2)


def _dist3(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _ensure_dir(pkg_dir: str) -> bool:
    try:
        return bool(unreal.EditorAssetLibrary.make_directory(pkg_dir))
    except Exception as e:  # noqa: BLE001
        _warn(f"make_directory({pkg_dir}) failed: {e!r}")
        return False


def _refresh_asset_registry(paths: Optional[List[str]] = None) -> bool:
    """Make files copied into Content while the editor is running visible to the AssetRegistry."""
    if unreal is None:
        return False
    paths = paths or [
        "/Game/Characters/UEFN_Mannequin",
        "/Game/Characters/UE5_Mannequins",
        "/Game/Misc",
        "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes",
        "/Game/Guard/Characters/Guard",
        "/Game/Guard/Blueprints",
        "/Game/Guard/MotionTransfer",
        "/Game/Blueprints/AnimNotifies",
    ]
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
    except Exception as e:  # noqa: BLE001
        _warn(f"asset registry refresh failed: {e!r}")
        return False


def _manifest() -> Dict[str, Any]:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def _manifest_sha() -> str:
    return _sha256_file(MANIFEST_PATH)


def _clip_by_id(manifest: Dict[str, Any], clip_id: str) -> Optional[Dict[str, Any]]:
    for c in manifest.get("clips", []):
        if c.get("id") == clip_id:
            return c
    return None


def _clip_by_pkg(manifest: Dict[str, Any], pkg: str) -> Optional[Dict[str, Any]]:
    for c in manifest.get("clips", []):
        if c.get("package") == pkg:
            return c
    return None


def _selected_clips(manifest: Dict[str, Any], scope: str, only_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    clips = manifest.get("clips", [])
    if only_ids:
        want = set(only_ids)
        return [c for c in clips if c["id"] in want]
    if scope == "pilot":
        return [c for c in clips if c.get("pilot")]
    if scope == "expansion":
        return [c for c in clips if not c.get("pilot")]
    if scope == "all":
        return list(clips)
    raise ValueError(f"unknown scope: {scope}")


def _target_cfg(manifest: Dict[str, Any], target_mode: str) -> Dict[str, Any]:
    t = manifest["target"]
    if target_mode == "manny":
        return {
            "mode": "manny",
            "source_mesh": t["source_mesh"],
            "source_ik_rig": t["source_ik_rig"],
            "retargeter_template": t["retargeter_template"],
            "target_mesh": t["target_mesh"],
            "target_ik_rig": t["target_ik_rig"],
            "target_skeleton": t["target_skeleton"],
            "output_root": t["output_root"],
            "retargeter_output": t["retargeter_output"],
        }
    if target_mode == "guard":
        g = t["guard_eval"]
        return {
            "mode": "guard",
            "source_mesh": t["source_mesh"],
            "source_ik_rig": t["source_ik_rig"],
            "retargeter_template": t["retargeter_template"],
            "target_mesh": g["target_mesh"],
            "target_ik_rig": g["target_ik_rig"],
            "target_skeleton": g["target_skeleton"],
            "output_root": g["output_root"],
            "retargeter_output": g["retargeter_output"],
        }
    raise ValueError(f"unknown target mode: {target_mode}")


def _tier_filter(clips: List[Dict[str, Any]], tiers: Optional[str]) -> List[Dict[str, Any]]:
    if not tiers or tiers.upper() == "AB":
        return clips
    allow = set(tiers.upper())
    return [c for c in clips if c.get("tier") in allow]


# --------------------------------------------------------------------------- probe
def run_probe(manifest_path: Optional[pathlib.Path] = None, out_dir: Optional[pathlib.Path] = None) -> Dict[str, Any]:
    """Read-only preflight: checks classes, assets, skeletons, IK rigs, chain maps, installed files."""
    if unreal is None:
        raise RuntimeError("run_probe must run inside the Unreal Editor Python environment")
    manifest = json.loads((manifest_path or MANIFEST_PATH).read_text(encoding="utf-8"))
    stamp = _now_stamp()
    report_dir = out_dir or (REPORTS_ROOT / f"{stamp}_probe")
    report_dir.mkdir(parents=True, exist_ok=True)
    registry_ok = _refresh_asset_registry()
    report: Dict[str, Any] = {
        "kind": "probe",
        "utc": _utc_iso(),
        "manifest_sha256": _sha256_file(manifest_path or MANIFEST_PATH),
        "checks": {"asset_registry_refresh": registry_ok},
        "assets": {},
        "clips": [],
        "ok": True,
        "errors": [],
        "warnings": [] if registry_ok else ["asset registry refresh returned false; newly copied Content files may not be registered"],
    }
    errors: List[str] = report["errors"]
    warnings: List[str] = report["warnings"]

    required_classes = [
        "IKRigController", "IKRetargeterController", "IKRetargetBatchOperation",
        "AnimationBlueprintLibrary", "AnimPoseExtensions", "EditorAssetLibrary",
        "AssetToolsHelpers", "BlueprintFactory", "IKRetargetFactory",
    ]
    for name in required_classes:
        ok = hasattr(unreal, name)
        report["checks"][f"class_{name}"] = ok
        if not ok:
            errors.append(f"missing unreal.{name}")
    batch_cls = getattr(unreal, "IKRetargetBatchOperation", None)
    report["checks"]["fn_run_batch_retarget_with_results"] = bool(batch_cls and hasattr(batch_cls, "run_batch_retarget_with_results"))
    report["checks"]["fn_run_batch_retarget"] = bool(batch_cls and hasattr(batch_cls, "run_batch_retarget"))
    if not (report["checks"]["fn_run_batch_retarget_with_results"] or report["checks"]["fn_run_batch_retarget"]):
        errors.append("IKRetargetBatchOperation batch function missing")
    for enum_name in ("IKRetargetBatchAssetStatus", "RetargetSourceOrTarget", "AutoMapChainType",
                      "RetargetAutoAlignMethod", "RootMotionRootLock", "AnimDataEvalType", "AnimPoseSpaces"):
        report["checks"][f"enum_{enum_name}"] = hasattr(unreal, enum_name)
        if not hasattr(unreal, enum_name):
            warnings.append(f"unreal.{enum_name} missing")

    tcfg = _target_cfg(manifest, "manny")
    pkg_to_check = {
        "source_mesh": tcfg["source_mesh"],
        "source_ik_rig": tcfg["source_ik_rig"],
        "retargeter_template": tcfg["retargeter_template"],
        "template_target_ik_rig": "/Game/Characters/UE5_Mannequins/Rigs/IK_UE5_Mannequin_Retarget",
        "target_mesh": tcfg["target_mesh"],
        "target_ik_rig": tcfg["target_ik_rig"],
        "target_skeleton": tcfg["target_skeleton"],
        "guard_mesh": manifest["target"]["guard_eval"]["target_mesh"],
        "guard_ik_rig": manifest["target"]["guard_eval"]["target_ik_rig"],
        "guard_skeleton": manifest["target"]["guard_eval"]["target_skeleton"],
        "guard_rtg": "/Game/Guard/Characters/Guard/RTG_Guard",
        "abp_guard": "/Game/Guard/Blueprints/ABP_Guard",
    }
    loaded: Dict[str, Any] = {}
    for key, pkg in pkg_to_check.items():
        exists = _asset_exists(pkg)
        rec: Dict[str, Any] = {"package": pkg, "exists": exists}
        if exists:
            try:
                obj = _load_asset(pkg)
                loaded[key] = obj
                rec["class"] = _class_name(obj)
                if key in ("source_mesh", "target_mesh", "guard_mesh"):
                    sk = _get(obj, ["skeleton"])
                    rec["skeleton"] = sk.get_path_name() if sk else None
                if key in ("target_skeleton", "guard_skeleton"):
                    try:
                        pose = unreal.AnimPoseExtensions.get_reference_pose(obj)
                        bones = list(unreal.AnimPoseExtensions.get_bone_names(pose))
                        rec["bone_count"] = len(bones)
                        rec["has_required_bones"] = all(b in bones for b in ("root", "pelvis", "foot_l", "foot_r"))
                        rec["has_ball_bones"] = all(b in bones for b in ("ball_l", "ball_r"))
                        rec["has_upper_bones"] = all(b in bones for b in ("spine_03", "head", "hand_l", "hand_r"))
                    except Exception as e:  # noqa: BLE001
                        rec["bone_error"] = repr(e)
            except Exception as e:  # noqa: BLE001
                rec["load_error"] = repr(e)
        else:
            errors.append(f"asset missing: {pkg} ({key})")
        report["assets"][key] = rec

    # IK rig compatibility + chains.
    try:
        src_mesh = loaded.get("source_mesh")
        tgt_mesh = loaded.get("target_mesh")
        src_ik = loaded.get("source_ik_rig")
        tgt_ik = loaded.get("target_ik_rig")
        if src_mesh and src_ik:
            c = unreal.IKRigController.get_controller(src_ik)
            report["checks"]["source_ik_compatible"] = bool(c.is_skeletal_mesh_compatible(src_mesh))
            try:
                chains = c.get_retarget_chains()
                report["assets"]["source_ik_chains"] = [str(_get(ch, ["chain_name", "chainName"])) for ch in chains]
            except Exception as e:  # noqa: BLE001
                warnings.append(f"source get_retarget_chains unavailable: {e!r}")
        if tgt_mesh and tgt_ik:
            c = unreal.IKRigController.get_controller(tgt_ik)
            report["checks"]["target_ik_compatible"] = bool(c.is_skeletal_mesh_compatible(tgt_mesh))
            try:
                chains = c.get_retarget_chains()
                report["assets"]["target_ik_chains"] = [str(_get(ch, ["chain_name", "chainName"])) for ch in chains]
            except Exception as e:  # noqa: BLE001
                warnings.append(f"target get_retarget_chains unavailable: {e!r}")
    except Exception as e:  # noqa: BLE001
        warnings.append(f"ik rig check error: {e!r}")

    # Template retargeter validation with project target mesh (read-only; no asset change).
    try:
        rtg = loaded.get("retargeter_template")
        if rtg and loaded.get("source_mesh") and loaded.get("target_mesh"):
            ctrl = unreal.IKRetargeterController.get_controller(rtg)
            rep = ctrl.validate_retargeter(loaded["source_mesh"], loaded["target_mesh"])
            report["assets"]["template_validation"] = {
                "is_ready": bool(_get(rep, ["is_ready", "b_is_ready"], False)),
                "ops_that_cannot_run": [str(x) for x in (_get(rep, ["ops_that_cannot_run"], []) or [])],
                "errors": [str(x) for x in (_get(rep, ["errors"], []) or [])],
                "warnings": [str(x) for x in (_get(rep, ["warnings"], []) or [])],
            }
            try:
                cmap = ctrl.get_chain_map()
                report["assets"]["template_chain_map"] = {str(k): str(v) for k, v in dict(cmap).items()}
            except Exception as e:  # noqa: BLE001
                warnings.append(f"template get_chain_map failed: {e!r}")
            try:
                src_rig = ctrl.get_ik_rig(_enum("RetargetSourceOrTarget", "SOURCE"))
                tgt_rig = ctrl.get_ik_rig(_enum("RetargetSourceOrTarget", "TARGET"))
                report["assets"]["template_ik_rigs"] = {
                    "source": src_rig.get_path_name() if src_rig else None,
                    "target": tgt_rig.get_path_name() if tgt_rig else None,
                }
            except Exception as e:  # noqa: BLE001
                warnings.append(f"template get_ik_rig failed: {e!r}")
    except Exception as e:  # noqa: BLE001
        warnings.append(f"template validation error: {e!r}")

    # Installed temp source files and outputs status.
    installed = 0
    missing = 0
    for c in manifest["clips"]:
        f = PROJECT_CONTENT / _safe_rel(c["staged_rel"])
        exists = f.exists()
        sha_ok = bool(exists and _sha256_file(f) == c["sha256"])
        out_exists = _asset_exists(c["output_package"])
        rec = {
            "id": c["id"], "tier": c["tier"], "pilot": c["pilot"],
            "installed": exists, "installed_sha_ok": sha_ok,
            "output_exists": out_exists,
            "notify_stubs": c.get("stub_blueprints", []),
        }
        report["clips"].append(rec)
        if exists and sha_ok:
            installed += 1
        else:
            missing += 1
    report["checks"]["installed_clips"] = installed
    report["checks"]["missing_or_mismatched_clips"] = missing
    if missing:
        warnings.append(f"{missing} selected clips are not installed in Content yet (run install_assets.py --apply before apply mode)")
    report["ok"] = not errors
    _write_json(report_dir / "probe.json", report)
    report["report_dir"] = str(report_dir)
    _log(f"probe ok={report['ok']} errors={len(errors)} warnings={len(warnings)} report={report_dir}")
    return report


# --------------------------------------------------------------------------- retargeter setup
def _validation_dict(rep: Any) -> Dict[str, Any]:
    return {
        "is_ready": bool(_get(rep, ["is_ready", "b_is_ready"], False)),
        "ops_that_cannot_run": [str(x) for x in (_get(rep, ["ops_that_cannot_run"], []) or [])],
        "errors": [str(x) for x in (_get(rep, ["errors"], []) or [])],
        "warnings": [str(x) for x in (_get(rep, ["warnings"], []) or [])],
    }


def _disable_failing_ops(ctrl: Any, ops: List[str]) -> List[Dict[str, Any]]:
    disabled: List[Dict[str, Any]] = []
    if not ops:
        return disabled
    try:
        n = int(ctrl.get_num_retarget_ops())
    except Exception:
        return disabled
    for i in range(n):
        try:
            name = str(ctrl.get_op_name(i))
        except Exception:
            continue
        if name in ops:
            try:
                ctrl.set_retarget_op_enabled(i, False)
                disabled.append({"index": i, "name": name})
            except Exception as e:  # noqa: BLE001
                _warn(f"could not disable op {name}: {e!r}")
    return disabled


def _configure_retargeter(ctrl: Any, tcfg: Dict[str, Any], src_mesh: Any, tgt_mesh: Any, src_ik: Any, tgt_ik: Any) -> Dict[str, Any]:
    src_side = _enum("RetargetSourceOrTarget", "SOURCE")
    tgt_side = _enum("RetargetSourceOrTarget", "TARGET")
    ctrl.set_ik_rig(src_side, src_ik)
    ctrl.set_ik_rig(tgt_side, tgt_ik)
    try:
        ctrl.assign_ik_rig_to_all_ops(tgt_side, tgt_ik)
    except Exception as e:  # noqa: BLE001
        _warn(f"assign_ik_rig_to_all_ops failed: {e!r}")
    ctrl.set_preview_mesh(src_side, src_mesh)
    ctrl.set_preview_mesh(tgt_side, tgt_mesh)
    # Fill unmapped target chains only; keep GASP's exact chain mapping.
    try:
        ctrl.auto_map_chains(_enum("AutoMapChainType", "EXACT"), False)
    except Exception as e:  # noqa: BLE001
        _warn(f"auto_map_chains(exact,false) failed: {e!r}")
    rep = ctrl.validate_retargeter(src_mesh, tgt_mesh)
    v = _validation_dict(rep)
    disabled = _disable_failing_ops(ctrl, v["ops_that_cannot_run"])
    if disabled:
        rep = ctrl.validate_retargeter(src_mesh, tgt_mesh)
        v = _validation_dict(rep)
    chain_map = {}
    try:
        chain_map = {str(k): str(vv) for k, vv in dict(ctrl.get_chain_map()).items()}
    except Exception as e:  # noqa: BLE001
        _warn(f"get_chain_map failed: {e!r}")
    return {"validation": v, "ops_disabled": disabled, "chain_map": chain_map}


def _rebuild_default_retargeter(ctrl: Any, tcfg: Dict[str, Any], src_mesh: Any, tgt_mesh: Any, src_ik: Any, tgt_ik: Any) -> Dict[str, Any]:
    src_side = _enum("RetargetSourceOrTarget", "SOURCE")
    tgt_side = _enum("RetargetSourceOrTarget", "TARGET")
    ctrl.remove_all_ops()
    ctrl.set_ik_rig(src_side, src_ik)
    ctrl.set_ik_rig(tgt_side, tgt_ik)
    ctrl.set_preview_mesh(src_side, src_mesh)
    ctrl.set_preview_mesh(tgt_side, tgt_mesh)
    ctrl.add_default_ops()
    ctrl.auto_map_chains(_enum("AutoMapChainType", "EXACT"), True)
    try:
        ctrl.auto_align_all_bones(tgt_side, _enum("RetargetAutoAlignMethod", "CHAIN_TO_CHAIN"))
    except Exception as e:  # noqa: BLE001
        _warn(f"auto_align_all_bones failed: {e!r}")
    rep = ctrl.validate_retargeter(src_mesh, tgt_mesh)
    v = _validation_dict(rep)
    disabled = _disable_failing_ops(ctrl, v["ops_that_cannot_run"])
    if disabled:
        rep = ctrl.validate_retargeter(src_mesh, tgt_mesh)
        v = _validation_dict(rep)
    chain_map = {}
    try:
        chain_map = {str(k): str(vv) for k, vv in dict(ctrl.get_chain_map()).items()}
    except Exception as e:  # noqa: BLE001
        _warn(f"get_chain_map failed: {e!r}")
    return {"validation": v, "ops_disabled": disabled, "chain_map": chain_map, "mode": "default_ops_rebuild"}


def ensure_retargeter(manifest: Dict[str, Any], target_mode: str, ledger: Dict[str, Any]) -> Dict[str, Any]:
    tcfg = _target_cfg(manifest, target_mode)
    src_mesh = _load_asset(tcfg["source_mesh"])
    tgt_mesh = _load_asset(tcfg["target_mesh"])
    src_ik = _load_asset(tcfg["source_ik_rig"])
    tgt_ik = _load_asset(tcfg["target_ik_rig"])
    tmpl = _load_asset(tcfg["retargeter_template"])
    if not all([src_mesh, tgt_mesh, src_ik, tgt_ik, tmpl]):
        raise RuntimeError("one or more retarget source/target/template assets failed to load")
    out_pkg = tcfg["retargeter_output"]
    created = False
    if not _asset_exists(out_pkg):
        _ensure_dir(out_pkg.rsplit("/", 1)[0])
        rtg = None
        try:
            # DuplicateAsset takes package paths (no .ObjectName suffix).
            rtg = unreal.EditorAssetLibrary.duplicate_asset(tcfg["retargeter_template"], out_pkg)
        except Exception as e:  # noqa: BLE001
            _warn(f"duplicate_asset failed: {e!r}")
        if rtg is None:
            # Fallback: create empty IKRetargeter asset via factory.
            factory = unreal.IKRetargetFactory()
            asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
            pkg_dir, asset_name = out_pkg.rsplit("/", 1)
            rtg = asset_tools.create_asset(asset_name, pkg_dir, unreal.IKRetargeter, factory)
        if rtg is None:
            raise RuntimeError(f"could not create retargeter at {out_pkg}")
        created = True
        ledger.setdefault("created_assets", []).append({"package": out_pkg, "kind": "retargeter"})
        _save_loaded(rtg)
    else:
        rtg = _load_asset(out_pkg)
    if rtg is None:
        raise RuntimeError(f"retargeter asset unavailable: {out_pkg}")
    ctrl = unreal.IKRetargeterController.get_controller(rtg)
    if ctrl is None:
        raise RuntimeError("IKRetargeterController.get_controller returned None")

    info = _configure_retargeter(ctrl, tcfg, src_mesh, tgt_mesh, src_ik, tgt_ik)
    info["mode"] = "duplicate_repointed"
    if not info["validation"]["is_ready"]:
        _warn(f"repointed retargeter not ready, rebuilding default ops: {info['validation']}")
        try:
            info = _rebuild_default_retargeter(ctrl, tcfg, src_mesh, tgt_mesh, src_ik, tgt_ik)
        except Exception as e:  # noqa: BLE001
            info = {"validation": info["validation"], "ops_disabled": info.get("ops_disabled", []),
                    "chain_map": info.get("chain_map", {}), "mode": "failed_rebuild", "rebuild_error": repr(e)}
    _save_loaded(rtg)
    info.update({
        "target_cfg": tcfg,
        "retargeter_package": out_pkg,
        "created": created,
        "rtg": rtg,
        "controller": ctrl,
        "source_mesh": src_mesh,
        "target_mesh": tgt_mesh,
        "source_ik": src_ik,
        "target_ik": tgt_ik,
    })
    ledger.setdefault("retargeter", {}).update({
        "package": out_pkg, "created": created, "mode": info.get("mode"),
        "validation": info.get("validation"), "ops_disabled": info.get("ops_disabled"),
        "chain_map": info.get("chain_map"),
    })
    if not info["validation"]["is_ready"]:
        raise RuntimeError(f"retargeter validation not ready: {json.dumps(info['validation'], ensure_ascii=False)}")
    return info


# --------------------------------------------------------------------------- notify stubs
def ensure_notify_stubs(manifest: Dict[str, Any], ledger: Dict[str, Any]) -> Dict[str, Any]:
    names = list(manifest.get("runtime_plan", {}).get("stub_blueprints", []))
    result: Dict[str, Any] = {"created": [], "pre_existing": [], "failed": []}
    if not names:
        return result
    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    _ensure_dir(STUB_ROOT)
    for name in names:
        pkg = f"{STUB_ROOT}/{name}"
        if _asset_exists(pkg):
            result["pre_existing"].append(pkg)
            continue
        try:
            factory = unreal.BlueprintFactory()
            parent_ok = _set(factory, ["parent_class", "parentClass"], unreal.AnimNotify)
            if not parent_ok:
                raise RuntimeError("could not set BlueprintFactory.parent_class")
            bp = asset_tools.create_asset(name, STUB_ROOT, unreal.Blueprint, factory)
            if bp is None:
                raise RuntimeError("create_asset returned None")
            _save_loaded(bp)
            if not _asset_exists(pkg):
                raise RuntimeError("stub asset not found after save")
            result["created"].append(pkg)
            ledger.setdefault("created_assets", []).append({"package": pkg, "kind": "notify_stub"})
        except Exception as e:  # noqa: BLE001
            result["failed"].append({"package": pkg, "error": repr(e)})
            _warn(f"notify stub creation failed for {name}: {e!r}")
    if result["created"]:
        _refresh_asset_registry([STUB_ROOT])
    ledger["notify_stubs"] = result
    return result


# --------------------------------------------------------------------------- source prep + batch
def _sanitize_source(seq: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    try:
        before = list(unreal.AnimationBlueprintLibrary.get_animation_notify_track_names(seq))
        out["notify_tracks_before"] = [str(x) for x in before]
    except Exception:
        out["notify_tracks_before"] = None
    try:
        unreal.AnimationBlueprintLibrary.remove_all_animation_notify_tracks(seq)
    except Exception as e:  # noqa: BLE001
        out["remove_notify_error"] = repr(e)
    try:
        after = list(unreal.AnimationBlueprintLibrary.get_animation_notify_track_names(seq))
        out["notify_tracks_after"] = [str(x) for x in after]
    except Exception:
        out["notify_tracks_after"] = None
    _save_loaded(seq)
    return out


def _prepare_source_clips(clips: List[Dict[str, Any]], overwrite: bool) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    prepared: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    for c in clips:
        cid = c["id"]
        rec: Dict[str, Any] = {"id": cid, "tier": c["tier"], "package": c["package"], "output_package": c["output_package"]}
        f = PROJECT_CONTENT / _safe_rel(c["staged_rel"])
        if not f.exists():
            rec.update({"status": "not_installed", "reason": "installed source copy missing; run install_assets.py --apply"})
            skipped.append(rec)
            continue
        if _sha256_file(f) != c["sha256"]:
            rec.update({"status": "installed_hash_mismatch", "reason": "installed source copy differs from manifest; reinstall"})
            skipped.append(rec)
            continue
        if _asset_exists(c["output_package"]) and not overwrite:
            rec.update({"status": "skipped_existing", "reason": "output already exists; pass overwrite to redo"})
            skipped.append(rec)
            continue
        seq = None
        try:
            seq = _load_asset(c["package"])
        except Exception as e:  # noqa: BLE001
            rec.update({"status": "skipped_load_failed" if c["tier"] == "B" else "failed_load", "reason": f"load raised: {e!r}"})
            skipped.append(rec)
            continue
        if seq is None or _class_name(seq) != "AnimSequence":
            rec.update({"status": "skipped_load_failed" if c["tier"] == "B" else "failed_load",
                        "reason": f"not a valid AnimSequence (got {None if seq is None else _class_name(seq)})"})
            skipped.append(rec)
            continue
        try:
            length = float(seq.get_play_length())
        except Exception:
            length = 0.0
        if length <= 0.001:
            rec.update({"status": "skipped_load_failed" if c["tier"] == "B" else "failed_load", "reason": f"play length {length}"})
            skipped.append(rec)
            continue
        sk = _get(seq, ["skeleton"])
        sk_name = sk.get_name() if sk is not None else ""
        if sk_name and sk_name != "SK_UEFN_Mannequin":
            rec.update({"status": "failed_skeleton", "reason": f"unexpected source skeleton {sk_name}"})
            skipped.append(rec)
            continue
        sanitize = _sanitize_source(seq)
        rec.update({"status": "prepared", "length_sec": length, "skeleton": sk_name, "sanitize": sanitize})
        prepared.append({"clip": c, "seq": seq, "record": rec})
        _log(f"prepared {cid} tier={c['tier']} length={length:.3f}s sanitize={sanitize}")
    return prepared, skipped


def _assetdata_name(ad: Any) -> str:
    n = _get(ad, ["asset_name", "assetName"], None)
    return str(n) if n is not None else ""


def _assetdata_package(ad: Any) -> str:
    n = _get(ad, ["package_name", "packageName", "package_path", "packagePath"], None)
    return str(n) if n is not None else ""


def _make_batch_inputs(assets_data: List[Any], info: Dict[str, Any], overwrite: bool) -> Any:
    tcfg = info["target_cfg"]
    inputs = unreal.IKRetargetBatchOperationInputs()
    critical = {}
    critical["assets_to_retarget"] = _set(inputs, ["assets_to_retarget", "assetsToRetarget"], assets_data)
    critical["source_mesh"] = _set(inputs, ["source_mesh", "sourceMesh"], info["source_mesh"])
    critical["target_mesh"] = _set(inputs, ["target_mesh", "targetMesh"], info["target_mesh"])
    critical["ik_retarget_asset"] = _set(inputs, ["ik_retarget_asset", "ikRetargetAsset"], info["rtg"])
    critical["target_path"] = _set(inputs, ["target_path", "targetPath"], tcfg["output_root"])
    critical["prefix"] = _set(inputs, ["prefix"], "MT_")
    missing = [k for k, v in critical.items() if not v]
    if missing:
        raise RuntimeError(f"could not set critical FIKRetargetBatchOperationInputs fields: {missing}")
    _set(inputs, ["suffix"], "")
    _set(inputs, ["search"], "")
    _set(inputs, ["replace"], "")
    _set(inputs, ["use_source_path", "b_use_source_path", "bUseSourcePath"], False)
    _set(inputs, ["include_referenced_assets", "b_include_referenced_assets", "bIncludeReferencedAssets"], False)
    _set(inputs, ["overwrite_existing_files", "b_overwrite_existing_files", "bOverwriteExistingFiles"], bool(overwrite))
    return inputs


def _run_batch_once(assets_data: List[Any], info: Dict[str, Any], overwrite: bool) -> List[Dict[str, Any]]:
    inputs = _make_batch_inputs(assets_data, info, overwrite)
    cls = unreal.IKRetargetBatchOperation
    if hasattr(cls, "run_batch_retarget_with_results"):
        raw = cls.run_batch_retarget_with_results(inputs)
        out = []
        for r in (raw or []):
            status = _get(r, ["status"], None)
            out.append({
                "source_asset": _get(r, ["source_asset", "sourceAsset"], None),
                "source_name": _assetdata_name(_get(r, ["source_asset", "sourceAsset"], None)),
                "source_package": _assetdata_package(_get(r, ["source_asset", "sourceAsset"], None)),
                "retargeted_asset": _get(r, ["retargeted_asset", "retargetedAsset"], None),
                "retargeted_asset_path": str(_get(r, ["retargeted_asset_path", "retargetedAssetPath"], "") or ""),
                "status": str(status),
                "reason": str(_get(r, ["reason"], "") or ""),
                "was_requested": bool(_get(r, ["was_requested", "wasRequested"], True)),
            })
        return out
    # Older fallback: returns only created AssetData list.
    raw = cls.run_batch_retarget(inputs)
    out = []
    by_in_name = {_assetdata_name(ad): ad for ad in assets_data}
    for ad in (raw or []):
        out_name = _assetdata_name(ad)
        src_ad = None
        if out_name.startswith("MT_"):
            src_ad = by_in_name.get(out_name[3:])
        out.append({
            "source_asset": src_ad,
            "source_name": _assetdata_name(src_ad) if src_ad is not None else (out_name[3:] if out_name.startswith("MT_") else ""),
            "source_package": _assetdata_package(src_ad) if src_ad is not None else "",
            "retargeted_asset": ad,
            "retargeted_asset_path": _assetdata_package(ad),
            "status": "Retargeted",
            "reason": "",
            "was_requested": True,
        })
    return out


def _result_is_retargeted(res: Dict[str, Any]) -> bool:
    s = (res.get("status") or "").upper()
    if "RETARGETED" in s and "NOT" not in s:
        return True
    return bool(res.get("retargeted_asset_path"))


# --------------------------------------------------------------------------- root / motion
def _frame_count(seq: Any, fallback: int) -> int:
    try:
        n = int(unreal.AnimationBlueprintLibrary.get_num_frames(seq))
        if n > 0:
            return n
    except Exception:
        pass
    try:
        n = int(_get(seq, ["number_of_sampled_keys", "numberOfSampledKeys"], 0) or 0)
        if n > 0:
            return n
    except Exception:
        pass
    return max(1, int(fallback or 1))


def _root_transform_at(seq: Any, time_sec: float, frame: int) -> Optional[Tuple[float, float, float]]:
    try:
        tr = unreal.AnimationBlueprintLibrary.extract_root_track_transform(seq, float(time_sec))
        return _vec3(tr.translation)
    except Exception:
        pass
    try:
        tr = unreal.AnimationBlueprintLibrary.get_bone_pose_for_frame(seq, "root", int(frame), False)
        return _vec3(tr.translation)
    except Exception:
        return None


def _sample_root_track(seq: Any, num_frames: int, length: float, max_samples: int = 180) -> List[Dict[str, Any]]:
    step = max(1, int(math.ceil(num_frames / float(max_samples))))
    frames = list(range(0, num_frames + 1, step))
    if frames[-1] != num_frames:
        frames.append(num_frames)
    out = []
    for fr in frames:
        t = (length * fr / float(num_frames)) if num_frames > 0 else 0.0
        loc = _root_transform_at(seq, t, fr)
        if loc is not None:
            out.append({"frame": fr, "t": round(t, 5), "loc": [round(v, 4) for v in loc]})
    return out


def _root_motion_summary(samples: List[Dict[str, Any]], length: float) -> Dict[str, Any]:
    if not samples:
        return {"samples": 0}
    p0 = tuple(samples[0]["loc"])
    pn = tuple(samples[-1]["loc"])
    max_xy = max(_dist2(p0, tuple(s["loc"])) for s in samples)
    zs = [s["loc"][2] for s in samples]
    total_xy = sum(_dist2(tuple(samples[i]["loc"]), tuple(samples[i + 1]["loc"])) for i in range(len(samples) - 1))
    return {
        "samples": len(samples),
        "net_xy_cm": round(_dist2(p0, pn), 4),
        "net_xyz_cm": [round(pn[i] - p0[i], 4) for i in range(3)],
        "max_xy_from_start_cm": round(max_xy, 4),
        "path_xy_cm": round(total_xy, 4),
        "avg_speed_cm_s": round(total_xy / length, 2) if length > 0 else 0.0,
        "z_min_cm": round(min(zs), 4),
        "z_max_cm": round(max(zs), 4),
        "first": [round(v, 4) for v in p0],
        "last": [round(v, 4) for v in pn],
    }


def postprocess_output(seq: Any, clip: Dict[str, Any], target_mesh: Any) -> Dict[str, Any]:
    """Capture source root motion, strip notifies, remove root track, force zero root lock, save."""
    info: Dict[str, Any] = {"id": clip["id"]}
    length = 0.0
    try:
        length = float(seq.get_play_length())
    except Exception:
        pass
    num_frames = _frame_count(seq, clip.get("frames", 0))
    info["length_sec"] = round(length, 6)
    info["frames"] = num_frames
    info["pre_root_samples"] = _sample_root_track(seq, num_frames, length)
    info["pre_root_motion"] = _root_motion_summary(info["pre_root_samples"], length)

    # Strip any notify tracks copied from source.
    try:
        unreal.AnimationBlueprintLibrary.remove_all_animation_notify_tracks(seq)
        info["notify_tracks_after"] = [str(x) for x in unreal.AnimationBlueprintLibrary.get_animation_notify_track_names(seq)]
    except Exception as e:  # noqa: BLE001
        info["notify_clean_error"] = repr(e)

    # Remove root bone track so the pose can never drift even if root motion is re-enabled later.
    try:
        unreal.AnimationBlueprintLibrary.remove_bone_animation(seq, "root", False, True)
        info["root_track_removed"] = True
    except Exception as e:  # noqa: BLE001
        info["root_track_removed"] = False
        info["root_track_error"] = repr(e)

    # Belt and suspenders: disable root motion and force root lock to identity.
    try:
        unreal.AnimationBlueprintLibrary.set_root_motion_lock_type(seq, _enum("RootMotionRootLock", "ZERO"))
        unreal.AnimationBlueprintLibrary.set_is_root_motion_lock_forced(seq, True)
        unreal.AnimationBlueprintLibrary.set_root_motion_enabled(seq, False)
    except Exception as e:  # noqa: BLE001
        info["root_flag_error"] = repr(e)

    # Batch retarget already set RetargetSourceAsset to the target mesh; do not override.
    saved = _save_loaded(seq)
    info["saved"] = saved
    try:
        info["verify_root_motion_enabled"] = bool(unreal.AnimationBlueprintLibrary.is_root_motion_enabled(seq))
    except Exception:
        info["verify_root_motion_enabled"] = None
    try:
        info["verify_root_motion_lock_forced"] = bool(unreal.AnimationBlueprintLibrary.is_root_motion_lock_forced(seq))
    except Exception:
        info["verify_root_motion_lock_forced"] = None
    try:
        info["verify_root_motion_lock_type"] = str(unreal.AnimationBlueprintLibrary.get_root_motion_lock_type(seq))
    except Exception:
        info["verify_root_motion_lock_type"] = None
    return info


def _pose_options(eval_type_name: str) -> Any:
    opt = unreal.AnimPoseEvaluationOptions()
    _set(opt, ["evaluation_type", "evaluationType"], _enum("AnimDataEvalType", eval_type_name))
    _set(opt, ["should_retarget", "b_should_retarget", "bShouldRetarget"], False)
    _set(opt, ["extract_root_motion", "b_extract_root_motion", "bExtractRootMotion"], False)
    _set(opt, ["incorporate_root_motion_into_pose", "b_incorporate_root_motion_into_pose", "bIncorporateRootMotionIntoPose"], False)
    _set(opt, ["evaluate_curves", "b_evaluate_curves", "bEvaluateCurves"], True)
    return opt


def _curve_lookup(pose: Any, wanted: List[str]) -> Dict[str, float]:
    out: Dict[str, float] = {}
    try:
        names = [str(n) for n in unreal.AnimPoseExtensions.get_curve_names(pose)]
    except Exception:
        names = []
    lower = {n.lower(): n for n in names}
    for w in wanted:
        actual = lower.get(w.lower())
        if actual is None:
            continue
        try:
            out[w] = float(unreal.AnimPoseExtensions.get_curve_weight(pose, actual))
        except Exception:
            pass
    return out


def extract_motion(seq: Any, clip: Dict[str, Any], report_dir: pathlib.Path) -> Dict[str, Any]:
    length = 0.0
    try:
        length = float(seq.get_play_length())
    except Exception:
        pass
    num_frames = _frame_count(seq, clip.get("frames", 0))
    max_samples = 360
    step = max(1, int(math.ceil((num_frames + 1) / float(max_samples))))
    frames = list(range(0, num_frames + 1, step))
    if frames[-1] != num_frames:
        frames.append(num_frames)

    eval_name = "COMPRESSED"
    options = _pose_options(eval_name)
    samples: List[Dict[str, Any]] = []
    eval_error = None
    for fr in frames:
        t = (length * fr / float(num_frames)) if num_frames > 0 else 0.0
        pose = None
        try:
            pose = unreal.AnimPoseExtensions.get_anim_pose_at_frame(seq, int(fr), options)
            if pose is None or not bool(unreal.AnimPoseExtensions.is_valid(pose)):
                raise RuntimeError("invalid compressed pose")
        except Exception as e:  # noqa: BLE001
            try:
                eval_name = "RAW"
                options = _pose_options("RAW")
                pose = unreal.AnimPoseExtensions.get_anim_pose_at_frame(seq, int(fr), options)
                if pose is None or not bool(unreal.AnimPoseExtensions.is_valid(pose)):
                    raise RuntimeError("invalid raw pose")
            except Exception as e2:  # noqa: BLE001
                eval_error = f"{e!r} / raw: {e2!r}"
                break
        bone_names = set(str(n) for n in unreal.AnimPoseExtensions.get_bone_names(pose))
        bones: Dict[str, List[float]] = {}
        for b in BONES:
            if b not in bone_names:
                continue
            try:
                tr = unreal.AnimPoseExtensions.get_bone_pose(pose, b, _enum("AnimPoseSpaces", "WORLD"))
                bones[b] = [round(v, 4) for v in _vec3(tr.translation)]
            except Exception:
                pass
        curves = {k: round(v, 5) for k, v in _curve_lookup(pose, CURVES).items()}
        samples.append({"frame": int(fr), "t": round(t, 5), "bones": bones, "curves": curves})

    summary = _motion_metrics(clip, samples, length, num_frames, eval_name, eval_error)
    doc = {
        "kind": "motion_extract",
        "utc": _utc_iso(),
        "id": clip["id"],
        "package": clip["output_package"],
        "category": clip.get("category"),
        "role": clip.get("role"),
        "pilot": clip.get("pilot"),
        "tier": clip.get("tier"),
        "length_sec": round(length, 6),
        "frames": num_frames,
        "sample_step_frames": step,
        "eval_type": eval_name,
        "eval_error": eval_error,
        "summary": summary,
        "samples": samples,
    }
    _write_json(report_dir / f"{clip['id']}.json", doc)
    return summary


def _interval_list(flags: List[bool], times: List[float]) -> List[List[float]]:
    out: List[List[float]] = []
    start = None
    for i, f in enumerate(flags):
        if f and start is None:
            start = times[i]
        if not f and start is not None:
            out.append([round(start, 4), round(times[i - 1], 4)])
            start = None
    if start is not None:
        out.append([round(start, 4), round(times[-1], 4)])
    return out


def _motion_metrics(clip: Dict[str, Any], samples: List[Dict[str, Any]], length: float, num_frames: int,
                    eval_name: str, eval_error: Optional[str]) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "id": clip["id"], "length_sec": round(length, 6), "frames": num_frames,
        "eval_type": eval_name, "eval_error": eval_error, "sample_count": len(samples),
    }
    if not samples:
        return out
    times = [s["t"] for s in samples]

    def series(bone: str, axis: int) -> List[Optional[float]]:
        return [s["bones"][bone][axis] if bone in s["bones"] else None for s in samples]

    def curve_series(name: str) -> List[Optional[float]]:
        return [s["curves"].get(name) for s in samples]

    root = [s["bones"].get("root") for s in samples]
    if all(r is not None for r in root):
        p0 = tuple(root[0])
        out["root"] = {
            "drift_max_xy_cm": round(max(_dist2(p0, tuple(r)) for r in root), 5),
            "net_xy_cm": round(_dist2(p0, tuple(root[-1])), 5),
            "net_xyz_cm": [round(root[-1][i] - p0[i], 5) for i in range(3)],
            "z_min_cm": round(min(r[2] for r in root), 5),
            "z_max_cm": round(max(r[2] for r in root), 5),
        }
    pelvis = [s["bones"].get("pelvis") for s in samples]
    if all(p is not None for p in pelvis):
        zs = [p[2] for p in pelvis]
        xs = [p[0] for p in pelvis]
        ys = [p[1] for p in pelvis]
        out["pelvis"] = {
            "height_min_cm": round(min(zs), 4), "height_avg_cm": round(sum(zs) / len(zs), 4), "height_max_cm": round(max(zs), 4),
            "xy_span_cm": [round(max(xs) - min(xs), 4), round(max(ys) - min(ys), 4)],
            "loop_seam_cm": round(_dist3(tuple(pelvis[0]), tuple(pelvis[-1])), 4),
        }
    feet = {}
    for foot, curve_name in (("foot_l", "contact_l"), ("foot_r", "contact_r")):
        pts = [s["bones"].get(foot) for s in samples]
        if not all(p is not None for p in pts):
            continue
        zs = [p[2] for p in pts]
        zmin = min(zs)
        cvals = curve_series(curve_name)
        has_curve = any(v is not None for v in cvals)
        if has_curve:
            flags = [bool((v if v is not None else 0.0) > 0.5) for v in cvals]
            contact_source = "curve:" + curve_name
        else:
            flags = [bool(z <= zmin + 2.5) for z in zs]
            contact_source = "height_threshold_2.5cm"
        contact_z = [zs[i] for i, f in enumerate(flags) if f]
        contact_speeds = []
        for i in range(1, len(pts)):
            dt = times[i] - times[i - 1]
            if dt > 0 and flags[i] and flags[i - 1]:
                contact_speeds.append(_dist2(tuple(pts[i]), tuple(pts[i - 1])) / dt)
        feet[foot] = {
            "height_min_cm": round(zmin, 4), "height_avg_cm": round(sum(zs) / len(zs), 4), "height_max_cm": round(max(zs), 4),
            "contact_source": contact_source,
            "contact_duty": round(sum(1 for f in flags if f) / float(len(flags)), 4),
            "contact_intervals_sec": _interval_list(flags, times),
            "contact_height_avg_cm": round(sum(contact_z) / len(contact_z), 4) if contact_z else None,
            "contact_slide_speed_max_cm_s": round(max(contact_speeds), 3) if contact_speeds else 0.0,
            "contact_slide_speed_avg_cm_s": round(sum(contact_speeds) / len(contact_speeds), 3) if contact_speeds else 0.0,
            "loop_seam_cm": round(_dist3(tuple(pts[0]), tuple(pts[-1])), 4),
            "contact_flags": [1 if f else 0 for f in flags],
        }
    out["feet"] = feet
    for cname in ("movedata_speed", "phase"):
        vals = [v for v in curve_series(cname) if v is not None]
        if vals:
            out[cname] = {"avg": round(sum(vals) / len(vals), 4), "min": round(min(vals), 4), "max": round(max(vals), 4)}
    return out


# --------------------------------------------------------------------------- cleanup / rollback
def _delete_asset(pkg: str) -> Dict[str, Any]:
    if not _asset_exists(pkg):
        return {"package": pkg, "deleted": False, "reason": "absent"}
    last = None
    for path in (pkg, _obj_path(pkg)):
        try:
            ok = bool(unreal.EditorAssetLibrary.delete_asset(path))
            if ok:
                return {"package": pkg, "deleted": True, "reason": ""}
            last = "delete_asset returned false"
        except Exception as e:  # noqa: BLE001
            last = repr(e)
    return {"package": pkg, "deleted": False, "reason": str(last)}


def _prune_empty_dirs(rel_dir: str, stop_rel: str) -> List[str]:
    removed = []
    root = (PROJECT_CONTENT / _safe_rel(stop_rel)).resolve()
    cur = (PROJECT_CONTENT / _safe_rel(rel_dir)).resolve()
    while cur != root and root in cur.parents:
        try:
            cur.rmdir()
            removed.append(str(cur))
        except OSError:
            break
        cur = cur.parent
    return removed


def cleanup_temp_assets(manifest: Dict[str, Any], clips: List[Dict[str, Any]], ledger: Dict[str, Any], keep_temp: bool) -> None:
    res: Dict[str, Any] = {"kept": bool(keep_temp), "sources_deleted": [], "sources_kept": [], "stubs_deleted": [], "stubs_kept": []}
    if keep_temp:
        res["sources_kept"] = [c["package"] for c in clips]
        res["stubs_kept"] = list(manifest.get("runtime_plan", {}).get("stub_blueprints", []))
    else:
        for c in clips:
            r = _delete_asset(c["package"])
            (res["sources_deleted"] if r["deleted"] else res["sources_kept"]).append(c["package"])
        created_stubs = [s["package"] for s in ledger.get("created_assets", []) if s.get("kind") == "notify_stub"]
        for pkg in created_stubs:
            r = _delete_asset(pkg)
            if r["deleted"]:
                res["stubs_deleted"].append(pkg)
            else:
                res["stubs_kept"].append(pkg)
        # prune only the empty stub folder (never other project folders)
        if created_stubs:
            res["pruned_dirs"] = _prune_empty_dirs("Blueprints/AnimNotifies", "Blueprints")
        for c in clips:
            rel = pathlib.PurePosixPath(c["staged_rel"]).parent.as_posix()
            # prune empty animation folders created by install_assets, never Content/Characters root
            _prune_empty_dirs(rel, "Characters/UEFN_Mannequin/Animations")
    ledger["cleanup"] = res


def run_rollback(run_id: str) -> Dict[str, Any]:
    if unreal is None:
        raise RuntimeError("run_rollback must run inside the Unreal Editor Python environment")
    ledger_path = RUNS_ROOT / run_id / "ledger.json"
    if not ledger_path.exists():
        raise FileNotFoundError(ledger_path)
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    results = []
    for rec in ledger.get("created_assets", []):
        pkg = rec.get("package", "")
        if rec.get("pre_existing"):
            results.append({"package": pkg, "deleted": False, "reason": "pre-existing output (overwrite mode); not deleted by rollback"})
            continue
        allowed = pkg.startswith("/Game/Guard/MotionTransfer/") or (rec.get("kind") == "notify_stub" and pkg.startswith(STUB_ROOT + "/"))
        if not allowed:
            results.append({"package": pkg, "deleted": False, "reason": "not in allowed MotionTransfer output roots"})
            continue
        r = _delete_asset(pkg)
        r["kind"] = rec.get("kind")
        results.append(r)
    # Also clean any temp sources still present from the manifest clip list.
    manifest = _manifest()
    for c in manifest.get("clips", []):
        if c["package"] in ledger.get("temp_source_packages", []):
            r = _delete_asset(c["package"])
            r["kind"] = "temp_source"
            results.append(r)
    report = {"kind": "rollback", "utc": _utc_iso(), "run_id": run_id, "results": results}
    _write_json(RUNS_ROOT / run_id / "rollback.json", report)
    _log(f"rollback run={run_id} deleted={sum(1 for r in results if r.get('deleted'))} total={len(results)}")
    return report


# --------------------------------------------------------------------------- apply
def run_apply(scope: str = "pilot", tiers: str = "AB", target_mode: str = "manny",
              overwrite: bool = False, batch_size: Optional[int] = None, run_id: Optional[str] = None,
              keep_temp: bool = False, only_ids: Optional[List[str]] = None,
              manifest_path: Optional[pathlib.Path] = None, max_clips: Optional[int] = None) -> Dict[str, Any]:
    """Apply pipeline. Only call from the resident editor after probe review."""
    if unreal is None:
        raise RuntimeError("run_apply must run inside the Unreal Editor Python environment")
    manifest = json.loads((manifest_path or MANIFEST_PATH).read_text(encoding="utf-8"))
    msha = _sha256_file(manifest_path or MANIFEST_PATH)
    run_id = run_id or f"{_now_stamp()}_{target_mode}_{scope}"
    run_dir = RUNS_ROOT / run_id
    report_dir = REPORTS_ROOT / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)

    clips = _tier_filter(_selected_clips(manifest, scope, only_ids), tiers)
    if max_clips is not None:
        clips = clips[:max(0, int(max_clips))]
    bs = int(batch_size or manifest.get("runtime_plan", {}).get("pilot_batch_size", 4) or 4)
    bs = max(1, min(8, bs))

    ledger: Dict[str, Any] = {
        "schema": 1,
        "run_id": run_id,
        "utc": _utc_iso(),
        "manifest_sha256": msha,
        "scope": scope, "tiers": tiers, "target_mode": target_mode,
        "overwrite": bool(overwrite), "batch_size": bs,
        "selected_clip_ids": [c["id"] for c in clips],
        "created_assets": [],
        "temp_source_packages": [c["package"] for c in clips],
        "outputs": [],
        "skipped": [],
        "failed": [],
        "report_dir": str(report_dir),
    }
    ledger_path = run_dir / "ledger.json"
    _write_json(ledger_path, ledger)
    _refresh_asset_registry()
    summary: Dict[str, Any] = {"kind": "apply", "run_id": run_id, "ok": False, "started_utc": _utc_iso(),
                               "manifest_sha256": msha, "scope": scope, "tiers": tiers, "target_mode": target_mode,
                               "selected": len(clips), "report_dir": str(report_dir), "run_dir": str(run_dir)}

    try:
        # 1) retargeter + stubs
        tcfg_pre = _target_cfg(manifest, target_mode)
        _ensure_dir(tcfg_pre["output_root"])
        _ensure_dir(tcfg_pre["retargeter_output"].rsplit("/", 1)[0])
        info = ensure_retargeter(manifest, target_mode, ledger)
        _write_json(ledger_path, ledger)
        stubs = ensure_notify_stubs(manifest, ledger)
        _write_json(ledger_path, ledger)
        summary["retargeter"] = {
            "package": info["retargeter_package"], "mode": info.get("mode"), "created": info.get("created"),
            "validation": info.get("validation"), "ops_disabled": info.get("ops_disabled"),
            "chain_map": info.get("chain_map"),
        }
        summary["notify_stubs"] = stubs
        tcfg = info["target_cfg"]

        # 2) prepare sanitized source clips
        pre_existing_outputs = {c["id"]: _asset_exists(c["output_package"]) for c in clips}
        prepared, skipped = _prepare_source_clips(clips, overwrite)
        ledger["skipped"].extend(skipped)
        ledger["failed"].extend([s for s in skipped if s.get("status", "").startswith("failed")])
        _write_json(ledger_path, ledger)

        # 3) batch retarget (small batches, singleton fallback)
        batches: List[List[Dict[str, Any]]] = [prepared[i:i + bs] for i in range(0, len(prepared), bs)]
        summary["batches"] = []
        outputs_meta: List[Dict[str, Any]] = []
        for bi, batch in enumerate(batches):
            bsum: Dict[str, Any] = {"batch": bi, "clip_ids": [p["clip"]["id"] for p in batch], "fallback_singletons": False, "results": []}
            # Build AssetData per source package
            assets_data = []
            valid_batch = []
            for p in batch:
                try:
                    ad = unreal.EditorAssetLibrary.find_asset_data(_obj_path(p["clip"]["package"]))
                except Exception as e:  # noqa: BLE001
                    ad = None
                    p["record"]["status"] = "failed_assetdata"
                    p["record"]["reason"] = repr(e)
                    ledger["failed"].append(p["record"])
                if ad is None or not _assetdata_name(ad):
                    if p["record"].get("status") == "prepared":
                        p["record"].update({"status": "failed_assetdata", "reason": "find_asset_data returned invalid AssetData"})
                        ledger["failed"].append(p["record"])
                    continue
                assets_data.append(ad)
                valid_batch.append(p)
            if not valid_batch:
                continue
            results: List[Dict[str, Any]] = []
            try:
                results = _run_batch_once(assets_data, info, overwrite)
                if len(results) < len(valid_batch):
                    raise RuntimeError(f"short batch result: {len(results)} < {len(valid_batch)}")
            except Exception as e:  # noqa: BLE001
                _warn(f"batch {bi} raised/short ({e!r}); falling back to singleton batches")
                bsum["fallback_singletons"] = True
                bsum["batch_error"] = repr(e)
                results = []
                for p in valid_batch:
                    try:
                        ad = unreal.EditorAssetLibrary.find_asset_data(_obj_path(p["clip"]["package"]))
                        r1 = _run_batch_once([ad], info, overwrite)
                        results.extend(r1)
                    except Exception as e2:  # noqa: BLE001
                        p["record"].update({"status": "failed_batch", "reason": repr(e2)})
                        ledger["failed"].append(p["record"])
            # map results to clips
            by_pkg = {p["clip"]["package"]: p for p in valid_batch}
            for r in results:
                src_pkg = r.get("source_package") or ""
                p = by_pkg.get(src_pkg)
                if p is None and r.get("source_name"):
                    p = next((q for q in valid_batch if q["clip"]["id"] == r["source_name"]), None)
                if p is None:
                    continue
                c = p["clip"]
                rrec = {"clip_id": c["id"], "status": r.get("status"), "reason": r.get("reason"),
                        "retargeted_asset_path": r.get("retargeted_asset_path")}
                bsum["results"].append(rrec)
                if not _result_is_retargeted(r):
                    p["record"].update({"status": "failed_retarget", "reason": r.get("reason") or r.get("status")})
                    ledger["failed"].append(p["record"])
                    continue
                # 4) load output + postprocess + extract
                out_pkg = c["output_package"]
                try:
                    out_seq = _load_asset(out_pkg)
                    if out_seq is None:
                        rad = r.get("retargeted_asset")
                        if rad is not None and hasattr(rad, "get_asset"):
                            out_seq = rad.get_asset()
                    if out_seq is None or _class_name(out_seq) != "AnimSequence":
                        raise RuntimeError(f"output not loadable as AnimSequence: {out_pkg}")
                except Exception as e:  # noqa: BLE001
                    p["record"].update({"status": "failed_output_load", "reason": repr(e)})
                    ledger["failed"].append(p["record"])
                    continue
                # register created output before postprocess so rollback can remove it if postprocess fails
                ledger["created_assets"].append({"package": out_pkg, "kind": "output",
                                                 "pre_existing": bool(pre_existing_outputs.get(c["id"], False))})
                try:
                    pp = postprocess_output(out_seq, c, info["target_mesh"])
                    motion = extract_motion(out_seq, c, report_dir)
                except Exception as e:  # noqa: BLE001
                    p["record"].update({"status": "failed_postprocess", "reason": repr(e)})
                    ledger["failed"].append(p["record"])
                    continue
                out_rec = {
                    "id": c["id"], "tier": c["tier"], "pilot": c["pilot"],
                    "output_package": out_pkg, "category": c.get("category"), "role": c.get("role"),
                    "postprocess": pp, "motion": motion,
                    "motion_report": str(report_dir / f"{c['id']}.json"),
                    "status": "retargeted",
                }
                outputs_meta.append(out_rec)
                ledger["outputs"].append(out_rec)
                p["record"]["status"] = "retargeted"
                p["record"]["output_package"] = out_pkg
            _write_json(ledger_path, ledger)
            summary["batches"].append(bsum)

        # 5) summary + suggested mainline config speeds
        summary["outputs"] = outputs_meta
        summary["skipped"] = ledger["skipped"]
        summary["failed"] = ledger["failed"]
        summary["ok"] = len(outputs_meta) > 0 and len(ledger["failed"]) == 0
        summary["completed_utc"] = _utc_iso()
        summary["counts"] = {
            "selected": len(clips),
            "retargeted": len(outputs_meta),
            "skipped": len(ledger["skipped"]),
            "failed": len(ledger["failed"]),
        }
        # suggested speeds by role from movedata_speed / pre_root_motion
        speeds = {}
        for o in outputs_meta:
            m = o.get("motion") or {}
            pre = (o.get("postprocess") or {}).get("pre_root_motion") or {}
            sp = (m.get("movedata_speed") or {}).get("avg")
            speeds[o["id"]] = {
                "role": o.get("role"), "category": o.get("category"),
                "movedata_speed_avg": sp,
                "pre_root_avg_speed_cm_s": pre.get("avg_speed_cm_s"),
                "length_sec": m.get("length_sec"),
            }
        summary["speed_hints"] = speeds
        _write_json(report_dir / "motion_summary.json", summary)
        _write_json(run_dir / "summary.json", summary)
    except Exception as e:  # noqa: BLE001
        summary["ok"] = False
        summary["error"] = repr(e)
        summary["traceback"] = traceback.format_exc()
        ledger["error"] = repr(e)
        _err(f"apply failed: {e!r}")
    finally:
        try:
            cleanup_temp_assets(manifest, clips, ledger, keep_temp)
        except Exception as e:  # noqa: BLE001
            ledger.setdefault("cleanup_error", repr(e))
        ledger["completed_utc"] = _utc_iso()
        _write_json(ledger_path, ledger)
        try:
            _write_json(report_dir / "motion_summary.json", summary)
            _write_json(run_dir / "summary.json", summary)
        except Exception:
            pass
    _log(f"apply done run_id={run_id} ok={summary.get('ok')} counts={summary.get('counts')} report={report_dir}")
    return summary


# --------------------------------------------------------------------------- entry
def main() -> int:
    mode = os.environ.get("MOTION_TRANSFER_MODE", "probe").strip().lower()
    if mode == "probe":
        run_probe()
        return 0
    if mode == "apply":
        run_apply(
            scope=os.environ.get("MOTION_TRANSFER_SCOPE", "pilot"),
            tiers=os.environ.get("MOTION_TRANSFER_TIERS", "AB"),
            target_mode=os.environ.get("MOTION_TRANSFER_TARGET", "manny"),
            overwrite=os.environ.get("MOTION_TRANSFER_OVERWRITE", "0") == "1",
            batch_size=int(os.environ.get("MOTION_TRANSFER_BATCH_SIZE", "0")) or None,
            run_id=os.environ.get("MOTION_TRANSFER_RUN_ID") or None,
            keep_temp=os.environ.get("MOTION_TRANSFER_KEEP_TEMP", "0") == "1",
            max_clips=int(os.environ.get("MOTION_TRANSFER_MAX_CLIPS", "0")) or None,
        )
        return 0
    if mode == "rollback":
        rid = os.environ.get("MOTION_TRANSFER_RUN_ID", "").strip()
        if not rid:
            raise SystemExit("MOTION_TRANSFER_RUN_ID is required for rollback mode")
        run_rollback(rid)
        return 0
    raise SystemExit(f"unknown MOTION_TRANSFER_MODE={mode}")


if __name__ == "__main__":
    raise SystemExit(main())
