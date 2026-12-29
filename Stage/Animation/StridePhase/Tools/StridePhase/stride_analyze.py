#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline analyzer / plan generator for Stage/Animation/StridePhase.

Reads the real MotionTransfer 20-clip corpus by default and accepts extra
outputs via parameters (--extra-evidence, --extra-report-dir, --auto-scan-newer,
--role-map / --assign). Writes only inside Stage/Animation/StridePhase.

Examples:
  python Stage/Animation/StridePhase/Tools/StridePhase/stride_analyze.py
  python Stage/Animation/StridePhase/Tools/StridePhase/stride_analyze.py ^
      --extra-report-dir Saved/MotionTransfer/Reports/<new_run_dir> ^
      --assign run_f=M_Relaxed_Run_Loop_F --assign crouch_idle=M_Neutral_Crouch_Idle_Loop
"""
from __future__ import annotations

import argparse
import csv
import datetime
import hashlib
import json
import math
import pathlib
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parents[1]          # Stage/Animation/StridePhase
TOOLS_DIR = HERE                 # Stage/Animation/StridePhase/Tools/StridePhase
REPO_DEFAULT = STAGE.parents[2]  # repo root
sys.path.insert(0, str(HERE))
import gait_metrics as gm  # noqa: E402

DEFAULT_EVIDENCE_REL = "Saved/MotionTransfer/Reports/mt_clean_v3_20261222/raw_motion_evidence.json"
DEFAULT_ASSET_MAP_REL = "Stage/Animation/GaitStudio/Selection/gait_asset_map.json"
DEFAULT_SELECTION = STAGE / "Selection"
DEFAULT_REPORTS = STAGE / "Reports"


def utc_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: pathlib.Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def strip_private(an: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in an.items() if not k.startswith("_")}


def scan_content_packages(repo: pathlib.Path) -> set:
    pkgs = set()
    content = repo / "Content"
    if not content.exists():
        return pkgs
    for p in content.rglob("*.uasset"):
        rel = p.relative_to(content).as_posix()
        pkgs.add("/Game/" + rel[:-len(".uasset")])
    return pkgs


def parse_role_map(paths: Sequence[pathlib.Path], assigns: Sequence[str]) -> Tuple[Dict[str, List[str]], List[Dict[str, Any]]]:
    overrides: Dict[str, List[str]] = {}
    notes: List[Dict[str, Any]] = []
    for p in paths:
        doc = json.loads(pathlib.Path(p).read_text(encoding="utf-8"))
        mapping = doc.get("roles") if isinstance(doc, dict) and isinstance(doc.get("roles"), dict) else doc
        if not isinstance(mapping, dict):
            raise SystemExit(f"role-map must be a JSON object: {p}")
        for role, val in mapping.items():
            if val is None:
                overrides[role] = []
            elif isinstance(val, str):
                overrides[role] = [val]
            elif isinstance(val, list):
                overrides[role] = [str(x) for x in val]
            else:
                raise SystemExit(f"bad role-map entry {role}: {val!r}")
        notes.append({"source": str(p), "roles": list(mapping.keys())})
    for item in assigns or []:
        if "=" not in item:
            raise SystemExit(f"--assign expects role=clip_id, got {item!r}")
        role, cid = item.split("=", 1)
        role = role.strip()
        cid = cid.strip()
        overrides[role] = [cid] if cid else []
        notes.append({"source": "--assign", "role": role, "clip_ids": overrides[role]})
    return overrides, notes


def detect_recommended_overrides(analyses: Dict[str, Dict[str, Any]],
                                 asset_map: Dict[str, Any]) -> Tuple[Dict[str, List[str]], List[Dict[str, Any]]]:
    """Automatic role overrides derived from the real corpus.

    - Prefer existing clean Relaxed Run loops for run_fr/bl/br when staged
      Neutral outputs are unavailable.
    - Prefer any real forward jog loop (forward root direction, 250-600 cm/s)
      for run_f instead of the sprint fallback.
    - For crouch_walk prefer moving crouch loops (existing clean ones first),
      falling back to the clean LookAtPOI crouch loop.
    - For crouch_idle require a *stationary* crouch clip (low pelvis, root speed
      ~0); never map the moving LookAtPOI crouch loop as idle.
    """
    notes: List[Dict[str, Any]] = []
    ov: Dict[str, List[str]] = {}
    map_roles = asset_map.get("roles") or {}

    def existing_clip_ids(cids: Sequence[str]) -> List[str]:
        return [c for c in cids if c in analyses]

    # 1) run diagonals: map candidates first, then clean Relaxed outputs already present
    for role, fallback_ids in (
        ("run_fr", ["M_Neutral_Run_Loop_FR", "M_Relaxed_Run_Loop_FR"]),
        ("run_bl", ["M_Neutral_Run_Loop_BL", "M_Relaxed_Run_Loop_BL"]),
        ("run_br", ["M_Neutral_Run_Loop_BR", "M_Relaxed_Run_Loop_BR"]),
    ):
        map_cids = [c.get("clip_id") for c in (map_roles.get(role) or []) if c.get("clip_id")]
        ordered = existing_clip_ids(map_cids + fallback_ids)
        # keep only locomotion loops
        ordered = [c for c in ordered if analyses[c].get("is_loop")]
        if ordered:
            # only record an override when it adds a candidate not already first in map
            if not map_cids or ordered[0] != map_cids[0]:
                ov[role] = ordered
                notes.append({"kind": "auto_role_override", "role": role, "clip_ids": ordered,
                              "reason": "prefer available clean diagonal run loop over missing staged candidate"})

    # 2) run_f: detect forward jog loop
    idle_sel = None
    if "LookAtPOI_test_relaxed_idle_loop" in analyses:
        idle_sel = analyses["LookAtPOI_test_relaxed_idle_loop"]
    crouch_candidates = []
    for cid, an in analyses.items():
        if not an.get("is_loop"):
            continue
        rm = an["root_motion"]
        ang = abs(gm._norm_deg_360(rm.get("root_angle_deg_from_fwd_y", 0.0)))
        ns = an.get("natural_speed_cm_s") or 0.0
        low = cid.lower()
        if ang <= 12.0 and 250.0 <= ns <= 620.0 and ("run_loop_f" in low or "jog" in low) and "sprint" not in low:
            crouch_candidates.append((cid, ns))
    if crouch_candidates:
        # prefer Relaxed / Neutral names in deterministic order
        pref = sorted(crouch_candidates, key=lambda x: (0 if "Relaxed" in x[0] else 1, x[0]))
        # run_f map candidates that exist should still win if they are genuine (e.g. M_Relaxed_Run_Loop_F)
        map_cids = [c.get("clip_id") for c in (map_roles.get("run_f") or []) if c.get("clip_id") in analyses]
        ordered = []
        for c in map_cids + [x[0] for x in pref]:
            if c in analyses and analyses[c].get("is_loop") and c not in ordered:
                an = analyses[c]
                if abs(gm._norm_deg_360(an["root_motion"].get("root_angle_deg_from_fwd_y", 0.0))) <= 12.0:
                    ordered.append(c)
        if ordered:
            ov["run_f"] = ordered
            notes.append({"kind": "auto_role_override", "role": "run_f", "clip_ids": ordered,
                          "reason": "clean forward run/jog loop detected in corpus (replaces sprint fallback)"})

    # 3) crouch_walk: moving crouch loops, clean ones first, then LookAtPOI crouch loop fallback
    cw_ids = []
    for role_variants in (map_roles.get("crouch_walk") or []):
        cid = role_variants.get("clip_id")
        if cid in analyses and analyses[cid].get("is_loop"):
            cw_ids.append(cid)
    if "LookAtPOI_test_crouch_loop" in analyses and analyses["LookAtPOI_test_crouch_loop"].get("is_loop"):
        cw_ids.append("LookAtPOI_test_crouch_loop")
    if cw_ids:
        cw_ids = list(dict.fromkeys(cw_ids))
        ov["crouch_walk"] = cw_ids
        notes.append({"kind": "auto_role_override", "role": "crouch_walk", "clip_ids": cw_ids,
                      "reason": "prefer available clean moving crouch loops; clean LookAtPOI crouch loop is the final fallback"})

    # 4) crouch_idle: stationary crouch only
    stand_pelvis = idle_sel.get("pelvis_height_avg_cm") if idle_sel else 90.39
    crouch_idle_candidates = []
    for cid, an in analyses.items():
        if an.get("motion_class") == "stationary" and "crouch" in cid.lower():
            if an.get("pelvis_height_avg_cm", 999.0) <= stand_pelvis - 8.0:
                crouch_idle_candidates.append(cid)
    if crouch_idle_candidates:
        crouch_idle_candidates.sort()
        ov["crouch_idle"] = crouch_idle_candidates
        notes.append({"kind": "auto_role_override", "role": "crouch_idle", "clip_ids": crouch_idle_candidates,
                      "reason": "clean stationary crouch idle detected (pelvis lowered >= 8 cm, root speed ~0)"})
    else:
        ov["crouch_idle"] = []
        notes.append({"kind": "auto_role_override", "role": "crouch_idle", "clip_ids": [],
                      "reason": "no stationary crouch idle in corpus; disable moving crouch loop as idle"})

    return ov, notes


def summarize_plan(bs_plan: Dict[str, Any], analyses: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    samples = bs_plan["samples"]
    moving = [s for s in samples if s["speed"] > 0]
    def ball_res(s: Dict[str, Any]) -> Optional[float]:
        b = (s.get("slip") or {}).get("ball") or {}
        return b.get("residual_cm_s") if b.get("residual_cm_s") is not None else None
    def ankle_res(s: Dict[str, Any]) -> Optional[float]:
        a = (s.get("slip") or {}).get("ankle") or {}
        return a.get("residual_cm_s") if a.get("residual_cm_s") is not None else None
    res_ball = [ball_res(s) for s in moving if ball_res(s) is not None]
    res_ankle = [ankle_res(s) for s in moving if ankle_res(s) is not None]
    dir_err = [abs(float((s.get("slip") or {}).get("clip_direction_error_deg") or 0.0)) for s in moving]
    samples_clamped = [s for s in moving if s.get("rate_clamped")]
    direction_mismatch = [s for s in moving if abs(float((s.get("slip") or {}).get("clip_direction_error_deg") or 0.0)) > 10.0]
    fallback = [s for s in moving if s.get("fallback_used")]
    return {
        "sample_count": len(samples),
        "moving_sample_count": len(moving),
        "unique_clips": sorted({s["clip_id"] for s in moving}),
        "used_roles": bs_plan.get("used_roles"),
        "problems": bs_plan.get("problems", []),
        "skipped_optional": bs_plan.get("skipped_optional", []),
        "marker_validation": bs_plan.get("marker_validation"),
        "mean_ball_residual_cm_s": round(sum(res_ball) / len(res_ball), 2) if res_ball else None,
        "max_ball_residual_cm_s": round(max(res_ball), 2) if res_ball else None,
        "mean_ankle_residual_cm_s": round(sum(res_ankle) / len(res_ankle), 2) if res_ankle else None,
        "max_ankle_residual_cm_s": round(max(res_ankle), 2) if res_ankle else None,
        "mean_direction_error_deg": round(sum(dir_err) / len(dir_err), 2) if dir_err else None,
        "max_direction_error_deg": round(max(dir_err), 2) if dir_err else None,
        "direction_mismatch_sample_count": len(direction_mismatch),
        "rate_clamped_sample_count": len(samples_clamped),
        "fallback_sample_count": len(fallback),
        "direction_mismatch_samples": [
            {"row": s["row"], "dir": s["direction"], "speed": s["speed"], "role": s["role_requested"],
             "clip": s["clip_id"], "dir_err_deg": (s.get("slip") or {}).get("clip_direction_error_deg"),
             "ball_residual_cm_s": ball_res(s)}
            for s in direction_mismatch
        ],
        "rate_clamped_samples": [
            {"row": s["row"], "dir": s["direction"], "speed": s["speed"], "clip": s["clip_id"],
             "natural_speed": s["natural_speed_cm_s"], "rate_scale": s["rate_scale"],
             "ball_residual_cm_s": ball_res(s), "ankle_residual_cm_s": ankle_res(s)}
            for s in samples_clamped
        ],
    }


def build_gait_adjustments(analyses: Dict[str, Dict[str, Any]], current_plan: Dict[str, Any],
                           recommended_plan: Dict[str, Any], cur_sum: Dict[str, Any],
                           rec_sum: Dict[str, Any], asset_map: Dict[str, Any]) -> Dict[str, Any]:
    findings: List[Dict[str, Any]] = []
    # helper to find sample(s)
    def find_samples(plan: Dict[str, Any], pred) -> List[Dict[str, Any]]:
        return [s for s in plan["samples"] if pred(s)]

    # 1) direction fallback leakage in current GaitStudio map
    cur_bad = cur_sum["direction_mismatch_samples"]
    rec_bad = rec_sum["direction_mismatch_samples"]
    findings.append({
        "id": "direction_fallback_leakage",
        "severity": "high",
        "title": "Current GaitStudio map falls back to forward clips for diagonal directions",
        "evidence": {
            "current_direction_mismatch_samples": cur_sum["direction_mismatch_sample_count"],
            "current_max_direction_error_deg": cur_sum["max_direction_error_deg"],
            "current_mean_ball_residual_cm_s": cur_sum["mean_ball_residual_cm_s"],
            "current_max_ball_residual_cm_s": cur_sum["max_ball_residual_cm_s"],
            "recommended_direction_mismatch_samples": rec_sum["direction_mismatch_sample_count"],
            "recommended_max_direction_error_deg": rec_sum["max_direction_error_deg"],
            "recommended_mean_ball_residual_cm_s": rec_sum["mean_ball_residual_cm_s"],
            "recommended_max_ball_residual_cm_s": rec_sum["max_ball_residual_cm_s"],
            "current_samples": cur_bad,
            "recommended_remaining_samples": rec_bad,
        },
        "recommendation": "Point run_fr/run_bl/run_br at the already-retargeted MT_M_Relaxed_Run_Loop_FR/BL/BR (387.39 cm/s, matching directions); add clean diagonal walk/sprint sources when available. Marker sync alone cannot fix a clip whose root direction is wrong.",
    })

    # 2) run_f fallback sprint clip at anchor 435 with clamped RateScale 0.75
    runf_cur = next((s for s in current_plan["samples"] if s["role_requested"] == "run_f" and s["direction"] == 0.0), None)
    if runf_cur:
        an = analyses[runf_cur["clip_id"]]
        ns = an.get("natural_speed_cm_s") or 0.0
        needed = 435.0 / ns if ns > 0 else None
        ball_back = ((an.get("stance_overall") or {}).get("ball") or {}).get("back_speed_cm_s")
        stance_rate = 435.0 / ball_back if ball_back else None
        findings.append({
            "id": "run_f_fallback_rate_clamp",
            "severity": "high" if abs(ns - 435.0) > 150 else "medium",
            "title": "run_f currently uses the 723 cm/s LookAtPOI sprint loop at the 435 cm/s run anchor; RateScale is clamped to 0.75 instead of %.3f" % (needed or 0),
            "evidence": {
                "clip_id": runf_cur["clip_id"],
                "natural_speed_cm_s": ns,
                "anchor_speed_cm_s": 435.0,
                "needed_rate_scale": round(needed, 4) if needed else None,
                "clamped_rate_scale": runf_cur["rate_scale"],
                "rate_clamped": runf_cur.get("rate_clamped"),
                "predicted_at_clamped_rate": runf_cur["slip"]["ball"],
                "predicted_at_needed_rate": gm.predict_sample_slip(an, 0.0, 435.0, needed)["ball"] if needed else None,
                "stance_matched_rate_scale": round(stance_rate, 4) if stance_rate else None,
                "predicted_at_stance_matched_rate": gm.predict_sample_slip(an, 0.0, 435.0, stance_rate)["ball"] if stance_rate else None,
                "clamped_cadence_spm": runf_cur["slip"].get("anchored_cadence_steps_per_min"),
                "needed_cadence_spm": round((an.get("cadence_steps_per_min") or 0) * needed, 2) if needed else None,
            },
            "recommendation": "Once a clean forward jog loop (MT_*Run_Loop_F*, 250-620 cm/s) is added by the motion-capture session, pass it via --extra-report-dir/--assign run_f=<clip_id>; this tool then promotes it automatically and adds its sync markers. Until then avoid using the sprint fallback for sustained jog, or lower the run_f RateScale floor to ~0.60-0.65 for this sample (trade-off: slower cadence, longer stride).",
        })

    # 3) crouch_idle mapped to moving crouch-walk clip
    crouch_an = analyses.get("LookAtPOI_test_crouch_loop")
    if crouch_an:
        cur_crouch_idle = None
        for role in ("crouch_idle",):
            cands = (asset_map.get("roles") or {}).get(role) or []
            if cands and cands[0].get("clip_id") in analyses:
                cur_crouch_idle = cands[0]["clip_id"]
        if cur_crouch_idle == "LookAtPOI_test_crouch_loop" and crouch_an.get("is_loop"):
            back = ((crouch_an.get("stance_overall") or {}).get("ball") or {}).get("back_speed_cm_s")
            findings.append({
                "id": "crouch_idle_is_moving_clip",
                "severity": "high",
                "title": "GaitStudio asset map assigns the moving LookAtPOI crouch loop (232 cm/s) to crouch_idle",
                "evidence": {
                    "clip_id": "LookAtPOI_test_crouch_loop",
                    "root_speed_cm_s": crouch_an["root_motion"]["root_speed_cm_s"],
                    "natural_speed_cm_s": crouch_an.get("natural_speed_cm_s"),
                    "cadence_spm": crouch_an.get("cadence_steps_per_min"),
                    "standing_idle_pelvis_cm": analyses.get("LookAtPOI_test_relaxed_idle_loop", {}).get("pelvis_height_avg_cm"),
                    "crouch_pelvis_cm": crouch_an.get("pelvis_height_avg_cm"),
                    "pelvis_drop_cm": round((analyses.get("LookAtPOI_test_relaxed_idle_loop", {}).get("pelvis_height_avg_cm") or 0) - (crouch_an.get("pelvis_height_avg_cm") or 0), 2),
                    "stance_ball_back_speed_cm_s": back,
                },
                "recommendation": "Map crouch_walk -> MT_LookAtPOI_test_crouch_loop and do NOT use it as crouch_idle. Add a stationary crouch idle output from the motion-capture session; the analyzer detects a stationary crouch clip (pelvis >= 8 cm lower than standing idle, root speed ~0) and disables the moving clip for crouch_idle until then.",
            })

    # 4) run FL/FR vs BL/BR cadence / stance slip asymmetry
    asym_rows = []
    for cid in ("M_Relaxed_Run_Loop_FL", "M_Relaxed_Run_Loop_FR", "M_Relaxed_Run_Loop_BL", "M_Relaxed_Run_Loop_BR"):
        an = analyses.get(cid)
        if not an or not an.get("is_loop"):
            continue
        st = an["stance_overall"]
        asym_rows.append({
            "clip_id": cid, "period_sec": an.get("period_sec"), "cadence_spm": an.get("cadence_steps_per_min"),
            "natural_speed_cm_s": an.get("natural_speed_cm_s"),
            "stride_length_cm": an.get("stride_length_cm"),
            "stance_ball_back_cm_s": st["ball"].get("back_speed_cm_s"),
            "stance_ball_residual_cm_s": st["ball"].get("residual_natural_cm_s"),
            "stance_ankle_residual_cm_s": st["ankle"].get("residual_natural_cm_s"),
            "stance_matched_rate_at_435": round(435.0 / st["ball"]["back_speed_cm_s"], 4) if st["ball"].get("n") else None,
        })
    if asym_rows:
        findings.append({
            "id": "run_direction_cadence_asymmetry",
            "severity": "medium",
            "title": "Relaxed Run diagonals share the same 387 cm/s root speed but differ in cadence and stance slip",
            "evidence": {"clips": asym_rows},
            "recommendation": "Marker sync aligns strike phase during direction blends; if PIE still shows foot skating inside stance, optionally raise RateScale for FL/FR toward the stance-matched value (~1.24 at 435 cm/s) or add stance-compensated copies. This shortens cycle time/cadence, so verify visually before adopting.",
        })

    # 5) all-loop cycle counts and start-phase spread
    loops = {cid: an for cid, an in analyses.items() if an.get("is_loop") and an.get("marker_pattern_ok")}
    findings.append({
        "id": "cycle_counts_and_phase_offsets",
        "severity": "info",
        "title": "Cycle counts and clip-start phase offsets across all detected locomotion loops",
        "evidence": {
            "clips": [
                {"clip_id": cid, "cycles": an.get("cycles"), "period_sec": an.get("period_sec"),
                 "start_phase_from_L": an.get("start_phase_from_L"), "lr_offset_frac": an.get("lr_offset_frac"),
                 "markers": len(an.get("markers") or [])}
                for cid, an in sorted(loops.items())
            ],
            "all_current_loops_have_equal_4_cycles": all(an.get("cycles") == 4 for an in loops.values()),
        },
        "recommendation": "All 7 clean moving loops in the base 20 outputs already have 4 cycles (8 steps), so plain normalized-time sync does not anti-phase them; however start-phase offsets up to ~0.15-0.2 cycle remain between FL/FR and BL/BR and future added loops may have different cycle counts. Alternating L_Foot/R_Foot sync markers make the BlendSpace align every foot strike regardless of cycle count (cyclic [L,R]*N pattern matches in UE5.9).",
    })

    # 6) crouch_walk recommendation
    crouch_walk_sel = None
    for s in recommended_plan["samples"]:
        if s["role_requested"] == "crouch_walk":
            crouch_walk_sel = s
    if "LookAtPOI_test_crouch_loop" in analyses:
        an = analyses["LookAtPOI_test_crouch_loop"]
        if an.get("is_loop"):
            pred = gm.predict_sample_slip(an, 0.0, 230.0, max(0.65, min(1.35, 230.0 / (an.get("natural_speed_cm_s") or 1.0))))
            findings.append({
                "id": "crouch_walk_mapping",
                "severity": "medium",
                "title": "Clean moving crouch loop can serve as the crouch_walk fallback at 230 cm/s",
                "evidence": {
                    "clip_id": "LookAtPOI_test_crouch_loop",
                    "natural_speed_cm_s": an.get("natural_speed_cm_s"),
                    "pelvis_avg_cm": an.get("pelvis_height_avg_cm"),
                    "pelvis_drop_vs_idle_cm": round((analyses.get("LookAtPOI_test_relaxed_idle_loop", {}).get("pelvis_height_avg_cm") or 0) - (an.get("pelvis_height_avg_cm") or 0), 2),
                    "predicted_at_230": pred["ball"],
                },
                "recommendation": "Map crouch_walk -> MT_LookAtPOI_test_crouch_loop when retargeted Tier-B/extra crouch loops are unavailable; prefer clean Tier-A/extra crouch loops once present.",
            })

    return {
        "kind": "stridephase_gait_adjustments",
        "utc": utc_iso(),
        "findings": findings,
        "headline": {
            "current_plan_mean_ball_residual_cm_s": cur_sum["mean_ball_residual_cm_s"],
            "current_plan_max_ball_residual_cm_s": cur_sum["max_ball_residual_cm_s"],
            "recommended_plan_mean_ball_residual_cm_s": rec_sum["mean_ball_residual_cm_s"],
            "recommended_plan_max_ball_residual_cm_s": rec_sum["max_ball_residual_cm_s"],
            "current_direction_mismatch_samples": cur_sum["direction_mismatch_sample_count"],
            "recommended_direction_mismatch_samples": rec_sum["direction_mismatch_sample_count"],
        },
    }


def write_metrics_csv(path: pathlib.Path, analyses: Dict[str, Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = ["clip_id", "motion_class", "is_loop", "length_sec", "frames", "cycles", "period_sec",
            "cadence_steps_per_min", "natural_speed_cm_s", "stride_length_cm", "lr_offset_frac",
            "start_phase_from_L", "markers", "marker_pattern_ok", "stance_ball_back_cm_s",
            "stance_ball_residual_cm_s", "stance_ankle_residual_cm_s", "pelvis_height_avg_cm",
            "issue_count"]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for cid in sorted(analyses):
            an = analyses[cid]
            so = an.get("stance_overall") or {}
            ball = so.get("ball") or {}
            ank = so.get("ankle") or {}
            w.writerow([
                cid, an.get("motion_class"), int(bool(an.get("is_loop"))), an.get("length_sec"), an.get("frames"),
                an.get("cycles"), an.get("period_sec"), an.get("cadence_steps_per_min"),
                an.get("natural_speed_cm_s"), an.get("stride_length_cm"), an.get("lr_offset_frac"),
                an.get("start_phase_from_L"), len(an.get("markers") or []), int(bool(an.get("marker_pattern_ok"))),
                ball.get("back_speed_cm_s"), ball.get("residual_natural_cm_s"), ank.get("residual_natural_cm_s"),
                an.get("pelvis_height_avg_cm"), len(an.get("issues") or []),
            ])


def write_bs_csv(path: pathlib.Path, plan: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = ["row", "direction", "speed", "role_requested", "role_used", "clip_id", "fallback_used",
            "rate_scale", "natural_speed_cm_s", "rate_clamped", "dir_error_deg", "anchored_cadence_spm",
            "ball_residual_cm_s", "ball_along_cm_s", "ball_lateral_cm_s", "ankle_residual_cm_s", "markers"]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for s in plan["samples"]:
            sl = s.get("slip") or {}
            b = sl.get("ball") or {}
            a = sl.get("ankle") or {}
            w.writerow([
                s["row"], s["direction"], s["speed"], s["role_requested"], s["role_used"], s["clip_id"],
                int(bool(s.get("fallback_used"))), s["rate_scale"], s["natural_speed_cm_s"],
                int(bool(s.get("rate_clamped"))), sl.get("clip_direction_error_deg"),
                sl.get("anchored_cadence_steps_per_min"), b.get("residual_cm_s"), b.get("along_cm_s"),
                b.get("lateral_cm_s"), a.get("residual_cm_s"), s.get("markers_planned"),
            ])


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Stage/Animation/StridePhase offline gait/phase analyzer")
    ap.add_argument("--repo-root", default=str(REPO_DEFAULT))
    ap.add_argument("--evidence", default=None, help="base raw_motion_evidence.json")
    ap.add_argument("--extra-evidence", action="append", default=[], help="additional raw evidence JSON (repeatable)")
    ap.add_argument("--extra-report-dir", action="append", default=[], help="additional MotionTransfer report dir (repeatable)")
    ap.add_argument("--auto-scan-newer", action="store_true", help="auto-include newer raw_motion_evidence.json under Saved/MotionTransfer/Reports")
    ap.add_argument("--asset-map", default=None, help="GaitStudio gait_asset_map.json (read-only)")
    ap.add_argument("--role-map", action="append", default=[], help="JSON mapping role->clip_id/list (repeatable)")
    ap.add_argument("--assign", action="append", default=[], help="role=clip_id override (repeatable)")
    ap.add_argument("--ignore-content-existence", action="store_true", help="allow planning clips whose /Game package file is absent")
    ap.add_argument("--out-dir", default=str(DEFAULT_REPORTS))
    ap.add_argument("--plan-out", default=str(DEFAULT_SELECTION / "stride_plan.json"))
    ap.add_argument("--marker-left", default=gm.MARKER_LEFT)
    ap.add_argument("--marker-right", default=gm.MARKER_RIGHT)
    ap.add_argument("--trim-mode", choices=["none", "common_cycles"], default="none",
                    help="compute optional trim windows for loop copies (never modifies source assets)")
    ap.add_argument("--target-cycles", type=int, default=None,
                    help="target cycles for --trim-mode common_cycles (default: modal cycle count)")
    args = ap.parse_args(argv)

    repo = pathlib.Path(args.repo_root).resolve()
    evidence = pathlib.Path(args.evidence).resolve() if args.evidence else (repo / DEFAULT_EVIDENCE_REL)
    asset_map_path = pathlib.Path(args.asset_map).resolve() if args.asset_map else (repo / DEFAULT_ASSET_MAP_REL)
    out_dir = pathlib.Path(args.out_dir).resolve()
    plan_out = pathlib.Path(args.plan_out).resolve()

    clips, corpus_meta = gm.load_corpus(
        evidence,
        extra_evidence=[pathlib.Path(p) for p in args.extra_evidence],
        extra_report_dirs=[pathlib.Path(p) for p in args.extra_report_dir],
        auto_scan_newer=bool(args.auto_scan_newer),
    )
    if not clips:
        raise SystemExit("no clips loaded from evidence/report dirs")
    asset_map = json.loads(asset_map_path.read_text(encoding="utf-8"))
    analyses = {cid: gm.analyze_clip(rec, marker_left=args.marker_left, marker_right=args.marker_right)
                for cid, rec in clips.items()}
    available_pkgs = None if args.ignore_content_existence else scan_content_packages(repo)

    user_overrides, user_notes = parse_role_map([pathlib.Path(p) for p in args.role_map], args.assign)
    auto_overrides, auto_notes = detect_recommended_overrides(analyses, asset_map)
    # merge: user overrides take precedence per role; otherwise auto override
    recommended_overrides: Dict[str, List[str]] = {}
    for role, ids in auto_overrides.items():
        recommended_overrides[role] = ids
    for role, ids in user_overrides.items():
        recommended_overrides[role] = ids
    # filter override ids to available analyses
    input_issues: List[str] = []
    for role, ids in list(recommended_overrides.items()):
        kept = []
        for cid in ids:
            if cid not in analyses:
                input_issues.append(f"role_override {role}: clip {cid} not found in corpus")
                continue
            kept.append(cid)
        recommended_overrides[role] = kept

    # current plan: mirror GaitStudio asset_map (no overrides, except user-specified? keep pure map for "current")
    cur_sel = gm.resolve_roles(asset_map, analyses, role_overrides=None, available_packages=available_pkgs)
    cur_bs = gm.build_bs_samples(asset_map, cur_sel["selected"], analyses)
    # recommended plan
    rec_sel = gm.resolve_roles(asset_map, analyses, role_overrides=recommended_overrides,
                               available_packages=available_pkgs)
    rec_bs = gm.build_bs_samples(asset_map, rec_sel["selected"], analyses)
    cur_sum = summarize_plan(cur_bs, analyses)
    rec_sum = summarize_plan(rec_bs, analyses)
    cur_sum["selected_roles"] = {r: (e.get("clip_id") if e else None) for r, e in cur_sel["selected"].items()}
    cur_sum["selection_problems"] = cur_sel["problems"]
    rec_sum["selected_roles"] = {r: (e.get("clip_id") if e else None) for r, e in rec_sel["selected"].items()}
    rec_sum["selection_problems"] = rec_sel["problems"]

    # pairs: all unique clip pairs among marked BS clips in recommended plan (and current plan)
    def pair_metrics_for(plan: Dict[str, Any]) -> List[Dict[str, Any]]:
        used = sorted({s["clip_id"] for s in plan["samples"] if s["speed"] > 0 and s.get("is_marked_loop")})
        # neighbor evidence from grid
        neigh: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
        moving = [s for s in plan["samples"] if s["speed"] > 0 and s.get("is_marked_loop")]
        for i in range(len(moving)):
            for j in range(i + 1, len(moving)):
                a, b = moving[i], moving[j]
                if a["clip_id"] == b["clip_id"]:
                    continue
                ddir = abs(a["direction"] - b["direction"])
                ddir = min(ddir, 360.0 - ddir)
                if ddir <= 45.001 and abs(a["speed"] - b["speed"]) <= 205.001:
                    key = tuple(sorted((a["clip_id"], b["clip_id"])))
                    arr = neigh.setdefault(key, [])
                    if len(arr) < 6:
                        arr.append({"a": {"dir": a["direction"], "speed": a["speed"], "role": a["role_requested"]},
                                    "b": {"dir": b["direction"], "speed": b["speed"], "role": b["role_requested"]}})
        out = []
        for i in range(len(used)):
            for j in range(i + 1, len(used)):
                cid_a, cid_b = used[i], used[j]
                key = (cid_a, cid_b)
                m = gm.evaluate_pair(analyses[cid_a], analyses[cid_b])
                m["neighbor_pairs"] = neigh.get(key, [])
                m["is_grid_neighbor"] = bool(neigh.get(key))
                out.append(m)
        return out

    cur_pairs = pair_metrics_for(cur_bs)
    rec_pairs = pair_metrics_for(rec_bs)

    # marker plan: all locomotion loops with valid marker pattern in corpus (base 20 + extras)
    all_loops = {cid: an for cid, an in analyses.items() if an.get("is_loop") and an.get("marker_pattern_ok")}
    rec_used_clips = sorted({s["clip_id"] for s in rec_bs["samples"] if s["speed"] > 0})
    cur_used_clips = sorted({s["clip_id"] for s in cur_bs["samples"] if s["speed"] > 0})

    marker_targets = []
    for cid in sorted(all_loops):
        an = analyses[cid]
        marker_targets.append({
            "clip_id": cid,
            "package": an["package"],
            "length_sec": an["length_sec"],
            "frames": an["frames"],
            "fps": an["fps"],
            "curves": an["curves"],
            "cycles": an["cycles"],
            "period_sec": an["period_sec"],
            "cadence_steps_per_min": an["cadence_steps_per_min"],
            "natural_speed_cm_s": an["natural_speed_cm_s"],
            "strike_source": an["strike_sources"],
            "marker_pattern_ok": an["marker_pattern_ok"],
            "marker_count": len(an["markers"]),
            "markers": [{"name": m["name"], "time": m["time"], "side": m["side"]} for m in an["markers"]],
            "used_in_current_bs": cid in cur_used_clips,
            "used_in_recommended_bs": cid in rec_used_clips,
        })
    unmarked_clips = []
    for cid in sorted(analyses):
        an = analyses[cid]
        if cid in all_loops:
            continue
        reason = []
        if an.get("motion_class") == "stationary":
            reason.append("stationary_no_gait_strikes")
        elif not an.get("is_loop"):
            reason.append(an.get("motion_class") or "non_loop")
        if an.get("issues"):
            reason.extend(an["issues"])
        unmarked_clips.append({"clip_id": cid, "package": an["package"], "motion_class": an.get("motion_class"),
                               "reasons": reason})

    # optional trim windows for loop copies (only when explicitly requested)
    trim_plans: Dict[str, Any] = {}
    if args.trim_mode == "common_cycles" and all_loops:
        counts = {}
        for an in all_loops.values():
            counts[an["cycles"]] = counts.get(an["cycles"], 0) + 1
        modal = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        target = args.target_cycles or modal
        for cid, an in sorted(all_loops.items()):
            if an["cycles"] > target:
                tw = gm.compute_trim_window(an, target)
                if tw:
                    tw["markers_after_trim"] = gm.proposed_markers_for_trim(an, tw)
                    tw["requires_copy"] = True
                    trim_plans[cid] = tw
        trim_plans_meta = {"mode": args.trim_mode, "target_cycles": target, "clips": trim_plans}
    else:
        trim_plans_meta = {"mode": "none", "target_cycles": None, "clips": {}}

    # current-role crouch_idle check: keep raw map intact in plan, adjustments flag it
    adjustments = build_gait_adjustments(analyses, cur_bs, rec_bs, cur_sum, rec_sum, asset_map)

    # pair summary
    def pair_headline(pairs: List[Dict[str, Any]]) -> Dict[str, Any]:
        neigh = [p for p in pairs if p.get("is_grid_neighbor")]
        with_data = [p for p in pairs if p.get("phase_no_markers")]
        def mean_of(d: Dict[str, Any], k: str) -> Optional[float]:
            vals = [x[k] for x in d if k in x and x[k] is not None]
            return round(sum(vals) / len(vals), 2) if vals else None
        return {
            "clip_pair_count": len(pairs),
            "neighbor_pair_count": len(neigh),
            "mean_phase_error_no_markers_deg": mean_of([p.get("phase_no_markers") or {} for p in with_data], "rms_deg"),
            "mean_phase_error_marker_sync_deg": mean_of([p.get("phase_marker_sync_ab") or {} for p in with_data if p.get("phase_marker_sync_ab")], "rms_deg"),
            "mean_contact_disagreement_no_markers": mean_of([p.get("contact_disagreement_no_markers") or {} for p in with_data], "any"),
            "mean_contact_disagreement_marker_worst": mean_of([p.get("contact_disagreement_marker_worst") or {} for p in with_data], "any"),
            "max_phase_error_no_markers_deg": max([p["phase_no_markers"]["max_abs_deg"] for p in with_data], default=None),
            "max_phase_error_marker_sync_deg": max([p["phase_marker_sync_ab"]["max_abs_deg"] for p in with_data if p.get("phase_marker_sync_ab")], default=None),
            "neighbor_pairs": neigh,
        }

    pair_doc = {
        "kind": "stridephase_pair_sync_metrics",
        "utc": utc_iso(),
        "method": "120 samples per clip pair; normalized-time vs UE5.9 marker-follower mapping (same cyclic marker names, fraction between matching markers); contact state sampled from primary stance flags",
        "current_plan": {"summary": pair_headline(cur_pairs), "pairs": cur_pairs},
        "recommended_plan": {"summary": pair_headline(rec_pairs), "pairs": rec_pairs},
    }

    # plan document for UE apply
    plan = {
        "schema": 1,
        "kind": "stridephase_sync_marker_plan",
        "generated_utc": utc_iso(),
        "generator": "Stage/Animation/StridePhase/Tools/StridePhase/stride_analyze.py",
        "engine_target": {
            "version": "5.9",
            "animation_library_python_name": "unreal.AnimationLibrary (UAnimationBlueprintLibrary ScriptName=AnimationLibrary)",
            "blendspace_marker_sync": "UBlendSpace::ValidateSampleData_Internal / bAllowMarkerBasedSync=true (default) / bShouldMatchSyncPhases=false (default)",
            "track_hint": "first existing notify track returned by get_animation_notify_track_names (real MT_* currently ['1']); add a Sync track only if none exists",
        },
        "inputs": {
            "repo_root": str(repo),
            "base_evidence": str(evidence),
            "base_evidence_sha256": sha256_file(evidence) if evidence.exists() else None,
            "corpus_sources": corpus_meta["sources"],
            "asset_map": str(asset_map_path),
            "asset_map_sha256": sha256_file(asset_map_path) if asset_map_path.exists() else None,
            "content_packages_scanned": len(available_pkgs) if available_pkgs is not None else None,
            "extra_evidence": args.extra_evidence,
            "extra_report_dirs": args.extra_report_dir,
            "auto_scan_newer": bool(args.auto_scan_newer),
            "user_role_overrides": user_overrides,
            "input_issues": input_issues,
        },
        "constraints": {
            "no_runtime_pose_system": True,
            "no_source_or_engine_code_changes": True,
            "source_assets_never_trimmed_in_place": True,
            "mode_markers_inplace": "adds markers to existing MT_* (additive metadata; rollback removes markers and verifies curves/root flags unchanged)",
            "mode_duplicate": "duplicates MT_* to /Game/Guard/StridePhase/Anims/MT_*_SP and only modifies the copies",
            "mode_trim_duplicate": "duplicate + crop copy via UAnimDataController (experimental; verify+auto-delete on failure)",
        },
        "marker_names": {"left": args.marker_left, "right": args.marker_right},
        "marker_targets": marker_targets,
        "unmarked_clips": unmarked_clips,
        "blendspace_current": {
            "axes": (asset_map.get("blendspace") or {}).get("axes"),
            "rate_scale_clamp": (asset_map.get("blendspace") or {}).get("rate_scale_clamp"),
            "samples": cur_bs["samples"],
            "problems": cur_bs["problems"],
            "skipped_optional": cur_bs["skipped_optional"],
            "used_roles": cur_bs["used_roles"],
            "marker_validation": cur_bs["marker_validation"],
            "summary": cur_sum,
        },
        "blendspace_recommended": {
            "axes": (asset_map.get("blendspace") or {}).get("axes"),
            "rate_scale_clamp": (asset_map.get("blendspace") or {}).get("rate_scale_clamp"),
            "role_overrides": recommended_overrides,
            "auto_overrides": auto_notes,
            "selected_roles": rec_sum["selected_roles"],
            "selection_problems": rec_sel["problems"],
            "samples": rec_bs["samples"],
            "problems": rec_bs["problems"],
            "skipped_optional": rec_bs["skipped_optional"],
            "used_roles": rec_bs["used_roles"],
            "marker_validation": rec_bs["marker_validation"],
            "summary": rec_sum,
            "duplicate_package_prefix": "/Game/Guard/StridePhase/Anims/",
            "duplicate_suffix": "_SP",
            "blendspace_target": "/Game/Guard/GaitStudio/BS_GuardGaitStand",
        },
        "optional_trim_plan": trim_plans_meta,
        "gait_adjustments_headline": adjustments["headline"],
        "pair_sync_summary": {
            "current": pair_doc["current_plan"]["summary"] | {"pairs": None},
            "recommended": pair_doc["recommended_plan"]["summary"] | {"pairs": None},
        },
        "rollback": {
            "ledger_root": "Saved/StridePhase/Runs/<run_id>/ledger.json",
            "backup_root": "Saved/StridePhase/Backups/<run_id>/",
            "markers_inplace": "remove_all_animation_sync_markers on ledger targets, save, verify markers empty & curves/root flags unchanged; never delete MT_* assets",
            "duplicate_or_trim": "delete only ledger-created /Game/Guard/StridePhase/* assets via EditorAssetLibrary.delete_asset; restore BS samples if rebound",
        },
    }

    # write outputs
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(plan_out, plan)
    write_json(out_dir / "clip_metrics.json", {
        "kind": "stridephase_clip_metrics",
        "utc": utc_iso(),
        "corpus": corpus_meta,
        "geometry_params": {"height_thresh_cm": gm.GEOM_HEIGHT_THRESH_CM, "backward_frac": gm.GEOM_BACKWARD_FRAC},
        "clips": {cid: strip_private(an) for cid, an in sorted(analyses.items())},
    })
    write_json(out_dir / "bs_current_plan.json", plan["blendspace_current"])
    write_json(out_dir / "bs_recommended_plan.json", {
        "role_overrides": recommended_overrides,
        "auto_overrides": auto_notes,
        **plan["blendspace_recommended"],
    })
    write_json(out_dir / "pair_sync_metrics.json", pair_doc)
    write_json(out_dir / "gait_adjustments.json", adjustments)
    write_json(out_dir / "analysis_summary.json", {
        "kind": "stridephase_analysis_summary",
        "utc": utc_iso(),
        "clip_count": len(analyses),
        "loop_count": len(all_loops),
        "clips": {
            "loops": {cid: {k: an[k] for k in ("package", "length_sec", "frames", "cycles", "period_sec", "period_cv",
                                                "cadence_steps_per_min", "stride_length_cm", "step_length_cm",
                                                "lr_offset_sec", "lr_offset_frac", "start_phase_from_L",
                                                "natural_speed_cm_s", "natural_speed_source", "strike_sources",
                                                "contact_duty", "pelvis_height_avg_cm", "loop_seam", "markers")}
                      for cid, an in sorted(all_loops.items())},
            "other": {cid: {k: an[k] for k in ("package", "length_sec", "motion_class", "root_motion", "pelvis_height_avg_cm", "issues")}
                      for cid, an in sorted(analyses.items()) if cid not in all_loops},
        },
        "stance_overall_loops": {cid: analyses[cid]["stance_overall"] for cid in sorted(all_loops)},
        "blendspace_current_summary": cur_sum,
        "blendspace_recommended_summary": rec_sum,
        "role_overrides_recommended": recommended_overrides,
        "pair_sync_summary": pair_doc["current_plan"]["summary"] | {"pairs": None},
        "pair_sync_summary_recommended": pair_doc["recommended_plan"]["summary"] | {"pairs": None},
        "gait_adjustments_headline": adjustments["headline"],
        "input_issues": input_issues,
    })
    write_metrics_csv(out_dir / "clip_metrics.csv", analyses)
    write_bs_csv(out_dir / "bs_recommended_samples.csv", rec_bs)
    write_bs_csv(out_dir / "bs_current_samples.csv", cur_bs)
    # role override suggestions for GaitStudio map (handoff, not applied here)
    write_json(out_dir / "gaitstudio_role_overrides_suggested.json", {
        "schema": 1,
        "note": "Handoff suggestion only; Stage/Animation/GaitStudio/Selection/gait_asset_map.json was NOT modified. Apply in the scheduled integration session if approved.",
        "recommended_role_overrides": recommended_overrides,
        "auto_notes": auto_notes,
        "current_selected_roles": cur_sum["selected_roles"],
        "recommended_selected_roles": rec_sum["selected_roles"],
        "pair_sync_summary": pair_doc["recommended_plan"]["summary"] | {"pairs": None},
    })

    # console summary
    print("StridePhase offline analysis")
    print("  clips loaded: %d  loops marked: %d  markers total: %d" % (
        len(analyses), len(all_loops), sum(len(an["markers"]) for an in all_loops.values())))
    print("  current BS:  direction-mismatch samples=%d  mean/max ball residual=%s/%s cm/s  clamped=%d" % (
        cur_sum["direction_mismatch_sample_count"], cur_sum["mean_ball_residual_cm_s"],
        cur_sum["max_ball_residual_cm_s"], cur_sum["rate_clamped_sample_count"]))
    print("  recommended: direction-mismatch samples=%d  mean/max ball residual=%s/%s cm/s  clamped=%d" % (
        rec_sum["direction_mismatch_sample_count"], rec_sum["mean_ball_residual_cm_s"],
        rec_sum["max_ball_residual_cm_s"], rec_sum["rate_clamped_sample_count"]))
    print("  pairs: no-marker mean phase rms=%s deg -> marker-sync=%s deg (recommended plan)" % (
        pair_doc["recommended_plan"]["summary"]["mean_phase_error_no_markers_deg"],
        pair_doc["recommended_plan"]["summary"]["mean_phase_error_marker_sync_deg"]))
    print("  plan: %s" % plan_out)
    print("  reports: %s" % out_dir)
    if input_issues:
        for s in input_issues:
            print("  WARN:", s)
    if rec_bs["problems"]:
        print("  WARN recommended BS problems:", rec_bs["problems"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
