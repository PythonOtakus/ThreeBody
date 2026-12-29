r"""Build Bo (追随者) wardrobe geometry fitted to the real MetaHuman Bo skeleton.

Run:
    E:\Blender\blender.exe -b --factory-startup --python build_bo_wardrobe.py -- [--stage core|full|render|all]

Only writes inside ChaogeUE5/Stage/Characters/Wardrobe. The body used for fitting is a real
MetaHuman fixed-compatibility male-overweight mesh (Epic DNA inside the local
UE install), axially calibrated to the measured Bo skeleton landmarks.
"""
from __future__ import annotations

import json
import math
import os
import random
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import bo_dna  # noqa: E402

try:
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
except Exception as exc:  # allows pure-numpy data tests outside Blender
    bpy = None
    BVHTree = None
    Vector = None
    _BLENDER_IMPORT_ERROR = exc

TAU = math.tau
PI = math.pi

# Material tiles (4 columns x 2 rows of 512x1024 in a 2048x2048 atlas).
TILE_ROBE = 0
TILE_CLOAK = 1
TILE_HIDE = 2
TILE_LEATHER = 3
TILE_WRAPS = 4
TILE_SASH = 5
TILE_BRONZE = 6
TILE_DARK = 7
TILE_NAMES = ["Robe", "Cloak", "Hide", "Leather", "Wraps", "Sash", "Bronze", "Dark"]


def clamp(x, a=0.0, b=1.0):
    if isinstance(x, np.ndarray):
        return np.clip(x, a, b)
    return max(a, min(b, x))


def smoothstep(a: float, b: float, x):
    if a == b:
        return np.zeros_like(np.asarray(x, float)) if hasattr(x, "__len__") else 0.0
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def wrap_pi(a):
    return (a + PI) % TAU - PI


def vnoise(p: np.ndarray, seed: float = 0.0) -> np.ndarray:
    """Cheap deterministic smooth-ish 3D pseudo noise in [0,1]."""
    p = np.asarray(p, float)
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    n = (np.sin(x * 27.3 + y * 41.1 + z * 33.7 + seed) * 0.5 + 0.5) * 0.55
    n += (np.sin(x * 61.7 - y * 23.9 + z * 58.3 + seed * 2.1 + 1.3) * 0.5 + 0.5) * 0.30
    n += (np.sin(x * 117.1 + y * 91.3 - z * 73.9 + seed * 3.7 + 0.7) * 0.5 + 0.5) * 0.15
    return np.clip(n, 0.0, 1.0)


@dataclass
class Piece:
    name: str
    tile: int
    verts: np.ndarray                  # (N,3) model space metres, Blender right-handed
    tris: np.ndarray                   # (M,3) CCW outward in model space
    uv_local: np.ndarray               # (N,2) in [0,1] within the tile
    colors: Optional[np.ndarray] = None  # (N,4) linear multipliers
    weights: Optional[List[Dict[str, float]]] = None
    uv_rect: Tuple[float, float, float, float] = (0.025, 0.02, 0.95, 0.96)
    grime: float = 0.45
    hem_dirt: float = 0.0
    noise_seed: float = 1.0
    uv_flip_v: bool = False            # for hanging ribbons etc.
    normals: Optional[np.ndarray] = None

    def compute_normals(self) -> np.ndarray:
        v = self.verts
        t = self.tris
        n = np.zeros_like(v)
        a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
        fn = np.cross(b - a, c - a)
        for k in range(3):
            np.add.at(n, t[:, k], fn)
        ln = np.linalg.norm(n, axis=1, keepdims=True)
        ln[ln < 1e-12] = 1.0
        n = n / ln
        self.normals = n
        return n


class Builder:
    def __init__(self):
        self.body = bo_dna.load_body_reference(bo_dna.DNA_FIXED_MALE_OVW, "m_med_ovw")
        self.landmarks = bo_dna.load_bo_landmarks()
        self.body_pos, _, _ = bo_dna.warp_body_to_bo(self.body, self.landmarks)
        self.body_tris = bo_dna.body_triangles(self.body.faces)
        self.body_normals = self._vertex_normals(self.body_pos, self.body_tris)
        self.bvh = BVHTree.FromPolygons(self.body_pos.tolist(), self.body_tris.tolist(), all_triangles=True)
        # Sparse body weights (top 4, normalized) keyed by DNA joint index.
        self.body_w: List[Dict[int, float]] = []
        for j, w in self.body.weights:
            order = np.argsort(-w)[:4]
            ww = w[order]
            s = float(ww.sum()) or 1.0
            self.body_w.append({int(j[k]): float(ww[k] / s) for k in range(len(order)) if ww[k] > 1e-5})
        self.name_to_idx = {n: i for i, n in enumerate(self.body.joint_names)}
        self.pieces: List[Piece] = []
        self._low_body = None
        self._low_bvh = None

        # Bo arm landmark lines in model space (from measured Bo component transforms).
        self.joint = {k: np.array([-v[0], v[1], v[2]]) for k, v in
                      {kk: (np.asarray(vv) * 0.01) for kk, vv in self._bo_ue_landmarks().items()}.items()}
        self._build_radial_table()

    @staticmethod
    def _bo_ue_landmarks():
        lm = bo_dna.load_bo_landmarks()
        out = dict(lm)
        for k, v in list(lm.items()):
            if k.endswith("_l"):
                out.setdefault(k[:-2] + "_r", np.array([-v[0], v[1], v[2]]))
        return out

    @staticmethod
    def _vertex_normals(pos: np.ndarray, tris: np.ndarray) -> np.ndarray:
        n = np.zeros_like(pos)
        a, b, c = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
        fn = np.cross(b - a, c - a)
        for k in range(3):
            np.add.at(n, tris[:, k], fn)
        ln = np.linalg.norm(n, axis=1, keepdims=True)
        ln[ln < 1e-12] = 1.0
        return n / ln

    def _build_radial_table(self):
        nz, na = 61, 96
        zs = np.linspace(0.84, 1.36, nz)
        ang = np.linspace(0.0, TAU, na, endpoint=False)
        tab = np.zeros((nz, na), float)
        for i, z in enumerate(zs):
            for j, a in enumerate(ang):
                d = Vector((math.cos(a), math.sin(a), 0.0))
                loc, nrm, idx, dist = self.bvh.ray_cast(Vector((0.0, 0.0, float(z))), d, 1.2)
                if loc is None:
                    tab[i, j] = np.nan
                else:
                    tab[i, j] = math.hypot(loc.x, loc.y)
        # Fill missing values from angular/z neighbours.
        for _ in range(3):
            bad = np.isnan(tab)
            if not bad.any():
                break
            for i, j in zip(*np.where(bad)):
                vals = []
                for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ii = clamp(i + di, 0, nz - 1)
                    jj = (j + dj) % na
                    if not np.isnan(tab[int(ii), int(jj)]):
                        vals.append(tab[int(ii), int(jj)])
                if vals:
                    tab[i, j] = float(np.mean(vals))
        tab = np.nan_to_num(tab, nan=0.16)
        for _ in range(2):
            tab = 0.25 * np.roll(tab, 1, axis=1) + 0.5 * tab + 0.25 * np.roll(tab, -1, axis=1)
            tab2 = tab.copy()
            tab2[1:-1] = 0.25 * tab[:-2] + 0.5 * tab[1:-1] + 0.25 * tab[2:]
            tab = tab2
        self.rad_z0, self.rad_z1, self.rad_zs, self.rad_tab = 0.84, 1.36, zs, tab

    def torso_rad_meas(self, z: float, theta: float) -> float:
        zc = clamp(z, self.rad_z0, self.rad_z1)
        fz = (zc - self.rad_z0) / (self.rad_z1 - self.rad_z0) * (len(self.rad_zs) - 1)
        i0 = int(math.floor(fz)); i1 = min(i0 + 1, len(self.rad_zs) - 1); tz = fz - i0
        fa = ((theta % TAU) / TAU) * self.rad_tab.shape[1]
        j0 = int(math.floor(fa)) % self.rad_tab.shape[1]; j1 = (j0 + 1) % self.rad_tab.shape[1]; ta = fa - math.floor(fa)
        r00 = self.rad_tab[i0, j0]; r01 = self.rad_tab[i0, j1]
        r10 = self.rad_tab[i1, j0]; r11 = self.rad_tab[i1, j1]
        return (r00 * (1 - ta) + r01 * ta) * (1 - tz) + (r10 * (1 - ta) + r11 * ta) * tz

    def _ensure_low_body(self, ratio: float = 0.34):
        """Decimated copy of the body used only to build light conforming shells."""
        if self._low_body is not None:
            return
        if bpy is None:
            raise RuntimeError("Blender required to decimate fit body")
        me = bpy.data.meshes.new("_FitBodyTmp")
        me.from_pydata(self.body_pos.tolist(), [], self.body_tris.tolist())
        me.update()
        ob = bpy.data.objects.new("_FitBodyTmp", me)
        bpy.context.collection.objects.link(ob)
        mod = ob.modifiers.new("Dec", "DECIMATE")
        mod.decimate_type = 'COLLAPSE'
        mod.ratio = ratio
        mod.use_collapse_triangulate = True
        dg = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(dg)
        m2 = ev.to_mesh()
        m2.calc_loop_triangles()
        lv = np.array([v.co[:] for v in m2.vertices], float)
        lt = np.array([list(t.vertices) for t in m2.loop_triangles], np.int32)
        ev.to_mesh_clear()
        bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.meshes.remove(me)
        ln = self._vertex_normals(lv, lt)
        self._low_body = (lv, lt, ln)
        self._low_bvh = BVHTree.FromPolygons(lv.tolist(), lt.tolist(), all_triangles=True)
        print("FIT_BODY decimated", self.body_pos.shape, "->", lv.shape, lt.shape)

    def _low_ray(self, origin, direction, dist):
        return self._low_bvh.ray_cast(origin, direction, dist)

    # ---------- cloth radius profiles ----------
    def _yoke_params(self, z: float):
        # (z, rx, ry) shoulder slope -> neck opening, calibrated to stocky build.
        table = np.array([
            [1.335, self.torso_rad_meas(1.335, 0.0), 0.5 * (self.torso_rad_meas(1.335, PI / 2) + self.torso_rad_meas(1.335, -PI / 2))],
            [1.370, 0.254, 0.182],
            [1.405, 0.231, 0.166],
            [1.440, 0.180, 0.146],
            [1.470, 0.124, 0.120],
            [1.496, 0.099, 0.103],
        ])
        return float(np.interp(z, table[:, 0], table[:, 1])), float(np.interp(z, table[:, 0], table[:, 2]))

    def _superellipse_r(self, theta: float, rx: float, ry: float, p: float = 2.2) -> float:
        c, s = abs(math.cos(theta)), abs(math.sin(theta))
        return (c ** p / (rx ** p) + s ** p / (ry ** p)) ** (-1.0 / p)

    def cloth_radius_base(self, z: float, theta: float) -> float:
        """Torso/shoulder radius (no ease)."""
        if z <= 1.335:
            return self.torso_rad_meas(z, theta)
        w = float(smoothstep(1.335, 1.375, z))
        rx, ry = self._yoke_params(z)
        return (1 - w) * self.torso_rad_meas(1.335, theta) + w * self._superellipse_r(theta, rx, ry, 2.15)

    @staticmethod
    def polar(r: float, theta: float, z: float) -> np.ndarray:
        return np.array([r * math.cos(theta), r * math.sin(theta), z])

    # ---------- generic mesh helpers ----------
    @staticmethod
    def grid_tris(rows: int, cols: int, close_u: bool = False, close_v: bool = False) -> List[Tuple[int, int, int]]:
        tris = []
        rmax = rows if close_v else rows - 1
        cmax = cols if close_u else cols - 1
        for i in range(rmax):
            i2 = (i + 1) % rows
            for j in range(cmax):
                j2 = (j + 1) % cols
                a = i * cols + j; b = i * cols + j2; c = i2 * cols + j2; d = i2 * cols + j
                tris.append((a, b, c)); tris.append((a, c, d))
        return tris

    @staticmethod
    def orient_tris(verts: np.ndarray, tris: Sequence[Tuple[int, int, int]],
                    outward_fn: Callable[[np.ndarray, int], np.ndarray]) -> np.ndarray:
        out = []
        for tri in tris:
            a, b, c = verts[tri[0]], verts[tri[1]], verts[tri[2]]
            n = np.cross(b - a, c - a)
            ref = outward_fn((a + b + c) / 3.0, len(out))
            if float(np.dot(n, ref)) < 0.0:
                out.append((tri[0], tri[2], tri[1]))
            else:
                out.append(tri)
        return np.asarray(out, dtype=np.int32)

    @staticmethod
    def radial_ref(center_xy=(0.0, 0.0)):
        def fn(p, _):
            v = np.array([p[0] - center_xy[0], p[1] - center_xy[1], 0.0])
            if np.linalg.norm(v) < 1e-6:
                return np.array([0.0, 0.0, 1.0])
            return v
        return fn

    def add_piece(self, name: str, tile: int, verts: np.ndarray, tris, uv_local: np.ndarray,
                  weights: Optional[List[Dict[str, float]]] = None, **kw) -> Piece:
        verts = np.asarray(verts, float)
        tris = np.asarray(tris, np.int32)
        uv_local = np.asarray(uv_local, float)
        if uv_local.shape != (len(verts), 2):
            raise ValueError(f"{name}: uv shape {uv_local.shape} != {(len(verts), 2)}")
        p = Piece(name=name, tile=tile, verts=verts, tris=tris, uv_local=uv_local, weights=weights, **kw)
        p.compute_normals()
        self.pieces.append(p)
        return p

    # ---------- body weight helpers ----------
    def w_from_bvh(self, p: np.ndarray) -> Dict[int, float]:
        loc, nrm, tri_i, dist = self.bvh.find_nearest(Vector(p.tolist()), 1.0)
        if loc is None or tri_i is None:
            return {self.name_to_idx["pelvis"]: 1.0}
        tri = self.body_tris[tri_i]
        a, b, c = self.body_pos[tri[0]], self.body_pos[tri[1]], self.body_pos[tri[2]]
        q = np.array(loc)
        v0, v1, v2 = b - a, c - a, q - a
        d00, d01, d11 = float(v0 @ v0), float(v0 @ v1), float(v1 @ v1)
        d20, d21 = float(v2 @ v0), float(v2 @ v1)
        den = d00 * d11 - d01 * d01
        if abs(den) < 1e-12:
            bw = np.array([1.0, 0.0, 0.0])
        else:
            v = (d11 * d20 - d01 * d21) / den
            w = (d00 * d21 - d01 * d20) / den
            bw = np.clip(np.array([1.0 - v - w, v, w]), 0.0, 1.0)
            bw = bw / max(1e-9, bw.sum())
        out: Dict[int, float] = {}
        for k, vi in enumerate(tri):
            for ji, ww in self.body_w[int(vi)].items():
                out[ji] = out.get(ji, 0.0) + float(bw[k]) * ww
        return out

    def w_torso(self, p: np.ndarray) -> Dict[str, float]:
        x, y, z = float(p[0]), float(p[1]), float(p[2])
        if z >= 1.40:
            return {"spine_05": 0.62, "neck_01": 0.18, "clavicle_l" if x < 0 else "clavicle_r": 0.20}
        if z >= 1.30:
            t = (z - 1.30) / 0.10
            return {"spine_05": 0.55 + 0.07 * t, "spine_04": 0.35 - 0.12 * t, "spine_03": 0.10 - 0.03 * t,
                    ("clavicle_l" if x < 0 else "clavicle_r"): 0.10 * t}
        if z >= 1.18:
            t = (z - 1.18) / 0.12
            return {"spine_04": 0.45 + 0.10 * t, "spine_03": 0.40 - 0.10 * t, "spine_05": 0.15 * t, "spine_02": 0.15 * (1 - t)}
        if z >= 1.08:
            t = (z - 1.08) / 0.10
            return {"spine_03": 0.35 + 0.10 * t, "spine_02": 0.40, "spine_01": 0.25 - 0.10 * t}
        if z >= 0.95:
            t = (z - 0.95) / 0.13
            return {"spine_02": 0.32 * t, "spine_01": 0.38 + 0.10 * t, "pelvis": 0.62 - 0.42 * t}
        return self.w_skirt(p)

    def w_skirt(self, p: np.ndarray) -> Dict[str, float]:
        x, y, z = float(p[0]), float(p[1]), float(p[2])
        if z >= 0.94:
            return {"pelvis": 0.55, "spine_01": 0.45}
        t = clamp((0.94 - z) / (0.94 - 0.18), 0.0, 1.0)
        wR = float(smoothstep(-0.10, 0.10, x))  # model +X = character right
        wL = 1.0 - wR
        leg_total = 0.68 * (t ** 0.85)
        pelvis = 1.0 - leg_total
        calf_w = 0.35 * smoothstep(0.42, 0.0, t)  # lower skirt follows calves a bit
        out = {"pelvis": pelvis * 0.75, "spine_01": pelvis * 0.25}
        for suffix, side_w in (("l", wL), ("r", wR)):
            if side_w > 1e-4:
                out[f"thigh_{suffix}"] = leg_total * (1.0 - calf_w) * side_w
                if calf_w > 0:
                    out[f"calf_{suffix}"] = leg_total * calf_w * side_w
        return out

    def w_sleeve(self, p: np.ndarray, side: str, t: float) -> Dict[str, float]:
        # t along sleeve: 0 shoulder root, 1 ragged cuff (~2/3 forearm).
        if t < 0.16:
            a = t / 0.16
            return {"spine_05": 0.30 * (1 - a), f"clavicle_{side}": 0.35 * (1 - a) + 0.15,
                    f"upperarm_{side}": 0.35 + 0.45 * a, f"lowerarm_{side}": 0.15 * a}
        if t < 0.56:
            a = (t - 0.16) / 0.40
            return {f"clavicle_{side}": 0.15 * (1 - a), f"upperarm_{side}": 0.80 + 0.05 * a,
                    f"lowerarm_{side}": 0.05 + 0.15 * a}
        a = clamp((t - 0.56) / 0.26, 0.0, 1.0)
        return {f"upperarm_{side}": 0.85 * (1 - a), f"lowerarm_{side}": 0.15 + 0.85 * a}

    def to_idx_weights(self, wd: Dict[str, float]) -> Dict[int, float]:
        return {self.name_to_idx[k]: float(v) for k, v in wd.items() if v > 1e-6}

    # ---------- colour helper ----------
    def default_colors(self, p: Piece) -> np.ndarray:
        n = len(p.verts)
        if p.colors is not None:
            return np.asarray(p.colors, float).copy()
        v = p.verts
        # broad dirt + micro variation; more dirt toward the ground and in creases.
        low = (1.0 - smoothstep(0.10, 0.75, v[:, 2])) ** 1.5 * p.hem_dirt
        nn = vnoise(v, p.noise_seed)
        nn2 = vnoise(v * 2.7 + 3.1, p.noise_seed + 4.2)
        dirt = clamp(p.grime * (0.35 + 0.65 * nn) + low * (0.45 + 0.55 * nn2), 0.0, 0.92)
        # clean (1,1,1) -> dirty warm grey/brown
        dirty_rgb = np.array([0.56, 0.49, 0.40])
        col = np.ones((n, 4))
        col[:, :3] = 1.0 - dirt[:, None] * (1.0 - dirty_rgb[None, :])
        col[:, 3] = 1.0
        return col


