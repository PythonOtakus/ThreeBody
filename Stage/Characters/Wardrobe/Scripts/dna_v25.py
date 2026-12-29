"""Minimal read-only reader for MetaHuman DNA v2.2-v2.8 (tested layout: v2.5.0).

Written for the ChaogeUE5 Wardrobe pipeline to inspect the locally installed
Epic MetaHuman body/Preset DNA files without launching Unreal Editor.
Binary encoding follows the Terse archive used by DNACalibLib (big-endian
numeric fields, 32-bit length-prefixed strings/arrays).

Only the Descriptor, Definition and Geometry layers are decoded. Behavior,
RBF and ML layers are ignored (their offsets are kept in the layer table).
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np


class DNAError(RuntimeError):
    pass


class Cursor:
    def __init__(self, data: bytes, pos: int = 0, end: int | None = None):
        self.data = data
        self.pos = pos
        self.end = len(data) if end is None else end

    def remaining(self) -> int:
        return self.end - self.pos

    def _take(self, n: int) -> memoryview:
        if n < 0 or self.pos + n > self.end:
            raise DNAError(
                f"read past end: pos={self.pos} n={n} end={self.end}")
        v = memoryview(self.data)[self.pos:self.pos + n]
        self.pos += n
        return v

    def u8(self) -> int:
        return self._take(1)[0]

    def u16(self) -> int:
        return struct.unpack(">H", self._take(2))[0]

    def i16(self) -> int:
        return struct.unpack(">h", self._take(2))[0]

    def u32(self) -> int:
        return struct.unpack(">I", self._take(4))[0]

    def i32(self) -> int:
        return struct.unpack(">i", self._take(4))[0]

    def f32(self) -> float:
        return struct.unpack(">f", self._take(4))[0]

    def string(self) -> str:
        n = self.u32()
        return bytes(self._take(n)).decode("utf-8", errors="replace")

    def u16_array(self) -> np.ndarray:
        n = self.u32()
        raw = self._take(n * 2)
        return np.frombuffer(raw, dtype=">u2").astype(np.uint16)

    def u32_array(self) -> np.ndarray:
        n = self.u32()
        raw = self._take(n * 4)
        return np.frombuffer(raw, dtype=">u4").astype(np.uint32)

    def i32_array(self) -> np.ndarray:
        n = self.u32()
        raw = self._take(n * 4)
        return np.frombuffer(raw, dtype=">i4").astype(np.int32)

    def f32_array(self) -> np.ndarray:
        n = self.u32()
        raw = self._take(n * 4)
        return np.frombuffer(raw, dtype=">f4").astype(np.float32)

    def vector3(self) -> np.ndarray:
        xs = self.f32_array()
        ys = self.f32_array()
        zs = self.f32_array()
        if not (len(xs) == len(ys) == len(zs)):
            raise DNAError("Vector3 component arrays differ in length")
        return np.stack([xs, ys, zs], axis=1)

    def uv(self) -> np.ndarray:
        us = self.f32_array()
        vs = self.f32_array()
        if len(us) != len(vs):
            raise DNAError("UV arrays differ in length")
        return np.stack([us, vs], axis=1)


@dataclass
class LayerIndex:
    id: str
    version: Tuple[int, int]
    offset: int
    size: int


@dataclass
class LODMapping:
    lods: np.ndarray
    indices: List[np.ndarray]

    def row(self, lod: int) -> np.ndarray:
        if lod < 0 or lod >= len(self.indices):
            return np.empty(0, dtype=np.uint16)
        return self.indices[lod]


@dataclass
class Mesh:
    positions: np.ndarray
    uvs: np.ndarray
    normals: np.ndarray
    layouts: Tuple[np.ndarray, np.ndarray, np.ndarray]
    faces: List[np.ndarray]
    max_influences: int
    weights: List[np.ndarray]
    joint_indices: List[np.ndarray]
    # Optional extras for v2.5+ if present
    extra: Dict[str, object] = field(default_factory=dict)


@dataclass
class DNAFile:
    path: Path
    version: Tuple[int, int, int]
    layers: List[LayerIndex]
    descriptor: Dict[str, object] = field(default_factory=dict)
    definition: Dict[str, object] = field(default_factory=dict)
    meshes: List[Mesh] = field(default_factory=list)

    def layer(self, name: str) -> LayerIndex | None:
        for l in self.layers:
            if l.id == name:
                return l
        return None


def read_header(data: bytes) -> Tuple[Tuple[int, int, int], List[LayerIndex]]:
    if data[:4] != b"DNA\x00":
        raise DNAError("not a DNA file (missing DNA\\0 signature)")
    gen, ver, patch = struct.unpack_from("<HHH", data, 4)
    p = 10
    # Terse compact size: small numbers occupy one byte.
    if data[p] < 0x80:
        count = data[p]
        p += 1
    else:
        # Fallback for a 4-byte big-endian count (older Terse)
        count = struct.unpack_from(">I", data, p)[0]
        p += 4
    layers: List[LayerIndex] = []
    for _ in range(count):
        raw = data[p:p + 16]
        p += 16
        lid = raw[:4].decode("ascii")
        lver = struct.unpack_from(">I", raw, 4)[0]
        off, size = struct.unpack_from(">II", raw, 8)
        layers.append(LayerIndex(lid, ((lver >> 16) & 0xFFFF, lver & 0xFFFF), off, size))
    return (gen, ver, patch), layers


def _read_matrix_u16(c: Cursor) -> np.ndarray:
    rows = c.u32()
    cols = c.u32()
    if rows * cols > 50_000_000:
        raise DNAError(f"implausible matrix {rows}x{cols}")
    raw = c._take(rows * cols * 2)
    vals = np.frombuffer(raw, dtype=">u2").astype(np.uint16)
    return vals.reshape(rows, cols)


def _read_lod_mapping(c: Cursor) -> LODMapping:
    # Matrix<uint16> in Terse is a jagged matrix: outer row count, then one
    # length-prefixed uint16 array per row.
    lods = c.u16_array()
    rows = c.u32()
    indices: List[np.ndarray] = []
    for _ in range(rows):
        indices.append(c.u16_array())
    return LODMapping(lods=lods, indices=indices)


def _read_surjective(c: Cursor, dtype_u16: bool = True) -> Tuple[np.ndarray, np.ndarray]:
    frm = c.u16_array()
    to = c.u16_array()
    if len(frm) != len(to):
        raise DNAError("surjective mapping arrays differ in length")
    return frm, to


def parse_descriptor(data: bytes, layer: LayerIndex) -> Dict[str, object]:
    c = Cursor(data, layer.offset, layer.offset + layer.size)
    out: Dict[str, object] = {}
    out["name"] = c.string()
    out["archetype"] = c.u16()
    out["gender"] = c.u16()
    out["age"] = c.u16()
    n = c.u32()
    out["metadata"] = {c.string(): c.string() for _ in range(n)}
    out["translation_unit"] = c.u16()
    out["rotation_unit"] = c.u16()
    out["coordinate_system"] = (c.u16(), c.u16(), c.u16())
    out["lod_count"] = c.u16()
    out["max_lod"] = c.u16()
    out["complexity"] = c.string()
    out["db_name"] = c.string()
    return out


def parse_definition(data: bytes, layer: LayerIndex) -> Dict[str, object]:
    c = Cursor(data, layer.offset, layer.offset + layer.size)
    out: Dict[str, object] = {}
    out["lod_joint_mapping"] = _read_lod_mapping(c)
    out["lod_blend_shape_mapping"] = _read_lod_mapping(c)
    out["lod_animated_map_mapping"] = _read_lod_mapping(c)
    out["lod_mesh_mapping"] = _read_lod_mapping(c)

    def strings() -> List[str]:
        n = c.u32()
        return [c.string() for _ in range(n)]

    out["gui_controls"] = strings()
    out["raw_controls"] = strings()
    out["joint_names"] = strings()
    out["blend_shape_channels"] = strings()
    out["animated_maps"] = strings()
    out["mesh_names"] = strings()
    out["mesh_blend_shape_mapping"] = _read_surjective(c)
    out["joint_hierarchy"] = c.u16_array()
    out["neutral_joint_translations"] = c.vector3()
    out["neutral_joint_rotations"] = c.vector3()
    # Some files carry trailing mesh-region metadata; report leftover bytes.
    out["_trailing_bytes"] = c.remaining()
    return out


def _read_mesh_v25(c: Cursor, version: Tuple[int, int, int]) -> Mesh:
    """Parse one RawMesh starting at its size field (v2.2+ layout)."""
    mesh_start = c.pos
    size = c.u32()
    mesh_end = mesh_start + 4 + size
    if mesh_end > c.end:
        raise DNAError(f"mesh size {size} exceeds layer at pos {mesh_start}")
    positions = c.vector3()
    uvs = c.uv()
    normals = c.vector3()
    layouts = (c.u32_array(), c.u32_array(), c.u32_array())
    face_count = c.u32()
    faces: List[np.ndarray] = []
    for _ in range(face_count):
        faces.append(c.u32_array())
    max_inf = c.u16()
    sw_count = c.u32()
    weights: List[np.ndarray] = []
    joints: List[np.ndarray] = []
    for _ in range(sw_count):
        weights.append(c.f32_array())
        joints.append(c.u16_array())
    bs_count = c.u32()
    # Blend-shape targets are not needed for clothing fit. In v2.5+ each target
    # is preceded by a size word and may contain fixed-size delta records.
    # Instead of guessing, seek using mesh_end (the RawMesh size covers all fields).
    # But if there are no targets (or we can validate), report count and skip.
    if c.pos != mesh_end:
        c.pos = mesh_end
    return Mesh(positions=positions, uvs=uvs, normals=normals, layouts=layouts,
                faces=faces, max_influences=max_inf, weights=weights,
                joint_indices=joints, extra={"blend_shape_targets": bs_count,
                                            "declared_size": size,
                                            "start": mesh_start})


def parse_geometry(data: bytes, layer: LayerIndex, version: Tuple[int, int, int]) -> List[Mesh]:
    c = Cursor(data, layer.offset, layer.offset + layer.size)
    count = c.u32()
    meshes: List[Mesh] = []
    for _ in range(count):
        meshes.append(_read_mesh_v25(c, version))
    return meshes


def load_dna(path: str | Path, parse_meshes: bool = True) -> DNAFile:
    p = Path(path)
    data = p.read_bytes()
    ver, layers = read_header(data)
    dna = DNAFile(path=p, version=ver, layers=layers)
    desc = dna.layer("desc")
    defn = dna.layer("defn")
    geom = dna.layer("geom")
    if desc:
        dna.descriptor = parse_descriptor(data, desc)
    if defn:
        dna.definition = parse_definition(data, defn)
    if geom and parse_meshes:
        dna.meshes = parse_geometry(data, geom, ver)
    return dna


if __name__ == "__main__":
    import sys
    dna = load_dna(sys.argv[1])
    print("version", dna.version, "layers", [(l.id, l.offset, l.size) for l in dna.layers])
    print("descriptor", dna.descriptor)
    d = dna.definition
    print("joints", len(d["joint_names"]), d["joint_names"][:8])
    print("meshes", d["mesh_names"], "blend shapes", len(d["blend_shape_channels"]))
    for i, m in enumerate(dna.meshes):
        print(i, len(m.positions), len(m.faces), m.extra, "w0", len(m.weights[0]) if m.weights else 0)
