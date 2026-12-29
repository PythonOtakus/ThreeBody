#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only pure-Python UE 5.9 package evidence reader for MotionAudit.

No Unreal Editor / no UE MCP / no third-party dependencies. It parses the
on-disk uasset tables of the already-present /Game/Guard demonstration assets
and returns deterministic JSON-serialisable facts used by audit_motion.py and
verify_motion_audit.py.

Supported facts:
  * package import/export tables + name table
  * AssetRegistry searchable tag block embedded in editor uassets
  * AnimSequence: SequenceLength, serialized bLoop, skeleton import, tags
  * BlendSpace: BlendParameters axes + SampleData samples (animation/rate)
  * AnimBlueprint: class graph exports, default slot evidence, transition
    crossfade durations, package dependency closure
  * SkeletalMesh / Skeleton: skeleton import + package dependency closure
"""
from __future__ import annotations

import pathlib
import re
import struct
from typing import Any, Dict, List, Optional, Tuple

PACKAGE_FILE_TAG = 0x9E2A83C1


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
        self.p += n
        return v

    def fstr(self) -> str:
        n = self.i32()
        if n == 0:
            return ""
        if n > 0:
            s = self.d[self.p:self.p + n - 1].decode("latin1")
            self.p += n
            return s
        n = -n
        s = self.d[self.p:self.p + 2 * (n - 1)].decode("utf-16le", errors="replace")
        self.p += 2 * n
        return s


def parse_package(data: bytes) -> Dict[str, Any]:
    r = Reader(data, 0)
    tag = r.u32()
    if tag != PACKAGE_FILE_TAG:
        raise ValueError("not a UE package")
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
        r.raw(20)  # SavedHash
    else:
        r.raw(16)
    r.i32()  # TotalHeaderSize
    cv_count = r.i32()
    r.raw(cv_count * 20)
    pkg_name = r.fstr()
    r.u32()  # PackageFlags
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

    def fname(rr: Reader) -> str:
        idx, num = rr.i32(), rr.i32()
        base = names[idx] if 0 <= idx < len(names) else f"<bad:{idx}>"
        return base if num == 0 else f"{base}#{num}"

    imports: List[Dict[str, Any]] = []
    ir = Reader(data, imp_off)
    for _ in range(imp_count):
        cp = fname(ir)
        cn = fname(ir)
        outer = ir.i32()
        on = fname(ir)
        pn = fname(ir)
        opt = ir.i32() if ue5 >= 1003 else 0
        imports.append({"class_package": cp, "class_name": cn, "outer": outer,
                        "name": on, "package": pn, "optional": opt})
    exports: List[Dict[str, Any]] = []
    er = Reader(data, exp_off)
    for _ in range(exp_count):
        rec = er.p
        ci = er.i32(); si = er.i32(); ti = er.i32(); oi = er.i32()
        on = fname(er)
        flags = er.u32()
        ssize = er.i64(); soff = er.i64()
        er.p = rec + 112
        exports.append({"class": ci, "super": si, "template": ti, "outer": oi,
                        "name": on, "flags": flags, "size": ssize, "offset": soff})
    return {"pkg": pkg_name, "ue4": ue4, "ue5": ue5, "names": names,
            "imports": imports, "exports": exports, "data": data}


def _fname(rr: Reader, names: List[str]) -> str:
    idx, num = rr.i32(), rr.i32()
    base = names[idx] if 0 <= idx < len(names) else f"<bad:{idx}>"
    return base if num == 0 else f"{base}#{num}"


def _read_props(d: bytes, names: List[str], pos: int, end: int) -> Tuple[List[Dict[str, Any]], int]:
    r = Reader(d, pos)
    props: List[Dict[str, Any]] = []
    while r.p + 8 <= end:
        start = r.p
        nm = _fname(r, names)
        if nm == "None" or nm.startswith("None#"):
            return props, r.p
        nodes: List[Tuple[str, int]] = []
        remaining = 1
        while remaining > 0:
            tn = _fname(r, names)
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
        if vs + size > len(d):
            raise ValueError("property value outside file")
        val = r.raw(size)
        props.append({"name": nm, "types": [n[0] for n in nodes], "size": size,
                      "flags": flags, "vstart": vs, "value": val})
        if r.p <= start:
            raise ValueError("property reader stalled")
    return props, r.p


def _read_props_first(d: bytes, names: List[str], start: int, end: int,
                      need_any: Optional[Tuple[str, ...]] = None) -> Optional[List[Dict[str, Any]]]:
    for delta in (1, 0, 2, 3, 4):
        if start + delta >= end:
            continue
        try:
            props, _ = _read_props(d, names, start + delta, end)
        except Exception:
            continue
        if not props:
            continue
        if any("<bad:" in p["name"] for p in props):
            continue
        if need_any is not None and not any(p["name"] in need_any for p in props):
            continue
        return props
    return None


def _fstring_from_value(v: bytes) -> str:
    if len(v) < 4:
        return ""
    n = struct.unpack_from("<i", v, 0)[0]
    if n <= 1 or 4 + n > len(v) + 1:
        return ""
    raw = v[4:4 + n - 1]
    return raw.decode("latin1", errors="replace")


def _fname_from_value(v: bytes, names: List[str]) -> str:
    if len(v) != 8:
        return ""
    idx, num = struct.unpack("<ii", v)
    base = names[idx] if 0 <= idx < len(names) else f"<bad:{idx}>"
    return base if num == 0 else f"{base}#{num}"


def parse_registry_tags(data: bytes, class_name: str) -> Optional[Dict[str, str]]:
    pat = ("/Script/Engine." + class_name).encode("ascii")
    i = data.find(pat)
    if i < 0:
        return None
    p = i + len(pat) + 1
    try:
        n = struct.unpack_from("<i", data, p)[0]
        p += 4
        if n < 0 or n > 512:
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


def export_class_name(pkg: Dict[str, Any], exp: Dict[str, Any]) -> str:
    ci = exp["class"]
    if ci < 0:
        idx = -ci - 1
        if 0 <= idx < len(pkg["imports"]):
            im = pkg["imports"][idx]
            if im["class_name"] == "Class":
                return im["name"]
            return im["class_name"]
    return ""


def package_refs(pkg: Dict[str, Any]) -> List[str]:
    refs: List[str] = []
    for im in pkg["imports"]:
        if im["class_name"] == "Package" and im["name"].startswith("/Game/"):
            refs.append(im["name"])
    return sorted(set(refs))


def read_skeleton_import(data: bytes) -> Dict[str, Any]:
    pkg = parse_package(data)
    sk = [im["name"] for im in pkg["imports"] if im["class_name"] == "Skeleton"]
    phys = [im["name"] for im in pkg["imports"] if im["class_name"] == "PhysicsAsset"]
    return {"skeleton": sk[0] if sk else None, "physics": phys[0] if phys else None}


def read_anim_sequence(path: pathlib.Path) -> Dict[str, Any]:
    data = path.read_bytes()
    pkg = parse_package(data)
    stem = path.stem
    exp = next((e for e in pkg["exports"] if e["name"] == stem and export_class_name(pkg, e) == "AnimSequence"), None)
    if exp is None:
        exp = next((e for e in pkg["exports"] if export_class_name(pkg, e) == "AnimSequence"), None)
    if exp is None:
        raise ValueError(f"no AnimSequence export in {path}")
    d, names = data, pkg["names"]
    s, en = exp["offset"], exp["offset"] + exp["size"]
    seq_tag = struct.pack("<ii", names.index("SequenceLength"), 0) if "SequenceLength" in names else None
    q = data.find(seq_tag, s, en) if seq_tag else -1
    props: List[Dict[str, Any]] = []
    tag_start = -1
    if q >= 0:
        try:
            props, _ = _read_props(d, names, q, en)
            tag_start = q - s
        except Exception:
            props = []
    # fallback scan if the normal block failed
    if not props:
        for off in range(0, min(4096, max(0, en - s - 16))):
            if names and data[s + off:s + off + 4] == struct.pack("<i", len(names)):
                continue
            try:
                cand, _ = _read_props(d, names, s + off, en)
                if any(p["name"] == "SequenceLength" for p in cand):
                    props = cand
                    tag_start = off
                    break
            except Exception:
                continue
    pmap = {p["name"]: p for p in props}
    length = None
    if "SequenceLength" in pmap and len(pmap["SequenceLength"]["value"]) == 4:
        length = round(struct.unpack("<f", pmap["SequenceLength"]["value"])[0], 6)
    loop_prop: Optional[bool] = None
    if "bLoop" in pmap:
        loop_prop = bool(pmap["bLoop"]["flags"] & 0x10)
    skeleton = None
    if "Skeleton" in pmap and len(pmap["Skeleton"]["value"]) == 4:
        idx = struct.unpack("<i", pmap["Skeleton"]["value"])[0]
        if idx < 0 and -idx - 1 < len(pkg["imports"]):
            skeleton = pkg["imports"][-idx - 1]["name"]
    tags = parse_registry_tags(data, "AnimSequence") or {}
    return {
        "path": str(path),
        "bytes": len(data),
        "package": pkg["pkg"],
        "length": length,
        "loop_property": loop_prop,
        "skeleton_import": skeleton,
        "tag_block_offset": tag_start,
        "tag_props": sorted(pmap.keys()),
        "tags": tags,
        "imports_game_packages": package_refs(pkg),
    }


def read_blendspace(path: pathlib.Path) -> Dict[str, Any]:
    data = path.read_bytes()
    pkg = parse_package(data)
    exp = next((e for e in pkg["exports"] if export_class_name(pkg, e) == "BlendSpace"), None)
    if exp is None:
        raise ValueError(f"no BlendSpace export in {path}")
    d, names = data, pkg["names"]
    s, sz = exp["offset"], exp["size"]
    props = _read_props_first(d, names, s, s + sz,
                              ("SampleData", "BlendParameters", "AnimLength")) or []
    axes: List[Dict[str, Any]] = []
    samples: List[Dict[str, Any]] = []
    for p in props:
        if p["name"] == "BlendParameters":
            try:
                sub, _ = _read_props(d, names, p["vstart"], p["vstart"] + p["size"])
            except Exception:
                sub = []
            axis: Dict[str, Any] = {"name": "", "min": 0.0, "max": 0.0, "grid": None, "snap": False, "wrap": False}
            for q in sub:
                if q["name"] == "DisplayName":
                    axis["name"] = _fstring_from_value(q["value"])
                elif q["name"] == "Min" and len(q["value"]) == 4:
                    axis["min"] = round(struct.unpack("<f", q["value"])[0], 4)
                elif q["name"] == "Max" and len(q["value"]) == 4:
                    axis["max"] = round(struct.unpack("<f", q["value"])[0], 4)
                elif q["name"] == "GridNum" and len(q["value"]) == 4:
                    axis["grid"] = struct.unpack("<i", q["value"])[0]
                elif q["name"] == "bSnapToGrid":
                    axis["snap"] = bool(q["flags"] & 0x10)
                elif q["name"] == "bWrapInput":
                    axis["wrap"] = bool(q["flags"] & 0x10)
            axes.append(axis)
        elif p["name"] == "SampleData":
            v = p["vstart"]
            end = p["vstart"] + p["size"]
            if end - v < 4:
                continue
            count = struct.unpack_from("<i", d, v)[0]
            pos = v + 4
            for _ in range(max(0, min(count, 512))):
                try:
                    elem, pos2 = _read_props(d, names, pos, end)
                except Exception:
                    break
                em = {q["name"]: q for q in elem}
                anim_idx = struct.unpack("<i", em["Animation"]["value"])[0] if "Animation" in em and len(em["Animation"]["value"]) == 4 else 0
                anim = pkg["imports"][-anim_idx - 1]["name"] if anim_idx < 0 and -anim_idx - 1 < len(pkg["imports"]) else None
                sv = struct.unpack("<ddd", em["SampleValue"]["value"]) if "SampleValue" in em and len(em["SampleValue"]["value"]) == 24 else (0.0, 0.0, 0.0)
                rate = round(struct.unpack("<f", em["RateScale"]["value"])[0], 4) if "RateScale" in em and len(em["RateScale"]["value"]) == 4 else 1.0
                samples.append({"animation": anim, "x": round(sv[0], 3), "y": round(sv[1], 3), "z": round(sv[2], 3), "rate_scale": rate})
                if pos2 <= pos:
                    break
                pos = pos2
    tags = parse_registry_tags(data, "BlendSpace") or {}
    return {"path": str(path), "bytes": len(data), "package": pkg["pkg"], "axes": axes,
            "sample_count": len(samples), "samples": samples, "tags": tags,
            "imports_game_packages": package_refs(pkg)}


def read_export_props(path: pathlib.Path, class_name: str) -> List[Dict[str, Any]]:
    data = path.read_bytes()
    pkg = parse_package(data)
    out: List[Dict[str, Any]] = []
    names = pkg["names"]
    for e in pkg["exports"]:
        if export_class_name(pkg, e) != class_name:
            continue
        props = _read_props_first(data, names, e["offset"], e["offset"] + e["size"]) or []
        out.append({"export": e["name"], "size": e["size"], "props": props})
    return out


def read_anim_blueprint(path: pathlib.Path) -> Dict[str, Any]:
    data = path.read_bytes()
    pkg = parse_package(data)
    stem = path.stem
    cdo_name = f"Default__{stem}_C"
    cdo = next((e for e in pkg["exports"] if e["name"] == cdo_name), None)
    names = pkg["names"]
    slot_default = "DefaultSlot" if "DefaultSlot" in names else None
    cdo_has_default_slot = False
    slot_default_offset_in_cdo = None
    if cdo is not None and slot_default is not None:
        pat = struct.pack("<ii", names.index(slot_default), 0)
        s, en = cdo["offset"], cdo["offset"] + cdo["size"]
        pos = data.find(pat, s, en)
        if pos >= 0:
            cdo_has_default_slot = True
            slot_default_offset_in_cdo = pos - s
    transitions: List[Dict[str, Any]] = []
    for e in pkg["exports"]:
        if export_class_name(pkg, e) != "AnimStateTransitionNode":
            continue
        props = _read_props_first(data, names, e["offset"], e["offset"] + e["size"]) or []
        dur = None
        blend_mode = None
        for p in props:
            if p["name"] == "CrossfadeDuration" and len(p["value"]) == 4:
                dur = round(struct.unpack("<f", p["value"])[0], 4)
            elif p["name"] == "BlendMode" and len(p["value"]) >= 8:
                idx = struct.unpack_from("<i", p["value"], 0)[0]
                if 0 <= idx < len(names):
                    blend_mode = names[idx]
        transitions.append({"export": e["name"], "crossfade_sec": dur, "blend_mode": blend_mode})
    export_classes: Dict[str, int] = {}
    for e in pkg["exports"]:
        c = export_class_name(pkg, e) or "?"
        export_classes[c] = export_classes.get(c, 0) + 1
    tags = parse_registry_tags(data, "AnimBlueprint") or {}
    tokens = [
        "AnimGraphNode_BlendSpacePlayer", "AnimGraphNode_ControlRig", "AnimGraphNode_Slot",
        "AnimGraphNode_StateMachine", "AnimStateTransitionNode", "BS_Idle_Walk_Run", "MM_Idle",
        "MM_Jump", "MM_Fall_Loop", "MM_Land", "CR_Mannequin_FootIK", "DefaultSlot",
        "ParentSkeletalMeshComponent", "CalculateDirection",
    ]
    return {
        "path": str(path), "bytes": len(data), "package": pkg["pkg"], "tags": tags,
        "imports_game_packages": package_refs(pkg),
        "import_classes": sorted({im["class_name"] for im in pkg["imports"] if im["class_name"] in
                                  ("AnimSequence", "BlendSpace", "BlendSpace1D", "Skeleton", "ControlRigBlueprint", "IKRetargeter")}),
        "imported_anim_sequences": sorted({im["name"] for im in pkg["imports"] if im["class_name"] == "AnimSequence"}),
        "imported_blendspaces": sorted({im["name"] for im in pkg["imports"] if im["class_name"] in ("BlendSpace", "BlendSpace1D")}),
        "skeleton_imports": sorted({im["name"] for im in pkg["imports"] if im["class_name"] == "Skeleton"}),
        "export_classes": dict(sorted(export_classes.items())),
        "transitions": sorted(transitions, key=lambda x: x["export"]),
        "slot_name_in_names": slot_default,
        "cdo_name": cdo_name,
        "cdo_contains_default_slot": cdo_has_default_slot,
        "cdo_default_slot_rel_offset": slot_default_offset_in_cdo,
        "tokens_present": [t for t in tokens if t.encode("ascii") in data],
    }


def list_anim_assets(root: pathlib.Path) -> List[Dict[str, Any]]:
    """Scan every .uasset under root that carries an AnimSequence registry block."""
    out: List[Dict[str, Any]] = []
    for p in sorted(root.rglob("*.uasset")):
        try:
            with p.open("rb") as fh:
                head = fh.read(2 * 1024 * 1024)
            if b"/Script/Engine.AnimSequence" not in head:
                continue
            info = read_anim_sequence(p)
            info["rel"] = str(p.relative_to(root.parent.parent)).replace("\\", "/")
            out.append(info)
        except Exception as exc:
            out.append({"path": str(p), "error": str(exc)})
    return out


if __name__ == "__main__":
    import json
    import sys
    target = pathlib.Path(sys.argv[1])
    if target.suffix.lower() == ".uasset":
        raw = target.read_bytes()
        for cls in ("AnimSequence", "BlendSpace", "AnimBlueprint"):
            if parse_registry_tags(raw, cls) is not None:
                if cls == "AnimSequence":
                    print(json.dumps(read_anim_sequence(target), ensure_ascii=False, indent=2))
                elif cls == "BlendSpace":
                    print(json.dumps(read_blendspace(target), ensure_ascii=False, indent=2))
                break
        if b"/Script/Engine.AnimSequence" in raw[:2 * 1024 * 1024]:
            pass
    else:
        print(json.dumps(list_anim_assets(target), ensure_ascii=False, indent=2))
