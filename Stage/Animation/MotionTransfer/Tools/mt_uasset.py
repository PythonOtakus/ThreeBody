#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only UE 5.9 uasset evidence reader for MotionTransfer.

Pure Python, no Unreal Editor / no UE MCP / no third-party packages.
Parses package header, name/import/export tables and embedded AssetRegistry
tags from editor uasset files. Only reads files; never writes to them.

Based on the proven on-disk layout reader in Stage/Animation/MotionAudit (same UE 5.9
header/table format), extended with export-class and dependency helpers.
"""
from __future__ import annotations

import pathlib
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
        r.raw(20)  # SavedHash (FIoHash) added at PACKAGE_SAVED_HASH=1016
        r.i32()  # TotalHeaderSize
    cv_count = r.i32()
    r.raw(cv_count * 20)
    if ue5 < 1016:
        r.i32()  # TotalHeaderSize (written after CustomVersions for < PACKAGE_SAVED_HASH)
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


def export_class_name(pkg: Dict[str, Any], exp: Dict[str, Any]) -> str:
    ci = exp["class"]
    if ci < 0:
        idx = -ci - 1
        if 0 <= idx < len(pkg["imports"]):
            im = pkg["imports"][idx]
            if im["class_name"] == "Class":
                return im["name"]
            return im["class_name"]
    elif ci >= 0 and ci < len(pkg["exports"]):
        return pkg["exports"][ci]["name"]
    return ""


def export_classes(pkg: Dict[str, Any]) -> List[str]:
    return sorted({export_class_name(pkg, e) for e in pkg["exports"]})


def package_refs(pkg: Dict[str, Any]) -> List[str]:
    refs: List[str] = []
    for im in pkg["imports"]:
        if im["class_name"] == "Package" and im["name"].startswith("/Game/"):
            refs.append(im["name"])
    return sorted(set(refs))


def typed_refs(pkg: Dict[str, Any]) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    for im in pkg["imports"]:
        if im["name"].startswith("/Game/"):
            out.setdefault(im["class_name"], [])
            out[im["class_name"]].append(im["name"])
    return {k: sorted(set(v)) for k, v in sorted(out.items())}


def parse_registry_tags(data: bytes, class_name: str) -> Optional[Dict[str, str]]:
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


def summarize(path: pathlib.Path) -> Dict[str, Any]:
    data = path.read_bytes()
    pkg = parse_package(data)
    tags = {}
    for cls in ("AnimSequence", "BlendSpace", "AnimBlueprint", "IKRetargeter",
                "IKRigDefinition", "SkeletalMesh", "Skeleton", "AnimMontage"):
        t = parse_registry_tags(data, cls)
        if t is not None:
            tags = {"class": cls, "tags": t}
            break
    sk = [im["name"] for im in pkg["imports"] if im["class_name"] == "Skeleton"]
    retargeters = [im["name"] for im in pkg["imports"] if im["class_name"] == "IKRetargeter"]
    rigs = [im["name"] for im in pkg["imports"] if im["class_name"] == "IKRigDefinition"]
    meshes = [im["name"] for im in pkg["imports"] if im["class_name"] == "SkeletalMesh"]
    anims = [im["name"] for im in pkg["imports"] if im["class_name"] in ("AnimSequence", "BlendSpace", "AnimMontage")]
    return {
        "file": str(path),
        "package": pkg["pkg"],
        "ue5": pkg["ue5"],
        "bytes": len(data),
        "export_classes": export_classes(pkg),
        "exports": [e["name"] for e in pkg["exports"][:6]],
        "registry": tags,
        "imports_skeleton": sorted(set(sk)),
        "imports_retargeter": sorted(set(retargeters)),
        "imports_ikrig": sorted(set(rigs)),
        "imports_mesh": sorted(set(meshes)),
        "imports_anim": sorted(set(anims)),
        "imports_game_packages": package_refs(pkg),
        "typed_game_refs": typed_refs(pkg),
    }
