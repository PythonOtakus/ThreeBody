#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate CourtCast source manifest (assets, provenance, hashes, dependencies, actual usage).
Writes only Stage/Characters/CourtCast/Selection/source_manifest.json.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import time

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
OUT = STAGE / "Selection" / "source_manifest.json"


def rec_file(rel: str, role: str, used_by: str, source: str, ownership: str, exists_required: bool = True) -> dict:
    p = REPO / rel
    d = {"path": rel, "role": role, "used_by": used_by, "source": source, "ownership": ownership}
    if p.exists():
        d.update({"exists": True, "bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
    else:
        d.update({"exists": False})
        if exists_required:
            raise RuntimeError(f"missing required manifest file: {rel}")
    return d


def main():
    fab = "Fab listing 5afb5897-282e-4e4f-97fc-bba3f14c2392 / ankagamestudio / Chinese Ancient Guard (per docs/UE5/CHINESE_GUARD.md: owned=true, licenses=[personal], acquired via official Fab install before this task; no new license tier selected or terms accepted in this task)"
    epic = "Epic Games Game Animation Sample (Fab listing 880e319a-a59e-4ed2-b268-b32dac7fa016), local Stage/Fab/MotionSample content already present/owned before this task"
    proj = "Existing project asset in /Game/Guard (read-only; not modified by CourtCast)"

    owned_guard = [
        rec_file("Content/Guard/Characters/Guard/SK_Guard.uasset", "guard body skeletal mesh; 125,362 polygons per seller page; material slots M_clo10/M_misc10/M_pants10/M_skirt8/M_weapon10/M_Transparent", "parent mesh for puller bodies and warehouse guard body", fab, "owned local Fab asset (personal license per CHINESE_GUARD.md); runtime shared, not modified", True),
        rec_file("Content/Guard/Characters/Guard/SK_Guard_Head.uasset", "guard head skeletal mesh; 6,872 polygons / 51 Morph-* shapes", "puller heads (2 of 6 sections kept per puller) and warehouse guard head (all sections)", fab, "owned local Fab asset (personal license); never 28 heavy head/morph update sets", True),
        rec_file("Content/Guard/Characters/Guard/SKEL_Guard.uasset", "guard skeleton (152 bones incl. skirt/weapon/face); included via mesh/ABP dependency", "skeletal dependency of SK_Guard, SK_Guard_Head, ABP_Guard", fab, "owned local Fab asset", True),
        rec_file("Content/Guard/Blueprints/ABP_Guard.uasset", "guard AnimBlueprint with RetargetPoseFromMesh + RTG_Guard; target SKEL_Guard", "mother bodies (7) + warehouse body (1) via SetAnimInstanceClass", fab, "owned local Fab asset", True),
        rec_file("Content/Guard/Characters/Guard/SK_Guard_Head.uasset", "placeholder duplicate check", "n/a", fab, "n/a", True),
        rec_file("Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SKM_Quinn_Simple.uasset", "source retarget mesh on SK_Mannequin skeleton", "hidden AnimationSingleNode source for 7 station mothers + 1 warehouse guard", fab, "owned local Fab asset (Demo subset used as retarget source, proven by GuardPass01)", True),
        rec_file("Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle.uasset", "native idle AnimSequence on SK_Mannequin", "warehouse guard idle and puller fallback idle if CC_RopePull_Loop is not imported yet", fab, "owned local Fab asset", True),
        rec_file("Content/Guard/Materials/MI_Guard_Clo.uasset", "armor/cloth material instance (parent M_Guard_Base; texture params B/N/ORM)", "base for puller earth-tone tinted MID (Clo slot) and warehouse original material", fab, "owned local Fab asset", True),
        rec_file("Content/Guard/Materials/MI_Guard_Pants.uasset", "pants material instance", "base for puller tinted MID (Pants slot) and warehouse original", fab, "owned local Fab asset", True),
        rec_file("Content/Guard/Materials/MI_Guard_Skirt.uasset", "skirt/armor skirt material instance", "base for puller tinted MID (Skirt slot) and warehouse original", fab, "owned local Fab asset", True),
        rec_file("Content/Guard/Materials/MI_Guard_Misc.uasset", "misc/accessories material instance", "base for puller tinted MID (Misc slot) and warehouse original", fab, "owned local Fab asset", True),
        rec_file("Content/Guard/Materials/MI_Guard_Weapon.uasset", "weapon + forearm guard material instance (slot M_weapon10; not hidden to preserve forearms)", "base for puller tinted MID (Weapon slot) and warehouse original", fab, "owned local Fab asset", True),
        rec_file("Content/Guard/Materials/MI_Guard_Head.uasset", "skin/head material instance", "unchanged head material for pullers (keep slot) and warehouse guard", fab, "owned local Fab asset", True),
        rec_file("Content/Guard/Materials/M_Guard_Base.uasset", "base opaque PBR material with texture parameters B/N/ORM; no vector/scalar tint parameters", "dependency of body MI_*; tint achieved via runtime RT base-color parameter B override", fab, "owned local Fab asset", True),
        rec_file("Content/Guard/Characters/Guard/GRM_Guard1.uasset", "Groom hair asset 1", "warehouse guard only (single instance; simulation disabled); never loaded for pullers", fab, "owned local Fab asset (heavy Groom isolated to 1 guard)", True),
        rec_file("Content/Guard/Characters/Guard/GRM_Guard1_Binding.uasset", "Groom binding 1 to SK_Guard_Head", "warehouse guard only", fab, "owned local Fab asset", True),
        rec_file("Content/Guard/Characters/Guard/GRM_Guard2.uasset", "Groom hair asset 2", "warehouse guard only (single instance; simulation disabled); never loaded for pullers", fab, "owned local Fab asset", True),
        rec_file("Content/Guard/Characters/Guard/GRM_Guard2_Binding.uasset", "Groom binding 2 to SK_Guard_Head", "warehouse guard only", fab, "owned local Fab asset", True),
    ]
    # remove accidental duplicate placeholder entry
    owned_guard = [x for x in owned_guard if x.get("role") != "placeholder duplicate check"]

    existing_readonly = [
        rec_file("Source/ThreeBody/ThreeBodyGuardPass01.inl", "existing cave-gate real guard system (GuardGateL/R, preview, lazy load)", "read-only baseline; NOT modified; no duplicate cave guards created by CourtCast", proj, "existing project source (untouched)", True),
        rec_file("Source/ThreeBody/ThreeBodyHeroGuardPass.inl", "existing player (HeroNext) appearance using Chinese Ancient Guard; player hair/cloth/cowl/scroll preserved", "read-only baseline; NOT modified; player assets unchanged", proj, "existing project source (untouched)", True),
        rec_file("Source/ThreeBody/ThreeBodyHeroGait.inl", "existing player native gait driver", "read-only baseline; NOT modified", proj, "existing project source (untouched)", True),
        rec_file("Content/Data/threebody-hero-next.json", "existing player appearance config (Grooms, cloth, cowl, scroll, materials)", "read-only; NOT modified", proj, "existing project data (untouched)", True),
        rec_file("Content/Data/threebody-guard-pass01.json", "existing cave-gate guard placement/preview config", "read-only; NOT modified", proj, "existing project data (untouched)", True),
        rec_file("Content/Guard/Characters/Guard/RTG_Guard.uasset", "IK retargeter used by ABP_Guard", "existing runtime chain dependency; NOT modified", proj, "existing project asset (untouched)", True),
        rec_file("Content/Guard/Characters/Guard/IK_Guard.uasset", "IK Rig for SK_Guard", "existing runtime chain dependency; NOT modified", proj, "existing project asset (untouched)", True),
    ]

    owned_motion = [
        rec_file("Stage/Characters/CourtCast/Assets/Reference/MSR_M_Relaxed_Stand_Idle_Loop.json", "pinned 93-bone clean UEFN FK bundle (rest/idle pose + hierarchy) used by Blender builder", "Blender authoring base pose/hierarchy; read-only copy pinned in this Stage to avoid concurrent mutation of Stage/Animation/MotionSourceReview", epic, "derived from owned Epic Game Animation Sample via read-only parser; pinned in CourtCast", True),
        rec_file("Stage/Fab/MotionSample/Content/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin.uasset", "UEFN Mannequin skeleton/mesh source (91 raw + 2 virtual bones)", "source skeleton for CC_RopePull_Loop clean source in later UE import", epic, "owned local Epic Fab content; read-only", True),
        rec_file("Stage/Fab/MotionSample/Content/Characters/UEFN_Mannequin/Animations/Idle/M_Relaxed_Stand_Idle_Loop.uasset", "original idle motion sample package", "provenance of pinned base pose (not loaded in UE by import script)", epic, "owned local Epic Fab content; read-only", True),
        rec_file("Stage/Fab/MotionSample/Content/Characters/UEFN_Mannequin/Animations/Interactions/Shoves/M_relaxed_ragdoll_shove_stand_F_A.uasset", "two-handed forward exertion motion sample (100 frames, 3.33s)", "read-only reference measurement for two-hand forward reach / bracing posture; NOT loaded in runtime or import", epic, "owned local Epic Fab content; read-only", True),
        rec_file("Stage/Animation/MotionSourceReview/Data/bundles/MSR_M_Relaxed_Stand_Idle_Loop.json", "parallel stage mutable copy (changed outside this task during execution)", "NOT used as pinned input; only provenance of copy; external stage not modified by CourtCast", "parallel Stage/Animation/MotionSourceReview (not owned by this task)", "other task's work; untouched", True),
    ]

    generated = [
        rec_file("Stage/Characters/CourtCast/Assets/Anims/CC_RopePull_Loop.bundle.json", "authored 93-bone/121-key/30fps/4.0s rope-pull loop raw FK bundle (UEFN skeleton)", "UE import script creates clean source AnimSequence then retargets to SK_Mannequin", "CourtCast Blender authoring (Blender 5.2.2 LTS background factory-startup, CPU only)", "new work authored in this task from owned base pose + kinematic Blender IK; safe to merge with patch", True),
        rec_file("Stage/Characters/CourtCast/Assets/Anims/CC_RopePull_Loop.bundle.sha256", "sha256 pin of bundle", "import preflight/apply integrity check", "CourtCast", "new work", True),
        rec_file("Stage/Characters/CourtCast/Assets/Anims/CC_RopePull_Loop.fbx", "baked UEFN armature + 121-frame action FBX (DCC inspection/fallback source)", "DCC inspection; UE import uses JSON bundle path (lower overhead/precision)", "CourtCast Blender export", "new work", True),
        rec_file("Stage/Characters/CourtCast/Assets/Anims/CC_RopePull_Loop.validation.json", "offline Blender kinematics validation report (IK residuals, seam, lean, grip radial, per-frame metrics)", "static acceptance evidence; not engine runtime result", "CourtCast", "new work", True),
        rec_file("Stage/Characters/CourtCast/Assets/Docs/CC_RopePull_Loop_offline_kinematics.png", "offline stick-figure kinematics contact sheet (side/front views, rope line and grip)", "offline inspection only; not an engine screenshot", "CourtCast", "new work", True),
        rec_file("Stage/Characters/CourtCast/Overlay/Source/ThreeBody/ThreeBodyCourtCast.inl", "runtime private non-reflected implementation for 7x4 pullers + 1 warehouse guard", "included by patched ThreeBodyWorldDirector.cpp", "CourtCast", "new work; merge as Source/ThreeBody/ThreeBodyCourtCast.inl", True),
        rec_file("Stage/Characters/CourtCast/Overlay/Source/ThreeBody/ThreeBodyWorldDirector.cpp", "overlay copy of formal director with 5 minimal replacements / 13 changed lines", "source for minimal patch", "CourtCast", "derived from baseline ThreeBodyWorldDirector.cpp", True),
        rec_file("Stage/Characters/CourtCast/Patches/CourtCast_combined.patch", "combined unified diff (new inl + WorldDirector edits)", "git apply --check / git apply after user approval", "CourtCast", "new work; verified in Stage sandbox + rollback drill", True),
        rec_file("Stage/Characters/CourtCast/Baseline/baseline_hashes.json", "baseline hashes of protected project files and key assets", "offline verification", "CourtCast", "snapshot; formal files untouched", True),
        rec_file("Stage/Characters/CourtCast/Reports/offline_verify.json", "offline static verification report (65/65 checks)", "acceptance evidence (offline only)", "CourtCast", "new work", True),
        rec_file("Stage/Characters/CourtCast/Reports/overlay_and_rollback_drill.json", "patch apply/rollback drill report", "acceptance evidence", "CourtCast", "new work", True),
    ]

    candidates = [
        {
            "title": "Free Sample Animation Set", "seller": "VanillaLoop",
            "fabUrl": "https://www.fab.com/listings/5b737d10-b4cd-4294-8f6b-757b9088039d",
            "price_observed": "Free (schema.org price 0.0 KRW; public page fetched read-only)",
            "formats": ["Unreal Engine", "Unity"],
            "rig": "Epic Skeleton (UE5 Mannequin), IK bones included",
            "relevant_clip": "Pull Set: Two-handed rope pulling loop (Unreal Engine)",
            "status": "NOT owned, NOT downloaded, NOT installed, NOT used in assets or patch",
            "reason_not_used": "Not present in local Fab library/cache; adding to library / selecting license / accepting any terms is forbidden in this task. Listed only as a user-authorized zero-cost candidate.",
            "if_user_adds_later": "After user adds/acquires via official Fab flow and imports to UE, the clip can be evaluated as a drop-in replacement for CC_RopePull_Loop (runtime kRopeAnimPath) without code restructuring; requires license confirmation by user.",
        },
        {
            "title": "Pull Set", "seller": "not verified on public page snapshot",
            "fabUrl": "https://www.fab.com/listings/5450332f-725b-4559-a603-8407d6a6787f",
            "description_observed": "64 unique animations (root motion + in-place): two-handed heavy pulling, bracing, heaving, rope winding/unwinding; Epic Skeleton (UE5 Mannequin)",
            "status": "NOT acquired, NOT downloaded, NOT used; price/license not assumed; paid candidate not selected",
        },
    ]

    manifest = {
        "schema": 1, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "stage": "CourtCast",
        "project_scope": "E:/Projects/ThreeBody/ThreeBody.uproject (UE 5.9); write root restricted to Stage/Characters/CourtCast",
        "editor_and_process_statement": {
            "ue_operated": False, "pie_run": False, "mcp_used": False, "desktop_operated": False,
            "editor_started_or_restarted": False, "standalone_started": False, "build_script_run": False,
            "git_commit_or_clean": False, "upload_or_credentials": False,
            "note": "All work offline: file reads, Blender background CPU authoring, Python static verification. No live UE result is claimed.",
        },
        "licensing_statement": (
            "Only already-owned local assets are used: /Game/Guard Chinese Ancient Guard (Fab 5afb5897-282e-4e4f-97fc-bba3f14c2392, "
            "owned personal license recorded in docs/UE5/CHINESE_GUARD.md) and Epic Games Game Animation Sample already present in Stage/Fab/MotionSample. "
            "No paid purchase, no license tier selection, no new terms accepted, no credential access, no private endpoint access, no project text upload."
        ),
        "actual_usage_summary": {
            "rope_pullers_28": {
                "mesh": "SK_Guard + SK_Guard_Head (shared assets, 28 real skeletal mesh body components + 28 head components)",
                "anim": "7 station-mother sources play CC_RopePull_Loop (after import; fallback MM_Idle) via native AnimationSingleNode -> ABP_Guard retarget -> SK_Guard; 21 followers via official LeaderPoseComponent to station mother body",
                "materials": "5 shared 256px tinted MIDs from MI_Guard_Clo/Misc/Pants/Skirt/Weapon for earth-tone puller identity; MI_Guard_Head + MI_Guard_EyeR_Baked unchanged; body M_Transparent section hidden; head Teeth/Eyelashes/occlusion/lacrimal sections hidden",
                "groom_cloth_face": "0 Grooms, 0 cloth simulation/actors, 0 morph target updates, 0 per-puller unique materials",
            },
            "warehouse_guard_1": {
                "mesh": "SK_Guard + SK_Guard_Head + 2 Grooms (GRM_Guard1/2 with bindings) as a single instance",
                "anim": "native AnimationSingleNode MM_Idle -> ABP_Guard retarget (same proven GuardPass01 chain)",
                "materials": "original /Game/Guard MI_* unchanged; all head/body material slots kept; cloth simulation off, Groom simulation off/shadow off",
            },
            "preserved_untouched": "Cave-gate real guards (ThreeBodyGuardPass01), King Zhou style-2 branch, Wenwang, Bo follower, HeroNext player (cowl/scroll/hair/cloth/materials), giant pendulum structure and ropes, all formal Source/Content/Config/uproject/Tools files.",
        },
        "owned_local_fab_assets": {"source": "Chinese Ancient Guard (Fab, ankagamestudio)", "files": owned_guard},
        "owned_motion_sample_assets": {"source": "Epic Games Game Animation Sample", "files": owned_motion},
        "existing_project_assets_readonly": {"note": "not modified by this task; part of baseline verification", "files": existing_readonly},
        "generated_assets": {"note": "all generated and written strictly inside Stage/Characters/CourtCast", "files": generated},
        "public_fab_candidates_not_acquired": candidates,
        "unreal_import_plan": {
            "executed": False,
            "program": "Stage/Characters/CourtCast/Tools/ue_import_ropepull.py",
            "bundle": "Stage/Characters/CourtCast/Assets/Anims/CC_RopePull_Loop.bundle.json",
            "temp_source": "/Game/Guard/CourtCast/_Src/RopePull_Loop (deleted after verified output unless CC_KEEP_SOURCE=1)",
            "final_asset": "/Game/Guard/CourtCast/Anims/CC_RopePull_Loop (SK_Mannequin skeleton, 30fps, 120 frames, 4.0s, rootless/ZERO lock, no notify tracks)",
            "requires": "later user-authorized resident UE 5.9 session (same PID), PIE=false; see Docs/UE_IMPORT_AND_ACCEPTANCE.md",
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", OUT, OUT.stat().st_size)


if __name__ == "__main__":
    main()
