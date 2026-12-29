#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only UE 5.9 authoring uasset reader for Stage/Animation/MotionSourceReview.

No Unreal Editor / UE MCP / third-party packages are used.  This module only
reads .uasset bytes.  It understands the UE 5.9 authoring representation used by
Epic's Game Animation Sample (MotionSample) and by ThreeBody's existing
retargeted AnimSequences:

  UAnimSequence -> DataModelInterface = UAnimationSequencerDataModel
    -> MovieScene
      -> MovieSceneControlRigParameterTrack
        -> MovieSceneControlRigParameterSection
          * TransformParameterNamesAndCurves: 88 FK control channels
          * ScalarParameterNamesAndCurves: curve control channels
    -> LegacyCurveData.FloatCurves (FRichCurve keys, 60 Hz in GASP)

In UE 5.9 UAnimationSequencerDataModel::GetBoneAnimationTracks() is deprecated
and returns an empty array; FBoneAnimationTrack-equivalent raw keys are
generated from the FK ControlRig channels.  This reader decodes those channel
keys directly and evaluates the same FK control semantics offline.  No assets
are loaded by Unreal from source packages.

Channel serialization layout was checked against UE 5.9 sources:
  Engine/Source/Runtime/MovieScene/Private/Channels/MovieSceneCurveChannelImpl.cpp
  Engine/Plugins/Animation/AnimationData/Source/AnimationData/Private/AnimSequencerDataModel.cpp
  Engine/Plugins/Animation/ControlRig/Source/ControlRig/Private/Rigs/FKControlRig.cpp
  Engine/Source/Runtime/Engine/Private/Animation/ReferenceSkeleton.cpp
