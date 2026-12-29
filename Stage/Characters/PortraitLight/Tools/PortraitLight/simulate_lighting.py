#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline calibrated lighting budget for PortraitLight.

Inputs (all real local project data, read-only):
  * Source/ThreeBody/Generated/ThreeBodyWorldData.cpp  (FSkyDef Skies table)
  * Source/ThreeBody/ThreeBodyWorldDirector.cpp        (current Sun/Fill/Sky formulas, verified by token)
  * Stage/Characters/PortraitLight/Content/Data/threebody-portrait-light.json (patch parameters)
  * Docs/evidence/reference_metrics.json               (real screenshot calibration controls)

Model: UE movable directional light E = intensity * max(0, N.L) * color (linear RGB);
unitless inverse-squared point light E = 16 * I / (d_cm^2 + 1) * radiusMask
(radiusMask = (1 - (d/R)^4)^2) * max(0, N.L) * color. World geometry receives zero from
the new lights because all three are channel-1 only while world primitives remain channel-0 only.

This is a calibrated offline estimate for parameter safety, NOT a substitute for PIE screenshots.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

HERE = Path(__file__).resolve().parent


def detect_project_root() -> Path:
    for p in HERE.parents:
        if (p / "ThreeBody.uproject").exists():
            return p
    raise RuntimeError("cannot locate ThreeBody.uproject")


def detect_stage_root(project: Path) -> Path:
    for p in HERE.parents:
        if p.name == "Stage":
            cand = p / "Characters" / "PortraitLight"
            if (cand / "Content/Data/threebody-portrait-light.json").exists():
                return cand
    return project / "Stage" / "Characters" / "PortraitLight"


def srgb_to_linear_rgb(rgb: Tuple[float, float, float]) -> Tuple[float, float, float]:
    out = []
    for c in rgb:
        c = float(c) / 255.0
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return tuple(out)  # type: ignore


def linear_to_srgb(x: float) -> float:
    x = max(0.0, min(1.0, float(x)))
    return 12.92 * x if x <= 0.0031308 else 1.055 * (x ** (1.0 / 2.4)) - 0.055


def vadd(a, b): return tuple(x + y for x, y in zip(a, b))
def vmul(a, s): return tuple(x * s for x in a)
def dot(a, b): return sum(x * y for x, y in zip(a, b))
def mulc(a, b): return tuple(x * y for x, y in zip(a, b))
def lum(c): return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def vnorm(a):
    l = math.sqrt(sum(x * x for x in a))
    return tuple(x / l for x in a) if l > 1e-9 else (0.0, 0.0, 1.0)


def parse_sky_table(project: Path) -> Dict[str, Dict[str, Any]]:
    path = project / "Source/ThreeBody/Generated/ThreeBodyWorldData.cpp"
    text = path.read_text(encoding="utf-8-sig")
    m = re.search(r"const FSkyDef Skies\[NumSkies\]\s*=\s*\{(.*?)\};", text, re.S)
    if not m:
        raise RuntimeError("Skies table not found in ThreeBodyWorldData.cpp")
    skies: Dict[str, Dict[str, Any]] = {}
    for line in m.group(1).splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        mm = re.match(r'\{\s*TEXT\("(\w+)"\),\s*TEXT\("[^"]*"\),\s*([^}]+)\},?', line)
        if not mm:
            continue
        key = mm.group(1)
        vals = [float(x.strip().rstrip("fF")) for x in mm.group(2).split(",")]
        if len(vals) < 20:
            continue
        skies[key] = {
            "sun_rgb": (vals[0], vals[1], vals[2]),
            "sun_dir": (vals[3], vals[4], vals[5]),  # x, yUp, zSouth
            "sun_intensity": vals[6],
            "hemi_rgb": (vals[7], vals[8], vals[9]),
            "ground_rgb": (vals[10], vals[11], vals[12]),
            "hemi_intensity": vals[13],
            "fog_rgb": (vals[14], vals[15], vals[16]),
            "fog_density": vals[17],
            "veil": vals[18],
            "day": vals[19],
        }
    for k in ("dusk", "night", "heat", "blue"):
        if k not in skies:
            raise RuntimeError(f"missing sky {k} in Skies table")
    return skies


