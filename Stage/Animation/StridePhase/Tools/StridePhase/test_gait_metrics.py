#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline unit tests + mock-UE rehearsals for Stage/Animation/StridePhase.

Writes only inside Stage/Animation/StridePhase/Reports/_selftest/ (cleaned after run).
No UE process, MCP, compile, PIE or network is touched.
"""
from __future__ import annotations

import copy
import json
import math
import pathlib
import shutil
import subprocess
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parents[1]
REPO = STAGE.parents[2]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import gait_metrics as gm  # noqa: E402
import stride_analyze as sa  # noqa: E402
import ue_stride_sync as ue_sync  # noqa: E402
import offline_mock_unreal as mock_ue  # noqa: E402

BASE_EVIDENCE = REPO / "Saved" / "MotionTransfer" / "Reports" / "mt_clean_v3_20261222" / "raw_motion_evidence.json"
REAL_PLAN = STAGE / "Selection" / "stride_plan.json"
TMP_ROOT = STAGE / "Reports" / "_selftest"


def _synthetic_loop_report(clip_id: str, package: str, cycles: int, period: float, root_speed: float,
                           direction_deg: float, crouch: float = 0.0, stationary: bool = False) -> dict:
    """Generate a clean synthetic 30 fps clip report + raw evidence for auto-include tests.

    direction_deg uses skeleton-local atan2(dx,dy) from +Y (0 forward, +45 FL).
    Stance phase [0.05, 0.45) has contact curves=1 and constant backward local
    foot velocity at root_speed; swing returns forward with ball lift.
    """
    fps = 30.0
    if stationary:
        cycles = 1
        period = 3.0
        frames = 90
        root_speed = 0.0
    else:
        frames = int(round(cycles * period * fps))
    length = frames / fps
    th = math.radians(direction_deg)
    dx, dy = math.sin(th), math.cos(th)
    px, py = -dy, dx
    root_total = 0.0 if stationary else root_speed * length
    samples = []
    for i in range(frames + 1):
        t = i / fps
        phase = (t / period) % 1.0
        bones = {"root": [0.0, 0.0, 0.0],
                 "pelvis": [0.0, 0.0, 90.0 - crouch + 1.5 * math.sin(2 * math.pi * 2 * phase)]}
        curves = {}
        for side, offset in (("l", 0.0), ("r", 0.5)):
            ph = (phase - offset) % 1.0
            if stationary:
                along = 0.0
                z_ball = 8.8
                z_foot = 15.0
                curves["contact_" + side] = 1.0
            else:
                duty = 0.40
                st_start = 0.05
                st_end = st_start + duty
                D = duty * period
                if st_start <= ph < st_end:
                    u = (ph - st_start) / duty
                    along = (0.5 - u) * root_speed * D  # velocity = -root_speed along root dir
                    z_ball = 8.8 + 1.0 * (2.0 * u - 1.0) ** 2
                    z_foot = 12.0 + 2.0 * (2.0 * u - 1.0) ** 2
                    curves["contact_" + side] = 1.0
                else:
                    sf = ((ph - st_end) % 1.0) / (1.0 - duty)
                    along = -0.5 * root_speed * D + sf * (root_speed * D)
                    z_ball = 8.8 + 30.0 * math.sin(math.pi * sf)
                    z_foot = 12.0 + 35.0 * math.sin(math.pi * sf)
                    curves["contact_" + side] = 0.0
            side_sign = 1.0 if side == "l" else -1.0
            lateral = 8.0 * side_sign
            ball_x = dx * along + px * lateral
            ball_y = dy * along + py * lateral
            bones["ball_" + side] = [round(ball_x, 3), round(ball_y, 3), round(z_ball, 3)]
            bones["foot_" + side] = [round(ball_x - dx * 5.0, 3), round(ball_y - dy * 5.0, 3), round(z_foot, 3)]
        samples.append({"frame": i, "t": round(t, 5), "bones": bones, "curves": curves})
    pre_samples = []
    n_pre = max(2, cycles * 4)
    for k in range(n_pre + 1):
        frac = k / float(n_pre)
        pre_samples.append({"frame": int(round(frac * frames)), "t": round(frac * length, 5),
                            "loc": [round(dx * root_total * frac, 4), round(dy * root_total * frac, 4), 0.0]})
    doc = {
        "kind": "motion_extract", "id": clip_id, "package": package,
        "output_package": package, "length_sec": round(length, 6), "frames": frames,
        "eval_type": "COMPRESSED", "eval_error": None,
        "samples": samples,
        "summary": {"id": clip_id, "length_sec": round(length, 6), "frames": frames,
                    "pelvis": {"height_avg_cm": 90.0 - crouch, "height_min_cm": 88.0 - crouch,
                               "height_max_cm": 92.0 - crouch, "loop_seam_cm": 0.0},
                    "feet": {}},
        "verify": {"class": "AnimSequence", "valid": True, "length_sec": round(length, 6),
                   "curves_float": sorted(samples[0]["curves"].keys()),
                   "skeleton": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin.SK_Mannequin"},
    }
    raw_clip = {
        "id": clip_id, "output_package": package, "length_sec": round(length, 6), "frames": frames,
        "pre_root_motion": {"avg_speed_cm_s": 0.0 if stationary else root_speed,
                            "path_xy_cm": 0.0 if stationary else root_total,
                            "net_xy_cm": 0.0 if stationary else root_total,
                            "first": [0.0, 0.0, 0.0],
                            "last": pre_samples[-1]["loc"]},
        "pre_root_samples": pre_samples,
        "motion_summary": doc["summary"],
        "verify": doc["verify"],
    }
    return {"doc": doc, "raw": raw_clip}


class PatternSemanticsTests(unittest.TestCase):
    def test_engine_cyclic_pattern_rules(self):
        L, R = "L_Foot", "R_Foot"
        self.assertTrue(gm.fsync_pattern_matches([L, R], [L, R]))
        self.assertTrue(gm.fsync_pattern_matches([L, R] * 4, [L, R] * 4))
        self.assertTrue(gm.fsync_pattern_matches([L, R] * 4, [L, R] * 3))  # differing cycle counts still match
        self.assertTrue(gm.fsync_pattern_matches([R, L] * 4, [L, R] * 4))  # rotation matches
        self.assertFalse(gm.fsync_pattern_matches([L, R] * 4, [L, R] * 3 + [L]))
        self.assertFalse(gm.fsync_pattern_matches([L, R], [L, L, R, R]))
        self.assertFalse(gm.fsync_pattern_matches([], [L, R]))

    def test_sample_index_with_markers_ignores_unmarked(self):
        L, R = "L_Foot", "R_Foot"
        patterns = [[]] * 9 + [[L, R] * 4, [R, L] * 3]
        self.assertEqual(gm.expected_sample_index_with_markers(patterns), 9)
        bad = [[]] * 9 + [[L, R] * 4, [L, R] * 3 + [L]]
        self.assertIsNone(gm.expected_sample_index_with_markers(bad))
        self.assertIsNone(gm.expected_sample_index_with_markers([[], []]))


class RealCorpusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clips, cls.meta = gm.load_corpus(BASE_EVIDENCE)
        cls.analyses = {cid: gm.analyze_clip(rec) for cid, rec in cls.clips.items()}
        cls.asset_map = json.loads((REPO / "Stage" / "Animation" / "GaitStudio" / "Selection" / "gait_asset_map.json").read_text(encoding="utf-8"))
        cls.plan = json.loads(REAL_PLAN.read_text(encoding="utf-8"))

    def test_corpus_20_and_loop_detection(self):
        self.assertEqual(len(self.clips), 20)
        loops = {k: v for k, v in self.analyses.items() if v["is_loop"]}
        self.assertEqual(sorted(loops), sorted([
            "LookAtPOI_test_walk_loop", "LookAtPOI_test_sprint_loop", "LookAtPOI_test_crouch_loop",
            "M_Relaxed_Run_Loop_FL", "M_Relaxed_Run_Loop_FR", "M_Relaxed_Run_Loop_BL", "M_Relaxed_Run_Loop_BR"]))
        for cid, an in loops.items():
            self.assertEqual(an["cycles"], 4, cid)
            self.assertTrue(an["marker_pattern_ok"], cid)
            self.assertEqual(len(an["markers"]), 8, cid)
            self.assertEqual(an["strike_counts"]["l"], an["strike_counts"]["r"], cid)
            names = [m["name"] for m in an["markers"]]
            self.assertTrue(all(names[i] != names[i + 1] for i in range(len(names) - 1)), cid)
            times = [m["time"] for m in an["markers"]]
            self.assertEqual(times, sorted(set(times)), cid)
            self.assertGreaterEqual(min(times), 0.0)
            self.assertLessEqual(max(times), an["length_sec"])
            self.assertTrue(0.35 <= an["lr_offset_frac"] <= 0.65, (cid, an["lr_offset_frac"]))

    def test_real_gait_numbers(self):
        a = self.analyses
        self.assertAlmostEqual(a["LookAtPOI_test_walk_loop"]["period_sec"], 1.025, places=2)
        self.assertAlmostEqual(a["LookAtPOI_test_walk_loop"]["cadence_steps_per_min"], 117.07, places=1)
        self.assertAlmostEqual(a["LookAtPOI_test_sprint_loop"]["period_sec"], 0.5, places=3)
        self.assertAlmostEqual(a["LookAtPOI_test_sprint_loop"]["cadence_steps_per_min"], 240.0, places=1)
        self.assertAlmostEqual(a["LookAtPOI_test_crouch_loop"]["period_sec"], 0.925, places=2)
        self.assertAlmostEqual(a["M_Relaxed_Run_Loop_FL"]["period_sec"], 0.725, places=3)
        self.assertAlmostEqual(a["M_Relaxed_Run_Loop_BL"]["period_sec"], 0.65, places=3)
        # FL/FR have larger stance residual slip than BL/BR (same root speed)
        fl = a["M_Relaxed_Run_Loop_FL"]["stance_overall"]["ball"]["residual_natural_cm_s"]
        bl = a["M_Relaxed_Run_Loop_BL"]["stance_overall"]["ball"]["residual_natural_cm_s"]
        self.assertGreater(fl, bl * 1.8)
        # all 7 loops have 4 cycles, so equal-count normalized sync is not anti-phase today
        self.assertTrue(all(an["cycles"] == 4 for an in a.values() if an["is_loop"]))

    def test_current_and_recommended_bs_plan(self):
        cur = self.plan["blendspace_current"]
        rec = self.plan["blendspace_recommended"]
        self.assertEqual(len(cur["samples"]), 22)
        self.assertEqual(len(rec["samples"]), 22)
        self.assertEqual(cur["marker_validation"]["expected_sample_index_with_markers"], 9)
        self.assertTrue(cur["marker_validation"]["marker_sync_will_activate"])
        self.assertEqual(rec["marker_validation"]["expected_sample_index_with_markers"], 9)
        cur_sel = cur["summary"]["selected_roles"]
        # current map cannot resolve clean run diagonals; its BS samples fall back to forward sprint
        self.assertIsNone(cur_sel["run_fr"])
        for role in ("run_fr", "run_bl", "run_br"):
            smp = [s for s in cur["samples"] if s["role_requested"] == role and s["speed"] == 435.0][0]
            self.assertEqual(smp["clip_id"], "LookAtPOI_test_sprint_loop")
            self.assertTrue(smp["fallback_used"])
        rec_sel = rec["summary"]["selected_roles"]
        self.assertEqual(rec_sel["run_fr"], "M_Relaxed_Run_Loop_FR")
        self.assertEqual(rec_sel["run_bl"], "M_Relaxed_Run_Loop_BL")
        self.assertEqual(rec_sel["run_br"], "M_Relaxed_Run_Loop_BR")
        self.assertIsNone(rec_sel["crouch_idle"])
        self.assertEqual(rec_sel["crouch_walk"], "LookAtPOI_test_crouch_loop")
        self.assertEqual(cur["summary"]["direction_mismatch_sample_count"], 9)
        self.assertEqual(rec["summary"]["direction_mismatch_sample_count"], 6)
        self.assertLess(rec["summary"]["mean_ball_residual_cm_s"], cur["summary"]["mean_ball_residual_cm_s"])
        # run_f fallback sprint rate clamped at 0.75 in run row
        runf = [s for s in cur["samples"] if s["role_requested"] == "run_f" and s["direction"] == 0.0][0]
        self.assertTrue(runf["rate_clamped"])
        self.assertAlmostEqual(runf["rate_scale"], 0.75, places=4)

    def test_pair_sync_benefit(self):
        pairs = json.loads((STAGE / "Reports" / "pair_sync_metrics.json").read_text(encoding="utf-8"))
        rec = pairs["recommended_plan"]
        self.assertLess(rec["summary"]["mean_phase_error_marker_sync_deg"],
                        rec["summary"]["mean_phase_error_no_markers_deg"])
        for pr in rec["pairs"]:
            if not pr.get("is_grid_neighbor"):
                continue
            ph = pr["phase_no_markers"]["rms_deg"]
            pm = (pr.get("phase_marker_sync_ab") or {}).get("rms_deg")
            if pm is not None:
                self.assertLess(pm, ph, (pr["clip_a"], pr["clip_b"], ph, pm))
        # direct check: walk vs BL has large normalized-time offset, fixed by markers
        m = gm.evaluate_pair(self.analyses["LookAtPOI_test_walk_loop"], self.analyses["M_Relaxed_Run_Loop_BL"])
        self.assertGreater(m["phase_no_markers"]["rms_deg"], 60.0)
        self.assertLess(m["phase_marker_sync_ab"]["rms_deg"], 20.0)
        self.assertTrue(m["both_marked_loops"])

    def test_plan_semantics_and_trim_window(self):
        sem = ue_sync._validate_plan_semantics(self.plan)
        self.assertTrue(sem["ok"], sem["issues"])
        walk = self.analyses["LookAtPOI_test_walk_loop"]
        tw = gm.compute_trim_window(walk, 2)
        self.assertIsNotNone(tw)
        self.assertEqual(tw["target_cycles"], 2)
        self.assertGreater(tw["end_t"], tw["start_t"])
        ms_after = gm.proposed_markers_for_trim(walk, tw)
        self.assertEqual(len(ms_after), 4)
        self.assertTrue(all(0.0 <= m["time"] < tw["end_t"] - tw["start_t"] + 1e-6 for m in ms_after))


class AutoIncludeExtraOutputsTests(unittest.TestCase):
    def test_extra_outputs_auto_included_and_supported(self):
        tmp = TMP_ROOT / "extra"
        if tmp.exists():
            shutil.rmtree(tmp)
        extra_dir = tmp / "extra_reports"
        out_dir = tmp / "out"
        plan_out = tmp / "plan.json"
        extra_dir.mkdir(parents=True)
        # new forward jog: 3 cycles (differs from 4-cycle base loops), 2.4 s, 420 cm/s forward
        jog = _synthetic_loop_report("M_New_Jog_Loop_F", "/Game/Guard/MotionTransfer/Anims/MT_M_New_Jog_Loop_F",
                                     cycles=3, period=0.8, root_speed=420.0, direction_deg=0.0)
        # new stationary crouch idle: pelvis lowered 22 cm, root speed 0
        crouch_idle = _synthetic_loop_report("M_New_Crouch_Idle_Loop", "/Game/Guard/MotionTransfer/Anims/MT_M_New_Crouch_Idle_Loop",
                                             cycles=0, period=1.0, root_speed=0.0, direction_deg=0.0, crouch=22.0, stationary=True)
        ev = {"schema": 1, "run_id": "synthetic_extra", "clips": {}}
        for item in (jog, crouch_idle):
            cid = item["doc"]["id"]
            ev["clips"][cid] = item["raw"]
            (extra_dir / f"{cid}.json").write_text(json.dumps(item["doc"], ensure_ascii=False), encoding="utf-8")
            (extra_dir / f"{cid}.verify.json").write_text(json.dumps({"verify": item["doc"]["verify"]}), encoding="utf-8")
        (extra_dir / "raw_motion_evidence.json").write_text(json.dumps(ev, ensure_ascii=False), encoding="utf-8")
        cmd = [sys.executable, str(HERE / "stride_analyze.py"),
               "--extra-report-dir", str(extra_dir),
               "--assign", "run_f=M_New_Jog_Loop_F",
               "--assign", "crouch_idle=M_New_Crouch_Idle_Loop",
               "--ignore-content-existence",
               "--out-dir", str(out_dir), "--plan-out", str(plan_out)]
        p = subprocess.run(cmd, cwd=str(REPO), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
        plan = json.loads(plan_out.read_text(encoding="utf-8"))
        targets = {t["clip_id"]: t for t in plan["marker_targets"]}
        self.assertIn("M_New_Jog_Loop_F", targets)
        self.assertEqual(targets["M_New_Jog_Loop_F"]["cycles"], 3)
        self.assertEqual(len(targets["M_New_Jog_Loop_F"]["markers"]), 6)
        # stationary crouch idle must remain unmarked
        unmarked = {u["clip_id"] for u in plan["unmarked_clips"]}
        self.assertIn("M_New_Crouch_Idle_Loop", unmarked)
        # differing cycle-count clip (3 cycles) still shares cyclic [L,R] pattern with 4-cycle clips
        rec = plan["blendspace_recommended"]
        self.assertTrue(rec["marker_validation"]["marker_sync_will_activate"])
        self.assertEqual(rec["marker_validation"]["expected_sample_index_with_markers"], 9)
        sel = rec["summary"]["selected_roles"]
        self.assertEqual(sel["run_f"], "M_New_Jog_Loop_F")
        self.assertEqual(sel["crouch_idle"], "M_New_Crouch_Idle_Loop")
        # run_f should now be a matching-direction sample (0 deg error)
        runf = [s for s in rec["samples"] if s["role_requested"] == "run_f" and s["direction"] == 0.0][0]
        self.assertEqual(runf["clip_id"], "M_New_Jog_Loop_F")
        self.assertAlmostEqual(runf["slip"]["clip_direction_error_deg"], 0.0, places=1)
        sem = ue_sync._validate_plan_semantics(plan)
        self.assertTrue(sem["ok"], sem["issues"])


class MockUERehearsalTests(unittest.TestCase):
    def setUp(self):
        self.root = TMP_ROOT / "ue"
        if self.root.exists():
            shutil.rmtree(self.root)
        self.root.mkdir(parents=True)
        self._saved = {k: getattr(ue_sync, k) for k in ("REPO", "SAVED_ROOT", "RUNS_ROOT", "REPORTS_ROOT", "BACKUPS_ROOT", "unreal")}
        ue_sync.REPO = self.root
        ue_sync.SAVED_ROOT = self.root / "Saved" / "StridePhase"
        ue_sync.RUNS_ROOT = ue_sync.SAVED_ROOT / "Runs"
        ue_sync.REPORTS_ROOT = ue_sync.SAVED_ROOT / "Reports"
        ue_sync.BACKUPS_ROOT = ue_sync.SAVED_ROOT / "Backups"
        self.fake = mock_ue.FakeUnreal()
        ue_sync.unreal = self.fake
        self.plan = json.loads(REAL_PLAN.read_text(encoding="utf-8"))
        mock_ue.populate_from_plan(self.fake, self.plan)

    def tearDown(self):
        for k, v in self._saved.items():
            setattr(ue_sync, k, v)

    def test_probe_markers_inplace_verify_rollback(self):
        pr = ue_sync.probe(REAL_PLAN, run_id="t_probe")
        self.assertTrue(pr["ok"], pr["errors"])
        self.assertEqual(len(pr["targets"]), 7)
        self.assertTrue(all(not t["source_check"].get("reasons") for t in pr["targets"]))
        ap = ue_sync.apply(REAL_PLAN, mode="markers_inplace", run_id="t_apply_inplace")
        self.assertTrue(ap["ok"], ap["errors"])
        applied = [t for t in ap["targets"] if t["status"] == "applied_saved_verified"]
        self.assertEqual(len(applied), 7)
        for t in applied:
            self.assertEqual(t["marker_count_after"], 8)
        # idempotent re-run on already marked assets
        ap2 = ue_sync.apply(REAL_PLAN, mode="markers_inplace", run_id="t_apply_inplace_2")
        self.assertTrue(ap2["ok"], ap2["errors"])
        self.assertTrue(all(t["status"] == "already_applied_idempotent" for t in ap2["targets"]))
        vr = ue_sync.verify(REAL_PLAN, run_id="t_apply_inplace")
        self.assertTrue(vr["ok"], vr["errors"])
        self.assertEqual(vr["blendspace"]["sample_index_with_markers"], 9)
        rb = ue_sync.rollback("t_apply_inplace", REAL_PLAN)
        self.assertTrue(rb["ok"], rb["errors"])
        for t in self.plan["marker_targets"]:
            seq = self.fake.load_asset(t["package"])
            self.assertEqual(len(seq.markers), 0, t["clip_id"])
            self.assertFalse(seq.root_motion_enabled)
            self.assertEqual(sorted(seq.curves.keys()), sorted(t["curves"]))
            self.assertIn(t["clip_id"], self.fake._registry.get(t["package"], seq).package or "")

    def test_duplicate_mode_rebind_and_rollback(self):
        ap = ue_sync.apply(REAL_PLAN, mode="duplicate", run_id="t_apply_dup",
                           rebind_blendspace="/Game/Guard/GaitStudio/BS_GuardGaitStand")
        self.assertTrue(ap["ok"], ap["errors"] + [ap.get("cleanup")])
        self.assertEqual(len(ap["blendspace_rebind"]["mapping"]), 7)
        bs = self.fake.load_asset("/Game/Guard/GaitStudio/BS_GuardGaitStand")
        self.assertEqual(bs.sample_index_with_markers, 9)
        self.assertTrue(bs.allow_marker_based_sync)
        # originals untouched, copies marked
        for t in self.plan["marker_targets"]:
            src = self.fake.load_asset(t["package"])
            self.assertEqual(len(src.markers), 0, t["clip_id"])
            dup_pkg = ue_sync._dup_package_for(t["clip_id"], t["package"])
            dup = self.fake.load_asset(dup_pkg)
            self.assertIsNotNone(dup)
            self.assertEqual(len(dup.markers), 8, t["clip_id"])
        vr = ue_sync.verify(REAL_PLAN, run_id="t_apply_dup")
        self.assertTrue(vr["ok"], vr["errors"])
        self.assertEqual(vr["blendspace"]["sample_index_with_markers"], 9)
        rb = ue_sync.rollback("t_apply_dup", REAL_PLAN)
        self.assertTrue(rb["ok"], rb["errors"])
        for t in self.plan["marker_targets"]:
            dup_pkg = ue_sync._dup_package_for(t["clip_id"], t["package"])
            self.assertFalse(self.fake.EditorAssetLibrary.does_asset_exist(dup_pkg), dup_pkg)
            src = self.fake.load_asset(t["package"])
            self.assertEqual(len(src.markers), 0)
        # BS restored to original packages
        bs2 = self.fake.load_asset("/Game/Guard/GaitStudio/BS_GuardGaitStand")
        pkgs = {s.animation.package for s in bs2.samples}
        self.assertTrue(all(not p.startswith(ue_sync.CREATED_PREFIX) for p in pkgs))
        self.assertEqual(bs2.sample_index_with_markers, -1)

    def test_trim_duplicate_copy_mode(self):
        # build temp plan with optional trim window for the walk loop to 2 cycles
        clips, _ = gm.load_corpus(BASE_EVIDENCE)
        walk_an = gm.analyze_clip(clips["LookAtPOI_test_walk_loop"])
        tw = gm.compute_trim_window(walk_an, 2)
        tw["markers_after_trim"] = gm.proposed_markers_for_trim(walk_an, tw)
        plan = copy.deepcopy(self.plan)
        plan["optional_trim_plan"] = {"mode": "common_cycles", "target_cycles": 2,
                                      "clips": {"LookAtPOI_test_walk_loop": tw}}
        plan_path = self.root / "plan_trim.json"
        plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        ap = ue_sync.apply(plan_path, mode="trim_duplicate", clip_ids=["LookAtPOI_test_walk_loop"],
                           run_id="t_apply_trim")
        self.assertTrue(ap["ok"], ap["errors"] + [ap.get("cleanup"), ap.get("traceback")])
        dup_pkg = ue_sync._dup_package_for("LookAtPOI_test_walk_loop", "MT")
        t = [x for x in ap["targets"] if x["clip_id"] == "LookAtPOI_test_walk_loop"][0]
        self.assertEqual(t["status"], "applied_saved_verified")
        self.assertEqual(t["trim"]["ok"], True)
        self.assertAlmostEqual(t["length_after"], tw["end_t"] - tw["start_t"], places=2)
        self.assertEqual(t["marker_count_after"], 4)
        vr = ue_sync.verify(plan_path, run_id="t_apply_trim")
        self.assertTrue(vr["ok"], vr["errors"])
        src = self.fake.load_asset("/Game/Guard/MotionTransfer/Anims/MT_LookAtPOI_test_walk_loop")
        self.assertEqual(len(src.markers), 0)
        self.assertAlmostEqual(src.length, 4.1, places=4)
        rb = ue_sync.rollback("t_apply_trim", plan_path)
        self.assertTrue(rb["ok"], rb["errors"])
        dup_seq = self.fake.load_asset(ue_sync._dup_package_for("LookAtPOI_test_walk_loop", "MT_LookAtPOI_test_walk_loop"))
        self.assertIsNone(dup_seq)


def main():
    if TMP_ROOT.exists():
        shutil.rmtree(TMP_ROOT)
    TMP_ROOT.mkdir(parents=True, exist_ok=True)
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    shutil.rmtree(TMP_ROOT, ignore_errors=True)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
