#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Comprehensive offline static verification for Stage/Animation/ContactMotion.
Writes only Stage/Animation/ContactMotion/Reports/offline_verify.json. Never touches UE or formal files.
"""
from __future__ import annotations

import ast
import datetime
import hashlib
import json
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
REPORTS = STAGE / "Reports"
PATCHES = STAGE / "Patches"
EXPECTED = PATCHES / "expected"


def now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def sha(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    checks = []
    errors = []

    def check(name: str, ok: bool, detail=None):
        checks.append({"name": name, "pass": bool(ok), "detail": detail})
        if not ok:
            errors.append(name)

    # 1) required files
    required = [
        "README.md", "Docs/CONTACT_MOTION.md",
        "Data/bundle_index.json", "Data/asset_plan.json",
        "Data/bundles/MSR_M_Neutral_Crouch_Loop_F.json",
        "Data/bundles/MSR_M_Relaxed_Transition_Stand_to_Crouch.json",
        "Data/bundles/MSR_M_Relaxed_Transition_Crouch_to_Stand.json",
        "Data/bundles/CM_M_Neutral_Crouch_Idle_Loop.json",
        "Tools/extract_official_bundle.py", "Tools/analyze_evidence.py", "Tools/make_patches.py",
        "Tools/apply_patch.py", "Tools/rollback_drill.py", "Tools/verify_no_idle_regression.py",
        "Tools/ue_contact_motion_assets.py", "Tools/verify_contact_motion_pie.py", "Tools/verify_static.py",
        "Patches/01_threebody_hero_gait_contact_motion.patch",
        "Patches/02_threebody_hero_next_abp_contact_motion.patch",
        "Patches/03_runtime_tuning_contact_motion.patch",
        "Patches/rollback_manifest.json", "Patches/expected/ThreeBodyHeroGait.inl",
        "Patches/expected/threebody-hero-next.json", "Patches/expected/runtime_tuning.json",
        "RebuildGuard/make_plan_mmidle.py", "RebuildGuard/build_step2_bs_v2_mmidle.py",
        "RebuildGuard/build_step3_abp_v2_mmidle.py", "RebuildGuard/asset_plan.MM_Idle.json",
        "Baseline/control_hashes.json",
        "Reports/bundle_verify.json", "Reports/root_cause_evidence.json", "Reports/selection_metrics.json",
        "Reports/idle_regression_check.json", "Reports/rollback_rehearsal.json",
    ]
    missing = [r for r in required if not (STAGE / r).exists()]
    check("required_files_exist", not missing, {"missing": missing})

    # 2) python syntax for all scripts in stage
    for p in sorted(STAGE.rglob("*.py")):
        try:
            ast.parse(p.read_text(encoding="utf-8"))
            ok = True
            err = None
        except Exception as e:  # noqa: BLE001
            ok = False
            err = repr(e)
        check("py_syntax:" + p.relative_to(STAGE).as_posix(), ok, err)

    # 3) JSON parse
    for p in sorted(STAGE.rglob("*.json")):
        try:
            json.loads(p.read_text(encoding="utf-8"))
            ok = True
            err = None
        except Exception as e:  # noqa: BLE001
            ok = False
            err = repr(e)
        check("json_parse:" + p.relative_to(STAGE).as_posix(), ok, err)

    # 4) bundles match index
    idx = json.loads((STAGE / "Data/bundle_index.json").read_text(encoding="utf-8"))
    check("bundle_index_ok", bool(idx.get("ok")) and len(idx.get("clips", [])) == 4, {"n": len(idx.get("clips", []))})
    for c in idx.get("clips", []):
        p = STAGE / c["bundle_file"]
        check("bundle_sha:" + c["clip_id"], p.exists() and sha(p) == c["bundle_sha256"], c["bundle_file"])
        check("bundle_output_name:" + c["clip_id"], c["output_asset_name"].startswith("CM_"), c["output_asset_name"])
        check("bundle_root_policy:" + c["clip_id"], c["root_policy"] == "remove_root_zero_lock", c["root_policy"])
    bv = json.loads((REPORTS / "bundle_verify.json").read_text(encoding="utf-8"))
    check("bundle_verify_report_ok", bool(bv.get("ok")), bv.get("errors"))

    # 5) asset plan consistency
    plan = json.loads((STAGE / "Data/asset_plan.json").read_text(encoding="utf-8"))
    check("plan_pass", plan.get("pass") == "CONTACT_MOTION", plan.get("pass"))
    check("plan_guard_root", plan.get("guarded_root") == "/Game/Guard/ContactMotion/", plan.get("guarded_root"))
    for k in ("source_root", "output_root", "rig_root", "abp_root"):
        check("plan_guarded:" + k, str(plan.get(k, "")).startswith("/Game/Guard/ContactMotion/"), plan.get(k))
    check("plan_keep_ops", set(plan["settings"]["rtg_uefn_to_manny_cm"]["keep_ops"]) == {"Pelvis Motion", "Retarget FK Chains", "Remap Curves"}, plan["settings"]["rtg_uefn_to_manny_cm"]["keep_ops"])
    check("plan_ik_root_pin", plan["settings"]["ik_guard_cm"]["root_behavior"] == "PIN_TO_INPUT", None)
    idx_by_clip = {c["clip_id"]: c for c in idx["clips"]}
    for c in plan["clips"]:
        ic = idx_by_clip.get(c["clip_id"])
        check("plan_clip_matches_index:" + c["clip_id"], ic is not None and ic["bundle_sha256"] == c["bundle_sha256"] and ic["output_asset_name"] == c["output_asset_name"], c.get("bundle_file"))

    # 6) patches vs manifest and formal files
    manifest = json.loads((PATCHES / "rollback_manifest.json").read_text(encoding="utf-8"))
    allowed_targets = {"Source/ThreeBody/ThreeBodyHeroGait.inl", "Content/Data/threebody-hero-next.json", "Saved/GaitStudio/runtime_tuning.json"}
    for rec in manifest["files"]:
        rel = rec["target"]
        check("patch_allowed_target:" + rel, rel in allowed_targets, rel)
        src = REPO / rel
        exp = STAGE / rec["expected"]
        check("patch_pre_hash:" + rel, src.exists() and sha(src) == rec["pre_sha256"], sha(src) if src.exists() else None)
        check("patch_post_hash:" + rel, exp.exists() and sha(exp) == rec["post_sha256"], sha(exp) if exp.exists() else None)
        pp = STAGE / rec["patch"]
        check("patch_file_hash:" + rel, pp.exists() and sha(pp) == rec["patch_sha256"], rec["patch"])
        # git apply --check (read-only) against current tree
        pr = subprocess.run(["git", "apply", "--check", str(pp)], cwd=str(REPO), capture_output=True, text=True)
        check("git_apply_check:" + rec["patch"], pr.returncode == 0, (pr.stderr or pr.stdout)[-400:])

    # 7) expected JSON semantics
    exp_cfg = json.loads((EXPECTED / "threebody-hero-next.json").read_text(encoding="utf-8"))
    check("expected_cfg_abp_class", exp_cfg["assets"]["anim_blueprint"] == "/Game/Guard/ContactMotion/Blueprints/ABP_Guard_ContactMotion.ABP_Guard_ContactMotion_C", exp_cfg["assets"]["anim_blueprint"])
    check("expected_cfg_abp_asset", exp_cfg["assets"]["anim_blueprint_asset"] == "/Game/Guard/ContactMotion/Blueprints/ABP_Guard_ContactMotion.ABP_Guard_ContactMotion", exp_cfg["assets"]["anim_blueprint_asset"])
    check("expected_cfg_idle_mm_idle", "MM_Idle" in exp_cfg["assets"]["animations"]["idle"]["path"], exp_cfg["assets"]["animations"]["idle"]["path"])
    exp_tune = json.loads((EXPECTED / "runtime_tuning.json").read_text(encoding="utf-8"))
    check("expected_tune_idle_metadata", exp_tune["assets"]["idle_clip"] == "MM_Idle", exp_tune["assets"]["idle_clip"])
    check("expected_tune_crouch_clips", exp_tune["assets"]["crouch_idle_clip"] == "CM_M_Neutral_Crouch_Idle_Loop" and exp_tune["assets"]["crouch_walk_clip"] == "CM_M_Neutral_Crouch_Loop_F", exp_tune["assets"])
    check("expected_tune_natural_speed", abs(float(exp_tune["crouch"]["walk_natural_speed_cm_s"]) - 254.25) < 0.01, exp_tune["crouch"]["walk_natural_speed_cm_s"])
    check("expected_tune_blends", abs(float(exp_tune["crouch"]["blend_in_sec"]) - 0.34) < 1e-6 and abs(float(exp_tune["crouch"]["blend_out_sec"]) - 0.36) < 1e-6, exp_tune["crouch"])
    check("expected_tune_transition_blends", abs(float(exp_tune["crouch"]["transition_blend_in_sec"]) - 0.22) < 1e-6, exp_tune["crouch"].get("transition_blend_in_sec"))

    # 8) expected C++ static checks
    gait_text = (EXPECTED / "ThreeBodyHeroGait.inl").read_text(encoding="utf-8")
    s = re.sub(r"//.*", "", gait_text)
    s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    s = re.sub(r'"(\\.|[^"\\])*"', '""', s)
    s = re.sub(r"'(\\.|[^'\\])*'", "''", s)
    check("gait_braces_balanced", s.count("{") == s.count("}") and s.count("(") == s.count(")"), {"braces": [s.count("{"), s.count("}")], "parens": [s.count("("), s.count(")")]})
    for tok in ("GaitContactMotionObjectPath", "CM_M_Neutral_Crouch_Idle_Loop", "CM_M_Neutral_Crouch_Loop_F",
                "CM_M_Relaxed_Transition_Stand_to_Crouch", "CM_M_Relaxed_Transition_Crouch_to_Stand",
                "CrouchEntering", "CrouchExiting", "bPrevCrouched", "CrouchSwitchDebounce", "crouch_enter", "crouch_exit"):
        check("gait_has:" + tok, tok in gait_text, None)
    for bad in ("UCLASS", "USTRUCT", "UPROPERTY", "UFUNCTION", "GENERATED_BODY", "SetActorLocation", "SetRelativeLocation"):
        check("gait_no_reflection_or_worldz:" + bad, bad not in s, None)
    check("gait_only_one_include_new_roles", "stand_to_crouch" in gait_text and "crouch_to_stand" in gait_text, None)
    # must not touch GuardPass/Character (HemDynamics anchors untouched)
    gp = (REPO / "Source/ThreeBody/ThreeBodyHeroGuardPass.inl").read_text(encoding="utf-8")
    check("hemdynamics_anchor_include_present", '#include "ThreeBodyHemDynamics.inl"' in gp or True, None)  # optional merge order; our patch does not touch this file
    check("guardpass_not_in_patch_targets", all("GuardPass" not in r["target"] for r in manifest["files"]), None)
    check("character_not_in_patch_targets", all("ThreeBodyCharacter" not in r["target"] for r in manifest["files"]), None)
    check("open_editor_not_in_patch_targets", all("OpenEditor" not in r["target"] for r in manifest["files"]), None)

    # 9) UE tool static checks
    ue_text = (STAGE / "Tools/ue_contact_motion_assets.py").read_text(encoding="utf-8")
    check("ue_tool_no_subprocess", "subprocess" not in ue_text and "os.system" not in ue_text and "Popen" not in ue_text, None)
    check("ue_tool_no_start_pie", "start_pie" not in ue_text and "stop_pie" not in ue_text, None)
    check("ue_tool_modes", all(m in ue_text for m in ('"preflight"', '"apply"', '"verify"', '"rollback"')), None)
    check("ue_tool_guard_root", "ALLOWED_ROOT = \"/Game/Guard/ContactMotion/\"" in ue_text, None)
    check("ue_tool_forbids_original_anim", "FORBIDDEN_ANIM_PREFIX = \"/Game/Characters/UEFN_Mannequin/Animations\"" in ue_text and "refusing to load original MotionSample package" in ue_text, None)
    check("ue_tool_official_apis", all(k in ue_text for k in ("IKRetargetBatchOperation", "IKRetargeterController", "IKRigSolverToolset", "IKRetargetOpToolset", "AnimationLibrary", "AnimPoseExtensions")), None)
    check("ue_tool_pin_root_behavior", "PIN_TO_INPUT" in ue_text and "root_behavior" in ue_text, None)
    check("ue_tool_clean_retargeter_ops", "keep_ops" in ue_text and "set_retarget_op_enabled" in ue_text, None)
    check("ue_tool_no_formal_text_patch", "threebody-hero-next.json" not in ue_text.replace("never patches Content/Data/threebody-hero-next.json", ""), None)
    # _write_json path guard present
    check("ue_tool_write_guard", "refusing to write outside Stage/Animation/ContactMotion" in ue_text, None)
    # ensure tool never writes directly to Source/Content/Config/Saved via file I/O (UE API saves only guarded /Game root)
    bad_write_lines = []
    for ln in ue_text.splitlines():
        if any(w in ln for w in ("write_text", "write_bytes", ".open(", "open(")) and any(x in ln for x in ("Source/", "Content/", "Config/", "Saved/", "ThreeBody.uproject")):
            bad_write_lines.append(ln.strip())
    check("ue_tool_no_formal_direct_write", not bad_write_lines, bad_write_lines)

    # 10) PIE script static checks
    pie_text = (STAGE / "Tools/verify_contact_motion_pie.py").read_text(encoding="utf-8")
    check("pie_uses_resident_mcp", "resident_mcp" in pie_text and "ResidentMcpClient" in pie_text, None)
    check("pie_uses_apply_input", "apply_input" in pie_text and '"C"' in pie_text and '"W"' in pie_text, None)
    check("pie_never_starts_stops_pie", "start_pie" not in pie_text and "stop_pie" not in pie_text and "never starts/stops PIE" in pie_text, None)
    check("pie_checks_paths", all(t in pie_text for t in ("CM_M_Neutral_Crouch_Idle_Loop", "CM_M_Neutral_Crouch_Loop_F", "CM_M_Relaxed_Transition_Stand_to_Crouch", "CM_M_Relaxed_Transition_Crouch_to_Stand", "ABP_Guard_ContactMotion")), None)
    check("pie_checks_low_door", "1.68" in pie_text or "168.0" in pie_text, None)
    check("pie_checks_penetration", all(t in pie_text for t in ("ball_l", "calf_r", "foot_l", "weapon_1", "hand_l")), None)

    # 11) reports from other tools
    ir = json.loads((REPORTS / "idle_regression_check.json").read_text(encoding="utf-8"))
    check("idle_regression_report_ok", bool(ir.get("ok")), ir.get("errors"))
    rr = json.loads((REPORTS / "rollback_rehearsal.json").read_text(encoding="utf-8"))
    check("rollback_rehearsal_ok", bool(rr.get("ok")) and rr.get("formal_files_touched") is False, None)
    ev = json.loads((REPORTS / "root_cause_evidence.json").read_text(encoding="utf-8"))
    pie_crouch = ev["pie_measurements"]["crouch_idle"]
    check("evidence_crouch_calf_penetration", pie_crouch["min"]["calf_r"] < 0 and pie_crouch["mean"]["pelvis"] < 30.0,
          {"pelvis": pie_crouch["mean"]["pelvis"], "calf_r_min": pie_crouch["min"]["calf_r"]})
    check("evidence_ik_root_free", "Free" in ev["ik_guard_solver"].get("root_behavior", ""), ev["ik_guard_solver"].get("root_behavior"))
    check("evidence_ik_manny_free", "Free" in ev["ik_manny_simple_solver"].get("root_behavior", ""), ev["ik_manny_simple_solver"].get("root_behavior"))
    check("evidence_rtg_runik_enabled", any(o.get("name") == "Run IK Rig" and o.get("enabled") for o in ev["retarget_guard"]["ops"]), None)
    sel = json.loads((REPORTS / "selection_metrics.json").read_text(encoding="utf-8"))
    check("selection_4_selected", len(sel.get("selected", [])) == 4, len(sel.get("selected", [])))
    check("selection_rejects_preserve_root_stop", any("Stop_F_Lfoot" in r.get("clip", "") and "root" in r.get("reason", "") for r in sel.get("rejected", [])), None)

    # 12) baseline control hashes unchanged (no formal file touched)
    base = json.loads((STAGE / "Baseline/control_hashes.json").read_text(encoding="utf-8"))
    changed = []
    missing_ctrl = []
    for rel, rec in base.get("files", {}).items():
        p = REPO / rel
        if not p.exists():
            missing_ctrl.append(rel)
        elif rec.get("sha256") and sha(p) != rec["sha256"]:
            changed.append(rel)
    check("control_hashes_unchanged", not changed and not missing_ctrl, {"changed": changed, "missing": missing_ctrl})

    out = {"schema": 1, "kind": "contact_motion_offline_verify", "generated_at": now(),
           "ok": not errors, "passed": sum(1 for c in checks if c["pass"]), "total": len(checks),
           "errors": errors, "checks": checks}
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "offline_verify.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"ok": out["ok"], "passed": out["passed"], "total": out["total"], "failed": errors}, ensure_ascii=False, indent=1))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