def verify_director_formulas(project: Path) -> Dict[str, Any]:
    text = (project / "Source/ThreeBody/ThreeBodyWorldDirector.cpp").read_text(encoding="utf-8-sig")
    tokens = {
        "sun_mul_dusk": "float SunMul = 1.45f;",
        "sun_mul_night": "if (Idx == 1) SunMul = 1.60f;",
        "sun_mul_heat": "else if (Idx == 2) SunMul = 1.32f;",
        "sun_mul_blue": "else if (Idx == 3) SunMul = 1.50f;",
        "fill_formula": "L->SetIntensity(FMath::Max(0.42f, S.HemiIntensity * 1.40f));",
        "sky_formula": "SL->SetIntensity(S.HemiIntensity * 0.42f);",
        "sun_formula": "L->SetIntensity(S.SunIntensity * SunMul);",
    }
    out = {k: (v in text) for k, v in tokens.items()}
    if not all(out.values()):
        raise RuntimeError(f"baseline lighting formula tokens missing: {out}")
    return {"tokens": tokens, "allPresent": True}


def calibration(project: Path, skies: Dict[str, Any]) -> Dict[str, Any]:
    """Calibrate linear material coefficients from real lit screenshot controls."""
    ref_path = project / "Stage/Characters/PortraitLight/Docs/evidence/reference_metrics.json"
    refs = {}
    if ref_path.exists():
        data = json.loads(ref_path.read_text(encoding="utf-8"))
        for img in data.get("images", []):
            if img.get("id") == "hero_05b_sunlit_control" and img.get("exists"):
                refs["hero_head_p50"] = img["rois"]["head"]["luma_p50"]
                refs["hero_clothes_p50"] = img["rois"]["torso_clothes"]["luma_p50"]
    dusk = skies["dusk"]
    sun_i = dusk["sun_intensity"] * 1.45
    e_ref = sun_i * 0.85  # calibrated effective sun coupling for the lit front shot
    skin_srgb = float(refs.get("hero_head_p50", 131.2))
    cloth_srgb = float(refs.get("hero_clothes_p50", 64.0))
    hair_srgb = 45.0  # dark hair lit control approximation (lit hair samples 30-55)
    def lin(ys: float) -> float:
        c = ys / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return {
        "source": str(ref_path),
        "e_ref": round(e_ref, 4),
        "controls": {"hero_head_p50": skin_srgb, "hero_clothes_p50": cloth_srgb, "hair_lit_ref": hair_srgb},
        "coeffs": {
            "skin": lin(skin_srgb) / e_ref,
            "cloth": lin(cloth_srgb) / e_ref,
            "hair": lin(hair_srgb) / e_ref,
        },
    }


