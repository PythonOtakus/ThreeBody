#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline companion analyzer for Stage/Animation/GaitStudio (no UE, no MCP).

Reads an existing Tools/LocomotionQA run directory (real capture output) and produces a
GaitStudio report:
  * parses HERO_GAIT / HERO_GAIT_READY / HERO_GAIT_FALLBACK / HERO_GAIT_TUNING lines from
    logs/ThreeBody_session_slice.log;
  * extracts the baseline-compatible gait/turn/jump metrics from metrics.json;
  * computes crouch posture from pose_samples.csv (median pelvis height above traced ground);
  * optionally compares a candidate run against a baseline run.

It does NOT replace LocomotionQA and does not claim visual acceptance; visual contact sheets and
the 93-item LocomotionQA check set still apply (note: the baseline single-node animation-name
check is expected to differ under the ABP driver; this analyzer provides the ABP-aware evidence).
Writes only to Stage/Animation/GaitStudio/Reports/<run>_analysis.json by default.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import pathlib
import re
import statistics
import sys
from typing import Any, Dict, List, Optional

TOOLS = pathlib.Path(__file__).resolve().parent
STAGE = TOOLS.parents[1]
REPORTS = STAGE / "Reports"


def read_json(p: pathlib.Path, default: Any = None) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def parse_hero_logs(run: pathlib.Path) -> Dict[str, Any]:
    log_path = run / "logs" / "ThreeBody_session_slice.log"
    text = log_path.read_text(encoding="utf-8", errors="ignore") if log_path.exists() else ""
    lines = [ln for ln in text.splitlines() if "HERO_" in ln]
    gait_re = re.compile(
        r"HERO_GAIT driver=(\w+) role=(\w+) overlay=(\w+) air=(\d+) crouch=(\d+) speed=([0-9.]+) dir=(-?[0-9.]+) rate=([0-9.]+) time=([0-9.]+)")
    gait_entries = []
    for ln in lines:
        if "HERO_GAIT driver=" not in ln:
            continue
        m = gait_re.search(ln)
        if m:
            gait_entries.append({"driver": m.group(1), "role": m.group(2), "overlay": m.group(3),
                                 "air": int(m.group(4)), "crouch": int(m.group(5)),
                                 "speed": float(m.group(6)), "dir": float(m.group(7)),
                                 "rate": float(m.group(8)), "time": float(m.group(9))})
    role_seq = [e["role"] for e in gait_entries]
    overlay_seq = [e["overlay"] for e in gait_entries]
    role_transitions = sum(1 for a, b in zip(role_seq, role_seq[1:]) if a != b)
    overlay_transitions = sum(1 for a, b in zip(overlay_seq, overlay_seq[1:]) if a != b)
    return {
        "log_path": str(log_path),
        "log_exists": log_path.exists(),
        "hero_line_count": len(lines),
        "gait_ready_lines": [ln.strip() for ln in lines if "HERO_GAIT_READY" in ln][-3:],
        "gait_load_lines": [ln.strip() for ln in lines if "HERO_GAIT_LOAD" in ln][-3:],
        "gait_fallback_lines": [ln.strip() for ln in lines if "HERO_GAIT_FALLBACK" in ln][-5:],
        "gait_tuning_lines": [ln.strip() for ln in lines if "HERO_GAIT_TUNING" in ln][-3:],
        "gait_montage_fail_lines": [ln.strip() for ln in lines if "HERO_GAIT_MONTAGE_FAIL" in ln][-5:],
        "gait_entry_count": len(gait_entries),
        "driver_ready": any("HERO_GAIT_READY" in ln and "driver=abp" in ln for ln in lines),
        "driver_fallback": any("HERO_GAIT_FALLBACK" in ln for ln in lines),
        "roles_seen": sorted(set(role_seq)),
        "overlays_seen": sorted(set(overlay_seq)),
        "role_transitions": role_transitions,
        "overlay_transitions": overlay_transitions,
        "role_sequence_first": role_seq[:80],
        "overlay_sequence_first": overlay_seq[:80],
        "gait_entries": gait_entries,
        "hero_state_keys": sorted(set(re.findall(r"HERO_STATE key=([a-z]+)", "\n".join(lines)))),
    }


