#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CourtCast offline rope-pull animation authoring in Blender (background, CPU only).

Inputs (read-only, owned project/Fab assets):
  * Stage/Animation/MotionSourceReview/Data/bundles/MSR_M_Relaxed_Stand_Idle_Loop.json
    -> 93-bone clean UEFN Mannequin FK bundle (base rest/idle pose + hierarchy).
  * Fact measurements from owned Epic Game Animation Sample raw clip
    M_relaxed_ragdoll_shove_stand_F_A (two-hand forward exertion) recorded in
    Selection/source_measurements.json; not re-parsed here.

Outputs (written only under Stage/Characters/CourtCast/Assets/Anims):
  * CC_RopePull_Loop.bundle.json  (UEFN 93-bone, 30fps, 121 keys / 4.0s loop)
  * CC_RopePull_Loop.fbx          (armature + baked action for DCC inspection)
  * CC_RopePull_Loop.validation.json (offline kinematics checks, not engine run)

Run:
  E:/Blender/blender.exe --background --factory-startup \
      --python Stage/Characters/CourtCast/Tools/build_ropepull_animation.py
"""
from __future__ import annotations

import json
import math
import pathlib
import sys
import time

import bpy
from mathutils import Matrix, Quaternion, Vector

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
BASE_BUNDLE = STAGE / "Assets" / "Reference" / "MSR_M_Relaxed_Stand_Idle_Loop.json"
OUT_DIR = STAGE / "Assets" / "Anims"
OUT_JSON = OUT_DIR / "CC_RopePull_Loop.bundle.json"
OUT_FBX = OUT_DIR / "CC_RopePull_Loop.fbx"
OUT_VALID = OUT_DIR / "CC_RopePull_Loop.validation.json"

FPS = 30
LOOP_FRAMES = 120          # 4.0 s; runtime scales play rate by half pendulum period / 4.0
KEYS = LOOP_FRAMES + 1
CLIP_ID = "CC_RopePull_Loop"
ASSET_NAME = "CC_RopePull_Loop"
SOURCE_NAME = "RopePull_Loop"

# UE component space of the UEFN Mannequin: +X left, +Y forward, +Z up (cm).
# Proper rotation into Blender armature space (det = +1) so quaternion algebra is preserved.
C = Matrix(((0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)))
CT = C.transposed()

AXIS_X = Vector((1.0, 0.0, 0.0))
AXIS_Y = Vector((0.0, 1.0, 0.0))
AXIS_Z = Vector((0.0, 0.0, 1.0))


def log(msg: str) -> None:
    print(f"[CourtCast][RopePull] {msg}", flush=True)


def clamp(v: float, a: float, b: float) -> float:
    return a if v < a else (b if v > b else v)


def smooth01(x: float) -> float:
    x = clamp(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def smoother01(x: float) -> float:
    x = clamp(x, 0.0, 1.0)
    return x * x * x * (x * (x * 6.0 - 15.0) + 10.0)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def qnorm(q: Quaternion) -> Quaternion:
    q = q.copy()
    q.normalize()
    return q


def q_axis(axis: Vector, deg: float) -> Quaternion:
    return Quaternion(axis.normalized(), math.radians(deg))


def q_between(v_from: Vector, v_to: Vector) -> Quaternion:
    a = v_from.normalized()
    b = v_to.normalized()
    d = clamp(a.dot(b), -1.0, 1.0)
    if d > 0.999999:
        return Quaternion((1.0, 0.0, 0.0, 0.0))
    if d < -0.999999:
        ortho = a.cross(Vector((0.0, 0.0, 1.0)))
        if ortho.length < 1e-5:
            ortho = a.cross(Vector((1.0, 0.0, 0.0)))
        return Quaternion(ortho.normalized(), math.pi)
    return qnorm(a.cross(b).to_track_quat("Z", "Y"))
    # unreachable; replaced by explicit axis-angle below


def rotation_between(a: Vector, b: Vector) -> Quaternion:
    a = a.normalized()
    b = b.normalized()
    d = clamp(a.dot(b), -1.0, 1.0)
    if d > 0.999999:
        return Quaternion((1.0, 0.0, 0.0, 0.0))
    if d < -0.999999:
        ortho = a.cross(Vector((0.0, 0.0, 1.0)))
        if ortho.length < 1e-5:
            ortho = a.cross(Vector((1.0, 0.0, 0.0)))
        return Quaternion(ortho.normalized(), math.pi)
    axis = a.cross(b).normalized()
    return Quaternion(axis, math.acos(d))


def make_basis(u: Vector, v: Vector, w: Vector) -> Matrix:
    return Matrix(((u.x, v.x, w.x), (u.y, v.y, w.y), (u.z, v.z, w.z)))


def load_bundle(path: pathlib.Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def rest_globals(bundle: dict, frame: int = 0):
    bones = bundle["bones"]
    gq = [None] * len(bones)
    gt = [None] * len(bones)
    for i, b in enumerate(bones):
        q = Quaternion((b["rotations"][frame][3], b["rotations"][frame][0], b["rotations"][frame][1], b["rotations"][frame][2]))
        q.normalize()
        t = Vector(b["positions"][frame])
        p = int(b["parent"])
        if p < 0:
            gq[i], gt[i] = q, t
        else:
            gq[i] = qnorm(gq[p] @ q)
            gt[i] = gt[p] + gq[p] @ t
    return gq, gt


def add_mul(a, b):
    """Compose UE transforms (parent, local) -> global; each is (Quaternion, Vector)."""
    aq, at = a
    bq, bt = b
    return (qnorm(bq @ aq), bt + bq @ at)


def inv_tf(tf):
    q, t = tf
    qi = q.inverted()
    return (qi, qi @ (-t))


def relative_tf(a, b):
    """a expressed in b frame (b^-1 * a)."""
    bq, bt = b
    aq, at = a
    bqi = bq.inverted()
    return (qnorm(bqi @ aq), bqi @ (at - bt))


# ----------------------------------------------------------------------------- Blender setup
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start = 0
    scene.frame_end = LOOP_FRAMES
    return scene


def build_armature(bundle: dict, rest_gq, rest_gt):
    bones = bundle["bones"]
    raw_ids = [i for i, b in enumerate(bones) if not b.get("virtual", False)]
    raw_set = set(raw_ids)
    children = {i: [] for i in raw_ids}
    for i in raw_ids:
        p = int(bones[i]["parent"])
        if p in raw_set:
            children[p].append(i)

    arm_data = bpy.data.armatures.new("CC_UEFN_Mannequin_Armature")
    arm_obj = bpy.data.objects.new("CC_UEFN_Mannequin", arm_data)
    bpy.context.scene.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    arm_obj.select_set(True)

    bpy.ops.object.mode_set(mode="EDIT")
    edit_bones = {}
    for i in raw_ids:
        edit_bones[i] = arm_data.edit_bones.new(bones[i]["name"])

    # Chain tail targets must be exact joint heads for IK chains.
    chain_child = {}
    for i in raw_ids:
        name = bones[i]["name"]
        if name in ("upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "thigh_l", "thigh_r", "calf_l", "calf_r"):
            want = {
                "upperarm_l": "lowerarm_l", "upperarm_r": "lowerarm_r",
                "lowerarm_l": "hand_l", "lowerarm_r": "hand_r",
                "thigh_l": "calf_l", "thigh_r": "calf_r",
                "calf_l": "foot_l", "calf_r": "foot_r",
            }[name]
            for c in children[i]:
                if bones[c]["name"] == want:
                    chain_child[i] = c
                    break

    for i in raw_ids:
        heads_bl = C @ rest_gt[i]
        tail_child = chain_child.get(i)
        if tail_child is None and children[i]:
            # choose a meaningful direct child (first in hierarchy order)
            tag = bones[i]["name"]
            pref = {
                "hand_l": "middle_metacarpal_l", "hand_r": "middle_metacarpal_r",
                "foot_l": "ball_l", "foot_r": "ball_r",
            }.get(tag)
            chosen = None
            if pref:
                for c in children[i]:
                    if bones[c]["name"] == pref:
                        chosen = c
                        break
            if chosen is None:
                chosen = children[i][0]
            tail_child = chosen
        if tail_child is not None:
            tail_bl = C @ rest_gt[tail_child]
        else:
            # short deterministic leaf tail
            dir_ue = rest_gq[i] @ Vector((0.0, 0.0, 4.0))
            if dir_ue.length < 1e-3:
                dir_ue = Vector((0.0, 0.0, 4.0))
            tail_bl = heads_bl + C @ dir_ue
        if (tail_bl - heads_bl).length < 0.5:
            tail_bl = heads_bl + C @ Vector((0.0, 0.0, 3.0))
        eb = edit_bones[i]
        eb.head = heads_bl
        eb.tail = tail_bl
        eb.use_connect = False

    for i in raw_ids:
        p = int(bones[i]["parent"])
        if p in raw_set:
            edit_bones[i].parent = edit_bones[p]
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()

    b_ref = {}
    b_ref_rot = {}
    for i in raw_ids:
        m = arm_obj.data.bones[bones[i]["name"]].matrix_local.copy()
        b_ref[i] = m
        b_ref_rot[i] = m.to_quaternion()
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "QUATERNION"
    return arm_obj, raw_ids, b_ref, b_ref_rot


def ue_global_to_bl_matrix(i: int, q_ue: Quaternion, p_ue: Vector, rest_gq, b_ref_rot: dict) -> Matrix:
    """Convert UE component-space global joint transform to Blender armature-space pose matrix."""
    d_ue = (q_ue.to_matrix() @ rest_gq[i].to_matrix().inverted())  # 3x3
    d_bl = C @ d_ue @ CT
    rot_bl = d_bl @ b_ref_rot[i].to_matrix()
    m = rot_bl.to_4x4()
    m.translation = C @ p_ue
    return m


def bl_pose_to_ue_global(pb, ref_gq: Quaternion, b_ref_rot: Quaternion):
    """Read evaluated Blender pose bone -> UE component-space global (q, pos)."""
    m_bl = pb.matrix
    q_bl = m_bl.to_quaternion()
    p_bl = m_bl.translation
    d_bl = q_bl.to_matrix() @ b_ref_rot.to_matrix().inverted()
    d_ue = CT @ d_bl @ C
    q_ue_g = qnorm(d_ue.to_quaternion() @ ref_gq)
    p_ue_g = CT @ p_bl
    return q_ue_g, p_ue_g


# ----------------------------------------------------------------------------- pose controls
def pull_envelope(u: float) -> float:
    """One pull + release per 4.0 s loop; peak aligned with pendulum extreme (runtime sync)."""
    u = u % 1.0
    if u < 0.10:
        return 0.0
    if u < 0.42:
        return smoother01((u - 0.10) / 0.32)
    if u < 0.56:
        return 1.0 - 0.06 * smoother01((u - 0.42) / 0.14)
    if u < 0.86:
        return (1.0 - 0.06) * (1.0 - smoother01((u - 0.56) / 0.30))
    return 0.0


def compute_controls(frame: int) -> dict:
    u = (frame % LOOP_FRAMES) / float(LOOP_FRAMES)
    if frame == LOOP_FRAMES:
        u = 0.0
    pull = pull_envelope(u)
    sway = math.sin(2.0 * math.pi * u + 0.35)
    breathe = math.sin(2.0 * math.pi * u - 0.40)
    tremor = 0.018 * math.sin(2.0 * math.pi * 3.0 * u) * pull * (1.0 - pull)

    # Pelvis offset in UE component cm: forward/back (+Y forward), lateral (+X left), vertical (+Z up).
    pelvis_off = Vector((
        0.9 * sway + 0.4 * tremor,
        lerp(2.0, -8.5, pull) + 0.5 * tremor,
        lerp(-6.5, -10.2, pull) + 0.6 * breathe,
    ))
    # Torso pitch (+X rotation = lean back, -X = lean forward) in degrees.
    lean_deg = -5.5 + 23.5 * pull + 0.5 * math.sin(2.0 * math.pi * u + 0.2)
    yaw_deg = 1.2 * math.sin(2.0 * math.pi * u + 0.9)
    roll_deg = 0.9 * sway

    # Rope line in component space: along +Y at ~105 cm height. Hands slide back along rope as body pulls.
    # Rope mesh in ThreeBodyWorldDirector has radius 3.4 cm (diameter 6.8 cm).
    ROPE_RADIUS = 3.4
    PALM_HALF_THICK = 1.3
    PALM_LEN = 5.0
    rope_z = 105.0 + 1.0 * pull + 0.35 * math.sin(4.0 * math.pi * u)
    palm_y_l = 41.0 - 20.0 * pull
    palm_y_r = 27.0 - 20.0 * pull

    # Front-left hand: underhand grip, palm up supporting rope from below, fingers pointing -X (right)
    # and curling upward (+Z) around the rope. Rear-right hand: overhand grip, palm down on rope,
    # fingers pointing +X (left) and curling downward (-Z). Both hands straddle the rope axis at x=0.
    u_left = Vector((-1.0, 0.0, 0.0))
    w_left = Vector((0.0, 0.0, 1.0))
    u_right = Vector((1.0, 0.0, 0.0))
    w_right = Vector((0.0, 0.0, -1.0))

    palm_l = Vector((0.0, palm_y_l, rope_z - (ROPE_RADIUS + PALM_HALF_THICK)))
    palm_r = Vector((0.0, palm_y_r, rope_z + (ROPE_RADIUS + PALM_HALF_THICK)))
    wrist_l = palm_l - u_left * PALM_LEN   # wrist at +X side
    wrist_r = palm_r - u_right * PALM_LEN  # wrist at -X side

    return {
        "frame": frame, "u": u, "pull": pull, "sway": sway, "breathe": breathe,
        "pelvis_off": pelvis_off, "lean": lean_deg, "yaw": yaw_deg, "roll": roll_deg,
        "rope_z": rope_z, "rope_radius": ROPE_RADIUS, "palm_l": palm_l, "palm_r": palm_r,
        "wrist_l": wrist_l, "wrist_r": wrist_r,
        "u_left": u_left, "w_left": w_left, "u_right": u_right, "w_right": w_right,
        "foot_l": Vector((13.0, 23.0, 9.4)),
        "foot_r": Vector((-13.0, -21.0, 9.4)),
    }


def build_torso_globals(bundle: dict, rest_gq, rest_gt, rest_lq, rest_lt, ctrl: dict):
    """Analytic pelvis/spine/neck/head/clavicle global transforms in UE space."""
    names = {b["name"]: i for i, b in enumerate(bundle["bones"])}
    gq = {}
    gt = {}

    # Root stays at rest (fixed world placement).
    i_root = names["root"]
    gq[i_root] = rest_gq[i_root].copy()
    gt[i_root] = rest_gt[i_root].copy()

    lean = ctrl["lean"]
    yaw = ctrl["yaw"]
    roll = ctrl["roll"]
    pitch_w = {
        "pelvis": 0.28, "spine_01": 0.16, "spine_02": 0.16,
        "spine_03": 0.16, "spine_04": 0.12, "spine_05": 0.12,
        "neck_01": -0.35, "neck_02": -0.25, "head": -0.20,
    }
    yaw_w = {"pelvis": 0.9, "spine_01": -0.25, "spine_02": -0.25, "spine_03": -0.2, "spine_04": -0.1, "spine_05": -0.1}
    roll_w = {"pelvis": 0.7, "spine_01": 0.15, "spine_02": 0.1, "spine_03": 0.05}

    chain = ["pelvis", "spine_01", "spine_02", "spine_03", "spine_04", "spine_05", "neck_01", "neck_02", "head"]
    for nm in chain:
        i = names[nm]
        p = int(bundle["bones"][i]["parent"])
        lq = rest_lq[i].copy()
        lt = rest_lt[i].copy()
        ex = q_axis(AXIS_X, pitch_w.get(nm, 0.0) * lean)
        if nm == "head":
            ex = q_axis(AXIS_X, pitch_w[nm] * lean - 8.0 + 1.2 * ctrl["pull"])  # gaze slightly down toward rope
        ey = q_axis(AXIS_Y, roll_w.get(nm, 0.0) * roll)
        ez = q_axis(AXIS_Z, yaw_w.get(nm, 0.0) * yaw)
        extra = ez @ ex @ ey
        new_lq = qnorm(extra @ lq)
        if nm == "pelvis":
            new_lt = lt + ctrl["pelvis_off"]
        else:
            new_lt = lt
        pq, pt = gq[p], gt[p]
        gq[i] = qnorm(pq @ new_lq)
        gt[i] = pt + pq @ new_lt

    # Clavicles follow spine_05 rest local with small reach protraction.
    for side in ("l", "r"):
        for nm in (f"clavicle_{side}",):
            i = names[nm]
            p = int(bundle["bones"][i]["parent"])
            lq = rest_lq[i].copy()
            lt = rest_lt[i].copy()
            extra = q_axis(AXIS_Y, (-2.0 if side == "l" else 2.0) * (0.5 - ctrl["pull"]))
            new_lq = qnorm(extra @ lq)
            gq[i] = qnorm(gq[p] @ new_lq)
            gt[i] = gt[p] + gq[p] @ lt

    return gq, gt


def make_empty(name: str):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = "PLAIN_AXES"
    e.empty_display_size = 4.0
    bpy.context.scene.collection.objects.link(e)
    return e


def add_ik(arm_obj, bone_name: str, target_obj, pole_obj):
    pb = arm_obj.pose.bones[bone_name]
    c = pb.constraints.new("IK")
    c.name = "CC_IK_" + bone_name
    c.target = target_obj
    c.pole_target = pole_obj
    c.pole_angle = 0.0
    c.chain_count = 2
    c.use_stretch = False
    c.use_tail = True
    c.iterations = 60
    return c


def set_empties(empties: dict, ctrl: dict):
    # hand/foot targets
    empties["hand_l"].location = C @ ctrl["wrist_l"]
    empties["hand_r"].location = C @ ctrl["wrist_r"]
    empties["foot_l"].location = C @ ctrl["foot_l"]
    empties["foot_r"].location = C @ ctrl["foot_r"]
    # pole targets (component space)
    empties["elbow_l"].location = C @ Vector((42.0, 8.0, 95.0))
    empties["elbow_r"].location = C @ Vector((-42.0, 8.0, 95.0))
    empties["knee_l"].location = C @ Vector((16.0, 75.0, 45.0))
    empties["knee_r"].location = C @ Vector((-16.0, 75.0, 45.0))


def apply_controls_to_armature(arm_obj, bundle, names, rest_gq, rest_gt, rest_lq, rest_lt, b_ref_rot, ctrl, empties):
    gq, gt = build_torso_globals(bundle, rest_gq, rest_gt, rest_lq, rest_lt, ctrl)
    set_empties(empties, ctrl)
    order = ["pelvis", "spine_01", "spine_02", "spine_03", "spine_04", "spine_05", "neck_01", "neck_02", "head", "clavicle_l", "clavicle_r"]
    for nm in order:
        i = names[nm]
        pb = arm_obj.pose.bones[nm]
        pb.matrix = ue_global_to_bl_matrix(i, gq[i], gt[i], rest_gq, b_ref_rot)
        bpy.context.view_layer.update()
    return gq, gt


def calibrate_pole_angles(arm_obj, bundle, names, rest_gq, rest_gt, rest_lq, rest_lt, b_ref_rot, ctrl, empties, ik_constraints):
    """Pick pole_angle per limb so elbows drop outward/down and knees bend forward (+Y)."""
    apply_controls_to_armature(arm_obj, bundle, names, rest_gq, rest_gt, rest_lq, rest_lt, b_ref_rot, ctrl, empties)
    bpy.context.view_layer.update()
    best = {}
    for key, bone, mode in (("elbow_l", "lowerarm_l", "elbow"), ("elbow_r", "lowerarm_r", "elbow"),
                            ("knee_l", "calf_l", "knee"), ("knee_r", "calf_r", "knee")):
        con = ik_constraints[bone]
        best_ang = 0.0
        best_score = -1e18
        for ang in range(-180, 181, 10):
            con.pole_angle = math.radians(float(ang))
            bpy.context.view_layer.update()
            pb = arm_obj.pose.bones[bone]
            joint_ue = CT @ pb.head  # elbow = lowerarm head, knee = calf head
            if mode == "elbow":
                side = 1.0 if key.endswith("_l") else -1.0
                score = side * joint_ue.x * 1.0 - joint_ue.z * 0.15 - joint_ue.y * 0.05
            else:
                # knee forward and slightly outward
                side = 1.0 if key.endswith("_l") else -1.0
                score = joint_ue.y * 1.0 + side * joint_ue.x * 0.04 - abs(joint_ue.z - 45.0) * 0.01
            if score > best_score:
                best_score = score
                best_ang = float(ang)
        con.pole_angle = math.radians(best_ang)
        best[key] = {"bone": bone, "pole_angle_deg": best_ang, "score": round(best_score, 3)}
        log(f"pole {key}: angle={best_ang:.1f} score={best_score:.2f}")
    bpy.context.view_layer.update()
    return best


def make_hand_frames(bundle, rest_gq, rest_gt, names):
    """Build rest/target hand frames used for grip orientation and finger curls."""
    def rest_dir(a, b):
        return (rest_gt[names[b]] - rest_gt[names[a]]).normalized()

    out = {}
    for side in ("l", "r"):
        hand = names[f"hand_{side}"]
        mid = names[f"middle_01_{side}"]
        idx = names[f"index_01_{side}"]
        pinky = names[f"pinky_01_{side}"]
        u_rest = (rest_gt[mid] - rest_gt[hand]).normalized()
        v_geom = rest_gt[idx] - rest_gt[pinky]
        v_geom = (v_geom - u_rest * v_geom.dot(u_rest)).normalized()
        w_geom = u_rest.cross(v_geom).normalized()
        palm_hint = Vector((-1.0 if side == "l" else 1.0, 0.0, 0.0))
        if w_geom.dot(palm_hint) < 0.0:
            v_rest = -v_geom
            w_rest = u_rest.cross(v_rest).normalized()
        else:
            v_rest = v_geom
            w_rest = w_geom
        out[side] = {
            "u_rest": u_rest, "v_rest": v_rest, "w_rest": w_rest,
            "m_rest": make_basis(u_rest, v_rest, w_rest),
        }
    return out


def hand_override_matrices(ctrl, hand_frames):
    res = {}
    for side, (u_t, w_t) in (("l", (ctrl["u_left"], ctrl["w_left"])), ("r", (ctrl["u_right"], ctrl["w_right"]))):
        u_t = u_t.normalized()
        w_t = (w_t - u_t * w_t.dot(u_t)).normalized()
        v_t = w_t.cross(u_t).normalized()
        # verify handedness u x v = w
        if u_t.cross(v_t).dot(w_t) < 0:
            v_t = -v_t
        m_t = make_basis(u_t, v_t, w_t)
        hf = hand_frames[side]
        d_hand = m_t @ hf["m_rest"].transposed()
        res[side] = {
            "d_hand": d_hand.to_quaternion(),
            "curl_axis": u_t.cross(w_t).normalized(),
            "u_t": u_t, "v_t": v_t, "w_t": w_t,
        }
    return res


def sample_frame_globals(arm_obj, raw_ids, names, bundle, rest_gq, rest_gt, rest_lq, rest_lt,
                         b_ref_rot, ctrl, tors_gq, tors_gt, hand_ov):
    """Read IK-solved armature, then apply authoritative hand/foot/finger overrides in UE space."""
    bones = bundle["bones"]
    gq = {}
    gt = {}
    raw_set = set(raw_ids)

    # 1) Read every raw bone global from evaluated Blender armature.
    for i in raw_ids:
        q, p = bl_pose_to_ue_global(arm_obj.pose.bones[bones[i]["name"]], rest_gq[i], b_ref_rot[i])
        gq[i] = q
        gt[i] = p

    # Torso analytic globals override (should agree with Blender, ensures exact control).
    for nm, qi in tors_gq.items():
        if nm in raw_set:
            gq[nm] = qi.copy()
            gt[nm] = tors_gt[nm].copy()

    # 2) Hands: keep IK wrist position, set explicit grip orientation.
    for side in ("l", "r"):
        ih = names[f"hand_{side}"]
        d_hand = hand_ov[side]["d_hand"]
        wrist_p = gt[ih].copy()
        # IK residual: hand head should sit at target wrist; expose the actual solved head.
        gq[ih] = qnorm(d_hand @ rest_gq[ih])
        gt[ih] = wrist_p
        # children of hand with rest-local (no curl) : metacarpals + weapon
        for ci in raw_ids:
            if int(bones[ci]["parent"]) != ih:
                continue
            cn = bones[ci]["name"]
            if cn.startswith(("index_", "middle_", "ring_", "pinky_", "thumb_")):
                continue  # handled below
            gq[ci], gt[ci] = add_mul((rest_lq[ci], rest_lt[ci]), (gq[ih], gt[ih]))

        # grip curl per finger (degrees per joint, relative to parent)
        for pref, bends in (("index", (48.0, 60.0, 30.0)), ("middle", (52.0, 64.0, 30.0)),
                            ("ring", (52.0, 64.0, 30.0)), ("pinky", (52.0, 60.0, 26.0)),
                            ("thumb", (4.0, 6.0, 4.0))):
            grip_gain = 0.90 + 0.10 * ctrl["pull"]
            k = hand_ov[side]["curl_axis"]
            chain_names = [f"{pref}_metacarpal_{side}", f"{pref}_01_{side}", f"{pref}_02_{side}", f"{pref}_03_{side}"]
            if pref == "thumb":
                chain_names = [f"thumb_01_{side}", f"thumb_02_{side}", f"thumb_03_{side}"]
                bends_use = tuple(b * grip_gain for b in bends)
                # thumb curls around a slightly tilted axis toward palm
                k_use = (k - hand_ov[side]["u_t"] * 0.35).normalized()
            else:
                bends_use = tuple(b * grip_gain for b in bends)
                k_use = k
            prev_i = ih
            cum = 0.0
            joint_counter = 0
            for cn in chain_names:
                ci = names[cn]
                pb_parent = int(bones[ci]["parent"])
                if "metacarpal" in cn:
                    gq[ci], gt[ci] = add_mul((rest_lq[ci], rest_lt[ci]), (gq[pb_parent], gt[pb_parent]))
                    prev_i = ci
                    continue
                if joint_counter > 0:
                    # move along previous finger segment (prev_i is parent of this joint)
                    qprev = gq[prev_i]
                    rest_seg_local = rest_gq[prev_i].inverted() @ (rest_gt[ci] - rest_gt[prev_i])
                    gt[ci] = gt[prev_i] + qprev @ rest_seg_local
                if joint_counter == 0:
                    pq, pt = gq[pb_parent], gt[pb_parent]
                    rest_off_world = rest_gt[ci] - rest_gt[pb_parent]
                    rest_off_local = rest_gq[pb_parent].inverted() @ rest_off_world
                    gt[ci] = pt + pq @ rest_off_local
                cum += bends_use[joint_counter]
                q_curl = Quaternion(k_use, math.radians(cum))
                gq[ci] = qnorm(q_curl @ d_hand @ rest_gq[ci])
                prev_i = ci
                prev_parent = pb_parent
                joint_counter += 1

    # 3) Feet: planted flat orientation at IK solved ankle position.
    for side in ("l", "r"):
        ifoot = names[f"foot_{side}"]
        gt[ifoot] = gt[ifoot].copy()  # IK ankle
        gq[ifoot] = rest_gq[ifoot].copy()  # flat, rest world orientation
        # ball child follows foot rest local
        for ci in raw_ids:
            if int(bones[ci]["parent"]) == ifoot:
                gq[ci], gt[ci] = add_mul((rest_lq[ci], rest_lt[ci]), (gq[ifoot], gt[ifoot]))

    # 4) Recompute children whose parents were overridden (safety: any remaining child of hand/foot).
    # (Already handled above; gesture helpers not attached to hands remain rest.)

    # 5) Convert all globals -> locals.
    local = {}
    for i in raw_ids:
        p = int(bones[i]["parent"])
        if p < 0:
            local[i] = (gq[i].copy(), gt[i].copy())
        else:
            local[i] = relative_tf((gq[i], gt[i]), (gq[p], gt[p]))
    # 6) Virtual bones (computed from final raw globals; same rule as MotionSourceReview build_pose_keys).
    virt = {}
    for b in bones:
        if not b.get("virtual", False):
            continue
        i = names[b["name"]]
        src = b.get("source")
        tgt = b.get("target")
        if src in names and tgt in names:
            virt[i] = relative_tf((gq[names[tgt]], gt[names[tgt]]), (gq[names[src]], gt[names[src]]))
        else:
            # fallback rest-local
            virt[i] = (rest_lq[i].copy(), rest_lt[i].copy())
    for i, val in virt.items():
        local[i] = val
    return gq, gt, local


def main():
    start_time = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    bundle = load_bundle(BASE_BUNDLE)
    bones = bundle["bones"]
    names = {b["name"]: i for i, b in enumerate(bones)}
    rest_gq, rest_gt = rest_globals(bundle, 0)
    rest_lq = {}
    rest_lt = {}
    for i, b in enumerate(bones):
        q = Quaternion((b["rotations"][0][3], b["rotations"][0][0], b["rotations"][0][1], b["rotations"][0][2]))
        q.normalize()
        rest_lq[i] = q
        rest_lt[i] = Vector(b["positions"][0])

    scene = clear_scene()
    arm_obj, raw_ids, b_ref, b_ref_rot = build_armature(bundle, rest_gq, rest_gt)
    log(f"armature bones raw={len(raw_ids)} all={len(bones)}")

    # Sanity check frame0 rest pose mapping.
    max_rest_err = 0.0
    for i in raw_ids[:20]:
        pb = arm_obj.pose.bones[bones[i]["name"]]
        pb.matrix = ue_global_to_bl_matrix(i, rest_gq[i], rest_gt[i], rest_gq, b_ref_rot)
        bpy.context.view_layer.update()
        q, p = bl_pose_to_ue_global(pb, rest_gq[i], b_ref_rot[i])
        max_rest_err = max(max_rest_err, (p - rest_gt[i]).length)
    log(f"rest mapping max error cm={max_rest_err:.5f}")
    # reset pose
    for pb in arm_obj.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()

    empties = {nm: make_empty("CC_TGT_" + nm) for nm in
               ("hand_l", "hand_r", "foot_l", "foot_r", "elbow_l", "elbow_r", "knee_l", "knee_r")}
    ik = {
        "lowerarm_l": add_ik(arm_obj, "lowerarm_l", empties["hand_l"], empties["elbow_l"]),
        "lowerarm_r": add_ik(arm_obj, "lowerarm_r", empties["hand_r"], empties["elbow_r"]),
        "calf_l": add_ik(arm_obj, "calf_l", empties["foot_l"], empties["knee_l"]),
        "calf_r": add_ik(arm_obj, "calf_r", empties["foot_r"], empties["knee_r"]),
    }
    hand_frames = make_hand_frames(bundle, rest_gq, rest_gt, names)
    for side in ("l", "r"):
        hf = hand_frames[side]
        log(f"hand {side} rest basis u={tuple(round(x,3) for x in hf['u_rest'])} w(palm)={tuple(round(x,3) for x in hf['w_rest'])}")

    # Calibrate IK pole angles on a peak-pull control pose.
    test_ctrl = compute_controls(int(round(LOOP_FRAMES * 0.50)))
    calib = calibrate_pole_angles(arm_obj, bundle, names, rest_gq, rest_gt, rest_lq, rest_lt, b_ref_rot, test_ctrl, empties, ik)

    # Sample all frames.
    frames_local = []
    frames_global = []
    frame_metrics = []
    for fr in range(KEYS):
        ctrl = compute_controls(fr)
        tors_gq, tors_gt = apply_controls_to_armature(arm_obj, bundle, names, rest_gq, rest_gt, rest_lq, rest_lt, b_ref_rot, ctrl, empties)
        bpy.context.view_layer.update()
        # IK diagnostics BEFORE overrides (hand/foot heads)
        solved_hand_l = CT @ arm_obj.pose.bones["hand_l"].head
        solved_hand_r = CT @ arm_obj.pose.bones["hand_r"].head
        solved_foot_l = CT @ arm_obj.pose.bones["foot_l"].head
        solved_foot_r = CT @ arm_obj.pose.bones["foot_r"].head
        elbow_l = CT @ arm_obj.pose.bones["lowerarm_l"].head
        elbow_r = CT @ arm_obj.pose.bones["lowerarm_r"].head
        knee_l = CT @ arm_obj.pose.bones["calf_l"].head
        knee_r = CT @ arm_obj.pose.bones["calf_r"].head
        hand_ov = hand_override_matrices(ctrl, hand_frames)
        gq, gt, local = sample_frame_globals(
            arm_obj, raw_ids, names, bundle, rest_gq, rest_gt, rest_lq, rest_lt, b_ref_rot,
            ctrl, tors_gq, tors_gt, hand_ov)
        def shoulder_gt(side):
            ic = names[f"clavicle_{side}"]
            iu = names[f"upperarm_{side}"]
            return tors_gt[ic] + tors_gq[ic] @ rest_lt[iu]
        # Radial distance from rope axis (x=0, z=rope_z, axis along Y) for grip joints/fingertips.
        grip_rad = {}
        for side in ("l", "r"):
            for pref in ("index", "middle", "ring", "pinky", "thumb"):
                for j in ("01", "02", "03"):
                    bn = f"{pref}_{j}_{side}"
                    if bn in names:
                        p = gt[names[bn]]
                        grip_rad[f"{pref}_{j}_{side}"] = math.hypot(p.x, p.z - ctrl["rope_z"])
        grip_rad_mean = sum(grip_rad.values()) / max(1, len(grip_rad))
        grip_rad_min = min(grip_rad.values()) if grip_rad else 0.0
        grip_rad_max = max(grip_rad.values()) if grip_rad else 0.0
        frames_local.append(local)
        frames_global.append((gq, gt))
        frame_metrics.append({
            "frame": fr, "u": round(ctrl["u"], 5), "pull": round(ctrl["pull"], 4), "lean_deg": round(ctrl["lean"], 2),
            "wrist_l_residual_cm": round((solved_hand_l - ctrl["wrist_l"]).length, 3),
            "wrist_r_residual_cm": round((solved_hand_r - ctrl["wrist_r"]).length, 3),
            "ankle_l_residual_cm": round((solved_foot_l - ctrl["foot_l"]).length, 3),
            "ankle_r_residual_cm": round((solved_foot_r - ctrl["foot_r"]).length, 3),
            "elbow_l": [round(v, 2) for v in elbow_l], "elbow_r": [round(v, 2) for v in elbow_r],
            "knee_l": [round(v, 2) for v in knee_l], "knee_r": [round(v, 2) for v in knee_r],
            "shoulder_l": [round(v, 2) for v in shoulder_gt("l")],
            "shoulder_r": [round(v, 2) for v in shoulder_gt("r")],
            "pelvis": [round(v, 2) for v in tors_gt[names["pelvis"]]],
            "spine_05": [round(v, 2) for v in tors_gt[names["spine_05"]]],
            "head": [round(v, 2) for v in tors_gt[names["head"]]],
            "palm_l_target": [round(v, 2) for v in ctrl["palm_l"]],
            "palm_r_target": [round(v, 2) for v in ctrl["palm_r"]],
            "hand_l_world": [round(v, 2) for v in gt[names["hand_l"]]],
            "hand_r_world": [round(v, 2) for v in gt[names["hand_r"]]],
            "foot_l_world": [round(v, 2) for v in gt[names["foot_l"]]],
            "foot_r_world": [round(v, 2) for v in gt[names["foot_r"]]],
            "rope_z": round(ctrl["rope_z"], 3),
            "grip_radial_min_cm": round(grip_rad_min, 3),
            "grip_radial_max_cm": round(grip_rad_max, 3),
            "grip_radial_mean_cm": round(grip_rad_mean, 3),
            "grip_radial_cm": {k: round(v, 2) for k, v in grip_rad.items()},
        })

    # Quaternion continuity across frames (for UE tracks).
    for bi in range(len(bones)):
        prev = None
        for fr in range(KEYS):
            q = frames_local[fr][bi][0]
            if prev is not None and q.dot(prev) < 0.0:
                q = -q
                frames_local[fr][bi] = (q, frames_local[fr][bi][1])
            prev = q
    # Ensure seam quaternion sign aligns frame LOOP_FRAMES with frame 0.
    seam_rot_diff = 0.0
    seam_pos_diff = 0.0
    for bi, b in enumerate(bones):
        q0, t0 = frames_local[0][bi]
        q1, t1 = frames_local[LOOP_FRAMES][bi]
        seam_rot_diff = max(seam_rot_diff, math.degrees(q0.rotation_difference(q1).angle))
        seam_pos_diff = max(seam_pos_diff, (t0 - t1).length)

    # Build UE bundle-compatible JSON.
    out_bones = []
    for bi, b in enumerate(bones):
        positions = []
        rotations = []
        scales = []
        for fr in range(KEYS):
            q, t = frames_local[fr][bi]
            positions.append([round(t.x, 5), round(t.y, 5), round(t.z, 5)])
            rotations.append([round(q.x, 7), round(q.y, 7), round(q.z, 7), round(q.w, 7)])
            scales.append([1.0, 1.0, 1.0])
        out_bones.append({
            "name": b["name"], "parent": int(b["parent"]), "virtual": bool(b.get("virtual", False)),
            "positions": positions, "rotations": rotations, "scales": scales,
        })
    pose_check_frames = [0, 25, 50, 75, 100, 120]
    pose_check_bones = ["pelvis", "spine_05", "head", "hand_l", "hand_r", "foot_l", "foot_r"]
    pose_check_bone_positions = {}
    for bn in pose_check_bones:
        bi = names[bn]
        pose_check_bone_positions[bn] = [
            [round(frames_global[fr][1][bi].x, 3), round(frames_global[fr][1][bi].y, 3), round(frames_global[fr][1][bi].z, 3)]
            for fr in pose_check_frames
        ]
    out_bundle = {
        "schema": 1,
        "kind": "msr_clean_source_bundle",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "clip_id": CLIP_ID,
        "role": "rope_pull_loop_4s",
        "family": "CourtCast_BlenderEdited",
        "source": {
            "asset_name": SOURCE_NAME,
            "package": "/Game/Guard/CourtCast/_Src/" + SOURCE_NAME,
            "base_package": "Stage/Characters/CourtCast/Assets/Reference/MSR_M_Relaxed_Stand_Idle_Loop.json",
            "base_package_origin": "Copied read-only from Stage/Animation/MotionSourceReview/Data/bundles (parallel stage may mutate its own copy)",
            "base_skeleton": "/Game/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin",
            "root_flags": {"enable_root_motion": False, "force_root_lock": True, "root_motion_root_lock": "ZERO"},
            "note": "Offline Blender IK/pose authoring on owned Epic UEFN Mannequin rest/idle pose; no UE execution.",
        },
        "skeleton": {
            "asset": "/Game/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin",
            "raw_bones": 91, "virtual_bones": 2, "final_bones": 93,
            "order": [b["name"] for b in bones],
        },
        "timing": {
            "fps": [FPS, 1], "source_length_sec": LOOP_FRAMES / float(FPS),
            "source_frames": LOOP_FRAMES, "source_keys": KEYS, "trim": None,
            "trim_start_frame": 0, "trim_end_frame": LOOP_FRAMES,
            "output_frames": LOOP_FRAMES, "output_keys": KEYS,
            "output_length_sec": LOOP_FRAMES / float(FPS),
        },
        "output": {
            "asset_name": ASSET_NAME,
            "package": "/Game/Guard/CourtCast/Anims/" + ASSET_NAME,
            "root_policy": "remove_root_zero_lock",
        },
        "bones": out_bones,
        "curves": [],
        "output_pose_checks": {
            "space": "UE component/world cm (root fixed, identity)",
            "frames": pose_check_frames,
            "bones": pose_check_bone_positions,
        },
    }
    OUT_JSON.write_text(json.dumps(out_bundle, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log(f"wrote {OUT_JSON.relative_to(REPO)} bytes={OUT_JSON.stat().st_size}")

    # Validation report
    def max_metric(key):
        return round(max(m[key] for m in frame_metrics), 4)

    def min_metric(key):
        return round(min(m[key] for m in frame_metrics), 4)

    # Grip height/lateral metrics from hand world & palm estimate
    peak = max(frame_metrics, key=lambda m: m["pull"])
    slack = min(frame_metrics, key=lambda m: m["pull"])
    valid = {
        "clip": CLIP_ID, "fps": FPS, "frames": LOOP_FRAMES, "keys": KEYS, "duration_sec": LOOP_FRAMES / float(FPS),
        "base_bundle": str(BASE_BUNDLE.relative_to(REPO)).replace("\\", "/"),
        "base_bundle_sha256": __import__("hashlib").sha256(BASE_BUNDLE.read_bytes()).hexdigest(),
        "armature_rest_mapping_max_error_cm": round(max_rest_err, 6),
        "loop_seam_max_rot_deg": round(seam_rot_diff, 6), "loop_seam_max_pos_cm": round(seam_pos_diff, 6),
        "ik_pole_calibration": calib,
        "wrist_residual_max_cm": {"l": max_metric("wrist_l_residual_cm"), "r": max_metric("wrist_r_residual_cm")},
        "ankle_residual_max_cm": {"l": max_metric("ankle_l_residual_cm"), "r": max_metric("ankle_r_residual_cm")},
        "rope_radius_cm": 3.4,
        "grip_radial_range_cm": [min_metric("grip_radial_min_cm"), max_metric("grip_radial_max_cm")],
        "grip_radial_mean_cm_range": [min_metric("grip_radial_mean_cm"), max_metric("grip_radial_mean_cm")],
        "lean_deg_range": [min_metric("lean_deg"), max_metric("lean_deg")],
        "peak_pull_frame": peak["frame"], "slack_frame": slack["frame"],
        "peak_pull": peak, "slack_snapshot": slack,
        "frames": frame_metrics,
        "blender_version": bpy.app.version_string,
        "blender_background_factory_startup": True,
        "note": "Offline Blender-only kinematic validation; not a UE/PIE runtime result.",
    }
    OUT_VALID.write_text(json.dumps(valid, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"validation wrist_res_max L={valid['wrist_residual_max_cm']['l']} R={valid['wrist_residual_max_cm']['r']} "
        f"ankle_res_max L={valid['ankle_residual_max_cm']['l']} R={valid['ankle_residual_max_cm']['r']} "
        f"seam_rot={valid['loop_seam_max_rot_deg']:.4f} seam_pos={valid['loop_seam_max_pos_cm']:.4f}")
    log(f"peak frame={peak['frame']} lean={peak['lean_deg']} palmL={peak['palm_l_target']} palmR={peak['palm_r_target']} "
        f"elbowL={peak['elbow_l']} elbowR={peak['elbow_r']} kneeL={peak['knee_l']} kneeR={peak['knee_r']}")

    # Optional FBX bake of final skeleton animation (remove IK constraints first).
    try:
        for c in list(arm_obj.pose.bones["lowerarm_l"].constraints) + list(arm_obj.pose.bones["lowerarm_r"].constraints) + \
                 list(arm_obj.pose.bones["calf_l"].constraints) + list(arm_obj.pose.bones["calf_r"].constraints):
            pass
        for nm, con in ik.items():
            arm_obj.pose.bones[nm].constraints.remove(con)
        for e in empties.values():
            bpy.data.objects.remove(e, do_unlink=True)
        bpy.context.view_layer.update()

        # Build baked action from final UE global transforms.
        act = bpy.data.actions.new("CC_RopePull_Loop")
        arm_obj.animation_data_create()
        arm_obj.animation_data.action = act
        import bpy_extras.anim_utils as _au  # noqa: F401
        try:
            # Blender 5.x layered actions API compatibility: use legacy action.fcurves if present
            pass
        except Exception:
            pass

        # Simpler robust route: set pose matrices per frame and keyframe_insert channels.
        raw_names = [bones[i]["name"] for i in raw_ids]
        for fr in range(KEYS):
            gq, gt = frames_global[fr]
            scene.frame_set(fr)
            # parent-first order (bundle bone order is topological)
            for i in raw_ids:
                pb = arm_obj.pose.bones[bones[i]["name"]]
                pb.matrix = ue_global_to_bl_matrix(i, gq[i], gt[i], rest_gq, b_ref_rot)
                bpy.context.view_layer.update()
            for i in raw_ids:
                pb = arm_obj.pose.bones[bones[i]["name"]]
                pb.keyframe_insert("location", frame=fr)
                pb.keyframe_insert("rotation_quaternion", frame=fr)
        scene.frame_set(0)
        for obj in bpy.context.selected_objects:
            obj.select_set(False)
        arm_obj.select_set(True)
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.export_scene.fbx(
            filepath=str(OUT_FBX), use_selection=True, object_types={"ARMATURE"},
            bake_anim=True, bake_anim_use_all_bones=True, bake_anim_use_nla_strips=False,
            bake_anim_use_all_actions=False, bake_anim_force_startend_keying=True,
            bake_anim_step=1.0, bake_anim_simplify_factor=0.0, add_leaf_bones=False,
            axis_forward="-Z", axis_up="Y", apply_scale_options="FBX_SCALE_ALL",
            path_mode="AUTO", embed_textures=False,
        )
        log(f"wrote FBX {OUT_FBX.relative_to(REPO)} bytes={OUT_FBX.stat().st_size}")
    except Exception as exc:  # noqa: BLE001
        log(f"FBX export skipped/failed: {exc!r}")
    log(f"done elapsed={time.time() - start_time:.1f}s")


if __name__ == "__main__":
    main()
