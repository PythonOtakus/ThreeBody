#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline anti-regression verifier for the fixed standing idle (MM_Idle) and rebuild-script copies.

Read-only on existing Content/Saved; writes only Stage/Animation/ContactMotion/Reports/idle_regression_check.json.
Checks:
  * current ABP_GuardGaitSource / BS_GuardGaitStand bytes still match the fixed IdleRescue post-apply hashes;
  * readback_final.json shows ABP Idle SequencePlayer = MM_Idle, BS 9 zero-speed samples = MM_Idle, no MT idle;
  * current uasset imports show MM_Idle and no MT_LookAtPOI_test_relaxed_idle_loop in ABP/BS;
  * RebuildGuard copies and plan use MM_Idle for idle and include anti-regression checks;
  * original Saved/GaitStudio creation scripts and old asset_plan remain untouched.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import pathlib
import sys
from typing import Any, Dict, List

sys.dont_write_bytecode = True

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
sys.path.insert(0, str(REPO / "Stage/Animation/MotionTransfer/Tools"))
import mt_uasset as mt  # noqa: E402

REPORTS = STAGE / "Reports"
REBUILD = STAGE / "RebuildGuard"
FIXED_HASHES = {
    "Content/Guard/GaitStudio/ABP_GuardGaitSource.uasset": "4419dfef854f7fe16c76ac6ea23e73eb76ecb8fb93c8cc7a73091edbd8e0a646",
    "Content/Guard/GaitStudio/BS_GuardGaitStand.uasset": "adcc4bb5293a56b0f6479be369f0a7cc024d9e12cf6373091395b55ee71ad1ce",
    "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle.uasset": "f83cf07020ff17f22baa2b8f96a9360a5ddd85bc81f90b90e70787e87b84fba8",
    "Content/Guard/MotionTransfer/Anims/MT_LookAtPOI_test_relaxed_idle_loop.uasset": "029df1521bb78d5e0f68127eb7dea96d6bbef22a425ea52d60f0551fb809092e",
}
UNTOUCHED_SAVED = {
    "Saved/GaitStudio/Tools/make_plan.py": "4e0539cc4314690626ae3e50217bcb281ea445b5661ead0c238df82523d362ea",
    "Saved/GaitStudio/Tools/build_step2_bs_v2.py": "7529ebbc9c96abbc5c3008fd4f1d96b82e2c89a6422434cf0b8ed2ed0121e15a",
    "Saved/GaitStudio/Tools/build_step3_abp_v2.py": "ded25c1f0ad8615998777b1824463ba712dacc993f5d9fb9878c6d747cdd36c1",
    "Saved/GaitStudio/asset_plan.json": "63847669cee15c90d7a8f72b5ffd2e7e614b891b6f1567cb92abcd518226d700",
}


