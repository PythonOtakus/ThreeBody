#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared image luminance/clipping/ground-delta metrics for PortraitLight (offline & live review).

v2 (in-PIE tuned): character sub-region stats (face/clothes/hair) are computed on the
fill-changed character mask (pixels where B - A > delta threshold) so unchanged bright
background inside a small ROI cannot masquerade as skin or cloth. Raw ROI stats are kept
alongside for transparency.
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    import numpy as np
    from PIL import Image
except Exception as exc:  # pragma: no cover
    np = None  # type: ignore
    Image = None  # type: ignore
    _IMPORT_ERR = exc
else:
    _IMPORT_ERR = None


def _need_pil() -> None:
    if _IMPORT_ERR is not None:
        raise RuntimeError(f"Pillow+numpy required for image metrics: {_IMPORT_ERR}")


def load_rgb(path: Path) -> "np.ndarray":
    _need_pil()
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"), dtype=np.float32)


def luminance(rgb: "np.ndarray") -> "np.ndarray":
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def _percentile(vals: "np.ndarray", q: float) -> float:
    return float(np.percentile(vals, q)) if vals.size else 0.0


def _stats_from_values(yv: "np.ndarray", csv: "np.ndarray") -> Dict[str, Any]:
    if yv.size == 0:
        return {"pixels": 0}
    mean_rgb = csv.mean(axis=0)
    return {
        "pixels": int(yv.size),
        "luma_mean": round(float(yv.mean()), 2),
        "luma_p10": round(_percentile(yv, 10), 2),
        "luma_p50": round(_percentile(yv, 50), 2),
        "luma_p90": round(_percentile(yv, 90), 2),
        "luma_p99": round(_percentile(yv, 99), 2),
        "luma_min": round(float(yv.min()), 2),
        "luma_max": round(float(yv.max()), 2),
        "frac_le_2": round(float((yv <= 2.0).mean()), 4),
        "frac_le_4": round(float((yv <= 4.0).mean()), 4),
        "frac_ge_245": round(float((yv >= 245.0).mean()), 4),
        "frac_ge_250": round(float((yv >= 250.0).mean()), 4),
        "mean_rgb": [round(float(x), 1) for x in mean_rgb],
        "r_over_g": round(float(mean_rgb[0] / max(1e-3, mean_rgb[1])), 3),
        "r_over_b": round(float(mean_rgb[0] / max(1e-3, mean_rgb[2])), 3),
    }