# ============================================================================
# Core garment builders (part 1)
# ============================================================================

def build_robe(B: Builder):
    n_seg = 72
    thetas = np.linspace(0.0, TAU, n_seg, endpoint=False)
    # Slit centre: front-right thigh, theta = 48 deg (model +X right, +Y front).
    slit_c = math.radians(46.0)
    slit_half = math.radians(8.5)
    slit_top = 0.66

    def hem_z(th: float) -> float:
        a = wrap_pi(th)
        base = 0.215
        base += 0.030 * math.sin(3 * th + 0.7) + 0.018 * math.sin(7 * th + 2.0) + 0.012 * math.sin(13 * th + 0.2)
        # torn/uneven hem, a bit longer at the left-back panel
        base += 0.020 * math.exp(-((wrap_pi(th - 3.7)) ** 2) / 0.5)
        return max(0.165, base)

    def top_dip(th: float) -> float:
        d = wrap_pi(th - PI / 2)  # front = +90 deg
        return 0.095 * math.exp(-(d * d) / (2 * 0.42 * 0.42))

    # nominal row heights; bottom rows are replaced by ragged hem, top rows sag into V neck.
    z_rows = np.array([
        0.20, 0.25, 0.31, 0.38, 0.46, 0.54, 0.62, 0.70, 0.77, 0.83, 0.88, 0.92,
        0.95, 0.975, 1.00, 1.03, 1.06, 1.09, 1.12, 1.16, 1.20, 1.24, 1.28, 1.315,
        1.35, 1.385, 1.42, 1.452, 1.495
    ])
    n_rows = len(z_rows)

    def skirt_radius(z: float, th: float) -> float:
        base_hip = B.torso_rad_meas(0.93, th)
        rx, ry = 0.318, 0.272
        ell = B._superellipse_r(th, rx, ry, 2.15)
        # centre of skirt slightly forward like the belly, matching front prominence
        w = clamp((0.93 - z) / (0.93 - 0.20), 0.0, 1.0)
        w = w ** 0.9
        r = base_hip * (1 - w) + ell * w
        # Flare grows a bit extra toward the back/left for a wind-worn asymmetric cut.
        r += 0.018 * w * math.sin(2 * th + 0.4)
        return r

    def fold_radius(z: float, th: float) -> float:
        if z < 0.93:
            w = clamp((0.93 - z) / 0.70, 0.0, 1.0)
            amp = 0.020 * (w ** 0.8)
            f = 0.62 * math.sin(10 * th + 0.9 + 2.4 * (0.93 - z)) + 0.38 * math.sin(17 * th + 1.7 - 1.3 * (0.93 - z))
            # widen the slit edges into soft folds
            d = wrap_pi(th - slit_c)
            if abs(d) < 0.55:
                f += 0.7 * math.exp(-(d / 0.20) ** 2) * (w ** 0.5)
            return amp * f
        # torso: soft gathered pleats above/below the sash, plus quiet drape.
        g = math.exp(-((z - 1.075) / 0.085) ** 2)
        f = 0.0055 * g * math.sin(23 * th + 7.5 * z + 0.6)
        f += 0.0028 * math.sin(5 * th + 9.0 * z + 0.3)
        return f

    def robe_radius(z: float, th: float, ease: float = 0.017) -> float:
        if z < 0.93:
            r = skirt_radius(z, th) + ease + 0.006
        else:
            r = B.cloth_radius_base(z, th) + ease
        r += fold_radius(z, th)
        # opening flare at slit
        d = wrap_pi(th - slit_c)
        if abs(d) < 0.36 and z < slit_top + 0.08:
            k = float(smoothstep(slit_top + 0.08, 0.28, z))
            r += 0.040 * math.exp(-(d / 0.17) ** 2) * k
        return r

    verts = np.zeros((n_rows, n_seg, 3))
    col_norm = np.zeros((n_rows, n_seg))
    for j, th in enumerate(thetas):
        hz = hem_z(th)
        dip = top_dip(th)
        for i, zn in enumerate(z_rows):
            if i < 5:
                z = hz + (zn - 0.20) / (0.46 - 0.20) * (0.46 - hz)
            else:
                z = zn
            if zn > 1.34:
                z += dip * float(smoothstep(1.34, 1.495, zn))
            z = max(0.14, z)
            r = robe_radius(z, th)
            verts[i, j] = B.polar(r, th, z)
            col_norm[i, j] = (z - hz) / max(0.05, 1.49 - hz)

    all_verts = verts.reshape(-1, 3)
    quads = []
    for i in range(n_rows - 1):
        for j in range(n_seg):
            j2 = (j + 1) % n_seg
            # slit removal on lower rows
            midz = 0.25 * (verts[i, j, 2] + verts[i, j2, 2] + verts[i + 1, j, 2] + verts[i + 1, j2, 2])
            midt = 0.5 * (thetas[j] + (thetas[j2] if j2 > j else TAU))
            slit_hw = slit_half * clamp((slit_top - midz) / 0.30, 0.0, 1.0) ** 0.72 + 0.010
            if midz < slit_top and abs(wrap_pi(midt - slit_c)) < slit_hw:
                continue
            quads.append((i * n_seg + j, i * n_seg + j2, (i + 1) * n_seg + j2, (i + 1) * n_seg + j))
    tris0 = []
    for a, b, c, d in quads:
        tris0.append((a, b, c)); tris0.append((a, c, d))
    tris = B.orient_tris(all_verts, tris0, B.radial_ref())
    uv = np.stack([np.tile(thetas / TAU, n_rows), 1.0 - col_norm.reshape(-1)], axis=1)
    uv[:, 0] = uv[:, 0] % 1.0
    uv[(np.abs(uv[:, 0] - 1.0) < 1e-9), 0] = 0.999
    weights = []
    for v in all_verts:
        weights.append(B.to_idx_weights(B.w_torso(v)))
    B.add_piece("Robe_Body", TILE_ROBE, all_verts, tris, uv, weights=weights, grime=0.42, hem_dirt=0.72, noise_seed=1.7)

    # ---- hem frays/tatters ----
    rng = random.Random(11)
    for k in range(16):
        th = (k / 16.0) * TAU + rng.uniform(-0.08, 0.08)
        if abs(wrap_pi(th - slit_c)) < 0.22:
            th += 0.34
        hz = hem_z(th) + 0.008
        ln = rng.uniform(0.045, 0.105)
        wd = rng.uniform(0.016, 0.032)
        nrow = 4
        vv, uu = [], []
        for a in range(nrow):
            t = a / (nrow - 1)
            z = hz - ln * t
            r = robe_radius(hz, th) + 0.004 + 0.010 * math.sin(t * 2.5 + k * 0.7) * t
            th2 = th + 0.035 * math.sin(t * 3.0 + k) * t
            side_ang = th2 + (wd / max(0.25, r)) * 0.5
            for b, (s, wsc) in enumerate(((-1.0, 1.0), (1.0, 1.0))):
                rr = r + (0.008 if b else 0.0)
                # taper towards a point at the tip
                width_scale = 1.0 - 0.82 * (t ** 1.2)
                thv = th2 + s * (wd * width_scale / max(0.25, r)) * 0.5
                vv.append(B.polar(rr + 0.003 * math.sin(k * 1.3 + t * 5), thv, z))
                uu.append([0.5 + s * 0.5, 1.0 - t])
        vv = np.array(vv)
        tt = []
        for a in range(nrow - 1):
            i0 = a * 2
            tt += [(i0, i0 + 1, i0 + 3), (i0, i0 + 3, i0 + 2)]
        out_fn = B.radial_ref()
        tt = B.orient_tris(vv, tt, out_fn)
        wts = [B.to_idx_weights(B.w_skirt(v)) for v in vv]
        uv_l = np.array(uu)
        B.add_piece(f"Robe_Fray_{k}", TILE_ROBE, vv, tt, uv_l, weights=wts, grime=0.58, hem_dirt=0.95, noise_seed=2.0 + k)

    # ---- crossed collar bands on chest ----
    def torso_surface(th: float, z: float, offset: float) -> np.ndarray:
        r = B.cloth_radius_base(z, th) + 0.018 + fold_radius(z, th) + offset
        return B.polar(r, th, z)

    def build_ribbon_on_torso(name, path_pts, width, offset, tile, side_flip=1.0, grime=0.35, extra_n=26):
        # path_pts: list of (theta_rad, z)
        p = np.array(path_pts, float)
        ts = np.linspace(0, 1, extra_n)
        # smooth interpolation of angle & z along control points
        c_idx = np.linspace(0, len(p) - 1, len(p))
        ths = np.interp(ts * (len(p) - 1), c_idx, p[:, 0])
        zs = np.interp(ts * (len(p) - 1), c_idx, p[:, 1])
        # gentle smoothing
        for _ in range(2):
            ths[1:-1] = 0.25 * ths[:-2] + 0.5 * ths[1:-1] + 0.25 * ths[2:]
            zs[1:-1] = 0.25 * zs[:-2] + 0.5 * zs[1:-1] + 0.25 * zs[2:]
        left, right, uv = [], [], []
        for t, th, z in zip(ts, ths, zs):
            r = B.cloth_radius_base(z, th) + 0.018 + fold_radius(z, th) + offset
            c = B.polar(r, th, z)
            n = np.array([math.cos(th), math.sin(th), 0.0])
            # tangent along path
            r2 = B.cloth_radius_base(z, th + 0.01) + 0.018 + fold_radius(z, th + 0.01) + offset
            d1 = B.polar(r2, th + 0.01, z + 0.005) - c
            tang = d1 / max(1e-9, np.linalg.norm(d1))
            side = np.cross(n, tang)
            side /= max(1e-9, np.linalg.norm(side))
            w2 = width * 0.5 * side_flip
            left.append(c + side * w2); right.append(c - side * w2)
            uv.append([0.0, 1 - t]); uv.append([1.0, 1 - t])
        vv = np.array(left + right).reshape(-1, 3) if False else np.empty((len(ts) * 2, 3))
        # interleaved left/right per row
        vv = np.empty((len(ts) * 2, 3)); uvs = np.empty((len(ts) * 2, 2))
        for i in range(len(ts)):
            vv[2 * i] = left[i]; vv[2 * i + 1] = right[i]
            uvs[2 * i] = (0.0, 1 - ts[i]); uvs[2 * i + 1] = (1.0, 1 - ts[i])
        tt = []
        for i in range(len(ts) - 1):
            a = 2 * i; b = a + 1; c = 2 * (i + 1) + 1; d = 2 * (i + 1)
            tt += [(a, b, c), (a, c, d)]
        tt = B.orient_tris(vv, tt, lambda q, _: np.array([math.cos(np.arctan2(q[1], q[0])), math.sin(np.arctan2(q[1], q[0])), 0.15]))
        wts = [B.to_idx_weights(B.w_torso(v)) for v in vv]
        B.add_piece(name, tile, vv, tt, uvs, weights=wts, grime=grime, noise_seed=3.3, uv_rect=(0.02, 0.02, 0.96, 0.96))
        return vv

    # inner pale linen collar edge (narrow), crossing under outer band
    build_ribbon_on_torso(
        "Collar_Inner_L", [(math.radians(112), 1.445), (math.radians(92), 1.31), (math.radians(74), 1.13)],
        0.036, 0.0075, TILE_WRAPS, grime=0.50)
    build_ribbon_on_torso(
        "Collar_Inner_R", [(math.radians(68), 1.445), (math.radians(88), 1.31), (math.radians(106), 1.13)],
        0.036, 0.0065, TILE_WRAPS, grime=0.50)
    # outer robe collar band (right-over-left crossing)
    build_ribbon_on_torso(
        "Collar_Outer_L", [(math.radians(118), 1.475), (math.radians(96), 1.36), (math.radians(77), 1.20), (math.radians(65), 1.09)],
        0.050, 0.014, TILE_ROBE, grime=0.38)
    build_ribbon_on_torso(
        "Collar_Outer_R", [(math.radians(62), 1.475), (math.radians(84), 1.36), (math.radians(103), 1.20), (math.radians(115), 1.09)],
        0.050, 0.020, TILE_ROBE, grime=0.38)

    # ---- worn patches on skirt (pale hemp + dark cloth) ----
    def skirt_patch(name, th0, z0, dth, dz, tile, offset=0.008, grime=0.35):
        nu, nv = 6, 7
        vv, uvs = [], []
        for iu in range(nu):
            for iv in range(nv):
                u = iu / (nu - 1); v = iv / (nv - 1)
                th = th0 + (u - 0.5) * dth
                z = z0 + (v - 0.5) * dz
                # round the corners slightly
                corner = (abs(u - 0.5) * 2) ** 5 + (abs(v - 0.5) * 2) ** 5
                if corner > 1.18:
                    th = th0 + (u - 0.5) * dth * 0.94
                    z = z0 + (v - 0.5) * dz * 0.94
                r = robe_radius(z, th) + offset + 0.0015 * math.sin(iu * 1.7 + iv * 2.3)
                vv.append(B.polar(r, th, z)); uvs.append([u, 1 - v])
        tt = []
        for iu in range(nu - 1):
            for iv in range(nv - 1):
                a = iu * nv + iv; b = (iu + 1) * nv + iv; c = (iu + 1) * nv + iv + 1; d = iu * nv + iv + 1
                tt += [(a, b, c), (a, c, d)]
        vv = np.array(vv); tt = B.orient_tris(vv, tt, B.radial_ref())
        wts = [B.to_idx_weights(B.w_skirt(v)) for v in vv]
        B.add_piece(name, tile, vv, tt, np.array(uvs), weights=wts, grime=grime, noise_seed=5.5,
                    uv_rect=(0.02, 0.02, 0.55, 0.55))
        # stitches (dashes) around patch border, raised slightly
        dashes_v, dashes_t, dash_u = [], [], []
        border = []
        for k in range(nu):
            border.append((k / (nu - 1), 0.0))
        for k in range(1, nv):
            border.append((1.0, k / (nv - 1)))
        for k in range(1, nu):
            border.append((1.0 - k / (nu - 1), 1.0))
        for k in range(1, nv - 1):
            border.append((0.0, 1.0 - k / (nv - 1)))
        step = 2
        for k in range(0, len(border) - 1, step):
            (u0, v0), (u1, v1) = border[k], border[min(k + 1, len(border) - 1)]
            um, vm = (u0 + u1) * 0.5, (v0 + v1) * 0.5
            du, dv = u1 - u0, v1 - v0
            ln = math.hypot(du, dv) or 1.0
            px, py = -dv / ln, du / ln
            base = len(dashes_v)
            for (cu, cv, sw) in ((um - du * 0.32 + px * 0.012, vm - dv * 0.32 + py * 0.012, -1),
                                 (um - du * 0.32 - px * 0.012, vm - dv * 0.32 - py * 0.012, 1),
                                 (um + du * 0.32 + px * 0.012, vm + dv * 0.32 + py * 0.012, -1),
                                 (um + du * 0.32 - px * 0.012, vm + dv * 0.32 - py * 0.012, 1)):
                th = th0 + (cu - 0.5) * dth; z = z0 + (cv - 0.5) * dz
                rr = robe_radius(z, th) + offset + 0.0045
                dashes_v.append(B.polar(rr, th, z)); dash_u.append([0.5 + sw * 0.1, 0.5 + cv * 0.2])
            dashes_t += [(base, base + 1, base + 3), (base, base + 3, base + 2)]
        if dashes_v:
            dv_arr = np.array(dashes_v); dt_arr = B.orient_tris(dv_arr, dashes_t, B.radial_ref())
            wt = [B.to_idx_weights(B.w_skirt(v)) for v in dv_arr]
            col = np.tile(np.array([[1.0, 0.96, 0.88, 1.0]]), (len(dv_arr), 1))
            B.add_piece(f"{name}_Stitch", tile, dv_arr, dt_arr, np.array(dash_u), colors=col, weights=wt,
                        noise_seed=6.1, uv_rect=(0.02, 0.02, 0.25, 0.25))

    skirt_patch("Robe_Patch_L", math.radians(132), 0.60, math.radians(24), 0.145, TILE_WRAPS, 0.0095, 0.42)
    skirt_patch("Robe_Patch_Back", math.radians(262), 0.72, math.radians(27), 0.17, TILE_ROBE, 0.008, 0.46)


