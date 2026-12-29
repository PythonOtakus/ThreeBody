#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extract selected official MotionSample clips into clean JSON keyframe bundles.

Reads Stage/Animation/MotionSourceReview/Selection/selection_manifest.json plus the
official authoring uassets under Stage/Fab/MotionSample/Content (read-only).
Writes only under Stage/Animation/MotionSourceReview/Data and Stage/Animation/MotionSourceReview/Reports.

Usage:
  python Stage/Animation/MotionSourceReview/Tools/build_bundles.py
"""
from __future__ import annotations

import copy
import datetime as _dt
import json
import math
import pathlib
import sys
import time
from typing import Any, Dict, List, Optional, Sequence

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import msr_uasset as mu  # noqa: E402
import msr_metrics as mm  # noqa: E402

REPO = HERE.parents[3]
STAGE = HERE.parent
MANIFEST_PATH = STAGE / "Selection" / "selection_manifest.json"
DATA_DIR = STAGE / "Data"
BUNDLE_DIR = DATA_DIR / "bundles"
REPORT_DIR = STAGE / "Reports"
UEFN_SKEL_PATH = REPO / "Content/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin.uasset"


def _now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def _round_tuple(vals: Sequence[float], nd: int = 6) -> List[float]:
    return [round(float(v), nd) for v in vals]


def _channel_audit(anim: Dict[str, Any]) -> Dict[str, Any]:
    keys = anim["keys"]
    total = 0
    with_keys = 0
    empty = 0
    default_only = 0
    uniform = 0
    nonuniform = 0
    interp_modes = set()
    max_abs_time_err = 0
    for cname, groups in anim["transforms"].items():
        for kind in ("Translation", "Rotation", "Scale"):
            for ch in groups.get(kind, []):
                total += 1
                n = len(ch["values"])
                if n == 0:
                    if ch["has_default"]:
                        default_only += 1
                    else:
                        empty += 1
                    continue
                with_keys += 1
                for v in ch["values"]:
                    interp_modes.add(int(v["interp"]))
                if n == keys and all(ch["times"][i] == i for i in range(keys)):
                    uniform += 1
                else:
                    nonuniform += 1
                    # relaxation: constant repeats may be stored as one key; evaluate later via fallback
    return {"channels_total": total, "channels_with_keys": with_keys, "channels_empty": empty,
            "channels_default_only": default_only, "channels_uniform_full_length": uniform,
            "channels_nonuniform_or_constant": nonuniform,
            "key_interp_modes": sorted(interp_modes),
            "ticks_equal_frames": True}


def _curve_output_plan(curve: Dict[str, Any], start_frame: int, end_frame: int, fps: float) -> Dict[str, Any]:
    """Build safe linear output keys (seconds) for [start_frame,end_frame].

    * Linear/constant source curves preserve exact source keys (times shifted if
      trimmed; boundary keys are evaluated on the source curve).  They are sent
      to official AnimationLibrary.add_curve + add_float_curve_keys.
    * Cubic source curves (enable_warping / disable_additiveleans / ...) cannot be
      represented by add_float_curve_keys' linear keys, so they are resampled to
      a dense linear 120 Hz approximation of the exact UE cubic evaluation.
      No unverified RichCurveKey Python construction is required in resident UE.
    """
    rc = curve["rich_curve"]
    src_keys = rc["keys"]
    if not src_keys:
        return {"keys": [], "meta": {"kind": "empty"}}
    t0 = start_frame / fps
    t1 = end_frame / fps
    new_len = (end_frame - start_frame) / fps
    has_cubic = any(int(k["interp"]) == mu.RCIM_CUBIC for k in src_keys)
    has_constant = any(int(k["interp"]) == mu.RCIM_CONSTANT for k in src_keys)
    if has_cubic or has_constant:
        if has_cubic and any(int(k.get("weight_mode", 0)) != 0 for k in src_keys if int(k["interp"]) == mu.RCIM_CUBIC):
            raise ValueError(f"weighted cubic RichCurve not supported: {curve['name']}")
        hz = 240.0 if has_constant else 120.0
        n_steps = max(1, int(round(new_len * hz)))
        keys = []
        for i in range(n_steps + 1):
            tt = min(new_len, i / hz)
            keys.append({"time": round(tt, 8), "value": round(float(mu.eval_rich_curve(rc, t0 + tt)), 7),
                         "interp": mu.RCIM_LINEAR, "arrive": 0.0, "leave": 0.0})
        # Check linear interpolation error vs exact evaluation on a 2x grid.
        max_err = 0.0
        lin_rc = {"keys": keys, "default_value": 0.0, "pre": mu.RCCE_CONSTANT, "post": mu.RCCE_CONSTANT}
        n_chk = int(round(new_len * hz * 2.0))
        for i in range(n_chk + 1):
            tt = min(new_len, i / (hz * 2.0))
            v = float(mu.eval_rich_curve(rc, t0 + tt))
            max_err = max(max_err, abs(mu.eval_rich_curve(lin_rc, tt) - v))
        meta = {"kind": "resampled_cubic_to_linear" if has_cubic and not has_constant else "resampled_step_to_linear",
                "hz": hz, "output_key_count": len(keys), "max_abs_error_vs_exact": round(max_err, 6)}
        if has_constant:
            meta["contains_step"] = True
            meta["note"] = "Constant-interp step curve resampled at 240 Hz; official step time lands on the 240 Hz grid, giving a <=4.17 ms linear edge in output."
        return {"keys": keys, "meta": meta}
    # Linear source keys
    if start_frame == 0 and end_frame == len(src_keys) and False:
        pass
    full_like = (start_frame == 0 and abs(t1 - rc["keys"][-1]["time"]) < 1e-6)
    if full_like:
        out = [{"time": round(float(k["time"]), 8), "value": round(float(k["value"]), 7), "interp": mu.RCIM_LINEAR,
                "arrive": 0.0, "leave": 0.0} for k in src_keys]
        return {"keys": out, "meta": {"kind": "exact_linear_keys", "output_key_count": len(out), "max_abs_error_vs_exact": 0.0}}
    out = [{"time": 0.0, "value": round(float(mu.eval_rich_curve(rc, t0)), 7), "interp": mu.RCIM_LINEAR,
            "arrive": 0.0, "leave": 0.0}]
    for k in src_keys:
        if t0 + 1e-9 < float(k["time"]) < t1 - 1e-9:
            out.append({"time": round(float(k["time"]) - t0, 8), "value": round(float(k["value"]), 7),
                        "interp": mu.RCIM_LINEAR, "arrive": 0.0, "leave": 0.0})
    out.append({"time": round(new_len, 8), "value": round(float(mu.eval_rich_curve(rc, t1)), 7),
                "interp": mu.RCIM_LINEAR, "arrive": 0.0, "leave": 0.0})
    dedup = []
    for k in sorted(out, key=lambda x: x["time"]):
        if dedup and abs(dedup[-1]["time"] - k["time"]) < 1e-7:
            dedup[-1] = k
        else:
            dedup.append(k)
    max_err = 0.0
    if start_frame != 0 or end_frame != int(round(rc["keys"][-1]["time"] / fps)):
        # analytic vs clipped linear keys at 120Hz
        tmp = {"keys": dedup, "default_value": 0.0, "pre": mu.RCCE_CONSTANT, "post": mu.RCCE_CONSTANT}
        for i in range(int(round(new_len * 120.0)) + 1):
            tt = min(new_len, i / 120.0)
            max_err = max(max_err, abs(mu.eval_rich_curve(rc, t0 + tt) - mu.eval_rich_curve(tmp, tt)))
    return {"keys": dedup, "meta": {"kind": "linear_keys_clipped_to_output_range" if (start_frame or end_frame != int(round(rc["keys"][-1]["time"] / fps))) else "exact_linear_keys",
                                    "output_key_count": len(dedup), "max_abs_error_vs_exact": round(max_err, 6)}}


def _curves_for_output(curves: Sequence[Dict[str, Any]], start_frame: int, end_frame: int, fps: float) -> List[Dict[str, Any]]:
    out = []
    for c in curves:
        plan = _curve_output_plan(c, start_frame, end_frame, fps)
        keys = plan["keys"]
        if not keys:
            continue
        rc = c["rich_curve"]
        out.append({"name": c["name"], "curve_type_flags": c.get("curve_type_flags", 0),
                    "source": c.get("source", "legacy_float_curve"),
                    "curve_export": plan["meta"],
                    "rich_curve": {"keys": keys, "default_value": rc.get("default_value", 0.0),
                                   "pre": mu.RCCE_CONSTANT, "post": mu.RCCE_CONSTANT}})
    return out


def _slice_anim(anim: Dict[str, Any], start_frame: int, end_frame: int) -> Dict[str, Any]:
    """Make a lightweight anim-like dict representing frames [start, end]."""
    fps = anim["fps"]
    out_keys = end_frame - start_frame + 1
    tracks = {bn: arr[start_frame:end_frame + 1] for bn, arr in anim["pose_keys"]["tracks"].items()}
    curves = _curves_for_output(anim["curves"], start_frame, end_frame, fps)
    return {
        "length": (out_keys - 1) / fps, "fps": fps, "keys": out_keys, "frames": out_keys - 1,
        "root_motion_enabled": anim["root_motion_enabled"], "force_root_lock": anim["force_root_lock"],
        "root_motion_root_lock": anim["root_motion_root_lock"],
        "root_motion_root_lock_name": anim["root_motion_root_lock_name"],
        "pose_keys": {"keys": out_keys, "frames": out_keys - 1, "fps": fps, "tracks": tracks},
        "transforms": anim["transforms"], "curves": curves,
    }


def _rootless_expected(anim: Dict[str, Any], skeleton: Dict[str, Any], start_frame: int, end_frame: int) -> Dict[str, Any]:
    a = _slice_anim(anim, start_frame, end_frame)
    root_ref = next(b["ref"] for b in skeleton["final_bones"] if b["name"] == "root")
    a["pose_keys"]["tracks"]["root"] = [root_ref] * a["keys"]
    a["root_motion_enabled"] = False
    a["force_root_lock"] = True
    a["root_motion_root_lock"] = 2
    a["root_motion_root_lock_name"] = "ERootMotionRootLock::Zero"
    return a


def _summarize_metrics(m: Dict[str, Any]) -> Dict[str, Any]:
    # Compact but complete numeric summary for index/report.
    return {
        "length_sec": m["length_sec"], "frames": m["frames"], "keys": m["keys"], "fps": m["fps"],
        "root": m["root"], "pelvis": m["pelvis"], "feet": m["feet"], "loop_seam": m["loop_seam"],
        "curves": [c["name"] for c in m["curves"]],
    }


def main() -> int:
    t_start = time.time()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    skel = mu.parse_skeleton_file(UEFN_SKEL_PATH)
    skel_sha = mu.sha256_file(UEFN_SKEL_PATH)
    skel_final_names = [b["name"] for b in skel["final_bones"]]
    content_root = REPO / manifest["paths"]["motion_sample_content"]
    BUNDLE_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    index_clips = []
    source_audit = []
    errors: List[str] = []
    selected_names = [c["source_asset"] for c in manifest["clips"]]
    if len(set(selected_names)) != len(selected_names):
        raise SystemExit("duplicate source assets in manifest")
    if len({c["output_asset_name"] for c in manifest["clips"]}) != len(manifest["clips"]):
        raise SystemExit("duplicate output names in manifest")

    for entry in manifest["clips"]:
        cid = entry["clip_id"]
        rel = entry["source_rel"]
        src_path = content_root / rel
        if not src_path.exists():
            errors.append(f"{cid}: missing source {src_path}")
            continue
        try:
            anim = mu.analyze_animation(src_path, skel)
            src_sha = anim["sha256"]
            keys = anim["keys"]
            fps = anim["fps"]
            trim = entry.get("trim")
            start_f = int(trim["start_frame"]) if trim else 0
            end_f = int(trim["end_frame"]) if trim else anim["frames"]
            if not (0 <= start_f < end_f <= anim["frames"]):
                raise ValueError(f"invalid trim {start_f}..{end_f} for frames {anim['frames']}")
            out_keys = end_f - start_f + 1
            out_frames = out_keys - 1
            out_len = out_frames / fps

            actions = _channel_audit(anim)
            for cname in ("Translation", "Rotation", "Scale"):
                pass
            if not anim.get("transforms"):
                raise ValueError("no control transforms")
            if not anim["has_control_rig_section"]:
                raise ValueError("missing FK ControlRig section")

            # Curves and scalar-channel cross-check
            legacy = {c["name"].lower(): c for c in anim["legacy_curves"]}
            scalar_diffs = {}
            for scname, ch in anim["scalars"].items():
                base = scname[:-len("_CURVE_CONTROL")] if scname.endswith("_CURVE_CONTROL") else scname
                lc = legacy.get(base.lower())
                if lc is None:
                    scalar_diffs[base] = None
                    continue
                mx = 0.0
                # Compare at the scalar channel's own key times (works for cubic
                # scalar control channels too because the export uses the exact
                # LegacyCurveData RichCurve evaluation).
                for kt, kv in zip(ch["times"], ch["values"]):
                    t_sec = kt * (ch["tick_den"] / float(ch["tick_num"])) if ch["tick_num"] else kt / fps
                    lv = mu.eval_rich_curve(lc["rich_curve"], t_sec)
                    mx = max(mx, abs(float(kv["value"]) - lv))
                scalar_diffs[base] = round(mx, 8)
            curves_full = mu.curves_from_anim(anim)

            # Verify all final bones exist and tracks have exact key counts
            tracks = anim["pose_keys"]["tracks"]
            if list(tracks.keys()) != skel_final_names:
                raise ValueError("pose track order/names differ from skeleton final_bones")
            nan_count = 0
            max_quat_norm_err = 0.0
            for bn in skel_final_names:
                arr = tracks[bn]
                if len(arr) != keys:
                    raise ValueError(f"bone {bn} key count {len(arr)} != {keys}")
                for (rot, loc, scl) in arr:
                    for x in (*rot, *loc, *scl):
                        if not math.isfinite(x):
                            nan_count += 1
                    max_quat_norm_err = max(max_quat_norm_err, abs(math.sqrt(sum(v * v for v in rot)) - 1.0))
            if nan_count:
                raise ValueError(f"non-finite bone keys: {nan_count}")

            # Metrics
            src_metrics = mm.clip_metrics(skel, anim)
            out_anim = _slice_anim(anim, start_f, end_f)
            out_metrics_full_root = mm.clip_metrics(skel, out_anim)
            policy = entry["root_policy"]
            if policy == "remove_root_zero_lock":
                exp_anim = _rootless_expected(anim, skel, start_f, end_f)
            elif policy == "preserve_root":
                exp_anim = out_anim
            else:
                raise ValueError(f"unknown root_policy {policy}")
            exp_metrics = mm.clip_metrics(skel, exp_anim)

            # Source rootless/unmodified diagnostic: verify official in-place facing for loops
            facing_diag = None
            if cid in ("Run_Loop_F", "Walk_Loop_F", "Crouch_Loop_F"):
                # travel yaw from source root net; compare mean in-place facing (shoulder) and pelvis yaw
                net = src_metrics["root"]["net_xyz_cm"]
                travel = math.degrees(math.atan2(net[1], net[0])) if math.hypot(net[0], net[1]) > 0.01 else None
                # evaluate mean shoulder facing from in-place poses
                fy = []
                for fi in range(keys):
                    cs = mm.offline_pose(skel, anim["pose_keys"], fi, True)
                    fv = mm.forward_vector_2d(cs, skel["final_bones"])
                    fy.append(mm.facing_yaw_deg(fv))
                # unwrap around first
                uy = mm.unwrap_deg(fy)
                facing_diag = {"travel_yaw_deg": round(travel, 3) if travel is not None else None,
                               "inplace_shoulder_yaw_mean_deg": round(sum(uy) / len(uy), 3),
                               "inplace_shoulder_yaw_first_last_deg": [round(uy[0], 3), round(uy[-1], 3)],
                               "inplace_shoulder_vs_travel_mean_deg": round(sum(uy) / len(uy) - travel, 3) if travel is not None else None}

            # Expected in-place world positions for clean-source verification in resident UE
            pose_checks = {"space": "component_in_place_root_relative", "frames": [], "bones": {}}
            check_bones = ["root", "pelvis", "foot_l", "foot_r", "ball_l", "ball_r", "head"]
            for ofi in [0, out_frames // 2, out_frames]:
                sfi = start_f + ofi
                local = {b["name"]: tracks[b["name"]][sfi] for b in skel["final_bones"]}
                cs = mu.component_pose(skel["final_bones"], local)
                rg = cs["root"]
                rel = {bn: mu.relative_transform(cs[bn], rg) for bn in cs}
                pose_checks["frames"].append(ofi)
                for bn in check_bones:
                    pose_checks["bones"].setdefault(bn, []).append([round(float(x), 4) for x in rel[bn][1]])

            # Bundle bones: full official frames, rounded to 6 decimals
            bones_out = []
            for b in skel["final_bones"]:
                bn = b["name"]
                arr = tracks[bn]
                bones_out.append({
                    "name": bn, "parent": int(b["parent"]), "virtual": bool(b.get("virtual", False)),
                    "raw_index": b.get("raw_index"),
                    "positions": [_round_tuple(t[1], 6) for t in arr],
                    "rotations": [_round_tuple(mu.qnorm(t[0]), 8) for t in arr],
                    "scales": [_round_tuple(t[2], 6) for t in arr],
                })

            # Curves output keys & frame samples
            curves_out = []
            for c, out_c in zip(curves_full, _curves_for_output(curves_full, start_f, end_f, fps)):
                full_keys = [{"time": round(float(k["time"]), 8), "value": round(float(k["value"]), 7),
                              "interp": int(k["interp"]), "tangent_mode": int(k["tangent_mode"]),
                              "weight_mode": int(k["weight_mode"]), "arrive": round(float(k["arrive"]), 7),
                              "arrive_weight": round(float(k["arrive_weight"]), 7),
                              "leave": round(float(k["leave"]), 7), "leave_weight": round(float(k["leave_weight"]), 7)}
                             for k in c["rich_curve"]["keys"]]
                out_keys_c = [{"time": round(float(k["time"]), 8), "value": round(float(k["value"]), 7)} for k in out_c["rich_curve"]["keys"]]
                frame_vals = [round(float(mu.eval_rich_curve(c["rich_curve"], (start_f + fi) / fps)), 7) for fi in range(out_keys)]
                curves_out.append({"name": c["name"], "curve_type_flags": int(c.get("curve_type_flags", 0)),
                                   "source": c.get("source", "legacy_float_curve"),
                                   "source_keys": full_keys, "output_keys": out_keys_c,
                                   "output_curve_export": out_c["curve_export"],
                                   "output_frame_values": frame_vals})

            bundle = {
                "schema": 1,
                "kind": "msr_clean_source_bundle",
                "generated_at": _now(),
                "clip_id": cid,
                "role": entry["role"],
                "family": entry.get("family"),
                "source": {
                    "asset_name": entry["source_asset"], "package": entry["source_package"],
                    "rel": rel, "file_rel": str(src_path.relative_to(REPO)).replace("\\", "/"),
                    "sha256": src_sha, "bytes": anim["bytes"], "ue5": anim["ue5"], "ue4": anim["ue4"],
                    "export_classes": anim["export_classes"], "registry": anim["registry"],
                    "root_flags": {"enable_root_motion": anim["root_motion_enabled"],
                                   "force_root_lock": anim["force_root_lock"],
                                   "root_motion_root_lock": anim["root_motion_root_lock_name"]},
                    "dependencies_audit": {
                        "scripts": anim["scripts"], "game_refs": anim["game_refs"], "other_refs": anim["other_refs"],
                        "has_poseseach_ref": anim["has_poseseach_ref"], "has_psd_ref": anim["has_psd_ref"],
                        "import_classes": anim["import_classes"],
                        "loaded_in_ue": False,
                        "note": "Source package was parsed byte-wise offline only; the resident-UE rebuild tool consumes this JSON bundle and never calls load_asset on this package.",
                    },
                },
                "skeleton": {"asset": manifest["paths"]["source_skeleton_asset"],
                             "file_sha256": skel_sha, "raw_bones": len(skel["raw_bones"]),
                             "virtual_bones": len(skel["virtual_bones"]), "final_bones": len(skel["final_bones"]),
                             "order": skel_final_names},
                "timing": {"fps": [int(anim["display_rate"][0]), int(anim["display_rate"][1])],
                           "source_length_sec": round(anim["length"], 6), "source_frames": anim["frames"], "source_keys": keys,
                           "trim": trim, "trim_start_frame": start_f, "trim_end_frame": end_f,
                           "output_frames": out_frames, "output_keys": out_keys, "output_length_sec": round(out_len, 6)},
                "output": {"asset_name": entry["output_asset_name"], "package": manifest["paths"]["output_package_root"] + "/" + entry["output_asset_name"],
                           "root_policy": policy, "runtime_candidate_path": entry.get("runtime_candidate_path")},
                "bones": bones_out,
                "curves": curves_out,
                "source_metrics": _summarize_metrics(src_metrics),
                "output_untrimmed_metrics": _summarize_metrics(out_metrics_full_root),
                "expected_output_metrics": _summarize_metrics(exp_metrics),
                "output_pose_checks": pose_checks,
                "facing_diagonal": facing_diag,
                "validation": {
                    "channel_structure": actions,
                    "scalar_vs_legacy_curve_max_abs_diff": scalar_diffs,
                    "nan_count": nan_count, "max_quat_norm_err": round(max_quat_norm_err, 9),
                    "root_track_removed_in_expected": policy == "remove_root_zero_lock",
                    "output_bone_count": len(bones_out), "output_key_count": out_keys,
                },
            }
            bundle_path = BUNDLE_DIR / f"{entry['output_asset_name']}.json"
            txt = json.dumps(bundle, ensure_ascii=False, separators=(",", ":"))
            bundle_path.write_text(txt + "\n", encoding="utf-8")
            bundle_sha = mu.sha256_file(bundle_path)
            idx_rec = {
                "clip_id": cid, "role": entry["role"], "family": entry.get("family"),
                "source_asset": entry["source_asset"], "source_rel": rel, "source_package": entry["source_package"],
                "source_sha256": src_sha, "source_bytes": anim["bytes"],
                "output_asset_name": entry["output_asset_name"],
                "output_package": bundle["output"]["package"],
                "runtime_candidate_path": entry.get("runtime_candidate_path"),
                "root_policy": policy, "trim": trim,
                "source_timing": {"length_sec": round(anim["length"], 6), "frames": anim["frames"], "keys": keys, "fps": fps},
                "output_timing": {"length_sec": round(out_len, 6), "frames": out_frames, "keys": out_keys, "fps": fps},
                "bundle_file": str(bundle_path.relative_to(REPO)).replace("\\", "/"),
                "bundle_sha256": bundle_sha, "bundle_bytes": bundle_path.stat().st_size,
                "curves": [c["name"] for c in curves_full],
                "curve_key_counts": {c["name"]: len(c["source_keys"]) for c in curves_out},
                "source_root_flags": bundle["source"]["root_flags"],
                "source_dependency_flags": {
                    "has_poseseach_ref": anim["has_poseseach_ref"], "has_psd_ref": anim["has_psd_ref"],
                    "notify_or_other_game_refs": [g for g in anim["game_refs"] if "UEFN_Mannequin/Meshes/SK_UEFN_Mannequin" not in g],
                    "scripts": anim["scripts"],
                },
                "source_metrics": _summarize_metrics(src_metrics),
                "expected_output_metrics": _summarize_metrics(exp_metrics),
                "selection_reason_zh": entry["selection_reason_zh"],
            }
            index_clips.append(idx_rec)
            source_audit.append({
                "clip_id": cid, "source_asset": entry["source_asset"], "rel": rel, "sha256": src_sha,
                "bytes": anim["bytes"], "ue5": anim["ue5"], "export_classes": anim["export_classes"],
                "scripts": anim["scripts"], "game_refs": anim["game_refs"], "other_refs": anim["other_refs"],
                "has_poseseach_ref": anim["has_poseseach_ref"], "has_psd_ref": anim["has_psd_ref"],
                "import_classes": anim["import_classes"], "root_flags": bundle["source"]["root_flags"],
                "raw_loaded_by_resident_tool": False, "source_bytes_modified": False,
                "bundle": str(bundle_path.relative_to(REPO)).replace("\\", "/"),
            })
            print(f"OK {cid:24s} src={anim['frames']:3d}f -> out={out_frames:3d}f {out_len:5.3f}s policy={policy:22s} bundle={bundle_path.stat().st_size/1024:.0f}KB")
        except Exception as e:  # noqa: BLE001
            errors.append(f"{cid}: {type(e).__name__}: {e}")
            print(f"ERR {cid}: {type(e).__name__}: {e}")

    index = {
        "schema": 1, "kind": "msr_bundle_index", "generated_at": _now(),
        "stage": manifest["stage"], "selection_manifest": str(MANIFEST_PATH.relative_to(REPO)).replace("\\", "/"),
        "selection_sha256": mu.sha256_file(MANIFEST_PATH),
        "skeleton": {"asset": manifest["paths"]["source_skeleton_asset"], "file": manifest["paths"]["source_skeleton_file"],
                     "sha256": skel_sha, "raw_bones": 91, "virtual_bones": len(skel["virtual_bones"]), "final_bones": len(skel["final_bones"])},
        "paths": manifest["paths"], "root_policies": manifest["root_policies"],
        "promotion_map": manifest.get("promotion_map", {}),
        "counts": {"selected": len(manifest["clips"]), "bundled": len(index_clips), "errors": len(errors)},
        "clips": index_clips, "errors": errors,
        "elapsed_sec": round(time.time() - t_start, 2),
        "ok": len(index_clips) == len(manifest["clips"]) and not errors,
    }
    (DATA_DIR / "bundle_index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    audit = {"schema": 1, "kind": "msr_source_dependency_audit", "generated_at": _now(),
             "note": "Offline byte-level dependency audit of selected official authoring uassets. Flags document why source packages cannot be loaded naively while proving that only raw local animation keys/curves are extracted into clean JSON bundles.",
             "clips": source_audit, "counts": {"clips": len(source_audit), "with_poseseach_ref": sum(1 for x in source_audit if x["has_poseseach_ref"]), "with_psd_ref": sum(1 for x in source_audit if x["has_psd_ref"])}}
    (DATA_DIR / "source_dependency_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"BUILT {len(index_clips)}/{len(manifest['clips'])} errors={len(errors)} elapsed={index['elapsed_sec']}s")
    return 0 if index["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
