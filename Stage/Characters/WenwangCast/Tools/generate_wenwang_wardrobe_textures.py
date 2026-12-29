#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline Wenwang wardrobe atlas re-grade (no UE, no network, no modeling).

Reuses the existing Bo Wardrobe 2048x2048 4x2 PBR atlas (already derived from
Poly Haven CC0 sources under Stage/Characters/Wardrobe) and re-grades ONLY colour/roughness
tiles so the same proven 77-joint LBS garment layer reads as Zhou Wenwang:
  - Robe (tile 0): grey hemp -> weathered earth-brown / ochre old robe
  - Cloak (tile 1): lilac short cloak -> dirty umber hide/earth wrap
  - Wraps (tile 4): pale linen -> grimy grey-hemp wraps
  - Sash (tile 5): rust red -> dark umber cloth sash
  - Hide / Leather / Bronze / Dark: unchanged (keeps old fur, leather, verdigris bronze)
Normal is copied byte-for-byte; ORM is copied with cloth roughness nudged upward.

Outputs only under Stage/Characters/WenwangCast/Assets/Textures and Docs/.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
SRC = REPO / "Stage" / "Characters" / "Wardrobe" / "Assets" / "Textures"
OUT = STAGE / "Assets" / "Textures"
DOCS = STAGE / "Docs"
PREVIEW = OUT / "preview"

COLS, ROWS = 4, 2
TILE_NAMES = [
    ["Robe", "Cloak", "Hide", "Leather"],
    ["Wraps", "Sash", "Bronze", "Dark"],
]