def build_sleeves(B: Builder):
    for side, sx in (("l", -1.0), ("r", 1.0)):
        sh = B.joint[f"upperarm_{side}"].copy()
        el = B.joint[f"lowerarm_{side}"].copy()
        wr = B.joint[f"hand_{side}"].copy()
        # Shoulder root starts slightly inside the torso for a hidden seam under the cloak.
        p_root = np.array([sh[0] * 0.84, sh[1] * 1.0 - 0.005, sh[2] - 0.012])
        p_mid1 = sh + 0.38 * (el - sh)
        p_mid2 = sh + 0.72 * (el - sh)
        p_mid3 = el + 0.22 * (wr - el)
        p_cuff = el + 0.58 * (wr - el)
        ctrl = np.array([p_root, sh + 0.04 * (el - sh), p_mid1, p_mid2, el, p_mid3, p_cuff])
        # Catmull-Rom through control points.
        def catmull(P, n):
            P = np.vstack([P[0] + (P[0] - P[1]), P, P[-1] + (P[-1] - P[-2])])
            out = []
            for k in range(n):
                u = k / (n - 1) * (len(P) - 3)
                i = int(min(len(P) - 4, math.floor(u))); t = u - i
                p0, p1, p2, p3 = P[i:i + 4]
                out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
            return np.array(out)

        n_path, n_seg = 20, 20
        centers = catmull(ctrl, n_path)
        ts = np.linspace(0.0, 1.0, n_path)
        rng = random.Random(37 + (1 if sx > 0 else 0))
        # Frame along path.
        rings = np.zeros((n_path, n_seg, 3))
        uvrows = []
        weights = []
        for i in range(n_path):
            t = ts[i]
            c = centers[i]
            T = centers[min(i + 1, n_path - 1)] - centers[max(i - 1, 0)]
            T /= max(1e-9, np.linalg.norm(T))
            F = np.array([0.0, 1.0, 0.0]) - T * T[1]
            if np.linalg.norm(F) < 0.2:
                F = np.array([0.0, 0.0, 1.0]) - T * T[2]
            F /= np.linalg.norm(F)
            S = np.cross(T, F)
            S /= np.linalg.norm(S)
            # Radius profile: loose shoulder, fitted upper arm, slightly flared torn cuff.
            prof = np.interp(t, [0.0, 0.12, 0.26, 0.45, 0.58, 0.74, 0.9, 1.0],
                             [0.094, 0.089, 0.079, 0.074, 0.079, 0.076, 0.084, 0.093])
            # ensure it clears the real body arm surface
            for j in range(n_seg):
                a = j / n_seg * TAU
                d = S * math.cos(a) + F * math.sin(a)
                rb = prof
                # soft cloth wrinkle ridges
                rb += 0.0038 * math.sin(6.0 * a + 21.0 * t + (0.9 if sx > 0 else 0.0)) * (0.4 + 0.6 * t)
                rb += 0.0025 * math.sin(3.0 * a - 11.0 * t + 0.5)
                tt_pos = t
                if i == n_path - 1:
                    tt_pos = t + rng.uniform(0.015, 0.14) * (0.5 + 0.5 * math.sin(a * 3 + 0.6))
                elif i == n_path - 2:
                    tt_pos = t + rng.uniform(-0.02, 0.04)
                tt_pos = clamp(tt_pos, 0, 1.07)
                c2 = c
                if tt_pos > 1.0:
                    c2 = c + T * ((tt_pos - 1.0) * 0.42)
                # gravity sag on underside of sleeve
                sag = -0.013 * max(0.0, -math.sin(a)) * (0.3 + 0.7 * t)
                rings[i, j] = c2 + d * rb + np.array([0.0, 0.0, sag])
                uvrows.append([j / n_seg, 1.0 - t])
            for j in range(n_seg):
                weights.append(B.to_idx_weights(B.w_sleeve(rings[i, j], side, t)))
        verts = rings.reshape(-1, 3)
        # quads: rows increase from shoulder (inside torso) to cuff; outward orientation fixed by path axis.
        tris0 = []
        for i in range(n_path - 1):
            for j in range(n_seg):
                j2 = (j + 1) % n_seg
                a = i * n_seg + j; b = i * n_seg + j2; c = (i + 1) * n_seg + j2; d = (i + 1) * n_seg + j
                tris0 += [(a, b, c), (a, c, d)]

        def sleeve_out(q, _):
            # nearest centerline point outward
            k = int(np.argmin(((centers - q[None, :]) ** 2).sum(1)))
            return q - centers[k]
        tris = B.orient_tris(verts, tris0, sleeve_out)
        uv = np.array(uvrows)
        # local v should span 0..1 with ragged cuff ignored
        uv[:, 1] = np.clip(uv[:, 1], 0.0, 1.0)
        B.add_piece(f"Robe_Sleeve_{side}", TILE_ROBE, verts, tris, uv, weights=weights, grime=0.40, hem_dirt=0.55,
                    noise_seed=8.2 + (2 if sx > 0 else 0))
        # ragged hanging cloth strips on cuff
        for k in range(5):
            ja = int(rng.uniform(0.1, 0.9) * n_seg) if False else [4, 7, 10, 13, 16][k] + (1 if sx > 0 else 0)
            a = ja / n_seg * TAU
            c = centers[-1] + (sx * 0.0)
            T = centers[-1] - centers[-3]; T /= np.linalg.norm(T)
            F = np.array([0.0, 1.0, 0.0]) - T * T[1]; F /= np.linalg.norm(F); S = np.cross(T, F)
            base_dir = S * math.cos(a) + F * math.sin(a)
            base = centers[-1] + base_dir * 0.086 + np.array([0, 0, -0.02])
            ln = rng.uniform(0.05, 0.095)
            wd = rng.uniform(0.018, 0.03)
            across = np.cross(T, base_dir); across /= max(1e-8, np.linalg.norm(across))
            vv, uu = [], []
            for a_i in range(4):
                tt = a_i / 3.0
                cc = base + T * (0.035 + ln * tt * 0.55) + np.array([0, 0, -ln * tt]) + base_dir * (0.012 * math.sin(tt * 2.2 + k))
                wsp = wd * (1.0 - 0.8 * tt ** 1.3)
                vv += [cc + across * wsp * 0.5, cc - across * wsp * 0.5]
                uu += [[1.0, 1 - tt], [0.0, 1 - tt]]
            vv = np.array(vv)
            tt_f = []
            for a_i in range(3):
                i0 = a_i * 2
                tt_f += [(i0, i0 + 1, i0 + 3), (i0, i0 + 3, i0 + 2)]
            tt_f = B.orient_tris(vv, tt_f, lambda q, _: q - c)
            wt = [B.to_idx_weights({f"lowerarm_{side}": 1.0}) for _ in range(len(vv))]
            B.add_piece(f"Robe_SleeveFray_{side}_{k}", TILE_ROBE, vv, tt_f, np.array(uu), weights=wt,
                        grime=0.55, hem_dirt=0.7, noise_seed=9.0 + k)


def _conform_shell(B: Builder, name: str, vtx_pred: Callable[[np.ndarray], bool], tri_pred: Optional[Callable[[np.ndarray], bool]],
                   offset_fn: Callable[[np.ndarray, np.ndarray], np.ndarray], tile: int, uv_fn: Callable[[np.ndarray], np.ndarray],
                   **kw) -> Optional[Piece]:
    """Build a light shell from decimated body triangles offset along normals.

    Bind weights are transferred from the full-resolution real body surface.
    """
    B._ensure_low_body(0.34)
    pos, btris, bnrm = B._low_body
    sel_v = np.array([vtx_pred(pos[i]) for i in range(len(pos))])
    tlist = []
    for ti, tri in enumerate(btris):
        if sel_v[tri[0]] and sel_v[tri[1]] and sel_v[tri[2]]:
            c = pos[tri].mean(axis=0)
            if tri_pred is None or tri_pred(c):
                tlist.append(tri)
    if not tlist:
        print("WARN no triangles for", name)
        return None
    tris_src = np.array(tlist, np.int32)
    used, inv = np.unique(tris_src.reshape(-1), return_inverse=True)
    tris = inv.reshape(-1, 3).astype(np.int32)
    base = pos[used]
    nrm = bnrm[used]
    newp = base + nrm * offset_fn(base, nrm)[:, None]
    # optional post-deform flatten for soles etc.
    if "post_fn" in kw:
        pf = kw.pop("post_fn"); newp = pf(newp)
    # ensure CCW outward in model space
    tt = []
    for tri in tris:
        a, b, c = newp[tri[0]], newp[tri[1]], newp[tri[2]]
        fn = np.cross(b - a, c - a)
        out = (nrm[tri[0]] + nrm[tri[1]] + nrm[tri[2]]) / 3.0
        tt.append(tuple(tri) if float(fn @ out) >= 0 else (int(tri[0]), int(tri[2]), int(tri[1])))
    uv = np.asarray(uv_fn(newp), float)
    weights = [B.w_from_bvh(q) for q in newp]
    return B.add_piece(name, tile, newp, np.array(tt), uv, weights=weights, **kw)


def build_wraps_and_boots(B: Builder):
    pos = B.body_pos
    # Limb landmark axes for region selection.
    for side, sx in (("l", -1.0), ("r", 1.0)):
        el = B.joint[f"lowerarm_{side}"]
        wr = B.joint[f"hand_{side}"]
        arm_len = float(np.linalg.norm(wr - el))
        axis = (wr - el) / arm_len

        def arm_pred_single(p, sx=sx, el=el, wr=wr, axis=axis, arm_len=arm_len):
            if p[0] * sx <= 0.0:
                return False
            rel = p - el
            t = float(rel @ axis) / arm_len
            perp = rel - axis * (rel @ axis)
            return 0.22 <= t <= 0.92 and np.linalg.norm(perp) < 0.095
        # Note: wrist axis passes through hand; forearm radius < 0.09.

        def arm_offset(base, nrm, el=el, wr=wr, axis=axis, arm_len=arm_len):
            rel = base - el
            t = (rel @ axis) / arm_len
            # diagonal bandage ridges along the forearm
            ridge = 0.5 + 0.5 * np.sin((t * 11.0) * TAU + rel[:, 1] * 26.0 + rel[:, 0] * 9.0)
            ridge = ridge ** 2.2
            out = 0.0068 + 0.0038 * ridge
            # slightly thicker at elbow end
            out += 0.0018 * smoothstep(0.45, 0.25, t)
            return out

        def arm_uv(p, el=el, wr=wr, axis=axis, arm_len=arm_len, sx=sx):
            rel = p - el
            t = np.clip((rel @ axis) / arm_len, 0, 1)
            perp = rel - t[:, None] * axis[None, :]
            up = np.array([0.0, 0.0, 1.0])
            uax = np.cross(axis, up); uax /= max(1e-8, np.linalg.norm(uax)); vax = np.cross(axis, uax)
            ang = np.arctan2(perp @ vax, perp @ uax) / TAU + 0.5
            return np.stack([ang, 1.0 - (t - 0.2) / 0.75], axis=1)

        _conform_shell(B, f"Wrap_Forearm_{side}", arm_pred_single, None, arm_offset, TILE_WRAPS, arm_uv,
                       grime=0.46, hem_dirt=0.35, noise_seed=12.0 + (2 if sx > 0 else 0), uv_rect=(0.03, 0.03, 0.94, 0.94))

        # ---- shin wraps (ankle up to below knee) ----
        leg_cx = 0.115 * sx

        def leg_pred(p, sx=sx):
            if p[0] * sx <= 0.015:
                return False
            return 0.135 <= p[2] <= 0.54 and abs(p[0] - sx * 0.115) < 0.125 and -0.13 < p[1] < 0.13

        def leg_offset(base, nrm):
            z = base[:, 2]
            ridge = 0.5 + 0.5 * np.sin(z * 190.0 + base[:, 1] * 34.0 + base[:, 0] * 16.0)
            ridge = ridge ** 2.4
            out = 0.0078 + 0.0045 * ridge
            out += 0.0020 * smoothstep(0.24, 0.135, z)  # thicker above boot
            return out

        def leg_uv(p):
            x = p[:, 0] - leg_cx
            ang = np.arctan2(x, p[:, 1]) / TAU + 0.5
            return np.stack([ang, 1.0 - (p[:, 2] - 0.135) / 0.405], axis=1)

        _conform_shell(B, f"Wrap_Shin_{side}", leg_pred, None, leg_offset, TILE_WRAPS, leg_uv,
                       grime=0.52, hem_dirt=0.78, noise_seed=14.0 + (2 if sx > 0 else 0), uv_rect=(0.03, 0.02, 0.94, 0.96))

        # ---- soft old leather boots (conforming foot shell, flattened sole) ----
        def boot_pred(p, sx=sx):
            if p[0] * sx <= 0.015:
                return False
            return p[2] <= 0.138 and -0.105 <= p[1] <= 0.235 and abs(p[0]) < 0.25

        def boot_offset(base, nrm):
            z = base[:, 2]
            out = 0.0125 + 0.0030 * smoothstep(0.11, 0.03, z)
            # ankle cuff slightly thicker
            out += 0.0035 * smoothstep(0.10, 0.135, z)
            return out

        def boot_post(p):
            q = p.copy()
            # flatten sole to ground plane while keeping rounded toe cap
            sole = q[:, 2] < 0.016
            q[sole, 2] = 0.006
            return q

        def boot_uv(p):
            ang = np.arctan2(p[:, 0] - sx * 0.115, p[:, 1] - 0.02) / TAU + 0.5
            return np.stack([ang, 1.0 - np.clip(p[:, 2] / 0.14, 0, 1)], axis=1)

        _conform_shell(B, f"Boot_{side}", boot_pred, None, boot_offset, TILE_LEATHER, boot_uv,
                       grime=0.58, hem_dirt=0.90, noise_seed=16.0 + (2 if sx > 0 else 0), uv_rect=(0.03, 0.03, 0.94, 0.94),
                       post_fn=boot_post)
        # boot sole rim (dark leather) + ankle strap with tiny bronze stud
        # ankle strap: ring around body at z ~0.118 using measured radial hit around leg
        nseg = 28
        zc = 0.118
        # center of shin at this height
        cx = sx * 0.115; cy = 0.012
        vv, uvs = [], []
        for row, dz in enumerate((-0.013, 0.013)):
            for j in range(nseg):
                a = j / nseg * TAU
                o = Vector((cx, cy, zc + dz))
                d = Vector((math.cos(a), math.sin(a), 0.0))
                loc, _, _, _ = B.bvh.ray_cast(o, d, 0.25)
                if loc is None:
                    r = 0.065
                else:
                    r = math.hypot(loc.x - cx, loc.y - cy)
                rr = r + 0.0215
                vv.append([cx + rr * math.cos(a), cy + rr * math.sin(a), zc + dz])
                uvs.append([j / nseg, row])
        vv = np.array(vv)
        tt0 = []
        for j in range(nseg):
            j2 = (j + 1) % nseg
            tt0 += [(j, j2, nseg + j2), (j, nseg + j2, nseg + j)]
        tt = B.orient_tris(vv, tt0, lambda q, _: np.array([q[0] - cx, q[1] - cy, 0.0]))
        wts = [B.to_idx_weights({"foot_" + side: 0.75, "calf_" + side: 0.25}) for _ in vv]
        B.add_piece(f"Boot_Strap_{side}", TILE_LEATHER, vv, tt, np.array(uvs), weights=wts, grime=0.55,
                    noise_seed=18.1, uv_rect=(0.03, 0.03, 0.5, 0.5))
        # bronze ankle stud on outer side
        ang_out = 0.0 if sx > 0 else PI
        c = np.array([cx + 0.086 * sx, cy + 0.012, zc])
        add_lathe_stud(B, f"Boot_Stud_{side}", c, np.array([sx, 0.0, 0.0]), 0.011, 0.007, TILE_BRONZE,
                       B.to_idx_weights({"foot_" + side: 0.8, "calf_" + side: 0.2}))


