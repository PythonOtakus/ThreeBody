#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only PIE verifier for the idle rescue (official resident editor MCP only).

Prerequisites (performed by the scheduling session, NOT by this tool):
  * resident editor already open; embedded Selected Viewport PIE already running
  * Stage/Animation/IdleRescue/Tools/run_ue_idle_rescue.py --mode apply already applied and read back

What it does:
  * connects to the resident official MCP endpoint and verifies PID + project directory
  * refuses if PIE is not running (never starts PIE/windows/processes)
  * samples HeroNext_Body/ HeroNext_Source bones for --duration seconds with no input
  * evaluates Stage/Animation/IdleRescue thresholds (stand height, knee extension, ball/ankle contact,
    head height, natural idle breathing/sway, stillness) + log checks
  * optional --with-crouch: injects a real C key press through official InputToolset.ApplyInput,
    samples crouch idle, evaluates true-crouch regression, then presses C again in finally
  * writes report.json + raw samples under --out-dir (default Stage/Animation/IdleRescue/Reports/pie_<stamp>)
  * read-only w.r.t. assets/project files; never edits Source/Content/Config/Tools
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys
import time
from typing import Any, Dict, List

TOOLS_DIR = pathlib.Path(__file__).resolve().parent
STAGE = TOOLS_DIR.parent
REPO = STAGE.parents[2]
sys.path.insert(0, str(TOOLS_DIR))
sys.path.insert(0, str(REPO / "Tools" / "ResidentReview"))
import idle_rescue_lib as lib  # noqa: E402
import resident_mcp as rm  # noqa: E402

LOG_PATH = REPO / "Saved" / "Logs" / "ThreeBody.log"
BONES = [
    "root", "pelvis", "spine_03", "spine_04", "spine_05", "neck_01", "head",
    "thigh_l", "calf_l", "foot_l", "ball_l",
    "thigh_r", "calf_r", "foot_r", "ball_r",
    "hand_l", "hand_r",
]

SAMPLE_CODE = r'''
import unreal, json, time
BONES = __BONES__
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
hero = unreal.GameplayStatics.get_player_character(w, 0) if w is not None else None
out = {"world": w is not None, "hero": hero is not None, "wall": round(time.time(), 4)}
if hero is not None:
    comps = {c.get_name(): c for c in hero.get_components_by_class(unreal.SceneComponent)}
    body = comps.get("HeroNext_Body"); src = comps.get("HeroNext_Source"); head = comps.get("HeroNext_Head")
    W = unreal.RelativeTransformSpace.RTS_WORLD
    def b(bn):
        try:
            t = body.get_socket_transform(bn, W).translation
            return [round(float(t.x), 3), round(float(t.y), 3), round(float(t.z), 3)]
        except Exception:
            return None
    out["bones"] = {bn: b(bn) for bn in BONES}
    def pname(o):
        try: return o.get_path_name()
        except Exception: return None
    def cname(o):
        try: return o.get_class().get_name()
        except Exception: return None
    if src is not None:
        d = {"class": cname(src), "anim_instance_class": cname(src.get_anim_instance())}
        try: d["anim_mode"] = str(src.get_editor_property("animation_mode"))
        except Exception as e: d["anim_mode_err"] = repr(e)
        try: d["tick_enabled"] = bool(src.is_component_tick_enabled())
        except Exception: pass
        inst = src.get_anim_instance()
        if inst is not None:
            for prop in ["ShouldMove", "GroundSpeed", "Direction", "IsFalling"]:
                try: d[prop] = str(inst.get_editor_property(prop))
                except Exception:
                    try: d[prop] = str(getattr(inst, prop.lower()))
                    except Exception: pass
            for c in ["contact_l", "contact_r", "movedata_speed", "DisableFaceOverride"]:
                try: d["curve_" + c] = round(float(inst.get_curve_value(unreal.Name(c))), 3)
                except Exception: pass
        out["source"] = d
    if body is not None:
        d = {"class": cname(body), "anim_instance_class": cname(body.get_anim_instance())}
        try: d["num_bones"] = int(body.get_num_bones())
        except Exception: pass
        out["body"] = d
    if head is not None:
        out["head"] = {"anim_instance_class": cname(head.get_anim_instance())}
    loc = hero.get_actor_location(); rot = hero.get_actor_rotation(); vel = hero.get_velocity()
    cap = hero.get_component_by_class(unreal.CapsuleComponent)
    move = hero.get_component_by_class(unreal.CharacterMovementComponent)
    try: caph = float(cap.get_unscaled_capsule_half_height())
    except Exception: caph = None
    out["loc"] = [round(float(loc.x), 2), round(float(loc.y), 2), round(float(loc.z), 2)]
    out["yaw"] = round(float(rot.yaw), 2)
    out["vel"] = [round(float(vel.x), 2), round(float(vel.y), 2), round(float(vel.z), 2)]
    out["speed2d"] = round((float(vel.x) ** 2 + float(vel.y) ** 2) ** 0.5, 3)
    out["caph"] = caph
    out["ground_z"] = round(float(loc.z) - caph, 3) if caph is not None else None
    try: out["crouched"] = bool(hero.is_crouched)
    except Exception: out["crouched"] = None
    try: out["falling"] = bool(move.is_falling())
    except Exception: out["falling"] = None
json.dumps(out, ensure_ascii=False)
'''.replace("__BONES__", json.dumps(BONES))


