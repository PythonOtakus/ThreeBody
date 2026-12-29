#!/usr/bin/env python3
"""Bake final PBR textures into Exports/Textures (only writes inside Stage/World/PalaceArt).

- ambientCG CC0 2K stone sets: dark-calibrated BC, roughness, AO, height, and
  strength-reduced baked normals (DX for UE / GL for Blender parity).
- Poly Haven CC0 2K scanned rocks: tinted BC + split ARM into R/AO + baked DX/GL normals.
- Original oxidized cast-bronze PBR set (1024): BC/R/Metallic/AO/N (DX+GL), tileable,
  generated deterministically with numpy FFT noise (no third-party inputs).
"""
from __future__ import annotations
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "Source"
OUT = ROOT / "Exports" / "Textures"
STONE = OUT / "Stone"
SCANS = OUT / "Scans"
BRONZE = OUT / "Bronze"


def srgb_to_lin(a):
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4).astype(np.float32)


def lin_to_srgb(a):
    a = np.clip(a, 0.0, 1.0)
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * np.power(a, 1 / 2.4) - 0.055).astype(np.float32)


def load_rgb(path):
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.float32) / 255.0


def save_rgb(arr, path, quality=None):
    im = Image.fromarray((np.clip(arr, 0, 1) * 255.0 + 0.5).astype(np.uint8), "RGB")
    path.parent.mkdir(parents=True, exist_ok=True)
    if quality is None:
        im.save(path, optimize=True)
    else:
        im.save(path, quality=quality, subsampling=0, optimize=True)


def save_gray(arr, path, quality=None):
    im = Image.fromarray((np.clip(arr, 0, 1) * 255.0 + 0.5).astype(np.uint8), "L")
    path.parent.mkdir(parents=True, exist_ok=True)
    if quality is None:
        im.save(path, optimize=True)
    else:
        im.save(path, quality=quality, optimize=True)


def stats(lin_rgb):
    flat = lin_rgb.reshape(-1, 3)
    lum = flat @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    return {"mean_linear_rgb": [round(float(x), 5) for x in flat.mean(0)],
            "p05_p50_p95_linear_luma": [round(float(np.percentile(lum, q)), 5) for q in (5, 50, 95)]}


def grade_color(src, dst, gain=(1, 1, 1), desat=0.0, quality=None):
    a = srgb_to_lin(load_rgb(src))
    lum = (a @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32))[..., None]
    out = a * (1.0 - desat) + lum * desat
    out = np.clip(out * np.array(gain, dtype=np.float32)[None, None, :], 0.0, 0.85)
    save_rgb(lin_to_srgb(out), dst, quality=quality)
    return {"src": str(src), **stats(out)}


def grade_gray(src, dst, scale=1.0, lo=0.0, hi=1.0, quality=None):
    a = np.asarray(Image.open(src).convert("L"), dtype=np.float32) / 255.0
    out = np.clip(a * scale, lo, hi)
    save_gray(out, dst, quality=quality)
    return {"src": str(src), "mean": round(float(out.mean()), 4), "min": round(float(out.min()), 4), "max": round(float(out.max()), 4)}


def bake_normal(src_dx, dst_dx, dst_gl, strength=0.7, quality=None):
    """Scale tangent XY of a DirectX normal map, renormalize, emit DX + GL copies."""
    a = load_rgb(src_dx)
    v = a * 2.0 - 1.0
    v[..., 0] *= strength
    v[..., 1] *= strength
    ln = np.sqrt((v * v).sum(-1, keepdims=True))
    v = v / np.maximum(ln, 1e-5)
    dx = np.clip(v * 0.5 + 0.5, 0, 1)
    gl = dx.copy()
    gl[..., 1] = 1.0 - dx[..., 1]
    save_rgb(dx, dst_dx, quality=quality)
    save_rgb(gl, dst_gl, quality=quality)
    return {"src": str(src_dx), "xy_strength": strength, "dx": dst_dx.name, "gl": dst_gl.name}


# ------------------------------- oxidized bronze -------------------------------
def _fft_noise(n, rng, fx, fy):
    w = rng.standard_normal((n, n)).astype(np.float32)
    f = np.fft.fft2(w)
    fyq = np.fft.fftfreq(n)[:, None]
    fxq = np.fft.fftfreq(n)[None, :]
    f *= np.exp(-((fxq / fx) ** 2 + (fyq / fy) ** 2))
    out = np.real(np.fft.ifft2(f)).astype(np.float32)
    out -= out.min()
    out /= max(out.max(), 1e-6)
    return out