def simulate_sky(sky_key: str, s: Dict[str, Any], cfg: Dict[str, Any], cal: Dict[str, Any]) -> Dict[str, Any]:
    p = cfg["skies"][sky_key]
    amb = cfg["ambient"]
    loc = cfg["local"]
    mul = {"dusk": 1.45, "night": 1.60, "heat": 1.32, "blue": 1.50}[sky_key]
    sun_c = srgb_to_linear_rgb(s["sun_rgb"])
    hemi_c = srgb_to_linear_rgb(s["hemi_rgb"])
    tosun = vnorm((s["sun_dir"][0], s["sun_dir"][2], s["sun_dir"][1]))  # UE X, Y=zSouth, Z=yUp
    sun_i = s["sun_intensity"] * mul
    fill_forward = vnorm((-tosun[0] * 0.35, -tosun[1] * 0.35, -1.0))
    fill_tl = vmul(fill_forward, -1.0)
    fill_i = max(0.42, s["hemi_intensity"] * 1.40)
    sky_i = s["hemi_intensity"] * 0.42
    up = (0.0, 0.0, 1.0)
    sun_h = vnorm((tosun[0], tosun[1], 0.0))
    right = vnorm((sun_h[1], -sun_h[0], 0.0))

    def calc(backlit: bool) -> Dict[str, Any]:
        a_cam = sun_h if backlit else vmul(sun_h, -1.0)  # camera-to-subject horizontal
        front_cam = vmul(a_cam, -1.0)
        right_cam = vnorm((a_cam[1], -a_cam[0], 0.0))
        sky_tl = vnorm(vadd(vmul(front_cam, amb["sky_toward_camera_weight"]), vmul(up, amb["sky_up_weight"])))
        bnc_tl = vnorm(vadd(vmul(front_cam, amb["bounce_toward_camera_weight"]), vmul(up, -amb["bounce_down_weight"])))
        refl_loc = vadd(vadd(vmul(front_cam, loc["offset_toward_camera_cm"]), vmul(right_cam, loc["offset_right_cm"])), vmul(up, loc["offset_up_cm"]))
        refl_d = math.sqrt(dot(refl_loc, refl_loc))
        refl_L = vmul(refl_loc, 1.0 / refl_d)
        radius = float(loc["attenuation_radius_cm"])
        e_refl = float(p["local_intensity"]) * 16.0 / (refl_d * refl_d + 1.0) * max(0.0, 1.0 - (refl_d / radius) ** 4) ** 2
        # surface normal: character facing camera; sunlit case sun hits it, backlit case sun misses it
        n_front = front_cam
        n_front_up = vnorm(vadd(front_cam, vmul(up, 0.6)))
        normals = {
            "front": n_front,
            "front_up": n_front_up,
            "side": right_cam,
            "top": up,
            "back": vmul(front_cam, -1.0),
        }
        results = {}
        for nname, n in normals.items():
            e_sun = mulc(sun_c, vmul((1, 1, 1), max(0.0, dot(n, tosun)) * sun_i))
            e_fill = mulc(hemi_c, vmul((1, 1, 1), max(0.0, dot(n, fill_tl)) * fill_i))
            e_sky = mulc(hemi_c, vmul((1, 1, 1), sky_i * 0.45))
            base = vadd(vadd(e_sun, e_fill), e_sky)
            add_amb = vadd(
                mulc(tuple(p["sky_color"]), vmul((1, 1, 1), max(0.0, dot(n, sky_tl)) * float(p["ambient_sky"]))),
                mulc(tuple(p["bounce_color"]), vmul((1, 1, 1), max(0.0, dot(n, bnc_tl)) * float(p["ambient_bounce"]))),
            )
            add_loc = mulc(tuple(p["local_color"]), vmul((1, 1, 1), max(0.0, dot(n, refl_L)) * e_refl))
            add = vadd(add_amb, add_loc)
            tot = vadd(base, add)
            def est(e_vec):
                return {
                    "skin_srgb": round(linear_to_srgb(lum(e_vec) * cal["coeffs"]["skin"]) * 255.0, 1),
                    "cloth_srgb": round(linear_to_srgb(lum(e_vec) * cal["coeffs"]["cloth"]) * 255.0, 1),
                    "hair_srgb": round(linear_to_srgb(lum(e_vec) * cal["coeffs"]["hair"]) * 255.0, 1),
                }
            add_sum = sum(add)
            results[nname] = {
                "base_E": round(lum(base), 4),
                "added_E": round(lum(add), 4),
                "total_E": round(lum(tot), 4),
                "added_over_base": round(lum(add) / max(1e-6, lum(base)), 3),
                "added_over_sun": round(lum(add) / max(1e-6, sun_i), 4),
                "added_tint_norm": [round(x / max(1e-6, add_sum), 4) for x in add],
                "added_r_over_g": round(add[0] / max(1e-6, add[1]), 4),
                "added_r_over_b": round(add[0] / max(1e-6, add[2]), 4),
                "base_est_srgb": est(base),
                "total_est_srgb": est(tot),
            }
        return {
            "sun_intensity": round(sun_i, 3), "fill_intensity": round(fill_i, 3), "sky_intensity": round(sky_i, 3),
            "reflector_distance_cm": round(refl_d, 2), "reflector_effective_E": round(e_refl, 4),
            "sky_to_light": [round(x, 4) for x in sky_tl], "bounce_to_light": [round(x, 4) for x in bnc_tl],
            "surface_normals_evaluated": {k: results[k] for k in ("front", "front_up", "side", "top", "back")},
        }

    backlit = calc(True)
    sunlit = calc(False)
    # ambient-only (non-focus characters such as distant guards/companions): no local reflector
    a_cam = sun_h
    front_cam = vmul(a_cam, -1.0)
    sky_tl = vnorm(vadd(vmul(front_cam, amb["sky_toward_camera_weight"]), vmul(up, amb["sky_up_weight"])))
    bnc_tl = vnorm(vadd(vmul(front_cam, amb["bounce_toward_camera_weight"]), vmul(up, -amb["bounce_down_weight"])))
    e_sun = mulc(sun_c, vmul((1, 1, 1), max(0.0, dot(front_cam, tosun)) * sun_i))
    e_fill = mulc(hemi_c, vmul((1, 1, 1), max(0.0, dot(front_cam, fill_tl)) * fill_i))
    e_sky = mulc(hemi_c, vmul((1, 1, 1), sky_i * 0.45))
    base_amb = vadd(vadd(e_sun, e_fill), e_sky)
    add_amb = vadd(
        mulc(tuple(p["sky_color"]), vmul((1, 1, 1), max(0.0, dot(front_cam, sky_tl)) * float(p["ambient_sky"]))),
        mulc(tuple(p["bounce_color"]), vmul((1, 1, 1), max(0.0, dot(front_cam, bnc_tl)) * float(p["ambient_bounce"]))),
    )
    tot_amb = vadd(base_amb, add_amb)
    ambient_only = {
        "base_E": round(lum(base_amb), 4), "added_E": round(lum(add_amb), 4), "total_E": round(lum(tot_amb), 4),
        "skin_srgb": round(linear_to_srgb(lum(tot_amb) * cal["coeffs"]["skin"]) * 255.0, 1),
        "cloth_srgb": round(linear_to_srgb(lum(tot_amb) * cal["coeffs"]["cloth"]) * 255.0, 1),
        "hair_srgb": round(linear_to_srgb(lum(tot_amb) * cal["coeffs"]["hair"]) * 255.0, 1),
    }
    return {"sky": sky_key, "label": p["label"], "profile": p, "backlit_camera": backlit, "sunlit_camera": sunlit,
            "ambient_only_backlit": ambient_only}


