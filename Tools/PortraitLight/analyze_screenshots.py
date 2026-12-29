#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline luminance/clipping evidence from REAL existing screenshots + review results.

Default mode (no arguments):
  Reads the real baseline screenshots under Saved/ResidentReview and
  Saved/AdventureNext (read-only), measures face/clothes/ground luminance and
  near-black clipping, writes Docs/evidence/reference_metrics.json and checks
  that the pre-patch evidence really exhibits the backlit/black problem while
  lit controls stay healthy.

--review-dir <dir>:
  Reads a summary.json produced by review_portrait_light.py, measures each
  same-camera A/B pair with portrait_metrics, evaluates thresholds from
  threebody-portrait-light.json and writes <dir>/metrics.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import portrait_metrics as pm  # noqa: E402


def detect_project_root() -> Path:
    for p in HERE.parents:
        if (p / "ThreeBody.uproject").exists():
            return p
    raise RuntimeError("cannot locate ThreeBody.uproject")


def detect_stage_root(project: Path) -> Path:
    # Installed copy: thresholds must come from the live project config that was tuned in PIE.
    if (project / "Content/Data/threebody-portrait-light.json").exists():
        return project
    for p in HERE.parents:
        if p.name == "Stage" and p.name == "Stage":
            cand = p / "Characters" / "PortraitLight"
            if (cand / "Content/Data/threebody-portrait-light.json").exists():
                return cand
    return project / "Stage" / "Characters" / "PortraitLight"


# ROIs are (x0, y0, x1, y1) in 1280x772 reference screenshots, verified against the actual pixels.
REFERENCE_PROFILES: List[Dict[str, Any]] = [
    {
        "id": "hero_02_backlit",
        "image": "Saved/ResidentReview/hero_armfix_20261222_081150/screenshots/02_idle_front_near.png",
        "title": "Hero front near, backlit (current pre-patch state)",
        "rois": {
            "head": [614, 346, 668, 402],
            "torso_clothes": [600, 414, 700, 560],
            "ground": [900, 500, 1150, 620],
        },
        "expect": {
            "dark_problem": True,
            "checks": [
                {"roi": "torso_clothes", "stat": "luma_p50", "op": "<=", "value": 8.0},
                {"roi": "torso_clothes", "stat": "frac_le_4", "op": ">=", "value": 0.45},
                        {"roi": "ground", "stat": "frac_ge_245", "op": "<=", "value": 0.01},
            ],
        },
    },
    {
        "id": "hero_05b_sunlit_control",
        "image": "Saved/ResidentReview/hero_armfix_20261222_081150/screenshots/05b_idle_front_near_lit.png",
        "title": "Hero front near, sunlit control (same camera spot, hero turned to sun)",
        "rois": {
            "head": [614, 346, 668, 402],
            "torso_clothes": [600, 414, 700, 560],
            "ground": [900, 500, 1150, 620],
        },
        "expect": {
            "dark_problem": False,
            "checks": [
                {"roi": "head", "stat": "luma_p50", "op": ">=", "value": 100.0},
                {"roi": "torso_clothes", "stat": "luma_p50", "op": ">=", "value": 50.0},
                {"roi": "head", "stat": "frac_ge_245", "op": "<=", "value": 0.005},
                {"roi": "ground", "stat": "frac_ge_245", "op": "<=", "value": 0.01},
            ],
        },
    },
    {
        "id": "bo_08_closeup_upper",
        "image": "Saved/ResidentReview/bo_fit_20261222/final_run2_reentry_08_closeup_front_upper.png",
        "title": "Bo closeup upper body: lit half vs shadow half",
        "rois": {
            "face_lit": [585, 135, 648, 262],
            "face_shadow": [656, 135, 706, 262],
            "torso_lit": [505, 340, 660, 600],
            "torso_shadow": [715, 340, 870, 600],
            "ground": [1000, 480, 1220, 640],
        },
        "expect": {
            "dark_problem": True,
            "checks": [
                {"roi": "face_lit", "stat": "luma_p50", "op": ">=", "value": 90.0},
                {"roi": "face_shadow", "stat": "luma_p50", "op": "<=", "value": 6.0},
                {"roi": "face_shadow", "stat": "frac_le_4", "op": ">=", "value": 0.60},
                {"roi": "torso_shadow", "stat": "luma_p50", "op": "<=", "value": 6.0},
                {"roi": "ground", "stat": "frac_ge_245", "op": "<=", "value": 0.01},
            ],
        },
    },
    {
        "id": "guard_diag_exp00_baseline",
        "image": "Saved/ResidentReview/guard_pass01_diag_20261222/exp00_baseline_R.png",
        "title": "Guard right closeup baseline before diagnostic key light",
        "rois": {
            "face": [535, 300, 755, 490],
            "torso": [360, 580, 910, 760],
            "backdrop": [80, 100, 300, 600],
            "sky": [1000, 80, 1230, 280],
        },
        "expect": {
            "dark_problem": True,
            "checks": [
                {"roi": "face", "stat": "luma_p50", "op": "<=", "value": 15.0},
                {"roi": "torso", "stat": "luma_p50", "op": "<=", "value": 8.0},
                {"roi": "backdrop", "stat": "frac_le_4", "op": ">=", "value": 0.95},
            ],
        },
    },
    {
        "id": "guard_diag_exp01_key_control",
        "image": "Saved/ResidentReview/guard_pass01_diag_20261222/exp01_key3000.png",
        "title": "Guard closeup with diagnostic 3000 soft key (control proving fill readability)",
        "rois": {
            "face": [535, 300, 755, 490],
            "torso": [360, 580, 910, 760],
            "backdrop": [80, 100, 300, 600],
            "sky": [1000, 80, 1230, 280],
        },
        "expect": {
            "dark_problem": False,
            "checks": [
                {"roi": "face", "stat": "luma_p50", "op": ">=", "value": 90.0},
                {"roi": "torso", "stat": "luma_p50", "op": ">=", "value": 25.0},
                {"roi": "face", "stat": "frac_ge_245", "op": "<=", "value": 0.005},
                {"roi": "backdrop", "stat": "frac_le_4", "op": ">=", "value": 0.95},
            ],
        },
    },
    {
        "id": "night_12_ending",
        "image": "Saved/AdventureNext/overnight_route_upper_v9_resumeFinal/12_long_night_ending.png",
        "title": "Night ending at G portal: hero back and guard silhouette",
        "rois": {
            "hero_back": [515, 300, 630, 600],
            "guard_left": [20, 380, 165, 720],
            "ground_mid": [760, 420, 1000, 550],
            "ground_far": [1040, 180, 1230, 340],
        },
        "expect": {
            "dark_problem": True,
            "checks": [
                {"roi": "hero_back", "stat": "luma_p50", "op": "<=", "value": 20.0},
                {"roi": "hero_back", "stat": "frac_le_4", "op": ">=", "value": 0.20},
                {"roi": "guard_left", "stat": "frac_le_4", "op": ">=", "value": 0.35},
                {"roi": "ground_mid", "stat": "luma_p50", "op": ">=", "value": 35.0},
            ],
        },
    },
    {
        "id": "fab_11_trio_day_control",
        "image": "Saved/ResidentReview/fab_pass01_review_current/11_fire_bo_warm.png",
        "title": "A/B trio day control: sunlit Wenwang/Bo readable against ground",
        "rois": {
            "wenwang": [470, 320, 548, 465],
            "bo_dress": [735, 330, 855, 440],
            "ground": [80, 540, 380, 680],
        },
        "expect": {
            "dark_problem": False,
            "checks": [
                {"roi": "wenwang", "stat": "luma_p50", "op": ">=", "value": 100.0},
                {"roi": "bo_dress", "stat": "luma_p50", "op": ">=", "value": 80.0},
                {"roi": "ground", "stat": "frac_ge_245", "op": "<=", "value": 0.01},
            ],
        },
    },
]


