#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline validation of msr_uasset.py against real resident-UE evidence.

Pure read-only / no Unreal process is started.  Evidence inputs already present
in the repository:
  * Saved/MotionExtra/Backups/20261222-164825_motion_extra/probe_facing.json
  * Saved/MotionExtra/Backups/20261222-164825_motion_extra/measure_candidates.json
  * docs/UE5/MOTION_TRANSFER_ASSETS.json + Saved/MotionTransfer/Reports/mt_clean_v3_20261222
  * docs/UE5/MOTION_EXTRA_ASSETS.json + Saved/MotionExtra/Reports/mt_extra_v1_20261222

Usage:
  python Stage/Animation/MotionSourceReview/Tools/verify_against_live.py [--write]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import math
import pathlib
import sys
from typing import Any, Dict, List, Sequence

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import msr_uasset as mu  # noqa: E402

REPO = HERE.parents[3]
UEFN_SKEL = REPO / "Content/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin.uasset"
MANNY_SKEL = REPO / "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin.uasset"
CACHE_CONTENT = REPO / "Stage/Fab/MotionSample/Content"
CACHE_ANIM = CACHE_CONTENT / "Characters/UEFN_Mannequin/Animations"
EXTRA_BDIR = REPO / "Saved/MotionExtra/Backups/20261222-164825_motion_extra"
REPORT_DIR_T = REPO / "Saved/MotionTransfer/Reports/mt_clean_v3_20261222"
REPORT_DIR_X = REPO / "Saved/MotionExtra/Reports/mt_extra_v1_20261222"
OUT_ANIMS = REPO / "Content/Guard/MotionTransfer/Anims"


def _mod360_diff(a: float, b: float) -> float:
    return abs(((a - b + 180.0) % 360.0) - 180.0)


def inplace_component_pose(skeleton: Dict[str, Any], pose_keys: Dict[str, Any], frame: int,
                           in_place: bool = True) -> Dict[str, Any]:
    """Component-space pose matching UE pose sampling.

    UE get_anim_pose_at_frame with extract_root_motion=False:
      * bForceRootLock=true  -> root locked to reference pose (in-place pose).
      * bForceRootLock=false -> root track stays in the evaluated component pose.
    final_bones (raw + virtual) are used so the bone count matches UE (93 for UEFN).
    """
    local = {bn: pose_keys["tracks"][bn][frame] for bn in pose_keys["tracks"]}
    cs = mu.component_pose(skeleton["final_bones"], local)
    if not in_place:
        return cs
    rg = cs["root"]
    return {bn: mu.relative_transform(cs[bn], rg) for bn in cs}


def sample_frames(nf: int, limit: int = 160, denom: float = 140.0) -> List[int]:
    step = 1 if nf <= limit else max(1, int(math.ceil(nf / denom)))
    fr = list(range(0, nf + 1, step))
    if fr[-1] != nf:
        fr.append(nf)
    return fr


def check_probe_facing(uefn_skel: Dict[str, Any]) -> Dict[str, Any]:
    probe = json.loads((EXTRA_BDIR / "probe_facing.json").read_text(encoding="utf-8"))
    mapping = {
        "FL": "Run/M_Relaxed_Run_Loop_FL",
        "FR": "Run/M_Relaxed_Run_Loop_FR",
        "SlideOutCrouch": "Slide/M_Neutral_Slide_FootOut_Out_Idle_Crouch",
        "CrouchBreak01": "Idle/M_Neutral_Crouch_Idle_Break_v01",
    }
    checks = 0
    max_pos = 0.0
    max_pitch = 0.0
    max_yaw = 0.0
    worst = None
    per_clip = {}
    for clip, rel in mapping.items():
        a = mu.analyze_animation(CACHE_ANIM / f"{rel}.uasset", uefn_skel)
        cp_max = 0.0
        for fs, bl in probe[clip].items():
            fi = int(fs)
            cs = inplace_component_pose(uefn_skel, a["pose_keys"], fi)
            for bn, pr in bl.items():
                g = cs[bn]
                e_pos = math.dist(pr["t"], g[1])
                pitch, yaw, _roll = mu.rotator_from_quat_ue(g[0])
                e_pitch = abs(pitch - pr["pitch"])
                e_yaw = _mod360_diff(yaw, pr["yaw"])
                checks += 1
                if e_pos > max_pos:
                    max_pos = e_pos
                    worst = {"clip": clip, "frame": fi, "bone": bn, "pos_err_cm": round(e_pos, 6)}
                max_pitch = max(max_pitch, e_pitch)
                max_yaw = max(max_yaw, e_yaw)
                cp_max = max(cp_max, e_pos)
        per_clip[clip] = {"frames_checked": sorted(int(k) for k in probe[clip]), "max_pos_err_cm": round(cp_max, 6)}
    return {"checks": checks, "max_pos_err_cm": round(max_pos, 6), "max_pitch_err_deg": round(max_pitch, 6),
            "max_yaw_err_deg": round(max_yaw, 6), "worst": worst, "per_clip": per_clip,
            "pass": checks == 200 and max_pos < 0.02 and max_pitch < 0.1 and max_yaw < 0.1}


