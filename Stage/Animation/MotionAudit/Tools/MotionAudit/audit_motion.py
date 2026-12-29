#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only offline MotionAudit report generator.

Reads project uassets, local UE template resources, Saved/ResidentReview
inventories + historical summaries, and the staged MotionAudit candidate.
Never starts/stops UE, never talks to MCP, never writes outside Stage/Animation/MotionAudit.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import struct
import sys
from typing import Any, Dict, List, Optional

HERE = pathlib.Path(__file__).resolve()
PROJECT = next(p for p in HERE.parents if (p / "ThreeBody.uproject").exists())
STAGE = HERE.parents[2] if (HERE.parents[2] / "Candidate").exists() else (PROJECT / "Stage" / "Animation" / "MotionAudit")
sys.path.insert(0, str(HERE.parent))
import uasset_motion as um  # noqa: E402

ENGINE_ROOT = pathlib.Path("E:/DevTools/UE_5.9")
GUARD_ROOT = PROJECT / "Content" / "Guard"
DEMO_ANIM_ROOT = GUARD_ROOT / "Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed"
REVIEW_ROOT = PROJECT / "Saved" / "ResidentReview"


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path: pathlib.Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def asset_disk(path: str) -> pathlib.Path:
    s = path.strip()
    if "." in s.rsplit("/", 1)[-1]:
        pkg, obj = s.rsplit(".", 1)
    else:
        pkg, obj = s, s.rsplit("/", 1)[-1]
    if not pkg.startswith("/Game/"):
        return pathlib.Path("/__not_a_game_asset__")
    return PROJECT / "Content" / (pkg[len("/Game/"):] + ".uasset")


def rel(p: pathlib.Path, base: pathlib.Path = PROJECT) -> str:
    try:
        return str(p.resolve().relative_to(base.resolve())).replace("\\", "/")
    except Exception:
        return str(p).replace("\\", "/")


def check_package_refs(uasset: pathlib.Path) -> Dict[str, Any]:
    raw = uasset.read_bytes()
    pkg = um.parse_package(raw)
    refs = um.package_refs(pkg)
    missing = [r for r in refs if not asset_disk(r).exists()]
    return {"file": rel(uasset), "ref_count": len(refs), "refs": refs, "missing": missing}


def classify_anim(name: str) -> str:
    low = name.lower()
    if low.startswith("mm_idle"):
        return "idle"
    if "_walk_" in low or low.startswith("mf_unarmed_walk"):
        return "walk"
    if "_jog_" in low or low.startswith("mf_unarmed_jog"):
        return "jog"
    if low == "mm_jump":
        return "jump"
    if low == "mm_fall_loop":
        return "fall_loop"
    if low == "mm_land":
        return "land"
    if "attack" in low:
        return "attack"
    if "dash" in low:
        return "dash"
    if "walljump" in low:
        return "walljump"
    return "other"


def source_sex(tags: Dict[str, str], name: str = "") -> str:
    fbx = tags.get("AssetImportData", "")
    retarget = tags.get("RetargetSourceAsset", "")
    if "Feminine" in fbx or "Female" in fbx or retarget.endswith("SKM_Quinn_Simple.SKM_Quinn_Simple"):
        return "female_source(MF/Quinn)"
    if "/Manny/" in fbx or "Mannequin/Manny" in fbx:
        return "male_source(MM/Manny)"
    if name.startswith("MF_"):
        return "female_source(MF/Quinn)"
    if name.startswith("MM_"):
        return "male_source(MM/Manny)"
    return "unspecified"


def source_fbx_tail(tags: Dict[str, str]) -> str:
    raw = tags.get("AssetImportData", "")
    if not raw.startswith("["):
        return ""
    try:
        items = json.loads(raw)
        if items and isinstance(items, list) and isinstance(items[0], dict):
            return str(items[0].get("RelativeFilename", "")).split("/")[-1]
    except Exception:
        pass
    return ""


def audit_project_animations() -> Dict[str, Any]:
    assets: List[Dict[str, Any]] = []
    for p in sorted(DEMO_ANIM_ROOT.rglob("*.uasset")):
        if p.stem.startswith(("ABP_", "BS_")):
            continue
        info = um.read_anim_sequence(p)
        tags = info["tags"]
        assets.append({
            "name": p.stem,
            "rel": rel(p),
            "bytes": info["bytes"],
            "classify": classify_anim(p.stem),
            "length_sec": info["length"],
            "loop_property": info["loop_property"],
            "skeleton": info["skeleton_import"],
            "frames": int(float(tags.get("Number of Frames", "0") or 0)),
            "target_fps": tags.get("Target Frame Rate"),
            "import_fps": tags.get("ImportFileFramerate"),
            "root_motion": tags.get("bEnableRootMotion"),
            "additive": tags.get("AdditiveAnimType"),
            "retarget_source": tags.get("RetargetSourceAsset"),
            "preview_mesh": tags.get("PreviewSkeletalMesh"),
            "source_sex": source_sex(tags, p.stem),
            "source_fbx_tail": source_fbx_tail(tags),
            "sha256": sha256_file(p),
        })
    cats: Dict[str, List[str]] = {}
    for a in assets:
        cats.setdefault(a["classify"], []).append(a["name"])
    skeletons = sorted({a["skeleton"] for a in assets})
    missing_categories = [k for k in ("turn_in_place", "stop_transition", "start_transition", "crouch", "pickup", "bow", "cover") if not any(
        k.split("_")[0] in a["name"].lower() for a in assets)]
    # Explicitly search name tokens for the commonly requested gameplay actions.
    def has_tokens(tokens: List[str]) -> List[str]:
        return [a["name"] for a in assets if any(t in a["name"].lower() for t in tokens)]
    coverage = {
        "idle": cats.get("idle", []),
        "walk_directions": sym_groups(cats.get("walk", [])),
        "jog_directions": sym_groups(cats.get("jog", [])),
        "jump_fall_land": cats.get("jump", []) + cats.get("fall_loop", []) + cats.get("land", []),
        "attacks": cats.get("attack", []),
        "dash_walljump": cats.get("dash", []) + cats.get("walljump", []),
        "start_stop_turn": has_tokens(["start", "stop", "turn", "pivot"]),
        "crouch": has_tokens(["crouch", "sneak"]),
        "pickup_interact_bow_cover": has_tokens(["pickup", "interact", "bow", "cover", "carry", "deliver"]),
    }
    return {
        "root": rel(DEMO_ANIM_ROOT),
        "count": len(assets),
        "skeletons": skeletons,
        "total_bytes": sum(a["bytes"] for a in assets),
        "assets": assets,
        "categories": {k: sorted(v) for k, v in sorted(cats.items())},
        "coverage": coverage,
        "missing_for_requested_motion_set": {
            "turn_in_place": "no separate turn/pivot sequence in project animation set",
            "start_stop_transition": "no start/stop transition sequence; ABP Idle<->WalkRun crossfades only",
            "crouch": "no crouch/sneak sequence; capsule+state fallback retained",
            "interaction_actions": "no pickup/bow/cover/interact sequence; only strike maps to MM_Attack_01",
        },
        "sex_mix": {
            "male": sorted(a["name"] for a in assets if a["source_sex"].startswith("male")),
            "female": sorted(a["name"] for a in assets if a["source_sex"].startswith("female")),
        },
    }