def compare_op(value: float, op: str, target: float) -> bool:
    if op == ">=":
        return value >= target
    if op == "<=":
        return value <= target
    if op == ">":
        return value > target
    if op == "<":
        return value < target
    raise ValueError(f"bad op {op}")


def analyze_reference(project: Path, stage: Path) -> Dict[str, Any]:
    import numpy as np
    report: Dict[str, Any] = {
        "action": "portrait_light_reference_metrics",
        "images": [],
        "checks": [],
        "expected_blue_sun_screenshot": None,
        "note": "No real blue-sun screenshot exists in Saved/ResidentReview or Saved/AdventureNext at this stage; blue day is covered by simulate_lighting.py and the future PIE review scenario. All other entries are real captured PNGs.",
    }
    for prof in REFERENCE_PROFILES:
        path = project / prof["image"]
        entry: Dict[str, Any] = {"id": prof["id"], "title": prof["title"], "image": prof["image"]}
        if not path.exists():
            entry["error"] = "missing screenshot"
            report["images"].append(entry)
            report["checks"].append({"name": f"{prof['id']}: screenshot exists", "pass": False, "detail": str(path)})
            continue
        rgb = pm.load_rgb(path)
        h, w = rgb.shape[:2]
        stats = {}
        for roi_name, roi in prof["rois"].items():
            sx = w / 1280.0
            sy = h / 772.0
            scaled = [int(round(roi[0] * sx)), int(round(roi[1] * sy)), int(round(roi[2] * sx)), int(round(roi[3] * sy))]
            stats[roi_name] = pm.roi_stats(rgb, scaled)
        entry.update({
            "exists": True,
            "bytes": path.stat().st_size,
            "sha256": pm.file_sha256(path),
            "resolution": [w, h],
            "rois": stats,
            "dark_problem_expected": bool(prof["expect"].get("dark_problem", False)),
        })
        report["images"].append(entry)
        for chk in prof["expect"]["checks"]:
            st = stats[chk["roi"]]
            ok = compare_op(float(st[chk["stat"]]), chk["op"], float(chk["value"]))
            report["checks"].append({
                "name": f"{prof['id']}: {chk['roi']}.{chk['stat']} {chk['op']} {chk['value']}",
                "pass": bool(ok),
                "detail": {"actual": st[chk["stat"]], "roi": chk["roi"]},
            })
    return report


