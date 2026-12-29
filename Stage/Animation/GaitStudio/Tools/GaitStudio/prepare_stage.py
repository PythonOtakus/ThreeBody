#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline preparation for Stage/Animation/GaitStudio (writes ONLY inside Stage/Animation/GaitStudio).

Reads the real MotionTransfer selection/manifest and the read-only Game Animation Sample
cache, copies a tiny extra-source set into StagedContent, and writes:
  * Selection/gait_asset_map.json      (runtime role -> exact MT_* output package candidates)
  * Selection/gait_extra_selection.json
  * Selection/gait_extra_manifest.json (same schema MotionTransfer/ue_ik_retarget.run_apply accepts)
  * Reports/selection_report.json

No UE, MCP, compilation, PIE, git or writes outside Stage/Animation/GaitStudio.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import sys
from typing import Any, Dict, List

STAGE = pathlib.Path(__file__).resolve().parents[2]          # Stage/Animation/GaitStudio
REPO = STAGE.parents[2]                                      # repo root
MT = REPO / "Stage" / "Animation" / "MotionTransfer"
MT_MANIFEST = MT / "Selection" / "manifest.json"
CACHE_CONTENT = pathlib.Path("E:/Epic/VaultCache/GameAnimationSample_5.9/data/Content")
FAB_CONTENT = REPO / "Stage" / "Fab" / "MotionSample" / "Content"
SELECTION = STAGE / "Selection"
STAGED = STAGE / "StagedContent"
REPORTS = STAGE / "Reports"

sys.path.insert(0, str(REPO / "Stage" / "Animation" / "MotionAudit" / "Tools" / "MotionAudit"))
import uasset_motion as uam  # type: ignore  # read-only UE5.9 package header parser

# Real extra clips copied from the read-only GASP 5.9 cache. All outputs keep MotionTransfer's
# exact naming rule: /Game/Guard/MotionTransfer/Anims/MT_<source asset name>.
EXTRA_CLIPS: List[Dict[str, str]] = [
    {
        "id": "M_Neutral_Crouch_Loop_F",
        "rel": "Characters/UEFN_Mannequin/Animations/Crouch/M_Neutral_Crouch_Loop_F.uasset",
        "category": "crouch",
        "role": "crouch_walk_forward_main",
        "note": "Forward crouch loop. High-value extra: pilot only selected the diagonal-left FL loop. Tier B preflight-gated.",
    },
    {
        "id": "M_Relaxed_Crouch_Loop_F",
        "rel": "Characters/UEFN_Mannequin/Animations/Crouch/M_Relaxed_Crouch_Loop_F.uasset",
        "category": "crouch",
        "role": "crouch_walk_forward_alt",
        "note": "Relaxed forward crouch loop fallback. Tier B preflight-gated.",
    },
    {
        "id": "M_Neutral_Walk_Loop_BL",
        "rel": "Characters/UEFN_Mannequin/Animations/Walk/M_Neutral_Walk_Loop_BL.uasset",
        "category": "walk",
        "role": "walk_back_diag_left",
        "note": "Tier A backward-left walk loop (no PoseSearch import). Completes the 8-way direction ring with pilot FL/FR and extra BR.",
    },
    {
        "id": "M_Neutral_Walk_Loop_BR",
        "rel": "Characters/UEFN_Mannequin/Animations/Walk/M_Neutral_Walk_Loop_BR.uasset",
        "category": "walk",
        "role": "walk_back_diag_right",
        "note": "Tier A backward-right walk loop.",
    },
    {
        "id": "M_Neutral_Run_Loop_FR",
        "rel": "Characters/UEFN_Mannequin/Animations/Run/M_Neutral_Run_Loop_FR.uasset",
        "category": "run",
        "role": "run_diag_right",
        "note": "Tier A forward-right run loop (pilot selected only diagonal-left FL).",
    },
    {
        "id": "M_Neutral_Run_Loop_BL",
        "rel": "Characters/UEFN_Mannequin/Animations/Run/M_Neutral_Run_Loop_BL.uasset",
        "category": "run",
        "role": "run_back_diag_left",
        "note": "Tier A backward-left run loop.",
    },
    {
        "id": "M_Neutral_Run_Loop_BR",
        "rel": "Characters/UEFN_Mannequin/Animations/Run/M_Neutral_Run_Loop_BR.uasset",
        "category": "run",
        "role": "run_back_diag_right",
        "note": "Tier A backward-right run loop.",
    },
    {
        "id": "M_Neutral_Run_Loop_F",
        "rel": "Characters/UEFN_Mannequin/Animations/Run/M_Neutral_Run_Loop_F.uasset",
        "category": "run",
        "role": "run_forward_alt",
        "note": "Neutral forward run loop (Tier B preflight; pilot's Relaxed F is the primary, LookAtPOI sprint is the Tier A fallback).",
    },
    {
        "id": "M_Neutral_Sprint_Loop_F",
        "rel": "Characters/UEFN_Mannequin/Animations/Sprint/M_Neutral_Sprint_Loop_F.uasset",
        "category": "sprint",
        "role": "sprint_forward_alt",
        "note": "Neutral forward sprint loop (Tier B preflight; expansion already carries Relaxed F, LookAtPOI sprint is the Tier A fallback).",
    },
    {
        "id": "M_Neutral_Sprint_Loop_FR",
        "rel": "Characters/UEFN_Mannequin/Animations/Sprint/M_Neutral_Sprint_Loop_FR.uasset",
        "category": "sprint",
        "role": "sprint_diag_right",
        "note": "Tier A forward-right sprint loop (pilot selected only diagonal-left FL).",
    },
]

