#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""In-PIE multi-frame motion naturalness measurement for MotionAudit.

Requires an already-running embedded Selected Viewport PIE in the existing
resident editor. This tool NEVER starts/stops PIE/editor, never compiles, never
modifies Source/Content/Config/assets. It only talks to the official resident
editor MCP endpoint (PythonScriptingTools / InputToolset / GameplayStatics),
registers a Slate post-tick sampler inside PIE for true per-frame samples, drives
short key sequences, then evaluates metrics_motion.py.

Typical use (after operator starts embedded PIE):
  python Tools/MotionAudit/measure_motion.py --expected-pid <PID> --out-dir Saved/ResidentReview/motion_audit_<stamp>
  python Tools/MotionAudit/measure_motion.py --expected-pid <PID> --scenarios walk_stop,jog,turn_right,jump
  python Tools/MotionAudit/measure_motion.py --expected-pid <PID> --scenarios action_strike_repeat \
      --strike-vantage -49460,9470,2403.7,0 --out-dir Saved/ResidentReview/motion_audit_strike

Offline evaluation of already-captured samples (no UE needed):
  python Tools/MotionAudit/measure_motion.py --offline-analyze samples.json --out-dir report_dir
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time
from typing import Any, Dict, List, Optional

HERE = pathlib.Path(__file__).resolve()


def find_project_root() -> pathlib.Path:
    for p in HERE.parents:
        if (p / "ThreeBody.uproject").exists():
            return p
    raise RuntimeError("cannot locate ThreeBody.uproject")


PROJECT_ROOT = find_project_root()
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(PROJECT_ROOT / "Tools" / "ResidentReview"))
import metrics_motion as mm  # noqa: E402


def load_motion_config() -> Dict[str, Any]:
    for p in (PROJECT_ROOT / "Content/Data/threebody-hero-motion.json",
              PROJECT_ROOT / "Stage/Animation/MotionAudit/Candidate/Content/Data/threebody-hero-motion.json"):
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                pass
    return {}


def load_hero_review_config() -> Dict[str, Any]:
    p = PROJECT_ROOT / "Content/Data/threebody-hero-next.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8")).get("review", {}) or {}
        except Exception:
            return {}
    return {}


SCENARIOS: Dict[str, Dict[str, Any]] = {
    "idle": {"kind": "idle", "steps": [([], 1.4)], "expect_triggers": {}},
    "walk_stop": {"kind": "loco", "steps": [(["W"], 2.0), ([], 0.8)], "expect_triggers": {}},
    "jog": {"kind": "loco", "steps": [(["LeftShift", "W"], 2.0), ([], 0.5)], "expect_triggers": {}},
    "sprint": {"kind": "loco", "steps": [(["LeftShift", "W"], 3.0), ([], 0.4)], "expect_triggers": {}},
    "turn_right": {"kind": "turn", "steps": [(["W"], 0.8), (["W", "D"], 1.0), (["W"], 0.6), ([], 0.4)], "expect_triggers": {}},
    "jump": {"kind": "jump", "steps": [(["SpaceBar"], 0.10), ([], 1.5)], "expect_triggers": {}},
    "jump_moving": {"kind": "jump", "steps": [(["W"], 0.5), (["SpaceBar"], 0.10), (["W"], 1.2), ([], 0.4)], "expect_triggers": {}},
    "crouch_walk": {"kind": "crouch", "steps": [(["C"], 0.08), ([], 0.35), (["W"], 1.2), ([], 0.25), (["C"], 0.08), ([], 0.45)], "expect_triggers": {}},
    "action_pickup": {"kind": "action", "vantage": "wood", "steps": [(["E"], 0.08), ([], 0.9)], "expect_triggers": {"pickup": 1}},
    "action_bow": {"kind": "action", "vantage": "talk", "steps": [(["E"], 0.08), ([], 0.9)], "expect_triggers": {}},
    "action_headcover_repeat": {"kind": "action", "vantage": "headcover",
                                "steps": [(["E"], 0.08), ([], 0.22), (["E"], 0.08), ([], 0.22), (["E"], 0.08), ([], 0.5)],
                                "expect_triggers": {"cover": 3}},
    "action_carry": {"kind": "action", "vantage": "carry", "steps": [(["E"], 0.08), ([], 0.9)], "expect_triggers": {}},
    "action_strike_repeat": {"kind": "action", "vantage": "strike",
                             "steps": [(["E"], 0.08), ([], 0.20), (["E"], 0.08), ([], 0.20), (["E"], 0.08), ([], 0.8)],
                             "expect_triggers": {"strike": 3}},
}
DEFAULT_SCENARIOS = ["idle", "walk_stop", "jog", "sprint", "turn_right", "jump", "jump_moving", "crouch_walk",
                     "action_pickup", "action_bow", "action_headcover_repeat", "action_carry", "action_strike_repeat"]