def _compare_report_samples(skeleton: Dict[str, Any], a: Dict[str, Any], report: Dict[str, Any],
                             sample_key: str = "frame", bones=("root", "pelvis", "foot_l", "foot_r", "ball_l", "ball_r")) -> Dict[str, Any]:
    tracks = a["pose_keys"]["tracks"]
    nf = a["frames"]
    fps = a["fps"]
    curves_l = {c["name"].lower(): c for c in a["curves"]}
    max_pos = 0.0
    max_curve = 0.0
    checked_bones = 0
    checked_curves = 0
    worst_bone = None
    worst_curve = None
    samples = report.get("samples") or []
    cache: Dict[int, Dict[str, Any]] = {}
    for s in samples:
        fi = int(s.get(sample_key, s.get("frame", 0)))
        fi = max(0, min(nf, fi))
        if fi not in cache:
            cache[fi] = inplace_component_pose(skeleton, a["pose_keys"], fi, in_place=True)
        cs = cache[fi]
        for bn, pos in (s.get("bones") or {}).items():
            if bn not in cs:
                continue
            # Live report pose samples are root-relative (in-place) for GASP assets.
            gt = cs[bn][1]
            e = math.sqrt(sum((float(pos[i]) - gt[i]) ** 2 for i in range(len(pos))))
            checked_bones += 1
            if e > max_pos:
                max_pos = e
                worst_bone = {"frame": fi, "bone": bn, "live": pos, "offline": [round(x, 4) for x in gt]}
        for cn, cv in (s.get("curves") or {}).items():
            c = curves_l.get(str(cn).lower())
            if c is None:
                continue
            t = fi / fps
            val = mu.eval_rich_curve(c["rich_curve"], t)
            e = abs(val - float(cv))
            checked_curves += 1
            if e > max_curve:
                max_curve = e
                worst_curve = {"frame": fi, "curve": cn, "live": float(cv), "offline": val}
    return {"samples": len(samples), "bone_points_checked": checked_bones, "curve_points_checked": checked_curves,
            "max_bone_pos_err_cm": round(max_pos, 6), "worst_bone": worst_bone,
            "max_curve_err": round(max_curve, 6), "worst_curve": worst_curve}