def now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def sha(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    checks: List[Dict[str, Any]] = []
    errors: List[str] = []

    def check(name: str, ok: bool, detail: Any = None) -> None:
        checks.append({"name": name, "pass": bool(ok), "detail": detail})
        if not ok:
            errors.append(name)

    # 1) current fixed files hashes
    for rel, exp in FIXED_HASHES.items():
        p = REPO / rel
        got = sha(p) if p.exists() else None
        check("fixed_hash:" + rel, got == exp, {"expected": exp, "got": got})

    # 2) untouched original creation scripts / old plan
    for rel, exp in UNTOUCHED_SAVED.items():
        p = REPO / rel
        got = sha(p) if p.exists() else None
        check("saved_untouched:" + rel, got == exp, {"expected": exp, "got": got})

    # 3) current uasset import names
    for rel in ["Content/Guard/GaitStudio/ABP_GuardGaitSource.uasset",
                "Content/Guard/GaitStudio/BS_GuardGaitStand.uasset"]:
        p = REPO / rel
        data = p.read_bytes()
        pkg = mt.parse_package(data)
        names = pkg["names"]
        imports = [im["name"] for im in pkg["imports"]]
        has_mm = any("MM_Idle" in n for n in names) or any("MM_Idle" in n for n in imports)
        has_old = any("LookAtPOI_test_relaxed_idle_loop" in n for n in names) or any("LookAtPOI_test_relaxed_idle_loop" in n for n in imports)
        check("uasset_imports:" + rel, has_mm and not has_old, {"has_MM_Idle": has_mm, "has_old_MT_idle": has_old})

    # 4) IdleRescue readback_final (real UE readback after fix)
    rb_path = REPO / "Stage/Animation/IdleRescue/Work/reports/readback_final.json"
    if rb_path.exists():
        rb = json.loads(rb_path.read_text(encoding="utf-8"))
        seqs = rb.get("abp", {}).get("sequence_players", [])
        idle_players = [s.get("sequence") for s in seqs if "MM_Idle" in (s.get("sequence") or "")]
        old_players = [s.get("sequence") for s in seqs if "LookAtPOI_test_relaxed_idle_loop" in (s.get("sequence") or "")]
        check("readback_abp_idle_mm_idle", bool(idle_players) and not old_players, {"idle_players": idle_players, "old_players": old_players})
        samples = rb.get("bs", {}).get("samples", [])
        zero = [s for s in samples if abs(float(s.get("speed") or 0.0)) <= 1e-3]
        zero_ok = len(zero) == 9 and all((s.get("animation") or "").endswith("/MM_Idle.MM_Idle") for s in zero)
        old_bs = [s for s in samples if "LookAtPOI_test_relaxed_idle_loop" in (s.get("animation") or "")]
        check("readback_bs_9_zero_mm_idle", zero_ok and not old_bs, {"zero_count": len(zero), "old": old_bs})
        non_idle = [s for s in samples if abs(float(s.get("speed") or 0.0)) > 1e-3]
        check("readback_bs_13_non_idle_preserved", len(non_idle) == 13, {"non_idle_count": len(non_idle)})
        check("readback_abp_controlrig_alpha_zero",
              str(rb.get("abp", {}).get("controlrig_nodes", [{}])[0].get("alpha", "")) in ("0.0", "0"), rb.get("abp", {}).get("controlrig_nodes"))
    else:
        check("readback_final_exists", False, str(rb_path))

    # 5) RebuildGuard plan
    plan_path = REBUILD / "asset_plan.MM_Idle.json"
    if plan_path.exists():
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        bs_samples = plan.get("blendspace", {}).get("samples", [])
        zero = [s for s in bs_samples if abs(float(s.get("speed") or 0.0)) <= 1e-3]
        check("plan_22_samples", len(bs_samples) == 22, {"count": len(bs_samples)})
        check("plan_9_idle_rows_mm_idle", len(zero) == 9 and all(s.get("clip_id") == "MM_Idle" and (s.get("package") or "").endswith("/MM_Idle.MM_Idle") for s in zero),
              {"zero_count": len(zero), "first": zero[0] if zero else None})
        check("plan_no_old_idle_clip", "LookAtPOI_test_relaxed_idle_loop" not in plan.get("clips", {}) and
              not any("LookAtPOI_test_relaxed_idle_loop" in (s.get("package") or "") for s in bs_samples), None)
        overrides = plan.get("abp_overrides", [])
        idle_ov = [o for o in overrides if o.get("target", "").endswith("/MM_Idle")]
        check("plan_idle_override_mm_idle", bool(idle_ov) and all(o.get("override", "").endswith("/MM_Idle.MM_Idle") for o in idle_ov), idle_ov)
        check("plan_marker_index_9", int(plan.get("blendspace", {}).get("expected_sample_index_with_markers", -1)) == 9,
              plan.get("blendspace", {}).get("expected_sample_index_with_markers"))
    else:
        check("plan_exists", False, str(plan_path))

    # 6) RebuildGuard copies contain MM_Idle and anti-regression gates, and no Saved write paths
    copy_tokens = {
        "make_plan_mmidle.py": ["MM_Idle", "idle_anti_regression"],
        "build_step2_bs_v2_mmidle.py": ["idle_mm_idle_ok", "MM_Idle", "Stage/Animation/ContactMotion/Runs/RebuildGuard"],
        "build_step3_abp_v2_mmidle.py": ["idle_mm_idle_ok", "MM_Idle", "Stage/Animation/ContactMotion/Runs/RebuildGuard"],
    }
    for fname, toks in copy_tokens.items():
        p = REBUILD / fname
        text = p.read_text(encoding="utf-8") if p.exists() else ""
        ok = p.exists() and all(tok in text for tok in toks)
        check("rebuild_copy:" + fname, ok, {"tokens": toks})
        # copies must not write Saved/GaitStudio ledger/report
        bad_write = "write_json(ledger_path" in text or "write_json(lib.REPORTS" in text
        check("rebuild_copy_no_saved_write:" + fname, not bad_write, None)
    # make_plan copy must not contain old idle row
    mp = (REBUILD / "make_plan_mmidle.py").read_text(encoding="utf-8")
    check("make_plan_copy_no_old_idle_row", '"clip_id": "LookAtPOI_test_relaxed_idle_loop"' not in mp, None)

    out = {"schema": 1, "kind": "contact_motion_idle_regression_check", "generated_at": now(),
           "ok": not errors, "errors": errors, "checks": checks}
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "idle_regression_check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n",
                                                        encoding="utf-8", newline="\n")
    print(json.dumps({"ok": out["ok"], "passed": sum(1 for c in checks if c["pass"]), "total": len(checks),
                      "failed": [c["name"] for c in checks if not c["pass"]]}, ensure_ascii=False, indent=1))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
