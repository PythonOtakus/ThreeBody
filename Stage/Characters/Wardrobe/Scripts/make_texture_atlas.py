"""Build the 2K PBR atlas for Bo's wardrobe from downloaded Poly Haven CC0 maps.

Outputs (Assets/Textures):
  T_BoWardrobe_BC.png     sRGB base colour, 2048x2048, 4x2 tiles of 512x1024
  T_BoWardrobe_N.png      tangent normal, DirectX convention (UE)
  T_BoWardrobe_N_GL.png   tangent normal, OpenGL convention (Blender preview)
  T_BoWardrobe_ORM.png    R=AO, G=Roughness, B=Metallic
  T_BoWardrobe_BC_preview.jpg (1024px preview copy, not shipped to UE)

Tile ids (UE v=0 top): 0 Robe, 1 Cloak, 2 Hide, 3 Leather, 4 Wraps, 5 Sash,
6 Bronze, 7 Dark.  No project or novel data leaves the machine.
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "Assets" / "Source" / "PolyHaven"
OUT = ROOT / "Assets" / "Textures"
ATLAS = 2048
COLS, ROWS = 4, 2
TILE_W, TILE_H = ATLAS // COLS, ATLAS // ROWS  # 512 x 1024


def load_rgb(asset: str, map_key: str) -> np.ndarray:
    p = SRC / asset / f"{asset}_{map_key}_1k.jpg"
    return np.asarray(Image.open(p).convert("RGB"), dtype=np.float32) / 255.0


def resize_rgb(img: np.ndarray, size: Tuple[int, int]) -> np.ndarray:
    im = Image.fromarray(np.clip(img * 255.0 + 0.5, 0, 255).astype(np.uint8), "RGB")
    im = im.resize(size, Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def tile_map(img: np.ndarray, rx: int, ry: int) -> np.ndarray:
    # one tile covers rx repeats horizontally, ry vertically, keeping square texels
    cw, ch = TILE_W // rx, TILE_H // ry
    assert cw * rx == TILE_W and ch * ry == TILE_H
    cell = resize_rgb(img, (cw, ch))
    return np.tile(cell, (ry, rx, 1))


def hex_rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float32) / 255.0


def hex3(c: Tuple[float, float, float]) -> np.ndarray:
    return np.array(c, np.float32)


def lum(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114


def ramp(t: np.ndarray, stops) -> np.ndarray:
    # stops: list of (pos, rgb)
    t = np.clip(t, 0.0, 1.0)
    out = np.zeros(t.shape + (3,), np.float32)
    for k in range(len(stops) - 1):
        p0, c0 = stops[k]; p1, c1 = stops[k + 1]
        m = (t >= p0) & (t <= p1)
        if not m.any():
            continue
        u = ((t[m] - p0) / max(1e-6, p1 - p0))[:, None]
        out[m] = c0[None, :] * (1 - u) + c1[None, :] * u
    return out


def norm_lum(rgb: np.ndarray, lo: float = 0.04, hi: float = 0.96) -> np.ndarray:
    l = lum(rgb)
    a, b = np.percentile(l, [lo * 100, hi * 100])
    return np.clip((l - a) / max(1e-6, b - a), 0.0, 1.0)


def fft_noise(h: int, w: int, cutoff: float, seed: int) -> np.ndarray:
    """Tileable band-limited random noise in [0,1], smooth organic blotches."""
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal((h, w)).astype(np.float32)
    F = np.fft.fft2(noise)
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    rad = np.sqrt(fx * fx + fy * fy)
    filt = np.exp(-(rad / cutoff) ** 2)
    F *= filt
    out = np.real(np.fft.ifft2(F))
    out = (out - out.min()) / max(1e-6, out.max() - out.min())
    return out.astype(np.float32)


def build_noise(seed: int) -> Dict[str, np.ndarray]:
    return {
        "broad": fft_noise(TILE_H, TILE_W, 0.007, seed),
        "med": fft_noise(TILE_H, TILE_W, 0.022, seed + 7),
        "fine": fft_noise(TILE_H, TILE_W, 0.09, seed + 13),
        "spots": fft_noise(TILE_H, TILE_W, 0.035, seed + 29),
        "grunge": fft_noise(TILE_H, TILE_W, 0.16, seed + 41),
        "streak": fft_noise(TILE_H, TILE_W, 0.05, seed + 53),
    }


def normal_from_gl(gl_tile: np.ndarray, strength: float = 1.0) -> Tuple[np.ndarray, np.ndarray]:
    v = gl_tile * 2.0 - 1.0
    v[..., 0] *= strength
    v[..., 1] *= strength
    ln = np.sqrt((v * v).sum(-1, keepdims=True)) + 1e-8
    v = v / ln
    gl = np.clip(v * 0.5 + 0.5, 0, 1)
    dx = gl.copy(); dx[..., 1] = 1.0 - dx[..., 1]
    return dx, gl


def make_tile(spec: dict) -> Dict[str, np.ndarray]:
    asset = spec["asset"]
    rx, ry = spec["repeat"]
    bc_src = tile_map(load_rgb(asset, "diff"), rx, ry)
    gl_src = tile_map(load_rgb(asset, "nor_gl"), rx, ry)
    arm_src = tile_map(load_rgb(asset, "arm"), rx, ry)
    N = build_noise(spec["seed"])
    dark, mid, light = [hex_rgb(c) for c in spec["stops"]]
    t = norm_lum(bc_src, 0.03, 0.97)
    # keep a little of the real texture's luminance contrast at both ends
    t = np.clip(t * 0.90 + 0.05 + (N["fine"] - 0.5) * spec.get("contrast", 0.12), 0.0, 1.0)

    kind = spec["kind"]
    ao = arm_src[..., 0]
    rough = arm_src[..., 1]
    metal = np.zeros_like(rough)
    if kind in ("cloth", "fur", "leather"):
        bc = ramp(t, [(0.0, dark), (0.48, mid), (1.0, light)])
        # organic mottling / wear
        mot = (N["broad"] - 0.5) * spec.get("mottle", 0.26) + (N["med"] - 0.5) * 0.14
        bc *= (1.0 + mot)[..., None]
        # dust / dry-earth tint in blotchy patches
        dust_amt = spec.get("dust", 0.25) * np.clip((N["spots"] * 0.7 + N["med"] * 0.5 - 0.55) * 2.2, 0, 1)
        dust_col = hex3(spec.get("dust_color", (0.50, 0.43, 0.34)))
        bc = bc * (1.0 - dust_amt[..., None]) + dust_col[None, None, :] * dust_amt[..., None] * (0.82 + 0.26 * t[..., None])
        # edge/dark dirt in pores from source luminance detail
        pore = np.clip((lum(bc_src) - lum(bc_src).mean()) * 3.0, -0.25, 0.25)
        bc *= (1.0 - 0.35 * np.clip(-pore, 0, 0.4))[..., None]
        if kind == "fur":
            # directional fur streaks + darker clumped tips
            streak = fft_noise(TILE_H, TILE_W, 0.02, spec["seed"] + 71)
            streaks = np.sin((np.arange(TILE_W)[None, :] * 0.22 + streak * 13.0) + np.arange(TILE_H)[:, None] * 0.03)
            tip = np.clip(0.5 + 0.5 * streaks, 0, 1)
            bc *= (0.84 + 0.22 * tip)[..., None]
            bc = bc * 0.92 + hex3((0.24, 0.19, 0.15))[None, None, :] * 0.08
        rough_t = np.clip(rough * 0.72 + spec.get("rough_add", 0.22) + (N["fine"] - 0.5) * 0.14, 0.0, 1.0)
        metal = np.full_like(rough, spec.get("metal", 0.0))
        ao_t = np.clip(ao * 0.72 + 0.28, 0.0, 1.0)
        strength = spec.get("normal_strength", 0.95)
        dx, gl = normal_from_gl(gl_src, strength)
    elif kind == "bronze":
        # Bare aged bronze + verdigris patina patches (from source metal green/rust + noise).
        g_excess = np.clip((bc_src[..., 1] - bc_src[..., 0] * 0.95) * 3.5, 0.0, 1.0)
        patina = np.clip(0.35 * g_excess + 0.80 * N["spots"] + 0.35 * N["med"] - 0.32, 0.0, 1.0)
        patina = np.clip((patina - 0.25) * 1.8, 0.0, 1.0)
        # speckled transition
        patina = np.clip(patina + 0.18 * (N["grunge"] - 0.5), 0.0, 1.0)
        bare = ramp(t, [(0.0, dark), (0.5, mid), (1.0, light)])
        # worn bright edges / scratches from source light spots
        scratch = np.clip((norm_lum(bc_src, 0.02, 0.98) - 0.62) * 2.3, 0, 1) * (1 - patina * 0.6)
        bare = np.clip(bare + scratch[..., None] * 0.22 * light[None, None, :], 0, 1)
        p_col = ramp(N["fine"], [(0.0, hex3((0.20, 0.32, 0.27))), (0.5, hex3((0.36, 0.50, 0.41))), (1.0, hex3((0.47, 0.60, 0.49)))])
        bc = bare * (1 - patina[..., None] * 0.86) + p_col * patina[..., None] * 0.86
        # dark tarnish edges
        bc *= (0.84 + 0.28 * N["broad"])[..., None]
        rough_t = np.clip((0.33 + 0.17 * N["med"]) * (1 - patina) + (0.74 + 0.14 * N["fine"]) * patina, 0.0, 1.0)
        metal = np.clip((0.96 - 0.80 * patina) * (0.88 + 0.12 * N["broad"]), 0.0, 1.0)
        ao_t = np.clip(0.72 + 0.30 * N["med"] - 0.12 * patina, 0.0, 1.0)
        strength = spec.get("normal_strength", 1.05)
        dx, gl = normal_from_gl(gl_src, strength)
    else:
        raise ValueError(kind)
    bc = np.clip(bc, 0.0, 1.0)
    orm = np.stack([np.clip(ao_t, 0, 1), np.clip(rough_t, 0, 1), np.clip(metal, 0, 1)], axis=-1)
    return {"bc": bc, "n_dx": dx, "n_gl": gl, "orm": orm}


TILES = [
    dict(id=0, name="Robe", kind="cloth", asset="hessian_230", repeat=(2, 4), seed=101,
         stops=("#372F26", "#7D6D58", "#A99980"), mottle=0.30, dust=0.38, dust_color=(0.42, 0.36, 0.29),
         rough_add=0.30, contrast=0.16, normal_strength=1.05),
    dict(id=1, name="Cloak", kind="cloth", asset="rough_linen", repeat=(2, 4), seed=202,
         stops=("#2E2837", "#5F5369", "#877B91"), mottle=0.28, dust=0.26, dust_color=(0.42, 0.38, 0.40),
         rough_add=0.26, contrast=0.12, normal_strength=0.95),
    dict(id=2, name="Hide", kind="fur", asset="curly_teddy_natural", repeat=(1, 2), seed=303,
         stops=("#19130F", "#3D3126", "#5E4E3C"), mottle=0.36, dust=0.30, dust_color=(0.34, 0.28, 0.21),
         rough_add=0.36, contrast=0.20, normal_strength=1.15),
    dict(id=3, name="Leather", kind="leather", asset="brown_leather", repeat=(2, 4), seed=404,
         stops=("#1F140D", "#463120", "#71563C"), mottle=0.30, dust=0.26, dust_color=(0.36, 0.29, 0.22),
         rough_add=0.20, contrast=0.16, normal_strength=1.05),
    dict(id=4, name="Wraps", kind="cloth", asset="rough_linen", repeat=(2, 4), seed=505,
         stops=("#5F5343", "#9A8970", "#C7B79C"), mottle=0.26, dust=0.40, dust_color=(0.42, 0.35, 0.27),
         rough_add=0.30, contrast=0.12, normal_strength=0.9),
    dict(id=5, name="Sash", kind="cloth", asset="hessian_230", repeat=(2, 4), seed=606,
         stops=("#45261B", "#7B4935", "#A56A50"), mottle=0.32, dust=0.24, dust_color=(0.48, 0.34, 0.27),
         rough_add=0.28, contrast=0.16, normal_strength=0.95),
    dict(id=6, name="Bronze", kind="bronze", asset="green_metal_rust", repeat=(1, 2), seed=707,
         stops=("#453925", "#7E6A46", "#B7A067"), normal_strength=1.15),
    dict(id=7, name="Dark", kind="leather", asset="brown_leather", repeat=(2, 4), seed=808,
         stops=("#0F0C0A", "#291F19", "#49392C"), mottle=0.24, dust=0.18, dust_color=(0.25, 0.22, 0.19),
         rough_add=0.24, contrast=0.14, normal_strength=1.0),
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    atlas_bc = np.zeros((ATLAS, ATLAS, 3), np.float32)
    atlas_dx = np.zeros((ATLAS, ATLAS, 3), np.float32)
    atlas_gl = np.zeros((ATLAS, ATLAS, 3), np.float32)
    atlas_orm = np.zeros((ATLAS, ATLAS, 3), np.float32)
    for spec in TILES:
        t = make_tile(spec)
        col, row = spec["id"] % COLS, spec["id"] // COLS
        x0, y0 = col * TILE_W, row * TILE_H
        atlas_bc[y0:y0 + TILE_H, x0:x0 + TILE_W] = t["bc"]
        atlas_dx[y0:y0 + TILE_H, x0:x0 + TILE_W] = t["n_dx"]
        atlas_gl[y0:y0 + TILE_H, x0:x0 + TILE_W] = t["n_gl"]
        atlas_orm[y0:y0 + TILE_H, x0:x0 + TILE_W] = t["orm"]
        print("tile", spec["id"], spec["name"], spec["asset"], "done", round(time.time() - t0, 1), flush=True)

    def save_rgb(arr, name, quality=None):
        u8 = np.clip(arr * 255.0 + 0.5, 0, 255).astype(np.uint8)
        p = OUT / name
        if quality is not None:
            Image.fromarray(u8, "RGB").save(p, quality=quality, subsampling=0, optimize=True)
        else:
            Image.fromarray(u8, "RGB").save(p, compress_level=9)
        print("WROTE", name, p.stat().st_size, "bytes")

    save_rgb(atlas_bc, "T_BoWardrobe_BC.png")
    save_rgb(atlas_dx, "T_BoWardrobe_N.png")
    save_rgb(atlas_gl, "T_BoWardrobe_N_GL.png")
    save_rgb(atlas_orm, "T_BoWardrobe_ORM.png")
    # small preview copy for documentation
    prev = Image.open(OUT / "T_BoWardrobe_BC.png").resize((1024, 1024), Image.Resampling.LANCZOS)
    prev.save(OUT / "T_BoWardrobe_BC_preview.jpg", quality=92)
    layout = {
        "atlas": ATLAS, "columns": COLS, "rows": ROWS, "tile_width": TILE_W, "tile_height": TILE_H,
        "uv_origin": "u=0 left, v=0 top (UE convention)",
        "tiles": [dict(id=s["id"], name=s["name"], kind=s["kind"], source_asset=s["asset"], repeat=list(s["repeat"]),
                       stops=list(s["stops"])) for s in TILES],
        "sources": "../../Assets/Source/PolyHaven/sources.json"
    }
    (ROOT / "Docs" / "texture_atlas_layout.json").write_text(json.dumps(layout, ensure_ascii=False, indent=2), encoding="utf-8")
    print("ATLAS_DONE", round(time.time() - t0, 1), "s")


if __name__ == "__main__":
    main()