# RGB (0..255) dark -> mid -> light gradients applied through existing weave luminance.
GRADIENTS = {
    (0, 0): ((46, 36, 29), (96, 79, 63), (158, 133, 105)),    # Robe: weathered ochre-brown
    (0, 1): ((37, 28, 22), (86, 67, 51), (126, 101, 78)),     # Cloak -> dirty umber hide wrap
    (1, 0): ((56, 47, 38), (114, 99, 80), (164, 144, 118)),   # Wraps: grimy grey-hemp
    (1, 1): ((47, 31, 23), (98, 70, 50), (134, 99, 72)),      # Sash -> dark umber cloth
}
# Tiles kept from the source atlas (fur/leather/aged bronze/dark hardware).
KEPT_TILES = {(0, 2), (0, 3), (1, 2), (1, 3)}
ROUGHNESS_DELTA = {(0, 0): 0.06, (0, 1): 0.08, (1, 0): 0.04, (1, 1): 0.06, (0, 2): 0.02}


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def lowfreq(shape_hw: tuple[int, int], seed: int, grid: int = 9) -> np.ndarray:
    """Deterministic smooth 0..1 noise (bicubic-upsampled small random grid)."""
    rng = np.random.default_rng(seed)
    h, w = shape_hw
    gh, gw = max(2, grid * h // max(h, w)), max(2, grid * w // max(h, w))
    small = rng.random((gh, gw)).astype(np.float32)
    up = np.asarray(Image.fromarray(small, mode="F").resize((w, h), Image.Resampling.BICUBIC), dtype=np.float32)
    lo, hi = float(up.min()), float(up.max())
    return np.clip((up - lo) / max(1e-6, hi - lo), 0.0, 1.0)


def grade_tile(tile: np.ndarray, dark, mid, light, seed: int) -> np.ndarray:
    lum = tile @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    lo, hi = np.percentile(lum, [1.0, 99.0])
    t = np.clip((lum - lo) / max(1e-6, hi - lo), 0.0, 1.0)
    d = np.array(dark, dtype=np.float32)
    m = np.array(mid, dtype=np.float32)
    l = np.array(light, dtype=np.float32)
    a = np.clip(t * 2.0, 0.0, 1.0)[..., None]
    b = np.clip((t - 0.5) * 2.0, 0.0, 1.0)[..., None]
    out = np.where((t <= 0.5)[..., None], d + (m - d) * a, m + (l - m) * b)
    # Low-frequency dirt / weather mottling + fine grime grain (keeps the woven structure).
    h, w = t.shape
    mott = lowfreq((h, w), seed, grid=7)
    dirt = lowfreq((h, w), seed + 101, grid=19)
    mult = 0.86 + 0.25 * mott
    out *= mult[..., None]
    # Mud/dust leans warm-brown and slightly desaturates the darkest grime blotches.
    grime = np.clip((dirt - 0.58) * 2.2, 0.0, 1.0)[..., None]
    out = out * (1.0 - 0.20 * grime) + np.array((72, 57, 43), dtype=np.float32) * (0.20 * grime)
    return np.clip(out, 0.0, 255.0).astype(np.uint8)


def dirt_tint(tile: np.ndarray, seed: int) -> np.ndarray:
    """Keep source artwork, only add mild weather blotches (used for fur hide)."""
    out = tile.astype(np.float32)
    mott = lowfreq(tile.shape[:2], seed, grid=11)
    mul = 0.88 + 0.20 * mott
    out[..., 0] *= mul * 1.02
    out[..., 1] *= mul * 0.99
    out[..., 2] *= mul * 0.94
    return np.clip(out, 0.0, 255.0).astype(np.uint8)


def tile_mean(tile: np.ndarray) -> list[float]:
    return [round(float(x), 1) for x in tile.reshape(-1, tile.shape[-1]).mean(axis=0)]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    PREVIEW.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)

    src_bc = SRC / "T_BoWardrobe_BC.png"
    src_n = SRC / "T_BoWardrobe_N.png"
    src_orm = SRC / "T_BoWardrobe_ORM.png"
    for p in (src_bc, src_n, src_orm):
        if not p.is_file():
            raise FileNotFoundError(p)

    bc_img = Image.open(src_bc).convert("RGB")
    orm_img = Image.open(src_orm).convert("RGB")
    if bc_img.size != orm_img.size or bc_img.size[0] % COLS or bc_img.size[1] % ROWS:
        raise RuntimeError(f"Unexpected atlas size BC={bc_img.size} ORM={orm_img.size}")
    W, H = bc_img.size
    tw, th = W // COLS, H // ROWS

    bc = np.asarray(bc_img, dtype=np.uint8).copy()
    orm = np.asarray(orm_img, dtype=np.uint8).copy()
    out_bc = bc.copy()
    out_orm = orm.copy()
    report_tiles = []

    for r in range(ROWS):
        for c in range(COLS):
            y0, y1 = r * th, (r + 1) * th
            x0, x1 = c * tw, (c + 1) * tw
            src_tile = bc[y0:y1, x0:x1]
            if (r, c) in GRADIENTS:
                dark, mid, light = GRADIENTS[(r, c)]
                new_tile = grade_tile(src_tile, dark, mid, light, seed=4100 + r * 10 + c)
            elif (r, c) == (0, 2):
                new_tile = dirt_tint(src_tile, seed=4330)
            else:
                new_tile = src_tile.copy()
            out_bc[y0:y1, x0:x1] = new_tile
            if (r, c) in ROUGHNESS_DELTA:
                ro = out_orm[y0:y1, x0:x1, 1].astype(np.float32) + ROUGHNESS_DELTA[(r, c)] * 255.0
                out_orm[y0:y1, x0:x1, 1] = np.clip(ro, 0.0, 255.0).astype(np.uint8)
            report_tiles.append({
                "row": r, "col": c, "name": TILE_NAMES[r][c],
                "source_mean_rgb": tile_mean(src_tile),
                "output_mean_rgb": tile_mean(new_tile),
                "regraded": (r, c) in GRADIENTS,
                "dirt_tinted": (r, c) == (0, 2),
                "kept_unchanged": (r, c) not in GRADIENTS and (r, c) != (0, 2),
                "roughness_delta": ROUGHNESS_DELTA.get((r, c), 0.0),
            })

    dst_bc = OUT / "T_WenwangWardrobe_BC.png"
    dst_n = OUT / "T_WenwangWardrobe_N.png"
    dst_orm = OUT / "T_WenwangWardrobe_ORM.png"
    Image.fromarray(out_bc, "RGB").save(dst_bc)
    # Normal atlas is unchanged: byte-for-byte copy (already DirectX green-down, sRGB off in UE import).
    dst_n.write_bytes(src_n.read_bytes())
    Image.fromarray(out_orm, "RGB").save(dst_orm)

    # Side-by-side preview (docs only, never imported): 2 x 1024 px panels.
    panel = W // 2
    prev = Image.new("RGB", (W, panel + 40), (24, 24, 24))
    prev.paste(Image.fromarray(bc, "RGB").resize((panel, panel), Image.Resampling.LANCZOS), (0, 40))
    prev.paste(Image.fromarray(out_bc, "RGB").resize((panel, panel), Image.Resampling.LANCZOS), (panel, 40))
    d = ImageDraw.Draw(prev)
    d.text((10, 12), "Source: T_BoWardrobe_BC (Bo/follower grey-purple palette)", fill=(240, 240, 240))
    d.text((panel + 10, 12), "Output: T_WenwangWardrobe_BC (earth-brown robe + dirty umber wrap/hide)", fill=(240, 240, 240))
    prev.save(PREVIEW / "T_WenwangWardrobe_BC_preview.jpg", quality=92)

    report = {
        "generated_by": "Stage/Characters/WenwangCast/Tools/generate_wenwang_wardrobe_textures.py",
        "offline_only": True,
        "network_used": False,
        "source_license": "Derived from existing Stage/Characters/Wardrobe atlas (Poly Haven CC0 1.0 sources; see Stage/Characters/Wardrobe/Docs/TEXTURE_SOURCES.md). No new third-party pixels.",
        "atlas_size": [W, H],
        "tile_size": [tw, th],
        "layout": TILE_NAMES,
        "tiles": report_tiles,
        "inputs": {
            "T_BoWardrobe_BC.png": {"bytes": src_bc.stat().st_size, "sha256": sha256(src_bc)},
            "T_BoWardrobe_N.png": {"bytes": src_n.stat().st_size, "sha256": sha256(src_n)},
            "T_BoWardrobe_ORM.png": {"bytes": src_orm.stat().st_size, "sha256": sha256(src_orm)},
        },
        "outputs": {
            "T_WenwangWardrobe_BC.png": {"bytes": dst_bc.stat().st_size, "sha256": sha256(dst_bc)},
            "T_WenwangWardrobe_N.png": {"bytes": dst_n.stat().st_size, "sha256": sha256(dst_n)},
            "T_WenwangWardrobe_ORM.png": {"bytes": dst_orm.stat().st_size, "sha256": sha256(dst_orm)},
        },
        "normal_identical_to_source": dst_n.read_bytes() == src_n.read_bytes(),
    }
    (DOCS / "wardrobe_texture_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "outputs": report["outputs"],
        "normal_identical_to_source": report["normal_identical_to_source"],
        "tile_means": [(t["name"], t["source_mean_rgb"], t["output_mean_rgb"]) for t in report_tiles],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
