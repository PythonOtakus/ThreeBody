#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate a minimal data-only config patch for threebody-hero-next.json.

Maps the six existing mainline animation slots (idle/walk/jog/jump/fall/land)
to retargeted assets under /Game/Guard/MotionTransfer/Anims. It never edits the
live project config: it writes a candidate JSON + unified diff under
Stage/Animation/MotionTransfer/ only, for the scheduler to review and `git apply` later.

Inputs:
  * Selection/manifest.json
  * Selection/selection_plan.json (config_mapping preference lists)
  * optional --motion-report Saved/MotionTransfer/Reports/<run>/motion_summary.json
    (when given, chooses the first preference whose status == retargeted and
    uses measured movedata_speed / pre-root speed for walk/jog if available)
"""
from __future__ import annotations

import argparse
import difflib
import json
import pathlib
from typing import Any, Dict, List, Optional

STAGE = pathlib.Path(__file__).resolve().parent.parent
REPO = STAGE.parents[2]
SELECTION = STAGE / "Selection"
PATCHES = STAGE / "Patches"
REPORTS = STAGE / "Reports"
CONFIG_REL = "Content/Data/threebody-hero-next.json"


def load_json(p: pathlib.Path) -> Dict[str, Any]:
    return json.loads(p.read_text(encoding="utf-8"))


def obj_path(pkg: str) -> str:
    return pkg + "." + pkg.rsplit("/", 1)[-1]


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate threebody-hero-next.json data patch (Stage only).")
    ap.add_argument("--motion-report", help="Path to motion_summary.json produced by ue_ik_retarget.py apply")
    ap.add_argument("--out-json", default=str(SELECTION / "threebody-hero-next.motiontransfer.json"))
    ap.add_argument("--out-patch", default=str(PATCHES / "01_threebody-hero-next.motiontransfer.patch"))
    args = ap.parse_args()

    manifest = load_json(SELECTION / "manifest.json")
    plan = load_json(SELECTION / "selection_plan.json")
    cfg_path = REPO / CONFIG_REL
    original_bytes = cfg_path.read_bytes()
    original_text = original_bytes.decode("utf-8")
    cfg = json.loads(original_text)

    outputs: Dict[str, Dict[str, Any]] = {}
    motion_status: Dict[str, str] = {}
    speed_hints: Dict[str, Dict[str, Any]] = {}
    motion_source = "none"
    if args.motion_report:
        mr = load_json(pathlib.Path(args.motion_report))
        motion_source = str(pathlib.Path(args.motion_report))
        for o in mr.get("outputs", []):
            outputs[o["id"]] = o
            motion_status[o["id"]] = "retargeted"
        for s in mr.get("skipped", []):
            motion_status[s.get("id", "")] = s.get("status", "skipped")
        for f in mr.get("failed", []):
            motion_status[f.get("id", "")] = f.get("status", "failed")
        speed_hints = mr.get("speed_hints", {}) or {}
        for oid, hint in speed_hints.items():
            outputs.setdefault(oid, {})["_hint"] = hint

    by_id = {c["id"]: c for c in manifest["clips"]}
    mapping = plan["config_mapping"]
    new_cfg = json.loads(json.dumps(cfg))
    anims = new_cfg.setdefault("assets", {}).setdefault("animations", {})
    chosen: Dict[str, Any] = {}
    problems: List[str] = []
    for key in ("idle", "walk", "jog", "jump", "fall", "land"):
        prefs = mapping.get(key, [])
        if key not in anims:
            problems.append(f"config missing slot {key}")
            continue
        pick = None
        for cid in prefs:
            if cid not in by_id:
                problems.append(f"mapping for {key} names unknown clip {cid}")
                continue
            if args.motion_report:
                if motion_status.get(cid) in ("retargeted", "skipped_existing"):
                    pick = cid
                    break
            else:
                pick = cid
                break
        if pick is None:
            problems.append(f"no available retargeted clip for slot {key} (preferences {prefs})")
            continue
        c = by_id[pick]
        out_pkg = c["output_package"]
        anims[key]["path"] = obj_path(out_pkg)
        # Only update speed when we have a real measured hint; otherwise preserve current config value.
        speed = None
        if args.motion_report and pick in speed_hints:
            h = speed_hints[pick]
            for cand in (h.get("movedata_speed_avg"), h.get("pre_root_avg_speed_cm_s")):
                if isinstance(cand, (int, float)) and cand > 0:
                    speed = round(float(cand), 1)
                    break
        if key in ("walk", "jog") and speed is not None:
            anims[key]["natural_speed_cm_s"] = speed
        chosen[key] = {
            "clip_id": pick,
            "preferences": prefs,
            "path": anims[key]["path"],
            "loop": anims[key].get("loop"),
            "natural_speed_cm_s": anims[key].get("natural_speed_cm_s"),
            "speed_measured": speed,
        }

    new_text = json.dumps(new_cfg, ensure_ascii=False, indent=2) + ("\n" if original_text.endswith("\n") else "")
    # preserve original newline style
    if "\r\n" in original_text:
        new_text = new_text.replace("\n", "\r\n")
    out_json = pathlib.Path(args.out_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_bytes(new_text.encode("utf-8"))

    diff = list(difflib.unified_diff(
        original_text.splitlines(keepends=True),
        new_text.splitlines(keepends=True),
        fromfile="a/" + CONFIG_REL,
        tofile="b/" + CONFIG_REL,
        n=2,
    ))
    patch_path = pathlib.Path(args.out_patch)
    patch_path.parent.mkdir(parents=True, exist_ok=True)
    patch_path.write_text("".join(diff), encoding="utf-8", newline="")

    report = {
        "ok": not problems,
        "config": CONFIG_REL,
        "config_sha256_before": __import__("hashlib").sha256(original_bytes).hexdigest(),
        "candidate_json": str(out_json),
        "patch": str(patch_path),
        "motion_report": motion_source,
        "motion_report_used": bool(args.motion_report),
        "chosen": chosen,
        "problems": problems,
        "note": "Data-only patch. Apply later only after resident-editor retarget + PIE review; this tool does not modify the live config.",
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "config_patch_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not problems else 2


if __name__ == "__main__":
    raise SystemExit(main())