TELEPORT_SCRIPT = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
if w is None:
    raise RuntimeError("no active PIE world")
hero = unreal.GameplayStatics.get_player_character(w, 0)
pc = unreal.GameplayStatics.get_player_controller(w, 0)
if hero is None or pc is None:
    raise RuntimeError("no PIE hero/controller")
tx, ty, yaw = __TX__, __TY__, __YAW__
def hit_ground_z(world, x_cm, y_cm):
    start = unreal.Vector(x=x_cm, y=y_cm, z=60000.0)
    end = unreal.Vector(x=x_cm, y=y_cm, z=-5000.0)
    try:
        hit = unreal.SystemLibrary.line_trace_single(world, start, end, unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True, [], unreal.DrawDebugTrace.NONE, True)
    except Exception:
        return None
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
gz = hit_ground_z(w, tx, ty)
if gz is None:
    gz = float(__FALLBACK__)
cap = hero.get_component_by_class(unreal.CapsuleComponent)
half = 88.0
if cap is not None:
    try:
        half = float(cap.get_unscaled_capsule_half_height())
    except Exception:
        try:
            half = float(cap.get_editor_property("capsule_half_height"))
        except Exception:
            half = 88.0
hero.set_actor_location(unreal.Vector(x=tx, y=ty, z=float(gz) + half + 4.0), False, True)
hero.set_actor_rotation(unreal.Rotator(pitch=0.0, yaw=yaw, roll=0.0), True)
try:
    pc.set_control_rotation(unreal.Rotator(pitch=-8.0, yaw=yaw, roll=0.0))
except Exception:
    pass
try:
    move = hero.get_movement_component()
    if move is not None:
        move.stop_movement_immediately()
except Exception:
    pass
json.dumps({"ok": True, "groundZ": float(gz), "loc": [tx, ty, float(gz) + half + 4.0]})
'''

SAMPLER_SCRIPT = r'''
import unreal, json, math, time, builtins

