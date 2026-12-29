# -*- coding: utf-8 -*-
"""ContactMotion RebuildGuard copy of Saved/GaitStudio/Tools/build_step2_bs_v2.py.

Idle Speed==0 samples must remain native MM_Idle (never MT_LookAtPOI_test_relaxed_idle_loop).
Reads RebuildGuard/asset_plan.MM_Idle.json; writes reports only under Stage/Animation/ContactMotion/Runs/RebuildGuard.
Original Saved/GaitStudio scripts/assets are untouched unless the integration session explicitly runs this copy.
"""
import json
import pathlib
import sys
import traceback

sys.path.insert(0, r"E:/Projects/ThreeBody/Saved/GaitStudio/Tools")
import gait_asset_lib as lib
import unreal

REPO = pathlib.Path(r"E:/Projects/ThreeBody")
PLAN_PATH = REPO / "Stage/Animation/ContactMotion/RebuildGuard/asset_plan.MM_Idle.json"
OUT_DIR = REPO / "Stage/Animation/ContactMotion/Runs/RebuildGuard"
OUT_DIR.mkdir(parents=True, exist_ok=True)
plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
bs_plan = plan["blendspace"]
new_bs = plan["new_assets"]["blendspace"]
report = {"kind": "build_step2_bs_v2", "utc": lib.utc_iso(), "ok": False, "errors": [], "blendspace": new_bs}
try:
    lib.refresh_registry([lib.GAIT_DIR, lib.ANIM_DIR, "/Game/Guard/MotionTransfer/Anims", "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins"])
    bs_lib = getattr(unreal, "BlendSpaceScriptingLibrary", None)
    if bs_lib is None:
        raise RuntimeError("BlendSpaceScriptingLibrary unavailable")
    report["anti_regression"] = {"idle_clip": plan["blendspace"]["samples"][0]["clip_id"],
                                 "forbid": "LookAtPOI_test_relaxed_idle_loop"}
    # remove unused SP copy block intentionally omitted: no destructive cleanup in RebuildGuard copy
    if not lib.asset_exists(new_bs):
        raise RuntimeError("BS_GuardGaitStand missing (expected existing asset to update)")
    needed = sorted(set(s["package"] for s in bs_plan["samples"]))
    seq_cache = {}
    for pkg in needed:
        if not lib.asset_exists(pkg):
            raise RuntimeError("sample package missing: " + pkg)
        a = lib.load_asset(pkg)
        if a is None or lib.class_name(a) != "AnimSequence":
            raise RuntimeError("sample unavailable/not AnimSequence: " + pkg)
        if pkg.endswith("_SP") and len(lib.read_markers(a)) != 8:
            raise RuntimeError("SP markers missing: " + pkg)
        seq_cache[pkg] = a
    bs = lib.load_asset(new_bs)
    if bs is None or lib.class_name(bs) != "BlendSpace":
        raise RuntimeError("BS load failed")
    axes = [unreal.BlendParameter(display_name=str(ax["name"]), min=float(ax["min"]), max=float(ax["max"]),
                                  grid_num=int(ax["grid"]), snap_to_grid=bool(ax["snap"]), wrap_input=bool(ax.get("wrap", False)))
            for ax in bs_plan["axes"]]
    samples = [unreal.BlendSample(animation=seq_cache[s["package"]],
                                  sample_value=unreal.Vector(x=float(s["direction"]), y=float(s["speed"]), z=0.0),
                                  rate_scale=float(s["rate_scale"]), mirror=False,
                                  use_single_frame_for_blending=False, frame_index_to_sample=0)
               for s in bs_plan["samples"]]
    n = bs_lib.setup(bs, axes, samples)
    report["setup_return"] = n
    if n is None or int(n) != len(samples):
        raise RuntimeError("setup returned %r expected %d" % (n, len(samples)))
    bs.set_editor_property("loop", True)
    bs.set_editor_property("allow_marker_based_sync", True)
    if not lib.save_loaded(bs):
        raise RuntimeError("save failed")
    lib.refresh_registry([lib.GAIT_DIR])
    check = lib.load_asset(new_bs)
    num_samples = int(check.get_num_samples())
    marker_index = int(check.get_sample_index_with_markers())
    readback = []
    for i in range(num_samples):
        smp = check.get_sample(i)
        anim = smp.animation; val = smp.sample_value
        readback.append({"index": i, "animation": anim.get_path_name() if anim else None,
                         "dir": round(float(val.x), 4), "speed": round(float(val.y), 4),
                         "rate_scale": round(float(smp.rate_scale), 4)})
    mismatches = []
    if num_samples != len(bs_plan["samples"]):
        mismatches.append("sample_count %d != %d" % (num_samples, len(bs_plan["samples"])))
    for i, (rb, exp) in enumerate(zip(readback, bs_plan["samples"])):
        if lib.pkg_root(rb["animation"] or "") != lib.pkg_root(exp["package"]):
            mismatches.append("sample[%d] anim %s != %s" % (i, rb["animation"], exp["package"]))
        if abs(rb["dir"] - exp["direction"]) > 1e-3 or abs(rb["speed"] - exp["speed"]) > 1e-3 or abs(rb["rate_scale"] - exp["rate_scale"]) > 1e-3:
            mismatches.append("sample[%d] mismatch %r %r %r" % (i, rb["dir"], rb["speed"], rb["rate_scale"]))
    # Anti-regression: every zero-speed sample must be native MM_Idle, never old MT idle.
    zero_samples = [r for r in readback if abs(float(r["speed"])) <= 1e-3]
    idle_bad = [r for r in zero_samples if not (r.get("animation") or "").endswith("/MM_Idle.MM_Idle")]
    old_idle = [r for r in readback if "LookAtPOI_test_relaxed_idle_loop" in (r.get("animation") or "")]
    report["zero_speed_samples"] = zero_samples
    report["idle_mm_idle_ok"] = (len(zero_samples) == 9 and not idle_bad and not old_idle)
    if not report["idle_mm_idle_ok"]:
        mismatches.append("idle anti-regression failed: zero=%d bad=%r old=%r" % (len(zero_samples), idle_bad, old_idle))
    if marker_index != int(bs_plan["expected_sample_index_with_markers"]):
        mismatches.append("marker index %d != %d" % (marker_index, int(bs_plan["expected_sample_index_with_markers"])))
    try:
        rv = bool(check.is_runtime_data_valid_for_sample_count())
    except Exception as e:
        rv = "err:%r" % (e,)
    if rv is not True:
        mismatches.append("runtime_data_valid=%r" % (rv,))
    file_info = lib.file_info(new_bs)
    report.update({"sample_count": num_samples, "sample_index_with_markers": marker_index,
                   "runtime_data_valid": rv, "samples_readback": readback, "mismatches": mismatches, "file": file_info})
    if mismatches:
        report["errors"].extend(mismatches)
    else:
        report["ok"] = True
    # no Saved/GaitStudio ledger mutation in RebuildGuard copy; report is written under Stage/Animation/ContactMotion/Runs/RebuildGuard
except Exception as e:
    report["errors"].append("fatal: %r" % (e,))
    report["traceback"] = traceback.format_exc()
lib.write_json(OUT_DIR / "build_step2_bs_v2_mmidle.json", report)
lib.log("step2v2mmidle done ok=%s errors=%d" % (report["ok"], len(report["errors"])))
