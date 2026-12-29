#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline verification suite for Stage/Characters/PortraitLight (no UE / no compile / no project writes).

Covers:
  * baseline/target/control hashes, exact 5-line minimal diff in ThreeBodyWorldDirector.cpp
  * new .inl static safety / Live Coding friendliness / no material, emissive, exposure or shadow tricks
  * JSON config canonical/validated, C++ defaults match JSON, parameter safety invariants
  * local UE 5.9 engine API evidence (lighting channels, shadowless/affect flags, console manager)
  * REAL screenshot luminance/clipping metrics (reference_metrics.json)
  * calibrated lighting budget simulation (lighting_budget.json)
  * unified patch replay in a sandbox temp git repo (inside Stage/Characters/PortraitLight)
  * installer dry-run/apply/idempotent/conflict/force/restore drill in a sandbox (inside Stage/Characters/PortraitLight)
  * Python syntax of all tools and embedded UE-Python snippets
Writes Docs/OFFLINE_REPORT.json (stage) and prints PASS/FAIL counts.
"""
from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

TARGET_REL = "Source/ThreeBody/ThreeBodyWorldDirector.cpp"
INL_REL = "Source/ThreeBody/ThreeBodyPortraitLight.inl"
CFG_REL = "Content/Data/threebody-portrait-light.json"
STAGE_TAG = "PortraitLight"
TOOL_FILES = [
    "build_portrait_light.py", "portrait_metrics.py", "analyze_screenshots.py",
    "simulate_lighting.py", "verify_portrait_light.py", "install_portrait_light.py",
    "review_portrait_light.py",
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_project_root() -> Path:
    for p in HERE.parents:
        if (p / "ThreeBody.uproject").exists():
            return p
    raise RuntimeError("cannot locate ThreeBody.uproject")


def find_stage_root(project: Path, override: str = "") -> Path:
    if override:
        return Path(override).resolve()
    for p in HERE.parents:
        if p.name == "Stage" and (p / "Characters" / STAGE_TAG).exists():
            return p / "Characters" / STAGE_TAG
    return project / "Stage" / "Characters" / STAGE_TAG


class Verifier:
    def __init__(self, project: Path, stage: Path, target_root: Path, skip_sandbox: bool) -> None:
        self.project = project
        self.stage = stage
        self.target_root = target_root
        self.skip_sandbox = skip_sandbox
        self.checks: List[Dict[str, Any]] = []
        self.meta: Dict[str, Any] = {"project": str(project), "stage": str(stage), "targetRoot": str(target_root)}

    def check(self, name: str, cond: bool, detail: Any = "") -> bool:
        self.checks.append({"name": name, "pass": bool(cond), "detail": detail})
        print(("[PASS] " if cond else "[FAIL] ") + name + ((" | " + str(detail)[:400]) if detail != "" and not cond else ""))
        return bool(cond)

    # ------------------------------------------------------------------ 1 baseline / diff
    def check_baseline_and_diff(self) -> None:
        base_manifest_path = self.stage / "Baseline/baseline_hashes.json"
        self.check("baseline hashes manifest exists", base_manifest_path.exists(), str(base_manifest_path))
        if not base_manifest_path.exists():
            return
        manifest = json.loads(base_manifest_path.read_text(encoding="utf-8"))
        files = manifest.get("files", {})
        base_target = self.stage / "Baseline" / TARGET_REL
        cand_target = self.stage / TARGET_REL
        self.check("stage baseline WorldDirector.cpp exists", base_target.exists())
        self.check("stage candidate WorldDirector.cpp exists", cand_target.exists())
        if not base_target.exists() or not cand_target.exists():
            return
        base_hash = sha256(base_target)
        cand_hash = sha256(cand_target)
        self.meta["baselineTargetSha256"] = base_hash
        self.meta["candidateTargetSha256"] = cand_hash
        self.check("baseline snapshot matches manifest hash",
                   files.get(TARGET_REL, {}).get("sha256") == base_hash, base_hash)
        # Real project target must be baseline (unmerged) or the installed candidate (merged).
        real_target = self.project / TARGET_REL
        if real_target.exists():
            h = sha256(real_target)
            self.check("real project WorldDirector.cpp is baseline or installed candidate",
                       h in (base_hash, cand_hash),
                       {"actual": h, "baseline": base_hash, "candidate": cand_hash})
        # Target root state: baseline (stage mode) or candidate (installed mode).
        tgt = self.target_root / TARGET_REL
        tgt_hash = sha256(tgt) if tgt.exists() else ""
        self.meta["targetState"] = "installed" if tgt_hash == cand_hash else ("baseline" if tgt_hash == base_hash else "unknown")
        self.check("target WorldDirector.cpp is baseline or installed candidate",
                   tgt_hash in (base_hash, cand_hash), {"targetSha": tgt_hash, "state": self.meta["targetState"]})
        if self.target_root != self.project:
            for rel in [INL_REL, CFG_REL] + [f"Tools/PortraitLight/{f}" for f in TOOL_FILES]:
                sp = self.stage / rel
                tp = self.target_root / rel
                if self.meta["targetState"] == "installed":
                    self.check(f"sandbox installed file matches stage: {rel}", tp.exists() and sha256(tp) == sha256(sp))
        # Controls (real project files) must be unchanged, except known separately verified updates.
        KNOWN_CONTROL_UPDATES = {
            # CLOTH_PASS01 fix (performance.disable_cloth false + truth.cloth_fix_reason); must stay at exact hash.
            "Content/Data/threebody-hero-next.json": "1962cbace9b9cbe93dbc002659781974fd576253028949b0b833006d80b59114",
        }
        controls_checked = 0
        controls_bad = []
        known_notes = []
        for rel, info in files.items():
            if rel == TARGET_REL:
                continue
            p = self.project / rel
            if p.exists():
                controls_checked += 1
                actual = sha256(p)
                if actual != info.get("sha256"):
                    if rel in KNOWN_CONTROL_UPDATES and actual == KNOWN_CONTROL_UPDATES[rel]:
                        known_notes.append(rel)
                    else:
                        controls_bad.append(rel)
        self.check("all control files unchanged (header/guard/follower/hero/config/ignore untouched; known cloth fix exact-hash allowed)",
                   not controls_bad and controls_checked >= 10,
                   {"checked": controls_checked, "changed": controls_bad, "knownUpdates": known_notes})

        # Exact minimal diff.
        b_bytes = base_target.read_bytes()
        c_bytes = cand_target.read_bytes()
        self.check("candidate keeps UTF-8 BOM and LF-only line endings",
                   c_bytes.startswith(b"\xef\xbb\xbf") and b"\r\n" not in c_bytes,
                   {"bom": c_bytes[:3] == b"\xef\xbb\xbf", "crlf": c_bytes.count(b"\r\n")})
        b_lines = b_bytes.decode("utf-8-sig").splitlines()
        c_lines = c_bytes.decode("utf-8-sig").splitlines()
        sm = difflib.SequenceMatcher(None, b_lines, c_lines)
        added: List[str] = []
        removed: List[str] = []
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag in ("replace", "delete"):
                removed.extend(b_lines[i1:i2])
            if tag in ("replace", "insert"):
                added.extend(c_lines[j1:j2])
        expected_added = [
            '#include "ThreeBodyPortraitLight.inl"',
            "\tThreeBodyPortraitLight::ResetDirector(this);",
            "\tThreeBodyPortraitLight::Build(this);",
            "\tThreeBodyPortraitLight::TagFigureRoot(Root, static_cast<int32>(Which));",
            "\tThreeBodyPortraitLight::Tick(this, Time, DeltaTime, FocusCm);",
        ]
        self.check("minimal diff: exactly 5 added lines, 0 removed, 0 replaced",
                   len(added) == 5 and len(removed) == 0 and sorted(added) == sorted(expected_added),
                   {"added": added, "removed": removed})
        # No header files changed/added.
        new_header_like = [p.name for p in (self.stage / "Source").rglob("*.h")] if (self.stage / "Source").exists() else []
        self.check("no header/reflection files added to stage", not new_header_like, new_header_like)

    # ------------------------------------------------------------------ 2 static safety of .inl
    def check_inl_static(self) -> None:
        installed = self.meta.get("targetState") == "installed"
        inl = (self.project / INL_REL) if installed else (self.stage / INL_REL)
        self.check(f"{'installed' if installed else 'staged'} .inl exists", inl.exists(), str(inl))
        if not inl.exists():
            return
        text = inl.read_text(encoding="utf-8")
        no_comments = "\n".join(ln.split("//", 1)[0] for ln in text.splitlines())
        self.meta["inlSha256"] = sha256(inl)
        self.meta["inlBytes"] = inl.stat().st_size
        flags = {
            "UCLASS": r"\bUCLASS\s*\(", "USTRUCT": r"\bUSTRUCT\s*\(", "UENUM": r"\bUENUM\s*\(",
            "UPROPERTY": r"\bUPROPERTY\s*\(", "UFUNCTION": r"\bUFUNCTION\s*\(", "GENERATED_BODY": r"\bGENERATED_BODY\s*\(",
        }
        for k, pat in flags.items():
            self.check(f"no {k} reflection in .inl", re.search(pat, no_comments) is None)
        forbidden = {
            "material override": r"\bSetMaterial\s*\(",
            "emissive": r"\bEmissive\b",
            "post process": r"\bPostProcess\w*",
            "auto exposure": r"\bAutoExposure\w*",
            "raw console exec": r"ExecuteConsoleCommand",
            "asset load": r"\bLoadObject\s*<|\bLoadClass\s*<|FObjectFinder",
            "strong object ptr": r"TStrongObjectPtr",
            "shadow enabled": r"SetCastShadows\s*\(\s*true",
            "extra shadow": r"SetCastVolumetricShadow\s*\(\s*true",
        }
        for name, pat in forbidden.items():
            self.check(f".inl forbidden API absent: {name}", re.search(pat, no_comments, re.S) is None)
        required_tokens = [
            "SetLightingChannels(true, true, false)",
            "SetLightingChannels(false, true, false)",
            "SetCastShadows(false)",
            "SetCastVolumetricShadow(false)",
            "SetAffectReflection(false)",
            "SetAffectGlobalIllumination(false)",
            "SetVolumetricScatteringIntensity(0.0f)",
            "SetIndirectLightingIntensity(0.0f)",
            "SetAtmosphereSunLight(false)",
            "SetDynamicShadowDistanceMovableLight(0.0f)",
            "FWorldDelegates::OnWorldCleanup.AddLambda",
            "RemoveAndCopyValue",
            "UnregisterConsoleObject",
            "FindConsoleVariable",
            "TWeakObjectPtr",
            "pl.PortraitLight.Enable",
            "ThreeBodyGuardPass01::IsPreviewActive",
            "PortraitLight_SkyWrap",
            "PortraitLight_GroundBounce",
            "PortraitLight_Reflector",
            "PL_BUILD", "PL_TAGGED", "PL_SKY", "PL_FOCUS", "PL_SUPPRESS", "PL_CVAR", "PL_ACTIVE", "PL_RELEASE",
        ]
        missing = [t for t in required_tokens if t not in text]
        self.check("all required safety/log/lighting tokens present in .inl", not missing, missing)
        # Static storage whitelist (avoid destructors / cross-PIE caches).
        static_lines = [ln.strip() for ln in no_comments.splitlines() if re.search(r"\bstatic\b", ln)]
        allowed_pat = [
            r"static TMap<TWeakObjectPtr<AThreeBodyWorldDirector>, TSharedPtr<FRuntime>>\* Map\s*=",
            r"static FDelegateHandle Handle;",
        ]
        bad_statics = [ln for ln in static_lines if not any(re.search(p, ln) for p in allowed_pat)]
        self.check("only whitelisted static locals (heap TMap pointer + delegate handle; no static ctors/destructors)",
                   not bad_statics, {"staticLines": static_lines, "bad": bad_statics})
        self.check("heap-backed RuntimeMap never destroyed at DLL unload", "new TMap<" in text and "RuntimeMap()" in text)
        # Check point/ambient configuration coverage.
        self.check("three lights configured movable/channel-1/shadowless",
                   "ConfigureDirectionalLight(SkyD" in text and "ConfigureDirectionalLight(BounceD" in text
                   and "ConfigurePointLight(Reflector" in text
                   and text.count("SetLightingChannels(false, true, false)") >= 2
                   and text.count("SetMobility(EComponentMobility::Movable)") >= 3)
        self.check("no manual Destroy of unrelated components; only own 3 light components destroyed on ResetDirector",
                   text.count("DestroyComponent()") >= 3 and "SkyComp->DestroyComponent" in text
                   and "BounceComp->DestroyComponent" in text and "Reflector->DestroyComponent" in text)
        self.check("camera-turn smoothing / focus crossfade present",
                   "AmbientFollowRate" in text and "LocalFollowRate" in text and "bReset" not in text
                   and "LocalFocusFadeRate" in text and "VInterpTo" in text)
        self.check("sun-facing fill attenuation present and smoothly followed",
                   "SunFacingMin" in text and "SunFacingAlignLow" in text and "SunFacingAlignHigh" in text
                   and "CurrentSunFacing" in text and "sun_facing_min" in text)
        self.check("fire response subtle & bounded in code", "FireBoostMax" in text and "FireWarmMix" in text and "IsFireLit" in text)

    # ------------------------------------------------------------------ 3 config + defaults
    def check_config(self) -> None:
        import build_portrait_light as bpl
        installed = self.meta.get("targetState") == "installed"
        root = self.project if installed else self.stage
        cfg_path = root / CFG_REL
        inl_path = root / INL_REL
        self.check(f"{'installed' if installed else 'staged'} JSON config exists", cfg_path.exists(), str(cfg_path))
        if not cfg_path.exists():
            return
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        self.meta["configSha256"] = sha256(cfg_path)
        try:
            bpl.validate_config(cfg)
            valid = True
            err = ""
        except Exception as exc:
            valid = False
            err = str(exc)
        self.check("JSON config passes schema/safety invariants", valid, err)
        built = bpl.build_config(root)
        canonical = json.dumps(built, ensure_ascii=False, indent=2) + "\n"
        self.check("JSON config is canonical/deterministic", cfg_path.read_text(encoding="utf-8") == canonical)
        # JSON <-> C++ defaults.
        inl_text = inl_path.read_text(encoding="utf-8")
        def cpp_float(field: str) -> Any:
            m = re.search(rf"float {re.escape(field)}\s*=\s*([-0-9.]+)f\s*;", inl_text)
            return float(m.group(1)) if m else None
        checks = [
            ("local", "offset_toward_camera_cm", "LocalTowardCameraCm"),
            ("local", "offset_right_cm", "LocalRightCm"),
            ("local", "offset_up_cm", "LocalUpCm"),
            ("local", "attenuation_radius_cm", "LocalRadiusCm"),
            ("local", "fade_start_cm", "LocalFadeStartCm"),
            ("local", "fade_end_cm", "LocalFadeEndCm"),
            ("local", "source_radius_cm", "LocalSourceRadiusCm"),
            ("local", "soft_source_radius_cm", "LocalSoftSourceRadiusCm"),
            ("local", "specular_scale", "LocalSpecularScale"),
            ("local", "position_follow_rate", "LocalFollowRate"),
            ("local", "teleport_snap_cm", "LocalSnapDistanceCm"),
            ("local", "focus_switch_fade_rate", "LocalFocusFadeRate"),
            ("local", "min_facing_dot", "LocalMinFacingDot"),
            ("local", "switch_off_intensity", "LocalSwitchOffIntensity"),
            ("local", "hero_priority_bias_cm", "HeroPriorityBiasCm"),
            ("ambient", "direction_follow_rate", "AmbientFollowRate"),
            ("ambient", "sky_toward_camera_weight", "SkyTowardCameraWeight"),
            ("ambient", "sky_up_weight", "SkyUpWeight"),
            ("ambient", "bounce_toward_camera_weight", "BounceTowardCameraWeight"),
            ("ambient", "bounce_down_weight", "BounceDownWeight"),
            ("ambient", "sky_specular_scale", "SkySpecularScale"),
            ("ambient", "bounce_specular_scale", "BounceSpecularScale"),
            ("ambient", "directional_source_angle_deg", "DirectionalSourceAngleDeg"),
            ("global", "intensity_fade_rate", "IntensityFadeRate"),
            ("global", "color_follow_rate", "ColorFollowRate"),
            ("sun_facing", "align_low", "SunFacingAlignLow"),
            ("sun_facing", "align_high", "SunFacingAlignHigh"),
            ("sun_facing", "follow_rate", "SunFacingFollowRate"),
            ("fire_response", "radius_cm", "FireBoostRadiusCm"),
            ("fire_response", "max_boost", "FireBoostMax"),
            ("fire_response", "warm_mix", "FireWarmMix"),
        ]
        mismatches = []
        for sec, jk, ck in checks:
            jv = float(cfg[sec][jk])
            cv = cpp_float(ck)
            if cv is None or abs(jv - cv) > 1e-4:
                mismatches.append({"json": f"{sec}.{jk}={jv}", "cpp": f"{ck}={cv}"})
        self.check("C++ default scalars match JSON config", not mismatches, mismatches)
        profiles = []
        sky_order = ["dusk", "night", "heat", "blue"]
        for idx, key in enumerate(sky_order):
            m = re.search(rf"SetProfile\(C\.Skies\[{idx}\],\s*([-0-9.f]+),\s*([-0-9.f]+),\s*([-0-9.f]+),\s*([-0-9.f]+),\s*"
                          r"FLinearColor\(([-0-9.f]+),\s*([-0-9.f]+),\s*([-0-9.f]+),\s*1\.0f\),\s*"
                          r"FLinearColor\(([-0-9.f]+),\s*([-0-9.f]+),\s*([-0-9.f]+),\s*1\.0f\),\s*"
                          r"FLinearColor\(([-0-9.f]+),\s*([-0-9.f]+),\s*([-0-9.f]+),\s*1\.0f\)\)", inl_text)
            if not m:
                profiles.append({"sky": key, "error": "SetProfile not parsed"})
                continue
            v = [float(x.rstrip("f")) for x in m.groups()]
            js = cfg["skies"][key]
            exp = [js["ambient_sky"], js["ambient_bounce"], js["local_intensity"], js["sun_facing_min"]] + js["sky_color"] + js["bounce_color"] + js["local_color"]
            if any(abs(a - float(b)) > 1e-4 for a, b in zip(v, exp)):
                profiles.append({"sky": key, "cpp": v, "json": exp})
        self.check("C++ four sky profile defaults match JSON", not profiles, profiles)
        servers = [l for l in inl_text.splitlines() if "console_variable" in l]
        self.check("CVar name/default documented and implemented", cfg["global"]["console_variable"] == "pl.PortraitLight.Enable" and cfg["global"]["console_variable_default"] == 1)

    # ------------------------------------------------------------------ 4 engine API evidence
    def check_engine_evidence(self) -> None:
        eng = Path(os.environ.get("UE_ENGINE_ROOT", r"E:\DevTools\UE_5.9"))
        files = {
            "lighting_channels_prim": (eng / "Engine/Source/Runtime/Engine/Classes/Components/PrimitiveComponent.h", "SetLightingChannels"),
            "lighting_channels_light": (eng / "Engine/Source/Runtime/Engine/Classes/Components/LightComponent.h", "SetLightingChannels"),
            "deferred_channel_branch": (eng / "Engine/Shaders/Private/DeferredLightPixelShaders.usf", "GetLightingChannelMask"),
            "deferred_channel_branch2": (eng / "Engine/Shaders/Private/DeferredLightPixelShaders.usf", "LightingChannelMask"),
            "point_source_radius": (eng / "Engine/Source/Runtime/Engine/Classes/Components/PointLightComponent.h", "SetSourceRadius"),
            "point_soft_radius": (eng / "Engine/Source/Runtime/Engine/Classes/Components/PointLightComponent.h", "SetSoftSourceRadius"),
            "directional_shadow_off": (eng / "Engine/Source/Runtime/Engine/Classes/Components/DirectionalLightComponent.h", "SetAtmosphereSunLight"),
            "light_affects_reflection": (eng / "Engine/Source/Runtime/Engine/Classes/Components/LightComponentBase.h", "SetAffectReflection"),
            "light_affects_gi": (eng / "Engine/Source/Runtime/Engine/Classes/Components/LightComponentBase.h", "SetAffectGlobalIllumination"),
            "console_manager": (eng / "Engine/Source/Runtime/Core/Public/HAL/IConsoleManager.h", "UnregisterConsoleObject"),
        }
        missing = []
        present = 0
        for name, (path, token) in files.items():
            if path.exists() and token in path.read_text(encoding="utf-8", errors="replace"):
                present += 1
            else:
                missing.append({"name": name, "path": str(path), "token": token})
        if eng.exists():
            self.check("UE 5.9 local source confirms lighting channels + light flags + console lifecycle APIs",
                       not missing, {"present": present, "missing": missing})
        else:
            self.check("UE engine root optional check (missing engine, skipped)", True, str(eng))
        self.meta["engineEvidence"] = {"root": str(eng), "present": present, "missing": missing}
        # Also verify project renderer settings prove why fill is needed (no Lumen, no auto exposure, no VSM).
        ini = (self.project / "Config/DefaultEngine.ini").read_text(encoding="utf-8-sig")
        for token in ("r.DynamicGlobalIlluminationMethod=0", "r.ReflectionMethod=0", "r.DefaultFeature.AutoExposure=False", "r.Shadow.Virtual.Enable=0"):
            self.check(f"renderer baseline still {token}", token in ini)

    # ------------------------------------------------------------------ 5 real metrics + simulation
    def check_evidence(self) -> None:
        import analyze_screenshots as asp
        import simulate_lighting as sim
        ref = asp.analyze_reference(self.project, self.stage)
        ref["passed"] = sum(1 for c in ref["checks"] if c["pass"])
        ref["failed"] = sum(1 for c in ref["checks"] if not c["pass"])
        ref["ok"] = ref["failed"] == 0 and ref["passed"] > 0
        ref_path = self.stage / "Docs/evidence/reference_metrics.json"
        ref_path.parent.mkdir(parents=True, exist_ok=True)
        ref_path.write_text(json.dumps(ref, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self.check("real baseline screenshots: reference metrics expected-pass checks", ref["ok"],
                   {"passed": ref["passed"], "failed": ref["failed"]})
        by_id = {img["id"]: img for img in ref["images"] if img.get("exists")}
        def stat(img_id: str, roi: str, key: str) -> float:
            return float(by_id[img_id]["rois"][roi][key])
        self.check("real evidence: hero backlit torso near-black (p50<=8, >=45% pixels <=4)",
                   stat("hero_02_backlit", "torso_clothes", "luma_p50") <= 8.0
                   and stat("hero_02_backlit", "torso_clothes", "frac_le_4") >= 0.45,
                   {"p50": stat("hero_02_backlit", "torso_clothes", "luma_p50"), "frac_le_4": stat("hero_02_backlit", "torso_clothes", "frac_le_4")})
        self.check("real evidence: Bo shadow-half face near-black vs lit-half healthy",
                   stat("bo_08_closeup_upper", "face_shadow", "luma_p50") <= 6.0
                   and stat("bo_08_closeup_upper", "face_shadow", "frac_le_4") >= 0.60
                   and stat("bo_08_closeup_upper", "face_lit", "luma_p50") >= 90.0,
                   {"shadow_p50": stat("bo_08_closeup_upper", "face_shadow", "luma_p50"),
                    "shadow_lo4": stat("bo_08_closeup_upper", "face_shadow", "frac_le_4"),
                    "lit_p50": stat("bo_08_closeup_upper", "face_lit", "luma_p50")})
        self.check("real evidence: guard baseline face dark; diagnostic key control readable",
                   stat("guard_diag_exp00_baseline", "face", "luma_p50") <= 15.0
                   and stat("guard_diag_exp01_key_control", "face", "luma_p50") >= 90.0
                   and stat("guard_diag_exp01_key_control", "face", "frac_ge_245") <= 0.005,
                   {"baseline_p50": stat("guard_diag_exp00_baseline", "face", "luma_p50"),
                    "key_p50": stat("guard_diag_exp01_key_control", "face", "luma_p50")})
        self.check("real evidence: night ending hero dark while ground remains visible",
                   stat("night_12_ending", "hero_back", "luma_p50") <= 20.0
                   and stat("night_12_ending", "hero_back", "frac_le_4") >= 0.20
                   and stat("night_12_ending", "ground_mid", "luma_p50") >= 35.0,
                   {"hero_p50": stat("night_12_ending", "hero_back", "luma_p50"), "ground_p50": stat("night_12_ending", "ground_mid", "luma_p50")})
        self.meta["referenceMetrics"] = {"passed": ref["passed"], "failed": ref["failed"], "images": list(by_id.keys()), "path": str(ref_path)}

        budget = sim.run(self.project, self.stage)
        bpath = self.stage / "Docs/evidence/lighting_budget.json"
        bpath.write_text(json.dumps(budget, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self.check("lighting budget simulation all checks pass", budget["ok"], {"passed": budget["passed"], "failed": budget["failed"]})
        backlit = {k: budget["skies"][k]["backlit_camera"]["surface_normals_evaluated"]["front"]["total_est_srgb"] for k in ("dusk", "night", "heat", "blue")}
        self.meta["predictedBacklitSrgb"] = backlit
        self.meta["nightCampfireSrgb"] = budget["night_campfire"]["total_est_srgb"]
        self.check("predicted backlit readability across all four skies",
                   all(v["skin_srgb"] >= 38.0 and v["cloth_srgb"] >= 16.0 and v["hair_srgb"] >= 8.0 for v in backlit.values()), backlit)
        self.check("predicted night stays moodier than dusk and below clip",
                   backlit["night"]["skin_srgb"] < backlit["dusk"]["skin_srgb"] and all(v["skin_srgb"] <= 120.0 for v in backlit.values()),
                   {"dusk": backlit["dusk"]["skin_srgb"], "night": backlit["night"]["skin_srgb"]})
        self.check("predicted campfire night readable", budget["night_campfire"]["total_est_srgb"]["skin_srgb"] >= 38.0,
                   budget["night_campfire"]["total_est_srgb"])

    # ------------------------------------------------------------------ 6 patches + replay
    def check_patches(self) -> None:
        patches = sorted((self.stage / "Patches").glob("*.patch")) if (self.stage / "Patches").exists() else []
        self.check("unified patches exist (>=2)", len(patches) >= 2, [p.name for p in patches])
        if not patches:
            return
        git = shutil.which("git")
        self.check("git executable available for patch replay", git is not None, git)
        if not git:
            return
        def git_apply(repo: Path, args: List[str]) -> subprocess.CompletedProcess:
            return subprocess.run([git, "-c", "core.autocrlf=false", "-C", str(repo)] + args,
                                  capture_output=True, text=True, encoding="utf-8", errors="replace")
        # read-only check against real project for patch01 (only if target still baseline)
        p01 = next((p for p in patches if "WorldDirector" in p.name), None)
        if p01 and self.meta.get("targetState") == "baseline":
            r = subprocess.run([git, "-c", "core.autocrlf=false", "-C", str(self.project), "apply", "--check", str(p01)], capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.check("patch 01 passes git apply --check on real project (read-only)", r.returncode == 0, r.stderr.strip()[:400])
        if self.skip_sandbox:
            return
        sandbox = self.stage / "Sandbox"
        sandbox.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix="patch_replay_", dir=str(sandbox)))
        try:
            repo = tmp / "repo"
            repo.mkdir()
            subprocess.run([git, "-C", str(repo), "init", "-q"], check=True)
            # apply patch01 to baseline copy
            if p01:
                dst = repo / TARGET_REL
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(self.stage / "Baseline" / TARGET_REL, dst)
                r = git_apply(repo, ["apply", "--check", str(p01)])
                self.check("sandbox: patch 01 git apply --check passes", r.returncode == 0, r.stderr.strip()[:300])
                if r.returncode == 0:
                    r2 = git_apply(repo, ["apply", str(p01)])
                    self.check("sandbox: patch 01 replays WorldDirector.cpp byte-exactly",
                               r2.returncode == 0 and sha256(dst) == sha256(self.stage / TARGET_REL),
                               r2.stderr.strip()[:300])
            # apply patch02 (new files)
            p02 = next((p for p in patches if "new_files" in p.name), None)
            if p02:
                r = git_apply(repo, ["apply", "--check", str(p02)])
                self.check("sandbox: patch 02 new-files git apply --check passes", r.returncode == 0, r.stderr.strip()[:300])
                if r.returncode == 0:
                    r2 = git_apply(repo, ["apply", str(p02)])
                    mism = []
                    for rel in [INL_REL, CFG_REL] + [f"Tools/PortraitLight/{f}" for f in TOOL_FILES]:
                        tp = repo / rel
                        if not tp.exists() or sha256(tp) != sha256(self.stage / rel):
                            mism.append(rel)
                    # old patch files present in stage? patch 02 may contain all tools listed; verify those present
                    self.check("sandbox: patch 02 replays new runtime/config/tools byte-exactly",
                               r2.returncode == 0 and not mism, {"stderr": r2.stderr.strip()[:200], "mismatch": mism})
            # patch03 docs optional
            p03 = next((p for p in patches if "docs" in p.name), None)
            if p03:
                r = git_apply(repo, ["apply", "--check", str(p03)])
                self.check("sandbox: optional docs patch git apply --check passes", r.returncode == 0, r.stderr.strip()[:300])
                if r.returncode == 0:
                    r2 = git_apply(repo, ["apply", str(p03)])
                    dp = repo / "docs/UE5/PORTRAIT_LIGHT.md"
                    self.check("sandbox: docs patch replays byte-exactly", r2.returncode == 0 and dp.exists() and sha256(dp) == sha256(self.stage / "Docs/PORTRAIT_LIGHT.md"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            try:
                if sandbox.is_dir() and not any(sandbox.iterdir()):
                    sandbox.rmdir()
            except Exception:
                pass

    # ------------------------------------------------------------------ 7 installer sandbox
    def check_installer(self) -> None:
        if self.skip_sandbox:
            return
        installer = self.stage / "Tools/PortraitLight/install_portrait_light.py"
        self.check("installer script exists", installer.exists())
        if not installer.exists():
            return
        sandbox_root = self.stage / "Sandbox"
        sandbox_root.mkdir(parents=True, exist_ok=True)
        sb = Path(tempfile.mkdtemp(prefix="installer_", dir=str(sandbox_root)))
        proj = sb / "proj"
        (proj / "Source/ThreeBody").mkdir(parents=True)
        (proj / "ThreeBody.uproject").write_text((self.project / "ThreeBody.uproject").read_text(encoding="utf-8"), encoding="utf-8")
        base_target = self.stage / "Baseline" / TARGET_REL
        shutil.copyfile(base_target, proj / TARGET_REL)
        backups = sb / "Backups"
        base_cmd = [sys.executable, str(installer), "--project-root", str(proj), "--stage-root", str(self.stage), "--backup-dir", str(backups)]
        def run(args: List[str]) -> subprocess.CompletedProcess:
            return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
        try:
            # dry-run writes nothing
            r = run(base_cmd + ["--dry-run"])
            self.check("installer dry-run exit 0 and writes nothing",
                       r.returncode == 0 and not backups.exists() and not (proj / INL_REL).exists(),
                       {"rc": r.returncode, "out": r.stdout[-300:], "err": r.stderr[-200:]})
            # apply
            r = run(base_cmd + ["--apply"])
            applied_ok = (r.returncode == 0 and sha256(proj / TARGET_REL) == sha256(self.stage / TARGET_REL)
                          and all((proj / rel).exists() and sha256(proj / rel) == sha256(self.stage / rel)
                                  for rel in [INL_REL, CFG_REL] + [f"Tools/PortraitLight/{f}" for f in TOOL_FILES]))
            self.check("installer apply copies candidate/runtime/config/tools byte-exactly", applied_ok,
                       {"rc": r.returncode, "out": r.stdout[-400:], "err": r.stderr[-300:]})
            manifest_dirs = sorted(backups.iterdir()) if backups.exists() else []
            self.check("installer created timestamped backup manifest + baseline backup",
                       len(manifest_dirs) == 1 and (manifest_dirs[0] / "install_manifest.json").exists()
                       and sha256(manifest_dirs[0] / "files" / TARGET_REL) == sha256(base_target), [d.name for d in manifest_dirs])
            # idempotent
            r = run(base_cmd + ["--apply"])
            self.check("installer re-apply is idempotent (already installed, no new backup)",
                       r.returncode == 0 and "already installed" in r.stdout and len(list(backups.iterdir())) == 1,
                       {"rc": r.returncode, "out": r.stdout[-200:]})
            # conflict refusal
            proj_target = proj / TARGET_REL
            saved = proj_target.read_bytes()
            proj_target.write_bytes(saved + b"\n// sandbox conflict marker\n")
            r = run(base_cmd + ["--apply"])
            self.check("installer refuses conflicting target (exit 3) without overwriting",
                       r.returncode == 3 and proj_target.read_bytes().endswith(b"// sandbox conflict marker\n"),
                       {"rc": r.returncode, "err": r.stderr[-200:]})
            # --force backs up conflict then overwrites
            r = run(base_cmd + ["--apply", "--force"])
            forced_dirs = sorted(backups.iterdir()) if backups.exists() else []
            self.check("installer --force backs up conflict and installs candidate",
                       r.returncode == 0 and sha256(proj_target) == sha256(self.stage / TARGET_REL) and len(forced_dirs) == 2,
                       {"rc": r.returncode, "dirs": [d.name for d in forced_dirs], "err": r.stderr[-300:]})
            # restore original baseline backup
            first_backup = manifest_dirs[0]
            r = run([sys.executable, str(installer), "--project-root", str(proj), "--restore-backup", str(first_backup)])
            restored_ok = (r.returncode == 0 and sha256(proj_target) == sha256(base_target)
                           and not (proj / INL_REL).exists() and not (proj / CFG_REL).exists()
                           and not (proj / "Tools/PortraitLight").exists())
            self.check("installer restore-backup restores baseline byte-exactly and removes new files/dirs",
                       restored_ok, {"rc": r.returncode, "out": r.stdout[-300:], "err": r.stderr[-300:]})
            # restore forced backup too (contains conflict marker before overwrite) and verify clean
            r2 = run([sys.executable, str(installer), "--project-root", str(proj), "--restore-backup", str(forced_dirs[-1])])
            self.check("installer restore of forced backup restores pre-force content",
                       r2.returncode == 0 and proj_target.read_bytes().endswith(b"// sandbox conflict marker\n"),
                       {"rc": r2.returncode, "err": r2.stderr[-200:]})
        finally:
            shutil.rmtree(sb, ignore_errors=True)
            try:
                if sandbox_root.is_dir() and not any(sandbox_root.iterdir()):
                    sandbox_root.rmdir()
            except Exception:
                pass

    # ------------------------------------------------------------------ 8 syntax
    def check_tool_syntax(self) -> None:
        installed = self.meta.get("targetState") == "installed"
        tool_dir = (self.project / "Tools/PortraitLight") if installed else (self.stage / "Tools/PortraitLight")
        bad = []
        parsed = 0
        for name in TOOL_FILES:
            p = tool_dir / name
            if not p.exists():
                bad.append(f"missing {name}")
                continue
            try:
                ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
                parsed += 1
            except Exception as exc:
                bad.append(f"{name}: {exc}")
        self.check("all 7 tool files parse as valid Python syntax", not bad and parsed == len(TOOL_FILES), {"parsed": parsed, "bad": bad})
        # Compile embedded UE python snippets inside review_portrait_light.py
        rv = tool_dir / "review_portrait_light.py"
        if rv.exists():
            src = rv.read_text(encoding="utf-8")
            blocks = re.findall(r"_([A-Z_]+)\s*=\s*r'''\n(.*?)\n'''", src, re.S)
            errs = []
            for name, code in blocks:
                try:
                    compile(code, f"embedded_{name}", "exec")
                except Exception as exc:
                    errs.append(f"{name}: {exc}")
            self.check("embedded UE-Python snippets in review tool compile", not errs and len(blocks) >= 6, {"blocks": len(blocks), "errors": errs})
            for placeholder in ("__DETAILED__", "__ARGS__", "__FALLBACK__", "__VAL__"):
                self.check(f"review tool placeholder {placeholder} wired", placeholder in src)
        # Build/verify helper imports executable (no side effects on project).
        import portrait_metrics as pm
        import analyze_screenshots as asp
        import simulate_lighting as sim
        self.check("tool modules import cleanly", all(m is not None for m in (pm, asp, sim)))

    # ------------------------------------------------------------------ 8 review-threshold logic unit tests
    def check_review_logic(self) -> None:
        import portrait_metrics as pm
        installed = self.meta.get("targetState") == "installed"
        cfg_path = (self.project if installed else self.stage) / CFG_REL
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        thr = cfg["review"]["thresholds"]

        def fake(charB, lift, face=None, clothes=None, ground=0.0, tint=(0.30, 0.32, 0.34), frame=1.0, A_p50=None,
                 dark_frac=0.6, ge245=0.0, p90=120.0, A_le4=0.35, B_le4=0.1):
            a = {
                "ok": True, "changed_pixels": 5000,
                "character": {
                    "A_luma_p50": charB - lift if A_p50 is None else A_p50, "B_luma_p50": charB, "B_luma_p90": p90,
                    "B_frac_ge_245": ge245, "B_frac_ge_250": 0.0, "A_frac_le_4": A_le4, "B_frac_le_4": B_le4,
                    "A_frac_le_8": 0.6, "dark_to_readable_frac": dark_frac, "median_lift": lift,
                    "added_tint": {"r_over_g": tint[0] / tint[1], "r_over_b": tint[0] / tint[2], "rgb": [30, 32, 34]},
                },
                "ground": {"median_delta": ground, "p95_abs_delta": abs(ground) * 2, "A_luma_p50": 180.0,
                           "B_luma_p50": 180.0, "A_frac_ge_245": 0.0, "B_frac_ge_245": 0.0},
                "world_dark": {"median_delta": 0.2, "p95_abs_delta": 0.5},
                "frame": {"mean_luma_A": 100.0, "mean_luma_B": 101.0, "mean_delta": frame, "median_delta": 0.2, "p95_abs_delta": 2.0},
            }
            if face:
                a["face"] = {"A": {"pixels": 3000, "luma_p50": face[0], "luma_p90": face[0] + 60, "frac_ge_245": 0.0},
                             "B": {"pixels": 3000, "luma_p50": face[1], "luma_p90": face[1] + 60, "frac_ge_245": 0.0}}
            if clothes:
                a["clothes"] = {"A": {"pixels": 8000, "luma_p50": clothes[0], "frac_ge_245": 0.0},
                                "B": {"pixels": 8000, "luma_p50": clothes[1], "frac_ge_245": 0.0}}
            return a

        positive = [
            ("dusk_backlit", "day", dict(charB=45, lift=37, face=(15, 70), clothes=(5, 32))),
            ("dusk_sunlit", "sunlit", dict(charB=70, lift=8, A_p50=62, face=(130, 140), clothes=(70, 78), dark_frac=0.0, A_le4=0.01, B_le4=0.005)),
            ("night_backlit", "night", dict(charB=24, lift=21, face=(10, 46), clothes=(2, 18.5), frame=1.5)),
            ("night_campfire", "fire", dict(charB=26, lift=22, frame=2.5, ground=3.0, dark_frac=0.48)),
            ("heat_backlit", "day", dict(charB=43, lift=40, face=(17, 66), clothes=(6, 29))),
            ("blue_backlit", "day", dict(charB=30, lift=27, face=(12, 55), clothes=(4, 23))),
            ("dusk_guards", "portal", dict(charB=40, lift=30)),
            ("night_guards", "night", dict(charB=18, lift=16, frame=0.8, dark_frac=0.5)),
        ]
        bad_positive = []
        for name, kind, kw in positive:
            checks = pm.evaluate_ab_checks(name, kind, fake(**kw), thr)
            if any(not c["pass"] for c in checks):
                bad_positive.append({"scenario": name, "failed": [c["name"] for c in checks if not c["pass"]]})
        self.check("review threshold logic accepts predicted realistic A/B profiles (8 scenarios)", not bad_positive, bad_positive)
        negatives = [
            ("red_tint", "day", dict(charB=45, lift=37, tint=(0.5, 0.25, 0.25))),
            ("ground_wash", "day", dict(charB=45, lift=37, ground=12.0)),
            ("night_washed", "night", dict(charB=45, lift=37, frame=9.0)),
            ("highlight_clip", "day", dict(charB=45, lift=37, ge245=0.05)),
            ("still_black", "day", dict(charB=16, lift=8, face=(4, 16), clothes=(2, 8), dark_frac=0.1)),
        ]
        missed = []
        for name, kind, kw in negatives:
            checks = pm.evaluate_ab_checks(name, kind, fake(**kw), thr)
            if all(c["pass"] for c in checks):
                missed.append(name)
        self.check("review threshold logic rejects red tint / ground wash / washed night / highlight clip / still-black", not missed, missed)
        self.meta["reviewThresholdLogic"] = {"positiveScenarios": len(positive), "negativeCases": len(negatives)}

    # ------------------------------------------------------------------ run
    def run(self) -> int:
        self.check_baseline_and_diff()
        self.check_inl_static()
        self.check_config()
        self.check_engine_evidence()
        self.check_evidence()
        self.check_patches()
        self.check_installer()
        self.check_tool_syntax()
        self.check_review_logic()
        failed = [c for c in self.checks if not c["pass"]]
        report = {
            "action": "portrait_light_offline_verification",
            "timestamp": __import__("time").strftime("%Y-%m-%dT%H:%M:%S", __import__("time").localtime()),
            "scope": "offline only: no UE start/compile/PIE/MCP/system changes; project Source/Content/Script/Config/Tools untouched",
            "meta": self.meta,
            "passed": len(self.checks) - len(failed),
            "failed": len(failed),
            "result": "PASS" if not failed else "FAIL",
            "checks": self.checks,
        }
        out = self.stage / "Docs/OFFLINE_REPORT.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"RESULT: {report['result']} passed={report['passed']} failed={report['failed']} -> {out}")
        return 0 if not failed else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Offline verification for PortraitLight stage package")
    ap.add_argument("--project-root", default="", help="real evidence/source project root (default: auto)")
    ap.add_argument("--stage-root", default="", help="stage root (default: Stage/Characters/PortraitLight)")
    ap.add_argument("--target-root", default="", help="install target root to check (default: project root; sandbox tests pass sandbox)")
    ap.add_argument("--skip-sandbox", action="store_true", help="skip patch-replay / installer sandbox drills")
    args = ap.parse_args()
    project = Path(args.project_root).resolve() if args.project_root else find_project_root()
    stage = find_stage_root(project, args.stage_root)
    target_root = Path(args.target_root).resolve() if args.target_root else project
    v = Verifier(project, stage, target_root, args.skip_sandbox)
    return v.run()


if __name__ == "__main__":
    raise SystemExit(main())