def add_lathe_stud(B: Builder, name: str, center: np.ndarray, normal: np.ndarray, radius: float, height: float, tile: int,
                   weights: Dict[int, float], nseg: int = 12, rings: int = 4):
    """Small domed rivet/stud oriented along normal, sitting on a surface."""
    n = normal / max(1e-9, np.linalg.norm(normal))
    up = np.array([0.0, 0.0, 1.0])
    if abs(float(n @ up)) > 0.95:
        up = np.array([1.0, 0.0, 0.0])
    u = np.cross(up, n); u /= np.linalg.norm(u); v = np.cross(n, u)
    vv, uvs = [], []
    for ir in range(rings + 1):
        t = ir / rings
        rr = radius * math.cos(t * PI / 2) ** 0.65
        zz = height * math.sin(t * PI / 2)
        for j in range(nseg):
            a = j / nseg * TAU
            vv.append(center + u * (rr * math.cos(a)) + v * (rr * math.sin(a)) + n * zz)
            uvs.append([j / nseg, t])
    vv = np.array(vv)
    tt0 = []
    for ir in range(rings):
        for j in range(nseg):
            j2 = (j + 1) % nseg
            a = ir * nseg + j; b = ir * nseg + j2; c = (ir + 1) * nseg + j2; d = (ir + 1) * nseg + j
            tt0 += [(a, b, c), (a, c, d)]
    tt = B.orient_tris(vv, tt0, lambda q, _: q - center + n * 0.02)
    B.add_piece(name, tile, vv, tt, np.array(uvs), weights=[weights.copy() for _ in vv], grime=0.25,
                noise_seed=21.0, uv_rect=(0.05, 0.05, 0.45, 0.45))


def build_sash_and_belt(B: Builder):
    nseg = 72
    belt_w = {"pelvis": 0.65, "spine_01": 0.35}

    def w_const(d):
        return B.to_idx_weights(d)

    def sash_radius(z, th, layer=0):
        return B.cloth_radius_base(clamp(z, 0.86, 1.36), th) + 0.017 + 0.010 + layer * 0.0038 + \
            0.0045 * math.sin(11 * th + 4.0 * z + layer) + 0.0022 * math.sin(23 * th - 7 * z + 1.2)

    # Three overlapping sash folds (rust red cloth).
    for layer, (z0, z1) in enumerate(((0.990, 1.050), (1.028, 1.080), (1.055, 1.105))):
        nz = 5
        vv, uvs = [], []
        for iz, t in enumerate(np.linspace(0, 1, nz)):
            for j, th in enumerate(np.linspace(0, TAU, nseg, endpoint=False)):
                z = z0 + (z1 - z0) * t + 0.008 * math.sin(th + layer * 1.1) + 0.004 * math.sin(3 * th + 0.4)
                r = sash_radius(z, th, layer)
                vv.append(B.polar(r, th, z))
                uvs.append([j / nseg * 1.0, 1 - t])
        vv = np.array(vv)
        tt0 = B.grid_tris(nz, nseg, close_u=True)
        tt = B.orient_tris(vv, tt0, B.radial_ref())
        wts = [B.to_idx_weights({"pelvis": 0.62, "spine_01": 0.38}) for _ in vv]
        B.add_piece(f"Sash_Fold_{layer}", TILE_SASH, vv, tt, np.array(uvs), weights=wts, grime=0.38,
                    noise_seed=31.0 + layer, uv_rect=(0.02, 0.02, 0.96, 0.32))

    # Knot on left-front (theta = 118 deg).
    th_k = math.radians(116.0)
    z_k = 1.045
    r_k = sash_radius(z_k, th_k, 2) + 0.014
    ck = B.polar(r_k, th_k, z_k)
    nk = np.array([math.cos(th_k), math.sin(th_k), 0.0])
    tk = np.array([-math.sin(th_k), math.cos(th_k), 0.0])
    # knot made from two wrapped elliptical lumps + central band
    def blob(name, c, ax, ay, az, tile, wts, grime=0.4, nseg_b=18, nring=10, ridges=0.0):
        vv, uvs = [], []
        for ir in range(nring + 1):
            ph = -PI / 2 + PI * ir / nring
            for j in range(nseg_b):
                la = j / nseg_b * TAU
                rr = 1.0 + ridges * math.sin(3 * la + ir * 0.7)
                x = math.cos(ph) * math.cos(la) * ax * rr
                y = math.cos(ph) * math.sin(la) * ay * rr
                z = math.sin(ph) * az
                vv.append(c + ax_dir * x + ay_dir * y + az_dir * z)
                uvs.append([j / nseg_b, ir / nring])
        return np.array(vv), np.array(uvs)

    ax_dir = tk; ay_dir = nk; az_dir = np.array([0.0, 0.0, 1.0])
    vv, uvs = blob("knot", ck, 0.052, 0.032, 0.038, TILE_SASH, None, ridges=0.10)
    tt0 = B.grid_tris(11, 18, close_u=True, close_v=False)
    # poles duplicated -> fix cap by orientation only
    tt = B.orient_tris(vv, np.array(tt0), lambda q, _: q - ck)
    B.add_piece("Sash_Knot", TILE_SASH, vv, tt, uvs, weights=[w_const({"pelvis": 0.65, "spine_01": 0.35}) for _ in vv],
                grime=0.36, noise_seed=33.0, uv_rect=(0.02, 0.02, 0.45, 0.45))
    # knot wrap band
    ax_dir, ay_dir = nk, tk
    vv, uvs = blob("knotwrap", ck + np.array([0, 0, 0.003]), 0.047, 0.036, 0.024, TILE_SASH, None, ridges=0.05)
    tt = B.orient_tris(vv, np.array(B.grid_tris(11, 18, close_u=True, close_v=False)), lambda q, _: q - ck)
    B.add_piece("Sash_Knot_Wrap", TILE_SASH, vv, tt, uvs,
                weights=[w_const({"pelvis": 0.65, "spine_01": 0.35}) for _ in vv], grime=0.32,
                noise_seed=33.5, uv_rect=(0.02, 0.02, 0.45, 0.45))

    # Two hanging sash tails following the robe skirt surface.
    def build_tail(name, th_start, th_drift, length, width, phase, uv_rectv=(0.02, 0.02, 0.55, 0.8)):
        nrow, ncol = 16, 3
        vv, uvs = np.empty((nrow * ncol, 3)), np.empty((nrow * ncol, 2))
        for i in range(nrow):
            t = i / (nrow - 1)
            z = z_k - 0.015 - length * t
            th = th_start + th_drift * t + 0.035 * math.sin(3.3 * t + phase) * t
            # base radius from robe/skirt plus clearance
            if z >= 0.93:
                rb = B.cloth_radius_base(z, th) + 0.03
            else:
                rr = B.torso_rad_meas(0.93, th)
                w = clamp((0.93 - z) / 0.73, 0, 1)
                ell = B._superellipse_r(th, 0.318, 0.272, 2.15)
                rb = rr * (1 - w) + ell * w
            off = 0.08 * t + 0.030 + 0.014 * math.sin(2.8 * t * PI + phase) * (0.3 + 0.7 * t)
            r = rb + off
            c = B.polar(r, th, z)
            # width tangent direction
            c2 = B.polar(r, th + 0.02, z)
            tang = c2 - c; tang /= np.linalg.norm(tang)
            # taper only near tip, ragged diagonal cut (one side longer)
            for jcol in range(ncol):
                s = (jcol / (ncol - 1)) * 2 - 1
                # diagonal cut: shorten one edge
                zz = z - (0.035 * (1 - abs(s)) + 0.018 * s) * (t ** 3) * -1.0
                wscale = 0.82 + 0.18 * (1 - t) + 0.07 * math.sin(9 * t + phase)
                cc = B.polar(r, th, zz) + tang * (s * width * 0.5 * wscale) + B.polar(r + 0.003 * math.sin(7 * t + s * 2 + phase), th, zz) * 0.0
                # subtle cupping across width
                cc += np.array([math.cos(th), math.sin(th), 0.0]) * (0.006 * (1 - s * s))
                vv[i * ncol + jcol] = cc
                uvs[i * ncol + jcol] = [0.5 + s * 0.5, 1 - t]
        tris0 = []
        for i in range(nrow - 1):
            for j in range(ncol - 1):
                a = i * ncol + j; b = a + 1; c = (i + 1) * ncol + j + 1; d = (i + 1) * ncol + j
                tris0 += [(a, b, c), (a, c, d)]
        tris = B.orient_tris(vv, tris0, lambda q, _: np.array([math.cos(np.arctan2(q[1], q[0])), math.sin(np.arctan2(q[1], q[0])), 0.1]))
        wts = [B.to_idx_weights(B.w_skirt(v)) for v in vv]
        B.add_piece(name, TILE_SASH, vv, tris, uvs, weights=wts, grime=0.44, hem_dirt=0.35, noise_seed=35.0 + phase,
                    uv_rect=uv_rectv)
        # hanging fray ends
        tip = vv[(nrow - 1) * ncol:(nrow) * ncol]
        for k, jc in enumerate((0, 2)):
            b0 = tip[jc]
            fv = np.array([b0 + [0, 0, 0], b0 + [0.004 * (1 if k else -1), 0.0, -0.03], b0 + [0.006 * (1 if k else -1), 0.0, -0.062]])
            fv[1, 0] += 0.01 * k; fv[2, 0] += 0.014 * k
            ft = B.orient_tris(fv, [(0, 1, 2)], lambda q, _: B.radial_ref()(q, 0))
            B.add_piece(f"{name}_Fray_{k}", TILE_SASH, fv, ft, np.array([[0.5, 1.0], [0.2, 0.5], [0.5, 0.0]]),
                        weights=[wts[-1].copy() for _ in range(3)], grime=0.55, noise_seed=36.0 + k,
                        uv_rect=(0.02, 0.02, 0.3, 0.3))

    build_tail("Sash_Tail_Long", math.radians(121), math.radians(-8), 0.36, 0.060, 0.4)
    build_tail("Sash_Tail_Short", math.radians(111), math.radians(12), 0.265, 0.052, 2.1, (0.02, 0.02, 0.45, 0.7))

    # ---------------- Leather belt ----------------
    z_belt = 1.038
    bh = 0.046

    def belt_r(th, zoff=0.0, bulge=0.0):
        z = z_belt + zoff + 0.006 * math.sin(th + 0.6)
        return B.cloth_radius_base(clamp(z, 0.86, 1.36), th) + 0.017 + 0.010 + 3 * 0.0038 + 0.020 + bulge

    profiles = [(-0.5, -0.0025), (-0.42, 0.0), (-0.18, 0.0025), (0.0, 0.0032), (0.18, 0.0025), (0.42, 0.0), (0.5, -0.0025)]
    vv, uvs = [], []
    for ip, (pf, bul) in enumerate(profiles):
        for j, th in enumerate(np.linspace(0, TAU, nseg, endpoint=False)):
            z = z_belt + pf * bh + 0.006 * math.sin(th + 0.6)
            r = belt_r(th, pf * bh, bul)
            vv.append(B.polar(r, th, z))
            uvs.append([j / nseg, ip / (len(profiles) - 1)])
    vv = np.array(vv)
    tt0 = []
    nr = len(profiles)
    for i in range(nr - 1):
        for j in range(nseg):
            j2 = (j + 1) % nseg
            a = i * nseg + j; b = i * nseg + j2; c = (i + 1) * nseg + j2; d = (i + 1) * nseg + j
            tt0 += [(a, b, c), (a, c, d)]
    tt = B.orient_tris(vv, tt0, B.radial_ref())
    wts = [w_const({"pelvis": 0.65, "spine_01": 0.35}) for _ in vv]
    B.add_piece("Belt_Leather", TILE_LEATHER, vv, tt, np.array(uvs), weights=wts, grime=0.45, noise_seed=41.0,
                uv_rect=(0.02, 0.02, 0.96, 0.24))
    B.belt_z = z_belt
    B.belt_r = belt_r
    B.belt_weights = {"pelvis": 0.65, "spine_01": 0.35}
    B.sash_radius = sash_radius

    # belt keepers / loops
    for k, angd in enumerate((35, 146, 232, 322, 78)):
        th = math.radians(angd)
        vv, uvs = [], []
        wloop = 0.018 / 0.30  # angular width approximated
        ncol = 3
        for irow, (dz, rr_off) in enumerate(((-0.030, 0.005), (-0.015, 0.010), (0.015, 0.010), (0.030, 0.005))):
            for ic, sc in enumerate((-1, 0, 1)):
                a = th + sc * 0.022
                z = z_belt + dz + 0.006 * math.sin(th + 0.6)
                r = belt_r(a, dz, rr_off)
                vv.append(B.polar(r, a, z)); uvs.append([0.5 + sc * 0.25, irow / 3.0])
        vv = np.array(vv)
        tris0 = []
        for i in range(3):
            for j in range(2):
                a = i * 3 + j; b = a + 1; c = (i + 1) * 3 + j + 1; d = (i + 1) * 3 + j
                tris0 += [(a, b, c), (a, c, d)]
        tris = B.orient_tris(vv, tris0, B.radial_ref())
        B.add_piece(f"Belt_Keeper_{k}", TILE_LEATHER, vv, tris, np.array(uvs),
                    weights=[w_const({"pelvis": 0.65, "spine_01": 0.35}) for _ in vv], grime=0.40,
                    noise_seed=42.0 + k, uv_rect=(0.02, 0.02, 0.25, 0.25))

    # Belt tail + bronze tip, hanging from right of buckle (character left? theta around 97 deg front-left).
    th_t = math.radians(98.0)
    vv, uvs = [], []
    for i in range(8):
        t = i / 7.0
        th = th_t + 0.10 * t
        z = z_belt - 0.018 - 0.115 * t + 0.006 * math.sin(th + 0.6)
        r = belt_r(th, z - z_belt, 0.008 + 0.016 * t) + 0.004 * math.sin(t * PI)
        for sc in (-1, 1):
            th2 = th + sc * (0.020 - 0.005 * t)
            vv.append(B.polar(r, th2, z)); uvs.append([0.5 + sc * 0.45, 1 - t * 0.7])
    vv = np.array(vv)
    tris0 = []
    for i in range(7):
        a = i * 2; b = a + 1; c = (i + 1) * 2 + 1; d = (i + 1) * 2
        tris0 += [(a, b, c), (a, c, d)]
    tris = B.orient_tris(vv, tris0, B.radial_ref())
    B.add_piece("Belt_Tail", TILE_LEATHER, vv, tris, np.array(uvs),
                weights=[w_const({"pelvis": 0.65, "spine_01": 0.35}) for _ in vv], grime=0.44,
                noise_seed=43.0, uv_rect=(0.02, 0.02, 0.4, 0.5))

    # ---------------- Bronze belt buckle (front centre) ----------------
    th_b = PI / 2
    zc_b = z_belt + 0.006 * math.sin(th_b + 0.6)
    rc_b = belt_r(th_b, 0.0, 0.006)
    cb = B.polar(rc_b, th_b, zc_b)
    nb = np.array([0.0, 1.0, 0.0])   # outward front
    ub = np.array([-1.0, 0.0, 0.0])  # buckle width axis (character left)
    vb = np.array([0.0, 0.0, 1.0])
    bw, bhh = 0.036, 0.026  # half extents
    # rounded-rectangle centreline swept with small round cross-section
    def rr_loop(n):
        pts = []
        p = 4.2
        for k in range(n):
            a = k / n * TAU
            c, s = math.cos(a), math.sin(a)
            x = bw * (abs(c) ** (2 / p)) * (1 if c >= 0 else -1)
            y = bhh * (abs(s) ** (2 / p)) * (1 if s >= 0 else -1)
            pts.append((x, y))
        return np.array(pts)

    def sweep_tube(name, loop_xy, tube_r, depth_axis, center, U, V, tile, wts, nseg=8, grime=0.28, bronze=True):
        n = len(loop_xy)
        vv, uvs = [], []
        for i in range(n):
            p = loop_xy[i]
            pnext = loop_xy[(i + 1) % n]; pprev = loop_xy[(i - 1) % n]
            tang = pnext - pprev; tang /= max(1e-9, np.linalg.norm(tang))
            in_plane_n = np.array([-tang[1], tang[0]])
            for j in range(nseg):
                a = j / nseg * TAU
                ofs = U * (p[0] + in_plane_n[0] * tube_r * math.cos(a)) + V * (p[1] + in_plane_n[1] * tube_r * math.cos(a)) + depth_axis * (tube_r * 0.85 * math.sin(a))
                vv.append(center + ofs); uvs.append([i / n, j / nseg])
        vv = np.array(vv)
        tt0 = []
        for i in range(n):
            i2 = (i + 1) % n
            for j in range(nseg):
                j2 = (j + 1) % nseg
                a = i * nseg + j; b = i * nseg + j2; c = i2 * nseg + j2; d = i2 * nseg + j
                tt0 += [(a, b, c), (a, c, d)]
        # outward for torus approx from nearest centerline point
        def out_fn(q, _):
            k = int(np.argmin([np.sum((q - (center + U * p[0] + V * p[1])) ** 2) for p in loop_xy]))
            return q - (center + U * loop_xy[k, 0] + V * loop_xy[k, 1])
        tt = B.orient_tris(vv, tt0, out_fn)
        return B.add_piece(name, tile, vv, tt, np.array(uvs), weights=[wts.copy() for _ in vv], grime=grime,
                           noise_seed=44.0, uv_rect=(0.03, 0.03, 0.94, 0.94))

    loop = rr_loop(36)
    sweep_tube("Buckle_Frame", loop, 0.0052, nb, cb + nb * 0.005, ub, vb, TILE_BRONZE, w_const({"pelvis": 0.65, "spine_01": 0.35}), 10, 0.22)
    # buckle inner bar + tongue
    bar = np.array([[-bw * 0.92, 0.0], [bw * 0.92, 0.0]])
    bar_loop = np.vstack([np.linspace([-bw * 0.92, 0.0], [bw * 0.92, 0.0], 10),
                          np.linspace([bw * 0.92, 0.004], [-bw * 0.92, 0.004], 10)])
    sweep_tube("Buckle_Bar", bar_loop, 0.0034, nb, cb + nb * 0.006, ub, vb, TILE_BRONZE, w_const({"pelvis": 0.65, "spine_01": 0.35}), 8, 0.24)
    # prong
    pr = np.linspace([-bw * 0.15, 0.002], [bw * 0.76, 0.007], 8)
    pr_loop = np.vstack([pr + [-0.002, 0.0022], pr[::-1] + [0.002, -0.0022]])
    sweep_tube("Buckle_Prong", pr_loop, 0.0026, nb, cb + nb * 0.008, ub, vb, TILE_BRONZE, w_const({"pelvis": 0.65, "spine_01": 0.35}), 6, 0.22)
    # embossed central boss on buckle plate
    add_lathe_stud(B, "Buckle_Boss", cb + nb * 0.010, nb, 0.010, 0.004, TILE_BRONZE, w_const({"pelvis": 0.65, "spine_01": 0.35}))