class _MotionAuditSampler(object):
    def __init__(self, prefix, max_samples):
        self.prefix = prefix
        self.max_samples = int(max_samples)
        self.active = False
        self.handle = None
        self.samples = []
        self.seq = 0
        self.errors = []

    def get_world(self):
        try:
            w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
        except Exception:
            w = None
        if w is None:
            try:
                w = unreal.EditorLevelLibrary.get_game_world()
            except Exception:
                w = None
        return w

    def bone(self, comp, name):
        if comp is None:
            return None
        for meth, args in (("get_socket_transform", (name, unreal.RelativeTransformSpace.RTS_WORLD)),
                           ("get_socket_location", (name, unreal.RelativeTransformSpace.RTS_WORLD))):
            fn = getattr(comp, meth, None)
            if fn is None:
                continue
            try:
                v = fn(*args)
                if hasattr(v, "translation"):
                    v = v.translation
                if hasattr(v, "x"):
                    return [float(v.x), float(v.y), float(v.z)]
            except Exception:
                continue
        return None

    def tick(self, dt):
        if not self.active or len(self.samples) >= self.max_samples:
            return
        try:
            w = self.get_world()
            if w is None:
                return
            hero = unreal.GameplayStatics.get_player_character(w, 0)
            if hero is None:
                return
            comps = {c.get_name(): c for c in hero.get_components_by_class(unreal.SceneComponent)}
            body = comps.get(self.prefix + "_Body")
            hl = hero.get_actor_location()
            hr = hero.get_actor_rotation()
            vel = hero.get_velocity()
            cap = hero.get_component_by_class(unreal.CapsuleComponent)
            half = 88.0
            if cap is not None:
                try:
                    half = float(cap.get_unscaled_capsule_half_height())
                except Exception:
                    try:
                        half = float(cap.get_editor_property("capsule_half_height"))
                    except Exception:
                        half = 88.0
            falling = False
            crouched = False
            try:
                move = hero.get_movement_component()
            except Exception:
                move = None
            if move is None:
                try:
                    move = hero.get_component_by_class(unreal.CharacterMovementComponent)
                except Exception:
                    move = None
            if move is not None:
                try:
                    falling = bool(move.is_falling())
                except Exception:
                    falling = False
                try:
                    crouched = bool(move.is_crouching())
                except Exception:
                    crouched = False
            if not crouched:
                try:
                    crouched = bool(hero.get_editor_property("b_is_crouched"))
                except Exception:
                    pass
            bones = {}
            if body is not None:
                for bn in ("root", "pelvis", "spine_03", "spine_04", "neck_01", "head", "hand_l", "hand_r",
                           "lowerarm_l", "lowerarm_r", "foot_l", "foot_r", "ball_l", "ball_r"):
                    p = self.bone(body, bn)
                    if p is not None:
                        bones[bn] = p
            wt = None
            try:
                wt = float(unreal.GameplayStatics.get_time_seconds(w))
            except Exception:
                wt = None
            self.samples.append({
                "seq": self.seq,
                "t": round(wt, 6) if wt is not None else round(time.time(), 6),
                "wall": round(time.time(), 6),
                "dt": round(float(dt), 6),
                "hero": [float(hl.x), float(hl.y), float(hl.z)],
                "yaw": float(hr.yaw),
                "vel": [float(vel.x), float(vel.y), float(vel.z)],
                "speed2d": float(math.hypot(float(vel.x), float(vel.y))),
                "falling": falling,
                "crouched": crouched,
                "capsule_half": half,
                "bones": bones,
            })
            self.seq += 1
        except Exception as exc:
            if len(self.errors) < 20:
                self.errors.append(str(exc))

    def start(self):
        if not self.active:
            self.active = True
            self.handle = unreal.register_slate_post_tick_callback(self.tick)

    def stop(self):
        self.active = False
        h = self.handle
        self.handle = None
        if h is not None:
            try:
                unreal.unregister_slate_post_tick_callback(h)
            except Exception:
                pass

_prefix = __PREFIX__
_max_samples = __MAX_SAMPLES__
_old = getattr(builtins, "_ThreeBodyMotionAuditSampler", None)
if _old is not None:
    try:
        _old.stop()
    except Exception:
        pass
builtins._ThreeBodyMotionAuditSampler = _MotionAuditSampler(_prefix, _max_samples)
builtins._ThreeBodyMotionAuditSampler.start()
json.dumps({"ok": True, "prefix": _prefix})
'''

FETCH_SCRIPT = r'''
import json, builtins
s = getattr(builtins, "_ThreeBodyMotionAuditSampler", None)
if s is None:
    raise RuntimeError("sampler not started")
start = __START__
count = __COUNT__
chunk = s.samples[start:start + count]
json.dumps({"ok": True, "total": len(s.samples), "start": start, "samples": chunk, "errors": s.errors[:5], "active": s.active})
'''

STOP_SCRIPT = r'''
import json, builtins
s = getattr(builtins, "_ThreeBodyMotionAuditSampler", None)
if s is not None:
    try:
        s.stop()
    except Exception:
        pass
json.dumps({"ok": True})
'''

STATE_SCRIPT = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
if w is None:
    raise RuntimeError("no active PIE world")
hero = unreal.GameplayStatics.get_player_character(w, 0)
if hero is None:
    raise RuntimeError("no PIE hero")
prefix = __PREFIX__
comps = {c.get_name(): c for c in hero.get_components_by_class(unreal.SceneComponent)}
hl = hero.get_actor_location(); hr = hero.get_actor_rotation()
json.dumps({"hero": [float(hl.x), float(hl.y), float(hl.z)], "yaw": float(hr.yaw),
            "hasSource": (prefix + "_Source") in comps, "hasBody": (prefix + "_Body") in comps,
            "hasHead": (prefix + "_Head") in comps})
'''


def py_from_result(value: Any) -> Any:
    if isinstance(value, dict) and set(value.keys()) == {"returnValue"}:
        value = value["returnValue"]
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return value
    return value


