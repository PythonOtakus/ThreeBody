#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate OPTIONAL ABP-compatibility candidates for Tools/LocomotionQA (Stage-only writes).

Why needed: LocomotionQA's _READY_PROBE calls UAnimInstance.get_animation_asset(), which only
exists on UAnimSingleNodeInstance. With HeroNext_Source driven by a real AnimBlueprint, that call
raises and wait_ready() would time out. Its snapshot template similarly records "ERR" and
qa_analysis has two legacy single-node asset-name checks (locomotion asset coverage and jump
Jump/Fall/Land asset order).

This script reads the CURRENT live Tools/LocomotionQA files (read-only), produces minimally
patched candidate copies + unified diffs under Stage/Animation/GaitStudio/QACompat/, and records hashes.
Nothing in Tools/ is modified here; install_gaitstudio.py --with-qa-compat installs them later
with backup/rollback, and everything still works unchanged for legacy single-node runs.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import pathlib
import sys

STAGE = pathlib.Path(__file__).resolve().parents[2]
TOOLS = pathlib.Path(__file__).resolve().parent
REPO = STAGE.parents[2]
QA_DIR = REPO / "Tools" / "LocomotionQA"
OUT = STAGE / "QACompat"
REPORTS = STAGE / "Reports"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def replace_once(text: str, old: str, new: str, label: str) -> str:
    n = text.count(old)
    if n != 1:
        raise SystemExit(f"QACompat anchor {label}: expected 1 occurrence, found {n}")
    return text.replace(old, new, 1)


def patch_locomotion_qa(text: str) -> str:
    t = text
    t = replace_once(
        t,
        '                inst = c.get_anim_instance()\n'
        '                a = inst.get_animation_asset() if inst is not None else None\n'
        '                anim = a.get_path_name() if a is not None else None\n',
        '                inst = c.get_anim_instance()\n'
        '                if inst is not None and hasattr(inst, "get_animation_asset"):\n'
        '                    a = inst.get_animation_asset()\n'
        '                    anim = a.get_path_name() if a is not None else None\n'
        '                elif inst is not None:\n'
        '                    anim = inst.get_class().get_name()\n',
        "READY_PROBE",
    )
    t = replace_once(
        t,
        '        if inst is not None:\n'
        '            a = inst.get_animation_asset()\n'
        '            out["sourceAnimAsset"] = a.get_path_name() if a else None\n'
        '            out["sourceAnimLength"] = round(float(inst.get_length()), 3)\n',
        '        if inst is not None:\n'
        '            if hasattr(inst, "get_animation_asset"):\n'
        '                a = inst.get_animation_asset()\n'
        '                out["sourceAnimAsset"] = a.get_path_name() if a else None\n'
        '                out["sourceAnimLength"] = round(float(inst.get_length()), 3)\n'
        '            else:\n'
        '                out["sourceAnimAsset"] = None\n'
        '                out["sourceAnimClass"] = inst.get_class().get_name()\n',
        "audit_scene",
    )
    t = replace_once(
        t,
        '        a = inst.get_animation_asset()\n'
        '        anim = a.get_name() if a else None\n'
        'except Exception:\n'
        '    anim = "ERR"\n',
        '        if hasattr(inst, "get_animation_asset"):\n'
        '            a = inst.get_animation_asset()\n'
        '            anim = a.get_name() if a else None\n'
        '        else:\n'
        '            anim = inst.get_class().get_name()\n'
        'except Exception:\n'
        '    anim = "ERR"\n',
        "snapshot",
    )
    t = replace_once(
        t,
        '        log_summary = {\n',
        '        gait_lines_all = [ln for ln in (log_slice + "\\n" + "\\n".join(session_hero_lines)).splitlines()\n'
        '                          if ("HERO_GAIT " in ln or "HERO_GAIT_READY" in ln or "HERO_GAIT_FALLBACK" in ln)]\n'
        '        gait_ready_ok = any(("HERO_GAIT_READY" in ln and "driver=abp" in ln) for ln in gait_lines_all)\n'
        '        gait_fallback_seen = any("HERO_GAIT_FALLBACK" in ln for ln in gait_lines_all)\n'
        '        gait_roles_seen = sorted(set(re.findall(r"HERO_GAIT driver=\\w+ role=([a-z_]+)", "\\n".join(gait_lines_all))))\n'
        '        _gait_overlays = re.findall(r"HERO_GAIT driver=\\w+ role=[a-z_]+ overlay=([a-z_]+)", "\\n".join(gait_lines_all))\n'
        '        gait_overlay_switches = sum(1 for _a, _b in zip(_gait_overlays, _gait_overlays[1:]) if _a != _b)\n'
        '        log_summary = {\n'
        '            "gaitReady": gait_ready_ok,\n'
        '            "gaitFallback": gait_fallback_seen,\n'
        '            "gaitRoles": gait_roles_seen,\n'
        '            "gaitOverlayTransitions": gait_overlay_switches,\n'
        '            "gaitLines": gait_lines_all[-40:],\n',
        "log_summary gait fields",
    )
    return t