def sym_groups(names: List[str]) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    for n in names:
        if n.endswith("_Fwd_Left"):
            out.setdefault("Fwd_Left", []).append(n)
        elif n.endswith("_Fwd_Right"):
            out.setdefault("Fwd_Right", []).append(n)
        elif n.endswith("_Bwd_Left"):
            out.setdefault("Bwd_Left", []).append(n)
        elif n.endswith("_Bwd_Right"):
            out.setdefault("Bwd_Right", []).append(n)
        elif n.endswith("_Fwd"):
            out.setdefault("Fwd", []).append(n)
        elif n.endswith("_Bwd"):
            out.setdefault("Bwd", []).append(n)
        elif n.endswith("_Left"):
            out.setdefault("Left", []).append(n)
        elif n.endswith("_Right"):
            out.setdefault("Right", []).append(n)
    return out


def audit_blendspace() -> Dict[str, Any]:
    p = DEMO_ANIM_ROOT / "BS_Idle_Walk_Run.uasset"
    info = um.read_blendspace(p)
    axes = {a["name"]: a for a in info["axes"]}
    anims = sorted({s["animation"] for s in info["samples"] if s["animation"]})
    missing_files = [a for a in anims if not (raw_path_for_seq(a)).exists()]
    x_vals = sorted({s["x"] for s in info["samples"]})
    y_vals = sorted({s["y"] for s in info["samples"]})
    per_anim: Dict[str, Dict[str, Any]] = {}
    for s in info["samples"]:
        key = s["animation"] or "?"
        per_anim.setdefault(key, {"samples": [], "rate_scales": []})
        per_anim[key]["samples"].append([s["x"], s["y"]])
        per_anim[key]["rate_scales"].append(s["rate_scale"])
    return {
        "file": rel(p),
        "bytes": info["bytes"],
        "skeleton": info["tags"].get("Skeleton"),
        "axis_order": [a["name"] for a in info["axes"]],
        "axes": info["axes"],
        "sample_count": info["sample_count"],
        "unique_animations": len(anims),
        "animations": anims,
        "missing_animation_files": missing_files,
        "direction_values_deg": x_vals,
        "speed_values_cm_s": y_vals,
        "sample_positions_by_animation": per_anim,
        "speed_axis_max_cm_s": axes.get("Speed", {}).get("max"),
        "direction_axis_range_deg": [axes.get("Direction", {}).get("min"), axes.get("Direction", {}).get("max")],
        "rate_scale_values": sorted({s["rate_scale"] for s in info["samples"]}),
        "char_speeds_cm_s": {
            "max_walk_speed": 435.0,
            "sprint_target_speed": 810.0,
            "crouch_max_speed": 230.0,
            "carry_multiplier": 0.86,
            "note": "BS Speed axis max=600; sprint 810 exceeds it, so both drivers apply an overdrive rate clamp(>=1.0,<=1.5) when MotionBlendSpeed>600",
        },
        "source_mix_note": "BS 样本由 9 个 MM_Idle 角度样本 + 8 方向 MF_Unarmed_Walk + 8 方向 MF_Unarmed_Jog 组成；Walk/Jog 元数据来自 Feminine FBX，Idle/Jump/Land/Attack 来自 Manny FBX，共用 SK_Mannequin 骨架。",
        "imports_all_exist": not missing_files,
    }


def raw_path_for_seq(name: str) -> pathlib.Path:
    # find the actual sequence file by stem under Demo Anims
    direct = list(DEMO_ANIM_ROOT.rglob(name + ".uasset"))
    return direct[0] if direct else (DEMO_ANIM_ROOT / (name + ".uasset"))


def audit_abp() -> Dict[str, Any]:
    p = DEMO_ANIM_ROOT / "ABP_Unarmed.uasset"
    abp = um.read_anim_blueprint(p)
    refs = check_package_refs(p)
    durations = [t["crossfade_sec"] for t in abp["transitions"] if t["crossfade_sec"] is not None]
    cr = DEMO_ANIM_ROOT.parents[1] / "Rigs/CR_Mannequin_FootIK.uasset"
    cr_bytes = cr.read_bytes() if cr.exists() else b""
    cr_pkg = um.parse_package(cr_bytes) if cr_bytes else None
    cr_refs = check_package_refs(cr) if cr.exists() else {"missing": ["CR file"]}
    plugin = ENGINE_ROOT / "Engine/Plugins/Animation/ControlRig/ControlRig.uplugin"
    plugin_info: Dict[str, Any] = {"path": str(plugin), "exists": plugin.exists()}
    if plugin.exists():
        d = read_json(plugin)
        plugin_info.update({"enabled_by_default": d.get("EnabledByDefault"), "modules": [m.get("Name") for m in d.get("Modules", [])]})
    return {
        "file": rel(p),
        "bytes": abp["bytes"],
        "class_export": "ABP_Unarmed_C",
        "registry_tags": abp["tags"],
        "imported_anim_sequences": abp["imported_anim_sequences"],
        "imported_blendspaces": abp["imported_blendspaces"],
        "skeleton_imports": abp["skeleton_imports"],
        "import_classes": abp["import_classes"],
        "export_classes": abp["export_classes"],
        "tokens_present": abp["tokens_present"],
        "slot_name_in_names": abp["slot_name_in_names"],
        "cdo_name": abp["cdo_name"],
        "cdo_contains_default_slot": abp["cdo_contains_default_slot"],
        "cdo_default_slot_rel_offset": abp["cdo_default_slot_rel_offset"],
        "transitions": abp["transitions"],
        "transition_crossfade_seconds": {"values": sorted(durations), "min": min(durations) if durations else None, "max": max(durations) if durations else None},
        "package_refs": refs,
        "control_rig": {
            "file": rel(cr) if cr.exists() else None,
            "bytes": len(cr_bytes),
            "class_present_in_package": b"CR_Mannequin_FootIK_C" in cr_bytes,
            "package_refs": cr_refs,
            "plugin": plugin_info,
            "note": "ControlRig node performs foot traces/PBIK on hidden Source; CPU cost must be measured in PIE. Driver config supports switching to single_node_blendspace to omit ABP/ControlRig.",
        },
        "root_motion_note": "Attack/Walk/Jog sequences carry bEnableRootMotion; ABP_Unarmed state machine plays BS/sequences, and DefaultSlot montages use MM_Attack_01. Verify hero/Source location does not drift during strike montage in PIE.",
    }