def unwrap(v: Any) -> Any:
    if isinstance(v, dict) and set(v.keys()) == {"returnValue"}:
        v = v["returnValue"]
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return None
        try:
            return json.loads(s)
        except Exception:
            return v
    return v


def py_call(client: "rm.ResidentMcpClient", code: str, attempts: int = 3) -> Any:
    last = None
    for k in range(attempts):
        try:
            return unwrap(client.execute_python(code))
        except Exception as e:
            last = e
            s = str(e).lower()
            if k + 1 < attempts and any(t in s for t in ("slow task", "blocks editor", "timeout", "timed out", "busy")):
                time.sleep(0.5)
                continue
            raise
    raise last if last else RuntimeError("execute_python failed")


def take_sample(client, timeout_note=None) -> Dict[str, Any]:
    d = py_call(client, SAMPLE_CODE)
    if not isinstance(d, dict):
        raise RuntimeError("bad PIE sample result: %r" % (str(d)[:250],))
    d["host_time"] = round(time.time(), 4)
    return d


def sample_for(client, seconds: float, interval: float) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    t0 = time.time()
    while time.time() - t0 < max(0.0, seconds):
        try:
            rows.append(take_sample(client))
        except Exception as e:
            rows.append({"error": repr(e), "host_time": round(time.time(), 4)})
        time.sleep(max(0.0, interval))
    return rows


def valid_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for r in rows:
        if r.get("hero") and isinstance(r.get("bones"), dict) and r.get("ground_z") is not None:
            missing = [b for b in lib.CORE_BONES + ["hand_l", "hand_r", "spine_04"] if not r["bones"].get(b)]
            if not missing:
                out.append(r)
    return out