"""
from __future__ import annotations

import hashlib
import math
import pathlib
import struct
from typing import Any, Dict, List, Optional, Sequence, Tuple

PACKAGE_FILE_TAG = 0x9E2A83C1

# UE 5.9 ERichCurveExtrapolation / ERichCurveInterpMode numeric values
RCCE_CYCLE = 0
RCCE_CYCLE_WITH_OFFSET = 1
RCCE_OSCILLATE = 2
RCCE_LINEAR = 3
RCCE_CONSTANT = 4
RCCE_NONE = 5
RCIM_LINEAR = 0
RCIM_CONSTANT = 1
RCIM_CUBIC = 2
RCIM_NONE = 3


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class Reader:
    def __init__(self, data: bytes, pos: int = 0) -> None:
        self.d = data
        self.p = pos

    def i32(self) -> int:
        v = struct.unpack_from("<i", self.d, self.p)[0]
        self.p += 4
        return v

    def u32(self) -> int:
        v = struct.unpack_from("<I", self.d, self.p)[0]
        self.p += 4
        return v

    def i64(self) -> int:
        v = struct.unpack_from("<q", self.d, self.p)[0]
        self.p += 8
        return v

    def u8(self) -> int:
        v = self.d[self.p]
        self.p += 1
        return v

    def raw(self, n: int) -> bytes:
        v = self.d[self.p:self.p + n]
        if len(v) != n:
            raise ValueError("unexpected end of buffer")
        self.p += n
        return v

    def fstr(self) -> str:
        n = self.i32()
        if n == 0:
            return ""
        if n > 0:
            if n > 65536:
                raise ValueError(f"implausible FString length {n}")
            s = self.d[self.p:self.p + n - 1].decode("latin1")
            self.p += n
            return s
        n = -n
        if n > 65536:
            raise ValueError(f"implausible UTF16 FString length {n}")
        s = self.d[self.p:self.p + 2 * (n - 1)].decode("utf-16le", errors="replace")
        self.p += 2 * n
        return s

    def fname(self, names: Sequence[str]) -> str:
        idx, num = self.i32(), self.i32()
        if not (0 <= idx < len(names)):
            raise ValueError(f"FName index {idx} outside name table {len(names)}")
        base = names[idx]
        return base if num == 0 else f"{base}#{num}"


def parse_package(data: bytes) -> Dict[str, Any]:
    """Parse UE 5.9 package header, name/import/export tables (read-only)."""
    r = Reader(data, 0)
    if r.u32() != PACKAGE_FILE_TAG:
        raise ValueError("not a UE package (bad package tag)")
    legacy = r.i32()
    if legacy >= 0:
        raise ValueError(f"unsupported legacy version {legacy}")
    if legacy != -4:
        r.i32()
    ue4 = r.i32()
    ue5 = r.i32()
    r.i32()  # FileVersionLicenseeUE
    if ue5 < 1012:
        raise ValueError(f"property tag format too old (UE5={ue5})")
    if ue5 >= 1016:
        r.raw(20)  # SavedHash FIoHash
        r.i32()    # TotalHeaderSize
    cv_count = r.i32()
    r.raw(cv_count * 20)
    if ue5 < 1016:
        r.i32()
    pkg_name = r.fstr()
    pkg_flags = r.u32()
    name_count = r.i32()
    name_off = r.i32()
    if ue5 >= 1008:
        r.i32()
        r.i32()
    r.fstr()  # LocalizationId
    r.i32()
    r.i32()
    exp_count = r.i32()
    exp_off = r.i32()
    imp_count = r.i32()
    imp_off = r.i32()
    if ue5 >= 1015:
        r.i32(); r.i32(); r.i32(); r.i32()

    nr = Reader(data, name_off)
    names: List[str] = []
    for _ in range(name_count):
        names.append(nr.fstr())
        nr.raw(4)

    imports: List[Dict[str, Any]] = []
    ir = Reader(data, imp_off)
    for _ in range(imp_count):
        cp = ir.fname(names)
        cn = ir.fname(names)
        outer = ir.i32()
        on = ir.fname(names)
        pn = ir.fname(names)
        opt = ir.i32() if ue5 >= 1003 else 0
        imports.append({"class_package": cp, "class_name": cn, "outer": outer,
                        "name": on, "package": pn, "optional": opt})

    exports: List[Dict[str, Any]] = []
    er = Reader(data, exp_off)
    for _ in range(exp_count):
        rec = er.p
        ci = er.i32(); si = er.i32(); ti = er.i32(); oi = er.i32()
        on = er.fname(names)
        flags = er.u32()
        ssize = er.i64()
        soff = er.i64()
        er.p = rec + 112
        exports.append({"class": ci, "super": si, "template": ti, "outer": oi,
                        "name": on, "flags": flags, "size": ssize, "offset": soff})
    return {"pkg": pkg_name, "ue4": ue4, "ue5": ue5, "pkg_flags": pkg_flags,
            "names": names, "imports": imports, "exports": exports}


def export_class_name(pkg: Dict[str, Any], exp: Dict[str, Any]) -> str:
    ci = exp["class"]
    if ci < 0:
        idx = -ci - 1
        if 0 <= idx < len(pkg["imports"]):
            im = pkg["imports"][idx]
            return im["name"] if im["class_name"] == "Class" else im["class_name"]
    elif 0 <= ci < len(pkg["exports"]):
        return pkg["exports"][ci]["name"]
    return ""


def read_props(data: bytes, names: Sequence[str], pos: int, end: int) -> Tuple[List[Dict[str, Any]], int]:
    """Read one tagged-property stream up to and including the None terminator."""
    r = Reader(data, pos)
    props: List[Dict[str, Any]] = []
    while True:
        if r.p + 8 > end:
            raise ValueError("tagged property stream ran past end without None")
        start = r.p
        nm = r.fname(names)
        if nm == "None" or nm.startswith("None#"):
            return props, r.p
        nodes: List[Tuple[str, int]] = []
        remaining = 1
        while remaining > 0:
            tn = r.fname(names)
            ic = r.i32()
            nodes.append((tn, ic))
            remaining += ic - 1
            if remaining > 64:
                raise ValueError("property type nesting too deep")
        size = r.i32()
        flags = r.u8()
        if flags & 0x01:
            r.i32()
        if flags & 0x02:
            r.raw(16)
        if flags & 0x04:
            ext = r.u8()
            if ext & 0x02:
                r.u8(); r.u8()
            if ext & 0x04:
                r.u8()
        vs = r.p
        if vs + size > end or vs + size > len(data):
            raise ValueError(f"property {nm} value outside stream")
        val = data[vs:vs + size]
        r.p = vs + size
        props.append({"name": nm, "types": [n[0] for n in nodes], "size": size,
                      "flags": flags, "vstart": vs, "value": val})
        if r.p <= start:
            raise ValueError("property reader stalled")


def read_props_first(data: bytes, names: Sequence[str], start: int, end: int,
                     need_any: Optional[Sequence[str]] = None) -> Tuple[List[Dict[str, Any]], int]:
    for delta in (1, 0, 2, 3, 4):
        if start + delta >= end:
            continue
        try:
            props, pos = read_props(data, names, start + delta, end)
        except Exception:
            continue
        if not props:
            continue
        if any(p["name"].startswith("<bad") for p in props):
            continue
        if need_any is not None and not any(p["name"] in need_any for p in props):
            continue
        return props, pos
    return [], start


def fname_value(b: bytes, names: Sequence[str]) -> str:
    idx, num = struct.unpack_from("<ii", b, 0)
    if not (0 <= idx < len(names)):
        raise ValueError(f"FName index {idx} outside name table")
    base = names[idx]
    return base if num == 0 else f"{base}#{num}"


def prop_map(props: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {p["name"]: p for p in props}


def prop_bool(p: Optional[Dict[str, Any]]) -> bool:
    if p is None:
        return False
    # UE FPropertyTag stores bool value in the property-tag flags word.
    return bool(p["flags"] & 0x10)


def prop_scalar(p: Optional[Dict[str, Any]]) -> float:
    if p is None or len(p["value"]) != 4:
        raise ValueError("missing float/int property")
    return struct.unpack_from("<f", p["value"], 0)[0] if p["types"][0] == "FloatProperty" else float(struct.unpack_from("<i", p["value"], 0)[0])


def parse_registry_tags(data: bytes, class_name: str) -> Optional[Dict[str, str]]:
    """Parse AssetRegistry tags embedded after a class path string."""
    pat = ("/Script/Engine." + class_name).encode("ascii")
    i = data.find(pat)
    if i < 0:
        pat = ("/Script/" + class_name).encode("ascii")
        i = data.find(pat)
    if i < 0:
        return None
    p = i + len(pat) + 1
    try:
        n = struct.unpack_from("<i", data, p)[0]
        p += 4
        if n < 0 or n > 1024:
            return None
        out: Dict[str, str] = {}
        for _ in range(n):
            ln = struct.unpack_from("<i", data, p)[0]
            p += 4
            if ln <= 0 or ln > 8192 or p + ln > len(data):
                return None
            k = data[p:p + ln - 1].decode("latin1", errors="replace")
            p += ln
            ln = struct.unpack_from("<i", data, p)[0]
            p += 4
            if ln < 0 or ln > 65536 or p + ln > len(data):
                return None
            v = data[p:p + ln - 1].decode("latin1", errors="replace") if ln else ""
            p += ln
            out[k] = v
        return out
    except Exception:
        return None


# --------------------------------------------------------------------------- channels

def decode_float_channel(b: bytes) -> Dict[str, Any]:
    """Decode serialized FMovieSceneFloatChannel (UE 5.9 Save/Load path).

    Layout:
      uint8 PreInfinityExtrap, uint8 PostInfinityExtrap
      int32 times_element_size(4), int32 times_count, int32 times[times_count]
      int32 values_element_size(28), int32 values_count, values[values_count*size]
      float DefaultValue, uint8 bHasDefaultValue + 3 pad
      int32 TickResolution.Numerator, int32 TickResolution.Denominator
      uint8 bShowCurve + 3 pad
    FMovieSceneFloatValue raw 28-byte memory layout:
      Value, Tangent{Arrive,Leave,ArriveWeight,LeaveWeight,TangentWeightMode(B)+3pad},
      InterpMode(B), TangentMode(B), PaddingByte(B), UnserializedPaddingBytes[1]
    """
    if len(b) < 38:
        raise ValueError(f"scroll channel too short: {len(b)}")
    pre, post = b[0], b[1]
    p = 2
    t_esz, n_t = struct.unpack_from("<ii", b, p); p += 8
    if t_esz != 4 or n_t < 0 or p + n_t * 4 > len(b):
        raise ValueError("bad channel times array")
    times = list(struct.unpack_from(f"<{n_t}i", b, p)) if n_t else []
    p += n_t * 4
    v_esz, n_v = struct.unpack_from("<ii", b, p); p += 8
    if v_esz != 28 or n_v < 0 or p + n_v * v_esz > len(b):
        raise ValueError("bad channel values array")
    values = []
    for i in range(n_v):
        o = p + i * 28
        value, arr, leave, arr_w, leave_w = struct.unpack_from("<5f", b, o)
        weight_mode = b[o + 20]
        interp = b[o + 24]
        tangent_mode = b[o + 25]
        values.append({"value": value, "arrive": arr, "leave": leave,
                       "arrive_weight": arr_w, "leave_weight": leave_w,
                       "weight_mode": weight_mode, "interp": interp,
                       "tangent_mode": tangent_mode})
    p += n_v * 28
    default_value = struct.unpack_from("<f", b, p)[0]; p += 4
    has_default = bool(b[p]); p += 4
    tick_num, tick_den = struct.unpack_from("<ii", b, p); p += 8
    show_curve = bool(b[p]); p += 4
    if p != len(b):
        raise ValueError(f"channel trailing bytes {len(b) - p}")
    if len(times) != len(values):
        raise ValueError("channel times/values length mismatch")
    return {"pre": pre, "post": post, "times": times, "values": values,
            "default_value": default_value, "has_default": has_default,
            "tick_num": tick_num, "tick_den": tick_den, "show_curve": show_curve}


def channel_has_data(ch: Optional[Dict[str, Any]]) -> bool:
    return bool(ch) and (len(ch["values"]) > 0 or ch["has_default"])


def _extrapolate_linear(t0: float, v0: float, t1: float, v1: float, t: float) -> float:
    if t1 == t0:
        return v1
    return v0 + (v1 - v0) * ((t - t0) / (t1 - t0))


def eval_float_channel(ch: Dict[str, Any], tick: float) -> float:
    """Evaluate FMovieSceneFloatChannel at tick (same units as channel.times).

    Supports the key interpolation modes present in selected MotionSample clips
    (Linear and Constant).  Cubic/cyclic channels are rejected loudly rather
    than approximated silently.
    """
    n = len(ch["values"])
    if n == 0:
        if ch["has_default"]:
            return ch["default_value"]
        raise ValueError("channel has no data")
    times = ch["times"]
    vals = ch["values"]
    # Fast path: integer tick exactly on a key.
    if abs(tick - round(tick)) < 1e-6:
        ti = int(round(tick))
        # Uniform 0..N-1 channels (vast majority of GKF tracks)
        if 0 <= ti < n and times[0] == 0 and times[-1] == n - 1:
            if all(times[i] == i for i in range(n)):
                return vals[ti]["value"]
        if ti in times:
            return vals[times.index(ti)]["value"]
    if tick <= times[0]:
        if tick == times[0]:
            return vals[0]["value"]
        if ch["pre"] == RCCE_CONSTANT:
            return vals[0]["value"]
        if ch["pre"] == RCCE_LINEAR:
            if n >= 2:
                return _extrapolate_linear(times[0], vals[0]["value"], times[1], vals[1]["value"], tick)
            return vals[0]["value"]
        raise ValueError(f"unsupported pre extrapolation {ch['pre']} at tick {tick}")
    if tick >= times[-1]:
        if tick == times[-1]:
            return vals[-1]["value"]
        if ch["post"] == RCCE_CONSTANT:
            return vals[-1]["value"]
        if ch["post"] == RCCE_LINEAR:
            if n >= 2:
                return _extrapolate_linear(times[-2], vals[-2]["value"], times[-1], vals[-1]["value"], tick)
            return vals[-1]["value"]
        raise ValueError(f"unsupported post extrapolation {ch['post']} at tick {tick}")
    # Binary search segment times[i] <= tick < times[i+1]
    lo, hi = 0, n - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if times[mid] <= tick:
            lo = mid
        else:
            hi = mid
    k0, k1 = vals[lo], vals[hi]
    t0, t1 = times[lo], times[hi]
    mode = k0["interp"]
    if mode == RCIM_CONSTANT:
        return k0["value"]
    if mode == RCIM_LINEAR:
        return _extrapolate_linear(t0, k0["value"], t1, k1["value"], tick)
    raise ValueError(f"unsupported channel interp mode {mode} between ticks {t0}..{t1}")


# --------------------------------------------------------------------------- rich curves

def decode_rich_curve(props: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    pm = prop_map(props)
    keys_prop = pm.get("Keys")
    keys = []
    if keys_prop is not None:
        v = keys_prop["value"]
        n = struct.unpack_from("<i", v, 0)[0]
        if 4 + n * 27 != len(v):
            raise ValueError(f"RichCurve keys size mismatch: n={n}, bytes={len(v)}")
        for i in range(n):
            interp, tmode, wmode, time, value, arr, arr_w, leave, leave_w = struct.unpack_from("<3B6f", v, 4 + i * 27)
            keys.append({"interp": interp, "tangent_mode": tmode, "weight_mode": wmode,
                         "time": time, "value": value, "arrive": arr, "arrive_weight": arr_w,
                         "leave": leave, "leave_weight": leave_w})
    return {"keys": keys,
            "default_value": prop_scalar(pm.get("DefaultValue")),
            "pre": struct.unpack_from("<i", pm["PreInfinityExtrap"]["value"], 0)[0] if "PreInfinityExtrap" in pm else RCCE_NONE,
            "post": struct.unpack_from("<i", pm["PostInfinityExtrap"]["value"], 0)[0] if "PostInfinityExtrap" in pm else RCCE_NONE}


def eval_rich_curve(curve: Dict[str, Any], time_sec: float) -> float:
    keys = curve["keys"]
    if not keys:
        return 0.0
    # RichCurve key times are stored as float32; frame times from 30 fps rationals
    # can differ by ~1e-7s.  Snap to keys within a small epsilon so exact key
    # times (notably constant/step curves) evaluate to the key's own value.
    eps_t = 1e-6
    if time_sec <= keys[0]["time"] + eps_t:
        return keys[0]["value"]
    if time_sec >= keys[-1]["time"] - eps_t:
        return keys[-1]["value"]
    lo, hi = 0, len(keys) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if keys[mid]["time"] <= time_sec + eps_t:
            lo = mid
        else:
            hi = mid
    if abs(time_sec - keys[lo]["time"]) <= eps_t:
        return keys[lo]["value"]
    if abs(time_sec - keys[hi]["time"]) <= eps_t:
        return keys[hi]["value"]
    k0, k1 = keys[lo], keys[hi]
    if k0["interp"] == RCIM_CONSTANT:
        return k0["value"]
    if k0["interp"] == RCIM_LINEAR:
        return _extrapolate_linear(k0["time"], k0["value"], k1["time"], k1["value"], time_sec)
    if k0["interp"] == RCIM_CUBIC:
        # UE::Curves::EvalForTwoKeys unweighted cubic path:
        #   P1 = P0 + LeaveTangent * Diff / 3
        #   P2 = P3 - ArriveTangent * Diff / 3
        #   BezierInterp(P0,P1,P2,P3,Alpha)
        diff = k1["time"] - k0["time"]
        if diff <= 0.0:
            return k0["value"]
        alpha = (time_sec - k0["time"]) / diff
        p0, p3 = k0["value"], k1["value"]
        p1 = p0 + k0["leave"] * diff / 3.0
        p2 = p3 - k1["arrive"] * diff / 3.0
        p01 = p0 + (p1 - p0) * alpha
        p12 = p1 + (p2 - p1) * alpha
        p23 = p2 + (p3 - p2) * alpha
        p012 = p01 + (p12 - p01) * alpha
        p123 = p12 + (p23 - p12) * alpha
        return p012 + (p123 - p012) * alpha
    raise ValueError(f"unsupported RichCurve interp {k0['interp']}")


def parse_float_curves(value: bytes, names: Sequence[str], start_abs: int, end_abs: int, data: bytes) -> List[Dict[str, Any]]:
    """Parse AnimationCurveData.FloatCurves array value bytes via absolute offsets."""
    n = struct.unpack_from("<i", value, 0)[0]
    pos = start_abs + 4
    out: List[Dict[str, Any]] = []
    for _ in range(n):
        props, pos = read_props(data, names, pos, end_abs)
        pm = prop_map(props)
        rc = decode_rich_curve(read_props(data, names, pm["FloatCurve"]["vstart"],
                                          pm["FloatCurve"]["vstart"] + pm["FloatCurve"]["size"])[0])
        curve_name = fname_value(pm["CurveName"]["value"], names)
        flags = struct.unpack_from("<i", pm["CurveTypeFlags"]["value"], 0)[0] if "CurveTypeFlags" in pm else 0
        out.append({"name": curve_name, "curve_type_flags": flags, "rich_curve": rc})
    if pos != end_abs:
        raise ValueError(f"FloatCurves parse ended at {pos}, expected {end_abs}")
    return out


# --------------------------------------------------------------------------- skeleton

def _parse_transform_doubles(vals: Sequence[float]) -> Tuple[Tuple[float, float, float, float], Tuple[float, float, float], Tuple[float, float, float]]:
    q = qnorm(tuple(float(x) for x in vals[0:4]))
    t = (float(vals[4]), float(vals[5]), float(vals[6]))
    s = (float(vals[7]), float(vals[8]), float(vals[9]))
    return (q, t, s)  # type: ignore[return-value]


def parse_skeleton_from_package(data: bytes) -> Dict[str, Any]:
    """Read USkeleton raw ref pose + Skeleton.BoneTree + virtual bones."""
    pkg = parse_package(data)
    names = pkg["names"]
    sk_exp = None
    for e in pkg["exports"]:
        if export_class_name(pkg, e) == "Skeleton":
            sk_exp = e
            break
    if sk_exp is None:
        raise ValueError("no Skeleton export")
    props, props_end = read_props_first(data, names, sk_exp["offset"], sk_exp["offset"] + sk_exp["size"],
                                        need_any=("BoneTree",))
    pm = prop_map(props)
    bone_tree_count = struct.unpack_from("<i", pm["BoneTree"]["value"], 0)[0] if "BoneTree" in pm else None
    # VirtualBones is array of FVirtualBone serialized as tagged struct properties.
    virtual_bones: List[Dict[str, str]] = []
    if "VirtualBones" in pm:
        vb = pm["VirtualBones"]["value"]
        cnt = struct.unpack_from("<i", vb, 0)[0]
        pos = 4
        for _ in range(cnt):
            ps, pos = read_props(vb, names, pos, len(vb))
            d = prop_map(ps)
            virtual_bones.append({
                "source": fname_value(d["SourceBoneName"]["value"], names),
                "target": fname_value(d["TargetBoneName"]["value"], names),
                "name": fname_value(d["VirtualBoneName"]["value"], names),
            })
        if pos != len(vb):
            raise ValueError("VirtualBones parse mismatch")
    # FReferenceSkeleton follows tagged properties (with a small possible pad).
    cand = None
    for delta in range(0, 25, 4):
        p = props_end + delta
        try:
            rc = Reader(data, p)
            n_info = rc.i32()
            if n_info <= 0 or n_info > 1024:
                continue
            infos = []
            ok = True
            for _ in range(n_info):
                idx, num = rc.i32(), rc.i32()
                if not (0 <= idx < len(names)):
                    ok = False; break
                bname = names[idx] if num == 0 else f"{names[idx]}#{num}"
                parent = rc.i32()
                exp = rc.fstr()
                if parent < -1 or parent >= n_info or "\x00" in exp or len(exp) > 128:
                    ok = False; break
                infos.append({"name": bname, "parent": parent, "export_name": exp.strip("\x00")})
            if not ok:
                continue
            n_pose = rc.i32()
            if n_pose != n_info:
                continue
            poses = []
            for _ in range(n_pose):
                vals = struct.unpack_from("<10d", data, rc.p); rc.p += 80
                poses.append(_parse_transform_doubles(vals))
            # RawNameToIndexMap: either TMap serialized count + pairs or empty; we
            # do not require the map, only validate remaining offsets are sane.
            cand = {"raw_bones": infos, "raw_ref_pose": poses, "after_poses": rc.p}
            break
        except Exception:
            continue
    if cand is None:
        raise ValueError("failed to locate FReferenceSkeleton after USkeleton properties")
    raw_bones = cand["raw_bones"]
    for i, b in enumerate(raw_bones):
        b["index"] = i
        b["ref"] = cand["raw_ref_pose"][i]
    # Add virtual bones (parent = source bone; local = target_cs * inverse(source_cs)).
    by_name = {b["name"]: b for b in raw_bones}
    cs = component_pose(raw_bones, {b["name"]: b["ref"] for b in raw_bones})
    final_bones = [dict(b) for b in raw_bones]
    for vb in virtual_bones:
        if vb["source"] not in by_name or vb["target"] not in by_name:
            raise ValueError(f"virtual bone {vb} references missing raw bone")
        local = relative_transform(cs[vb["target"]], cs[vb["source"]])
        idx = len(final_bones)
        rec = {"name": vb["name"], "index": idx, "parent": by_name[vb["source"]]["index"],
               "raw_index": None, "virtual": True, "source": vb["source"], "target": vb["target"],
               "export_name": vb["name"], "ref": local}
        final_bones.append(rec)
    return {"package": pkg, "raw_bones": raw_bones, "virtual_bones": virtual_bones,
            "final_bones": final_bones, "bone_tree_count": bone_tree_count,
            "ref_component": cs}


# --------------------------------------------------------------------------- math

def qmul(a: Sequence[float], b: Sequence[float]) -> Tuple[float, float, float, float]:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def qnorm(q: Sequence[float]) -> Tuple[float, float, float, float]:
    n = math.sqrt(sum(float(x) * float(x) for x in q))
    if n <= 1e-20:
        return (0.0, 0.0, 0.0, 1.0)
    return tuple(float(x) / n for x in q)  # type: ignore[return-value]


def qinv(q: Sequence[float]) -> Tuple[float, float, float, float]:
    x, y, z, w = q
    n2 = x * x + y * y + z * z + w * w
    if n2 <= 1e-20:
        return (0.0, 0.0, 0.0, 1.0)
    return (-x / n2, -y / n2, -z / n2, w / n2)


def qrot(q: Sequence[float], v: Sequence[float]) -> Tuple[float, float, float]:
    x, y, z, w = q
    vx, vy, vz = v
    tx = 2.0 * (y * vz - z * vy)
    ty = 2.0 * (z * vx - x * vz)
    tz = 2.0 * (x * vy - y * vx)
    return (vx + w * tx + (y * tz - z * ty),
            vy + w * ty + (z * tx - x * tz),
            vz + w * tz + (x * ty - y * tx))


def quat_from_euler_ue(roll: float, pitch: float, yaw: float) -> Tuple[float, float, float, float]:
    """UE FQuat::MakeFromEuler(FVector(Roll,Pitch,Yaw)) == FRotator(Pitch,Yaw,Roll).Quaternion()."""
    sp = math.sin(math.radians(pitch) * 0.5); cp = math.cos(math.radians(pitch) * 0.5)
    sy = math.sin(math.radians(yaw) * 0.5); cy = math.cos(math.radians(yaw) * 0.5)
    sr = math.sin(math.radians(roll) * 0.5); cr = math.cos(math.radians(roll) * 0.5)
    return qnorm((cr * sp * sy - sr * cp * cy,
                  -cr * sp * cy - sr * cp * sy,
                  cr * cp * sy - sr * sp * cy,
                  cr * cp * cy + sr * sp * sy))


def rotator_from_quat_ue(q: Sequence[float]) -> Tuple[float, float, float]:
    """UE FQuat::Rotator(): returns (pitch, yaw, roll) in degrees."""
    x, y, z, w = q
    sing = z * x - w * y
    yaw_y = 2.0 * (w * z + x * y)
    yaw_x = 1.0 - 2.0 * (y * y + z * z)
    rad2deg = 180.0 / math.pi
    thr = 0.4999995
    if sing < -thr:
        pitch = -90.0
        yaw = -2.0 * math.atan2(x, w) * rad2deg
        roll = 0.0
    elif sing > thr:
        pitch = 90.0
        yaw = 2.0 * math.atan2(x, w) * rad2deg
        roll = 0.0
    else:
        pitch = math.asin(max(-1.0, min(1.0, 2.0 * sing))) * rad2deg
        yaw = math.atan2(yaw_y, yaw_x) * rad2deg
        roll = math.atan2(-2.0 * (w * x + y * z), 1.0 - 2.0 * (x * x + y * y)) * rad2deg
    # FRotator::NormalizeAxis keeps yaw/pitch range; leave raw values as UE Rotator() returns.
    return (pitch, yaw, roll)


def mul_tf(a: Tuple[Sequence[float], Sequence[float], Sequence[float]],
           b: Tuple[Sequence[float], Sequence[float], Sequence[float]]) -> Tuple[Tuple[float, float, float, float], Tuple[float, float, float], Tuple[float, float, float]]:
    """UE FTransform A*B (B is parent frame, A is child local)."""
    ar, at, asc = a
    br, bt, bsc = b
    r = qnorm(qmul(br, ar))
    s = (asc[0] * bsc[0], asc[1] * bsc[1], asc[2] * bsc[2])
    tv = qrot(br, (bsc[0] * at[0], bsc[1] * at[1], bsc[2] * at[2]))
    t = (tv[0] + bt[0], tv[1] + bt[1], tv[2] + bt[2])
    return (r, t, s)


def inv_tf(tf: Tuple[Sequence[float], Sequence[float], Sequence[float]]) -> Tuple[Tuple[float, float, float, float], Tuple[float, float, float], Tuple[float, float, float]]:
    r, t, s = tf
    ri = qinv(r)
    safe = tuple((1.0 / x if abs(x) > 1e-8 else 0.0) for x in s)
    tv = qrot(ri, (-t[0], -t[1], -t[2]))
    return (ri, (tv[0] * safe[0], tv[1] * safe[1], tv[2] * safe[2]), safe)


def relative_transform(a_tf: Tuple[Sequence[float], Sequence[float], Sequence[float]],
                       b_tf: Tuple[Sequence[float], Sequence[float], Sequence[float]]) -> Tuple[Tuple[float, float, float, float], Tuple[float, float, float], Tuple[float, float, float]]:
    """UE A.GetRelativeTransform(B) = A * B^-1 (A in B's frame)."""
    return mul_tf(a_tf, inv_tf(b_tf))


def component_pose(bones: Sequence[Dict[str, Any]], local: Dict[str, Any]) -> Dict[str, Tuple[Any, Any, Any]]:
    cache: Dict[str, Tuple[Any, Any, Any]] = {}

    def get(i: int) -> Tuple[Any, Any, Any]:
        b = bones[i]
        nm = b["name"]
        if nm in cache:
            return cache[nm]
        l = local[nm]
        p = b["parent"]
        g = l if p < 0 else mul_tf(l, get(p))
        cache[nm] = g
        return g

    for i in range(len(bones)):
        get(i)
    return cache


def tf_pack(tf: Tuple[Sequence[float], Sequence[float], Sequence[float]]) -> Dict[str, List[float]]:
    r, t, s = tf
    return {"t": [float(x) for x in t], "q": [float(x) for x in r], "s": [float(x) for x in s]}


# --------------------------------------------------------------------------- animation extraction

def _parse_transform_param_array(value: bytes, names: Sequence[str], start_abs: int, end_abs: int, data: bytes) -> Dict[str, Dict[str, List[Dict[str, Any]]]]:
    n = struct.unpack_from("<i", value, 0)[0]
    pos = start_abs + 4
    out: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    for _ in range(n):
        props, pos = read_props(data, names, pos, end_abs)
        rec: Dict[str, Any] = {"Translation": [], "Rotation": [], "Scale": []}
        pname = None
        for p in props:
            if p["name"] in rec:
                rec[p["name"]].append(decode_float_channel(p["value"]))
            elif p["name"] == "ParameterName":
                pname = fname_value(p["value"], names)
        if pname is None:
            raise ValueError("TransformParameter element without ParameterName")
        if [len(rec[k]) for k in ("Translation", "Rotation", "Scale")] != [3, 3, 3]:
            raise ValueError(f"control {pname} channel group counts unexpected")
        out[pname] = rec
    if pos != end_abs:
        raise ValueError(f"TransformParameterNamesAndCurves ended {pos}, expected {end_abs}")
    return out


def _parse_scalar_param_array(value: bytes, names: Sequence[str], start_abs: int, end_abs: int, data: bytes) -> Dict[str, Dict[str, Any]]:
    n = struct.unpack_from("<i", value, 0)[0]
    pos = start_abs + 4
    out: Dict[str, Dict[str, Any]] = {}
    for _ in range(n):
        props, pos = read_props(data, names, pos, end_abs)
        pm = prop_map(props)
        pname = fname_value(pm["ParameterName"]["value"], names)
        out[pname] = decode_float_channel(pm["ParameterCurve"]["value"])
    if pos != end_abs:
        raise ValueError(f"ScalarParameterNamesAndCurves ended {pos}, expected {end_abs}")
    return out


def _parse_frame_rate_struct(b: bytes, names: Sequence[str]) -> Tuple[int, int]:
    pos = 0
    props, _ = read_props(b + b"", names, 0, len(b))
    pm = prop_map(props)
    num = struct.unpack_from("<i", pm["Numerator"]["value"], 0)[0] if "Numerator" in pm else 0
    den = struct.unpack_from("<i", pm["Denominator"]["value"], 0)[0] if "Denominator" in pm else 1
    return int(num), int(den)


def _parse_curve_identifier_metadata_keys(value: bytes, names: Sequence[str]) -> List[str]:
    # Best effort only: identifiers are not required by this tool.
    return []


def inspect_anim_sequence(path: pathlib.Path) -> Dict[str, Any]:
    """Read an authoring UE5.9 AnimSequence package without Unreal.

    Returns metadata and raw FK control channels + float curves.  Does not yet
    evaluate per-frame bone tracks; call evaluate_pose_keys() for that.
    """
    data = path.read_bytes()
    pkg = parse_package(data)
    names = pkg["names"]
    anim_exp = None
    model_exp = None
    section_exp = None
    scene_exp = None
    for e in pkg["exports"]:
        cls = export_class_name(pkg, e)
        if cls == "AnimSequence":
            anim_exp = e
        elif cls == "AnimationSequencerDataModel":
            model_exp = e
        elif cls == "MovieSceneControlRigParameterSection":
            section_exp = e
        elif cls == "MovieScene" and e["name"] == "MovieScene":
            scene_exp = e
    if anim_exp is None:
        raise ValueError(f"no AnimSequence export in {path}")
    anim_props, anim_props_end = read_props_first(data, names, anim_exp["offset"], anim_exp["offset"] + anim_exp["size"])
    ap = prop_map(anim_props)
    registry = parse_registry_tags(data, "AnimSequence") or {}
    length = struct.unpack_from("<f", ap["SequenceLength"]["value"], 0)[0] if "SequenceLength" in ap else float(registry.get("SequenceLength", 0.0) or 0.0)
    root_motion_enabled = prop_bool(ap.get("bEnableRootMotion"))
    force_root_lock = prop_bool(ap.get("bForceRootLock"))
    root_motion_root_lock_name = "ERootMotionRootLock::RefPose"
    if "RootMotionRootLock" in ap:
        rv = ap["RootMotionRootLock"]["value"]
        if len(rv) == 8:
            try:
                root_motion_root_lock_name = fname_value(rv, names)
            except Exception:
                pass
        elif len(rv) == 1:
            root_motion_root_lock_name = {0: "ERootMotionRootLock::RefPose", 1: "ERootMotionRootLock::AnimFirstFrame", 2: "ERootMotionRootLock::Zero"}.get(rv[0], str(rv[0]))
    root_motion_root_lock = {"ERootMotionRootLock::RefPose": 0, "ERootMotionRootLock::AnimFirstFrame": 1,
                             "ERootMotionRootLock::Zero": 2}.get(root_motion_root_lock_name, -1)
    skeleton_import = None
    if "Skeleton" in ap:
        si = struct.unpack_from("<i", ap["Skeleton"]["value"], 0)[0]
        if si < 0 and (-si - 1) < len(pkg["imports"]):
            skeleton_import = pkg["imports"][-si - 1]["name"]

    # Display / tick rate from MovieScene when present.
    display_rate = (30, 1)
    tick_rate_scene = (30, 1)
    playback_range = None
    if scene_exp is not None:
        sprops, _ = read_props_first(data, names, scene_exp["offset"], scene_exp["offset"] + scene_exp["size"])
        spm = prop_map(sprops)
        if "DisplayRate" in spm:
            display_rate = _parse_frame_rate_struct(spm["DisplayRate"]["value"], names)
        if "TickResolution" in spm:
            tick_rate_scene = _parse_frame_rate_struct(spm["TickResolution"]["value"], names)
        if "PlaybackRange" in spm:
            vals = struct.unpack_from("<iii", spm["PlaybackRange"]["value"], 0) if len(spm["PlaybackRange"]["value"]) >= 12 else None
            if vals:
                playback_range = list(vals)
    fps = display_rate[0] / display_rate[1] if display_rate[1] else 30.0
    if fps <= 0:
        fps = 30.0
    keys = int(round(length * fps)) + 1
    reg_keys = registry.get("Number of Keys")
    if reg_keys is not None:
        try:
            rk = int(reg_keys)
            if rk > 0 and rk != keys:
                # Trust registry if sequence length float rounds differently
                if abs(rk - 1 - length * fps) < 0.51:
                    keys = rk
        except Exception:
            pass
    frames = keys - 1

    transforms: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    scalars: Dict[str, Dict[str, Any]] = {}
    if section_exp is not None:
        sec_props, _ = read_props_first(data, names, section_exp["offset"], section_exp["offset"] + section_exp["size"])
        spm = prop_map(sec_props)
        if "TransformParameterNamesAndCurves" in spm:
            p = spm["TransformParameterNamesAndCurves"]
            transforms = _parse_transform_param_array(p["value"], names, p["vstart"], p["vstart"] + p["size"], data)
        if "ScalarParameterNamesAndCurves" in spm:
            p = spm["ScalarParameterNamesAndCurves"]
            scalars = _parse_scalar_param_array(p["value"], names, p["vstart"], p["vstart"] + p["size"], data)

    legacy_curves: List[Dict[str, Any]] = []
    if model_exp is not None:
        mprops, _ = read_props_first(data, names, model_exp["offset"], model_exp["offset"] + model_exp["size"])
        mpm = prop_map(mprops)
        if "LegacyCurveData" in mpm:
            lc = mpm["LegacyCurveData"]
            inner, _ = read_props_first(data, names, lc["vstart"], lc["vstart"] + lc["size"])
            ipm = prop_map(inner)
            if "FloatCurves" in ipm:
                fc = ipm["FloatCurves"]
                legacy_curves = parse_float_curves(fc["value"], names, fc["vstart"], fc["vstart"] + fc["size"], data)

    # Dependencies audit
    script_pkgs = sorted({im["name"] for im in pkg["imports"] if im["class_name"] == "Package" and im["name"].startswith("/Script/")})
    game_pkgs = sorted({im["name"] for im in pkg["imports"] if im["class_name"] == "Package" and im["name"].startswith("/Game/")})
    other_pkgs = sorted({im["name"] for im in pkg["imports"] if im["class_name"] == "Package" and not im["name"].startswith(("/Script/", "/Game/"))})
    import_classes = sorted({im["class_name"] for im in pkg["imports"]})

    return {
        "path": str(path),
        "sha256": sha256_file(path),
        "bytes": len(data),
        "package": pkg["pkg"],
        "ue4": pkg["ue4"],
        "ue5": pkg["ue5"],
        "package_flags": pkg["pkg_flags"],
        "export_classes": sorted({export_class_name(pkg, e) for e in pkg["exports"]}),
        "registry": registry,
        "length": float(length),
        "fps": fps,
        "display_rate": list(display_rate),
        "scene_tick_rate": list(tick_rate_scene),
        "playback_range": playback_range,
        "keys": keys,
        "frames": frames,
        "root_motion_enabled": root_motion_enabled,
        "force_root_lock": force_root_lock,
        "root_motion_root_lock": root_motion_root_lock,
        "root_motion_root_lock_name": root_motion_root_lock_name,
        "skeleton_import": skeleton_import,
        "scripts": script_pkgs,
        "game_refs": game_pkgs,
        "other_refs": other_pkgs,
        "import_classes": import_classes,
        "has_poseseach_ref": any("PoseSearch" in s for s in script_pkgs),
        "has_psd_ref": any("ExperimentalStateMachineData" in g or "MotionMatchingData" in g for g in game_pkgs),
        "transforms": transforms,
        "scalars": scalars,
        "legacy_curves": legacy_curves,
        "has_control_rig_section": section_exp is not None,
        "skeleton_asset_hint": skeleton_import,
    }


def _eval_control_group(channels: List[Optional[Dict[str, Any]]], frame_tick: float, defaults: Sequence[float],
                        has_any_override: Optional[bool] = None) -> Tuple[bool, Tuple[float, float, float]]:
    """Evaluate 3 subchannels of a control group at channel tick."""
    has_any = any(channel_has_data(c) for c in channels)
    if has_any_override is not None:
        has_any = has_any_override
    vals = []
    for i in range(3):
        c = channels[i] if i < len(channels) else None
        if channel_has_data(c):
            vals.append(float(eval_float_channel(c, frame_tick)))
        else:
            vals.append(float(defaults[i]))
    return has_any, (vals[0], vals[1], vals[2])


def build_pose_keys(skeleton: Dict[str, Any], anim: Dict[str, Any], strict_semantics: bool = True) -> Dict[str, Any]:
    """Reconstruct local-space bone keys for every final skeleton bone.

    UE 5.9 FK control equivalence validated against resident samples:
      * Animated transform channels store absolute local bone transform
        components (T = local translation cm; Rotation channels = Roll,Pitch,Yaw
        degrees via FRotator(Pitch=R1,Yaw=R2,Roll=R0).Quaternion(); S = local scale).
      * If a channel group (T/R/S) has no data for a bone, that component equals
        the skeleton reference local component (H2 absolute-local-with-ref-fallback).
      * Non-controlled raw bones remain at reference local pose.
      * Virtual bones are computed exactly as UAnimationSequencerDataModel
        GeneratePoseData: local = TargetComponent.GetRelativeTransform(SourceComponent).
    """
    fps = anim["fps"]
    keys = anim["keys"]
    frames = anim["frames"]
    transforms = anim["transforms"]
    if not transforms:
        raise ValueError("no TransformParameterNamesAndCurves in animation")
    tick_num, tick_den = anim["display_rate"]
    tick_per_frame = tick_den / float(tick_num) if tick_num else (1.0 / 30.0)

    # Map control names -> bone names (strip _CONTROL lowercase already lower in source).
    ctrl_by_bone: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    for cname, chs in transforms.items():
        if cname.endswith("_CONTROL"):
            bname = cname[:-len("_CONTROL")].lower()
            ctrl_by_bone[bname] = chs

    raw_bones = skeleton["raw_bones"]
    final_bones = skeleton["final_bones"]
    # First pass: raw bones local per frame
    raw_local_keys: Dict[str, List[Tuple[Any, Any, Any]]] = {b["name"]: [] for b in raw_bones}
    used_controls = set()
    for fi in range(keys):
        for b in raw_bones:
            bname = b["name"]
            ref = b["ref"]
            chs = ctrl_by_bone.get(bname)
            if chs is None:
                raw_local_keys[bname].append(ref)
                continue
            used_controls.add(bname)
            # Convert sequence frame to channel tick via channel tick resolution.
            def tick_for(c: Optional[Dict[str, Any]]) -> float:
                if c is None:
                    return fi * (tick_per_frame) / (tick_num / float(tick_den) if tick_den else 1.0)
                # channel resolution num/den ticks per second; display fps ticks per second.
                # tick = time_sec * channel_rate = (fi / fps) * (c_num / c_den)
                c_rate = (c["tick_num"] / float(c["tick_den"])) if c["tick_den"] else fps
                return (fi / fps) * c_rate
            def eval_group(kind: str, ref_vals: Sequence[float], identity_defaults: Sequence[float]):
                arr = chs.get(kind, [])
                any_data = any(channel_has_data(c) for c in arr)
                if not any_data:
                    return False, tuple(float(x) for x in ref_vals)
                vals = []
                for i in range(3):
                    c = arr[i] if i < len(arr) else None
                    if channel_has_data(c):
                        vals.append(float(eval_float_channel(c, tick_for(c))))
                    else:
                        vals.append(float(identity_defaults[i]))
                return True, (vals[0], vals[1], vals[2])
            has_t, loc = eval_group("Translation", ref[1], (0.0, 0.0, 0.0))
            has_r, euler = eval_group("Rotation", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
            if has_r:
                rot = quat_from_euler_ue(euler[0], euler[1], euler[2])
            else:
                rot = ref[0]
            has_s, scl = eval_group("Scale", ref[2], (1.0, 1.0, 1.0))
            raw_local_keys[bname].append((rot, loc, scl))
    if strict_semantics:
        unknown_controls = sorted(set(ctrl_by_bone) - {b["name"] for b in raw_bones})
        if unknown_controls:
            raise ValueError(f"controls map to unknown bones: {unknown_controls}")

    # Second pass: virtual bones per frame
    final_local_keys: Dict[str, List[Tuple[Any, Any, Any]]] = {}
    for b in raw_bones:
        final_local_keys[b["name"]] = raw_local_keys[b["name"]]
    for vb in skeleton["virtual_bones"]:
        final_local_keys[vb["name"]] = []
    for fi in range(keys):
        raw_loc = {b["name"]: raw_local_keys[b["name"]][fi] for b in raw_bones}
        cs = component_pose(raw_bones, raw_loc)
        for vb in skeleton["virtual_bones"]:
            l = relative_transform(cs[vb["target"]], cs[vb["source"]])
            final_local_keys[vb["name"]].append(l)
    # Order final bones same as skeleton.final_bones
    ordered = {b["name"]: final_local_keys[b["name"]] for b in final_bones}
    return {"keys": keys, "frames": frames, "fps": fps, "tracks": ordered,
            "used_controls": sorted(used_controls),
            "unused_controls": sorted(set(ctrl_by_bone) - used_controls)}


def curves_from_anim(anim: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return authoritative float curve list (exact names, flags, RichCurve keys).

    LegacyCurveData.FloatCurves carries the exact original RichCurve keys (e.g.
    60 Hz contact curves).  If a package lacks LegacyCurveData but has scalar
    control channels, convert those at display rate into linear RichCurve keys.
    """
    out = []
    if anim["legacy_curves"]:
        for c in anim["legacy_curves"]:
            out.append({"name": c["name"], "curve_type_flags": c["curve_type_flags"],
                        "rich_curve": c["rich_curve"], "source": "legacy_float_curve"})
        return out
    fps = anim["fps"]
    for cname, ch in sorted(anim["scalars"].items()):
        base = cname[:-len("_CURVE_CONTROL")] if cname.endswith("_CURVE_CONTROL") else cname
        keys = []
        n = anim["keys"]
        for fi in range(n):
            cr = ch["tick_num"] / float(ch["tick_den"]) if ch["tick_den"] else fps
            val = eval_float_channel(ch, (fi / fps) * cr) if channel_has_data(ch) else 0.0
            keys.append({"interp": RCIM_LINEAR, "tangent_mode": 0, "weight_mode": 0,
                         "time": fi / fps, "value": float(val), "arrive": 0.0,
                         "arrive_weight": 0.0, "leave": 0.0, "leave_weight": 0.0})
        out.append({"name": base, "curve_type_flags": 0,
                    "rich_curve": {"keys": keys, "default_value": 0.0, "pre": RCCE_CONSTANT, "post": RCCE_CONSTANT},
                    "source": "scalar_channel_resampled"})
    return out


def sample_curves_at_frames(curves: Sequence[Dict[str, Any]], fps: float, keys: int) -> Dict[str, List[float]]:
    out: Dict[str, List[float]] = {}
    for c in curves:
        rc = c["rich_curve"]
        out[c["name"]] = [float(eval_rich_curve(rc, fi / fps)) for fi in range(keys)]
    return out


def parse_skeleton_file(path: pathlib.Path) -> Dict[str, Any]:
    return parse_skeleton_from_package(path.read_bytes())


def analyze_animation(path: pathlib.Path, skeleton: Dict[str, Any]) -> Dict[str, Any]:
    anim = inspect_anim_sequence(path)
    pose = build_pose_keys(skeleton, anim)
    curves = curves_from_anim(anim)
    anim["curves"] = curves
    anim["pose_keys"] = pose
    return anim