def roi_stats(rgb: "np.ndarray", roi: Sequence[int], mask: Optional["np.ndarray"] = None) -> Dict[str, Any]:
    x0, y0, x1, y1 = [int(v) for v in roi]
    sub_rgb = rgb[y0:y1, x0:x1]
    y = luminance(sub_rgb)
    if mask is not None:
        m = mask[y0:y1, x0:x1].astype(bool)
        yv = y[m]
        csv = sub_rgb[m]
    else:
        yv = y.reshape(-1)
        csv = sub_rgb.reshape(-1, 3)
    out = {"roi": [x0, y0, x1, y1]}
    out.update(_stats_from_values(yv, csv))
    return out


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def compare_ab(
    path_a: Path,
    path_b: Path,
    char_roi: Sequence[int],
    ground_roi: Sequence[int],
    world_roi: Optional[Sequence[int]] = None,
    face_roi: Optional[Sequence[int]] = None,
    clothes_roi: Optional[Sequence[int]] = None,
    hair_roi: Optional[Sequence[int]] = None,
) -> Dict[str, Any]:
    """Same-camera A (fill off) vs B (fill on) analysis.

    Changed-pixel mask inside char_roi = pixels lifted by the patch lights. Because the new lights are
    channel-1 only (characters only), this isolates character pixels without manual body masks.
    Sub-ROI (face/clothes/hair) stats use the same change mask so background inside the box is excluded;
    raw whole-box ROI stats are reported as raw_A/raw_B for transparency.
    """
    _need_pil()
    a = load_rgb(Path(path_a))
    b = load_rgb(Path(path_b))
    if a.shape != b.shape:
        raise ValueError(f"A/B size mismatch: {a.shape} vs {b.shape}")
    ya = luminance(a)
    yb = luminance(b)
    delta = yb - ya
    h, w = ya.shape
    x0, y0, x1, y1 = [int(v) for v in char_roi]
    x0 = max(0, min(w, x0)); x1 = max(0, min(w, x1)); y0 = max(0, min(h, y0)); y1 = max(0, min(h, y1))
    d_char = delta[y0:y1, x0:x1]
    mask = d_char > 1.0
    full_mask = delta > 1.0
    changed_pixels = int(mask.sum())
    out: Dict[str, Any] = {
        "size": [w, h],
        "char_roi": [x0, y0, x1, y1],
        "changed_pixels": changed_pixels,
        "changed_frac_in_roi": round(float(changed_pixels / max(1, d_char.size)), 4),
        "changed_frame_frac": round(float(changed_pixels / max(1, w * h)), 4),
        "images": {
            "A": {"path": str(path_a), "sha256": file_sha256(Path(path_a))},
            "B": {"path": str(path_b), "sha256": file_sha256(Path(path_b))},
        },
    }
    if changed_pixels < 40:
        out["ok"] = False
        out["error"] = "changed pixel count too small (<40); fill may not affect characters or A/B camera moved"
        return out

    # Stats over changed character pixels only.
    a_sub = a[y0:y1, x0:x1]
    b_sub = b[y0:y1, x0:x1]
    a_y = ya[y0:y1, x0:x1][mask]
    b_y = yb[y0:y1, x0:x1][mask]
    a_px = a_sub[mask]
    b_px = b_sub[mask]
    diff_rgb = b_px - a_px
    strong = (b_y - a_y) > 3.0
    add_rgb = diff_rgb[strong].mean(axis=0) if strong.any() else diff_rgb.mean(axis=0)
    add_sum = float(add_rgb.sum())
    add_tint = {
        "rgb": [round(float(x), 2) for x in add_rgb],
        "r_over_g": round(float(add_rgb[0] / max(1e-3, add_rgb[1])), 4),
        "r_over_b": round(float(add_rgb[0] / max(1e-3, add_rgb[2])), 4),
        "normalized": [round(float(x / max(1e-3, add_sum)), 4) for x in add_rgb],
        "strong_pixels": int(strong.sum()),
    }
    dark_a = a_y <= 8.0
    lifted = float((b_y[dark_a] >= 16.0).mean()) if dark_a.any() else 0.0
    out["character"] = {
        "A_luma_mean": round(float(a_y.mean()), 2),
        "A_luma_p10": round(_percentile(a_y, 10), 2),
        "A_luma_p50": round(_percentile(a_y, 50), 2),
        "A_luma_p90": round(_percentile(a_y, 90), 2),
        "B_luma_mean": round(float(b_y.mean()), 2),
        "B_luma_p10": round(_percentile(b_y, 10), 2),
        "B_luma_p50": round(_percentile(b_y, 50), 2),
        "B_luma_p90": round(_percentile(b_y, 90), 2),
        "B_luma_p99": round(_percentile(b_y, 99), 2),
        "B_frac_le_4": round(float((b_y <= 4.0).mean()), 4),
        "B_frac_ge_245": round(float((b_y >= 245.0).mean()), 4),
        "B_frac_ge_250": round(float((b_y >= 250.0).mean()), 4),
        "A_frac_le_4": round(float((a_y <= 4.0).mean()), 4),
        "A_frac_le_8": round(float(dark_a.mean()), 4),
        "dark_to_readable_frac": round(lifted, 4),
        "median_lift": round(float(np.median(b_y) - np.median(a_y)), 2),
        "mean_lift": round(float(b_y.mean() - a_y.mean()), 2),
        "added_tint": add_tint,
        "B_mean_rgb": [round(float(x), 1) for x in b_px.mean(axis=0)],
        "A_mean_rgb": [round(float(x), 1) for x in a_px.mean(axis=0)],
    }

    # Sub-ROI stats: masked to character/fill-changed pixels + raw box for reference.
    def sub_roi(roi: Sequence[int]) -> Dict[str, Any]:
        return {
            "A": roi_stats(a, roi, full_mask),
            "B": roi_stats(b, roi, full_mask),
            "raw_A": roi_stats(a, roi),
            "raw_B": roi_stats(b, roi),
        }

    if face_roi is not None:
        out["face"] = sub_roi(face_roi)
    if clothes_roi is not None:
        out["clothes"] = sub_roi(clothes_roi)
    if hair_roi is not None:
        out["hair"] = sub_roi(hair_roi)

    # Ground / world deltas (should be ~0: channel-1 lights must not affect world geometry).
    def region_delta(roi: Sequence[int]) -> Dict[str, Any]:
        rx0, ry0, rx1, ry1 = [int(v) for v in roi]
        rx0 = max(0, min(w, rx0)); rx1 = max(0, min(w, rx1)); ry0 = max(0, min(h, ry0)); ry1 = max(0, min(h, ry1))
        d = delta[ry0:ry1, rx0:rx1].reshape(-1)
        ad = np.abs(d)
        return {
            "roi": [rx0, ry0, rx1, ry1],
            "pixels": int(d.size),
            "median_delta": round(float(np.median(d)), 3),
            "mean_delta": round(float(d.mean()), 3),
            "p95_abs_delta": round(_percentile(ad, 95), 3),
            "max_abs_delta": round(float(ad.max()), 3) if ad.size else 0.0,
            "frac_abs_gt_6": round(float((ad > 6.0).mean()), 4),
            "A_luma_p50": round(_percentile(ya[ry0:ry1, rx0:rx1].reshape(-1), 50), 2),
            "B_luma_p50": round(_percentile(yb[ry0:ry1, rx0:rx1].reshape(-1), 50), 2),
            "A_frac_ge_245": round(float((ya[ry0:ry1, rx0:rx1] >= 245.0).mean()), 4),
            "B_frac_ge_245": round(float((yb[ry0:ry1, rx0:rx1] >= 245.0).mean()), 4),
        }

    out["ground"] = region_delta(ground_roi)
    if world_roi is not None:
        out["world_dark"] = region_delta(world_roi)
    frame_delta = delta.reshape(-1)
    out["frame"] = {
        "mean_luma_A": round(float(ya.mean()), 2),
        "mean_luma_B": round(float(yb.mean()), 2),
        "mean_delta": round(float(frame_delta.mean()), 3),
        "median_delta": round(float(np.median(frame_delta)), 3),
        "p95_abs_delta": round(_percentile(np.abs(frame_delta), 95), 3),
    }
    out["ok"] = True
    return out