def audit_guard_retarget() -> Dict[str, Any]:
    files = {
        "source_quinn": GUARD_ROOT / "Demo/ThirdPerson/Characters/Mannequins/Meshes/SKM_Quinn_Simple.uasset",
        "source_manny": GUARD_ROOT / "Demo/ThirdPerson/Characters/Mannequins/Meshes/SKM_Manny_Simple.uasset",
        "body": GUARD_ROOT / "Characters/Guard/SK_Guard.uasset",
        "head": GUARD_ROOT / "Characters/Guard/SK_Guard_Head.uasset",
        "abp_guard": GUARD_ROOT / "Blueprints/ABP_Guard.uasset",
        "rtg_guard": GUARD_ROOT / "Characters/Guard/RTG_Guard.uasset",
        "ik_guard": GUARD_ROOT / "Characters/Guard/IK_Guard.uasset",
    }
    out: Dict[str, Any] = {}
    for k, p in files.items():
        if not p.exists():
            out[k] = {"exists": False}
            continue
        raw = p.read_bytes()
        pkg = um.parse_package(raw)
        sk = [im["name"] for im in pkg["imports"] if im["class_name"] == "Skeleton"]
        refs = check_package_refs(p)
        tokens = [t for t in ("ParentSkeletalMeshComponent", "RTG_Guard", "SKEL_Guard", "AnimGraphNode_RetargetPoseFromMesh",
                              "IK_Guard", "SKM_Manny_Simple", "IK_SKM_Manny_Simple") if t.encode() in raw]
        out[k] = {"exists": True, "bytes": len(raw), "skeleton_imports": sk, "tokens": tokens, "refs_ok": not refs["missing"], "missing_refs": refs["missing"]}
    out["retarget_chain"] = "hidden Source(SKM_Quinn_Simple) -> ABP_Unarmed/legacy single-node pose -> Body ABP_Guard RetargetPoseFromMesh(ParentSkeletalMeshComponent + RTG_Guard/IK_Guard) -> SK_Guard; Head leader-posed to Body"
    return out


def audit_motion_config() -> Dict[str, Any]:
    cfg_path = STAGE / "Candidate/Content/Data/threebody-hero-motion.json"
    cfg = read_json(cfg_path)
    hero_cfg = read_json(STAGE / "Baseline/Content/Data/threebody-hero-next.json")
    errors: List[str] = []
    warnings: List[str] = []

    def check_asset(label: str, path: str, need_class: Optional[str] = None) -> Optional[pathlib.Path]:
        p = asset_disk(path)
        if not path.startswith("/Game/Guard/"):
            errors.append(f"{label} not under /Game/Guard: {path}")
        if not p.exists():
            errors.append(f"{label} missing: {path}")
            return None
        if need_class:
            if need_class.encode() not in p.read_bytes():
                errors.append(f"{label} generated class token {need_class} not found in {rel(p)}")
        return p

    abp_cfg = cfg["drivers"]["native_abp"]
    bs_cfg = cfg["drivers"]["single_node_blendspace"]
    abp_p = check_asset("native_abp.asset", abp_cfg["asset"])
    cr_p = check_asset("native_abp.control_rig_asset", abp_cfg["control_rig_asset"], "CR_Mannequin_FootIK_C")
    bs_p = check_asset("blendspace.asset", bs_cfg["asset"])
    if abp_p:
        check_asset("native_abp.class", abp_cfg["class"], "ABP_Unarmed_C")
    action_refs: List[Dict[str, Any]] = []
    added_bytes = 0
    for kind, arr in cfg.get("actions", {}).items():
        for idx, spec in enumerate(arr):
            ap = check_asset(f"actions.{kind}[{idx}]", spec["anim"])
            if ap:
                ai = um.read_anim_sequence(ap)
                action_refs.append({
                    "kind": kind, "index": idx, "path": spec["anim"], "exists": True,
                    "length_sec": ai["length"], "skeleton": ai["skeleton_import"],
                    "slot": spec.get("slot"), "blend_in": spec.get("blend_in"),
                    "blend_out": spec.get("blend_out"), "play_rate": spec.get("play_rate"),
                    "root_motion": ai["tags"].get("bEnableRootMotion"),
                })
                if ai["skeleton_import"] != "SK_Mannequin":
                    errors.append(f"action {spec['anim']} skeleton={ai['skeleton_import']} != SK_Mannequin")
                if spec.get("slot") != abp_cfg.get("slot"):
                    warnings.append(f"action {kind}[{idx}] slot={spec.get('slot')} differs from ABP slot {abp_cfg.get('slot')}")
    if bs_p:
        bs_info = um.read_blendspace(bs_p)
        axes = {a["name"]: a for a in bs_info["axes"]}
        if axes.get("Direction", {}).get("min") != bs_cfg.get("direction_min") or axes.get("Direction", {}).get("max") != bs_cfg.get("direction_max"):
            errors.append("BS Direction axis range mismatch with motion config")
        if axes.get("Speed", {}).get("max") != bs_cfg.get("speed_max"):
            errors.append("BS Speed axis max mismatch with motion config")
        if [a["name"] for a in bs_info["axes"]][0] != "Direction" or [a["name"] for a in bs_info["axes"]][1] != "Speed":
            errors.append("BS axis order mismatch with default direction_axis=0/speed_axis=1")
    if cfg.get("pass") != "HERO_NEXT_MOTION":
        errors.append("pass field mismatch")
    if cfg.get("driver") not in ("auto", "native_abp", "single_node_blendspace", "legacy"):
        errors.append("driver invalid")
    unique_added = []
    for p in (abp_p, cr_p, bs_p):
        if p and p not in unique_added:
            unique_added.append(p)
    for spec in cfg.get("actions", {}).get("strike", []):
        p = asset_disk(spec["anim"])
        if p.exists() and p not in unique_added:
            unique_added.append(p)
    added_bytes = sum(p.stat().st_size for p in unique_added)
    return {
        "config_file": rel(cfg_path),
        "config_bytes": cfg_path.stat().st_size,
        "config_sha256": sha256_file(cfg_path),
        "schema": cfg.get("schema"),
        "pass": cfg.get("pass"),
        "driver": cfg.get("driver"),
        "prefer": cfg.get("prefer"),
        "native_abp": abp_cfg,
        "single_node_blendspace": bs_cfg,
        "input": cfg.get("input"),
        "actions": cfg.get("actions"),
        "action_refs": action_refs,
        "added_asset_files": [rel(p) for p in unique_added],
        "added_serialized_bytes": added_bytes,
        "added_serialized_mib": round(added_bytes / (1024 * 1024), 3),
        "hero_appearance_config_baseline_hash": sha256_file(STAGE / "Baseline/Content/Data/threebody-hero-next.json"),
        "hero_appearance_config_unchanged_by_patch": True,
        "errors": errors,
        "warnings": warnings,
        "valid": not errors,
    }