def rows_to_records(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    recs = []
    for r in rows:
        recs.append({
            "bones": r["bones"],
            "ground_z": float(r["ground_z"]),
            "speed": float(r.get("speed2d", 0.0) or 0.0),
            "crouched": bool(r.get("crouched")),
            "anim": (r.get("source") or {}).get("anim_instance_class"),
        })
    return recs


def read_log_slice(log_start_size: int) -> Dict[str, Any]:
    if not LOG_PATH.exists():
        return {"exists": False, "lines": [], "slice": []}
    txt = LOG_PATH.read_text(encoding="utf-8", errors="replace")
    idx = txt.rfind("ThreeBodyHeroNext: HERO_LOAD_REQUEST")
    sl = txt[idx:] if idx >= 0 else txt[log_start_size:]
    keys = ("HERO_GAIT", "HERO_ANIM", "HERO_LOAD_DONE", "HERO_STATE", "HERO_BUILD", "HERO_LOAD_ERROR")
    lines = [ln for ln in sl.splitlines() if any(k in ln for k in keys)]
    return {
        "exists": True,
        "from_last_load_request": idx >= 0,
        "slice": lines[-260:],
        "gait": [ln for ln in lines if "HERO_GAIT" in ln][-160:],
        "errors": [ln for ln in lines if any(k in ln for k in ("HERO_LOAD_ERROR", "HERO_GAIT_FALLBACK", "HERO_GAIT_MONTAGE_FAIL", "HERO_GAIT_SEQ_SKIP"))][-60:],
    }


def log_checks(log: Dict[str, Any], first: Dict[str, Any]) -> Dict[str, Any]:
    gait = log.get("gait") or []
    src = first.get("source") or {}
    body = first.get("body") or {}
    checks = {
        "source_anim_instance_abp": "ABP_GuardGaitSource_C" in (src.get("anim_instance_class") or ""),
        "source_animation_mode_blueprint": "AnimationBlueprint" in (src.get("anim_mode") or ""),
        "source_tick_enabled": bool(src.get("tick_enabled")),
        "body_anim_instance_abp_guard": "ABP_Guard" in (body.get("anim_instance_class") or ""),
        "log_driver_ready_abp": any("HERO_GAIT_READY" in l and "driver=abp" in l and "ABP_GuardGaitSource" in l for l in gait),
        "log_no_fallback": not any("HERO_GAIT_FALLBACK" in l for l in gait),
        "log_no_montage_fail": not any("HERO_GAIT_MONTAGE_FAIL" in l for l in gait),
        "log_idle_role_seen": any("HERO_GAIT driver=abp role=idle" in l for l in gait),
    }
    return checks


def fail_out(report: Dict[str, Any], out_dir: pathlib.Path, code: int = 1) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report.get("ok"), "refused": report.get("refused"), "errors": report.get("errors")}, ensure_ascii=False))
    return code