def patch_qa_analysis(text: str) -> str:
    t = text
    t = replace_once(
        t,
        '    if jump:\n'
        '        acheck("jump: airborne (isFalling) observed with plausible airtime and landing recovery",\n',
        '    _logs_head = summary.get("logs") or {}\n'
        '    _gait_ready = bool(_logs_head.get("gaitReady"))\n'
        '    if jump:\n'
        '        acheck("jump: airborne (isFalling) observed with plausible airtime and landing recovery",\n',
        "logs_head before jump",
    )
    t = replace_once(
        t,
        '        acheck("jump: Jump + Fall + Land native animation assets observed", all(\n'
        '            any(k in a for a in (jump.get("animAssetOrder") or [])) for k in ("Jump", "Fall", "Land")), jump.get("animAssetOrder"))\n',
        '        if _gait_ready:\n'
        '            _jstates = set(_logs_head.get("stateKeysInSlice") or _logs_head.get("statesInSlice") or [])\n'
        '            _jroles = set(_logs_head.get("gaitRoles") or [])\n'
        '            acheck("jump: GaitStudio ABP air/land phases observed (HERO_STATE jump/fall/land + HERO_GAIT roles)",\n'
        '                   all(k in _jstates for k in ("jump", "fall", "land")) and bool(_jroles & {"air_jump", "air_fall", "land_overlay", "idle"}),\n'
        '                   {"states": sorted(_jstates), "gaitRoles": sorted(_jroles), "snapshotAnimOrder": jump.get("animAssetOrder")})\n'
        '        else:\n'
        '            acheck("jump: Jump + Fall + Land native animation assets observed", all(\n'
        '                any(k in a for a in (jump.get("animAssetOrder") or [])) for k in ("Jump", "Fall", "Land")), jump.get("animAssetOrder"))\n',
        "jump check",
    )
    t = replace_once(
        t,
        '    acheck("sampled single-node animation assets cover idle/walk/jog/jump/fall/land", not missing_assets,\n'
        '           {"seenAssets": seen_assets, "missing": missing_assets})\n',
        '    if logs.get("gaitReady"):\n'
        '        _need_roles = {"idle", "walk", "run", "sprint", "crouch_idle", "crouch_walk", "air_fall"}\n'
        '        _seen_roles = set(logs.get("gaitRoles") or [])\n'
        '        _missing_roles = sorted(_need_roles - _seen_roles)\n'
        '        acheck("GaitStudio ABP driver active; HERO_GAIT roles cover idle/walk/run/sprint/crouch/air",\n'
        '               not _missing_roles and not logs.get("gaitFallback"),\n'
        '               {"seenRoles": sorted(_seen_roles), "missing": _missing_roles, "fallback": logs.get("gaitFallback"),\n'
        '                "overlayTransitions": logs.get("gaitOverlayTransitions")})\n'
        '    else:\n'
        '        acheck("sampled single-node animation assets cover idle/walk/jog/jump/fall/land", not missing_assets,\n'
        '               {"seenAssets": seen_assets, "missing": missing_assets})\n',
        "asset coverage check",
    )
    return t


def main() -> int:
    files = [("locomotion_qa.py", patch_locomotion_qa), ("qa_analysis.py", patch_qa_analysis)]
    out_dir = OUT / "Tools" / "LocomotionQA"
    patch_dir = OUT / "Patches"
    out_dir.mkdir(parents=True, exist_ok=True)
    patch_dir.mkdir(parents=True, exist_ok=True)
    report = {"ok": True, "files": {}, "patches": {}}
    for name, fn in files:
        src_path = QA_DIR / name
        if not src_path.exists():
            raise SystemExit(f"missing live QA file: {src_path}")
        raw = src_path.read_bytes()
        text = raw.decode("utf-8-sig")
        new_text = fn(text)
        out_raw = new_text.encode("utf-8")
        cand = out_dir / name
        cand.write_bytes(out_raw)
        diff = "".join(difflib.unified_diff(text.splitlines(keepends=True), new_text.splitlines(keepends=True),
                                            fromfile="a/Tools/LocomotionQA/" + name, tofile="b/Tools/LocomotionQA/" + name, n=3))
        pp = patch_dir / ("01_locomotion_qa_abp.patch" if name == "locomotion_qa.py" else "02_qa_analysis_abp.patch")
        pp.write_text(diff, encoding="utf-8", newline="\n")
        report["files"][name] = {"baseline_sha256": sha(raw), "candidate_sha256": sha(out_raw), "bytes": len(out_raw)}
        report["patches"][pp.name] = {"bytes": pp.stat().st_size}
        # sanity: syntax compile
        compile(new_text, str(cand), "exec")
    (REPORTS / "qa_compat_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
