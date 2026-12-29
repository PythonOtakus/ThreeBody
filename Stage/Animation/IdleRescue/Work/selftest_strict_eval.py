#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline self-test of the strict stand evaluator in verify_idle_rescue_full.py.

Feeds real LocomotionQA pose_samples.csv idle_front rows (baseline MM_Idle vs current
GaitStudio half-squat runs) through Verifier.evaluate_stand; asserts baseline passes
and the known-bad current runs fail. No UE/MCP calls.
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys
import types

REPO = pathlib.Path(r"E:/Projects/ThreeBody")
WORK = REPO / "Stage" / "Animation" / "IdleRescue" / "Work"
sys.path.insert(0, str(WORK))
sys.path.insert(0, str(REPO / "Stage" / "Animation" / "IdleRescue" / "Tools"))
sys.path.insert(0, str(REPO / "Tools" / "ResidentReview"))
import verify_idle_rescue_full as vf  # noqa: E402


def load_rows(run_name: str):
    p = REPO / "Saved" / "LocomotionQA" / run_name / "pose_samples.csv"
    rows = list(csv.DictReader(p.open(encoding="utf-8-sig", newline="")))
    sel = [r for r in rows if r.get("seq") == "idle_front" and r.get("pass") == "metrics"]
    if not sel:
        sel = [r for r in rows if r.get("seq") == "idle_front"]
    snaps = []
    missing = set()
    for r in sel:
        bones = {}
        for b in vf.BONES:
            try:
                bones[b] = [float(r[f"b_{b}_x"]), float(r[f"b_{b}_y"]), float(r[f"b_{b}_z"])]
            except Exception:
                bones[b] = None
                missing.add(b)
        z = float(r["z"]); caph = float(r.get("caph") or 88.0)
        snaps.append({
            "hero": True, "bones": bones, "ground_z": z - caph, "speed2d": float(r.get("speed2d") or 0.0),
            "crouched": str(r.get("crouch", "")).strip().lower() == "true",
            "source": {"anim_instance_class": "ABP_GuardGaitSource_C"},
            "loc": [float(r["x"]), float(r["y"]), z], "host_wall": 0.0,
        })
    return snaps, sorted(missing)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(WORK / "reports" / "strict_eval_selftest.json"))
    args = ap.parse_args()
    tmp = WORK / "reports" / "_selftest_tmp"
    v = vf.Verifier(types.SimpleNamespace(out_dir=str(tmp), tag="selftest"))
    results = {}
    for run_name, expect_pass in (
        ("baseline_20261222_135410", True),
        ("gaitstudio_v2_20261222_181615", False),
        ("gaitstudio_final2_20261222_183900", False),
    ):
        snaps, missing = load_rows(run_name)
        ev = v.evaluate_stand(snaps, run_name)
        results[run_name] = {
            "expect_pass": expect_pass,
            "pass": ev.get("pass"),
            "matches_expectation": bool(ev.get("pass") == expect_pass),
            "sample_count": ev.get("sample_count"),
            "missing_bones": missing,
            "failed": ev.get("failed"),
            "values": ev.get("values"),
        }
    out = {
        "schema": 1,
        "tool": "Stage/Animation/IdleRescue/Work/selftest_strict_eval.py",
        "offline_only": True,
        "ok": all(r["matches_expectation"] for r in results.values()),
        "results": results,
    }
    p = pathlib.Path(args.out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: {kk: r[kk] for kk in ("expect_pass", "pass", "matches_expectation", "failed")}
                      for k, r in results.items()}, ensure_ascii=False, indent=1))
    print("ok=", out["ok"], "report=", p)
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