# Runtime BlendSpace roles -> ordered real clip ids (first available & valid wins).
ROLE_CANDIDATES: Dict[str, List[str]] = {
    "idle": ["M_Relaxed_Stand_Idle_Loop", "LookAtPOI_test_relaxed_idle_loop"],
    "walk_f": ["M_Relaxed_Walk_Loop_F", "LookAtPOI_test_walk_loop"],
    "walk_fl": ["M_Relaxed_Walk_Loop_FL"],
    "walk_fr": ["M_Relaxed_Walk_Loop_FR"],
    "walk_bl": ["M_Neutral_Walk_Loop_BL"],
    "walk_br": ["M_Neutral_Walk_Loop_BR"],
    "walk_b": ["M_Neutral_Walk_Loop_B"],
    "run_f": ["M_Relaxed_Run_Loop_F", "M_Neutral_Run_Loop_F", "LookAtPOI_test_sprint_loop", "M_Relaxed_Run_Loop_FL"],
    "run_fl": ["M_Relaxed_Run_Loop_FL", "M_Relaxed_Run_Loop_F"],
    "run_fr": ["M_Neutral_Run_Loop_FR", "M_Relaxed_Run_Loop_F"],
    "run_bl": ["M_Neutral_Run_Loop_BL"],
    "run_br": ["M_Neutral_Run_Loop_BR"],
    "run_b": ["M_Neutral_Run_Loop_B"],
    "sprint_f": ["M_Relaxed_Sprint_Loop_F", "M_Neutral_Sprint_Loop_F", "LookAtPOI_test_sprint_loop", "M_Neutral_Sprint_Loop_FL"],
    "sprint_fl": ["M_Neutral_Sprint_Loop_FL", "LookAtPOI_test_sprint_loop"],
    "sprint_fr": ["M_Neutral_Sprint_Loop_FR", "M_Relaxed_Sprint_Loop_F", "LookAtPOI_test_sprint_loop"],
    "fall": ["M_Relaxed_Jump_Loop_Fall"],
    "crouch_idle": ["LookAtPOI_test_crouch_loop"],
    "crouch_walk": ["M_Neutral_Crouch_Loop_F", "M_Relaxed_Crouch_Loop_F", "M_Neutral_Crouch_Loop_FL"],
    "jump_start": ["M_Relaxed_Jump_F_Start_Stand_Lfoot"],
    "land": ["M_Relaxed_Jump_F_Land_Stand_Light_Lfoot"],
}


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def write_json(p: pathlib.Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def clip_tier(data: bytes) -> str:
    return "B" if b"/Script/PoseSearch" in data else "A"


def notifies_in(data: bytes) -> List[str]:
    """Blueprint notify assets under /Game/Blueprints/AnimNotifies. Non-BP references such as the
    stray 'E_FoleyEventSide' string in M_Neutral_Sprint_Loop_F are intentionally not stubbed; that
    Tier B clip is preflight-gated by MotionTransfer and safely skipped on load failure."""
    import re
    names = set()
    for m in re.finditer(rb"/Game/Blueprints/AnimNotifies/(BP_[A-Za-z0-9_]+)", data):
        names.add(m.group(1).decode("ascii"))
    return sorted(names)


def parse_source_header(path: pathlib.Path, data: bytes) -> Dict[str, Any]:
    q = uam.read_anim_sequence(path)
    tags = q.get("tags", {}) or {}
    curves = [c for c in str(tags.get("CurveNameList", "")).split(";") if c]
    frames = int(float(tags.get("Number of Frames", 0) or 0))
    return {
        "ue5_version": int(q.get("ue5_version", 0) or 0),
        "ue4_version": int(q.get("ue4_version", 0) or 0),
        "length_sec": float(q.get("length") or 0.0),
        "frames": frames,
        "root_motion_source": "True" if str(tags.get("bEnableRootMotion", "")).lower() == "true" else "False",
        "normalized_root_scale": "True" if str(tags.get("bUseNormalizedRootMotionScale", "")).lower() == "true" else "False",
        "additive": str(tags.get("AdditiveAnimType", "AAT_None")),
        "curves": curves,
        "skeleton_import": str(q.get("skeleton_import", "")),
        "loop_property": bool(q.get("loop_property")),
        "import_class": "AnimSequence",
    }


def main() -> int:
    mt = json.loads(MT_MANIFEST.read_text(encoding="utf-8"))
    mt_clips = {c["id"]: c for c in mt["clips"]}
    mt_outputs = {c["output_package"] for c in mt["clips"]}

    # 1. Extra source staging (byte-identical copies from the read-only cache).
    extra_entries: List[Dict[str, Any]] = []
    staged_report: List[Dict[str, Any]] = []
    notify_union = set((mt.get("runtime_plan") or {}).get("stub_blueprints") or [])
    for spec in EXTRA_CLIPS:
        cid = spec["id"]
        rel = spec["rel"]
        cache_file = CACHE_CONTENT / rel
        fab_file = FAB_CONTENT / rel
        src = cache_file if cache_file.exists() else fab_file
        if not src.exists():
            raise SystemExit(f"extra source missing: {rel}")
        data = src.read_bytes()
        sha = sha256_bytes(data)
        if cache_file.exists() and fab_file.exists():
            if sha256_bytes(fab_file.read_bytes()) != sha:
                raise SystemExit(f"cache/Fab copy mismatch for {rel}")
        dest = STAGED / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and sha256_bytes(dest.read_bytes()) != sha:
            raise SystemExit(f"staged file differs from source, refusing overwrite: {dest}")
        if not dest.exists():
            shutil.copy2(src, dest)
        staged_sha = sha256_bytes(dest.read_bytes())
        if staged_sha != sha:
            raise SystemExit(f"staged copy hash mismatch: {dest}")
        hdr = parse_source_header(src, data)
        if hdr["skeleton_import"] != "SK_UEFN_Mannequin":
            raise SystemExit(f"unexpected skeleton for {cid}: {hdr['skeleton_import']}")
        tier = clip_tier(data)
        notifies = notifies_in(data)
        notify_union.update(notifies)
        out_name = "MT_" + cid
        out_pkg = "/Game/Guard/MotionTransfer/Anims/" + out_name
        if out_pkg in mt_outputs:
            raise SystemExit(f"extra output collides with MotionTransfer selection: {out_pkg}")
        entry = {
            "id": cid,
            "package": "/Game/Characters/UEFN_Mannequin/Animations/" + spec["rel"].split("/Animations/", 1)[1].rsplit(".uasset", 1)[0],
            "source_rel": rel,
            "staged_rel": rel,
            "source_path": str(src),
            "category": spec["category"],
            "role": spec["role"],
            "pilot": True,
            "extra": True,
            "note": spec["note"],
            "tier": tier,
            "tier_reason": "imports /Script/PoseSearch and/or PSD (preflight-gated)" if tier == "B" else "no PoseSearch import; only Foley notify stubs (Tier A)",
            "bytes": len(data),
            "sha256": sha,
            "ue5_version": hdr["ue5_version"],
            "ue4_version": hdr["ue4_version"],
            "length_sec": round(hdr["length_sec"], 6),
            "frames": hdr["frames"],
            "root_motion_source": hdr["root_motion_source"],
            "normalized_root_scale": hdr["normalized_root_scale"],
            "additive": hdr["additive"],
            "curves": hdr["curves"],
            "skeleton_import": hdr["skeleton_import"],
            "notify_bp_refs": ["/Game/Blueprints/AnimNotifies/" + n for n in notifies],
            "stub_blueprints": notifies,
            "output_asset_name": out_name,
            "output_package": out_pkg,
            "pilot_batch": None,
        }
        extra_entries.append(entry)
        staged_report.append({"id": cid, "rel": rel, "bytes": len(data), "sha256": sha, "tier": tier,
                              "curves": hdr["curves"], "length_sec": entry["length_sec"], "frames": hdr["frames"],
                              "notifies": notifies})

    extra_manifest = {
        "schema": 1,
        "tool": "Stage/Animation/GaitStudio extra clips for MotionTransfer/ue_ik_retarget.py run_apply(manifest_path=...)",
        "engine": mt.get("engine"),
        "source_pack": mt.get("source_pack"),
        "target": json.loads(json.dumps(mt["target"])),
        "resident_script_allowlist": mt.get("resident_script_allowlist"),
        "extra_only": True,
        "usage": "install_extra_sources.py --apply, then ue_ik_retarget.run_apply(scope='all', target_mode='manny', only_ids=[...], manifest_path='Stage/Animation/GaitStudio/Selection/gait_extra_manifest.json', run_id='gs_extra_v1')",
        "clips": extra_entries,
        "support_assets": [],
        "existing_project_support_refs": mt.get("existing_project_support_refs", []),
        "excluded_dependencies": mt.get("excluded_dependencies", []),
        "runtime_plan": {
            "scope_default": "extra",
            "pilot_batch_size": 4,
            "pilot_clips": [e["id"] for e in extra_entries],
            "expansion_clips": [],
            "stub_blueprints": sorted(notify_union),
            "root_drift_policy": (mt.get("runtime_plan") or {}).get("root_drift_policy"),
            "extraction": (mt.get("runtime_plan") or {}).get("extraction"),
        },
        "totals": {
            "clips": len(extra_entries),
            "tier_a": sum(1 for e in extra_entries if e["tier"] == "A"),
            "tier_b": sum(1 for e in extra_entries if e["tier"] == "B"),
            "bytes": sum(e["bytes"] for e in extra_entries),
        },
    }

    # 2. Asset map: resolve every role candidate to the real MotionTransfer/extra output package.
    all_clips: Dict[str, Dict[str, Any]] = {}
    for c in mt["clips"]:
        all_clips[c["id"]] = {
            "clip_id": c["id"],
            "package": c["output_package"],
            "output_asset_name": c["output_asset_name"],
            "source": "motiontransfer",
            "tier": c["tier"],
            "pilot": bool(c.get("pilot")),
            "category": c.get("category"),
            "role": c.get("role"),
            "length_sec": c.get("length_sec"),
            "frames": c.get("frames"),
            "curves": c.get("curves", []),
            "root_motion_source": c.get("root_motion_source"),
            "in_scope_default": "pilot" if c.get("pilot") else "expansion",
        }
    for e, s in zip(extra_entries, staged_report):
        all_clips[e["id"]] = {
            "clip_id": e["id"],
            "package": e["output_package"],
            "output_asset_name": e["output_asset_name"],
            "source": "gaitstudio-extra",
            "tier": e["tier"],
            "pilot": True,
            "category": e["category"],
            "role": e["role"],
            "length_sec": e["length_sec"],
            "frames": e["frames"],
            "curves": e["curves"],
            "root_motion_source": e["root_motion_source"],
            "in_scope_default": "gaitstudio-extra",
        }
    roles_out: Dict[str, List[Dict[str, Any]]] = {}
    problems: List[str] = []
    for role, ids in ROLE_CANDIDATES.items():
        cands = []
        for order, cid in enumerate(ids):
            if cid not in all_clips:
                problems.append(f"role {role} names unknown clip {cid}")
                continue
            rec = json.loads(json.dumps(all_clips[cid]))
            rec["priority"] = order
            cands.append(rec)
        roles_out[role] = cands

    # Check straight-line / fallback coverage using real manifest tiers.
    required_roles = ["idle", "walk_f", "run_f", "sprint_f", "fall", "crouch_idle", "crouch_walk", "jump_start", "land"]
    coverage = {}
    for role in required_roles:
        cs = roles_out.get(role, [])
        coverage[role] = {
            "candidates": [c["clip_id"] for c in cs],
            "tier_a": [c["clip_id"] for c in cs if c["tier"] == "A"],
            "tier_b": [c["clip_id"] for c in cs if c["tier"] == "B"],
            "has_tier_a": any(c["tier"] == "A" for c in cs),
        }
        if not cs:
            problems.append(f"role {role} has no candidates")
    for role in ("idle", "walk_f", "run_f", "sprint_f", "fall", "crouch_idle", "crouch_walk"):
        if not coverage[role]["has_tier_a"]:
            problems.append(f"required ground role {role} has no Tier A guarantee")

    asset_map = {
        "schema": 1,
        "name": "ThreeBody GaitStudio (GASP UEFN -> SK_Mannequin -> ABP_Guard) role map",
        "source_abp_template": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed",
        "source_abp_template_class": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed.ABP_Unarmed_C",
        "source_blendspace_template": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/BS_Idle_Walk_Run",
        "target_skeleton": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin",
        "source_mesh": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SKM_Quinn_Simple",
        "source_mesh_fallback": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SKM_Manny_Simple",
        "output_dir": "/Game/Guard/GaitStudio",
        "output_assets": {
            "blendspace": "/Game/Guard/GaitStudio/BS_GuardGaitStand",
            "anim_blueprint": "/Game/Guard/GaitStudio/ABP_GuardGaitSource",
            "anim_blueprint_class": "/Game/Guard/GaitStudio/ABP_GuardGaitSource.ABP_GuardGaitSource_C",
        },
        "abp_override_plan": {
            "BS_Idle_Walk_Run": "BS_GuardGaitStand",
            "MM_Idle": "role:idle",
            "MM_Fall_Loop": "role:fall",
            "MM_Jump": "NOT overridden (auto-rule Jump->Fall expects 0.87s clip; GASP jump start is 2.83s)",
            "MM_Land": "NOT overridden (auto-rule Land->Locomotion expects 0.87s clip; GASP land is 3.83s)",
            "DefaultSlot": "inherited; used by native dynamic montages for crouch idle/walk and optional jump/land overlays",
            "CR_Mannequin_FootIK": "inherited; native FootIK ControlRig stays active on SK_Mannequin",
        },
        "blendspace": {
            "axes": [
                {"name": "Direction", "min": -180.0, "max": 180.0, "grid": 8, "snap": True},
                {"name": "Speed", "min": 0.0, "max": 900.0, "grid": 9, "snap": False},
            ],
            "speed_anchors": {"idle": 0.0, "walk": 230.0, "run": 435.0, "sprint": 810.0},
            "sample_rows": [
                {"speed": 0.0, "row": "idle", "samples": [
                    {"direction": d, "role": "idle"} for d in (-180.0, -135.0, -90.0, -45.0, 0.0, 45.0, 90.0, 135.0, 180.0)
                ]},
                {"speed": 230.0, "row": "walk", "samples": [
                    {"direction": -135.0, "role": "walk_bl", "fallback_role": "walk_f"},
                    {"direction": -45.0, "role": "walk_fl", "fallback_role": "walk_f"},
                    {"direction": 0.0, "role": "walk_f"},
                    {"direction": 45.0, "role": "walk_fr", "fallback_role": "walk_f"},
                    {"direction": 135.0, "role": "walk_br", "fallback_role": "walk_f"},
                    {"direction": -180.0, "role": "walk_b", "optional": True},
                    {"direction": 180.0, "role": "walk_b", "optional": True},
                ]},
                {"speed": 435.0, "row": "run", "samples": [
                    {"direction": -135.0, "role": "run_bl", "fallback_role": "run_f"},
                    {"direction": -45.0, "role": "run_fl", "fallback_role": "run_f"},
                    {"direction": 0.0, "role": "run_f"},
                    {"direction": 45.0, "role": "run_fr", "fallback_role": "run_f"},
                    {"direction": 135.0, "role": "run_br", "fallback_role": "run_f"},
                    {"direction": -180.0, "role": "run_b", "optional": True},
                    {"direction": 180.0, "role": "run_b", "optional": True},
                ]},
                {"speed": 810.0, "row": "sprint", "samples": [
                    {"direction": -45.0, "role": "sprint_fl", "fallback_role": "sprint_f"},
                    {"direction": 0.0, "role": "sprint_f"},
                    {"direction": 45.0, "role": "sprint_fr", "fallback_role": "sprint_f"},
                ]},
            ],
            "rate_scale_clamp": [0.75, 1.35],
            "default_natural_speeds_cm_s": {"idle": 0.0, "walk": 175.0, "run": 430.0, "sprint": 650.0, "crouch_walk": 185.0},
        },
        "roles": roles_out,
        "coverage": coverage,
        "extra_manifest": "Selection/gait_extra_manifest.json",
        "problems": problems,
    }

    extra_selection = {
        "schema": 1,
        "name": "GaitStudio extra source clips (staged from read-only GASP 5.9 cache)",
        "cache_content_root": str(CACHE_CONTENT),
        "output_root": "/Game/Guard/MotionTransfer/Anims",
        "naming": "MT_<source asset name> (identical to MotionTransfer)",
        "clips": [{**e, "sha256": sha256_bytes((STAGED / e["rel"]).read_bytes())} for e in EXTRA_CLIPS],
        "totals": extra_manifest["totals"],
    }

    write_json(SELECTION / "gait_asset_map.json", asset_map)
    write_json(SELECTION / "gait_extra_manifest.json", extra_manifest)
    write_json(SELECTION / "gait_extra_selection.json", extra_selection)
    known = set((mt.get("runtime_plan") or {}).get("stub_blueprints") or [])
    sel_report = {
        "ok": not problems,
        "problems": problems,
        "motiontransfer_manifest_sha256": sha256_bytes(MT_MANIFEST.read_bytes()),
        "motiontransfer_clips": len(mt["clips"]),
        "extra_clips": len(extra_entries),
        "extra_tier_a": sum(1 for e in extra_entries if e["tier"] == "A"),
        "extra_tier_b": sum(1 for e in extra_entries if e["tier"] == "B"),
        "extra_staged_bytes": sum(e["bytes"] for e in extra_entries),
        "notify_stub_union": sorted(notify_union),
        "notify_union_covered_by_motiontransfer_plan": notify_union.issubset(known),
        "coverage": coverage,
        "extra_staged": staged_report,
        "roles": {r: [c["clip_id"] for c in cs] for r, cs in roles_out.items()},
    }
    write_json(REPORTS / "selection_report.json", sel_report)
    print(json.dumps({k: sel_report[k] for k in ("ok", "problems", "extra_clips", "extra_tier_a", "extra_tier_b",
                                                 "extra_staged_bytes", "notify_union_covered_by_motiontransfer_plan")},
                     ensure_ascii=False, indent=2))
    return 0 if not problems else 2


if __name__ == "__main__":
    raise SystemExit(main())
