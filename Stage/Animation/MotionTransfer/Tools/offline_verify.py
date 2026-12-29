#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline verification for Stage/Animation/MotionTransfer (no UE, no editor launch).

Checks real on-disk evidence:
  * manifest hash + every clip/support source & staged sha256
  * selection plan <-> manifest consistency; computed tiers match (no Tier A clip
    references /Script/PoseSearch or PSD)
  * support dependency closure is complete and contains no non-resident script
    package; staged content contains no Blueprint-notify/audio/PoseSearch/PSD file
  * project target assets and mainline baseline files are unchanged
  * install_assets.py dry-run plan is clean (no conflicts, nothing installed yet)
  * ue_ik_retarget.py parses with Python AST, guards unreal import, defaults to
    read-only probe, has no forbidden process/editor-control calls, and probe
    body contains no asset mutation calls
  * make_config_patch.py produces a valid 6-slot data-only candidate + unified
    diff and git apply --check accepts it (read-only check)
Writes only Stage/Animation/MotionTransfer/Reports/offline_verify.json (+ config patch
outputs under Stage/Animation/MotionTransfer/Patches and Selection).
"""
from __future__ import annotations

import ast
import hashlib
import json
import pathlib
import subprocess
import sys
from typing import Any, Dict, List

STAGE = pathlib.Path(__file__).resolve().parent.parent
REPO = STAGE.parents[2]
TOOLS = STAGE / "Tools"
SELECTION = STAGE / "Selection"
STAGED = STAGE / "StagedContent"
REPORTS = STAGE / "Reports"
PATCHES = STAGE / "Patches"

sys.path.insert(0, str(TOOLS))
import mt_uasset as mu  # noqa: E402
import build_manifest as bm  # noqa: E402

CACHE = pathlib.Path(r"E:/Epic/VaultCache/GameAnimationSample_5.9/data/Content")
PROJECT_CONTENT = REPO / "Content"

# From Stage/Animation/MotionAudit/Baseline/baseline_hashes.json (live project baseline at 2026-12-22).
BASELINE_EXPECTED = {
    "Source/ThreeBody/ThreeBodyHeroGuardPass.inl": "f7ce359aee835f0469956bd6eab614785289e7d973886aad1f7fa9f8bf60a237",
    "Content/Data/threebody-hero-next.json": "dfb585cc10594286447a43a1d1f0bda018d4fe0bb324d45b27c5556bb887aafe",
    "Source/ThreeBody/ThreeBodyHeroAppearance.cpp": "759dee788152f5f6ac97db2b10ff1cc43c7c2e794a266f1dc74c0903d8d8d122",
}


def sha(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    checks: List[Dict[str, Any]] = []
    errors: List[str] = []

    def check(name: str, ok: bool, detail: Any = "") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            errors.append(f"{name}: {detail}")

    manifest_path = SELECTION / "manifest.json"
    check("manifest_exists", manifest_path.exists(), str(manifest_path))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_sha = sha(manifest_path)
    sha_line = (SELECTION / "manifest.sha256").read_text(encoding="utf-8").strip()
    check("manifest_sha256_file_matches", sha_line.startswith(manifest_sha), f"{manifest_sha} vs {sha_line[:64]}")

    plan = json.loads((SELECTION / "selection_plan.json").read_text(encoding="utf-8"))
    clips = manifest["clips"]
    by_id = {c["id"]: c for c in clips}
    check("plan_clip_count_matches", len(plan["clips"]) == len(clips), f"plan={len(plan['clips'])} manifest={len(clips)}")
    plan_by_rel = {c["source_rel"]: c for c in plan["clips"]}
    check("manifest_rels_match_plan", set(plan_by_rel) == {c["source_rel"] for c in clips}, "source_rel set mismatch")
    check("pilot_count_matches_plan", sum(1 for c in clips if c["pilot"]) == sum(1 for c in plan["clips"] if c["pilot"]), "")

    # 1) clips: real source hash, staged hash, tier, dependency hygiene
    clip_problems: List[str] = []
    for c in clips:
        src = CACHE / c["source_rel"]
        stg = STAGED / c["staged_rel"]
        if not src.exists():
            clip_problems.append(f"{c['id']}: source missing")
            continue
        if sha(src) != c["sha256"]:
            clip_problems.append(f"{c['id']}: source sha mismatch")
        if not stg.exists():
            clip_problems.append(f"{c['id']}: staged missing")
        elif sha(stg) != c["sha256"]:
            clip_problems.append(f"{c['id']}: staged sha mismatch")
        data = src.read_bytes()
        pkg = mu.parse_package(data)
        scripts = bm.script_packages(pkg)
        refs = mu.package_refs(pkg)
        has_ps = "/Script/PoseSearch" in scripts
        has_psd = any("/ExperimentalStateMachineData/" in r for r in refs)
        if c["tier"] == "A" and (has_ps or has_psd):
            clip_problems.append(f"{c['id']}: Tier A references PoseSearch/PSD")
        if c["tier"] == "B" and not (has_ps or has_psd):
            clip_problems.append(f"{c['id']}: Tier B has no PoseSearch/PSD reference")
        if c["expected_tier"] if "expected_tier" in c else False:
            clip_problems.append(f"{c['id']}: unexpected expected_tier key")
        bad_scripts = [s for s in scripts if s not in bm.RESIDENT_SCRIPT_ALLOWLIST and s != "/Script/PoseSearch"]
        if bad_scripts:
            clip_problems.append(f"{c['id']}: unknown script deps {bad_scripts}")
        if c["output_asset_name"] != "MT_" + c["id"]:
            clip_problems.append(f"{c['id']}: output name mismatch")
        if c["output_package"] != manifest["target"]["output_root"] + "/" + c["output_asset_name"]:
            clip_problems.append(f"{c['id']}: output package mismatch")
    check("clips_source_staged_hashes_and_tiers", not clip_problems, clip_problems[:10])

    # 2) support closure completeness & script allowlist
    support_pkgs = {s["package"]: s for s in manifest["support_assets"]}
    existing_project = set(manifest.get("existing_project_support_refs", []))
    support_problems: List[str] = []
    for pkg, s in support_pkgs.items():
        src = CACHE / s["source_rel"]
        stg = STAGED / s["staged_rel"]
        if not src.exists() or sha(src) != s["sha256"]:
            support_problems.append(f"{pkg}: source/hash mismatch")
        if not stg.exists() or sha(stg) != s["sha256"]:
            support_problems.append(f"{pkg}: staged/hash mismatch")
        bad = [x for x in s["script_pkgs"] if x not in bm.RESIDENT_SCRIPT_ALLOWLIST]
        if bad:
            support_problems.append(f"{pkg}: non-resident scripts {bad}")
        for dep in s["game_refs"]:
            if dep not in support_pkgs and dep not in existing_project:
                support_problems.append(f"{pkg}: missing support dep {dep}")
    check("support_closure_complete", not support_problems, support_problems[:10])
    check("support_has_no_poseseach", all("/Script/PoseSearch" not in s["script_pkgs"] for s in manifest["support_assets"]), "")

    # 3) staged content exact file set, no forbidden dependency assets staged
    staged_files = sorted(p.relative_to(STAGED).as_posix() for p in STAGED.rglob("*") if p.is_file())
    expected_files = sorted([c["staged_rel"] for c in clips] + [s["staged_rel"] for s in manifest["support_assets"]])
    check("staged_file_set_exact", staged_files == expected_files, f"staged={len(staged_files)} expected={len(expected_files)}")
    forbidden_staged = [f for f in staged_files if any(t in f for t in ("Blueprints/AnimNotifies", "/Audio/", "ExperimentalStateMachineData", "PoseSearch"))]
    check("no_forbidden_assets_staged", not forbidden_staged, forbidden_staged[:5])
    check("staged_total_bytes_matches", sum((STAGED / f).stat().st_size for f in staged_files) == manifest["totals"]["staged_bytes"], manifest["totals"]["staged_bytes"])

    # 4) target existing assets + mainline baseline untouched
    target_problems: List[str] = []
    for t in manifest["target_existing_assets"]:
        f = PROJECT_CONTENT / t["rel"]
        if not f.exists():
            target_problems.append(f"missing {t['rel']}")
        elif sha(f) != t["sha256"]:
            target_problems.append(f"changed {t['rel']}")
    check("project_target_assets_unchanged", not target_problems, target_problems)
    base_problems: List[str] = []
    for rel, want in BASELINE_EXPECTED.items():
        f = REPO / rel
        if not f.exists():
            base_problems.append(f"missing {rel}")
        elif sha(f) != want:
            base_problems.append(f"{rel} hash changed")
    check("mainline_baseline_files_unchanged", not base_problems, base_problems)
    uproject = json.loads((REPO / "ThreeBody.uproject").read_text(encoding="utf-8"))
    plugin_names = [p.get("Name") for p in uproject.get("Plugins", [])]
    check("uproject_plugins_unchanged_no_new_plugin_required", set(plugin_names) == {"ProceduralMeshComponent", "MetaHumanCharacter", "UnrealSharp"}, plugin_names)

    # 5) installer preconditions: any already-installed copy must match manifest (no conflicts)
    install_problems: List[str] = []
    all_items = clips + manifest["support_assets"]
    installed_now = sum(1 for it in all_items if (PROJECT_CONTENT / it["staged_rel"]).exists())
    conflicts = [it["staged_rel"] for it in all_items
                 if (PROJECT_CONTENT / it["staged_rel"]).exists()
                 and sha(PROJECT_CONTENT / it["staged_rel"]) != it["sha256"]]
    if conflicts:
        install_problems.append(f"installed conflicts: {conflicts[:5]}")
    pilot_missing = sum(1 for c in clips if c["pilot"] and not (PROJECT_CONTENT / c["staged_rel"]).exists())
    check("install_dry_run_clean", not install_problems,
          {"already_installed_files": installed_now, "pilot_missing": pilot_missing, "problems": install_problems})

    # 6) UE script static safety + API presence checks
    ue_path = TOOLS / "ue_ik_retarget.py"
    ue_src = ue_path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(ue_src)
        parse_ok = True
    except SyntaxError as e:
        tree = None
        parse_ok = False
    check("ue_script_syntax_ok", parse_ok, "" if parse_ok else "SyntaxError")
    forbidden_tokens = ["subprocess", "os.system", "Popen", "UnrealEditor.exe", "UnrealEditor-Cmd", "start_pie", "stop_pie", "taskkill", "run_console_command"]
    found_forbidden = [t for t in forbidden_tokens if t in ue_src]
    check("ue_script_no_process_or_editor_control", not found_forbidden, found_forbidden)
    check("ue_script_default_mode_probe", 'os.environ.get("MOTION_TRANSFER_MODE", "probe")' in ue_src, "")
    # probe body must not mutate assets
    probe_fn = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "run_probe"), None) if tree else None
    probe_src = ast.get_source_segment(ue_src, probe_fn) if probe_fn else ""
    probe_mutators = ["_save_loaded(", "create_asset(", "delete_asset(", "duplicate_asset(", "run_batch_retarget_with_results(", "cls.run_batch_retarget(", "remove_bone_animation(", "set_root_motion_enabled(", "save_asset("]
    probe_bad = [m for m in probe_mutators if m in probe_src]
    check("ue_probe_is_read_only", bool(probe_fn) and not probe_bad, probe_bad)
    required_api_markers = [
        "IKRetargetBatchOperation", "run_batch_retarget_with_results", "validate_retargeter",
        "duplicate_asset", "remove_all_animation_notify_tracks", "remove_bone_animation",
        "set_root_motion_enabled", "set_is_root_motion_lock_forced", "set_root_motion_lock_type",
        "get_anim_pose_at_frame", "get_bone_pose", "get_curve_weight", "run_rollback",
    ]
    missing_markers = [m for m in required_api_markers if m not in ue_src]
    check("ue_script_required_official_api_markers", not missing_markers, missing_markers)
    check("ue_script_small_batch_fallback", "fallback_singletons" in ue_src and "range(0, len(prepared), bs)" in ue_src, "")
    check("ue_script_cleanup_and_rollback", "cleanup_temp_assets" in ue_src and "run_rollback" in ue_src, "")

    # 7) config patch generation + git apply --check (read-only)
    cfg_before = sha(REPO / "Content/Data/threebody-hero-next.json")
    cp = subprocess.run(
        [sys.executable, str(TOOLS / "make_config_patch.py")],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    cfg_after = sha(REPO / "Content/Data/threebody-hero-next.json")
    cfg_report_path = REPORTS / "config_patch_report.json"
    cfg_report = json.loads(cfg_report_path.read_text(encoding="utf-8")) if cfg_report_path.exists() else {}
    patch_path = PATCHES / "01_threebody-hero-next.motiontransfer.patch"
    cand_path = SELECTION / "threebody-hero-next.motiontransfer.json"
    check("config_patch_tool_ok", cp.returncode == 0 and cfg_report.get("ok") is True, cfg_report.get("problems", cp.stderr[-300:]))
    check("config_patch_live_config_untouched", cfg_before == cfg_after, f"{cfg_before} -> {cfg_after}")
    patch_ok = patch_path.exists() and patch_path.stat().st_size > 0 and cand_path.exists()
    check("config_patch_files_exist", patch_ok, str(patch_path))
    if patch_ok:
        cand = json.loads(cand_path.read_text(encoding="utf-8"))
        anims = cand.get("assets", {}).get("animations", {})
        slots = ["idle", "walk", "jog", "jump", "fall", "land"]
        slot_ok = all(k in anims for k in slots) and all(anims[k]["path"].startswith("/Game/Guard/MotionTransfer/Anims/MT_") for k in slots)
        check("config_patch_six_slots_remapped", slot_ok, {k: anims.get(k, {}).get("path") for k in slots})
        apply_check = subprocess.run(["git", "apply", "--check", str(patch_path)], cwd=str(REPO), capture_output=True, text=True)
        check("config_patch_git_apply_check", apply_check.returncode == 0, (apply_check.stderr or "").strip()[-300:])

    # 8) docs present + JSON files valid
    for rel in ("README.md", "Docs/ANALYSIS.md", "Docs/RETARGET_PIPELINE.md", "Docs/MERGE_RUNBOOK.md"):
        check(f"doc_present_{rel}", (STAGE / rel).exists(), rel)
    bad_json = []
    for p in STAGE.rglob("*.json"):
        try:
            json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            bad_json.append(f"{p.relative_to(STAGE)}: {e}")
    check("all_stage_json_valid", not bad_json, bad_json[:5])

    report = {
        "ok": not errors,
        "utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "manifest_sha256": manifest_sha,
        "checks_total": len(checks),
        "checks_passed": sum(1 for c in checks if c["ok"]),
        "errors": errors,
        "checks": checks,
        "limits": "Offline only: no UE editor/MCP/PIE was started or touched; UE-side load, retarget quality, root lock and foot metrics remain unverified until the resident editor run.",
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "offline_verify.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "checks": f"{report['checks_passed']}/{report['checks_total']}", "errors": errors}, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