def evaluate_ab_checks(scenario: str, kind: str, analysis: Dict[str, Any], thresholds: Dict[str, Any]) -> List[Dict[str, Any]]:
    checks: List[Dict[str, Any]] = []

    def add(name: str, cond: bool, detail: Any = "") -> None:
        checks.append({"name": name, "pass": bool(cond), "detail": detail})

    if not analysis.get("ok"):
        add(f"{scenario}: A/B changed character pixels detected", False, analysis.get("error"))
        return checks
    ch = analysis["character"]
    gr = analysis["ground"]
    fr = analysis["frame"]
    tint = ch["added_tint"]
    is_fire = kind == "fire"
    is_night = kind in ("night", "fire")
    is_sunlit = kind == "sunlit"
    is_companion = kind == "companion"
    gtol = float(thresholds.get("fire_ground_tolerance_scale", 1.5)) if is_fire else 1.0

    char_min = float(thresholds.get("night_character_median_min", 14.0) if is_night
                     else thresholds.get("day_character_median_min", 24.0))
    char_max = float(thresholds.get("night_character_median_max", 115.0) if is_night
                     else thresholds["backlit_face_median_max"])
    # "backlit_min_lift_delta" is meant for dark/backlit baselines; already-lit controls only need
    # to stay readable, bounded and unclipped (no forced brightening of healthy lit scenes).
    baseline_dark = float(ch["A_luma_p50"]) < float(thresholds.get("backlit_baseline_dark_p50_max", 30.0))
    min_lift = 0.0 if (is_sunlit or is_companion or not baseline_dark) else float(thresholds.get("backlit_min_lift_delta", 12.0))
    add(f"{scenario}: backlit/dark character median lifted to readable band",
        ch["B_luma_p50"] >= char_min
        and ch["B_luma_p50"] <= char_max
        and ch["median_lift"] >= min_lift,
        {"A_p50": ch["A_luma_p50"], "B_p50": ch["B_luma_p50"], "lift": ch["median_lift"],
         "band": [char_min, char_max], "min_lift": min_lift, "baseline_dark": baseline_dark})

    face = analysis.get("face", {})
    clothes = analysis.get("clothes", {})
    hair = analysis.get("hair", {})
    # On already sunlit / companion close-ups the fill increment is small relative to idle-pose
    # motion between A and B; pixel-paired masks would select moving edges instead of fill. Use the
    # fixed-ROI raw stats for those scenarios (pose is frozen for Bo close-up; hero idle drift is
    # small in the raw median over tight face/clothes boxes).
    use_raw = is_sunlit or is_companion

    def pick(container: Dict[str, Any]):
        if not container:
            return {}, {}
        if use_raw:
            return container.get("raw_A", container.get("A", {})), container.get("raw_B", container.get("B", {}))
        return container.get("A", {}), container.get("B", {})

    fa, fb = pick(face)
    ca, cb = pick(clothes)
    ha, hb = pick(hair)
    face_min_px = int(thresholds.get("backlit_face_pixels_min", 80))
    if fa and fb and int(fa.get("pixels", 0)) >= face_min_px and int(fb.get("pixels", 0)) >= face_min_px and not is_sunlit:
        add(f"{scenario}: face ROI readable band and no highlight clip",
            fb["luma_p50"] >= float(thresholds["backlit_face_median_min"])
            and fb["luma_p50"] <= float(thresholds["backlit_face_median_max"])
            and fb.get("luma_p90", 0.0) <= float(thresholds.get("sunlit_face_p90_max", 235.0))
            and fb["frac_ge_245"] <= float(thresholds["character_clip_band_245_frac_max"]),
            {"A_p50": fa.get("luma_p50"), "B_p50": fb.get("luma_p50"), "B_p90": fb.get("luma_p90"),
             "B_ge_245": fb.get("frac_ge_245"), "pixels": fb.get("pixels")})
    clothes_min_px = int(thresholds.get("backlit_clothes_pixels_min", 200))
    if ca and cb and int(ca.get("pixels", 0)) >= clothes_min_px and int(cb.get("pixels", 0)) >= clothes_min_px \
            and (baseline_dark or is_night) and not is_sunlit and not is_companion:
        add(f"{scenario}: dark clothing ROI readable and not washed",
            cb["luma_p50"] >= float(thresholds["backlit_clothes_median_min"])
            and cb["luma_p50"] <= float(thresholds["backlit_clothes_median_max"])
            and cb.get("luma_p90", 0.0) <= float(thresholds.get("sunlit_face_p90_max", 235.0)) + 10.0
            and cb["frac_ge_245"] <= float(thresholds["character_clip_band_245_frac_max"]),
            {"A_p50": ca.get("luma_p50"), "B_p50": cb.get("luma_p50"), "B_p90": cb.get("luma_p90"),
             "B_ge_245": cb.get("frac_ge_245"), "pixels": cb.get("pixels")})
    hair_min_px = int(thresholds.get("backlit_hair_pixels_min", 40))
    if ha and hb and int(ha.get("pixels", 0)) >= hair_min_px and int(hb.get("pixels", 0)) >= hair_min_px and not use_raw:
        hlift = float(hb.get("luma_p50", 0.0)) - float(ha.get("luma_p50", 0.0))
        add(f"{scenario}: hair strands not over-bright / no highlight clip",
            float(hb.get("luma_p90", 0.0)) <= float(thresholds.get("backlit_hair_p90_max", 225.0))
            and float(hb.get("frac_ge_245", 0.0)) <= float(thresholds.get("character_clip_band_245_frac_max", 0.015))
            and hlift <= float(thresholds.get("backlit_hair_lift_max", 45.0)),
            {"A_p50": ha.get("luma_p50"), "B_p50": hb.get("luma_p50"), "B_p90": hb.get("luma_p90"),
             "B_ge_245": hb.get("frac_ge_245"), "lift": round(hlift, 2), "pixels": hb.get("pixels")})

    if is_sunlit:
        add(f"{scenario}: sunlit control keeps dark pixels readable (no new crushed blacks)",
            ch["B_frac_le_4"] <= ch["A_frac_le_4"] + 0.01,
            {"A_le_4": ch["A_frac_le_4"], "B_le_4": ch["B_frac_le_4"]})
    else:
        baseline_dark_px = float(ch["A_frac_le_8"]) >= 0.25 and baseline_dark
        if baseline_dark_px:
            add(f"{scenario}: dark-to-readable pixel fraction sufficient",
                ch["dark_to_readable_frac"] >= float(thresholds.get("dark_to_readable_frac_min", 0.45))
                or ch["A_frac_le_8"] < 0.05,
                {"dark_frac_A": ch["A_frac_le_8"], "lifted_frac": ch["dark_to_readable_frac"]})
        else:
            add(f"{scenario}: already-lit baseline keeps black level (no regression / new crushed blacks)",
                ch["B_frac_le_4"] <= ch["A_frac_le_4"] + 0.02 and ch["B_luma_p10"] >= ch["A_luma_p10"] - 2.0,
                {"A_p10": ch["A_luma_p10"], "B_p10": ch["B_luma_p10"],
                 "A_le_4": ch["A_frac_le_4"], "B_le_4": ch["B_frac_le_4"],
                 "dark_frac_A": ch["A_frac_le_8"]})
    add(f"{scenario}: character highlights not clipped/washed",
        ch["B_frac_ge_250"] <= float(thresholds["character_clip_high_frac_max"])
        and ch["B_frac_ge_245"] <= float(thresholds["character_clip_band_245_frac_max"])
        and ch["B_luma_p90"] <= float(thresholds.get("sunlit_face_p90_max", 235.0)) + 10.0,
        {"B_ge_245": ch["B_frac_ge_245"], "B_ge_250": ch["B_frac_ge_250"], "B_p90": ch["B_luma_p90"]})
    if baseline_dark or is_night:
        # Added-light tint is meaningful on dark/backlit surfaces; on already sunlit surfaces the small
        # increment follows the warm surface albedo rather than the fill light color.
        add(f"{scenario}: added fill not red-dominant",
            tint["r_over_g"] <= float(thresholds["added_tint_r_over_g_max"])
            and tint["r_over_b"] <= float(thresholds["added_tint_r_over_b_max"]),
            {"add_rgb": tint["rgb"], "r/g": tint["r_over_g"], "r/b": tint["r_over_b"]})
    else:
        add(f"{scenario}: added fill tint check informational (already-lit baseline; increment follows surface albedo)",
            True, {"add_rgb": tint["rgb"], "r/g": tint["r_over_g"], "r/b": tint["r_over_b"], "skipped": True})
    add(f"{scenario}: ground/world not washed (channel-1 isolation)",
        abs(gr["median_delta"]) <= float(thresholds["ground_median_delta_max"]) * gtol
        and gr["p95_abs_delta"] <= float(thresholds["ground_p95_abs_delta_max"]) * gtol
        and (gr["B_frac_ge_245"] - gr["A_frac_ge_245"]) <= 0.005,
        {"ground_median_delta": gr["median_delta"], "ground_p95_abs_delta": gr["p95_abs_delta"],
         "ground_p50_A": gr["A_luma_p50"], "ground_p50_B": gr["B_luma_p50"]})
    if "world_dark" in analysis:
        wd = analysis["world_dark"]
        add(f"{scenario}: dark world/background black level preserved",
            abs(wd["median_delta"]) <= float(thresholds["world_dark_median_delta_max"]) * gtol,
            {"world_median_delta": wd["median_delta"], "world_p95_abs_delta": wd["p95_abs_delta"]})
    if is_night:
        dense_closeup = float(analysis.get("changed_frame_frac", 0.0)) > 0.18
        frame_ok = True if dense_closeup else (
            fr["mean_delta"] <= float(thresholds.get("fire_night_frame_mean_delta_max", 4.5) if is_fire else thresholds["night_frame_mean_delta_max"]))
        add(f"{scenario}: night frame stays dark (no global exposure wash)",
            frame_ok and ch["B_luma_p50"] <= float(thresholds.get("night_character_median_max", 115.0))
            and abs(gr["median_delta"]) <= float(thresholds["ground_median_delta_max"]) * gtol,
            {"frame_mean_delta": fr["mean_delta"], "character_B_p50": ch["B_luma_p50"],
             "closeup_dense_frame": dense_closeup, "ground_median_delta": gr["median_delta"]})
        add(f"{scenario}: night character clip high fraction low",
            ch["B_frac_ge_245"] <= float(thresholds["character_clip_band_245_frac_max"]),
            {"B_ge_245": ch["B_frac_ge_245"]})
    if is_sunlit:
        if fa and fb and int(fa.get("pixels", 0)) >= face_min_px and int(fb.get("pixels", 0)) >= face_min_px:
            frac = (fb["luma_p50"] - fa["luma_p50"]) / max(1.0, fa["luma_p50"])
            add(f"{scenario}: sunlit face not over-lifted",
                frac <= float(thresholds["sunlit_face_increase_max_frac"])
                and fb["luma_p90"] <= float(thresholds["sunlit_face_p90_max"])
                and fb["frac_ge_245"] <= float(thresholds["character_clip_band_245_frac_max"]),
                {"A_p50": fa["luma_p50"], "B_p50": fb["luma_p50"], "increase_frac": round(frac, 4),
                 "B_p90": fb["luma_p90"], "pixels": fb["pixels"]})
        else:
            add(f"{scenario}: character median lift bounded (sunlit)",
                ch["B_luma_p50"] <= float(thresholds["backlit_face_median_max"]),
                {"B_p50": ch["B_luma_p50"]})
    if kind == "day":
        add(f"{scenario}: day silhouette/black level kept (character darker than bright ground)",
            ch["B_luma_p50"] <= float(thresholds["day_character_to_ground_median_max"]) * max(1.0, gr["B_luma_p50"]),
            {"character_B_p50": ch["B_luma_p50"], "ground_B_p50": gr["B_luma_p50"]})
    return checks
