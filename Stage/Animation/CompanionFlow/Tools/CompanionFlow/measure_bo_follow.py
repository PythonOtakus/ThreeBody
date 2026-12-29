#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CompanionFlow in-resident-PIE measurement for Bo follow locomotion (uses official local MCP only).

Preconditions (performed by the scheduling/integration session, NOT by this tool):
  * the single resident UnrealEditor (PID passed via --expected-pid) is already running
  * an embedded Selected Viewport PIE is already running a fresh session at spawn
  * the merged candidate has been Live-Coded (Follower patch; optional Wardrobe patch) and PIE restarted
This tool NEVER starts/stops PIE, never restarts/closes the editor, never compiles, never edits assets/source.
It drives real game input (E/W/A/S via InputToolset.ApplyInput) and writes only to Saved/ResidentReview/.

Outputs: Saved/ResidentReview/companionflow_<stamp>/summary.json, samples_*.json, shots/*.png, log_slice.txt
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import sys
import threading
import time

sys.dont_write_bytecode = True


def find_project_root(start: pathlib.Path) -> pathlib.Path:
    for p in [start] + list(start.parents):
        if (p / "ThreeBody.uproject").exists() and (p / "Source").exists():
            return p
    raise RuntimeError("ThreeBody project root not found")


ROOT = find_project_root(pathlib.Path(__file__).resolve().parent)
sys.path.insert(0, str(ROOT / "Tools" / "ResidentReview"))
from resident_mcp import (  # noqa: E402
    ResidentMcpClient, add_common_args, extract_png_bytes, get_pie_world, iso_now,
)

TS_PY = "editor_toolset.toolsets.python_scripting.PythonScriptingTools"
TS_CAPTURE = "SceneCaptureToolset.SceneCaptureToolset"
LOG_PATH = ROOT / "Saved" / "Logs" / "ThreeBody.log"
COMPANION_VANTAGE = (-69584.0, 19788.0)
BONES = ["root", "pelvis", "spine_05", "head", "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r", "ball_l", "ball_r"]

_STATE = r'''
import unreal, json, traceback

out = {}
def vec(v): return [round(float(v.x), 3), round(float(v.y), 3), round(float(v.z), 3)]
def rot(r): return [round(float(r.pitch), 3), round(float(r.yaw), 3), round(float(r.roll), 3)]
def path_of(o):
    try: return o.get_path_name() if o is not None else None
    except Exception as ex: return "ERR:" + str(ex)
def prop(o, n, d=None):
    try: return o.get_editor_property(n)
    except Exception: return d

try:
    w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
    if w is None:
        w = unreal.EditorLevelLibrary.get_game_world()
    hero = unreal.GameplayStatics.get_player_character(w, 0)
    pc = unreal.GameplayStatics.get_player_controller(w, 0)
    out["world"] = w.get_path_name() if w else None
    out["gameTime"] = round(float(unreal.GameplayStatics.get_time_seconds(w)), 4)
    out["heroLoc"] = vec(hero.get_actor_location()) if hero else None
    out["heroRot"] = rot(hero.get_actor_rotation()) if hero else None
    out["controlRot"] = rot(pc.get_control_rotation()) if pc else None
    out["viewTarget"] = pc.get_view_target().get_name() if pc and hasattr(pc, "get_view_target") and pc.get_view_target() else None
    bo = None
    for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor):
        if a.get_class().get_name().startswith("BP_Bo"):
            bo = a
            break
    out["boFound"] = bo is not None
    if bo is not None:
        out["boName"] = bo.get_name()
        out["boClass"] = bo.get_class().get_name()
        out["boLoc"] = vec(bo.get_actor_location())
        out["boRot"] = rot(bo.get_actor_rotation())
        pmcs = []
        for c in bo.get_components_by_class(unreal.ProceduralMeshComponent):
            e = {"name": c.get_name(), "visible": bool(c.is_visible())}
            try:
                par = c.get_attach_parent()
                e["attachParent"] = par.get_name() if par else None
            except Exception: pass
            pmcs.append(e)
        out["wardrobePMCs"] = pmcs
        body = None
        for c in bo.get_components_by_class(unreal.SkeletalMeshComponent):
            mp = path_of(c.get_skinned_asset()) or ""
            if "SKM_MHC_Bo_Candidate_BodyMesh" in mp:
                body = c
                break
        if body is not None:
            out["bodyName"] = body.get_name()
            out["bodyMesh"] = path_of(body.get_skinned_asset())
            out["bodyLods"] = int(body.get_num_lods())
            try: out["bodyPredictedLod"] = int(body.get_predicted_lod_level())
            except Exception: pass
            # single-node animation state (robust across Python binding variants)
            anim_info = {}
            try:
                anim = None
                if hasattr(body, "get_anim_instance"):
                    try: anim = body.get_anim_instance()
                    except Exception: anim = None
                if anim is None:
                    try: anim = body.get_editor_property("anim_instance")
                    except Exception: anim = None
                if anim is not None:
                    anim_info["animClass"] = anim.get_class().get_name()
                    for fn in ("get_animation_asset", "get_current_asset"):
                        if hasattr(anim, fn):
                            try:
                                asset = getattr(anim, fn)()
                                anim_info["assetPath"] = path_of(asset)
                                anim_info["assetClass"] = asset.get_class().get_name() if asset is not None else None
                                break
                            except Exception as ex:
                                anim_info["assetErr"] = str(ex)
                    if "assetPath" not in anim_info:
                        for propname in ("current_asset", "animation_asset"):
                            try:
                                asset = anim.get_editor_property(propname)
                                if asset is not None:
                                    anim_info["assetPath"] = path_of(asset)
                                    anim_info["assetClass"] = asset.get_class().get_name()
                                    break
                            except Exception:
                                pass
                    for fn in ("get_play_rate", "get_current_time", "is_looping"):
                        if hasattr(anim, fn):
                            try:
                                anim_info[fn] = getattr(anim, fn)()
                            except Exception as ex:
                                anim_info[fn + "Err"] = str(ex)
                    if "get_play_rate" not in anim_info:
                        try: anim_info["get_play_rate"] = anim.get_editor_property("play_rate")
                        except Exception: pass
            except Exception as ex:
                anim_info["err"] = str(ex)
            out["anim"] = anim_info
            bones = {}
            W = unreal.RelativeTransformSpace.RTS_WORLD
            for b in __BONES__:
                try:
                    t = body.get_socket_transform(b, W)
                    tl = t.translation
                    bones[b] = [round(float(tl.x), 3), round(float(tl.y), 3), round(float(tl.z), 3)]
                except Exception as ex:
                    bones[b] = None
            out["bones"] = bones
        else:
            out["bodyMissing"] = True
except Exception:
    out["error"] = traceback.format_exc()
json.dumps(out, ensure_ascii=False)
'''.replace("__BONES__", repr(BONES))

_TELEPORT = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
hero = unreal.GameplayStatics.get_player_character(w, 0)
def hit_ground_z(world, x_cm, y_cm):
    start = unreal.Vector(x=x_cm, y=y_cm, z=60000.0)
    end = unreal.Vector(x=x_cm, y=y_cm, z=-5000.0)
    hit = unreal.SystemLibrary.line_trace_single(world, start, end, unreal.TraceTypeQuery.TRACE_TYPE_QUERY1,
                                                 True, [], unreal.DrawDebugTrace.NONE, True)
    if hit is None:
        return None
    try:
        d = hit.to_dict()
        for key in ("location", "impact_point", "trace_end"):
            v = d.get(key) if isinstance(d, dict) else None
            if isinstance(v, dict) and "z" in v:
                return float(v["z"])
    except Exception:
        pass
    for attr in ("location", "impact_point"):
        try:
            v = getattr(hit, attr, None)
            if v is not None:
                return float(v.z)
        except Exception:
            pass
    return None
tx, ty, z_fallback, actor_yaw, ctrl_yaw, pitch = __ARGS__
gz = hit_ground_z(w, tx, ty)
cap = hero.get_component_by_class(unreal.CapsuleComponent)
half = float(cap.get_unscaled_capsule_half_height()) if cap is not None else 88.0
hz = (gz + half + 4.0) if gz is not None else (z_fallback if z_fallback is not None else 1265.0)
hero.set_actor_location(unreal.Vector(x=tx, y=ty, z=hz), False, True)
hero.set_actor_rotation(unreal.Rotator(pitch=0.0, yaw=actor_yaw, roll=0.0), True)
pc.set_control_rotation(unreal.Rotator(pitch=pitch, yaw=ctrl_yaw, roll=0.0))
json.dumps({"ok": True, "groundZ": gz, "heroLoc": [tx, ty, hz]})
'''


def py_from_result(value):
    if isinstance(value, dict) and set(value.keys()) == {"returnValue"}:
        value = value["returnValue"]
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return {"_raw": value}
    return value


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def dist2(a, b):
    return math.hypot(float(a[0]) - float(b[0]), float(a[1]) - float(b[1]))


def wrap_deg(a):
    return (a + 180.0) % 360.0 - 180.0


def median(vals):
    if not vals:
        return None
    s = sorted(vals)
    n = len(s)
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


class Measure:
    def __init__(self, actor: ResidentMcpClient, observer: ResidentMcpClient, ref: str, out_dir: pathlib.Path, tag: str):
        self.actor = actor
        self.observer = observer
        self.ref = ref
        self.out = out_dir
        self.tag = tag
        self.shots = []
        self.checks = []
        self.summary = {
            "timestamp": iso_now(), "action": "measure_bo_follow", "tag": tag,
            "editorPid": int(actor.instance_meta.get("processId")),
            "engineVersion": actor.instance_meta.get("engineVersion"),
            "pieWorld": ref, "checks": self.checks, "screenshots": self.shots, "scenarios": {},
            "disclaimer": "In-engine measurement tool for the resident editor PIE (to be run by the integration session); this JSON is produced only when run live.",
        }

    def check(self, name, cond, detail=""):
        self.checks.append({"name": name, "pass": bool(cond), "detail": detail})
        print(("[PASS] " if cond else "[FAIL] ") + name + ((" | " + str(detail)[:400]) if detail != "" else ""))
        return bool(cond)

    def watch_state(self):
        return py_from_result(self.observer.execute_python(_STATE)) or {}

    def press(self, key, hold=0.08):
        return self.actor.apply_input(
            [{"key": {"keyName": key}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}}],
            duration=float(hold), world_ref=self.ref)

    def capture(self, filename):
        raw = self.observer.call_toolset_raw(TS_CAPTURE, "CaptureGameViewport",
                                             {"world": {"refPath": self.ref}, "maxResolution": 1280})
        png = extract_png_bytes(raw)
        path = self.out / "shots" / (self.tag + "_" + filename)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png)
        info = {"file": str(path), "name": filename, "bytes": len(png), "sha256": sha256_bytes(png),
                "width": int.from_bytes(png[16:20], "big") if len(png) > 24 else None,
                "height": int.from_bytes(png[20:24], "big") if len(png) > 24 else None}
        self.shots.append(info)
        print(f"[SHOT] {self.tag}_{filename} ({len(png)} B)")
        return info

    def read_log_since(self, offset: int) -> str:
        if not LOG_PATH.exists():
            return ""
        size = LOG_PATH.stat().st_size
        with LOG_PATH.open("rb") as f:
            f.seek(offset if offset <= size else 0)
            return f.read().decode("utf-8", errors="replace")

    def record_scenario(self, name, actions, triggers=None):
        """actions: list of ('sleep', sec) or ('press', key, hold). Observer thread samples ~15Hz + timed shots."""
        samples = []
        stop = threading.Event()
        t0 = time.time()
        triggers = triggers or []
        fired = set()

        def observer_loop():
            while not stop.is_set():
                elapsed = time.time() - t0
                try:
                    st = self.watch_state()
                except Exception as exc:
                    st = {"error": str(exc)}
                samples.append({"t": elapsed, "state": st})
                for idx, (tt, fname) in enumerate(triggers):
                    if idx not in fired and elapsed >= tt:
                        fired.add(idx)
                        try:
                            self.capture(fname)
                        except Exception as exc:
                            self.shots.append({"name": fname, "error": str(exc)})
                time.sleep(0.025)

        th = threading.Thread(target=observer_loop, daemon=True)
        th.start()
        try:
            for act in actions:
                if act[0] == "sleep":
                    time.sleep(float(act[1]))
                elif act[0] == "press":
                    self.press(act[1], float(act[2]))
                    time.sleep(float(act[3]) if len(act) > 3 else 0.04)
        finally:
            time.sleep(0.15)
            stop.set()
            th.join(timeout=5.0)
        return {"name": name, "t0": t0, "samples": samples}

    def wait_ready(self, timeout=40.0):
        t0 = time.time()
        last = {}
        while time.time() - t0 < timeout:
            try:
                st = self.watch_state()
                last = st
                if st.get("boFound") and st.get("bodyMesh"):
                    return st
            except Exception as exc:
                last = {"error": str(exc)}
            time.sleep(0.35)
        raise RuntimeError("Bo not ready: " + str(last)[:1200])

    def wait_settled(self, quiet_s=0.7, timeout=6.0):
        t0 = time.time()
        prev = None
        prev_t = None
        last_move_t = None
        while time.time() - t0 < timeout:
            st = self.watch_state()
            now = time.time()
            if st.get("boFound") and prev and prev.get("boFound") and prev_t is not None:
                speed = dist2(st.get("boLoc") or [0, 0], prev.get("boLoc") or [0, 0]) / max(0.05, now - prev_t)
                if speed > 60.0:
                    last_move_t = now
            prev = st
            prev_t = now
            if last_move_t is None and (now - t0) > quiet_s:
                return st
            if last_move_t is not None and (now - last_move_t) >= quiet_s:
                return st
            time.sleep(0.08)
        return prev or {}

    def run(self):
        self.check("editor PID matches expected", int(self.actor.instance_meta.get("processId")) == int(self.actor.expected_pid),
                   self.actor.instance_meta.get("processId"))
        # candidate activation evidence from current PIE spawn (last ACCEPT in existing log tail)
        tail = self.read_log_since(max(0, (LOG_PATH.stat().st_size if LOG_PATH.exists() else 0) - 600000))
        last_acc = tail.rfind("ThreeBodyFollower: ACCEPT")
        spawn_tail = tail[last_acc:] if last_acc >= 0 else tail
        self.summary["spawnLogSlice"] = [l for l in spawn_tail.splitlines() if "ThreeBodyFollower:" in l or "ThreeBodyWardrobe:" in l][:40]
        blend_ok = ("LOCO_BLEND native=1 samples=9" in spawn_tail) and ("LOCO_FALLBACK" not in spawn_tail)
        self.check("candidate active: current PIE spawn log has LOCO_BLEND native=1 samples=9 and no LOCO_FALLBACK", blend_ok,
                   {"lastAcceptFound": last_acc >= 0})

        st0 = self.wait_ready()
        self.summary["initialState"] = st0
        self.check("real Bo found with Body mesh and wardrobe PMC attached",
                   st0.get("boFound") is True and "SKM_MHC_Bo_Candidate_BodyMesh" in str(st0.get("bodyMesh"))
                   and len(st0.get("wardrobePMCs") or []) == 1 and st0["wardrobePMCs"][0].get("visible") is True,
                   {"boName": st0.get("boName"), "pmcs": st0.get("wardrobePMCs")})

        # Make sure companions are following (fresh PIE flow: teleport to Wenwang vantage + real E)
        tp = py_from_result(self.actor.execute_python(_TELEPORT.replace(
            "__ARGS__", repr((float(COMPANION_VANTAGE[0]), float(COMPANION_VANTAGE[1]), 1265.0, -36.87, -36.87, -8.0)))))
        self.summary["teleport"] = tp
        time.sleep(1.2)
        self.wait_settled(quiet_s=0.5, timeout=4.0)
        log_off = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
        st_pre = self.watch_state()
        # If Bo is not near hero yet, press real E to start companions following (fresh spawn flow).
        hero_loc = st_pre.get("heroLoc") or [0, 0, 0]
        bo_loc = st_pre.get("boLoc") or [0, 0, 0]
        self.summary["beforeTalkDistCm"] = round(dist2(hero_loc, bo_loc), 1)
        if dist2(hero_loc, bo_loc) > 900.0:
            res_e = self.press("E", 0.08)
            self.summary["talkInput"] = res_e
            time.sleep(0.5)
        # Observe arrival/follow-start for up to 3.4s while waiting for Bo to settle behind hero.
        arrival = self.record_scenario("follow_start_arrival", [("sleep", 3.4)], triggers=[])
        self.summary["scenarios"]["follow_start_arrival"] = self.analyze_samples(arrival["samples"], arrival["t0"])
        self.summary["scenarios"]["follow_start_arrival"]["samples"] = arrival["samples"]
        self.wait_settled(quiet_s=0.7, timeout=5.0)

        # Scenario A: start jog -> steady -> stop/settle (real W)
        log_a = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
        a = self.record_scenario("start_run_stop", [("sleep", 0.35), ("press", "W", 2.0), ("sleep", 1.2)],
                                 triggers=[(1.05, "A_steady_run.png"), (2.95, "A_stopped_settled.png")])
        self.summary["scenarios"]["start_run_stop"] = self.analyze_samples(a["samples"], a["t0"])
        self.summary["scenarios"]["start_run_stop"]["samples"] = a["samples"]
        self.summary["scenarios"]["start_run_stop"]["log"] = [l for l in self.read_log_since(log_a).splitlines() if "LOCO_" in l or "Wardrobe:" in l]
        self.wait_settled(quiet_s=0.6, timeout=4.0)

        # Scenario B: 180-degree sharp reversal while moving (W then S real input)
        log_b = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
        b = self.record_scenario("turn_180", [("sleep", 0.25), ("press", "W", 1.2), ("press", "S", 1.4), ("sleep", 1.0)],
                                 triggers=[(1.75, "B_turn180_mid.png"), (3.45, "B_turn180_settled.png")])
        self.summary["scenarios"]["turn_180"] = self.analyze_samples(b["samples"], b["t0"])
        self.summary["scenarios"]["turn_180"]["samples"] = b["samples"]
        self.summary["scenarios"]["turn_180"]["log"] = [l for l in self.read_log_since(log_b).splitlines() if "LOCO_" in l]
        self.wait_settled(quiet_s=0.6, timeout=4.0)

        # Scenario C: 90-degree lateral turn while moving (W then A real input)
        log_c = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
        c = self.record_scenario("turn_90_lateral", [("sleep", 0.25), ("press", "W", 1.2), ("press", "A", 1.2), ("sleep", 1.0)],
                                 triggers=[(1.65, "C_turn90_mid.png"), (3.15, "C_turn90_settled.png")])
        self.summary["scenarios"]["turn_90_lateral"] = self.analyze_samples(c["samples"], c["t0"])
        self.summary["scenarios"]["turn_90_lateral"]["samples"] = c["samples"]
        self.summary["scenarios"]["turn_90_lateral"]["log"] = [l for l in self.read_log_since(log_c).splitlines() if "LOCO_" in l]

        # tail logs after our first teleport for state sequence & wardrobe mode
        full_tail = self.read_log_since(log_off)
        loco_lines = [l for l in full_tail.splitlines() if "ThreeBodyFollower: LOCO_" in l]
        loco_state = [l for l in loco_lines if "LOCO_STATE" in l]
        gaits = set()
        dirs = set()
        for l in loco_state:
            try:
                gaits.add(l.split("gait=")[1].split()[0])
                dirs.add(l.split("dir=")[1].split()[0])
            except Exception:
                pass
        self.summary["locoStateLines"] = loco_state
        self.check("runtime LOCO_STATE logs show idle/walk/run gait progression", {"idle", "walk", "run"}.issubset(gaits), {"gaits": sorted(gaits)})
        self.check("runtime LOCO_STATE logs show forward plus turn-direction loops (B/L/R seen)", "F" in dirs and bool(dirs & {"B", "L", "R"}), {"dirs": sorted(dirs)})
        ward_lines = [l for l in full_tail.splitlines() if "ThreeBodyWardrobe:" in l or "WARDROBE_HOOK" in l]
        self.summary["wardrobeLines"] = ward_lines
        self.summary["wardrobeBoneFinalizedMode"] = "UPDATE_MODE bone_finalized=1" in spawn_tail
        self.summary["wardrobeTickerFallbackMode"] = "UPDATE_MODE bone_finalized=0" in spawn_tail

        # aggregate checks across scenarios
        sc = self.summary["scenarios"]
        all_sc = [sc["follow_start_arrival"], sc["start_run_stop"], sc["turn_180"], sc["turn_90_lateral"]]
        max_face_rate = max([x.get("max_facing_rate_deg_s") or 0.0 for x in all_sc] or [0.0])
        self.check("facing yaw smoothing active: max observed facing rate <= 700 deg/s (candidate caps at 540 deg/s + sampling tolerance)",
                   max_face_rate <= 700.0, {"maxFacingRateDegS": round(max_face_rate, 1)})
        all_assets = sorted({x for s in all_sc for x in (s.get("anim_assets") or [])})
        self.summary["animAssetsSeen"] = all_assets
        self.check("single-node current asset is transient BlendSpace (not AS_MH_Neutral_* sequence) during sampled scenarios",
                   bool(all_assets) and all(("BlendSpace" in a or "Transient" in a) for a in all_assets)
                   and not any("AS_MH_Neutral_" in a for a in all_assets), all_assets)
        arr = sc["follow_start_arrival"]
        self.check("Bo moved toward hero after E teleport/follow flow (following is active)", (arr.get("max_speed_cm_s") or 0) > 200.0,
                   {"maxSpeed": arr.get("max_speed_cm_s")})
        a_s = sc["start_run_stop"]
        self.check("scenario A steady run: Bo root speed ~435 cm/s and PlayRate ~1.036 (0.95..1.10)",
                   (a_s.get("steady_run_samples") or 0) >= 3 and a_s.get("steady_speed_median_cm_s") is not None
                   and 380.0 <= a_s["steady_speed_median_cm_s"] <= 480.0
                   and a_s.get("steady_play_rate_median") is not None and 0.95 <= a_s["steady_play_rate_median"] <= 1.10,
                   {"n": a_s.get("steady_run_samples"), "speed": a_s.get("steady_speed_median_cm_s"), "rate": a_s.get("steady_play_rate_median")})
        self.check("scenario A stop settle: Bo reaches low idle-like speed/rate within 0.8s after root stops",
                   a_s.get("stop_settle_s") is not None and a_s["stop_settle_s"] <= 0.8, {"stopSettleS": a_s.get("stop_settle_s")})
        b_s = sc["turn_180"]
        c_s = sc["turn_90_lateral"]
        self.check("scenarios B/C: turn testing captured movement & no facing snap > 700 deg/s",
                   (b_s.get("max_speed_cm_s") or 0) > 200.0 and (c_s.get("max_speed_cm_s") or 0) > 200.0
                   and (b_s.get("max_facing_rate_deg_s") or 0) <= 700.0 and (c_s.get("max_facing_rate_deg_s") or 0) <= 700.0,
                   {"turn180": {"maxRate": b_s.get("max_facing_rate_deg_s"), "maxStep": b_s.get("max_facing_step_deg")},
                    "turn90": {"maxRate": c_s.get("max_facing_rate_deg_s"), "maxStep": c_s.get("max_facing_step_deg")}})
        # wardrobe evidence
        self.check("wardrobe PMC hook healthy (attached, fallback off, default outfit hidden; bone-finalized if patch 02 merged)",
                   any("wardrobe_attached" in l for l in spawn_tail.splitlines())
                   and not any("wardrobe_attach_failed" in l for l in spawn_tail.splitlines())
                   and ("default_outfit_hidden=1" in spawn_tail)
                   and any("BO_PERF" in l or "HAIR_STYLE" in l for l in spawn_tail.splitlines()),
                   {"boneFinalizedMode": self.summary["wardrobeBoneFinalizedMode"], "tickerFallbackMode": self.summary["wardrobeTickerFallbackMode"]})

        try:
            self.summary["frameTimingsEnd"] = self.actor.frame_timings()
        except Exception as exc:
            self.summary["frameTimingsEndError"] = str(exc)
        (self.out / "log_slice.txt").write_text(full_tail[-200000:], encoding="utf-8", errors="replace")
        failed = [c for c in self.checks if not c["pass"]]
        self.summary["passed"] = len(self.checks) - len(failed)
        self.summary["failed"] = len(failed)
        self.summary["result"] = "PASS" if not failed else "FAIL"
        self.summary["completedAt"] = iso_now()
        out_path = self.out / "summary.json"
        out_path.write_text(json.dumps(self.summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"RESULT: {self.summary['result']} passed={self.summary['passed']} failed={self.summary['failed']}")
        print("summary:", out_path)
        return 0 if not failed else 1

    def analyze_samples(self, samples, t0):
        pts = []
        for s in samples:
            st = s.get("state") or {}
            if not st.get("boFound") or not st.get("boLoc"):
                continue
            loc = st["boLoc"]
            rot = st.get("boRot") or [0, 0, 0]
            yaw = wrap_deg(float(rot[1]) + 90.0)  # mesh +Y -> world facing
            anim = st.get("anim") or {}
            pts.append({"t": round(s["t"], 4), "loc": loc, "yaw": yaw,
                        "asset": anim.get("assetPath"), "assetClass": anim.get("assetClass"),
                        "playRate": anim.get("get_play_rate"),
                        "playRateAlt": anim.get("get_play_rate") if anim.get("get_play_rate") is not None else anim.get("get_play_rate"),
                        "animRaw": anim, "bones": st.get("bones") or {}, "gameTime": st.get("gameTime")})
        n = len(pts)
        max_speed = 0.0
        max_face_step = 0.0
        max_face_rate = 0.0
        rates = []
        run_rates = []
        run_speeds = []
        faces = []
        assets = set()
        for i, p in enumerate(pts):
            pr = p.get("playRate")
            if isinstance(pr, (int, float)):
                rates.append(float(pr))
            if p.get("asset"):
                assets.add(str(p["asset"]))
            if i == 0:
                continue
            dt = max(1e-4, p["t"] - pts[i - 1]["t"])
            dist = dist2(p["loc"], pts[i - 1]["loc"])
            sp = dist / dt
            step = abs(wrap_deg(p["yaw"] - pts[i - 1]["yaw"]))
            rate = step / dt
            p["speed"] = round(sp, 2)
            p["facing_step"] = round(step, 3)
            p["facing_rate"] = round(rate, 2)
            max_speed = max(max_speed, sp)
            if 0.02 <= dt <= 0.25:
                max_face_step = max(max_face_step, step)
                max_face_rate = max(max_face_rate, rate)
            if 380.0 <= sp <= 480.0:
                run_speeds.append(sp)
                if isinstance(pr, (int, float)):
                    run_rates.append(float(pr))
        # steady run frames = those with speed in 380..480
        steady = [p for p in pts if 380.0 <= (p.get("speed") or 0.0) <= 480.0]
        # stop settle: last index at speed > 200 then first later index with speed < 25 and play rate <= 1.02
        stop_settle = None
        last_fast = None
        for i in range(1, n):
            sp = pts[i].get("speed") or 0.0
            if sp > 200.0:
                last_fast = i
        if last_fast is not None:
            for j in range(last_fast + 1, n):
                sp = pts[j].get("speed") or 0.0
                pr = pts[j].get("playRate")
                if sp < 25.0 and (not isinstance(pr, (int, float)) or pr <= 1.02):
                    stop_settle = round(pts[j]["t"] - pts[last_fast]["t"], 3)
                    break
        # stance proxy: lowest-quartile horizontal foot speed / root run speed among steady samples
        foot_proxy = {}
        for side in ("l", "r"):
            vals = []
            for i in range(1, n):
                p, q = pts[i - 1], pts[i]
                fp, fq = (q["bones"] or {}).get("foot_" + side), (p["bones"] or {}).get("foot_" + side)
                if not fp or not fq or (q.get("speed") or 0) < 300.0:
                    continue
                dt = max(1e-4, q["t"] - p["t"])
                vals.append(dist2(fp, fq) / dt)
            if vals:
                vals.sort()
                foot_proxy["foot_" + side] = {"min": round(vals[0], 1), "p25": round(vals[max(0, int(len(vals) * 0.25) - 1)], 1),
                                              "median": round(median(vals), 1), "n": len(vals)}
        return {
            "sampleCount": n,
            "sampleHz": round((n - 1) / max(1e-3, pts[-1]["t"] - pts[0]["t"]), 2) if n > 1 else 0,
            "durationS": round(pts[-1]["t"] - pts[0]["t"], 2) if n > 1 else 0,
            "maxSpeedCmS": round(max_speed, 1), "max_speed_cm_s": round(max_speed, 1),
            "max_facing_step_deg": round(max_face_step, 2), "max_facing_rate_deg_s": round(max_face_rate, 1),
            "playRateRange": [round(min(rates), 3), round(max(rates), 3)] if rates else None,
            "steady_run_samples": len(steady),
            "steady_speed_median_cm_s": round(median(run_speeds), 1) if run_speeds else None,
            "steady_play_rate_median": round(median(run_rates), 3) if run_rates else None,
            "stop_settle_s": stop_settle,
            "anim_assets": sorted(assets),
            "foot_stance_proxy_cm_s": foot_proxy,
        }


def main() -> int:
    ap = argparse.ArgumentParser(description="Bo follow locomotion resident-PIE measurement (official MCP only; never starts/stops PIE)")
    add_common_args(ap)
    ap.add_argument("--tag", default="companionflow")
    ap.add_argument("--out-root", default=str(ROOT / "Saved" / "ResidentReview"))
    args = ap.parse_args()
    out_dir = pathlib.Path(args.out_root) / (args.tag + "_" + time.strftime("%Y%m%d_%H%M%S"))
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        actor = ResidentMcpClient(args.url, args.expected_pid, max(float(args.timeout), 60.0)).connect()
        if not actor.is_pie_running():
            print("REFUSED: no active PIE (this tool never starts PIE)", file=sys.stderr)
            return 2
        pie = get_pie_world(actor)
        if not pie:
            print("REFUSED: no PIE world", file=sys.stderr)
            return 2
        observer = ResidentMcpClient(args.url, args.expected_pid, max(float(args.timeout), 60.0)).connect()
        ref = (pie.get("world") or {}).get("refPath")
        return Measure(actor, observer, ref, out_dir, args.tag).run()
    except Exception as exc:
        print(f"MEASURE FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
