#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline verifier for ThreeBody HeroNext staged overlay / installed merge.

HeroArmFix (2026-12-22): contract updated to the finished-material data-only fix:
  * no body/head/hair MID overrides and no hidden body material slots in config
  * completed /Game/Guard material slots & finished MIs stay in use
  * native single-node animation/pose path unchanged (crash-path regression kept)
  * legacy Stage/Characters/HeroNext patches + installer sandbox still verified in installed mode

SkirtAudit (2026-12-22): performance.disable_cloth=False keeps the original SK_Guard
ChaosCloth (Wuxia_Clothing + PHYS_Guard leg capsules) active for the outer skirt section;
this verifier now asserts cloth enabled + real embedded cloth asset/config/collider evidence.

It validates:
  * baseline applicability (project files still match Baseline or already Installed)
  * staged candidate files, config reproducibility, asset existence & metadata
  * real SK_Guard / Wuxia_Clothing / PHYS_Guard / ChaosClothConfig cloth evidence
    (section 0 cloth binding, 2352-vertex physical mesh, MaxDistance 0..100, leg capsules)
  * static safety constraints (no reflection/header changes, no global static
    destructor caches, async load + weak callback, PIE cleanup, GuardPass01
    log-key isolation, finished-material data mode, accessory-only RT/MID pipeline)
  * patches apply cleanly to baseline in an isolated temp sandbox (installed mode)
  * incremental installer dry-run / apply / refusal / rollback in temp sandbox (installed mode)
  * native single-node state simulation and crash-trigger-path regression checks
  * review-tool syntax/feature checks
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Dict, List, Tuple

SCRIPT = pathlib.Path(__file__).resolve()
PROJECT_ROOT = next(p for p in SCRIPT.parents if (p / "ThreeBody.uproject").exists())
STAGE_ROOT = SCRIPT.parents[2] if len(SCRIPT.parents) > 3 and SCRIPT.parents[1].name == "Tools" and SCRIPT.parents[2].parent.parent.name == "Stage" else None
MODE = "stage" if STAGE_ROOT is not None else "installed"
CAND_ROOT = STAGE_ROOT if STAGE_ROOT is not None else PROJECT_ROOT

BASELINE_DIR = (STAGE_ROOT or PROJECT_ROOT / "Stage" / "Characters" / "HeroNext") / "Baseline"
if STAGE_ROOT is None:
    BASELINE_DIR = PROJECT_ROOT / "Stage" / "Characters" / "HeroNext" / "Baseline"

passed = 0
failed = 0
failures: List[str] = []


