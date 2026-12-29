#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline, read-only extractor for the already-owned Chinese Ancient Guard (SK_Guard.uasset).

No Unreal Editor / MCP / network.  Parses UE 5.9 (package ue5=1017) skeletal-mesh
LOD0 sections (soft skin vertices + global index buffer) from the installed
/Game/Guard package and returns numpy arrays.  The package format notes are
adapted from Stage/Characters/BoGarmentFit/Tools/BoGarmentFit/bo_asset_reader.py (same
project, read-only reference); this file only reads the original asset.
"""
from __future__ import annotations

import pathlib
import struct
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

import numpy as np

PACKAGE_FILE_TAG = 0x9E2A83C1
SOFT_VERTEX_BYTES = 136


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
    if legacy != -4:
        r.i32()
    ue4 = r.i32()
    ue5 = r.i32()
    r.i32()  # LicenseeUE
    if ue5 < 1012:
        raise ValueError("package too old")
    r.raw(20 if ue5 >= 1016 else 16)
    r.i32()  # TotalHeaderSize
    cv_count = r.i32()
    r.raw(cv_count * 20)
    pkg_name = r.fstr()
    r.u32()
    name_count = r.i32()
    name_off = r.i32()
    if ue5 >= 1008:
        r.i32(); r.i32()
    r.fstr(); r.i32(); r.i32()
    exp_count = r.i32(); exp_off = r.i32()
    imp_count = r.i32(); imp_off = r.i32()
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

    imports = []
    ir = Reader(data, imp_off)
    for _ in range(imp_count):
        cp = fname(ir); cn = fname(ir); outer = ir.i32()
        on = fname(ir); pn = fname(ir)
        opt = ir.i32() if ue5 >= 1003 else 0
        imports.append({"class_package": cp, "class_name": cn, "outer": outer,
                        "name": on, "package": pn, "optional": opt})
    exports = []
    er = Reader(data, exp_off)
    for _ in range(exp_count):
        rec = er.p
        ci = er.i32(); si = er.i32(); ti = er.i32(); oi = er.i32()
        on = fname(er)
        flags = er.u32()
        ssize = struct.unpack_from("<q", data, er.p)[0]
        soff = struct.unpack_from("<q", data, er.p + 8)[0]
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


def _fname_at(data: bytes, pos: int, names: List[str]) -> Tuple[str, int, int]:
    idx, num = struct.unpack_from("<ii", data, pos)
    base = names[idx] if 0 <= idx < len(names) else f"<bad:{idx}>"
    return (base if num == 0 else f"{base}#{num}"), idx, num


def read_props(data: bytes, names: List[str], pos: int, end: int):
    r = Reader(data, pos)
    props = []
    while r.p + 8 <= end:
        start = r.p
        nm = _fname_at(data, r.p, names)[0]
        r.p += 8
        if nm == "None" or nm.startswith("None#"):
            return props, r.p
        nodes = []
        remaining = 1
        while remaining > 0:
            tn = _fname_at(data, r.p, names)[0]
            r.p += 8
            ic = r.i32()
            nodes.append((tn, ic))
            remaining += ic - 1
            if len(nodes) > 32:
                raise ValueError("property nesting too deep")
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
            raise ValueError(f"bad property {nm} size {size}")
        vs = r.p
        val = r.raw(size)
        props.append({"name": nm, "types": [n[0] for n in nodes], "size": size,
                      "flags": flags, "vstart": vs, "value": val})
        if r.p <= start:
            raise ValueError("property reader stalled")
    raise ValueError("property block has no None terminator")


def export_props(data: bytes, pkg: Dict[str, Any], exp: Dict[str, Any]):
    for delta in (1, 0, 2, 3, 4):
        try:
            props, end = read_props(data, pkg["names"], exp["offset"] + delta,
                                    exp["offset"] + exp["size"])
            if props or delta == 0:
                return props, end
        except Exception:
            continue
    raise ValueError(f"failed to read props of {exp['name']}")


def _qnorm(q):
    n = sum(float(x) * float(x) for x in q) ** 0.5
    if n <= 0:
        return (0.0, 0.0, 0.0, 1.0)
    return tuple(float(x) / n for x in q)


def _qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def _qrot(q, v):
    x, y, z, w = q
    vx, vy, vz = v
    tx = 2.0 * (y * vz - z * vy)
    ty = 2.0 * (z * vx - x * vz)
    tz = 2.0 * (x * vy - y * vx)
    return (vx + w * tx + (y * tz - z * ty),
            vy + w * ty + (z * tx - x * tz),
            vz + w * tz + (x * ty - y * tx))


def parse_ref_skeleton(data: bytes, names: List[str], pos: int):
    n = struct.unpack_from("<i", data, pos)[0]
    pos += 4
    raw_bones = []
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
        raise ValueError("ref skeleton pose count mismatch")
    poses = []
    for _ in range(n):
        vals = struct.unpack_from("<10d", data, pos)
        pos += 80
        poses.append({"q": list(vals[0:4]), "t": list(vals[4:7]), "s": list(vals[7:10])})
    map_count = struct.unpack_from("<i", data, pos)[0]
    pos += 4
    if map_count != n:
        raise ValueError("ref skeleton map count mismatch")
    pos += map_count * 12
    bones = []
    comp_q = []
    comp_t = []
    for i, (name, parent) in enumerate(raw_bones):
        q = _qnorm(poses[i]["q"])
        t = tuple(float(x) for x in poses[i]["t"])
        s = tuple(float(x) for x in poses[i]["s"])
        if parent < 0:
            cq, ct = q, t
        else:
            pq, pt = comp_q[parent], comp_t[parent]
            rt = _qrot(pq, t)
            cq = _qnorm(_qmul(pq, q))
            ct = (pt[0] + rt[0], pt[1] + rt[1], pt[2] + rt[2])
        comp_q.append(cq); comp_t.append(ct)
        bones.append({"index": i, "name": name, "parent": parent,
                      "local_q": q, "local_t": t, "local_s": s,
                      "comp_q": cq, "comp_t": ct})
    return bones, pos


@dataclass
class GuardSection:
    material_index: int
    base_index: int
    num_triangles: int
    base_vertex: int
    num_vertices: int
    positions: np.ndarray   # (N,3) UE cm (X left, Y front, Z up)
    normals: np.ndarray     # (N,3)
    uvs: np.ndarray         # (N,2)
    colors: np.ndarray      # (N,4) uint8
    triangles: np.ndarray   # (T,3) local indices


def load_guard(project_root: pathlib.Path):
    mesh_path = project_root / "Content/Guard/Characters/Guard/SK_Guard.uasset"
    skel_path = project_root / "Content/Guard/Characters/Guard/SKEL_Guard.uasset"
    data = mesh_path.read_bytes()
    pkg = parse_package(data)
    exp = next(e for e in pkg["exports"] if e["name"] == "SK_Guard")
    props, end = export_props(data, pkg, exp)
    # Locate embedded 152-bone reference skeleton (fixed scan range for UE5.17).
    ref_pos = None
    for delta in range(0, 2048):
        try:
            bones, pos = parse_ref_skeleton(data, pkg["names"], end + delta)
            if len(bones) == 152 and bones[0]["name"] == "root":
                ref_pos = end + delta
                break
        except Exception:
            pass
    if ref_pos is None:
        raise ValueError("SK_Guard reference skeleton not found")
    # Scan section headers: strip=0, material 0..5, bytes 12..24 pattern.
    sections: List[Dict[str, int]] = []
    for mat in range(6):
        needle = struct.pack("<HH", 0, mat)
        st = ref_pos
        while True:
            k = data.find(needle, st)
            if k < 0:
                break
            if (k > ref_pos and k + 40 < len(data) and data[k + 12:k + 16] == b"\0\0\0\0"
                    and data[k + 16] in (0, 1, 2, 3)
                    and struct.unpack_from("<i", data, k + 17)[0] == 1
                    and struct.unpack_from("<i", data, k + 21)[0] == 1):
                base_idx, num_tris = struct.unpack_from("<II", data, k + 4)
                base_v, num_v = struct.unpack_from("<ii", data, k + 25)
                xyz = struct.unpack_from("<3f", data, k + 33)
                if (0 < num_tris < 400000 and 0 < num_v < 100000
                        and all(abs(v) < 500 for v in xyz) and any(abs(v) > 1e-3 for v in xyz)):
                    sections.append({"start": k, "mat": mat, "base_index": base_idx,
                                     "num_tris": num_tris, "base_vertex": base_v,
                                     "num_vertices": num_v})
            st = k + 1
    sections.sort(key=lambda s: s["start"])
    if len(sections) != 6:
        raise ValueError(f"expected 6 SK_Guard sections, found {len(sections)}")
    # Global index buffer: total indices at the end of LODModel; locate by scanning
    # for total index count then verifying values are valid global vertex ids.
    total_idx = sum(s["num_tris"] * 3 for s in sections)
    total_verts = sum(s["num_vertices"] for s in sections)
    ib_pos = None
    st = 0
    needle = struct.pack("<i", total_idx)
    while True:
        k = data.find(needle, st)
        if k < 0:
            break
        if k + 4 + total_idx * 4 <= len(data):
            arr = np.frombuffer(data, dtype="<u4", count=min(total_idx, 1024), offset=k + 4)
            if arr.max() < total_verts and arr.min() >= 0:
                full = np.frombuffer(data, dtype="<u4", count=total_idx, offset=k + 4)
                if int(full.max()) < total_verts:
                    ib_pos = k + 4
                    break
        st = k + 1
    if ib_pos is None:
        raise ValueError("SK_Guard index buffer not found")
    ib = np.frombuffer(data, dtype="<u4", count=total_idx, offset=ib_pos).astype(np.int64)
    out: List[GuardSection] = []
    for s in sections:
        s0 = s["start"]
        nv, nt = s["num_vertices"], s["num_tris"]
        raw = np.frombuffer(data, dtype=np.uint8, count=nv * SOFT_VERTEX_BYTES, offset=s0 + 33).reshape(nv, SOFT_VERTEX_BYTES)
        pos3 = raw[:, 0:12].copy().view("<f4").reshape(nv, 3).astype(np.float64)
        nrm = raw[:, 36:48].copy().view("<f4").reshape(nv, 3).astype(np.float64)
        uv = raw[:, 52:60].copy().view("<f4").reshape(nv, 2).astype(np.float64)
        col = raw[:, 84:88].copy()
        tri = ib[s["base_index"]:s["base_index"] + 3 * nt].reshape(-1, 3) - s["base_vertex"]
        if tri.min() < 0 or tri.max() >= nv:
            raise ValueError(f"section {s['mat']} index out of range")
        out.append(GuardSection(s["mat"], s["base_index"], nt, s["base_vertex"], nv,
                                pos3, nrm, uv, col, tri.astype(np.int32)))
    # Skeleton (read-only reference)
    sd = skel_path.read_bytes()
    spkg = parse_package(sd)
    sexp = next(e for e in spkg["exports"] if export_class_name(spkg, e) == "Skeleton")
    _, send = export_props(sd, spkg, sexp)
    skel_bones = None
    for delta in range(0, 128):
        try:
            bones2, _ = parse_ref_skeleton(sd, spkg["names"], send + delta)
            if len(bones2) == 152 and bones2[0]["name"] == "root":
                skel_bones = bones2
                break
        except Exception:
            pass
    return {"sections": out, "skeleton": skel_bones, "index_buffer_offset": ib_pos,
            "total_vertices": total_verts, "total_indices": total_idx,
            "source": str(mesh_path), "source_bytes": len(data),
            "package_ue5": pkg["ue5"], "embedded_skeleton": bones}