def check_measure_candidates(uefn_skel: Dict[str, Any]) -> Dict[str, Any]:
    live = json.loads((EXTRA_BDIR / "measure_candidates.json").read_text(encoding="utf-8"))["clips"]
    limits = {"root_loc_cm": 0.02, "root_path_cm": 0.05, "root_rot_deg": 0.1,
              "pelvis_cm": 0.02, "seam_cm": 0.02, "foot_cm": 0.02, "duty": 0.0002}
    maxima = {k: 0.0 for k in ("root_loc_cm", "root_path_cm", "root_max_cm", "root_speed_cm_s", "root_rot_deg",
                               "pelvis_avg_cm", "pelvis_min_cm", "pelvis_max_cm", "pelvis_span_x_cm",
                               "pelvis_span_y_cm", "seam_cm", "full_pose_seam_max_cm", "full_pose_seam_avg_cm",
                               "foot_avg_cm", "foot_min_cm", "foot_max_cm", "duty")}
    clips_out = {}
    failures = []
    for cid, rec in live.items():
        rel = rec["package"][len("/Game/"):] + ".uasset"
        a = mu.analyze_animation(CACHE_CONTENT / rel, uefn_skel)
        nf = a["frames"]
        length = a["length"]
        fps = a["fps"]
        tracks = a["pose_keys"]["tracks"]
        curves_l = {c["name"].lower(): c for c in a["curves"]}
        live_curves = sorted(x.lower() for x in (rec.get("curves") or []))
        ours_curves = sorted(curves_l)
        errs: Dict[str, float] = {}
        if live_curves != ours_curves:
            failures.append({"clip": cid, "reason": "curve_names", "live": live_curves, "offline": ours_curves})

        # Root track evaluation, sampled as ue_measure_candidates.py does.
        rstep = 1 if nf <= 260 else max(1, int(math.ceil(nf / 220.0)))
        rframes = list(range(0, nf + 1, rstep))
        if rframes[-1] != nf:
            rframes.append(nf)
        root_samples = {}
        for fi in rframes:
            rt = tracks["root"][fi]
            pitch, yaw, roll = mu.rotator_from_quat_ue(rt[0])
            root_samples[fi] = {"f": fi, "t": length * fi / float(nf) if nf else 0.0,
                                "loc": list(rt[1]), "rot": [pitch, yaw, roll]}
        lr = rec["root"]
        if lr:
            p0 = root_samples[rframes[0]]["loc"]
            pn = root_samples[rframes[-1]]["loc"]
            path = sum(math.dist(root_samples[rframes[i]]["loc"][:2], root_samples[rframes[i + 1]]["loc"][:2])
                       for i in range(len(rframes) - 1))
            mx = max(math.hypot(root_samples[f]["loc"][0] - p0[0], root_samples[f]["loc"][1] - p0[1]) for f in rframes)
            net = [pn[i] - p0[i] for i in range(3)]
            errs["root_loc_cm"] = max(abs(net[i] - lr["net_xyz_cm"][i]) for i in range(3))
            errs["root_path_cm"] = abs(path - lr["path_xy_cm"])
            errs["root_max_cm"] = abs(mx - lr["max_xy_cm"])
            errs["root_speed_cm_s"] = abs(path / length - lr["avg_speed_cm_s"]) if length else 0.0
            rrot = 0.0
            for key in ("first", "mid", "last"):
                ls = lr[key]
                os = root_samples.get(int(ls["f"]))
                if os is None:
                    continue
                errs["root_loc_cm"] = max(errs["root_loc_cm"], max(abs(os["loc"][i] - ls["loc"][i]) for i in range(3)))
                for i in range(3):
                    rrot = max(rrot, _mod360_diff(os["rot"][i], ls["rot"][i]))
            errs["root_rot_deg"] = rrot

        # Pose metrics, sampled as ue_measure_candidates.py does.  Root-locked
        # clips evaluate in-place; non-locked clips keep root track in the pose.
        pose_in_place = bool(a["force_root_lock"])
        pframes = sample_frames(nf)
        cs = {f: inplace_component_pose(uefn_skel, a["pose_keys"], f, in_place=pose_in_place) for f in pframes}
        pz = [cs[f]["pelvis"][1][2] for f in pframes]
        pxy = [cs[f]["pelvis"][1][:2] for f in pframes]
        lh = rec["pelvis_height_cm"]
        errs["pelvis_avg_cm"] = abs(sum(pz) / len(pz) - lh["avg"])
        errs["pelvis_min_cm"] = abs(min(pz) - lh["min"])
        errs["pelvis_max_cm"] = abs(max(pz) - lh["max"])
        errs["pelvis_span_x_cm"] = abs((max(x for x, _ in pxy) - min(x for x, _ in pxy)) - rec["pelvis_xy_span_cm"][0])
        errs["pelvis_span_y_cm"] = abs((max(y for _, y in pxy) - min(y for _, y in pxy)) - rec["pelvis_xy_span_cm"][1])
        seam_err = 0.0
        for bn in ("pelvis", "foot_l", "foot_r", "ball_l", "ball_r"):
            d = math.dist(cs[pframes[0]][bn][1], cs[pframes[-1]][bn][1])
            seam_err = max(seam_err, abs(d - rec["loop_seam_cm"][bn]))
        errs["seam_cm"] = seam_err
        fps_ = sample_frames(nf)
        if "full_pose_seam" in rec and rec["full_pose_seam"]:
            c0 = cs[0]
            cN = cs[nf]
            ds = [math.dist(c0[bn][1], cN[bn][1]) for bn in c0]
            errs["full_pose_seam_max_cm"] = abs(max(ds) - rec["full_pose_seam"]["max_cm"])
            errs["full_pose_seam_avg_cm"] = abs(sum(ds) / len(ds) - rec["full_pose_seam"]["avg_cm"])
            if rec["full_pose_seam"].get("bones") != len(c0):
                failures.append({"clip": cid, "reason": "pose_bone_count", "live": rec["full_pose_seam"].get("bones"), "offline": len(c0)})
        for side in ("foot_l", "foot_r"):
            hz = [cs[f][side][1][2] for f in pframes]
            lfh = rec[side + "_height_cm"]
            errs["foot_avg_cm"] = max(errs.get("foot_avg_cm", 0.0), abs(sum(hz) / len(hz) - lfh["avg"]))
            errs["foot_min_cm"] = max(errs.get("foot_min_cm", 0.0), abs(min(hz) - lfh["min"]))
            errs["foot_max_cm"] = max(errs.get("foot_max_cm", 0.0), abs(max(hz) - lfh["max"]))
        for cn in ("contact_l", "contact_r"):
            c = curves_l.get(cn)
            if c is not None:
                vals = [mu.eval_rich_curve(c["rich_curve"], f / fps) for f in pframes]
                duty = round(sum(1 for v in vals if v > 0.5) / len(vals), 4)
                errs["duty"] = max(errs.get("duty", 0.0), abs(duty - rec[cn + "_duty"]))
                iv = []
                st = None
                for i, v in enumerate(vals):
                    on = v > 0.5
                    if on and st is None:
                        st = i
                    if (not on) and st is not None:
                        iv.append([pframes[st], pframes[i - 1]]); st = None
                if st is not None:
                    iv.append([pframes[st], pframes[-1]])
                if iv[:12] != rec[cn + "_intervals_frames"]:
                    failures.append({"clip": cid, "reason": f"{cn}_intervals", "live": rec[cn + "_intervals_frames"], "offline": iv[:12]})
        for k, v in errs.items():
            if k in maxima:
                maxima[k] = max(maxima[k], v)
            lim = limits.get(k)
            if lim is not None and v > lim:
                failures.append({"clip": cid, "metric": k, "err": round(v, 6), "limit": lim})
        clips_out[cid] = {"frames": nf, "max_errs": {k: round(v, 6) for k, v in errs.items()}}
    return {"clips_checked": len(live), "max_errs": {k: round(v, 6) for k, v in maxima.items()},
            "failures": failures, "clips": clips_out, "pass": len(live) == 23 and not failures}


