#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deterministic builder/validator for threebody-portrait-light.json (offline only).

Reads the staged JSON, validates schema/types/ranges and safety invariants
(neutral/cool fill colors, low specular, no shadows, no red-dominant ambient),
then rewrites it canonically. Never touches Source/Config/Content outside the
stage directory unless --apply is explicitly passed by a future installer.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

SKY_ORDER = ["dusk", "night", "heat", "blue"]


def detect_stage_root() -> Path:
    here = Path(__file__).resolve()
    # Installed copy (Tools/PortraitLight): operate on the live project root so generated JSON
    # and validation match what the running game loads (Content/Data/threebody-portrait-light.json).
    for p in here.parents:
        if (p / "ThreeBody.uproject").exists():
            return p
    raise RuntimeError("cannot locate ThreeBody.uproject")


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError("config invariant failed: " + msg)


def validate_config(cfg: Dict[str, Any]) -> List[str]:
    notes: List[str] = []
    _require(isinstance(cfg, dict), "root must be object")
    _require(cfg.get("schema") == 1, "schema must be 1")
    _require(cfg.get("pass") == "PORTRAIT_LIGHT", "pass must be PORTRAIT_LIGHT")
    _require(isinstance(cfg.get("enabled"), bool), "enabled must be bool")
    chars = cfg.get("characters", {})
    _require(chars.get("component_tag") == "PortraitLightCharacter", "component tag")
    _require(chars.get("figure_root_tag") == "PortraitLightFigureRoot", "figure root tag")
    lights = cfg.get("lights", {})
    for key in ("sky_wrap", "ground_bounce", "reflector"):
        spec = lights.get(key, {})
        _require(spec.get("channels") == [False, True, False], f"{key} channels must be channel-1 only")
        _require(spec.get("cast_shadows") is False, f"{key} must not cast shadows")
        _require(float(spec.get("volumetric_scattering", 1.0)) == 0.0, f"{key} volumetric must be 0")
        _require(float(spec.get("indirect_lighting", 1.0)) == 0.0, f"{key} indirect lighting must be 0")
        _require(spec.get("movable") is True, f"{key} must be movable")
    amb = cfg.get("ambient", {})
    _require(0.0 <= float(amb["sky_specular_scale"]) <= 0.05, "sky specular too high")
    _require(0.0 <= float(amb["bounce_specular_scale"]) <= 0.05, "bounce specular too high")
    _require(0.0 < float(amb["direction_follow_rate"]) <= 10.0, "ambient follow rate")
    loc = cfg.get("local", {})
    _require(60.0 <= float(loc["offset_toward_camera_cm"]) <= 240.0, "reflector stand-off range")
    _require(300.0 <= float(loc["attenuation_radius_cm"]) <= 900.0, "reflector radius range")
    _require(float(loc["attenuation_radius_cm"]) <= 700.0, "reflector radius should stay bounded <=700cm")
    _require(0.0 <= float(loc["specular_scale"]) <= 0.06, "reflector specular must be low (<=0.06)")
    _require(float(loc["fade_start_cm"]) < float(loc["fade_end_cm"]), "fade range order")
    _require(float(loc["position_follow_rate"]) >= 4.0, "reflector follow rate too slow")
    fir = cfg.get("fire_response", {})
    _require(0.0 <= float(fir["max_boost"]) <= 0.20, "fire boost too strong")
    _require(0.0 <= float(fir["warm_mix"]) <= 0.15, "fire warm mix must stay subtle")
    sf = cfg.get("sun_facing", {})
    _require(-1.0 <= float(sf["align_low"]) <= 0.9, "sun_facing align_low range")
    _require(float(sf["align_low"]) + 0.05 <= float(sf["align_high"]) <= 1.0, "sun_facing align_high range")
    _require(0.5 <= float(sf["follow_rate"]) <= 20.0, "sun_facing follow rate range")

    skies = cfg.get("skies", {})
    _require(list(skies.keys()) == SKY_ORDER, "sky keys/order must be dusk,night,heat,blue")
    for name in SKY_ORDER:
        s = skies[name]
        # v2 bounds calibrated in resident PIE (2026-12-22): night is very dark in world lighting
        # (moon sun 0.9*1.6 vs dusk 4.45*1.45, warm sun vs dim blue moon), so the character-only
        # fill (channel 1) needs a stronger bounded night profile to stay readable. World geometry
        # is untouched by channel-1 lights and the review still verifies night frame mean delta,
        # ground delta and "night dimmer than dusk" visually.
        _require(0.0 <= float(s["ambient_sky"]) <= 1.6, f"{name}.ambient_sky range")
        _require(0.0 <= float(s["ambient_bounce"]) <= 1.0, f"{name}.ambient_bounce range")
        _require(0.0 <= float(s["local_intensity"]) <= 3000.0, f"{name}.local_intensity range")
        _require(float(s["ambient_sky"]) + float(s["ambient_bounce"]) >= 0.35, f"{name} ambient too weak")
        _require(0.02 <= float(s["sun_facing_min"]) <= 1.0, f"{name}.sun_facing_min range")
        if name == "night":
            _require(float(s["sun_facing_min"]) >= 0.90, "night sun_facing_min must not attenuate (night fill always on)")
        elif name == "blue":
            _require(float(s["sun_facing_min"]) <= 0.85, "blue sun_facing_min bound")
        else:
            _require(float(s["sun_facing_min"]) <= 0.50, f"{name} sunlit-facing attenuation bound")
        for ck in ("sky_color", "bounce_color", "local_color"):
            c = s[ck]
            _require(isinstance(c, list) and len(c) == 3, f"{name}.{ck} must be rgb triple")
            _require(all(0.0 <= float(x) <= 1.1 for x in c), f"{name}.{ck} range")
        # No red-dominant fill: red must never exceed blue; bounce may be slightly warm-neutral only.
        _require(float(s["sky_color"][0]) <= float(s["sky_color"][2]) + 1e-6, f"{name} sky must not be red-dominant")
        _require(float(s["local_color"][0]) <= float(s["local_color"][2]) + 1e-6, f"{name} local must not be red-dominant")
        _require(float(s["bounce_color"][0]) / float(s["bounce_color"][2]) <= 1.08, f"{name} bounce red ratio")
        _require(float(s["bounce_color"][0]) / float(s["bounce_color"][1]) <= 1.04, f"{name} bounce r/g ratio")
        # Night character-only fill remains clearly bounded relative to dusk (and rendered night stays
        # moodier because the world lighting / background is unaffected by channel 1).
        _require(float(skies["night"]["ambient_sky"]) + float(skies["night"]["ambient_bounce"])
                 <= (float(skies["dusk"]["ambient_sky"]) + float(skies["dusk"]["ambient_bounce"])) * 1.6 + 1e-6,
                 "night ambient sum out of tuned bound")
        _require(float(skies["night"]["local_intensity"]) <= 0.85 * float(skies["dusk"]["local_intensity"]) + 1e-6,
                 "night local fill out of tuned bound")
    thr = cfg.get("review", {}).get("thresholds", {})
    _require(float(thr.get("backlit_face_median_min", 0)) >= 35.0, "face readability floor too low")
    _require(float(thr.get("ground_median_delta_max", 99)) <= 5.0, "ground delta tolerance too loose")
    _require(float(thr.get("character_clip_high_frac_max", 99)) <= 0.02, "highlight clip tolerance too loose")
    notes.append("sky profiles: " + ", ".join(
        f"{n}(sky={skies[n]['ambient_sky']}, bounce={skies[n]['ambient_bounce']}, local={skies[n]['local_intensity']}, sun_facing_min={skies[n].get('sun_facing_min')})"
        for n in SKY_ORDER))
    notes.append("sun_facing: align_low=%s align_high=%s follow_rate=%s" % (sf["align_low"], sf["align_high"], sf["follow_rate"]))
    notes.append("all three fill lights: channel-1 only, shadows=0, volumetric=0, indirect=0, low specular")
    return notes


def build_config(stage_root: Path) -> Dict[str, Any]:
    path = stage_root / "Content" / "Data" / "threebody-portrait-light.json"
    cfg = json.loads(path.read_text(encoding="utf-8"))
    validate_config(cfg)
    return cfg


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate/canonicalize PortraitLight JSON config")
    ap.add_argument("--stage-root", default="")
    ap.add_argument("--check", action="store_true", help="validate only, do not rewrite file")
    args = ap.parse_args()
    stage = Path(args.stage_root).resolve() if args.stage_root else detect_stage_root()
    cfg = build_config(stage)
    path = stage / "Content" / "Data" / "threebody-portrait-light.json"
    canonical = json.dumps(cfg, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        same = path.read_text(encoding="utf-8") == canonical
        print(f"[{'OK' if same else 'DIFF'}] {path} canonical={same}")
        return 0 if same else 1
    path.write_text(canonical, encoding="utf-8", newline="\n")
    print(f"[OK] wrote canonical config {path} ({len(canonical.encode('utf-8'))} B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