def main() -> int:
    ap = argparse.ArgumentParser(description="Read-only PIE verifier for Stage/Animation/IdleRescue")
    ap.add_argument("--expected-pid", type=int, required=True)
    ap.add_argument("--url", default=rm.DEFAULT_URL)
    ap.add_argument("--timeout", type=float, default=60.0)
    ap.add_argument("--duration", type=float, default=2.5)
    ap.add_argument("--interval", type=float, default=0.05)
    ap.add_argument("--settle", type=float, default=1.0, help="seconds to wait after connecting before idle sampling (PIE warmup)")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--tag", default="idle_rescue")
    ap.add_argument("--with-crouch", action="store_true", help="also test real crouch idle (presses C twice and restores)")
    ap.add_argument("--crouch-settle", type=float, default=0.9)
    ap.add_argument("--crouch-duration", type=float, default=1.0)
    args = ap.parse_args()

    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = pathlib.Path(args.out_dir) if args.out_dir else (STAGE / "Reports" / ("pie_%s_%s" % (args.tag, stamp)))
    out_dir.mkdir(parents=True, exist_ok=True)
    log_start = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
    report: Dict[str, Any] = {
        "schema": 1,
        "tool": "Stage/Animation/IdleRescue/Tools/verify_idle_rescue_pie.py",
        "offline_only": False,
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "expected_pid": args.expected_pid,
        "thresholds": lib.THRESHOLDS,
        "crouch_thresholds": lib.CROUCH_THRESHOLDS,
        "ok": False,
        "errors": [],
        "checks": {},
    }
    try:
        obs = rm.ResidentMcpClient(args.url, args.expected_pid, args.timeout).connect()
    except Exception as e:
        report["errors"].append("MCP connect/verify failed: %r" % (e,))
        return fail_out(report, out_dir, 2)
    try:
        if not obs.is_pie_running():
            report["refused"] = "PIE is not running; start embedded Selected Viewport PIE via the scheduling session first (this tool never starts PIE)."
            return fail_out(report, out_dir, 2)
        pie_worlds = rm.pie_worlds_summary(obs.list_worlds())
        pie = rm.get_pie_world(obs)
        if not pie:
            report["refused"] = "no capturable PIE world found"
            return fail_out(report, out_dir, 2)
        ref = (pie.get("world") or {}).get("refPath")
        report["pie_world"] = {"refPath": ref, "pieWorlds": pie_worlds}
    except Exception as e:
        report["errors"].append("MCP PIE state query failed: %r" % (e,))
        return fail_out(report, out_dir, 2)

    # ---------------- idle sampling
    if args.settle > 0:
        time.sleep(float(args.settle))
    try:
        idle_rows = sample_for(obs, args.duration, args.interval)
    except Exception as e:
        report["errors"].append("idle sampling failed: %r" % (e,))
        return fail_out(report, out_dir, 1)
    (out_dir / "samples_idle.json").write_text(json.dumps(idle_rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    vrows = valid_rows(idle_rows)
    if len(vrows) < 8:
        report["errors"].append("insufficient valid idle samples: %d (of %d; hero/PIE ready?)" % (len(vrows), len(idle_rows)))
        report["sample_errors"] = [r.get("error") for r in idle_rows if r.get("error")][:10]
        return fail_out(report, out_dir, 1)
    idle_records = rows_to_records(vrows)
    idle_agg = lib.aggregate_pose_records(idle_records)
    idle_eval = lib.evaluate_idle_metrics(idle_agg)
    report["idle"] = {"sample_count": len(vrows), "aggregate": idle_agg, "evaluation": idle_eval}
    # If hero started crouched, standing checks are invalid
    if all(r.get("crouched") for r in vrows):
        report["errors"].append("hero is crouched during the idle standing sample; uncrouch (C) and re-run")
    # ---------------- logs + instance checks
    log = read_log_slice(log_start)
    lchk = log_checks(log, vrows[0])
    report["logs"] = {"checks": lchk, "error_lines": log.get("errors"), "gait_lines_tail": (log.get("gait") or [])[-25:]}
    report["checks"].update(lchk)
    # ---------------- optional crouch regression
    if args.with_crouch:
        actor = None
        crouch_section: Dict[str, Any] = {"requested": True}
        try:
            actor = rm.ResidentMcpClient(args.url, args.expected_pid, args.timeout).connect()
            def press_c(hold: float = 0.08):
                return actor.apply_input([{"key": {"keyName": "C"}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}}],
                                         duration=hold, world_ref=ref)
            crouch_section["press_c_1"] = press_c()
            time.sleep(max(0.2, args.crouch_settle))
            crows = sample_for(obs, args.crouch_duration, args.interval)
            cv = valid_rows(crows)
            crouch_section["sample_count"] = len(cv)
            crouch_section["crouched_flag_true"] = any(bool(r.get("crouched")) for r in cv)
            if len(cv) >= 4:
                cagg = lib.aggregate_pose_records(rows_to_records(cv))
                ceval = lib.evaluate_crouch_metrics(cagg, idle_agg)
                crouch_section.update({"aggregate": cagg, "evaluation": ceval})
            else:
                crouch_section["error"] = "insufficient crouch samples"
            log2 = read_log_slice(log_start)
            crouch_section["log_crouch_idle_seen"] = any("HERO_GAIT driver=abp role=crouch_idle" in l for l in (log2.get("gait") or []))
            crouch_section["log_no_fallback_after_crouch"] = not any("HERO_GAIT_FALLBACK" in l for l in (log2.get("gait") or []))
            (out_dir / "samples_crouch.json").write_text(json.dumps(crows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        except Exception as e:
            crouch_section["error"] = repr(e)
        finally:
            if actor is not None:
                try:
                    crouch_section["press_c_2_restore"] = actor.apply_input(
                        [{"key": {"keyName": "C"}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}}], duration=0.08, world_ref=ref)
                except Exception as e:
                    crouch_section["press_c_2_error"] = repr(e)
        report["crouch"] = crouch_section

    # ---------------- verdict
    checks = report["checks"]
    instance_ok = all(bool(checks.get(k)) for k in (
        "source_anim_instance_abp", "source_animation_mode_blueprint",
        "body_anim_instance_abp_guard", "log_driver_ready_abp", "log_no_fallback", "log_no_montage_fail"))
    # log_idle_role_seen / tick are recorded; missing idle role line is a soft log issue only if HERO_GAIT is absent? keep hard:
    log_idle_ok = bool(checks.get("log_idle_role_seen"))
    ok = bool(idle_eval["pass"] and instance_ok and log_idle_ok and not (all(r.get("crouched") for r in vrows)))
    if args.with_crouch:
        cs = report.get("crouch") or {}
        ceval = cs.get("evaluation") or {}
        crouch_ok = bool(ceval.get("pass")) and bool(cs.get("log_crouch_idle_seen")) and bool(cs.get("log_no_fallback_after_crouch")) and bool(cs.get("crouched_flag_true"))
        cs["pass"] = crouch_ok
        if not crouch_ok:
            ok = False
            report["errors"].append("crouch regression check failed: %r" % (ceval.get("failed"),))
    report["instance_and_logs_pass"] = bool(instance_ok and log_idle_ok)
    if not instance_ok:
        report["errors"].append("ABP instance/log checks failed: %r" % ([k for k in ("source_anim_instance_abp", "source_animation_mode_blueprint",
                                                                                   "body_anim_instance_abp_guard", "log_driver_ready_abp",
                                                                                   "log_no_fallback", "log_no_montage_fail") if not checks.get(k)],))
    if not idle_eval["pass"]:
        report["errors"].append("idle thresholds failed: %r" % (idle_eval["failed"],))
    if not log_idle_ok:
        report["errors"].append("log did not show HERO_GAIT driver=abp role=idle")
    report["ok"] = bool(ok and not report["errors"])
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # console summary
    print("IdleRescue PIE verify: ok=%s samples=%d out=%s" % (report["ok"], len(vrows), out_dir))
    print("  pelvis=%.2fcm knee_ext=%.1f/%.1f deg ball=%.2f/%.2f cm foot=%.2f/%.2f cm head=%.2f cm" % (
        idle_agg["pelvis_above_ground_mean_cm"], idle_agg["knee_ext_l_mean_deg"], idle_agg["knee_ext_r_mean_deg"],
        idle_agg["ball_l_mean_cm"], idle_agg["ball_r_mean_cm"], idle_agg["foot_l_mean_cm"], idle_agg["foot_r_mean_cm"],
        idle_agg["head_above_ground_mean_cm"]))
    print("  sway(pelvis/head/hand_l/foot_l)=%.3f/%.3f/%.3f/%.3f cm  speed=%.3f cm/s" % (
        idle_agg["sway_pelvis_max_disp_cm"], idle_agg["sway_head_max_disp_cm"], idle_agg["sway_hand_l_max_disp_cm"],
        idle_agg["sway_foot_l_max_disp_cm"], idle_agg["hero_speed_mean_cm_s"]))
    for c in idle_eval["checks"]:
        if not c["pass"]:
            print("  FAIL %s value=%r expected [%r, %r]" % (c["id"], c["value"], c["min"], c["max"]))
    for k, v in checks.items():
        if not v:
            print("  FAIL %s" % k)
    if args.with_crouch:
        cs = report.get("crouch") or {}
        ca = cs.get("aggregate") or {}
        print("  crouch: pass=%s pelvis=%.2fcm drop=%.2fcm logs=%s samples=%s" % (
            cs.get("pass"), ca.get("pelvis_above_ground_mean_cm", -1),
            idle_agg["pelvis_above_ground_mean_cm"] - ca.get("pelvis_above_ground_mean_cm", 0),
            cs.get("log_crouch_idle_seen"), cs.get("sample_count")))
    if report["errors"]:
        for e in report["errors"]:
            print("  ERROR:", e)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
