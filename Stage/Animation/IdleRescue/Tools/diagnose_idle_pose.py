# -*- coding: utf-8 -*-
"""离线诊断：对比 LocomotionQA pose_samples.csv 中 idle_front 的姿态量化差异。
只读 Saved/LocomotionQA，不接触 UE。结果写到 Stage/Animation/IdleRescue/Reports/idle_pose_metrics.json。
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
OUT = TOOLS_DIR.parent / "Reports" / "idle_pose_metrics.json"

TAGS = [
    "baseline_20261222_135410",
    "gaitstudio_20261222_175707",
    "gaitstudio_v2_20261222_181615",
]


def analyze_tag(tag: str):
    path = QA_ROOT / tag / "pose_samples.csv"
    rows = [
        r for r in csv.DictReader(open(path, encoding="utf-8-sig"))
        if r.get("seq") == "idle_front" and r.get("pass") == "metrics"
    ]
    if not rows:
        return {"error": "no idle_front metrics rows", "path": str(path)}
    records = [lib.offline_record_from_csv_row(r) for r in rows]
    agg = lib.aggregate_pose_records(records)
    evaluation = lib.evaluate_idle_metrics(agg)
    return {
        "tag": tag,
        "rows": len(rows),
        "anim_assets": agg["anim_assets"],
        "aggregate": agg,
        "evaluation": evaluation,
    }


def main() -> int:
    report = {
        "schema": 1,
        "tool": "Stage/Animation/IdleRescue/Tools/diagnose_idle_pose.py",
        "note": "Offline only. Body bones (SK_Guard) from LocomotionQA CSV; ground=actor_z-caph.",
        "thresholds": lib.THRESHOLDS,
        "tags": {},
    }
    for tag in TAGS:
        report["tags"][tag] = analyze_tag(tag)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", OUT)
    for tag, rec in report["tags"].items():
        if "evaluation" in rec:
            a = rec["aggregate"]
            print("%s rows=%d pass=%s failed=%s pelvis=%.2f knee=%.1f/%.1f ball=%.2f/%.2f head=%.2f" % (
                tag, rec["rows"], rec["evaluation"]["pass"], ",".join(rec["evaluation"]["failed"]),
                a["pelvis_above_ground_mean_cm"], a["knee_ext_l_mean_deg"], a["knee_ext_r_mean_deg"],
                a["ball_l_mean_cm"], a["ball_r_mean_cm"], a["head_above_ground_mean_cm"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