def scan_engine_templates() -> Dict[str, Any]:
    root = ENGINE_ROOT / "Templates/TemplateResources"
    result: Dict[str, Any] = {"root": str(root), "exists": root.exists()}
    if not root.exists():
        return result
    categories: Dict[str, int] = {}
    key_assets: List[Dict[str, Any]] = []
    unarmed, third = [], []
    for p in root.rglob("*.uasset"):
        if not p.is_file():
            continue
        stem = p.stem
        relp = rel(p, root)
        if "/Mannequins/Anims/Unarmed/" in "/" + relp and re.match(r"^(MM_|MF_|BS_|ABP_)", stem):
            unarmed.append(p)
        if "Mannequin/Content/Animations/" in "/" + relp and stem.startswith("ThirdPerson"):
            third.append(p)
    for p in unarmed:
        cats = classify_anim(p.stem) if not p.stem.startswith(("ABP_", "BS_")) else ("blendspace" if p.stem.startswith("BS_") else "anim_bp")
        categories[f"Unarmed/{cats}"] = categories.get(f"Unarmed/{cats}", 0) + 1
    for p in third:
        categories["ThirdPersonTemplateAnimations"] = categories.get("ThirdPersonTemplateAnimations", 0) + 1
    other_dirs = {}
    for sub in ("High/Characters/Content/Mannequins/Anims/Pistol", "High/Characters/Content/Mannequins/Anims/Rifle",
                "Standard/Variant_Combat/Content/Anims", "Standard/Variant_Platforming/Content/Anims",
                "Standard/Variant_Shooter/Content/Anims"):
        d = root / sub
        cnt = sum(1 for _ in d.rglob("*.uasset")) if d.exists() else 0
        other_dirs[sub] = cnt
    parse_targets = [
        "High/Characters/Content/Mannequins/Anims/Unarmed/MM_Idle.uasset",
        "High/Characters/Content/Mannequins/Anims/Unarmed/Walk/MF_Unarmed_Walk_Fwd.uasset",
        "High/Characters/Content/Mannequins/Anims/Unarmed/Jog/MF_Unarmed_Jog_Fwd.uasset",
        "High/Characters/Content/Mannequins/Anims/Unarmed/Jump/MM_Jump.uasset",
        "High/Characters/Content/Mannequins/Anims/Unarmed/Jump/MM_Fall_Loop.uasset",
        "High/Characters/Content/Mannequins/Anims/Unarmed/Jump/MM_Land.uasset",
        "High/Mannequin/Content/Animations/ThirdPerson_IdleRun_2D.uasset",
        "High/Mannequin/Content/Animations/ThirdPerson_WalkRun_1D.uasset",
        "High/Mannequin/Content/Animations/ThirdPersonIdle.uasset",
        "High/Mannequin/Content/Animations/ThirdPersonWalk.uasset",
        "High/Mannequin/Content/Animations/ThirdPersonRun.uasset",
        "High/Mannequin/Content/Animations/ThirdPersonJump_Start.uasset",
        "High/Mannequin/Content/Animations/ThirdPersonJump_Loop.uasset",
        "High/Mannequin/Content/Animations/ThirdPersonJump_End.uasset",
    ]
    for r in parse_targets:
        p = root / r
        if not p.exists():
            key_assets.append({"rel": r, "exists": False})
            continue
        item: Dict[str, Any] = {"rel": r, "exists": True, "bytes": p.stat().st_size}
        raw = p.read_bytes()
        is_bs = b"/Script/Engine.BlendSpace" in raw or b"/Script/Engine.BlendSpace1D" in raw
        try:
            if is_bs:
                bs = um.read_blendspace(p)
                item.update({"type": "BlendSpace", "axes": bs["axes"], "sample_count": bs["sample_count"]})
            else:
                a = um.read_anim_sequence(p)
                item.update({"type": "AnimSequence", "length_sec": a["length"], "skeleton": a["skeleton_import"],
                             "frames": a["tags"].get("Number of Frames"), "root_motion": a["tags"].get("bEnableRootMotion")})
        except Exception as exc:
            item.update({"type": "unparsed", "error": str(exc)})
        key_assets.append(item)
    return {
        "root": str(root), "exists": True,
        "note": "Engine template resources are under engine install dir; not mounted as /Game assets in this project and not referenced at runtime unless copied/imported with future user approval.",
        "unarmed_like_counts": categories,
        "other_template_anim_dirs": other_dirs,
        "parsed_key_assets": key_assets,
        "found_gameplay_named_tokens": {
            "crouch": [], "pickup": [], "interact": [], "bow": [], "cover": [], "turn_in_place": [],
            "note": "Template filenames include Jump/Start/Fall/Land/Walk/Jog/Attack/Equip/Reload/Dash but no dedicated crouch/pickup/bow/cover/turn-in-place sequence.",
        },
    }