# ============================================================================
# Part 2: helpers + cloak, cowl, hide mantle, belt extras, bronze short sword
# ============================================================================

def _blend_w(a: Dict[str, float], b: Dict[str, float], t: float) -> Dict[str, float]:
    out = {}
    for k in set(a) | set(b):
        out[k] = a.get(k, 0.0) * (1 - t) + b.get(k, 0.0) * t
    return out


def add_superellipsoid(B: Builder, name: str, center: np.ndarray, U: np.ndarray, V: np.ndarray, W: np.ndarray,
                       rx: float, ry: float, rz: float, tile: int, weights: Dict[int, float],
                       nlat: int = 12, nlon: int = 22, e1: float = 0.7, e2: float = 0.7, **kw) -> Piece:
    def sp(x, e):
        return math.copysign(abs(x) ** e, x)
    verts, uvs = [], []
    for il in range(nlat + 1):
        lat = -PI / 2 + PI * il / nlat
        cl = math.cos(lat); sl = math.sin(lat)
        for j in range(nlon + 1):
            lon = -PI + TAU * j / nlon
            x = rx * sp(cl, e1) * sp(math.cos(lon), e2)
            y = ry * sp(cl, e1) * sp(math.sin(lon), e2)
            z = rz * sp(sl, e1)
            verts.append(center + U * x + V * y + W * z)
            uvs.append([j / nlon, 1 - il / nlat])
    verts = np.array(verts)
    tris0 = []
    cols = nlon + 1
    for il in range(nlat):
        for j in range(nlon):
            a = il * cols + j; b = a + 1; c = (il + 1) * cols + j + 1; d = (il + 1) * cols + j
            if il == 0:
                tris0.append((a, c, d))
            elif il == nlat - 1:
                tris0.append((a, b, d))
            else:
                tris0 += [(a, b, c), (a, c, d)]
    tris = B.orient_tris(verts, tris0, lambda q, _: q - center)
    return B.add_piece(name, tile, verts, tris, np.array(uvs), weights=[weights.copy() for _ in verts], **kw)


def add_loft(B: Builder, name: str, origin: np.ndarray, axis: np.ndarray, U: np.ndarray, V: np.ndarray,
             s_arr: np.ndarray, hu_arr: np.ndarray, hv_arr: np.ndarray, nseg: int, p: float, tile: int,
             weights: Dict[int, float], close_start: bool = False, close_end: bool = False,
             mod_fn: Optional[Callable[[float, float], float]] = None,
             bend_fn: Optional[Callable[[float], np.ndarray]] = None,
             colors_fn: Optional[Callable[[np.ndarray, np.ndarray, np.ndarray], np.ndarray]] = None,
             **kw) -> Piece:
    axis = axis / np.linalg.norm(axis)
    U = U / np.linalg.norm(U); V = V / np.linalg.norm(V)
    s_arr = np.asarray(s_arr, float); hu_arr = np.asarray(hu_arr, float); hv_arr = np.asarray(hv_arr, float)
    rows = len(s_arr)

    def signpow(x, e):
        return math.copysign(abs(x) ** e, x)
    centers = []
    verts, uvs = [], []
    for i, s in enumerate(s_arr):
        c = origin + axis * float(s) + (bend_fn(float(s)) if bend_fn else 0.0)
        centers.append(c)
        for j in range(nseg):
            a = j / nseg * TAU
            su = signpow(math.cos(a), 2.0 / p); sv = signpow(math.sin(a), 2.0 / p)
            m = mod_fn(float(s), a) if mod_fn else 1.0
            verts.append(c + U * (hu_arr[i] * su * m) + V * (hv_arr[i] * sv * m))
            uvs.append([j / nseg, 1.0 - (s - s_arr[0]) / max(1e-9, s_arr[-1] - s_arr[0])])
    tris0 = []
    for i in range(rows - 1):
        for j in range(nseg):
            j2 = (j + 1) % nseg
            a = i * nseg + j; b = i * nseg + j2; c = (i + 1) * nseg + j2; d = (i + 1) * nseg + j
            tris0 += [(a, b, c), (a, c, d)]
    if close_start:
        pc = origin + axis * (float(s_arr[0]) - 0.004) + (bend_fn(float(s_arr[0])) if bend_fn else 0.0)
        pi = len(verts); verts.append(pc); uvs.append([0.5, 0.0]); centers.append(pc)
        for j in range(nseg):
            j2 = (j + 1) % nseg
            tris0.append((pi, j2, j))
    if close_end:
        pc = origin + axis * (float(s_arr[-1]) + 0.004) + (bend_fn(float(s_arr[-1])) if bend_fn else 0.0)
        pi = len(verts); verts.append(pc); uvs.append([0.5, 1.0]); centers.append(pc)
        base = (rows - 1) * nseg
        for j in range(nseg):
            j2 = (j + 1) % nseg
            tris0.append((pi, base + j, base + j2))
    verts = np.array(verts)
    centers = np.array(centers)

    def out_fn(q, _):
        # nearest ring center in projection on axis
        c = centers[np.argmin(((centers - q[None, :]) ** 2).sum(1))]
        return q - c
    tris = B.orient_tris(verts, tris0, out_fn)
    wts = [weights.copy() for _ in verts]
    colors = None
    if colors_fn is not None:
        colors = colors_fn(verts, np.array(uvs), center_guess(centers))
    return B.add_piece(name, tile, verts, tris, np.array(uvs), weights=wts, colors=colors, **kw)


def center_guess(centers):
    return centers


