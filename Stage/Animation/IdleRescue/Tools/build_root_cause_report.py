# -*- coding: utf-8 -*-
"""汇总真实数据生成根因证据与图片证据（离线，只读工程数据，只写 Stage/Animation/IdleRescue/Reports）。

输出：
  Reports/root_cause_report.json
  Reports/image_evidence.json
"""
from __future__ import annotations

import hashlib
import json
import struct
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parents[3]
REPORTS = TOOLS_DIR.parent / "Reports"
sys.path.insert(0, str(TOOLS_DIR))
import idle_rescue_lib as lib  # noqa: E402


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def png_size(path: Path):
    b = path.read_bytes()[:24]
    if b[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    w, h = struct.unpack(">II", b[16:24])
    return [int(w), int(h)]


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT)).replace("\\", "/")


def file_ref(p: Path):
    return {"path": rel(p), "bytes": p.stat().st_size, "sha256": sha256(p)}


def image_evidence():
    shots = [
        ("baseline_front", "baseline_20261222_135410", "003_idle_lit_03_idle_front_lit.png"),
        ("baseline_side", "baseline_20261222_135410", "004_idle_lit_04_idle_side_lit.png"),
        ("gaitstudio_v2_front", "gaitstudio_v2_20261222_181615", "003_idle_lit_03_idle_front_lit.png"),
        ("gaitstudio_v2_side", "gaitstudio_v2_20261222_181615", "004_idle_lit_04_idle_side_lit.png"),
        ("gaitstudio_v1_front", "gaitstudio_20261222_175707", "003_idle_lit_03_idle_front_lit.png"),
        ("gaitstudio_v1_side", "gaitstudio_20261222_175707", "004_idle_lit_04_idle_side_lit.png"),
    ]
    out = []
    for key, tag, fname in shots:
        p = ROOT / "Saved" / "LocomotionQA" / tag / "screenshots" / fname
        if p.exists():
            out.append({"key": key, "tag": tag, "path": rel(p), "size_px": png_size(p), **{k: v for k, v in file_ref(p).items() if k != "path"}})
    assessment = {
        "baseline_20261222_135410": {
            "front": "角色直立，双脚自然分开，膝部伸展，头肩高度正常，无半蹲。",
            "side": "躯干直立、髋在踝上方，腿部接近伸直，脚掌着地自然。",
        },
        "gaitstudio_20261222_175707": {
            "v1_note": "v1 QA 同机位图像为正面/侧面半蹲初现（骨盆 94.64 cm、膝伸展角 134.5/132.6 度）；此时 ControlRig alpha=1，球骨被 FootIK 压至 -1.36/-1.51cm，掩盖了动画片段本身的重心压缩。",
        },
        "gaitstudio_v2_20261222_181615": {
            "front": "明显半蹲：双膝屈曲内扣，骨盆/躯干下沉，两脚比 baseline 靠拢。",
            "side": "髋部后坐、膝盖明显弯曲，重心低于 baseline，脚掌/脚踝姿态异常（数据上球骨离地约 9~10cm）。",
        },
        "conclusion": "图像与逐帧骨骼数据一致：gaitstudio 的 idle 是半蹲，不是站姿；baseline 原生 MM_Idle 是直立参照。",
    }
    return {"schema": 1, "offline_inspection_only": True, "images": out, "assessment": assessment}


def mt_clip_stats(clip_json: Path):
    d = load_json(clip_json)
    samples = d.get("samples") or []
    out = {"report": rel(clip_json), "samples": len(samples), "bones": {}}
    for bn in ["pelvis", "foot_l", "foot_r", "ball_l", "ball_r"]:
        zs = [float(s["bones"][bn][2]) for s in samples]
        out["bones"][bn] = lib.summarize(zs)
    return out