def mapped_action_kinds(cfg: Dict[str, Any]) -> List[str]:
    out = []
    for k, v in (cfg.get("actions") or {}).items():
        if isinstance(v, list) and len(v) > 0:
            out.append(k)
    return sorted(out)


def vantage_for(name: str, review_cfg: Dict[str, Any], args: argparse.Namespace) -> Optional[List[float]]:
    if name == "wood":
        p = review_cfg.get("wood_vantage_cm", [-49460.0, 9470.0, 2403.7])
        return [float(p[0]), float(p[1]), float(review_cfg.get("wood_vantage_yaw_deg", 0.0))]
    if name == "talk":
        p = review_cfg.get("talk_vantage_cm", [-69584.0, 19788.0, 1265.0])
        return [float(p[0]), float(p[1]), float(review_cfg.get("talk_vantage_yaw_deg", -36.87))]
    if name == "headcover":
        p = review_cfg.get("headcover_vantage_cm", [-29000.0, 14900.0, 1200.0])
        return [float(p[0]), float(p[1]), float(review_cfg.get("headcover_vantage_yaw_deg", 0.0))]
    if name == "carry":
        return [52220.0, -25020.0, 0.0]
    if name == "strike":
        if getattr(args, "strike_vantage", ""):
            parts = [float(x.strip()) for x in args.strike_vantage.split(",")]
            if len(parts) >= 3:
                return parts[:3]
        return None
    return None


