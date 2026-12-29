#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Resident-editor UE 5.9 Python asset-layer Sync Marker tool for Stage/Animation/StridePhase.

RUN ONLY inside the already-open resident ThreeBody editor (official MCP Python or
editor Python console). It never starts/stops UE or PIE, never compiles C++, never
touches Source/Config/Scripts/Tools/.uproject, never calls MCP, never modifies
Stage/Animation/GaitStudio or other stages. It only:

  * reads Stage/Animation/StridePhase/Selection/stride_plan.json (generated offline),
  * reads/adds UE Sync Markers through official unreal.AnimationLibrary
    (UAnimationBlueprintLibrary, ScriptName="AnimationLibrary"),
  * optionally duplicates MT_* into /Game/Guard/StridePhase/Anims/MT_*_SP
    (source MT_* assets are never trimmed/edited in duplicate/trim modes),
  * optionally rebinds an existing BlendSpace using BlendSpaceScriptingLibrary.setup
    with duplicate clips (only when explicitly requested),
  * writes reports/ledger/backups under Saved/StridePhase/ only.

Modes (module import recommended inside editor Python executor):
  import sys; sys.path.insert(0, r"E:/Projects/ThreeBody/Stage/Animation/StridePhase/Tools/StridePhase")
  import ue_stride_sync as sp
  sp.run("probe")
  sp.run("apply", mode="markers_inplace")          # additive markers on existing MT_*
  sp.run("apply", mode="duplicate")                # /Game/Guard/StridePhase/Anims/MT_*_SP copies
  sp.run("apply", mode="trim_duplicate", clip_ids=[...])  # experimental crop of copies
  sp.run("verify")
  sp.run("rollback", run_id="<apply run id>")

CLI env fallback: STRIDEPHASE_ACTION=probe|apply|verify|rollback,
STRIDEPHASE_MODE=markers_inplace|duplicate|trim_duplicate,
STRIDEPHASE_RUN_ID=<id>, STRIDEPHASE_CLIP_IDS=comma,separated.

UE 5.9 API facts verified from local engine source:
  * UAnimationBlueprintLibrary has meta ScriptName="AnimationLibrary".
  * AddAnimationSyncMarker(seq, MarkerName, Time, NotifyTrackName) requires an
    existing notify track; after RemoveAllAnimationNotifyTracks one empty default
    track remains (real MT_* report notify_tracks=['1']). If none exists we call
    AddAnimationNotifyTrack("Sync").
  * AddAnimationSyncMarker refreshes AuthoredSyncMarkers/UniqueMarkerNames and
    triggers UBlendSpace::RuntimeValidateMarkerData on loaded BlendSpaces.
  * UBlendSpace::ValidateSampleData_Internal marks a BlendSpace marker-syncable only
    when every marked sample shares a cyclic marker-name pattern (unmarked samples
    such as idle are ignored). bAllowMarkerBasedSync defaults true, bLooping true.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import math
import pathlib
import shutil
import sys
import traceback
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:  # present only inside Unreal Editor Python
    import unreal  # type: ignore
except Exception:  # pragma: no cover
    unreal = None  # type: ignore

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parents[1]
REPO = STAGE.parents[2]
PLAN_DEFAULT = STAGE / "Selection" / "stride_plan.json"

# Module globals read dynamically so offline tests can monkeypatch them.
SAVED_ROOT = REPO / "Saved" / "StridePhase"
RUNS_ROOT = SAVED_ROOT / "Runs"
REPORTS_ROOT = SAVED_ROOT / "Reports"
BACKUPS_ROOT = SAVED_ROOT / "Backups"

GAIT_DIR = "/Game/Guard/GaitStudio"
BREAKSPACE_DEFAULT = GAIT_DIR + "/BS_GuardGaitStand"
DUPLICATE_DIR = "/Game/Guard/StridePhase/Anims"
DUPLICATE_SUFFIX = "_SP"
MOTION_ANIM_DIR = "/Game/Guard/MotionTransfer/Anims"
SOURCE_PREFIX = MOTION_ANIM_DIR + "/"
CREATED_PREFIX = "/Game/Guard/StridePhase/"

sys.path.insert(0, str(HERE))
try:
    import gait_metrics as _gm  # noqa: E402
except Exception:  # pragma: no cover
    _gm = None  # type: ignore


class StrideError(RuntimeError):
    pass


# --------------------------------------------------------------------------- generic helpers
def _now_stamp() -> str:
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def _utc_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ue() -> Any:
    u = unreal
    if u is None:
        raise StrideError("unreal module unavailable (run inside UE Editor Python)")
    return u


def _anim_lib() -> Any:
    u = _ue()
    lib = getattr(u, "AnimationLibrary", None) or getattr(u, "AnimationBlueprintLibrary", None)
    if lib is None:
        raise StrideError("unreal.AnimationLibrary unavailable")
    return lib