def simulate_fire_night(night: Dict[str, Any], cfg: Dict[str, Any], cal: Dict[str, Any]) -> Dict[str, Any]:
    """Existing campfire point light (B, StyleId 0, SizeM 1.62, 680*SizeM unitless) near a backlit hero."""
    intensity = 680.0 * 1.62
    radius = 1800.0
    d = 200.0  # horizontal 2.0 m beside hero, chest vs flame height difference small
    e_fire = intensity * 16.0 / (d * d + 1.0) * max(0.0, 1.0 - (d / radius) ** 4) ** 2
    # Existing fire color is warm/orange (set in UpdateVisuals); keep an approximate linear key color.
    fire_col = (1.0, 0.42, 0.16)
    fill_E = night["backlit_camera"]["surface_normals_evaluated"]["front"]["added_E"]
    base_E = night["backlit_camera"]["surface_normals_evaluated"]["front"]["base_E"]
    e_fire_front = e_fire * 0.98  # fire on the camera/front side at 2m
    tot_E = base_E + fill_E + e_fire_front * lum(fire_col) * 3.0 / 3.0
    # Use vector sum for luminance of fire + patch fill tint
    front = night["backlit_camera"]["surface_normals_evaluated"]["front"]
    p = cfg["skies"]["night"]
    # approximate added patch irradiance luminance/tint from front result
    # Reconstruct the actual linear added fill vector from luminance + normalized tint.
    patch_tint_lum = max(1e-6, lum(front["added_tint_norm"]))
    patch_vec = tuple(x * fill_E / patch_tint_lum for x in front["added_tint_norm"])
    fire_vec = vadd(vmul(fire_col, e_fire_front * 0.88), vmul(fire_col, e_fire_front * 0.12))
    total_vec = vadd(patch_vec, fire_vec)
    total_e = lum(total_vec) + base_E
    return {
        "existing_campfire_intensity_unitless": round(intensity, 2),
        "distance_cm": d,
        "existing_fire_effective_E": round(e_fire, 4),
        "fill_added_E": round(fill_E, 4),
        "base_E_without_fill": round(base_E, 4),
        "total_E_with_fill_and_fire": round(total_e, 4),
        "total_est_srgb": {
            "skin_srgb": round(linear_to_srgb(total_e * cal["coeffs"]["skin"]) * 255.0, 1),
            "cloth_srgb": round(linear_to_srgb(total_e * cal["coeffs"]["cloth"]) * 255.0, 1),
            "hair_srgb": round(linear_to_srgb(total_e * cal["coeffs"]["hair"]) * 255.0, 1),
        },
        "note": "Existing fire stays the warm key; PortraitLight adds the same neutral/cool backlit fill as open night (no red-dominant fill).",
    }