class MeasureSession:
    def __init__(self, client: Any, out_dir: pathlib.Path, ref: str, prefix: str, args: argparse.Namespace, cfg: Dict[str, Any]) -> None:
        self.c = client
        self.out = out_dir
        self.ref = ref
        self.prefix = prefix
        self.args = args
        self.cfg = cfg
        self.review_cfg = load_hero_review_config()
        self.mapped = mapped_action_kinds(cfg)
        self.log_start = 0

    def exec_py(self, code: str) -> Any:
        return self.c.call_toolset("editor_toolset.toolsets.python_scripting.PythonScriptingTools", "execute_python",
                                   {"script": {"content": code, "language": "Python"}})

    def py(self, code: str) -> Any:
        return py_from_result(self.exec_py(code))

    def teleport(self, x: float, y: float, yaw: float) -> Dict[str, Any]:
        from resident_mcp import ensure_dir  # type: ignore
        code = (TELEPORT_SCRIPT.replace("__TX__", repr(float(x))).replace("__TY__", repr(float(y)))
                .replace("__YAW__", repr(float(yaw))).replace("__FALLBACK__", "1200.0"))
        return self.py(code) or {}

    def hold(self, keys: List[str], seconds: float) -> None:
        if not keys:
            time.sleep(max(0.0, float(seconds)))
            return
        entries = [{"key": {"keyName": k}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}} for k in keys]
        self.c.apply_input(entries, duration=max(0.02, float(seconds)), world_ref=self.ref)

    def start_sampler(self, max_samples: int = 5000) -> None:
        code = SAMPLER_SCRIPT.replace("__PREFIX__", json.dumps(self.prefix)).replace("__MAX_SAMPLES__", str(int(max_samples)))
        self.py(code)

    def stop_sampler(self) -> None:
        self.py(STOP_SCRIPT)

    def reset_sampler(self) -> None:
        self.start_sampler()

    def fetch_samples(self, chunk: int = 60) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        start = 0
        total = None
        errors: List[Any] = []
        while True:
            code = FETCH_SCRIPT.replace("__START__", str(start)).replace("__COUNT__", str(chunk))
            res = self.py(code)
            if not isinstance(res, dict) or not res.get("ok"):
                raise RuntimeError(f"sampler fetch failed: {res}")
            total = int(res.get("total", 0))
            errors = res.get("errors") or errors
            part = res.get("samples") or []
            out.extend(part)
            start += len(part)
            if not part or start >= total:
                break
        return out

    def log_slice(self) -> List[str]:
        from resident_mcp import LOG_PATH  # type: ignore
        try:
            data = LOG_PATH.read_bytes()
        except Exception:
            return []
        start = self.log_start if 0 <= self.log_start <= len(data) else 0
        self.log_start = len(data)
        return data[start:].decode("utf-8", "replace").splitlines()

    def run(self) -> int:
        from resident_mcp import ensure_dir, iso_now  # type: ignore
        self.out = ensure_dir(self.out)
        samples_dir = ensure_dir(self.out / "samples")
        from resident_mcp import LOG_PATH  # type: ignore
        self.log_start = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
        # wait hero built
        ready = False
        for _ in range(60):
            try:
                st = self.py(STATE_SCRIPT.replace("__PREFIX__", json.dumps(self.prefix)))
                if isinstance(st, dict) and st.get("hasSource") and st.get("hasBody"):
                    ready = True
                    break
            except Exception:
                pass
            time.sleep(0.5)
        summary: Dict[str, Any] = {
            "timestamp": iso_now(), "action": "motion_audit_measure", "tool": str(HERE),
            "editorPid": int(self.c.instance_meta.get("processId")), "engineVersion": self.c.instance_meta.get("engineVersion"),
            "projectDirectory": self.c.instance_meta.get("projectDirectory"), "pieWorld": self.ref,
            "motionConfig": self.cfg, "heroReady": ready, "scenarios": [], "mappedKinds": self.mapped,
            "offlineOnlyNote": "Measured data is only valid when produced by a real PIE run; offline fixtures are labelled synthetic.",
        }
        if not ready:
            summary["result"] = "FAIL"
            summary["error"] = "hero components not ready in PIE"
            (self.out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
            print("FAIL hero not ready")
            return 1
        wanted = [s.strip() for s in self.args.scenarios.split(",") if s.strip()] if self.args.scenarios else list(DEFAULT_SCENARIOS)
        self.start_sampler()
        try:
            for name in wanted:
                if name not in SCENARIOS:
                    print("SKIP unknown scenario", name)
                    continue
                sc = SCENARIOS[name]
                vantage_name = sc.get("vantage")
                yaw = 0.0
                if vantage_name:
                    v = vantage_for(vantage_name, self.review_cfg, self.args)
                    if v is None:
                        print(f"SKIP {name}: missing vantage for {vantage_name} (use --strike-vantage x,y,z,yaw)")
                        summary["scenarios"].append({"name": name, "skipped": True, "reason": f"missing vantage {vantage_name}"})
                        continue
                    tx, ty, yaw = v
                else:
                    spot = self.review_cfg.get("test_spot_cm", [-70400.0, 20400.0, 1200.0])
                    tx, ty = float(spot[0]), float(spot[1])
                    yaw = float(self.review_cfg.get("test_yaw_deg", 0.0))
                self.teleport(tx, ty, yaw)
                time.sleep(0.55)
                self.log_start = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
                self.reset_sampler()
                time.sleep(0.15)
                for keys, secs in sc.get("steps", []):
                    self.hold(list(keys), float(secs))
                time.sleep(0.20)
                self.stop_sampler()
                samples = self.fetch_samples()
                logs = self.log_slice()
                (samples_dir / (name + ".json")).write_text(json.dumps(samples, ensure_ascii=False), encoding="utf-8")
                (samples_dir / (name + ".log.txt")).write_text("\n".join(logs), encoding="utf-8")
                expect = sc.get("expect_triggers") or {}
                res = mm.evaluate_scenario(name, samples, log_lines=logs, mapped_kinds=self.mapped,
                                           thresholds=self.args_thresholds(), expect_triggers=expect or None,
                                           scenario_kind=sc.get("kind", "generic"))
                res["vantage"] = vantage_name
                res["skipped"] = False
                res["action_logs"] = [ln for ln in logs if "ThreeBodyHeroNext" in ln and ("HERO_ACTION" in ln or "HERO_MOTION" in ln or "HERO_ANIM" in ln)][-40:]
                summary["scenarios"].append(res)
                print(f"[SCENARIO] {name}: samples={len(samples)} regression_free={res['regression_free']} failed={res['failed_checks']}")
        finally:
            self.stop_sampler()
        # overall summary: action checks are strict; motion checks are strict against provisional thresholds
        total_fail = 0
        for sc in summary["scenarios"]:
            if sc.get("skipped"):
                continue
            total_fail += len(sc.get("failed_checks") or [])
        summary["failed_checks_total"] = total_fail
        summary["result"] = "PASS" if total_fail == 0 else "FAIL"
        summary["thresholds"] = self.args_thresholds()
        (self.out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"RESULT: {summary['result']} failed_checks={total_fail} out={self.out}")
        return 0 if total_fail == 0 else 1


def _args_thresholds(self: MeasureSession) -> Dict[str, float]:
    th = dict(mm.DEFAULT_THRESHOLDS)
    if getattr(self.args, "thresholds_json", ""):
        th.update(json.loads(pathlib.Path(self.args.thresholds_json).read_text(encoding="utf-8")))
    return th


MeasureSession.args_thresholds = _args_thresholds  # type: ignore[attr-defined]


def offline_analyze(path: pathlib.Path, out_dir: pathlib.Path, thresholds: Optional[Dict[str, float]] = None) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    scenarios = data.get("scenarios") if isinstance(data, dict) else data
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for sc in scenarios or []:
        res = mm.evaluate_scenario(sc.get("name", "unnamed"), sc.get("samples") or [], log_lines=sc.get("logs"),
                                   mapped_kinds=sc.get("mapped_kinds"), thresholds=thresholds,
                                   expect_triggers=sc.get("expect_triggers"), scenario_kind=sc.get("kind", "generic"))
        results.append(res)
    summary = {"offline_analyze_input": str(path), "synthetic_warning": "Use real PIE samples for acceptance; fixtures are synthetic.",
               "scenarios": results, "result": "PASS" if all(r["regression_free"] for r in results) else "FAIL"}
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("OFFLINE ANALYZE:", summary["result"], f"scenarios={len(results)} out={out_dir}")
    return 0 if summary["result"] == "PASS" else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="In-PIE MotionAudit multi-frame measurement (official resident MCP only)")
    ap.add_argument("--url", default="http://127.0.0.1:8000/mcp")
    ap.add_argument("--expected-pid", type=int, default=0, help="expected resident editor PID (required for live PIE run)")
    ap.add_argument("--timeout", type=float, default=90.0)
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--prefix", default="HeroNext")
    ap.add_argument("--scenarios", default="", help="comma-separated subset; default runs all built-in scenarios")
    ap.add_argument("--strike-vantage", default="", help="x,y,z,yaw for action_strike_repeat (required to run that scenario)")
    ap.add_argument("--thresholds-json", default="", help="optional JSON file overriding provisional thresholds")
    ap.add_argument("--offline-analyze", default="", help="evaluate already-captured samples JSON without UE")
    args = ap.parse_args()
    if args.offline_analyze:
        th = None
        if args.thresholds_json:
            th = json.loads(pathlib.Path(args.thresholds_json).read_text(encoding="utf-8"))
        stage = HERE.parents[2] if (HERE.parents[2] / "Candidate").exists() else (PROJECT_ROOT / "Stage" / "Animation" / "MotionAudit")
        out = pathlib.Path(args.out_dir) if args.out_dir else (stage / "docs" / "measure_offline")
        return offline_analyze(pathlib.Path(args.offline_analyze), out, th)
    try:
        from resident_mcp import OUT_ROOT, ResidentMcpClient, get_pie_world  # type: ignore
    except Exception as exc:
        print(f"REFUSED: cannot import Tools/ResidentReview/resident_mcp.py ({exc})", file=sys.stderr)
        return 2
    if args.expected_pid <= 0:
        print("REFUSED: --expected-pid is required for live PIE measurement", file=sys.stderr)
        return 2
    try:
        client = ResidentMcpClient(args.url, args.expected_pid, max(float(args.timeout), 90.0)).connect()
        if not client.is_pie_running():
            print("REFUSED: no active PIE (operator must start embedded PIE first)", file=sys.stderr)
            return 2
        pie = get_pie_world(client)
        if not pie:
            print("REFUSED: no PIE world", file=sys.stderr)
            return 2
        ref = (pie.get("world") or {}).get("refPath")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        out_dir = pathlib.Path(args.out_dir) if args.out_dir else (OUT_ROOT / ("motion_audit_" + stamp))
        cfg = load_motion_config()
        sess = MeasureSession(client, out_dir, ref, args.prefix, args, cfg)
        return sess.run()
    except Exception as exc:
        print(f"MOTION MEASURE FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
