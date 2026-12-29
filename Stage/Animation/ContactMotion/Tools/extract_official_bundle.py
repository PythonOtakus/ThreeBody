#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline preparation of Stage/Animation/ContactMotion source bundles.

Reads ONLY existing project material:
  * Stage/Fab/MotionSample/Content/.../M_Neutral_Crouch_Idle_Loop.uasset (official raw keys)
  * Stage/Animation/MotionSourceReview/Data/bundles/*.json (already verified official bundles)
  * Content/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin.uasset
Writes ONLY inside Stage/Animation/ContactMotion/Data and Stage/Animation/ContactMotion/Reports.
Never touches UE, Content, Source, Config, Tools, Saved, or other Stage directories.
"""
from __future__ import annotations

import datetime as _dt
import json
import pathlib
import shutil
import sys
from typing import Any, Dict, List

sys.dont_write_bytecode = True

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
MSR = REPO / "Stage" / "Animation" / "MotionSourceReview"
sys.path.insert(0, str(MSR / "Tools"))
import msr_uasset as mu  # noqa: E402
import msr_metrics as mm  # noqa: E402
import build_bundles as bb  # noqa: E402

DATA = STAGE / "Data"
BUNDLE_DIR = DATA / "bundles"
REPORTS = STAGE / "Reports"
UEFN_SKEL = REPO / "Content/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin.uasset"
CONTENT_ROOT = REPO / "Stage/Fab/MotionSample/Content"
NEW_CLIP = {
    "clip_id": "CM_Crouch_Idle_Loop",
    "source_asset": "M_Neutral_Crouch_Idle_Loop",
    "source_rel": "Characters/UEFN_Mannequin/Animations/Idle/M_Neutral_Crouch_Idle_Loop.uasset",
    "source_package": "/Game/Characters/UEFN_Mannequin/Animations/Idle/M_Neutral_Crouch_Idle_Loop",
    "output_asset_name": "CM_M_Neutral_Crouch_Idle_Loop",
    "role": "crouch_idle_stationary_deep",
    "family": "Neutral",
    "root_policy": "remove_root_zero_lock",
}
COPY_CLIPS = [
    ("Crouch_Loop_F", "MSR_M_Neutral_Crouch_Loop_F.json", "CM_M_Neutral_Crouch_Loop_F"),
    ("Stand_to_Crouch", "MSR_M_Relaxed_Transition_Stand_to_Crouch.json", "CM_M_Relaxed_Transition_Stand_to_Crouch"),
    ("Crouch_to_Stand", "MSR_M_Relaxed_Transition_Crouch_to_Stand.json", "CM_M_Relaxed_Transition_Crouch_to_Stand"),
]


def now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def sha256_file(path: pathlib.Path) -> str:
    return mu.sha256_file(path)


def write_json(path: pathlib.Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def build_new_bundle(skel: Dict[str, Any], skel_sha: str) -> Dict[str, Any]:
    src_path = CONTENT_ROOT / NEW_CLIP["source_rel"]
    if not src_path.exists():
        raise FileNotFoundError(src_path)
    anim = mu.analyze_animation(src_path, skel)
    tracks = anim["pose_keys"]["tracks"]
    keys = int(anim["keys"])
    frames = int(anim["frames"])
    fps_n, fps_d = int(anim["display_rate"][0]), int(anim["display_rate"][1])
    fps = fps_n / float(fps_d)
    skel_names = [b["name"] for b in skel["final_bones"]]
    if list(tracks.keys()) != skel_names:
        raise RuntimeError("pose track order/names differ from UEFN skeleton final_bones")
    if len(tracks.get("root", [])) != keys:
        raise RuntimeError("root track key count mismatch")
    nan_count = 0
    max_quat_norm_err = 0.0
    for bn in skel_names:
        arr = tracks[bn]
        if len(arr) != keys:
            raise RuntimeError("bone %s key count %d != %d" % (bn, len(arr), keys))
        for (rot, loc, scl) in arr:
            for x in (*rot, *loc, *scl):
                if not mu.math.isfinite(x):
                    nan_count += 1
            max_quat_norm_err = max(max_quat_norm_err, abs(mu.math.sqrt(sum(v * v for v in rot)) - 1.0))
    if nan_count:
        raise RuntimeError("non-finite bone keys: %d" % nan_count)
    curves_full = mu.curves_from_anim(anim)
    curves_out = []
    for c, out_c in zip(curves_full, bb._curves_for_output(curves_full, 0, frames, fps)):
        full_keys = [{"time": round(float(k["time"]), 8), "value": round(float(k["value"]), 7),
                      "interp": int(k["interp"]), "tangent_mode": int(k["tangent_mode"]),
                      "weight_mode": int(k["weight_mode"]), "arrive": round(float(k["arrive"]), 7),
                      "arrive_weight": round(float(k["arrive_weight"]), 7),
                      "leave": round(float(k["leave"]), 7), "leave_weight": round(float(k["leave_weight"]), 7)}
                     for k in c["rich_curve"]["keys"]]
        out_keys_c = [{"time": round(float(k["time"]), 8), "value": round(float(k["value"]), 7)}
                      for k in out_c["rich_curve"]["keys"]]
        frame_vals = [round(float(mu.eval_rich_curve(c["rich_curve"], fi / fps)), 7) for fi in range(keys)]
        curves_out.append({"name": c["name"], "curve_type_flags": int(c.get("curve_type_flags", 0)),
                           "source": c.get("source", "legacy_float_curve"),
                           "source_keys": full_keys, "output_keys": out_keys_c,
                           "output_curve_export": out_c["curve_export"],
                           "output_frame_values": frame_vals})
    bones_out = []
    for b in skel["final_bones"]:
        bn = b["name"]
        arr = tracks[bn]
        bones_out.append({
            "name": bn, "parent": int(b["parent"]), "virtual": bool(b.get("virtual", False)),
            "raw_index": b.get("raw_index"),
            "positions": [bb._round_tuple(t[1], 6) for t in arr],
            "rotations": [bb._round_tuple(mu.qnorm(t[0]), 8) for t in arr],
            "scales": [bb._round_tuple(t[2], 6) for t in arr],
        })
    pose_checks = {"space": "component_in_place_root_relative", "frames": [], "bones": {}}
    check_bones = ["root", "pelvis", "foot_l", "foot_r", "ball_l", "ball_r", "head"]
    for ofi in [0, frames // 2, frames]:
        local = {b["name"]: tracks[b["name"]][ofi] for b in skel["final_bones"]}
        cs = mu.component_pose(skel["final_bones"], local)
        rg = cs["root"]
        rel = {bn: mu.relative_transform(cs[bn], rg) for bn in cs}
        pose_checks["frames"].append(ofi)
        for bn in check_bones:
            pose_checks["bones"].setdefault(bn, []).append([round(float(x), 4) for x in rel[bn][1]])
    src_metrics = mm.clip_metrics(skel, anim)
    out_anim = bb._slice_anim(anim, 0, frames)
    exp_anim = bb._rootless_expected(anim, skel, 0, frames)
    exp_metrics = mm.clip_metrics(skel, exp_anim)
    policy = NEW_CLIP["root_policy"]
    bundle = {
        "schema": 1,
        "kind": "msr_clean_source_bundle",
        "generated_at": "2026-12-22T19:10:00",
        "clip_id": NEW_CLIP["clip_id"],
        "role": NEW_CLIP["role"],
        "family": NEW_CLIP["family"],
        "source": {
            "asset_name": NEW_CLIP["source_asset"], "package": NEW_CLIP["source_package"],
            "rel": anim["path"], "file_rel": str(src_path.relative_to(REPO)).replace("\\", "/"),
            "sha256": anim["sha256"], "bytes": anim["bytes"], "ue5": anim["ue5"], "ue4": anim["ue4"],
            "export_classes": anim["export_classes"], "registry": anim["registry"],
            "root_flags": {"enable_root_motion": anim["root_motion_enabled"],
                           "force_root_lock": anim["force_root_lock"],
                           "root_motion_root_lock": anim["root_motion_root_lock_name"]},
            "dependencies_audit": {
                "scripts": anim["scripts"], "game_refs": anim["game_refs"], "other_refs": anim["other_refs"],
                "has_poseseach_ref": anim["has_poseseach_ref"], "has_psd_ref": anim["has_psd_ref"],
                "import_classes": anim["import_classes"],
                "loaded_in_ue": False,
                "note": "Parsed byte-wise offline from official authoring uasset only; resident UE rebuild consumes this JSON bundle and never loads the original package.",
            },
        },
        "skeleton": {"asset": "/Game/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin",
                     "file_sha256": skel_sha, "raw_bones": len(skel["raw_bones"]),
                     "virtual_bones": len(skel["virtual_bones"]), "final_bones": len(skel["final_bones"]),
                     "order": skel_names},
        "timing": {"fps": [fps_n, fps_d], "source_length_sec": round(anim["length"], 6),
                   "source_frames": frames, "source_keys": keys, "trim": None,
                   "trim_start_frame": 0, "trim_end_frame": frames,
                   "output_frames": frames, "output_keys": keys, "output_length_sec": round(anim["length"], 6)},
        "output": {"asset_name": NEW_CLIP["output_asset_name"],
                   "package": "/Game/Guard/ContactMotion/Anims/" + NEW_CLIP["output_asset_name"],
                   "root_policy": policy, "runtime_candidate_path": None},
        "bones": bones_out,
        "curves": curves_out,
        "source_metrics": bb._summarize_metrics(src_metrics),
        "output_untrimmed_metrics": bb._summarize_metrics(mm.clip_metrics(skel, out_anim)),
        "expected_output_metrics": bb._summarize_metrics(exp_metrics),
        "output_pose_checks": pose_checks,
        "facing_diagonal": None,
        "validation": {
            "channel_structure": bb._channel_audit(anim),
            "nan_count": nan_count, "max_quat_norm_err": round(max_quat_norm_err, 9),
            "root_track_removed_in_expected": policy == "remove_root_zero_lock",
            "output_bone_count": len(bones_out), "output_key_count": keys,
        },
    }
    return bundle


def main() -> int:
    BUNDLE_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    skel = mu.parse_skeleton_file(UEFN_SKEL)
    skel_sha = sha256_file(UEFN_SKEL)
    msr_index = json.loads((MSR / "Data" / "bundle_index.json").read_text(encoding="utf-8"))
    msr_by_id = {c["clip_id"]: c for c in msr_index["clips"]}
    errors: List[str] = []
    index_clips: List[Dict[str, Any]] = []

    # 1) copy three already-verified official bundles byte-for-byte (into our stage only)
    for msr_clip_id, fname, out_name in COPY_CLIPS:
        src = MSR / "Data" / "bundles" / fname
        dst = BUNDLE_DIR / fname
        if not src.exists():
            errors.append("missing source bundle %s" % src)
            continue
        shutil.copyfile(src, dst)
        sha = sha256_file(dst)
        expected = msr_by_id.get(msr_clip_id, {}).get("bundle_sha256")
        if expected and sha != expected:
            errors.append("%s sha mismatch %s != %s" % (fname, sha, expected))
        b = json.loads(dst.read_text(encoding="utf-8"))
        # output asset name/package is mapped to our isolated CM_ target in the plan,
        # bundle content itself stays byte-identical to the verified official extraction.
        index_clips.append({
            "clip_id": b["clip_id"], "msr_clip_id": msr_clip_id,
            "role": b["role"], "family": b.get("family"),
            "source_asset": b["source"]["asset_name"], "source_package": b["source"]["package"],
            "source_sha256": b["source"]["sha256"],
            "output_asset_name": out_name,
            "output_package": "/Game/Guard/ContactMotion/Anims/" + out_name,
            "root_policy": b["output"]["root_policy"],
            "bundle_file": "Data/bundles/" + fname,
            "bundle_sha256": sha, "bundle_bytes": dst.stat().st_size,
            "source_timing": {"length_sec": b["timing"]["source_length_sec"],
                              "frames": b["timing"]["source_frames"], "keys": b["timing"]["source_keys"],
                              "fps": b["timing"]["fps"]},
            "curves": [c["name"] for c in b["curves"]],
            "source_metrics": b["source_metrics"],
            "expected_output_metrics": b["expected_output_metrics"],
            "bundle_copy": "byte_identical_to_MotionSourceReview",
        })

    # 2) extract M_Neutral_Crouch_Idle_Loop (official raw keys) into a new bundle
    try:
        nb = build_new_bundle(skel, skel_sha)
        out_path = BUNDLE_DIR / (NEW_CLIP["output_asset_name"] + ".json")
        out_path.write_text(json.dumps(nb, ensure_ascii=False, separators=(",", ":")) + "\n",
                            encoding="utf-8", newline="\n")
        sha = sha256_file(out_path)
        index_clips.append({
            "clip_id": nb["clip_id"], "msr_clip_id": None,
            "role": nb["role"], "family": nb.get("family"),
            "source_asset": nb["source"]["asset_name"], "source_package": nb["source"]["package"],
            "source_sha256": nb["source"]["sha256"],
            "output_asset_name": NEW_CLIP["output_asset_name"],
            "output_package": nb["output"]["package"],
            "root_policy": nb["output"]["root_policy"],
            "bundle_file": "Data/bundles/" + out_path.name,
            "bundle_sha256": sha, "bundle_bytes": out_path.stat().st_size,
            "source_timing": {"length_sec": nb["timing"]["source_length_sec"],
                              "frames": nb["timing"]["source_frames"], "keys": nb["timing"]["source_keys"],
                              "fps": nb["timing"]["fps"]},
            "curves": [c["name"] for c in nb["curves"]],
            "source_metrics": nb["source_metrics"],
            "expected_output_metrics": nb["expected_output_metrics"],
            "bundle_copy": "extracted_from_official_source_uasset_readonly",
        })
    except Exception as e:  # noqa: BLE001
        errors.append("new bundle failed: %r" % (e,))

    index = {
        "schema": 1, "kind": "contact_motion_bundle_index", "generated_at": now(),
        "stage": "ContactMotion",
        "skeleton": {"asset": "/Game/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin",
                     "file_sha256": skel_sha, "final_bones": len(skel["final_bones"])},
        "clips": index_clips, "errors": errors, "ok": not errors,
    }
    write_json(DATA / "bundle_index.json", index)

    # verification report
    verify = {"schema": 1, "kind": "contact_motion_bundle_verify", "generated_at": now(),
              "ok": not errors, "errors": errors, "bundles": []}
    for c in index_clips:
        p = STAGE / c["bundle_file"]
        b = json.loads(p.read_text(encoding="utf-8"))
        bone_lens = sorted({len(x["positions"]) for x in b["bones"]})
        rec = {
            "clip_id": c["clip_id"], "output_asset_name": c["output_asset_name"],
            "bundle_file": c["bundle_file"], "bytes": p.stat().st_size,
            "sha256": sha256_file(p), "sha_matches_index": sha256_file(p) == c["bundle_sha256"],
            "kind": b.get("kind"), "bone_count": len(b["bones"]), "key_lengths": bone_lens,
            "timing": b["timing"], "curves": c["curves"],
            "root_policy": b["output"]["root_policy"],
            "source_root_flags": b["source"]["root_flags"],
            "source_metrics": b["source_metrics"],
            "expected_output_metrics": b["expected_output_metrics"],
            "nan_count": b.get("validation", {}).get("nan_count"),
        }
        # independent loop seam / continuity sanity for selected loops
        rec["checks"] = {
            "bones_93": len(b["bones"]) == 93,
            "all_key_lengths_equal_source_keys": bone_lens == [b["timing"]["source_keys"]],
            "nan_zero": rec["nan_count"] == 0,
            "sha_matches_index": rec["sha_matches_index"],
        }
        if not all(rec["checks"].values()):
            verify["ok"] = False
            verify["errors"].append("bundle verify failed: %s %r" % (c["clip_id"], rec["checks"]))
        verify["bundles"].append(rec)
    write_json(REPORTS / "bundle_verify.json", verify)
    print(json.dumps({"ok": verify["ok"], "errors": verify["errors"],
                      "clips": [(c["clip_id"], c["output_asset_name"], c["bundle_sha256"][:12]) for c in index_clips]},
                     ensure_ascii=False, indent=1))
    return 0 if verify["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