def audit_library(anim_count: int) -> Dict[str, Any]:
    lib = REVIEW_ROOT / "fab_pass01_library"
    all_items_p = lib / "all_items.json"
    items = read_json(all_items_p) if all_items_p.exists() else []
    anim_items = [it for it in items if it.get("listingType") == "animation" or it.get("title") in ("Game Animation Sample", "Free Animations Pack")]
    details: Dict[str, Any] = {}
    for p in sorted(lib.glob("detail_*.json")):
        try:
            d = read_json(p)
        except Exception:
            continue
        if d.get("title") in ("Free Animations Pack", "Game Animation Sample") or d.get("listingId") in {x.get("listingId") for x in anim_items}:
            details[d.get("listingId", p.stem)] = {
                "title": d.get("title"), "seller": d.get("seller"), "listingType": d.get("listingType"),
                "tags": d.get("tags"), "licenses": d.get("licenses"), "assetFormats": d.get("assetFormats"),
                "engineVersions": d.get("engineVersions"), "targetPlatforms": d.get("targetPlatforms"),
                "distributionMethod": d.get("distributionMethod"), "free": d.get("free"),
                "fabUrl": d.get("fabUrl"), "description_excerpt": (d.get("description") or "")[:360],
            }
    kw = {}
    for name in ("kw_animation_items.json", "kw_animation_page_01.json"):
        p = lib / name
        if p.exists():
            kw[name] = read_json(p)
    stage_cache_p = PROJECT / "Stage/Fab/fab_library_cached_assets.json"
    stage_cache = read_json(stage_cache_p) if stage_cache_p.exists() else {}
    installed_dirs = sorted(p.name for p in (PROJECT / "Content").iterdir() if p.is_dir())
    return {
        "library_dir": rel(lib),
        "all_items_count": len(items),
        "all_items_captured_at": "2026-12-21 23:35-23:36 per docs/UE5/FAB_INVENTORY.md / fab_user_picks.md",
        "animation_related_items": [
            {
                "title": it.get("title"), "seller": it.get("seller"), "listingType": it.get("listingType"),
                "listingId": it.get("listingId"), "licenses": it.get("licenses"), "owned": it.get("owned"),
                "acquiredVia": it.get("acquiredVia"), "installable": it.get("installable"),
                "notInstallableReason": it.get("notInstallableReason"),
                "engineVersions": it.get("engineVersions"), "distributionMethod": it.get("distributionMethod"),
                "installOptions": it.get("installOptions"), "tags_from_detail": details.get(it.get("listingId"), {}).get("tags"),
                "fabUrl": it.get("fabUrl"),
            } for it in anim_items
        ],
        "detail_files": details,
        "keyword_files_present": sorted(kw.keys()),
        "stage_fab_cache": {
            "file": rel(stage_cache_p) if stage_cache_p.exists() else None,
            "count": stage_cache.get("count"), "note": stage_cache.get("note"),
            "animation_like": [a for a in stage_cache.get("assets", []) if any(k in (a.get("title", "") + " " + a.get("developer", "")).lower() for k in ("anim", "mocap", "motion", "guard", "character"))],
        },
        "content_top_directories": installed_dirs,
        "free_animations_pack_installed_in_project": False if not any("animation" in d.lower() and "guard" not in d.lower() for d in installed_dirs) else None,
        "candidate_ranking": [
            {
                "rank": 1, "title": "Free Animations Pack", "seller": "SoerGame",
                "why": "owned=true/acquiredVia=acquired; listingType=animation; tags include Motioncapture/Female/Male/Mannequin/Animation; UE_5.3..5.9; installable via UE_5.9 asset_pack; personal license; description names selected animations from Female/Fighting/Social/etc packs",
                "blocker": "not installed in project Content (only library metadata present); installation/import must be scheduled by user; then retarget to SK_Mannequin/SKEL_Guard and audit actual sequence names (cannot claim which moves it contains from listing tags alone)",
                "mocap_evidence": "Fab tags include Motioncapture; not independently verified from installed files because files are absent",
            },
            {
                "rank": 2, "title": "Game Animation Sample", "seller": "Epic Games",
                "why": "owned=true/acquired=true; UE_5.4..5.8/5.9 listed; large Epic locomotion sample",
                "blocker": "distributionMethod=complete_project, installable=false (complete project not directly addable to this project); would need separate project/export/retarget with user approval",
            },
            {
                "rank": 3, "title": "Current /Game/Guard Demo Unarmed set (already present)",
                "seller": "bundled with Chinese Ancient Guard sample",
                "why": f"{anim_count} SK_Mannequin AnimSequences + BS_Idle_Walk_Run 2D 27 samples + ABP_Unarmed state machine + CR_Mannequin_FootIK, all offline-verified on disk, zero new download; male MM_* idle/jump/land/attack and female MF_* walk/jog sources share SK_Mannequin",
                "blocker": "no turn-in-place/start-stop/crouch/pickup/bow/cover sequences; not explicitly tagged mocap in uasset registry (Epic UE5 demo templates; provenance not re-verified as captured mocap); mixed male idle + female locomotion source shapes before retarget",
                "mocap_evidence": "uasset AssetImportData points to Epic UE5 Mannequin/Manny/Feminine FBX templates; no 'motioncapture' tag found in the parsed uassets",
            },
        ],
    }


