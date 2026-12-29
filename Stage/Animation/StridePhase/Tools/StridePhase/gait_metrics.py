#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pure-Python gait/phase analysis helpers for Stage/Animation/StridePhase.

No `unreal` import, no UE calls, no filesystem writes here. Reads the real
MotionTransfer report corpus (raw_motion_evidence.json + per-clip <id>.json) and
computes:

  * left/right foot strike times, cycle counts, cycle period, cadence
  * stance intervals, stance-foot ankle/ball velocity and residual slip
  * UE5.9 Sync Marker plan (alternating L_Foot / R_Foot foot strikes)
  * BlendSpace sample plan + predicted foot slip at anchor speed / RateScale
  * pairwise phase error and contact disagreement with plain normalized-time
    sync vs UE BlendSpace marker sync (engine semantics mirrored from
    UE 5.9 Engine/Source/Runtime/Engine/Private/Animation/BlendSpace.cpp and
    AnimSequence.cpp).

The UE Python script `ue_stride_sync.py` only uses the pure helpers in this
module (`fsync_pattern_matches`, plan validation) and official UE APIs.
"""
from __future__ import annotations

import bisect
import json
import math
import pathlib
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

MARKER_LEFT = "L_Foot"
MARKER_RIGHT = "R_Foot"

# Geometry contact fallback (used only when source contact curves are absent,
# e.g. LookAtPOI clips that only carry face curves). Values chosen from the
# real 30 fps samples: ball bone height <= zmin + 4.0 cm AND moving backwards
# relative to root by at least 20 % of root speed.
GEOM_HEIGHT_THRESH_CM = 4.0
GEOM_BACKWARD_FRAC = 0.20


# --------------------------------------------------------------------------- small helpers
def _f(x: Any, default: float = 0.0) -> float:
    try:
        v = float(x)
        if math.isfinite(v):
            return v
    except Exception:
        pass
    return default


def _vec2_dist(a: Sequence[float], b: Sequence[float]) -> float:
    return math.hypot(float(a[0]) - float(b[0]), float(a[1]) - float(b[1]))


def _wrap_half(x: float) -> float:
    """Wrap to [-0.5, 0.5)."""
    return (x + 0.5) % 1.0 - 0.5


def _circular_mean(angles: Sequence[float]) -> float:
    if not angles:
        return 0.0
    s = sum(math.sin(a) for a in angles)
    c = sum(math.cos(a) for a in angles)
    if abs(s) < 1e-12 and abs(c) < 1e-12:
        return 0.0
    return math.atan2(s, c)


def _norm_deg_360(a: float) -> float:
    return (a + 180.0) % 360.0 - 180.0


def _linear_cross_time(t0: float, v0: float, t1: float, v1: float, threshold: float) -> float:
    if abs(v1 - v0) < 1e-12:
        return (t0 + t1) * 0.5
    frac = (threshold - v0) / (v1 - v0)
    frac = max(0.0, min(1.0, frac))
    return t0 + frac * (t1 - t0)


def _mean(xs: Sequence[float]) -> Optional[float]:
    return sum(xs) / len(xs) if xs else None


def _pstdev(xs: Sequence[float]) -> float:
    if len(xs) < 2:
        return 0.0
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / len(xs))


# --------------------------------------------------------------------------- engine pattern semantics
def fsync_pattern_matches(blend_pattern: Sequence[str], test_pattern: Sequence[str]) -> bool:
    """Exact port of UE 5.9 FSyncPattern::DoesPatternMatch (BlendSpaceUtilities.cpp).

    Both marker-name sequences are compared cyclically element-by-element until
    both wrap to their own start index at the same time. Consequences verified
    against the engine source:
      * [L,R]*N vs [L,R]*M match for ANY N,M >= 1 (pure cyclic pattern);
      * a rotation such as [R,L]*N vs [L,R]*M also matches;
      * odd / non-periodic sequences (e.g. 4xL + 3xR) do NOT match [L,R]*N.
    """
    M = len(blend_pattern)
    T = len(test_pattern)
    if M == 0 or T == 0:
        return False

    def one_match(start_index: int) -> bool:
        my = start_index
        ti = 0
        while True:
            if blend_pattern[my] != test_pattern[ti]:
                return False
            my = (my + 1) % M
            ti = (ti + 1) % T
            if my == start_index and ti == 0:
                return True

    start_marker = test_pattern[0]
    start_index = next((i for i, n in enumerate(blend_pattern) if n == start_marker), None)
    while start_index is not None:
        if one_match(start_index):
            return True
        start_index = next((i for i in range(start_index + 1, M) if blend_pattern[i] == start_marker), None)
    return False


def expected_sample_index_with_markers(sample_marker_patterns: Sequence[Sequence[str]]) -> Optional[int]:
    """Mirror UBlendSpace::ValidateSampleData_Internal marker validation.

    Returns the index (in SampleData order) of the first sample with markers if
    all marked samples' cyclic patterns match, otherwise None (UE then sets
    SampleIndexWithMarkers = INDEX_NONE and disables marker sync for the whole
    BlendSpace). Unmarked samples (e.g. idle/fall) are ignored by the check.
    """
    sample_with_markers: Optional[int] = None
    blend_pattern: Optional[List[str]] = None
    for idx, pat in enumerate(sample_marker_patterns):
        names = list(pat)
        if not names:
            continue
        if sample_with_markers is None:
            sample_with_markers = idx
        if blend_pattern is None:
            blend_pattern = names
        else:
            if not fsync_pattern_matches(blend_pattern, names):
                return None
    return sample_with_markers


# --------------------------------------------------------------------------- corpus loading
def _load_json(path: pathlib.Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _samples_from_report(path: pathlib.Path) -> Optional[List[Dict[str, Any]]]:
    try:
        doc = _load_json(path)
    except Exception:
        return None
    if isinstance(doc, dict) and isinstance(doc.get("samples"), list):
        return doc["samples"]
    if isinstance(doc, list) and doc and isinstance(doc[0], dict) and "samples" in doc[0]:
        return doc[0]["samples"]
    return None


def _normalize_clip_doc(clip_id: str, raw: Dict[str, Any], report_dir: pathlib.Path,
                        samples: List[Dict[str, Any]], source_path: str) -> Dict[str, Any]:
    """Build unified clip record from raw evidence entry + per-clip pose samples."""
    raw = dict(raw or {})
    verify = raw.get("verify") or {}
    if not verify:
        vp = report_dir / f"{clip_id}.verify.json"
        if vp.exists():
            try:
                vd = _load_json(vp)
                verify = vd.get("verify") or vd
            except Exception:
                pass
    summary = raw.get("motion_summary") or raw.get("summary") or {}
    length = _f(raw.get("length_sec") or summary.get("length_sec") or (_f(raw.get("frames")) / 30.0))
    frames = int(raw.get("frames") or summary.get("frames") or round(length * 30.0))
    samples = sorted(samples, key=lambda s: (s.get("t", 0.0), s.get("frame", 0)))
    if samples:
        length = _f(samples[-1].get("t")) or length
    curves = sorted({k for s in samples for k in (s.get("curves") or {}).keys()})
    curves_verify = verify.get("curves_float") or []
    for c in curves_verify:
        if c not in curves:
            curves.append(c)
    rec = {
        "id": clip_id,
        "package": raw.get("output_package") or raw.get("package") or "",
        "source_package": raw.get("source_package") or "",
        "length_sec": round(length, 6),
        "frames": frames,
        "samples": samples,
        "curves": curves,
        "pre_root_motion": raw.get("pre_root_motion") or {},
        "pre_root_samples": raw.get("pre_root_samples") or [],
        "summary": summary,
        "verify": verify,
        "tier": raw.get("tier") or verify.get("tier") or "",
        "category": raw.get("category") or "",
        "role": raw.get("role") or "",
        "source_report_dir": str(report_dir),
        "source_path": source_path,
    }
    # Fallback for report dirs that only have motion_summary.json (no raw evidence):
    # derive root direction/speed from postprocess.pre_root_motion first/last.
    if not rec["pre_root_motion"]:
        prm = raw.get("postprocess", {}).get("pre_root_motion") if isinstance(raw.get("postprocess"), dict) else None
        if prm:
            rec["pre_root_motion"] = prm
    if not rec["pre_root_samples"]:
        prm = rec["pre_root_motion"] or {}
        f = prm.get("first")
        l = prm.get("last")
        if isinstance(f, list) and isinstance(l, list) and len(f) >= 2 and len(l) >= 2:
            rec["pre_root_samples"] = [
                {"frame": 0, "t": 0.0, "loc": [float(x) for x in f[:3]]},
                {"frame": frames, "t": length, "loc": [float(x) for x in l[:3]]},
            ]
    return rec


def load_corpus(
    base_evidence: pathlib.Path,
    extra_evidence: Sequence[pathlib.Path] = (),
    extra_report_dirs: Sequence[pathlib.Path] = (),
    auto_scan_newer: bool = False,
) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Any]]:
    """Load real MotionTransfer reports into unified clip records keyed by clip id.

    Base source: raw_motion_evidence.json + per-clip <id>.json from its directory.
    Extras (parameters):
      * extra_evidence: additional raw_motion_evidence.json files (newer outputs).
      * extra_report_dirs: dirs containing <id>.json (+ optional raw evidence or
        motion_summary.json). Discovered clips are auto-included; ids already in
        the base corpus are updated only if not present.
      * auto_scan_newer: scan Saved/MotionTransfer/Reports/*/raw_motion_evidence.json
        newer than base directory for additional unknown clip ids.
    """
    base_evidence = pathlib.Path(base_evidence).resolve()
    base_dir = base_evidence.parent
    clips: Dict[str, Dict[str, Any]] = {}
    sources: List[Dict[str, Any]] = []

    def add_evidence_file(ev_path: pathlib.Path, override_existing: bool) -> List[str]:
        added = []
        try:
            ev = _load_json(ev_path)
        except Exception as exc:  # noqa: BLE001
            sources.append({"path": str(ev_path), "kind": "evidence", "error": repr(exc)})
            return added
        ev_dir = ev_path.parent
        clip_map = ev.get("clips") if isinstance(ev, dict) and isinstance(ev.get("clips"), dict) else {}
        if isinstance(ev, dict) and ev.get("id") and isinstance(ev.get("samples"), list):
            clip_map = {ev["id"]: ev}
        for cid, raw in clip_map.items():
            if cid in clips and not override_existing:
                continue
            if not isinstance(raw, dict):
                continue
            samples = raw.get("samples") if isinstance(raw.get("samples"), list) else None
            if not samples:
                cand = pathlib.Path(raw.get("per_frame_report") or (ev_dir / f"{cid}.json"))
                if not cand.is_absolute():
                    cand = ev_dir / cand
                if not cand.exists():
                    cand = ev_dir / f"{cid}.json"
                samples = _samples_from_report(cand) or []
            if not samples:
                continue
            clips[cid] = _normalize_clip_doc(cid, raw, ev_dir, samples, str(ev_path))
            added.append(cid)
        sources.append({"path": str(ev_path), "kind": "evidence", "clips_added": len(added), "override": override_existing})
        return added

    add_evidence_file(base_evidence, True)

    for ev in extra_evidence or []:
        p = pathlib.Path(ev)
        if not p.is_absolute():
            p = (pathlib.Path.cwd() / p)
        add_evidence_file(p.resolve(), True)

    seen_dirs = {base_dir}
    for d in extra_report_dirs or []:
        dpath = pathlib.Path(d)
        if not dpath.is_absolute():
            dpath = pathlib.Path.cwd() / dpath
        dpath = dpath.resolve()
        if dpath in seen_dirs:
            continue
        seen_dirs.add(dpath)
        if not dpath.exists():
            sources.append({"path": str(dpath), "kind": "report_dir", "error": "missing"})
            continue
        ev = dpath / "raw_motion_evidence.json"
        if ev.exists():
            add_evidence_file(ev, False)
        # Discover standalone per-clip reports with a sibling raw evidence or motion_summary.
        ms_path = dpath / "motion_summary.json"
        outputs_by_id: Dict[str, Dict[str, Any]] = {}
        if ms_path.exists():
            try:
                ms = _load_json(ms_path)
                for o in ms.get("outputs", []):
                    if isinstance(o, dict) and o.get("id"):
                        outputs_by_id[o["id"]] = o
            except Exception:
                pass
        found = 0
        for rep in sorted(dpath.glob("*.json")):
            name = rep.name
            if name.endswith(".verify.json") or name in ("raw_motion_evidence.json", "motion_summary.json",
                                                          "offline_verification.json", "final_load_verification.json",
                                                          "source_inspection.json", "temp_source_cleanup_mcp.json"):
                continue
            cid = rep.stem
            if cid in clips:
                continue
            samples = _samples_from_report(rep)
            if not samples:
                continue
            doc_summary = {}
            rep_doc: Any = None
            try:
                rep_doc = _load_json(rep)
                if isinstance(rep_doc, dict) and isinstance(rep_doc.get("summary"), dict):
                    doc_summary = rep_doc["summary"]
            except Exception:
                rep_doc = None
            o = outputs_by_id.get(cid) or {}
            raw = {
                "id": cid,
                "output_package": o.get("output_package") or (rep_doc.get("package") if isinstance(rep_doc, dict) else "") or "",
                "length_sec": o.get("motion", {}).get("length_sec") if isinstance(o.get("motion"), dict) else doc_summary.get("length_sec"),
                "frames": o.get("motion", {}).get("frames") if isinstance(o.get("motion"), dict) else doc_summary.get("frames"),
                "pre_root_motion": ((o.get("postprocess") or {}).get("pre_root_motion") if isinstance(o.get("postprocess"), dict) else None) or {},
                "verify": o.get("verify") or {},
                "motion_summary": o.get("motion") or doc_summary or {},
                "tier": o.get("tier"),
                "category": o.get("category"),
                "role": o.get("role"),
            }
            # enrich from .verify.json if available
            vp = dpath / f"{cid}.verify.json"
            if vp.exists():
                try:
                    vd = _load_json(vp)
                    raw["verify"] = vd.get("verify") or vd
                    raw["output_package"] = raw["output_package"] or vd.get("output_package") or ""
                    pp = vd.get("postprocess") or {}
                    if not raw["pre_root_motion"] and isinstance(pp, dict):
                        raw["pre_root_motion"] = pp.get("pre_root_motion") or {}
                    if pp.get("frames"):
                        raw["frames"] = pp.get("frames")
                    if pp.get("length_sec"):
                        raw["length_sec"] = pp.get("length_sec")
                except Exception:
                    pass
            clips[cid] = _normalize_clip_doc(cid, raw, dpath, samples, str(rep))
            found += 1
        sources.append({"path": str(dpath), "kind": "report_dir", "clips_added": found})

    if auto_scan_newer:
        reports_root = base_dir.parent
        if reports_root.exists():
            base_mtime = base_evidence.stat().st_mtime
            for d in sorted([p for p in reports_root.iterdir() if p.is_dir()]):
                if d in seen_dirs:
                    continue
                ev = d / "raw_motion_evidence.json"
                if ev.exists() and ev.stat().st_mtime > base_mtime:
                    before = set(clips.keys())
                    add_evidence_file(ev, False)
                    sources.append({"path": str(ev), "kind": "auto_scan_newer", "clips_added": len(set(clips.keys()) - before)})

    return clips, {"base_evidence": str(base_evidence), "sources": sources}


# --------------------------------------------------------------------------- contact detection
def _central_vel(samples: List[Dict[str, Any]], key: str, i: int) -> Tuple[float, float]:
    n = len(samples)
    a = max(0, i - 1)
    b = min(n - 1, i + 1)
    dt = _f(samples[b]["t"]) - _f(samples[a]["t"])
    if dt <= 0:
        return 0.0, 0.0
    pa = samples[a]["bones"][key]
    pb = samples[b]["bones"][key]
    return (pb[0] - pa[0]) / dt, (pb[1] - pa[1]) / dt


def _geometry_flags(samples: List[Dict[str, Any]], side: str, root_dir: Tuple[float, float],
                    root_speed: float, h_thresh: float = GEOM_HEIGHT_THRESH_CM,
                    back_frac: float = GEOM_BACKWARD_FRAC) -> Dict[str, Any]:
    key = "ball_" + side
    zs = [s["bones"][key][2] for s in samples]
    zmin = min(zs)
    thr = zmin + h_thresh
    flags: List[bool] = []
    for i in range(len(samples)):
        if zs[i] > thr:
            flags.append(False)
            continue
        vx, vy = _central_vel(samples, key, i)
        along = vx * root_dir[0] + vy * root_dir[1]
        flags.append(along <= -back_frac * root_speed)
    return {"flags": flags, "zmin": zmin, "threshold": thr, "bone": key}


def _curve_flags(samples: List[Dict[str, Any]], curve_name: str) -> Tuple[List[bool], List[float]]:
    vals = [_f((s.get("curves") or {}).get(curve_name)) for s in samples]
    return [v > 0.5 for v in vals], vals


def _strike_times_from_flags(samples: List[Dict[str, Any]], flags: Sequence[bool], length: float,
                             curve_vals: Optional[Sequence[float]] = None,
                             geom_info: Optional[Dict[str, Any]] = None) -> List[float]:
    times = [_f(s["t"]) for s in samples]
    n = len(flags)
    out: List[float] = []
    for i in range(1, n):
        if flags[i] and not flags[i - 1]:
            if curve_vals is not None:
                t = _linear_cross_time(times[i - 1], curve_vals[i - 1], times[i], curve_vals[i], 0.5)
            elif geom_info is not None:
                key = geom_info["bone"]
                thr = geom_info["threshold"]
                z0 = samples[i - 1]["bones"][key][2]
                z1 = samples[i]["bones"][key][2]
                if z0 > thr and z1 <= thr:
                    t = _linear_cross_time(times[i - 1], z0, times[i], z1, thr)
                else:
                    t = (times[i - 1] + times[i]) * 0.5
            else:
                t = (times[i - 1] + times[i]) * 0.5
            if t >= length - 1e-4:
                t = 0.0
            out.append(round(max(0.0, min(length, t)), 4))
    # dedupe circular duplicates closer than 2 % of length
    out = sorted(out)
    if len(out) > 1:
        dedup = []
        for t in out:
            if not dedup or t - dedup[-1] > 0.02 * length:
                dedup.append(t)
        if len(dedup) > 1 and dedup[0] + length - dedup[-1] <= 0.02 * length:
            dedup.pop()
        out = dedup
    return out


def _intervals_from_flags(samples: List[Dict[str, Any]], flags: Sequence[bool]) -> List[Tuple[float, float]]:
    out = []
    start = None
    for i, f in enumerate(flags):
        if f and start is None:
            start = i
        if not f and start is not None:
            out.append((_f(samples[start]["t"]), _f(samples[i - 1]["t"])))
            start = None
    if start is not None:
        out.append((_f(samples[start]["t"]), _f(samples[-1]["t"])))
    return [(round(a, 4), round(b, 4)) for a, b in out]


# --------------------------------------------------------------------------- clip analysis
def _root_motion(rec: Dict[str, Any]) -> Dict[str, Any]:
    L = rec["length_sec"]
    prm = rec.get("pre_root_motion") or {}
    samples = rec.get("pre_root_samples") or []
    p0 = None
    p1 = None
    if samples:
        locs = [s.get("loc") for s in samples if isinstance(s.get("loc"), list) and len(s["loc"]) >= 2]
        if locs:
            p0, p1 = locs[0], locs[-1]
    if (p0 is None or p1 is None) and prm:
        f, l = prm.get("first"), prm.get("last")
        if isinstance(f, list) and isinstance(l, list):
            p0, p1 = f, l
    if p0 is not None and p1 is not None:
        net = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        if net > 1e-6:
            root_dir = ((p1[0] - p0[0]) / net, (p1[1] - p0[1]) / net)
        else:
            root_dir = (0.0, 0.0)
        angle_xy = math.degrees(math.atan2(p1[0] - p0[0], p1[1] - p0[1]))  # 0 = +Y forward
    else:
        net = 0.0
        root_dir = (0.0, 0.0)
        angle_xy = 0.0
    path = prm.get("path_xy_cm")
    if path is None and len(samples) > 1:
        path = sum(_vec2_dist(samples[i]["loc"], samples[i - 1]["loc"]) for i in range(1, len(samples)))
    path = _f(path, net)
    speed = _f(prm.get("avg_speed_cm_s"))
    if speed <= 0 and L > 0:
        speed = path / L
    return {
        "root_speed_cm_s": round(speed, 3),
        "path_xy_cm": round(path, 3),
        "net_xy_cm": round(net, 3),
        "root_dir_xy": [round(root_dir[0], 5), round(root_dir[1], 5)],
        "root_angle_deg_from_fwd_y": round(angle_xy, 2),
        "pre_root_z_range": [prm.get("z_min_cm"), prm.get("z_max_cm")],
    }


def _stance_metrics_for_side(rec: Dict[str, Any], primary_flags: Sequence[bool], side: str,
                             root_dir: Tuple[float, float], root_speed: float) -> Dict[str, Any]:
    samples = rec["samples"]
    n = len(samples)
    rx, ry = root_dir
    px, py = -ry, rx
    out: Dict[str, Any] = {}
    for label, key in (("ankle", "foot_" + side), ("ball", "ball_" + side)):
        vels: List[Tuple[float, float]] = []
        # interior frames of stance (neighbouring frames also in contact)
        for i in range(1, n - 1):
            if primary_flags[i - 1] and primary_flags[i] and primary_flags[i + 1]:
                vels.append(_central_vel(samples, key, i))
        method = "interior_central_diff"
        if not vels:
            # short stance (sprint): fall back to consecutive contact flags
            for i in range(1, n):
                if primary_flags[i] and primary_flags[i - 1]:
                    dt = _f(samples[i]["t"]) - _f(samples[i - 1]["t"])
                    if dt > 0:
                        d = samples[i]["bones"][key]
                        p = samples[i - 1]["bones"][key]
                        vels.append(((d[0] - p[0]) / dt, (d[1] - p[1]) / dt))
            method = "consecutive_contact_diff"
        if not vels:
            out[label] = {"n": 0}
            continue
        backs: List[float] = []
        perps: List[float] = []
        mags: List[float] = []
        vxs: List[float] = []
        vys: List[float] = []
        for vx, vy in vels:
            vxs.append(vx)
            vys.append(vy)
            backs.append(-(vx * rx + vy * ry))
            perps.append(vx * px + vy * py)
            mags.append(math.hypot(vx, vy))
        back = sum(backs) / len(backs)
        lateral = math.sqrt(sum(p * p for p in perps) / len(perps))
        along_res = root_speed - back if root_speed > 0 else 0.0
        lateral_mean = sum(perps) / len(perps)
        res_mag = math.hypot(along_res, lateral)
        out[label] = {
            "n": len(vels),
            "method": method,
            "vx": round(sum(vxs) / len(vxs), 3),
            "vy": round(sum(vys) / len(vys), 3),
            "back_speed_cm_s": round(back, 3),
            "back_speed_sd_cm_s": round(_pstdev(backs), 3),
            "speed_mag_cm_s": round(sum(mags) / len(mags), 3),
            "lateral_mean_cm_s": round(lateral_mean, 3),
            "lateral_rms_cm_s": round(lateral, 3),
            "along_residual_cm_s": round(along_res, 3),
            "residual_natural_cm_s": round(res_mag, 3),
            "stance_root_ratio": round(back / root_speed, 4) if root_speed > 0 else None,
        }
    return out


def _combine_stance(stance: Dict[str, Any]) -> Dict[str, Any]:
    overall: Dict[str, Any] = {}
    for label in ("ankle", "ball"):
        vals = [stance[s][label] for s in ("l", "r") if stance[s][label].get("n", 0) > 0]
        if not vals:
            overall[label] = {"n": 0}
            continue
        ns = [v["n"] for v in vals]

        def wavg(k: str) -> float:
            return sum(v[k] * n for v, n in zip(vals, ns)) / sum(ns)

        back = wavg("back_speed_cm_s")
        lateral_rms = math.sqrt(sum((v["lateral_rms_cm_s"] ** 2) * n for v, n in zip(vals, ns)) / sum(ns))
        vx = wavg("vx")
        vy = wavg("vy")
        # residual vector at natural root speed (root_dir applied below in predict)
        # use weighted mean along residual & lateral separately; magnitude from vector mean is
        # slightly optimistic vs per-side mean, so store both.
        res_mean_sides = sum(v["residual_natural_cm_s"] for v in vals) / len(vals)
        overall[label] = {
            "n": sum(ns),
            "vx": round(vx, 3),
            "vy": round(vy, 3),
            "back_speed_cm_s": round(back, 3),
            "lateral_rms_cm_s": round(lateral_rms, 3),
            "along_residual_cm_s": round(wavg("along_residual_cm_s"), 3),
            "residual_natural_cm_s": round(res_mean_sides, 3),
        }
    return overall


def _natural_speed(rec: Dict[str, Any], motion: Dict[str, Any]) -> Tuple[Optional[float], str]:
    """Mirror GaitStudio gait_plan.measured_speed_for priority."""
    samples = rec["samples"]
    md_vals = []
    for s in samples:
        v = (s.get("curves") or {}).get("movedata_speed")
        if v is not None:
            try:
                fv = float(v)
                if math.isfinite(fv) and fv > 0:
                    md_vals.append(fv)
            except Exception:
                pass
    if md_vals:
        avg = sum(md_vals) / len(md_vals)
        if avg >= 25.0:
            return avg, "movedata_speed"
    speed = motion["root_speed_cm_s"]
    if speed >= 25.0:
        return speed, "pre_root_speed_avg_cm_s"
    return None, "no_usable_speed"


def analyze_clip(rec: Dict[str, Any], h_thresh: float = GEOM_HEIGHT_THRESH_CM,
                 back_frac: float = GEOM_BACKWARD_FRAC,
                 marker_left: str = MARKER_LEFT, marker_right: str = MARKER_RIGHT) -> Dict[str, Any]:
    """Analyze one clip from real pose samples + pre-root motion data."""
    samples = rec["samples"]
    L = rec["length_sec"]
    frames = rec["frames"]
    fps = frames / L if L > 0 and frames > 0 else 30.0
    motion = _root_motion(rec)
    root_speed = motion["root_speed_cm_s"]
    root_dir = (motion["root_dir_xy"][0], motion["root_dir_xy"][1])
    moving = root_speed >= 5.0 and math.hypot(*root_dir) > 0.5
    curves = set(rec.get("curves") or [])
    has_contact_l = any(("contact_l" in (s.get("curves") or {})) for s in samples)
    has_contact_r = any(("contact_r" in (s.get("curves") or {})) for s in samples)
    has_contact_curves = has_contact_l and has_contact_r

    flags_by: Dict[str, List[bool]] = {}
    vals_by: Dict[str, Optional[List[float]]] = {}
    geom_by: Dict[str, Dict[str, Any]] = {}
    sources: Dict[str, str] = {}
    for side in ("l", "r"):
        if moving and root_speed > 0:
            geom_by[side] = _geometry_flags(samples, side, root_dir, root_speed, h_thresh, back_frac)
        if has_contact_curves:
            flags, vals = _curve_flags(samples, "contact_" + side)
            flags_by[side] = flags
            vals_by[side] = vals
            sources[side] = "curve:contact_" + side
        elif moving and root_speed > 0:
            flags_by[side] = geom_by[side]["flags"]
            vals_by[side] = None
            sources[side] = "geometry:ball_height_%gcm+backward_%g" % (h_thresh, back_frac)
        else:
            # stationary clip without contact curves: all frames grounded (idle-like)
            flags_by[side] = [True] * len(samples)
            vals_by[side] = None
            sources[side] = "stationary_assumed_grounded"

    strikes_by: Dict[str, List[float]] = {}
    for side in ("l", "r"):
        if moving and root_speed > 0:
            strikes_by[side] = _strike_times_from_flags(
                samples, flags_by[side], L,
                curve_vals=vals_by[side] if has_contact_curves else None,
                geom_info=None if has_contact_curves else geom_by.get(side))
        else:
            strikes_by[side] = []

    intervals_by = {side: _intervals_from_flags(samples, flags_by[side]) for side in ("l", "r")}
    duties = {side: round(sum(1 for f in flags_by[side] if f) / float(len(flags_by[side])), 4) for side in ("l", "r")}

    issues: List[str] = []
    kL, kR = len(strikes_by["l"]), len(strikes_by["r"])
    period_sec: Optional[float] = None
    period_cv: Optional[float] = None
    cycles = 0
    is_loop = False
    cadence = None
    stride_len = None
    step_len = None
    lr_offset_sec = None
    lr_offset_frac = None
    start_phase_from_l = None
    if moving:
        # per-foot circular periods (includes wrap interval)
        all_periods: List[float] = []
        per_side: Dict[str, List[float]] = {}
        for side in ("l", "r"):
            st = strikes_by[side]
            ds = []
            if len(st) >= 2:
                for i in range(len(st)):
                    d = (st[(i + 1) % len(st)] - st[i]) % L
                    if d > 0.05 * L:
                        ds.append(d)
            per_side[side] = ds
            all_periods.extend(ds)
        if all_periods:
            period_sec = sum(all_periods) / len(all_periods)
            period_cv = _pstdev(all_periods) / period_sec if period_sec > 0 else None
        if kL == kR and kL >= 2 and period_sec:
            # verify alternation L/R by merging strikes
            ev = sorted([(t, "l") for t in strikes_by["l"]] + [(t, "r") for t in strikes_by["r"]])
            alt = all(ev[i][1] != ev[i + 1][1] for i in range(len(ev) - 1))
            expected_cycles = max(1, int(round(L / period_sec)))
            if alt and expected_cycles == kL and period_cv is not None and period_cv < 0.25:
                cycles = kL
                is_loop = True
            else:
                issues.append("non_periodic_or_unalternating_steps(alt=%s,count=%d,round(L/T)=%d,cv=%.3f)" % (
                    alt, kL, expected_cycles, period_cv or 0.0))
        elif kL or kR:
            issues.append("unequal_or_insufficient_strikes(L=%d,R=%d)" % (kL, kR))
        if is_loop and period_sec:
            cadence = 120.0 / period_sec  # 2 steps per cycle, 60 s
            stride_len = root_speed * period_sec
            step_len = stride_len * 0.5
            # L-R offset relative to preceding L strike
            offs = []
            for r in strikes_by["r"]:
                prev = [l for l in strikes_by["l"] if l <= r]
                prev_t = max(prev) if prev else strikes_by["l"][-1] - L
                offs.append(r - prev_t)
            offs.sort()
            lr_offset_sec = offs[len(offs) // 2] if offs else None
            if lr_offset_sec is not None:
                lr_offset_frac = lr_offset_sec / period_sec
            # clip-start phase relative to L-strike cycle (L strike = phase 0)
            angs = []
            for l in strikes_by["l"]:
                ph = ((-l) % period_sec) / period_sec
                angs.append(ph * 2.0 * math.pi)
            ph = (_circular_mean(angs) / (2.0 * math.pi)) % 1.0
            start_phase_from_l = round(ph, 4)
    else:
        if kL or kR:
            issues.append("unexpected_strikes_on_stationary_clip")

    # classification
    if not moving:
        motion_class = "stationary"
    elif is_loop:
        motion_class = "locomotion_loop"
    elif root_speed >= 15.0:
        motion_class = "nonperiodic_motion"
    else:
        motion_class = "stationary"

    # markers
    markers: List[Dict[str, Any]] = []
    pattern_ok = False
    if is_loop:
        for t in strikes_by["l"]:
            markers.append({"name": marker_left, "time": t, "side": "l", "source": sources["l"]})
        for t in strikes_by["r"]:
            markers.append({"name": marker_right, "time": t, "side": "r", "source": sources["r"]})
        markers.sort(key=lambda m: m["time"])
        names = [m["name"] for m in markers]
        # strictly alternating markers & unique times
        alt_ok = all(names[i] != names[i + 1] for i in range(len(names) - 1))
        unique_ok = all(markers[i + 1]["time"] - markers[i]["time"] > 1e-3 for i in range(len(markers) - 1))
        pattern_ok = bool(alt_ok and unique_ok and len(markers) == 2 * cycles)
        if not pattern_ok:
            issues.append("marker_pattern_invalid")
        for m in markers:
            m["time"] = round(float(m["time"]), 4)
            if m["time"] < 0.0 or m["time"] > L + 1e-6:
                pattern_ok = False
                issues.append("marker_time_out_of_range")

    # stance kinematics
    stance: Dict[str, Any] = {"l": {}, "r": {}}
    if moving and root_speed > 0:
        for side in ("l", "r"):
            stance[side] = _stance_metrics_for_side(rec, flags_by[side], side, root_dir, root_speed)
    else:
        for side in ("l", "r"):
            stance[side] = {"ankle": {"n": 0}, "ball": {"n": 0}}

    # geometry cross-check on curve clips (for transparency; curve stays authoritative)
    geometry_xcheck = {}
    if has_contact_curves and moving and root_speed > 0:
        for side in ("l", "r"):
            gi = geom_by[side]
            geometry_xcheck[side] = {
                "duty": round(sum(1 for f in gi["flags"] if f) / float(len(gi["flags"])), 4),
                "intervals_sec": _intervals_from_flags(samples, gi["flags"]),
                "note": "geometry cross-check only; source contact curve is authoritative",
            }

    natural_speed, natural_source = _natural_speed(rec, motion)
    stance_overall = _combine_stance(stance) if moving else {"ankle": {"n": 0}, "ball": {"n": 0}}
    if stance_overall["ball"].get("n", 0) > 0 and root_speed > 0:
        stance_overall["ball"]["stance_root_ratio"] = round(stance_overall["ball"]["back_speed_cm_s"] / root_speed, 4)
    if stance_overall["ankle"].get("n", 0) > 0 and root_speed > 0:
        stance_overall["ankle"]["stance_root_ratio"] = round(stance_overall["ankle"]["back_speed_cm_s"] / root_speed, 4)

    # loop seam info from report summary
    summary = rec.get("summary") or {}
    pelvis = summary.get("pelvis") or {}
    feet_sum = summary.get("feet") or {}
    loop_seam = {
        "pelvis_loop_seam_cm": pelvis.get("loop_seam_cm"),
        "foot_l_loop_seam_cm": (feet_sum.get("foot_l") or {}).get("loop_seam_cm"),
        "foot_r_loop_seam_cm": (feet_sum.get("foot_r") or {}).get("loop_seam_cm"),
    }
    pelvis_avg = _f(pelvis.get("height_avg_cm"))

    result: Dict[str, Any] = {
        "id": rec["id"],
        "package": rec["package"],
        "source_package": rec.get("source_package") or "",
        "tier": rec.get("tier") or "",
        "category": rec.get("category") or "",
        "role": rec.get("role") or "",
        "length_sec": round(L, 6),
        "frames": frames,
        "fps": round(fps, 3),
        "curves": sorted(curves),
        "has_contact_curves": has_contact_curves,
        "motion_class": motion_class,
        "is_loop": is_loop,
        "root_motion": motion,
        "natural_speed_cm_s": round(natural_speed, 3) if natural_speed is not None else None,
        "natural_speed_source": natural_source,
        "strikes": strikes_by,
        "strike_counts": {"l": kL, "r": kR},
        "strike_sources": sources,
        "cycles": cycles,
        "period_sec": round(period_sec, 4) if period_sec else None,
        "period_cv": round(period_cv, 4) if period_cv is not None else None,
        "cadence_steps_per_min": round(cadence, 2) if cadence else None,
        "stride_length_cm": round(stride_len, 2) if stride_len else None,
        "step_length_cm": round(step_len, 2) if step_len else None,
        "lr_offset_sec": round(lr_offset_sec, 4) if lr_offset_sec is not None else None,
        "lr_offset_frac": round(lr_offset_frac, 4) if lr_offset_frac is not None else None,
        "start_phase_from_L": start_phase_from_l,
        "contact_duty": duties,
        "stance_intervals_sec": intervals_by,
        "stance": stance,
        "stance_overall": stance_overall,
        "markers": markers,
        "marker_pattern_ok": pattern_ok,
        "marker_track_hint": "first_existing_notify_track",
        "geometry_crosscheck": geometry_xcheck,
        "geometry_params": {"height_thresh_cm": h_thresh, "backward_frac": back_frac},
        "loop_seam": loop_seam,
        "pelvis_height_avg_cm": round(pelvis_avg, 3),
        "pelvis_height_min_cm": pelvis.get("height_min_cm"),
        "pelvis_height_max_cm": pelvis.get("height_max_cm"),
        "issues": issues,
        "samples_count": len(samples),
        # compact flag arrays kept for pair analysis / report (not copied into UE plan)
        "_flags_primary": flags_by,
        "_samples": samples,
        "_record": rec,
    }
    return result


# --------------------------------------------------------------------------- phase / contact sampling
def _cycle_phase_fn(strikes: Sequence[float], length: float) -> Any:
    """Piecewise-linear cycle phase in [0,1): 0 at each L strike, 1 at next."""
    st = sorted(strikes)
    k = len(st)
    if k < 2:
        return lambda t: 0.0

    def fn(t: float) -> float:
        tt = t % length
        idx = bisect.bisect_right(st, tt) - 1
        if idx < 0:
            a = st[-1] - length
            b = st[0]
        else:
            a = st[idx]
            b = st[(idx + 1) % k] + (length if idx == k - 1 else 0.0)
        if b - a <= 1e-9:
            return 0.0
        return ((tt - a) / (b - a)) % 1.0

    return fn


def _contact_sampler(flags_l: Sequence[bool], flags_r: Sequence[bool], fps: float, length: float) -> Any:
    n = len(flags_l)

    def at(t: float) -> Tuple[bool, bool]:
        tt = t % length if length > 0 else 0.0
        idx = int(round(tt * fps))
        idx = max(0, min(n - 1, idx))
        return bool(flags_l[idx]), bool(flags_r[idx])

    return at


def _sample_time(a: Dict[str, Any], t: float) -> Tuple[bool, bool]:
    fps = a["fps"]
    L = a["length_sec"]
    tt = t % L if L > 0 else 0.0
    idx = int(round(tt * fps))
    fl = a["_flags_primary"]["l"]
    fr = a["_flags_primary"]["r"]
    idx = max(0, min(len(fl) - 1, idx))
    return bool(fl[idx]), bool(fr[idx])


def _marker_sequence(analysis: Dict[str, Any]) -> List[Tuple[str, float]]:
    return [(m["name"], float(m["time"])) for m in analysis["markers"]]


def _marker_mapping(leader: Dict[str, Any], follower: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Construct marker-based leader->follower time mapping mirroring BlendSpace marker sync.

    Engine behaviour (UE 5.9): leader ticks by delta; followers are positioned by
    matching same-named marker brackets using leader's fraction between its
    previous/next markers. Requires identical cyclic marker pattern (guaranteed
    by BlendSpace marker-data validation; checked here too).
    """
    lm = _marker_sequence(leader)
    fm = _marker_sequence(follower)
    if not lm or not fm:
        return None
    lpat = [m[0] for m in lm]
    fpat = [m[0] for m in fm]
    if not fsync_pattern_matches(lpat, fpat):
        return None
    # find rotation offset o such that fm[(o+k)%M].name == lm[k%N].name for all k
    N, M = len(lm), len(fm)
    offset = None
    for o in range(M):
        if all(fm[(o + k) % M][0] == lm[k][0] for k in range(N)):
            offset = o
            break
    if offset is None:
        return None
    L_lead = leader["length_sec"]
    L_fol = follower["length_sec"]

    def map_time(t: float) -> float:
        tt = t % L_lead
        # find leader bracket [k, k+1] cyclic (handle pre-first-marker segment)
        if tt < lm[0][1]:
            k = N - 1
            a0 = lm[N - 1][1] - L_lead
            a1 = lm[0][1]
        else:
            k = N - 1
            a0 = lm[N - 1][1]
            a1 = lm[0][1] + L_lead
            for i in range(N - 1):
                if lm[i][1] <= tt < lm[i + 1][1]:
                    k = i
                    a0 = lm[i][1]
                    a1 = lm[i + 1][1]
                    break
        u = (tt - a0) / (a1 - a0) if a1 > a0 else 0.0
        j = (offset + k) % M
        jn = (j + 1) % M
        b0 = fm[j][1]
        b1 = fm[jn][1] + (L_fol if jn == 0 else 0.0)
        if b1 <= b0:
            b1 = b0 + 1e-6
        return (b0 + u * (b1 - b0)) % L_fol

    return {"offset": offset, "map_time": map_time, "leader_markers": N, "follower_markers": M}


def evaluate_pair(a: Dict[str, Any], b: Dict[str, Any], samples_n: int = 120) -> Dict[str, Any]:
    """Compare normalized-time sync (no markers) vs marker sync for a clip pair."""
    out: Dict[str, Any] = {
        "clip_a": a["id"], "clip_b": b["id"],
        "both_marked_loops": bool(a["is_loop"] and b["is_loop"] and a["marker_pattern_ok"] and b["marker_pattern_ok"]),
    }
    if not (a["is_loop"] and b["is_loop"]):
        return out
    La, Lb = a["length_sec"], b["length_sec"]
    phase_a = _cycle_phase_fn(a["strikes"]["l"], La)
    phase_b = _cycle_phase_fn(b["strikes"]["l"], Lb)
    mapping_ab = _marker_mapping(a, b)
    mapping_ba = _marker_mapping(b, a)

    def stats(vals: Sequence[float]) -> Dict[str, float]:
        absd = [abs(v) for v in vals]
        return {
            "mean_abs_deg": round(sum(absd) / len(absd) * 360.0, 2),
            "rms_deg": round(math.sqrt(sum(v * v for v in vals) / len(vals)) * 360.0, 2),
            "max_abs_deg": round(max(absd) * 360.0, 2),
            "mean_signed_deg": round(sum(vals) / len(vals) * 360.0, 2),
            "frac_abs_gt_90deg": round(sum(1 for v in absd if v > 0.25) / len(absd), 3),
        }

    phase_no = []
    phase_marker = []
    disagree_no = {"left": 0, "right": 0, "any": 0}
    disagree_ab = {"left": 0, "right": 0, "any": 0}
    disagree_ba = {"left": 0, "right": 0, "any": 0}
    cnt = 0
    for i in range(samples_n):
        s = i / float(samples_n)
        ta = s * La
        tb = s * Lb
        phase_no.append(_wrap_half(phase_a(ta) - phase_b(tb)))
        ca = _sample_time(a, ta)
        cb = _sample_time(b, tb)
        dl = int(ca[0] != cb[0])
        dr = int(ca[1] != cb[1])
        disagree_no["left"] += dl
        disagree_no["right"] += dr
        disagree_no["any"] += int(dl or dr)
        if mapping_ab is not None:
            tbm = mapping_ab["map_time"](ta)
            cm = _sample_time(b, tbm)
            phase_marker.append(_wrap_half(phase_a(ta) - phase_b(tbm)))
            dm = int(ca[0] != cm[0]); dn = int(ca[1] != cm[1])
            disagree_ab["left"] += dm; disagree_ab["right"] += dn; disagree_ab["any"] += int(dm or dn)
        if mapping_ba is not None:
            tam = mapping_ba["map_time"](tb)
            ca_sync = _sample_time(a, tam)
            dl2 = int(ca_sync[0] != cb[0]); dr2 = int(ca_sync[1] != cb[1])
            disagree_ba["left"] += dl2; disagree_ba["right"] += dr2; disagree_ba["any"] += int(dl2 or dr2)
        cnt += 1

    def frac(d: Dict[str, int]) -> Dict[str, float]:
        return {k: round(v / float(cnt), 4) for k, v in d.items()}

    out.update({
        "phase_no_markers": stats(phase_no),
        "phase_marker_sync_ab": stats(phase_marker) if phase_marker else None,
        "contact_disagreement_no_markers": frac(disagree_no),
        "contact_disagreement_marker_ab": frac(disagree_ab) if mapping_ab is not None else None,
        "contact_disagreement_marker_ba": frac(disagree_ba) if mapping_ba is not None else None,
        "marker_mapping_ab": bool(mapping_ab is not None),
        "marker_mapping_ba": bool(mapping_ba is not None),
        "marker_offsets": {
            "ab": mapping_ab["offset"] if mapping_ab else None,
            "ba": mapping_ba["offset"] if mapping_ba else None,
        } if mapping_ab and mapping_ba else None,
    })
    # remaining disagreement after marker sync uses worst direction (leader either clip)
    if mapping_ab is not None and mapping_ba is not None:
        ab = frac(disagree_ab); ba = frac(disagree_ba)
        out["contact_disagreement_marker_worst"] = {k: round(max(ab[k], ba[k]), 4) for k in ab}
    return out


# --------------------------------------------------------------------------- BS sample plan
def expected_velocity_dir_xy(direction_deg: float) -> Tuple[float, float]:
    """Target-skeleton local XY velocity direction for GaitStudio BS Direction.

    Verified against the real output mapping: Direction 0 -> +Y forward,
    -45 -> (+X,+Y) FL, +45 -> (-X,+Y) FR, -135 -> (+X,-Y) BL, +135 -> (-X,-Y) BR.
    """
    th = math.radians(float(direction_deg))
    return (-math.sin(th), math.cos(th))


def predict_sample_slip(analysis: Dict[str, Any], direction_deg: float, anchor_speed: float,
                        rate_scale: float) -> Dict[str, Any]:
    """Predict world-space foot residual velocity for a BS sample at its anchor speed.

    world_foot_vel = rate_scale * clip_local_stance_vel + anchor_speed * expected_dir
    Residual is decomposed into along-track (positive = foot slips forward with
    motion) and lateral components relative to the expected movement direction.
    """
    dx, dy = expected_velocity_dir_xy(direction_deg)
    px, py = -dy, dx
    res: Dict[str, Any] = {"direction_deg": direction_deg, "anchor_speed_cm_s": anchor_speed,
                           "rate_scale": round(rate_scale, 4)}
    for label in ("ankle", "ball"):
        st = (analysis.get("stance_overall") or {}).get(label) or {}
        if not st or st.get("n", 0) <= 0:
            res[label] = {"n": 0}
            continue
        vx = rate_scale * st["vx"] + anchor_speed * dx
        vy = rate_scale * st["vy"] + anchor_speed * dy
        along = vx * dx + vy * dy
        lateral = vx * px + vy * py
        res[label] = {
            "world_vx": round(vx, 2), "world_vy": round(vy, 2),
            "along_cm_s": round(along, 2),
            "lateral_cm_s": round(lateral, 2),
            "residual_cm_s": round(math.hypot(along, lateral), 2),
        }
    rd = analysis.get("root_motion", {}).get("root_dir_xy") or [0.0, 0.0]
    align = rd[0] * dx + rd[1] * dy if math.hypot(rd[0], rd[1]) > 1e-6 else 1.0
    res["clip_dir_alignment"] = round(align, 4)
    res["clip_direction_error_deg"] = round(math.degrees(math.acos(max(-1.0, min(1.0, align)))), 2)
    rm = analysis.get("root_motion") or {}
    res["clip_root_speed_cm_s"] = rm.get("root_speed_cm_s")
    # anchored cadence / cycle duration
    cad = analysis.get("cadence_steps_per_min")
    per = analysis.get("period_sec")
    res["anchored_cadence_steps_per_min"] = round(cad * rate_scale, 2) if cad else None
    res["anchored_cycle_sec"] = round(per / rate_scale, 4) if per and rate_scale > 0 else None
    res["anchored_stride_cm"] = round(anchor_speed * (per / rate_scale), 2) if per and rate_scale > 0 and anchor_speed > 0 else None
    return res


def _clip_available(analysis: Dict[str, Any]) -> bool:
    return bool(analysis)


def resolve_roles(asset_map: Dict[str, Any], analyses: Dict[str, Dict[str, Any]],
                  role_overrides: Optional[Dict[str, List[str]]] = None,
                  available_packages: Optional[set] = None) -> Dict[str, Any]:
    """Resolve first available candidate per role, with optional prepended overrides.

    `role_overrides`: role -> ordered list of clip ids (prepended before map candidates).
    A value of [] or None disables the role. Clips must exist in analyses and, if
    `available_packages` is provided, their package must be present on disk.
    """
    roles = asset_map.get("roles") or {}
    selected: Dict[str, Optional[Dict[str, Any]]] = {}
    tried: Dict[str, List[str]] = {}
    problems: List[str] = []
    overrides = role_overrides or {}
    for role, cands in roles.items():
        override_ids = overrides.get(role)
        candidate_list: List[Dict[str, Any]] = []
        if override_ids:
            for cid in override_ids:
                an = analyses.get(cid)
                if an is not None:
                    candidate_list.append({"clip_id": cid, "package": an["package"], "tier": an.get("tier"),
                                           "length_sec": an["length_sec"], "source": "role_override"})
        elif override_ids is not None and len(override_ids) == 0:
            # explicitly disabled role
            selected[role] = None
            tried[role] = []
            continue
        candidate_list.extend(cands)
        picked = None
        tr = []
        for c in candidate_list:
            cid = c.get("clip_id")
            pkg = c.get("package")
            tr.append(pkg)
            an = analyses.get(cid)
            if an is None:
                continue
            if available_packages is not None and pkg and pkg not in available_packages:
                continue
            if an.get("motion_class") != "stationary" and not an.get("is_loop"):
                # moving non-loop clips must not be selected as loop roles
                continue
            picked = {**c, "clip_id": cid, "package": pkg or an["package"]}
            break
        selected[role] = picked
        tried[role] = tr
    for role in ("idle", "walk_f", "run_f", "sprint_f", "fall"):
        if selected.get(role) is None and role not in overrides:
            problems.append("required role unresolved: " + role)
    return {"selected": selected, "tried": tried, "problems": problems}


def build_bs_samples(asset_map: Dict[str, Any], selected: Dict[str, Optional[Dict[str, Any]]],
                     analyses: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Mirror Stage/Animation/GaitStudio gait_plan.build_bs_samples using real analyses."""
    bs = asset_map.get("blendspace") or {}
    axes = bs.get("axes") or []
    lo, hi = bs.get("rate_scale_clamp") or [0.75, 1.35]
    defaults = bs.get("default_natural_speeds_cm_s") or {}
    samples: List[Dict[str, Any]] = []
    problems: List[str] = []
    skipped_optional: List[Dict[str, Any]] = []
    used_roles: Dict[str, int] = {}
    seen = set()
    xmin = float(axes[0]["min"]) if len(axes) > 0 else -1e9
    xmax = float(axes[0]["max"]) if len(axes) > 0 else 1e9
    ymin = float(axes[1]["min"]) if len(axes) > 1 else -1e9
    ymax = float(axes[1]["max"]) if len(axes) > 1 else 1e9

    def role_family(role: str) -> str:
        for prefix in ("crouch_walk", "crouch", "walk", "run", "sprint", "idle"):
            if role.startswith(prefix):
                return prefix
        return role

    for row in bs.get("sample_rows") or []:
        speed = float(row.get("speed", 0.0))
        for spec in row.get("samples") or []:
            direction = float(spec.get("direction", 0.0))
            role = spec.get("role")
            entry = selected.get(role)
            # if role disabled explicitly -> entry None; fallback allowed only via fallback_role
            role_used = role
            if entry is None:
                fb = spec.get("fallback_role")
                if fb and selected.get(fb) is not None:
                    entry = selected.get(fb)
                    role_used = fb
            if entry is None:
                item = {"row": row.get("row"), "direction": direction, "speed": speed, "role": role,
                        "optional": bool(spec.get("optional"))}
                if spec.get("optional"):
                    skipped_optional.append(item)
                else:
                    problems.append("unresolved sample %s dir=%s role=%s" % (row.get("row"), direction, role))
                continue
            if not (xmin <= direction <= xmax and ymin <= speed <= ymax):
                problems.append("sample out of axis range dir=%s speed=%s" % (direction, speed))
                continue
            key = (round(direction, 4), round(speed, 4))
            if key in seen:
                problems.append("duplicate sample coordinate %s" % (key,))
                continue
            seen.add(key)
            an = analyses[entry["clip_id"]]
            fam = role_family(role)
            default_nat = float(defaults.get(fam, defaults.get("walk", 175.0)))
            measured = an.get("natural_speed_cm_s")
            ns = measured if measured is not None else default_nat
            ns_src = an.get("natural_speed_source") if measured is not None else "default"
            if speed <= 0.0:
                rate = 1.0
                ns_used = 0.0
                ns_src = "idle"
            else:
                if measured is not None:
                    ns_used = measured
                else:
                    ns_used = default_nat
                    ns_src = "default"
                rate = max(float(lo), min(float(hi), speed / max(1.0, ns_used)))
            slip = predict_sample_slip(an, direction, speed, rate) if speed > 0 else {
                "direction_deg": direction, "anchor_speed_cm_s": 0.0, "rate_scale": 1.0,
                "ankle": {"n": 0}, "ball": {"n": 0}, "clip_direction_error_deg": 0.0,
            }
            sample = {
                "row": row.get("row"),
                "direction": direction,
                "speed": speed,
                "role_requested": role,
                "role_used": role_used,
                "fallback_used": role_used != role,
                "clip_id": entry["clip_id"],
                "package": entry["package"],
                "tier": entry.get("tier"),
                "rate_scale": round(rate, 4),
                "natural_speed_cm_s": round(ns_used, 3),
                "natural_speed_source": ns_src,
                "rate_clamped": bool(speed > 0 and (speed / max(1.0, ns_used) < float(lo) - 1e-9
                                                    or speed / max(1.0, ns_used) > float(hi) + 1e-9)),
                "markers_planned": len(an.get("markers") or []),
                "marker_pattern_ok": bool(an.get("marker_pattern_ok")),
                "is_marked_loop": bool(an.get("is_loop") and an.get("marker_pattern_ok")),
                "slip": slip,
            }
            samples.append(sample)
            used_roles[role_used] = used_roles.get(role_used, 0) + 1
    marker_patterns = []
    for s in samples:
        an = analyses[s["clip_id"]]
        marker_patterns.append([m["name"] for m in an.get("markers") or []] if s["is_marked_loop"] else [])
    expected_idx = expected_sample_index_with_markers(marker_patterns)
    marked_count = sum(1 for p in marker_patterns if p)
    return {
        "samples": samples,
        "problems": problems,
        "skipped_optional": skipped_optional,
        "used_roles": used_roles,
        "rate_scale_clamp": [float(lo), float(hi)],
        "marker_validation": {
            "sample_count": len(samples),
            "marked_sample_count": marked_count,
            "unmarked_sample_count": len(samples) - marked_count,
            "expected_sample_index_with_markers": expected_idx,
            "marker_sync_will_activate": bool(expected_idx is not None and marked_count > 0),
            "note": "UE5.9 ValidateSampleData_Internal requires every marked sample to share a cyclic marker-name pattern; unmarked samples (idle/fall) are ignored.",
        },
    }


def compute_pair_metrics_for_plan(bs_plan: Dict[str, Any], analyses: Dict[str, Dict[str, Any]],
                                  only_neighbors: bool = True) -> List[Dict[str, Any]]:
    """Evaluate unique clip pairs that can co-blend in a BS sample grid."""
    samples = [s for s in bs_plan.get("samples", []) if s["speed"] > 0 and s.get("is_marked_loop")]
    pairs: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for i in range(len(samples)):
        for j in range(i + 1, len(samples)):
            a, b = samples[i], samples[j]
            if a["clip_id"] == b["clip_id"]:
                continue
            if only_neighbors:
                ddir = abs(a["direction"] - b["direction"])
                ddir = min(ddir, 360.0 - ddir)
                dspeed = abs(a["speed"] - b["speed"])
                # grid neighbors: adjacent direction steps or adjacent speed anchor rows
                if ddir > 45.001:
                    continue
                if dspeed > 205.001:
                    continue
            key = tuple(sorted((a["clip_id"], b["clip_id"])))
            rec = pairs.setdefault(key, {"clip_a": key[0], "clip_b": key[1], "example_pairs": []})
            if len(rec["example_pairs"]) < 4:
                rec["example_pairs"].append({
                    "a": {"dir": a["direction"], "speed": a["speed"], "role": a["role_requested"]},
                    "b": {"dir": b["direction"], "speed": b["speed"], "role": b["role_requested"]},
                })
    out = []
    for key in sorted(pairs):
        a = analyses.get(key[0]); b = analyses.get(key[1])
        if not a or not b:
            continue
        m = evaluate_pair(a, b)
        m["example_pairs"] = pairs[key]["example_pairs"]
        out.append(m)
    return out


# --------------------------------------------------------------------------- trim plan (optional)
def compute_trim_window(analysis: Dict[str, Any], target_cycles: int) -> Optional[Dict[str, Any]]:
    """Compute a clean cyclic crop [start_t, end_t] covering target_cycles L->L strides.

    Returns None when the clip already has <= target_cycles (no trim needed) or
    cannot be safely cropped. Used only for optional loop-copy trimming
    (source assets are never modified)."""
    if not analysis.get("is_loop") or not analysis.get("marker_pattern_ok"):
        return None
    l_strikes = sorted(analysis["strikes"]["l"])
    cycles = int(analysis.get("cycles") or 0)
    if target_cycles <= 0 or target_cycles >= cycles:
        return None
    L = analysis["length_sec"]
    # choose window starting at the first L strike and ending at the next target_cycles-th L strike
    best = None
    for i, t0 in enumerate(l_strikes):
        t1 = l_strikes[(i + target_cycles) % len(l_strikes)]
        if i + target_cycles >= len(l_strikes):
            t1 += L
        span = t1 - t0
        if span <= 0 or t1 > L + 1e-6:
            continue
        # prefer window wholly inside [0, L] and near a clean frame boundary
        if 0.0 <= t0 < t1 <= L + 1e-6:
            if best is None or t0 < best["start_t"]:
                best = {"start_t": round(t0, 4), "end_t": round(min(t1, L), 4),
                        "start_frame": int(round(t0 * analysis["fps"])),
                        "end_frame": int(round(min(t1, L) * analysis["fps"])),
                        "target_cycles": target_cycles, "original_cycles": cycles}
    if best is None:
        return None
    if best["end_frame"] - best["start_frame"] < max(4, int(round(analysis["fps"] * 0.2))):
        return None
    return best


def proposed_markers_for_trim(analysis: Dict[str, Any], trim: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Shift marker times into the trimmed copy [start_t, end_t)."""
    t0 = trim["start_t"]
    t1 = trim["end_t"]
    out = []
    for m in analysis.get("markers") or []:
        t = m["time"]
        # include strikes in [t0, t1), plus map strike at t1 to start only if it is same-name as start
        if t0 - 1e-6 <= t < t1 - 1e-4:
            nt = round(t - t0, 4)
        elif t < t0:
            continue
        else:
            continue
        out.append({"name": m["name"], "time": nt, "side": m["side"], "source": m["source"]})
    # if start marker missing (window started at L strike but strike time slightly before t0) add boundary L
    if not out or not any(abs(x["time"]) < 0.02 and x["name"] == MARKER_LEFT for x in out):
        out.append({"name": MARKER_LEFT, "time": 0.0, "side": "l", "source": analysis["strike_sources"]["l"]})
    out.sort(key=lambda x: x["time"])
    return out