def build_cloak_and_cowl(B: Builder):
    def z_hem_cloak(s: float) -> float:
        back = math.sin(PI * clamp(s)) ** 1.25
        h = 1.258 - 0.228 * back
        h += 0.016 * math.sin(11 * s + 0.6) + 0.010 * math.sin(23 * s + 1.8) + 0.008 * math.sin(37 * s + 0.4)
        h += 0.020 * (s - 0.5)
        return clamp(h, 0.985, 1.275)

    def z_top_cloak(s: float) -> float:
        return 1.474 + 0.006 * math.sin(PI * s)

    def cloak_fold(z: float, th: float, low: float) -> float:
        f = (0.004 + 0.023 * low ** 1.10) * (0.64 * math.sin(10 * th + 1.1 + 3.0 * low) + 0.36 * math.sin(17 * th - 1.2 + 4.6 * low))
        f += 0.0042 * math.sin(29 * th + 78 * (z - 1.39)) * math.exp(-((z - 1.385) / 0.048) ** 2)
        return f

    def cloak_r(z: float, th: float, low: float, extra: float = 0.0, shoulder_extra: float = 0.0) -> float:
        zc = clamp(z, 0.84, 1.495)
        base = B.cloth_radius_base(zc, th)
        off = 0.031 - 0.010 * float(smoothstep(1.40, 1.495, zc))
        return base + off + extra + cloak_fold(z, th, low) + shoulder_extra

    def cloak_point(s: float, p: float, extra: float = 0.0, th_override: float = None) -> np.ndarray:
        s = clamp(s); p = clamp(p)
        th = th_override if th_override is not None else math.radians(126.0 + 288.0 * s)
        z = z_hem_cloak(s) + p * (z_top_cloak(s) - z_hem_cloak(s))
        r = cloak_r(z, th, 1.0 - p, extra)
        return B.polar(r, th, z)

    W_top_base = {"spine_05": 0.50, "spine_04": 0.08, "clavicle": 0.28, "upperarm": 0.14}
    W_mid = {"spine_05": 0.25, "spine_04": 0.30, "spine_03": 0.30}
    W_low = {"spine_03": 0.30, "spine_02": 0.40, "spine_01": 0.30}

    def cloak_w(p: np.ndarray) -> Dict[int, float]:
        x, y, z = float(p[0]), float(p[1]), float(p[2])
        side = "l" if x < 0 else "r"
        wt = {k: v for k, v in W_top_base.items() if k in ("spine_05", "spine_04")}
        for k in ("clavicle", "upperarm"):
            wt[f"{k}_{side}"] = W_top_base[k]
        if z >= 1.30:
            t = clamp((z - 1.30) / 0.17)
            w = _blend_w(W_mid, wt, t)
        elif z >= 1.10:
            t = clamp((z - 1.10) / 0.20)
            w_mid_side = dict(W_mid); w_mid_side[f"clavicle_{side}"] = 0.15
            w = _blend_w(W_low, w_mid_side, t)
        else:
            w = dict(W_low)
        return B.to_idx_weights(w)

    B.cloak_w = cloak_w
    ncol, nrow = 68, 17
    ss = np.linspace(0.0, 1.0, ncol)
    pp = np.linspace(0.0, 1.0, nrow)
    vv = np.zeros((nrow, ncol, 3)); uvs = np.zeros((nrow, ncol, 2))
    for i, p in enumerate(pp):
        for j, s in enumerate(ss):
            vv[i, j] = cloak_point(s, p)
            uvs[i, j] = [s, 1.0 - p]
    verts = vv.reshape(-1, 3)
    tris0 = B.grid_tris(nrow, ncol, close_u=False, close_v=False)
    tris = B.orient_tris(verts, tris0, B.radial_ref())
    wts = [cloak_w(v) for v in verts]
    B.add_piece("Cloak_Body", TILE_CLOAK, verts, tris, uvs.reshape(-1, 2), weights=wts, grime=0.40, hem_dirt=0.42,
                noise_seed=51.0)

    # ragged strips hanging from cloak hem
    rng = random.Random(73)
    for k in range(12):
        s0 = 0.055 + k * 0.081 + rng.uniform(-0.018, 0.018)
        ln = rng.uniform(0.045, 0.10) * (0.7 + 0.5 * math.sin(PI * clamp(s0)))
        wd = rng.uniform(0.018, 0.032)
        base = cloak_point(s0, 0.0, 0.002)
        th0 = math.radians(126 + 288 * s0)
        radial = np.array([math.cos(th0), math.sin(th0), 0.0])
        tang = np.array([-math.sin(th0), math.cos(th0), 0.0])
        fv, fu, fc = [], [], []
        nrowf = 4
        for a in range(nrowf):
            t = a / (nrowf - 1)
            c = base + np.array([0, 0, -ln * t]) + radial * (0.006 + 0.012 * math.sin(t * 2.3 + k * 0.8) * t) + tang * (0.012 * math.sin(t * 2.8 + k) * t)
            ws = wd * 0.5 * (1.0 - 0.82 * t ** 1.25)
            fv += [c - tang * ws - radial * 0.002, c + tang * ws + radial * 0.002]
            fu += [[0.0, 1 - t], [1.0, 1 - t]]
        fv = np.array(fv)
        ft = []
        for a in range(nrowf - 1):
            i0 = a * 2
            ft += [(i0, i0 + 1, i0 + 3), (i0, i0 + 3, i0 + 2)]
        ft = B.orient_tris(fv, ft, B.radial_ref())
        B.add_piece(f"Cloak_Fray_{k}", TILE_CLOAK, fv, ft, np.array(fu),
                    weights=[cloak_w(q) for q in fv], grime=0.52, hem_dirt=0.6, noise_seed=52.0 + k)

    # ---- rolled cowl collar around the back of the neck ----
    n_arc, n_minor = 40, 16
    se_arr = np.linspace(-0.035, 1.035, n_arc)
    cv, cu = [], []
    for i, se in enumerate(se_arr):
        s = clamp(se)
        th = math.radians(122.0 + 296.0 * s + (se - s) * 120.0)
        if se < 0:
            sc = math.sqrt(max(0.0, 1 - (se / 0.035) ** 2)) * 0.86 + 0.14
        elif se > 1:
            sc = math.sqrt(max(0.0, 1 - ((se - 1) / 0.035) ** 2)) * 0.86 + 0.14
        else:
            sc = 1.0
        zc = 1.506 + 0.012 * math.sin(PI * s) + 0.003 * math.sin(5 * PI * s)
        loc_n, n_n, idx_n, dist_n = B.bvh.ray_cast(Vector((0.0, 0.0, zc)), Vector((math.cos(th), math.sin(th), 0.0)), 0.45)
        r_body = math.hypot(loc_n.x, loc_n.y) if loc_n is not None else 0.108
        rc = max(0.112, r_body + 0.020) + 0.005 * math.sin(3 * PI * s + 0.4)
        a_rad = 0.032 * (0.90 + 0.14 * math.sin(4 * PI * s + 0.4)) * sc
        b_vert = 0.030 * (0.94 + 0.10 * math.sin(5 * PI * s + 1.1)) * sc
        for j in range(n_minor):
            a = j / n_minor * TAU
            fold = 1.0 + 0.11 * math.sin(6 * PI * s + 2.0 * a + 0.5) + 0.05 * math.sin(16 * PI * s + 3 * a)
            r = rc + a_rad * math.cos(a) * fold
            z = zc + b_vert * math.sin(a) * (0.92 + 0.08 * math.sin(4 * PI * s + a))
            cv.append(B.polar(r, th, z)); cu.append([s, j / n_minor])
    cv = np.array(cv)
    ct0 = []
    for i in range(n_arc - 1):
        for j in range(n_minor):
            j2 = (j + 1) % n_minor
            a = i * n_minor + j; b = i * n_minor + j2; c = (i + 1) * n_minor + j2; d = (i + 1) * n_minor + j
            ct0 += [(a, b, c), (a, c, d)]
    # centers per arc for outward test
    arc_centers = []
    for i, se in enumerate(se_arr):
        s = clamp(se); th = math.radians(122.0 + 296.0 * s + (se - s) * 120.0)
        zc_a = 1.506 + 0.012 * math.sin(PI * s) + 0.003 * math.sin(5 * PI * s)
        loc_a, n_a, idx_a, dist_a = B.bvh.ray_cast(Vector((0.0, 0.0, zc_a)), Vector((math.cos(th), math.sin(th), 0.0)), 0.45)
        r_body_a = math.hypot(loc_a.x, loc_a.y) if loc_a is not None else 0.108
        arc_centers.append(B.polar(max(0.112, r_body_a + 0.020) + 0.005 * math.sin(3 * PI * s + 0.4), th, zc_a))
    arc_centers = np.array(arc_centers)

    def cowl_out(q, _):
        k = int(np.argmin(((arc_centers - q[None, :]) ** 2).sum(1)))
        return q - arc_centers[k]
    ct = B.orient_tris(cv, ct0, cowl_out)
    cw = []
    for v in cv:
        cw.append(B.to_idx_weights({"spine_05": 0.62, "neck_01": 0.18, "spine_04": 0.10,
                                    ("clavicle_l" if v[0] < 0 else "clavicle_r"): 0.10}))
    B.add_piece("Cloak_Cowl", TILE_CLOAK, cv, ct, np.array(cu), weights=cw, grime=0.38, noise_seed=53.0)

    # bronze clasp brooch on front-left cloak edge
    s_c = 0.032; p_c = 0.80
    cpos = cloak_point(s_c, p_c, 0.008)
    th_c = math.radians(126 + 288 * s_c)
    nrm = np.array([math.cos(th_c), math.sin(th_c), 0.0])
    w_clasp = cloak_w(cpos)
    add_lathe_stud(B, "Cloak_Clasp_Base", cpos, nrm, 0.036, 0.008, TILE_BRONZE, w_clasp, nseg=24, rings=6)
    # ring + centre boss
    U = np.array([-math.sin(th_c), math.cos(th_c), 0.0]); V = np.array([0.0, 0.0, 1.0])
    ring = np.array([(0.026 * math.cos(a), 0.026 * math.sin(a)) for a in np.linspace(0, TAU, 28, endpoint=False)])
    nring = 8
    rv, ru = [], []
    for i, pxy in enumerate(ring):
        p0 = ring[(i + 1) % len(ring)]; p1 = ring[(i - 1) % len(ring)]
        tg = p0 - p1; tg /= max(1e-9, np.linalg.norm(tg)); n2 = np.array([-tg[1], tg[0]])
        for j in range(nring):
            a = j / nring * TAU
            ofs = U * (pxy[0] + n2[0] * 0.0046 * math.cos(a)) + V * (pxy[1] + n2[1] * 0.0046 * math.cos(a)) + nrm * (0.006 + 0.0046 * math.sin(a))
            rv.append(cpos + ofs); ru.append([i / len(ring), j / nring])
    rv = np.array(rv)
    rt0 = []
    for i in range(len(ring)):
        i2 = (i + 1) % len(ring)
        for j in range(nring):
            j2 = (j + 1) % nring
            a = i * nring + j; b = i * nring + j2; c = i2 * nring + j2; d = i2 * nring + j
            rt0 += [(a, b, c), (a, c, d)]
    def ring_out(q, _):
        k = int(np.argmin([np.sum((q - (cpos + U * pxy[0] + V * pxy[1])) ** 2) for pxy in ring]))
        return q - (cpos + U * ring[k, 0] + V * ring[k, 1])
    rt = B.orient_tris(rv, rt0, ring_out)
    B.add_piece("Cloak_Clasp_Ring", TILE_BRONZE, rv, rt, np.array(ru), weights=[w_clasp.copy() for _ in rv], grime=0.24,
                noise_seed=54.0, uv_rect=(0.05, 0.05, 0.45, 0.45))
    add_lathe_stud(B, "Cloak_Clasp_Boss", cpos + nrm * 0.006, nrm, 0.011, 0.008, TILE_BRONZE, w_clasp, nseg=14, rings=5)


def build_hide_mantle(B: Builder):
    cloak_w = B.cloak_w
    # Recreate the shared cloak envelope (kept locally self-contained).
    def cloak_r_env(z, th, low, extra):
        base = B.cloth_radius_base(clamp(z, 0.84, 1.495), th)
        off = 0.031 - 0.010 * float(smoothstep(1.40, 1.495, z))
        f = (0.004 + 0.023 * low ** 1.10) * (0.64 * math.sin(10 * th + 1.1 + 3.0 * low) + 0.36 * math.sin(17 * th - 1.2 + 4.6 * low))
        f += 0.0042 * math.sin(29 * th + 78 * (z - 1.39)) * math.exp(-((z - 1.385) / 0.048) ** 2)
        return base + off + extra + f

    def hide_theta(s):
        return math.radians(250.0 + 146.0 * s)

    def hide_top(s):
        return 1.478 + 0.010 * math.exp(-((s - 0.75) / 0.22) ** 2) - 0.014 * (abs(2 * s - 1) ** 2)

    def hide_hem(s):
        s = clamp(s)
        h = float(np.interp(s, [0.0, 0.12, 0.28, 0.42, 0.55, 0.66, 0.76, 0.88, 1.0],
                            [1.225, 1.105, 1.030, 1.085, 1.040, 1.150, 1.220, 1.300, 1.340]))
        h += 0.018 * math.sin(19 * s + 0.5) + 0.011 * math.sin(41 * s + 1.3) + 0.007 * math.sin(67 * s)
        # two torn V notches
        h += 0.050 * math.exp(-((s - 0.22) / 0.022) ** 2) + 0.040 * math.exp(-((s - 0.48) / 0.022) ** 2)
        return clamp(h, 0.985, 1.36)

    def hide_r(z, th, p, s):
        low = 1.0 - p
        r = cloak_r_env(z, th, low * 0.55, 0.019)
        # pelt lumps / fur clumps
        r += 0.0065 * math.sin(13 * th + 5 * PI * p + 0.6) * math.sin(5 * PI * p + 0.3 + 2 * th)
        r += 0.0035 * math.sin(27 * th - 4 * PI * p + 1.4)
        # thick over the right shoulder cap
        r += 0.016 * math.exp(-((wrap_pi(th - 0.02)) / 0.62) ** 2) * math.exp(-((z - 1.405) / 0.075) ** 2)
        # droop away from the body toward the ragged lower edge
        r += 0.012 * low ** 1.3
        return r

    def hide_point(s, p, extra=0.0):
        s = clamp(s); p = clamp(p)
        th = hide_theta(s)
        z = hide_hem(s) + p * (hide_top(s) - hide_hem(s))
        r = hide_r(z, th, p, s) + extra
        return B.polar(r, th, z)

    def hide_w(p: np.ndarray) -> Dict[int, float]:
        w = dict(cloak_w(p))
        # blend a little arm influence over the right shoulder cap
        x, y, z = float(p[0]), float(p[1]), float(p[2])
        if x > 0.05 and z > 1.33:
            k = 0.17 * float(smoothstep(1.33, 1.43, z)) * float(smoothstep(0.05, 0.18, x))
            if k > 1e-4:
                for key in list(w.keys()):
                    w[key] *= (1.0 - k)
                ua = B.name_to_idx["upperarm_r"]
                w[ua] = w.get(ua, 0.0) + k
        return w

    # store for strap rivets
    B.hide_point = hide_point
    B.hide_w = hide_w

    ncol, nrow = 56, 17
    ss = np.linspace(0.0, 1.0, ncol)
    pp = np.linspace(0.0, 1.0, nrow)
    vv = np.zeros((nrow, ncol, 3)); uvs = np.zeros((nrow, ncol, 2))
    for i, p in enumerate(pp):
        for j, s in enumerate(ss):
            vv[i, j] = hide_point(s, p)
            uvs[i, j] = [s, 1.0 - p]
    verts = vv.reshape(-1, 3)
    tris = B.orient_tris(verts, B.grid_tris(nrow, ncol), B.radial_ref())
    wts = [hide_w(v) for v in verts]
    B.add_piece("Hide_Mantle", TILE_HIDE, verts, tris, uvs.reshape(-1, 2), weights=wts, grime=0.44, hem_dirt=0.30,
                noise_seed=61.0, uv_rect=(0.025, 0.02, 0.95, 0.96))

    # ---- fur tufts hanging from lower hem ----
    rng = random.Random(203)
    for k in range(27):
        s0 = 0.025 + (k / 26.0) * 0.95 + rng.uniform(-0.012, 0.012)
        p0 = 0.0
        base = hide_point(s0, p0, -0.002)
        th = hide_theta(s0)
        radial = np.array([math.cos(th), math.sin(th), 0.0])
        tang = np.array([-math.sin(th), math.cos(th), 0.0])
        # longer at the back, shorter over the shoulder
        ln = rng.uniform(0.038, 0.072) * (0.75 + 0.45 * math.sin(PI * clamp(s0)))
        wd = rng.uniform(0.028, 0.042)
        nrowf = 4
        fv, fu, fc = [], [], []
        for a in range(nrowf):
            t = a / (nrowf - 1)
            c = base + np.array([0.0, 0.0, -0.008 - ln * t]) + radial * (0.008 * math.sin(t * 2.1 + k * 0.7) + 0.004 * t)
            c += tang * (0.012 * math.sin(t * 2.5 + k * 1.3) * t)
            ws = wd * 0.5 * (1.0 - 0.9 * t ** 1.15)
            fv += [c - tang * ws, c + tang * ws]
            fu += [[0.0, 1 - t], [1.0, 1 - t]]
            shade = 0.74 - 0.46 * t
            fc += [[shade, shade * 0.96, shade * 0.90, 1.0], [shade, shade * 0.96, shade * 0.90, 1.0]]
        fv = np.array(fv)
        ft = []
        for a in range(nrowf - 1):
            i0 = a * 2
            ft += [(i0, i0 + 1, i0 + 3), (i0, i0 + 3, i0 + 2)]
        ft = B.orient_tris(fv, ft, B.radial_ref())
        B.add_piece(f"Hide_Tuft_{k}", TILE_HIDE, fv, ft, np.array(fu), colors=np.array(fc),
                    weights=[hide_w(fv[0]) for _ in fv], noise_seed=62.0 + k, uv_rect=(0.03, 0.03, 0.94, 0.94))

    # ---- leather strap with rivets across the pelt ----
    ctrl = np.array([[0.925, 0.92], [0.865, 0.79], [0.74, 0.64], [0.56, 0.50], [0.37, 0.37]])
    ts = np.linspace(0, 1, 30)
    # Catmull-like linear interpolation with smoothing
    sc_s = np.interp(ts * (len(ctrl) - 1), np.arange(len(ctrl)), ctrl[:, 0])
    sc_p = np.interp(ts * (len(ctrl) - 1), np.arange(len(ctrl)), ctrl[:, 1])
    for _ in range(3):
        sc_s[1:-1] = 0.25 * sc_s[:-2] + 0.5 * sc_s[1:-1] + 0.25 * sc_s[2:]
        sc_p[1:-1] = 0.25 * sc_p[:-2] + 0.5 * sc_p[1:-1] + 0.25 * sc_p[2:]
    sv, su = [], []
    for i, (s0, p0) in enumerate(zip(sc_s, sc_p)):
        c = hide_point(float(s0), float(p0), 0.012)
        ca = hide_point(float(clamp(s0 + 0.01)), float(p0), 0.012)
        cb = hide_point(float(clamp(s0 - 0.01)), float(p0), 0.012)
        tg = ca - cb; tg /= max(1e-9, np.linalg.norm(tg))
        th = hide_theta(float(s0))
        nrm = np.array([math.cos(th), math.sin(th), 0.0])
        side = np.cross(nrm, tg); side /= max(1e-9, np.linalg.norm(side))
        c2 = hide_point(float(s0), float(p0), 0.019)
        sv.append(c2 - side * 0.014); sv.append(c2 + side * 0.014)
        su.append([0.0, 1 - i / (len(ts) - 1)]); su.append([1.0, 1 - i / (len(ts) - 1)])
    sv = np.array(sv)
    st0 = []
    for i in range(len(ts) - 1):
        a = i * 2
        st0 += [(a, a + 1, a + 3), (a, a + 3, a + 2)]
    st = B.orient_tris(sv, st0, B.radial_ref())
    B.add_piece("Hide_Strap", TILE_LEATHER, sv, st, np.array(su), weights=[hide_w(q) for q in sv],
                grime=0.42, noise_seed=63.0, uv_rect=(0.02, 0.02, 0.9, 0.3))
    for k, tt in enumerate((0.10, 0.36, 0.63, 0.89)):
        idx = int(tt * (len(ts) - 1))
        s0 = clamp(float(sc_s[idx])); p0 = clamp(float(sc_p[idx]))
        c = hide_point(s0, p0, 0.023)
        th = hide_theta(s0)
        nrm = np.array([math.cos(th), math.sin(th), 0.0])
        add_lathe_stud(B, f"Hide_Strap_Stud_{k}", c, nrm, 0.010, 0.006, TILE_BRONZE, hide_w(c), nseg=12, rings=4)


