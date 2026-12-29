#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline self-tests for gait_plan.py (pure logic; no UE).

Uses REAL selection data (Stage/Animation/MotionTransfer manifest + Stages/GaitStudio asset map/extra manifest)
and clearly-labelled SYNTHETIC motion-report fixtures for speed parsing and overlay timing heuristics.
Writes only Stage/Animation/GaitStudio/Reports/gait_plan_self_test.json.
"""
from __future__ import annotations

import json
import pathlib
import sys
from typing import Any, Dict, List

TOOLS = pathlib.Path(__file__).resolve().parent
STAGE = TOOLS.parents[1]
REPO = STAGE.parents[2]
sys.path.insert(0, str(TOOLS))
import gait_plan  # noqa: E402


def check(checks: List[Dict[str, Any]], name: str, cond: bool, detail: Any = None) -> None:
    checks.append({"name": name, "pass": bool(cond), "detail": detail})


def synthetic_motion_summary() -> Dict[str, Any]:
    # Synthetic fixture (explicitly not measured data) exercising merge_motion_summaries precedence.
    return {
        "outputs": [
            {"id": "clip_both", "motion": {"length_sec": 2.0, "root": {"drift_max_xy_cm": 0.0},
                                            "movedata_speed": {"avg": 412.5},
                                            "feet": {"foot_l": {"contact_slide_speed_avg_cm_s": 190.0},
                                                     "foot_r": {"contact_slide_speed_avg_cm_s": 170.0}}},
             "postprocess": {"pre_root_motion": {"avg_speed_cm_s": 388.0}}, "motion_report": "x/clip_both.json"},
            {"id": "clip_preroot", "motion": {"length_sec": 2.0, "feet": {}},
             "postprocess": {"pre_root_motion": {"avg_speed_cm_s": 301.0}}},
            {"id": "clip_contact", "motion": {"length_sec": 2.0,
                                               "feet": {"foot_l": {"contact_slide_speed_avg_cm_s": 210.0},
                                                        "foot_r": {"contact_slide_speed_avg_cm_s": 230.0}}},
             "postprocess": {"pre_root_motion": {}}},
            {"id": "clip_none", "motion": {"length_sec": 2.0}, "postprocess": {}},
        ],
        "skipped": [{"id": "clip_skip", "status": "skipped_load_failed", "reason": "synthetic"}],
        "failed": [],
        "speed_hints": {},
    }


def synthetic_jump_samples() -> List[Dict[str, Any]]:
    samples = []
    for i in range(60):
        t = i / 30.0
        contact = 1.0 if i < 10 else 0.0  # synthetic takeoff at frame 10 => t=0.333s
        samples.append({"t": round(t, 5), "curves": {"contact_l": contact, "contact_r": contact},
                        "bones": {"pelvis": [0, 0, 95 + (t * 30 if i >= 10 else 0)], "root": [0, 0, 0],
                                  "foot_l": [0, 0, 8 + (25 if i >= 10 else 0)], "foot_r": [0, 0, 8 + (25 if i >= 10 else 0)]}})
    return samples


def synthetic_land_samples() -> List[Dict[str, Any]]:
    samples = []
    for i in range(120):
        t = i / 30.0
        # pelvis dips to 62 cm at t=0.2s then recovers to 95 cm and settles by ~t=0.8s
        if t < 0.2:
            pz = 95.0 - (33.0 * (t / 0.2))
        elif t < 0.8:
            pz = 62.0 + 33.0 * ((t - 0.2) / 0.6)
        else:
            pz = 95.0
        samples.append({"t": round(t, 5), "curves": {"contact_l": 1.0, "contact_r": 0.0},
                        "bones": {"pelvis": [0, 0, pz], "root": [0, 0, 0],
                                  "foot_l": [0, 0, 8], "foot_r": [0, 0, 8]}})
    return samples


def run() -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []
    asset_map = json.loads((STAGE / "Selection" / "gait_asset_map.json").read_text(encoding="utf-8"))
    mt = json.loads((REPO / "Stage" / "Animation" / "MotionTransfer" / "Selection" / "manifest.json").read_text(encoding="utf-8"))
    extra = json.loads((STAGE / "Selection" / "gait_extra_manifest.json").read_text(encoding="utf-8"))
    mt_by_id = {c["id"]: c for c in mt["clips"]}
    extra_by_id = {c["id"]: c for c in extra["clips"]}

    # 1. Real manifest consistency
    all_pkgs = {}
    for role, cands in asset_map["roles"].items():
        for c in cands:
            cid = c["clip_id"]
            src = mt_by_id.get(cid) or extra_by_id.get(cid)
            check(checks, f"real manifest has {role}:{cid}", src is not None)
            if src:
                check(checks, f"package matches manifest {cid}", c["package"] == src["output_package"], {"map": c["package"], "manifest": src["output_package"]})
                check(checks, f"tier matches manifest {cid}", c["tier"] == src["tier"], {"map": c["tier"], "manifest": src["tier"]})
                all_pkgs[c["package"]] = c
        pkgs_in_role = [c["package"] for c in cands]
        check(checks, f"role {role} has no duplicate candidate packages", len(pkgs_in_role) == len(set(pkgs_in_role)))
    extra_pkgs = {c["output_package"] for c in extra["clips"]}
    check(checks, "extra outputs disjoint from MotionTransfer selection outputs",
          len(extra_pkgs & {c["output_package"] for c in mt["clips"]}) == 0)

    # 2. All outputs available (real package names) using real measured clips not available offline -> defaults
    sel_all = gait_plan.select_roles(asset_map, set(all_pkgs.keys()))
    check(checks, "all-available resolves every required role", not sel_all["problems"], sel_all["problems"])
    plan_all = gait_plan.build_bs_samples(asset_map, sel_all["selected"], {})
    check(checks, "all-available BlendSpace plan has no problems", not plan_all["problems"], plan_all["problems"])
    coords = [(s["direction"], s["speed"]) for s in plan_all["samples"]]
    check(checks, "no duplicate sample coordinates", len(coords) == len(set(coords)), len(coords))
    check(checks, "all directions on 45-degree grid", all(abs(((d + 180.0) % 45.0)) < 1e-5 for d, _ in coords))
    check(checks, "all speeds within [0,900]", all(0.0 <= y <= 900.0 for _, y in coords))
    check(checks, "idle row has 9 direction samples at speed 0", sum(1 for d, y in coords if y == 0.0) == 9)
    check(checks, "rate scales clamped to [0.75,1.35]", all(0.75 <= s["rate_scale"] <= 1.35 for s in plan_all["samples"]))
    sprint_rates = [s["rate_scale"] for s in plan_all["samples"] if s["speed"] == 810.0]
    check(checks, "sprint sample rates capped <= 1.35 (no unbounded speed-up)", bool(sprint_rates) and max(sprint_rates) <= 1.35, sprint_rates)
    check(checks, "backward samples included when expansion B clips are available",
          any(s["role"] == "walk_b" for s in plan_all["samples"]) and any(s["role"] == "run_b" for s in plan_all["samples"]))

    # 3. Only Tier A outputs available (simulates all Tier B preflight skips)
    tier_a_pkgs = {c["package"] for c in all_pkgs.values() if c["tier"] == "A"}
    sel_a = gait_plan.select_roles(asset_map, tier_a_pkgs)
    check(checks, "Tier-A-only resolves required ground roles via real fallbacks", not sel_a["problems"], sel_a["problems"])
    chosen = {r: (sel_a["selected"][r]["clip_id"] if sel_a["selected"].get(r) else None) for r in
              ("idle", "walk_f", "run_f", "sprint_f", "fall", "crouch_idle", "crouch_walk")}
    check(checks, "Tier-A idle is LookAtPOI clean loop", chosen["idle"] == "LookAtPOI_test_relaxed_idle_loop", chosen)
    check(checks, "Tier-A walk_f is LookAtPOI walk loop", chosen["walk_f"] == "LookAtPOI_test_walk_loop", chosen)
    check(checks, "Tier-A sprint_f is LookAtPOI sprint loop", chosen["sprint_f"] == "LookAtPOI_test_sprint_loop", chosen)
    check(checks, "Tier-A run_f uses clean Run FL / LookAtPOI fallback", chosen["run_f"] in ("M_Relaxed_Run_Loop_FL", "LookAtPOI_test_sprint_loop"), chosen)
    check(checks, "Tier-A crouch_walk uses pilot FL fallback (forward F is Tier B extra)", chosen["crouch_walk"] == "M_Neutral_Crouch_Loop_FL", chosen)
    plan_a = gait_plan.build_bs_samples(asset_map, sel_a["selected"], {})
    check(checks, "Tier-A BlendSpace plan has no problems", not plan_a["problems"], plan_a["problems"])
    check(checks, "Tier-A plan skips optional backward straight samples", all(s.get("optional") for s in plan_a["skipped_optional"]) and len(plan_a["skipped_optional"]) == 4,
          {"skipped": len(plan_a["skipped_optional"])})
    check(checks, "Tier-A plan still has walk/run/sprint rows",
          sum(1 for s in plan_a["samples"] if s["speed"] == 810.0) == 3, [s for s in plan_a["samples"] if s["speed"] == 810.0])

    # 4. Nothing available
    sel_none = gait_plan.select_roles(asset_map, set())
    check(checks, "no outputs reports unresolved required roles", len(sel_none["problems"]) >= 7, sel_none["problems"])

    # 5. Synthetic motion report parsing (explicitly synthetic)
    reports = gait_plan.merge_motion_summaries([synthetic_motion_summary()])
    check(checks, "synthetic: movedata_speed avg preferred", gait_plan.measured_speed_for("clip_both", reports) == (412.5, "movedata_speed_avg"))
    check(checks, "synthetic: pre_root fallback", gait_plan.measured_speed_for("clip_preroot", reports) == (301.0, "pre_root_speed_avg_cm_s"))
    check(checks, "synthetic: contact-slide fallback averages both feet", gait_plan.measured_speed_for("clip_contact", reports) == (220.0, "contact_slide_avg_cm_s"))
    check(checks, "synthetic: no speed -> None", gait_plan.measured_speed_for("clip_none", reports)[0] is None)
    check(checks, "synthetic: skipped status retained", reports.get("clip_skip", {}).get("status") == "skipped_load_failed")
    plan_speed = gait_plan.build_bs_samples(asset_map, sel_all["selected"],
                                            {"M_Relaxed_Run_Loop_F": {"movedata_speed_avg": 300.0, "pre_root_speed_avg_cm_s": None, "contact_slide_avg_cm_s": None}})
    rf = [s for s in plan_speed["samples"] if s["role_requested"] == "run_f" and s["direction"] == 0.0 and s["speed"] == 435.0]
    check(checks, "synthetic: measured run natural speed drives RateScale (435/300 -> capped 1.35)", bool(rf) and abs(rf[0]["rate_scale"] - 1.35) < 1e-6 and rf[0]["speed_source"] == "movedata_speed_avg", rf)
    plan_sprint_cap = gait_plan.build_bs_samples(asset_map, sel_all["selected"],
                                                  {"M_Relaxed_Sprint_Loop_F": {"movedata_speed_avg": 300.0, "pre_root_speed_avg_cm_s": None, "contact_slide_avg_cm_s": None}})
    sf = [s for s in plan_sprint_cap["samples"] if s["role_requested"] == "sprint_f" and s["direction"] == 0.0 and s["speed"] == 810.0]
    check(checks, "synthetic: low sprint natural speed still capped at 1.35", bool(sf) and abs(sf[0]["rate_scale"] - 1.35) < 1e-6, sf)

    # 6. Synthetic jump/land overlay timing heuristics (explicitly synthetic)
    jd = gait_plan.analyze_jump_takeoff_hold(synthetic_jump_samples(), 0.14)
    check(checks, "synthetic: jump takeoff found near 0.333s", jd.get("ok") and 0.2 <= jd.get("hold_sec", 0.0) <= 0.4, jd)
    check(checks, "synthetic: jump samples without takeoff disabled", not gait_plan.analyze_jump_takeoff_hold(
        [{"t": i / 30.0, "curves": {"contact_l": 1.0, "contact_r": 1.0}, "bones": {"pelvis": [0, 0, 95], "foot_l": [0, 0, 8], "foot_r": [0, 0, 8]}} for i in range(60)])["ok"])
    ld = gait_plan.analyze_land_recovery_hold(synthetic_land_samples(), 0.25)
    check(checks, "synthetic: land recovery hold in [0.45,1.5]", ld.get("ok") and 0.45 <= ld.get("hold_sec", 0.0) <= 1.5, ld)
    check(checks, "synthetic: short land report disabled", not gait_plan.analyze_land_recovery_hold([{"t": 0.0, "bones": {"pelvis": [0, 0, 90]}}])["ok"])

    passed = sum(1 for c in checks if c["pass"])
    out = {
        "ok": passed == len(checks),
        "passed": passed,
        "total": len(checks),
        "note": "Real selection manifests are used for layout/fallback checks; motion-report/overlay fixtures are synthetic and labelled synthetic (not measured UE data).",
        "checks": checks,
    }
    rep = STAGE / "Reports" / "gait_plan_self_test.json"
    rep.parent.mkdir(parents=True, exist_ok=True)
    rep.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return out


if __name__ == "__main__":
    r = run()
    print(json.dumps({"ok": r["ok"], "passed": r["passed"], "total": r["total"]}, ensure_ascii=False))
    for c in r["checks"]:
        if not c["pass"]:
            print("FAIL", c["name"], c.get("detail"))
    raise SystemExit(0 if r["ok"] else 1)
