#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only UE5.9 asset evidence extractor for SkirtAudit (traveler = SK_Guard).

Pure Python (stdlib only), no Unreal Editor / MCP / compilation / writes to the project.
Parses only the real Guard assets needed to diagnose the traveler outer-skirt / leg
penetration and to validate the cloth-enabled configuration fix:

  * SK_Guard.uasset:
      - material slot order (MI_Guard_Skirt first)
      - reference skeleton (152 bones) + rest component-space transforms (FK)
      - editor LOD model (6 sections, soft vertices, 12-influence skin weights,
        section 0 cloth mapping binding to Wuxia_Clothing GUID / LOD 0)
      - embedded Wuxia_Clothing (ClothingAssetCommon):
          physics asset ref, cloth config refs, LodMap, UsedBones, reference bone,
          physical mesh (2352 verts / 4400 tris), weight maps (MaxDistance 0..100),
          per-vertex bone weights, LOD flags, tethers
      - embedded ChaosClothConfig / ChaosClothSharedSimConfig overrides + effective values
  * PHYS_Guard.uasset:
      - 22 SkeletalBodySetup bodies / 23 collision shapes (capsules, boxes)
      - rest component-space capsule endpoints for leg/pelvis colliders
  * rest-pose clearance & skin-weight statistics used by the offline evidence report.

