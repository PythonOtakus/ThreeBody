#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline preview renders + continuous keyframe motion validation for ElderGarments (Cycles CPU, low concurrency).

Run AFTER build_elder_garments.py:
  E:\\Blender\\blender.exe -b --factory-startup -t 4 --python validate_and_preview.py -- [--quick] [--no-motion-renders]
Does not modify the saved .blend or any source/engine asset; writes only Stage/Characters/ElderGarments/Previews & Reports.
"""
from __future__ import annotations

import json
import math
import pathlib
import sys
import time

import bpy
import numpy as np
from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
BLEND = STAGE / "Assets" / "Blend" / "ElderGarments_Wenwang.blend"
PREV = STAGE / "Previews"
MOTION_DIR = PREV / "Motion"
REPORTS = STAGE / "Reports"
QUICK = "--quick" in sys.argv
NO_MOTION_RENDERS = "--no-motion-renders" in sys.argv
SKIP_PREVIEWS = "--skip-previews" in sys.argv


def look_at(cam, loc, target):
    cam.location = Vector(loc)
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()


def setup_render(scene, w, h, samples):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 4
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False


def render_still(scene, cam, name, loc, target, lens, w, h, samples, outdir):
    cam.data.lens = lens
    look_at(cam, loc, target)
    setup_render(scene, w, h, samples)
    scene.render.filepath = str(outdir / name)
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"RENDERED {name} {time.time()-t0:.1f}s", flush=True)


def set_bone_rots(pb, rots):
    """Set pose rotation from a list of (world_axis, angle) rotations."""
    Rrest = pb.bone.matrix_local.to_3x3()
    Rinv = Rrest.inverted()
    q = Quaternion()
    for axis, ang in rots:
        la = (Rinv @ Vector(axis)).normalized()
        q = Quaternion(la, ang) @ q
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = q


def set_bone_loc_world(pb, offset):
    Rinv = pb.bone.matrix_local.to_3x3().inverted()
    pb.location = Rinv @ Vector(offset)


def make_motion_action(rig, frames=144, fps=24):
    scene = bpy.context.scene
    scene.render.fps = fps
    scene.frame_start = 1
    scene.frame_end = frames
    rig.animation_data_clear()
    rig.animation_data_create()
    try:
        bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    except Exception:
        pass
    pb = rig.pose.bones
    for name in pb.keys():
        pb[name].rotation_mode = "QUATERNION"
        pb[name].rotation_quaternion = Quaternion()
        pb[name].location = Vector((0, 0, 0))

    X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
    keys = list(range(1, frames + 1, 4))
    if keys[-1] != frames:
        keys.append(frames)
    for f in keys:
        t = (f - 1) / fps
        ph = 2 * math.pi * t / 2.0       # 2s stride cycle
        ph2 = 2 * math.pi * t / 4.0      # 4s sway/look cycle
        # root/pelvis: subtle weight shift & bob
        set_bone_loc_world(pb["pelvis"], (0.010 * math.sin(ph2), 0.008 * math.sin(ph), 0.012 * math.cos(2 * ph) - 0.006))
        set_bone_rots(pb["pelvis"], [(Z, 0.06 * math.sin(ph)), (Y, 0.025 * math.sin(ph2))])
        # spine: breathing + gentle twist
        set_bone_rots(pb["spine_02"], [(X, 0.035 + 0.025 * math.sin(2 * ph)), (Z, 0.04 * math.sin(ph2))])
        set_bone_rots(pb["spine_03"], [(X, 0.030 + 0.020 * math.sin(2 * ph + 0.4)), (Z, 0.05 * math.sin(ph2 + 0.2))])
        set_bone_rots(pb["spine_04"], [(X, 0.020 + 0.018 * math.sin(2 * ph + 0.8)), (Z, 0.05 * math.sin(ph2 + 0.4))])
        set_bone_rots(pb["spine_05"], [(X, 0.012 * math.sin(ph2))])
        # neck/head look-around
        set_bone_rots(pb["neck_01"], [(Z, 0.08 * math.sin(ph2 + 0.5)), (X, 0.03 * math.sin(ph))])
        set_bone_rots(pb["head"], [(Z, 0.12 * math.sin(ph2 + 0.8)), (X, 0.035 * math.sin(2 * ph))])
        # arms swing opposite to legs (forward/back around world X)
        for side, sgn in (("l", 1.0), ("r", -1.0)):
            set_bone_rots(pb["clavicle_" + side], [(X, 0.03 * sgn * math.sin(ph))])
            set_bone_rots(pb["upperarm_" + side], [(X, 0.26 * sgn * math.sin(ph)), (Y, -0.04 * sgn)])
            set_bone_rots(pb["lowerarm_" + side], [(X, 0.20 + 0.12 * math.sin(ph + 0.5 * sgn))])
            set_bone_rots(pb["hand_" + side], [(X, 0.06 * math.sin(ph + 0.8 * sgn))])
        # legs: walk-in-place
        for side, sgn in (("l", 1.0), ("r", -1.0)):
            set_bone_rots(pb["thigh_" + side], [(X, -0.24 * sgn * math.sin(ph))])
            set_bone_rots(pb["calf_" + side], [(X, 0.16 + 0.16 * max(0.0, sgn * math.sin(ph + 0.5)))])
            set_bone_rots(pb["foot_" + side], [(X, -0.06 * sgn * math.sin(ph))])
        # keyframe all animated bones
        for bname in ("pelvis", "spine_02", "spine_03", "spine_04", "spine_05", "neck_01", "head",
                      "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l", "hand_r",
                      "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r"):
            b = pb[bname]
            b.keyframe_insert(data_path="rotation_quaternion", frame=f)
            if bname == "pelvis":
                b.keyframe_insert(data_path="location", frame=f)
    # linear interpolation to avoid overshoot
    if rig.animation_data and rig.animation_data.action:
        try:
            for fc in rig.animation_data.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"
        except Exception:
            pass
    scene.frame_set(1)


def eval_verts(ob, dg):
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    v = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get("co", v)
    v = v.reshape(-1, 3)
    ev.to_mesh_clear()
    return v


def validate_motion(rig, body_ob, scene, quick=False):
    rep = {"ok": False, "frames_total": 144, "fps": 24, "duration_s": 6.0, "frames_evaluated": 0,
           "method": "Blender armature LBS evaluation + BVH signed-distance check against m_tal_nrw proxy body",
           "notes": "Continuous keyframed idle/stride/twist/arm-swing clip; checks weights, normalization, deformation range and proxy-body penetration in covered zones."}
    # --- weight audit
    wchecks = []
    total_verts = 0; bad_sum = 0; max_infl = 0; unweighted = 0
    for ob in scene.objects:
        if ob.type != "MESH" or not ob.name.startswith("EG_"):
            continue
        me = ob.data
        total_verts += len(me.vertices)
        for v in me.vertices:
            ws = [g.weight for g in v.groups if g.weight > 1e-6]
            if not ws:
                unweighted += 1; continue
            if abs(sum(ws) - 1.0) > 0.012:
                bad_sum += 1
            max_infl = max(max_infl, len(ws))
        wchecks.append({"object": ob.name, "verts": len(me.vertices)})
    rep["weight_audit"] = {"verts": total_verts, "unweighted": unweighted, "bad_sum": bad_sum, "max_influences": max_infl,
                           "ok": unweighted == 0 and bad_sum == 0 and max_infl <= 4}
    # --- objects to check for penetration (covered core layers)
    check_prefixes = ("EG_Robe_Upper", "EG_Robe_BackFill", "EG_InnerChest", "EG_Sleeve_", "EG_Skirt_", "EG_Trousers", "EG_Boots",
                      "EG_ArmWrap_", "EG_LegWrap_", "EG_Fur_Mantle_", "EG_Sash")
    targets = [o for o in scene.objects if o.type == "MESH" and o.name.startswith(check_prefixes) and len(o.data.vertices) > 0]
    rest = {o.name: eval_verts(o, bpy.context.evaluated_depsgraph_get()) for o in targets}
    targets = [o for o in targets if len(rest[o.name]) > 0]
    # body polygons (triangles) from evaluated body proxy (topology constant)
    body_me = body_ob.data
    body_polys = [tuple(p.vertices) for p in body_me.polygons]
    frame_step = 8 if quick else 4
    frames = list(range(1, 145, frame_step))
    max_disp = {o.name: 0.0 for o in targets}
    per_obj = {o.name: {"samples": 0, "inside_over_4mm": 0, "worst_depth_m": 0.0} for o in targets}
    worst = []
    total_samples = 0; total_inside = 0; max_depth = 0.0
    per_frame = []
    for f in frames:
        scene.frame_set(f)
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        bv = eval_verts(body_ob, dg)
        bvh = BVHTree.FromPolygons([tuple(x) for x in bv], body_polys, all_triangles=True)
        f_inside = 0; f_max = 0.0; f_count = 0
        for ob in targets:
            gv = eval_verts(ob, dg)
            rv = rest[ob.name]
            if len(gv) == 0:
                continue
            if len(gv) == len(rv):
                d = float(np.linalg.norm(gv - rv, axis=1).max())
                if d > max_disp[ob.name]:
                    max_disp[ob.name] = d
            stride = max(1, len(gv) // (700 if quick else 1400))
            o_inside = 0; o_max = 0.0; o_count = 0
            for i in range(0, len(gv), stride):
                pt = Vector(gv[i].tolist())
                loc, nrm, idx, dist = bvh.find_nearest(pt, 0.25)
                if loc is None:
                    continue
                o_count += 1
                signed = (pt - loc).dot(nrm)
                if signed < -0.004:
                    o_inside += 1
                    if signed < o_max:
                        o_max = signed
                        if len(worst) < 40:
                            worst.append({"frame": f, "object": ob.name, "depth_m": round(float(signed), 4),
                                          "pos": [round(float(x), 3) for x in gv[i]]})
            po = per_obj[ob.name]
            po["samples"] += o_count; po["inside_over_4mm"] += o_inside
            po["worst_depth_m"] = round(min(po["worst_depth_m"], o_max), 4)
            f_count += o_count; f_inside += o_inside; f_max = min(f_max, o_max)
        total_samples += f_count; total_inside += f_inside; max_depth = min(max_depth, f_max)
        per_frame.append({"frame": f, "samples": f_count, "inside_4mm": f_inside, "max_depth_m": round(float(f_max), 4)})
        print(f"MOTION frame {f}: samples={f_count} inside={f_inside} max_depth={f_max:.4f}", flush=True)
    rep["frames_evaluated"] = len(frames)
    rep["penetration"] = {"samples": total_samples, "inside_over_4mm": total_inside,
                          "fraction": round(total_inside / max(1, total_samples), 6),
                          "worst_depth_m": round(float(max_depth), 4), "worst": worst[:12]}
    rep["per_object"] = {k: {**v, "fraction": round(v["inside_over_4mm"] / max(1, v["samples"]), 5)} for k, v in per_obj.items()}
    rep["max_vertex_displacement_m"] = {k: round(v, 4) for k, v in sorted(max_disp.items(), key=lambda kv: -kv[1])}
    rep["per_frame"] = per_frame
    max_d = max(max_disp.values()) if max_disp else 0.0
    rep["deformation_moves"] = bool(max_d > 0.05)
    # tolerance: very small penetration fraction & no deep penetration (tunable after visual check)
    rep["ok"] = bool(rep["weight_audit"]["ok"] and rep["deformation_moves"] and rep["frames_evaluated"] >= 24
                     and rep["penetration"]["fraction"] < 0.012 and max_depth > -0.025)
    rep["thresholds"] = {"inside_fraction_max": 0.012, "worst_depth_min_m": -0.025, "min_displacement_m": 0.05}
    return rep


def main():
    t0 = time.time()
    PREV.mkdir(parents=True, exist_ok=True); MOTION_DIR.mkdir(parents=True, exist_ok=True); REPORTS.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(BLEND))
    scene = bpy.context.scene
    cam = bpy.data.objects.get("PREVIEW_Cam")
    rig = bpy.data.objects.get("Wenwang_MetaHuman_Rig")
    body_ob = bpy.data.objects.get("PREVIEW_Wenwang_ProxyBody_m_tal_nrw")
    if cam is None or rig is None or body_ob is None:
        raise RuntimeError("required preview objects missing in blend")
    for cname in ("PROP_SWORD_BARE",):
        c = bpy.data.collections.get(cname)
        if c:
            c.hide_render = True; c.hide_viewport = True
    scene.camera = cam
    # preview renders
    samples_full = 10 if QUICK else 26
    samples_close = 10 if QUICK else 30
    W, H = (480, 640) if QUICK else (720, 980)
    CW, CH = (480, 480) if QUICK else (820, 820)
    views = [
        ("01_front.png", (0.0, 4.15, 1.02), (0.0, 0.0, 0.93), 60, W, H, samples_full),
        ("02_three_quarter.png", (-2.35, 3.35, 1.12), (0.0, 0.0, 0.94), 62, W, H, samples_full),
        ("03_side.png", (-4.15, 0.35, 1.00), (0.0, 0.0, 0.94), 62, W, H, samples_full),
        ("04_back.png", (0.0, -4.15, 1.02), (0.0, 0.0, 0.94), 60, W, H, samples_full),
        ("05_shoulder_closeup.png", (-1.15, 1.50, 1.62), (-0.01, 0.02, 1.43), 72, CW, CH, samples_close),
        ("06_waist_knot_sword_closeup.png", (-1.60, 2.10, 1.03), (-0.18, 0.02, 0.93), 66, CW, CH, samples_close),
        ("07_hem_boots_closeup.png", (-0.85, 2.25, 0.60), (0.0, 0.02, 0.39), 65, CW, CH, samples_close),
        ("08_fur_back_closeup.png", (0.95, -2.15, 1.48), (0.04, -0.06, 1.30), 70, CW, CH, samples_close),
        ("09_box_mount_channel.png", (0.25, -2.35, 1.36), (0.0, -0.10, 1.27), 65, CW, CH, samples_close),
    ]
    rendered = []
    if not SKIP_PREVIEWS:
        for name, loc, target, lens, w, h, samples in views:
            render_still(scene, cam, name, loc, target, lens, w, h, samples, PREV)
            rendered.append(name)
    # motion validation
    make_motion_action(rig, frames=144, fps=24)
    motion = validate_motion(rig, body_ob, scene, quick=QUICK)
    motion["rendered_previews"] = rendered
    motion["elapsed_previews_s"] = round(time.time() - t0, 1)
    # motion keyframe renders (3q)
    motion_frames = []
    if not NO_MOTION_RENDERS:
        scene.frame_set(1)
        mviews = [1, 25, 49, 73, 97, 121]
        for f in mviews:
            scene.frame_set(f)
            render_still(scene, cam, f"motion_f{f:03d}.png", (-2.35, 3.55, 1.12), (0.0, 0.0, 0.94), 62,
                         420, 560, 10 if QUICK else 16, MOTION_DIR)
            motion_frames.append(f"motion_f{f:03d}.png")
    motion["motion_frames_rendered"] = motion_frames
    (REPORTS / "motion_validation.json").write_text(json.dumps(motion, indent=2, ensure_ascii=False), encoding="utf-8")
    print("VALIDATION OK" if motion["ok"] else "VALIDATION FAIL", json.dumps({k: motion[k] for k in ("ok", "frames_evaluated", "penetration", "weight_audit", "max_vertex_displacement_m")}, ensure_ascii=False)[:1200])


if __name__ == "__main__":
    main()