def extract_metrics(run: pathlib.Path) -> Dict[str, Any]:
    m = read_json(run / "metrics.json", {}) or {}
    stride_keep = ["speedMedianCmS", "sampleRateHz", "cadenceStepsPerMin", "stepLengthCmMean", "cycleTimeS",
                   "footSlideMeanCmS", "footSlideP95CmS", "slideDistCm", "footSlideSensitivityCmS",
                   "thighSwingRangeDeg", "kneeFlexRangeDeg", "armSwingRangeDeg", "elbowFlexRangeDeg",
                   "torsoTwistRangeDeg", "torsoLeanRangeDeg", "pelvisBobCm", "pelvisSwayCm",
                   "hemLegMinDistCm", "accelTimeS", "stopTimeS", "stopDistCm", "idleLatencyS", "animOrder"]
    gait = {}
    for seq, v in (m.get("gait") or {}).items():
        d = {k: v.get(k) for k in stride_keep if k in v}
        order = v.get("animOrder") or []
        d["animSwitchCount"] = sum(1 for a, b in zip(order, order[1:]) if a != b)
        d["animUniqueCount"] = len(set(order))
        gait[seq] = d
    turns = {}
    for seq, v in (m.get("turns") or {}).items():
        order = v.get("animOrder") or []
        turns[seq] = {
            "speedDropPctVsPre": v.get("speedDropPctVsPre"),
            "minSpeedDuringTurnCmS": v.get("minSpeedDuringTurnCmS"),
            "slipAngleTurnMaxDeg": v.get("slipAngleTurnMaxDeg"),
            "slipBelow12DegTimeS": v.get("slipBelow12DegTimeS"),
            "actorYawReach90PctTimeS": v.get("actorYawReach90PctTimeS"),
            "footSlideDuringTurnMeanCmS": (v.get("footSlideDuringTurn") or {}).get("meanCmS"),
            "footSlideDuringTurnP95CmS": (v.get("footSlideDuringTurn") or {}).get("p95CmS"),
            "footSlideTotalCm": (v.get("footSlideDuringTurn") or {}).get("totalSlideCm"),
            "animOrder": order,
            "animSwitchCount": sum(1 for a, b in zip(order, order[1:]) if a != b),
        }
    jump = dict(m.get("jump") or {})
    return {"gait": gait, "turns": turns, "jump": jump}


def crouch_posture(run: pathlib.Path) -> Dict[str, Any]:
    csv_path = run / "pose_samples.csv"
    if not csv_path.exists():
        return {"ok": False, "reason": "pose_samples.csv missing"}
    by = collections.defaultdict(list)
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            try:
                pz = float(row["b_pelvis_z"])
                gz = float(row["gz"])
                by[(row.get("seq", ""), row.get("pass", ""))].append({
                    "pelvisAboveGround": pz - gz,
                    "anim": row.get("anim"),
                    "caph": row.get("caph"),
                    "crouch": row.get("crouch"),
                })
            except Exception:
                continue

    def med(seq: str, pass_name: str = "metrics") -> Optional[Dict[str, Any]]:
        vals = by.get((seq, pass_name)) or []
        if not vals:
            return None
        return {
            "n": len(vals),
            "pelvisAboveGroundMedianCm": round(statistics.median(v["pelvisAboveGround"] for v in vals), 3),
            "pelvisAboveGroundMinCm": round(min(v["pelvisAboveGround"] for v in vals), 3),
            "pelvisAboveGroundMaxCm": round(max(v["pelvisAboveGround"] for v in vals), 3),
            "caph": sorted(set(str(v["caph"]) for v in vals)),
            "crouchFlags": sorted(set(str(v["crouch"]) for v in vals)),
            "animSeen": sorted(set(str(v["anim"]) for v in vals)),
        }

    idle = med("idle_front", "metrics") or med("idle_front", "visual")
    crouch = med("crouch_walk_back", "metrics") or med("crouch_walk_back", "visual")
    jog = med("jog_front", "metrics") or med("jog_back", "metrics")
    out: Dict[str, Any] = {"ok": bool(idle and crouch), "idleStanding": idle, "crouchWalk": crouch, "jogReference": jog}
    if idle and crouch:
        drop = idle["pelvisAboveGroundMedianCm"] - crouch["pelvisAboveGroundMedianCm"]
        out["crouchPelvisDropVsIdleCm"] = round(drop, 3)
        if jog:
            out["crouchPelvisDropVsJogCm"] = round(jog["pelvisAboveGroundMedianCm"] - crouch["pelvisAboveGroundMedianCm"], 3)
        out["visualCrouchPostureDetected"] = bool(drop >= 14.0)
    return out


