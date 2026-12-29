#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only offline UE5 (5.6/5.7 package format) evidence extractor for HeroArmFix.

Pure Python, no Unreal Editor / no dependencies. It parses only the few Guard
assets needed to reproduce the HeroArmFix diagnosis:

  * SK_Guard.uasset        -> material slot order (index -> MI -> slot name),
                              LODInfo[0].LODMaterialMap (empty on this asset)
  * MI_Guard_Head.uasset   -> parent, scalar/vector/texture parameter overrides
  * MI_Guard_Hair.uasset   -> finished hair Color / colorn / RoughnessN
  * MI_Guard_Face_Eyelashes.uasset
  * MF_skin_globalAdjustmentsPostBake.uasset -> parameter expression defaults
                              (Basecolor Global Hue/Saturation default 0.0,
                               Value default 1.0, Use Global Adjustments = true)

Layout follows UE 5.9 engine serialization of package version 1017
(FILE_VERSION_UE5 = METADATA_SERIALIZATION_OFFSET era, 112-byte FObjectExport,
40-byte FObjectImport, FPropertyTag with complete FPropertyTypeName).
"""
from __future__ import annotations

import struct
from typing import Any, Dict, List, Tuple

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
        raise ValueError(f"not a UE package (tag={tag:#x})")
    legacy = r.i32()
    if legacy >= 0:
        raise ValueError(f"unsupported legacy version {legacy}")
    if legacy != -4:
        r.i32()  # LegacyUE3Version
    ue4 = r.i32()
    ue5 = r.i32()
    r.i32()  # FileVersionLicenseeUE
    if ue5 < 1012:
        raise ValueError(f"property tag format too old (UE5={ue5})")
    if ue5 >= 1016:
        r.raw(20)  # SavedHash (FIoHash)
    else:
        r.raw(16)
    r.i32()  # TotalHeaderSize
    cv_count = r.i32()
    r.raw(cv_count * 20)  # FGuid + int32 custom versions
    pkg_name = r.fstr()
    r.u32()  # PackageFlags
    name_count = r.i32()
    name_off = r.i32()
    if ue5 >= 1008:
        r.i32()
        r.i32()  # SoftObjectPathsCount/Offset
    r.fstr()  # LocalizationId
    r.i32()
    r.i32()  # GatherableTextData
    exp_count = r.i32()
    exp_off = r.i32()
    imp_count = r.i32()
    imp_off = r.i32()
    if ue5 >= 1015:
        r.i32(); r.i32(); r.i32(); r.i32()  # cells

    nr = Reader(data, name_off)
    names: List[str] = []
    for _ in range(name_count):
        names.append(nr.fstr())
        nr.raw(4)  # hashes

    def fname(rr: Reader) -> str:
        idx, num = rr.i32(), rr.i32()
        base = names[idx] if 0 <= idx < len(names) else f"<bad:{idx}>"
        return base if num == 0 else f"{base}#{num}"

    imports: List[Dict[str, Any]] = []
    ir = Reader(data, imp_off)
    for _ in range(imp_count):
        cp = fname(ir); cn = fname(ir)
        outer = ir.i32()
        on = fname(ir); pn = fname(ir)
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
        size = r.i32()
        flags = r.u8()
        if flags & 0x01:
            r.i32()  # ArrayIndex
        if flags & 0x02:
            r.raw(16)  # PropertyGuid
        if flags & 0x04:
            ext = r.u8()
            if ext & 0x02:
                r.u8(); r.u8()
            if ext & 0x04:
                r.u8()
        vs = r.p
        val = r.raw(size)
        props.append({"name": nm, "types": [n[0] for n in nodes], "size": size,
                      "flags": flags, "vstart": vs, "value": val})
    return props, r.p


def _decode_param_info(d: bytes, names: List[str], vs: int, size: int) -> Dict[str, Any]:
    props, _ = _read_props(d, names, vs, vs + size)
    res: Dict[str, Any] = {}
    for p in props:
        nm, t, v = p["name"], p["types"][0], p["value"]
        if t == "NameProperty" and len(v) == 8:
            idx, num = struct.unpack("<ii", v)
            base = names[idx] if 0 <= idx < len(names) else f"<bad:{idx}>"
            res[nm] = base if num == 0 else f"{base}#{num}"
        elif t == "ByteProperty":
            res[nm] = v[0] if len(v) == 1 else v.hex()
        elif t == "IntProperty" and len(v) == 4:
            res[nm] = struct.unpack("<i", v)[0]
    return res


def _decode_param_array(d: bytes, names: List[str], vs: int, size: int, value_type: str) -> List[Dict[str, Any]]:
    count = struct.unpack_from("<i", d, vs)[0]
    end = vs + size
    pos = vs + 4
    out: List[Dict[str, Any]] = []
    for _ in range(count):
        props, pos = _read_props(d, names, pos, end)
        info: Dict[str, Any] = {}
        value: Any = None
        for p in props:
            if p["name"] == "ParameterInfo":
                info = _decode_param_info(d, names, p["vstart"], p["size"])
            elif p["name"] == "ParameterValue":
                v = p["value"]
                if value_type == "scalar" and len(v) == 4:
                    value = round(struct.unpack("<f", v)[0], 6)
                elif value_type == "vector" and len(v) == 16:
                    value = [round(x, 6) for x in struct.unpack("<ffff", v)]
                elif value_type == "texture" and len(v) == 4:
                    value = struct.unpack("<i", v)[0]
                elif value_type == "bool":
                    value = bool(v[0]) if len(v) == 1 else v.hex()
                else:
                    value = v.hex()
        out.append({"parameter": info, "value": value})
    return out


def read_material_instance(path: str) -> Dict[str, Any]:
    data = open(path, "rb").read()
    pkg = parse_package(data)
    d, names, imports = pkg["data"], pkg["names"], pkg["imports"]
    exp = next((e for e in pkg["exports"] if e["class"] == -1 and e["name"] and not e["name"].endswith("_0")), None)
    if exp is None:
        exp = pkg["exports"][0]
    props = None
    for delta in (0, 1):
        try:
            pp, _ = _read_props(d, names, exp["offset"] + delta, exp["offset"] + exp["size"])
            if any(p["name"] in ("Parent", "ScalarParameterValues") for p in pp):
                props = pp
                break
        except Exception:
            continue
    if props is None:
        raise ValueError(f"cannot parse properties of {path}")

    def imp_name(pkgidx: int) -> str:
        if pkgidx < 0:
            im = imports[-pkgidx - 1]
            return im["name"]
        return f"<export:{pkgidx}>"

    out: Dict[str, Any] = {"pkg": pkg["pkg"], "parent": None, "scalars": {}, "vectors": {},
                           "textures": {}, "static_switches": {}, "imports": imports, "exports": pkg["exports"]}
    for p in props:
        nm, t, v = p["name"], p["types"][0], p["value"]
        if nm == "Parent" and len(v) == 4:
            out["parent"] = imp_name(struct.unpack("<i", v)[0])
        elif nm == "ScalarParameterValues":
            for e in _decode_param_array(d, names, p["vstart"], p["size"], "scalar"):
                if e["parameter"].get("Name") and e["parameter"]["Name"] != "RefractionDepthBias":
                    out["scalars"][e["parameter"]["Name"]] = e["value"]
        elif nm == "VectorParameterValues":
            for e in _decode_param_array(d, names, p["vstart"], p["size"], "vector"):
                if e["parameter"].get("Name"):
                    out["vectors"][e["parameter"]["Name"]] = e["value"]
        elif nm == "TextureParameterValues":
            for e in _decode_param_array(d, names, p["vstart"], p["size"], "texture"):
                if e["parameter"].get("Name"):
                    val = e["value"]
                    out["textures"][e["parameter"]["Name"]] = imp_name(val) if isinstance(val, int) and val < 0 else val
        elif nm == "StaticSwitchParameters":
            for e in _decode_param_array(d, names, p["vstart"], p["size"], "bool"):
                if e["parameter"].get("Name"):
                    out["static_switches"][e["parameter"]["Name"]] = e["value"]
    return out


def read_material_function_params(path: str) -> Dict[str, Dict[str, Any]]:
    """Extract scalar/vector/static-switch parameter expressions + defaults from a material function."""
    data = open(path, "rb").read()
    pkg = parse_package(data)
    d, names, imports = pkg["data"], pkg["names"], pkg["imports"]
    out: Dict[str, Dict[str, Any]] = {}
    for e in pkg["exports"]:
        if e["class"] >= 0:
            continue
        cls = imports[-e["class"] - 1]["name"]
        if cls not in ("MaterialExpressionScalarParameter", "MaterialExpressionVectorParameter",
                       "MaterialExpressionStaticSwitchParameter", "MaterialExpressionStaticBoolParameter"):
            continue
        props = None
        for delta in (0, 1):
            try:
                pp, _ = _read_props(d, names, e["offset"] + delta, e["offset"] + e["size"])
                if any(p["name"] in ("ParameterName", "DefaultValue") for p in pp):
                    props = pp
                    break
            except Exception:
                continue
        if props is None:
            continue
        pd: Dict[str, Any] = {"class": cls}
        for p in props:
            nm, ts, v = p["name"], p["types"], p["value"]
            if ts[0] == "NameProperty" and len(v) == 8:
                idx, num = struct.unpack("<ii", v)
                pd[nm] = names[idx] if 0 <= idx < len(names) else str(idx)
            elif ts[0] == "FloatProperty" and len(v) == 4:
                pd[nm] = round(struct.unpack("<f", v)[0], 6)
            elif ts[0] == "BoolProperty":
                pd[nm] = bool(p["flags"] & 0x10)
            elif ts[0] == "StructProperty" and len(ts) > 1 and ts[1] == "LinearColor" and len(v) == 16:
                pd[nm] = [round(x, 6) for x in struct.unpack("<ffff", v)]
            elif ts[0] == "ByteProperty" and len(v) == 1:
                pd[nm] = v[0]
        pname = pd.get("ParameterName")
        if pname:
            out[pname] = {
                "class": cls,
                "default_value_present": "DefaultValue" in pd,
                "default_value": pd.get("DefaultValue"),
            }
    return out


def read_sk_guard(path: str) -> Dict[str, Any]:
    """Extract material slot order (index -> MaterialInterface -> MaterialSlotName) and LODMaterialMap."""
    data = open(path, "rb").read()
    pkg = parse_package(data)
    d, names, imports, exports = pkg["data"], pkg["names"], pkg["imports"], pkg["exports"]
    exp = next(e for e in exports if e["name"] == "SK_Guard")
    props = None
    tagged_end = None
    start_delta = None
    for delta in (0, 1):
        try:
            pp, endpos = _read_props(d, names, exp["offset"] + delta, exp["offset"] + exp["size"])
            if any(p["name"] == "LODInfo" for p in pp):
                props, tagged_end, start_delta = pp, endpos, delta
                break
        except Exception:
            continue
    if props is None:
        raise ValueError("cannot parse SK_Guard tagged properties")
    lod_material_map: List[int] = []
    for p in props:
        if p["name"] != "LODInfo":
            continue
        count = struct.unpack_from("<i", d, p["vstart"])[0]
        pos = p["vstart"] + 4
        end = p["vstart"] + p["size"]
        for _ in range(count):
            pp, pos = _read_props(d, names, pos, end)
            for q in pp:
                if q["name"] == "LODMaterialMap":
                    n = struct.unpack_from("<i", q["value"], 0)[0]
                    lod_material_map = list(struct.unpack_from("<" + "i" * n, q["value"], 4)) if n else []
            # LODInfo element has no None terminator? it did have one in probe; _read_props stops at None and returns pos after None
    # find Materials array in native data: count=6 followed by import index of MI_Guard_Skirt
    import_idx = {im["name"]: i for i, im in enumerate(imports) if im["name"].startswith("MI_Guard_")}
    skirt_idx = import_idx.get("MI_Guard_Skirt")
    if skirt_idx is None:
        raise ValueError("MI_Guard_Skirt import not found")
    pat = struct.pack("<ii", 6, -(skirt_idx + 1))
    native = tagged_end
    mpos = d.find(pat, native, native + 1024)
    if mpos < 0:
        raise ValueError("SK_Guard Materials array not found in native data")
    slots = []
    off = mpos + 4  # first FPackageIndex
    for i in range(6):
        pkgidx = struct.unpack_from("<i", d, off)[0]
        nidx, nnum = struct.unpack_from("<ii", d, off + 4)
        slot_name = names[nidx] if 0 <= nidx < len(names) else f"<bad:{nidx}>"
        if nnum != 0:
            slot_name = f"{slot_name}#{nnum}"
        if pkgidx < 0:
            im = imports[-pkgidx - 1]
            mi = im["name"]
            mi_class = im["class_name"]
        else:
            mi = f"<export:{pkgidx}>"
            mi_class = "?"
        slots.append({"index": i, "material": mi, "material_class": mi_class, "slot_name": slot_name})
        off += 52
    return {"pkg": pkg["pkg"], "materials": slots, "lod_material_map": lod_material_map,
            "native_offset": native, "materials_array_offset": mpos}


def collect_evidence(project_root: str) -> Dict[str, Any]:
    import os
    guard = os.path.join(project_root, "Content", "Guard")
    mats = os.path.join(guard, "Materials")
    funcs = os.path.join(mats, "Material_Functions")
    return {
        "sk_guard": read_sk_guard(os.path.join(guard, "Characters", "Guard", "SK_Guard.uasset")),
        "mi_guard_head": read_material_instance(os.path.join(mats, "MI_Guard_Head.uasset")),
        "mi_guard_hair": read_material_instance(os.path.join(mats, "MI_Guard_Hair.uasset")),
        "mi_guard_eyelashes": read_material_instance(os.path.join(mats, "MI_Guard_Face_Eyelashes.uasset")),
        "mi_guard_clo": read_material_instance(os.path.join(mats, "MI_Guard_Clo.uasset")),
        "mi_guard_misc": read_material_instance(os.path.join(mats, "MI_Guard_Misc.uasset")),
        "mi_guard_pants": read_material_instance(os.path.join(mats, "MI_Guard_Pants.uasset")),
        "mi_guard_skirt": read_material_instance(os.path.join(mats, "MI_Guard_Skirt.uasset")),
        "skin_global_adjustments": read_material_function_params(
            os.path.join(funcs, "MF_skin_globalAdjustmentsPostBake.uasset")),
    }


if __name__ == "__main__":
    import json
    import pathlib
    import sys
    script = pathlib.Path(__file__).resolve()
    root = next((p for p in script.parents if (p / "ThreeBody.uproject").exists()), pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else script.parents[0])
    if len(sys.argv) > 1:
        root = pathlib.Path(sys.argv[1])
    ev = collect_evidence(str(root))
    # compact summary without huge import/export lists
    for k in ("mi_guard_head", "mi_guard_hair", "mi_guard_eyelashes", "mi_guard_clo", "mi_guard_misc", "mi_guard_pants", "mi_guard_skirt"):
        ev[k] = {kk: vv for kk, vv in ev[k].items() if kk not in ("imports", "exports")}
    print(json.dumps(ev, ensure_ascii=False, indent=2))