def check(cond: bool, name: str, detail: Any = "") -> bool:
    global passed, failed
    if cond:
        passed += 1
        print(f"[PASS] {name}")
    else:
        failed += 1
        failures.append(f"{name} :: {detail}")
        print(f"[FAIL] {name} {detail}")
    return bool(cond)


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_text(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def strip_cpp_comments_strings(text: str) -> str:
    out: List[str] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        if c in ('"', "'"):
            q = c
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == q:
                    i += 1
                    break
                i += 1
            out.append('""')
            continue
        out.append(c)
        i += 1
    return "".join(out)


def asset_disk(obj_path: str) -> pathlib.Path:
    rel = obj_path[len("/Game/"):]
    folder, leaf = rel.rsplit("/", 1)
    obj = leaf.split(".", 1)[0]
    return PROJECT_ROOT / "Content" / folder / (obj + ".uasset")


def parse_name_table_from_anchor(data: bytes, anchor: str) -> List[str]:
    b = anchor.encode("latin1")
    pat = (len(b) + 1).to_bytes(4, "little") + b + b"\x00"
    idx = data.find(pat)
    if idx < 0:
        return []
    pos = idx - 4
    names: List[str] = []
    for _ in range(400):
        if pos + 8 > len(data):
            break
        ln = int.from_bytes(data[pos + 4:pos + 8], "little")
        if ln <= 0 or ln > 300 or pos + 8 + ln > len(data):
            break
        raw = data[pos + 8:pos + 8 + ln - 1]
        if not all(32 <= c < 127 for c in raw):
            break
        names.append(raw.decode("latin1"))
        pos += 8 + ln
    return names


def config_asset_refs(cfg: Dict[str, Any]) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    a = cfg["assets"]
    for k in ("source_mesh", "source_fallback_mesh", "body_mesh", "head_mesh", "anim_blueprint_asset"):
        out.append((k, a[k]))
    for g in a["grooms"]:
        out.append(("groom:" + g["name"], g["asset"]))
        out.append(("groom_binding:" + g["name"], g["binding"]))
    for k, v in a["animations"].items():
        out.append(("anim:" + k, v["path"]))
    for k, v in a["material_bases"].items():
        out.append(("material:" + k, v))
    return out


def replace_patch_text(baseline: str, patch_text: str) -> str:
    """Minimal unified-diff applier (single-file) used only for offline patch checks."""
    lines = baseline.splitlines(keepends=True)
    out: List[str] = []
    src_lines = patch_text.splitlines(keepends=True)
    i = 0
    cursor = 0
    hunks = 0
    while i < len(src_lines):
        ln = src_lines[i]
        m = re.match(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", ln)
        if not m:
            i += 1
            continue
        old_start = int(m.group(1)) - 1
        old_count = int(m.group(2) or "1")
        new_count = int(m.group(4) or "1")
        i += 1
        out.extend(lines[cursor:old_start])
        cursor = old_start
        consumed = 0
        produced = 0
        while i < len(src_lines) and (consumed < old_count or produced < new_count):
            hl = src_lines[i]
            i += 1
            if hl.startswith("\\ No newline"):
                continue
            tag = hl[:1]
            body = hl[1:]
            if tag == " ":
                out.append(body)
                cursor += 1
                consumed += 1
                produced += 1
            elif tag == "-":
                cursor += 1
                consumed += 1
            elif tag == "+":
                out.append(body)
                produced += 1
            else:
                break
        hunks += 1
    if hunks == 0:
        raise ValueError("no hunks in patch")
    out.extend(lines[cursor:])
    return "".join(out)


def apply_newfile_patch(patch_text: str, dest_root: pathlib.Path) -> int:
    cur_path = None
    buf: List[str] = []
    count = 0

    def flush():
        nonlocal cur_path, buf, count
        if cur_path is not None:
            p = dest_root / cur_path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("".join(buf), encoding="utf-8")
            count += 1
        cur_path = None
        buf = []

    for ln in patch_text.splitlines(keepends=True):
        if ln.startswith("+++ b/"):
            flush()
            cur_path = ln[6:].strip()
        elif ln.startswith("+++ /dev/null") or ln.startswith("--- "):
            continue
        elif cur_path is not None:
            if ln.startswith("+") and not ln.startswith("+++"):
                buf.append(ln[1:])
            elif ln.startswith("\\ No newline"):
                pass
    flush()
    return count


def main() -> int:
    ap = argparse.ArgumentParser(description="Offline verifier for ThreeBody HeroNext")
    ap.add_argument("--report", default="")
    ap.add_argument("--skip-sandbox", action="store_true")
    args = ap.parse_args()

    print(f"mode={MODE} project={PROJECT_ROOT} candidate_root={CAND_ROOT}")

    # ------------------------------------------------------------------ files
    cpp_rel = "Source/ThreeBody/ThreeBodyHeroAppearance.cpp"
    char_rel = "Source/ThreeBody/ThreeBodyCharacter.cpp"
    hdr_rel = "Source/ThreeBody/ThreeBodyHeroAppearance.h"
    inl_rel = "Source/ThreeBody/ThreeBodyHeroGuardPass.inl"
    cfg_rel = "Content/Data/threebody-hero-next.json"
    cand_cpp = CAND_ROOT / cpp_rel
    cand_inl = CAND_ROOT / inl_rel
    cand_cfg = CAND_ROOT / cfg_rel
    # HeroArmFix stages only the data/tool overlay; source files are intentionally unchanged and
    # inherited from the project when a staged tree does not carry copies of them.
    if not cand_cpp.exists() and (PROJECT_ROOT / cpp_rel).exists():
        cand_cpp = PROJECT_ROOT / cpp_rel
    if not cand_inl.exists() and (PROJECT_ROOT / inl_rel).exists():
        cand_inl = PROJECT_ROOT / inl_rel
    base_cpp = BASELINE_DIR / cpp_rel
    base_char = BASELINE_DIR / char_rel if (BASELINE_DIR / char_rel).exists() else BASELINE_DIR / "Source/ThreeBody/ThreeBodyCharacter.cpp"
    base_hdr = BASELINE_DIR / hdr_rel
    for p, name in ((cand_cpp, "candidate HeroAppearance.cpp"), (cand_inl, "candidate new inl"),
                    (cand_cfg, "candidate config json"), (base_cpp, "baseline HeroAppearance.cpp"),
                    (base_char, "baseline Character.cpp"), (base_hdr, "baseline HeroAppearance.h")):
        check(p.exists(), f"{name} exists", str(p))
    if failed:
        print("FATAL: required staged files missing")
        return 1

    proj_cpp = PROJECT_ROOT / cpp_rel
    proj_char = PROJECT_ROOT / char_rel
    proj_hdr = PROJECT_ROOT / hdr_rel
    proj_cfg = PROJECT_ROOT / cfg_rel
    proj_inl = PROJECT_ROOT / inl_rel
    base_cpp_hash = sha256(base_cpp)
    base_char_hash = sha256(base_char)
    base_hdr_hash = sha256(base_hdr)
    cand_cpp_hash = sha256(cand_cpp)
    cand_inl_hash = sha256(cand_inl)
    cand_cfg_hash = sha256(cand_cfg)

    # baseline applicability / installed state
    proj_cpp_hash = sha256(proj_cpp)
    check(proj_cpp_hash in (base_cpp_hash, cand_cpp_hash),
          "project ThreeBodyHeroAppearance.cpp is baseline (pre-merge) or candidate (installed)",
          f"proj={proj_cpp_hash[:16]} base={base_cpp_hash[:16]} cand={cand_cpp_hash[:16]}")
    check(sha256(proj_char) == base_char_hash, "project ThreeBodyCharacter.cpp unchanged from baseline")
    check(sha256(proj_hdr) == base_hdr_hash, "project ThreeBodyHeroAppearance.h unchanged from baseline")
    stage_root_eff = STAGE_ROOT if STAGE_ROOT is not None else (PROJECT_ROOT / "Stage/Characters/HeroNext")
    check(not (stage_root_eff / char_rel).exists(), "stage does not carry a modified ThreeBodyCharacter.cpp (0 callsite diff)")
    if MODE == "stage":
        check(not proj_inl.exists() or sha256(proj_inl) == cand_inl_hash, "no unexpected project ThreeBodyHeroGuardPass.inl before merge")
        premerge_cfgs = [STAGE_ROOT / "Baseline/Content/Data/threebody-hero-next.json",
                         PROJECT_ROOT / "Stage/Characters/HeroNext/Content/Data/threebody-hero-next.json"]
        premerge_hashes = {sha256(p) for p in premerge_cfgs if p.exists()}
        check(not proj_cfg.exists() or sha256(proj_cfg) == cand_cfg_hash or sha256(proj_cfg) in premerge_hashes,
              "project threebody-hero-next.json is pre-merge baseline or installed candidate")
    else:
        check(sha256(proj_inl) == cand_inl_hash, "installed inl matches staged")
        check(sha256(proj_cfg) == cand_cfg_hash, "installed config matches staged")

    # ------------------------------------------------------------------ config
    cfg = json.loads(cand_cfg.read_text(encoding="utf-8"))
    check(cfg.get("schema") == 1 and cfg.get("pass") == "HERO_NEXT", "config schema/pass")
    check(cfg.get("naming") == "ThreeBody" and cfg.get("generated_by") == "Tools/HeroNext/build_hero_next.py",
          "config naming/generated_by")
    try:
        sys.path.insert(0, str(SCRIPT.parent))
        import build_hero_next  # type: ignore
        check(build_hero_next.build_config() == cfg, "config reproducible from build_hero_next.py")
    except Exception as exc:
        check(False, "config reproducible from build_hero_next.py", str(exc))

    refs = config_asset_refs(cfg)
    check(len(refs) == 22, f"22 asset/object file references ({len(refs)})")
    check(len({p for _, p in refs}) == len(refs), "asset references unique")
    total_bytes = 0
    for label, path in refs:
        check(path.startswith("/Game/Guard/"), f"asset under /Game/Guard {label}")
        d = asset_disk(path)
        ok = d.exists()
        check(ok, f"asset exists on disk {label}: {path}")
        if ok:
            total_bytes += d.stat().st_size
        bad = bool(re.search(r"(?<![A-Za-z0-9_])BP_Guard(?![A-Za-z0-9_])", path)) or any(
            k in path for k in ("ABP_Unarmed", "/Map/", "OverView", "LevelPrototyping", "Input/Actions", "Mannequins/Rigs", "CR_Mannequin"))
        check(not bad, f"not heavyweight/template asset {label}")
    check(total_bytes <= 85 * 1024 * 1024, f"all referenced assets serialized budget <= 85 MiB ({total_bytes} B)")
    fallback_path = cfg["assets"]["source_fallback_mesh"]
    fallback_disk = asset_disk(fallback_path)
    runtime_bytes = total_bytes - (fallback_disk.stat().st_size if fallback_disk.exists() else 0)
    check(runtime_bytes <= 70 * 1024 * 1024, f"runtime async subset <= 70 MiB ({runtime_bytes} B; fallback loaded only on failure)")

    a = cfg["assets"]
    check(a["body_mesh"].endswith("/SK_Guard.SK_Guard") and a["head_mesh"].endswith("/SK_Guard_Head.SK_Guard_Head"),
          "config uses finished SK_Guard + SK_Guard_Head")
    check(a["anim_blueprint"].endswith("/ABP_Guard.ABP_Guard_C") and a["anim_blueprint_asset"].endswith("/ABP_Guard.ABP_Guard"),
          "config uses ABP_Guard retarget blueprint")
    check(set(a["animations"].keys()) == {"idle", "walk", "jog", "jump", "fall", "land"}, "6 animation keys configured")
    check(all(a["animations"][k]["loop"] for k in ("idle", "walk", "jog", "fall"))
          and not a["animations"]["jump"]["loop"] and not a["animations"]["land"]["loop"],
          "animation loop flags (idle/walk/jog/fall loop; jump/land one-shot)")
    check(len(a["grooms"]) == 2 and all(g["asset"].endswith(".GRM_Guard" + str(i + 1)) for i, g in enumerate(a["grooms"])),
          "two real Grooms configured")
    check(set(a["material_bases"].keys()) == {"Clo", "Misc", "Pants", "Skirt", "Head", "Eyelashes", "Hair"},
          "7 real material instance bases configured")

    mat = cfg["appearance"]["materials"]
    check(cfg["appearance"]["component_prefix"] == "HeroNext", "component prefix HeroNext")
    check(mat.get("mode") == "finished_guard_defaults", "finished-material mode marker present")
    check(mat.get("body_slots") == [] and mat.get("hidden_body_slots") == [],
          "no body MID overrides / no hidden body slots (forearm bracers + weapon stay complete)")
    check(mat.get("head_slots") == [], "no head MID overrides (finished MI_Guard_Head / Face_Eyelashes)")
    hair = mat.get("hair_groom") or {}
    check(hair.get("base", "") == "" and not hair.get("scalars") and not hair.get("vectors"),
          "no groom hair MID override (finished MI_Guard_Hair default color)")
    check(mat.get("tint_enabled") is True, "accessory tint flag preserved")
    rt_bytes = 0
    for k in ("cowl", "scroll_wrap", "scroll_strap"):
        acc = mat["accessories"][k]
        check(acc["base"] in a["material_bases"] and 64 <= int(acc["tint_resolution"]) <= 1024, f"accessory material valid {k}")
        rt_bytes += int(acc["tint_resolution"]) ** 2 * 4
    check(rt_bytes <= 32 * 1024 * 1024, f"runtime tint RT memory <= 32 MiB ({rt_bytes / (1024 * 1024):.1f} MiB; body/head/hair RTs removed)")

    perf = cfg["performance"]
    check(perf["async_load"] is True and perf["hide_until_ready"] is True, "async load + hide until ready")
    check(perf["body_forced_lod"] >= 2 and perf["head_forced_lod"] >= 2, "LOD request configured (runtime clamps to available LODs)")
    check(perf["disable_cloth"] is False and perf["groom_simulation"] is False and perf["groom_cast_shadow"] is False,
          "cloth simulation enabled for outer-skirt/leg avoidance; Groom simulation/shadow disabled")
    check('"disable_cloth": false' in cand_cfg.read_text(encoding="utf-8"),
          "generated config serializes disable_cloth=false (cannot silently revert to true)")
    anim = cfg["animation"]
    check(anim["walk_natural_speed_fallback"] > 0 and anim["jog_natural_speed_fallback"] > 0, "natural speed fallbacks valid")
    check(anim["jog_playrate_max"] >= 810.0 / anim["jog_natural_speed_fallback"], "jog playrate max covers 8.1 m/s sprint")
    check(anim["crouch_drop_cm"] <= anim["max_crouch_drop_cm"] <= 70.0, "crouch drop bounded")
    check(cfg["expression"]["enabled"] is True, "expression morphs enabled")

    # ------------------------------------------------------------------ asset metadata
    def read_bytes(label: str) -> bytes:
        p = asset_disk(dict(refs)[label])
        return p.read_bytes() if p.exists() else b""

    body_b = read_bytes("body_mesh")
    head_b = read_bytes("head_mesh")
    skel_disk = asset_disk("/Game/Guard/Characters/Guard/SKEL_Guard.SKEL_Guard")
    skel_b = skel_disk.read_bytes() if skel_disk.exists() else b""
    abp_disk = asset_disk("/Game/Guard/Blueprints/ABP_Guard.ABP_Guard")
    abp_b = abp_disk.read_bytes() if abp_disk.exists() else b""
    check(all(s in body_b for s in (b"MI_Guard_Clo", b"MI_Guard_Misc", b"MI_Guard_Pants", b"MI_Guard_Skirt", b"MI_Guard_Weapon",
                                    b"M_Transparent", b"SKEL_Guard")),
          "SK_Guard asset references all 6 real material slots (incl M_Transparent) + SKEL_Guard")
    for needle, label in ((b"T_Guard_Head_B", "MI_Guard_Head basecolor"), (b"SSP_skin_unified", "MI_Guard_Head subsurface"),
                          (b"T_Guard_Head_SRMF", "MI_Guard_Head SRMF")):
        mp = asset_disk("/Game/Guard/Materials/MI_Guard_Head.MI_Guard_Head")
        check(mp.exists() and needle in mp.read_bytes(), f"finished {label} present in MI_Guard_Head")
    head_morphs = sorted(set(m.decode("ascii") for m in re.findall(rb"Morph-[A-Za-z0-9]+", head_b)))
    check(len(head_morphs) >= 45, f"SK_Guard_Head exposes ARKit morphs ({len(head_morphs)})")
    check(all(("Morph-" + n).encode("ascii") in head_b for n in ("EyeBlinkLeft", "EyeBlinkRight", "BrowDownLeft", "BrowDownRight",
                                                  "EyeSquintLeft", "EyeSquintRight", "MouthPressLeft", "MouthPressRight")),
          "8 expression morph names present in head asset")
    check(all(s in head_b for s in (b"MI_Guard_Head", b"MI_Guard_Teeth", b"MI_Guard_EyeR_Baked", b"MI_Guard_Face_Eyelashes",
                                    b"MI_eye_occlusion_unified", b"MI_eye_lacrimal_fluid_unified")),
          "head asset references 6 real material slots")
    bones_needed = ["root", "pelvis", "spine_01", "spine_02", "spine_03", "spine_04", "spine_05", "neck_01", "neck_02", "head",
                    "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l", "hand_r",
                    "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r", "ball_l", "ball_r", "skirt_main", "skirt_1"]
    check(all(n.encode("ascii") in skel_b for n in bones_needed), "SKEL_Guard contains humanoid + skirt skeleton bones")
    check(all(s in abp_b for s in (b"AnimGraphNode_RetargetPoseFromMesh", b"ParentSkeletalMeshComponent", b"RTG_Guard", b"SKEL_Guard")),
          "ABP_Guard uses RetargetPoseFromMesh/ParentSkeletalMeshComponent/RTG_Guard")

    mgb_path = asset_disk("/Game/Guard/Materials/M_Guard_Base.M_Guard_Base")
    mgb_names = parse_name_table_from_anchor(mgb_path.read_bytes(), "ARM") if mgb_path.exists() else []
    check({"B", "N", "ARM"}.issubset(set(mgb_names)), "M_Guard_Base exposes texture parameters B/N/ARM")
    check(mgb_path.exists() and b"MaterialExpressionTextureSampleParameter2D" in mgb_path.read_bytes() and b"T_Guard_Clo_B" in mgb_path.read_bytes(),
          "M_Guard_Base samples real T_Guard_Clo PBR textures")
    maj_path = asset_disk("/Game/Guard/Materials/MI_Guard_Hair.MI_Guard_Hair")
    hair_names = parse_name_table_from_anchor(maj_path.read_bytes(), "Color") if maj_path.exists() else []
    check({"Color", "colorn", "RoughnessN"}.issubset(set(hair_names)), "MI_Guard_Hair exposes Color/colorn/RoughnessN params")
    for k in ("Misc", "Pants", "Skirt"):
        p = asset_disk(a["material_bases"][k])
        nms = parse_name_table_from_anchor(p.read_bytes(), "ARM") if p.exists() else []
        check({"B", "N", "ARM"}.issubset(set(nms)), f"MI_Guard_{k} real instance overrides B/N/ARM")
    for i in (1, 2):
        groom_b = asset_disk(a["grooms"][i - 1]["asset"]).read_bytes()
        bind_b = asset_disk(a["grooms"][i - 1]["binding"]).read_bytes()
        check(b"MI_Guard_Hair" in groom_b and b"SK_Guard_Head" in bind_b,
              f"Groom{i} uses MI_Guard_Hair + binding to SK_Guard_Head")
    for key in ("idle", "walk", "jog", "jump", "fall", "land"):
        p = asset_disk(a["animations"][key]["path"])
        b = p.read_bytes() if p.exists() else b""
        check(b"SK_Mannequin" in b and b"AnimSequence" in b, f"animation {key} is SK_Mannequin AnimSequence")

    # ------------------------------------------------------------------ real cloth asset evidence (SkirtAudit)
    skirt_tool = SCRIPT.parent.parent / "SkirtAudit" / "uasset_cloth.py"
    check(skirt_tool.exists(), "Tools/SkirtAudit/uasset_cloth.py present for cloth evidence", str(skirt_tool))
    if skirt_tool.exists():
        try:
            import importlib.util
            _spec = importlib.util.spec_from_file_location("skirtaudit_uasset_cloth", str(skirt_tool))
            ucmod = importlib.util.module_from_spec(_spec)
            _spec.loader.exec_module(ucmod)
            ev = ucmod.collect_evidence(PROJECT_ROOT)
            skv = ev["sk_guard"]
            cav = skv["cloth_asset"]
            pmv = cav["physical_mesh"]
            phv = ev["phys_guard"]
            rc = ev["rest_clearance"]
            check([m["material"] for m in skv["material_slots"]]
                  == ["MI_Guard_Skirt", "M_Transparent", "MI_Guard_Pants", "MI_Guard_Clo", "MI_Guard_Weapon", "MI_Guard_Misc"],
                  "SK_Guard has the 6 finished material slots in order (MI_Guard_Skirt first)")
            check([m["slot_name"] for m in skv["material_slots"]]
                  == ["M_skirt8", "M_skirt_004", "M_pants10", "M_clo10", "M_weapon10", "M_misc10"],
                  "SK_Guard material slot names match Guard assets")
            totv = skv["totals"]
            check(totv["section_count"] == 6 and totv["lod_count"] == 1 and totv["vertices"] == 77632
                  and totv["triangles"] == 125362 and totv["index_buffer_count"] == 376086
                  and totv["active_bone_indices_count"] == 143,
                  "SK_Guard LOD0: 6 sections / 77632 verts / 125362 tris / 376086 indices", totv)
            s0 = skv["sections"][0]
            check(s0["material"] == "MI_Guard_Skirt" and s0["material_index"] == 0 and s0["num_vertices"] == 11218
                  and s0["num_triangles"] == 18966 and s0["base_index"] == 0 and s0["base_vertex_index"] == 0
                  and s0["cloth_mapping_lods"] == [56090] and s0["correspond_cloth_asset_index"] == 0
                  and s0["clothing_asset_guid"] == cav["asset_guid"] and s0["clothing_asset_lod_index"] == 0
                  and s0["bone_map_length"] == 78 and s0["max_bone_influences"] == 12,
                  "SK_Guard section 0 (MI_Guard_Skirt) is cloth-driven: 11218 verts, 56090 (=5x) mappings, GUID/LOD0",
                  {k: s0[k] for k in ("material", "num_vertices", "num_triangles", "cloth_mapping_lods",
                                       "correspond_cloth_asset_index", "clothing_asset_guid", "clothing_asset_lod_index")})
            check(cav["physics_asset"] == "PHYS_Guard" and cav["reference_bone_index"] == 1
                  and cav["reference_bone_name"] == "pelvis" and cav["used_bone_count"] == 78
                  and cav["used_bone_indices_match_skeleton_names"] is True and cav["lod_map"] == [0]
                  and cav["lod_data_count"] == 1 and cav["asset_guid"] == "3327ce3a5f3f7845ac0df51ae3f6d182",
                  "Wuxia_Clothing: PHYS_Guard, refbone pelvis, 78 used bones, LodMap [0], expected GUID", cav["asset_guid"])
            check(cav["cloth_configs_map"] == {"ChaosClothConfig": "ChaosClothConfig",
                                               "ChaosClothSharedSimConfig": "ChaosClothSharedSimConfig"},
                  "Wuxia_Clothing references both embedded cloth config assets")
            check(pmv["vertices"] == 2352 and pmv["normals"] == 2352 and pmv["indices"] == 13200
                  and pmv["triangles"] == 4400 and pmv["max_vertex_index"] == 2351
                  and pmv["max_bone_weights"] == 12 and pmv["num_fixed_verts"] == 0
                  and pmv["inverse_masses_nonzero"] == 0 and pmv["bone_data_vertices"] == 2352
                  and pmv["bone_data_weight_errors"] == 0 and pmv["bone_data_max_nonzero_influences"] == 12,
                  "Wuxia_Clothing physical mesh: 2352 verts / 4400 tris / 12 influences / clean weights", pmv)
            wm = pmv["weight_maps"]
            check(set(wm.keys()) == {"1", "2", "3", "4"} and wm["1"]["num_values"] == 2352
                  and wm["1"]["target"] == "MaxDistance" and wm["1"]["min"] == 0.0 and wm["1"]["max"] == 100.0
                  and wm["1"]["zeros"] == 273 and wm["1"]["positive"] == 2079
                  and abs(wm["1"]["mean"] - 65.9369) < 0.05
                  and all(wm[k]["num_values"] == 0 for k in ("2", "3", "4")),
                  "Wuxia_Clothing MaxDistance map complete (min 0 / max 100 / 273 fixed / 2079 dynamic); other maps empty", wm["1"])
            pw = pmv["point_weight_maps"]
            check(len(pw) == 1 and pw[0]["target"] == "MaxDistance" and pw[0]["enabled"] is True
                  and pw[0]["num_values"] == 2352 and pw[0]["values_equal_weightmap_1"] is True
                  and pmv["point_weight_maps_equal_weightmap_1"] is True,
                  "Wuxia_Clothing enabled editable MaxDistance point weight map matches runtime map", pw)
            lf = pmv["lod_flags"]
            check(lf["bUseMultipleInfluences"] is True and abs(lf["SkinningKernelRadius"] - 100.0) < 1e-6
                  and lf["bSmoothTransition"] is True
                  and pmv["tethers"]["GeodesicTethers"]["present"] is True
                  and pmv["tethers"]["GeodesicTethers"]["tethers"] == 1871
                  and pmv["tethers"]["EuclideanTethers"]["tethers"] == 0,
                  "Wuxia_Clothing LOD0 flags (multi-influence / kernel 100 / smooth) + geodesic tethers 1871", {"flags": lf, "tethers": pmv["tethers"]})
            ws = pmv["cloth_weight_sums_by_group"]
            check(abs(ws.get("skirt", 0) - 1473.22) < 0.5 and abs(ws.get("front", 0) - 307.28) < 0.5
                  and abs(ws.get("pelvis", 0) - 303.93) < 0.5 and abs(ws.get("thigh", 0) - 160.46) < 0.5
                  and abs(ws.get("spine", 0) - 107.11) < 0.5 and ws.get("calf", 0) < 0.2,
                  "Wuxia_Clothing physical mesh weights mainly skirt/front/pelvis/thigh/spine", ws)
            cc = skv["cloth_configs"]["ChaosClothConfig"]
            sc = skv["cloth_configs"]["ChaosClothSharedSimConfig"]
            cov = cc["overrides"] if cc else {}
            ceff = cc["effective"] if cc else {}
            sov = sc["overrides"] if sc else {}
            seff = sc["effective"] if sc else {}
            check(set(cov.keys()) == {"bUseBendingElements", "CollisionThickness", "FrictionCoefficient", "bUseCCD",
                                      "DampingCoefficient", "AnimDriveStiffness"}
                  and cov.get("bUseBendingElements") is True and abs(cov.get("CollisionThickness", 0) - 3.0) < 1e-6
                  and abs(cov.get("FrictionCoefficient", -1) - 0.0) < 1e-6 and cov.get("bUseCCD") is True
                  and abs(cov.get("DampingCoefficient", 0) - 0.05) < 1e-6
                  and cov.get("AnimDriveStiffness") == {"Low": 0.4}
                  and ceff.get("AnimDriveStiffness") == {"Low": 0.4, "High": 1.0},
                  "ChaosClothConfig overrides: bending elements, thickness 3, friction 0, CCD, damping .05, anim drive .4..1",
                  cov)
            check(ceff.get("bUseLegacyBackstop") is False and ceff.get("bUseSelfCollisions") is False
                  and ceff.get("bUseSelfCollisionSpheres") is False and abs(ceff.get("Density", 0) - 0.35) < 1e-6
                  and ceff.get("bUseGeodesicDistance") is True
                  and ceff.get("EdgeStiffnessWeighted") == {"Low": 1.0, "High": 1.0},
                  "ChaosClothConfig effective defaults sensible (density .35, geodesic, no self collision)", ceff.get("Density"))
            check(sov == {"IterationCount": 2} and seff.get("MaxIterationCount") == 10
                  and seff.get("SubdivisionCount") == 1 and seff.get("bUseLocalSpaceSimulation") is True
                  and seff.get("bUseXPBDConstraints") is False,
                  "ChaosClothSharedSimConfig: 2 solver iterations, max 10, 1 substep, local-space simulation", {"overrides": sov, "effective": seff})
            check(phv["body_count"] == 22 and phv["shape_count"] == 23
                  and phv["bones_without_requested_colliders"] == [] and len(phv["leg_capsules"]) == 4
                  and len(phv["pelvis_capsules"]) == 2
                  and [c["bone"] for c in phv["leg_capsules"]] == ["thigh_l", "calf_l", "thigh_r", "calf_r"]
                  and abs(phv["leg_capsules"][0]["radius"] - 9.75) < 1e-3
                  and abs(phv["leg_capsules"][1]["radius"] - 10.0) < 1e-3
                  and abs(phv["leg_capsules"][2]["radius"] - 9.75) < 1e-3
                  and abs(phv["leg_capsules"][3]["radius"] - 10.5) < 1e-3,
                  "PHYS_Guard: 22 bodies / 23 shapes with thigh+calf capsule colliders (ChaosCloth extracts all)",
                  {"bodies": phv["body_count"], "shapes": phv["shape_count"],
                   "leg_radii": [round(c["radius"], 2) for c in phv["leg_capsules"]]})
            check(rc["cloth_physical_mesh"]["penetrating_gt_0cm"] == 0
                  and abs(rc["cloth_physical_mesh"]["min_cm"] - 1.904) < 0.05
                  and rc["cloth_physical_mesh"]["near_within_3cm"] == 65
                  and rc["render_section0_MI_Guard_Skirt"]["penetrating_gt_0cm"] == 0
                  and abs(rc["render_section0_MI_Guard_Skirt"]["min_cm"] - 0.978) < 0.05
                  and rc["render_section0_MI_Guard_Skirt"]["near_within_3cm"] == 405
                  and rc["render_section1_M_Transparent"]["near_within_3cm"] == 65,
                  "Rest-pose cloth/skirt clearance clean vs leg capsules (min ~1.9cm physical / ~0.98cm render, 0 inside)",
                  {"cloth": rc["cloth_physical_mesh"], "section0": rc["render_section0_MI_Guard_Skirt"]})
        except Exception as exc:
            check(False, "SkirtAudit real cloth asset evidence parses and validates", str(exc))

    # ------------------------------------------------------------------ C++ static checks
    cpp_text = read_text(cand_cpp)
    inl_text = read_text(cand_inl)
    cpp_code = strip_cpp_comments_strings(cpp_text)
    inl_code = strip_cpp_comments_strings(inl_text)
    code_all = cpp_code + "\n" + inl_code
    for p, text, label in ((cand_cpp, cpp_text, "cpp"), (cand_inl, inl_text, "inl")):
        raw = p.read_bytes()
        if any(b > 0x7F for b in raw):
            check(raw.startswith(b"\xEF\xBB\xBF"), f"{label} has UTF-8 BOM for Chinese text")
        s = strip_cpp_comments_strings(text)
        ok = s.count("{") == s.count("}") and s.count("(") == s.count(")") and s.count("[") == s.count("]")
        check(ok, f"{label} brace/paren/bracket balance")
        for bad in ("TODO", "FIXME", "PLACEHOLDER"):
            check(bad not in text, f"{label} avoids {bad}")
    check(cpp_text.count('#include "ThreeBodyHeroGuardPass.inl"') == 1,
          "inl included exactly once from ThreeBodyHeroAppearance.cpp")
    iwyu = ["ProceduralMeshComponent.h", "Components/CapsuleComponent.h", "Components/SceneComponent.h", "Engine/World.h",
            "GameFramework/CharacterMovementComponent.h", "Materials/MaterialInterface.h",
            "Materials/MaterialInstanceDynamic.h", "UObject/UObjectGlobals.h"]
    for h in iwyu:
        check(f'#include "{h}"' in cpp_text, f"cpp keeps IWYU include {h}")
    check(not re.search(r"^\s*(UCLASS|USTRUCT|UENUM|UPROPERTY|UFUNCTION|GENERATED_BODY)\s*\(", code_all, re.M),
          "no new reflected types/UPROPERTY/UFUNCTION/GENERATED_BODY")
    check(not re.search(r"(?<![A-Za-z0-9_])BP_Guard(?![A-Za-z0-9_])", code_all) and "ABP_Unarmed" not in code_all,
          "runtime code does not depend on BP_Guard/ABP_Unarmed")
    check("ThreeBodyGuardPass01" not in code_all, "runtime code does not reference GuardPass01 module")
    check("ThreeBodyHeroNext:" in inl_text and "ThreeBodyGuardPass01:" not in inl_text, "uses distinct ThreeBodyHeroNext log prefix")
    guard_keys = ["LOAD_BEGIN", "LOAD_FAILED", "LOAD_INCOMPLETE", "LOAD_SHARED", "LOAD_TRIGGER", "DEFERRED_LOAD",
                  "GUARD_BUILT", "PREVIEW_ACTION", "EXPR_SETUP", "EXPR_STATE", "EXPR_BLINK", "ANIM_LOAD "]
    for k in guard_keys:
        check(k not in inl_text.replace("HERO_" + k.strip(), ""), f"log keys do not collide with GuardPass01 key {k}")
    check("RequestAsyncLoad" in inl_code and "FStreamableManager" in inl_code, "async FStreamableManager load present")
    check("TWeakObjectPtr<UThreeBodyHeroAppearance>" in inl_code and "HeroOnAsyncLoadComplete" in inl_code,
          "async callback captures weak UObject pointer")
    check("OnAsyncLoadComplete" in inl_code and not re.search(r"RequestLoad[\s\S]{0,1200}LoadAsset<USkeletalMesh>", inl_code),
          "RequestLoad does not synchronously load skeletal meshes")
    check(inl_code.count("LoadObject<") >= 1 and inl_code.find("LoadAsset<USkeletalMesh>") > inl_code.find("void OnAsyncLoadComplete"),
          "asset object resolution stays in async completion path (fallback only)")
    check("FGCObject" in inl_code and "AddReferencedObjects" in inl_code and "GCObjects.Reset()" in inl_code,
          "FGCObject holds assets and clears on shutdown")
    check("BeginDestroy" in cpp_code and "Impl->Shutdown(this)" in cpp_code, "BeginDestroy calls Shutdown")
    check("CancelHandle" in inl_code and "ReleaseHandle" in inl_code and "LoadHandle.Reset()" in inl_code,
          "shutdown cancels/releases streamable handle")
    check("FWorldDelegates" not in code_all and "static FDelegateHandle" not in code_all and "static TMap" not in code_all,
          "no global static delegate/map caches")
    # no file-scope static variables (brace depth 0)
    depth = 0
    file_static = []
    for ln in inl_code.splitlines():
        if depth == 0 and re.match(r"^\s*static\s+", ln) and "(" not in ln:
            file_static.append(ln.strip())
        depth += ln.count("{") - ln.count("}")
    check(not file_static, "no file-scope static variables in inl", file_static)
    check("static FDelegateHandle" not in inl_code and "FWorldDelegates::OnWorldCleanup" not in inl_code, "no world-cleanup global handle")
    check("SavePackage" not in code_all and "RequestExit" not in code_all and "AllowStandalone" not in code_all and "ChaogeUE5" not in code_all,
          "no save/exit/standalone/old naming")
    check("SetLeaderPoseComponent(Body, true, true)" in inl_code, "head leader-posed to body")
    check("SetMorphTarget" in cpp_code + inl_code and "HERO_EXPR_SETUP" in inl_text and "HERO_EXPR_BLINK" in inl_text,
          "head morph expression setup/blink present")
    # SkirtAudit: the existing native cloth switch must stay wired to Config.Perf.bDisableCloth
    # (false => bAllowClothActors=true, bDisableClothSimulation=false) and set before RegisterComponent.
    cloth_assign = inl_text.find("Body->bAllowClothActors = !Config.Perf.bDisableCloth;")
    cloth_disable = inl_text.find("Body->bDisableClothSimulation = Config.Perf.bDisableCloth;")
    body_register = inl_text.find("Body->RegisterComponent();", max(0, cloth_assign))
    check(cloth_assign >= 0 and cloth_disable > cloth_assign and body_register > cloth_disable,
          "body cloth actors/simulation wired from Config.Perf.bDisableCloth before RegisterComponent")
    check('ReadBool(*PerfObj, TEXT("disable_cloth"), Out.Perf.bDisableCloth);' in inl_text,
          "runtime reads performance.disable_cloth into Perf.bDisableCloth")
    check("bDisableClothSimulation" in inl_code and "bAllowClothActors" in inl_code and "bEnableUpdateRateOptimizations = false" in inl_code,
          "native cloth toggle present + URO disabled for native source synchronization")
    check("bOverrideSettings" in inl_text and "bEnableSimulation" in inl_text and "SimulationSettings" in inl_text,
          "Groom simulation explicitly overridden off via reflection")
    check("ShowMaterialSection" in inl_code and "HIDDEN_SLOT" in inl_text,
          "runtime hidden-slot capability still present in code (kept untouched for Live Coding safety)")
    cfg_mat = cfg["appearance"]["materials"]
    check(not cfg_mat.get("hidden_body_slots") and not cfg_mat.get("body_slots")
          and '"hidden_body_slots": []' in cand_cfg.read_text(encoding="utf-8"),
          "data disables ShowMaterialSection path (Guard_Weapon / M_weapon10 bracers stay visible)")
    check("UMaterialInstanceDynamic::Create" in inl_code and 'FName(TEXT("B"))' in inl_text and "SetTextureParameterValue" in inl_code,
          "real MI -> MID -> B basecolor RT pipeline still available for accessories")
    check("GetTextureParameterValue" in inl_code and "FCanvasTileItem" in inl_code and "RTF_RGBA8_SRGB" in inl_code,
          "basecolor texture read from real MI + sRGB RT recolor (accessories only)")
    check("TrySetScalar" in inl_code and "TrySetVector" in inl_code and "HairMID" in inl_code,
          "real material parameter capability retained in code; data requests none for head/hair")
    # Native single-node playback path copied from device-verified GuardPass01 (no manual pose math).
    check("SetAnimationMode(EAnimationMode::AnimationSingleNode)" in inl_code
          and "Source->PlayAnimation(Seq, bLoop)" in inl_code and "Source->SetPlayRate(Rate)" in inl_code,
          "native single-node animation playback (GuardPass01 verified path) present")
    check("AlwaysTickPoseAndRefreshBones" in inl_code and "Source->SetComponentTickEnabled(bShown)" in inl_code,
          "hidden source uses AlwaysTickPoseAndRefreshBones + visibility-controlled tick")
    check("ApplyNativeAnimation" in inl_code and "HERO_ANIM" in inl_text and "HERO_CALIB" in inl_text
          and "mode=fallback_native" in inl_text,
          "native animation switching / fallback calibration log present")
    # CRASH TRIGGER REGRESSION: the previous crash came from manual pose sampling/blending aliasing
    # (CopyPoseLocal passed the same FAnimationPoseData as both BlendTwoPosesTogether inputs). The safe
    # fallback removes that entire path; require every risky token to stay absent in executable code.
    manual_pose_tokens = (
        "FAnimationPoseData", "FCompactPose", "FBlendedCurve", "FStackAttributeContainer",
        "GetAnimationPose", "BlendTwoPosesTogether", "CopyPoseLocal", "EvalSeqLocal",
        "BlendPosesLocal", "PoseToComponentSpace", "WriteSourcePose", "FMemMark",
        "SetComponentSpaceTransformsDoubleBuffering", "GetEditableComponentSpaceTransforms",
    )
    for tok in manual_pose_tokens:
        check(tok not in inl_code, f"crash-path regression: manual pose token absent ({tok})")
    check(not re.search(r"BlendTwoPosesTogether\s*\([^;]*?,\s*([A-Za-z_]\w*)\s*,\s*\1\s*,", inl_code),
          "crash-path regression: no BlendTwoPosesTogether same-input alias call")
    check("ApplyProceduralOverlay" not in inl_code and "SolveLegIKCS" not in inl_code and "RotateSubtreeCS" not in inl_code,
          "crash-path regression: no code-driven procedural pose overlay / leg IK")
    check("Out.MaterialBases.Add(FString(*Pair.Key), P)" in inl_code,
          "UE 5.9 FJsonObject FSharedString key converted explicitly for MaterialBases")
    check("bool bAirborne" in inl_code and "WriteSourcePose" not in inl_code,
          "no stale WriteSourcePose undeclared bAirborne path")
    check(all(k in inl_text for k in ('TEXT("jump")', 'TEXT("fall")', 'TEXT("land")', 'TEXT("walk")', 'TEXT("jog")', 'TEXT("idle")')),
          "all six animation keys used in runtime")
    check(all(k in inl_code for k in ("case 1:", "case 2:", "case 3:", "case 4:"))
          and "ActionKindName" in inl_code,
          "pickup/strike/bow/cover action state kinds preserved as safe logs")
    check("ApplyVisibility" in inl_code and "HERO_HEAD_COVER" in inl_text and "HERO_CARRY" in inl_text,
          "head-cover/carry/flying visibility state preserved")
    check("pb::" not in code_all and "stub" not in code_all.lower(), "no stubs")
    # check UThreeBodyHeroAppearance methods all defined in cpp
    hdr_text = read_text(base_hdr)
    declared = ["UThreeBodyHeroAppearance", "BeginDestroy", "GetMaterial", "Build", "Update", "ResetMotion",
                "ApplyExternalVisibility", "SetHeadCovered", "SetCarryingScroll", "SetShown",
                "GetVisualTriangleCount", "GetVisualSectionCount"]
    for m in declared:
        check(re.search(r"UThreeBodyHeroAppearance::" + m + r"\s*\(", cpp_code) is not None, f"UThreeBodyHeroAppearance::{m} defined")
    found_methods = set(re.findall(r"UThreeBodyHeroAppearance::(~?\w+)\s*\(", cpp_code))
    allowed_methods = set(declared)
    check(found_methods.issubset(allowed_methods), "no new undeclared UThreeBodyHeroAppearance methods/header layout needs", sorted(found_methods - allowed_methods))
    check("ThreeBodyHeroAppearance.generated.h" not in inl_text and "#include \"ThreeBodyCharacter.h\"" in inl_text,
          "inl uses existing headers only (no generated/reflected header added)")

    # ------------------------------------------------------------------ docs/tools presence
    docs_path = CAND_ROOT / "docs/UE5/HERO_NEXT.md"
    readme_path = CAND_ROOT / "README.md" if MODE == "stage" else PROJECT_ROOT / "Stage/Characters/HeroNext/README.md"
    check(docs_path.exists() or (PROJECT_ROOT / "Stage/Characters/HeroNext/docs/UE5/HERO_NEXT.md").exists(), "detailed HERO_NEXT doc present")
    check((PROJECT_ROOT / "Stage/Characters/HeroNext/README.md").exists(), "Stage/Characters/HeroNext README present")
    review_candidates = [CAND_ROOT / "Tools/HeroNext/review_hero_next.py", PROJECT_ROOT / "Tools/HeroNext/review_hero_next.py"]
    review_path = next((p for p in review_candidates if p.exists()), None)
    check(review_path is not None, "review_hero_next.py present")
    if review_path:
        rtxt = review_path.read_text(encoding="utf-8")
        needed = ["front_far", "front_near", "back_far", "back_near", "crouch", "jump_air", "fall_air", "land", "walk", "jog",
                  "pickup", "interact", "head_cover", "carry_scroll", "guard_preview"]
        check(all(k in rtxt for k in needed), "review tool covers front/back/near/far + actions + G view switch")
        check("CaptureGameViewport" in rtxt and "apply_input" in rtxt and "execute_python" in rtxt,
              "review tool uses official MCP capture/input/python only")
        check("StopPIE" not in rtxt and "StartPIE" not in rtxt and "CompileLiveCoding" not in rtxt
              and "subprocess" not in rtxt and "os.system" not in rtxt,
              "review tool never stops/starts PIE, compiles or launches processes")
        try:
            compile(read_text(review_path), str(review_path), "exec")
            check(True, "review tool compiles offline")
        except Exception as exc:
            check(False, "review tool compiles offline", str(exc))

    # ------------------------------------------------------------------ motion simulation
    sim_path = SCRIPT.parent / "simulate_motion.py"
    if not sim_path.exists():
        sim_path = PROJECT_ROOT / "Tools/HeroNext/simulate_motion.py"
    check(sim_path.exists(), "simulate_motion.py present")
    if sim_path.exists():
        proc = subprocess.run([sys.executable, str(sim_path)], capture_output=True, text=True, encoding="utf-8", timeout=60)
        sim_ok = proc.returncode == 0 and "MOTION_SIM: PASS" in proc.stdout
        check(sim_ok, "offline native single-node state simulation passes", proc.stderr[-300:] if not sim_ok else "")
        try:
            sim_report = json.loads(proc.stdout[:proc.stdout.rfind("\nMOTION_SIM")])
            check(sim_report.get("ok") is True and len(sim_report.get("native_transitions", [])) >= 4,
                  "native single-node state simulation report complete")
        except Exception as exc:
            check(False, "simulation report json parse", str(exc))

    # ------------------------------------------------------------------ existing static verifier mirror test
    if not args.skip_sandbox:
        with tempfile.TemporaryDirectory() as td:
            mroot = pathlib.Path(td)
            try:
                shutil.copytree(PROJECT_ROOT / "Source", mroot / "Source")
                shutil.copytree(PROJECT_ROOT / "Config", mroot / "Config")
                (mroot / "Content/Data").mkdir(parents=True, exist_ok=True)
                shutil.copyfile(PROJECT_ROOT / "Content/Data/chaoge-world.json", mroot / "Content/Data/chaoge-world.json")
                shutil.copyfile(PROJECT_ROOT / "ThreeBody.uproject", mroot / "ThreeBody.uproject")
                (mroot / "docs/UE5").mkdir(parents=True, exist_ok=True)
                if (PROJECT_ROOT / "docs/UE5/SmokeTest.md").exists():
                    shutil.copyfile(PROJECT_ROOT / "docs/UE5/SmokeTest.md", mroot / "docs/UE5/SmokeTest.md")
                (mroot / "Tools").mkdir(parents=True, exist_ok=True)
                for tf in ("verify_ue_static.py", "export-summary.json", "export_chaoge.cjs", "LowSpec.ps1", "SmokeTest.ps1"):
                    srcf = PROJECT_ROOT / "Tools" / tf
                    if srcf.exists():
                        shutil.copyfile(srcf, mroot / "Tools" / tf)
                shutil.copyfile(cand_cpp, mroot / cpp_rel)
                shutil.copyfile(cand_inl, mroot / inl_rel)
                shutil.copyfile(cand_cfg, mroot / "Content/Data/threebody-hero-next.json")
                proc2 = subprocess.run([sys.executable, str(mroot / "Tools/verify_ue_static.py")],
                                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
                out_tail = (proc2.stdout or "")[-400:] + (proc2.stderr or "")[-200:]
                check(proc2.returncode == 0, "existing Tools/verify_ue_static.py passes on simulated merge mirror", out_tail)
            except Exception as exc:
                check(False, "existing Tools/verify_ue_static.py passes on simulated merge mirror", str(exc))

    # ------------------------------------------------------------------ patches + sandbox tools
    # Installed mode keeps verifying the legacy Stage/Characters/HeroNext patches + installer sandbox against
    # the legacy Stage/Characters/HeroNext candidate files. Stage overlay mode skips these legacy checks
    # (HeroArmFix has its own patches/installer/verifier under Tools/HeroArmFix).
    if not args.skip_sandbox and MODE == "installed":
        patches_dir = PROJECT_ROOT / "Stage/Characters/HeroNext/Patches"
        legacy_stage_cfg = PROJECT_ROOT / "Stage/Characters/HeroNext/Content/Data/threebody-hero-next.json"
        legacy_stage_inl = PROJECT_ROOT / "Stage/Characters/HeroNext/Source/ThreeBody/ThreeBodyHeroGuardPass.inl"
        patch_cfg = legacy_stage_cfg if legacy_stage_cfg.exists() else cand_cfg
        patch_cfg_hash = sha256(patch_cfg)
        patch_inl = legacy_stage_inl if legacy_stage_inl.exists() else cand_inl
        patch_mod = patches_dir / "ThreeBodyHeroAppearance.cpp.patch"
        patch_new = patches_dir / "HeroNext_new_files.patch"
        check(patch_mod.exists() and patch_new.exists(), "unified patches exist")
        if patch_mod.exists():
            try:
                base_text = base_cpp.read_text(encoding="utf-8")
                patched = replace_patch_text(base_text, patch_mod.read_text(encoding="utf-8"))
                cand_text = cand_cpp.read_text(encoding="utf-8")
                same = hashlib.sha256(patched.encode("utf-8")).hexdigest() == hashlib.sha256(cand_text.encode("utf-8")).hexdigest() or patched.replace("\r\n", "\n") == cand_text.replace("\r\n", "\n")
                check(same, "ThreeBodyHeroAppearance.cpp.patch applies to baseline -> candidate exactly")
            except Exception as exc:
                check(False, "ThreeBodyHeroAppearance.cpp.patch applies cleanly", str(exc))
        if patch_new.exists():
            with tempfile.TemporaryDirectory() as td:
                root = pathlib.Path(td)
                try:
                    n = apply_newfile_patch(patch_new.read_text(encoding="utf-8"), root)
                    ok = n >= 2
                    for rel in ("Source/ThreeBody/ThreeBodyHeroGuardPass.inl", "Content/Data/threebody-hero-next.json"):
                        p = root / rel
                        ok = ok and p.exists()
                        if p.exists() and rel.startswith("Source/"):
                            ok = ok and p.read_text(encoding="utf-8").replace("\r\n", "\n") == patch_inl.read_text(encoding="utf-8").replace("\r\n", "\n")
                        if p.exists() and rel.startswith("Content/"):
                            ok = ok and p.read_text(encoding="utf-8").replace("\r\n", "\n") == patch_cfg.read_text(encoding="utf-8").replace("\r\n", "\n")
                    check(ok, f"HeroNext_new_files.patch creates staged legacy files exactly ({n} files)")
                except Exception as exc:
                    check(False, "HeroNext_new_files.patch applies cleanly", str(exc))

        # real `git apply` replay in an isolated temp repo (matches the documented manual merge path)
        git_exe = shutil.which("git")
        if git_exe:
            with tempfile.TemporaryDirectory() as td:
                groot = pathlib.Path(td)
                try:
                    subprocess.run([git_exe, "init", "-q"], cwd=groot, check=True, capture_output=True)
                    if (PROJECT_ROOT / ".gitattributes").exists():
                        shutil.copyfile(PROJECT_ROOT / ".gitattributes", groot / ".gitattributes")
                    (groot / "Source/ThreeBody").mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(base_cpp, groot / cpp_rel)
                    shutil.copyfile(base_char, groot / char_rel)
                    ok_git = True
                    for patch in (patch_mod, patch_new):
                        r = subprocess.run([git_exe, "-c", "core.autocrlf=false", "apply", "--check", str(patch)],
                                           cwd=groot, capture_output=True, timeout=60)
                        if r.returncode != 0:
                            ok_git = False
                            break
                        r = subprocess.run([git_exe, "-c", "core.autocrlf=false", "apply", str(patch)],
                                           cwd=groot, capture_output=True, timeout=60)
                        if r.returncode != 0:
                            ok_git = False
                            break
                    if ok_git:
                        for rel, staged in ((cpp_rel, cand_cpp), (inl_rel, patch_inl), (cfg_rel, patch_cfg)):
                            if (groot / rel).read_bytes() != staged.read_bytes():
                                ok_git = False
                        if (groot / char_rel).read_bytes() != base_char.read_bytes():
                            ok_git = False
                    check(ok_git, "real git apply replays both legacy patches byte-exactly (Character.cpp untouched)")
                except Exception as exc:
                    check(False, "real git apply replays both patches byte-exactly (Character.cpp untouched)", str(exc))

        # installer sandbox test using temp project root (in installed mode use the staged source copy if present)
        inst_script = SCRIPT.parent / "install_hero_next.py"
        if MODE == "installed":
            stage_inst = PROJECT_ROOT / "Stage/Characters/HeroNext/Tools/HeroNext/install_hero_next.py"
            if stage_inst.exists():
                inst_script = stage_inst
        check(inst_script.exists(), "install_hero_next.py present")
        if inst_script.exists():
            with tempfile.TemporaryDirectory() as td:
                troot = pathlib.Path(td) / "project"
                tbackup = pathlib.Path(td) / "backup"
                troot.mkdir(parents=True, exist_ok=True)
                (troot / "ThreeBody.uproject").write_text("{}", encoding="utf-8")
                (troot / "Source/ThreeBody").mkdir(parents=True, exist_ok=True)
                (troot / "Content/Data").mkdir(parents=True, exist_ok=True)
                proj_hdr = PROJECT_ROOT / hdr_rel
                shutil.copyfile(base_cpp, troot / cpp_rel)
                shutil.copyfile(base_char, troot / char_rel)
                if proj_hdr.exists():
                    shutil.copyfile(proj_hdr, troot / hdr_rel)
                # dry-run must not write
                r0 = subprocess.run([sys.executable, str(inst_script), "--project-root", str(troot), "--dry-run"],
                                    capture_output=True, text=True, encoding="utf-8", timeout=60)
                check(r0.returncode == 0 and not (troot / inl_rel).exists() and not (troot / cfg_rel).exists(),
                      "installer dry-run succeeds without writing", r0.stderr[-200:])
                r1 = subprocess.run([sys.executable, str(inst_script), "--project-root", str(troot), "--backup-dir", str(tbackup), "--apply"],
                                    capture_output=True, text=True, encoding="utf-8", timeout=60)
                ok_apply = r1.returncode == 0 and (troot / cpp_rel).exists() and (troot / inl_rel).exists() and (troot / cfg_rel).exists()
                ok_apply = ok_apply and sha256(troot / cpp_rel) == cand_cpp_hash and sha256(troot / inl_rel) == cand_inl_hash and sha256(troot / cfg_rel) == patch_cfg_hash
                check(ok_apply, "installer applies staged legacy files to sandbox project", r1.stderr[-200:])
                check(sha256(troot / char_rel) == base_char_hash, "installer leaves ThreeBodyCharacter.cpp untouched")
                bdirs = sorted(tbackup.glob("*")) if tbackup.exists() else []
                check(bool(bdirs), "installer created a timestamped backup directory")
                r2 = subprocess.run([sys.executable, str(inst_script), "--project-root", str(troot), "--backup-dir", str(tbackup), "--apply"],
                                    capture_output=True, text=True, encoding="utf-8", timeout=60)
                check(r2.returncode == 0 and "already installed" in (r2.stdout + r2.stderr).lower(), "installer idempotent on installed target", r2.stderr[-200:])
                if bdirs:
                    r3 = subprocess.run([sys.executable, str(inst_script), "--project-root", str(troot), "--restore-backup", str(bdirs[-1])],
                                        capture_output=True, text=True, encoding="utf-8", timeout=60)
                    check(r3.returncode == 0 and sha256(troot / cpp_rel) == base_cpp_hash and not (troot / inl_rel).exists(),
                          "installer restore-backup restores baseline and removes added files", r3.stderr[-200:])
                # refusal on modified target
                (troot / cpp_rel).write_text("// user modified\n", encoding="utf-8")
                r4 = subprocess.run([sys.executable, str(inst_script), "--project-root", str(troot), "--apply"],
                                    capture_output=True, text=True, encoding="utf-8", timeout=60)
                check(r4.returncode != 0, "installer refuses to overwrite divergent target without --force", r4.stdout[-160:])

    report = {
        "mode": MODE,
        "projectRoot": str(PROJECT_ROOT),
        "candidateRoot": str(CAND_ROOT),
        "passed": passed,
        "failed": failed,
        "failures": failures,
        "baselineSha256": {"ThreeBodyHeroAppearance.cpp": base_cpp_hash, "ThreeBodyCharacter.cpp": base_char_hash,
                           "ThreeBodyHeroAppearance.h": base_hdr_hash},
        "candidateSha256": {"ThreeBodyHeroAppearance.cpp": cand_cpp_hash, "ThreeBodyHeroGuardPass.inl": cand_inl_hash,
                            "threebody-hero-next.json": cand_cfg_hash},
        "assetRefs": len(refs),
        "assetSerializedBytes": total_bytes,
        "runtimeAsyncSubsetBytes": runtime_bytes,
        "tintRtBytes": rt_bytes,
        "materialsMode": "finished_guard_defaults",
        "completedAt": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
    }
    print(f"RESULT: {'PASS' if failed == 0 else 'FAIL'} passed={passed} failed={failed}")
    out_path = args.report
    if not out_path and STAGE_ROOT is not None:
        out_path = str(STAGE_ROOT / "docs" / "OFFLINE_REPORT.json")
    if out_path:
        p = pathlib.Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"report: {p}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
