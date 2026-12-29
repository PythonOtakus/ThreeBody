#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deterministic footprint mask strip generator for OpeningLand decal trails.

Outputs (512 x 2048, 8-bit linear masks, RGB replicated):
  Textures/T_OpeningLand_Footprint_Leader.png   (19 prints / 16 m, 0.842 m)
  Textures/T_OpeningLand_Footprint_Follower.png (22 prints / 16 m, 0.727 m)

Each strip covers a 0.84 m wide band x 16.0 m along the gold route.  The masks
are periodic in the along axis (footprints wrap across the tile boundary), so
a material that scales/offsets V by segment length / 16 m tiles seamlessly.
The two trails intentionally differ in stride, sole size, lateral stagger,
intensity and warmth (handled by per-trail material instances, not the masks).

Pure numpy + Pillow, no Unreal module and no external downloads.
"""
from __future__ import annotations

import json
import math
import pathlib
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
TEX_DIR = STAGE / "Textures"
DOCS = STAGE / "Docs"

W, H = 512, 2048
BAND_W_M = 0.84
TILE_L_M = 16.0
SX = W / BAND_W_M  # pixels per metre across the band
SY = H / TILE_L_M  # pixels per metre along the path

# Physical sole template (forward, lateral) in metres, before scale/yaw.
# Three overlapping sole zones keep heel / arch / ball readable instead of an oval blob.
ZONES = (
    # name, forward_m, half_len_m, half_width_m, exponent, weight, arch
    ("heel", -0.088, 0.052, 0.041, 2.35, 0.92, False),
    ("ball", 0.046, 0.060, 0.049, 2.25, 1.00, False),
    ("toe", 0.105, 0.030, 0.043, 2.05, 0.86, False),
    ("arch", -0.023, 0.052, 0.029, 2.10, 0.50, True),
)


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def draw_print(canvas: np.ndarray, center_lat: float, center_s: float, yaw: float,
               length_scale: float, width_scale: float, intensity: float,
               side: int, scuff: float, partial: float) -> None:
    """Draw one footprint into the periodic canvas using max blending."""
    # Patch bounds in metres (generous padding for soft edge + scuff).
    half_f = 0.20 * length_scale + abs(scuff) * 0.5 + 0.02
    half_l = 0.10 * width_scale + 0.03
    ys = np.arange(int((center_s - half_f) * SY), int((center_s + half_f) * SY) + 1)
    xs = np.arange(int((center_lat + BAND_W_M * 0.5 - half_l) * SX),
                   int((center_lat + BAND_W_M * 0.5 + half_l) * SX) + 1)
    xs = xs[(xs >= 0) & (xs < W)]
    if len(xs) == 0 or len(ys) == 0:
        return
    lat = (xs + 0.5) / SX - BAND_W_M * 0.5
    sv = (ys + 0.5) / SY
    dl = lat[None, :] - center_lat
    df = sv[:, None] - center_s
    cy, sy = math.cos(yaw), math.sin(yaw)
    # World delta -> foot local (forward, lateral).
    f = df * cy + dl * sy
    l = -df * sy + dl * cy
    # Mirror the sole for the opposite foot: big toe / ball asymmetry.
    l_signed = l * float(side)

    alpha = np.zeros((len(ys), len(xs)), dtype=np.float32)
    for name, f0, a, b, p, weight, is_arch in ZONES:
        af = a * length_scale
        bf = b * width_scale
        # Slight anatomical skew: ball curves outward, toe slightly inward.
        skew = 0.0
        if name == "ball":
            skew = 0.004 * length_scale
        elif name == "toe":
            skew = -0.007 * width_scale
        d = (np.abs((f - f0) / af) ** p + np.abs((l_signed - skew) / bf) ** p) ** (1.0 / p)
        edge0, edge1 = (0.78, 1.18) if is_arch else (0.86, 1.10)
        a_zone = (1.0 - smoothstep(edge0, edge1, d)) * weight
        if name == "arch":
            # Arch only fills the inner edge of heel/ball; do not create a solid oval.
            a_zone *= smoothstep(0.25, 0.75, np.abs(l_signed) / bf) * 0.34 + 0.62
        if partial < 0.5 and name in ("ball", "toe"):
            # Partial prints: fade the front half gradually (dragged / shallow step).
            a_zone *= np.clip(1.0 - 0.72 * smoothstep(0.015, 0.085 * length_scale, f), 0.15, 1.0)
        alpha = np.maximum(alpha, a_zone.astype(np.float32))

    # Tread bar hint across the ball and heel (very subtle so distance never reads as stripes).
    bars = 0.5 + 0.5 * np.cos((f * length_scale * 2.0) * (2.0 * math.pi / 0.024))
    bars = 0.88 + 0.12 * bars
    alpha *= bars.astype(np.float32)

    # Soft compression halo just outside the sole.
    d_all = np.sqrt(
        ((f + 0.005) / (0.150 * length_scale)) ** 2
        + ((l_signed) / (0.066 * width_scale)) ** 2
    )
    halo = (1.0 - smoothstep(0.70, 1.15, d_all)) * 0.10
    alpha = np.maximum(alpha, halo.astype(np.float32))

    # Optional short scrape / drag ahead of a partial print.
    if scuff > 0.02:
        f_s0 = 0.075 * length_scale
        f_s1 = f_s0 + 0.16 * scuff
        along = smoothstep(f_s0, f_s0 + 0.025, f) * (1.0 - smoothstep(f_s1 - 0.03, f_s1, f))
        wobble = 0.008 * np.sin((f - f_s0) * 46.0 + 0.8)
        across = np.exp(-((l_signed - 0.018 * side - wobble) / (0.012 * width_scale)) ** 2)
        alpha = np.maximum(alpha, (along * across * 0.22 * scuff).astype(np.float32))

    alpha = np.clip(alpha * intensity, 0.0, 1.0)
    ys_idx = np.mod(ys, H)
    grid_y, grid_x = np.meshgrid(ys_idx, xs, indexing="ij")
    np.maximum.at(canvas, (grid_y.ravel(), grid_x.ravel()), alpha.ravel())


def build_strip(seed: int, steps: int, length_base: float, width_base: float,
                lateral_base: float, low_ratio: float, scuff_ratio: float,
                partial_ratio: float) -> tuple[np.ndarray, dict]:
    rng = np.random.default_rng(seed)
    canvas = np.zeros((H, W), dtype=np.float32)
    spacing = TILE_L_M / steps
    drawn = []
    # Start phase offset so tile boundary never cuts a print exactly at V=0.
    phase = 0.5 * spacing + 0.07
    for k in range(steps):
        side = 1 if (k % 2 == 0) else -1
        s = phase + k * spacing + rng.uniform(-0.026, 0.026)
        lat = side * lateral_base + rng.uniform(-0.030, 0.030)
        yaw = rng.uniform(-0.060, 0.060)
        ls = 1.0 + rng.uniform(-0.055, 0.050)
        ws = 1.0 + rng.uniform(-0.060, 0.050)
        inten = rng.uniform(0.70, 1.00)
        roll = rng.random()
        if roll < low_ratio:
            inten = rng.uniform(0.36, 0.58)
        scuff = rng.uniform(0.35, 1.0) if rng.random() < scuff_ratio else 0.0
        partial = 1.0 if rng.random() < partial_ratio else 0.0
        # Lateral widening is intentionally asymmetric so left/right impressions differ.
        ws *= 1.0 + (0.035 if side > 0 else -0.020)
        draw_print(canvas, lat, s, yaw, ls, ws, inten, side, scuff, partial)
        drawn.append({"step": k, "side": side, "s_m": round(s, 3),
                      "lat_m": round(lat, 3), "intensity": round(inten, 3),
                      "scuff": round(scuff, 2), "partial": partial > 0.5})
    # Gentle albedo-style contrast; keep peak below 1 so opacity comes from MI MudOpacity.
    canvas = np.clip(canvas, 0.0, 1.0) ** 0.92
    u8 = np.round(canvas * 255.0).astype(np.uint8)
    rgb = np.dstack([u8, u8, u8])
    stats = {
        "tile_px": [W, H],
        "tile_m": [BAND_W_M, TILE_L_M],
        "steps_per_tile": steps,
        "stride_m": round(spacing, 4),
        "covered_fraction_gt_8": round(float((canvas > 0.08).mean()), 4),
        "covered_fraction_gt_35": round(float((canvas > 0.35).mean()), 4),
        "max_alpha": round(float(canvas.max()), 4),
        "mean_alpha": round(float(canvas.mean()), 5),
        "low_intensity_prints": sum(1 for d in drawn if d["intensity"] < 0.60),
        "scuff_prints": sum(1 for d in drawn if d["scuff"] > 0.0),
        "partial_prints": sum(1 for d in drawn if d["partial"]),
        "prints": drawn,
    }
    return rgb, stats


def main() -> int:
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)
    specs = [
        ("Leader", 0x0F0075, 19, 0.286, 0.052, 0.066, 0.10, 0.12, 0.08),
        ("Follower", 0x0F0076, 22, 0.252, 0.046, 0.056, 0.14, 0.08, 0.10),
    ]
    report = {"schema": 1, "generator": "Scripts/generate_footprint_masks.py", "strips": {}}
    images = []
    for name, seed, steps, length, width, lateral, low, scuff, partial in specs:
        rgb, stats = build_strip(seed, steps, length, width, lateral, low, scuff, partial)
        out = TEX_DIR / ("T_OpeningLand_Footprint_%s.png" % name)
        Image.fromarray(rgb, mode="RGB").save(out, optimize=True)
        stats.update({"file": out.name, "bytes": out.stat().st_size})
        report["strips"][name] = stats
        images.append((name, rgb))

    # Side-by-side preview (not part of the imported assets): masks + tinted ground composite.
    tile = Image.open(TEX_DIR / "T_OpeningLand_Footprint_Leader.png").convert("L")
    tile_f = Image.open(TEX_DIR / "T_OpeningLand_Footprint_Follower.png").convert("L")
    # Zoom: first 2.0 m (256 px) repeated 2x horizontally to view actual print shapes.
    zoom_h = 256
    zoom = Image.new("RGB", (W * 2 + 30, zoom_h * 2 + 30), (34, 36, 38))
    lz = tile.crop((0, 0, W, zoom_h)).resize((W, zoom_h))
    fz = tile_f.crop((0, 0, W, zoom_h)).resize((W, zoom_h))
    # Tinted ground composite: real scanned sandy gravel crop + blue-grey frost multiply.
    gravel = Image.open(STAGE.parents[2] / "Stage/World/Surface/Textures/sandy_gravel_02_diff_2k.jpg").convert("RGB")
    gw, gh = gravel.size
    crop = gravel.crop((gw // 2 - 256, gh // 2 - 128, gw // 2 + 256, gh // 2 + 128)).resize((W, zoom_h))
    arr = np.asarray(crop).astype(np.float32) / 255.0
    arr = arr * np.array([0.92, 0.97, 1.03])[None, None, :]
    arr = np.clip(arr * 0.88 + 0.08, 0.0, 1.0)
    base_rgb = Image.fromarray(np.round(arr * 255).astype(np.uint8))
    for img_name, mask_img, col, row in (("Leader", lz, (72, 58, 46), 0), ("Follower", fz, (64, 63, 60), 1)):
        y0 = 10 + row * (zoom_h + 10)
        zoom.paste(base_rgb, (10, y0))
        m = np.asarray(mask_img).astype(np.float32) / 255.0
        mask_tint = np.clip(m * 0.72, 0.0, 1.0)[:, :, None]
        comp = np.asarray(base_rgb).astype(np.float32) / 255.0
        comp = comp * (1.0 - mask_tint) + (np.array(col)[None, None, :] / 255.0) * mask_tint
        zoom.paste(Image.fromarray(np.round(comp * 255).astype(np.uint8)), (10, y0))
        zoom.paste(Image.merge("RGB", (mask_img, mask_img, mask_img)), (W + 20, y0))
    draw = ImageDraw.Draw(zoom)
    draw.text((14, 14), "LEADER 16m strip: ground composite (left) / raw mask (right); top 2.0m zoom", fill=(235, 235, 230))
    draw.text((14, 14 + zoom_h + 10), "FOLLOWER 16m strip: ground composite (left) / raw mask (right); top 2.0m zoom", fill=(235, 235, 230))
    zoom.save(DOCS / "preview_footprints.png", optimize=True)

    (STAGE / "Data" / "footprint_masks.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "prints"}
                      for k, v in report["strips"].items()}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
