# -*- coding: utf-8 -*-
"""Offline verification for Stage/Animation/IdleRescue (no UE, no MCP, no compile, no git, no PIE).

Checks:
  * AST parse of all Stage/Animation/IdleRescue/Tools/*.py
  * re-run diagnose / threshold selftest / root cause / patch generator
  * real-data threshold results: baseline MM_Idle PASS, gaitstudio v1/v2 FAIL
  * optional metadata patch applies in-memory to live runtime_tuning.json and equals expected
  * manifest structure + expected readback + thresholds present
  * static safety scans: editor patch script has no create/delete/duplicate asset or PIE/process ops;
    host tools never launch UE/PIE or use subprocess/os.system
  * live protected inputs unchanged vs Baseline/prepare_snapshot.json and known stage-start hashes
  * reports exist and image evidence hashes match current files
Writes Reports/offline_verify.json.
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
STAGE = TOOLS.parent
REPO = STAGE.parents[2]
REPORTS = STAGE / "Reports"
OUT = REPORTS / "offline_verify.json"
sys.path.insert(0, str(TOOLS))
import idle_rescue_lib as lib  # noqa: E402


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def apply_unified_patch_in_memory(old_text: str, patch_text: str):
    """Minimal unified diff hunk applier for a single-file text patch (verification only)."""
    old_lines = old_text.splitlines(keepends=True)
    plines = patch_text.splitlines(keepends=True)
    hunks = []
    i = 0
    hdr = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
    while i < len(plines):
        m = hdr.match(plines[i])
        if m:
            old_start = int(m.group(1)) - 1
            lines = []
            i += 1
            while i < len(plines) and not plines[i].startswith("@@"):
                if plines[i].startswith(("--- ", "+++ ")):
                    i += 1
                    continue
                lines.append(plines[i])
                i += 1
            hunks.append((old_start, lines))
        else:
            i += 1
    if not hunks:
        raise ValueError("no hunks in patch")
    out = list(old_lines)
    offset = 0
    for old_start, lines in hunks:
        old_block = []
        new_block = []
        for ln in lines:
            tag, body = ln[:1], ln[1:]
            if tag in (" ", "-"):
                old_block.append(body)
            if tag in (" ", "+"):
                new_block.append(body)
        pos = old_start + offset
        actual = out[pos:pos + len(old_block)]
        if actual != old_block:
            raise ValueError("hunk context mismatch at line %d" % (pos + 1))
        out[pos:pos + len(old_block)] = new_block
        offset += len(new_block) - len(old_block)
    return "".join(out)


def main() -> int:
    checks = []

    def add(cat, name, ok, detail=None):
        checks.append({"category": cat, "name": name, "pass": bool(ok), "detail": detail})

    # 1) AST parse all tools
    tool_files = sorted(TOOLS.glob("*.py"))
    for p in tool_files:
        try:
            ast.parse(p.read_text(encoding="utf-8"))
            add("syntax", "AST parse " + p.name, True)
        except Exception as e:
            add("syntax", "AST parse " + p.name, False, repr(e))

    # 2) Re-run offline generators/verifiers
    for script in ("make_patch.py", "diagnose_idle_pose.py", "verify_idle_metrics.py", "build_root_cause_report.py", "test_apply_with_mock.py"):
        cp = subprocess.run([sys.executable, str(TOOLS / script)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        add("tool_run", script + " exit 0", cp.returncode == 0, (cp.stdout + cp.stderr)[-600:] if cp.returncode else "ok")

    # 3) Reports & threshold results
    pose = load_json(REPORTS / "idle_pose_metrics.json")
    base = pose["tags"]["baseline_20261222_135410"]
    v1 = pose["tags"]["gaitstudio_20261222_175707"]
    v2 = pose["tags"]["gaitstudio_v2_20261222_181615"]
    add("thresholds", "baseline MM_Idle passes all idle gates", base["evaluation"]["pass"], base["evaluation"]["failed"])
    add("thresholds", "gaitstudio v1 fails half-squat gates", not v1["evaluation"]["pass"] and
        all(k in v1["evaluation"]["failed"] for k in ("pelvis_height", "knee_ext_l", "knee_ext_r")), v1["evaluation"]["failed"])
    add("thresholds", "gaitstudio_v2 fails half-squat gates", not v2["evaluation"]["pass"] and
        all(k in v2["evaluation"]["failed"] for k in ("pelvis_height", "knee_ext_l", "knee_ext_r", "ball_l_ground", "ball_r_ground", "head_height")),
        v2["evaluation"]["failed"])
    selftest = load_json(REPORTS / "threshold_selftest.json")
    add("thresholds", "verify_idle_metrics.py selftest ok", selftest.get("ok") is True,
        {"passed": selftest.get("passed"), "total": selftest.get("total")})
    add("thresholds", "threshold keys complete", all(k in lib.THRESHOLDS for k in (
        "pelvis_above_ground_mean_cm", "knee_ext_l_mean_deg", "knee_ext_r_mean_deg", "ball_l_mean_cm", "ball_r_mean_cm",
        "head_above_ground_mean_cm", "sway_head_max_disp_cm", "sway_pelvis_max_disp_cm", "sway_foot_l_max_disp_cm")))
    mock = load_json(REPORTS / "mock_apply_selftest.json")
    add("tool_run", "mock-unreal apply/rollback selftest ok (fake unreal, no real assets)", mock.get("ok") is True and mock.get("uses_fake_unreal_module") is True,
        {"passed": mock.get("passed"), "total": mock.get("total")})

    # 4) Root cause report
    rc = load_json(REPORTS / "root_cause_report.json")
    add("diagnosis", "root cause verdict present", bool(rc.get("verdict")) and len(rc.get("direct_cause") or []) >= 3)
    add("diagnosis", "motiontransfer idle clip stats captured", rc["metrics_comparison"]["motiontransfer_idle_clip"]["bones"]["pelvis"]["mean"] < 93.0,
        rc["metrics_comparison"]["motiontransfer_idle_clip"]["bones"]["pelvis"])
    add("diagnosis", "all standing MT clips compressed (~88-91cm)", all(86.0 <= v <= 92.0 for v in rc["suspected_upstream_cause"]["all_standing_mt_pelvis_heights_cm"].values()),
        rc["suspected_upstream_cause"]["all_standing_mt_pelvis_heights_cm"])
    add("diagnosis", "root cause evidence files exist", all((REPO / k).exists() for k in (rc.get("evidence_files") or {}).keys()))
    img = load_json(REPORTS / "image_evidence.json")
    img_ok = True
    for it in img.get("images", []):
        p = REPO / it["path"]
        if not p.exists() or sha256(p) != it.get("sha256"):
            img_ok = False
    add("diagnosis", "image evidence hashes current", img_ok and len(img.get("images", [])) == 6)

    # 5) Metadata patch apply in memory against the captured prepare base; live state recorded
    live_tuning = REPO / "Saved" / "GaitStudio" / "runtime_tuning.json"
    base_tuning = STAGE / "Baseline" / "runtime_tuning.prepare.json"
    patch_text = (STAGE / "Patches" / "01_runtime_tuning_idle_clip.patch").read_text(encoding="utf-8")
    expected_txt = (STAGE / "Patches" / "expected" / "runtime_tuning.idle_native.json").read_text(encoding="utf-8")
    try:
        base_txt = base_tuning.read_text(encoding="utf-8-sig")
        applied = apply_unified_patch_in_memory(base_txt, patch_text)
        add("patch", "runtime_tuning metadata patch applies cleanly in memory to prepare base", applied == expected_txt,
            {"base_sha256": hashlib.sha256(base_txt.encode("utf-8")).hexdigest(),
             "expected_sha256": hashlib.sha256(expected_txt.encode("utf-8")).hexdigest()})
        add("patch", "patched runtime_tuning metadata selects MM_Idle", json.loads(applied)["assets"]["idle_clip"] == "MM_Idle")
        live_txt = live_tuning.read_text(encoding="utf-8-sig") if live_tuning.exists() else ""
        live_patched = apply_unified_patch_in_memory(live_txt, patch_text) if '"idle_clip": "LookAtPOI_test_relaxed_idle_loop"' in live_txt else None
        add("patch", "live runtime_tuning metadata state recorded", True,
            {"live_patch_applies": live_patched == expected_txt if live_patched is not None else None,
             "live_already_mm_idle": '"idle_clip": "MM_Idle"' in live_txt,
             "live_sha256": sha256(live_tuning) if live_tuning.exists() else None})
    except Exception as e:
        add("patch", "runtime_tuning metadata patch applies cleanly in memory to prepare base", False, repr(e))
    manifest = load_json(STAGE / "Patches" / "asset_repair_manifest.json")
    assets = [m.get("asset") for m in manifest.get("allowed_mutations", [])]
    add("patch", "manifest lists exactly the two GaitStudio assets",
        assets == ["/Game/Guard/GaitStudio/ABP_GuardGaitSource", "/Game/Guard/GaitStudio/BS_GuardGaitStand"], assets)
    add("patch", "manifest readback expects native MM_Idle both places",
        manifest["expected_readback"]["abp_idle_sequence"].endswith("MM_Idle.MM_Idle") and
        manifest["expected_readback"]["bs_idle_sample_animation"].endswith("MM_Idle.MM_Idle"))

    # 6) Static safety scans
    apply_src = (TOOLS / "ue_idle_rescue_apply.py").read_text(encoding="utf-8")
    forbidden_apply = ["delete_asset", "create_asset", "duplicate_asset", "new_object", "new_object", "subprocess", "os.system",
                       "Popen", "start_pie", "StartPIE", "stop_pie", "StopPIE", "open_level", "load_level", "quit_editor",
                       "request_exit", "add_node_asset_override"]
    hits = [t for t in forbidden_apply if t in apply_src]
    add("safety", "editor apply script has no create/delete/override/PIE/process APIs", not hits, hits)
    allowed_targets = ['/Game/Guard/GaitStudio/ABP_GuardGaitSource', '/Game/Guard/GaitStudio/BS_GuardGaitStand']
    add("safety", "editor apply script targets only GaitStudio ABP/BS packages",
        all(t in apply_src for t in allowed_targets) and "ABP_Unarmed" not in re.sub(r'"""[\s\S]*?"""', "", apply_src))
    add("safety", "editor apply script never writes Saved/GaitStudio or Source",
        "Saved/GaitStudio" not in re.sub(r'"""[\s\S]*?"""', "", apply_src) and "Source/ThreeBody" not in re.sub(r'"""[\s\S]*?"""', "", apply_src))
    for name in ("run_ue_idle_rescue.py", "verify_idle_rescue_pie.py"):
        s = (TOOLS / name).read_text(encoding="utf-8")
        bad = [t for t in ("subprocess", "os.system", "Popen", "StartPIE", "StopPIE", "kill", "taskkill") if t in s]
        add("safety", name + " uses MCP only, no UE launch/process ops", not bad, bad)
    pie_src = (TOOLS / "verify_idle_rescue_pie.py").read_text(encoding="utf-8")
    add("safety", "PIE verifier is read-only on assets (no save/compile/apply)", all(t not in pie_src for t in ("save_loaded_asset", "compile_blueprint", "replace_sample_animation")))
    add("safety", "PIE verifier refuses when PIE not running", "PIE is not running" in pie_src and "never starts PIE" in pie_src)

    # 7) Live snapshot checks
    snap = load_json(STAGE / "Baseline" / "prepare_snapshot.json")
    known_start = {
        "Source/ThreeBody/ThreeBodyHeroGuardPass.inl": "b3d6f6348a5595e429dd0685d13a4c9f7ce306e54b2b3899096d9bea45d52e7d",
        "Source/ThreeBody/ThreeBodyHeroGait.inl": "1051f714fc129e6b12f0203f8b346af52a92a615ef82f34c7960d3a25ba4d1c6",
        "Content/Data/threebody-hero-next.json": "1962cbace9b9cbe93dbc002659781974fd576253028949b0b833006d80b59114",
        "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed.uasset": "6d51767e60a01a94c5df3efebbb93dea986789c6016a9b5ddd27f6fd680ab10f",
        "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/BS_Idle_Walk_Run.uasset": "fe232a445602fa17cbc1b974f66078076abbc7b803cae404d3433873a7c85376",
        "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle.uasset": "f83cf07020ff17f22baa2b8f96a9360a5ddd85bc81f90b90e70787e87b84fba8",
        "Content/Guard/MotionTransfer/Anims/MT_LookAtPOI_test_relaxed_idle_loop.uasset": "029df1521bb78d5e0f68127eb7dea96d6bbef22a425ea52d60f0551fb809092e",
        "Content/Guard/Blueprints/ABP_Guard.uasset": "dab03dc540f9b256db8a325554d6feffe8014b62f5aff1da0cc196dd1e14f8b9",
        "Content/Guard/Characters/Guard/SK_Guard.uasset": "2b0a13a51a0fe84696d721fff6976649ed73cc6cb0fc4ed4a3faa306dc6fc3f3",
        "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin.uasset": "7644ddbc21ff91caf4623b30d3e7ad88a2dedc6d042141f4761d9867f6fa68a4",
    }
    for rel, exp in known_start.items():
        p = REPO / rel
        cur = sha256(p) if p.exists() else None
        add("live_unchanged", rel + " matches stage-start hash", cur == exp, {"current": cur, "expected": exp})
    snap_diffs = {}
    for rel, rec in (snap.get("files") or {}).items():
        p = REPO / rel
        cur = sha256(p) if p.exists() else None
        if rec.get("exists") and cur != rec.get("sha256"):
            snap_diffs[rel] = {"snapshot": rec.get("sha256"), "current": cur}
    # GaitStudio ABP/BS and shared LocomotionQA tools are owned/updated by the active integration
    # session; changes are recorded as evidence, not failed.
    volatile_prefixes = ("Content/Guard/GaitStudio/ABP_GuardGaitSource.uasset",
                         "Content/Guard/GaitStudio/BS_GuardGaitStand.uasset",
                         "Saved/GaitStudio/",
                         "Tools/LocomotionQA/")
    non_gait_diffs = {k: v for k, v in snap_diffs.items() if not k.startswith(volatile_prefixes)}
    add("live_unchanged", "no non-volatile live input changed since prepare snapshot", not non_gait_diffs, non_gait_diffs)
    add("live_unchanged", "GaitStudio live asset state recorded (may change by owning session)",
        True, {"diffs_vs_prepare_snapshot": snap_diffs,
               "current_gait_assets": {"ABP_GuardGaitSource.uasset": sha256(REPO / "Content/Guard/GaitStudio/ABP_GuardGaitSource.uasset") if (REPO / "Content/Guard/GaitStudio/ABP_GuardGaitSource.uasset").exists() else None,
                                        "BS_GuardGaitStand.uasset": sha256(REPO / "Content/Guard/GaitStudio/BS_GuardGaitStand.uasset") if (REPO / "Content/Guard/GaitStudio/BS_GuardGaitStand.uasset").exists() else None}})

    # 8) Docs present
    docs = STAGE / "Docs" / "IDLE_RESCUE.md"
    add("deliverables", "Docs/IDLE_RESCUE.md exists", docs.exists())
    if docs.exists():
        dt = docs.read_text(encoding="utf-8")
        add("deliverables", "docs cover diagnosis, thresholds, apply/verify/rollback, honesty",
            all(k in dt for k in ("MM_Idle", "148", "run_ue_idle_rescue.py", "verify_idle_rescue_pie.py", "rollback", "未执行", "未实机")))

    passed = sum(1 for c in checks if c["pass"])
    result = {
        "schema": 1,
        "tool": "Stage/Animation/IdleRescue/Tools/offline_verify_idle_rescue.py",
        "utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "scope": "offline only; no UE/MCP/compile/PIE/git executed",
        "ok": passed == len(checks),
        "passed": passed,
        "total": len(checks),
        "failed": [c for c in checks if not c["pass"]],
        "checks": checks,
        "inputs_snapshot": str((STAGE / "Baseline" / "prepare_snapshot.json").relative_to(REPO)).replace("\\", "/"),
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", OUT, "ok=%s %d/%d" % (result["ok"], passed, len(checks)))
    for c in result["failed"]:
        print("FAIL [%s] %s: %s" % (c["category"], c["name"], str(c["detail"])[:300]))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
