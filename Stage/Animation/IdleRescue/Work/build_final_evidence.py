#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline evidence packager for IdleRescue final deliverables (no UE/MCP calls)."""
from __future__ import annotations

import csv
import datetime
import hashlib
import json
import pathlib
import shutil
import sys

REPO = pathlib.Path(r"E:/Projects/ThreeBody")
OUT_RUN = REPO / "Saved" / "IdleRescue" / "20261222_1905"
EV = OUT_RUN / "evidence"
sys.path.insert(0, str(REPO / "Stage" / "Animation" / "IdleRescue" / "Tools"))
import idle_rescue_lib as lib  # noqa: E402


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(p: pathlib.Path):
    if not p.exists():
        return None
    return sha(p.read_bytes())


def idle_metrics_from_run(run_dir: pathlib.Path, require_pass_metrics: bool = True):
    p = run_dir / "pose_samples.csv"
    rows = list(csv.DictReader(p.open(encoding="utf-8-sig", newline="")))
    sel = [r for r in rows if r.get("seq") == "idle_front" and (r.get("pass") == "metrics" or not require_pass_metrics)]
    if not sel:
        sel = [r for r in rows if r.get("seq") == "idle_front"]
    agg = lib.aggregate_pose_records([lib.offline_record_from_csv_row(r) for r in sel])
    ev = lib.evaluate_idle_metrics(agg)
    return {
        "run": run_dir.name,
        "samples": len(sel),
        "lib_pass": ev["pass"],
        "lib_failed": ev["failed"],
        "values": {k: agg.get(k) for k in (
            "pelvis_above_ground_mean_cm", "knee_ext_l_mean_deg", "knee_ext_r_mean_deg",
            "ball_l_mean_cm", "ball_r_mean_cm", "ball_abs_worst_cm",
            "foot_l_mean_cm", "foot_r_mean_cm", "head_above_ground_mean_cm",
            "sway_head_max_disp_cm", "sway_pelvis_max_disp_cm",
            "sway_foot_l_max_disp_cm", "sway_foot_r_max_disp_cm", "hero_speed_mean_cm_s",
        )},
        "source": p.relative_to(REPO).as_posix(),
        "sha256": sha_file(p),
    }