def build_belt_extras(B: Builder):
    # common weights rigid with the belt (same blend so hip gear never shears)
    base_w = B.to_idx_weights(B.belt_weights)
    belt_r = B.belt_r
    z_belt = B.belt_z

    # ---------------- leather pouch at left-back hip ----------------
    th_p = math.radians(214.0)
    zc_p = z_belt - 0.070
    zc_belt = z_belt + 0.006 * math.sin(th_p + 0.6)
    r_surf = belt_r(th_p, zc_p - z_belt, 0.008)
    # body envelope at pouch center height (robe skirt outer)
    r_skirt = B.torso_rad_meas(0.94, th_p) + 0.022
    r_center = max(r_surf + 0.022, r_skirt + 0.045)
    n_out = np.array([math.cos(th_p), math.sin(th_p), 0.0])
    tan_u = np.array([-math.sin(th_p), math.cos(th_p), 0.0])
    up_v = np.array([0.0, 0.0, 1.0])
    c_pouch = B.polar(r_center, th_p, zc_p)
    add_superellipsoid(B, "Pouch_Body", c_pouch, tan_u, n_out, up_v, 0.058, 0.038, 0.068, TILE_LEATHER, base_w,
                       nlat=14, nlon=24, e1=0.62, e2=0.55, grime=0.48, noise_seed=71.0,
                       uv_rect=(0.03, 0.03, 0.94, 0.94))
    # pouch flap: curved leather sheet draped over the upper front
    fu, fv_rows = 9, 8
    fverts, fuv = [], []
    for ir in range(fv_rows):
        t = ir / (fv_rows - 1)  # 0 top of flap, 1 lower lip
        zoff = 0.070 - 0.112 * t
        halfw = 0.057 * (1.0 - 0.28 * float(smoothstep(0.55, 1.0, t)))
        for ic in range(fu):
            s = ic / (fu - 1) * 2 - 1
            x = s * halfw
            # front bulge following the pillow, plus slightly flared lip
            bulge = 0.038 * math.sqrt(max(0.0, 1 - (0.62 * t) ** 2)) + 0.006 + 0.008 * math.sin(PI * t)
            bulge += 0.004 * (1 - s * s)
            z = zoff - 0.008 * (s * s) * (0.4 + 0.6 * t)
            fverts.append(c_pouch + tan_u * x + n_out * bulge + up_v * z)
            fuv.append([0.5 + s * 0.5, 1 - t])
    fverts = np.array(fverts)
    ft0 = []
    for ir in range(fv_rows - 1):
        for ic in range(fu - 1):
            a = ir * fu + ic; b = a + 1; c = (ir + 1) * fu + ic + 1; d = (ir + 1) * fu + ic
            ft0 += [(a, b, c), (a, c, d)]
    # approximate outward normals: front is n_out + up-ish
    def flap_out(q, _):
        rel = q - c_pouch
        return n_out * 1.0 + up_v * (0.35 * clamp(rel[2] / 0.07 + 0.4, 0, 1))
    ft = B.orient_tris(fverts, ft0, flap_out)
    B.add_piece("Pouch_Flap", TILE_LEATHER, fverts, ft, np.array(fuv), weights=[base_w.copy() for _ in fverts],
                grime=0.40, noise_seed=72.0, uv_rect=(0.03, 0.03, 0.94, 0.5))
    # bronze stud on flap
    c_stud = c_pouch + n_out * 0.058 + up_v * (-0.010)
    add_lathe_stud(B, "Pouch_Stud", c_stud, n_out, 0.012, 0.007, TILE_BRONZE, base_w, nseg=14, rings=4)
    # leather hanger loop from pouch top to belt
    hv, hu = [], []
    for irow in range(5):
        t = irow / 4.0
        z = zc_p + 0.052 + t * 0.070
        r = min(r_center - 0.032 - 0.006 * t, belt_r(th_p, z - z_belt, 0.012) + 0.004)
        r = belt_r(th_p, z - z_belt, 0.012) + 0.005 if z > z_belt - 0.03 else r_center - 0.035
        for sc in (-1, 1):
            a = th_p + sc * 0.030
            hv.append(B.polar(r, a, z)); hu.append([0.5 + sc * 0.5, t])
    hv = np.array(hv)
    ht0 = []
    for i in range(4):
        a = i * 2
        ht0 += [(a, a + 1, a + 3), (a, a + 3, a + 2)]
    ht = B.orient_tris(hv, ht0, lambda q, _: q - B.polar(r_center - 0.05, th_p, q[2]))
    B.add_piece("Pouch_Hanger", TILE_LEATHER, hv, ht, np.array(hu), weights=[base_w.copy() for _ in hv],
                grime=0.44, noise_seed=73.0, uv_rect=(0.03, 0.03, 0.35, 0.35))

    # ---------------- iron fire striker on belt (front-left) ----------------
    th_s = math.radians(118.0)
    r_anchor = belt_r(th_s, 0.0, 0.012) + 0.010
    c_anchor = B.polar(r_anchor, th_s, z_belt + 0.006 * math.sin(th_s + 0.6))
    n_s = np.array([math.cos(th_s), math.sin(th_s), 0.0])
    t_s = np.array([-math.sin(th_s), math.cos(th_s), 0.0])
    up_s = np.array([0.0, 0.0, 1.0])
    steel_w = base_w.copy()
    steel_col = np.array([0.60, 0.61, 0.64, 1.0])
    # small leather belt loop holding the striker ring
    c_loop = c_anchor + n_s * 0.014
    add_superellipsoid(B, "Striker_Hanger", c_loop + up_s * (-0.012), t_s, n_s, up_s, 0.016, 0.010, 0.050,
                       TILE_LEATHER, base_w, nlat=8, nlon=12, e1=0.7, e2=0.6, grime=0.42, noise_seed=74.0,
                       uv_rect=(0.03, 0.03, 0.25, 0.25))
    # bronze ring
    ring_pts = np.array([(0.018 * math.cos(a), 0.018 * math.sin(a)) for a in np.linspace(0, TAU, 20, endpoint=False)])
    c_ring = c_loop + up_s * (-0.052) + n_s * 0.010
    nseg_r = 7
    rr_v, rr_u = [], []
    for i, pxy in enumerate(ring_pts):
        tg = ring_pts[(i + 1) % 20] - ring_pts[(i - 1) % 20]; tg /= max(1e-9, np.linalg.norm(tg)); n2 = np.array([-tg[1], tg[0]])
        for j in range(nseg_r):
            a = j / nseg_r * TAU
            rr_v.append(c_ring + t_s * (pxy[0] + n2[0] * 0.0036 * math.cos(a)) + up_s * (pxy[1] + n2[1] * 0.0036 * math.cos(a)) + n_s * (0.004 * math.sin(a)))
            rr_u.append([i / 20, j / nseg_r])
    rr_v = np.array(rr_v)
    rr_t0 = []
    for i in range(20):
        i2 = (i + 1) % 20
        for j in range(nseg_r):
            j2 = (j + 1) % nseg_r
            a = i * nseg_r + j; b = i * nseg_r + j2; c = i2 * nseg_r + j2; d = i2 * nseg_r + j
            rr_t0 += [(a, b, c), (a, c, d)]
    def rr_out(q, _):
        k = int(np.argmin([np.sum((q - (c_ring + t_s * pxy[0] + up_s * pxy[1])) ** 2) for pxy in ring_pts]))
        return q - (c_ring + t_s * ring_pts[k, 0] + up_s * ring_pts[k, 1])
    rr_t = B.orient_tris(rr_v, rr_t0, rr_out)
    B.add_piece("Striker_Ring", TILE_BRONZE, rr_v, rr_t, np.array(rr_u), weights=[base_w.copy() for _ in rr_v],
                colors=np.tile(steel_col, (len(rr_v), 1)), grime=0.22, noise_seed=75.0, uv_rect=(0.05, 0.05, 0.3, 0.3))

    # C-shaped forged striker: sweep a flat bar along a ~230 degree arc
    c_st = c_ring + up_s * (-0.070) + n_s * 0.012
    arc_n = 26
    bar_w, bar_t = 0.0095, 0.0052  # width across arc normal, thickness through plane
    st_v, st_u, st_c = [], [], []
    for i in range(arc_n):
        frac = i / (arc_n - 1)
        ang = math.radians(-118 + 236 * frac)
        pxy = np.array([0.028 * math.cos(ang), 0.028 * math.sin(ang) + 0.004])
        # tapered curled ends
        end_taper = 0.55 + 0.45 * math.sin(PI * frac) ** 0.35
        # local tangent/normal in arc plane (t_s, up_s)
        nx, ny = math.cos(ang), math.sin(ang)
        for j in range(8):
            a = j / 8 * TAU
            # rounded flat bar cross-section
            cu = math.copysign(abs(math.cos(a)) ** 0.55, math.cos(a))
            cv = math.copysign(abs(math.sin(a)) ** 0.55, math.sin(a))
            rad_dir = t_s * nx + up_s * ny
            inplane_tan = -t_s * ny + up_s * nx
            pt = c_st + t_s * pxy[0] + up_s * pxy[1] + rad_dir * (bar_w * 0.5 * end_taper * cu) + n_s * (bar_t * 0.5 * cv)
            st_v.append(pt); st_u.append([i / (arc_n - 1), j / 8]); st_c.append(steel_col * (0.85 + 0.15 * math.sin(i * 0.7)))
    st_v = np.array(st_v)
    st_t0 = []
    for i in range(arc_n - 1):
        for j in range(8):
            j2 = (j + 1) % 8
            a = i * 8 + j; b = i * 8 + j2; c = (i + 1) * 8 + j2; d = (i + 1) * 8 + j
            st_t0 += [(a, b, c), (a, c, d)]
    # close ends
    for end_i in (0, arc_n - 1):
        ci = len(st_v)
        frac = 0.0 if end_i == 0 else 1.0
        ang = math.radians(-118 + 236 * frac)
        c_end = c_st + t_s * (0.028 * math.cos(ang)) + up_s * (0.028 * math.sin(ang) + 0.004)
        st_v = np.vstack([st_v, c_end[None, :]]); st_u.append([frac, 0.5]); st_c.append(steel_col * 0.8)
        for j in range(8):
            j2 = (j + 1) % 8
            base = end_i * 8
            st_t0.append((ci, base + j, base + j2) if end_i == 0 else (ci, base + j2, base + j))
    centers_st = np.array([c_st + t_s * (0.028 * math.cos(math.radians(-118 + 236 * i / (arc_n - 1)))) + up_s * (0.028 * math.sin(math.radians(-118 + 236 * i / (arc_n - 1))) + 0.004) for i in range(arc_n)])
    def st_out(q, _):
        k = int(np.argmin(((centers_st - q[None, :]) ** 2).sum(1)))
        return q - centers_st[k]
    st_t = B.orient_tris(st_v, st_t0, st_out)
    B.add_piece("Striker_Iron", TILE_BRONZE, st_v, st_t, np.array(st_u), weights=[base_w.copy() for _ in st_v],
                colors=np.array(st_c), grime=0.20, noise_seed=76.0, uv_rect=(0.03, 0.03, 0.94, 0.94))
    # small flint pebble tucked in leather loop
    c_fl = c_loop + n_s * 0.022 + t_s * 0.020 + up_s * (-0.030)
    add_superellipsoid(B, "Striker_Flint", c_fl, t_s, n_s, up_s, 0.013, 0.008, 0.017, TILE_DARK, base_w,
                       nlat=8, nlon=12, e1=0.85, e2=0.85, grime=0.35, noise_seed=77.0, uv_rect=(0.03, 0.03, 0.3, 0.3))