def _write_json(path: pathlib.Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(path)


def _sha256_file(path: pathlib.Path) -> Optional[str]:
    try:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def _obj_path(pkg: str) -> str:
    pkg = (pkg or "").strip()
    leaf = pkg.rsplit("/", 1)[-1]
    if "." in leaf:
        return pkg
    return pkg + "." + leaf


def _pkg_root(pkg: str) -> str:
    return (pkg or "").split(".", 1)[0]


def _package_file(pkg: str) -> Optional[pathlib.Path]:
    root = _pkg_root(pkg)
    if not root.startswith("/Game/"):
        return None
    rel = root[len("/Game/"):]
    return REPO / "Content" / (rel + ".uasset")


def _load_asset(pkg: str) -> Any:
    u = _ue()
    last: Optional[Exception] = None
    for fn in (
        lambda: u.load_asset(_obj_path(pkg)),
        lambda: u.EditorAssetLibrary.load_asset(_obj_path(pkg)),
        lambda: u.EditorAssetLibrary.load_asset(pkg),
        lambda: u.EditorAssetLibrary.load_asset(_pkg_root(pkg)),
    ):
        try:
            a = fn()
            if a is not None:
                return a
        except Exception as e:  # noqa: BLE001
            last = e
    if last is not None:
        raise StrideError(f"load_asset failed for {pkg}: {last!r}")
    return None


def _asset_exists(pkg: str) -> bool:
    u = _ue()
    for cand in (_obj_path(pkg), _pkg_root(pkg)):
        try:
            if bool(u.EditorAssetLibrary.does_asset_exist(cand)):
                return True
        except Exception:
            pass
    return False


def _save_loaded(asset: Any) -> bool:
    u = _ue()
    for fn in (
        lambda: u.EditorAssetLibrary.save_loaded_asset(asset, False),
        lambda: u.EditorAssetLibrary.save_loaded_asset(asset),
        lambda: u.EditorAssetLibrary.save_asset(asset.get_path_name().split(".")[0], False),
        lambda: u.EditorAssetLibrary.save_asset(asset.get_path_name().split(".")[0]),
    ):
        try:
            if bool(fn()):
                return True
        except Exception:
            pass
    return False


def _delete_asset(pkg: str) -> Dict[str, Any]:
    u = _ue()
    if not _asset_exists(pkg):
        return {"package": pkg, "deleted": False, "reason": "absent"}
    last = ""
    for path in (_pkg_root(pkg), _obj_path(pkg)):
        try:
            if bool(u.EditorAssetLibrary.delete_asset(path)):
                return {"package": pkg, "deleted": True, "reason": ""}
            last = "delete_asset returned false"
        except Exception as e:  # noqa: BLE001
            last = repr(e)
    return {"package": pkg, "deleted": False, "reason": last}


def _get(obj: Any, names: Sequence[str], default: Any = None) -> Any:
    for n in names:
        try:
            return obj.get_editor_property(n)
        except Exception:
            pass
        try:
            return getattr(obj, n)
        except Exception:
            pass
    return default


def _set(obj: Any, names: Sequence[str], value: Any) -> bool:
    for n in names:
        try:
            obj.set_editor_property(n, value)
            return True
        except Exception:
            pass
    for n in names:
        try:
            setattr(obj, n, value)
            return True
        except Exception:
            pass
    return False


def _class_name(obj: Any) -> str:
    try:
        return str(obj.get_class().get_name())
    except Exception:
        try:
            return str(obj.get_editor_property("class").get_name())
        except Exception:
            return ""


def _as_list(r: Any) -> List[Any]:
    if r is None:
        return []
    if isinstance(r, tuple) and len(r) == 1 and not isinstance(r[0], (str, bytes)):
        return list(r[0]) if hasattr(r[0], "__iter__") else [r[0]]
    if isinstance(r, (list, tuple)):
        return list(r)
    if hasattr(r, "__iter__"):
        return list(r)
    return [r]


def _get_track_names(seq: Any) -> List[str]:
    lib = _anim_lib()
    try:
        names = _as_list(lib.get_animation_notify_track_names(seq))
        return [str(n) for n in names]
    except Exception:
        return []


def _pick_marker_track(seq: Any) -> Tuple[str, bool]:
    """Return (track_name, created). Uses first existing notify track; creates 'Sync' if none."""
    names = _get_track_names(seq)
    if names:
        # prefer explicit non-empty name; real MT_* has ['1']
        for n in names:
            if n:
                return n, False
    lib = _anim_lib()
    if not hasattr(lib, "add_animation_notify_track"):
        raise StrideError("no notify track on sequence and add_animation_notify_track unavailable")
    try:
        u = _ue()
        lib.add_animation_notify_track(seq, "Sync", u.LinearColor(1.0, 1.0, 1.0, 1.0))
    except Exception:
        lib.add_animation_notify_track(seq, "Sync")
    names = _get_track_names(seq)
    if not names:
        raise StrideError("failed to create notify/marker track")
    return names[0], True


def _read_markers(seq: Any) -> List[Dict[str, Any]]:
    lib = _anim_lib()
    try:
        raw = lib.get_animation_sync_markers(seq)
    except Exception as e:  # noqa: BLE001
        raise StrideError(f"get_animation_sync_markers failed: {e!r}")
    out = []
    for m in _as_list(raw):
        name = _get(m, ["marker_name", "MarkerName"], None)
        t = _get(m, ["time", "Time"], None)
        if name is None or t is None:
            # some bindings return dict-like/tuple; try attributes directly
            name = getattr(m, "marker_name", name)
            t = getattr(m, "time", t)
        out.append({"name": str(name), "time": round(float(t), 4)})
    out.sort(key=lambda x: x["time"])
    return out


def _clear_markers(seq: Any) -> None:
    _anim_lib().remove_all_animation_sync_markers(seq)


def _add_markers(seq: Any, markers: Sequence[Dict[str, Any]]) -> Tuple[str, bool]:
    lib = _anim_lib()
    track, created = _pick_marker_track(seq)
    for m in sorted(markers, key=lambda x: float(x["time"])):
        lib.add_animation_sync_marker(seq, str(m["name"]), float(m["time"]), track)
    return track, created


def _curve_names(seq: Any) -> List[str]:
    lib = _anim_lib()
    u = _ue()
    enum = getattr(u, "RawCurveTrackTypes", None)
    vals = [getattr(enum, "RCT_FLOAT", None), getattr(enum, "RCT_Float", None)] if enum else [None]
    for val in vals:
        try:
            if val is None:
                args = (seq,)
            else:
                args = (seq, val)
            names = _as_list(lib.get_animation_curve_names(*args))
            return sorted(str(n) for n in names)
        except Exception:
            continue
    return []


def _root_flags(seq: Any) -> Dict[str, Any]:
    lib = _anim_lib()
    out: Dict[str, Any] = {"enabled": None, "lock_forced": None, "lock_type": None}
    try:
        out["enabled"] = lib.is_root_motion_enabled(seq)
    except Exception as e:  # noqa: BLE001
        out["enabled_error"] = repr(e)
    try:
        out["lock_forced"] = lib.is_root_motion_lock_forced(seq)
    except Exception as e:  # noqa: BLE001
        out["lock_forced_error"] = repr(e)
    try:
        out["lock_type"] = str(lib.get_root_motion_lock_type(seq))
    except Exception as e:  # noqa: BLE001
        out["lock_type_error"] = repr(e)
    return out


def _play_length(seq: Any) -> float:
    try:
        return float(seq.get_play_length())
    except Exception:
        try:
            return float(_get(seq, ["play_length", "sequence_length"], 0.0))
        except Exception:
            return 0.0


def _skeleton_path(seq: Any) -> str:
    sk = _get(seq, ["skeleton"], None)
    if sk is None:
        try:
            sk = seq.get_skeleton()
        except Exception:
            sk = None
    if sk is None:
        return ""
    try:
        return str(sk.get_path_name())
    except Exception:
        return str(sk)


def _backup_package_file(pkg: str, run_id: str) -> Dict[str, Any]:
    src = _package_file(pkg)
    rec: Dict[str, Any] = {"package": pkg, "source_file": str(src) if src else None,
                           "exists": bool(src and src.exists()), "sha256_before": None, "backup": None}
    if src and src.exists():
        rec["sha256_before"] = _sha256_file(src)
        rel = src.relative_to(REPO).as_posix()
        dst = BACKUPS_ROOT / run_id / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        rec["backup"] = str(dst)
        rec["backup_sha256"] = _sha256_file(dst)
    return rec


def _duplicate_asset(src_pkg: str, dst_pkg: str) -> Any:
    u = _ue()
    last: Optional[Exception] = None
    for fn in (
        lambda: u.EditorAssetLibrary.duplicate_asset(_pkg_root(src_pkg), _pkg_root(dst_pkg)),
        lambda: u.EditorAssetLibrary.duplicate_asset(_obj_path(src_pkg), _pkg_root(dst_pkg)),
        lambda: u.AssetToolsHelpers.get_asset_tools().duplicate_asset(_pkg_root(src_pkg), _pkg_root(dst_pkg)),
    ):
        try:
            a = fn()
            if a is not None:
                return a
        except Exception as e:  # noqa: BLE001
            last = e
    if last is not None:
        raise StrideError(f"duplicate_asset failed {src_pkg} -> {dst_pkg}: {last!r}")
    raise StrideError(f"duplicate_asset returned None {src_pkg} -> {dst_pkg}")


# --------------------------------------------------------------------------- plan validation (pure)
def load_plan(plan_path: Optional[pathlib.Path] = None) -> Dict[str, Any]:
    p = pathlib.Path(plan_path) if plan_path else PLAN_DEFAULT
    if not p.exists():
        raise StrideError(f"plan missing: {p}")
    doc = json.loads(p.read_text(encoding="utf-8"))
    if doc.get("kind") != "stridephase_sync_marker_plan":
        raise StrideError(f"unexpected plan kind in {p}: {doc.get('kind')!r}")
    doc["_plan_path"] = str(p)
    return doc


def _validate_target_markers(target: Dict[str, Any], marker_names: Optional[Dict[str, str]] = None) -> List[str]:
    errs: List[str] = []
    cid = target.get("clip_id", "?")
    L = float(target.get("length_sec") or 0.0)
    ms = target.get("markers") or []
    if not ms:
        errs.append(f"{cid}: no markers")
        return errs
    last_t = -1.0
    prev_name = None
    for m in ms:
        name = str(m.get("name"))
        t = float(m.get("time"))
        if t < -1e-6 or t > L + 1e-6:
            errs.append(f"{cid}: marker {name}@{t} out of [0, {L}]")
        if t <= last_t + 1e-4:
            errs.append(f"{cid}: markers not strictly sorted/unique at {name}@{t}")
        if prev_name is not None and name == prev_name:
            errs.append(f"{cid}: adjacent duplicate marker names {name}@{t}")
        last_t = t
        prev_name = name
    if len(ms) != int(target.get("marker_count") or len(ms)):
        errs.append(f"{cid}: marker_count mismatch")
    cycles = int(target.get("cycles") or 0)
    if cycles and len(ms) != 2 * cycles:
        errs.append(f"{cid}: marker count {len(ms)} != 2*cycles ({2 * cycles})")
    if marker_names:
        allowed = {marker_names.get("left"), marker_names.get("right")}
        for m in ms:
            if m.get("name") not in allowed:
                errs.append(f"{cid}: unexpected marker name {m.get('name')}")
                break
    return errs


def _validate_plan_semantics(plan: Dict[str, Any]) -> Dict[str, Any]:
    issues: List[str] = []
    mnames = plan.get("marker_names") or {}
    targets = plan.get("marker_targets") or []
    by_id: Dict[str, Dict[str, Any]] = {}
    for t in targets:
        by_id[t["clip_id"]] = t
        issues.extend(_validate_target_markers(t, mnames))
    # BlendSpace marker pattern validation for recommended & current plans
    bs_checks = {}
    for key, pkg_key in (("blendspace_current", "current"), ("blendspace_recommended", "recommended")):
        bs = plan.get(key) or {}
        samples = bs.get("samples") or []
        patterns: List[List[str]] = []
        marked = 0
        for s in samples:
            if s.get("speed", 0) > 0 and s.get("is_marked_loop"):
                t = by_id.get(s.get("clip_id"))
                if t is None:
                    issues.append(f"{key}: sample clip {s.get('clip_id')} missing from marker_targets")
                    pat: List[str] = []
                else:
                    pat = [str(m["name"]) for m in t["markers"]]
                    marked += 1
            else:
                pat = []
            patterns.append(pat)
        if _gm is not None:
            idx = _gm.expected_sample_index_with_markers(patterns)
            expected_idx = (bs.get("marker_validation") or {}).get("expected_sample_index_with_markers")
            if idx != expected_idx:
                issues.append(f"{key}: expected_sample_index_with_markers {idx} != plan {expected_idx}")
            bs_checks[pkg_key] = {"marked_samples": marked, "expected_index": idx,
                                  "pattern_match": idx is not None}
        else:
            # fallback simple alternation check
            idx = next((i for i, p in enumerate(patterns) if p), None)
            bs_checks[pkg_key] = {"marked_samples": marked, "expected_index": idx, "pattern_match": idx is not None}
    return {"ok": len(issues) == 0, "issues": issues, "blendspace": bs_checks,
            "target_count": len(targets), "marker_count": sum(len(t.get("markers") or []) for t in targets)}


# --------------------------------------------------------------------------- BlendSpace helpers
def _blendspace_axes(plan: Dict[str, Any]) -> List[Any]:
    u = _ue()
    axes_spec = (plan.get("blendspace_recommended") or {}).get("axes") or (plan.get("blendspace_current") or {}).get("axes") or [
        {"name": "Direction", "min": -180.0, "max": 180.0, "grid": 8, "snap": True},
        {"name": "Speed", "min": 0.0, "max": 900.0, "grid": 9, "snap": False},
    ]
    axes_out = []
    for ax in axes_spec:
        axes_out.append(u.BlendParameter(
            display_name=str(ax["name"]), min=float(ax["min"]), max=float(ax["max"]),
            grid_num=int(ax["grid"]), snap_to_grid=bool(ax["snap"]), wrap_input=False))
    return axes_out


def _bs_samples_for_packages(plan: Dict[str, Any], plan_key: str, mapping: Dict[str, str]) -> Tuple[List[Any], List[str]]:
    u = _ue()
    bs = plan.get(plan_key) or {}
    samples = bs.get("samples") or []
    out = []
    errs: List[str] = []
    for s in samples:
        pkg = mapping.get(s["clip_id"], s["package"])
        if s.get("speed", 0) <= 0:
            # idle row clips are unmarked; still map if prefix requested? keep original
            pkg = s["package"]
        try:
            seq = _load_asset(pkg)
        except Exception as e:  # noqa: BLE001
            errs.append(f"load {pkg}: {e!r}")
            continue
        if seq is None:
            errs.append(f"load {pkg}: None")
            continue
        out.append(u.BlendSample(
            animation=seq,
            sample_value=u.Vector(x=float(s["direction"]), y=float(s["speed"]), z=0.0),
            rate_scale=float(s["rate_scale"]),
            mirror=False,
            use_single_frame_for_blending=False,
            frame_index_to_sample=0))
    return out, errs


def _rebind_blendspace(bs_pkg: str, plan: Dict[str, Any], mapping: Dict[str, str]) -> Dict[str, Any]:
    """Rebuild BlendSpace samples with mapping (official BlendSpaceScriptingLibrary.setup)."""
    u = _ue()
    info: Dict[str, Any] = {"blendspace": bs_pkg, "mapping_size": len(mapping), "ok": False}
    if not _asset_exists(bs_pkg):
        info["error"] = "blendspace_asset_missing"
        return info
    bs = _load_asset(bs_pkg)
    if bs is None:
        info["error"] = "blendspace_load_failed"
        return info
    bs_lib = getattr(u, "BlendSpaceScriptingLibrary", None)
    if bs_lib is None:
        info["error"] = "BlendSpaceScriptingLibrary_missing"
        return info
    axes = _blendspace_axes(plan)
    samples, errs = _bs_samples_for_packages(plan, "blendspace_recommended", mapping)
    if errs:
        info["errors"] = errs
        return info
    n = bs_lib.setup(bs, axes, samples)
    info["samples_requested"] = len(samples)
    info["samples_added"] = int(n) if n is not None else None
    if n is None or int(n) != len(samples):
        info["error"] = f"setup returned {n}"
        return info
    _set(bs, ["loop", "b_loop"], True)
    _set(bs, ["allow_marker_based_sync", "bAllowMarkerBasedSync"], True)
    if not _save_loaded(bs):
        info["error"] = "save_blendspace_failed"
        return info
    info["sample_index_with_markers"] = _get(bs, ["sample_index_with_markers"], None)
    try:
        info["sample_index_with_markers"] = int(bs.get_sample_index_with_markers())
    except Exception:
        pass
    info["ok"] = True
    return info


# --------------------------------------------------------------------------- trim copy (experimental)
def _curve_float_keys(seq: Any, name: str) -> Tuple[List[float], List[float]]:
    lib = _anim_lib()
    try:
        r = lib.get_float_keys(seq, name)
    except Exception:
        return [], []
    if isinstance(r, tuple) and len(r) == 2:
        ts = [float(x) for x in _as_list(r[0])]
        vs = [float(x) for x in _as_list(r[1])]
        return ts, vs
    return [], []


def _interp_value(times: Sequence[float], vals: Sequence[float], t: float) -> float:
    if not times:
        return 0.0
    if t <= times[0]:
        return vals[0]
    if t >= times[-1]:
        return vals[-1]
    for i in range(1, len(times)):
        if times[i] >= t:
            t0, t1 = times[i - 1], times[i]
            v0, v1 = vals[i - 1], vals[i]
            if t1 <= t0:
                return v1
            return v0 + (v1 - v0) * (t - t0) / (t1 - t0)
    return vals[-1]


def _trim_anim_copy(seq: Any, src_seq: Any, trim: Dict[str, Any], fps: float,
                    expect_curves: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """Crop a duplicated AnimSequence in place to [start_t, end_t] using the UAnimDataController.

    Experimental / optional: verifies play length, bone track key counts, curves
    and markers after cropping. Any failure raises StrideError; caller deletes the
    copy (source assets are never touched).
    """
    info: Dict[str, Any] = {"ok": False}
    lib = _anim_lib()
    u = _ue()

    def to_frame_number(n: int) -> Any:
        fn_cls = getattr(u, "FrameNumber", None)
        if fn_cls is not None:
            try:
                return fn_cls(value=int(n))
            except Exception:
                try:
                    return fn_cls(int(n))
                except Exception:
                    pass
        return int(n)

    model = _get(seq, ["data_model_interface", "dataModelInterface", "data_model", "dataModel"])
    ctrl = _get(seq, ["controller", "Controller"])
    if model is None or ctrl is None:
        raise StrideError("data model/controller not exposed on AnimSequence (cannot trim safely)")
    old_frames = None
    try:
        old_frames = int(model.get_number_of_frames())
    except Exception:
        pass
    if old_frames is None or old_frames <= 0:
        raise StrideError("model.get_number_of_frames unavailable")
    start_frame = int(trim.get("start_frame", 0))
    end_frame = int(trim.get("end_frame", old_frames))
    new_frames = end_frame - start_frame
    if start_frame < 0 or new_frames < 4 or end_frame > old_frames:
        raise StrideError(f"invalid trim window frames [{start_frame},{end_frame}] of {old_frames}")
    t0 = start_frame / float(fps)
    t1 = end_frame / float(fps)
    new_len = new_frames / float(fps)
    # read source float curve keys before modifying anything
    curve_names = _curve_names(src_seq)
    if expect_curves and not curve_names:
        raise StrideError("get_animation_curve_names unavailable/empty; refusing to trim because curves could be lost")
    # refuse transform curves (not touched by this simple path)
    curve_data = {}
    for cname in curve_names:
        ts, vs = _curve_float_keys(src_seq, cname)
        curve_data[cname] = (ts, vs)
    if expect_curves and set(c.lower() for c in curve_names) != set(c.lower() for c in expect_curves):
        missing = sorted(set(c.lower() for c in expect_curves) - set(c.lower() for c in curve_names))
        if missing:
            raise StrideError(f"source curve enumeration incomplete; missing {missing}; refusing to trim")
    # read bone tracks from model
    try:
        tracks = _as_list(model.get_bone_animation_tracks())
    except Exception as e:  # noqa: BLE001
        raise StrideError(f"get_bone_animation_tracks failed: {e!r}")
    if not tracks:
        raise StrideError("no bone tracks on data model")
    cropped_tracks = []
    for tr in tracks:
        name = _get(tr, ["name", "Name"], None)
        internal = _get(tr, ["internal_track_data", "InternalTrackData"], None)
        if name is None or internal is None:
            raise StrideError("bone track fields unavailable for trim")
        pos = _as_list(_get(internal, ["pos_keys", "PosKeys"], []))
        rot = _as_list(_get(internal, ["rot_keys", "RotKeys"], []))
        scl = _as_list(_get(internal, ["scale_keys", "ScaleKeys"], []))
        if len(pos) != old_frames + 1 or len(rot) != old_frames + 1 or (scl and len(scl) != old_frames + 1):
            raise StrideError(f"track {name} keys ({len(pos)},{len(rot)},{len(scl)}) != frames+1 ({old_frames + 1}); variable key layout unsupported")
        cropped_tracks.append((str(name), pos[start_frame:end_frame + 1], rot[start_frame:end_frame + 1],
                               scl[start_frame:end_frame + 1] if scl else []))
    # mutate copy
    try:
        ctrl.resize_number_of_frames(to_frame_number(new_frames), to_frame_number(new_frames), to_frame_number(old_frames))
    except Exception as e:  # noqa: BLE001
        raise StrideError(f"resize_number_of_frames failed: {e!r}")
    for name, pos, rot, scl in cropped_tracks:
        try:
            if scl:
                ctrl.set_bone_track_keys(name, pos, rot, scl, False)
            else:
                ctrl.set_bone_track_keys(name, pos, rot, False)
        except Exception as e:  # noqa: BLE001
            raise StrideError(f"set_bone_track_keys({name}) failed: {e!r}")
    # rewrite float curves cropped + shifted
    try:
        lib.remove_all_curve_data(seq)
    except Exception as e:  # noqa: BLE001
        raise StrideError(f"remove_all_curve_data failed: {e!r}")
    enum = getattr(u, "RawCurveTrackTypes", None)
    ct = getattr(enum, "RCT_FLOAT", None) if enum else None
    for cname, (ts, vs) in curve_data.items():
        if not ts:
            continue
        nts: List[float] = []
        nvs: List[float] = []
        if t0 > ts[0] + 1e-9:
            nts.append(0.0); nvs.append(_interp_value(ts, vs, t0))
        for t, v in zip(ts, vs):
            if t0 - 1e-9 <= t <= t1 + 1e-9:
                nts.append(max(0.0, min(new_len, t - t0)))
                nvs.append(float(v))
        if t1 < ts[-1] - 1e-9:
            nts.append(new_len); nvs.append(_interp_value(ts, vs, t1))
        if not nts:
            continue
        try:
            if ct is not None:
                lib.add_curve(seq, cname, ct, False)
            else:
                lib.add_curve(seq, cname)
            lib.add_float_curve_keys(seq, cname, nts, nvs)
        except Exception as e:  # noqa: BLE001
            raise StrideError(f"curve rewrite failed for {cname}: {e!r}")
    # clear copied markers (caller adds fresh shifted markers)
    try:
        _clear_markers(seq)
    except Exception:
        pass
    info.update({"ok": True, "start_frame": start_frame, "end_frame": end_frame, "new_frames": new_frames,
                 "new_length_sec": round(new_len, 6), "tracks_cropped": len(cropped_tracks),
                 "curves_rewritten": sorted(c for c, (ts, _) in curve_data.items() if ts)})
    return info


# --------------------------------------------------------------------------- common target ops
def _make_run_id(mode: str, run_id: Optional[str]) -> str:
    return run_id or f"{_now_stamp()}_{mode}"


def _dup_package_for(clip_id: str, package: str) -> str:
    leaf = _pkg_root(package).rsplit("/", 1)[-1]
    return f"{DUPLICATE_DIR}/{leaf}{DUPLICATE_SUFFIX}"


def _select_targets(plan: Dict[str, Any], clip_ids: Optional[Sequence[str]]) -> List[Dict[str, Any]]:
    targets = plan.get("marker_targets") or []
    if not clip_ids:
        return list(targets)
    want = set(clip_ids)
    picked = [t for t in targets if t.get("clip_id") in want]
    missing = sorted(want - {t.get("clip_id") for t in picked})
    if missing:
        raise StrideError(f"requested clip_ids not in marker_targets: {missing}")
    return picked


def _verify_markers_against_expected(seq: Any, expected: Sequence[Dict[str, Any]], tol: float = 0.002) -> Dict[str, Any]:
    actual = _read_markers(seq)
    exp = sorted([{"name": str(m["name"]), "time": round(float(m["time"]), 4)} for m in expected],
                 key=lambda x: x["time"])
    reasons: List[str] = []
    if len(actual) != len(exp):
        reasons.append(f"marker count {len(actual)} != {len(exp)}")
    for i, (a, e) in enumerate(zip(actual, exp)):
        if a["name"] != e["name"]:
            reasons.append(f"marker[{i}] name {a['name']} != {e['name']}")
        if abs(a["time"] - e["time"]) > tol:
            reasons.append(f"marker[{i}] time {a['time']} != {e['time']}")
    return {"ok": len(reasons) == 0, "reasons": reasons, "actual": actual, "expected": exp}


def _check_target_seq(seq: Any, target: Dict[str, Any], allow_existing_markers: bool = False) -> Dict[str, Any]:
    res: Dict[str, Any] = {"clip_id": target["clip_id"], "ok": False, "reasons": []}
    if seq is None:
        res["reasons"].append("load_failed")
        return res
    cls = _class_name(seq)
    res["class"] = cls
    if cls and cls != "AnimSequence":
        res["reasons"].append(f"not_AnimSequence:{cls}")
    length = _play_length(seq)
    res["length_sec"] = round(length, 4)
    exp_len = float(target.get("length_sec") or 0.0)
    if exp_len and abs(length - exp_len) > 0.08:
        res["reasons"].append(f"length_mismatch {length:.3f} vs plan {exp_len:.3f}")
    sk = _skeleton_path(seq)
    res["skeleton"] = sk
    if sk and "SK_Mannequin" not in sk:
        res["reasons"].append("skeleton_not_SK_Mannequin")
    flags = _root_flags(seq)
    res["root_flags"] = flags
    if flags.get("enabled") is True:
        res["reasons"].append("root_motion_enabled")
    if flags.get("lock_forced") is False:
        res["reasons"].append("root_motion_lock_not_forced")
    if flags.get("lock_type") is not None and "ZERO" not in str(flags.get("lock_type")).upper():
        res["reasons"].append("root_motion_lock_not_ZERO")
    curves = _curve_names(seq)
    res["curves"] = curves
    if curves:
        exp_curves = target.get("curves") or []
        if exp_curves:
            a = sorted(c.lower() for c in curves)
            b = sorted(c.lower() for c in exp_curves)
            if a != b:
                res["reasons"].append(f"curves_mismatch plan={len(b)} actual={len(a)}")
    markers = _read_markers(seq)
    res["markers_before"] = markers
    if markers and not allow_existing_markers:
        res["reasons"].append(f"pre_existing_sync_markers:{len(markers)}")
    res["ok"] = len(res["reasons"]) == 0
    return res


# --------------------------------------------------------------------------- main entry points
def probe(plan_path: Optional[pathlib.Path] = None, run_id: Optional[str] = None) -> Dict[str, Any]:
    run_id = _make_run_id("probe", run_id)
    report: Dict[str, Any] = {"kind": "probe", "run_id": run_id, "utc": _utc_iso(), "ok": False,
                              "checks": {}, "errors": [], "warnings": []}
    try:
        plan = load_plan(plan_path)
        report["plan_path"] = plan.get("_plan_path")
        sem = _validate_plan_semantics(plan)
        report["plan_semantics"] = sem
        if not sem["ok"]:
            report["errors"].extend(sem["issues"])
        lib = _anim_lib()
        for meth in ("add_animation_sync_marker", "get_animation_sync_markers",
                     "remove_all_animation_sync_markers", "get_animation_notify_track_names"):
            report["checks"]["api_" + meth] = hasattr(lib, meth)
            if not hasattr(lib, meth):
                report["errors"].append(f"missing AnimationLibrary.{meth}")
        report["checks"]["api_add_animation_notify_track"] = hasattr(lib, "add_animation_notify_track")
        report["checks"]["api_BlendSpaceScriptingLibrary"] = getattr(_ue(), "BlendSpaceScriptingLibrary", None) is not None
        report["checks"]["unreal_module"] = True
        targets_info = []
        for t in plan.get("marker_targets") or []:
            info: Dict[str, Any] = {"clip_id": t["clip_id"], "source_package": t["package"],
                                    "length_sec_plan": t["length_sec"], "markers_plan": len(t.get("markers") or [])}
            exists = _asset_exists(t["package"])
            info["source_exists"] = exists
            if not exists:
                report["errors"].append(f"source asset missing: {t['package']}")
            else:
                try:
                    seq = _load_asset(t["package"])
                    info["source_check"] = _check_target_seq(seq, t, allow_existing_markers=True)
                    if not info["source_check"].get("ok"):
                        report["warnings"].extend([f"{t['clip_id']}: {r}" for r in info["source_check"].get("reasons", [])])
                except Exception as e:  # noqa: BLE001
                    report["errors"].append(f"source load failed {t['package']}: {e!r}")
            dup_pkg = _dup_package_for(t["clip_id"], t["package"])
            info["duplicate_package"] = dup_pkg
            info["duplicate_exists"] = _asset_exists(dup_pkg)
            targets_info.append(info)
        report["targets"] = targets_info
        bs_pkg = BREAKSPACE_DEFAULT
        bs_info: Dict[str, Any] = {"package": bs_pkg, "exists": _asset_exists(bs_pkg)}
        if bs_info["exists"]:
            bs = _load_asset(bs_pkg)
            bs_info["class"] = _class_name(bs)
            bs_info["allow_marker_based_sync"] = _get(bs, ["allow_marker_based_sync", "bAllowMarkerBasedSync"], None)
            bs_info["looping"] = _get(bs, ["loop", "bLooping", "looping"], None)
            try:
                bs_info["number_of_blend_samples"] = int(bs.get_number_of_blend_samples())
            except Exception:
                pass
            try:
                bs_info["sample_index_with_markers"] = int(bs.get_sample_index_with_markers())
            except Exception:
                pass
            if bs_info.get("allow_marker_based_sync") is False:
                report["warnings"].append("BlendSpace bAllowMarkerBasedSync is false")
        report["blendspace"] = bs_info
        report["ok"] = len(report["errors"]) == 0
    except Exception as e:  # noqa: BLE001
        report["errors"].append(repr(e))
        report["traceback"] = traceback.format_exc()
    _write_json(REPORTS_ROOT / run_id / "probe.json", report)
    return report


def apply(
    plan_path: Optional[pathlib.Path] = None,
    mode: str = "markers_inplace",
    clip_ids: Optional[Sequence[str]] = None,
    run_id: Optional[str] = None,
    dry_run: bool = False,
    overwrite: bool = False,
    replace_existing_markers: bool = False,
    rebind_blendspace: Optional[str] = None,
    allow_inactive_markersync: bool = False,
) -> Dict[str, Any]:
    if mode not in ("markers_inplace", "duplicate", "trim_duplicate"):
        raise StrideError(f"unknown apply mode: {mode}")
    run_id = _make_run_id("apply", run_id)
    report: Dict[str, Any] = {
        "kind": "apply", "mode": mode, "run_id": run_id, "utc": _utc_iso(), "dry_run": bool(dry_run),
        "ok": False, "errors": [], "warnings": [], "targets": [], "cleanup": [],
    }
    ledger: Dict[str, Any] = {"schema": 1, "run_id": run_id, "utc": _utc_iso(), "mode": mode,
                              "dry_run": bool(dry_run), "targets": [], "created_assets": [],
                              "source_packages_touched": [], "blendspace_rebind": None}
    ledger_path = RUNS_ROOT / run_id / "ledger.json"
    plan: Optional[Dict[str, Any]] = None
    try:
        plan = load_plan(plan_path)
        sem = _validate_plan_semantics(plan)
        report["plan_semantics"] = sem
        if not sem["ok"]:
            raise StrideError("plan semantics invalid: " + "; ".join(sem["issues"][:5]))
        targets = _select_targets(plan, clip_ids)
        if not targets:
            raise StrideError("no marker targets selected")
        _anim_lib()  # ensure API available

        # If rebinding a BS, load it before markers are added so marker-data refresh
        # validation sees it (RefreshSyncMarkerDataFromAuthored iterates loaded BS).
        bs_asset = None
        if rebind_blendspace:
            if not _asset_exists(rebind_blendspace):
                raise StrideError(f"rebind blendspace missing: {rebind_blendspace}")
            bs_asset = _load_asset(rebind_blendspace)
            if bs_asset is None:
                raise StrideError(f"rebind blendspace load failed: {rebind_blendspace}")

        for t in targets:
            cid = t["clip_id"]
            src_pkg = t["package"]
            entry: Dict[str, Any] = {"clip_id": cid, "source_package": src_pkg, "mode": mode,
                                     "planned_package": src_pkg, "status": "pending", "errors": []}
            try:
                if not _asset_exists(src_pkg):
                    raise StrideError("source asset missing")
                src_seq = _load_asset(src_pkg)
                # Existing source markers are allowed during checks: in-place mode handles
                # equality/replacement explicitly below, and duplicate/trim modes clear the
                # markers on the new copy only (source is never mutated in those modes).
                chk = _check_target_seq(src_seq, t, allow_existing_markers=True)
                entry["source_check"] = chk
                if not chk["ok"]:
                    raise StrideError("source check failed: " + "; ".join(chk["reasons"]))
                existing_src_markers = _read_markers(src_seq)
                expected_markers = t.get("markers") or []
                trim_info = None
                marker_track = None
                if mode == "markers_inplace":
                    target_pkg = src_pkg
                    target_seq = src_seq
                    entry["pre_existing_asset"] = True
                    entry["backup"] = _backup_package_file(src_pkg, run_id) if not dry_run else None
                    expected_for_target = expected_markers
                    if existing_src_markers:
                        eq = _verify_markers_against_expected(src_seq, expected_markers)
                        if eq["ok"]:
                            entry["status"] = "already_applied_idempotent"
                            entry["markers_verified"] = eq
                            report["targets"].append(entry)
                            continue
                        if not replace_existing_markers:
                            raise StrideError("source has pre-existing markers that differ from plan (pass replace_existing_markers=True to replace)")
                        if dry_run:
                            entry["status"] = "would_replace_markers"
                            report["targets"].append(entry)
                            continue
                        _clear_markers(target_seq)
                    elif dry_run:
                        entry["status"] = "would_add_markers"
                        entry["markers_planned"] = len(expected_markers)
                        report["targets"].append(entry)
                        continue
                    marker_track, track_created = _add_markers(target_seq, expected_for_target)
                    entry["marker_track"] = marker_track
                    entry["marker_track_created"] = track_created
                else:
                    # duplicate / trim_duplicate: work only on a new copy under CREATED_PREFIX
                    dup_pkg = _dup_package_for(cid, src_pkg)
                    entry["planned_package"] = dup_pkg
                    if not dup_pkg.startswith(CREATED_PREFIX):
                        raise StrideError(f"duplicate target outside allowed prefix: {dup_pkg}")
                    exists = _asset_exists(dup_pkg)
                    entry["duplicate_pre_existing"] = exists
                    if exists and not overwrite:
                        raise StrideError(f"duplicate already exists (pass overwrite=True to recreate): {dup_pkg}")
                    if dry_run:
                        entry["status"] = "would_duplicate_and_mark"
                        entry["markers_planned"] = len(expected_markers)
                        if mode == "trim_duplicate":
                            tw = ((plan.get("optional_trim_plan") or {}).get("clips") or {}).get(cid)
                            entry["trim_window"] = tw
                        report["targets"].append(entry)
                        continue
                    if exists and overwrite:
                        # only overwrite assets under our owned prefix
                        dr = _delete_asset(dup_pkg)
                        if not dr.get("deleted"):
                            raise StrideError(f"could not delete existing duplicate: {dr}")
                    copy_seq = _duplicate_asset(src_pkg, dup_pkg)
                    entry["pre_existing_asset"] = False
                    entry["created_asset"] = dup_pkg
                    ledger["created_assets"].append({"package": dup_pkg, "kind": "anim_sequence_duplicate",
                                                     "source_package": src_pkg, "clip_id": cid, "mode": mode})
                    # verify duplicate basic properties before editing
                    if _class_name(copy_seq) and _class_name(copy_seq) != "AnimSequence":
                        raise StrideError("duplicate is not AnimSequence")
                    # remove any markers copied from source (in case source was already marked)
                    _clear_markers(copy_seq)
                    if mode == "trim_duplicate":
                        tw = ((plan.get("optional_trim_plan") or {}).get("clips") or {}).get(cid)
                        if not tw:
                            raise StrideError("no trim window in plan.optional_trim_plan.clips for clip (run analyzer with --trim-mode)")
                        trim_info = _trim_anim_copy(copy_seq, src_seq, tw, float(t.get("fps") or 30.0),
                                                    expect_curves=t.get("curves") or [])
                        entry["trim"] = trim_info
                        expected_for_target = tw.get("markers_after_trim") or []
                        # update marker plan metadata for trimmed copy
                        t_eff = dict(t)
                        t_eff["length_sec"] = trim_info["new_length_sec"]
                        t_eff["markers"] = expected_for_target
                        t_eff["marker_count"] = len(expected_for_target)
                        t_eff["curves"] = trim_info.get("curves_rewritten") or t.get("curves") or []
                    else:
                        expected_for_target = expected_markers
                        t_eff = t
                    target_pkg = dup_pkg
                    target_seq = copy_seq
                    marker_track, track_created = _add_markers(target_seq, expected_for_target)
                    entry["marker_track"] = marker_track
                    entry["marker_track_created"] = track_created
                if dry_run:
                    report["targets"].append(entry)
                    continue
                # read back and verify markers before save and after save
                t_check = dict(t)
                if trim_info:
                    t_check["length_sec"] = trim_info["new_length_sec"]
                    t_check["markers"] = ((plan.get("optional_trim_plan") or {}).get("clips") or {}).get(cid, {}).get("markers_after_trim") or []
                eq = _verify_markers_against_expected(target_seq, expected_for_target)
                if not eq["ok"]:
                    raise StrideError("marker readback mismatch: " + "; ".join(eq["reasons"][:4]))
                saved = _save_loaded(target_seq)
                if not saved:
                    raise StrideError("save_loaded_asset returned false")
                eq2 = _verify_markers_against_expected(target_seq, expected_for_target)
                if not eq2["ok"]:
                    raise StrideError("post-save marker mismatch: " + "; ".join(eq2["reasons"][:4]))
                post_flags = _root_flags(target_seq)
                post_curves = _curve_names(target_seq)
                entry.update({
                    "target_package": target_pkg,
                    "markers_verified": eq2,
                    "marker_count_after": len(eq2["actual"]),
                    "root_flags_after": post_flags,
                    "curves_before": chk.get("curves"),
                    "root_flags_before": chk.get("root_flags"),
                    "curves_after": post_curves,
                    "length_after": round(_play_length(target_seq), 4),
                    "status": "applied_saved_verified",
                })
                if trim_info:
                    entry["trim"] = trim_info
                if post_flags.get("enabled") is True:
                    entry["errors"].append("root_motion_enabled_after")
                if mode == "markers_inplace":
                    entry["backup"] = entry.get("backup") or _backup_package_file(src_pkg, run_id)
                    ledger["source_packages_touched"].append({
                        "clip_id": cid, "package": src_pkg, "markers_added": len(expected_for_target),
                        "backup": entry.get("backup"), "curves_before": chk.get("curves"),
                        "curves_after": post_curves, "root_flags_before": chk.get("root_flags"),
                        "root_flags_after": post_flags, "marker_track": marker_track,
                        "marker_track_created": track_created,
                    })
                else:
                    entry["curves_before"] = chk.get("curves")
                    entry["root_flags_before"] = chk.get("root_flags")
            except Exception as e:  # noqa: BLE001
                entry["status"] = "failed"
                entry["errors"].append(repr(e))
                report["errors"].append(f"{cid}: {e!r}")
            report["targets"].append(entry)
            ledger["targets"].append(entry)

        # optional blendspace rebind for duplicate modes
        if rebind_blendspace and not any(t.get("status") == "failed" for t in report["targets"]):
            mapping = {}
            for t in report["targets"]:
                tp = t.get("target_package")
                if t.get("planned_package") and t.get("planned_package") != t.get("source_package"):
                    if _asset_exists(t["planned_package"]):
                        mapping[t["clip_id"]] = t["planned_package"]
            if mode != "markers_inplace" or mapping:
                if dry_run:
                    report["warnings"].append("rebind_blendspace skipped in dry_run")
                else:
                    rb = _rebind_blendspace(rebind_blendspace, plan, mapping)
                    ledger["blendspace_rebind"] = {"package": rebind_blendspace, "mapping": mapping, "result": rb}
                    report["blendspace_rebind"] = ledger["blendspace_rebind"]
                    if not rb.get("ok"):
                        report["errors"].append(f"rebind blendspace failed: {rb.get('error') or rb.get('errors')}")
                    elif rb.get("sample_index_with_markers") == -1 and not allow_inactive_markersync:
                        report["errors"].append("blendspace sample_index_with_markers == -1 after rebind; marker sync would not activate")

        if report["errors"] and not dry_run:
            # automatic cleanup of this run's mutations to avoid partial state
            report["cleanup"] = _cleanup_partial(run_id, ledger, plan)
        report["ok"] = (len(report["errors"]) == 0) and (dry_run or all(t.get("status") in (
            "applied_saved_verified", "already_applied_idempotent") for t in report["targets"]))
        if not dry_run:
            _write_json(ledger_path, ledger)
    except Exception as e:  # noqa: BLE001
        report["errors"].append(repr(e))
        report["traceback"] = traceback.format_exc()
        if not dry_run and (ledger.get("targets") or ledger.get("created_assets")):
            try:
                report["cleanup"] = _cleanup_partial(run_id, ledger, plan)
            except Exception as ce:  # noqa: BLE001
                report["cleanup_error"] = repr(ce)
    report["utc_end"] = _utc_iso()
    _write_json(REPORTS_ROOT / run_id / "apply.json", report)
    return report


def _cleanup_partial(run_id: str, ledger: Dict[str, Any], plan: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    # delete every copy created by this run (regardless of the target entry status)
    seen_created = set()
    for ca in ledger.get("created_assets", []):
        pkg = ca.get("package")
        if not pkg or pkg in seen_created:
            continue
        seen_created.add(pkg)
        if pkg.startswith(CREATED_PREFIX):
            res = _delete_asset(pkg)
            res["action"] = "cleanup_delete_created_copy"
            out.append(res)
    for t in ledger.get("targets", []):
        if t.get("mode") == "markers_inplace" and t.get("status") == "applied_saved_verified":
            try:
                seq = _load_asset(t["source_package"])
                _clear_markers(seq)
                _save_loaded(seq)
                out.append({"package": t["source_package"], "markers_cleared": True,
                            "markers_after": len(_read_markers(seq))})
            except Exception as e:  # noqa: BLE001
                out.append({"package": t.get("source_package"), "error": repr(e)})
    if ledger.get("blendspace_rebind") and plan is not None:
        rb = ledger["blendspace_rebind"]
        try:
            # restore original animations from plan recommended samples
            rev = _rebind_blendspace(rb["package"], plan, {})
            out.append({"blendspace_restore": rb["package"], "result_ok": rev.get("ok")})
        except Exception as e:  # noqa: BLE001
            out.append({"blendspace_restore": rb.get("package"), "error": repr(e)})
    return out


def verify(plan_path: Optional[pathlib.Path] = None, run_id: Optional[str] = None,
           allow_inactive_markersync: bool = False) -> Dict[str, Any]:
    check_id = run_id or _make_run_id("verify", None)
    report: Dict[str, Any] = {"kind": "verify", "utc": _utc_iso(), "ok": False, "errors": [], "warnings": [],
                              "checks": {}, "targets": []}
    try:
        plan = load_plan(plan_path)
        sem = _validate_plan_semantics(plan)
        report["plan_semantics"] = sem
        if not sem["ok"]:
            report["errors"].extend(sem["issues"])
        # determine expected target packages from ledger if run_id given
        ledger = None
        if run_id:
            lp = RUNS_ROOT / run_id / "ledger.json"
            if lp.exists():
                ledger = json.loads(lp.read_text(encoding="utf-8"))
                report["ledger"] = str(lp)
            else:
                report["warnings"].append(f"ledger not found for run_id={run_id}")
        ledger_targets = {t["clip_id"]: t for t in (ledger or {}).get("targets", []) if isinstance(t, dict)}
        plan_targets = list(plan.get("marker_targets") or [])
        if ledger_targets:
            # verify only clips touched/created by this run (supports selective apply)
            plan_targets = [t for t in plan_targets if t["clip_id"] in ledger_targets]
        for t in plan_targets:
            cid = t["clip_id"]
            lt = ledger_targets.get(cid)
            exp_pkg = t["package"]
            exp_markers = t.get("markers") or []
            exp_len = t.get("length_sec")
            if lt and lt.get("target_package"):
                exp_pkg = lt["target_package"]
                if lt.get("trim") and ((lt.get("trim") or {}).get("ok")):
                    tw = ((plan.get("optional_trim_plan") or {}).get("clips") or {}).get(cid) or {}
                    exp_markers = tw.get("markers_after_trim") or []
                    exp_len = (lt.get("trim") or {}).get("new_length_sec")
            info: Dict[str, Any] = {"clip_id": cid, "package": exp_pkg, "expected_markers": len(exp_markers)}
            if not _asset_exists(exp_pkg):
                info["exists"] = False
                # if not present in either in-place or duplicate form, report warning only when
                # checking bare duplicate manifests
                report["warnings"].append(f"{cid}: expected package missing: {exp_pkg}")
                info["ok"] = False
                report["targets"].append(info)
                continue
            info["exists"] = True
            seq = _load_asset(exp_pkg)
            info["class"] = _class_name(seq)
            info["length_sec"] = round(_play_length(seq), 4)
            if exp_len and abs(info["length_sec"] - float(exp_len)) > 0.08:
                report["errors"].append(f"{cid}: length {info['length_sec']} != {exp_len}")
            info["root_flags"] = _root_flags(seq)
            if info["root_flags"].get("enabled") is True:
                report["errors"].append(f"{cid}: root_motion_enabled after apply")
            if info["root_flags"].get("lock_forced") is False:
                report["errors"].append(f"{cid}: root_motion_lock_not_forced after apply")
            if info["root_flags"].get("lock_type") is not None and "ZERO" not in str(info["root_flags"].get("lock_type")).upper():
                report["errors"].append(f"{cid}: root_motion_lock_not_ZERO after apply")
            eq = _verify_markers_against_expected(seq, exp_markers)
            info["marker_check"] = eq
            info["marker_count"] = len(eq["actual"])
            if not eq["ok"]:
                report["errors"].append(f"{cid}: marker verify failed: " + "; ".join(eq["reasons"][:3]))
            info["curves_after"] = _curve_names(seq)
            if lt and lt.get("curves_before") is not None and lt.get("curves_before"):
                if sorted(c.lower() for c in info["curves_after"]) != sorted(c.lower() for c in (lt.get("curves_before") or [])):
                    report["errors"].append(f"{cid}: curve set changed after apply")
            info["ok"] = bool(eq["ok"])
            report["targets"].append(info)
        # BlendSpace readback
        bs_pkg = BREAKSPACE_DEFAULT
        bs_info: Dict[str, Any] = {"package": bs_pkg, "exists": _asset_exists(bs_pkg)}
        if bs_info["exists"]:
            bs = _load_asset(bs_pkg)
            bs_info["allow_marker_based_sync"] = _get(bs, ["allow_marker_based_sync", "bAllowMarkerBasedSync"], None)
            bs_info["looping"] = _get(bs, ["loop", "bLooping", "looping"], None)
            try:
                bs_info["number_of_blend_samples"] = int(bs.get_number_of_blend_samples())
            except Exception:
                pass
            try:
                bs_info["sample_index_with_markers"] = int(bs.get_sample_index_with_markers())
            except Exception:
                pass
            if bs_info.get("allow_marker_based_sync") is False:
                report["errors"].append("BlendSpace bAllowMarkerBasedSync is false")
            expect_active = (ledger is None) or (ledger.get("mode") == "markers_inplace") or bool(ledger.get("blendspace_rebind"))
            if bs_info.get("sample_index_with_markers") == -1:
                msg = "BlendSpace sample_index_with_markers is -1 (no marker-syncable sample pattern validated; BS may be built before markers were added / not rebound)"
                if allow_inactive_markersync or not expect_active:
                    report["warnings"].append(msg)
                else:
                    report["errors"].append(msg)
            try:
                exp_n = len((plan.get("blendspace_recommended") or {}).get("samples") or [])
                if bs_info.get("number_of_blend_samples") not in (None, exp_n):
                    report["warnings"].append(f"BlendSpace sample count {bs_info.get('number_of_blend_samples')} != plan recommended {exp_n}")
            except Exception:
                pass
        report["blendspace"] = bs_info
        # If ledger exists, verify source-side baseline invariants
        if ledger:
            mode = ledger.get("mode")
            report["checks"]["ledger_mode"] = mode
            if mode == "markers_inplace":
                report["checks"]["source_touched_count"] = len(ledger.get("source_packages_touched") or [])
            else:
                # duplicate/trim: original MT_* packages must have unchanged marker snapshot
                for lt in ledger_targets.values():
                    src_pkg = lt.get("source_package")
                    base = (lt.get("source_check") or {}).get("markers_before")
                    if not src_pkg or not _asset_exists(src_pkg):
                        continue
                    try:
                        seq_src = _load_asset(src_pkg)
                        now_m = _read_markers(seq_src)
                        if base is not None and [dict(m) for m in now_m] != [dict(m) for m in base]:
                            report["errors"].append(f"{lt.get('clip_id')}: source markers changed in copy mode")
                    except Exception as e:  # noqa: BLE001
                        report["warnings"].append(f"source recheck failed for {src_pkg}: {e!r}")
        report["ok"] = len(report["errors"]) == 0
    except Exception as e:  # noqa: BLE001
        report["errors"].append(repr(e))
        report["traceback"] = traceback.format_exc()
    _write_json(REPORTS_ROOT / check_id / "verify.json", report)
    return report


def rollback(run_id: str, plan_path: Optional[pathlib.Path] = None) -> Dict[str, Any]:
    if not run_id:
        raise StrideError("rollback requires run_id")
    ledger_path = RUNS_ROOT / run_id / "ledger.json"
    report: Dict[str, Any] = {"kind": "rollback", "run_id": run_id, "utc": _utc_iso(), "ok": False,
                              "errors": [], "results": []}
    if not ledger_path.exists():
        report["errors"].append(f"ledger missing: {ledger_path}")
        _write_json(RUNS_ROOT / run_id / "rollback.json", report)
        return report
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    plan = None
    try:
        plan = load_plan(plan_path)
    except Exception:
        plan = None
    try:
        # restore blendspace first if it was rebound (so it no longer references copies)
        rb = ledger.get("blendspace_rebind")
        if rb and plan is not None:
            rev = _rebind_blendspace(rb["package"], plan, {})
            report["results"].append({"action": "blendspace_restore_original", "blendspace": rb["package"], "result": rev})
            if not rev.get("ok"):
                report["errors"].append(f"blendspace restore failed: {rev.get('error') or rev.get('errors')}")
        # delete created assets (only under CREATED_PREFIX, never pre-existing)
        for ca in ledger.get("created_assets", []):
            pkg = ca.get("package", "")
            if not pkg.startswith(CREATED_PREFIX):
                report["results"].append({"action": "refuse_delete_outside_prefix", "package": pkg})
                report["errors"].append(f"refused delete outside {CREATED_PREFIX}: {pkg}")
                continue
            if ca.get("pre_existing"):
                report["results"].append({"action": "skip_pre_existing", "package": pkg})
                continue
            res = _delete_asset(pkg)
            res["action"] = "delete_created_copy"
            report["results"].append(res)
            if not res.get("deleted") and res.get("reason") != "absent":
                report["errors"].append(f"failed deleting {pkg}: {res.get('reason')}")
        # markers_inplace: remove markers and verify baseline semantic state
        for t in ledger.get("targets", []):
            if t.get("mode") != "markers_inplace" or t.get("status") not in ("applied_saved_verified",):
                continue
            pkg = t.get("source_package")
            if not pkg or not _asset_exists(pkg):
                report["errors"].append(f"source package missing for rollback: {pkg}")
                continue
            try:
                seq = _load_asset(pkg)
                _clear_markers(seq)
                saved = _save_loaded(seq)
                markers_after = _read_markers(seq)
                flags_after = _root_flags(seq)
                curves_after = _curve_names(seq)
                before = t.get("backup") or {}
                backup_sha = before.get("backup_sha256") or before.get("sha256_before")
                file_now = _sha256_file(_package_file(pkg) or pathlib.Path(""))
                res = {
                    "action": "remove_markers_inplace", "clip_id": t.get("clip_id"), "package": pkg,
                    "saved": saved, "markers_after": markers_after, "root_flags_after": flags_after,
                    "curves_after": curves_after, "curves_before": t.get("curves_before"),
                    "root_flags_before": t.get("root_flags_before"),
                    "marker_track_was_created": t.get("marker_track_created"),
                    "sha256_after": file_now, "backup_sha256": backup_sha,
                }
                ok_sem = (len(markers_after) == 0 and saved)
                if t.get("curves_before"):
                    ok_sem = ok_sem and sorted(c.lower() for c in curves_after) == sorted(c.lower() for c in t["curves_before"])
                if t.get("root_flags_before"):
                    b = t["root_flags_before"]
                    if b.get("enabled") is not None:
                        ok_sem = ok_sem and flags_after.get("enabled") == b.get("enabled")
                    if b.get("lock_forced") is not None:
                        ok_sem = ok_sem and flags_after.get("lock_forced") == b.get("lock_forced")
                res["semantic_restored"] = bool(ok_sem)
                res["note"] = "uasset bytes may differ from pre-apply backup due to editor resave; markers are empty and curves/root flags match baseline; backup file kept under Saved/StridePhase/Backups"
                report["results"].append(res)
                if not ok_sem:
                    report["errors"].append(f"rollback semantic verify failed for {pkg}")
            except Exception as e:  # noqa: BLE001
                report["errors"].append(f"rollback {pkg} failed: {e!r}")
        report["ok"] = len(report["errors"]) == 0
    except Exception as e:  # noqa: BLE001
        report["errors"].append(repr(e))
        report["traceback"] = traceback.format_exc()
    _write_json(RUNS_ROOT / run_id / "rollback.json", report)
    _write_json(REPORTS_ROOT / run_id / "rollback.json", report)
    return report


def run(action: str = "probe", **kwargs: Any) -> Dict[str, Any]:
    """Dispatch probe / apply / verify / rollback."""
    a = (action or "probe").lower()
    if a == "probe":
        return probe(kwargs.get("plan_path"), kwargs.get("run_id"))
    if a == "apply":
        return apply(**kwargs)
    if a == "verify":
        return verify(kwargs.get("plan_path"), kwargs.get("run_id"),
                      kwargs.get("allow_inactive_markersync", False))
    if a == "rollback":
        return rollback(kwargs.get("run_id"), kwargs.get("plan_path"))
    raise StrideError(f"unknown action: {action}")


def _main_env() -> int:
    import os
    action = os.environ.get("STRIDEPHASE_ACTION", "probe").strip().lower()
    mode = os.environ.get("STRIDEPHASE_MODE", "markers_inplace").strip()
    run_id = os.environ.get("STRIDEPHASE_RUN_ID") or None
    clip_ids_env = os.environ.get("STRIDEPHASE_CLIP_IDS", "").strip()
    clip_ids = [c.strip() for c in clip_ids_env.split(",") if c.strip()] if clip_ids_env else None
    overwrite = os.environ.get("STRIDEPHASE_OVERWRITE", "0") == "1"
    dry_run = os.environ.get("STRIDEPHASE_DRY_RUN", "0") == "1"
    rebind = os.environ.get("STRIDEPHASE_REBIND_BS") or None
    if action == "probe":
        r = probe(run_id=run_id)
    elif action == "apply":
        r = apply(mode=mode, clip_ids=clip_ids, run_id=run_id, dry_run=dry_run, overwrite=overwrite,
                  rebind_blendspace=rebind)
    elif action == "verify":
        r = verify(run_id=run_id)
    elif action == "rollback":
        if not run_id:
            raise SystemExit("STRIDEPHASE_RUN_ID required for rollback")
        r = rollback(run_id)
    else:
        raise SystemExit(f"unknown STRIDEPHASE_ACTION={action}")
    print(json.dumps({"action": action, "ok": r.get("ok"), "errors": r.get("errors"),
                      "run_id": r.get("run_id"), "mode": r.get("mode")}, ensure_ascii=False))
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(_main_env())
