#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline dry-run test of ue_rebuild_retarget.py against an in-memory mock
unreal module.  This verifies Python syntax, API call order, path guarding,
ledger/cleanup/promote control flow and payload dimensions against the REAL
bundle JSON data.  It does NOT validate real Unreal Editor execution, asset
serialization, compression, IK retarget quality or PIE behavior.

Writes: Stage/Animation/MotionSourceReview/Reports/tools_offline_verification.json
"""
from __future__ import annotations

import ast
import contextlib
import datetime as _dt
import importlib
import io
import json
import os
import pathlib
import sys
import traceback
from typing import Any, Dict, List

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = HERE.parents[3]
sys.path.insert(0, str(HERE))
import offline_mock_unreal as mock  # noqa: E402


def _syntax_check() -> Dict[str, Any]:
    res = {}
    for p in sorted(HERE.glob("*.py")):
        if p.name.startswith("_"):
            continue
        try:
            ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
            res[p.name] = {"ok": True, "lines": len(p.read_text(encoding="utf-8").splitlines())}
        except Exception as e:  # noqa: BLE001
            res[p.name] = {"ok": False, "error": repr(e)}
    return res


def _fresh_module(u: Any, env: Dict[str, str]) -> Any:
    sys.modules["unreal"] = u
    for k in list(os.environ.keys()):
        if k.startswith("MSR_"):
            del os.environ[k]
    os.environ.update(env)
    if "ue_rebuild_retarget" in sys.modules:
        del sys.modules["ue_rebuild_retarget"]
    mod = importlib.import_module("ue_rebuild_retarget")
    # Keep mock-generated reports/ledgers separate from real UE-run reports/ledgers.
    mock_base = STAGE / "Reports" / "_mock_resident"
    mod.REPORT_DIR = mock_base
    mod.RUNS_DIR = mock_base / "_runs"
    return mod


def _quiet(fn: Any) -> Any:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        out = fn()
    return out, buf.getvalue()


def main() -> int:
    manifest = json.loads((STAGE / "Selection" / "selection_manifest.json").read_text(encoding="utf-8"))
    index = json.loads((STAGE / "Data" / "bundle_index.json").read_text(encoding="utf-8"))
    syntax = _syntax_check()
    u = mock.make_mock(manifest, index, REPO)
    scenarios: List[Dict[str, Any]] = []
    errors: List[str] = []

    def rec(name: str, ok: bool, extra: Dict[str, Any]) -> None:
        scenarios.append({"scenario": name, **extra, "ok": bool(ok)})
        if not ok:
            errors.append(name)

    # 1) preflight full
    mod = _fresh_module(u, {"MSR_MODE": "preflight", "MSR_RUN_TAG": "mock_preflight"})
    pre, out = _quiet(lambda: mod.run("preflight"))
    rec("preflight_full", bool(pre.get("ok")) and len(pre.get("plan", [])) == 16, {
        "ok": pre.get("ok"), "errors": pre.get("errors"), "plan_count": len(pre.get("plan", [])),
        "report": pre.get("report_path"), "stdout": out.strip()[:400],
        "api_checks_all_true": all(bool(v) for v in pre.get("api_checks", {}).values()),
    })
    rec("preflight_no_assets_created", len(mock._Registry.assets) == 5, {"registry_count": len(mock._Registry.assets),
        "baseline_note": "baseline 5 = mock skeleton/source_mesh/target_mesh/target_skeleton/retargeter read-only inputs"})

    # 2) apply all 16 (default policies)
    mod = _fresh_module(u, {"MSR_MODE": "apply", "MSR_RUN_TAG": "mock_full"})
    full, out = _quiet(lambda: mod.run("apply"))
    reg_after_full = sorted(k for k in mock._Registry.assets.keys() if k.startswith("/Game/Guard/MotionSourceReview/"))
    outs_after_full = sorted(k for k in reg_after_full if "/Anims/" in k)
    srcs_after_full = sorted(k for k in reg_after_full if "/_Src/" in k)
    rec("apply_full_16", bool(full.get("ok")) and full.get("counts", {}).get("verified_outputs") == 16, {
        "ok": full.get("ok"), "counts": full.get("counts"), "failed": full.get("failed"),
        "remaining_output_assets": len(outs_after_full), "remaining_temp_sources": len(srcs_after_full),
        "batch_calls_sizes": [len(c.assets_to_retarget) for c in mock.IKRetargetBatchOperation.batch_calls],
        "stdout_tail": out.strip().splitlines()[-1] if out.strip() else "",
        "report_dir": full.get("report_dir"), "ledger": full.get("ledger"),
    })
    full_ledger = json.loads(pathlib.Path(full["ledger"]).read_text(encoding="utf-8"))
    rec_full_out_ok = sum(1 for v in full.get("outputs", {}).values() if v.get("status") == "verified")
    rec("apply_full_policies", rec_full_out_ok == 16 and len(outs_after_full) == 16 and len(srcs_after_full) == 0, {
        "verified": rec_full_out_ok, "remaining_output_assets": len(outs_after_full), "remaining_temp_sources": len(srcs_after_full),
        "ledger_entries": {k: sum(1 for x in full_ledger["created_assets"] if x.get("kind") == k) for k in ("clean_source", "output")},
    })

    # 3) promote two jump/land outputs
    mod = _fresh_module(u, {"MSR_MODE": "promote", "MSR_RUN_TAG": "mock_promote"})
    promo, out = _quiet(lambda: mod.run("promote"))
    promoted = [p for p in manifest["promotion_map"].values() if mock.EditorAssetLibrary.does_asset_exist(p)]
    rec("promote", bool(promo.get("ok")) and len(promoted) == 2, {
        "ok": promo.get("ok"), "errors": promo.get("errors"), "promoted": len(promo.get("promoted", {})),
        "promoted_paths": sorted(promo.get("promoted", {}).keys()),
    })
    promote_ledger = full_ledger.get("_promote_ledger_guess")
    # locate promote ledger from runs dir by tag
    plt = sorted((STAGE / "Reports" / "_mock_resident" / "_runs").glob("resident_promote_*mock_promote_ledger.json"))
    promote_ledger_path = str(plt[-1]) if plt else ""

    # 4) cleanup promoted assets via explicit ledger
    mod = _fresh_module(u, {"MSR_MODE": "cleanup", "MSR_RUN_TAG": "mock_cleanup_promote", "MSR_LEDGER": promote_ledger_path})
    cl1, out = _quiet(lambda: mod.run("cleanup"))
    rec("cleanup_promote", bool(cl1.get("ok")) and all(not mock.EditorAssetLibrary.does_asset_exist(p) for p in manifest["promotion_map"].values()), {
        "ok": cl1.get("ok"), "errors": cl1.get("errors"), "results": len(cl1.get("results", {})),
        "remaining_stage_assets": sum(1 for k in mock._Registry.assets if k.startswith("/Game/Guard/MotionSourceReview/")),
    })

    # 5) collision refusal (Run_Loop_F already exists from full apply)
    mod = _fresh_module(u, {"MSR_MODE": "apply", "MSR_ONLY": "Run_Loop_F", "MSR_RUN_TAG": "mock_collision"})
    before_n = len(mock._Registry.assets)
    coll, out = _quiet(lambda: mod.run("apply"))
    rec("collision_refusal", (not coll.get("ok")) and len(mock._Registry.assets) == before_n and not any(
        k.endswith("/_Src/" + "M_Relaxed_Run_Loop_F") for k in mock._Registry.assets), {
        "ok": coll.get("ok"), "errors": coll.get("errors"), "registry_unchanged": len(mock._Registry.assets) == before_n,
        "stdout": out.strip()[:300],
    })

    # 6) cleanup full apply outputs (temp sources already cleaned)
    mod = _fresh_module(u, {"MSR_MODE": "cleanup", "MSR_RUN_TAG": "mock_cleanup_full", "MSR_LEDGER": full["ledger"]})
    cl2, out = _quiet(lambda: mod.run("cleanup"))
    rec("cleanup_full", bool(cl2.get("ok")) and not any(k.startswith("/Game/Guard/MotionSourceReview/") for k in mock._Registry.assets), {
        "ok": cl2.get("ok"), "errors": cl2.get("errors"), "results": len(cl2.get("results", {})),
        "remaining_stage_assets": sum(1 for k in mock._Registry.assets if k.startswith("/Game/Guard/MotionSourceReview/")),
    })

    # 7) full JumpLand override + keep temp sources then cleanup
    mod = _fresh_module(u, {"MSR_MODE": "apply", "MSR_ONLY": "Jump_Land_Core", "MSR_FULL_JUMPLAND": "1", "MSR_KEEP_SOURCES": "1", "MSR_RUN_TAG": "mock_fullland"})
    fl, out = _quiet(lambda: mod.run("apply"))
    fl_out = fl.get("outputs", {}).get("Jump_Land_Core", {})
    fl_verify = fl_out.get("verify", {})
    rec("apply_full_jumpland_override_keep_sources", bool(fl.get("ok")) and fl_verify.get("frames") == 115 and abs(float(fl_verify.get("length_sec", 0)) - 3.833333) < 0.01, {
        "ok": fl.get("ok"), "counts": fl.get("counts"), "frames": fl_verify.get("frames"), "length": fl_verify.get("length_sec"),
        "policy": fl_out.get("policy"), "remaining_stage_assets": sum(1 for k in mock._Registry.assets if k.startswith("/Game/Guard/MotionSourceReview/")),
    })
    fl_lt = sorted((STAGE / "Reports" / "_mock_resident" / "_runs").glob("resident_*mock_fullland_ledger.json"))
    fl_ledger_path = str(fl_lt[-1])
    mod = _fresh_module(u, {"MSR_MODE": "cleanup", "MSR_RUN_TAG": "mock_cleanup_fullland", "MSR_LEDGER": fl_ledger_path})
    cl3, out = _quiet(lambda: mod.run("cleanup"))
    rec("cleanup_full_jumpland_keeps_removed", bool(cl3.get("ok")) and not any(k.startswith("/Game/Guard/MotionSourceReview/") for k in mock._Registry.assets), {
        "ok": cl3.get("ok"), "errors": cl3.get("errors"), "results": len(cl3.get("results", {})),
    })

    # 8) policy override preserve_root on rootless-default clips
    mock.IKRetargetBatchOperation.batch_calls = []
    mod = _fresh_module(u, {"MSR_MODE": "apply", "MSR_ONLY": "Jump_Start,Run_Loop_F", "MSR_POLICY_OVERRIDE": "preserve_root", "MSR_RUN_TAG": "mock_override"})
    ov, out = _quiet(lambda: mod.run("apply"))
    ov_pols = {k: v.get("policy") for k, v in ov.get("outputs", {}).items()}
    rec("apply_policy_override_preserve_root", bool(ov.get("ok")) and all(p == "preserve_root" for p in ov_pols.values()) and len(ov_pols) == 2, {
        "ok": ov.get("ok"), "policies": ov_pols, "counts": ov.get("counts"), "failed": ov.get("failed"),
    })
    ov_lt = sorted((STAGE / "Reports" / "_mock_resident" / "_runs").glob("resident_*mock_override_ledger.json"))
    mod = _fresh_module(u, {"MSR_MODE": "cleanup", "MSR_RUN_TAG": "mock_cleanup_override", "MSR_LEDGER": str(ov_lt[-1])})
    cl4, out = _quiet(lambda: mod.run("cleanup"))
    rec("cleanup_override", bool(cl4.get("ok")) and not any(k.startswith("/Game/Guard/MotionSourceReview/") for k in mock._Registry.assets), {
        "ok": cl4.get("ok"), "results": len(cl4.get("results", {})),
    })

    # safety: no load of original dirty source animations, no writes outside guarded stage paths by mock
    forbidden_loads = [p for p in mock._Registry.load_log if p.startswith("/Game/Characters/UEFN_Mannequin/Animations")]
    stage_assets = [k for k in mock._Registry.assets if not (k.startswith("/Game/Guard/MotionSourceReview/") or k.startswith("/Game/Guard/Demo/") or k.startswith("/Game/Guard/MotionTransfer/") or k.startswith("/Game/Characters/"))]
    rec("no_original_dirty_source_loaded", not forbidden_loads, {"forbidden_loads": forbidden_loads[:5], "total_loads_recorded": len(mock._Registry.load_log)})
    rec("no_unexpected_mock_asset_paths", not stage_assets, {"unexpected": stage_assets[:5]})

    all_ok = all(s["ok"] for s in scenarios) and all(v.get("ok") for v in syntax.values())
    report = {
        "schema": 1, "kind": "msr_tools_offline_verification", "generated_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "note": "Offline dry-run against in-memory mock unreal module using real bundle JSON. NOT real Unreal Editor execution; real UE validation remains pending in the resident editor.",
        "syntax_check": syntax, "scenarios": scenarios, "errors": errors, "ok": bool(all_ok),
        "mock_limitations": [
            "Mock does not prove AnimSequenceFactory / AssetTools.create_asset behavior in resident UE.",
            "Mock does not prove AnimationDataController key encoding, curve compression, saving or DDC.",
            "Mock does not prove IKRetargetBatchOperation results, retarget quality, root-motion transfer or curve remap.",
            "Mock does not prove AnimPoseExtensions compressed pose values; it returns bundle-derived pose-check positions.",
            "Mock never writes Content files; real apply writes new .uasset files under Content/Guard/MotionSourceReview and reports under Stage/Animation/MotionSourceReview."
        ],
    }
    out = STAGE / "Reports" / "tools_offline_verification.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "scenarios": {s["scenario"]: s["ok"] for s in scenarios},
                      "syntax_ok": all(v.get("ok") for v in syntax.values())}, ensure_ascii=False, indent=1))
    if errors:
        print("FAILED:", errors)
        for s in scenarios:
            if not s["ok"]:
                print(json.dumps(s, ensure_ascii=False)[:1500])
    print("wrote", out)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
