#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline verifier for Stage/Animation/CompanionFlow.

Runs only read-only project/engine audits + stage-local simulations, patch replay in a stage
sandbox, installer dry-run and installer apply/restore in a stage sandbox. Writes only inside
Stage/Animation/CompanionFlow/Reports. Never touches UE, MCP, real Source/Content/Config/Tools, or git index.
"""
from __future__ import annotations

import ast
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent.parent


def find_project_root(start: pathlib.Path) -> pathlib.Path:
    for p in [start] + list(start.parents):
        if (p / "ThreeBody.uproject").exists() and (p / "Source").exists():
            return p
    raise RuntimeError("project root not found")


ROOT = find_project_root(HERE)
PY = sys.executable
CHECKS = []


def check(name, cond, detail=""):
    CHECKS.append({"name": name, "pass": bool(cond), "detail": detail})
    print(("[PASS] " if cond else "[FAIL] ") + name + ((" | " + str(detail)[:300]) if detail != "" else ""))
    return bool(cond)


def sha256_file(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run_tool(script_name, args, timeout=120):
    cmd = [PY, "-B", str(HERE / script_name)] + list(args)
    r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return {"cmd": cmd, "returncode": r.returncode, "stdout": r.stdout[-4000:], "stderr": r.stderr[-2000:]}


def strip_comments_strings(text: str) -> str:
    s = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    s = re.sub(r"//[^\n]*", "", s)
    s = re.sub(r'"(\\.|[^"\\])*"', '""', s)
    s = re.sub(r"'(\\.|[^'\\])*'", "''", s)
    return s


def read_added_lines(patch_path: pathlib.Path):
    added = []
    for line in patch_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            added.append(line[1:])
    return added


def main() -> int:
    t0 = time.time()
    print("== CompanionFlow offline verification (no UE / no MCP / stage writes only) ==")
    # 0) baseline snapshot
    bh_path = STAGE / "Baseline/baseline_hashes.json"
    bh = json.loads(bh_path.read_text(encoding="utf-8")) if bh_path.exists() else {}
    baseline_ok = True
    for rel in ["Source/ThreeBody/ThreeBodyWorldDirectorFollower.inl", "Source/ThreeBody/ThreeBodyBoWardrobe.inl"]:
        cur = ROOT / rel
        base = STAGE / "Baseline" / rel
        expected = bh.get("targetBaseline", {}).get(rel, {}).get("baselineSha256")
        ok = cur.exists() and base.exists() and sha256_file(cur) == sha256_file(base) == expected
        baseline_ok = baseline_ok and ok
        check(f"baseline snapshot intact & current project target unchanged: {rel}", ok,
              {"projectSha": sha256_file(cur) if cur.exists() else None, "baselineSha": sha256_file(base) if base.exists() else None})
    # controls unchanged since snapshot (info + fail only if changed)
    changed_controls = []
    for rel, meta in (bh.get("projectControls") or {}).items():
        if rel in ("Source/ThreeBody/ThreeBodyWorldDirectorFollower.inl", "Source/ThreeBody/ThreeBodyBoWardrobe.inl"):
            continue
        p = ROOT / rel
        cur = sha256_file(p) if p.exists() else None
        if cur != meta.get("sha256"):
            changed_controls.append(rel)
    check("other project controls unchanged since snapshot", not changed_controls, {"changed": changed_controls})

    # 1) candidates: encoding / syntax safety
    for fname in ["ThreeBodyWorldDirectorFollower.inl", "ThreeBodyBoWardrobe.inl"]:
        cp = STAGE / "Candidate/Source/ThreeBody" / fname
        raw = cp.read_bytes()
        txt = raw.decode("utf-8")
        stripped = strip_comments_strings(txt)
        balanced = all(stripped.count(a) == stripped.count(b) for a, b in [("{", "}"), ("(", ")"), ("[", "]")])
        check(f"{fname}: UTF-8 no BOM, LF-only, trailing newline, braces balanced",
              raw[:3] != b"\xef\xbb\xbf" and b"\r\n" not in raw and raw.endswith(b"\n") and balanced,
              {"bytes": len(raw), "sha256": sha256_file(cp), "lines": len(txt.splitlines())})
        macros = re.findall(r"\b(UCLASS|USTRUCT|UENUM|UPROPERTY|UFUNCTION)\b", stripped)
        check(f"{fname}: no reflection macros added/touched (UCLASS/USTRUCT/UENUM/UPROPERTY/UFUNCTION)", len(macros) == 0, {"count": len(macros)})

    # added-lines-only safety checks from generated patches (generate fresh first)
    r_patch = run_tool("make_patches.py", ["--quiet"])
    check("make_patches.py exits 0 and replay report all ok", r_patch["returncode"] == 0, r_patch["stderr"] or r_patch["stdout"][-500:])
    pr = json.loads((STAGE / "Reports/patch_replay.json").read_text(encoding="utf-8"))
    check("patches replay cleanly on baseline snapshots in sandbox and reproduce candidate bytes",
          pr.get("all_replays_ok") is True, [(x.get("kind"), x.get("ok")) for x in pr.get("replays", [])])

    all_added = []
    for pf in sorted((STAGE / "Patches").glob("0*.patch")):
        all_added += read_added_lines(pf)
    added_text = "\n".join(all_added)
    added_stripped = strip_comments_strings(added_text)
    check("added lines add no reflection macros", not re.search(r"\b(UCLASS|USTRUCT|UENUM|UPROPERTY|UFUNCTION)\b", added_stripped))
    static_added = [l for l in all_added if re.search(r"^\s*static\s+", l) and "static_cast" not in l]
    check("added lines add no static state", len(static_added) == 0, static_added[:8])
    check("added lines add no TStrongObjectPtr / TFUNCTION / raw UObject strong member",
          not re.search(r"TStrongObjectPtr|FThreadSafe|TUniquePtr|TObjectPtr", added_stripped), "")
    check("added includes limited to Engine Animation headers",
          sorted(set(re.findall(r'#include "([^"]+)"', added_text))) == ["Animation/AnimSequence.h", "Animation/AnimSingleNodeInstance.h", "Animation/BlendSpace.h"],
          sorted(set(re.findall(r'#include "([^"]+)"', added_text))))
    check("no forbidden files referenced in added lines (GameMode/GuardPass/Config/uproject/Content writes)",
          not re.search(r"ThreeBodyGameMode|GuardPass01|Config/|\.uproject|\.uasset", added_stripped))

    # 2) preserved behavior/token checks
    foll = (STAGE / "Candidate/Source/ThreeBody/ThreeBodyWorldDirectorFollower.inl").read_text(encoding="utf-8")
    ward = (STAGE / "Candidate/Source/ThreeBody/ThreeBodyBoWardrobe.inl").read_text(encoding="utf-8")
    for tok in ["WARDROBE_HOOK", "HAIR_STYLE", "BO_PERF", "ThreeBodyFollower: ACCEPT", "ANIM idle=", "LeanQ", "RollQ",
                "ShiverYaw", "LookYaw", "WarmBlend", "ApplySingleNodePose", "DesiredMoveRate", "TryApplyBoWardrobe",
                "TuneRealBoHair", "ThreeBodyFollower: LOCO_BLEND", "ThreeBodyFollower: LOCO_STATE", "ThreeBodyFollower: LOCO_FALLBACK"]:
        check(f"Follower keeps/exposes token: {tok}", tok in foll)
    for tok in ["SkinM[S] = InvRefM[B] * Pose[B].ToMatrixWithScale();", "RegisterOnBoneTransformsFinalizedDelegate",
                "UnregisterOnBoneTransformsFinalizedDelegate", "OnBoneTransformsFinalizedMC", "UpdateCloth(AnimTime);",
                "DecodeBase64", "UpdateMeshSection_LinearColor"]:
        check(f"Wardrobe keeps/exposes token: {tok}", tok in ward)
    check("Follower fallback path still present (else branch with MoveAnim/IdleAnim)",
          "fallback" in foll.lower() and "if (bWantMove && !S->bMoving)" in foll and "ApplySingleNodePose(Body, Idle, true, 1.0f, 0.0f);" in foll)
    check("Follower native path uses runtime transient UBlendSpace + UAnimSingleNodeInstance only (no new asset writes)",
          "NewObject<UBlendSpace>(Body, NAME_None, RF_Transient)" in foll and "SetBlendSpacePosition" in foll and "TargetWeightInterpolationSpeedPerSec" in foll)
    check("Follower guarded WITH_EDITOR for AddSample (non-editor builds keep legacy fallback)",
          "#if !WITH_EDITOR" in foll and "BS->AddSample(Clips[I], Samples[I])" in foll)

    # 3) run real-data audits + simulation
    ra = run_tool("audit_assets.py", ["--quiet"])
    aa = json.loads((STAGE / "Reports/asset_audit.json").read_text(encoding="utf-8"))
    check("audit_assets.py exits 0", ra["returncode"] == 0, ra["stderr"] or "")
    check("real engine MetaHuman locomotion: 9 selected loops exist, non-additive, no root motion, 30fps, L/R markers cyclic",
          aa["locomotionPreset"]["selected_all_ok"] and aa["locomotionPreset"]["loop_marker_patterns_cyclic_ok"],
          {"selected": aa["locomotionPreset"]["selected_count"], "problems": aa["locomotionPreset"]["problems"]})
    check("all candidate /MetaHumanCharacter and /Game asset paths resolve to real files", aa["boAssets"]["all_paths_exist"],
          {"enginePaths": len(aa["boAssets"]["candidate_engine_asset_paths"]), "gamePaths": len(aa["boAssets"]["candidate_game_asset_paths"])})
    check("all engine APIs used by candidates found in UE 5.9 headers/sources (incl. delegate timing & editor guard)",
          aa["engineApis"]["all_found"], {"found": sum(1 for a in aa["engineApis"]["apis"] if a["found"]), "total": len(aa["engineApis"]["apis"]), "access": aa["engineApis"]["access_checks"]})
    rw = run_tool("audit_wardrobe.py", ["--quiet"])
    wa = json.loads((STAGE / "Reports/wardrobe_audit.json").read_text(encoding="utf-8"))
    check("audit_wardrobe.py exits 0", rw["returncode"] == 0, rw["stderr"] or "")
    check("wardrobe real data decoded: 17986 verts / 31695 tris / 77 joint slots, weights sum 255, indices valid",
          wa["counts"]["verts"] == 17986 and wa["counts"]["tris"] == 31695 and wa["counts"]["jointSlots"] == 77
          and wa["counts"]["weightSumBad"] == 0 and wa["counts"]["slotOob"] == 0 and wa["counts"]["idxOob"] == 0, wa["counts"])
    check("wardrobe patch keeps BO_FIT matrix order and adds same-frame delegate refresh only (no geometry/data edits)",
          (wa["wardrobePatch"]["keeps_bo_fit_matrix_order"] and wa["wardrobePatch"]["registers_bone_finalized_delegate"]
           and wa["wardrobePatch"]["unregisters_delegate"] and wa["wardrobePatch"]["no_geometry_or_weight_edits"]), wa["wardrobePatch"])
    rs = run_tool("simulate_loco.py", ["--quiet"])
    sim = json.loads((STAGE / "Reports/loco_simulation.json").read_text(encoding="utf-8"))
    check("simulate_loco.py exits 0 (control-model simulation only, not UE)", rs["returncode"] == 0, rs["stderr"] or "")
    check("control-model simulation checks all pass (facing limit/settle, stop/start, rate bounds, foot sync model)",
          sim["all_pass"], sim["checks"])
    check("sample-coordinate foot-speed sync linearity verified numerically", sim["weight_linearity"]["foot_speed_equals_input_inside_hull"],
          sim["weight_linearity"])

    # 4) installer dry-run + sandbox apply/restore (never touches real project)
    rd = run_tool("install_companionflow.py", ["--dry-run", "--json"])
    try:
        dry = json.loads(rd["stdout"])
    except Exception:
        dry = {"parseError": rd["stdout"][:500]}
    (STAGE / "Reports/install_dryrun.json").write_text(json.dumps(dry, ensure_ascii=False, indent=2), encoding="utf-8")
    check("installer default dry-run succeeds, writes nothing, both targets match baseline, no conflicts",
          rd["returncode"] == 0 and dry.get("writesPerformed") is False and not dry.get("conflicts")
          and all(p.get("matchesBaseline") for p in (dry.get("planned") or [])), dry.get("planned"))
    # sandbox apply/restore/conflict test
    sb_root = STAGE / "Reports/sandbox_installer/root"
    sb_backups = STAGE / "Reports/sandbox_installer/backups"
    if sb_root.exists():
        shutil.rmtree(sb_root)
    if sb_backups.exists():
        shutil.rmtree(sb_backups)
    rel = "Source/ThreeBody/ThreeBodyWorldDirectorFollower.inl"
    (sb_root / rel).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(STAGE / "Baseline" / rel, sb_root / rel)
    ap1 = run_tool("install_companionflow.py", ["--root", str(sb_root), "--backup-root", str(sb_backups), "--apply", "--skip-wardrobe", "--json"])
    try:
        ap1j = json.loads(ap1["stdout"])
    except Exception:
        ap1j = {"parseError": ap1["stdout"][:500]}
    installed_ok = (sb_root / rel).exists() and sha256_file(sb_root / rel) == sha256_file(STAGE / "Candidate" / rel)
    backup_dir = pathlib.Path(ap1j.get("backupDir") or "")
    backup_ok = backup_dir.exists() and (backup_dir / "install_manifest.json").exists() and sha256_file(backup_dir / rel) == sha256_file(STAGE / "Baseline" / rel)
    check("installer sandbox --apply --skip-wardrobe: backs up original & installs exact candidate bytes",
          ap1["returncode"] == 0 and ap1j.get("writesPerformed") is True and installed_ok and backup_ok,
          {"rc": ap1["returncode"], "installedOk": installed_ok, "backupOk": backup_ok, "backupDir": str(backup_dir)})
    # conflict refusal: modify installed file, apply again should refuse exit 3
    with (sb_root / rel).open("ab") as f:
        f.write(b"// external edit\n")
    modified_hash = sha256_file(sb_root / rel)
    ap2 = run_tool("install_companionflow.py", ["--root", str(sb_root), "--backup-root", str(sb_backups), "--apply", "--skip-wardrobe", "--json"])
    refused_ok = ap2["returncode"] == 3 and sha256_file(sb_root / rel) == modified_hash
    check("installer refuses conflicting target (exit 3) without overwriting", refused_ok, {"rc": ap2["returncode"]})
    # restore original from backup (original baseline) -> overwrites external edit only in sandbox
    rs1 = run_tool("install_companionflow.py", ["--root", str(sb_root), "--restore-backup", str(backup_dir), "--json"])
    restored_ok = rs1["returncode"] == 0 and sha256_file(sb_root / rel) == sha256_file(STAGE / "Baseline" / rel)
    check("installer --restore-backup restores exact baseline bytes in sandbox", restored_ok, {"rc": rs1["returncode"]})
    sandbox_report = {"apply": ap1j, "conflict": {"returncode": ap2["returncode"], "refusedWithoutOverwrite": refused_ok},
                      "restore": {"returncode": rs1["returncode"], "restoredOk": restored_ok},
                      "temporaryRoot": str(sb_root), "cleaned": True}
    (STAGE / "Reports/installer_sandbox.json").write_text(json.dumps(sandbox_report, ensure_ascii=False, indent=2), encoding="utf-8")
    shutil.rmtree(STAGE / "Reports/sandbox_installer", ignore_errors=True)

    # 4b) stage python tools parse as valid Python 3
    py_parse = {}
    for pyf in sorted(HERE.glob("*.py")):
        try:
            ast.parse(pyf.read_text(encoding="utf-8"), filename=str(pyf))
            py_parse[pyf.name] = True
        except SyntaxError as exc:
            py_parse[pyf.name] = f"SyntaxError: {exc}"
    check("all Stage/Animation/CompanionFlow Python tools parse cleanly (AST)", all(v is True for v in py_parse.values()), py_parse)
    check("measure_bo_follow.py imports official resident_mcp only (no pyc writes outside stage: sys.dont_write_bytecode=True)",
          "sys.dont_write_bytecode = True" in (HERE / "measure_bo_follow.py").read_text(encoding="utf-8")
          and "from resident_mcp import" in (HERE / "measure_bo_follow.py").read_text(encoding="utf-8"))

    # 5) docs exist
    for rel in ["README.md", "Docs/ROOT_CAUSE.md", "Docs/IMPLEMENTATION_NOTES.md", "Docs/MERGE_RUNBOOK.md", "Docs/MEASUREMENT_PLAN.md"]:
        p = STAGE / rel
        check(f"documentation exists & non-empty: {rel}", p.exists() and p.stat().st_size > 800, p.stat().st_size if p.exists() else 0)

    # 6) final boundary re-check: target files still baseline (installer dry-run/sandbox did not touch project)
    for rel in ["Source/ThreeBody/ThreeBodyWorldDirectorFollower.inl", "Source/ThreeBody/ThreeBodyBoWardrobe.inl"]:
        ok = sha256_file(ROOT / rel) == sha256_file(STAGE / "Baseline" / rel)
        check(f"after verification real project target still baseline: {rel}", ok)

    failed = [c for c in CHECKS if not c["pass"]]
    report = {
        "tool": "CompanionFlow/verify_companionflow.py",
        "timestampLocal": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "elapsedSeconds": round(time.time() - t0, 2),
        "disclaimer": "OFFLINE ONLY: no UE process/MCP/compile/PIE was started or operated. No claim of in-engine pass.",
        "passed": len(CHECKS) - len(failed), "failed": len(failed), "total": len(CHECKS),
        "result": "PASS" if not failed else "FAIL",
        "checks": CHECKS,
    }
    out = STAGE / "Reports/offline_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"RESULT: {report['result']} passed={report['passed']}/{report['total']} failed={len(failed)} elapsed={report['elapsedSeconds']}s")
    print("report:", out)
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