def build_bronze_sword(B: Builder):
    """Sheathed bronze short sword on the right hip + complete standalone blade.

    Blade length ~33.5 cm, total sword ~50 cm, broad leaf/straight double-edged
    archaic bronze blade. Hip gear uses one rigid-weight blend identical to the belt.
    """
    belt_w = B.to_idx_weights({"pelvis": 0.70, "spine_01": 0.30})
    th_sw = math.radians(16.0)
    z_sw = B.belt_z - 0.012
    r_anchor = B.belt_r(th_sw, z_sw - B.belt_z, 0.016) + 0.010
    anchor = B.polar(r_anchor, th_sw, z_sw)
    n0 = np.array([math.cos(th_sw), math.sin(th_sw), 0.0])
    D = np.array([0.16, -0.34, -0.93]); D /= np.linalg.norm(D)
    W = np.cross(D, n0); W /= np.linalg.norm(W)
    N = np.cross(W, D); N /= np.linalg.norm(N)
    # make sure N points away from body
    if float(N @ n0) < 0:
        N = -N; W = -W
    Ls = 0.355
    M0 = anchor + N * 0.022 - D * 0.004

    def bend(s):
        return N * (0.010 * math.sin(PI * clamp(s / Ls)))

    def s_w(s):
        return float(np.interp(s, [0.0, 0.035, 0.20, 0.30, 0.342, Ls], [0.033, 0.0345, 0.0335, 0.0295, 0.022, 0.0065]))

    def s_t(s):
        return float(np.interp(s, [0.0, 0.03, 0.25, 0.335, Ls], [0.0125, 0.0135, 0.0125, 0.0105, 0.005]))

    # --- scabbard leather/wood body ---
    ss = np.concatenate([np.linspace(0, 0.30, 15), np.linspace(0.318, Ls, 9)])
    add_loft(B, "Scabbard_Body", M0, D, W, N, ss, np.array([s_w(s) for s in ss]), np.array([s_t(s) for s in ss]),
             20, 2.9, TILE_DARK, belt_w, close_start=True, close_end=True, bend_fn=bend,
             grime=0.42, noise_seed=81.0, uv_rect=(0.03, 0.03, 0.94, 0.94))

    def bronze_band(name, s0, s1, pad_w, pad_t, rows, grime=0.26):
        sb = np.linspace(s0, s1, rows)
        hw = np.array([s_w(s) + pad_w for s in sb])
        ht = np.array([s_t(s) + pad_t for s in sb])
        # slightly raised end lips
        if rows >= 3:
            hw[0] *= 1.015; ht[0] *= 1.02
            hw[-1] *= 1.015; ht[-1] *= 1.02
        add_loft(B, name, M0, D, W, N, sb, hw, ht, 20, 2.7, TILE_BRONZE, belt_w,
                 close_start=(s0 <= 0.001), close_end=False, bend_fn=bend,
                 grime=grime, noise_seed=82.0 + s0 * 100, uv_rect=(0.03, 0.03, 0.94, 0.94))

    bronze_band("Scabbard_Throat", 0.0, 0.038, 0.0038, 0.0028, 5)
    bronze_band("Scabbard_Band_Mid", 0.155, 0.187, 0.0032, 0.0025, 4)
    # chape (tip fitting) with a slightly flared cap
    sb = np.linspace(0.292, Ls, 8)
    hw = np.array([s_w(s) + 0.0040 + 0.0035 * float(smoothstep(0.32, Ls, s)) for s in sb])
    ht = np.array([s_t(s) + 0.0032 + 0.0022 * float(smoothstep(0.32, Ls, s)) for s in sb])
    add_loft(B, "Scabbard_Chape", M0, D, W, N, sb, hw, ht, 20, 2.7, TILE_BRONZE, belt_w,
             close_start=False, close_end=True, bend_fn=bend, grime=0.30, noise_seed=84.0,
             uv_rect=(0.03, 0.03, 0.94, 0.94))
    # small lobed drop at chape tip
    tip_c = M0 + D * (Ls + 0.008) + bend(Ls)
    add_superellipsoid(B, "Scabbard_Tip", tip_c, W, N, D, 0.014, 0.010, 0.016, TILE_BRONZE, belt_w,
                       nlat=8, nlon=14, e1=0.8, e2=0.8, grime=0.30, noise_seed=85.0, uv_rect=(0.05, 0.05, 0.3, 0.3))

    # --- suspension straps from two scabbard bands to belt ---
    for k, s_band in enumerate((0.075, 0.128)):
        # leather band ring around scabbard
        sr = np.linspace(s_band - 0.011, s_band + 0.011, 3)
        add_loft(B, f"Scabbard_StrapBand_{k}", M0, D, W, N, sr,
                 np.array([s_w(s) + 0.0052 for s in sr]), np.array([s_t(s) + 0.0036 for s in sr]),
                 16, 2.8, TILE_LEATHER, belt_w, close_start=False, close_end=False, bend_fn=bend,
                 grime=0.42, noise_seed=86.0 + k, uv_rect=(0.03, 0.03, 0.9, 0.25))
        # connector strap to belt: from top/inner side of band to a belt point
        c_band = M0 + D * s_band + bend(s_band) - W * 0.0 - N * 0.0
        # pick belt anchor slightly forward/back of sword anchor
        th_b = th_sw + (0.07 if k == 0 else -0.055)
        z_b = B.belt_z - 0.010 - 0.016 * k
        rb = B.belt_r(th_b, z_b - B.belt_z, 0.020)
        cbelt = B.polar(rb, th_b, z_b)
        c_start = c_band - W * (s_w(s_band) * 0.35) + N * (s_t(s_band) + 0.006)
        vv, uvs = [], []
        nrow_s = 7
        # direction across strap roughly along W/N blend orthogonal to line
        line = cbelt - c_start; line /= max(1e-9, np.linalg.norm(line))
        side = np.cross(line, N); side /= max(1e-9, np.linalg.norm(side))
        for i in range(nrow_s):
            t = i / (nrow_s - 1)
            c = c_start * (1 - t) + cbelt * t + N * (0.006 * math.sin(PI * t))
            for sc in (-1, 1):
                vv.append(c + side * (0.014 * sc)); uvs.append([0.5 + sc * 0.5, 1 - t])
        vv = np.array(vv)
        tt0 = []
        for i in range(nrow_s - 1):
            a = i * 2; tt0 += [(a, a + 1, a + 3), (a, a + 3, a + 2)]
        tt = B.orient_tris(vv, tt0, lambda q, _: N)
        B.add_piece(f"Scabbard_Hanger_{k}", TILE_LEATHER, vv, tt, np.array(uvs),
                    weights=[belt_w.copy() for _ in vv], grime=0.44, noise_seed=87.0 + k,
                    uv_rect=(0.03, 0.03, 0.35, 0.35))

    # ---------------- hilt ----------------
    G = M0 - D * 0.036  # guard centre
    H = -D               # up along hilt

    # guard: swept broad bar across W, sweeping height along D and thickness along N
    gu = np.linspace(-0.052, 0.052, 19)
    centers_guard, hu_g, hv_g = [], [], []
    for u in gu:
        au = abs(u) / 0.052
        c = G + W * u + D * (0.0055 * au ** 2)
        centers_guard.append(c)
        hu_g.append(0.0095 + 0.0045 * (1 - au))   # thickness along N
        hv_g.append(0.0170 * (1 - 0.58 * au ** 1.7) + 0.004)  # height along D
    # build custom loft along W using add_loft with origin G, axis W, U=N, V=D
    add_loft(B, "Sword_Guard", G, W, N, D, gu, np.array(hu_g), np.array(hv_g), 18, 2.7, TILE_BRONZE, belt_w,
             close_start=True, close_end=True, grime=0.27, noise_seed=88.0, uv_rect=(0.03, 0.03, 0.94, 0.94),
             bend_fn=lambda u: D * (0.0055 * (abs(u) / 0.052) ** 2))
    # guard central collar / blade root plate
    gh = np.array([0.004, 0.014, 0.026])
    add_loft(B, "Sword_Guard_Collar", G, H, W, N, gh,
             np.array([0.030, 0.029, 0.024]), np.array([0.013, 0.011, 0.008]), 16, 2.5, TILE_BRONZE, belt_w,
             close_start=True, close_end=False, grime=0.30, noise_seed=88.5, uv_rect=(0.03, 0.03, 0.5, 0.5))

    # visible blade stub between guard and scabbard mouth (s from -0.028 to +0.004 along D)
    sb = np.linspace(-0.030, 0.004, 6)
    bw_stub = np.array([0.024 + 0.005 * float(smoothstep(-0.03, 0.0, s)) for s in sb])
    bt_stub = np.array([0.0055 + 0.001 * float(smoothstep(-0.03, 0.0, s)) for s in sb])
    add_loft(B, "Sword_BladeStub", G, D, W, N, sb, bw_stub, bt_stub, 16, 1.45, TILE_BRONZE, belt_w,
             close_start=True, close_end=False, grime=0.24, noise_seed=89.0, uv_rect=(0.03, 0.03, 0.94, 0.94))

    # grip: 11cm leather-wrapped, waisted
    ga = np.linspace(0.020, 0.128, 12)
    hu_grip = np.array([0.0182 * (1.0 - 0.055 * math.sin(PI * (a - 0.020) / 0.108)) for a in ga])
    hv_grip = np.array([0.0142 * (1.0 - 0.055 * math.sin(PI * (a - 0.020) / 0.108)) for a in ga])
    def grip_mod(a, ang):
        return 1.0 + 0.050 * math.sin(TAU * (7.0 * (a - 0.020) / 0.108) + ang * 1.0) + 0.018 * math.sin(14.0 * ang + 3 * a * 100)
    add_loft(B, "Sword_Grip", G, H, W, N, ga, hu_grip, hv_grip, 16, 2.15, TILE_DARK, belt_w,
             close_start=True, close_end=True, mod_fn=grip_mod, grime=0.38, noise_seed=90.0,
             uv_rect=(0.03, 0.03, 0.94, 0.94))
    # bronze ferrules at both ends of grip
    for k, (a0, a1) in enumerate(((0.012, 0.028), (0.122, 0.139))):
        ar = np.linspace(a0, a1, 3)
        add_loft(B, f"Sword_Ferrule_{k}", G, H, W, N, ar,
                 np.full(3, 0.0212), np.full(3, 0.0168), 16, 2.2, TILE_BRONZE, belt_w,
                 close_start=(k == 0), close_end=(k == 1), grime=0.26, noise_seed=91.0 + k,
                 uv_rect=(0.03, 0.03, 0.94, 0.94))
    # lobed disc pommel
    pa = np.linspace(0.134, 0.172, 9)
    hu_p = np.array([0.010, 0.021, 0.028, 0.0305, 0.030, 0.027, 0.022, 0.015, 0.006])
    hv_p = np.array([0.0055, 0.0105, 0.0140, 0.0152, 0.0150, 0.0138, 0.0115, 0.008, 0.004])
    add_loft(B, "Sword_Pommel", G, H, W, N, pa, hu_p, hv_p, 20, 2.25, TILE_BRONZE, belt_w,
             close_start=False, close_end=True, grime=0.28, noise_seed=92.0, uv_rect=(0.03, 0.03, 0.94, 0.94))
    c_pom = G + H * 0.153
    add_lathe_stud(B, "Sword_Pommel_Boss_F", c_pom + N * 0.013, N, 0.010, 0.0045, TILE_BRONZE, belt_w, nseg=12, rings=4)
    add_lathe_stud(B, "Sword_Pommel_Boss_B", c_pom - N * 0.013, -N, 0.010, 0.0045, TILE_BRONZE, belt_w, nseg=12, rings=4)

    # ---------------- full blade for standalone export ----------------
    # Built as a separate piece list in canonical sword space (guard at origin, blade +Z, flat in XZ, thickness Y).
    canonical = []
    # transform helper world -> canonical basis (X=W, Y=N, Z=D)
    def to_can(p):
        rel = p - G
        return np.stack([rel @ W, rel @ N, rel @ D], axis=-1)
    # Blade: from z=0.012 to 0.342
    bz = np.concatenate([np.linspace(0.012, 0.30, 18), np.linspace(0.308, 0.342, 8)])
    def blade_w(z):
        w = float(np.interp(z, [0.012, 0.06, 0.13, 0.22, 0.30, 0.328, 0.342], [0.0270, 0.0300, 0.0325, 0.0280, 0.0190, 0.0105, 0.0018]))
        # nicks along edges
        w -= 0.0026 * math.exp(-((z - 0.205) / 0.008) ** 2) + 0.0020 * math.exp(-((z - 0.238) / 0.006) ** 2)
        return w
    def blade_t(z):
        return float(np.interp(z, [0.012, 0.20, 0.30, 0.342], [0.0062, 0.0056, 0.0038, 0.0009]))
    bws = np.array([blade_w(z) for z in bz]); bts = np.array([blade_t(z) for z in bz])
    O = np.zeros(3)
    # create blade as outfit piece too? Only in canonical extra list, so build manually via temporary copy of B.add_piece.
    def make_piece(name, tile, verts, tris, uvs, weights=None, colors=None, **kw):
        p = Piece(name=name, tile=tile, verts=verts, tris=tris, uv_local=uvs, weights=weights, colors=colors, **kw)
        p.compute_normals(); return p

    def loft_can(name, origin, axis, U, V, s_arr, hu, hv, nseg, p_exp, tile, close_start=False, close_end=False, mod_fn=None, **kw):
        # canonical version of add_loft returning Piece
        axis = axis / np.linalg.norm(axis); U = U / np.linalg.norm(U); V = V / np.linalg.norm(V)
        rows = len(s_arr)
        def sp(x, e): return math.copysign(abs(x) ** e, x)
        verts, uvs, centers = [], [], []
        for i, s in enumerate(s_arr):
            c = origin + axis * float(s); centers.append(c)
            for j in range(nseg):
                a = j / nseg * TAU
                m = mod_fn(float(s), a) if mod_fn else 1.0
                verts.append(c + U * (hu[i] * sp(math.cos(a), 2.0 / p_exp) * m) + V * (hv[i] * sp(math.sin(a), 2.0 / p_exp) * m))
                uvs.append([j / nseg, 1.0 - (s - s_arr[0]) / max(1e-9, s_arr[-1] - s_arr[0])])
        tris0 = []
        for i in range(rows - 1):
            for j in range(nseg):
                j2 = (j + 1) % nseg
                a = i * nseg + j; b = i * nseg + j2; c = (i + 1) * nseg + j2; d = (i + 1) * nseg + j
                tris0 += [(a, b, c), (a, c, d)]
        if close_start:
            pc = origin + axis * (float(s_arr[0]) - 0.003); pi = len(verts); verts.append(pc); uvs.append([0.5, 0.0]); centers.append(pc)
            for j in range(nseg):
                tris0.append((pi, (j + 1) % nseg, j))
        if close_end:
            pc = origin + axis * (float(s_arr[-1]) + 0.003); pi = len(verts); verts.append(pc); uvs.append([0.5, 1.0]); centers.append(pc)
            base = (rows - 1) * nseg
            for j in range(nseg):
                tris0.append((pi, base + j, base + (j + 1) % nseg))
        verts = np.array(verts); centers = np.array(centers)
        tris0 = np.array(tris0, np.int32)
        tris = []
        for tri in tris0:
            a, b, c = verts[tri[0]], verts[tri[1]], verts[tri[2]]
            fn = np.cross(b - a, c - a); cc = (a + b + c) / 3.0
            ctr = centers[np.argmin(((centers - cc[None, :]) ** 2).sum(1))]
            if float(fn @ (cc - ctr)) < 0: tris.append((tri[0], tri[2], tri[1]))
            else: tris.append(tuple(tri))
        return make_piece(name, tile, verts, np.array(tris, np.int32), np.array(uvs), **kw)

    xU = np.array([1.0, 0.0, 0.0]); yV = np.array([0.0, 1.0, 0.0]); zA = np.array([0.0, 0.0, 1.0])
    blade = loft_can("Bo_BronzeSword_Blade", O, zA, xU, yV, bz, bws, bts, 16, 1.45, TILE_BRONZE,
                     close_start=True, close_end=True, grime=0.25, noise_seed=95.0, uv_rect=(0.03, 0.03, 0.94, 0.94))
    # take guard/grip/ferrules/pommel from already-added B pieces and transform copies into canonical
    canon_pieces = [blade]
    for src_name in ("Sword_Guard", "Sword_Guard_Collar", "Sword_Grip", "Sword_Ferrule_0", "Sword_Ferrule_1",
                     "Sword_Pommel", "Sword_Pommel_Boss_F", "Sword_Pommel_Boss_B"):
        for p in B.pieces:
            if p.name == src_name:
                q = Piece(name="Bo_BronzeSword_" + src_name.replace("Sword_", ""), tile=p.tile, verts=to_can(p.verts),
                          tris=p.tris.copy(), uv_local=p.uv_local.copy(), colors=None if p.colors is None else p.colors.copy(),
                          grime=p.grime, hem_dirt=0.0, noise_seed=p.noise_seed, uv_rect=p.uv_rect)
                # canonical basis (W,N,D) may invert handedness; verify facing vs stored normals after transform
                q.compute_normals()
                src_n = p.normals
                # expected normal in canonical basis
                exp_n = np.stack([src_n @ W, src_n @ N, src_n @ D], axis=-1)
                if float(np.mean(np.sum(q.normals * exp_n, axis=1))) < 0:
                    q.tris = q.tris[:, [0, 2, 1]].copy(); q.compute_normals()
                canon_pieces.append(q)
                break
    B.extra_exports = getattr(B, "extra_exports", {})
    B.extra_exports["Bo_BronzeSword"] = canon_pieces
    print("SWORD anchor", np.round(anchor, 3), "M0", np.round(M0, 3), "tip", np.round(M0 + D * Ls, 3))


# ============================================================================
# Preview / export scaffolding (extended in part 2)
# ============================================================================

def basic_preview(B: Builder, path: Path, color_by_tile: bool = True, cam=None, target=(0, 0, 0.94), res=(820, 1040), samples=24):
    if bpy is None:
        raise RuntimeError("Blender required for preview")
    # Build one combined mesh for garments
    allv, allt, tile_ids = [], [], []
    voff = 0
    for p in B.pieces:
        allv.append(p.verts); allt.append(p.tris + voff); tile_ids.append(np.full(len(p.tris), p.tile, dtype=np.int32)); voff += len(p.verts)
    V = np.vstack(allv) if allv else np.zeros((0, 3)); T = np.vstack(allt) if allt else np.zeros((0, 3), int)
    me = bpy.data.meshes.new("BoWardrobePreview")
    me.from_pydata(V.tolist(), [], T.tolist()); me.update()
    for poly in me.polygons:
        poly.use_smooth = True
    ob = bpy.data.objects.new("BoWardrobePreview", me)
    bpy.context.collection.objects.link(ob)
    palette = [
        (0.34, 0.28, 0.22), (0.25, 0.21, 0.30), (0.17, 0.13, 0.10), (0.16, 0.11, 0.08),
        (0.46, 0.40, 0.31), (0.34, 0.16, 0.10), (0.48, 0.40, 0.24), (0.08, 0.06, 0.05),
    ]
    if color_by_tile:
        for ti, col in enumerate(palette):
            m = bpy.data.materials.new(f"TmpTile{ti}"); m.use_nodes = True
            bs = m.node_tree.nodes.get("Principled BSDF")
            bs.inputs["Base Color"].default_value = (*col, 1); bs.inputs["Roughness"].default_value = 0.82
            if ti == TILE_BRONZE:
                bs.inputs["Metallic"].default_value = 0.75; bs.inputs["Roughness"].default_value = 0.45
            me.materials.append(m)
        for poly, ti in zip(me.polygons, np.concatenate(tile_ids)):
            poly.material_index = int(ti)
    return ob


def build_all(B: Builder, with_cloak: bool = True, with_hide: bool = True, with_extras: bool = True, with_sword: bool = True):
    build_robe(B)
    build_sleeves(B)
    build_wraps_and_boots(B)
    build_sash_and_belt(B)
    if with_cloak:
        build_cloak_and_cowl(B)
    if with_hide:
        build_hide_mantle(B)
    if with_extras:
        build_belt_extras(B)
    if with_sword:
        build_bronze_sword(B)


if __name__ == "__main__":
    t0 = time.time()
    B = Builder()
    print("BODY loaded/warped", B.body_pos.shape, B.body_tris.shape, "t=%.1fs" % (time.time() - t0))
    build_all(B)
    totv = sum(len(p.verts) for p in B.pieces); tott = sum(len(p.tris) for p in B.pieces)
    print("PIECES", len(B.pieces), "verts", totv, "tris", tott)
    for p in B.pieces:
        print("  ", p.name, p.tile, len(p.verts), len(p.tris))
    # dump geometry for outside-Blender inspection
    outdir = ROOT / "Assets" / "Intermediate"; outdir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(outdir / "all_debug.npz",
                        **{f"{i:03d}__v": p.verts for i, p in enumerate(B.pieces)},
                        **{f"{i:03d}__t": p.tris for i, p in enumerate(B.pieces)})