def main() -> int:
    pose = load_json(REPORTS / "idle_pose_metrics.json")
    base = pose["tags"]["baseline_20261222_135410"]["aggregate"]
    v1 = pose["tags"]["gaitstudio_20261222_175707"]["aggregate"]
    v2 = pose["tags"]["gaitstudio_v2_20261222_181615"]["aggregate"]

    mt_dir = ROOT / "Saved" / "MotionTransfer" / "Reports" / "mt_clean_v3_20261222"
    mt_idle = mt_clip_stats(mt_dir / "LookAtPOI_test_relaxed_idle_loop.json")
    mt_stand = {}
    for cid in ["LookAtPOI_test_relaxed_idle_loop", "M_Neutral_Stand_Idle_Break_v01",
                "LookAtPOI_test_relaxed_gesture_agree_v2", "LookAtPOI_test_relaxed_gesture_come_on_in",
                "LookAtPOI_test_relaxed_gesture_disagree_v2", "M_relaxed_ragdoll_shove_stand_F_A",
                "M_Neutral_avoid_idle_move_0_6m_F_Rfoot"]:
        p = mt_dir / (cid + ".json")
        if p.exists():
            mt_stand[cid] = mt_clip_stats(p)["bones"]["pelvis"]
    for cid in ["M_Neutral_avoid_idle_move_0_6m_B_Lfoot", "M_Neutral_avoid_idle_move_0_6m_LL_Lfoot",
                "M_Neutral_avoid_idle_move_0_6m_RR_Rfoot"]:
        p = ROOT / "Saved" / "MotionExtra" / "Reports" / "mt_extra_v1_20261222" / (cid + ".json")
        if p.exists():
            mt_stand[cid] = mt_clip_stats(p)["bones"]["pelvis"]

    sum_v3 = load_json(mt_dir / "motion_summary.json")
    retargeter = sum_v3.get("retargeter") or {}
    probe_ue2 = load_json(ROOT / "Saved" / "GaitStudio" / "Reports" / "probe_ue2_latest.json")
    build_abp = load_json(ROOT / "Saved" / "GaitStudio" / "Reports" / "build_step3_abp_v2.json")
    build_bs = load_json(ROOT / "Saved" / "GaitStudio" / "Reports" / "build_step2_bs_v2.json")
    pie_curves = load_json(ROOT / "Saved" / "GaitStudio" / "Reports" / "pie_probe_curves.json")
    pie_smoke = load_json(ROOT / "Saved" / "GaitStudio" / "Reports" / "pie_smoke_20261222_175649.json")
    source_insp = load_json(mt_dir / "source_inspection.json")
    mt_verify = load_json(mt_dir / "LookAtPOI_test_relaxed_idle_loop.verify.json")
    baseline_analysis = load_json(ROOT / "Saved" / "LocomotionQA" / "baseline_20261222_135410" / "analysis.json")
    v2_analysis = load_json(ROOT / "Saved" / "LocomotionQA" / "gaitstudio_v2_20261222_181615" / "analysis.json")

    idle_curve_names = (source_insp.get("clips", {}).get(
        "/Game/Characters/UEFN_Mannequin/Animations/LookAtPOI/LookAtPOI_test_relaxed_idle_loop", {}).get("curves_float") or [])
    pie_idle_curves = {k: v for k, v in pie_curves[0][1].items() if k.startswith("curve_")} if pie_curves else {}

    deltas = {
        "v2_vs_baseline": {
            "pelvis_above_ground_cm": round(v2["pelvis_above_ground_mean_cm"] - base["pelvis_above_ground_mean_cm"], 3),
            "knee_ext_l_deg": round(v2["knee_ext_l_mean_deg"] - base["knee_ext_l_mean_deg"], 3),
            "knee_ext_r_deg": round(v2["knee_ext_r_mean_deg"] - base["knee_ext_r_mean_deg"], 3),
            "ball_l_cm": round(v2["ball_l_mean_cm"] - base["ball_l_mean_cm"], 3),
            "ball_r_cm": round(v2["ball_r_mean_cm"] - base["ball_r_mean_cm"], 3),
            "head_above_ground_cm": round(v2["head_above_ground_mean_cm"] - base["head_above_ground_mean_cm"], 3),
            "pelvis_sway_cm": round(v2["sway_pelvis_max_disp_cm"] - base["sway_pelvis_max_disp_cm"], 3),
        },
        "v1_vs_baseline": {
            "pelvis_above_ground_cm": round(v1["pelvis_above_ground_mean_cm"] - base["pelvis_above_ground_mean_cm"], 3),
            "knee_ext_l_deg": round(v1["knee_ext_l_mean_deg"] - base["knee_ext_l_mean_deg"], 3),
            "knee_ext_r_deg": round(v1["knee_ext_r_mean_deg"] - base["knee_ext_r_mean_deg"], 3),
            "ball_l_cm": round(v1["ball_l_mean_cm"] - base["ball_l_mean_cm"], 3),
            "ball_r_cm": round(v1["ball_r_mean_cm"] - base["ball_r_mean_cm"], 3),
        },
    }

    # Evidence files referenced by the report
    evidence_files = {}
    for p in [
        ROOT / "Saved/GaitStudio/Reports/build_step2_bs_v2.json",
        ROOT / "Saved/GaitStudio/Reports/build_step3_abp_v2.json",
        ROOT / "Saved/GaitStudio/Reports/pie_probe_curves.json",
        ROOT / "Saved/GaitStudio/Reports/pie_smoke_20261222_175649.json",
        ROOT / "Saved/GaitStudio/Reports/build_step2_bs_v2.py",
        ROOT / "Saved/GaitStudio/Tools/build_step3_abp_v2.py",
        ROOT / "Saved/MotionTransfer/Reports/mt_clean_v3_20261222/LookAtPOI_test_relaxed_idle_loop.json",
        ROOT / "Saved/MotionTransfer/Reports/mt_clean_v3_20261222/M_Neutral_Stand_Idle_Break_v01.json",
        ROOT / "Saved/MotionTransfer/Reports/mt_clean_v3_20261222/motion_summary.json",
        ROOT / "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle.uasset",
        ROOT / "Content/Guard/GaitStudio/ABP_GuardGaitSource.uasset",
        ROOT / "Content/Guard/GaitStudio/BS_GuardGaitStand.uasset",
        ROOT / "Source/ThreeBody/ThreeBodyHeroGait.inl",
    ]:
        if p.exists():
            evidence_files[rel(p)] = {k: v for k, v in file_ref(p).items() if k != "path"}

    manifest = load_json(ROOT / "Stage" / "Animation" / "MotionTransfer" / "Selection" / "manifest.json")
    mt_target = manifest.get("target") or {}
    retargeter_cfg = {
        "mode": retargeter.get("mode"),
        "manifest_target_ik_rig": mt_target.get("target_ik_rig"),
        "manifest_template_retargeter": mt_target.get("retargeter_template"),
        "manifest_source_ik_rig": mt_target.get("source_ik_rig"),
        "manifest_target_skeleton": mt_target.get("target_skeleton"),
        "warnings": (retargeter.get("validation") or {}).get("warnings"),
        "chain_map_root": (retargeter.get("chain_map") or {}).get("Root"),
    }

    def token_counts(p, tokens):
        b = p.read_bytes() if p.exists() else b""
        return {t: b.count(t.encode("ascii")) for t in tokens}

    ik_tokens = ["IKRigFBIKSettings", "bAllowStretch", "GlobalPullChainAlpha", "calf_correctiveRoot_l",
                 "calf_correctiveRoot_r", "EPBIKRootBehavior::Free", "EPBIKRootBehavior::PinToInput"]
    ik_manny = ROOT / "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/IK_SKM_Manny_Simple.uasset"
    ik_retarget = ROOT / "Stage/Animation/MotionTransfer/StagedContent/Characters/UE5_Mannequins/Rigs/IK_UE5_Mannequin_Retarget.uasset"
    ik_guard = ROOT / "Content/Guard/Characters/Guard/IK_Guard.uasset"
    ik_rig_string_evidence = {
        "IK_SKM_Manny_Simple": {"path": rel(ik_manny), "tokens": token_counts(ik_manny, ik_tokens)},
        "IK_UE5_Mannequin_Retarget(staged_template_target)": {"path": rel(ik_retarget), "tokens": token_counts(ik_retarget, ik_tokens)},
        "IK_Guard": {"path": rel(ik_guard), "tokens": token_counts(ik_guard, ik_tokens)},
        "interpretation": "Manifest 把重定向目标 IK Rig 指向项目的 IK_SKM_Manny_Simple（带 FBIK 参数、无 calf_correctiveRoot 链）；官方模板目标 IK_UE5_Mannequin_Retarget 带 calf_correctiveRoot 校正链与 PinToInput。这是系统站高压缩的强嫌疑上游原因（需 UE 侧重跑重定向验证，本阶段未改）。",
    }

    report = {
        "schema": 1,
        "tool": "Stage/Animation/IdleRescue/Tools/build_root_cause_report.py",
        "offline_only": True,
        "not_verified_in_ue": True,
        "verdict": "当前 GaitStudio idle 半蹲是动画片段本身（重定向后的 MT_LookAtPOI_test_relaxed_idle_loop）站高被压缩约 10cm、球骨离地约 9cm 所致；不是简单曲线/ControlRig 抖动，也不是玩家把蹲姿误认为站姿。",
        "direct_cause": [
            "ABP_GuardGaitSource 的 Idle SequencePlayer 被替换为 /Game/Guard/MotionTransfer/Anims/MT_LookAtPOI_test_relaxed_idle_loop（build_step3_abp_v2.json sequence_players/readback）。",
            "BS_GuardGaitStand 的 0 速行 9 个样本（Direction -180..180, Speed 0）全部指向同一个 MT_LookAtPOI_test_relaxed_idle_loop（build_step2_bs_v2.json samples_readback[0..8]；当前资产 sha256=9760f317... 与账本一致）。",
            "该片段经 MotionTransfer 重定向到 SK_Mannequin 后的 ground truth：骨盆均值 90.39cm（原生 MM_Idle 102.43cm，低 12cm），foot_l/foot_r 16.31/17.31cm，ball_l/ball_r 8.53/8.82cm（原生 +0.73/+0.75cm），即片段本身 baked-in 屈膝站高压缩。",
            "GaitStudio PIE（v2）实测源骨骼：idle pelvis=93.4cm、ball_l=9.4cm、ball_r=9.8cm；Body 重定向后 CSV：pelvis 92.61cm、膝伸展角 112.17/116.82°、ball 9.13/9.77cm、head 160.45cm —— 与片段 ground truth 一致。",
        ],
        "why_not_curve_or_footik": {
            "curves": {
                "clip_curve_names": idle_curve_names,
                "pie_idle_curves": pie_idle_curves,
                "conclusion": "该 idle 片段只带 face/lookat 曲线（DisableFaceOverride/face__*），没有 contact_l/r、phase、pelvis/leg 修正曲线；接触曲线全 0，不是曲线驱动蹲姿。",
            },
            "controlrig": {
                "build_step3_note": "v2 将 ControlRig(CR_Mannequin_FootIK) Alpha 从 1 设为 0，原因是 FootIK 会把摆动脚钉地。",
                "v1_alpha1_vs_v2_alpha0": {
                    "v1_pelvis_cm": v1["pelvis_above_ground_mean_cm"],
                    "v2_pelvis_cm": v2["pelvis_above_ground_mean_cm"],
                    "v1_knee_ext_lr": [v1["knee_ext_l_mean_deg"], v1["knee_ext_r_mean_deg"]],
                    "v2_knee_ext_lr": [v2["knee_ext_l_mean_deg"], v2["knee_ext_r_mean_deg"]],
                    "v1_ball_cm": [v1["ball_l_mean_cm"], v1["ball_r_mean_cm"]],
                    "v2_ball_cm": [v2["ball_l_mean_cm"], v2["ball_r_mean_cm"]],
                },
                "conclusion": "v1(alpha=1) 与 v2(alpha=0) 都半蹲：v1 FootIK 把脚拉回地面（ball -1.4cm）但骨盆仍低 ~8cm、膝仍屈 ~24°；v2 关闭后暴露片段原始球骨离地 ~9cm 与更深屈膝。关闭 FootIK 不是根因，且不应简单全局恢复 alpha=1（会影响跑步摆脚）。",
            },
        },
        "suspected_upstream_cause": {
            "summary": "MotionTransfer UEFN→SK_Mannequin 重定向输出系统性地把站立类片段骨盆压到 ~88-91cm（原生 102.4cm），且把所有源片段球骨抬到 ~8-9cm；怀疑重定向器目标 IK Rig 被从模板目标 IK_UE5_Mannequin_Retarget 改为项目 FootIK Rig IK_SKM_Manny_Simple，导致 pelvis/腿链平移缩放不正确。",
            "retargeter_info": retargeter_cfg,
            "ik_rig_string_evidence": ik_rig_string_evidence,
            "all_standing_mt_pelvis_heights_cm": {cid: v["mean"] for cid, v in mt_stand.items()},
            "lookatpoi_idle_retarget_verify": {
                "valid": (mt_verify.get("verify") or {}).get("valid"),
                "root_motion_enabled": (mt_verify.get("verify") or {}).get("root_motion_enabled"),
                "root_motion_lock_forced": (mt_verify.get("verify") or {}).get("root_motion_lock_forced"),
                "root_motion_lock_type": (mt_verify.get("verify") or {}).get("root_motion_lock_type"),
                "note": "root 轨道已移除且 root lock ZERO；root 采样全 0。问题不在 root 漂移，而在 pelvis/腿相对 root 的高度被压缩。",
            },
            "not_fixed_here": "本阶段不改 MotionTransfer/源资产/重定向器（另一会话资产 + 需重跑重定向才能验证），优先立即还原原生 MM_Idle 给 idle 与 BS 0 速行；上游重定向器修复作为后续独立任务。",
        },
        "metrics_comparison": {
            "baseline_MM_Idle": {"pelvis_cm": base["pelvis_above_ground_mean_cm"], "knee_ext_lr_deg": [base["knee_ext_l_mean_deg"], base["knee_ext_r_mean_deg"]],
                                  "ball_lr_cm": [base["ball_l_mean_cm"], base["ball_r_mean_cm"]], "foot_lr_cm": [base["foot_l_mean_cm"], base["foot_r_mean_cm"]],
                                  "head_cm": base["head_above_ground_mean_cm"], "sway_cm": {k: v["max_disp_from_mean_cm"] for k, v in base["sway"].items()},
                                  "breathing": base["breathing_proxy"]},
            "gaitstudio_v1": {"pelvis_cm": v1["pelvis_above_ground_mean_cm"], "knee_ext_lr_deg": [v1["knee_ext_l_mean_deg"], v1["knee_ext_r_mean_deg"]],
                               "ball_lr_cm": [v1["ball_l_mean_cm"], v1["ball_r_mean_cm"]], "foot_lr_cm": [v1["foot_l_mean_cm"], v1["foot_r_mean_cm"]],
                               "head_cm": v1["head_above_ground_mean_cm"], "sway_cm": {k: v["max_disp_from_mean_cm"] for k, v in v1["sway"].items()}},
            "gaitstudio_v2": {"pelvis_cm": v2["pelvis_above_ground_mean_cm"], "knee_ext_lr_deg": [v2["knee_ext_l_mean_deg"], v2["knee_ext_r_mean_deg"]],
                               "ball_lr_cm": [v2["ball_l_mean_cm"], v2["ball_r_mean_cm"]], "foot_lr_cm": [v2["foot_l_mean_cm"], v2["foot_r_mean_cm"]],
                               "head_cm": v2["head_above_ground_mean_cm"], "sway_cm": {k: v["max_disp_from_mean_cm"] for k, v in v2["sway"].items()},
                               "breathing": v2["breathing_proxy"]},
            "motiontransfer_idle_clip": mt_idle,
            "deltas": deltas,
        },
        "runtime_evidence": {
            "pie_probe_curves_idle": pie_curves[0][1] if pie_curves else None,
            "pie_smoke_v1_checks": pie_smoke.get("checks"),
            "qa_analysis_idle_sway": {
                "baseline": baseline_analysis.get("idle", {}).get("sway"),
                "gaitstudio_v2": v2_analysis.get("idle", {}).get("sway"),
            },
            "build_step3_sequence_players": build_abp.get("sequence_players"),
            "build_step2_bs_idle_samples": (build_bs.get("samples_readback") or [])[:9],
            "build_step2_bs_non_idle_count": len([s for s in (build_bs.get("samples_readback") or []) if abs(s.get("speed", 0.0)) > 0.01]),
            "probe_ue2_bs_num_samples": (probe_ue2.get("info") or {}).get("bs_num_samples"),
        },
        "proposed_fix": {
            "target_assets_only": ["/Game/Guard/GaitStudio/ABP_GuardGaitSource", "/Game/Guard/GaitStudio/BS_GuardGaitStand"],
            "change_1": "ABP 中原本指向 MT_LookAtPOI_test_relaxed_idle_loop 的 Idle SequencePlayer -> /Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle",
            "change_2": "BS_GuardGaitStand 中 Speed==0 的样本（当前 9 个：Direction -180..180）动画 -> MM_Idle；保留 direction/rate_scale=1.0/镜像/单帧设置、其余 13 个 walk/run/sprint 样本、轴、loop、marker case sync 与 sample_index_with_markers=9。",
            "not_changed": ["ABP_Unarmed", "BS_Idle_Walk_Run", "MM_Idle", "所有 MT_* 片段", "ControlRig alpha=0", "Source/Config/Tools/Content 其它资产", "runtime_tuning.json 运行行为（仅可选元数据补丁）"],
            "why_no_clone": "ThreeBodyHeroGait.inl 的 GaitAbpAssetPath()/GaitAbpClassPath() 硬编码 /Game/Guard/GaitStudio/ABP_GuardGaitSource；LoadTuning 不读取 assets.source_abp_*，新建副本无法在零源码编译/零重启下切换。因此只改已新建的 GaitStudio 资产本身。",
        },
        "evidence_files": evidence_files,
    }
    (REPORTS / "root_cause_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    img = image_evidence()
    img["verification"] = {"referenced_in": "root_cause_report.json", "no_ue": True}
    (REPORTS / "image_evidence.json").write_text(json.dumps(img, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", REPORTS / "root_cause_report.json")
    print("wrote", REPORTS / "image_evidence.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