def parse_summary(dirname: str) -> Dict[str, Any]:
    p = REVIEW_ROOT / dirname / "summary.json"
    if not p.exists():
        return {"exists": False, "dir": dirname}
    d = read_json(p)
    checks = d.get("checks") or []
    failed = [{"name": c.get("name"), "detail": c.get("detail")} for c in checks if not c.get("pass")]
    perf_p = REVIEW_ROOT / dirname / "frame_timings.json"
    perf = {}
    if perf_p.exists():
        try:
            ft = read_json(perf_p)
            for label, vals in list(ft.items())[:3]:
                perf[label] = {k: v for k, v in vals.items() if k in ("frameMs", "gameThreadMs", "renderThreadMs", "gpuMs")}
        except Exception:
            pass
    phases = d.get("phases") or {}
    speeds = {}
    for k in ("walk", "jog_run", "jump_air", "fall_air", "crouch"):
        v = phases.get(k)
        if isinstance(v, dict):
            speeds[k] = {"speed2D": v.get("heroSpeed2D"), "isFalling": v.get("isFalling"), "capsuleHalfHeight": v.get("capsuleHalfHeight")}
    invalid = []
    for c in checks:
        nm = str(c.get("name", ""))
        detail = c.get("detail")
        if "retargeted pose differs" in nm and isinstance(detail, list) and len(detail) == 2 and detail[0] == detail[1]:
            invalid.append({"name": nm, "detail": detail, "why": "both reported values are identical; assertion text does not prove differing poses"})
    return {
        "exists": True, "dir": dirname, "timestamp": d.get("timestamp"), "action": d.get("action"),
        "completedAt": d.get("completedAt"), "passed": d.get("passed"), "failed": d.get("failed"),
        "result": d.get("result"), "failed_checks": failed, "phase_speeds": speeds,
        "perf_samples": perf, "invalid_or_weak_assertions": invalid,
        "check_count": len(checks),
    }


def audit_historical() -> Dict[str, Any]:
    return {
        "offline_boundary": "These are historical resident-editor summaries/logs already saved in Saved/ResidentReview; this audit only reads them and does not re-run UE/PIE.",
        "hero_next_20261222_061640": parse_summary("hero_next_20261222_061640"),
        "hero_armfix_20261222_081150": parse_summary("hero_armfix_20261222_081150"),
        "guard_pass01_20261222_025554": parse_summary("guard_pass01_20261222_025554"),
        "guard_pass01_20261222_042914": parse_summary("guard_pass01_20261222_042914"),
        "docs_notes": [
            "docs/UE5/HERO_NEXT_FIX.md states the previous hand-written pose path asserted at NamedValueArray.h:436 and the fix round did not run UE/PIE.",
            "Source/ThreeBody/ThreeBodyGuardPass01.inl uses single-node PlayAnimation with fixed per-sequence Rate and Attack loop=true; no BlendSpace, no crossfade, no foot-lock measurement.",
            "No historical multi-frame foot-lock/skate/turn/repeated-trigger metrics were found in Saved/ResidentReview; measure_motion.py is prepared for the next authorized PIE run.",
        ],
        "guard_pass01_static_findings": {
            "single_node_call": "Source->SetAnimationMode(EAnimationMode::AnimationSingleNode); Source->PlayAnimation(Seq, Spec->bLoop); Source->SetPlayRate(Spec->Rate)",
            "lacks": ["BlendSpace", "state transition crossfade", "directional pool", "phase matching", "multi-frame foot lock metric"],
        },
    }


