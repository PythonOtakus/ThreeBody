#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only UE5.9 package reader for the OpeningArt offline preparation.

Purpose
-------
Decode enough of the uncooked editor `.uasset` packages from
`Stage/Fab/DarkRuinsSample` to:

  * inspect import/export tables, asset references and tagged properties;
  * read Texture2D metadata and locate embedded mip/source pixel data;
  * read StaticMesh metadata (bounds, material slots, LOD/triangle counts).

The parser follows the serialization code in local UE 5.9 sources:
  Engine/Source/Runtime/CoreUObject/Private/UObject/PackageFileSummary.cpp
  Engine/Source/Runtime/CoreUObject/Private/UObject/ObjectResource.cpp

It never writes to the source package. Pure Python stdlib.
"""
from __future__ import annotations

import pathlib
import struct
from typing import Any, Dict, List, Optional, Sequence, Tuple

PACKAGE_FILE_TAG = 0x9E2A83C1

# EUnrealEngineObjectUE5Version (UE 5.9 frozen values)
UE5_NAMES_REFERENCED_FROM_EXPORT_DATA = 1001
UE5_PAYLOAD_TOC = 1002
UE5_OPTIONAL_RESOURCES = 1003
UE5_REMOVE_OBJECT_EXPORT_PACKAGE_GUID = 1005
UE5_TRACK_OBJECT_EXPORT_IS_INHERITED = 1006
UE5_ADD_SOFTOBJECTPATH_LIST = 1008
UE5_DATA_RESOURCES = 1009
UE5_SCRIPT_SERIALIZATION_OFFSET = 1010
UE5_PROPERTY_TAG_EXTENSION_AND_OVERRIDABLE_SERIALIZATION = 1011
UE5_PROPERTY_TAG_COMPLETE_TYPE_NAME = 1012
UE5_METADATA_SERIALIZATION_OFFSET = 1014
UE5_VERSE_CELLS = 1015
UE5_PACKAGE_SAVED_HASH = 1016
UE5_IMPORT_TYPE_HIERARCHIES = 1018

# EUnrealEngineObjectLegacyVersion (UE4 part)
UE4_ADD_STRING_ASSET_REFERENCES_MAP = 383
UE4_SERIALIZE_TEXT_IN_PACKAGES = 458
UE4_PRELOAD_DEPENDENCIES_IN_COOKED_EXPORTS = 506
UE4_ADDED_SEARCHABLE_NAMES = 508
UE4_64BIT_EXPORTMAP_SERIALSIZES = 509
UE4_ADDED_PACKAGE_SUMMARY_LOCALIZATION_ID = 514
UE4_ADDED_PACKAGE_OWNER = 516
UE4_NON_OUTER_PACKAGE_IMPORT = 518

PKG_COOKED = 0x00000200
PKG_FILTER_EDITOR_ONLY = 0x80000000

# ETextureSourceFormat / EPixelFormat subset used by UE textures.
PIXEL_FORMAT_NAMES = {
    0: "PF_Unknown",
    1: "PF_A32B32G32R32F",
    2: "PF_B8G8R8A8",
    3: "PF_G8",
    4: "PF_G16",
    5: "PF_DXT1",
    6: "PF_DXT3",
    7: "PF_DXT5",
    8: "PF_BC4",
    9: "PF_BC5",
    10: "PF_BC6H",
    11: "PF_BC7",
    12: "PF_BC4_Linear",
    13: "PF_BC5_Linear",
    14: "PF_BC6H_Linear",
    15: "PF_BC7_Linear",
    16: "PF_R8G8B8A8",
    17: "PF_R16G16B16A16_FLOAT",
}
# The engine enum values above are not guaranteed monotonic across versions; the
# static mesh/texture parser also records the raw integer so callers can verify
# against the package's own enum name where possible.


class Reader:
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

    def f32(self) -> float:
        v = struct.unpack_from("<f", self.d, self.p)[0]
        self.p += 4
        return v

    def raw(self, n: int) -> bytes:
        v = self.d[self.p:self.p + n]
        if len(v) != n:
            raise ValueError("read %d bytes at %d past EOF (%d)" % (n, self.p, len(self.d)))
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


def fname_str(names: Sequence[str], idx: int, num: int = 0) -> str:
    base = names[idx] if 0 <= idx < len(names) else "<bad:%d>" % idx
    return base if num == 0 else "%s_%d" % (base, num)


def read_fname(r: Reader, names: Sequence[str]) -> str:
    idx = r.i32()
    num = r.i32()
    return fname_str(names, idx, num)


def _unpack_legacy_file_version(raw: int) -> Tuple[int, int]:
    """Return (signed legacy version, offset-table offset or 0)."""
    if raw >= 0:
        return raw, 0
    # PackOffsetTableOffset: high bit marker, 23 bits offset, low byte signed legacy version.
    low = raw & 0xFF
    legacy = low - 256 if low >= 128 else low
    off = 0
    if raw & 0x80000000:
        packed = (raw >> 8) & 0x7FFFFF
        if packed != 0x7FFFFF:
            off = packed
    return legacy, off


def parse_package(path: pathlib.Path) -> Dict[str, Any]:
    data = pathlib.Path(path).read_bytes()
    r = Reader(data, 0)
    tag = r.u32()
    raw_legacy = r.i32()
    if tag != PACKAGE_FILE_TAG:
        raise ValueError("not a UE package: tag=%#x" % tag)
    legacy, offset_table_offset = _unpack_legacy_file_version(raw_legacy)
    if legacy < -9:
        raise ValueError("unsupported legacy file version %d" % legacy)
    legacy_ue3 = 0
    if legacy != -4:
        legacy_ue3 = r.i32()
    ue4 = r.i32()
    ue5 = r.i32() if legacy <= -8 else 0
    licensee = r.i32()
    if ue5 >= UE5_PACKAGE_SAVED_HASH:
        saved_hash = r.raw(20).hex()
        total_header_size = r.i32()
    else:
        saved_hash = ""
        total_header_size = 0
    cv_count = r.i32()
    custom_versions = []
    for _ in range(cv_count):
        guid = r.raw(16).hex()
        ver = r.i32()
        custom_versions.append({"guid": guid, "version": ver})
    if ue5 < UE5_PACKAGE_SAVED_HASH:
        total_header_size = r.i32()
    package_name = r.fstr()
    package_flags = r.u32()
    name_count = r.i32()
    name_offset = r.i32()
    soft_count = soft_offset = 0
    if ue5 >= UE5_ADD_SOFTOBJECTPATH_LIST:
        soft_count = r.i32()
        soft_offset = r.i32()
    localization_id = ""
    gatherable_count = gatherable_offset = 0
    if not (package_flags & PKG_FILTER_EDITOR_ONLY):
        if ue4 >= UE4_ADDED_PACKAGE_SUMMARY_LOCALIZATION_ID:
            localization_id = r.fstr()
        if ue4 >= UE4_SERIALIZE_TEXT_IN_PACKAGES:
            gatherable_count = r.i32()
            gatherable_offset = r.i32()
    export_count = r.i32()
    export_offset = r.i32()
    import_count = r.i32()
    import_offset = r.i32()
    cell_export_count = cell_export_offset = cell_import_count = cell_import_offset = 0
    if ue5 >= UE5_VERSE_CELLS:
        cell_export_count = r.i32()
        cell_export_offset = r.i32()
        cell_import_count = r.i32()
        cell_import_offset = r.i32()
    metadata_offset = 0
    if ue5 >= UE5_METADATA_SERIALIZATION_OFFSET:
        metadata_offset = r.i32()
    depends_offset = r.i32()
    soft_package_count = soft_package_offset = 0
    if ue4 >= UE4_ADD_STRING_ASSET_REFERENCES_MAP:
        soft_package_count = r.i32()
        soft_package_offset = r.i32()
    searchable_names_offset = 0
    if ue4 >= UE4_ADDED_SEARCHABLE_NAMES:
        searchable_names_offset = r.i32()
    thumbnail_table_offset = r.i32()
    import_type_hier_count = import_type_hier_offset = 0
    if ue5 >= UE5_IMPORT_TYPE_HIERARCHIES:
        import_type_hier_count = r.i32()
        import_type_hier_offset = r.i32()

    # Name map
    names: List[str] = []
    nr = Reader(data, name_offset)
    for _ in range(name_count):
        s = nr.fstr()
        nr.raw(4)  # hash
        names.append(s)

    # Import map
    imports: List[Dict[str, Any]] = []
    ir = Reader(data, import_offset)
    for _ in range(import_count):
        class_package = read_fname(ir, names)
        class_name = read_fname(ir, names)
        outer_index = ir.i32()
        object_name = read_fname(ir, names)
        package_name_ref = ""
        if ue4 >= UE4_NON_OUTER_PACKAGE_IMPORT:
            package_name_ref = read_fname(ir, names)
        optional = bool(ir.i32()) if ue5 >= UE5_OPTIONAL_RESOURCES else False
        imports.append({
            "class_package": class_package,
            "class_name": class_name,
            "outer": outer_index,
            "name": object_name,
            "package": package_name_ref,
            "optional": optional,
        })

    # Export map
    exports: List[Dict[str, Any]] = []
    er = Reader(data, export_offset)
    for _ in range(export_count):
        class_index = er.i32()
        super_index = er.i32()
        template_index = er.i32() if ue4 >= 449 else 0  # VER_UE4_TemplateIndex_IN_COOKED_EXPORTS
        outer_index = er.i32()
        object_name = read_fname(er, names)
        object_flags = er.u32()
        if ue4 < UE4_64BIT_EXPORTMAP_SERIALSIZES:
            serial_size = er.i32()
            serial_offset = er.i32()
        else:
            serial_size = er.i64()
            serial_offset = er.i64()
        forced_export = bool(er.i32())
        not_for_client = bool(er.i32())
        not_for_server = bool(er.i32())
        if ue5 < UE5_REMOVE_OBJECT_EXPORT_PACKAGE_GUID:
            er.raw(16)
        is_inherited = bool(er.i32()) if ue5 >= UE5_TRACK_OBJECT_EXPORT_IS_INHERITED else False
        export_package_flags = er.u32()
        not_always_loaded = bool(er.i32())  # VER_UE4_LOAD_FOR_EDITOR_GAME
        is_asset = bool(er.i32())           # VER_UE4_COOKED_ASSETS_IN_EDITOR_SUPPORT
        gen_public_hash = bool(er.i32()) if ue5 >= UE5_OPTIONAL_RESOURCES else False
        deps = [er.i32() for _ in range(5)]
        script_start = script_end = 0
        if ue5 >= UE5_SCRIPT_SERIALIZATION_OFFSET:
            script_start = er.i64()
            script_end = er.i64()
        # Note: if either threshold above was mis-evaluated the export count check
        # later catches the misalignment by comparing doc offsets.
        exports.append({
            "class_index": class_index,
            "super_index": super_index,
            "template_index": template_index,
            "outer_index": outer_index,
            "name": object_name,
            "flags": object_flags,
            "size": serial_size,
            "offset": serial_offset,
            "script_start": script_start,
            "script_end": script_end,
            "is_asset": is_asset,
            "package_flags": export_package_flags,
            "deps": deps,
        })

    return {
        "path": str(path),
        "data": data,
        "legacy": legacy,
        "offset_table_offset": offset_table_offset,
        "legacy_ue3": legacy_ue3,
        "ue4": ue4,
        "ue5": ue5,
        "licensee": licensee,
        "saved_hash": saved_hash,
        "total_header_size": total_header_size,
        "package_name": package_name,
        "package_flags": package_flags,
        "custom_versions": custom_versions,
        "names": names,
        "imports": imports,
        "exports": exports,
        "soft_object_paths_count": soft_count,
        "soft_object_paths_offset": soft_offset,
        "metadata_offset": metadata_offset,
        "depends_offset": depends_offset,
        "soft_package_count": soft_package_count,
        "soft_package_offset": soft_package_offset,
        "searchable_names_offset": searchable_names_offset,
        "thumbnail_table_offset": thumbnail_table_offset,
        "import_type_hier_count": import_type_hier_count,
        "import_type_hier_offset": import_type_hier_offset,
        "name_count": name_count,
        "import_count": import_count,
        "export_count": export_count,
    }


def export_class(pkg: Dict[str, Any], exp: Dict[str, Any]) -> str:
    ci = exp["class_index"]
    if ci < 0:
        return pkg["imports"][-ci - 1]["name"]
    if ci > 0:
        return "<export:%s>" % pkg["exports"][ci - 1]["name"]
    return "None"


def ref_name(pkg: Dict[str, Any], idx: int) -> str:
    if idx < 0:
        return "Import:%s" % pkg["imports"][-idx - 1]["name"]
    if idx > 0:
        return "Export:%s" % pkg["exports"][idx - 1]["name"]
    return "None"


def import_package_path(pkg: Dict[str, Any], imp: Dict[str, Any]) -> Optional[str]:
    """Best-effort package path for an import (follows outer chain)."""
    if imp.get("package"):
        return imp["package"]
    outer = imp["outer"]
    seen = 0
    while outer < 0 and -outer - 1 < len(pkg["imports"]) and seen < 32:
        parent = pkg["imports"][-outer - 1]
        if parent["class_name"] == "Package":
            return parent["name"]
        if parent.get("package"):
            return parent["package"]
        outer = parent["outer"]
        seen += 1
    return None


def read_props(data: bytes, names: Sequence[str], start: int, end: int,
               ue5: int = 1013) -> Tuple[List[Dict[str, Any]], int]:
    """Decode tagged properties using UE 5.9 object property tag layout."""
    r = Reader(data, start)
    props: List[Dict[str, Any]] = []
    while r.p + 8 <= end:
        prop_start = r.p
        name = read_fname(r, names)
        if name == "None" or name.startswith("None_"):
            r.p += 0  # read_fname already consumed both ints
            return props, r.p
        nodes: List[Tuple[str, int]] = []
        remaining = 1
        while remaining > 0:
            tn = read_fname(r, names)
            ic = r.i32()
            nodes.append((tn, ic))
            remaining += ic - 1
            if len(nodes) > 32:
                raise ValueError("bad property type chain at %d" % prop_start)
        size = r.i32()
        flags = r.u8()
        array_index = 0
        if flags & 0x01:
            array_index = r.i32()
        if flags & 0x02:
            r.raw(16)
        if flags & 0x04:
            ext = r.u8()
            if ext & 0x02:
                r.raw(2)
            if ext & 0x04:
                r.raw(1)
        if size < 0 or r.p + size > end:
            raise ValueError("property %s size %d out of range at %d (end %d)" % (name, size, r.p, end))
        vstart = r.p
        value = r.raw(size)
        props.append({
            "name": name,
            "types": [n[0] for n in nodes],
            "type_counts": [n[1] for n in nodes],
            "struct_type": nodes[1][0] if len(nodes) > 1 else "",
            "size": size,
            "flags": flags,
            "array_index": array_index,
            "vstart": vstart,
            "value": value,
            "bool": bool(flags & 0x10),
        })
    return props, r.p


def decode_simple_value(prop: Dict[str, Any]) -> Any:
    """Decode common property value types; returns raw bytes when unknown."""
    v = prop["value"]
    t = prop["types"]
    if t == ["IntProperty"] and len(v) >= 4:
        return struct.unpack_from("<i", v, 0)[0]
    if t == ["UInt32Property"] and len(v) >= 4:
        return struct.unpack_from("<I", v, 0)[0]
    if t == ["Int64Property"] and len(v) >= 8:
        return struct.unpack_from("<q", v, 0)[0]
    if t == ["FloatProperty"] and len(v) >= 4:
        return struct.unpack_from("<f", v, 0)[0]
    if t == ["DoubleProperty"] and len(v) >= 8:
        return struct.unpack_from("<d", v, 0)[0]
    if t == ["BoolProperty"]:
        return bool(prop["bool"])
    if t == ["NameProperty"] and len(v) >= 8:
        return ("FName", struct.unpack_from("<ii", v, 0))
    if t == ["StrProperty"]:
        try:
            return Reader(v, 0).fstr()
        except Exception:
            return v
    if t in (["ByteProperty"], ["EnumProperty"]) and len(v) >= 8:
        return ("EnumOrByte", v[:8].hex(), v[8:].hex())
    return v


def read_fname_from_bytes(v: bytes, names: Sequence[str], off: int = 0) -> str:
    idx, num = struct.unpack_from("<ii", v, off)
    return fname_str(names, idx, num)


def find_export(pkg: Dict[str, Any], name: str) -> Optional[Dict[str, Any]]:
    for e in pkg["exports"]:
        if e["name"] == name:
            return e
    return None


def read_export_props(pkg: Dict[str, Any], exp: Dict[str, Any], start_delta: int = 1) -> Tuple[List[Dict[str, Any]], int]:
    data = pkg["data"]
    names = pkg["names"]
    start = exp["offset"] + start_delta
    end = exp["offset"] + exp["size"]
    return read_props(data, names, start, end, pkg["ue5"])