The asset was saved by UE 5.9 (package file version UE5=1017) with the project's custom
version set: section wireframe fields and LOD wireframe index buffer are not serialized;
soft vertices are 136 bytes each; FName bone variants use the canonical "_N" suffix
(e.g. skirt_54, front_l_2).
"""
from __future__ import annotations

import hashlib
import json
import math
import pathlib
import struct
import sys
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

PACKAGE_FILE_TAG = 0x9E2A83C1

# EWeightMapTargetCommon (ClothingSystemRuntimeCommon/Public/PointWeightMap.h)
WEIGHT_MAP_TARGETS = {
    0: "None",
    1: "MaxDistance",
    2: "BackstopDistance",
    3: "BackstopRadius",
    4: "AnimDriveStiffness",
    5: "AnimDriveDamping_DEPRECATED",
    202: "TetherEndsMask",
}

CLOTH_CONFIG_DEFAULTS: Dict[str, Any] = {
    "MassMode": "Density",
    "UniformMass": 0.00015,
    "TotalMass": 0.5,
    "Density": 0.35,
    "MinPerParticleMass": 0.0001,
    "EdgeStiffnessWeighted": {"Low": 1.0, "High": 1.0},
    "BendingStiffnessWeighted": {"Low": 1.0, "High": 1.0},
    "bUseBendingElements": False,
    "BucklingRatio": 0.0,
    "BucklingStiffnessWeighted": {"Low": 1.0, "High": 1.0},
    "FlatnessRatio": {"Low": 0.0, "High": 1.0},
    "AreaStiffnessWeighted": {"Low": 1.0, "High": 1.0},
    "VolumeStiffness": 0.0,
    "TetherStiffness": {"Low": 1.0, "High": 1.0},
    "TetherScale": {"Low": 1.0, "High": 1.0},
    "bUseGeodesicDistance": True,
    "ShapeTargetStiffness": 0.0,
    "CollisionThickness": 1.0,
    "FrictionCoefficient": 0.8,
    "bUseCCD": False,
    "bUseSelfCollisions": False,
    "SelfCollisionThickness": 2.0,
    "SelfCollisionFriction": 0.0,
    "bUseSelfIntersections": False,
    "bUseSelfCollisionSpheres": False,
    "SelfCollisionSphereRadius": 0.5,
    "SelfCollisionSphereStiffness": 1.0,
    "SelfCollisionSphereRadiusCullMultiplier": 1.0,
    "bUseLegacyBackstop": False,
    "DampingCoefficient": 0.01,
    "LocalDampingCoefficient": 0.0,
    "bUsePointBasedWindModel": False,
    "Drag": {"Low": 0.035, "High": 1.0},
    "bEnableOuterDrag": False,
    "OuterDrag": {"Low": 0.035, "High": 1.0},
    "Lift": {"Low": 0.035, "High": 1.0},
    "bEnableOuterLift": False,
    "bUseGravityOverride": False,
    "GravityScale": 1.0,
    "Pressure": {"Low": 0.0, "High": 1.0},
    "AnimDriveStiffness": {"Low": 0.0, "High": 1.0},
    "AnimDriveDamping": {"Low": 0.0, "High": 1.0},
    "VelocityScaleSpace": "ReferenceBoneSpace",
    "LinearVelocityScale": [0.75, 0.75, 0.75],
    "AngularVelocityScale": 0.75,
    "FictitiousAngularScale": 1.0,
    "bUseTetrahedralConstraints": False,
    "bUseThinShellVolumeConstraints": False,
    "bUseContinuousCollisionDetection": False,
}

SHARED_CONFIG_DEFAULTS: Dict[str, Any] = {
    "IterationCount": 1,
    "MaxIterationCount": 10,
    "SubdivisionCount": 1,
    "bUseLocalSpaceSimulation": True,
    "bUseXPBDConstraints": False,
}


# --------------------------------------------------------------------------- primitives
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
            if self.p + n > len(self.d):
                raise ValueError("fstr out of range")
            s = self.d[self.p:self.p + n - 1].decode("latin1")
            self.p += n
            return s
        n = -n
        s = self.d[self.p:self.p + 2 * (n - 1)].decode("utf-16le", errors="replace")
        self.p += 2 * n
        return s


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fname_at(data: bytes, pos: int, names: Sequence[str]) -> Tuple[str, int, int]:
    idx, num = struct.unpack_from("<ii", data, pos)
    base = names[idx] if 0 <= idx < len(names) else f"<bad:{idx}>"
    name = base if num == 0 else f"{base}_{num}"
    return name, idx, num


def fname_str(names: Sequence[str], idx: int, num: int = 0) -> str:
    base = names[idx] if 0 <= idx < len(names) else f"<bad:{idx}>"
    return base if num == 0 else f"{base}_{num}"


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
        nr.raw(4)  # hashes

    imports: List[Dict[str, Any]] = []
    ir = Reader(data, imp_off)
    for _ in range(imp_count):
        cp, _, _ = fname_at(data, ir.p, names); ir.p += 8
        cn, _, _ = fname_at(data, ir.p, names); ir.p += 8
        outer = ir.i32()
        on, _, _ = fname_at(data, ir.p, names); ir.p += 8
        pn, _, _ = fname_at(data, ir.p, names); ir.p += 8
        opt = ir.i32() if ue5 >= 1003 else 0
        imports.append({"class_package": cp, "class_name": cn, "outer": outer,
                        "name": on, "package": pn, "optional": opt})

    exports: List[Dict[str, Any]] = []
    er = Reader(data, exp_off)
    for _ in range(exp_count):
        rec = er.p
        ci = er.i32(); si = er.i32(); ti = er.i32(); oi = er.i32()
        on, _, _ = fname_at(data, er.p, names); er.p += 8
        flags = er.u32()
        ssize = er.i64(); soff = er.i64()
        er.p = rec + 112
        exports.append({"class": ci, "super": si, "template": ti, "outer": oi,
                        "name": on, "flags": flags, "size": ssize, "offset": soff})
    return {"pkg": pkg_name, "ue4": ue4, "ue5": ue5, "names": names,
            "imports": imports, "exports": exports, "data": data}


def export_class(pkg: Dict[str, Any], exp: Dict[str, Any]) -> str:
    ci = exp["class"]
    if ci < 0:
        return pkg["imports"][-ci - 1]["name"]
    return f"<export:{ci}>"


def ref_name(pkg: Dict[str, Any], pkgidx: int) -> str:
    if pkgidx < 0:
        im = pkg["imports"][-pkgidx - 1]
        return str(im["name"])
    if pkgidx > 0 and pkgidx - 1 < len(pkg["exports"]):
        return str(pkg["exports"][pkgidx - 1]["name"])
    return f"<none:{pkgidx}>"


def read_props_full(data: bytes, names: Sequence[str], pos: int, end: int) -> Tuple[List[Dict[str, Any]], int]:
    """Read tagged properties, keeping ArrayIndex and the bool value flag (0x10)."""
    r = Reader(data, pos)
    props: List[Dict[str, Any]] = []
    while r.p + 8 <= end:
        start = r.p
        nm = fname_str(names, *struct.unpack_from("<ii", data, r.p))
        if nm == "None" or nm.startswith("None_"):
            r.p += 8
            return props, r.p
        r.p += 8
        nodes: List[Tuple[str, int]] = []
        remaining = 1
        while remaining > 0:
            tn = fname_str(names, *struct.unpack_from("<ii", data, r.p))
            r.p += 8
            ic = r.i32()
            nodes.append((tn, ic))
            remaining += ic - 1
            if len(nodes) > 32:
                raise ValueError(f"bad property type chain at {start}")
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
            raise ValueError(f"property {nm} size {size} out of range at {r.p}")
        vs = r.p
        val = r.raw(size)
        props.append({"name": nm, "types": [n[0] for n in nodes],
                      "struct_type": nodes[1][0] if len(nodes) > 1 else "",
                      "size": size, "flags": flags, "array_index": array_index,
                      "vstart": vs, "value": val, "bool": bool(flags & 0x10)})
    return props, r.p


def props_of(pkg: Dict[str, Any], exp: Dict[str, Any], start_delta: int = 1) -> Tuple[List[Dict[str, Any]], int]:
    return read_props_full(pkg["data"], pkg["names"], exp["offset"] + start_delta,
                           exp["offset"] + exp["size"])


def find_prop(props: Sequence[Dict[str, Any]], name: str) -> Optional[Dict[str, Any]]:
    for p in props:
        if p["name"] == name:
            return p
    return None


# --------------------------------------------------------------------------- math
def qnorm(q: Sequence[float]) -> Tuple[float, float, float, float]:
    n = math.sqrt(sum(float(x) * float(x) for x in q))
    if n <= 0.0:
        return (0.0, 0.0, 0.0, 1.0)
    return (float(q[0]) / n, float(q[1]) / n, float(q[2]) / n, float(q[3]) / n)


def qmul(a: Sequence[float], b: Sequence[float]) -> Tuple[float, float, float, float]:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def qrot(q: Sequence[float], v: Sequence[float]) -> Tuple[float, float, float]:
    x, y, z, w = q
    vx, vy, vz = v
    tx = 2.0 * (y * vz - z * vy)
    ty = 2.0 * (z * vx - x * vz)
    tz = 2.0 * (x * vy - y * vx)
    return (vx + w * tx + (y * tz - z * ty),
            vy + w * ty + (z * tx - x * tz),
            vz + w * tz + (x * ty - y * tx))


def qconj(q: Sequence[float]) -> Tuple[float, float, float, float]:
    return (-q[0], -q[1], -q[2], q[3])


def rotator_quat(pitch: float, yaw: float, roll: float) -> Tuple[float, float, float, float]:
    """UE FRotator(Pitch, Yaw, Roll) -> FQuat: Rz(yaw) * Ry(pitch) * Rx(roll)."""
    p = math.radians(pitch) * 0.5
    y = math.radians(yaw) * 0.5
    r = math.radians(roll) * 0.5
    qx = (math.sin(r), 0.0, 0.0, math.cos(r))
    qy = (0.0, math.sin(p), 0.0, math.cos(p))
    qz = (0.0, 0.0, math.sin(y), math.cos(y))
    return qnorm(qmul(qz, qmul(qy, qx)))


def transform_point(q: Sequence[float], t: Sequence[float], p: Sequence[float]) -> Tuple[float, float, float]:
    r = qrot(q, p)
    return (t[0] + r[0], t[1] + r[1], t[2] + r[2])


def segment_point_distance(p: Sequence[float], a: Sequence[float], b: Sequence[float]) -> float:
    ax, ay, az = a
    bx, by, bz = b
    px, py, pz = p
    dx, dy, dz = bx - ax, by - ay, bz - az
    l2 = dx * dx + dy * dy + dz * dz
    if l2 <= 1e-12:
        return math.sqrt((px - ax) ** 2 + (py - ay) ** 2 + (pz - az) ** 2)
    t = ((px - ax) * dx + (py - ay) * dy + (pz - az) * dz) / l2
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    qx, qy, qz = ax + dx * t, ay + dy * t, az + dz * t
    return math.sqrt((px - qx) ** 2 + (py - qy) ** 2 + (pz - qz) ** 2)


def capsule_signed_distance(p: Sequence[float], capsule: Dict[str, Any]) -> float:
    """Signed distance to capsule surface: negative = inside, positive = outside."""
    d = segment_point_distance(p, capsule["a"], capsule["b"])
    return d - float(capsule["radius"])


def min_leg_signed_distance(p: Sequence[float], leg_capsules: Sequence[Dict[str, Any]]) -> float:
    return min(capsule_signed_distance(p, c) for c in leg_capsules)


def bone_group(bone_name: str) -> str:
    n = bone_name
    for prefix in ("skirt", "front", "thigh", "calf", "foot", "ball", "pelvis", "spine", "weapon"):
        if n.startswith(prefix):
            return "foot" if prefix in ("foot", "ball") else prefix
    return "other"


# --------------------------------------------------------------------------- SK_Guard parsing
def parse_skeleton(data: bytes, names: Sequence[str], pos: int) -> Tuple[List[Dict[str, Any]], int]:
    n = struct.unpack_from("<i", data, pos)[0]
    pos += 4
    raw_bones: List[Tuple[str, int]] = []
    for _ in range(n):
        name, _, _ = fname_at(data, pos, names)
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
    comp: List[Tuple[Tuple[float, float, float, float], Tuple[float, float, float]]] = []
    for i, (name, parent) in enumerate(raw_bones):
        q = qnorm(poses[i]["q"])
        t = tuple(float(x) for x in poses[i]["t"])
        if parent < 0:
            cq, ct = q, t
        else:
            pq, pt = comp[parent]
            rt = qrot(pq, t)
            cq = qnorm(qmul(pq, q))
            ct = (pt[0] + rt[0], pt[1] + rt[1], pt[2] + rt[2])
        comp.append((cq, ct))
        bones.append({
            "index": i,
            "name": name,
            "parent": parent,
            "parent_name": raw_bones[parent][0] if parent >= 0 else None,
            "rest_local": poses[i],
            "rest_component": {"q": list(cq), "t": list(ct)},
        })
    return bones, pos


def parse_materials(data: bytes, names: Sequence[str], pkg: Dict[str, Any],
                    tagged_end: int) -> Tuple[List[Dict[str, Any]], int]:
    skirt_imp = None
    for i, im in enumerate(pkg["imports"]):
        if im["name"] == "MI_Guard_Skirt":
            skirt_imp = i
            break
    if skirt_imp is None:
        raise ValueError("MI_Guard_Skirt import not found")
    want = (6, -(skirt_imp + 1))
    mpos = -1
    for off in range(tagged_end, min(len(data) - 8, tagged_end + 1024), 2):
        if struct.unpack_from("<ii", data, off) == want:
            mpos = off
            break
    if mpos < 0:
        raise ValueError("SK_Guard materials array (count=6, MI_Guard_Skirt) not found")
    mats: List[Dict[str, Any]] = []
    p = mpos + 4
    for i in range(6):
        mi = struct.unpack_from("<i", data, p)[0]
        slot, _, _ = fname_at(data, p + 4, names)
        mat_name = ref_name(pkg, mi)
        mats.append({"index": i, "material": mat_name, "slot_name": slot})
        p += 52
    return mats, p


def parse_sk_guard(path: pathlib.Path, geometry_sections: Sequence[int] = (0, 1, 2)) -> Dict[str, Any]:
    data = path.read_bytes()
    pkg = parse_package(data)
    names = pkg["names"]
    if pkg["ue5"] != 1017:
        # parser targets the project's UE 5.9 packages; still attempt parse with warning field
        pass
    sk_exp = next((e for e in pkg["exports"] if e["name"] == "SK_Guard" and export_class(pkg, e) == "SkeletalMesh"), None)
    if sk_exp is None:
        raise ValueError("SK_Guard SkeletalMesh export not found")
    sk_props, tagged_end = props_of(pkg, sk_exp)
    materials, mat_end = parse_materials(data, names, pkg, tagged_end)

    # Local bounds start at tagged_end+6 (2-byte model strip + 4-byte native prefix), 56 bytes
    # (TBoxSphereBounds<double,double>), then materials array.  RefSkeleton follows materials.
    pos = mat_end
    bones, pos = parse_skeleton(data, names, pos)

    # FSkeletalMeshModel: strip flags (2) + LODModels count + LOD strip flags (2) + Sections count
    pos += 2
    lod_count = struct.unpack_from("<i", data, pos)[0]
    pos += 4
    if lod_count != 1:
        raise ValueError(f"expected 1 LOD model, got {lod_count}")
    pos += 2  # LODModel strip flags
    section_count = struct.unpack_from("<i", data, pos)[0]
    pos += 4
    sections: List[Dict[str, Any]] = []
    for si in range(section_count):
        pos += 2  # FSkelMeshSection FStripDataFlags
        mat_idx = struct.unpack_from("<H", data, pos)[0]
        pos += 2
        base_index, num_tris = struct.unpack_from("<II", data, pos)
        pos += 8
        b_recompute_tangent = struct.unpack_from("<i", data, pos)[0] != 0
        pos += 4
        vertex_mask = data[pos]
        pos += 1
        b_cast_shadow = struct.unpack_from("<i", data, pos)[0] != 0
        pos += 4
        b_visible_raytracing = struct.unpack_from("<i", data, pos)[0] != 0
        pos += 4
        base_vertex = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        num_vertices = struct.unpack_from("<i", data, pos)[0]
        pos += 4
        if not (0 <= num_vertices < 500000):
            raise ValueError(f"section {si}: invalid vertex count {num_vertices}")
        soft_vertices_offset = pos
        pos += num_vertices * 136
        b_use16 = struct.unpack_from("<i", data, pos)[0] != 0
        pos += 4
        nb = struct.unpack_from("<i", data, pos)[0]
        pos += 4
        if not (0 <= nb < 1000):
            raise ValueError(f"section {si}: invalid bone map length {nb}")
        bone_map = list(struct.unpack_from("<" + "H" * nb, data, pos)) if nb else []
        pos += nb * 2
        num_vertices_dup, max_bone_influences = struct.unpack_from("<ii", data, pos)
        pos += 8
        if num_vertices_dup != num_vertices:
            raise ValueError(f"section {si}: NumVertices mismatch {num_vertices_dup} != {num_vertices}")
        n_lod_maps = struct.unpack_from("<i", data, pos)[0]
        pos += 4
        mapping_counts: List[int] = []
        for _ in range(n_lod_maps):
            nm = struct.unpack_from("<i", data, pos)[0]
            pos += 4
            if not (0 <= nm < 10_000_000):
                raise ValueError(f"section {si}: invalid cloth mapping count {nm}")
            mapping_counts.append(nm)
            pos += nm * 64  # FMeshToMeshVertData
        corr_cloth_asset_index = struct.unpack_from("<h", data, pos)[0]
        pos += 2
        asset_guid = data[pos:pos + 16].hex()
        pos += 16
        asset_lod_index = struct.unpack_from("<i", data, pos)[0]
        pos += 4
        n_overlap = struct.unpack_from("<i", data, pos)[0]
        pos += 4
        overlap_pairs = 0
        for _ in range(n_overlap):
            _k, narr = struct.unpack_from("<ii", data, pos)
            pos += 8 + narr * 4
            overlap_pairs += narr
        b_disabled = struct.unpack_from("<i", data, pos)[0] != 0
        pos += 4
        generate_upto, orig_sec, chunk_parent = struct.unpack_from("<iii", data, pos)
        pos += 12
        mat = materials[mat_idx] if mat_idx < len(materials) else {"material": "?", "slot_name": "?"}
        bone_map_names = [bones[b]["name"] if 0 <= b < len(bones) else f"<bad:{b}>" for b in bone_map]
        sections.append({
            "index": si,
            "material_index": mat_idx,
            "material": mat["material"],
            "slot_name": mat["slot_name"],
            "base_index": base_index,
            "num_triangles": num_tris,
            "base_vertex_index": base_vertex,
            "num_vertices": num_vertices,
            "soft_vertices_offset": soft_vertices_offset,
            "use_16bit_bone_index": b_use16,
            "bone_map_length": nb,
            "bone_map": bone_map,
            "bone_map_names": bone_map_names,
            "max_bone_influences": max_bone_influences,
            "cloth_mapping_lods": mapping_counts,
            "correspond_cloth_asset_index": corr_cloth_asset_index,
            "clothing_asset_guid": asset_guid,
            "clothing_asset_lod_index": asset_lod_index,
            "overlapping_map_entries": n_overlap,
            "overlapping_vertex_links": overlap_pairs,
            "disabled": b_disabled,
            "generate_up_to_lod_index": generate_upto,
            "original_data_section_index": orig_sec,
            "chunked_parent_section_index": chunk_parent,
            "recompute_tangent": b_recompute_tangent,
            "recompute_tangent_mask": vertex_mask,
            "cast_shadow": b_cast_shadow,
            "visible_in_ray_tracing": b_visible_raytracing,
        })

    # UserSectionsData TMap<int32, FSkelMeshSourceSectionUserData> (2-byte strip flags each)
    user_count = struct.unpack_from("<i", data, pos)[0]
    pos += 4
    for _ in range(user_count):
        pos += 4  # key
        pos += 2 + 4 + 1 + 4 + 4 + 4 + 4 + 2 + 20
    index_buffer_count = struct.unpack_from("<i", data, pos)[0]
    pos += 4
    if index_buffer_count != sum(s["num_triangles"] for s in sections) * 3:
        raise ValueError(f"index buffer count {index_buffer_count} != sum(tris)*3")
    indices = struct.unpack_from("<" + "I" * index_buffer_count, data, pos) if index_buffer_count else ()
    pos += index_buffer_count * 4
    active_bone_count = struct.unpack_from("<i", data, pos)[0]
    pos += 4
    active_bones = list(struct.unpack_from("<" + "H" * active_bone_count, data, pos)) if active_bone_count else []
    total_vertices = sum(s["num_vertices"] for s in sections)
    if indices and max(indices) >= total_vertices:
        raise ValueError("index buffer references vertex beyond total section vertices")

    geometry: Dict[int, Dict[str, Any]] = {}
    for target_si in geometry_sections:
        if not (0 <= target_si < len(sections)):
            continue
        s = sections[target_si]
        verts: List[Tuple[float, float, float]] = []
        weights: List[List[Tuple[int, float]]] = []
        base = s["soft_vertices_offset"]
        bone_map = s["bone_map"]
        for vi in range(s["num_vertices"]):
            p = base + vi * 136
            x, y, z = struct.unpack_from("<3f", data, p)
            verts.append((x, y, z))
            local_bones = struct.unpack_from("<12H", data, p + 88)
            raw_weights = struct.unpack_from("<12H", data, p + 112)
            infl: List[Tuple[int, float]] = []
            for lb, rw in zip(local_bones, raw_weights):
                if rw == 0 or lb >= len(bone_map):
                    continue
                infl.append((int(bone_map[lb]), rw / 65535.0))
            weights.append(infl)
        geometry[target_si] = {"vertices": verts, "weights": weights}

    # ---- embedded Wuxia_Clothing (ClothingAssetCommon) ----
    cloth_exp = next((e for e in pkg["exports"] if export_class(pkg, e) == "ClothingAssetCommon"), None)
    if cloth_exp is None:
        raise ValueError("embedded ClothingAssetCommon export not found")
    cprops, _ = props_of(pkg, cloth_exp)
    phys_prop = find_prop(cprops, "PhysicsAsset")
    cfg_prop = find_prop(cprops, "ClothConfigs")
    lod_map_prop = find_prop(cprops, "LodMap")
    used_names_prop = find_prop(cprops, "UsedBoneNames")
    used_idx_prop = find_prop(cprops, "UsedBoneIndices")
    ref_bone_prop = find_prop(cprops, "ReferenceBoneIndex")
    guid_prop = find_prop(cprops, "AssetGuid")
    lod_prop = find_prop(cprops, "LodData")
    if not all((phys_prop, cfg_prop, lod_prop, guid_prop)):
        raise ValueError("Wuxia_Clothing missing expected tagged properties")
    physics_asset = ref_name(pkg, struct.unpack("<i", phys_prop["value"])[0])
    cloth_configs: Dict[str, str] = {}
    v = cfg_prop["value"]
    _removed, cfg_count = struct.unpack_from("<ii", v, 0)
    cp = 8
    for _ in range(cfg_count):
        key, _, _ = fname_at(v, cp, names)
        cp += 8
        oi = struct.unpack_from("<i", v, cp)[0]
        cp += 4
        cloth_configs[key] = ref_name(pkg, oi)
    lod_map: List[int] = []
    if lod_map_prop is not None:
        n = struct.unpack_from("<i", lod_map_prop["value"], 0)[0]
        lod_map = list(struct.unpack_from("<" + "i" * n, lod_map_prop["value"], 4))
    used_bone_names: List[str] = []
    if used_names_prop is not None:
        n = struct.unpack_from("<i", used_names_prop["value"], 0)[0]
        for i in range(n):
            idx, num = struct.unpack_from("<ii", used_names_prop["value"], 4 + i * 8)
            used_bone_names.append(fname_str(names, idx, num))
    used_bone_indices: List[int] = []
    if used_idx_prop is not None:
        n = struct.unpack_from("<i", used_idx_prop["value"], 0)[0]
        used_bone_indices = list(struct.unpack_from("<" + "i" * n, used_idx_prop["value"], 4))
    reference_bone_index = struct.unpack("<i", ref_bone_prop["value"])[0] if ref_bone_prop else -1
    asset_guid = guid_prop["value"].hex()

    # LodData: Array count + first ClothLODDataCommon tagged props (then native transition arrays)
    lod_data = lod_prop["value"]
    lod_data_count = struct.unpack_from("<i", lod_data, 0)[0]
    lod_props, _ = read_props_full(lod_data, names, 4, len(lod_data))
    pm_prop = find_prop(lod_props, "PhysicalMeshData")
    if pm_prop is None:
        raise ValueError("ClothLODDataCommon.PhysicalMeshData not found")
    pm_props, _ = read_props_full(pm_prop["value"], names, 0, len(pm_prop["value"]))
    pm: Dict[str, Dict[str, Any]] = {p["name"]: p for p in pm_props}

    def arr_f32(prop: Dict[str, Any]) -> List[float]:
        n = struct.unpack_from("<i", prop["value"], 0)[0]
        return list(struct.unpack_from("<" + "f" * n, prop["value"], 4)) if n else []

    def arr_u32(prop: Dict[str, Any]) -> List[int]:
        n = struct.unpack_from("<i", prop["value"], 0)[0]
        return list(struct.unpack_from("<" + "I" * n, prop["value"], 4)) if n else []

    def arr_vec3f(prop: Dict[str, Any]) -> List[Tuple[float, float, float]]:
        n = struct.unpack_from("<i", prop["value"], 0)[0]
        if not n:
            return []
        return list(struct.iter_unpack("<3f", prop["value"][4:4 + n * 12]))

    def parse_point_weight_map_props(pprops: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        d: Dict[str, Any] = {}
        for q in pprops:
            if q["name"] == "Values":
                d["values"] = arr_f32(q)
            elif q["name"] == "Name":
                idx, num = struct.unpack("<ii", q["value"])
                d["name"] = fname_str(names, idx, num)
            elif q["name"] == "CurrentTarget":
                d["current_target_byte"] = q["value"][0] if q["value"] else 0
            elif q["name"] == "bEnabled":
                d["enabled"] = bool(q["flags"] & 0x10)
        return d

    # WeightMaps (map keyed by EWeightMapTargetCommon: 1=MaxDistance, 2=BackstopDistance, 3=BackstopRadius, 4=AnimDriveStiffness)
    wm_prop = pm.get("WeightMaps")
    weight_maps: Dict[int, Dict[str, Any]] = {}
    if wm_prop is not None:
        wmv = wm_prop["value"]
        _rm, wm_count = struct.unpack_from("<ii", wmv, 0)
        wp = 8
        for _ in range(wm_count):
            key = struct.unpack_from("<I", wmv, wp)[0]
            wp += 4
            qprops, wp = read_props_full(wmv, names, wp, len(wmv))
            d = parse_point_weight_map_props(qprops)
            vals = d.get("values", [])
            weight_maps[int(key)] = {
                "target": WEIGHT_MAP_TARGETS.get(int(key), str(key)),
                "num_values": len(vals),
                "sum": round(sum(vals), 4) if vals else 0.0,
                "min": round(min(vals), 4) if vals else None,
                "max": round(max(vals), 4) if vals else None,
                "mean": round(sum(vals) / len(vals), 4) if vals else None,
                "zeros": sum(1 for x in vals if x == 0.0),
                "positive": sum(1 for x in vals if x > 0.0),
                "_values": vals,
            }

    # PointWeightMaps (editor arrays; CurrentTarget 1 = MaxDistance, bEnabled)
    point_weight_maps: List[Dict[str, Any]] = []
    pwm_prop = find_prop(lod_props, "PointWeightMaps")
    if pwm_prop is not None:
        pv = pwm_prop["value"]
        pcount = struct.unpack_from("<i", pv, 0)[0]
        pp = 4
        for _ in range(pcount):
            qprops, pp = read_props_full(pv, names, pp, len(pv))
            d = parse_point_weight_map_props(qprops)
            vals = d.get("values", [])
            point_weight_maps.append({
                "current_target_byte": d.get("current_target_byte", 0),
                "target": WEIGHT_MAP_TARGETS.get(int(d.get("current_target_byte", 0)), str(d.get("current_target_byte", 0))),
                "enabled": bool(d.get("enabled", False)),
                "name": d.get("name", "None"),
                "num_values": len(vals),
                "min": round(min(vals), 4) if vals else None,
                "max": round(max(vals), 4) if vals else None,
                "mean": round(sum(vals) / len(vals), 4) if vals else None,
                "zeros": sum(1 for x in vals if x == 0.0),
                "_values": vals,
            })

    phys_vertices = arr_vec3f(pm["Vertices"]) if "Vertices" in pm else []
    phys_normals_count = len(arr_vec3f(pm["Normals"])) if "Normals" in pm else 0
    phys_indices = arr_u32(pm["Indices"]) if "Indices" in pm else []
    inverse_masses = arr_f32(pm["InverseMasses"]) if "InverseMasses" in pm else []
    max_bone_weights = struct.unpack("<i", pm["MaxBoneWeights"]["value"])[0] if "MaxBoneWeights" in pm else 0
    num_fixed_verts = struct.unpack("<i", pm["NumFixedVerts"]["value"])[0] if "NumFixedVerts" in pm else 0
    vertex_colors_count = 0
    if "VertexColors" in pm:
        vertex_colors_count = struct.unpack_from("<i", pm["VertexColors"]["value"], 0)[0]

    # BoneData: array of ClothVertBoneData serialized as tagged properties per element
    cloth_bone_data: List[Dict[str, Any]] = []
    if "BoneData" in pm:
        bdv = pm["BoneData"]["value"]
        nb = struct.unpack_from("<i", bdv, 0)[0]
        bp = 4
        for _ in range(nb):
            qprops, bp = read_props_full(bdv, names, bp, len(bdv))
            rec = {"num_influences": 0, "bone_indices": [0] * 12, "bone_weights": [0.0] * 12}
            for q in qprops:
                if q["name"] == "NumInfluences":
                    rec["num_influences"] = struct.unpack("<i", q["value"])[0]
                elif q["name"] == "BoneIndices":
                    rec["bone_indices"][q["array_index"]] = struct.unpack("<H", q["value"])[0]
                elif q["name"] == "BoneWeights":
                    rec["bone_weights"][q["array_index"]] = struct.unpack("<f", q["value"])[0]
            cloth_bone_data.append(rec)

    # render Section0 geometry (default loaded) + cloth weight statistics
    def section_weight_stats(si: int) -> Dict[str, Any]:
        geo = geometry.get(si)
        if geo is None:
            return {}
        wsum: Dict[str, float] = {}
        dom: Dict[str, int] = {}
        leg_weight_gt_0_3 = 0
        max_influences = 0
        sum_errors = 0
        for infl in geo["weights"]:
            gsum: Dict[str, float] = {}
            total = 0.0
            max_influences = max(max_influences, len(infl))
            for bi, w in infl:
                g = bone_group(bones[bi]["name"])
                gsum[g] = gsum.get(g, 0.0) + w
                total += w
            if not infl or abs(total - 1.0) > 0.02:
                sum_errors += 1
            for g, w in gsum.items():
                wsum[g] = wsum.get(g, 0.0) + w
            if gsum:
                d = max(gsum, key=gsum.get)
                dom[d] = dom.get(d, 0) + 1
            leg_w = gsum.get("thigh", 0.0) + gsum.get("calf", 0.0)
            if leg_w > 0.3:
                leg_weight_gt_0_3 += 1
        return {
            "vertices": len(geo["vertices"]),
            "weight_sums_by_group": {k: round(v, 2) for k, v in sorted(wsum.items(), key=lambda kv: -kv[1])},
            "dominant_by_group": {k: v for k, v in sorted(dom.items(), key=lambda kv: -kv[1])},
            "leg_weight_gt_0_3_vertices": leg_weight_gt_0_3,
            "max_nonzero_influences": max_influences,
            "weight_sum_error_vertices": sum_errors,
        }

    # cloth physical mesh weight stats (bone indices index into UsedBoneIndices -> skeleton raw index)
    cloth_wsum: Dict[str, float] = {}
    cloth_dom: Dict[str, int] = {}
    cloth_weight_errors = 0
    cloth_influence_dist: Dict[int, int] = {}
    cloth_max_influences = 0
    max_dist_prop = weight_maps.get(1, {}).get("_values", [])
    cloth_z_groups = []
    if max_dist_prop and len(max_dist_prop) == len(phys_vertices):
        for zlo, zhi in ((100, 200), (85, 100), (55, 85), (35, 55), (0, 35)):
            vals = [max_dist_prop[i] for i, v in enumerate(phys_vertices) if zlo <= v[2] < zhi]
            if vals:
                cloth_z_groups.append({
                    "z_min": zlo, "z_max": zhi, "points": len(vals),
                    "mean": round(sum(vals) / len(vals), 2),
                    "min": round(min(vals), 2), "max": round(max(vals), 2),
                    "zeros": sum(1 for x in vals if x == 0.0),
                })
    for rec in cloth_bone_data:
        n = rec["num_influences"]
        cloth_influence_dist[n] = cloth_influence_dist.get(n, 0) + 1
        gsum: Dict[str, float] = {}
        total = 0.0
        used = 0
        for k in range(12):
            w = rec["bone_weights"][k]
            bi = rec["bone_indices"][k]
            if w == 0.0:
                continue
            used += 1
            if bi < len(used_bone_indices):
                raw = used_bone_indices[bi]
                nm = bones[raw]["name"] if 0 <= raw < len(bones) else f"<bad:{raw}>"
            else:
                nm = f"<bad-cloth:{bi}>"
            g = bone_group(nm)
            gsum[g] = gsum.get(g, 0.0) + w
            total += w
        cloth_max_influences = max(cloth_max_influences, used)
        if abs(total - 1.0) > 0.02 or used != n:
            cloth_weight_errors += 1
        for g, w in gsum.items():
            cloth_wsum[g] = cloth_wsum.get(g, 0.0) + w
        if gsum:
            d = max(gsum, key=gsum.get)
            cloth_dom[d] = cloth_dom.get(d, 0) + 1

    # editable flag values on LOD data
    def bool_prop(name: str) -> Optional[bool]:
        p = find_prop(lod_props, name)
        return bool(p["flags"] & 0x10) if p is not None else None

    def float_prop(name: str) -> Optional[float]:
        p = find_prop(lod_props, name)
        return round(struct.unpack("<f", p["value"])[0], 6) if p is not None else None

    # Tethers: first 8 bytes are empty tagged-props None FName, then TArray<TArray<TTuple<int32,int32,float>>>
    def tether_summary(name: str) -> Dict[str, Any]:
        p = pm.get(name)
        if p is None:
            return {"present": False}
        v = p["value"]
        batches = struct.unpack_from("<i", v, 8)[0]
        total = 0
        tp = 12
        for _ in range(batches):
            n = struct.unpack_from("<i", v, tp)[0]
            tp += 4 + n * 12
            total += n
        return {"present": True, "bytes": len(v), "batches": batches, "tethers": total}

    # ---- ChaosClothConfig / SharedSimConfig overrides ----
    def decode_config_value(prop: Dict[str, Any]) -> Any:
        t = prop["types"][0]
        if t == "BoolProperty":
            return bool(prop["flags"] & 0x10)
        if t == "FloatProperty":
            return round(struct.unpack("<f", prop["value"])[0], 6)
        if t == "IntProperty":
            return struct.unpack("<i", prop["value"])[0]
        if t == "ByteProperty":
            return prop["value"][0] if len(prop["value"]) == 1 else list(prop["value"])
        if t == "StructProperty" and prop.get("struct_type") == "ChaosClothWeightedValue":
            d: Dict[str, float] = {}
            sub, _ = read_props_full(prop["value"], names, 0, len(prop["value"]))
            for q in sub:
                if q["name"] in ("Low", "High"):
                    d[q["name"]] = round(struct.unpack("<f", q["value"])[0], 6)
            return d
        if t == "EnumProperty":
            return prop["value"].hex()
        return prop["value"].hex()

    cfg_defs: Dict[str, Dict[str, Any]] = {}
    for exp in pkg["exports"]:
        cls = export_class(pkg, exp)
        if cls not in ("ChaosClothConfig", "ChaosClothSharedSimConfig"):
            continue
        pprops, _ = props_of(pkg, exp)
        overrides = {p["name"]: decode_config_value(p) for p in pprops}
        defaults = CLOTH_CONFIG_DEFAULTS if cls == "ChaosClothConfig" else SHARED_CONFIG_DEFAULTS
        effective = dict(defaults)
        for k, val in overrides.items():
            if isinstance(val, dict) and isinstance(effective.get(k), dict):
                merged = dict(effective[k])
                merged.update(val)
                effective[k] = merged
            else:
                effective[k] = val
        cfg_defs[cls] = {"export_name": exp["name"], "overrides": overrides, "effective": effective}

    # strip big private value arrays from public map summaries
    weight_maps_public = {}
    for k, d in weight_maps.items():
        weight_maps_public[str(k)] = {kk: vv for kk, vv in d.items() if not kk.startswith("_")}
    point_weight_maps_match = False
    if point_weight_maps and 1 in weight_maps:
        pv = point_weight_maps[0].get("_values", [])
        dv = weight_maps[1].get("_values", [])
        point_weight_maps_match = len(pv) == len(dv) and all(abs(a - b) < 1e-6 for a, b in zip(pv, dv))
    point_weight_maps_public = []
    for d in point_weight_maps:
        pub = {k: v for k, v in d.items() if not k.startswith("_")}
        pub["values_equal_weightmap_1"] = (
            bool(d.get("_values")) and bool(weight_maps.get(1, {}).get("_values"))
            and len(d["_values"]) == len(weight_maps[1]["_values"])
            and all(abs(a - b) < 1e-6 for a, b in zip(d["_values"], weight_maps[1]["_values"])))
        point_weight_maps_public.append(pub)

    # material slots expectation: locate MI_Guard_Skirt index = 0 already verified by parse_materials scan
    sk = {
        "package": pkg["pkg"],
        "package_ue_version": {"ue4": pkg["ue4"], "ue5": pkg["ue5"]},
        "export_count": len(pkg["exports"]),
        "material_slots": materials,
        "skeleton": {
            "bone_count": len(bones),
            "skirt_chain_roots": [b["name"] for b in bones if b["name"] in ("skirt_main", "skirt_2", "skirt_6", "skirt_10", "skirt_14", "skirt_18", "skirt_22", "skirt_26", "skirt_30", "skirt_34", "skirt_38", "skirt_42", "skirt_46", "skirt_50", "skirt_54", "front_l_2", "front_r_2")],
            "skirt_family_bones": sum(1 for b in bones if b["name"].startswith(("skirt", "front_"))),
            "key_rest_positions": {n: [round(x, 2) for x in next(b for b in bones if b["name"] == n)["rest_component"]["t"]]
                                   for n in ("pelvis", "thigh_l", "calf_l", "foot_l", "thigh_r", "calf_r", "foot_r", "spine_03", "head")},
        },
        "sections": [{k: v for k, v in s.items() if k not in ("bone_map",)} for s in sections],
        "totals": {
            "lod_count": lod_count,
            "section_count": section_count,
            "vertices": total_vertices,
            "triangles": sum(s["num_triangles"] for s in sections),
            "index_buffer_count": index_buffer_count,
            "active_bone_indices_count": active_bone_count,
            "active_bone_indices_sorted": active_bones == sorted(active_bones),
            "user_sections_data_count": user_count,
        },
        "render_weight_stats": {str(si): section_weight_stats(si) for si in (0, 1, 2)},
        "cloth_asset": {
            "export_name": cloth_exp["name"],
            "asset_guid": asset_guid,
            "physics_asset": physics_asset,
            "cloth_configs_map": cloth_configs,
            "lod_map": lod_map,
            "lod_data_count": lod_data_count,
            "reference_bone_index": reference_bone_index,
            "reference_bone_name": bones[reference_bone_index]["name"] if 0 <= reference_bone_index < len(bones) else None,
            "used_bone_count": len(used_bone_names),
            "used_bone_names": used_bone_names,
            "used_bone_indices": used_bone_indices,
            "used_bone_indices_match_skeleton_names": all(
                bones[idx]["name"] == nm for idx, nm in zip(used_bone_indices, used_bone_names) if 0 <= idx < len(bones)),
            "physical_mesh": {
                "vertices": len(phys_vertices),
                "normals": phys_normals_count,
                "vertex_colors": vertex_colors_count,
                "indices": len(phys_indices),
                "triangles": len(phys_indices) // 3,
                "max_vertex_index": max(phys_indices) if phys_indices else None,
                "bounds": {
                    "x": [round(min(v[0] for v in phys_vertices), 3), round(max(v[0] for v in phys_vertices), 3)],
                    "y": [round(min(v[1] for v in phys_vertices), 3), round(max(v[1] for v in phys_vertices), 3)],
                    "z": [round(min(v[2] for v in phys_vertices), 3), round(max(v[2] for v in phys_vertices), 3)],
                } if phys_vertices else {},
                "inverse_masses_nonzero": sum(1 for x in inverse_masses if x != 0.0),
                "max_bone_weights": max_bone_weights,
                "num_fixed_verts": num_fixed_verts,
                "bone_data_vertices": len(cloth_bone_data),
                "bone_data_max_nonzero_influences": cloth_max_influences,
                "bone_data_influence_distribution": {str(k): v for k, v in sorted(cloth_influence_dist.items())},
                "bone_data_weight_errors": cloth_weight_errors,
                "cloth_weight_sums_by_group": {k: round(v, 2) for k, v in sorted(cloth_wsum.items(), key=lambda kv: -kv[1])},
                "cloth_dominant_by_group": {k: v for k, v in sorted(cloth_dom.items(), key=lambda kv: -kv[1])},
                "weight_maps": weight_maps_public,
                "max_distance_by_z_band": cloth_z_groups,
                "point_weight_maps": point_weight_maps_public,
                "point_weight_maps_equal_weightmap_1": point_weight_maps_match,
                "lod_flags": {
                    "bUseMultipleInfluences": bool_prop("bUseMultipleInfluences"),
                    "SkinningKernelRadius": float_prop("SkinningKernelRadius"),
                    "bSmoothTransition": bool_prop("bSmoothTransition"),
                },
                "tethers": {
                    "EuclideanTethers": tether_summary("EuclideanTethers"),
                    "GeodesicTethers": tether_summary("GeodesicTethers"),
                },
            },
            "_physical_vertices": phys_vertices,
            "_physical_indices": phys_indices,
            "_max_distances": max_dist_prop,
        },
        "_bones": bones,
        "_geometry": geometry,
        "_physics_asset_name": physics_asset,
    }
    # configs as referenced by ClothConfigs map; map keys must resolve to expected classes
    cloth_cfg = cfg_defs.get("ChaosClothConfig")
    shared_cfg = cfg_defs.get("ChaosClothSharedSimConfig")
    sk["cloth_configs"] = {
        "refs": cloth_configs,
        "ChaosClothConfig": cloth_cfg,
        "ChaosClothSharedSimConfig": shared_cfg,
    }
    return sk


# --------------------------------------------------------------------------- PHYS_Guard parsing
def parse_phys_guard(path: pathlib.Path, bones: Sequence[Dict[str, Any]],
                     geometry_sections: Optional[Dict[int, Dict[str, Any]]] = None) -> Dict[str, Any]:
    data = path.read_bytes()
    pkg = parse_package(data)
    names = pkg["names"]
    bone_by_name = {b["name"]: b for b in bones}
    body_exp = next((e for e in pkg["exports"] if e["name"] == "PHYS_Guard" and export_class(pkg, e) == "PhysicsAsset"), None)
    if body_exp is None:
        raise ValueError("PHYS_Guard PhysicsAsset export not found")
    bprops, _ = props_of(pkg, body_exp)
    refs_prop = find_prop(bprops, "SkeletalBodySetups")
    bounds_prop = find_prop(bprops, "BoundsBodies")
    body_refs: List[int] = []
    if refs_prop is not None:
        n = struct.unpack_from("<i", refs_prop["value"], 0)[0]
        body_refs = list(struct.unpack_from("<" + "i" * n, refs_prop["value"], 4))
    bounds_bodies: List[int] = []
    if bounds_prop is not None:
        n = struct.unpack_from("<i", bounds_prop["value"], 0)[0]
        bounds_bodies = list(struct.unpack_from("<" + "i" * n, bounds_prop["value"], 4))

    def fname_from_value(v: bytes) -> str:
        idx, num = struct.unpack("<ii", v)
        return fname_str(names, idx, num)

    def decode_shape(shape_type: str, props: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        d: Dict[str, Any] = {"type": shape_type}
        for q in props:
            t = q["types"][0]
            nm = q["name"]
            v = q["value"]
            if t == "StructProperty" and q["struct_type"] == "Vector":
                d[nm] = list(struct.unpack("<3d", v))
            elif t == "StructProperty" and q["struct_type"] == "Rotator":
                d[nm] = list(struct.unpack("<3d", v))
            elif t == "FloatProperty":
                d[nm] = round(struct.unpack("<f", v)[0], 6)
            elif t == "BoolProperty":
                d[nm] = bool(q["flags"] & 0x10)
            elif t == "NameProperty":
                d[nm] = fname_from_value(v)
            elif t == "ByteProperty":
                d[nm] = fname_from_value(v) if len(v) == 8 else (v[0] if v else None)
            elif t == "IntProperty":
                d[nm] = struct.unpack("<i", v)[0]
        return d

    bodies: List[Dict[str, Any]] = []
    total_shapes = 0
    for bi, ref in enumerate(body_refs):
        if ref <= 0 or ref - 1 >= len(pkg["exports"]):
            raise ValueError(f"bad body setup ref {ref}")
        exp = pkg["exports"][ref - 1]
        if export_class(pkg, exp) != "SkeletalBodySetup":
            raise ValueError(f"ref {ref} is not SkeletalBodySetup")
        props, _ = props_of(pkg, exp)
        bone_name = fname_from_value(find_prop(props, "BoneName")["value"])
        ag_prop = find_prop(props, "AggGeom")
        ag_props, _ = read_props_full(ag_prop["value"], names, 0, len(ag_prop["value"]))
        shapes: List[Dict[str, Any]] = []
        for sp in ag_props:
            if sp["types"][0] != "ArrayProperty":
                continue
            # ArrayProperty types: [ArrayProperty, StructProperty, KSphylElem, /Script/Engine]
            shape_type = sp["types"][2] if len(sp["types"]) > 2 else sp["struct_type"]
            val = sp["value"]
            count = struct.unpack_from("<i", val, 0)[0]
            p = 4
            for _ in range(count):
                spp, p = read_props_full(val, names, p, len(val))
                shape = decode_shape(shape_type, spp)
                # rest component-space transform = bone rest component * shape local (UE ElemTM *= BoneTM)
                bone = bone_by_name.get(bone_name)
                if bone is not None and "Center" in shape and "Rotation" in shape:
                    bq = bone["rest_component"]["q"]
                    bt = bone["rest_component"]["t"]
                    pitch, yaw, roll = shape["Rotation"]
                    lq = rotator_quat(pitch, yaw, roll)
                    lc = shape["Center"]
                    center_w = transform_point(bq, bt, lc)
                    wq = qmul(bq, lq)
                    shape["rest_center"] = [round(x, 4) for x in center_w]
                    shape["rest_rotation_quat"] = [round(x, 6) for x in wq]
                    if shape_type == "KSphylElem":
                        axis = qrot(wq, (0.0, 0.0, 1.0))
                        half = shape["Length"] * 0.5
                        shape["a"] = [center_w[i] + axis[i] * half for i in range(3)]
                        shape["b"] = [center_w[i] - axis[i] * half for i in range(3)]
                shapes.append(shape)
        total_shapes += len(shapes)
        bodies.append({
            "index": bi,
            "export_name": exp["name"],
            "bone": bone_name,
            "shapes": shapes,
            "shape_types": [s["type"] for s in shapes],
        })

    def capsule_entry(bone_name: str, shape_index: int = 0) -> Optional[Dict[str, Any]]:
        for b in bodies:
            if b["bone"] == bone_name:
                caps = [s for s in b["shapes"] if s["type"] == "KSphylElem"]
                if shape_index < len(caps):
                    s = caps[shape_index]
                    return {"bone": bone_name, "a": s["a"], "b": s["b"], "radius": s["Radius"],
                            "length": s["Length"], "radius_cm": round(s["Radius"], 4)}
        return None

    leg_capsules = [c for c in (capsule_entry("thigh_l"), capsule_entry("calf_l"),
                                capsule_entry("thigh_r"), capsule_entry("calf_r")) if c]
    pelvis_capsules = []
    for b in bodies:
        if b["bone"] == "pelvis":
            for s in b["shapes"]:
                if s["type"] == "KSphylElem":
                    pelvis_capsules.append({"bone": "pelvis", "a": s["a"], "b": s["b"], "radius": s["Radius"],
                                            "length": s["Length"], "radius_cm": round(s["Radius"], 4)})

    pelvis_checked = all(p.get("name") in ("ECollisionEnabled::QueryAndPhysics", "ECollisionEnabled::PathCollision", "ECB_QueryAndPhysics", "ECB_PathCollision")
                         for b in bodies for s in b["shapes"] for p in [s] if "CollisionEnabled" in s) if False else None

    bones_with_shapes = sorted({b["bone"] for b in bodies if b["shapes"]})
    out: Dict[str, Any] = {
        "package": pkg["pkg"],
        "export_count": len(pkg["exports"]),
        "body_count": len(bodies),
        "shape_count": total_shapes,
        "bounds_bodies": bounds_bodies,
        "bones_with_shapes": bones_with_shapes,
        "bones_without_requested_colliders": [n for n in ("pelvis", "thigh_l", "calf_l", "thigh_r", "calf_r") if n not in bones_with_shapes],
        "leg_capsules": leg_capsules,
        "pelvis_capsules": pelvis_capsules,
        "bodies": bodies,
        "_leg_capsules_clean": [{"a": c["a"], "b": c["b"], "radius": c["radius"]} for c in leg_capsules],
    }
    return out


# --------------------------------------------------------------------------- stats / evidence
def percentile(sorted_vals: Sequence[float], p: float) -> float:
    if not sorted_vals:
        return float("nan")
    idx = max(0, min(len(sorted_vals) - 1, int(math.ceil(p * len(sorted_vals))) - 1))
    return sorted_vals[idx]


def clearance_stats(points: Sequence[Sequence[float]], capsules: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    if not points or not capsules:
        return {"points": 0}
    signed = [min_leg_signed_distance(p, capsules) for p in points]
    s = sorted(signed)
    return {
        "points": len(points),
        "min_cm": round(s[0], 3),
        "median_cm": round(s[len(s) // 2], 3),
        "p95_cm": round(percentile(s, 0.95), 3),
        "max_cm": round(s[-1], 3),
        "penetrating_gt_0cm": sum(1 for x in s if x < 0.0),
        "near_within_3cm": sum(1 for x in s if x < 3.0),
        "near_within_2cm": sum(1 for x in s if x < 2.0),
    }


def collect_evidence(project_root: pathlib.Path) -> Dict[str, Any]:
    guard = project_root / "Content/Guard/Characters/Guard"
    sk_path = guard / "SK_Guard.uasset"
    phys_path = guard / "PHYS_Guard.uasset"
    sk = parse_sk_guard(sk_path, geometry_sections=(0, 1, 2))
    phys = parse_phys_guard(phys_path, sk["_bones"], geometry_sections=sk["_geometry"])
    leg_caps = phys["_leg_capsules_clean"]

    def geo_clearance(si: int) -> Dict[str, Any]:
        geo = sk["_geometry"].get(si)
        return clearance_stats(geo["vertices"], leg_caps) if geo else {"points": 0}

    cloth_phys = sk["cloth_asset"]["_physical_vertices"]
    cloth_clear = clearance_stats(cloth_phys, leg_caps)

    # pants (section 2): vertices dominated by leg groups, and also leg weight sum > 0.5
    sec2 = sk["_geometry"][2]
    pants_leg_dom: List[Sequence[float]] = []
    pants_leg_weight_gt_0_5: List[Sequence[float]] = []
    for v, infl in zip(sec2["vertices"], sec2["weights"]):
        gsum: Dict[str, float] = {}
        for bi, w in infl:
            g = bone_group(sk["_bones"][bi]["name"])
            gsum[g] = gsum.get(g, 0.0) + w
        if not gsum:
            continue
        if max(gsum, key=gsum.get) in ("thigh", "calf"):
            pants_leg_dom.append(v)
        if gsum.get("thigh", 0.0) + gsum.get("calf", 0.0) > 0.5:
            pants_leg_weight_gt_0_5.append(v)

    # section 0 vertices with leg weight > 0.3
    sec0 = sk["_geometry"][0]
    sec0_leg03: List[Sequence[float]] = []
    for v, infl in zip(sec0["vertices"], sec0["weights"]):
        lw = sum(w for bi, w in infl if bone_group(sk["_bones"][bi]["name"]) in ("thigh", "calf"))
        if lw > 0.3:
            sec0_leg03.append(v)

    # section 2 stats using dominance threshold >0.5? Report both definitions clearly.
    cloth_pub = {k: v for k, v in sk["cloth_asset"].items() if not k.startswith("_")}
    # skeleton public: keep only key rest positions + counts (already in sk["skeleton"]); do not dump all bones
    sk_pub = {k: v for k, v in sk.items() if not k.startswith("_")}
    sk_pub["cloth_asset"] = cloth_pub
    phys_pub = {k: v for k, v in phys.items() if not k.startswith("_")}

    evidence = {
        "schema": 1,
        "pass": "SKIRT_AUDIT",
        "generated_by": "Tools/SkirtAudit/uasset_cloth.py",
        "assets": {
            "SK_Guard": {"path": str(sk_path.relative_to(project_root)).replace("\\", "/"),
                         "bytes": sk_path.stat().st_size, "sha256": sha256_file(sk_path)},
            "PHYS_Guard": {"path": str(phys_path.relative_to(project_root)).replace("\\", "/"),
                           "bytes": phys_path.stat().st_size, "sha256": sha256_file(phys_path)},
        },
        "sk_guard": sk_pub,
        "phys_guard": phys_pub,
        "rest_clearance": {
            "definition": "Signed distance from rest component-space vertex to nearest of PHYS_Guard leg capsules (thigh_l, calf_l, thigh_r, calf_r); negative = inside capsule surface; collision thickness is 3.0 cm.",
            "leg_capsules": leg_caps,
            "cloth_physical_mesh": cloth_clear,
            "render_section0_MI_Guard_Skirt": geo_clearance(0),
            "render_section1_M_Transparent": geo_clearance(1),
            "render_section2_MI_Guard_Pants_leg_dominated": clearance_stats(pants_leg_dom, leg_caps),
            "render_section2_MI_Guard_Pants_leg_weight_gt_0_5": clearance_stats(pants_leg_weight_gt_0_5, leg_caps),
            "render_section0_leg_weight_gt_0_3": clearance_stats(sec0_leg03, leg_caps),
        },
    }
    return evidence


def main(argv: Optional[Sequence[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    root = None
    out = None
    args = list(argv)
    while args:
        a = args.pop(0)
        if a == "--out" and args:
            out = pathlib.Path(args.pop(0))
        elif a == "--project-root" and args:
            root = pathlib.Path(args.pop(0))
        else:
            root = pathlib.Path(a)
    if root is None:
        root = next((p for p in pathlib.Path(__file__).resolve().parents if (p / "ThreeBody.uproject").exists()), None)
    if root is None:
        print("cannot locate ThreeBody.uproject; pass --project-root", file=sys.stderr)
        return 2
    ev = collect_evidence(root)
    text = json.dumps(ev, ensure_ascii=False, indent=2) + "\n"
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"[OK] wrote evidence: {out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