def _sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def make_bronze(n=1024, seed=20261222):
    rng = np.random.default_rng(seed)
    n_big = _fft_noise(n, rng, 0.012, 0.012)
    n_mid = _fft_noise(n, rng, 0.055, 0.055)
    n_fine = _fft_noise(n, rng, 0.22, 0.22)
    n_brush = _fft_noise(n, rng, 0.006, 0.20)          # brushed streaks along U/X
    n_flow = _fft_noise(n, rng, 0.025, 0.14)           # cast/pour flow lines
    patina = _sstep(0.47, 0.67, 0.62 * n_big + 0.27 * n_mid + 0.11 * n_brush) * 0.82
    soot = _sstep(0.50, 0.73, 0.55 * (1.0 - n_big) + 0.30 * n_mid + 0.15 * n_fine) * 0.68
    worn = _sstep(0.54, 0.73, 0.42 * n_brush + 0.33 * n_flow + 0.25 * n_fine) * 0.60
    # linear base colors: aged tin-bronze, verdigris/oxide, furnace soot, rubbed high points
    c_base = np.array((0.205, 0.118, 0.050), dtype=np.float32)
    c_pat = np.array((0.042, 0.094, 0.078), dtype=np.float32)
    c_soot = np.array((0.014, 0.014, 0.013), dtype=np.float32)
    c_worn = np.array((0.325, 0.195, 0.085), dtype=np.float32)
    col = np.ones((n, n, 3), dtype=np.float32) * c_base
    col = col * (1 - patina[..., None]) + c_pat * patina[..., None]
    col = col * (1 - (soot * 0.82)[..., None]) + c_soot * (soot * 0.82)[..., None]
    col = col * (1 - (worn * 0.55)[..., None]) + c_worn * (worn * 0.55)[..., None]
    # heat tint / fine dirt modulation
    col *= (0.88 + 0.22 * (0.6 * n_mid + 0.4 * n_fine))[..., None]
    save_rgb(lin_to_srgb(col), BRONZE / "T_Palace_Bronze_BC.png")

    rough = np.clip(0.33 + 0.36 * patina + 0.34 * soot + 0.11 * (n_fine - 0.5) - 0.14 * worn, 0.22, 0.88)
    save_gray(rough, BRONZE / "T_Palace_Bronze_R.png")
    metal = np.clip(1.0 - 0.72 * patina - 0.20 * soot - 0.08 * (1 - n_fine), 0.22, 1.0)
    save_gray(metal, BRONZE / "T_Palace_Bronze_M.png")

    height = 0.5 + 0.16 * (n_fine - 0.5) + 0.24 * (n_brush - 0.5) + 0.12 * (n_mid - 0.5) - 0.10 * patina + 0.05 * (n_flow - 0.5)
    gy, gx = np.gradient(height)
    ns = 11.0
    vx, vy = -gx * ns, -gy * ns
    vz = np.ones_like(vx)
    ln = np.sqrt(vx * vx + vy * vy + vz * vz)
    vx, vy, vz = vx / ln, vy / ln, vz / ln
    gl = np.stack((vx * 0.5 + 0.5, vy * 0.5 + 0.5, vz * 0.5 + 0.5), -1)
    dx = gl.copy(); dx[..., 1] = 1.0 - dx[..., 1]
    save_rgb(np.clip(gl, 0, 1), BRONZE / "T_Palace_Bronze_N_GL.png")
    save_rgb(np.clip(dx, 0, 1), BRONZE / "T_Palace_Bronze_N_DX.png")

    ao = np.clip(1.0 - 0.28 * soot - 0.10 * (1 - n_mid) - 0.10 * np.clip(-height * 1.5, 0, 1), 0.45, 1.0)
    save_gray(ao, BRONZE / "T_Palace_Bronze_AO.png")
    meta = {
        "schema": "palaceart_bronze_texture_v1", "origin": "procedural original generated for this task (numpy FFT noise)",
        "seed": seed, "size": n, "metallic_scale": 1.0, "world_tile_m": 1.2,
        "layers": {"base_bronze_linear": c_base.tolist(), "oxide_patina_linear": c_pat.tolist(),
                   "furnace_soot_linear": c_soot.tolist(), "rubbed_highpoint_linear": c_worn.tolist()},
        "maps": {"BC": "T_Palace_Bronze_BC.png", "R": "T_Palace_Bronze_R.png", "M": "T_Palace_Bronze_M.png",
                 "AO": "T_Palace_Bronze_AO.png", "N_DX": "T_Palace_Bronze_N_DX.png", "N_GL": "T_Palace_Bronze_N_GL.png"},
        "stats": {"mean_patina_cover": round(float(patina.mean()), 4), "mean_soot_cover": round(float(soot.mean()), 4),
                  "mean_worn_cover": round(float(worn.mean()), 4), "mean_roughness": round(float(rough.mean()), 4),
                  "mean_metallic": round(float(metal.mean()), 4)},
    }
    (SRC / "metadata" / "bronze_generation.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def main():
    STONE.mkdir(parents=True, exist_ok=True)
    SCANS.mkdir(parents=True, exist_ok=True)
    BRONZE.mkdir(parents=True, exist_ok=True)
    manifest = {"schema": "palaceart_textures_v2", "stone": {}, "scans": {}, "bronze": {}}

    # (mat id, ambientCG id, ext, BC gain, desat, normal strength, (rough_scale, lo, hi), world tile m)
    stone_sets = [
        ("Basalt", "Rock031", "PNG", (0.94, 0.97, 1.05), 0.10, 0.66, (0.92, 0.38, 0.95), 4.0),
        ("Tunnel", "Rock035", "PNG", (1.75, 1.80, 1.86), 0.22, 0.72, (0.92, 0.38, 0.94), 3.2),
        ("Outcrop", "Rock062", "JPG", (0.36, 0.40, 0.47), 0.48, 0.60, (0.94, 0.42, 0.96), 3.4),
        ("Floor", "PavingStones127", "PNG", (0.56, 0.58, 0.63), 0.20, 0.72, (1.00, 0.55, 0.95), 3.4),
    ]
    for mid, aid, ext, gain, desat, nstr, (rs, rlo, rhi), wtile in stone_sets:
        d = SRC / "ambientCG" / aid
        pre = f"{aid}_2K-{ext}"
        out_maps = {}
        out_maps["BC"] = grade_color(d / f"{pre}_Color.{ext.lower()}", STONE / f"T_Palace_{mid}_BC.png", gain=gain, desat=desat)
        out_maps["N_DX"] = bake_normal(d / f"{pre}_NormalDX.{ext.lower()}", STONE / f"T_Palace_{mid}_N_DX.png",
                                       STONE / f"T_Palace_{mid}_N_GL.png", strength=nstr)
        out_maps["R"] = grade_gray(d / f"{pre}_Roughness.{ext.lower()}", STONE / f"T_Palace_{mid}_R.png", scale=rs, lo=rlo, hi=rhi)
        out_maps["AO"] = grade_gray(d / f"{pre}_AmbientOcclusion.{ext.lower()}", STONE / f"T_Palace_{mid}_AO.png")
        hsrc = d / f"{pre}_Displacement.{ext.lower()}"
        hdst = STONE / f"T_Palace_{mid}_H.{hsrc.suffix.lower().lstrip('.')}"
        shutil.copyfile(hsrc, hdst)
        out_maps["H"] = {"src": str(hsrc), "path": str(hdst.relative_to(ROOT)).replace("\\", "/")}
        manifest["stone"][mid] = {
            "source_provider": "ambientCG", "source_id": aid, "source_page": f"https://ambientcg.com/a/{aid}",
            "license": "CC0 1.0", "base_color_gain_linear": list(gain), "desaturation": desat,
            "roughness_scale": rs, "roughness_clamp": [rlo, rhi], "normal_xy_strength": nstr,
            "world_tile_m": wtile, "maps": out_maps,
        }
        print("STONE", mid, out_maps["BC"]["mean_linear_rgb"], "normal_strength", nstr, "tile_m", wtile)

    # Core dark backing
    a = srgb_to_lin(load_rgb(STONE / "T_Palace_Basalt_BC.png"))
    out = np.clip(a * np.array((0.36, 0.39, 0.44), dtype=np.float32)[None, None, :], 0.0, 0.85)
    save_rgb(lin_to_srgb(out), STONE / "T_Palace_Core_BC.png")
    manifest["stone"]["Core"] = {
        "source_provider": "ambientCG", "source_id": "Rock031 (derived dark joint backing)",
        "source_page": "https://ambientcg.com/a/Rock031", "license": "CC0 1.0",
        "base_color_gain_linear": [0.36, 0.39, 0.44], "world_tile_m": 4.0,
        "maps": {"BC": {"path": "Exports/Textures/Stone/T_Palace_Core_BC.png", "mean_linear_rgb": [round(float(x), 5) for x in out.reshape(-1, 3).mean(0)]},
                 "N_DX": {"reuse": "T_Palace_Basalt_N_DX.png"}, "N_GL": {"reuse": "T_Palace_Basalt_N_GL.png"},
                 "R": {"reuse": "T_Palace_Basalt_R.png"}, "AO": {"reuse": "T_Palace_Basalt_AO.png"}, "H": {"reuse": "T_Palace_Basalt_H.png"}},
    }

    # Scanned rocks (Poly Haven CC0): tinted BC + separate R/AO + baked normals
    scan_ids = ["namaqualand_cliff_01", "rock_face_01", "rock_face_02", "namaqualand_boulder_04", "rock_09", "rock_07"]
    for sid in scan_ids:
        d = SRC / "PolyHaven" / sid / "textures"
        o = SCANS / sid
        o.mkdir(parents=True, exist_ok=True)
        gain, desat = (0.40, 0.43, 0.47), 0.72
        a = srgb_to_lin(load_rgb(d / f"{sid}_diff_2k.jpg"))
        lum = (a @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32))[..., None]
        out = np.clip((a * (1.0 - desat) + lum * desat) * np.array(gain, dtype=np.float32)[None, None, :], 0.0, 0.85)
        save_rgb(lin_to_srgb(out), o / f"T_Scan_{sid}_BC.jpg", quality=95)
        bstat = {"src": str(d / f"{sid}_diff_2k.jpg"), **stats(out)}
        arm = np.asarray(Image.open(d / f"{sid}_arm_2k.jpg").convert("RGB"), dtype=np.float32) / 255.0
        save_rgb(np.repeat(arm[..., 1:2], 3, axis=2), o / f"T_Scan_{sid}_R.jpg", quality=95)
        save_rgb(np.repeat(arm[..., 0:1], 3, axis=2), o / f"T_Scan_{sid}_AO.jpg", quality=95)
        # nor_gl source -> scaled GL + flipped DX
        ngl_src = load_rgb(d / f"{sid}_nor_gl_2k.jpg")
        v = ngl_src * 2.0 - 1.0
        v[..., 0] *= 0.72; v[..., 1] *= 0.72
        v /= np.maximum(np.sqrt((v * v).sum(-1, keepdims=True)), 1e-5)
        gl = np.clip(v * 0.5 + 0.5, 0, 1)
        dx = gl.copy(); dx[..., 1] = 1.0 - dx[..., 1]
        save_rgb(gl, o / f"T_Scan_{sid}_N_GL.jpg", quality=97)
        save_rgb(dx, o / f"T_Scan_{sid}_N_DX.jpg", quality=97)
        manifest["scans"][sid] = {
            "source_provider": "Poly Haven", "source_id": sid, "source_page": f"https://polyhaven.com/a/{sid}",
            "license": "CC0 1.0", "normal_xy_strength": 0.72, "normal_convention": "DX + GL supplied",
            "arm_split": {"R": "AO", "G": "Roughness", "B": "Metallic (typically 0)"},
            "bc_gain_linear": list(gain), "desaturation": desat, "bc_stats": bstat,
            "outputs": {
                "BC": f"Exports/Textures/Scans/{sid}/T_Scan_{sid}_BC.jpg",
                "R": f"Exports/Textures/Scans/{sid}/T_Scan_{sid}_R.jpg",
                "AO": f"Exports/Textures/Scans/{sid}/T_Scan_{sid}_AO.jpg",
                "N_DX": f"Exports/Textures/Scans/{sid}/T_Scan_{sid}_N_DX.jpg",
                "N_GL": f"Exports/Textures/Scans/{sid}/T_Scan_{sid}_N_GL.jpg",
            },
        }
        print("SCAN", sid, bstat["mean_linear_rgb"])

    bronze_meta = make_bronze()
    manifest["bronze"] = bronze_meta
    print("BRONZE", bronze_meta["stats"])

    (OUT / "texture_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("DONE textures")


if __name__ == "__main__":
    main()
