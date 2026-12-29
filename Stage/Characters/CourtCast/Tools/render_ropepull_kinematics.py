#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render an offline kinematics contact sheet from the authored CC_RopePull_Loop bundle.
Not an engine screenshot; used only to inspect pose/rope alignment before merge.
"""
import json
import math
import pathlib
from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
BUNDLE = STAGE / "Assets" / "Anims" / "CC_RopePull_Loop.bundle.json"
OUT = STAGE / "Assets" / "Docs" / "CC_RopePull_Loop_offline_kinematics.png"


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


def mul(a, b):
    ar, at, asc = a
    br, bt, bsc = b
    r = qmul(br, ar)
    tv = qrot(br, (bsc[0] * at[0], bsc[1] * at[1], bsc[2] * at[2]))
    return (r, (tv[0] + bt[0], tv[1] + bt[1], tv[2] + bt[2]), (asc[0] * bsc[0], asc[1] * bsc[1], asc[2] * bsc[2]))


def globals_at(bones, frame):
    loc = {}
    for i, b in enumerate(bones):
        tf = (b["rotations"][frame], b["positions"][frame], b["scales"][frame])
        p = b["parent"]
        loc[i] = tf if p < 0 else mul(tf, loc[p])
    return {b["name"]: loc[i][1] for i, b in enumerate(bones)}


def main():
    b = json.load(open(BUNDLE, encoding="utf-8"))
    v = json.load(open(STAGE / "Assets" / "Anims" / "CC_RopePull_Loop.validation.json", encoding="utf-8"))
    bones = b["bones"]
    frames = [0, 25, 50, 75, 100]
    W, H = 560, 420
    sheet = Image.new("RGB", (W * 2, H * len(frames)), (245, 243, 238))
    d = ImageDraw.Draw(sheet)
    edges = [
        ("root", "pelvis"), ("pelvis", "spine_01"), ("spine_01", "spine_02"), ("spine_02", "spine_03"),
        ("spine_03", "spine_04"), ("spine_04", "spine_05"), ("spine_05", "neck_01"), ("neck_01", "neck_02"),
        ("neck_02", "head"),
        ("spine_05", "clavicle_l"), ("clavicle_l", "upperarm_l"), ("upperarm_l", "lowerarm_l"),
        ("lowerarm_l", "hand_l"), ("hand_l", "middle_01_l"), ("middle_01_l", "middle_02_l"), ("middle_02_l", "middle_03_l"),
        ("hand_l", "index_01_l"), ("index_01_l", "index_02_l"), ("index_02_l", "index_03_l"),
        ("spine_05", "clavicle_r"), ("clavicle_r", "upperarm_r"), ("upperarm_r", "lowerarm_r"),
        ("lowerarm_r", "hand_r"), ("hand_r", "middle_01_r"), ("middle_01_r", "middle_02_r"), ("middle_02_r", "middle_03_r"),
        ("hand_r", "index_01_r"), ("index_01_r", "index_02_r"), ("index_02_r", "index_03_r"),
        ("pelvis", "thigh_l"), ("thigh_l", "calf_l"), ("calf_l", "foot_l"), ("foot_l", "ball_l"),
        ("pelvis", "thigh_r"), ("thigh_r", "calf_r"), ("calf_r", "foot_r"), ("foot_r", "ball_r"),
    ]
    for row, fr in enumerate(frames):
        g = globals_at(bones, fr)
        rope_z = v["frames"][fr]["rope_z"]
        # ---- side view: horizontal Y (forward to right), vertical Z
        ox, oy = 30, row * H + H - 40
        scale = 2.35
        def sp(p):
            return (ox + (p[1] + 15.0) * scale, oy - p[2] * scale)
        d.rectangle([0, row * H, W - 1, (row + 1) * H - 1], outline=(210, 205, 195))
        d.text((12, row * H + 8), f"frame {fr}  pull={v['frames'][fr]['pull']:.2f}  lean={v['frames'][fr]['lean_deg']:.1f}deg  SIDE (Y fwd ->)", fill=(20, 20, 20))
        d.line([sp((0, -15, 0)), sp((0, 85, 0))], fill=(140, 120, 100), width=1)
        d.line([sp((0, -15, rope_z)), sp((0, 85, rope_z))], fill=(150, 90, 45), width=9)
        for a, c in edges:
            if a in g and c in g:
                col = (40, 90, 190) if a.endswith("_l") or c.endswith("_l") else (190, 70, 45)
                d.line([sp(g[a]), sp(g[c])], fill=col, width=3)
        for n in ("pelvis", "spine_05", "head", "hand_l", "hand_r", "foot_l", "foot_r"):
            x, y = sp(g[n])
            d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(20, 20, 20))

        # ---- front view: horizontal X (left +X to right), vertical Z
        ox2, oy2 = W + 250, row * H + H - 40
        def fp(p):
            return (ox2 + p[0] * scale, oy2 - p[2] * scale)
        d.rectangle([W, row * H, 2 * W - 1, (row + 1) * H - 1], outline=(210, 205, 195))
        d.text((W + 12, row * H + 8), f"frame {fr}  FRONT (+X left ->)", fill=(20, 20, 20))
        d.line([fp((-40, 0, 0)), fp((40, 0, 0))], fill=(140, 120, 100), width=1)
        # rope end-on cross-section at (x=0,z=rope_z), radius 3.4cm
        cx, cy = fp((0, 0, rope_z))
        r = 3.4 * scale
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(150, 90, 45), width=2)
        for a, c in edges:
            if a in g and c in g:
                col = (40, 90, 190) if a.endswith("_l") or c.endswith("_l") else (190, 70, 45)
                d.line([fp(g[a]), fp(g[c])], fill=col, width=3)
        for n in ("head", "hand_l", "hand_r", "foot_l", "foot_r"):
            x, y = fp(g[n])
            d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(20, 20, 20))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(OUT)
    print("wrote", OUT, OUT.stat().st_size)


if __name__ == "__main__":
    main()