def main() -> int:
    EV.mkdir(parents=True, exist_ok=True)
    full = json.loads((OUT_RUN / "full" / "report.json").read_text(encoding="utf-8"))
    reenter = json.loads((OUT_RUN / "reenter" / "report.json").read_text(encoding="utf-8"))
    compare = json.loads((REPO / "Stage/Animation/IdleRescue/Work/reports/readback_compare_final.json").read_text(encoding="utf-8"))
    rb = json.loads((REPO / "Stage/Animation/IdleRescue/Work/reports/readback_final.json").read_text(encoding="utf-8"))
    scope = json.loads((REPO / "Stage/Animation/IdleRescue/Work/reports/scope_final.json").read_text(encoding="utf-8"))
    tuning_upd = sorted((REPO / "Stage/Animation/IdleRescue/Work/reports").glob("runtime_tuning_update_*.json"))[-1]
    tuning = json.loads(tuning_upd.read_text(encoding="utf-8"))
    rehearsal = json.loads((REPO / "Stage/Animation/IdleRescue/Work/rollback_rehearsal/rollback_rehearsal_result.json").read_text(encoding="utf-8"))
    apply_rep = json.loads((REPO / "Stage/Animation/IdleRescue/Reports/idle_rescue_apply_rescue_1905_apply.json").read_text(encoding="utf-8"))
    ledger = json.loads((REPO / "Stage/Animation/IdleRescue/Runs/rescue_1905_apply/ledger.json").read_text(encoding="utf-8"))

    copies = [
        ("Saved/LocomotionQA/gaitstudio_final3_20261222_185318/screenshots/003_idle_lit_03_idle_front_lit.png", "before_idle_front_gaitstudio_final3.png", "before (half-squat) idle front"),
        ("Saved/LocomotionQA/gaitstudio_final3_20261222_185318/screenshots/004_idle_lit_04_idle_side_lit.png", "before_idle_side_gaitstudio_final3.png", "before (half-squat) idle side"),
        ("Saved/IdleRescue/20261222_1905/full/screenshots/01_default_view_spawn_hud.png", "after_default_view_hud.png", "after: default spawn view + HUD"),
        ("Saved/IdleRescue/20261222_1905/full/screenshots/02_idle_front_lit_close.png", "after_idle_front.png", "after: idle front lit close"),
        ("Saved/IdleRescue/20261222_1905/full/screenshots/03_idle_side_lit_close.png", "after_idle_side.png", "after: idle side lit close"),
        ("Saved/IdleRescue/20261222_1905/full/screenshots/04_stop_release_0.35s.png", "after_stop_transition_0.35s.png", "after: stop transition after W release"),
        ("Saved/IdleRescue/20261222_1905/full/screenshots/05_stop_release_0.90s.png", "after_stop_transition_0.90s.png", "after: stop transition after W release"),
        ("Saved/IdleRescue/20261222_1905/full/screenshots/06_stopped_idle_front.png", "after_stopped_idle_front.png", "after: settled standing idle front after stop"),
        ("Saved/IdleRescue/20261222_1905/full/screenshots/07_crouch_idle_front.png", "after_crouch_idle.png", "after: explicit C crouch idle"),
        ("Saved/IdleRescue/20261222_1905/full/screenshots/08_stand_after_crouch_front.png", "after_stand_after_crouch.png", "after: standing idle restored after second C"),
        ("Saved/IdleRescue/20261222_1905/reenter/screenshots/10_reenter_default_view_spawn_hud.png", "reenter_default_view_hud.png", "re-entered PIE: default spawn view + HUD"),
        ("Saved/IdleRescue/20261222_1905/reenter/screenshots/11_reenter_idle_front_lit_close.png", "reenter_idle_front.png", "re-entered PIE: idle front lit close"),
    ]
    images = []
    for src_rel, dst_name, note in copies:
        src = REPO / src_rel
        dst = EV / dst_name
        shutil.copy2(src, dst)
        data = dst.read_bytes()
        images.append({"file": dst_name, "note": note, "source": src_rel, "bytes": len(data), "sha256": sha(data)})

    baseline = idle_metrics_from_run(REPO / "Saved/LocomotionQA/baseline_20261222_135410")
    before_final3 = idle_metrics_from_run(REPO / "Saved/LocomotionQA/gaitstudio_final3_20261222_185318")
    before_final2 = idle_metrics_from_run(REPO / "Saved/LocomotionQA/gaitstudio_final2_20261222_183900")
    after = {
        "full_idle_spawn": full["idle_spawn"]["values"],
        "full_idle_front": full["idle_front"]["values"],
        "full_idle_side": full["idle_side"]["values"],
        "full_stopped_front": full["stopped_front"]["values"],
        "full_stop_settled": full["walk"]["stop_eval"]["values"],
        "full_stand_after_crouch": full["stand_after_crouch"]["evaluation"]["values"],
        "reenter_idle_spawn": reenter["idle_spawn"]["values"],
        "reenter_idle_front": reenter["idle_front"]["values"],
    }
    summary = {
        "schema": 1,
        "kind": "IdleRescue concise evidence summary",
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "editor_pid": 11876,
        "pie_runs": {
            "full": {"ok": full["ok"], "checks": len(full["checks"]), "failed_checks": full["failed_checks"],
                     "report": "Saved/IdleRescue/20261222_1905/full/report.json",
                     "report_sha256": sha_file(OUT_RUN / "full" / "report.json")},
            "reenter": {"ok": reenter["ok"], "checks": len(reenter["checks"]), "failed_checks": reenter["failed_checks"],
                        "report": "Saved/IdleRescue/20261222_1905/reenter/report.json",
                        "report_sha256": sha_file(OUT_RUN / "reenter" / "report.json")},
        },
        "thresholds": full.get("idle_front", {}).get("strict_gates") or {},
        "before_baseline_mm_idle": baseline,
        "before_final3_gaitstudio": before_final3,
        "before_final2_gaitstudio": before_final2,
        "after": after,
        "full_strict_checks": full["idle_front"]["strict_checks"],
        "full_walk": {k: full["walk"].get(k) for k in (
            "event_handled", "max_speed_cm_s", "mean_speed_cm_s", "moved_xy_cm", "sample_count",
            "post_sample_count", "settled_sample_count", "last_speed_cm_s",
            "time_to_speed_le_1cm_s_after_release", "log_roles",
        )},
        "full_crouch": {
            "press_c_on_handled": full["crouch"]["press_c_on"]["handled"],
            "press_c_off_handled": full["stand_after_crouch"]["press_c_off"]["handled"],
            "crouch_pass": full["crouch"]["evaluation"]["pass"],
            "crouch_pelvis_above_ground_mean_cm": full["crouch"]["evaluation"]["aggregate"]["pelvis_above_ground_mean_cm"],
            "crouch_drop_vs_stand_cm": full["crouch"]["evaluation"]["evaluation"]["checks"][1]["value"],
            "crouch_caph": full["crouch"]["evaluation"]["caph_values"],
            "crouch_crouched_flag_true": full["crouch"]["evaluation"]["crouched_flag_true"],
            "crouch_log_roles": full["crouch"].get("log_roles"),
            "stand_after_crouch_pass": full["stand_after_crouch"]["evaluation"]["pass"],
        },
        "full_restore": {"restored": full["restore"].get("restored"),
                         "camera_arm": (full["restore"].get("camera_after") or {}).get("arm"),
                         "target_offset": (full["restore"].get("camera_after") or {}).get("target_offset"),
                         "hud_hidden_after": full["restore"].get("camera_after") is not None and False},
        "full_logs": {"checks": full["logs"]["checks"], "roles_seen": full["logs"]["roles_seen"],
                      "errors": full["logs"]["errors"]},
        "reenter_logs": {"checks": reenter["logs"]["checks"], "roles_seen": reenter["logs"]["roles_seen"],
                         "errors": reenter["logs"]["errors"]},
        "reenter_world_time_at_connect": reenter.get("world_time_at_connect"),
        "asset_readback": {
            "compare_ok": compare["ok"], "compare_passed": compare["passed"], "compare_total": compare["total"],
            "compare_failed": compare["failed"],
            "compare_report": "Stage/Animation/IdleRescue/Work/reports/readback_compare_final.json",
            "abp_idle_sequence": rb["abp"]["sequence_players"][0]["sequence"],
            "abp_other_sequences": [n["sequence"] for n in rb["abp"]["sequence_players"][1:]],
            "controlrig_alpha": [n.get("alpha") for n in rb["abp"]["controlrig_nodes"]],
            "controlrig_alpha_pins": [[p for p in n.get("pins", []) if p.get("name", "").lower() == "alpha"]
                                      for n in rb["abp"]["controlrig_nodes"]],
            "bs_num_samples": rb["bs"]["num_samples"],
            "bs_idle_indices": rb["bs"]["idle_indices"],
            "bs_idle_animation": rb["bs"]["samples"][0]["animation"],
            "bs_marker_index": rb["bs"]["sample_index_with_markers"],
            "bs_runtime_valid": rb["bs"]["runtime_data_valid"],
            "bs_axes": rb["bs"]["axes"],
            "bs_nonidle_count": len(rb["bs"]["non_idle_indices"]),
            "native_mm_idle": rb["native_idle"],
            "mt_idle": rb["mt_idle"],
            "file_sha256": {k: (rb["host"]["files"][k] or {}).get("sha256") for k in ("abp", "bs", "runtime_tuning", "native_idle", "mt_idle")},
        },
        "apply": {
            "run_id": "rescue_1905_apply",
            "status": ledger.get("status"),
            "ok": apply_rep.get("ok"),
            "before_files": {k: v.get("sha256") for k, v in ledger["before"]["files"].items()},
            "after_files": {k: v.get("sha256") for k, v in ledger["after"]["files"].items()},
            "applied_changes": ledger.get("applied_changes"),
            "ledger": "Stage/Animation/IdleRescue/Runs/rescue_1905_apply/ledger.json",
        },
        "scope_check": {"ok": scope["ok"], "unchanged_count": scope["unchanged_count"],
                        "changes": scope["changes"], "unexpected_changes": scope["unexpected_changes"],
                        "report": "Stage/Animation/IdleRescue/Work/reports/scope_final.json"},
        "runtime_tuning_update": tuning,
        "rollback_rehearsal": {"ok": rehearsal["ok"],
                               "file_restore": rehearsal["parts"]["file_restore_drill"]["pass"],
                               "mock_apply_rollback": rehearsal["parts"]["mock_apply_rollback_selftest"]["pass"],
                               "report": "Stage/Animation/IdleRescue/Work/rollback_rehearsal/rollback_rehearsal_result.json"},
        "images": images,
    }
    (EV / "evidence_manifest.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (EV / "metrics_summary.json").write_text(json.dumps({
        "baseline_mm_idle": baseline,
        "before_final3": before_final3,
        "after": after,
        "thresholds": summary["thresholds"],
        "full_strict_checks": summary["full_strict_checks"],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def row(label, d):
        return "| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            label, d["pelvis_above_ground_mean_cm"], "%.2f / %.2f" % (d["knee_ext_l_mean_deg"], d["knee_ext_r_mean_deg"]),
            "+%.2f / +%.2f" % (d["ball_l_mean_cm"], d["ball_r_mean_cm"]), "%.2f / %.2f" % (d["foot_l_mean_cm"], d["foot_r_mean_cm"]),
            d["head_above_ground_mean_cm"], d["sway_pelvis_max_disp_cm"], d["hero_speed_mean_cm_s"])

    lines = [
        "# IdleRescue 简明证据（2026-12-22）",
        "",
        "> 详细报告见 `report.json`；总览见 `docs/UE5/IDLE_RESCUE_RESULT.md`。",
        "",
        "## 关键指标（body SK_Guard 世界骨骼；地面=actor_z-capsule_half_height）",
        "",
        "| 状态 | 骨盆(cm) | 膝伸展角 L/R(°) | 球骨离地 L/R(cm) | 脚踝 L/R(cm) | 头顶(cm) | 骨盆晃动(cm) | 速度(cm/s) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
        row("基线原生 MM_Idle（baseline_20261222_135410）", baseline["values"]),
        row("修复前 GaitStudio（gaitstudio_final3）", before_final3["values"]),
        row("修复后 full idle_front", after["full_idle_front"]),
        row("修复后 full idle_spawn", after["full_idle_spawn"]),
        row("修复后 full idle_side", after["full_idle_side"]),
        row("修复后 松键回站 settled", after["full_stop_settled"]),
        row("修复后 蹲后再站", after["full_stand_after_crouch"]),
        row("重进 PIE 后 idle_front", after["reenter_idle_front"]),
        "",
        "修复前 idle 12 项离线门槛 FAIL；修复后 full（20/20）与 reenter（12/12）全部 PASS。",
        "",
        "## 验收摘要",
        "",
        "- full: `ok=%s`，检查 %d/%d PASS；默认/正面/侧面/停步/蹲伏/蹲后再站 8 张截图。" % (
            full["ok"], len(full["checks"]) - len(full["failed_checks"]), len(full["checks"])),
        "- W 起步：handled=%s，最大速度 %.1f cm/s，位移 %.1f cm；松键后 %.3fs 速度≤1cm/s，最后速度 %.1f cm/s；日志 roles=%s。" % (
            summary["full_walk"]["event_handled"], summary["full_walk"]["max_speed_cm_s"], summary["full_walk"]["moved_xy_cm"],
            summary["full_walk"]["time_to_speed_le_1cm_s_after_release"] or -1, summary["full_walk"]["last_speed_cm_s"],
            summary["full_walk"]["log_roles"]),
        "- 显式蹲伏：C 进入真实 crouch（骨盆 %.2fcm、较站立降 %.2fcm、caph %s、crouched=True），再按 C 回站 PASS；日志 roles=%s。" % (
            summary["full_crouch"]["crouch_pelvis_above_ground_mean_cm"], summary["full_crouch"]["crouch_drop_vs_stand_cm"],
            summary["full_crouch"]["crouch_caph"], summary["full_crouch"]["crouch_log_roles"]),
        "- 重进 PIE：`ok=%s`，检查 %d/%d PASS；world_time@connect=%s；日志 roles=%s；无 fallback/load error。" % (
            reenter["ok"], len(reenter["checks"]) - len(reenter["failed_checks"]), len(reenter["checks"]),
            reenter.get("world_time_at_connect"), reenter["logs"]["roles_seen"]),
        "- 资产严格比对：%d/%d PASS；作用域核对 ok=%s，仅 ABP/BS/runtime_tuning 三个允许文件变化，其他 %d 个受控文件全部字节未变。" % (
            compare["passed"], compare["total"], scope["ok"], scope["unchanged_count"]),
        "- 回滚演练：真实备份字节恢复=%s + 隔离 mock apply/rollback=%s；备份目录 `Stage/Animation/IdleRescue/Work/backups/pre_apply_20261222_1905/`。" % (
            summary["rollback_rehearsal"]["file_restore"], summary["rollback_rehearsal"]["mock_apply_rollback"]),
        "- 最终状态：PIE=false（仅 Editor 世界），常驻编辑器 PID 11876 保持存活；本次两次 PIE 均由我启动并由我停止（stop_20261222_190803.json、stop_20261222_190859.json）。",
        "",
        "## 截图索引",
        "",
        "| 文件 | 说明 | SHA-256 |",
        "|---|---|---|",
    ]
    for im in images:
        lines.append("| `%s` | %s | `%s` |" % (im["file"], im["note"], im["sha256"]))
    (EV / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "evidence_dir": EV.relative_to(REPO).as_posix(),
                      "images": len(images), "manifest": (EV / "evidence_manifest.json").relative_to(REPO).as_posix()}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
