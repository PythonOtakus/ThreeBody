#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the deterministic MotionTransfer manifest and staged content.

Read-only against the Epic VaultCache and the live project. Writes only inside
Stage/Animation/MotionTransfer/ (Selection/manifest.json, StagedContent/**, Reports/).

For every selected UEFN_Mannequin animation it records the real on-disk facts
(package path, UE5 package version, size, sha256, length/frames, root-motion
flag, curves, skeleton, direct package refs, script refs, notify-BP refs and
PoseSearch/PSD refs), resolves the support-asset dependency closure (IK rigs,
skeleton, preview mesh + its materials/textures/PA/pose anims, curve settings),
copies only that minimal closure into StagedContent/ preserving the original
/Game relative paths, and verifies every copied byte.

No Unreal Editor / UE MCP / subprocess / network is used.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys
from typing import Any, Dict, List, Set, Tuple

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import mt_uasset as mu

STAGE = pathlib.Path(__file__).resolve().parent.parent
REPO = STAGE.parents[2]
PROJECT_CONTENT = REPO / "Content"
SELECTION_DIR = STAGE / "Selection"
STAGED_ROOT = STAGE / "StagedContent"
REPORTS_DIR = STAGE / "Reports"

# Native script packages observed loaded in Saved/Logs/ThreeBody.log (resident
# UE 5.9 editor) or part of the always-loaded engine/editor modules.
RESIDENT_SCRIPT_ALLOWLIST = {
    "/Script/CoreUObject",
    "/Script/Engine",
    "/Script/MovieScene",
    "/Script/ControlRig",
    "/Script/AnimationData",
    "/Script/AnimationModifiers",
    "/Script/InterchangeEngine",
    "/Script/InterchangeImport",
    "/Script/InterchangePipelines",
    "/Script/UnrealEd",
    "/Script/AnimGraph",
    "/Script/AnimGraphRuntime",
    "/Script/BlueprintGraph",
    "/Script/IKRig",
    "/Script/IKRigDeveloper",
    "/Script/IKRigEditor",
    "/Script/PhysicsCore",
    "/Script/GameplayTags",
}

# Explicitly NOT staged; handled at runtime by sanitize/stubs or preflight skip.
EXCLUDED_SCRIPT_PACKAGES = {
    "/Script/PoseSearch": "PoseSearch plugin is not loaded by the resident ThreeBody editor; Tier A clips avoid it, Tier B clips are gated by a load/sanitize preflight.",
}

TARGET_EXISTING_ASSETS = [
    "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SKM_Manny_Simple",
    "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SKM_Quinn_Simple",
    "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/IK_SKM_Manny_Simple",
    "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin",
    "/Game/Guard/Characters/Guard/SK_Guard",
    "/Game/Guard/Characters/Guard/IK_Guard",
    "/Game/Guard/Characters/Guard/SKEL_Guard",
    "/Game/Guard/Characters/Guard/RTG_Guard",
    "/Game/Guard/Blueprints/ABP_Guard",
]


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def pkg_to_rel(pkg: str) -> str:
    if not pkg.startswith("/Game/"):
        raise ValueError(f"not a /Game package: {pkg}")
    return pkg[len("/Game/"):] + ".uasset"


def find_package_file(pkg: str, cache_root: pathlib.Path, project_content: pathlib.Path) -> Tuple[pathlib.Path | None, str]:
    rel = pkg_to_rel(pkg)
    cp = cache_root / rel
    if cp.exists():
        return cp, "cache"
    pp = project_content / rel
    if pp.exists():
        return pp, "project_existing"
    return None, "missing"


def script_packages(pkg: Dict[str, Any]) -> List[str]:
    out = {im["name"] for im in pkg["imports"] if im["class_name"] == "Package" and im["name"].startswith("/Script/")}
    out |= {im["class_package"] for im in pkg["imports"] if im["class_package"].startswith("/Script/")}
    return sorted(out)


def package_info(path: pathlib.Path) -> Dict[str, Any]:
    data = path.read_bytes()
    pkg = mu.parse_package(data)
    sk = sorted({im["name"] for im in pkg["imports"] if im["class_name"] == "Skeleton"})
    return {
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "ue5_version": pkg["ue5"],
        "ue4_version": pkg["ue4"],
        "export_classes": mu.export_classes(pkg),
        "skeleton_imports": sk,
        "game_refs": mu.package_refs(pkg),
        "script_pkgs": script_packages(pkg),
    }


def load_selection() -> Dict[str, Any]:
    return json.loads((SELECTION_DIR / "selection_plan.json").read_text(encoding="utf-8"))


def classify_clip(clip: Dict[str, Any], cache_root: pathlib.Path, staged_support: Set[str]) -> Dict[str, Any]:
    rel = clip["source_rel"]
    f = cache_root / rel
    if not f.exists():
        raise FileNotFoundError(f"selected clip missing in cache: {f}")
    data = f.read_bytes()
    pkg = mu.parse_package(data)
    classes = mu.export_classes(pkg)
    if "AnimSequence" not in classes:
        raise ValueError(f"not an AnimSequence: {rel} classes={classes[:6]}")
    tags = mu.parse_registry_tags(data, "AnimSequence") or {}
    game_refs = mu.package_refs(pkg)
    scripts = script_packages(pkg)
    sk = sorted({im["name"] for im in pkg["imports"] if im["class_name"] == "Skeleton"})
    notify_bp = [r for r in game_refs if r.startswith("/Game/Blueprints/AnimNotifies/")]
    psd = [r for r in game_refs if "/ExperimentalStateMachineData/" in r]
    other_game = [r for r in game_refs if r not in notify_bp and r not in psd and r not in staged_support]
    # Other game refs must already be covered by staged support closure.
    extra_scripts = [s for s in scripts if s not in RESIDENT_SCRIPT_ALLOWLIST]
    unknown_scripts = [s for s in extra_scripts if s not in EXCLUDED_SCRIPT_PACKAGES]
    if unknown_scripts:
        raise ValueError(f"{rel}: unclassified script packages {unknown_scripts}")
    if other_game:
        raise ValueError(f"{rel}: unresolved /Game refs not in support closure: {other_game}")
    tier = "B" if ("/Script/PoseSearch" in scripts or psd) else "A"
    if clip.get("expected_tier") and clip["expected_tier"] != tier:
        raise ValueError(f"{rel}: expected_tier={clip['expected_tier']} but computed tier={tier}")
    if not sk:
        raise ValueError(f"{rel}: no skeleton import")
    pkg_path = "/Game/" + rel[:-len(".uasset")]
    curves = [c for c in tags.get("CurveNameList", "").split(";") if c]
    return {
        "id": pathlib.Path(rel).stem,
        "package": pkg_path,
        "source_rel": rel,
        "staged_rel": rel,
        "source_path": str(f),
        "category": clip["category"],
        "role": clip["role"],
        "pilot": bool(clip["pilot"]),
        "note": clip.get("note", ""),
        "tier": tier,
        "load_risk": (
            "clean: only resident engine/plugin script packages; foley notify BPs resolved by temporary runtime stubs"
            if tier == "A" else
            "preflight-gated: imports /Script/PoseSearch notify state and/or PSD; load may warn/drop notifies; sanitized before retarget; skipped with fallback if load fails"
        ),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "ue5_version": pkg["ue5"],
        "ue4_version": pkg["ue4"],
        "length_sec": round(float(tags.get("SequenceLength", "0") or 0), 6),
        "frames": int(float(tags.get("Number of Frames", "0") or 0)),
        "root_motion_source": tags.get("bEnableRootMotion", ""),
        "normalized_root_scale": tags.get("bUseNormalizedRootMotionScale", ""),
        "additive": tags.get("AdditiveAnimType", ""),
        "curves": curves,
        "skeleton_import": sk[0] if sk else "",
        "game_refs": game_refs,
        "script_pkgs": scripts,
        "extra_script_pkgs": extra_scripts,
        "notify_bp_refs": notify_bp,
        "stub_blueprints": sorted(pathlib.Path(r).name for r in notify_bp),
        "poseseach_psd_refs": psd,
        "tier_reason": (
            "no /Script/PoseSearch and no PSD references"
            if tier == "A" else
            "imports /Script/PoseSearch and/or PSD (plugin not loaded by resident editor)"
        ),
        "output_asset_name": "MT_" + pathlib.Path(rel).stem,
        "output_package": "",
    }


def copy_staged(src: pathlib.Path, staged_rel: str, expected_sha: str) -> Tuple[bool, pathlib.Path]:
    dest = STAGED_ROOT / staged_rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        if sha256_file(dest) == expected_sha:
            return False, dest
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    shutil.copyfile(src, tmp)
    if sha256_file(tmp) != expected_sha:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"staged copy hash mismatch for {staged_rel}")
    tmp.replace(dest)
    return True, dest


def build(do_copy: bool = True, refresh_stage: bool = False) -> Dict[str, Any]:
    plan = load_selection()
    cache_root = pathlib.Path(plan["source_content_root"])
    if not cache_root.exists():
        raise FileNotFoundError(cache_root)
    source_uproject = pathlib.Path(plan["source_project_file"])
    engine_build = pathlib.Path(r"E:/DevTools/UE_5.9/Engine/Build/Build.version")
    engine_version = json.loads(engine_build.read_text(encoding="utf-8")) if engine_build.exists() else {}

    staged_support: Dict[str, Dict[str, Any]] = {}
    existing_project: List[str] = []
    errors: List[str] = []
    queue = [(p, "seed") for p in plan["support_roots"]]
    seen: Set[str] = set()
    while queue:
        pkg, origin = queue.pop(0)
        if pkg in seen:
            continue
        seen.add(pkg)
        f, where = find_package_file(pkg, cache_root, PROJECT_CONTENT)
        if f is None:
            errors.append(f"missing support package {pkg} (from {origin})")
            continue
        if where == "project_existing":
            existing_project.append(pkg)
            continue
        info = package_info(f)
        rel = pkg_to_rel(pkg)
        info.update({"package": pkg, "source_rel": rel, "staged_rel": rel, "source_path": str(f), "origin": origin})
        bad_scripts = [s for s in info["script_pkgs"] if s not in RESIDENT_SCRIPT_ALLOWLIST]
        if bad_scripts:
            errors.append(f"support asset {pkg} needs non-resident script packages {bad_scripts}")
        staged_support[pkg] = info
        for dep in info["game_refs"]:
            if dep not in seen:
                queue.append((dep, pkg))
    if errors:
        raise RuntimeError("; ".join(errors))

    staged_support_pkgs = set(staged_support.keys())
    clips: List[Dict[str, Any]] = []
    for c in plan["clips"]:
        rec = classify_clip(c, cache_root, staged_support_pkgs)
        rec["output_package"] = plan["target"]["output_root"] + "/" + rec["output_asset_name"]
        clips.append(rec)

    target_existing = []
    for pkg in TARGET_EXISTING_ASSETS:
        f = PROJECT_CONTENT / pkg_to_rel(pkg)
        if not f.exists():
            raise FileNotFoundError(f"expected project asset missing: {pkg}")
        info = package_info(f)
        target_existing.append({
            "package": pkg,
            "rel": pkg_to_rel(pkg),
            "bytes": info["bytes"],
            "sha256": info["sha256"],
            "export_classes": info["export_classes"],
            "skeleton_imports": info["skeleton_imports"],
        })

    # Copy staged content (support closure + selected clips).
    copied: List[str] = []
    skipped_same: List[str] = []
    removed: List[str] = []
    if do_copy:
        for pkg, info in sorted(staged_support.items()):
            changed, _ = copy_staged(pathlib.Path(info["source_path"]), info["staged_rel"], info["sha256"])
            (copied if changed else skipped_same).append(info["staged_rel"])
        for c in clips:
            changed, _ = copy_staged(pathlib.Path(c["source_path"]), c["staged_rel"], c["sha256"])
            (copied if changed else skipped_same).append(c["staged_rel"])
        if refresh_stage:
            keep = {info["staged_rel"] for info in staged_support.values()} | {c["staged_rel"] for c in clips}
            for f in sorted(STAGED_ROOT.rglob("*")):
                if f.is_file():
                    rel = f.relative_to(STAGED_ROOT).as_posix()
                    if rel not in keep:
                        f.unlink()
                        removed.append(rel)
            # prune empty dirs
            for d in sorted((p for p in STAGED_ROOT.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
                try:
                    d.rmdir()
                except OSError:
                    pass
    else:
        removed = []

    clips_sorted = sorted(clips, key=lambda c: (not c["pilot"], c["category"], c["id"]))
    # Assign deterministic pilot batches.
    batch_no = 0
    idx_in_batch = 0
    bs = int(plan.get("pilot_batch_size", 4))
    for c in clips_sorted:
        if c["pilot"]:
            if idx_in_batch >= bs:
                batch_no += 1
                idx_in_batch = 0
            c["pilot_batch"] = batch_no
            idx_in_batch += 1
        else:
            c["pilot_batch"] = None

    notify_stubs = sorted({n for c in clips for n in c["stub_blueprints"]})
    excluded = {
        "script_packages": [
            {"package": k, "reason": v, "used_by_tier_b_clips": sorted([c["id"] for c in clips if k in c["extra_script_pkgs"]])}
            for k, v in sorted(EXCLUDED_SCRIPT_PACKAGES.items())
        ],
        "blueprint_notifies": [
            {"name": n, "reason": "not copied; a minimal AnimNotify Blueprint stub is created at runtime under /Game/Blueprints/AnimNotifies and removed after source sanitization", "referenced_by": sorted([c["id"] for c in clips if n in c["stub_blueprints"]])}
            for n in notify_stubs
        ],
        "poseseach_psds": [
            {"package": p, "reason": "not copied; Tier B preflight gate", "referenced_by": sorted([c["id"] for c in clips if p in c["poseseach_psd_refs"]])}
            for p in sorted({p for c in clips for p in c["poseseach_psd_refs"]})
        ],
        "note": "No GASP Blueprint/audio/MetaSound/PoseSearch dependency chain is copied. Tier B source clips are temporary installed copies; their notifies are stripped in-editor before retargeting and temporary copies/stubs are deleted afterwards.",
    }

    manifest = {
        "schema": 1,
        "tool": "Stage/Animation/MotionTransfer build_manifest.py",
        "engine": {
            "version": f"{engine_version.get('MajorVersion', 5)}.{engine_version.get('MinorVersion', 9)}.{engine_version.get('PatchVersion', 0)}",
            "changelist": engine_version.get("Changelist"),
            "branch": engine_version.get("BranchName"),
            "engine_root": "E:/DevTools/UE_5.9",
        },
        "source_pack": {
            "name": "GameAnimationSample (Epic official, UE 5.9)",
            "cache_root": str(cache_root).replace("\\", "/"),
            "uproject_sha256": sha256_file(source_uproject) if source_uproject.exists() else "",
            "read_only": True,
            "license_note": "User-confirmed authorized Epic official sample; source cache is never modified.",
        },
        "target": plan["target"],
        "resident_script_allowlist": sorted(RESIDENT_SCRIPT_ALLOWLIST),
        "target_existing_assets": target_existing,
        "clips": clips_sorted,
        "support_assets": [staged_support[k] for k in sorted(staged_support)],
        "existing_project_support_refs": sorted(set(existing_project)),
        "excluded_dependencies": excluded,
        "runtime_plan": {
            "scope_default": "pilot",
            "pilot_batch_size": bs,
            "pilot_clips": [c["id"] for c in clips_sorted if c["pilot"]],
            "expansion_clips": [c["id"] for c in clips_sorted if not c["pilot"]],
            "stub_blueprints": notify_stubs,
            "root_drift_policy": {
                "capture_before_clean": ["extract_root_track_transform at sample frames"],
                "clean": ["remove_all_animation_notify_tracks", "remove_bone_animation('root', include_children=False)", "set_root_motion_enabled(False)", "set_is_root_motion_lock_forced(True)", "set_root_motion_lock_type(ZERO)"],
                "verify_after": ["root track absent", "root_motion disabled", "root lock forced", "root pose XY/Z drift <= 0.01 cm"],
            },
            "extraction": {
                "pose_eval": "AnimPoseExtensions.get_anim_pose_at_frame (COMPRESSED fallback RAW), curves enabled",
                "bones": ["root", "pelvis", "foot_l", "foot_r", "ball_l", "ball_r"],
                "curves": ["contact_l", "contact_r", "movedata_speed", "phase", "enable_warping"],
                "sample_step_frames": 1,
                "max_samples": 360,
            },
        },
        "totals": {
            "clip_count": len(clips_sorted),
            "pilot_clip_count": sum(1 for c in clips_sorted if c["pilot"]),
            "expansion_clip_count": sum(1 for c in clips_sorted if not c["pilot"]),
            "tier_a_clips": sum(1 for c in clips_sorted if c["tier"] == "A"),
            "tier_b_clips": sum(1 for c in clips_sorted if c["tier"] == "B"),
            "support_asset_count": len(staged_support),
            "staged_file_count": len(staged_support) + len(clips_sorted),
            "staged_bytes": sum(int(i["bytes"]) for i in staged_support.values()) + sum(int(c["bytes"]) for c in clips_sorted),
            "clip_bytes": sum(int(c["bytes"]) for c in clips_sorted),
            "support_bytes": sum(int(i["bytes"]) for i in staged_support.values()),
        },
    }

    SELECTION_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    manifest_text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    (SELECTION_DIR / "manifest.json").write_bytes(manifest_text.encode("utf-8"))
    manifest_sha = hashlib.sha256(manifest_text.encode("utf-8")).hexdigest()
    (SELECTION_DIR / "manifest.sha256").write_bytes(f"{manifest_sha}  manifest.json\n".encode("utf-8"))

    # Verification report for staged bytes.
    staged_checks = []
    for item in list(staged_support.values()) + clips_sorted:
        dest = STAGED_ROOT / item["staged_rel"]
        ok = dest.exists() and sha256_file(dest) == item["sha256"]
        staged_checks.append({"staged_rel": item["staged_rel"], "exists": dest.exists(), "sha256_match": ok, "sha256": item["sha256"]})
    report = {
        "ok": all(c["sha256_match"] for c in staged_checks) and len(clips_sorted) > 0,
        "manifest_sha256": manifest_sha,
        "totals": manifest["totals"],
        "pilot_batches": {},
        "staged_checks": staged_checks,
        "staged_root": str(STAGED_ROOT),
        "staging": {
            "copied_now": copied,
            "already_identical": skipped_same,
            "removed_stale": removed,
        },
    }
    for c in clips_sorted:
        if c["pilot"]:
            report["pilot_batches"].setdefault(str(c["pilot_batch"]), []).append(c["id"])
    (REPORTS_DIR / "manifest_build.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description="Build MotionTransfer manifest + staged content (writes only Stage/Animation/MotionTransfer).")
    ap.add_argument("--no-copy", action="store_true", help="Do not write StagedContent; manifest only.")
    ap.add_argument("--refresh", action="store_true", help="Remove stale files under StagedContent not in selection.")
    args = ap.parse_args()
    m = build(do_copy=not args.no_copy, refresh_stage=args.refresh)
    t = m["totals"]
    print(f"manifest ok: clips={t['clip_count']} (pilot={t['pilot_clip_count']}, expansion={t['expansion_clip_count']}, A={t['tier_a_clips']}, B={t['tier_b_clips']})")
    print(f"support={t['support_asset_count']} staged_files={t['staged_file_count']} bytes={t['staged_bytes']} ({t['staged_bytes']/1048576:.2f} MiB)")
    print(f"stub_blueprints={len(m['runtime_plan']['stub_blueprints'])} pilot_batches={len({c['pilot_batch'] for c in m['clips'] if c['pilot']})}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
