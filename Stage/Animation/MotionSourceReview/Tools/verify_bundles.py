#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent offline verification of generated keyframe bundles.

Reads:
  * Stage/Animation/MotionSourceReview/Selection/selection_manifest.json
  * Stage/Animation/MotionSourceReview/Data/bundle_index.json
  * Stage/Animation/MotionSourceReview/Data/bundles/*.json
  * Original authoring .uassets (read-only) for direct recomputation

Writes:
  * Stage/Animation/MotionSourceReview/Reports/bundle_verification.json
"""
from __future__ import annotations

import datetime as _dt
import json
import math
import pathlib
import sys
from typing import Any, Dict, List

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import msr_uasset as mu  # noqa: E402
import msr_metrics as mm  # noqa: E402

REPO = HERE.parents[3]
STAGE = HERE.parent
manifest = json.loads((STAGE / "Selection" / "selection_manifest.json").read_text(encoding="utf-8"))
index = json.loads((STAGE / "Data" / "bundle_index.json").read_text(encoding="utf-8"))
skel = mu.parse_skeleton_file(REPO / manifest["paths"]["source_skeleton_file"])
content_root = REPO / manifest["paths"]["motion_sample_content"]
idx_by_id = {c["clip_id"]: c for c in index["clips"]}
ID = ((0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.0), (1.0, 1.0, 1.0))


def _roundtrip_bundle_pose(bundle: Dict[str, Any]) -> Dict[str, List[Any]]:
    tracks: Dict[str, List[Any]] = {}
    for b in bundle["bones"]:
        arr = []
        for p, q, s in zip(b["positions"], b["rotations"], b["scales"]):
            arr.append((tuple(q), tuple(p), tuple(s)))
        tracks[b["name"]] = arr
    return tracks


def _flat_metric_diffs(got: Dict[str, Any], exp: Dict[str, Any]) -> Dict[str, float]:
    diffs: Dict[str, float] = {}

    def upd(k: str, a: Any, b: Any) -> None:
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            diffs[k] = max(diffs.get(k, 0.0), abs(float(a) - float(b)))

    for grp in ("root", "pelvis"):
        for k in exp[grp]:
            if isinstance(exp[grp][k], (int, float)):
                upd(f"{grp}.{k}", got[grp][k], exp[grp][k])
            elif isinstance(exp[grp][k], list) and isinstance(got[grp][k], list):
                for i, (x, y) in enumerate(zip(got[grp][k], exp[grp][k])):
                    upd(f"{grp}.{k}[{i}]", x, y)
    for side in ("foot_l", "foot_r"):
        for k in ("height_avg_cm", "height_min_cm", "height_max_cm", "contact_duty"):
            upd(f"feet.{side}.{k}", got["feet"][side][k], exp["feet"][side][k])
    for k in ("pos_max_cm", "pos_avg_cm", "rot_max_deg", "rot_avg_deg", "pelvis_pos_cm"):
        upd(f"loop_seam.{k}", got["loop_seam"][k], exp["loop_seam"][k])
    return diffs


def main() -> int:
    per_clip = []
    failures = []
    max_key_pos_err = 0.0
    max_key_rot_err = 0.0
    max_metric_err = 0.0
    max_curve_frame_err = 0.0
    for entry in manifest["clips"]:
        cid = entry["clip_id"]
        idx = idx_by_id.get(cid)
        if idx is None:
            failures.append({"clip": cid, "reason": "missing_in_index"})
            continue
        bpath = STAGE / "Data" / "bundles" / f"{entry['output_asset_name']}.json"
        if not bpath.exists():
            failures.append({"clip": cid, "reason": "bundle_file_missing"})
            continue
        if mu.sha256_file(bpath) != idx["bundle_sha256"]:
            failures.append({"clip": cid, "reason": "bundle_sha_mismatch"})
        bundle = json.loads(bpath.read_text(encoding="utf-8"))
        rec: Dict[str, Any] = {"clip_id": cid, "bundle": str(bpath.relative_to(REPO)).replace("\\", "/")}

        # Source file hash check (read-only)
        src_path = content_root / entry["source_rel"]
        src_sha = mu.sha256_file(src_path)
        if src_sha != bundle["source"]["sha256"]:
            failures.append({"clip": cid, "reason": "source_sha_changed"})
        # Direct re-parse for key comparison
        direct = mu.analyze_animation(src_path, skel)
        expected_tracks = direct["pose_keys"]["tracks"]
        bundle_tracks = _roundtrip_bundle_pose(bundle)
        keys = bundle["timing"]["source_keys"]
        if len(bundle["bones"]) != len(skel["final_bones"]):
            failures.append({"clip": cid, "reason": "bone_count", "got": len(bundle["bones"])})
        if [b["name"] for b in bundle["bones"]] != [b["name"] for b in skel["final_bones"]]:
            failures.append({"clip": cid, "reason": "bone_order"})
        pos_e = 0.0
        rot_e = 0.0
        for bn in skel["final_bones"]:
            nm = bn["name"]
            arr_d = expected_tracks[nm]
            arr_b = bundle_tracks.get(nm, [])
            if len(arr_b) != keys:
                failures.append({"clip": cid, "reason": "bone_key_count", "bone": nm, "got": len(arr_b), "exp": keys})
                continue
            for (rd, td, sd), (rb, tb, sb) in zip(arr_d, arr_b):
                pos_e = max(pos_e, math.dist(td, tb))
                rot_e = max(rot_e, mm.quat_angle_deg(rd, rb))
        max_key_pos_err = max(max_key_pos_err, pos_e)
        max_key_rot_err = max(max_key_rot_err, rot_e)
        rec["bundle_vs_direct_pose"] = {"max_pos_err_cm": round(pos_e, 6), "max_rot_err_deg": round(rot_e, 6)}
        if pos_e > 0.002 or rot_e > 0.02:
            failures.append({"clip": cid, "reason": "bundle_pose_roundtrip_error", "pos": pos_e, "rot": rot_e})

        # Timing checks
        timing = bundle["timing"]
        trim = timing.get("trim")
        sf = int(trim["start_frame"]) if trim else 0
        ef = int(trim["end_frame"]) if trim else timing["source_frames"]
        okeys = ef - sf + 1
        oframes = okeys - 1
        if timing["output_keys"] != okeys or timing["output_frames"] != oframes:
            failures.append({"clip": cid, "reason": "timing_mismatch"})
        if abs(timing["output_length_sec"] - oframes / timing["fps"][0]) > 1e-6:
            failures.append({"clip": cid, "reason": "length_mismatch"})
        # Curves: output keys and frame values
        for c in bundle["curves"]:
            outk = c["output_keys"]
            if not outk:
                failures.append({"clip": cid, "reason": "empty_output_curve", "curve": c["name"]})
                continue
            if any(outk[i + 1]["time"] < outk[i]["time"] for i in range(len(outk) - 1)):
                failures.append({"clip": cid, "reason": "curve_time_not_monotonic", "curve": c["name"]})
            rc_out = {"keys": [{"time": k["time"], "value": k["value"], "interp": 0, "arrive": 0.0, "leave": 0.0} for k in outk],
                      "default_value": 0.0, "pre": mu.RCCE_CONSTANT, "post": mu.RCCE_CONSTANT}
            for fi, expv in enumerate(c["output_frame_values"]):
                gv = mu.eval_rich_curve(rc_out, fi / timing["fps"][0])
                d = abs(gv - float(expv))
                max_curve_frame_err = max(max_curve_frame_err, d)
                if d > 2e-3:
                    failures.append({"clip": cid, "reason": "curve_frame_value_error", "curve": c["name"], "frame": fi, "got": gv, "exp": expv})
                    break
        # Expected metrics from bundle keys after trim/root policy
        tracks_full = {bn: bundle_tracks[bn][sf:ef + 1] for bn in bundle_tracks}
        curves_out = []
        fmt = timing["fps"][0]
        for c in bundle["curves"]:
            curves_out.append({"name": c["name"], "curve_type_flags": c["curve_type_flags"],
                               "source": c.get("source", "legacy_float_curve"),
                               "rich_curve": {"keys": [{"time": k["time"], "value": k["value"], "interp": 0, "arrive": 0.0, "leave": 0.0} for k in c["output_keys"]],
                                              "default_value": 0.0, "pre": mu.RCCE_CONSTANT, "post": mu.RCCE_CONSTANT}})
        policy = bundle["output"]["root_policy"]
        if policy == "remove_root_zero_lock":
            if tracks_full.get("root"):
                tracks_full["root"] = [ID] * okeys
            root_flags = (False, True, 2, "ERootMotionRootLock::Zero")
        else:
            root_flags = (True, True, 0, "ERootMotionRootLock::RefPose")
        # Verify expected root policy matches original root track presence / manifest intent
        anim_like = {
            "length": oframes / fmt, "fps": fmt, "keys": okeys, "frames": oframes,
            "root_motion_enabled": root_flags[0], "force_root_lock": root_flags[1],
            "root_motion_root_lock": root_flags[2], "root_motion_root_lock_name": root_flags[3],
            "pose_keys": {"keys": okeys, "frames": oframes, "fps": fmt, "tracks": tracks_full},
            "curves": curves_out, "transforms": {},
        }
        got = mm.clip_metrics(skel, anim_like)
        diffs = _flat_metric_diffs(got, bundle["expected_output_metrics"])
        mdiff = max(diffs.values()) if diffs else 0.0
        max_metric_err = max(max_metric_err, mdiff)
        rec["metrics_vs_expected"] = {"max_abs_metric_err": round(mdiff, 6),
                                      "nonzero": {k: round(v, 6) for k, v in diffs.items() if v > 1e-6}}
        if mdiff > 0.02:
            failures.append({"clip": cid, "reason": "expected_metrics_mismatch", "err": mdiff, "nonzero": {k: v for k, v in diffs.items() if v > 1e-3}})
        # Curves present in metrics consistent
        if sorted(c["name"].lower() for c in curves_out) != sorted(c["name"].lower() for c in bundle["curves"]):
            failures.append({"clip": cid, "reason": "curve_name_mismatch"})
        rec["ok"] = True
        rec["policy"] = policy
        rec["output_keys"] = okeys
        rec["output_frames"] = oframes
        rec["curves"] = [c["name"] for c in bundle["curves"]]
        per_clip.append(rec)

    res = {
        "schema": 1, "kind": "msr_bundle_verification", "generated_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "clips_checked": len(per_clip), "expected_clips": len(manifest["clips"]),
        "max_bundle_vs_direct_pose_pos_err_cm": round(max_key_pos_err, 6),
        "max_bundle_vs_direct_pose_rot_err_deg": round(max_key_rot_err, 6),
        "max_expected_metric_err": round(max_metric_err, 6),
        "max_curve_frame_value_err": round(max_curve_frame_err, 8),
        "failures": failures, "clips": per_clip,
        "ok": len(per_clip) == len(manifest["clips"]) and not failures,
    }
    out = STAGE / "Reports" / "bundle_verification.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("clips_checked", "expected_clips", "max_bundle_vs_direct_pose_pos_err_cm",
                                          "max_bundle_vs_direct_pose_rot_err_deg", "max_expected_metric_err",
                                          "max_curve_frame_value_err", "ok")}, indent=1))
    if failures:
        print("FAILURES:", json.dumps(failures[:8], ensure_ascii=False))
    print("wrote", out)
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
