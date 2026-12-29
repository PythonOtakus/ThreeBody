#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline UE5.9 FMeshDescription payload parser (pure Python).

The raw payload extracted from a StaticMeshDescriptionBulkData package payload is
an FMeshDescription serialized by FMeshDescription::Serialize with
FNameAsStringProxyArchive. Parses the element maps and attribute arrays needed to
re-export the original scan LOD0 as a source mesh (positions, UVs, normals,
material groups). Read-only; no geometry is generated or modified.
"""
from __future__ import annotations

import math
import struct
from typing import Any, Dict, List, Optional, Tuple

# AttributeTypes tuple order (MeshAttributeArray.h)
ATTR_TYPES = ["FVector4f", "FVector3f", "FVector2f", "float", "int32", "bool", "FName", "FTransform"]
ATTR_SIZES = {0: 16, 1: 12, 2: 8, 3: 4, 4: 4, 5: 1}


class MR:
    def __init__(self, data: bytes, pos: int = 0) -> None:
        self.d = data
        self.p = pos

    def u8(self) -> int:
        v = self.d[self.p]
        self.p += 1
        return v

    def u16(self) -> int:
        v = struct.unpack_from("<H", self.d, self.p)[0]
        self.p += 2
        return v

    def u32(self) -> int:
        v = struct.unpack_from("<I", self.d, self.p)[0]
        self.p += 4
        return v

    def i32(self) -> int:
        v = struct.unpack_from("<i", self.d, self.p)[0]
        self.p += 4
        return v

    def raw(self, n: int) -> bytes:
        if n < 0 or self.p + n > len(self.d):
            raise ValueError("read %d bytes at %d past EOF (%d)" % (n, self.p, len(self.d)))
        v = self.d[self.p:self.p + n]
        self.p += n
        return v

    def fstr(self) -> str:
        n = self.i32()
        if n == 0:
            return ""
        if n > 0:
            s = self.d[self.p:self.p + n - 1].decode("latin-1")
            self.p += n
            return s
        n = -n
        s = self.d[self.p:self.p + 2 * (n - 1)].decode("utf-16-le", errors="replace")
        self.p += 2 * n
        return s


def _vec_from_bytes(raw: bytes, typ: int) -> Any:
    if typ == 0:
        return struct.unpack("<4f", raw)
    if typ == 1:
        return struct.unpack("<3f", raw)
    if typ == 2:
        return struct.unpack("<2f", raw)
    if typ == 3:
        return struct.unpack("<f", raw)[0]
    if typ == 4:
        return struct.unpack("<i", raw)[0]
    if typ == 5:
        return bool(raw[0])
    return raw


def _read_fname_attr_array(r: MR, extent: int, new_compressed: bool) -> Tuple[List[Any], Any, Dict[str, Any]]:
    """TMeshAttributeArrayBase<FName>::operator<< container plus default.

    Returns (values, default, raw_meta). Only the compressed-name path
    (FortniteMainBranchObjectVersion >= DynamicMeshAttributesTriangleLabels) is
    expected in UE 5.9 payloads; a fallback non-compressed path is also handled.
    """
    if new_compressed:
        num_names = r.u32()
        if num_names == 0:
            return [], "", {"num_names": 0, "mode": "new_empty"}
        num_unique = r.u32()
        unique = [r.fstr() for _ in range(num_unique)]
        if num_unique == 1:
            return [unique[0]] * num_names, "", {"num_names": num_names, "num_unique": 1, "mode": "new_single"}
        if num_unique == num_names:
            return unique, "", {"num_names": num_names, "num_unique": num_unique, "mode": "new_all_unique"}
        index_size = r.u8()
        names = []
        for _ in range(num_names):
            if index_size == 0:
                idx = r.u8()
            elif index_size == 1:
                idx = r.u16()
            else:
                idx = r.u32()
            names.append(unique[idx] if idx < len(unique) else "<bad:%d>" % idx)
        return names, "", {"num_names": num_names, "num_unique": num_unique, "index_size": index_size, "mode": "new_indexed"}
    # Legacy uncompressed: TArray<FName> serialized element-by-element; each FName
    # written through FNameAsStringProxyArchive as an FString.
    num = r.u32()
    names = [r.fstr() for _ in range(num)]
    return names, "", {"num_names": num, "mode": "legacy_plain"}


def _parse_attr_set(r: MR, attr_name: str, typ: int, extent: int,
                    new_fname_compressed: bool) -> Dict[str, Any]:
    """Parse FAttributesSetEntry payload (starting after type/extent)."""
    if typ == 7:
        raise NotImplementedError("FTransform mesh attribute encountered; not expected for static meshes")
    if extent == 0:
        raise NotImplementedError("unbounded TArrayAttribute %s (type %s) not expected" % (attr_name, ATTR_TYPES[typ]))
    num_elements = r.i32()
    num_channels = r.i32()
    channels: List[Dict[str, Any]] = []
    type_name = ATTR_TYPES[typ]
    elem_size = ATTR_SIZES.get(typ, 0)
    for _ch in range(num_channels):
        ch_extent = r.u32()
        meta: Dict[str, Any] = {"extent": ch_extent}
        if typ == 6:
            count = ch_extent
            if new_fname_compressed:
                # Compressed path reads the element array itself; extent is ignored
                # for splitting in the TMeshAttributeArrayBase<FName> specialization.
                count = None
            values, _default, fmeta = _read_fname_attr_array(r, ch_extent, new_fname_compressed)
            meta.update(fmeta)
            channels.append({"extent": ch_extent, "type": "FName", "values": values, "meta": meta})
            continue
        serialized_elem_size = r.i32()
        count = r.i32()
        if serialized_elem_size != elem_size:
            raise ValueError("attribute %s element size %d != expected %d" % (attr_name, serialized_elem_size, elem_size))
        raw = r.raw(count * serialized_elem_size)
        values = [_vec_from_bytes(raw[i * elem_size:(i + 1) * elem_size], typ) for i in range(count)]
        channels.append({"extent": ch_extent, "type": type_name, "values": values, "raw": raw, "meta": meta})
    # DefaultValue (FName via proxy archive = FString; bool is serialized by
    # FArchive as a 4-byte value even though the bulk bool array uses 1 byte/elt)
    if typ == 6:
        default = r.fstr()
    elif typ == 5:
        default = bool(r.u32())
    else:
        default = _vec_from_bytes(r.raw(elem_size), typ)
    flags = r.u32()
    return {
        "name": attr_name,
        "type": type_name,
        "type_index": typ,
        "extent": extent,
        "num_elements": num_elements,
        "channels": channels,
        "default": default,
        "flags": flags,
    }


def parse_mesh_description(raw: bytes, new_fname_compressed: bool = False,
                           stop_after_elements: Optional[int] = None) -> Dict[str, Any]:
    r = MR(raw, 0)
    num_element_types = r.i32()
    containers: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for _ in range(num_element_types):
        name = r.fstr()
        num_channels = r.i32()
        chans = []
        for _ch in range(num_channels):
            num_bits = r.i32()
            num_words = (num_bits + 31) // 32
            bits_raw = r.raw(num_words * 4) if num_words > 0 else b""
            allocated = []
            for w_i in range(num_words):
                word = struct.unpack_from("<I", bits_raw, w_i * 4)[0]
                if word:
                    base = w_i * 32
                    for b in range(32):
                        idx = base + b
                        if idx >= num_bits:
                            break
                        if word & (1 << b):
                            allocated.append(idx)
            num_holes = r.i32()
            attrs_num_elements = r.i32()
            attr_map_count = r.i32()
            attrs: Dict[str, Any] = {}
            attr_order = []
            for _a in range(attr_map_count):
                attr_name = r.fstr()
                typ = r.u32()
                extent = r.u32()
                attr = _parse_attr_set(r, attr_name, typ, extent, new_fname_compressed)
                attrs[attr_name] = attr
                attr_order.append(attr_name)
            chans.append({
                "num_bits": num_bits,
                "allocated": allocated,
                "num_holes": num_holes,
                "attrs_num_elements": attrs_num_elements,
                "attrs": attrs,
                "attr_order": attr_order,
            })
        containers[name] = {"channels": chans}
        order.append(name)
        if stop_after_elements is not None and len(order) >= stop_after_elements:
            break
    return {"element_types": order, "containers": containers, "parsed_bytes": r.p, "total_bytes": len(raw)}


def _channel_attr(mesh: Dict[str, Any], container: str, attr: str) -> Optional[Dict[str, Any]]:
    c = mesh["containers"].get(container)
    if not c or not c["channels"]:
        return None
    return c["channels"][0]["attrs"].get(attr)


def _channel_allocated(mesh: Dict[str, Any], container: str) -> List[int]:
    c = mesh["containers"].get(container)
    if not c or not c["channels"]:
        return []
    return c["channels"][0]["allocated"]


def summarize_mesh(mesh: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {"element_types": mesh["element_types"], "parsed_bytes": mesh["parsed_bytes"],
                           "total_bytes": mesh["total_bytes"], "containers": {}}
    for name, c in mesh["containers"].items():
        ch = c["channels"][0] if c["channels"] else None
        if not ch:
            continue
        attrs = {}
        for an, a in ch["attrs"].items():
            ch0 = a["channels"][0] if a["channels"] else {}
            attrs[an] = {"type": a["type"], "extent": a["extent"], "num_elements": a["num_elements"],
                         "channel_elems": len(ch0.get("values", [])) if "values" in ch0 else None,
                         "meta": ch0.get("meta", {})}
        out["containers"][name] = {"allocated": len(ch["allocated"]), "num_bits": ch["num_bits"],
                                   "num_holes": ch["num_holes"], "attrs": attrs}
    return out
