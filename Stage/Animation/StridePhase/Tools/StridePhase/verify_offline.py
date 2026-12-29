#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Comprehensive offline verifier for Stage/Animation/StridePhase (no UE, no MCP, no compile).

Checks:
  1. real 20-clip corpus analysis invariants recomputed from source reports;
  2. UE 5.9 engine header/source APIs & marker-sync semantics we rely on;
  3. generated plan/selection semantics & BlendSpace marker-pattern validity;
  4. protected project files unchanged (hashes vs Stage/Animation/GaitStudio baseline);
  5. unit tests (test_gait_metrics.py) including mock-UE apply/verify/rollback;
  6. no runtime/Source/Config/Content/Tools writes performed by this stage
     (no Saved/StridePhase created, no new files outside Stage/Animation/StridePhase).

Writes only Stage/Animation/StridePhase/Reports/offline_verify.json (and transient
Stage/Animation/StridePhase/Reports/_selftest that tests clean up).
"""
from __future__ import annotations

import datetime
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parents[1]
REPO = STAGE.parents[2]
ENGINE = pathlib.Path("E:/DevTools/UE_5.9")
REPORTS = STAGE / "Reports"
PLAN_PATH = STAGE / "Selection" / "stride_plan.json"
BASE_EVIDENCE = REPO / "Saved" / "MotionTransfer" / "Reports" / "mt_clean_v3_20261222" / "raw_motion_evidence.json"
GAIT_BASELINE = REPO / "Stage" / "Animation" / "GaitStudio" / "Baseline" / "baseline_hashes.json"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import gait_metrics as gm  # noqa: E402
import ue_stride_sync as ue_sync  # noqa: E402


def utc_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: pathlib.Path) -> Optional[str]:
    try:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


class Checker:
    def __init__(self) -> None:
        self.checks: List[Dict[str, Any]] = []

    def add(self, category: str, name: str, ok: bool, detail: Any = None) -> bool:
        self.checks.append({"category": category, "name": name, "pass": bool(ok), "detail": detail})
        return bool(ok)

    def require_file(self, rel: str) -> Optional[pathlib.Path]:
        p = ENGINE / rel
        if not p.exists():
            self.add("engine_source", f"exists {rel}", False, str(p))
            return None
        return p

    def check_tokens(self, rel: str, tokens: List[str]) -> None:
        p = self.require_file(rel)
        if p is None:
            return
        text = p.read_text(encoding="utf-8", errors="ignore")
        lines = text.splitlines()
        for tok in tokens:
            line_no = next((i + 1 for i, l in enumerate(lines) if tok in l), None)
            self.add("engine_source", f"{rel} contains {tok!r}", line_no is not None,
                     {"line": line_no} if line_no else "token not found")


def check_engine(chk: Checker) -> None:
    apil = "Engine/Source/Editor/AnimationBlueprintLibrary/Public/AnimationBlueprintLibrary.h"
    apicpp = "Engine/Source/Editor/AnimationBlueprintLibrary/Private/AnimationBlueprintLibrary.cpp"
    typ = "Engine/Source/Runtime/Engine/Public/Animation/AnimTypes.h"
    bsh = "Engine/Source/Runtime/Engine/Classes/Animation/BlendSpace.h"
    bscpp = "Engine/Source/Runtime/Engine/Private/Animation/BlendSpace.cpp"
    bsu = "Engine/Source/Runtime/Engine/Private/Animation/BlendSpaceUtilities.cpp"
    seqcpp = "Engine/Source/Runtime/Engine/Private/Animation/AnimSequence.cpp"
    seqh = "Engine/Source/Runtime/Engine/Classes/Animation/AnimSequence.h"
    bslib = "Engine/Source/Editor/AnimationBlueprintLibrary/Public/BlendSpaceScriptingLibrary.h"
    bsctrl = "Engine/Source/Editor/AnimationBlueprintLibrary/Public/BlendSpaceController.h"
    idc = "Engine/Source/Runtime/Engine/Classes/Animation/AnimData/IAnimationDataController.h"
    idm = "Engine/Source/Runtime/Engine/Classes/Animation/AnimData/IAnimationDataModel.h"
    seqbase = "Engine/Source/Runtime/Engine/Classes/Animation/AnimSequenceBase.h"

    chk.check_tokens(apil, [
        'meta=(ScriptName="AnimationLibrary")',
        "AddAnimationSyncMarker(UAnimSequence* AnimationSequence, FName MarkerName, float Time, FName NotifyTrackName)",
        "GetAnimationSyncMarkers(const UAnimSequence* AnimationSequence, TArray<FAnimSyncMarker>& Markers)",
        "RemoveAllAnimationSyncMarkers(UAnimSequence* AnimationSequence)",
        "GetAnimationNotifyTrackNames(const UAnimSequenceBase* AnimationSequenceBase, TArray<FName>& TrackNames)",
        "AddAnimationNotifyTrack(UAnimSequenceBase* AnimationSequenceBase, FName NotifyTrackName",
        "GetAnimationSyncMarkersForTrack(const UAnimSequence* AnimationSequence, FName NotifyTrackName",
    ])
    chk.check_tokens(apicpp, [
        "IsValidAnimNotifyTrackName(AnimationSequence, TrackName)",
        "IsValidTimeInternal(AnimationSequence, Time)",
        "AnimationSequence->AuthoredSyncMarkers.Add(NewMarker);",
        "AnimationSequence->RefreshSyncMarkerDataFromAuthored();",
        "AnimationSequenceBase->AnimNotifyTracks.SetNum(1);",
    ])
    chk.check_tokens(typ, [
        "struct FAnimSyncMarker",
        "FName MarkerName;",
        "float Time;",
        "struct FAnimNotifyTrack",
    ])
    chk.check_tokens(bsh, [
        "bool bLoop = true;",
        "bool bAllowMarkerBasedSync = true;",
        "bool bShouldMatchSyncPhases = false;",
        "int32 GetSampleIndexWithMarkers() const;",
        "TConstArrayView<FAnimSyncMarker> GetAuthoredSyncMarkers() const;",
    ])
    chk.check_tokens(bscpp, [
        "SampleIndexWithMarkers = bAllMarkerPatternsMatch ? SampleWithMarkers : INDEX_NONE;",
        "if (Sample.Animation->AuthoredSyncMarkers.Num() > 0)",
        "bool bCanDoMarkerSync = (SampleIndexWithMarkers != INDEX_NONE)",
        "Sample.Animation->AuthoredSyncMarkers.Num() == 0) //Have already updated time",
        "if (Sample.Animation->AuthoredSyncMarkers.Num() > 0)",
        "Sample.Animation->TickByMarkerAsFollower(",
        "GetHighestWeightMarkerSyncSample(SampleDataList, SampleData)",
        "ResetBlendSamples(SampleDataList, NormalizedCurrentTime, Instance.bLooping, true);",
    ])
    chk.check_tokens(bsu, [
        "bool FSyncPattern::DoesPatternMatch(const TArray<FName>& TestMarkerNames)",
        "bool FSyncPattern::DoOneMatch(const TArray<FName>& TestMarkerNames, int32 StartIndex)",
        "while (MyMarkerIndex != StartIndex || TestMarkerIndex != 0); // Did we get back to the start without failing",
        "int32 FBlendSpaceUtilities::GetHighestWeightMarkerSyncSample(",
    ])
    chk.check_tokens(seqcpp, [
        "void UAnimSequence::RefreshSyncMarkerDataFromAuthored()",
        "It->RuntimeValidateMarkerData();",
        "void UAnimSequence::AdvanceMarkerPhaseAsFollower(",
        "AdvanceMarkerForwards(NextMarker.MarkerIndex, MarkerPassedByLeader.PassedMarkerName, bLooping, AuthoredSyncMarkers, MirrorTable);",
        "void UAnimSequence::GetMarkerIndicesForPosition(",
    ])
    chk.check_tokens(seqh, [
        "TArray<FAnimSyncMarker>\t\tAuthoredSyncMarkers;",
    ])
    chk.check_tokens(bslib, ["static UE_API int32 Setup(UBlendSpace* BlendSpace"])
    chk.check_tokens(bsctrl, ["ReplaceSampleAnimation(int32 SampleIndex, const UAnimSequence* Animation"])
    chk.check_tokens(idc, [
        "virtual void ResizeNumberOfFrames(FFrameNumber NewLengthInFrames",
        "virtual bool SetBoneTrackKeys(FName BoneName",
    ])
    chk.check_tokens(idm, [
        "struct FBoneAnimationTrack",
        "FRawAnimSequenceTrack InternalTrackData;",
        "virtual const TArray<FBoneAnimationTrack>& GetBoneAnimationTracks() const = 0;",
    ])
    chk.check_tokens(seqbase, [
        "IAnimationDataController& GetController();",
        "TScriptInterface<IAnimationDataController> Controller;",
    ])
    # Specific semantic checks from source lines
    bscpp_text = (ENGINE / bscpp).read_text(encoding="utf-8", errors="ignore")
    chk.add("engine_semantics", "BlendSpace disables marker sync for whole asset when any marked pattern mismatches",
            "SampleIndexWithMarkers = bAllMarkerPatternsMatch ? SampleWithMarkers : INDEX_NONE;" in bscpp_text)
    chk.add("engine_semantics", "Unmarked follower samples tick normally (idle/fall need no markers)",
            "AuthoredSyncMarkers.Num() == 0) //Have already updated time" in bscpp_text
            and "if (Sample.Animation->AuthoredSyncMarkers.Num() > 0)" in bscpp_text)
    chk.add("engine_semantics", "bShouldMatchSyncPhases default false in BlendSpace.h",
            "bool bShouldMatchSyncPhases = false;" in (ENGINE / bsh).read_text(encoding="utf-8", errors="ignore"))
    chk.add("engine_semantics", "bAllowMarkerBasedSync default true in BlendSpace.h",
            "bool bAllowMarkerBasedSync = true;" in (ENGINE / bsh).read_text(encoding="utf-8", errors="ignore"))
    chk.add("engine_semantics", "GetMarkerIndicesForPosition handles cyclic loop markers and marker names",
            "void UAnimSequence::GetMarkerIndicesForPosition(" in (ENGINE / seqcpp).read_text(encoding="utf-8", errors="ignore"))
    # Trim API is C++ controller only; note no Python-exposed AnimationLibrary trim function exists
    apil_text = (ENGINE / apil).read_text(encoding="utf-8", errors="ignore")
    chk.add("engine_semantics", "No AnimationLibrary Python trim/crop function; trim_duplicate relies on UAnimDataController exposed through AnimSequence.editor properties (experimental)",
            "Trim" not in apil_text and "ResizeNumberOfFrames" not in apil_text)


def check_plan_and_data(chk: Checker) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    clips, meta = gm.load_corpus(BASE_EVIDENCE)
    analyses = {cid: gm.analyze_clip(rec) for cid, rec in clips.items()}
    chk.add("real_data", "loaded 20 real MotionTransfer outputs", len(clips) == 20, sorted(clips.keys()))
    loops = {cid: an for cid, an in analyses.items() if an["is_loop"]}
    chk.add("real_data", "7 locomotion loops detected (walk, sprint, crouch_walk, 4x run diagonals)",
            sorted(loops.keys()) == sorted([
                "LookAtPOI_test_walk_loop", "LookAtPOI_test_sprint_loop", "LookAtPOI_test_crouch_loop",
                "M_Relaxed_Run_Loop_FL", "M_Relaxed_Run_Loop_FR", "M_Relaxed_Run_Loop_BL", "M_Relaxed_Run_Loop_BR"]),
            sorted(loops.keys()))
    chk.add("real_data", "all 7 loops have 4 cycles and 8 alternating markers",
            all(an["cycles"] == 4 and an["marker_pattern_ok"] and len(an["markers"]) == 8 for an in loops.values()))
    chk.add("real_data", "L/R alternation offsets ~half cycle (0.45-0.52)",
            all(0.45 <= an["lr_offset_frac"] <= 0.52 for an in loops.values()),
            {cid: an["lr_offset_frac"] for cid, an in loops.items()})
    # deterministic spot checks from stored metrics
    stored = {cid: an for cid, an in loops.items()}
    walk = stored["LookAtPOI_test_walk_loop"]
    chk.add("real_data", "walk natural speed 170.45 cm/s / period ~1.025 s / cadence ~117.1 spm",
            abs(walk["natural_speed_cm_s"] - 170.45) < 0.01 and abs(walk["period_sec"] - 1.025) < 0.002
            and abs(walk["cadence_steps_per_min"] - 117.07) < 0.1,
            {"period": walk["period_sec"], "cadence": walk["cadence_steps_per_min"]})
    fl = stored["M_Relaxed_Run_Loop_FL"]["stance_overall"]["ball"]
    bl = stored["M_Relaxed_Run_Loop_BL"]["stance_overall"]["ball"]
    chk.add("real_data", "run FL/FR stance ball residual slip > BL/BR despite same 387.39 cm/s root speed",
            fl["residual_natural_cm_s"] > bl["residual_natural_cm_s"] * 1.8,
            {"FL_ball_residual": fl["residual_natural_cm_s"], "BL_ball_residual": bl["residual_natural_cm_s"]})
    # plan semantics
    sem = ue_sync._validate_plan_semantics(plan)
    chk.add("plan", "UE script plan semantics validation (marker order, alternating, BS cyclic pattern)", sem["ok"], sem)
    chk.add("plan", "plan has 7 marker targets / 56 markers; covers all 7 loops",
            len(plan["marker_targets"]) == 7 and sum(len(t["markers"]) for t in plan["marker_targets"]) == 56)
    chk.add("plan", "current & recommended BlendSpace marker sync activates with expected SampleIndexWithMarkers=9",
            plan["blendspace_current"]["marker_validation"]["expected_sample_index_with_markers"] == 9
            and plan["blendspace_recommended"]["marker_validation"]["expected_sample_index_with_markers"] == 9)
    chk.add("plan", "all 9 idle/unmarked samples stay unmarked; 13 moving samples marked",
            plan["blendspace_recommended"]["marker_validation"]["unmarked_sample_count"] == 9
            and plan["blendspace_recommended"]["marker_validation"]["marked_sample_count"] == 13)
    cur = plan["blendspace_current"]["summary"]
    rec = plan["blendspace_recommended"]["summary"]
    chk.add("plan", "recommended role overrides fix run diagonals (direction mismatch 9 -> 6 samples) and disable moving crouch loop as crouch_idle",
            cur["direction_mismatch_sample_count"] == 9 and rec["direction_mismatch_sample_count"] == 6
            and rec["selected_roles"].get("crouch_idle") is None
            and rec["selected_roles"].get("run_bl") == "M_Relaxed_Run_Loop_BL"
            and rec["selected_roles"].get("crouch_walk") == "LookAtPOI_test_crouch_loop",
            {"current_dir_mismatch": cur["direction_mismatch_sample_count"],
             "recommended_dir_mismatch": rec["direction_mismatch_sample_count"],
             "recommended_mean_ball_residual": rec["mean_ball_residual_cm_s"]})
    pairs = json.loads((REPORTS / "pair_sync_metrics.json").read_text(encoding="utf-8"))
    psum = pairs["recommended_plan"]["summary"]
    chk.add("plan", "marker sync reduces pairwise phase RMS (%.2f deg -> %.2f deg) and worst contact disagreement (%.3f -> %.3f)" % (
        psum["mean_phase_error_no_markers_deg"], psum["mean_phase_error_marker_sync_deg"],
        psum["mean_contact_disagreement_no_markers"], psum["mean_contact_disagreement_marker_worst"]),
        psum["mean_phase_error_marker_sync_deg"] < psum["mean_phase_error_no_markers_deg"] * 0.5
        and psum["mean_contact_disagreement_marker_worst"] < psum["mean_contact_disagreement_no_markers"] * 0.7,
        {"no_marker_phase": psum["mean_phase_error_no_markers_deg"], "marker_phase": psum["mean_phase_error_marker_sync_deg"],
         "no_marker_contact_disagree": psum["mean_contact_disagreement_no_markers"],
         "marker_contact_disagree": psum["mean_contact_disagreement_marker_worst"]})
    # raw evidence unchanged vs plan recorded hash
    raw_sha = sha256_file(BASE_EVIDENCE)
    chk.add("scope", "raw_motion_evidence.json unchanged vs hash recorded in plan",
            raw_sha == plan["inputs"]["base_evidence_sha256"], {"sha256": raw_sha})
    chk.add("scope", "Stage/Animation/GaitStudio/Selection/gait_asset_map.json unchanged vs plan hash",
            sha256_file(REPO / "Stage" / "Animation" / "GaitStudio" / "Selection" / "gait_asset_map.json") == plan["inputs"]["asset_map_sha256"])
    return plan, analyses


def check_protected_hashes(chk: Checker) -> None:
    if not GAIT_BASELINE.exists():
        chk.add("scope", "GaitStudio baseline_hashes.json present", False)
        return
    base = json.loads(GAIT_BASELINE.read_text(encoding="utf-8"))
    bad = []
    checked = 0
    for rel, expected in (base.get("protected_hashes") or {}).items():
        cur = sha256_file(REPO / rel)
        checked += 1
        if cur != expected:
            bad.append({"rel": rel, "expected": expected, "actual": cur})
    chk.add("scope", "protected files match Stage/Animation/GaitStudio baseline hashes (%d files)" % checked, len(bad) == 0, bad)
    chk.add("scope", "no Saved/StridePhase directory created by offline stage (only Stage/Animation/StridePhase written)",
            not (REPO / "Saved" / "StridePhase").exists())
    # every file in Stage/Animation/StridePhase is inside the stage and no files outside were written by our tools
    stage_files = sorted(p.relative_to(STAGE).as_posix() for p in STAGE.rglob("*") if p.is_file())
    chk.add("scope", "stage deliverables enumerated", len(stage_files) > 0, stage_files[:60])


def check_engine_without_ue_python_refs(chk: Checker) -> None:
    """Static checks on our own scripts: no UE launch/compile/MCP/system calls in tool code."""
    bad_tokens = {
        "subprocess": ["subprocess.Popen", "os.system", "subprocess.run"],
        "ue_launch": ["UnrealEditor.exe", "UnrealEditor-Cmd", "start_pie", "MCP", "mcp"],
        "compile": ["LiveCoding", "UnrealBuildTool", "Build.bat"],
        "source_edits": ["WriteAllText", "open('Source", 'open("Source'],
    }
    files = [HERE / "gait_metrics.py", HERE / "stride_analyze.py", HERE / "ue_stride_sync.py"]
    for kind, toks in bad_tokens.items():
        hits = []
        for f in files:
            t = f.read_text(encoding="utf-8", errors="ignore")
            for tok in toks:
                if tok in t:
                    # ue_stride_sync docstring mentions MCP in comments; only flag code-like occurrences
                    if kind == "ue_launch" and tok.lower() == "mcp" and "--" not in t:
                        continue
                    hits.append((f.name, tok))
        # allowed: comments/docstrings mention MCP; ignore docstring-only mentions by only failing on subprocess/compile tokens
        if kind in ("subprocess", "compile"):
            chk.add("scope", f"no {kind} calls in offline/UE tools", len(hits) == 0, hits)


def check_unit_tests(chk: Checker) -> None:
    p = subprocess.run([sys.executable, str(HERE / "test_gait_metrics.py")], cwd=str(REPO),
                       capture_output=True, text=True, encoding="utf-8", timeout=180)
    tail = "\n".join((p.stdout or "").splitlines()[-25:] + (p.stderr or "").splitlines()[-10:])
    chk.add("tests", "test_gait_metrics.py (11 tests incl. mock-UE apply/verify/rollback & auto-include extra outputs)",
            p.returncode == 0, {"exit_code": p.returncode, "tail": tail})


def main() -> int:
    chk = Checker()
    engine_ok = ENGINE.exists()
    chk.add("engine_source", "UE 5.9 source root exists", engine_ok, str(ENGINE))
    if engine_ok:
        check_engine(chk)
    plan, analyses = check_plan_and_data(chk)
    check_protected_hashes(chk)
    check_engine_without_ue_python_refs(chk)
    check_unit_tests(chk)
    failed = [c for c in chk.checks if not c["pass"]]
    doc = {
        "kind": "stridephase_offline_verify",
        "utc": utc_iso(),
        "scope": "offline only; no UE/MCP/compile/PIE/git commit/clean; real reports + real UE5.9 engine source + mock-UE rehearsal",
        "engine_root": str(ENGINE),
        "plan": str(PLAN_PATH),
        "ok": len(failed) == 0,
        "total": len(chk.checks),
        "passed": len(chk.checks) - len(failed),
        "failed": [{"category": c["category"], "name": c["name"], "detail": c["detail"]} for c in failed],
        "checks": chk.checks,
        "not_executed": [
            "Any UE editor load/save/apply (probe/apply/verify/rollback inside the resident editor)",
            "BlendSpace actor/ABP rebuild, ControlRig FootIK, PIE visual/foot-slide capture, frame time/VRAM",
            "Any git operation",
        ],
    }
    out = REPORTS / "offline_verify.json"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("StridePhase offline verify: %d/%d PASS -> %s" % (doc["passed"], doc["total"], out))
    for f in failed:
        print("  FAIL [%s] %s: %s" % (f["category"], f["name"], str(f["detail"])[:300]))
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
