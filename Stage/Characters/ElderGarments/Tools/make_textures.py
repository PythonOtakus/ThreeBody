#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate tileable 2K/1K PBR texture sets for ElderGarments from CC0 photo sources.

All sources are in SourceAssets/PBR (CC0 Poly Haven / ambientCG, copied locally).
Outputs (Assets/Textures):
  T_WenwangElder_<Mat>_BC.png     sRGB base color (tileable, light enough for vertex-colour dye)
  T_WenwangElder_<Mat>_N.png      DirectX tangent normal (UE, green down)
  T_WenwangElder_<Mat>_N_GL.png   OpenGL tangent normal (Blender)
  T_WenwangElder_<Mat>_ORM.png    R=AO G=Roughness B=Metallic
"""
from __future__ import annotations

import gc
import json
import math
import pathlib
import sys

import numpy as np
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
SRC = STAGE / "SourceAssets" / "PBR"
OUT = STAGE / "Assets" / "Textures"
OUT.mkdir(parents=True, exist_ok=True)


def load(path: pathlib.Path, size: int, mode: str = "RGB") -> np.ndarray:
    im = Image.open(path).convert(mode).resize((size, size), Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def load_gray(path: pathlib.Path, size: int) -> np.ndarray:
    im = Image.open(path).convert("L").resize((size, size), Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def save_rgb(arr: np.ndarray, path: pathlib.Path) -> None:
    a = np.clip(arr, 0.0, 1.0)
    Image.fromarray((a * 255.0 + 0.5).astype(np.uint8), "RGB").save(path, optimize=True)


def srgb_to_lin(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * (c ** (1.0 / 2.4)) - 0.055)


def lum(rgb: np.ndarray) -> np.ndarray:
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def normalize01(a: np.ndarray, lo_pct: float = 1.0, hi_pct: float = 99.0) -> np.ndarray:
    lo, hi = np.percentile(a, [lo_pct, hi_pct])
    return np.clip((a - lo) / max(1e-6, hi - lo), 0.0, 1.0)


def periodic_noise(n: int, seed: int, beta: float = 2.0, lo: float = 0.0, hi: float = 1.0) -> np.ndarray:
    """Seamless fractal noise via FFT filtering; returns 0..1."""
    rng = np.random.default_rng(seed)
    w = rng.standard_normal((n, n)).astype(np.float32)
    F = np.fft.rfft2(w)
    ky = np.fft.fftfreq(n)[:, None] * n
    kx = np.fft.rfftfreq(n)[None, :] * n
    k = np.sqrt(kx * kx + ky * ky)
    k[0, 0] = 1.0
    amp = 1.0 / np.power(k, beta)
    amp[0, 0] = 0.0
    # soft band-pass
    amp *= np.clip(k / max(lo, 1e-3), 0.0, 1.0) * np.clip(hi / np.maximum(k, 1e-3), 0.0, 1.0)
    f = np.fft.irfft2(F * amp, s=(n, n)).astype(np.float32)
    return normalize01(f)


def aniso_noise(n: int, seed: int, elong: float = 6.0, beta: float = 1.4, lo: float = 1.0, hi: float = 120.0) -> np.ndarray:
    """Seamless anisotropic streaks (elongated along image Y / V)."""
    rng = np.random.default_rng(seed)
    w = rng.standard_normal((n, n)).astype(np.float32)
    F = np.fft.rfft2(w)
    ky = np.fft.fftfreq(n)[:, None] * n
    kx = np.fft.rfftfreq(n)[None, :] * n
    # scale ky up so variation along Y is suppressed -> vertical streaks
    k = np.sqrt(kx ** 2 + (ky * elong) ** 2)
    k[0, 0] = 1.0
    amp = 1.0 / np.power(k, beta)
    amp[0, 0] = 0.0
    amp *= np.clip(k / lo, 0.0, 1.0) * np.clip(hi / np.maximum(k, 1e-3), 0.0, 1.0)
    f = np.fft.irfft2(F * amp, s=(n, n)).astype(np.float32)
    return normalize01(f)


def height_to_normal_gl(h: np.ndarray, strength: float) -> np.ndarray:
    dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5
    dy_down = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5
    nx = -dx * strength
    ny = dy_down * strength  # green up (GL)
    nz = np.ones_like(h)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx / ln, ny / ln, nz / ln], axis=-1)


def decode_normal(rgb: np.ndarray) -> np.ndarray:
    v = rgb * 2.0 - 1.0
    ln = np.sqrt((v * v).sum(-1, keepdims=True)) + 1e-8
    return v / ln


def encode_normal(v: np.ndarray) -> np.ndarray:
    v = v / (np.sqrt((v * v).sum(-1, keepdims=True)) + 1e-8)
    return np.clip(v * 0.5 + 0.5, 0.0, 1.0)


def blend_normals(a: np.ndarray, b: np.ndarray, wb: float) -> np.ndarray:
    va = decode_normal(a)
    vb = decode_normal(b)
    v = va.copy()
    v[..., 0] += vb[..., 0] * wb
    v[..., 1] += vb[..., 1] * wb
    return encode_normal(v)


def save_normal_pair(n_gl: np.ndarray, stem: str) -> None:
    save_rgb(n_gl, OUT / f"{stem}_N_GL.png")
    dx = n_gl.copy()
    dx[..., 1] = 1.0 - dx[..., 1]
    save_rgb(dx, OUT / f"{stem}_N.png")


def ramp(x: np.ndarray, stops):
    """Piecewise linear colour ramp; stops = [(t, (r,g,b) linear), ...]."""
    out = np.zeros(x.shape + (3,), np.float32)
    ts = [s[0] for s in stops]
    for c in range(3):
        out[..., c] = np.interp(x, ts, [s[1][c] for s in stops])
    return out


def save_orm(ao: np.ndarray, rough: np.ndarray, metal: np.ndarray, stem: str) -> None:
    save_rgb(np.stack([ao, rough, metal], axis=-1), OUT / f"{stem}_ORM.png")


def make_hemp():
    n = 2048
    stem = "T_WenwangElder_Hemp"
    hess = SRC / "hessian_230"
    fab = SRC / "Fabric028"
    linen = SRC / "rough_linen"
    h_diff = srgb_to_lin(load(hess / "hessian_230_diff_1k.jpg", n))
    h_nor = load(hess / "hessian_230_nor_gl_1k.jpg", n)
    h_arm = load(hess / "hessian_230_arm_1k.jpg", n)
    h_disp = load_gray(hess / "hessian_230_disp_1k.jpg", n)
    f_diff = srgb_to_lin(load(fab / "Fabric028_1K-JPG_Color.jpg", n))
    f_nor = load(fab / "Fabric028_1K-JPG_NormalGL.jpg", n)
    f_disp = load_gray(fab / "Fabric028_1K-JPG_Displacement.jpg", n)
    f_rough = load_gray(fab / "Fabric028_1K-JPG_Roughness.jpg", n)
    l_nor = load(linen / "rough_linen_nor_gl_1k.jpg", n)

    weave = normalize01(0.58 * lum(h_diff) + 0.27 * lum(f_diff) + 0.15 * h_disp)
    stain = periodic_noise(n, 101, beta=2.2, lo=1.0, hi=14.0)
    blot = periodic_noise(n, 102, beta=1.6, lo=3.0, hi=40.0)
    crease = periodic_noise(n, 103, beta=2.6, lo=2.0, hi=16.0)
    # light neutral-warm hemp (vertex colour will dye outer robe / inner layer)
    col = ramp(weave, [
        (0.00, (0.115, 0.092, 0.066)),
        (0.30, (0.270, 0.222, 0.165)),
        (0.62, (0.460, 0.392, 0.305)),
        (0.86, (0.640, 0.565, 0.455)),
        (1.00, (0.760, 0.690, 0.580)),
    ])
    # periodic dirt / sun-bleach variation
    dirt = np.clip((stain - 0.42) * 1.6, 0.0, 1.0)
    col *= (1.0 - 0.28 * dirt)[..., None]
    col = col * (0.93 + 0.14 * blot)[..., None]
    # warm/cool hue drift
    col[..., 0] *= 1.0 + 0.035 * (blot - 0.5)
    col[..., 2] *= 1.0 - 0.045 * (blot - 0.5)
    save_rgb(lin_to_srgb(col), OUT / f"{stem}_BC.png")

    # Normal: weave + rough-linen slub + soft crease detail
    nrm = blend_normals(h_nor, f_nor, 0.55)
    nrm = blend_normals(nrm, l_nor, 0.25)
    crease_n = encode_normal(height_to_normal_gl(crease, 7.0))
    nrm = blend_normals(nrm, crease_n, 0.55)
    save_normal_pair(nrm, stem)

    ao = np.clip(0.72 + 0.28 * h_arm[..., 0], 0.0, 1.0) * (0.94 + 0.06 * weave)
    rough = np.clip(0.86 + 0.08 * (f_rough - 0.5) + 0.05 * (0.5 - weave) + 0.035 * (blot - 0.5), 0.72, 0.985)
    save_orm(ao, rough, np.zeros_like(ao), stem)
    print("hemp done")


def make_fur():
    n = 2048
    stem = "T_WenwangElder_Fur"
    c = SRC / "curly_teddy_natural"
    c_diff = srgb_to_lin(load(c / "curly_teddy_natural_diff_1k.jpg", n))
    c_nor = load(c / "curly_teddy_natural_nor_gl_1k.jpg", n)
    c_disp = load_gray(c / "curly_teddy_natural_disp_1k.jpg", n)
    c_arm = load(c / "curly_teddy_natural_arm_1k.jpg", n)
    f_disp = load_gray(SRC / "Fabric028" / "Fabric028_1K-JPG_Displacement.jpg", n)

    fibers = aniso_noise(n, 201, elong=11.0, beta=1.15, lo=2.0, hi=260.0)
    fibers2 = aniso_noise(n, 202, elong=18.0, beta=1.0, lo=3.0, hi=420.0)
    clump = periodic_noise(n, 203, beta=2.0, lo=2.0, hi=28.0)
    grime = periodic_noise(n, 204, beta=2.4, lo=1.0, hi=12.0)
    matted = np.clip((grime - 0.48) * 2.2, 0.0, 1.0)
    H = normalize01(0.46 * fibers + 0.24 * fibers2 + 0.18 * c_disp + 0.12 * f_disp)
    curl = normalize01(lum(c_diff))
    tip = normalize01(0.62 * H + 0.24 * curl + 0.14 * clump)
    # fur strands: dark roots -> warm umber mid -> sun-bleached dusty tips
    col = ramp(tip, [
        (0.00, (0.010, 0.008, 0.006)),
        (0.22, (0.028, 0.021, 0.015)),
        (0.48, (0.070, 0.052, 0.036)),
        (0.72, (0.135, 0.102, 0.070)),
        (0.90, (0.225, 0.175, 0.125)),
        (1.00, (0.310, 0.255, 0.190)),
    ])
    col *= (1.0 - 0.42 * matted)[..., None]
    # cold grey-brown cast in matted regions
    col += matted[..., None] * np.array([0.010, 0.010, 0.011], np.float32)
    save_rgb(lin_to_srgb(col), OUT / f"{stem}_BC.png")

    fib_n = encode_normal(height_to_normal_gl(0.70 * fibers + 0.30 * fibers2, 22.0))
    clump_n = encode_normal(height_to_normal_gl(clump, 10.0))
    nrm = blend_normals(c_nor, fib_n, 0.85)
    nrm = blend_normals(nrm, clump_n, 0.45)
    save_normal_pair(nrm, stem)

    ao = np.clip(0.52 + 0.48 * H, 0.0, 1.0) * (0.85 + 0.15 * c_arm[..., 0])
    rough = np.clip(0.92 + 0.05 * (0.5 - H) - 0.04 * matted, 0.80, 0.995)
    save_orm(np.clip(ao, 0, 1), rough, np.zeros_like(ao), stem)
    print("fur done")


def make_leather():
    n = 2048
    stem = "T_WenwangElder_Leather"
    l = SRC / "brown_leather"
    diff = srgb_to_lin(load(l / "brown_leather_diff_1k.jpg", n))
    nor = load(l / "brown_leather_nor_gl_1k.jpg", n)
    arm = load(l / "brown_leather_arm_1k.jpg", n)
    disp = load_gray(l / "brown_leather_disp_1k.jpg", n)
    crease = periodic_noise(n, 301, beta=2.5, lo=2.0, hi=18.0)
    wear = periodic_noise(n, 302, beta=1.7, lo=4.0, hi=50.0)
    scuff = aniso_noise(n, 303, elong=5.0, beta=1.4, lo=3.0, hi=90.0)

    grain = normalize01(0.65 * lum(diff) + 0.35 * disp)
    L = normalize01(0.62 * grain + 0.22 * crease + 0.16 * wear)
    col = ramp(L, [
        (0.00, (0.018, 0.012, 0.008)),
        (0.25, (0.050, 0.033, 0.022)),
        (0.52, (0.110, 0.074, 0.048)),
        (0.78, (0.200, 0.142, 0.092)),
        (1.00, (0.360, 0.280, 0.190)),
    ])
    # scuffed worn lighter streaks + dark grease
    sc = np.clip((scuff - 0.62) * 3.0, 0.0, 1.0)
    col += sc[..., None] * np.array([0.085, 0.064, 0.040], np.float32)
    dirt = np.clip((crease - 0.5) * 1.6, 0.0, 1.0)
    col *= (1.0 - 0.30 * dirt)[..., None]
    save_rgb(lin_to_srgb(col), OUT / f"{stem}_BC.png")

    cn = encode_normal(height_to_normal_gl(0.55 * crease + 0.45 * scuff, 9.0))
    nrm = blend_normals(nor, cn, 0.65)
    save_normal_pair(nrm, stem)

    ao = np.clip(0.65 + 0.35 * arm[..., 0], 0.0, 1.0)
    rough = np.clip(0.56 + 0.26 * (1.0 - L) - 0.16 * sc + 0.07 * (wear - 0.5), 0.42, 0.86)
    save_orm(ao, rough, np.zeros_like(ao), stem)
    print("leather done")


def make_rope():
    n = 1024
    stem = "T_WenwangElder_Rope"
    r = SRC / "Rope001"
    diff = srgb_to_lin(load(r / "Rope001_2K-JPG_Color.jpg", n))
    nor = load(r / "Rope001_2K-JPG_NormalGL.jpg", n)
    rough = load_gray(r / "Rope001_2K-JPG_Roughness.jpg", n)
    disp = load_gray(r / "Rope001_2K-JPG_Displacement.jpg", n)
    dirt = periodic_noise(n, 401, beta=2.2, lo=1.0, hi=14.0)
    L = normalize01(0.62 * lum(diff) + 0.38 * disp)
    col = ramp(L, [
        (0.00, (0.030, 0.023, 0.015)),
        (0.30, (0.100, 0.077, 0.050)),
        (0.62, (0.230, 0.180, 0.115)),
        (0.86, (0.410, 0.335, 0.225)),
        (1.00, (0.560, 0.480, 0.350)),
    ])
    col *= (1.0 - 0.30 * np.clip((dirt - 0.45) * 1.8, 0, 1))[..., None]
    save_rgb(lin_to_srgb(col), OUT / f"{stem}_BC.png")
    dn = encode_normal(height_to_normal_gl(dirt, 5.0))
    save_normal_pair(blend_normals(nor, dn, 0.25), stem)
    ao = np.clip(0.55 + 0.45 * disp, 0.0, 1.0)
    rgh = np.clip(0.86 + 0.10 * (rough - 0.5) + 0.05 * (0.5 - L), 0.76, 0.98)
    save_orm(ao, rgh, np.zeros_like(ao), stem)
    print("rope done")


def make_bronze():
    n = 1024
    stem = "T_WenwangElder_Bronze"
    b = SRC / "green_metal_rust"
    diff = srgb_to_lin(load(b / "green_metal_rust_diff_1k.jpg", n))
    nor = load(b / "green_metal_rust_nor_gl_1k.jpg", n)
    arm = load(b / "green_metal_rust_arm_1k.jpg", n)
    disp = load_gray(b / "green_metal_rust_disp_1k.jpg", n)
    pat = periodic_noise(n, 501, beta=2.1, lo=2.0, hi=24.0)
    pat2 = periodic_noise(n, 502, beta=1.5, lo=5.0, hi=60.0)
    scratch = aniso_noise(n, 503, elong=6.0, beta=1.2, lo=4.0, hi=130.0)

    L = normalize01(0.55 * lum(diff) + 0.25 * disp + 0.20 * pat2)
    bronze = ramp(L, [
        (0.00, (0.028, 0.020, 0.011)),
        (0.28, (0.085, 0.060, 0.030)),
        (0.58, (0.190, 0.138, 0.068)),
        (0.82, (0.360, 0.265, 0.125)),
        (1.00, (0.560, 0.440, 0.235)),
    ])
    sc = np.clip((scratch - 0.66) * 3.2, 0.0, 1.0)
    bronze += sc[..., None] * np.array([0.14, 0.11, 0.058], np.float32)
    # verdigris patina: teal-green in noise pockets, heavier in cavities
    pm = np.clip((pat * 0.72 + pat2 * 0.28 - 0.50) * 3.2, 0.0, 1.0)
    pm *= 0.55 + 0.45 * np.clip(1.0 - L * 1.2, 0.0, 1.0)
    pcol = ramp(pat2, [(0.0, (0.020, 0.055, 0.045)), (0.5, (0.055, 0.130, 0.100)), (1.0, (0.140, 0.235, 0.180))])
    col = bronze * (1.0 - pm[..., None] * 0.80) + pcol * (pm[..., None] * 0.80)
    save_rgb(lin_to_srgb(col), OUT / f"{stem}_BC.png")

    pit = encode_normal(height_to_normal_gl(pat2, 6.0))
    save_normal_pair(blend_normals(nor, pit, 0.35), stem)
    ao = np.clip(0.62 + 0.38 * arm[..., 0], 0, 1)
    rough = np.clip(0.40 + 0.22 * (1 - L) - 0.12 * sc, 0.28, 0.68)
    rough = rough * (1.0 - pm) + 0.86 * pm
    metal = np.clip(0.86 * (1.0 - pm) + 0.12 * pm, 0.0, 1.0)
    save_orm(ao, rough, metal, stem)
    print("bronze done")


def make_wood():
    n = 1024
    stem = "T_WenwangElder_Wood"
    w = SRC / "Wood051"
    diff = srgb_to_lin(load(w / "Wood051_1K-JPG_Color.jpg", n))
    nor = load(w / "Wood051_1K-JPG_NormalGL.jpg", n)
    rough = load_gray(w / "Wood051_1K-JPG_Roughness.jpg", n)
    disp = load_gray(w / "Wood051_1K-JPG_Displacement.jpg", n)
    dirt = periodic_noise(n, 601, beta=2.2, lo=1.0, hi=16.0)
    L = normalize01(0.60 * lum(diff) + 0.40 * disp)
    col = ramp(L, [
        (0.00, (0.018, 0.012, 0.008)),
        (0.30, (0.060, 0.040, 0.026)),
        (0.62, (0.135, 0.092, 0.058)),
        (0.86, (0.250, 0.185, 0.120)),
        (1.00, (0.360, 0.285, 0.195)),
    ])
    col *= (1.0 - 0.25 * np.clip((dirt - 0.45) * 1.8, 0, 1))[..., None]
    save_rgb(lin_to_srgb(col), OUT / f"{stem}_BC.png")
    save_normal_pair(blend_normals(nor, encode_normal(height_to_normal_gl(dirt, 4.0)), 0.25), stem)
    ao = np.clip(0.60 + 0.40 * disp, 0.0, 1.0)
    rgh = np.clip(0.70 + 0.22 * (0.5 - L) + 0.08 * (rough - 0.5), 0.55, 0.92)
    save_orm(ao, rgh, np.zeros_like(ao), stem)
    print("wood done")


def make_contact_sheet():
    mats = ["Hemp", "Fur", "Leather", "Rope", "Bronze", "Wood"]
    thumb = 256
    sheet = Image.new("RGB", (thumb * len(mats), thumb * 2), (24, 24, 24))
    for i, m in enumerate(mats):
        for row, suffix in enumerate(["BC", "N_GL"]):
            im = Image.open(OUT / f"T_WenwangElder_{m}_{suffix}.png").convert("RGB").resize((thumb, thumb), Image.Resampling.LANCZOS)
            sheet.paste(im, (i * thumb, row * thumb))
    sheet.save(OUT / "T_WenwangElder_TextureSheet.jpg", quality=90)


def main():
    only = sys.argv[1:] or ["hemp", "fur", "leather", "rope", "bronze", "wood"]
    for name in only:
        globals()[f"make_{name}"]()
        gc.collect()
    make_contact_sheet()
    report = {"tileable": True, "uv_convention": "Blender UV; BC sRGB; N_GL OpenGL, N DirectX (UE); ORM R=AO G=Rough B=Metal",
              "textures": []}
    for p in sorted(OUT.glob("T_WenwangElder_*.png")):
        im = Image.open(p)
        report["textures"].append({"file": p.name, "size": list(im.size), "mode": im.mode, "bytes": p.stat().st_size})
    (STAGE / "Reports").mkdir(exist_ok=True)
    (STAGE / "Reports" / "textures_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("all textures done")


if __name__ == "__main__":
    main()