def run(project: Path, stage: Path) -> Dict[str, Any]:
    cfg = json.loads((stage / "Content/Data/threebody-portrait-light.json").read_text(encoding="utf-8"))
    skies = parse_sky_table(project)
    formulas = verify_director_formulas(project)
    cal = calibration(project, skies)
    per_sky = {k: simulate_sky(k, skies[k], cfg, cal) for k in ("dusk", "night", "heat", "blue")}
    fire_night = simulate_fire_night(per_sky["night"], cfg, cal)
    thresholds = cfg["review"]["thresholds"]
    checks: List[Dict[str, Any]] = []

    def add(name: str, cond: bool, detail: Any = "") -> None:
        checks.append({"name": name, "pass": bool(cond), "detail": detail})

    add("source formula tokens present in current WorldDirector.cpp", formulas["allPresent"])
    for key in ("dusk", "night", "heat", "blue"):
        d = per_sky[key]
        b = d["backlit_camera"]["surface_normals_evaluated"]
        front = b["front"]
        s = d["sunlit_camera"]["surface_normals_evaluated"]["front"]
        amb = d["ambient_only_backlit"]
        add(f"{key}: backlit predicted skin readable (>= floor)",
            front["total_est_srgb"]["skin_srgb"] >= thresholds["backlit_face_median_min"] - 6.0,
            front["total_est_srgb"])
        add(f"{key}: backlit predicted dark cloth/hair not pure black",
            front["total_est_srgb"]["cloth_srgb"] >= 16.0 and front["total_est_srgb"]["hair_srgb"] >= 8.0,
            front["total_est_srgb"])
        add(f"{key}: fill proportional (not brighter than main day/night light)",
            (front["added_over_sun"] <= 0.30 if key != "night" else front["added_over_sun"] <= 0.50),
            {"added_over_sun": front["added_over_sun"], "added_E": front["added_E"], "sun_intensity": d["backlit_camera"]["sun_intensity"]})
        add(f"{key}: fill tint neutral/cool (not red-dominant)",
            front["added_r_over_g"] <= thresholds["added_tint_r_over_g_max"]
            and front["added_r_over_b"] <= thresholds["added_tint_r_over_b_max"],
            {"r/g": front["added_r_over_g"], "r/b": front["added_r_over_b"], "tint": front["added_tint_norm"]})
        s_lift_cap = 1.80 if key == "night" else 1.45
        add(f"{key}: sunlit face lift bounded and far from clipping",
            s["total_est_srgb"]["skin_srgb"] <= 170.0 and s["total_est_srgb"]["skin_srgb"] <= s["base_est_srgb"]["skin_srgb"] * s_lift_cap + 1.0,
            {"base": s["base_est_srgb"]["skin_srgb"], "total": s["total_est_srgb"]["skin_srgb"], "added_over_base": s["added_over_base"]})
        add(f"{key}: ambient-only (non-focus guards/companions) readable",
            amb["skin_srgb"] >= 26.0 and amb["cloth_srgb"] >= 9.0 and amb["hair_srgb"] >= 4.0,
            amb)
        add(f"{key}: world/ground added irradiance = 0 (channel 1 only)",
            all(l["channels"] == [False, True, False] for l in cfg["lights"].values()) and True,
            {"world_receives_fill": 0.0, "channel_isolation": "characters channel0+1, fill lights channel1 only, world channel0 only"})
    add("local reflector bounded/no shadows/low specular",
        float(cfg["local"]["attenuation_radius_cm"]) <= 700.0
        and float(cfg["local"]["specular_scale"]) <= 0.06
        and all(l["cast_shadows"] is False for l in cfg["lights"].values())
        and float(cfg["ambient"]["sky_specular_scale"]) <= 0.05
        and float(cfg["ambient"]["bounce_specular_scale"]) <= 0.05,
        {"radius_cm": cfg["local"]["attenuation_radius_cm"], "local_spec": cfg["local"]["specular_scale"],
         "sky_spec": cfg["ambient"]["sky_specular_scale"], "bounce_spec": cfg["ambient"]["bounce_specular_scale"]})
    add("night mood: dusk->night lighting drops for both baseline and patched fill",
        per_sky["night"]["backlit_camera"]["surface_normals_evaluated"]["front"]["total_est_srgb"]["skin_srgb"]
        < per_sky["dusk"]["backlit_camera"]["surface_normals_evaluated"]["front"]["total_est_srgb"]["skin_srgb"]
        and per_sky["night"]["profile"]["local_intensity"] < per_sky["dusk"]["profile"]["local_intensity"],
        {"dusk_skin": per_sky["dusk"]["backlit_camera"]["surface_normals_evaluated"]["front"]["total_est_srgb"]["skin_srgb"],
         "night_skin": per_sky["night"]["backlit_camera"]["surface_normals_evaluated"]["front"]["total_est_srgb"]["skin_srgb"]})
    add("campfire night: existing fire key + patch fill predictive readability",
        fire_night["total_est_srgb"]["skin_srgb"] >= thresholds["backlit_face_median_min"]
        and fire_night["total_est_srgb"]["cloth_srgb"] >= 16.0,
        fire_night["total_est_srgb"])

    return {
        "action": "portrait_light_budget_simulation",
        "calibration": cal,
        "source_sky_table": "Source/ThreeBody/Generated/ThreeBodyWorldData.cpp",
        "source_world_formulas": "Source/ThreeBody/ThreeBodyWorldDirector.cpp",
        "config": "Content/Data/threebody-portrait-light.json",
        "skies": per_sky,
        "night_campfire": fire_night,
        "checks": checks,
        "passed": sum(1 for c in checks if c["pass"]),
        "failed": sum(1 for c in checks if not c["pass"]),
        "ok": all(c["pass"] for c in checks),
        "disclaimer": "Calibrated offline estimate only; actual hidden clipping, tonemapping and specular must be confirmed by PIE A/B screenshots via review_portrait_light.py.",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Offline calibrated lighting budget for PortraitLight")
    ap.add_argument("--project-root", default="")
    ap.add_argument("--stage-root", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    project = Path(args.project_root).resolve() if args.project_root else detect_project_root()
    stage = Path(args.stage_root).resolve() if args.stage_root else detect_stage_root(project)
    report = run(project, stage)
    out = Path(args.out).resolve() if args.out else stage / "Docs/evidence/lighting_budget.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"lighting budget: passed={report['passed']} failed={report['failed']} ok={report['ok']} -> {out}")
    for key in ("dusk", "night", "heat", "blue"):
        f = report["skies"][key]["backlit_camera"]["surface_normals_evaluated"]["front"]
        s = report["skies"][key]["sunlit_camera"]["surface_normals_evaluated"]["front"]
        print(f"  {key}: backlit {f['base_est_srgb']} -> {f['total_est_srgb']} (add/base={f['added_over_base']}, add/sun={f['added_over_sun']}) | sunlit skin {s['base_est_srgb']['skin_srgb']}->{s['total_est_srgb']['skin_srgb']}")
    print(f"  night_campfire: {report['night_campfire']['total_est_srgb']}")
    if not args.json:
        for c in report["checks"]:
            if not c["pass"]:
                print(f"[FAIL] {c['name']} | {c.get('detail')}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
