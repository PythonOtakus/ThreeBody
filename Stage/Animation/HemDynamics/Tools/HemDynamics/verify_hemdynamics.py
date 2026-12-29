#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline verifier for Stage/Animation/HemDynamics.

Reads real project assets and existing LocomotionQA evidence read-only. Writes only:
  Stage/Animation/HemDynamics/Docs/OFFLINE_EVIDENCE.json
  Stage/Animation/HemDynamics/Docs/OFFLINE_REPORT.json
and a transient sandbox inside Stage/Animation/HemDynamics (removed before exit).

Never launches/operates Unreal Editor/PIE, never uses UE MCP, never compiles, never edits Source/Content/Tools/Config.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional, Tuple

sys.dont_write_bytecode = True

SCRIPT = pathlib.Path(__file__).resolve()
STAGE_ROOT = SCRIPT.parents[2]  # Stage/Animation/HemDynamics/Tools/HemDynamics/verify_hemdynamics.py -> Stage/Animation/HemDynamics
PROJECT_ROOT = next((p for p in SCRIPT.parents if (p / "ThreeBody.uproject").exists()), SCRIPT.parents[5])
DOCS = STAGE_ROOT / "Docs"
MOD_REL = "Source/ThreeBody/ThreeBodyHemDynamics.inl"
JSON_REL = "Content/Data/threebody-hem-dynamics.json"
SRC_REL = "Source/ThreeBody/ThreeBodyHeroGuardPass.inl"

CHECKS: List[Dict[str, Any]] = []


def check(name: str, cond: bool, detail: Any = "") -> bool:
    ok = bool(cond)
    CHECKS.append({"name": name, "pass": ok, "detail": detail})
    print(("[PASS] " if ok else "[FAIL] ") + name + ((" | " + json.dumps(detail, ensure_ascii=False)[:240]) if detail != "" else ""))
    return ok


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: pathlib.Path) -> str:
    return sha256_bytes(p.read_bytes())