def analyze(run: pathlib.Path, baseline: Optional[pathlib.Path] = None) -> Dict[str, Any]:
    run = run.resolve()
    summary = read_json(run / "summary.json", {}) or {}
    analysis = read_json(run / "analysis.json", {}) or {}
    logs = parse_hero_logs(run)
    metrics = extract_metrics(run)
    posture = crouch_posture(run)
    checks: List[Dict[str, Any]] = []
    informational = bool(summary.get("tag") == "baseline" and not logs["driver_ready"])

    def chk(name: str, cond: bool, detail: Any = None, status: Optional[str] = None) -> None:
        checks.append({"name": name, "pass": bool(cond), "status": status or ("PASS" if cond else "FAIL"), "detail": detail})

    if logs["driver_ready"]:
        chk("GaitStudio ABP driver active (HERO_GAIT_READY driver=abp)", True, logs["gait_ready_lines"][-1:] if logs["gait_ready_lines"] else None)
        chk("no HERO_GAIT_FALLBACK lines", not logs["driver_fallback"], logs["gait_fallback_lines"])
        chk("no HERO_GAIT_MONTAGE_FAIL lines", not logs["gait_montage_fail_lines"], logs["gait_montage_fail_lines"])
        seen = set(logs["roles_seen"])
        need = {"idle", "sprint", "crouch_idle", "crouch_walk"}
        missing = sorted(need - seen)
        chk("HERO_GAIT roles observed cover idle/sprint/crouch_idle/crouch_walk", not missing, {"seen": sorted(seen), "missing": missing})
        chk("overlay switching bounded (<= 24 transitions in full run)", logs["overlay_transitions"] <= 24, logs["overlay_transitions"])
    elif logs["gait_entry_count"] == 0:
        # Baseline legacy single-node run or a run without GaitStudio logs.
        chk("GaitStudio ABP logs present", False, "no HERO_GAIT_READY/HERO_GAIT lines (baseline legacy single-node or not captured)", status="INFO" if informational else "NOT_VERIFIED")
    else:
        chk("GaitStudio ABP driver ready line present", False, logs["gait_ready_lines"] or logs["gait_fallback_lines"] or "HERO_GAIT lines exist without READY")

    if posture.get("ok"):
        drop = float(posture.get("crouchPelvisDropVsIdleCm", 0.0))
        if logs["driver_ready"]:
            chk("visual crouch posture: crouch-walk pelvis drops >= 14 cm below standing idle", drop >= 14.0,
                {"dropCm": drop, "crouch": posture["crouchWalk"], "idle": posture["idleStanding"]})
        else:
            chk("visual crouch posture baseline observation", drop >= 14.0,
                {"dropCm": drop, "note": "baseline expected to fail (standing animation under crouched capsule)"}, status="INFO")
    else:
        chk("crouch posture quantifiable from pose_samples.csv", False, posture, status="INFO" if informational else "FAIL")

    # Summary checks from LocomotionQA (kept verbatim; note the single-node asset-name check may differ under ABP)
    qa_checks = summary.get("checks") or []
    qa_failed = [c.get("name") for c in qa_checks if not c.get("pass")]
    qa_analysis_checks = ((analysis.get("checks") or summary.get("analysis") or {}) or {}).get("checks") if isinstance(analysis.get("checks") or summary.get("analysis"), dict) else None

    out: Dict[str, Any] = {
        "kind": "gaitstudio_companion_analysis",
        "run": str(run),
        "runTag": summary.get("tag"),
        "editorPid": summary.get("editorPid"),
        "engineVersion": summary.get("engineVersion"),
        "locomotionQa": {"result": summary.get("result"), "passed": summary.get("passed"), "failed": summary.get("failed"),
                         "checkCount": len(qa_checks), "failedNames": qa_failed,
                         "note": "Under the ABP driver LocomotionQA's snapshot anim column becomes 'ERR' and its legacy single-node asset-name check is expected to differ; all pose/visual/perf checks remain valid and are supplemented by HERO_GAIT logs here."},
        "logs": {k: v for k, v in logs.items() if k != "gait_entries"},
        "metrics": metrics,
        "crouchPosture": posture,
        "checks": checks,
        "ok": all(c["pass"] for c in checks if c["status"] in ("PASS", "FAIL")),
        "notExecuted": ["No UE/PIE execution was performed by this offline analyzer; it only reads an existing LocomotionQA run directory."],
    }
    if baseline:
        base = baseline.resolve()
        bm = extract_metrics(base)
        bpost = crouch_posture(base)
        deltas: Dict[str, Any] = {"baselineRun": str(base), "gait": {}, "turns": {}, "jump": {}, "crouchPosture": {}}
        for seq, v in metrics["gait"].items():
            b = (bm["gait"] or {}).get(seq) or {}
            d = {}
            for k in ("footSlideMeanCmS", "footSlideP95CmS", "cadenceStepsPerMin", "stepLengthCmMean", "cycleTimeS",
                      "accelTimeS", "stopTimeS", "stopDistCm", "idleLatencyS", "animSwitchCount"):
                if isinstance(v.get(k), (int, float)) and isinstance(b.get(k), (int, float)):
                    d[k] = {"baseline": b[k], "candidate": v[k], "delta": round(v[k] - b[k], 4)}
            deltas["gait"][seq] = d
        for seq, v in metrics["turns"].items():
            b = (bm["turns"] or {}).get(seq) or {}
            d = {}
            for k in ("speedDropPctVsPre", "minSpeedDuringTurnCmS", "slipAngleTurnMaxDeg", "slipBelow12DegTimeS",
                      "footSlideDuringTurnMeanCmS", "footSlideDuringTurnP95CmS", "animSwitchCount"):
                if isinstance(v.get(k), (int, float)) and isinstance(b.get(k), (int, float)):
                    d[k] = {"baseline": b[k], "candidate": v[k], "delta": round(v[k] - b[k], 4)}
            deltas["turns"][seq] = d
        for k in ("airborneEstimatedS", "takeoffTimeAfterPressS", "maxFeetClearanceCm", "peakPelvisAboveGroundCm", "landToIdleAnimLatencyS"):
            if isinstance(metrics["jump"].get(k), (int, float)) and isinstance(bm["jump"].get(k), (int, float)):
                deltas["jump"][k] = {"baseline": bm["jump"][k], "candidate": metrics["jump"][k], "delta": round(metrics["jump"][k] - bm["jump"][k], 4)}
        if posture.get("crouchPelvisDropVsIdleCm") is not None and bpost.get("crouchPelvisDropVsIdleCm") is not None:
            deltas["crouchPosture"] = {
                "crouchPelvisDropVsIdleCm": {"baseline": bpost["crouchPelvisDropVsIdleCm"], "candidate": posture["crouchPelvisDropVsIdleCm"],
                                             "delta": round(posture["crouchPelvisDropVsIdleCm"] - bpost["crouchPelvisDropVsIdleCm"], 3)},
                "baselineVisualCrouchDetected": bpost.get("visualCrouchPostureDetected"),
                "candidateVisualCrouchDetected": posture.get("visualCrouchPostureDetected"),
            }
        deltas["candidateRoleTransitions"] = logs["role_transitions"]
        deltas["candidateOverlayTransitions"] = logs["overlay_transitions"]
        out["compareToBaseline"] = deltas
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="GaitStudio offline companion analyzer for LocomotionQA runs")
    ap.add_argument("--run", required=True, help="LocomotionQA run directory")
    ap.add_argument("--baseline", default="", help="optional baseline LocomotionQA run directory")
    ap.add_argument("--out", default="", help="output JSON path (default Stage/Animation/GaitStudio/Reports/<run>_analysis.json)")
    args = ap.parse_args()
    run = pathlib.Path(args.run)
    if not run.exists():
        print(f"run directory missing: {run}", file=sys.stderr)
        return 2
    res = analyze(run, pathlib.Path(args.baseline) if args.baseline else None)
    out = pathlib.Path(args.out) if args.out else (REPORTS / (run.name + "_analysis.json"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    brief = {"ok": res["ok"], "runTag": res["runTag"], "driverReady": res["logs"]["driver_ready"],
             "gaitEntries": res["logs"]["gait_entry_count"], "checks": len(res["checks"]),
             "crouchDropCm": (res.get("crouchPosture") or {}).get("crouchPelvisDropVsIdleCm"),
             "qaFailed": res["locomotionQa"]["failedNames"], "out": str(out)}
    print(json.dumps(brief, ensure_ascii=False, indent=2))
    return 0 if res["ok"] or res["runTag"] == "baseline" else 1


if __name__ == "__main__":
    raise SystemExit(main())
