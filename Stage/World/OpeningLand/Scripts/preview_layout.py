#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline layout visualisation for OpeningLand (no Unreal involved).

1. Docs/preview_screen_overlay.png -- the real reference screenshot with
   offline-projected rock footprints / trail decal bands drawn on top using the
   camera hint fitted to that screenshot.  Clearly a planning overlay, not a
   rendered claim.
2. Docs/preview_topdown.png -- hillshade plan of the A-B opening corridor with
   every planned scanned rock footprint and pebble cluster.
"""
from __future__ import annotations

import json
import math
import pathlib
import struct

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
PLAN = json.loads((STAGE / "Data/layout_plan.json").read_text(encoding="utf-8"))
REF = ROOT / "Saved/ResidentReview/portrait_light_final/screenshots/01_default_spawn_hud_B_on.png"
COLS, ROWS = 513, 257
HEIGHTS = np.frombuffer((ROOT / "Content/Data/chaoge-terrain.bin").read_bytes(), dtype="<f4").reshape(ROWS, COLS)
OX, OZ, CELL = -768.0, -384.0, 3.0


def font(size: int):
    for cand in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        if pathlib.Path(cand).exists():
            try:
                return ImageFont.truetype(cand, size)
            except Exception:
                pass
    return ImageFont.load_default()


def terrain_y(x: float, z: float) -> float:
    fx = max(0.0, min(COLS - 1.001, (x - OX) / CELL))
    fz = max(0.0, min(ROWS - 1.001, (z - OZ) / CELL))
    ix, iz = int(fx), int(fz)
    tx, tz = fx - ix, fz - iz
    return float((HEIGHTS[iz, ix] * (1 - tx) + HEIGHTS[iz, ix + 1] * tx) * (1 - tz)
                 + (HEIGHTS[iz + 1, ix] * (1 - tx) + HEIGHTS[iz + 1, ix + 1] * tx) * tz)


def make_camera():
    cam = PLAN["camera_hint"]
    c = np.array(cam["location_m"], dtype=float)
    yaw, pitch = math.radians(cam["yaw_deg"]), math.radians(cam["pitch_deg"])
    f = np.array([math.cos(pitch) * math.cos(yaw), math.cos(pitch) * math.sin(yaw), math.sin(pitch)])
    r = np.array([-math.sin(yaw), math.cos(yaw), 0.0])
    u = np.cross(f, r)
    W, H = 1280, 772
    hfov = math.radians(cam["hfov_deg"])
    fx = (W / 2) / math.tan(hfov / 2)
    fy = fx  # square pixels

    def proj(x, z, y):
        v = np.array([x, z, y], dtype=float) - c
        d = float(v @ f)
        if d <= 0.1:
            return None
        return (W / 2 + fx * float(v @ r) / d, H / 2 - fy * float(v @ u) / d, d)
    return proj, fx


def mode_for(rock):
    if rock["id"].startswith("wall_"):
        return "wall"
    if rock["gold_s"] is not None and rock["gold_s"] < 52:
        return "fore"
    return "mid"


STYLE = {
    "wall": ((70, 235, 255), "风化壁面扫描岩体"),
    "mid": ((255, 220, 96), "路侧/崖脚扫描岩群"),
    "fore": ((126, 255, 138), "A 前场扫描落石"),
}


def build_screen_overlay():
    ref = Image.open(REF).convert("RGB")
    W, H = ref.size
    proj, fx = make_camera()
    base = ref.convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    # trail decal bands: sample along gold prefix (approx. straight strips each segment)
    gold = PLAN["gold_points"] if "gold_points" in PLAN else None
    world = json.loads((ROOT / "Content/Data/chaoge-world.json").read_text(encoding="utf-8"))
    gpts = [(float(p["x"]), float(p["z"])) for p in world["routes"]["gold"]["points"][:5]]
    s_acc = 0.0
    for i in range(4):
        ax, az = gpts[i]
        bx, bz = gpts[i + 1]
        L = math.hypot(bx - ax, bz - az)
        tx, tz = (bx - ax) / L, (bz - az) / L
        nx, nz = -tz, tx
        for s0, s1, lat, col in ((max(10.0, s_acc), min(s_acc + L, PLAN["trail_s1_m"] if "trail_s1_m" in PLAN else 261.133), -2.74, (255, 118, 232, 150)),
                                 (max(10.0, s_acc), min(s_acc + L, PLAN["trail_s1_m"] if "trail_s1_m" in PLAN else 261.133), -1.90, (130, 218, 255, 140))):
            if s1 - s0 < 0.5:
                continue
            poly = []
            for s, l in ((s0, lat - 0.42), (s1, lat - 0.42), (s1, lat + 0.42), (s0, lat + 0.42)):
                t = s - s_acc
                x, z = ax + tx * t + nx * l, az + tz * t + nz * l
                p = proj(x, z, terrain_y(x, z) + 0.03)
                if p:
                    poly.append(p[:2])
            if len(poly) == 4:
                d.polygon(poly, fill=col)
        s_acc += L
    # rocks
    for h in PLAN["hero_rocks"]:
        mode = mode_for(h)
        col = STYLE[mode][0]
        cx, cz = h["x"], h["z"]
        czm = h["est_center_z_m"] + h["height_m"] * 0.55
        p = proj(cx, cz, czm)
        if not p:
            continue
        sx, sy, dist = p
        rpix = max(4.0, fx * h["max_radius_m"] / dist)
        # ellipse footprint stays legible even when above/behind top edge
        x0, y0, x1, y1 = sx - rpix, sy - rpix * 0.8, sx + rpix, sy + rpix * 0.8
        d.ellipse((x0, y0, x1, y1), outline=col + (235,), width=3)
        d.ellipse((sx - 2, sy - 2, sx + 2, sy + 2), fill=col + (255,))
        if mode in ("wall", "fore") or h["id"] in ("wf_R_plates", "wf_L_assembly"):
            label = h["id"].replace("wall_", "W:").replace("fg_", "").replace("wf_", "")
            d.text((sx + 5, sy - 12), label, fill=col + (245,), font=font(12),
                   stroke_width=2, stroke_fill=(10, 14, 18, 220))
    # pebbles: tiny dots, only those clearly in frame
    for p in PLAN["pebbles"]:
        pr = proj(p["x"], p["z"], terrain_y(p["x"], p["z"]) + p["height_m"] * 0.5)
        if not pr:
            continue
        sx, sy, dist = pr
        if 0 <= sx < W and 0 <= sy < H:
            r = max(1.0, min(4.0, fx * max(0.06, p["max_radius_m"]) / dist))
            d.ellipse((sx - r, sy - r, sx + r, sy + r), fill=(238, 238, 230, 140))
    out = Image.alpha_composite(base, ov).convert("RGB")
    # Side legend panel
    side = 430
    canvas = Image.new("RGB", (W + side, H), (17, 22, 27))
    canvas.paste(out, (0, 0))
    dr = ImageDraw.Draw(canvas)
    dr.text((W + 18, 18), "OpeningLand 离线布点校核", fill=(244, 240, 228), font=font(22))
    dr.text((W + 18, 52), "底图：实机参考截图；叠加为离线投影，不是 UE 重拍", fill=(160, 176, 188), font=font(13))
    y = 92
    for key in ("fore", "mid", "wall"):
        col, title = STYLE[key]
        dr.ellipse((W + 20, y, W + 36, y + 16), outline=col, width=3)
        dr.text((W + 46, y - 2), title, fill=(225, 230, 232), font=font(15))
        y += 28
    dr.line((W + 22, y + 8, W + 58, y + 8), fill=(255, 118, 232), width=5)
    dr.text((W + 68, y), "周文王脚印贴花带（负偏 2.74m）", fill=(225, 230, 232), font=font(14))
    y += 24
    dr.line((W + 22, y + 8, W + 58, y + 8), fill=(130, 218, 255), width=5)
    dr.text((W + 68, y), "追随者脚印贴花带（负偏 1.90m）", fill=(225, 230, 232), font=font(14))
    y += 38
    stats = json.loads((STAGE / "Data/layout_stats.json").read_text(encoding="utf-8"))
    lines = [
        ("主扫描岩体", "%d 件（全部 HISM）" % stats["hero_rock_count"]),
        ("真实扫描砾石", "%d 件（4 种扫描件 HISM）" % stats["pebble_count"]),
        ("新增网格文件", "%d 个 / %.2f MiB" % (stats["new_mesh_files"], stats["new_mesh_bytes"] / 1048576)),
        ("路侧岩体净空", "≥ %.2f m（在 1.25m 路线带外）" % stats["min_route_gap_hero_m"]),
        ("脚印净空", "≥ %.2f m（贴花中心带外）" % stats["min_trail_gap_hero_m"]),
        ("脚印贴花", "2 串 × 4 段 = 8 块 Deferred Decal"),
        ("新增碰撞/反射成员", "0 / 0"),
    ]
    for k, v in lines:
        dr.text((W + 18, y), k, fill=(140, 158, 170), font=font(13))
        dr.text((W + 18, y + 18), v, fill=(238, 238, 230), font=font(15))
        y += 46
    y += 8
    notes = [
        "• 岩体尺寸由运行时 UStaticMesh::GetBounds() 归一，",
        "  离线只保证 Height / MaxRadius 预算，不依赖原生单位。",
        "• 圆圈=MaxRadius 预算（偏保守）；实际轮廓由扫描网格决定。",
        "• 顶部 y<0 的岩体圆心超出画面，基座/下部仍落在壁面可见带。",
        "• 最终外观以常驻编辑器 PIE + Live Coding 验收为准。",
    ]
    for n in notes:
        dr.text((W + 18, y), n, fill=(166, 180, 190), font=font(12))
        y += 19
    canvas.save(STAGE / "Docs/preview_screen_overlay.png", optimize=True)


def build_topdown():
    x0, x1, z0, z1 = -740.0, -470.0, 60.0, 250.0
    scale = 4.6  # px per metre
    W = int((x1 - x0) * scale)
    H = int((z1 - z0) * scale)
    xs = np.linspace(x0, x1, W)
    zs = np.linspace(z0, z1, H)
    X, Z = np.meshgrid(xs, zs)
    fx = np.clip((X - OX) / CELL, 0, COLS - 1.001)
    fz = np.clip((Z - OZ) / CELL, 0, ROWS - 1.001)
    ix, iz = fx.astype(int), fz.astype(int)
    tx, tz = fx - ix, fz - iz
    Hm = ((HEIGHTS[iz, ix] * (1 - tx) + HEIGHTS[iz, ix + 1] * tx) * (1 - tz)
          + (HEIGHTS[iz + 1, ix] * (1 - tx) + HEIGHTS[iz + 1, ix + 1] * tx) * tz)
    gy, gx = np.gradient(Hm, zs[1] - zs[0], xs[1] - xs[0])
    slope = np.hypot(gx, gy)
    # hillshade, light from upper-left (north-west in image coordinates)
    nrm = np.dstack([-gx, -gy, np.ones_like(Hm)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    light = np.array([-0.55, -0.55, 0.63])
    light /= np.linalg.norm(light)
    shade = np.clip(nrm @ light, 0, 1)
    # Height tint + cold/warm variation (schematic, not a UE material preview)
    hn = (Hm - Hm.min()) / (Hm.max() - Hm.min() + 1e-6)
    col = np.zeros((H, W, 3), dtype=np.float32)
    base_low = np.array([0.40, 0.34, 0.28])
    base_high = np.array([0.62, 0.66, 0.69])
    base = base_low[None, None, :] * (1 - hn[:, :, None]) + base_high[None, None, :] * hn[:, :, None]
    rock_mask = np.clip((slope - 0.35) / 0.8, 0, 1)[:, :, None]
    base = base * (1 - rock_mask) + np.array([0.29, 0.31, 0.34])[None, None, :] * rock_mask
    col = base * (0.42 + 0.70 * shade[:, :, None])
    img = Image.fromarray(np.round(np.clip(col, 0, 1) * 255).astype(np.uint8)).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    def P(x, z):
        return ((x - x0) * scale, (z - z0) * scale)

    # contour lines every 10 m
    for level in range(0, 121, 10):
        m = np.abs(Hm - level) < 0.45
        if m.any():
            ys, xs_i = np.where(m)
            for yy, xx in zip(ys[::3], xs_i[::3]):
                ov.putpixel((int(xx), int(yy)), (25, 32, 38, 110))
    # gold route and trail bands
    world = json.loads((ROOT / "Content/Data/chaoge-world.json").read_text(encoding="utf-8"))
    gpts = [(float(p["x"]), float(p["z"])) for p in world["routes"]["gold"]["points"][:5]]
    s_acc = 0.0
    for i in range(4):
        ax, az = gpts[i]
        bx, bz = gpts[i + 1]
        L = math.hypot(bx - ax, bz - az)
        tx, tz_ = (bx - ax) / L, (bz - az) / L
        nx, nz = -tz_, tx
        # route band 2.5m
        poly = [P(ax + nx * -1.25, az + nz * -1.25), P(bx + nx * -1.25, bz + nz * -1.25),
                P(bx + nx * 1.25, bz + nz * 1.25), P(ax + nx * 1.25, az + nz * 1.25)]
        d.polygon(poly, fill=(214, 177, 106, 85))
        s0, s1 = max(10.0, s_acc), min(s_acc + L, 261.133)
        if s1 > s0:
            for lat, colr in ((-2.74, (255, 118, 232, 95)), (-1.90, (130, 218, 255, 90))):
                t0, t1 = s0 - s_acc, s1 - s_acc
                poly = [P(ax + tx * t0 + nx * (lat - 0.42), az + tz_ * t0 + nz * (lat - 0.42)),
                        P(ax + tx * t1 + nx * (lat - 0.42), az + tz_ * t1 + nz * (lat - 0.42)),
                        P(ax + tx * t1 + nx * (lat + 0.42), az + tz_ * t1 + nz * (lat + 0.42)),
                        P(ax + tx * t0 + nx * (lat + 0.42), az + tz_ * t0 + nz * (lat + 0.42))]
                d.polygon(poly, fill=colr)
        s_acc += L
    # pebbles
    for p in PLAN["pebbles"]:
        cx, cy = P(p["x"], p["z"])
        rr = max(1.2, p["max_radius_m"] * scale * 0.8)
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=(235, 231, 214, 190), outline=(60, 56, 48, 180))
    # hero rocks
    for h in PLAN["hero_rocks"]:
        mode = mode_for(h)
        col = STYLE[mode][0]
        cx, cy = P(h["x"], h["z"])
        rr = h["max_radius_m"] * scale
        d.ellipse((cx - rr, cy - rr * 0.82, cx + rr, cy + rr * 0.82), fill=col + (58,), outline=col + (235,), width=2)
        d.text((cx - 2, cy - 6), str(int(h["height_m"] * 10)), fill=(12, 16, 20, 255), font=font(11), anchor="mm")
    # markers
    for name, x, z, color in (("A 出生点", -704, 204, (125, 255, 140)), ("周文王/木箱", -692, 195, (255, 210, 120)),
                              ("追随者", -686, 198, (255, 210, 120)), ("B 枯树火场", -496, 92, (255, 140, 110))):
        cx, cy = P(x, z)
        d.ellipse((cx - 5, cy - 5, cx + 5, cy + 5), fill=color + (255,), outline=(15, 18, 22, 255), width=2)
        tx, ty = cx + 8, cy - 20
        if name.startswith("B "):
            tx, ty = cx - 72, cy + 8
        d.text((tx, ty), name, fill=(246, 244, 236, 255), font=font(14), stroke_width=2, stroke_fill=(10, 14, 18, 255))
    # existing cairn markers (gold) small diamonds
    for i, j in ((0, 1), (0, 2), (0, 3)):
        pass
    out = Image.alpha_composite(img, ov).convert("RGB")
    panel = 390
    canvas = Image.new("RGB", (W + panel, H), (17, 22, 27))
    canvas.paste(out, (0, 0))
    dr = ImageDraw.Draw(canvas)
    dr.text((W + 18, 16), "A–B 开场走廊 · 俯视布置", fill=(244, 240, 228), font=font(21))
    dr.text((W + 18, 48), "x[-740,-470]  z[60,250] m；数字=目标高度(分米)", fill=(158, 174, 186), font=font(12))
    y = 82
    legend = [
        ((214, 177, 106), "金线色带 2.5 m（碰撞/指引不改）"),
        ((255, 118, 232), "周文王脚印贴花带 1.12 m"),
        ((130, 218, 255), "追随者脚印贴花带 1.12 m"),
        (STYLE["fore"][0], "A 前场扫描落石（保留左侧人物留白）"),
        (STYLE["mid"][0], "路侧/崖脚风蚀群岩与板岩"),
        (STYLE["wall"][0], "右侧白壁上的扫描岩体（打散匀色坡面）"),
        ((235, 231, 214), "真实扫描卵石/碎砾 HISM 簇"),
    ]
    for c, label in legend:
        dr.ellipse((W + 20, y, W + 36, y + 16), fill=c, outline=(240, 240, 235))
        dr.text((W + 46, y - 2), label, fill=(225, 230, 232), font=font(13))
        y += 30
    y += 8
    stats = json.loads((STAGE / "Data/layout_stats.json").read_text(encoding="utf-8"))
    for k, v in (("主岩体", "%d 件" % stats["hero_rock_count"]),
                 ("扫描碎砾", "%d 件" % stats["pebble_count"]),
                 ("主岩体路侧净空", "≥ %.2f m" % stats["min_route_gap_hero_m"]),
                 ("主岩体脚印净空", "≥ %.2f m" % stats["min_trail_gap_hero_m"]),
                 ("主岩体碎砾净空", "≥ %.2f m" % stats["min_route_gap_pebble_m"])):
        dr.text((W + 20, y), k + "：" + v, fill=(210, 220, 226), font=font(14))
        y += 25
    dr.text((W + 18, H - 58), "离线地形 hillshade + 规划足迹，仅用于排布核对；", fill=(142, 158, 170), font=font(12))
    dr.text((W + 18, H - 38), "岩体真实外轮廓/法线/材质以 UE 实机为准。", fill=(142, 158, 170), font=font(12))
    canvas.save(STAGE / "Docs/preview_topdown.png", optimize=True)


def main() -> int:
    (STAGE / "Docs").mkdir(parents=True, exist_ok=True)
    build_screen_overlay()
    build_topdown()
    print("preview_layout: wrote Docs/preview_screen_overlay.png, Docs/preview_topdown.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