def check_existing_outputs(manny_skel: Dict[str, Any]) -> Dict[str, Any]:
    docs = []
    for fn, rdir in (("docs/UE5/MOTION_TRANSFER_ASSETS.json", REPORT_DIR_T),
                     ("docs/UE5/MOTION_EXTRA_ASSETS.json", REPORT_DIR_X)):
        j = json.loads((REPO / fn).read_text(encoding="utf-8"))
        for o in j["outputs"]:
            docs.append((o, rdir))
    per = []
    failures = []
    max_pos = 0.0
    max_curve = 0.0
    total_checks = 0
    for o, rdir in docs:
        asset_name = o.get("output_asset_name") or ("MT_" + o["id"])
        path = OUT_ANIMS / f"{asset_name}.uasset"
        if not path.exists():
            failures.append({"asset": asset_name, "reason": "file_missing"})
            continue
        a = mu.analyze_animation(path, manny_skel)
        errs = {}
        if abs(a["length"] - float(o.get("length_sec", a["length"]))) > 1e-4:
            failures.append({"asset": asset_name, "reason": "length", "offline": a["length"], "docs": o.get("length_sec")})
        if int(a["frames"]) != int(o.get("frames", a["frames"])):
            failures.append({"asset": asset_name, "reason": "frames", "offline": a["frames"], "docs": o.get("frames")})
        doc_curves = o.get("curves_float") or o.get("curves_preserved") or []
        off_curves = [c["name"].lower() for c in a["curves"]]
        if sorted(x.lower() for x in doc_curves) != sorted(off_curves):
            failures.append({"asset": asset_name, "reason": "curves", "offline": off_curves, "docs": sorted(doc_curves)})
        if a["root_motion_enabled"] or not a["force_root_lock"] or a["root_motion_root_lock"] != 2:
            failures.append({"asset": asset_name, "reason": "root_lock_flags",
                             "enabled": a["root_motion_enabled"], "forced": a["force_root_lock"], "lock": a["root_motion_root_lock_name"]})
        if "root_CONTROL" in a["transforms"]:
            failures.append({"asset": asset_name, "reason": "root_track_not_removed"})
        # compare with saved per-frame report
        report_file = rdir / f"{o['id']}.json"
        rec: Dict[str, Any] = {"asset": asset_name, "id": o["id"], "frames": a["frames"], "curve_count": len(a["curves"]),
                               "report_file": str(report_file.relative_to(REPO)).replace("\\", "/") if report_file.exists() else None}
        if report_file.exists():
            rep = json.loads(report_file.read_text(encoding="utf-8"))
            cmp = _compare_report_samples(manny_skel, a, rep)
            rec.update(cmp)
            max_pos = max(max_pos, cmp["max_bone_pos_err_cm"])
            max_curve = max(max_curve, cmp["max_curve_err"])
            total_checks += cmp["samples"]
            if cmp["max_bone_pos_err_cm"] > 0.02:
                failures.append({"asset": asset_name, "reason": "report_pose_mismatch", "err_cm": cmp["max_bone_pos_err_cm"], "worst": cmp["worst_bone"]})
            if cmp["max_curve_err"] > 1e-4:
                failures.append({"asset": asset_name, "reason": "report_curve_mismatch", "err": cmp["max_curve_err"], "worst": cmp["worst_curve"]})
        else:
            failures.append({"asset": asset_name, "reason": "report_missing", "path": str(report_file)})
        per.append(rec)
    return {"outputs_checked": len(docs), "samples_compared": total_checks, "max_bone_pos_err_cm": round(max_pos, 6),
            "max_curve_err": round(max_curve, 8), "failures": failures, "outputs": per,
            "pass": len(docs) == 33 and not failures}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="write Reports/offline_vs_live_validation.json")
    args = ap.parse_args()
    uefn_skel = mu.parse_skeleton_file(UEFN_SKEL)
    manny_skel = mu.parse_skeleton_file(MANNY_SKEL)
    res = {
        "schema": 1,
        "generated_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "kind": "offline_vs_live_validation",
        "note": "Pure offline parse of authoring uassets compared against previously saved resident-UE evidence. No UE process was started.",
        "skeleton": {"uefn": {"raw": len(uefn_skel["raw_bones"]), "virtual": len(uefn_skel["virtual_bones"]), "final": len(uefn_skel["final_bones"])},
                     "manny": {"raw": len(manny_skel["raw_bones"]), "virtual": len(manny_skel["virtual_bones"]), "final": len(manny_skel["final_bones"])}},
        "probe_facing": check_probe_facing(uefn_skel),
        "measure_candidates": check_measure_candidates(uefn_skel),
    }
    if args.write:
        res["existing_outputs"] = check_existing_outputs(manny_skel)
    res["ok"] = bool(res["probe_facing"]["pass"] and res["measure_candidates"]["pass"] and
                     (res.get("existing_outputs", {}).get("pass", True)))
    if args.write:
        out = HERE.parent / "Reports" / "offline_vs_live_validation.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {out}")
    print(json.dumps({
        "probe_facing": {k: res["probe_facing"][k] for k in ("checks", "max_pos_err_cm", "max_pitch_err_deg", "max_yaw_err_deg", "pass")},
        "measure_candidates": {k: res["measure_candidates"][k] for k in ("clips_checked", "max_errs", "pass")},
        "existing_outputs": (None if "existing_outputs" not in res else {
            k: res["existing_outputs"][k] for k in ("outputs_checked", "samples_compared", "max_bone_pos_err_cm", "max_curve_err", "failures", "pass")}),
        "ok": res["ok"],
    }, ensure_ascii=False, indent=1))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
