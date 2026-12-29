# -*- coding: utf-8 -*-
"""离线验证：用真实 LocomotionQA 数据与 MotionTransfer 轨迹检验阈值与工具一致性。

断言：
  * baseline_20261222_135410（原生 MM_Idle）所有站立阈值 PASS
  * gaitstudio_20261222_175707（v1）FAIL 且关键失败项（骨盆/双膝/头顶/晃动）
  * gaitstudio_v2_20261222_181615（v2，当前半蹲）FAIL 且关键失败项（骨盆/双膝/球骨/脚踝/头顶/晃动）
  * 我们离线算出的 sway 与 Saved/LocomotionQA/*/analysis.json 原始值一致（<=0.02cm）
  * MotionTransfer 重定向 idle 片段本身骨盆~90cm、球骨~8.5cm 离地（证明问题在片段）
输出 Reports/threshold_selftest.json。不接触 UE。
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parents[3]
sys.path.insert(0, str(TOOLS_DIR))
import idle_rescue_lib as lib  # noqa: E402

QA_ROOT = ROOT / "Saved" / "LocomotionQA"
OUT = TOOLS_DIR.parent / "Reports" / "threshold_selftest.json"


def load_agg(tag: str):
    rows = [r for r in csv.DictReader(open(QA_ROOT / tag / "pose_samples.csv", encoding="utf-8-sig"))
            if r.get("seq") == "idle_front" and r.get("pass") == "metrics"]
    recs = [lib.offline_record_from_csv_row(r) for r in rows]
    return lib.aggregate_pose_records(recs), lib.evaluate_idle_metrics(lib.aggregate_pose_records(recs))


def mt_idle_stats():
    p = ROOT / "Saved" / "MotionTransfer" / "Reports" / "mt_clean_v3_20261222" / "LookAtPOI_test_relaxed_idle_loop.json"
    d = json.loads(p.read_text(encoding="utf-8-sig"))
    samples = d["samples"]
    out = {"source_report": str(p.relative_to(ROOT)).replace("\\", "/"), "samples": len(samples), "bones": {}}
    for bn in ["pelvis", "foot_l", "foot_r", "ball_l", "ball_r"]:
        zs = [float(s["bones"][bn][2]) for s in samples]
        out["bones"][bn] = lib.summarize(zs)
    out["curves"] = sorted({k.lower() for s in samples for k in (s.get("curves") or {}).keys()})
    return out


def main() -> int:
    checks = []

    def add(name, ok, detail=None):
        checks.append({"name": name, "pass": bool(ok), "detail": detail})

    # 1) geometry unit checks
    add("unit_knee_straight_180", abs(lib.knee_extension_deg((0, 0, 100), (0, 0, 50), (0, 0, 0)) - 180.0) < 1e-6,
        lib.knee_extension_deg((0, 0, 100), (0, 0, 50), (0, 0, 0)))
    add("unit_knee_right_angle_90", abs(lib.knee_extension_deg((0, 0, 100), (0, 0, 50), (0, 50, 50)) - 90.0) < 1e-6,
        lib.knee_extension_deg((0, 0, 100), (0, 0, 50), (0, 50, 50)))

    # 2) real baseline/v1/v2
    results = {}
    for tag in ("baseline_20261222_135410", "gaitstudio_20261222_175707", "gaitstudio_v2_20261222_181615"):
        agg, ev = load_agg(tag)
        results[tag] = {"aggregate": agg, "evaluation": ev}
    base = results["baseline_20261222_135410"]
    v1 = results["gaitstudio_20261222_175707"]
    v2 = results["gaitstudio_v2_20261222_181615"]
    add("baseline_pass_all_idle_gates", base["evaluation"]["pass"] is True, base["evaluation"]["failed"])
    add("v1_fails_half_squat", v1["evaluation"]["pass"] is False and
        all(k in v1["evaluation"]["failed"] for k in ("pelvis_height", "knee_ext_l", "knee_ext_r", "breathing_head")),
        v1["evaluation"]["failed"])
    add("v2_fails_half_squat", v2["evaluation"]["pass"] is False and
        all(k in v2["evaluation"]["failed"] for k in ("pelvis_height", "knee_ext_l", "knee_ext_r",
                                                       "ball_l_ground", "ball_r_ground", "head_height",
                                                       "breathing_head", "pelvis_stability")),
        v2["evaluation"]["failed"])

    # 3) cross-validate our sway numbers against QA's original analysis.json
    for tag, rec in results.items():
        qa = json.loads((QA_ROOT / tag / "analysis.json").read_text(encoding="utf-8-sig"))
        qa_idle = qa.get("idle") or {}
        qa_sway = qa_idle.get("sway") or {}
        diffs = {}
        for bn in ["head", "hand_l", "hand_r", "spine_04", "pelvis", "foot_l", "foot_r"]:
            ref = (qa_sway.get(bn) or {}).get("maxDispFromMeanCm")
            ours = rec["aggregate"]["sway"][bn]["max_disp_from_mean_cm"]
            diffs[bn] = None if ref is None else round(abs(float(ref) - float(ours)), 3)
        ok = all(v is not None and v <= 0.02 for v in diffs.values())
        add("sway_matches_qa_analysis:" + tag, ok, diffs)

    # 4) MotionTransfer retargeted idle clip evidence
    mt = mt_idle_stats()
    add("mt_idle_clip_pelvis_compressed", 88.0 <= mt["bones"]["pelvis"]["mean"] <= 93.0, mt["bones"]["pelvis"])
    add("mt_idle_clip_balls_floating", mt["bones"]["ball_l"]["mean"] >= 6.0 and mt["bones"]["ball_r"]["mean"] >= 6.0,
        {"ball_l": mt["bones"]["ball_l"]["mean"], "ball_r": mt["bones"]["ball_r"]["mean"]})
    add("mt_idle_clip_has_no_locomotion_curves",
        all(c.startswith("face") or c == "disablefaceoverride" for c in mt["curves"]), mt["curves"])

    result = {
        "schema": 1,
        "tool": "Stage/Animation/IdleRescue/Tools/verify_idle_metrics.py",
        "offline_only": True,
        "ok": all(c["pass"] for c in checks),
        "passed": sum(1 for c in checks if c["pass"]),
        "total": len(checks),
        "checks": checks,
        "thresholds": lib.THRESHOLDS,
        "motiontransfer_idle_evidence": mt,
        "summary": {
            tag: {
                "pass": r["evaluation"]["pass"],
                "failed": r["evaluation"]["failed"],
                "pelvis_above_ground_mean_cm": r["aggregate"]["pelvis_above_ground_mean_cm"],
                "knee_ext_l_mean_deg": r["aggregate"]["knee_ext_l_mean_deg"],
                "knee_ext_r_mean_deg": r["aggregate"]["knee_ext_r_mean_deg"],
                "ball_l_mean_cm": r["aggregate"]["ball_l_mean_cm"],
                "ball_r_mean_cm": r["aggregate"]["ball_r_mean_cm"],
                "head_above_ground_mean_cm": r["aggregate"]["head_above_ground_mean_cm"],
            } for tag, r in results.items()
        },
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", OUT, "ok=%s %d/%d" % (result["ok"], result["passed"], result["total"]))
    for c in checks:
        if not c["pass"]:
            print("FAIL:", c["name"], c["detail"])
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