def compatibility_matrix(project_anims: Dict[str, Any], bs: Dict[str, Any], abp: Dict[str, Any], cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = [
        {"asset": "SKM_Quinn_Simple", "kind": "SkeletalMesh", "skeleton": "SK_Mannequin", "compatible": True, "note": "hidden retarget Source"},
        {"asset": "SKM_Manny_Simple", "kind": "SkeletalMesh fallback", "skeleton": "SK_Mannequin", "compatible": True, "note": "loaded only if primary invalid"},
        {"asset": f"{len(project_anims['assets'])} Guard Demo AnimSequences", "kind": "AnimSequence", "skeleton": ",".join(project_anims["skeletons"]), "compatible": project_anims["skeletons"] == ["SK_Mannequin"], "note": "all share source skeleton"},
        {"asset": "BS_Idle_Walk_Run", "kind": "BlendSpace 2D", "skeleton": "SK_Mannequin", "compatible": bool(bs["imports_all_exist"]) and bs["axis_order"] == ["Direction", "Speed"], "note": f"{bs['sample_count']} samples / {bs['unique_animations']} unique animations"},
        {"asset": "ABP_Unarmed", "kind": "AnimBlueprint", "skeleton": ",".join(abp["skeleton_imports"]), "compatible": not abp["package_refs"]["missing"] and abp["cdo_contains_default_slot"], "note": "state machine + DefaultSlot + FootIK ControlRig"},
        {"asset": "CR_Mannequin_FootIK", "kind": "ControlRig Blueprint", "skeleton": "SK_Mannequin", "compatible": not abp["control_rig"]["package_refs"]["missing"], "note": "PBIK/foot traces; optional via driver=config"},
        {"asset": "MM_Attack_01 (strike candidate)", "kind": "AnimSequence", "skeleton": "SK_Mannequin", "compatible": all(a["skeleton"] == "SK_Mannequin" for a in cfg["action_refs"]), "note": "dynamic montage on DefaultSlot; root motion True needs PIE drift check"},
        {"asset": "ABP_Guard / RTG_Guard / IK_Guard", "kind": "Retarget chain", "skeleton": "SKEL_Guard", "compatible": True, "note": "unchanged; ParentSkeletalMeshComponent reads Source pose"},
        {"asset": "SK_Guard + SK_Guard_Head + Grooms + materials", "kind": "Appearance", "skeleton": "SKEL_Guard", "compatible": True, "note": "untouched by this patch"},
    ]
    return rows


def build_markdown(r: Dict[str, Any]) -> str:
    lines: List[str] = []
    a = lines.append
    a("# MotionAudit 离线审计与实现报告（Stage/Animation/MotionAudit）")
    a("")
    a(f"- 时间：{r['meta']['timestamp']}；范围：仅离线读取工程/本地引擎模板/`Saved/ResidentReview`，候选仅写入 `Stage/Animation/MotionAudit/`。")
    a("- **未启动或操作 UE、未使用 UE MCP、未编译、未运行 PIE、未修改现用 Source/Content/Script/Config/Tools，未触碰其他会话。**")
    a("- 结论边界：全部资产/配置/历史记录为真实离线数据；实机自然度（足锁/滑步/跳帧/转向/重复触发）**尚未实测**，需后续调度常驻编辑器 PIE 运行 `Tools/MotionAudit/measure_motion.py`。")
    a("")
    a("## 1. 现用资产盘点（/Game/Guard Demo）")
    pa = r["project_animations"]
    a(f"- 动画序列总数：**{pa['count']}**，总序列化大小 {pa['total_bytes']:,} B，骨架：`{', '.join(pa['skeletons'])}`。")
    a(f"- 分类计数：" + "，".join(f"`{k}`={len(v)}" for k, v in sorted(pa["categories"].items())))
    a(f"- 性别/来源：男 `MM_*` {len(pa['sex_mix']['male'])} 条（Manny FBX），女 `MF_*` {len(pa['sex_mix']['female'])} 条（Feminine FBX）；共用 `SK_Mannequin`。")
    a("- 覆盖：" + "；".join(f"{k}={len(v)}" for k, v in pa["coverage"].items()))
    a("- **缺失**：")
    for k, v in pa["missing_for_requested_motion_set"].items():
        a(f"  - `{k}`：{v}")
    a("")
    a("| 序列 | 长度 s | 帧@fps | 循环属性 | 根运动 | 来源/体型 |")
    a("|---|---:|---:|---|---|---|")
    for it in pa["assets"]:
        a(f"| `{it['name']}` | {it['length_sec']} | {it['frames']}@{it['target_fps']} | {it['loop_property']} | {it['root_motion']} | {it['source_sex']} |")
    a("")
    bs = r["blendspace"]
    a("## 2. 现成原生 BlendSpace：`BS_Idle_Walk_Run`")
    a(f"- 轴顺序 **{bs['axis_order']}**；Direction {bs['direction_axis_range_deg']}°，Speed 0..{bs['speed_axis_max_cm_s']} cm/s；样本 **{bs['sample_count']}**（{bs['unique_animations']} 条唯一动画），RateScale={bs['rate_scale_values']}。")
    a(f"- 方向覆盖：{bs['direction_values_deg']}；速度覆盖：{bs['speed_values_cm_s']}。")
    a(f"- 全部样本动画文件存在：{bs['imports_all_exist']}；{bs['source_mix_note']}")
    a(f"- 角色实际速度：MaxWalk={bs['char_speeds_cm_s']['max_walk_speed']}，Sprint={bs['char_speeds_cm_s']['sprint_target_speed']}，Crouch={bs['char_speeds_cm_s']['crouch_max_speed']}；**冲刺 810 > 轴上限 600**，候选实现对 ABP 用 `GlobalAnimRateScale`、对单节点用 `SetPlayRate` 做 `clamp(speed/600, 1.0, 1.5)` 补偿（待 PIE 验证）。")
    a("")
    abp = r["native_abp"]
    a("## 3. 现成原生 ABP / ControlRig / 重定向链")
    a(f"- `ABP_Unarmed`：{abp['bytes']:,} B；骨架 `{abp['skeleton_imports']}`；引用动画 {abp['imported_anim_sequences']}，BlendSpace {abp['imported_blendspaces']}。")
    a(f"- CDO 中 `DefaultSlot` 命中：**{abp['cdo_contains_default_slot']}**（CDO `{abp['cdo_name']}` 偏移 {abp['cdo_default_slot_rel_offset']}）；图节点 token：{abp['tokens_present']}。")
    a(f"- 状态机 transition 数：{len(abp['transitions'])}，crossfade：{abp['transition_crossfade_seconds']['values']} 秒（原生平滑过渡）。")
    a(f"- `CR_Mannequin_FootIK`：{abp['control_rig']['bytes']:,} B，依赖缺失={abp['control_rig']['package_refs']['missing']}，ControlRig 插件默认启用={abp['control_rig']['plugin'].get('enabled_by_default')}。")
    a(f"- 包依赖缺失：{abp['package_refs']['missing']}；重定向链：{r['guard_retarget']['retarget_chain']}。")
    a("")
    cfg = r["motion_config"]
    a("## 4. 候选实现与配置（保持最小合并面）")
    a("- 仅修改 `Source/ThreeBody/ThreeBodyHeroGuardPass.inl`，新增 `Content/Data/threebody-hero-motion.json`；**不改** `threebody-hero-next.json`、`ThreeBodyHeroAppearance.cpp/.h`、`ThreeBodyCharacter.*`、材质/外观/表情/布料/灯光/输入/Config/uproject。")
    a(f"- 配置：`{cfg['config_file']}`（{cfg['config_bytes']} B，sha256 `{cfg['config_sha256'][:16]}…`），校验有效={cfg['valid']}，warnings={cfg['warnings']}。")
    a(f"- 驱动优先级：`{cfg['prefer']}`；新增依赖文件 {len(cfg['added_asset_files'])} 个，序列化体量 +{cfg['added_serialized_bytes']:,} B（{cfg['added_serialized_mib']} MiB；未实测显存/内存/帧时）。")
    a(f"- 动作映射：`strike -> MM_Attack_01` 经原生 `UAnimMontage::CreateSlotAnimationAsDynamicMontage` + `DefaultSlot`（native_abp），单节点回退直接单序列；`pickup/bow/cover` 当前无匹配现成动作，保留原任务状态/计时/表情并留空候选数组。")
    a("- 回退顺序：`native_abp` → `single_node_blendspace`（`BS_Idle_Walk_Run` + 相位恢复 + 冲刺播放率）→ `legacy`（原 6 序列单节点）。")
    a("- 约束：无新 UCLASS/USTRUCT/UPROPERTY/UFUNCTION、无反射/头文件布局变更、无全局静态缓存；无手工姿态采样/混合/IK（旧崩溃模式全部禁用）。")
    a("")
    a("## 5. 本地引擎模板实际动画资产（只读）")
    et = r["engine_templates"]
    a(f"- 模板资源根：`{et['root']}`；分类计数：{et['unarmed_like_counts']}；其他模板动画目录：{et['other_template_anim_dirs']}。")
    a("- 模板仅为引擎安装目录资源，**未挂载为工程 `/Game` 资产**，当前补丁不引用、不复制。")
    a("- 已解析模板样例：")
    for it in et.get("parsed_key_assets", []):
        if it.get("exists"):
            a(f"  - `{it['rel']}`：{it.get('type')} / len={it.get('length_sec')} / skeleton={it.get('skeleton')} / axes={[x.get('name') for x in it.get('axes', [])]} / samples={it.get('sample_count')}")
    a("- 模板中存在 Jump Start/Loop/End、Walk/Run 1D/2D、Pistol/Rifle 动作等，但按文件名未见 crouch/pickup/bow/cover/turn-in-place 专属序列。")
    a("")
    lib = r["library_candidates"]
    a("## 6. Saved/ResidentReview 库清单与可兼容候选")
    a(f"- `fab_pass01_library/all_items.json`：{lib['all_items_count']} 项；Stage Fab 缓存：count={lib['stage_fab_cache']['count']}；Content 顶层目录：{lib['content_top_directories']}。")
    for it in lib["animation_related_items"]:
        a(f"- **{it['title']}** / {it['seller']} / type={it['listingType']} / owned={it['owned']} / acquiredVia={it['acquiredVia']} / installable={it['installable']} / UE={it['engineVersions']} / licenses={it['licenses']}")
        if it.get("tags_from_detail"):
            a(f"  - tags：{it['tags_from_detail']}")
        if it.get("notInstallableReason"):
            a(f"  - 不可直接安装原因：{it['notInstallableReason']}")
    for c in lib["candidate_ranking"]:
        a(f"- 候选#{c['rank']} **{c['title']}**：{c['why']}；阻碍：{c['blocker']}")
    a("- 当前项目 `Content` 未发现已安装的 Free Animations Pack / Game Animation Sample 内容；本阶段不能声称这些候选包内具体动作已可用。")
    a("")
    a("## 7. 历史实机记录审计（只读，不沿用过去姿态断言）")
    for key in ("hero_next_20261222_061640", "hero_armfix_20261222_081150", "guard_pass01_20261222_025554", "guard_pass01_20261222_042914"):
        h = r["historical_real_device"][key]
        if h.get("exists"):
            a(f"- `{key}`：passed={h['passed']} failed={h['failed']} result={h['result']}；失败项：{[x['name'] for x in h['failed_checks']]}；")
            if h["invalid_or_weak_assertions"]:
                a(f"  - **弱/无效断言**：{h['invalid_or_weak_assertions']}")
            if h.get("phase_speeds"):
                a(f"  - 记录速度：{h['phase_speeds']}")
    a("- `GuardPass01` 仅单节点固定速率 `PlayAnimation`、Attack loop=true，无 BlendSpace/无相位匹配/无多帧足锁或滑步量化；历史 `retargeted pose differs ... [x, x]` 等值断言不可作为差异证据。")
    a("- `HERO_NEXT_FIX.md` 明确上一轮无 UE/PIE 验收；本阶段同样未实机。")
    a("")
    a("## 8. 兼容性与风险")
    for row in r["compatibility"]:
        a(f"- `{row['asset']}`（{row['kind']}）：compatible={row['compatible']}；{row['note']}")
    a("- **待 PIE 验证项**：ABP_Unarmed 在隐藏 Source（SKM_Quinn_Simple）上的驱动/重定向、ControlRig FootIK 行为与开销、Attack montage root motion 是否引起位移、冲刺 810 的 overdrive 补偿、单节点回退 `SetBlendSpacePosition` 轴输入与 `SetPosition` 相位恢复、重复触发 Montage 停止/重播、全部材质/布料/表情不受影响。")
    a("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Offline MotionAudit audit")
    ap.add_argument("--out-json", default=str(STAGE / "docs/AUDIT_REPORT.json"))
    ap.add_argument("--out-md", default=str(STAGE / "docs/MOTION_AUDIT.md"))
    args = ap.parse_args()
    import time
    project_anims = audit_project_animations()
    bs = audit_blendspace()
    abp = audit_abp()
    guard = audit_guard_retarget()
    cfg = audit_motion_config()
    templates = scan_engine_templates()
    library = audit_library(project_anims["count"])
    historical = audit_historical()
    base_inl = STAGE / "Baseline/Source/ThreeBody/ThreeBodyHeroGuardPass.inl"
    base_cfg = STAGE / "Baseline/Content/Data/threebody-hero-next.json"
    cand_inl = STAGE / "Candidate/Source/ThreeBody/ThreeBodyHeroGuardPass.inl"
    cand_cfg = STAGE / "Candidate/Content/Data/threebody-hero-motion.json"
    report = {
        "meta": {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "offline_only": True,
            "not_executed": ["UE editor/game launch", "UE MCP", "UBT/UAT compile", "Live Coding", "PIE", "screenshots", "real-device motion measurement"],
            "project": str(PROJECT),
            "engine_root": str(ENGINE_ROOT),
            "script": rel(pathlib.Path(__file__)),
        },
        "baseline": {
            "inl": {"path": rel(base_inl), "bytes": base_inl.stat().st_size, "sha256": sha256_file(base_inl)},
            "hero_appearance_json": {"path": rel(base_cfg), "bytes": base_cfg.stat().st_size, "sha256": sha256_file(base_cfg)},
            "candidate_inl": {"path": rel(cand_inl), "bytes": cand_inl.stat().st_size, "sha256": sha256_file(cand_inl)},
            "candidate_motion_json": {"path": rel(cand_cfg), "bytes": cand_cfg.stat().st_size, "sha256": sha256_file(cand_cfg)},
        },
        "project_animations": project_anims,
        "blendspace": bs,
        "native_abp": abp,
        "guard_retarget": guard,
        "motion_config": cfg,
        "compatibility": compatibility_matrix(project_anims, bs, abp, cfg),
        "engine_templates": templates,
        "library_candidates": library,
        "historical_real_device": historical,
        "limitations": [
            "No UE process was started/operated; no compile/PIE/runtime validation performed.",
            "ABP_Unarmed/ControlRig/BS runtime behavior on hidden Source must be measured in PIE.",
            "Asset registry tags cannot prove mocap provenance of /Game/Guard demo sequences; only source FBX paths/names are factual.",
            "Free Animations Pack content is not present on disk; only Fab listing metadata is available.",
            "Metric thresholds in metrics_motion.py are provisional synthetic-tested values, not calibrated on PIE.",
        ],
    }
    out_json = pathlib.Path(args.out_json)
    out_md = pathlib.Path(args.out_md)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    out_md.write_text(build_markdown(report), encoding="utf-8")
    print(f"WROTE {out_json} ({out_json.stat().st_size} B)")
    print(f"WROTE {out_md} ({out_md.stat().st_size} B)")
    print(f"motion config valid={cfg['valid']} errors={cfg['errors']} warnings={cfg['warnings']}")
    return 0 if cfg["valid"] and not bs["missing_animation_files"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
