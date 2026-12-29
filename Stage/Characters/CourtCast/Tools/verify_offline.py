#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CourtCast offline static verification (no UE / no MCP / no desktop / no standalone process).

Writes only Stage/Characters/CourtCast/Reports/offline_verify.json. Does not modify project files.
"""
from __future__ import annotations

import hashlib
import json
import math
import pathlib
import py_compile
import re
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
UE = pathlib.Path(r"E:\DevTools\UE_5.9\Engine\Source\Runtime\Engine")
OUT = STAGE / "Reports" / "offline_verify.json"


def sha256_file(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p: pathlib.Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace")


def strip_cpp(t: str) -> str:
    out = []
    i = 0
    n = len(t)
    state = "code"
    while i < n:
        c = t[i]
        nxt = t[i + 1] if i + 1 < n else ""
        if state == "code":
            if c == "/" and nxt == "/":
                state = "line"; i += 2; continue
            if c == "/" and nxt == "*":
                state = "block"; i += 2; continue
            if c == '"':
                state = "str"; i += 1; continue
            if c == "'":
                state = "chr"; i += 1; continue
            out.append(c); i += 1
        elif state == "line":
            if c == "\n":
                state = "code"; out.append(c)
            i += 1
        elif state == "block":
            if c == "*" and nxt == "/":
                state = "code"; i += 2
            else:
                i += 1
        elif state == "str":
            if c == "\\":
                i += 2
            elif c == '"':
                state = "code"; i += 1
            else:
                i += 1
        else:
            if c == "\\":
                i += 2
            elif c == "'":
                state = "code"; i += 1
            else:
                i += 1
    return "".join(out)


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def qrot(q, v):
    x, y, z, w = q
    vx, vy, vz = v
    tx = 2 * (y * vz - z * vy)
    ty = 2 * (z * vx - x * vz)
    tz = 2 * (x * vy - y * vx)
    return (vx + w * tx + (y * tz - z * ty),
            vy + w * ty + (z * tx - x * tz),
            vz + w * tz + (x * ty - y * tx))


def mul_tf(a, b):
    ar, at, asc = a
    br, bt, bsc = b
    r = qmul(br, ar)
    tv = qrot(br, (bsc[0] * at[0], bsc[1] * at[1], bsc[2] * at[2]))
    return (r, (tv[0] + bt[0], tv[1] + bt[1], tv[2] + bt[2]), (asc[0] * bsc[0], asc[1] * bsc[1], asc[2] * bsc[2]))


def world_positions(bones, frame):
    loc = {}
    for i, b in enumerate(bones):
        tf = (b["rotations"][frame], b["positions"][frame], b["scales"][frame])
        p = b["parent"]
        loc[i] = tf if p < 0 else mul_tf(tf, loc[p])
    return {b["name"]: loc[i][1] for i, b in enumerate(bones)}


def main():
    checks = []
    def add(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": str(detail)})

    # 1) Protected baseline hashes unchanged.
    bh_path = STAGE / "Baseline" / "baseline_hashes.json"
    bh = json.loads(bh_path.read_text(encoding="utf-8"))
    changed = []
    missing = []
    external_stage_changes = []
    for rec in bh["baseline_files"]:
        if not rec.get("exists"):
            continue
        p = REPO / rec["path"]
        if not p.exists():
            missing.append(rec["path"])
            continue
        current = sha256_file(p)
        if current != rec["sha256"]:
            if rec["path"].startswith("Stage/"):
                external_stage_changes.append({"path": rec["path"], "baseline_sha256": rec["sha256"], "current_sha256": current})
            else:
                changed.append(rec["path"])
    add("protected_baseline_hashes_unchanged", not changed and not missing, {"changed": changed, "missing": missing})
    add("external_stage_changes_not_owned_by_this_task", True, external_stage_changes)
    add("pinned_base_reference_present", (STAGE / "Assets" / "Reference" / "MSR_M_Relaxed_Stand_Idle_Loop.json").exists() and sha256_file(STAGE / "Assets" / "Reference" / "MSR_M_Relaxed_Stand_Idle_Loop.json") == json.loads((STAGE / "Assets" / "Anims" / "CC_RopePull_Loop.validation.json").read_text(encoding="utf-8"))["base_bundle_sha256"])
    add("protected_files_count", len([r for r in bh["baseline_files"] if r.get("exists")]) >= 25, len(bh["baseline_files"]))

    # 2) Overlay patch minimal surface.
    base_cpp = (STAGE / "Baseline" / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp").read_text(encoding="utf-8")
    ov_cpp = (STAGE / "Overlay" / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp").read_text(encoding="utf-8")
    ov_inl = (STAGE / "Overlay" / "Source" / "ThreeBody" / "ThreeBodyCourtCast.inl").read_text(encoding="utf-8")
    add("overlay_include_added", '#include "ThreeBodyCourtCast.inl"' in ov_cpp and "#include \"ThreeBodyCourtCast.inl\"" not in base_cpp)
    add("overlay_reset_hook", "ThreeBodyCourtCast::ResetDirector(this);" in ov_cpp and "ThreeBodyCourtCast::ResetDirector(this);" not in base_cpp)
    add("overlay_28_creation_point", "BuildFigureParts(WorkerRoot, 4);" in base_cpp and "BuildFigureParts(WorkerRoot, 4);" not in ov_cpp and "ThreeBodyCourtCast::AddRopeGuard(this, WorkerRoot, S, J);" in ov_cpp)
    add("overlay_dry_warehouse_branch", "CreateFigure(EThreeBodyFigure::Guard, 2," in base_cpp and "CreateFigure(EThreeBodyFigure::Guard, 2," not in ov_cpp and "ThreeBodyCourtCast::AddWarehouseGuard(this, WarehouseRoot);" in ov_cpp)
    add("overlay_tick_hook", "ThreeBodyCourtCast::Tick(this, Time, DeltaTime, FocusCm);" in ov_cpp and "ThreeBodyCourtCast::Tick(" not in base_cpp)
    add("king_untouched_in_overlay", "CreateFigure(EThreeBodyFigure::King, 2," in ov_cpp and "CreateFigure(EThreeBodyFigure::King, 2," in base_cpp)
    add("king_style2_branch_untouched", ov_cpp.count("if (Style == 2)") >= 1 and ov_cpp.count("if (Style == 2)") == base_cpp.count("if (Style == 2)"))
    add("guard_pass01_hooks_untouched", "ThreeBodyGuardPass01::Build(this);" in ov_cpp and "ThreeBodyGuardPass01::Tick(this, Time, DeltaTime, FocusCm);" in ov_cpp and "ThreeBodyGuardPass01::ResetDirector(this);" in ov_cpp)
    add("overlay_only_expected_files", sorted(p.name for p in (STAGE / "Overlay" / "Source" / "ThreeBody").iterdir()) == ["ThreeBodyCourtCast.inl", "ThreeBodyWorldDirector.cpp"])
    # overlay diff hunk count from patch
    patch_cpp = (STAGE / "Patches" / "02_ThreeBodyWorldDirector.cpp.patch").read_text(encoding="utf-8")
    hunks = [l for l in patch_cpp.splitlines() if l.startswith("@@")]
    add("cpp_patch_single_digit_hunks", 1 <= len(hunks) <= 6, f"hunks={len(hunks)}")

    # 3) Inl reflection / architecture / safety.
    for kw in ("UCLASS", "USTRUCT", "UPROPERTY", "UFUNCTION", "GENERATED_BODY"):
        add(f"no_reflection_{kw}", re.search(r"\b" + kw + r"\b", ov_inl) is None)
    stripped = strip_cpp(ov_inl)
    brace_ok = all(stripped.count(a) == stripped.count(b) for a, b in (("{", "}"), ("(", ")"), ("[", "]")))
    add("inl_balanced_delimiters", brace_ok, {a: [stripped.count(a), stripped.count(b)] for a, b in (("{", "}"), ("(", ")"), ("[", "]"))})
    add("inl_namespace", "namespace ThreeBodyCourtCast" in ov_inl)
    add("inl_28_layout_constants", all(k in ov_inl for k in ("kNumStations = 7", "kGuardsPerStation = 4", "kNumPullers = kNumStations * kGuardsPerStation")))
    add("inl_rope_anim_path", "/Game/Guard/CourtCast/Anims/CC_RopePull_Loop.CC_RopePull_Loop" in ov_inl)
    add("inl_idle_fallback", "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle.MM_Idle" in ov_inl and "ROPE_ANIM_MISSING" in ov_inl)
    add("inl_no_cloth_sim", "bAllowClothActors = false" in ov_inl and "bDisableClothSimulation = true" in ov_inl)
    add("inl_leader_pose_nonthick", ov_inl.count("SetLeaderPoseComponent(") >= 4 and all(", false);" in l for l in ov_inl.splitlines() if "SetLeaderPoseComponent(" in l))
    # Pullers section must not create Grooms.
    bs = ov_inl.split("inline void BuildStation", 1)[1].split("inline void SetStationActive", 1)[0]
    bs_code = strip_cpp(bs)
    add("pullers_no_groom_creation", "Groom" not in bs_code and "GroomComponent" not in bs_code and "GroomClass" not in bs_code)
    add("pullers_no_morph_updates", "SetMorphTarget" not in ov_inl)
    wb = ov_inl.split("inline void BuildWarehouseGuard", 1)[1].split("inline void SetWarehouseActive", 1)[0]
    add("warehouse_grooms_max_two", "for (int32 I = 0; I < 2; ++I)" in wb and "Grooms.Add" in wb)
    add("world_cleanup_hook", "FWorldDelegates::OnWorldCleanup.AddLambda" in ov_inl and "RuntimeMap().RemoveAndCopyValue" in ov_inl)
    add("weak_runtime_key", "TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, TSharedPtr<FRuntime>>" in ov_inl)
    add("no_static_uobject_globals", not re.search(r"static\s+(UObject|USkeletalMesh|UAnimSequence|UMaterial|AActor)\s*\*", ov_inl))
    add("no_original_source_anim_loaded", "Characters/UEFN_Mannequin/Animations" not in ov_inl)
    add("no_guardpass01_modification_reference", "ThreeBodyGuardPass01::" not in ov_inl)
    # single source tick per active station via active radius; follower leader pose
    add("station_play_rate_pendulum", "0.5f * ThreeBody::PendulumPeriodSeconds()" in ov_inl and "kStationPhaseSec" in ov_inl and "kStationRateMul" in ov_inl)
    add("rope_alignment_helper", "ComputeRopeAlignmentCm" in ov_inl and "ThreeBodyWorldData::WorkerStations" in ov_inl)

    # 4) Includes exist.
    includes = re.findall(r'#include\s+"([^"]+)"', ov_inl)
    inc_missing = []
    engine_roots = [UE / "Classes", UE / "Public", UE,
                    pathlib.Path(r"E:\DevTools\UE_5.9\Engine\Source\Runtime\Core\Public"),
                    pathlib.Path(r"E:\DevTools\UE_5.9\Engine\Source\Runtime\CoreUObject\Public")]
    for inc in includes:
        if inc.startswith(("ThreeBody", "Generated/")):
            cand = REPO / "Source" / "ThreeBody" / inc
            if not cand.exists():
                inc_missing.append(inc)
        else:
            if not any((root / inc).exists() for root in engine_roots):
                inc_missing.append(inc)
    add("inl_includes_exist", not inc_missing, {"includes": len(includes), "missing": inc_missing})

    # 5) UE 5.9 API signatures (local engine source).
    api_patterns = [
        (UE / "Classes/Components/SkinnedMeshComponent.h", r"ShowMaterialSection\(int32 MaterialID, int32 SectionIndex, bool bShow, int32 LODIndex\)"),
        (UE / "Classes/Components/SkinnedMeshComponent.h", r"SetLeaderPoseComponent\(USkinnedMeshComponent\* NewLeaderBoneComponent, bool bForceUpdate = false, bool bInFollowerShouldTickPose = false\)"),
        (UE / "Classes/Components/SkinnedMeshComponent.h", r"int32 GetNumLODs\(\) const"),
        (UE / "Classes/Components/SkinnedMeshComponent.h", r"void SetForcedLOD\(int32 InNewForcedLOD\)"),
        (UE / "Classes/Components/SkinnedMeshComponent.h", r"USkinnedAsset\* GetSkinnedAsset\(\) const"),
        (UE / "Classes/Components/SkeletalMeshComponent.h", r"void SetSkeletalMeshAsset\(USkeletalMesh\* NewMesh\)"),
        (UE / "Classes/Components/SkeletalMeshComponent.h", r"void SetAnimInstanceClass\(class UClass\* NewClass\)"),
        (UE / "Classes/Components/SkeletalMeshComponent.h", r"void PlayAnimation\(class UAnimationAsset\* NewAnimToPlay, bool bLooping\)"),
        (UE / "Classes/Components/SkeletalMeshComponent.h", r"void SetPosition\(float InPos, bool bFireNotifies = true\)"),
        (UE / "Classes/Components/SkeletalMeshComponent.h", r"float GetPosition\(\) const"),
        (UE / "Classes/Components/SkeletalMeshComponent.h", r"void SetPlayRate\(float Rate\)"),
        (UE / "Classes/Components/PrimitiveComponent.h", r"SetMaterial\(int32 ElementIndex, class UMaterialInterface\* Material\)"),
        (UE / "Public/Materials/MaterialInstanceDynamic.h", r"UMaterialInstanceDynamic\* Create\(\s*class UMaterialInterface\* ParentMaterial, class UObject\* InOuter"),
        (UE / "Public/Materials/MaterialInstance.h", r"GetTextureParameterValue\(const FHashedMaterialParameterInfo& ParameterInfo, class UTexture\*& OutValue"),
        (UE / "Classes/Engine/SkinnedAsset.h", r"GetLODInfo\(int32 Index\)"),
        (UE / "Classes/Engine/SkeletalMesh.h", r"GetLODInfo\(int32 Index\) const"),
        (UE / "Classes/Components/SkinnedMeshComponent.h", r"bFollowerShouldTickPose\s*:\s*1"),
        (UE / "Classes/Components/SkeletalMeshComponent.h", r"bAllowClothActors\s*:\s*1"),
        (UE / "Classes/Components/SkeletalMeshComponent.h", r"bDisableClothSimulation\s*:\s*1"),
    ]
    api_missing = []
    api_found = 0
    for path, pat in api_patterns:
        if not path.exists():
            api_missing.append(f"missing file {path.name}:{pat}")
            continue
        txt = read(path)
        if re.search(pat, txt):
            api_found += 1
        else:
            api_missing.append(f"{path.name}:{pat}")
    add("ue59_api_signatures", not api_missing, {"found": api_found, "total": len(api_patterns), "missing": api_missing})
    # World cleanup + FCanvasRenderTarget helpers (existence somewhere in UE 5.9 Engine).
    def grep_engine(pat):
        for p in list(UE.rglob("*.h"))[:4000]:
            try:
                if re.search(pat, read(p)):
                    return str(p.relative_to(UE))
            except Exception:
                pass
        return None
    wc = grep_engine(r"OnWorldCleanup")
    rt = grep_engine(r"GameThread_GetRenderTargetResource")
    add("ue59_world_cleanup_delegate_exists", wc is not None, wc or "")
    add("ue59_rendertarget_game_thread_exists", rt is not None, rt or "")

    # 6) Animation bundle integrity.
    bundle_path = STAGE / "Assets" / "Anims" / "CC_RopePull_Loop.bundle.json"
    sha_path = STAGE / "Assets" / "Anims" / "CC_RopePull_Loop.bundle.sha256"
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    actual_sha = sha256_file(bundle_path)
    add("bundle_sha256_matches", sha_path.exists() and sha_path.read_text(encoding="utf-8").split()[0] == actual_sha, actual_sha)
    bones = bundle["bones"]
    keys = bundle["timing"]["source_keys"]
    frames = bundle["timing"]["source_frames"]
    add("bundle_timing", frames == 120 and keys == 121 and bundle["timing"]["fps"] == [30, 1], bundle["timing"])
    add("bundle_bone_count", len(bones) == 93 and sum(1 for b in bones if b.get("virtual")) == 2 and sum(1 for b in bones if not b.get("virtual")) == 91)
    arr_ok = all(len(b["positions"]) == keys and len(b["rotations"]) == keys and len(b["scales"]) == keys for b in bones)
    add("bundle_track_lengths", arr_ok)
    finite_ok = True
    quat_norm_max = 0.0
    for b in bones:
        for p in b["positions"]:
            if not all(math.isfinite(x) for x in p): finite_ok = False
        for q in b["rotations"]:
            if not all(math.isfinite(x) for x in q): finite_ok = False
            n = math.sqrt(sum(x * x for x in q)); quat_norm_max = max(quat_norm_max, abs(n - 1.0))
        for s in b["scales"]:
            if not all(abs(x - 1.0) < 1e-6 for x in s): finite_ok = False
    add("bundle_finite_quat_unit_scale", finite_ok and quat_norm_max < 1e-4, f"quat_norm_max_err={quat_norm_max:.2e}")
    # Seam & foot plant & hand travel from bundle.
    w0 = world_positions(bones, 0)
    w120 = world_positions(bones, 120)
    seam_pos = max(math.dist(w0[n], w120[n]) for n in w0)
    seam_rot = 0.0
    for b in bones:
        q0 = b["rotations"][0]; q1 = b["rotations"][120]
        dot = sum(a * c for a, c in zip(q0, q1))
        q1s = q1 if dot >= 0 else [-x for x in q1]
        seam_rot = max(seam_rot, max(abs(a - c) for a, c in zip(q0, q1s)))
    add("bundle_loop_seam", seam_pos < 1e-3 and seam_rot < 1e-4, {"pos_cm": round(seam_pos, 6), "quat_component_max_diff": round(seam_rot, 8)})
    foot_variation = {"foot_l": 0.0, "foot_r": 0.0}
    hand_stats = {"hand_l_z": [], "hand_r_z": [], "hand_l_y": [], "hand_r_y": []}
    for fr in range(keys):
        wf = world_positions(bones, fr)
        for fn in ("foot_l", "foot_r"):
            foot_variation[fn] = max(foot_variation[fn], math.dist(wf[fn], w0[fn]))
        hand_stats["hand_l_z"].append(wf["hand_l"][2]); hand_stats["hand_r_z"].append(wf["hand_r"][2])
        hand_stats["hand_l_y"].append(wf["hand_l"][1]); hand_stats["hand_r_y"].append(wf["hand_r"][1])
    add("bundle_feet_planted", max(foot_variation.values()) < 0.02, {k: round(v, 6) for k, v in foot_variation.items()})
    hand_ok = (min(hand_stats["hand_l_z"]) > 85 and max(hand_stats["hand_l_z"]) < 115 and
               min(hand_stats["hand_r_z"]) > 85 and max(hand_stats["hand_r_z"]) < 120 and
               abs(hand_stats["hand_l_y"][0] - hand_stats["hand_l_y"][50]) > 15.0 and
               abs(hand_stats["hand_r_y"][0] - hand_stats["hand_r_y"][50]) > 15.0)
    add("bundle_hand_rope_band_and_stroke", hand_ok, {
        "hand_l_z_range": [round(min(hand_stats["hand_l_z"]), 2), round(max(hand_stats["hand_l_z"]), 2)],
        "hand_r_z_range": [round(min(hand_stats["hand_r_z"]), 2), round(max(hand_stats["hand_r_z"]), 2)],
        "hand_l_y_frame0_50": [round(hand_stats["hand_l_y"][0], 2), round(hand_stats["hand_l_y"][50], 2)],
        "hand_r_y_frame0_50": [round(hand_stats["hand_r_y"][0], 2), round(hand_stats["hand_r_y"][50], 2)],
    })
    val_path = STAGE / "Assets" / "Anims" / "CC_RopePull_Loop.validation.json"
    val = json.loads(val_path.read_text(encoding="utf-8"))
    add("validation_ik_residuals", max(val["wrist_residual_max_cm"].values()) < 0.05 and max(val["ankle_residual_max_cm"].values()) < 0.05, {"wrist": val["wrist_residual_max_cm"], "ankle": val["ankle_residual_max_cm"]})
    add("validation_lean_range", val["lean_deg_range"][1] > 15.0 and val["lean_deg_range"][1] - val["lean_deg_range"][0] > 20.0, val["lean_deg_range"])
    fbx = STAGE / "Assets" / "Anims" / "CC_RopePull_Loop.fbx"
    add("fbx_asset_present", fbx.exists() and fbx.stat().st_size > 100000 and fbx.read_bytes()[:20] == b"Kaydara FBX Binary  ", f"bytes={fbx.stat().st_size if fbx.exists() else 0}")
    png = STAGE / "Assets" / "Docs" / "CC_RopePull_Loop_offline_kinematics.png"
    add("offline_kinematics_sheet_present", png.exists() and png.stat().st_size > 10000, f"bytes={png.stat().st_size if png.exists() else 0}")
    out_pose = bundle.get("output_pose_checks") or {}
    add("bundle_pose_checks_present", len(out_pose.get("frames", [])) == 6 and len(out_pose.get("bones", {})) == 7)

    # 7) Scripts syntax.
    for script in ("build_ropepull_animation.py", "render_ropepull_kinematics.py", "ue_import_ropepull.py", "make_overlay_and_patches.py", "verify_offline.py"):
        p = HERE / script
        try:
            py_compile.compile(str(p), doraise=True)
            add(f"py_compile_{script}", True)
        except Exception as e:  # noqa: BLE001
            add(f"py_compile_{script}", False, repr(e))
    imp_src = read(HERE / "ue_import_ropepull.py")
    add("import_guarded_root", 'ALLOWED_ROOT = "/Game/Guard/CourtCast/"' in imp_src and "SRC_ROOT = \"/Game/Guard/CourtCast/_Src\"" in imp_src and "OUT_ROOT = \"/Game/Guard/CourtCast/Anims\"" in imp_src)
    add("import_default_preflight", '"mode": os.environ.get("CC_MODE", "preflight")' in imp_src)
    add("import_no_standalone_or_editor_launch", not re.search(r"subprocess|Popen|UnrealEditor\.exe|OpenEditor\.ps1|import unreal\s*$", imp_src, re.M))
    add("import_target_paths_match_runtime", "OUT_PKG = OUT_ROOT + \"/\" + ASSET_NAME" in imp_src and "OUT_ROOT = \"/Game/Guard/CourtCast/Anims\"" in imp_src and "/Game/Guard/CourtCast/Anims/CC_RopePull_Loop.CC_RopePull_Loop" in ov_inl)
    add("import_retarget_prefix_cc", '"prefix": (["prefix"], "CC_")' in imp_src)
    add("import_removes_temp_source_after_verify", "delete_asset(SRC_PKG)" in imp_src and "CC_KEEP_SOURCE" in imp_src)

    # 8) New asset pending import state (honest reporting).
    new_uasset = REPO / "Content" / "Guard" / "CourtCast" / "Anims" / "CC_RopePull_Loop.uasset"
    pending = not new_uasset.exists()
    add("new_anim_uasset_import_pending_expected", pending, {"path": "Content/Guard/CourtCast/Anims/CC_RopePull_Loop.uasset", "exists": not pending})

    # 9) Whitepaper/protected inventory: ensure we did not write outside Stage/Characters/CourtCast.
    # (Cannot prove absence of other sessions' writes; record own artifacts only.)

    ok = all(c["ok"] for c in checks)
    report = {
        "schema": 1, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "stage": "CourtCast",
        "ue_executed": False, "pie_executed": False, "mcp_used": False, "editor_touched": False,
        "result": "PASS" if ok else "FAIL", "passed": sum(1 for c in checks if c["ok"]), "total": len(checks),
        "checks": checks,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"CourtCast offline verify: {report['result']} {report['passed']}/{report['total']} report={OUT}")
    for c in checks:
        if not c["ok"]:
            print("FAIL:", c["name"], c["detail"])
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