def read_json(p: pathlib.Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8-sig"))


def strip_cpp(text: str) -> str:
    """Replace comments and string/char literals with spaces (preserve newlines/length)."""
    out = list(text)
    i = 0
    n = len(text)
    state = "code"
    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if state == "code":
            if c == "/" and nxt == "/":
                state = "line"; out[i] = out[i + 1] = " "; i += 2; continue
            if c == "/" and nxt == "*":
                state = "block"; out[i] = out[i + 1] = " "; i += 2; continue
            if c == '"':
                state = "str"; out[i] = " "; i += 1; continue
            if c == "'":
                state = "char"; out[i] = " "; i += 1; continue
            i += 1
        elif state == "line":
            if c == "\n": state = "code"
            else: out[i] = " "
            i += 1
        elif state == "block":
            if c == "*" and nxt == "/": out[i] = out[i + 1] = " "; i += 2; state = "code"
            else:
                if c != "\n": out[i] = " "
                i += 1
        elif state in ("str", "char"):
            q = '"' if state == "str" else "'"
            if c == "\\" and i + 1 < n:
                if c != "\n": out[i] = " "
                if text[i + 1] != "\n": out[i + 1] = " "
                i += 2; continue
            if c == q:
                out[i] = " "; state = "code"; i += 1; continue
            if c != "\n": out[i] = " "
            i += 1
    return "".join(out)


def load_uasset_cloth():
    mod_path = PROJECT_ROOT / "Tools" / "SkirtAudit" / "uasset_cloth.py"
    spec = importlib.util.spec_from_file_location("uasset_cloth", mod_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    t_start = time.time()
    DOCS.mkdir(parents=True, exist_ok=True)
    evidence: Dict[str, Any] = {"schema": 1, "pass": "HEM_DYNAMICS", "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

    # ------------------------------------------------------------------ 1) baseline/control hashes
    baseline_path = STAGE_ROOT / "Baseline" / "control_hashes.json"
    baseline_ok = baseline_path.exists()
    check("Baseline/control_hashes.json exists", baseline_ok, str(baseline_path))
    control_results: Dict[str, Any] = {}
    if baseline_ok:
        bdoc = read_json(baseline_path)
        for rel, meta in (bdoc.get("files") or {}).items():
            p = PROJECT_ROOT / rel
            exists = p.exists()
            digest = sha256_file(p) if exists else None
            ok = exists and digest == meta.get("sha256")
            control_results[rel] = {"ok": ok, "sha256": digest, "expected": meta.get("sha256"), "bytes": p.stat().st_size if exists else None}
        bad = [k for k, v in control_results.items() if not v["ok"]]
        check("Control files outside Stage/Animation/HemDynamics unchanged vs baseline", len(bad) == 0, {"files": len(control_results), "changed": bad})
        # ensure our target source still matches baseline before patch check (patch applies to current tree)
        check("ThreeBodyHeroGuardPass.inl matches baseline (patch applies to current tree)", control_results.get(SRC_REL, {}).get("ok") is True,
              control_results.get(SRC_REL))
    evidence["control_hashes"] = control_results

    # ------------------------------------------------------------------ 2) required stage files
    required = [
        STAGE_ROOT / MOD_REL,
        STAGE_ROOT / JSON_REL,
        STAGE_ROOT / "Patches" / "01_hemdynamics_core.patch",
        STAGE_ROOT / "Patches" / "02_hemdynamics_diag_optional.patch",
        STAGE_ROOT / "Tools" / "HemDynamics" / "hemdynamics_rt.py",
        STAGE_ROOT / "Tools" / "HemDynamics" / "hem_diag.py",
        STAGE_ROOT / "Tools" / "HemDynamics" / "install_hemdynamics.py",
    ]
    missing = [str(p.relative_to(STAGE_ROOT)) for p in required if not p.exists()]
    check("Required stage deliverables exist", len(missing) == 0, {"missing": missing})

    # ------------------------------------------------------------------ 3) sidecar JSON schema/preset checks
    cfg: Dict[str, Any] = {}
    cfg_ok = False
    if (STAGE_ROOT / JSON_REL).exists():
        try:
            cfg = read_json(STAGE_ROOT / JSON_REL)
            cfg_ok = True
        except Exception as exc:
            check("Sidecar JSON parses", False, str(exc))
    check("Sidecar JSON parses & pass=HEM_DYNAMICS schema=1", cfg_ok and cfg.get("pass") == "HEM_DYNAMICS" and cfg.get("schema") == 1)
    presets = cfg.get("presets") or {}
    check("Sidecar presets cover asset_default/minimal/balanced/fast/robust", all(k in presets for k in ("asset_default", "minimal", "balanced", "fast", "robust")), sorted(presets.keys()))
    check("Sidecar default preset is balanced & diagnostics disabled", cfg.get("preset") == "balanced" and (cfg.get("diagnostics") or {}).get("enable") is False, {"preset": cfg.get("preset"), "diagnostics": cfg.get("diagnostics")})

    bal = presets.get("balanced") or {}
    bal_wind = bal.get("wind") or {}
    bal_damp = bal.get("damping") or {}
    bal_solver = bal.get("solver") or {}
    bal_ok = (
        bal_wind.get("drag") == [0.0, 0.0]
        and bal_wind.get("lift") == [0.0, 0.0]
        and bal_wind.get("outer_drag") == [0.0, 0.0]
        and bal_wind.get("outer_lift") == [0.0, 0.0]
        and abs(float(bal_wind.get("air_density_kg_m3", 0.0)) - 1.225) < 1e-9
        and bal_wind.get("wind_velocity_cm_s") == [0.0, 0.0, 0.0]
        and abs(float(bal_damp.get("coefficient", -1)) - 0.12) < 1e-9
        and abs(float(bal_damp.get("local_coefficient", -1)) - 0.0) < 1e-9
        and bal_solver == {"iterations": 1}
        and all(k not in bal for k in ("collision", "anim_drive", "velocity_scale", "gravity", "velocity_clamps"))
    )
    check("balanced preset equals validated wind0 + damping 0.12 + iterations 1 (no unvalidated extras)", bal_ok, {"wind": bal_wind, "damping": bal_damp, "solver": bal_solver})
    check("asset_default preset has no tuning sections", all(k not in (presets.get("asset_default") or {}) for k in ("wind", "damping", "solver", "collision", "anim_drive", "velocity_scale", "gravity")))
    minp = presets.get("minimal") or {}
    check("minimal preset only zeroes wind (no damping/solver/collision)", (minp.get("wind") or {}).get("drag") == [0.0, 0.0] and (minp.get("wind") or {}).get("lift") == [0.0, 0.0] and all(k not in minp for k in ("damping", "solver", "collision", "anim_drive")))
    fast = presets.get("fast") or {}
    check("fast preset = balanced + collision use_ccd=false", (fast.get("collision") or {}).get("use_ccd") is False and (fast.get("collision") or {}).get("thickness") == 3.0 and (fast.get("solver") or {}) == {"iterations": 1} and "observed_same_session_needs_fresh_pie" in str(fast.get("status")))
    rob = presets.get("robust") or {}
    check("robust candidate has substeps=2, thickness=4.5, friction=0.12, anim stiffness [0.55,1.0], marked unvalidated",
          (rob.get("solver") or {}).get("substeps") == 2 and (rob.get("solver") or {}).get("iterations") == 1
          and (rob.get("collision") or {}).get("thickness") == 4.5 and abs(float((rob.get("collision") or {}).get("friction", -1)) - 0.12) < 1e-9
          and (rob.get("anim_drive") or {}).get("stiffness") == [0.55, 1.0]
          and "candidate_unvalidated" in str(rob.get("status")))

    # numeric range checks matching module clamps
    def range_check() -> List[str]:
        errs: List[str] = []
        for pname, p in presets.items():
            if not isinstance(p, dict): continue
            def rng(sec: str, key: str, lo: float, hi: float):
                s = p.get(sec)
                if isinstance(s, dict) and key in s:
                    v = s[key]
                    try:
                        fv = float(v)
                        if not (lo <= fv <= hi): errs.append("%s.%s.%s=%r out of [%s,%s]" % (pname, sec, key, v, lo, hi))
                    except Exception:
                        errs.append("%s.%s.%s not numeric" % (pname, sec, key))
            def rng2(sec: str, key: str, lo: float, hi: float):
                s = p.get(sec)
                if isinstance(s, dict) and key in s:
                    v = s[key]
                    if not isinstance(v, list) or len(v) != 2 or any(not (lo <= float(x) <= hi) for x in v):
                        errs.append("%s.%s.%s=%r invalid" % (pname, sec, key, v))
            rng("damping", "coefficient", 0.0, 1.0); rng("damping", "local_coefficient", 0.0, 1.0)
            rng("solver", "iterations", 1, 16); rng("solver", "max_iterations", 1, 16); rng("solver", "substeps", 1, 8)
            rng("collision", "thickness", 0.0, 50.0); rng("collision", "friction", 0.0, 1.0); rng("collision", "self_collision_thickness", 0.0, 50.0)
            rng("wind", "air_density_kg_m3", 0.0, 10.0)
            rng2("wind", "drag", 0.0, 10.0); rng2("wind", "lift", 0.0, 10.0); rng2("wind", "outer_drag", 0.0, 10.0); rng2("wind", "outer_lift", 0.0, 10.0)
            rng2("anim_drive", "stiffness", 0.0, 1.0); rng2("anim_drive", "damping", 0.0, 1.0)
        return errs
    rng_errs = range_check()
    check("All preset numeric values are within module clamps", len(rng_errs) == 0, rng_errs)

    def forbidden_keys(obj: Any, path: str = "") -> List[str]:
        bad = []
        if isinstance(obj, dict):
            for k, v in obj.items():
                kl = str(k).lower()
                if kl in ("disable_cloth", "disable_simulation", "bdisablecloothsimulation", "bdisablecloothsimulation".lower(), "ballowclothactors", "hide_legs", "hide_body", "clip_geometry", "clip_skirt", "hide_mesh", "hide"):
                    bad.append(path + "/" + str(k))
                bad += forbidden_keys(v, path + "/" + str(k))
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                bad += forbidden_keys(v, path + "/" + str(i))
        return bad
    fbad = forbidden_keys(cfg)
    check("Sidecar contains no cloth-disable / hide / clip operations", len(fbad) == 0, fbad)
    evidence["sidecar"] = {
        "path": str(STAGE_ROOT / JSON_REL), "sha256": sha256_file(STAGE_ROOT / JSON_REL) if (STAGE_ROOT / JSON_REL).exists() else None,
        "default_preset": cfg.get("preset"), "presets": {k: {"status": v.get("status"), "label": v.get("label")} for k, v in presets.items()},
    }

    # ------------------------------------------------------------------ 4) module static checks (no reflection/static/direct plugin calls)
    mod_path = STAGE_ROOT / MOD_REL
    mod_text = mod_path.read_text(encoding="utf-8") if mod_path.exists() else ""
    mod_code = strip_cpp(mod_text)
    forbidden_code = {
        "UCLASS": r"\bUCLASS\b", "USTRUCT": r"\bUSTRUCT\b", "UPROPERTY": r"\bUPROPERTY\b", "UFUNCTION": r"\bUFUNCTION\b",
        "GENERATED_BODY": r"\bGENERATED_BODY\b", "static": r"\bstatic\b", "thread_local": r"\bthread_local\b",
        "new": r"\bnew\b", "delete": r"\bdelete\b", "TStrongObjectPtr": r"\bTStrongObjectPtr\b", "FGCObject": r"\bFGCObject\b",
        "GetClothingInteractor": r"\bGetClothingInteractor\b", "UChaosCloth": r"\bUChaosCloth",
        "ChaosCloth_include": r"ChaosCloth/", "RecreateClothingActors": r"\bRecreateClothingActors\b",
        "SuspendClothingSimulation": r"\bSuspendClothingSimulation\b", "ForceClothNextUpdateTeleportAndReset": r"\bForceClothNextUpdateTeleportAndReset\b",
        "disable_cloth_true": r"bDisableClothSimulation\s*=\s*true", "allow_cloth_false": r"bAllowClothActors\s*=\s*false",
    }
    hits = {name: len(re.findall(pat, mod_code)) for name, pat in forbidden_code.items()}
    hits = {k: v for k, v in hits.items() if v}
    check("Module code has no reflection types / static state / direct plugin or forbidden calls", len(hits) == 0, hits)

    required_raw = [
        "#include \"ClothingSimulationInteractor.h\"",
        "ProcessEvent", "ClothingInteractors", "GetClothingSimulationInteractor()",
        "ParmsSize <= sizeof(Data)", "IsInGameThread()", "\"ChaosClothingInteractor\"",
        "\"SetWind\"", "\"SetDamping\"", "\"SetCollision\"", "\"SetAnimDrive\"", "\"SetVelocityScale\"",
        "\"SetGravity\"", "\"SetVelocityClamps\"", "\"SetNumIterations\"", "\"SetMaxNumIterations\"", "\"SetNumSubsteps\"",
        "\"Drag\"", "\"Lift\"", "\"AirDensity\"", "\"WindVelocity\"", "\"OuterDrag\"", "\"OuterLift\"",
        "\"DampingCoefficient\"", "\"LocalDampingCoefficient\"", "\"CollisionThickness\"", "\"FrictionCoefficient\"", "\"bUseCCD\"",
        "\"AnimDriveStiffness\"", "\"AnimDriveDamping\"", "\"LinearVelocityScale\"", "\"AngularVelocityScale\"", "\"FictitiousAngularScale\"",
        "\"GravityScale\"", "\"bIsGravityOverridden\"", "\"GravityOverride\"", "\"NumIterations\"", "\"MaxNumIterations\"", "\"NumSubsteps\"",
        "GetCurrentClothingData_GameThread()", "bWaitForParallelClothTask",
    ]
    miss_raw = [tok for tok in required_raw if tok not in mod_text]
    check("Module contains required UE5.9 reflection/API tokens", len(miss_raw) == 0, {"missing": miss_raw})
    # bWaitForParallelClothTask must only be enabled inside diagnostics branch and used as guard in Sample
    mod_lines = mod_text.splitlines()
    wait_lines = [(i + 1, ln.strip()) for i, ln in enumerate(mod_lines) if "bWaitForParallelClothTask" in ln and not ln.strip().startswith("//")]
    set_true_lines = [i for i, ln in wait_lines if "= true" in ln]
    set_guard_ok = len(set_true_lines) == 1 and any("if (P.bDiagnosticsEnable)" in mod_lines[j] for j in range(max(0, set_true_lines[0] - 8), set_true_lines[0]))
    sample_guard_ok = any("!Body->bWaitForParallelClothTask" in ln for _, ln in wait_lines)
    check("bWaitForParallelClothTask only set true inside diagnostics branch / read as inert guard",
          set_guard_ok and sample_guard_ok, wait_lines)
    # bracket balance on comment/string-stripped code
    bal_ok2 = True
    stack = []
    pairs = {")": "(", "]": "[", "}": "{"}
    for ch in mod_code:
        if ch in "([{":
            stack.append(ch)
        elif ch in ")]}":
            if not stack or stack[-1] != pairs[ch]:
                bal_ok2 = False; break
            stack.pop()
    check("Module code braces/parens/brackets balanced", bal_ok2 and len(stack) == 0, {"remaining": len(stack)})

    # module capsule constants later compared to real asset (after asset parse)

    # ------------------------------------------------------------------ 5) patch minimality + git apply --check
    core_patch = STAGE_ROOT / "Patches" / "01_hemdynamics_core.patch"
    diag_patch = STAGE_ROOT / "Patches" / "02_hemdynamics_diag_optional.patch"
    def patch_sections(text: str) -> Dict[str, Dict[str, Any]]:
        secs: Dict[str, Dict[str, Any]] = {}
        cur = None
        for ln in text.splitlines():
            if ln.startswith("diff --git "):
                m = re.match(r"diff --git a/(.+) b/(.+)", ln)
                cur = m.group(2) if m else None
                if cur: secs[cur] = {"added": [], "removed": [], "new_file": False}
            elif cur:
                if ln.startswith("new file mode"): secs[cur]["new_file"] = True
                elif ln.startswith("+") and not ln.startswith("+++"): secs[cur]["added"].append(ln[1:])
                elif ln.startswith("-") and not ln.startswith("---"): secs[cur]["removed"].append(ln[1:])
        return secs
    if core_patch.exists() and diag_patch.exists():
        ps = patch_sections(core_patch.read_text(encoding="utf-8"))
        names_ok = set(ps.keys()) == {MOD_REL, JSON_REL, SRC_REL}
        src_sec = ps.get(SRC_REL, {"added": [], "removed": [], "new_file": True})
        check("Core patch touches only module .inl, sidecar JSON, and 2 lines in ThreeBodyHeroGuardPass.inl",
              names_ok and len(src_sec["added"]) == 2 and len(src_sec["removed"]) == 0
              and any("ThreeBodyHemDynamics.inl" in a for a in src_sec["added"]) and any("ThreeBodyHemDynamics::Apply(Body);" in a for a in src_sec["added"])
              and ps.get(MOD_REL, {}).get("new_file") and ps.get(JSON_REL, {}).get("new_file"),
              {"files": sorted(ps.keys()), "src_added": src_sec["added"], "src_removed": len(src_sec["removed"])})
        ds = patch_sections(diag_patch.read_text(encoding="utf-8"))
        dsec = ds.get(SRC_REL, {"added": [], "removed": [], "new_file": True})
        check("Optional diagnostic patch adds only 1 Sample() call line", set(ds.keys()) == {SRC_REL} and len(dsec["added"]) == 1 and len(dsec["removed"]) == 0 and "ThreeBodyHemDynamics::Sample(Body, Dt, TimeSeconds);" in dsec["added"][0],
              {"files": sorted(ds.keys()), "added": dsec["added"], "removed": len(dsec["removed"])})
        for label, pp in (("core", core_patch), ("diag", diag_patch)):
            if control_results.get(SRC_REL, {}).get("ok"):
                r = subprocess.run(["git", "apply", "--check", str(pp)], cwd=str(PROJECT_ROOT), capture_output=True, text=True)
                check("git apply --check passes for %s patch" % label, r.returncode == 0, (r.stderr or r.stdout).strip()[:300])
            else:
                check("git apply --check passes for %s patch" % label, False, "source baseline hash mismatch; run after resolving other session changes")

    # ------------------------------------------------------------------ 6) real asset evidence (read-only)
    ua = load_uasset_cloth()
    sk_path = PROJECT_ROOT / "Content" / "Guard" / "Characters" / "Guard" / "SK_Guard.uasset"
    phys_path = PROJECT_ROOT / "Content" / "Guard" / "Characters" / "Guard" / "PHYS_Guard.uasset"
    asset_ok = sk_path.exists() and phys_path.exists()
    check("Real Guard assets exist (SK_Guard / PHYS_Guard)", asset_ok)
    asset_evidence: Dict[str, Any] = {}
    capsule_consts: Dict[str, Any] = {}
    if asset_ok:
        sk = ua.parse_sk_guard(sk_path)
        bones = sk["_bones"]
        phys = ua.parse_phys_guard(phys_path, bones, sk["_geometry"])
        cloth_asset = sk["cloth_asset"]
        pm = cloth_asset["physical_mesh"]
        V = cloth_asset["_physical_vertices"]
        I = cloth_asset["_physical_indices"]
        max_d = cloth_asset["_max_distances"]
        areas = []
        per_v_area = [0.0] * len(V)
        for t in range(0, len(I), 3):
            a, b, c = I[t], I[t + 1], I[t + 2]
            pa, pb, pc = V[a], V[b], V[c]
            ux, uy, uz = pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2]
            vx, vy, vz = pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2]
            cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            ar = 0.5 * math.sqrt(cx * cx + cy * cy + cz * cz)
            areas.append(ar)
            for idx in (a, b, c): per_v_area[idx] += ar / 3.0
        total_area = sum(areas)
        density_kg_m2 = 0.35
        dens_kg_cm2 = density_kg_m2 / 10000.0
        mass_raw = [a * dens_kg_cm2 for a in per_v_area]
        mass_clamped = [max(m, 0.0001) for m in mass_raw]
        total_mass_raw = sum(mass_raw)
        total_mass_clamped = sum(mass_clamped)
        clamped_count = sum(1 for m in mass_raw if m < 0.0001)
        rho_air_kg_cm3 = 1.225e-6
        # Derivation from UE5.9 VelocityField.h: per-triangle force = 0.25*rho*2A*Cl*V^2*N; vertex mass = density*(sum A)/3
        aero = {}
        for speed in (170, 435, 810):
            v_cm = speed * 0.75
            acc = 1.5 * 0.035 * (rho_air_kg_cm3 / dens_kg_cm2) * (v_cm * v_cm)
            aero[str(speed)] = {"relative_flow_cm_s_at_velocity_scale_0_75": round(v_cm, 1), "lift_normal_accel_cm_s2": round(acc, 2), "accel_g": round(acc / 980.665, 3)}
        # leg capsules & bone-local conversion
        bone_by_name = {b["name"]: b for b in bones}
        capsule_info = []
        max_err = 0.0
        for cap in phys["leg_capsules"]:
            b = bone_by_name[cap["bone"]]
            bq, bt = b["rest_component"]["q"], b["rest_component"]["t"]
            bqi = ua.qconj(bq)
            al = ua.qrot(bqi, [cap["a"][i] - bt[i] for i in range(3)])
            bl = ua.qrot(bqi, [cap["b"][i] - bt[i] for i in range(3)])
            aw = ua.transform_point(bq, bt, al)
            bw = ua.transform_point(bq, bt, bl)
            err = max(max(abs(aw[i] - cap["a"][i]) for i in range(3)), max(abs(bw[i] - cap["b"][i]) for i in range(3)))
            max_err = max(max_err, err)
            capsule_info.append({"bone": cap["bone"], "radius": cap["radius"], "local_a": [round(x, 6) for x in al], "local_b": [round(x, 6) for x in bl], "roundtrip_err_cm": err})
            capsule_consts[cap["bone"]] = (cap["radius"], al, bl)
        # verify embedded constants in module text
        const_re = re.findall(r'TEXT\("(thigh_l|calf_l|thigh_r|calf_r)"\),\s*([0-9.]+),\s*FVector\(([^)]+)\),\s*FVector\(([^)]+)\)', mod_text)
        embedded_ok = len(const_re) == 4
        embed_detail = []
        for bone, rad_s, a_s, b_s in const_re:
            try:
                rad = float(rad_s)
                av = [float(x.strip()) for x in a_s.split(",")]
                bv = [float(x.strip()) for x in b_s.split(",")]
                exp = capsule_consts.get(bone)
                if not exp or len(av) != 3 or len(bv) != 3:
                    embedded_ok = False; continue
                diff = max(abs(rad - exp[0]), *[abs(av[i] - exp[1][i]) for i in range(3)], *[abs(bv[i] - exp[2][i]) for i in range(3)])
                embed_detail.append({"bone": bone, "max_diff_cm": round(diff, 8)})
                if diff > 2e-6: embedded_ok = False
            except Exception as exc:
                embedded_ok = False; embed_detail.append({"bone": bone, "error": str(exc)})
        check("Module diagnostic capsule constants match real PHYS_Guard leg capsules", embedded_ok, embed_detail)
        # rest clearance (reuse parser helper)
        leg_caps = phys["leg_capsules"]
        cloth_clear = ua.clearance_stats(V, leg_caps)
        cfg_eff = sk["cloth_configs"]["ChaosClothConfig"]["effective"]
        shared_eff = sk["cloth_configs"]["ChaosClothSharedSimConfig"]["effective"]
        check("Real Wuxia_Clothing physical mesh = 2352 verts / 4400 tris / area 10757 cm2",
              pm["vertices"] == 2352 and pm["triangles"] == 4400 and abs(total_area - 10757.32) < 1.0,
              {"vertices": pm["vertices"], "triangles": pm["triangles"], "area_cm2": round(total_area, 2), "area_m2": round(total_area / 10000.0, 4)})
        check("Real cloth mass & min-mass clamp computed from mesh density 0.35 kg/m2",
              abs(total_mass_raw - 0.3765) < 0.002 and clamped_count == 267,
              {"raw_total_kg": round(total_mass_raw, 4), "clamped_total_kg": round(total_mass_clamped, 4), "clamped_vertices": clamped_count})
        check("Real SK_Guard config has wind0 bug enablers (Drag/Lift Low 0.035, damping 0.05, iterations 2@60Hz, CCD on, thickness 3)",
              abs(float(cfg_eff["Drag"]["Low"]) - 0.035) < 1e-9 and abs(float(cfg_eff["Lift"]["Low"]) - 0.035) < 1e-9
              and abs(float(cfg_eff["AnimDriveStiffness"]["Low"]) - 0.4) < 1e-9
              and float(cfg_eff["CollisionThickness"]) == 3.0 and float(cfg_eff["FrictionCoefficient"]) == 0.0
              and cfg_eff["bUseCCD"] is True and abs(float(cfg_eff["DampingCoefficient"]) - 0.05) < 1e-9
              and int(shared_eff["IterationCount"]) == 2 and int(shared_eff["SubdivisionCount"]) == 1,
              {"Drag": cfg_eff["Drag"], "Lift": cfg_eff["Lift"], "Damping": cfg_eff["DampingCoefficient"], "IterationCount": shared_eff["IterationCount"], "SubdivisionCount": shared_eff["SubdivisionCount"], "CollisionThickness": cfg_eff["CollisionThickness"], "CCD": cfg_eff["bUseCCD"]})
        check("Real PHYS_Guard has 4 leg capsules and bone-local roundtrip is exact", len(leg_caps) == 4 and max_err < 1e-5,
              {"leg_capsules": len(leg_caps), "all_shapes": phys.get("shape_count"), "max_roundtrip_err_cm": max_err})
        rest_min_cm = float(cloth_clear.get("min_cm", -999.0))
        rest_inside = int(cloth_clear.get("penetrating_gt_0cm", 1))
        check("Rest pose outer cloth clearance is positive (static asset not the cause)", rest_min_cm > 1.0 and rest_inside == 0,
              {"physical_mesh_min_cm": rest_min_cm, "inside_count": rest_inside, "near_within_3cm": cloth_clear.get("near_within_3cm")})
        check("Aerodynamic lift estimate at 435 cm/s is material (~0.2g) and grows ~4x at 810 cm/s",
              180.0 < aero["435"]["lift_normal_accel_cm_s2"] < 210.0 and 650.0 < aero["810"]["lift_normal_accel_cm_s2"] < 700.0,
              aero)
        asset_evidence = {
            "assets": {
                "SK_Guard": {"sha256": sha256_file(sk_path), "bytes": sk_path.stat().st_size},
                "PHYS_Guard": {"sha256": sha256_file(phys_path), "bytes": phys_path.stat().st_size},
            },
            "physical_mesh": {
                "vertices": pm["vertices"], "triangles": pm["triangles"], "total_area_cm2": round(total_area, 2), "total_area_m2": round(total_area / 10000.0, 4),
                "density_kg_m2": density_kg_m2, "total_mass_raw_kg": round(total_mass_raw, 4), "total_mass_clamped_kg": round(total_mass_clamped, 4),
                "vertices_clamped_to_min_mass_0_0001kg": clamped_count,
                "max_distance_weights": {"min": min(max_d), "max": max(max_d), "zeros": sum(1 for x in max_d if x == 0.0), "positive": sum(1 for x in max_d if x > 0.0)},
                "rest_clearance_vs_leg_capsules_cm": cloth_clear,
            },
            "leg_capsules_bone_local": capsule_info,
            "cloth_config_effective": {
                "Drag_Low": cfg_eff["Drag"]["Low"], "Lift_Low": cfg_eff["Lift"]["Low"], "AirDensity_kg_m3_source": 1.225,
                "DampingCoefficient": cfg_eff["DampingCoefficient"], "LocalDampingCoefficient": cfg_eff["LocalDampingCoefficient"],
                "CollisionThickness": cfg_eff["CollisionThickness"], "FrictionCoefficient": cfg_eff["FrictionCoefficient"], "bUseCCD": cfg_eff["bUseCCD"],
                "AnimDriveStiffness_Low": cfg_eff["AnimDriveStiffness"]["Low"], "AnimDriveDamping_Low": cfg_eff["AnimDriveDamping"]["Low"],
                "LinearVelocityScale": cfg_eff["LinearVelocityScale"], "AngularVelocityScale": cfg_eff["AngularVelocityScale"], "FictitiousAngularScale": cfg_eff["FictitiousAngularScale"],
                "IterationCount": shared_eff["IterationCount"], "SubdivisionCount": shared_eff["SubdivisionCount"], "MaxIterationCount": shared_eff["MaxIterationCount"],
            },
            "aero_estimate": aero,
            "aero_estimate_note": "Normal-direction lift-only estimate from UE5.9 VelocityField.h formula (Cl=Drag=0.035, density 0.35 kg/m2, V=0.75*travel speed); actual local flow depends on velocity scale, surface motion, and tether/anim-drive constraints. Empirical wind0 screenshots prove the flip-up disappears when Drag/Lift are zeroed.",
        }
    evidence["real_assets"] = asset_evidence

    # ------------------------------------------------------------------ 7) 30 fps solver / parameter table
    solver_table = {}
    for it in (1, 2, 3, 4):
        eff30 = max(1, min(10, int(round(60.0 * (1.0 / 30.0) * it))))
        eff60 = max(1, min(10, int(round(60.0 * (1.0 / 60.0) * it))))
        solver_table[str(it)] = {"config_iterations_at_60hz_reference": it, "effective_iterations_30fps": eff30, "effective_iterations_60fps": eff60}
    check("30fps time-dependent iteration math matches UE5.9 SolverFrequency=60Hz (1->2, 2->4)",
          solver_table["1"]["effective_iterations_30fps"] == 2 and solver_table["2"]["effective_iterations_30fps"] == 4, solver_table)
    evidence["solver_30fps"] = {
        "formula": "effective_iters = clamp(round(SolverFrequency * SmoothedDeltaTime * ConfigIterations), 1, MaxIterations); SolverFrequency=60Hz (ChaosClothingSimulationSolver.cpp L2245-2251)",
        "time_step_smoothing": "p.ChaosCloth.UseTimeStepSmoothing=true, decay 0.1/frame, StartDeltaTime=1/30s (ChaosClothingSimulation.cpp L596-602; Solver.cpp L120); stable 30fps dt=1/30 is 1:1",
        "substeps": "NumUsedSubsteps = ConfigNumSubsteps (DynamicSubstepDeltaTime=0 default); each substep dt = DeltaTime / NumSubsteps",
        "table": solver_table,
        "balanced": {"iterations": 1, "effective_30fps": 2, "substeps": 1, "relative_solver_steps_vs_baseline": 0.5},
        "fast": {"iterations": 1, "effective_30fps": 2, "substeps": 1, "ccd": False, "relative_solver_steps_vs_baseline": 0.5},
        "robust": {"iterations": 1, "effective_30fps": 2, "substeps": 2, "relative_solver_steps_vs_baseline": 1.0},
        "asset_default": {"iterations": 2, "effective_30fps": 4, "substeps": 1, "relative_solver_steps_vs_baseline": 1.0},
    }

    # ------------------------------------------------------------------ 8) existing real runtime evidence (LocomotionQA JSON, read-only)
    lq = PROJECT_ROOT / "Saved" / "LocomotionQA"
    run_names = [
        "clothpass01_20261222_141633",
        "tune_wind0_20261222_142419",
        "tune_wind0_damp_iter1_20261222_142648",
        "tune_noccd_20261222_142906",
        "clothpass01_tuned_20261222_143126",
    ]
    runtime_evidence: Dict[str, Any] = {}
    for name in run_names:
        d = lq / name
        rec: Dict[str, Any] = {"dir": str(d), "exists": d.exists()}
        if d.exists():
            try:
                s = read_json(d / "summary.json")
                a = read_json(d / "analysis.json")
                m = read_json(d / "metrics.json")
                body = ((s.get("appearanceAudit") or {}).get("components") or {}).get("Body") or {}
                it = body.get("clothing_interactor_info") or {}
                fps30 = ((m.get("fps") or {}).get("cap30") or {}).get("perf") or {}
                rec.update({
                    "result": s.get("result"), "passed": s.get("passed"), "failed": s.get("failed"), "onlyFilter": s.get("onlyFilter"),
                    "interactor": {k: it.get(k) for k in ("num_cloths", "kinematic_particles", "dynamic_particles", "num_iterations", "num_substeps", "simulation_time_ms")},
                    "fps30_perf": fps30,
                    "screenshots": len(list((d / "screenshots").glob("*.png"))) if (d / "screenshots").exists() else 0,
                    "contact_sheets": sorted(p.name for p in (d / "contact_sheets").glob("*.jpg")) if (d / "contact_sheets").exists() else [],
                    "pose_samples": max(0, len((d / "pose_samples.csv").read_text(encoding="utf-8", errors="replace").splitlines()) - 1) if (d / "pose_samples.csv").exists() else 0,
                })
                if (d / "compare_to_clothpass01_20261222_141633.json").exists():
                    cmp_doc = read_json(d / "compare_to_clothpass01_20261222_141633.json")
                    rows = {r["metric"]: r for r in cmp_doc.get("rows", []) if isinstance(r, dict) and "metric" in r}
                    rec["compare_cloth_sim_time_ms"] = rows.get("cloth.simulationTimeMs")
                    rec["compare_fps30_frame_ms"] = rows.get("fps.cap30.perf.frameMsMean")
            except Exception as exc:
                rec["error"] = str(exc)
        runtime_evidence[name] = rec
    base = runtime_evidence.get("clothpass01_20261222_141633", {})
    tuned = runtime_evidence.get("clothpass01_tuned_20261222_143126", {})
    wind0 = runtime_evidence.get("tune_wind0_20261222_142419", {})
    damp1 = runtime_evidence.get("tune_wind0_damp_iter1_20261222_142648", {})
    noccd = runtime_evidence.get("tune_noccd_20261222_142906", {})
    check("Existing baseline clothpass01 evidence exists (iterations 4@30fps, sim ~8.43ms, PASS 58/58)",
          base.get("result") == "PASS" and (base.get("interactor") or {}).get("num_iterations") == 4
          and abs(float((base.get("interactor") or {}).get("simulation_time_ms") or 0) - 8.4296) < 0.01 and base.get("passed") == 58 and base.get("failed") == 0,
          {"interactor": base.get("interactor"), "result": base.get("result")})
    check("Existing tune_wind0 evidence recorded (iterations 4, no flip-up in hem_jog_side_L)",
          (wind0.get("interactor") or {}).get("num_iterations") == 4 and "hem_jog_side_L.jpg" in (wind0.get("contact_sheets") or []),
          {"interactor": wind0.get("interactor"), "result": wind0.get("result"), "onlyFilter": wind0.get("onlyFilter")})
    check("Existing damp_iter1 experiment recorded (iterations 2, sim ~4.81ms)", (damp1.get("interactor") or {}).get("num_iterations") == 2 and abs(float((damp1.get("interactor") or {}).get("simulation_time_ms") or 0) - 4.8142) < 0.05, damp1.get("interactor"))
    check("Existing noccd experiment recorded (iterations 2, sim ~2.91ms; same-session caveat)", (noccd.get("interactor") or {}).get("num_iterations") == 2 and abs(float((noccd.get("interactor") or {}).get("simulation_time_ms") or 0) - 2.909) < 0.05, noccd.get("interactor"))
    tuned_it = tuned.get("interactor") or {}
    check("Fresh-PIE tuned run PASS 58/58 with iterations 2, substeps 1, same particle counts, sim time <= 75% baseline",
          tuned.get("result") == "PASS" and tuned.get("passed") == 58 and tuned.get("failed") == 0
          and tuned_it.get("num_iterations") == 2 and tuned_it.get("num_substeps") == 1
          and tuned_it.get("num_cloths") == 1 and tuned_it.get("kinematic_particles") == 481 and tuned_it.get("dynamic_particles") == 1871
          and float(tuned_it.get("simulation_time_ms") or 999) <= 0.75 * float((base.get("interactor") or {}).get("simulation_time_ms") or 1),
          {"interactor": tuned_it, "result": tuned.get("result"), "screenshots": tuned.get("screenshots")})
    check("Tuned run keeps 30fps frame pacing (~33.34 ms, est 29.99fps) and contact sheets for jog/sprint/crouch exist",
          abs(float((tuned.get("fps30_perf") or {}).get("frameMsMean") or 0) - 33.3404) < 0.1
          and all(any(k in s for s in (tuned.get("contact_sheets") or [])) for k in ("jog_side_L", "jog_front", "sprint_front", "crouch_walk_back")),
          {"fps30": tuned.get("fps30_perf"), "sheets": tuned.get("contact_sheets")})
    evidence["existing_runtime_evidence"] = runtime_evidence
    if base and tuned:
        evidence["existing_runtime_evidence"]["delta_tuned_vs_baseline"] = {
            "cloth_sim_time_ms": round(float(tuned_it.get("simulation_time_ms") or 0) - float((base.get("interactor") or {}).get("simulation_time_ms") or 0), 4),
            "cloth_sim_time_pct": round((float(tuned_it.get("simulation_time_ms") or 0) / float((base.get("interactor") or {}).get("simulation_time_ms") or 1) - 1.0) * 100.0, 2),
        }

    # ------------------------------------------------------------------ 9) tool self-tests + installer sandbox
    py = sys.executable
    r1 = subprocess.run([py, str(STAGE_ROOT / "Tools" / "HemDynamics" / "hem_diag.py"), "--self-test"], capture_output=True, text=True)
    check("hem_diag.py --self-test passes", r1.returncode == 0, (r1.stdout + r1.stderr).strip()[-260:])
    r2 = subprocess.run([py, str(STAGE_ROOT / "Tools" / "HemDynamics" / "hemdynamics_rt.py"), "--self-test"], capture_output=True, text=True)
    check("hemdynamics_rt.py --self-test passes", r2.returncode == 0, (r2.stdout + r2.stderr).strip()[-260:])
    r_list = subprocess.run([py, str(STAGE_ROOT / "Tools" / "HemDynamics" / "hemdynamics_rt.py"), "--list-presets"], capture_output=True, text=True)
    check("hemdynamics_rt.py offline --list-presets works (balanced default listed)", r_list.returncode == 0 and "balanced" in r_list.stdout and "configured default: balanced" in r_list.stdout, r_list.stdout.strip()[:220])

    sandbox = pathlib.Path(tempfile.mkdtemp(prefix="_sandbox_", dir=str(STAGE_ROOT)))
    try:
        sb_src = sandbox / SRC_REL
        sb_src.parent.mkdir(parents=True, exist_ok=True)
        baseline_src = (PROJECT_ROOT / SRC_REL).read_bytes()
        sb_src.write_bytes(baseline_src)
        inst = STAGE_ROOT / "Tools" / "HemDynamics" / "install_hemdynamics.py"
        b_root = sandbox / "Backups"
        # dry-run
        r_dry = subprocess.run([py, str(inst), "--project-root", str(sandbox), "--dry-run"], capture_output=True, text=True)
        dry_ok = r_dry.returncode == 0 and sb_src.read_bytes() == baseline_src and not (sandbox / MOD_REL).exists() and not (sandbox / JSON_REL).exists()
        check("Installer dry-run makes no sandbox writes", dry_ok, {"rc": r_dry.returncode, "err": (r_dry.stderr or "")[-160:]})
        # apply core
        r_app = subprocess.run([py, str(inst), "--project-root", str(sandbox), "--backup-root", str(b_root), "--apply"], capture_output=True, text=True)
        sb_src_text = sb_src.read_text(encoding="utf-8")
        app_ok = (r_app.returncode == 0 and sb_src_text.count("ThreeBodyHemDynamics::Apply(Body);") == 1
                  and sb_src_text.count('#include "ThreeBodyHemDynamics.inl"') == 1
                  and "ThreeBodyHemDynamics::Sample" not in sb_src_text
                  and (sandbox / MOD_REL).read_bytes() == (STAGE_ROOT / MOD_REL).read_bytes()
                  and (sandbox / JSON_REL).read_bytes() == (STAGE_ROOT / JSON_REL).read_bytes())
        check("Installer sandbox --apply writes module/JSON and exactly 1 include + 1 call", app_ok, {"rc": r_app.returncode, "out": r_app.stdout.strip()[-200:]})
        backup_dirs = sorted([p for p in b_root.iterdir() if p.is_dir()]) if b_root.exists() else []
        manifest_ok = len(backup_dirs) == 1 and (backup_dirs[0] / "manifest.json").exists()
        check("Installer creates hash backup + manifest inside sandbox backup root", manifest_ok, [p.name for p in backup_dirs])
        # idempotent
        r_idem = subprocess.run([py, str(inst), "--project-root", str(sandbox), "--backup-root", str(b_root), "--apply"], capture_output=True, text=True)
        check("Installer second --apply is idempotent (no changes)", r_idem.returncode == 0 and "already installed" in (r_idem.stdout + r_idem.stderr), (r_idem.stdout + r_idem.stderr).strip()[-180:])
        # restore
        r_rest = subprocess.run([py, str(inst), "--project-root", str(sandbox), "--restore-backup", str(backup_dirs[0])], capture_output=True, text=True)
        rest_ok = (r_rest.returncode == 0 and sb_src.read_bytes() == baseline_src and not (sandbox / MOD_REL).exists() and not (sandbox / JSON_REL).exists())
        check("Installer --restore-backup restores baseline and removes newly added files", rest_ok, {"rc": r_rest.returncode, "out": r_rest.stdout.strip()[-180:]})
        # diagnostics hook apply
        r_diag = subprocess.run([py, str(inst), "--project-root", str(sandbox), "--backup-root", str(sandbox / "BackupsDiag"), "--apply", "--with-diagnostics"], capture_output=True, text=True)
        dtext = sb_src.read_text(encoding="utf-8")
        diag_apply_ok = r_diag.returncode == 0 and dtext.count("ThreeBodyHemDynamics::Sample(Body, Dt, TimeSeconds);") == 1 and "ThreeBodyHemDynamics::Apply(Body);" in dtext
        check("Installer --with-diagnostics adds exactly 1 inert Sample() call", diag_apply_ok, {"rc": r_diag.returncode})
        # conflict refused
        (sandbox / JSON_REL).write_text("{}\n", encoding="utf-8")
        r_conf = subprocess.run([py, str(inst), "--project-root", str(sandbox), "--dry-run"], capture_output=True, text=True)
        check("Installer refuses overwriting differing existing sidecar JSON (exit 3)", r_conf.returncode == 3, {"rc": r_conf.returncode})
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)
    # patch simulated content equality with installer injection (in-memory)
    if control_results.get(SRC_REL, {}).get("ok"):
        base_txt = (PROJECT_ROOT / SRC_REL).read_text(encoding="utf-8")
        sim = base_txt.replace('#include "GameFramework/PlayerController.h"\n', '#include "GameFramework/PlayerController.h"\n#include "ThreeBodyHemDynamics.inl"\n', 1)
        anchor = '\t\t\tconst int32 BodyForced = ApplyForcedLod(Body, Config.Perf.BodyForcedLod, TEXT("Body"));\n'
        sim = sim.replace(anchor, anchor + '\t\t\tThreeBodyHemDynamics::Apply(Body);\n', 1)
        mod_hash = sha256_file(STAGE_ROOT / MOD_REL)
        check("Patched source simulation preserves existing content (only 2 lines added; source length +N)",
              len(sim) - len(base_txt) == len('#include "ThreeBodyHemDynamics.inl"\n') + len('\t\t\tThreeBodyHemDynamics::Apply(Body);\n') and mod_hash == sha256_file(STAGE_ROOT / MOD_REL),
              {"added_bytes": len(sim) - len(base_txt)})
    # Compatibility with the parallel GaitStudio motion-capture candidate (read-only; merge GaitStudio first, then HemDynamics).
    gait_candidate = PROJECT_ROOT / "Stage" / "Animation" / "GaitStudio" / "Candidate" / "Source" / "ThreeBody" / "ThreeBodyHeroGuardPass.inl"
    if gait_candidate.exists():
        try:
            gtext = gait_candidate.read_text(encoding="utf-8")
            g_anchors = {
                "include": gtext.count('#include "GameFramework/PlayerController.h"\n'),
                "call": gtext.count('\t\t\tconst int32 BodyForced = ApplyForcedLod(Body, Config.Perf.BodyForcedLod, TEXT("Body"));\n'),
                "diag": gtext.count('\t\t\tUpdateExpression(TimeSeconds);\n'),
            }
            g_ok = (g_anchors == {"include": 1, "call": 1, "diag": 1}
                    and "FGaitRuntime Gait;" in gtext and "Gait.TryActivateAbpDriver(Source)" in gtext
                    and "ThreeBodyHemDynamics::Apply(Body);" not in gtext)
            check("HemDynamics hook anchors are unique in GaitStudio motion-capture candidate (no hunk overlap; merge GaitStudio first)",
                  g_ok, {"candidate": str(gait_candidate), "anchors": g_anchors})
        except Exception as exc:
            check("HemDynamics hook anchors are unique in GaitStudio motion-capture candidate (no hunk overlap; merge GaitStudio first)", False, str(exc))
    else:
        check("GaitStudio candidate present for merge-order compatibility check", True, "not present; skipped (non-blocking)")

    # ------------------------------------------------------------------ write evidence/report
    evidence["stage_files"] = {
        rel: {"bytes": (STAGE_ROOT / rel).stat().st_size, "sha256": sha256_file(STAGE_ROOT / rel)}
        for rel in [MOD_REL, JSON_REL, "Patches/01_hemdynamics_core.patch", "Patches/02_hemdynamics_diag_optional.patch",
                    "Tools/HemDynamics/hemdynamics_rt.py", "Tools/HemDynamics/hem_diag.py", "Tools/HemDynamics/install_hemdynamics.py", "Baseline/control_hashes.json"]
        if (STAGE_ROOT / rel).exists()
    }
    evidence["module_static"] = {
        "reflection_types": 0, "static_state": 0, "direct_clothing_export_calls": 0,
        "uses_ufunction_process_event": True, "wait_for_parallel_cloth_default": False,
        "single_production_call_point": "ThreeBodyHemDynamics::Apply(Body) in TryBuildVisuals; optional Sample() call in Update is separate and inert unless diagnostics.enable=true",
    }
    evidence["boundaries"] = {
        "ue_launched_or_operated": False, "ue_mcp_used": False, "compiled_or_live_coding": False,
        "files_written_outside_stage": False,
    }
    (DOCS / "OFFLINE_EVIDENCE.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    passed = sum(1 for c in CHECKS if c["pass"])
    failed = len(CHECKS) - passed
    report = {
        "schema": 1, "pass": "HEM_DYNAMICS", "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "elapsed_sec": round(time.time() - t_start, 2),
        "result": "PASS" if failed == 0 else "FAIL",
        "passed": passed, "failed": failed, "checks": CHECKS,
        "boundaries": evidence["boundaries"],
        "notes": [
            "Offline only: real assets and existing LocomotionQA outputs were read from disk; no Unreal Editor process, MCP, compilation, or PIE was used.",
            "Existing runtime evidence was produced by the other/resident-editor session before this stage pass; fresh runtime validation of the merged module hook is still required.",
            "Only balanced and minimal/fast variants have screenshot/runtime evidence (fast is same-session only); robust is an unvalidated candidate for future mocap/high-speed validation.",
            "No true per-particle penetration numbers exist yet; merge optional diagnostic hook + enable diagnostics + run hem_diag.py for quantitative PHYS_Guard capsule metrics.",
        ],
    }
    (DOCS / "OFFLINE_REPORT.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("\nHemDynamics offline verification: %s (%d passed, %d failed)" % (report["result"], passed, failed))
    print("Report :", DOCS / "OFFLINE_REPORT.json")
    print("Evidence:", DOCS / "OFFLINE_EVIDENCE.json")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