def analyze_review_dir(review_dir: Path, stage: Path) -> Dict[str, Any]:
    summary_path = review_dir / "summary.json"
    if not summary_path.exists():
        raise SystemExit(f"[ERROR] summary.json not found in {review_dir}")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    thresholds = json.loads((stage / "Content/Data/threebody-portrait-light.json").read_text(encoding="utf-8"))["review"]["thresholds"]
    out: Dict[str, Any] = {"action": "portrait_light_review_metrics", "review_dir": str(review_dir), "pairs": [], "checks": []}
    for pair in summary.get("pairs", []):
        scenario = pair.get("scenario", "?")
        kind = pair.get("kind", "day")
        a_path = Path(pair.get("a_file", ""))
        b_path = Path(pair.get("b_file", ""))
        if not a_path.is_absolute():
            a_path = review_dir / a_path
        if not b_path.is_absolute():
            b_path = review_dir / b_path
        if not a_path.exists() and (review_dir / "screenshots" / Path(pair.get("a_file", "")).name).exists():
            a_path = review_dir / "screenshots" / Path(pair.get("a_file", "")).name
        if not b_path.exists() and (review_dir / "screenshots" / Path(pair.get("b_file", "")).name).exists():
            b_path = review_dir / "screenshots" / Path(pair.get("b_file", "")).name
        if not a_path.exists() or not b_path.exists():
            out["checks"].append({"name": f"{scenario}: A/B screenshots exist", "pass": False, "detail": [str(a_path), str(b_path)]})
            continue
        rp = pair.get("rois", pair)
        if not isinstance(rp, dict) or "char_roi" not in rp or "ground_roi" not in rp:
            out["checks"].append({"name": f"{scenario}: ROI metadata present", "pass": False, "detail": list(rp.keys()) if isinstance(rp, dict) else None})
            continue
        analysis = pm.compare_ab(a_path, b_path, rp["char_roi"], rp["ground_roi"],
                                 rp.get("world_roi"), rp.get("face_roi"), rp.get("clothes_roi"),
                                 rp.get("hair_roi"))
        checks = pm.evaluate_ab_checks(scenario, kind, analysis, thresholds)
        out["pairs"].append({"scenario": scenario, "kind": kind, "roi_meta": pair, "analysis": analysis, "checks": checks})
        out["checks"].extend(checks)
    out["passed"] = sum(1 for c in out["checks"] if c["pass"])
    out["failed"] = sum(1 for c in out["checks"] if not c["pass"])
    out["ok"] = out["failed"] == 0 and len(out["checks"]) > 0
    (review_dir / "metrics.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="PortraitLight screenshot metrics (offline)")
    ap.add_argument("--project-root", default="")
    ap.add_argument("--stage-root", default="")
    ap.add_argument("--review-dir", default="", help="analyze A/B screenshots from review_portrait_light.py output")
    ap.add_argument("--out", default="", help="write JSON here (default Docs/evidence/*.json)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    project = Path(args.project_root).resolve() if args.project_root else detect_project_root()
    stage = Path(args.stage_root).resolve() if args.stage_root else detect_stage_root(project)
    if args.review_dir:
        out = analyze_review_dir(Path(args.review_dir).resolve(), stage)
        if args.out:
            Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"review metrics: passed={out['passed']} failed={out['failed']} ok={out['ok']}")
        for c in out["checks"]:
            if not c["pass"]:
                print(f"[FAIL] {c['name']} | {c.get('detail')}")
        return 0 if out["ok"] else 1

    report = analyze_reference(project, stage)
    report["passed"] = sum(1 for c in report["checks"] if c["pass"])
    report["failed"] = sum(1 for c in report["checks"] if not c["pass"])
    report["ok"] = report["failed"] == 0 and report["passed"] > 0
    out_path = Path(args.out).resolve() if args.out else stage / "Docs/evidence/reference_metrics.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"reference metrics: passed={report['passed']} failed={report['failed']} ok={report['ok']} -> {out_path}")
    for img in report["images"]:
        if img.get("exists"):
            s = img["rois"]
            key = next(iter(s))
            print(f"  {img['id']}: " + " | ".join(f"{k} p50={v.get('luma_p50')} lo4={v.get('frac_le_4')}" for k, v in s.items()))
    if not args.json:
        for c in report["checks"]:
            if not c["pass"]:
                print(f"[FAIL] {c['name']} | {c.get('detail')}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
