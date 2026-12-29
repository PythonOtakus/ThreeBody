#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only, offline asset readers for Bo garment-fit work (pure Python + numpy).

No Unreal Editor / UE MCP / Blender import here. Reads the real on-disk assets:
  * Content/Chaoge/Cast/MH_Bo_Optimized/Common/Female/Medium/NormalWeight/Body/metahuman_base_skel.uasset
  * Content/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/Body/SKM_MHC_Bo_Candidate_BodyMesh.uasset
  * Source/ThreeBody/ThreeBodyBoWardrobeData.inl
  * Saved/ResidentReview/bo_fit_20261222/final_run2_reentry_summary.json (real captured Bo poses)

Package layout notes (UE 5.9, UE5=1018, editor assets):
  * FSoftSkinVertex = 136 bytes (position 12, tangentX 12, tangentY 12, tangentZ 16, UV[4] 32,
    color 4, influence bones 12*u16, influence weights 12*u16).
  * FSkelMeshSection serialized fields per engine SkeletalMeshLODModel.cpp operator<<.
"""
from __future__ import annotations

import base64
import json
import math
import pathlib
import re
import struct
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

PACKAGE_FILE_TAG = 0x9E2A83C1
SOFT_VERTEX_BYTES = 136
MAX_TOTAL_INFLUENCES = 12


# --------------------------------------------------------------------------- package parsing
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

    def u16(self) -> int:
        v = struct.unpack_from("<H", self.d, self.p)[0]
        self.p += 2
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
        raise ValueError(f"not a UE package tag={tag:#x}")
    legacy = r.i32()
    if legacy >= 0:
        raise ValueError(f"unsupported legacy version {legacy}")
    if legacy != -4:
        r.i32()
    ue4 = r.i32()
    ue5 = r.i32()
    r.i32()  # LicenseeUE
    if ue5 < 1012:
        raise ValueError(f"property tag format too old UE5={ue5}")
    if ue5 >= 1016:
        r.raw(20)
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
            "imports": imports, "exports": exports}


def export_class_name(pkg: Dict[str, Any], exp: Dict[str, Any]) -> str:
    ci = exp["class"]
    if ci < 0:
        idx = -ci - 1
        if 0 <= idx < len(pkg["imports"]):
            im = pkg["imports"][idx]
            return im["name"] if im["class_name"] == "Class" else im["class_name"]
    return ""


def _fname_at(data: bytes, pos: int, names: Sequence[str]) -> Tuple[str, int, int]:
    idx, num = struct.unpack_from("<ii", data, pos)
    base = names[idx] if 0 <= idx < len(names) else f"<bad:{idx}>"
    return (base if num == 0 else f"{base}#{num}"), idx, num


def read_props(data: bytes, names: Sequence[str], pos: int, end: int) -> Tuple[List[Dict[str, Any]], int]:
    """Read tagged properties (FPropertyTag), return (props, pos_after_None)."""
    r = Reader(data, pos)
    props: List[Dict[str, Any]] = []
    while r.p + 8 <= end:
        start = r.p
        nm = _fname_at(data, r.p, names)[0]
        r.p += 8
        if nm == "None" or nm.startswith("None#"):
            return props, r.p
        nodes: List[Tuple[str, int]] = []
        remaining = 1
        while remaining > 0:
            tn = _fname_at(data, r.p, names)[0]
            r.p += 8
            ic = r.i32()
            nodes.append((tn, ic))
            remaining += ic - 1
            if len(nodes) > 32:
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
                r.raw(2)
            if ext & 0x04:
                r.raw(1)
        if size < 0 or r.p + size > end:
            raise ValueError(f"property {nm} size {size} out of range at {r.p}")
        vs = r.p
        val = r.raw(size)
        props.append({"name": nm, "types": [n[0] for n in nodes], "size": size,
                      "flags": flags, "vstart": vs, "value": val})
        if r.p <= start:
            raise ValueError("property reader stalled")
    raise ValueError("property block has no None terminator")


def export_props(data: bytes, pkg: Dict[str, Any], exp: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], int]:
    for delta in (1, 0, 2, 3, 4):
        try:
            props, end = read_props(data, pkg["names"], exp["offset"] + delta, exp["offset"] + exp["size"])
            if props or delta == 0:
                return props, end
        except Exception:
            continue
    raise ValueError(f"failed to read props of export {exp['name']}")


# --------------------------------------------------------------------------- skeleton
@dataclass
class RefSkeleton:
    names: List[str] = field(default_factory=list)
    parent: List[int] = field(default_factory=list)
    local_q: np.ndarray = field(default_factory=lambda: np.zeros((0, 4), np.float64))  # xyzw
    local_t: np.ndarray = field(default_factory=lambda: np.zeros((0, 3), np.float64))
    local_s: np.ndarray = field(default_factory=lambda: np.ones((0, 3), np.float64))
    comp_q: np.ndarray = field(default_factory=lambda: np.zeros((0, 4), np.float64))
    comp_t: np.ndarray = field(default_factory=lambda: np.zeros((0, 3), np.float64))
    name_to_idx: Dict[str, int] = field(default_factory=dict)


def parse_ref_skeleton(data: bytes, names: Sequence[str], pos: int) -> Tuple[List[Dict[str, Any]], int]:
    """Parse FReferenceSkeleton (UE5 editor layout: 10 doubles per FTransform)."""
    n = struct.unpack_from("<i", data, pos)[0]
    pos += 4
    raw_bones: List[Tuple[str, int]] = []
    for _ in range(n):
        name, _, _ = _fname_at(data, pos, names)
        pos += 8
        parent = struct.unpack_from("<i", data, pos)[0]
        pos += 4
        slen = struct.unpack_from("<i", data, pos)[0]
        pos += 4
        if slen > 0:
            pos += slen
        elif slen < 0:
            pos += 2 * (-slen)
        raw_bones.append((name, parent))
    pose_count = struct.unpack_from("<i", data, pos)[0]
    pos += 4
    if pose_count != n:
        raise ValueError(f"ref skeleton pose count {pose_count} != bone count {n}")
    poses: List[Dict[str, Any]] = []
    for _ in range(n):
        vals = struct.unpack_from("<10d", data, pos)
        pos += 80
        poses.append({"q": list(vals[0:4]), "t": list(vals[4:7]), "s": list(vals[7:10])})
    map_count = struct.unpack_from("<i", data, pos)[0]
    pos += 4
    if map_count != n:
        raise ValueError(f"ref skeleton name map count {map_count} != bone count {n}")
    pos += map_count * 12

    bones: List[Dict[str, Any]] = []
    comp_q: List[Tuple[float, float, float, float]] = []
    comp_t: List[Tuple[float, float, float]] = []
    for i, (name, parent) in enumerate(raw_bones):
        q = _qnorm(poses[i]["q"])
        t = tuple(float(x) for x in poses[i]["t"])
        s = tuple(float(x) for x in poses[i]["s"])
        if parent < 0:
            cq, ct = q, t
        else:
            pq = comp_q[parent]
            pt = comp_t[parent]
            rt = _qrot(pq, t)
            cq = _qnorm(_qmul(pq, q))
            ct = (pt[0] + rt[0], pt[1] + rt[1], pt[2] + rt[2])
        comp_q.append(cq)
        comp_t.append(ct)
        bones.append({"index": i, "name": name, "parent": parent,
                      "parent_name": raw_bones[parent][0] if parent >= 0 else None,
                      "local_q": q, "local_t": t, "local_s": s,
                      "comp_q": cq, "comp_t": ct})
    return bones, pos


def read_bo_skeleton(project_root: pathlib.Path) -> RefSkeleton:
    p = (project_root / "Content/Chaoge/Cast/MH_Bo_Optimized/Common/Female/Medium/NormalWeight/Body/metahuman_base_skel.uasset")
    data = p.read_bytes()
    pkg = parse_package(data)
    exp = next(e for e in pkg["exports"] if export_class_name(pkg, e) == "Skeleton")
    props, end = export_props(data, pkg, exp)
    bones = None
    for delta in (4, 2, 0, 1, 3, 5, 6, 8):
        try:
            bones, pos = parse_ref_skeleton(data, pkg["names"], end + delta)
            if len(bones) == 342 and bones[0]["name"] == "root":
                break
            bones = None
        except Exception:
            bones = None
    if bones is None:
        raise ValueError("could not parse Bo reference skeleton")
    sk = RefSkeleton()
    sk.names = [b["name"] for b in bones]
    sk.parent = [b["parent"] for b in bones]
    sk.local_q = np.array([b["local_q"] for b in bones], np.float64)
    sk.local_t = np.array([b["local_t"] for b in bones], np.float64)
    sk.local_s = np.array([b["local_s"] for b in bones], np.float64)
    sk.comp_q = np.array([b["comp_q"] for b in bones], np.float64)
    sk.comp_t = np.array([b["comp_t"] for b in bones], np.float64)
    sk.name_to_idx = {n: i for i, n in enumerate(sk.names)}
    return sk


# --------------------------------------------------------------------------- body mesh
@dataclass
class BodyLOD:
    index: int
    vertices: np.ndarray            # (N,3) float64 UE component/bind cm
    normals: np.ndarray             # (N,3) float64
    uvs: np.ndarray                 # (N,2) float64
    colors: np.ndarray              # (N,4) uint8
    bone_map: np.ndarray            # (K,) uint16 skeleton bone indices
    influences: List[List[Tuple[int, float]]]  # per vertex (skeleton bone index, weight normalized)
    triangles: np.ndarray           # (T,3) int32 (section-local vertex indices)
    section_offset: int
    max_bone_influences: int


def _parse_body_section(data: bytes, pos: int) -> Tuple[Dict[str, Any], int]:
    """Parse FSkelMeshSection per UE5.9 serialization and return header + raw soft data offsets."""
    s0 = pos
    strip = struct.unpack_from("<H", data, pos)[0]; pos += 2
    mat = struct.unpack_from("<H", data, pos)[0]; pos += 2
    base_idx, num_tris, wf_base, num_wf = struct.unpack_from("<IIII", data, pos); pos += 16
    recompute = struct.unpack_from("<i", data, pos)[0]; pos += 4
    mask_channel = data[pos]; pos += 1
    cast_shadow = struct.unpack_from("<i", data, pos)[0]; pos += 4
    visible_rt = struct.unpack_from("<i", data, pos)[0]; pos += 4
    base_vertex = struct.unpack_from("<I", data, pos)[0]; pos += 4
    num_vertices = struct.unpack_from("<i", data, pos)[0]; pos += 4
    soft_off = pos
    pos += num_vertices * SOFT_VERTEX_BYTES
    b16 = struct.unpack_from("<i", data, pos)[0]; pos += 4
    nb = struct.unpack_from("<i", data, pos)[0]; pos += 4
    if not (0 <= nb <= 1000):
        raise ValueError(f"bad bone map {nb} at {pos}")
    bone_map = list(struct.unpack_from("<" + "H" * nb, data, pos)) if nb else []
    pos += nb * 2
    nv2, max_inf = struct.unpack_from("<ii", data, pos); pos += 8
    if nv2 != num_vertices:
        raise ValueError(f"NumVertices mismatch {nv2} != {num_vertices}")
    n_cloth = struct.unpack_from("<i", data, pos)[0]; pos += 4
    cloth_counts = []
    for _ in range(n_cloth):
        nm = struct.unpack_from("<i", data, pos)[0]; pos += 4
        cloth_counts.append(nm)
        pos += nm * 64
    corr = struct.unpack_from("<h", data, pos)[0]; pos += 2
    guid = data[pos:pos + 16]; pos += 16
    alod = struct.unpack_from("<i", data, pos)[0]; pos += 4
    n_overlap = struct.unpack_from("<i", data, pos)[0]; pos += 4
    for _ in range(n_overlap):
        _k, cnt = struct.unpack_from("<ii", data, pos); pos += 8 + cnt * 4
    disabled = struct.unpack_from("<i", data, pos)[0]; pos += 4
    gen, orig, parent = struct.unpack_from("<iii", data, pos); pos += 12
    return {
        "start": s0, "strip": strip, "material": mat, "base_index": base_idx,
        "num_tris": num_tris, "base_vertex": base_vertex, "num_vertices": num_vertices,
        "soft_off": soft_off, "bone_map": bone_map, "max_bone_influences": max_inf,
        "overlap": n_overlap, "disabled": disabled,
    }, pos


def _decode_soft_vertices(data: bytes, soft_off: int, n: int, bone_map: Sequence[int]) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, List[List[Tuple[int, float]]]]:
    verts = np.empty((n, 3), np.float64)
    norms = np.empty((n, 3), np.float64)
    uvs = np.empty((n, 2), np.float64)
    cols = np.empty((n, 4), np.uint8)
    infl: List[List[Tuple[int, float]]] = []
    for i in range(n):
        o = soft_off + i * SOFT_VERTEX_BYTES
        x, y, z = struct.unpack_from("<3f", data, o)
        tz = struct.unpack_from("<4f", data, o + 36)
        u, v = struct.unpack_from("<2f", data, o + 52)
        cr, cg, cb, ca = struct.unpack_from("<4B", data, o + 84)
        lb = struct.unpack_from("<12H", data, o + 88)
        rw = struct.unpack_from("<12H", data, o + 112)
        verts[i] = (x, y, z)
        norms[i] = (tz[0], tz[1], tz[2])
        uvs[i] = (u, v)
        cols[i] = (cr, cg, cb, ca)
        pairs: List[Tuple[int, float]] = []
        for k in range(MAX_TOTAL_INFLUENCES):
            if rw[k] == 0:
                continue
            if lb[k] >= len(bone_map):
                continue
            pairs.append((int(bone_map[lb[k]]), float(rw[k]) / 65535.0))
        total = sum(w for _, w in pairs)
        if total > 1e-9:
            pairs = [(b, w / total) for b, w in pairs]
        else:
            pairs = [(0, 1.0)]
        infl.append(pairs)
    return verts, norms, uvs, cols, infl


def _parse_skeletal_mesh_lod_tail(data: bytes, pos: int) -> Dict[str, Any]:
    """Parse editor-only tail of FSkeletalMeshLODModel after its sections."""
    start = pos
    # UserSectionsData TMap<int32, FSkelMeshSourceSectionUserData>
    user_count = struct.unpack_from("<i", data, pos)[0]; pos += 4
    user_entries = []
    for _ in range(user_count):
        key = struct.unpack_from("<i", data, pos)[0]; pos += 4
        ustrip = struct.unpack_from("<H", data, pos)[0]; pos += 2
        if ustrip & 0x01:  # editor data stripped -> nothing follows
            user_entries.append((key, ustrip))
            continue
        # FSkelMeshSourceSectionUserData after strip: bRecomputeTangent(bool 4), channel(1), bCastShadow(4),
        # bVisibleInRayTracing(4), bDisabled(4), GenerateUpToLodIndex(4), CorrespondClothAssetIndex(2),
        # ClothingData(20) = 43 bytes.
        urec = data[pos:pos + 43]; pos += 43
        user_entries.append((key, ustrip, urec.hex()))
    index_count = struct.unpack_from("<i", data, pos)[0]; pos += 4
    if not (0 <= index_count < 5_000_000):
        raise ValueError(f"bad index count {index_count} at {pos - 4}")
    indices = np.frombuffer(data, dtype="<u4", count=index_count, offset=pos).astype(np.int32)
    pos += index_count * 4
    wf_count = struct.unpack_from("<i", data, pos)[0]; pos += 4
    pos += wf_count * 4
    ab_count = struct.unpack_from("<i", data, pos)[0]; pos += 4
    active_bones = np.frombuffer(data, dtype="<u2", count=ab_count, offset=pos).copy()
    pos += ab_count * 2
    # ImportedMeshInfos: count + each {FName(8), int32 NumVertices, int32 StartImportedVertex}
    im_count = struct.unpack_from("<i", data, pos)[0]; pos += 4
    pos += im_count * 16
    pos += 4  # legacy uint32 LegacySize (always 0, serialized unconditionally)
    num_vertices = struct.unpack_from("<I", data, pos)[0]; pos += 4
    rb_count = struct.unpack_from("<i", data, pos)[0]; pos += 4
    pos += rb_count * 2
    # RawPointIndices2
    rp_count = struct.unpack_from("<i", data, pos)[0]; pos += 4
    pos += rp_count * 4
    # RawSkeletalMeshBulkDataID (FString) + two bools (4 bytes each)
    id_len = struct.unpack_from("<i", data, pos)[0]; pos += 4 + max(0, id_len) + (2 * (-id_len) if id_len < 0 else 0)
    has_build_data = struct.unpack_from("<i", data, pos)[0]; pos += 4
    raw_empty = struct.unpack_from("<i", data, pos)[0]; pos += 4
    m2i_count = struct.unpack_from("<i", data, pos)[0]; pos += 4
    mesh_to_import = np.frombuffer(data, dtype="<i4", count=m2i_count, offset=pos).copy()
    pos += m2i_count * 4
    max_import_vertex = struct.unpack_from("<i", data, pos)[0]; pos += 4
    num_tex_coords = struct.unpack_from("<i", data, pos)[0]; pos += 4
    swp_count = struct.unpack_from("<i", data, pos)[0]; pos += 4
    if swp_count != 0:
        raise ValueError(f"unexpected skin weight profiles count {swp_count}")
    return {"tail_start": start, "index_count": index_count, "indices": indices,
            "active_bones": active_bones, "num_vertices": num_vertices,
            "max_import_vertex": max_import_vertex, "num_tex_coords": num_tex_coords,
            "raw_point_indices_count": rp_count, "end": pos,
            "has_build_data": has_build_data}


def read_bo_body_mesh(project_root: pathlib.Path) -> Dict[str, Any]:
    p = project_root / "Content/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/Body/SKM_MHC_Bo_Candidate_BodyMesh.uasset"
    data = p.read_bytes()
    pkg = parse_package(data)
    exp = next(e for e in pkg["exports"] if export_class_name(pkg, e) == "SkeletalMesh")
    props, end = export_props(data, pkg, exp)
    # Locate embedded FReferenceSkeleton: 342 raw bones followed by 342 poses.
    ref_pos = None
    for delta in range(0, 256):
        try:
            bones, pos = parse_ref_skeleton(data, pkg["names"], end + delta)
            if len(bones) == 342 and bones[0]["name"] == "root":
                ref_pos = end + delta
                break
        except Exception:
            pass
    if ref_pos is None:
        raise ValueError("body mesh embedded reference skeleton not found")
    skel_bones = read_bo_skeleton(project_root)
    if [b["name"] for b in bones] != skel_bones.names:
        raise ValueError("body mesh embedded skeleton differs from metahuman_base_skel")
    # The body mesh embedded RefSkeleton carries Bo's real bind pose (used by runtime
    # LeaderMesh->GetRefSkeleton()); metahuman_base_skel carries only names/generic rest.
    bind_sk = RefSkeleton()
    bind_sk.names = [b["name"] for b in bones]
    bind_sk.parent = [b["parent"] for b in bones]
    bind_sk.local_q = np.array([b["local_q"] for b in bones], np.float64)
    bind_sk.local_t = np.array([b["local_t"] for b in bones], np.float64)
    bind_sk.local_s = np.array([b["local_s"] for b in bones], np.float64)
    bind_sk.comp_q = np.array([b["comp_q"] for b in bones], np.float64)
    bind_sk.comp_t = np.array([b["comp_t"] for b in bones], np.float64)
    bind_sk.name_to_idx = {n: i for i, n in enumerate(bind_sk.names)}
    # FSkeletalMeshModel: strip(2), LOD count(4), then each LODModel.
    pos = pos  # after parse_ref_skeleton
    strip0 = struct.unpack_from("<H", data, pos)[0]; pos += 2
    lod_count = struct.unpack_from("<i", data, pos)[0]; pos += 4
    lods: List[BodyLOD] = []
    for li in range(lod_count):
        lod_strip = struct.unpack_from("<H", data, pos)[0]; pos += 2
        sec_count = struct.unpack_from("<i", data, pos)[0]; pos += 4
        sec_headers = []
        for _ in range(sec_count):
            hdr, pos = _parse_body_section(data, pos)
            sec_headers.append(hdr)
        if sec_count != 1:
            raise ValueError(f"LOD{li}: expected 1 section, got {sec_count}")
        hdr = sec_headers[0]
        tail = _parse_skeletal_mesh_lod_tail(data, pos)
        pos = tail["end"]
        verts, norms, uvs, cols, infl = _decode_soft_vertices(
            data, hdr["soft_off"], hdr["num_vertices"], hdr["bone_map"])
        tris = tail["indices"].reshape(-1, 3).astype(np.int32)
        if len(tris) != hdr["num_tris"]:
            raise ValueError(f"LOD{li}: tri count {len(tris)} != header {hdr['num_tris']}")
        if tris.max() >= hdr["num_vertices"] or tris.min() < 0:
            raise ValueError(f"LOD{li}: triangle index out of range")
        lods.append(BodyLOD(
            index=li, vertices=verts, normals=norms, uvs=uvs, colors=cols,
            bone_map=np.asarray(hdr["bone_map"], np.uint16), influences=infl,
            triangles=tris, section_offset=hdr["start"],
            max_bone_influences=hdr["max_bone_influences"]))
    return {"path": str(p), "package": pkg["pkg"], "lods": lods,
            "skeleton_bones": len(bones), "tail_end": pos,
            "asset_bytes": len(data), "bind_skeleton": bind_sk}


# --------------------------------------------------------------------------- wardrobe data
@dataclass
class WardrobeData:
    n: int
    nt: int
    joint_names: List[str]
    pos: np.ndarray        # (N,3) cm
    normal: np.ndarray     # (N,3)
    uv: np.ndarray         # (N,2)
    color: np.ndarray      # (N,4) uint8
    joints: np.ndarray     # (N,4) uint8 slot ids
    weights: np.ndarray    # (N,4) uint8 (sum 255)
    tris: np.ndarray       # (T,3) int32
    raw_vertex_bytes: bytes
    raw_index_bytes: bytes


def read_wardrobe_data(project_root: pathlib.Path, path: Optional[pathlib.Path] = None) -> WardrobeData:
    p = path or (project_root / "Source/ThreeBody/ThreeBodyBoWardrobeData.inl")
    txt = p.read_text(encoding="utf-8", errors="replace")

    def get_int(name: str) -> int:
        m = re.search(name + r"\s*=\s*(\d+)", txt)
        if not m:
            raise ValueError(f"missing {name}")
        return int(m.group(1))

    def find_b64(name: str) -> str:
        i = txt.find(name)
        if i < 0:
            raise ValueError(f"missing {name}")
        j = txt.find(";", i)
        return "".join(re.findall(r'"([^"]*)"', txt[i:j]))

    m = re.search(r"JointNames\s*\[[^\]]*\]\s*=\s*\{([^}]*)\}", txt, re.S)
    joint_names = re.findall(r'"([^"]+)"', m.group(1)) if m else []
    n = get_int("NumVerts")
    nt = get_int("NumTris")
    stride = get_int("VertexStride")
    slots = get_int("NumJointSlots")
    vb = base64.b64decode(find_b64("VertexDataB64"))
    ib = base64.b64decode(find_b64("IndexDataB64"))
    if stride != 26 or len(vb) != n * stride or len(ib) != nt * 6 or len(joint_names) != slots:
        raise ValueError("wardrobe data size mismatch")
    pos = np.empty((n, 3), np.float64)
    nrm = np.empty((n, 3), np.float64)
    uv = np.empty((n, 2), np.float64)
    col = np.empty((n, 4), np.uint8)
    js = np.empty((n, 4), np.uint8)
    ws = np.empty((n, 4), np.uint8)
    for i in range(n):
        o = i * 26
        x, y, z = struct.unpack_from(">hhh", vb, o)
        nx, ny, nz = struct.unpack_from(">bbb", vb, o + 6)
        u, v = struct.unpack_from(">HH", vb, o + 10)
        pos[i] = (x * 0.01, y * 0.01, z * 0.01)
        nrm[i] = (nx / 127.0, ny / 127.0, nz / 127.0)
        uv[i] = (u / 65535.0, v / 65535.0)
        col[i] = list(vb[o + 14:o + 18])
        js[i] = list(vb[o + 18:o + 22])
        ws[i] = list(vb[o + 22:o + 26])
    tris = np.frombuffer(ib, dtype=">u2").reshape(-1, 3).astype(np.int32)
    return WardrobeData(n=n, nt=nt, joint_names=joint_names, pos=pos, normal=nrm, uv=uv,
                        color=col, joints=js, weights=ws, tris=tris,
                        raw_vertex_bytes=vb, raw_index_bytes=ib)


# --------------------------------------------------------------------------- quaternion / matrix helpers (row-vector UE convention)
def _qnorm(q: Sequence[float]) -> Tuple[float, float, float, float]:
    n = math.sqrt(sum(float(x) * float(x) for x in q))
    if n <= 0.0:
        return 0.0, 0.0, 0.0, 1.0
    return tuple(float(x) / n for x in q)  # type: ignore


def _qmul(a: Sequence[float], b: Sequence[float]) -> Tuple[float, float, float, float]:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def _qrot(q: Sequence[float], v: Sequence[float]) -> Tuple[float, float, float]:
    x, y, z, w = q
    vx, vy, vz = v
    tx = 2.0 * (y * vz - z * vy)
    ty = 2.0 * (z * vx - x * vz)
    tz = 2.0 * (x * vy - y * vx)
    return (vx + w * tx + (y * tz - z * ty),
            vy + w * ty + (z * tx - x * tz),
            vz + w * tz + (x * ty - y * tx))


def quat_to_rotmat(q: Sequence[float]) -> np.ndarray:
    """xyzw quaternion -> 3x3 UE row-vector rotation matrix (p' = p @ Rrow).

    Matches FTransform::ToMatrixWithScale (TransformNonVectorized.h) without scale.
    """
    x, y, z, w = _qnorm(q)
    x2, y2, z2 = x + x, y + y, z + z
    xx, yy, zz = x * x2, y * y2, z * z2
    xy, xz, yz = x * y2, x * z2, y * z2
    wx, wy, wz = w * x2, w * y2, w * z2
    return np.array([
        [1.0 - (yy + zz), xy + wz, xz - wy],
        [xy - wz, 1.0 - (xx + zz), yz + wx],
        [xz + wy, yz - wx, 1.0 - (xx + yy)],
    ], np.float64)


def make_matrix(q: Sequence[float], t: Sequence[float], s: Sequence[float] = (1.0, 1.0, 1.0)) -> np.ndarray:
    """UE FTransform -> 4x4 row-vector matrix equivalent to FTransform::ToMatrixWithScale()."""
    Rrow = quat_to_rotmat(q)
    M = np.eye(4, dtype=np.float64)
    M[:3, :3] = Rrow * np.asarray(s, np.float64)[:, None]
    M[3, :3] = np.asarray(t, np.float64)
    return M


def make_ref_component_matrix(sk: RefSkeleton, bone: int) -> np.ndarray:
    return make_matrix(sk.comp_q[bone], sk.comp_t[bone], sk.local_s[bone])


def compute_rest_comp_matrices(sk: RefSkeleton) -> np.ndarray:
    """Recompute component matrices from local transforms with full 3D scale propagation."""
    n = len(sk.names)
    M = np.zeros((n, 4, 4), np.float64)
    for b in range(n):
        loc = make_matrix(sk.local_q[b], sk.local_t[b], sk.local_s[b])
        p = sk.parent[b]
        M[b] = loc if p < 0 or p >= n else loc @ M[p]
    return M


def build_pose_component_matrices(sk: RefSkeleton, captured: Dict[str, Any]) -> np.ndarray:
    """Build 342 component-space bone matrices from captured probe transforms.

    Real probe (probe_before.py / verify_bo_fit_v2.py) captured 22 main bones in RTS_COMPONENT
    (loc + rotXYZW + scale). Other bones are placed with their reference local transform under
    the reconstructed parent chain (they carry no robe weights in the tested regions).
    """
    n = len(sk.names)
    pose = np.zeros((n, 4, 4), np.float64)
    state = [0] * n  # 0=unvisited 1=visiting 2=done

    def resolve(b: int) -> np.ndarray:
        if state[b] == 2:
            return pose[b]
        if state[b] == 1:
            raise ValueError(f"cycle in skeleton at bone {b}")
        state[b] = 1
        name = sk.names[b]
        rec = captured.get(name)
        loc = make_matrix(sk.local_q[b], sk.local_t[b], sk.local_s[b])
        p = sk.parent[b]
        if rec is not None and "loc" in rec and "rotXYZW" in rec:
            rot = np.array(rec["rotXYZW"], np.float64)
            rot = rot / max(1e-12, np.linalg.norm(rot))
            tr = rec.get("scale", [1.0, 1.0, 1.0])
            pose[b] = make_matrix(rot, rec["loc"], tr)
        elif p < 0 or p >= n:
            pose[b] = make_matrix(sk.comp_q[b], sk.comp_t[b], sk.local_s[b])
        else:
            pose[b] = loc @ resolve(p)
        state[b] = 2
        return pose[b]

    for b in range(n):
        resolve(b)
    return pose


def deform_points(points: np.ndarray, bone_ids: np.ndarray, weights: np.ndarray,
                  inv_ref: np.ndarray, pose: np.ndarray) -> np.ndarray:
    """LBS deform points. bone_ids (N,K) index skeleton bones; weights (N,K) float sum 1.

    inv_ref[b] = inverse reference component matrix of bone b; pose[b] = current component matrix.
    UE row-vector convention: p' = sum_i w_i * (p * InvRef[b_i] * Pose[b_i]).
    """
    n = points.shape[0]
    out = np.zeros((n, 3), np.float64)
    for k in range(bone_ids.shape[1]):
        w = weights[:, k]
        nz = np.nonzero(w > 1e-8)[0]
        if len(nz) == 0:
            continue
        for b in np.unique(bone_ids[nz, k]):
            sel = nz[bone_ids[nz, k] == b]
            M = inv_ref[int(b)] @ pose[int(b)]
            out[sel] += (points[sel] @ M[:3, :3] + M[3, :3]) * w[sel, None]
    return out


def deform_normals(normals: np.ndarray, bone_ids: np.ndarray, weights: np.ndarray,
                   inv_ref: np.ndarray, pose: np.ndarray) -> np.ndarray:
    out = np.zeros_like(normals, np.float64)
    for k in range(bone_ids.shape[1]):
        w = weights[:, k]
        nz = np.nonzero(w > 1e-8)[0]
        if len(nz) == 0:
            continue
        for b in np.unique(bone_ids[nz, k]):
            sel = nz[bone_ids[nz, k] == b]
            M = inv_ref[int(b)] @ pose[int(b)]
            out[sel] += (normals[sel] @ M[:3, :3]) * w[sel, None]
    ln = np.linalg.norm(out, axis=1, keepdims=True)
    ln[ln < 1e-9] = 1.0
    return out / ln


# --------------------------------------------------------------------------- runtime pose samples
POSE_PHASES = ["spawn", "before_talk", "following_run_a", "following_run_b",
               "after_walk_moving", "after_walk_settled", "lookback_followers_hud"]


def load_captured_bo_poses(project_root: pathlib.Path) -> Dict[str, Dict[str, Any]]:
    p = project_root / "Saved/ResidentReview/bo_fit_20261222/final_run2_reentry_summary.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    out: Dict[str, Any] = {}
    for name, ph in d["phases"].items():
        st = ph.get("state", ph)
        bcs = st.get("boneComponentSpace")
        if isinstance(bcs, dict) and "pelvis" in bcs:
            out[name] = {
                "captured": bcs,
                "boLoc": st.get("boLoc"), "boRot": st.get("boRot"),
                "world": st.get("world"), "gameTime": st.get("gameTime"),
                "bodyForcedLod": st.get("bodyForcedLod"),
                "source": "final_run2_reentry_summary.json",
            }
    return out


def find_project_root(start: pathlib.Path) -> pathlib.Path:
    for p in [start] + list(start.parents):
        if (p / "ThreeBody.uproject").exists() and (p / "Source").exists():
            return p
    raise RuntimeError("project root not found")


if __name__ == "__main__":
    root = find_project_root(pathlib.Path(__file__).resolve().parent)
    sk = read_bo_skeleton(root)
    print("skeleton bones", len(sk.names), "first", sk.names[:6])
    body = read_bo_body_mesh(root)
    for lod in body["lods"]:
        print("LOD", lod.index, "verts", len(lod.vertices), "tris", len(lod.triangles),
              "bbox", lod.vertices.min(0).round(2).tolist(), lod.vertices.max(0).round(2).tolist(),
              "maxInfl", max(len(x) for x in lod.influences))
    wd = read_wardrobe_data(root)
    print("wardrobe", wd.n, wd.nt, "slots", len(wd.joint_names), "bbox", wd.pos.min(0).round(2).tolist(), wd.pos.max(0).round(2).tolist())
    poses = load_captured_bo_poses(root)
    print("poses", list(poses.keys()))
