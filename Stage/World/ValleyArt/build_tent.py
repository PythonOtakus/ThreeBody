# -*- coding: utf-8 -*-
"""
build_tent.py  --  SM_CampHide / ancient hide ridge tent
Blender 5.2, background mode:
    blender --background --python build_tent.py

Outputs (next to this script):
    SM_CampHide.fbx
    Camp.blend

Design envelope: X 5.20 m, Y 3.80 m, Z 2.45 m; ground Z=0; origin at ground centre;
entrance faces +X. One mesh object, four material slots:
    Hide, DarkHide, Wood, Rope
All cloth is a closed, finite-thickness shell. Surface UVs are real-world scaled
so the procedural leather / fibre patterns tile in metres.
"""

import bpy
import bmesh
import math
import os
import sys
import traceback
from mathutils import Vector

# ----------------------------------------------------------------------------
# Constants / small maths helpers
# ----------------------------------------------------------------------------
HIDE, DARK, WOOD, ROPE = 0, 1, 2, 3
MAT_NAMES = ("Hide", "DarkHide", "Wood", "Rope")

TARGET_L = 5.20
TARGET_W = 3.80
TARGET_H = 2.45

YH = 1.82                      # half width of roof cloth (mid surface, parameter side)
ROOF_X0, ROOF_X1 = -2.53, 2.54
GX = -2.465                    # rear gable plane
FRONT_X = 2.460                # entrance curtain reference plane
TIE_Z, TIE_Y = 1.055, 0.740    # curtain tie height / free-edge lateral position
POST_X, POST_Y = 2.385, 0.840  # front door posts
FRAMES = (-2.08, 2.08)         # ridge support A-frames
PEGS = (-2.42, -1.62, -0.82, -0.02, 0.78, 1.58, 2.36)

RIDGE_Z0 = 2.430               # roof mid-surface height at ridge, x=0
EDGE_Z = 0.045                 # roof cloth edge height at ground
RIDGE_POLE_Z = 2.372
RIDGE_POLE_R = 0.047
TH_ROOF = 0.013
TH_GABLE = 0.012
TH_CURTAIN = 0.010
ROPE_R = 0.0095
V_MAX = 0.995

PI = math.pi


def clamp(x, lo, hi):
    return lo if x < lo else (hi if x > hi else x)


def smoothstep(a, b, x):
    if a == b:
        return 0.0 if x < a else 1.0
    t = clamp((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def unit(v):
    l = v.length
    if l < 1e-12:
        raise ValueError("Zero-length vector")
    return v / l


def lerp(a, b, t):
    return a + (b - a) * t


# ----------------------------------------------------------------------------
# Mesh accumulator
# ----------------------------------------------------------------------------
class MeshBuilder:
    def __init__(self):
        self.verts = []
        self.faces = []
        self.uvs = []
        self.mats = []
        self.smooth = []

    def add_vert(self, p):
        self.verts.append((float(p[0]), float(p[1]), float(p[2])))
        return len(self.verts) - 1

    def add_face(self, ids, mat, uv=None, smooth=True):
        ids = tuple(int(i) for i in ids)
        if len(set(ids)) != len(ids):
            raise ValueError("Degenerate face with repeated vertex: %r" % (ids,))
        if uv is None:
            uv = [(0.0, 0.0)] * len(ids)
        if len(uv) != len(ids):
            raise ValueError("UV count does not match face")
        self.faces.append(ids)
        self.uvs.append([(float(a), float(b)) for a, b in uv])
        self.mats.append(int(mat))
        self.smooth.append(bool(smooth))


# ----------------------------------------------------------------------------
# Generic closed geometry helpers
# ----------------------------------------------------------------------------
def add_shell(mb, pos, mat, thickness, uv_grid=None, flip=False, rim=True,
              smooth=True, rim_mat=None, tag=""):
    """Closed thick sheet from an (nu x nv) grid of mid-surface points."""
    nu, nv = len(pos), len(pos[0])
    if nu < 2 or nv < 2:
        raise ValueError("shell grid too small: " + tag)
    top = [[0] * nv for _ in range(nu)]
    bot = [[0] * nv for _ in range(nu)]
    half = thickness * 0.5
    for i in range(nu):
        for j in range(nv):
            im, ip = max(i - 1, 0), min(i + 1, nu - 1)
            jm, jp = max(j - 1, 0), min(j + 1, nv - 1)
            du = pos[ip][j] - pos[im][j]
            dv = pos[i][jp] - pos[i][jm]
            n = du.cross(dv)
            if n.length < 1e-10:
                raise ValueError("Degenerate shell normal at %s (%d,%d)" % (tag, i, j))
            n = unit(n) * (-1.0 if flip else 1.0)
            top[i][j] = mb.add_vert(pos[i][j] + n * half)
            bot[i][j] = mb.add_vert(pos[i][j] - n * half)

    if uv_grid is None:
        uv_grid = [[(i / max(1, nu - 1), j / max(1, nv - 1)) for j in range(nv)]
                   for i in range(nu)]

    for i in range(nu - 1):
        for j in range(nv - 1):
            ids_t = [top[i][j], top[i + 1][j], top[i + 1][j + 1], top[i][j + 1]]
            uv_t = [uv_grid[i][j], uv_grid[i + 1][j],
                    uv_grid[i + 1][j + 1], uv_grid[i][j + 1]]
            ids_b = [bot[i][j], bot[i + 1][j], bot[i + 1][j + 1], bot[i][j + 1]]
            uv_b = list(uv_t)
            if flip:
                ids_t.reverse()
                uv_t.reverse()
                ids_b.reverse()
                uv_b.reverse()
            mb.add_face(ids_t, mat, uv_t, smooth)
            mb.add_face(ids_b, mat, uv_b, smooth)

    if rim:
        rmat = mat if rim_mat is None else rim_mat
        loop = []
        for i in range(nu - 1):
            loop.append((i, 0))
        for j in range(nv - 1):
            loop.append((nu - 1, j))
        for i in range(nu - 1, 0, -1):
            loop.append((i, nv - 1))
        for j in range(nv - 1, 0, -1):
            loop.append((0, j))
        if flip:
            loop.reverse()
        n = len(loop)
        for k in range(n):
            i0, j0 = loop[k]
            i1, j1 = loop[(k + 1) % n]
            ids = [top[i0][j0], bot[i0][j0], bot[i1][j1], top[i1][j1]]
            u0, u1 = k * 0.05, (k + 1) * 0.05
            uv = [(u0, 0.0), (u0, 0.02), (u1, 0.02), (u1, 0.0)]
            mb.add_face(ids, rmat, uv, smooth)


def add_slab(mb, top_pos, bot_pos, mat, uv_grid, rim=True, smooth=True):
    """Closed slab between matching top/bottom grids."""
    nu, nv = len(top_pos), len(top_pos[0])
    top = [[mb.add_vert(top_pos[i][j]) for j in range(nv)] for i in range(nu)]
    bot = [[mb.add_vert(bot_pos[i][j]) for j in range(nv)] for i in range(nu)]
    for i in range(nu - 1):
        for j in range(nv - 1):
            uv_t = [uv_grid[i][j], uv_grid[i + 1][j],
                    uv_grid[i + 1][j + 1], uv_grid[i][j + 1]]
            mb.add_face([top[i][j], top[i + 1][j], top[i + 1][j + 1], top[i][j + 1]],
                        mat, uv_t, smooth)
            mb.add_face([bot[i][j], bot[i][j + 1], bot[i + 1][j + 1], bot[i + 1][j]],
                        mat, list(reversed(uv_t)), smooth)
    if rim:
        loop = []
        for i in range(nu - 1):
            loop.append((i, 0))
        for j in range(nv - 1):
            loop.append((nu - 1, j))
        for i in range(nu - 1, 0, -1):
            loop.append((i, nv - 1))
        for j in range(nv - 1, 0, -1):
            loop.append((0, j))
        n = len(loop)
        for k in range(n):
            i0, j0 = loop[k]
            i1, j1 = loop[(k + 1) % n]
            u0, u1 = k * 0.05, (k + 1) * 0.05
            mb.add_face([top[i0][j0], bot[i0][j0], bot[i1][j1], top[i1][j1]],
                        mat, [(u0, 0.0), (u0, 0.02), (u1, 0.02), (u1, 0.0)], smooth)


def add_tube(mb, pts, radii, mat, sides=6, closed=False, caps=True,
             smooth=True, tag=""):
    """Round tube along a polyline, with optional end caps."""
    pts = [Vector(p) for p in pts]
    n = len(pts)
    if n < 2:
        raise ValueError("tube needs >=2 points: " + tag)
    if isinstance(radii, (int, float)):
        rads = [float(radii)] * n
    else:
        rads = [float(r) for r in radii]
        if len(rads) != n:
            raise ValueError("radii length mismatch: " + tag)
    for k in range(n - 1):
        if (pts[k + 1] - pts[k]).length < 1e-7:
            raise ValueError("duplicate tube point: " + tag)

    tang = []
    for i in range(n):
        if closed:
            t = pts[(i + 1) % n] - pts[(i - 1) % n]
        elif i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        tang.append(unit(t))

    ref = Vector((0.0, 0.0, 1.0))
    if abs(tang[0].dot(ref)) > 0.9:
        ref = Vector((1.0, 0.0, 0.0))
    nrm = [unit(ref - tang[0] * ref.dot(tang[0]))]
    for i in range(1, n):
        t = tang[i]
        nn = nrm[-1] - t * nrm[-1].dot(t)
        if nn.length < 1e-7:
            r2 = Vector((0.0, 0.0, 1.0))
            if abs(t.dot(r2)) > 0.9:
                r2 = Vector((1.0, 0.0, 0.0))
            nn = r2 - t * r2.dot(t)
        nrm.append(unit(nn))

    s_cum = [0.0]
    for i in range(1, n):
        s_cum.append(s_cum[-1] + (pts[i] - pts[i - 1]).length)
    total = s_cum[-1] + ((pts[0] - pts[-1]).length if closed else 0.0)

    rings = []
    for i in range(n):
        b = tang[i].cross(nrm[i])
        ring = []
        for j in range(sides):
            a = 2.0 * PI * j / sides
            p = pts[i] + nrm[i] * (math.cos(a) * rads[i]) + b * (math.sin(a) * rads[i])
            ring.append(mb.add_vert(p))
        rings.append(ring)

    seg_count = n if closed else n - 1
    for i in range(seg_count):
        i2 = (i + 1) % n
        u0 = s_cum[i]
        u1 = s_cum[i + 1] if i + 1 < n else total
        c0 = 2.0 * PI * rads[i]
        c1 = 2.0 * PI * rads[i2]
        for j in range(sides):
            j2 = (j + 1) % sides
            v0, v1 = c0 * j / sides, c0 * (j + 1) / sides
            w0, w1 = c1 * j / sides, c1 * (j + 1) / sides
            mb.add_face([rings[i][j], rings[i][j2], rings[i2][j2], rings[i2][j]],
                        mat, [(u0, v0), (u0, v1), (u1, w1), (u1, w0)], smooth)

    if caps and not closed:
        c0 = mb.add_vert(pts[0])
        c1 = mb.add_vert(pts[-1])
        for j in range(sides):
            j2 = (j + 1) % sides
            a0, a1 = 2.0 * PI * j / sides, 2.0 * PI * (j + 1) / sides
            r = rads[0]
            mb.add_face([c0, rings[0][j2], rings[0][j]], mat,
                        [(0.0, 0.0), (math.cos(a1) * r, math.sin(a1) * r),
                         (math.cos(a0) * r, math.sin(a0) * r)], False)
            r = rads[-1]
            mb.add_face([c1, rings[-1][j], rings[-1][j2]], mat,
                        [(0.0, 0.0), (math.cos(a0) * r, math.sin(a0) * r),
                         (math.cos(a1) * r, math.sin(a1) * r)], False)


def add_ellipsoid(mb, center, radii, mat, segs=8, rings=4, jitter=0.0, seed=0.0):
    """Low-poly closed knot / pebble blob."""
    center = Vector(center)
    top = mb.add_vert(center + Vector((0.0, 0.0, radii[2])))
    bot = mb.add_vert(center - Vector((0.0, 0.0, radii[2])))
    grid = []
    for r in range(1, rings):
        phi = PI * r / rings
        z = math.cos(phi)
        rr = math.sin(phi)
        row = []
        for s in range(segs):
            th = 2.0 * PI * s / segs
            fac = 1.0 + jitter * math.sin(seed + 1.7 * r + 2.3 * s)
            p = center + Vector((rr * math.cos(th) * radii[0] * fac,
                                 rr * math.sin(th) * radii[1] * fac,
                                 z * radii[2]))
            row.append(mb.add_vert(p))
        grid.append(row)

    for s in range(segs):
        s2 = (s + 1) % segs
        mb.add_face([top, grid[0][s], grid[0][s2]], mat,
                    [(0.0, 0.0), (0.1, 0.0), (0.05, 0.1)], True)
        mb.add_face([bot, grid[-1][s2], grid[-1][s]], mat,
                    [(0.0, 0.0), (0.1, 0.0), (0.05, 0.1)], True)
    for r in range(len(grid) - 1):
        for s in range(segs):
            s2 = (s + 1) % segs
            mb.add_face([grid[r][s], grid[r + 1][s], grid[r + 1][s2], grid[r][s2]],
                        mat, [(0.0, 0.0), (0.1, 0.0), (0.1, 0.1), (0.0, 0.1)], True)


def helix_points(center, axis, radii, turns, axial_len, phase=0.0,
                 segs_per_turn=10, sign=1.0):
    """Helix around axis. For axis X radii=(vertical, horizontal); for axis Z (rx, ry)."""
    center = Vector(center)
    axis = unit(Vector(axis))
    if isinstance(radii, (int, float)):
        ru = rv = float(radii)
    else:
        ru, rv = float(radii[0]), float(radii[1])
    ref = Vector((0.0, 0.0, 1.0))
    if abs(axis.z) > 0.9:
        ref = Vector((1.0, 0.0, 0.0))
    u = unit(ref - axis * ref.dot(axis))
    v = axis.cross(u)
    n = max(4, int(round(abs(turns) * segs_per_turn)))
    pts = []
    for k in range(n + 1):
        f = k / n
        ang = phase + sign * 2.0 * PI * turns * f
        pts.append(center + axis * (axial_len * (f - 0.5)) +
                   u * (ru * math.cos(ang)) + v * (rv * math.sin(ang)))
    return pts


def add_ribbon(mb, samples, normals, width, thick, mat, smooth=True):
    """Closed rectangular leather seam tape following a sampled surface curve."""
    n = len(samples)
    hw = width * 0.5
    s_along = [0.0]
    for k in range(1, n):
        s_along.append(s_along[-1] + (samples[k] - samples[k - 1]).length)
    rings = []
    for k in range(n):
        if k == 0:
            t = samples[1] - samples[0]
        elif k == n - 1:
            t = samples[-1] - samples[-2]
        else:
            t = samples[k + 1] - samples[k - 1]
        t = unit(t)
        nn = unit(normals[k])
        ac = unit(t.cross(nn))
        base = samples[k]
        corners = (base + nn * thick + ac * hw, base + nn * thick - ac * hw,
                   base - ac * hw, base + ac * hw)
        rings.append([mb.add_vert(p) for p in corners])
    for k in range(n - 1):
        a, b = rings[k], rings[k + 1]
        u0, u1 = s_along[k], s_along[k + 1]
        for i in range(4):
            i2 = (i + 1) % 4
            v0 = i * thick
            v1 = (i + 1) * thick
            mb.add_face([a[i], a[i2], b[i2], b[i]], mat,
                        [(u0, v0), (u0, v1), (u1, v1), (u1, v0)], smooth)
    r0, r1 = rings[0], rings[-1]
    mb.add_face([r0[0], r0[3], r0[2], r0[1]], mat,
                [(0.0, 0.0), (0.0, width), (thick, width), (thick, 0.0)], smooth)
    mb.add_face([r1[0], r1[1], r1[2], r1[3]], mat,
                [(s_along[-1], 0.0), (s_along[-1], width),
                 (s_along[-1] + thick, width), (s_along[-1] + thick, 0.0)], smooth)


def add_stitch_bar(mb, p, tangent, normal, length=0.025, width=0.0038,
                   height=0.0034, mat=ROPE):
    """Small raised saddle-stitch bar sitting on a surface at point p."""
    t = unit(Vector(tangent))
    n = unit(Vector(normal))
    ac = t.cross(n)
    if ac.length < 1e-7:
        raise ValueError("stitch tangent parallel to normal")
    ac = unit(ac)
    p = Vector(p)
    hl, hw = length * 0.5, width * 0.5
    base = [p - t * hl - ac * hw, p + t * hl - ac * hw,
            p + t * hl + ac * hw, p - t * hl + ac * hw]
    r0 = p - t * hl * 0.70 + n * height
    r1 = p + t * hl * 0.70 + n * height
    v = [mb.add_vert(q) for q in base]
    e0, e1 = mb.add_vert(r0), mb.add_vert(r1)
    L, W, H = length, width, height
    mb.add_face([v[0], v[1], e1, e0], mat,
                [(0.0, 0.0), (L, 0.0), (L * 0.8, W * 0.5), (L * 0.2, W * 0.5)], True)
    mb.add_face([v[2], v[3], e0, e1], mat,
                [(0.0, W), (L, W), (L * 0.8, W * 0.5), (L * 0.2, W * 0.5)], True)
    mb.add_face([v[1], v[2], e1], mat, [(L, 0.0), (L, W), (L * 0.8, W * 0.5)], True)
    mb.add_face([v[3], v[0], e0], mat, [(L, W), (L, 0.0), (L * 0.2, W * 0.5)], True)
    mb.add_face([v[0], v[3], v[2], v[1]], mat,
                [(0.0, 0.0), (L, 0.0), (L, W), (0.0, W)], True)


# ----------------------------------------------------------------------------
# Roof cloth surface
# ----------------------------------------------------------------------------
def ridge_z(x):
    return RIDGE_Z0 - 0.008 * (x / 2.55) ** 2 + 0.0015 * (math.sin(1.9 * x + 0.3) - math.sin(0.3))


def roof_profile(t):
    t = clamp(t, 0.0, 1.0)
    return 0.78 * t + 0.22 * (t ** 1.28)


def roof_base(x, y):
    t = abs(y) / YH
    zc = ridge_z(x)
    return Vector((x, y, zc - (zc - EDGE_Z) * roof_profile(t)))


def roof_base_normal(x, y):
    e = 0.004
    zx = (roof_base(x + e, y).z - roof_base(x - e, y).z) / (2.0 * e)
    zy = (roof_base(x, y + e).z - roof_base(x, y - e).z) / (2.0 * e)
    return unit(Vector((-zx, -zy, 1.0)))


def roof_disp(x, y):
    """Cloth tension / sag / peg scallops, as normal displacement in metres."""
    t = min(1.0, abs(y) / YH)
    s = 1.0 if y >= 0.0 else -1.0
    mask = smoothstep(0.0, 0.075, t)
    d = 0.0

    # broad belly and gentle sag between supports
    d += 0.016 * (math.sin(PI * t) ** 1.35) * (
        0.55 + 0.45 * math.sin(PI * clamp((x - ROOF_X0) / (ROOF_X1 - ROOF_X0), 0.0, 1.0)))
    # long diagonal tension wave
    d += 0.0065 * mask * (math.sin(PI * t) ** 0.7) * math.sin(
        2.0 * PI * (x / 1.45 + 0.40 * t * s) + 0.6 * s + 0.4)
    # shorter ripples toward the lower slopes
    d += 0.0042 * mask * (t ** 1.15) * math.sin(
        2.0 * PI * (x / 0.56 + 0.22 * s) + 2.1 * t + 0.7 * s) * (
        0.65 + 0.35 * math.sin(PI * x / 1.9 + 0.8 * s))

    # tension folds fanning out from every side peg
    for xp in PEGS:
        dx = x - xp
        dyt = 0.52 * (1.0 - t)
        r = math.sqrt(dx * dx + dyt * dyt + 0.00035)
        th = math.atan2(dyt, dx)
        env = math.exp(-(r / 0.50) ** 2) * mask
        d += 0.013 * env * math.sin(6.0 * th + 4.2 * r + 0.45 * s) * (
            0.62 + 0.38 * math.cos(1.8 * dx + 0.5 * s))

    # small compression wrinkles radiating from ridge lashings
    for xf in FRAMES:
        dx = x - xf
        r = math.sqrt((dx / 0.50) ** 2 + (y / 0.64) ** 2)
        d += 0.0075 * math.exp(-r * r) * math.sin(12.5 * y + 4.0 * dx + 0.7 * s) * (
            1.0 - 0.4 * t) * mask

    # scalloped lower edge between pegs (lifted between pegs, pinned at pegs)
    edge_w = math.exp(-((1.0 - t) / 0.14) ** 2)
    ph = PI * (x - PEGS[0]) / 0.7967
    d += 0.015 * edge_w * (abs(math.sin(ph)) ** 1.6)
    return d


def roof_mid(x, y):
    return roof_base(x, y) + roof_base_normal(x, y) * roof_disp(x, y)


def roof_mid_normal(x, y):
    e = 0.006
    px = roof_mid(x + e, y) - roof_mid(x - e, y)
    py = roof_mid(x, y + e) - roof_mid(x, y - e)
    return unit(px.cross(py))


def roof_top(x, y, extra=0.0):
    pm = roof_mid(x, y)
    n = roof_mid_normal(x, y)
    return pm + n * (TH_ROOF * 0.5 + extra), n


def roof_under(x, y):
    pm = roof_mid(x, y)
    n = roof_mid_normal(x, y)
    return pm - n * (TH_ROOF * 0.5)


# ----------------------------------------------------------------------------
# Rear gable surface
# ----------------------------------------------------------------------------
def gable_ztop(a):
    return roof_under(GX, YH * a).z - 0.0045


def gable_bulge(a, b):
    aa = clamp(abs(a), 0.0, 1.0)
    bb = clamp(b, 0.0, 1.0)
    bulge = 0.026 * math.sin(PI * bb) * ((max(0.0, 1.0 - aa * aa)) ** 0.7)
    wav = (0.0085 * math.sin(2.1 * PI * a + 0.4) * math.sin(PI * bb) +
           0.0045 * math.sin(3.7 * PI * bb + 2.2 * a + 0.6) * (math.sin(PI * bb) ** 0.7))
    return bulge + wav


def gable_mid(a, b):
    a = clamp(a, -1.0, 1.0)
    b = clamp(b, 0.0, 1.0)
    ztop = gable_ztop(a)
    z = 0.013 + (ztop - 0.013) * b
    return Vector((GX - gable_bulge(a, b), YH * a, z))


def gable_normal(a, b):
    e = 0.004
    a0, a1 = clamp(a - e, -1.0, 1.0), clamp(a + e, -1.0, 1.0)
    b0, b1 = clamp(b - e, 0.0, 1.0), clamp(b + e, 0.0, 1.0)
    da = gable_mid(a1, b) - gable_mid(a0, b)
    db = gable_mid(a, b1) - gable_mid(a, b0)
    n = da.cross(db)
    if n.length < 1e-10:
        return Vector((-1.0, 0.0, 0.0))
    return -unit(n)


def gable_top(a, b, extra=0.0):
    n = gable_normal(a, b)
    return gable_mid(a, b) + n * (TH_GABLE * 0.5 + extra), n


def gable_yz(y, z, extra=0.0):
    a = clamp(y / YH, -0.992, 0.992)
    zt = gable_ztop(a)
    b = clamp((z - 0.013) / max(1e-4, zt - 0.013), 0.012, 0.985)
    p, n = gable_top(a, b, extra)
    return p, n


# ----------------------------------------------------------------------------
# Entrance curtain surface
# ----------------------------------------------------------------------------
def curtain_free_abs(z, zref):
    """Lateral |y| of the free curtain edge at height z."""
    if z <= TIE_Z:
        tl = clamp((z - 0.026) / (TIE_Z - 0.026), 0.0, 1.0)
        return TIE_Y + 0.010 * math.sin(1.7 * PI * tl + 0.2) * math.sin(PI * tl)
    q = clamp((z - TIE_Z) / max(1e-5, zref - TIE_Z), 0.0, 1.0)
    return TIE_Y * (1.0 - q ** 1.12)


def outer_y_actual_at_z(x, z):
    """Find the actual |y| of the roof cloth line whose underside is at height z."""
    lo, hi = 0.0, YH * 0.999
    for _ in range(36):
        mid = 0.5 * (lo + hi)
        if roof_under(x, mid).z > z:
            lo = mid
        else:
            hi = mid
    return abs(roof_under(x, 0.5 * (lo + hi)).y)


def curtain_mid(side, u, v):
    """Mid-surface of one curtain flap. u: 0 attached slope -> 1 free edge.
    v: 0 bottom -> V_MAX near ridge. side=+1 (right / +Y) or -1."""
    u = clamp(u, 0.0, 1.0)
    v = clamp(v, 0.0, 1.0)
    yp = YH * 0.997 * (1.0 - v)
    pout = roof_under(FRONT_X, side * yp)
    O = abs(pout.y)
    zr = pout.z
    zref = roof_under(FRONT_X, 0.0).z

    F = curtain_free_abs(zr, zref)
    if F > O - 0.0015:
        F = max(0.0, O - 0.0015)

    y_abs = F + (O - F) * u
    y = side * y_abs

    spu = math.sin(PI * u)
    spv = math.sin(PI * clamp(v, 0.0, 1.0))
    tie_w = math.exp(-((zr - TIE_Z) / 0.30) ** 2)

    x = FRONT_X + (pout.x - FRONT_X) * ((1.0 - u) ** 2)
    fold = 0.006 * spu * (0.25 + 0.75 * spv)
    fold += 0.027 * tie_w * (spu ** 0.75) * math.sin(
        4.4 * PI * u + 0.9 * math.sin((zr - TIE_Z) * 3.0) + 0.4 * side)
    fold += 0.020 * (spu ** 0.8) * math.sin(
        3.6 * PI * u + 1.8 * zr + 0.5 * side) * (1.0 - 0.55 * tie_w) * (0.30 + 0.70 * spv)
    fold += 0.0055 * math.sin(9.0 * u + 4.0 * v + 0.6 * side) * (spu ** 0.9) * spv
    fold += 0.012 * (spu ** 0.8) * math.sin(4.1 * PI * u + 0.3 + 0.6 * side) * ((1.0 - v) ** 2)
    x += fold

    z = zr
    z -= 0.014 * ((1.0 - v) ** 3) * (1.0 - (1.0 - u) ** 3)
    z += 0.0075 * tie_w * (spu ** 1.2) * math.sin(3.0 * PI * u + 0.7 * side + 0.4)
    return Vector((x, y, z))


# ----------------------------------------------------------------------------
# Roof sheet, seams, patches, hems
# ----------------------------------------------------------------------------
def build_roof_sheet(mb):
    nx, ny = 52, 30
    pos, uvg = [], []
    for i in range(nx + 1):
        x = ROOF_X0 + (ROOF_X1 - ROOF_X0) * i / nx
        row_p, row_uv = [], []
        for j in range(ny + 1):
            y = -YH + 2.0 * YH * j / ny
            row_p.append(roof_mid(x, y))
            row_uv.append(((x - ROOF_X0) * 0.92, (y + YH) * 0.92))
        pos.append(row_p)
        uvg.append(row_uv)
    add_shell(mb, pos, HIDE, TH_ROOF, uvg, flip=False, rim=True, smooth=True, tag="roof")


def roof_patch_xy(cx, cy, hx, hy, rot, a, b):
    ax = hx * a * (1.0 + 0.025 * math.sin(1.7 * PI * b + 0.3))
    by = hy * b * (1.0 + 0.030 * math.sin(1.3 * PI * a + 0.7))
    ca, sa = math.cos(rot), math.sin(rot)
    return cx + ax * ca - by * sa, cy + ax * sa + by * ca


def add_roof_patch(mb, cx, cy, hx, hy, rot, seed):
    nu, nv = 8, 7
    pos, uvg = [], []
    for i in range(nu):
        a = -1.0 + 2.0 * i / (nu - 1)
        rp, ru = [], []
        for j in range(nv):
            b = -1.0 + 2.0 * j / (nv - 1)
            x, y = roof_patch_xy(cx, cy, hx, hy, rot, a, b)
            p, _ = roof_top(x, y, 0.0022)
            rp.append(p)
            ru.append((x * 0.95, y * 0.95))
        pos.append(rp)
        uvg.append(ru)
    add_shell(mb, pos, DARK, 0.0045, uvg, flip=False, rim=True, tag="roof_patch")

    edges = [((-1.0, -1.0), (1.0, 0.0), (0.0, 1.0), 1.0, 2.0 * hx),
             ((1.0, -1.0), (0.0, 1.0), (-1.0, 0.0), 1.0, 2.0 * hy),
             ((1.0, 1.0), (-1.0, 0.0), (0.0, -1.0), 1.0, 2.0 * hx),
             ((-1.0, 1.0), (0.0, -1.0), (1.0, 0.0), 1.0, 2.0 * hy)]
    for start, direc, inw, _, length in edges:
        cnt = max(3, int(round(length / 0.070)))
        for k in range(cnt):
            ft = (k + 0.5) / cnt
            off = 0.012
            if abs(inw[0]) > 0.5:
                offa, offb = inw[0] * off / hx, 0.0
            else:
                offa, offb = 0.0, inw[1] * off / hy
            a_c = start[0] + direc[0] * ft + offa
            b_c = start[1] + direc[1] * ft + offb
            x, y = roof_patch_xy(cx, cy, hx, hy, rot, a_c, b_c)
            p, n = roof_top(x, y, 0.0046)
            a1, b1 = a_c + direc[0] * 0.035, b_c + direc[1] * 0.035
            a2, b2 = a_c - direc[0] * 0.035, b_c - direc[1] * 0.035
            x1, y1 = roof_patch_xy(cx, cy, hx, hy, rot, a1, b1)
            x2, y2 = roof_patch_xy(cx, cy, hx, hy, rot, a2, b2)
            p1, _ = roof_top(x1, y1, 0.0046)
            p2, _ = roof_top(x2, y2, 0.0046)
            add_stitch_bar(mb, p, p1 - p2, n, length=0.024, width=0.0036,
                           height=0.0032, mat=ROPE)


def build_roof_details(mb):
    # sewn roof panels: seam tapes + two rows of stitches + two repairs
    seam_xs = (-1.30, -0.02, 1.28)
    ny_rib = 42
    ymin, ymax = -YH * 0.984, YH * 0.984
    for xs in seam_xs:
        samples, normals = [], []
        for k in range(ny_rib + 1):
            y = ymin + (ymax - ymin) * k / ny_rib
            p, n = roof_top(xs, y, 0.0002)
            samples.append(p)
            normals.append(n)
        add_ribbon(mb, samples, normals, 0.034, 0.0060, DARK)

        y_st = -1.75
        while y_st <= 1.7501:
            for sgn in (-1.0, 1.0):
                x_off = xs + sgn * (0.017 + 0.0068)
                p, n = roof_top(x_off, y_st, 0.0002)
                tan = unit(roof_mid(x_off, y_st + 0.012) - roof_mid(x_off, y_st - 0.012))
                add_stitch_bar(mb, p, tan, n, length=0.028, width=0.0040,
                               height=0.0036, mat=ROPE)
            y_st += 0.070

    add_roof_patch(mb, -0.66, 0.93, 0.25, 0.19, 0.10, 1.0)
    add_roof_patch(mb, 0.64, -0.98, 0.23, 0.165, -0.14, 2.0)

    # rolled leather binding around the roof perimeter
    side_n = 44
    for s in (-1.0, 1.0):
        pts = []
        for k in range(side_n + 1):
            x = ROOF_X0 + (ROOF_X1 - ROOF_X0) * k / side_n
            pts.append(roof_mid(x, s * YH))
        add_tube(mb, pts, 0.013, DARK, sides=5, caps=True, tag="roof_side_hem")

    edge_n = 28
    for xe, tag in ((ROOF_X0, "roof_back_hem"), (ROOF_X1, "roof_front_hem")):
        pts = []
        for k in range(edge_n + 1):
            y = -YH + 2.0 * YH * k / edge_n
            pts.append(roof_mid(xe, y))
        add_tube(mb, pts, 0.013, DARK, sides=5, caps=True, tag=tag)


# ----------------------------------------------------------------------------
# Rear gable
# ----------------------------------------------------------------------------
def build_gable(mb):
    na, nb = 24, 16
    pos, uvg = [], []
    for i in range(na + 1):
        a = -1.0 + 2.0 * i / na
        rp, ru = [], []
        for j in range(nb + 1):
            b = j / nb
            rp.append(gable_mid(a, b))
            ru.append(((a + 1.0) * 0.5 * 3.64 * 0.9, b * 2.40 * 0.9))
        pos.append(rp)
        uvg.append(ru)
    add_shell(mb, pos, HIDE, TH_GABLE, uvg, flip=True, rim=True, smooth=True, tag="gable")

    # two vertical sewn seams
    for a_s in (-0.46, 0.31):
        samples, normals = [], []
        for k in range(21):
            b = 0.05 + 0.91 * k / 20.0
            p, n = gable_top(a_s, b, 0.0002)
            samples.append(p)
            normals.append(n)
        add_ribbon(mb, samples, normals, 0.032, 0.0060, DARK)
        for k in range(20):
            b = 0.068 + (0.936 - 0.068) * k / 19.0
            for sgn in (-1.0, 1.0):
                da = sgn * (0.016 + 0.0068) / YH
                a_off = clamp(a_s + da, -0.96, 0.96)
                p, n = gable_top(a_off, b, 0.0002)
                tan = unit(gable_top(a_off, b + 0.006, 0.0002)[0] -
                           gable_top(a_off, b - 0.006, 0.0002)[0])
                add_stitch_bar(mb, p, tan, n, length=0.026, width=0.0038,
                               height=0.0034, mat=ROPE)

    # leather repair patch on rear wall
    yc, zc, hy, hz, rot = 0.74, 0.86, 0.215, 0.165, -0.08
    cr, sr = math.cos(rot), math.sin(rot)

    def patch_yz(a, b):
        ay, by = hy * a * (1.0 + 0.025 * math.sin(1.8 * PI * b + 0.4)), \
                 hz * b * (1.0 + 0.030 * math.sin(1.2 * PI * a + 0.2))
        return yc + ay * cr - by * sr, zc + ay * sr + by * cr

    nu, nv = 7, 6
    pos, uvg = [], []
    for i in range(nu):
        a = -1.0 + 2.0 * i / (nu - 1)
        rp, ru = [], []
        for j in range(nv):
            b = -1.0 + 2.0 * j / (nv - 1)
            yy, zz = patch_yz(a, b)
            p, _ = gable_yz(yy, zz, 0.0022)
            rp.append(p)
            ru.append((yy * 0.95, zz * 0.95))
        pos.append(rp)
        uvg.append(ru)
    add_shell(mb, pos, DARK, 0.0045, uvg, flip=True, rim=True, tag="gable_patch")

    # perimeter stitches of the rear patch
    edges = [((-1.0, -1.0), (1.0, 0.0), (0.0, 1.0), 2.0 * hy),
             ((1.0, -1.0), (0.0, 1.0), (-1.0, 0.0), 2.0 * hz),
             ((1.0, 1.0), (-1.0, 0.0), (0.0, -1.0), 2.0 * hy),
             ((-1.0, 1.0), (0.0, -1.0), (1.0, 0.0), 2.0 * hz)]
    for start, direc, inw, length in edges:
        cnt = max(3, int(round(length / 0.072)))
        for k in range(cnt):
            ft = (k + 0.5) / cnt
            off = 0.012
            if abs(inw[0]) > 0.5:
                offa, offb = inw[0] * off / hy, 0.0
            else:
                offa, offb = 0.0, inw[1] * off / hz
            a_c = start[0] + direc[0] * ft + offa
            b_c = start[1] + direc[1] * ft + offb
            yy, zz = patch_yz(a_c, b_c)
            y1, z1 = patch_yz(a_c + direc[0] * 0.04, b_c + direc[1] * 0.04)
            y2, z2 = patch_yz(a_c - direc[0] * 0.04, b_c - direc[1] * 0.04)
            p, n = gable_yz(yy, zz, 0.0046)
            p1, _ = gable_yz(y1, z1, 0.0046)
            p2, _ = gable_yz(y2, z2, 0.0046)
            add_stitch_bar(mb, p, p1 - p2, n, length=0.024, width=0.0035,
                           height=0.0031, mat=ROPE)

    # rear gable bindings: sloping rake under the roof edge, and ground hem
    pts = []
    for k in range(31):
        a = -0.992 + 1.984 * k / 30.0
        pts.append(Vector((GX, YH * a, roof_under(GX, YH * a).z - 0.011)))
    add_tube(mb, pts, 0.012, DARK, sides=5, caps=True, tag="gable_rake_hem")

    pts = []
    for k in range(27):
        a = -0.996 + 1.992 * k / 26.0
        pm = gable_mid(a, 0.0)
        pts.append(Vector((pm.x, pm.y, 0.014)))
    add_tube(mb, pts, 0.014, DARK, sides=5, caps=True, tag="gable_ground_hem")


# ----------------------------------------------------------------------------
# Entrance curtains, posts, tie ropes
# ----------------------------------------------------------------------------
def build_curtains(mb):
    nu, nv = 20, 24
    for side in (1.0, -1.0):
        pos, uvg = [], []
        for i in range(nu + 1):
            u = i / nu
            rp, ru = [], []
            for j in range(nv + 1):
                v = V_MAX * j / nv
                rp.append(curtain_mid(side, u, v))
                ru.append((u * 0.62, v * 2.42))
            pos.append(rp)
            uvg.append(ru)
        add_shell(mb, pos, HIDE, TH_CURTAIN, uvg, flip=(side < 0.0), rim=True,
                  smooth=True, tag="curtain")

        # rolled leather binding: attached edge, free edge, bottom and top
        for edge, count, tag in (((0.0, None), nv, "curtain_attach_hem"),
                                 ((1.0, None), nv, "curtain_free_hem"),
                                 ((None, 0.0), 18, "curtain_bottom_hem"),
                                 ((None, V_MAX), 14, "curtain_top_hem")):
            pts = []
            for k in range(count + 1):
                f = k / count
                if edge[0] is not None:
                    p = curtain_mid(side, edge[0], V_MAX * f)
                else:
                    p = curtain_mid(side, f, edge[1])
                pts.append(p)
            add_tube(mb, pts, 0.009, DARK, sides=4, caps=True, tag=tag)

    # wooden door posts, ground -> roof underside
    for side in (1.0, -1.0):
        pb = Vector((POST_X + 0.012 * side, side * POST_Y, -0.035))
        ztop = roof_under(POST_X, side * POST_Y).z + 0.003
        pt = Vector((POST_X, side * POST_Y, ztop))
        add_pole(mb, pb, pt, 0.039, 0.034, sides=8, segs=8,
                 bend=Vector((0.004 * side, 0.010 * side, 0.0)),
                 phase=1.3 + 0.7 * side, tag="door_post")

    # full-width tieback rope bands cinching curtain bunches to the posts.
    # The ellipse is sized from the cloth extent across the WHOLE height of the
    # coiled band, so the sloping attached edge never crosses a rope turn.
    band_half = 0.043 + ROPE_R + 0.004
    z_band_lo, z_band_hi = TIE_Z - band_half, TIE_Z + band_half
    zref0 = roof_under(FRONT_X, 0.0).z
    y_lo = min(curtain_free_abs(z_band_lo, zref0),
               curtain_free_abs(z_band_hi, zref0)) - 0.008
    y_hi = outer_y_actual_at_z(FRONT_X, z_band_lo) + 0.008
    yc = 0.5 * (y_lo + y_hi)
    ry = 0.5 * (y_hi - y_lo) + ROPE_R
    cx = 2.440
    rx = 0.126

    for side in (1.0, -1.0):
        center = Vector((cx, side * yc, TIE_Z))
        pts = helix_points(center, Vector((0.0, 0.0, 1.0)), (rx, ry), 4.25, 0.086,
                           phase=(0.0 if side > 0 else 1.25), segs_per_turn=12)
        add_tube(mb, pts, ROPE_R, ROPE, sides=6, caps=True, tag="tieback_band")

        # knot at outer flank of the band
        kc = Vector((cx + rx * 0.985, side * (yc + 0.010), TIE_Z + 0.018))
        add_ellipsoid(mb, kc, (0.016, 0.014, 0.013), ROPE, segs=8, rings=4,
                      jitter=0.06, seed=4.0 + side)
        # short hanging rope end with stopper knot
        x0 = cx + rx * 0.997
        tail = [Vector((x0, side * (yc + ry * 0.08), TIE_Z - 0.012)),
                Vector((x0 + 0.005, side * (yc + 0.018), TIE_Z - 0.045)),
                Vector((x0 + 0.006, side * (yc + 0.026), TIE_Z - 0.085)),
                Vector((x0 + 0.004, side * (yc + 0.030), TIE_Z - 0.130)),
                Vector((x0 + 0.001, side * (yc + 0.028), TIE_Z - 0.175)),
                Vector((x0 - 0.003, side * (yc + 0.024), TIE_Z - 0.210))]
        add_tube(mb, tail, [0.0078, 0.0080, 0.0079, 0.0077, 0.0074, 0.0071],
                 ROPE, sides=5, caps=True, tag="tieback_tail")
        add_ellipsoid(mb, tail[-1], (0.0115, 0.0105, 0.0120), ROPE, segs=7, rings=4,
                      jitter=0.05, seed=7.0 + side)


# ----------------------------------------------------------------------------
# Poles, A-frames, lashings
# ----------------------------------------------------------------------------
def pole_point(p0, p1, bend, t):
    return p0.lerp(p1, t) + bend * math.sin(PI * t)


def pole_radius(r0, r1, phase, t):
    return (r0 * (1.0 - t) + r1 * t) * (
        1.0 + 0.055 * math.sin(2.0 * PI * 1.35 * t + phase) +
        0.030 * math.sin(2.0 * PI * 2.70 * t + 1.7 * phase))


def add_pole(mb, p0, p1, r0, r1, sides=8, segs=10, bend=None, phase=0.0, tag=""):
    p0, p1 = Vector(p0), Vector(p1)
    bend = Vector((0.0, 0.0, 0.0)) if bend is None else Vector(bend)
    pts, rads = [], []
    for k in range(segs + 1):
        t = k / segs
        pts.append(pole_point(p0, p1, bend, t))
        rads.append(pole_radius(r0, r1, phase, t))
    add_tube(mb, pts, rads, WOOD, sides=sides, caps=True, smooth=True, tag=tag or "pole")
    return pts, rads


def build_frame(mb):
    # ridge pole, gently crooked, ends define the 5.2 m length
    add_pole(mb, Vector((-2.555, 0.0, RIDGE_POLE_Z)), Vector((2.555, 0.0, RIDGE_POLE_Z + 0.001)),
             RIDGE_POLE_R, 0.043, sides=10, segs=16, bend=Vector((0.0, 0.004, 0.003)),
             phase=0.35, tag="ridge_pole")

    legs = []
    for fi, xf in enumerate(FRAMES):
        for si, side in enumerate((-1.0, 1.0)):
            # top centre sits tangent to the lower flank of the ridge pole
            p0 = Vector((xf + 0.016 * side, side * 1.270, -0.040))
            p1 = Vector((xf, side * 0.0616, 2.3203))
            bend = Vector((0.020 * math.cos(1.3 * fi + 0.8 * si + 0.3),
                           0.010 * side, 0.0))
            phase = 0.7 + 0.83 * fi + 1.17 * si
            add_pole(mb, p0, p1, 0.060, 0.0334, sides=8, segs=11, bend=bend,
                     phase=phase, tag="aframe_leg")
            legs.append((p0, p1, bend, 0.060, 0.0334, phase, fi, si))

        # ridge lashing: coils over cloth and pole at the A-frame apex
        center = Vector((xf, 0.0, RIDGE_POLE_Z))
        pts = helix_points(center, Vector((1.0, 0.0, 0.0)), (0.0645, 0.0590),
                           4.3, 0.075, phase=0.8 + fi * 1.3, segs_per_turn=10)
        add_tube(mb, pts, ROPE_R, ROPE, sides=6, caps=True, tag="apex_lashing")
        add_ellipsoid(mb, (xf - 0.036, 0.061, 2.357), (0.016, 0.013, 0.014), ROPE,
                      segs=8, rings=4, jitter=0.06, seed=2.0 + fi)

    # lashings around each leg just below the apex
    for li, (p0, p1, bend, r0, r1, phase, fi, si) in enumerate(legs):
        t0 = 0.920
        c = pole_point(p0, p1, bend, t0)
        axis = unit(pole_point(p0, p1, bend, t0 + 0.02) -
                    pole_point(p0, p1, bend, t0 - 0.02))
        rr = pole_radius(r0, r1, phase, t0) + 0.0080
        pts = helix_points(c, axis, rr, 3.2, 0.050, phase=1.1 * li + 0.3,
                           segs_per_turn=8)
        add_tube(mb, pts, 0.0080, ROPE, sides=5, caps=True, tag="leg_lashing")

    # end wraps: rear tie-off and front ridge / curtain-top seal
    for wi, (xc, ph) in enumerate(((-2.486, 0.4), (2.462, 1.7))):
        center = Vector((xc, 0.0, RIDGE_POLE_Z))
        pts = helix_points(center, Vector((1.0, 0.0, 0.0)), (0.0645, 0.0590),
                           2.6, 0.034, phase=ph, segs_per_turn=10)
        add_tube(mb, pts, ROPE_R, ROPE, sides=6, caps=True, tag="ridge_end_wrap")
        add_ellipsoid(mb, (xc + 0.0, 0.061, 2.358), (0.015, 0.013, 0.013), ROPE,
                      segs=7, rings=4, jitter=0.05, seed=9.0 + wi)


# ----------------------------------------------------------------------------
# Side pegs, eyelet rings, tie ropes
# ----------------------------------------------------------------------------
def build_pegs(mb):
    idx = 0
    for side in (1.0, -1.0):
        for xp in PEGS:
            pb = Vector((xp, side * 1.870, -0.040))
            pt = Vector((xp + 0.0055 * math.sin(idx * 1.9), side * 1.862, 0.176))
            phase = idx * 0.83
            add_pole(mb, pb, pt, 0.021, 0.018, sides=6, segs=3, bend=Vector((0, 0, 0)),
                     phase=phase, tag="peg")

            zc = 0.128
            t_coil = (zc - pb.z) / (pt.z - pb.z)
            c = pole_point(pb, pt, Vector((0.0, 0.0, 0.0)), t_coil)
            axis = unit(pt - pb)
            rc = pole_radius(0.021, 0.018, phase, t_coil) + 0.0063 + 0.0005
            pts = helix_points(c, axis, rc, 2.15, 0.050, phase=0.8 * idx, segs_per_turn=9)
            add_tube(mb, pts, 0.0063, ROPE, sides=5, caps=True, tag="peg_coil")

            zk = 0.158
            tk = (zk - pb.z) / (pt.z - pb.z)
            kc = pole_point(pb, pt, Vector((0.0, 0.0, 0.0)), tk)
            add_ellipsoid(mb, kc, (0.016, 0.014, 0.013), ROPE, segs=7, rings=4,
                          jitter=0.05, seed=idx * 0.7)

            # rope eyelet looped around the rolled roof hem
            c_hem = roof_mid(xp, side * YH)
            R_ring = 0.022
            ring = [c_hem + Vector((R_ring * math.cos(2.0 * PI * k / 10.0), 0.0,
                                    R_ring * math.sin(2.0 * PI * k / 10.0)))
                    for k in range(10)]
            add_tube(mb, ring, 0.0060, ROPE, sides=5, closed=True, caps=False,
                     tag="hem_eyelet")
            p_start = c_hem + Vector((0.0, 0.0, R_ring))
            p_one = p_start.lerp(kc, 0.34) + Vector((0.0, side * 0.006, 0.0))
            p_two = p_start.lerp(kc, 0.67) + Vector((0.0, side * 0.004, 0.001))
            add_tube(mb, [p_start, p_one, p_two, kc], 0.0063, ROPE, sides=5,
                     caps=True, tag="peg_tie")
            idx += 1


# ----------------------------------------------------------------------------
# Interior floor mat, mattress, folded blanket, pillows
# ----------------------------------------------------------------------------
MAT_X0, MAT_X1 = -1.92, 0.62
MAT_Y0, MAT_Y1 = -0.78, 0.78
MAT_BASE = 0.012


def mattress_top(x, y):
    u = clamp((x - MAT_X0) / (MAT_X1 - MAT_X0), 0.0, 1.0)
    v = clamp((y - MAT_Y0) / (MAT_Y1 - MAT_Y0), 0.0, 1.0)
    edge = (math.sin(PI * u) ** 0.55) * (math.sin(PI * v) ** 0.55)
    z = MAT_BASE + 0.028 + 0.092 * edge
    z += 0.006 * math.sin(3.0 * PI * u + 1.1) * math.sin(2.4 * PI * v + 0.3) * edge
    z += 0.0035 * math.sin(7.0 * u + 2.0 * v + 0.5) * math.sin(PI * u) * math.sin(PI * v)
    return z


def build_interior(mb):
    # rough hide ground mat: flat underside resting on Z=0, lumpy padded top
    nx, ny = 22, 12
    top_pos, bot_pos, uvg = [], [], []
    cx, hx = -0.06, 2.27
    hy = 1.17
    for i in range(nx + 1):
        a = -1.0 + 2.0 * i / nx
        rp_t, rp_b, ru = [], [], []
        for j in range(ny + 1):
            b = -1.0 + 2.0 * j / ny
            x = cx + a * hx * (1.0 + 0.012 * math.sin(2.6 * b + 0.4))
            y = b * hy * (1.0 + 0.016 * math.sin(2.2 * a + 0.7))
            und = (1.0 - a ** 6) * (1.0 - b ** 6) * (
                0.0040 * math.sin(2.3 * PI * a + 0.4) * math.sin(1.9 * PI * b + 0.2) +
                0.0025 * math.sin(4.2 * PI * a + 0.1) * math.cos(3.1 * PI * b))
            rp_t.append(Vector((x, y, 0.020 + und)))
            rp_b.append(Vector((x, y, 0.0)))
            ru.append((x * 0.9, y * 0.9))
        top_pos.append(rp_t)
        bot_pos.append(rp_b)
        uvg.append(ru)
    add_slab(mb, top_pos, bot_pos, DARK, uvg, rim=True, smooth=True)

    # padded hide mattress
    nxm, nym = 18, 12
    top_pos, bot_pos, uvg = [], [], []
    for i in range(nxm + 1):
        x = MAT_X0 + (MAT_X1 - MAT_X0) * i / nxm
        rp_t, rp_b, ru = [], [], []
        for j in range(nym + 1):
            y = MAT_Y0 + (MAT_Y1 - MAT_Y0) * j / nym
            rp_t.append(Vector((x, y, mattress_top(x, y))))
            rp_b.append(Vector((x, y, MAT_BASE)))
            ru.append((x * 0.9, y * 0.9))
        top_pos.append(rp_t)
        bot_pos.append(rp_b)
        uvg.append(ru)
    add_slab(mb, top_pos, bot_pos, HIDE, uvg, rim=True, smooth=True)

    # folded / rucked hide blanket over the foot half of the mattress.
    # The underside follows the mattress everywhere; rucks only thicken the top.
    nxb, nyb = 14, 10
    x0, x1, y0, y1 = -0.36, 0.55, -0.67, 0.67
    top_pos, bot_pos, uvg = [], [], []
    for i in range(nxb + 1):
        u = i / nxb
        rp_t, rp_b, ru = [], [], []
        for j in range(nyb + 1):
            v = j / nyb
            x = x0 + (x1 - x0) * u
            y = y0 + (y1 - y0) * v
            env = (math.sin(PI * u) ** 0.45) * (math.sin(PI * v) ** 0.45)
            fold = 0.011 * (0.5 + 0.5 * math.sin(
                2.0 * PI * (2.6 * u + 0.18 * math.sin(2.0 * PI * v)) + 0.7)) * env
            fold += 0.006 * (0.5 + 0.5 * math.sin(2.0 * PI * (1.6 * v + 0.3 * u) + 0.3)) * env
            z_b = mattress_top(x, y) + 0.0005
            z_t = z_b + 0.022 + fold
            rp_t.append(Vector((x, y, z_t)))
            rp_b.append(Vector((x, y, z_b)))
            ru.append((x * 0.95, y * 0.95))
        top_pos.append(rp_t)
        bot_pos.append(rp_b)
        uvg.append(ru)
    add_slab(mb, top_pos, bot_pos, DARK, uvg, rim=True, smooth=True)

    # two stuffed hide pillows
    for si, side in enumerate((1.0, -1.0)):
        cx_p, cy_p = -1.56, side * 0.36
        hx_p, hy_p = 0.25, 0.29
        rot = side * 0.07
        cr, sr = math.cos(rot), math.sin(rot)
        na, nb = 12, 8
        top_pos, bot_pos, uvg = [], [], []
        for i in range(na + 1):
            a = -1.0 + 2.0 * i / na
            rp_t, rp_b, ru = [], [], []
            for j in range(nb + 1):
                b = -1.0 + 2.0 * j / nb
                ax = a * hx_p * (1.0 + 0.025 * math.sin(1.4 * PI * b + 0.3 * si))
                by = b * hy_p * (1.0 + 0.025 * math.sin(1.6 * PI * a + 0.5 * si))
                x = cx_p + ax * cr - by * sr
                y = cy_p + ax * sr + by * cr
                f = ((max(0.0, 1.0 - a * a)) ** 0.58) * ((max(0.0, 1.0 - b * b)) ** 0.58)
                z_b = mattress_top(x, y) + 0.0015
                lump = 0.0055 * math.sin(2.3 * PI * a + 0.7 + si) * math.sin(1.8 * PI * b + 0.3) * f
                z_t = z_b + 0.022 + 0.078 * f + lump
                rp_t.append(Vector((x, y, z_t)))
                rp_b.append(Vector((x, y, z_b)))
                ru.append((x * 0.95, y * 0.95))
            top_pos.append(rp_t)
            bot_pos.append(rp_b)
            uvg.append(ru)
        add_slab(mb, top_pos, bot_pos, HIDE, uvg, rim=True, smooth=True)


# ----------------------------------------------------------------------------
# Final world-space calibration: exact envelope, ground centre, no negative Z
# ----------------------------------------------------------------------------
def finalize_bounds(mb):
    for i in range(len(mb.verts)):
        x, y, z = mb.verts[i]
        if z < 0.0:
            z = 0.0
        mb.verts[i] = (x, y, z)

    xs = [v[0] for v in mb.verts]
    ys = [v[1] for v in mb.verts]
    zs = [v[2] for v in mb.verts]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)
    zmin, zmax = min(zs), max(zs)
    print("[bounds raw] X %.4f..%.4f (%.4f)  Y %.4f..%.4f (%.4f)  Z %.4f..%.4f"
          % (xmin, xmax, xmax - xmin, ymin, ymax, ymax - ymin, zmin, zmax))

    fx = TARGET_L / (xmax - xmin)
    fy = TARGET_W / (ymax - ymin)
    fz = TARGET_H / zmax
    cx = 0.5 * (xmax + xmin)
    cy = 0.5 * (ymax + ymin)
    print("[calibration] fx=%.6f fy=%.6f fz=%.6f cx=%.6f cy=%.6f" % (fx, fy, fz, cx, cy))
    if not (0.97 < fx < 1.03 and 0.97 < fy < 1.03 and 0.97 < fz < 1.03):
        raise ValueError("Raw envelope is too far from target dimensions")

    for i, (x, y, z) in enumerate(mb.verts):
        mb.verts[i] = ((x - cx) * fx, (y - cy) * fy, z * fz)


# ----------------------------------------------------------------------------
# Blender materials / mesh / studio / outputs
# ----------------------------------------------------------------------------
def srgb_to_lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_lin(h):
    h = h.lstrip("#")
    return tuple(srgb_to_lin(int(h[i:i + 2], 16) / 255.0) for i in (0, 2, 4))


def set_socket(node, names, value):
    if isinstance(names, str):
        names = (names,)
    for nm in names:
        if nm in node.inputs:
            node.inputs[nm].default_value = value
            return True
    return False


def make_leather_material(name, dark_hex, mid_hex, light_hex, rough,
                          noise_scale, detail, distortion, map_scale,
                          bump_strength, bump_distance):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (720, 60)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (420, 60)
    tex = nodes.new("ShaderNodeTexCoord")
    tex.location = (-760, 40)
    mapping = nodes.new("ShaderNodeMapping")
    mapping.location = (-550, 40)
    mapping.inputs["Scale"].default_value = map_scale
    noise = nodes.new("ShaderNodeTexNoise")
    noise.location = (-330, 40)
    set_socket(noise, "Scale", noise_scale)
    set_socket(noise, "Detail", detail)
    set_socket(noise, ("Roughness", "Detail Roughness"), 0.64)
    set_socket(noise, "Distortion", distortion)
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location = (-80, 140)
    cr = ramp.color_ramp
    cd, cm, cl = hex_lin(dark_hex), hex_lin(mid_hex), hex_lin(light_hex)
    cr.elements[0].position = 0.24
    cr.elements[0].color = (*cd, 1.0)
    cr.elements[1].position = 0.78
    cr.elements[1].color = (*cl, 1.0)
    em = cr.elements.new(0.50)
    em.color = (*cm, 1.0)
    bump = nodes.new("ShaderNodeBump")
    bump.location = (130, -180)
    set_socket(bump, "Strength", bump_strength)
    set_socket(bump, "Distance", bump_distance)
    set_socket(bsdf, "Roughness", rough)
    set_socket(bsdf, ("Specular IOR Level", "Specular"), 0.32)
    set_socket(bsdf, "Metallic", 0.0)
    set_socket(bsdf, ("Coat Weight", "Clearcoat"), 0.04 if name != "Rope" else 0.0)
    set_socket(bsdf, ("Sheen Weight", "Sheen"), 0.10 if name != "Wood" else 0.0)
    bsdf.inputs["Base Color"].default_value = (*cm, 1.0)

    links.new(tex.outputs["UV"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    mat.diffuse_color = (*cm, 1.0)
    mat.roughness = rough
    mat.metallic = 0.0
    return mat


def make_materials():
    hide = make_leather_material("Hide", "#4a2f1d", "#7b5335", "#a97b4e",
                                 0.58, 8.0, 8.0, 0.55, (1.0, 1.25, 1.0), 0.55, 0.012)
    dark = make_leather_material("DarkHide", "#21130c", "#3c2618", "#624129",
                                 0.64, 11.0, 9.5, 0.70, (1.15, 1.15, 1.0), 0.68, 0.011)
    wood = make_leather_material("Wood", "#2a1a10", "#593921", "#8e603c",
                                 0.73, 4.6, 8.5, 0.75, (1.1, 8.5, 1.0), 0.52, 0.009)
    rope = make_leather_material("Rope", "#6c5537", "#a08558", "#c8ad7b",
                                 0.86, 36.0, 3.5, 1.30, (1.0, 1.0, 1.0), 0.50, 0.005)
    return [hide, dark, wood, rope]


def build_mesh_object(mb, scene):
    mats = make_materials()
    mesh = bpy.data.meshes.new("SM_CampHide")
    mesh.from_pydata(mb.verts, [], mb.faces)
    mesh.update(calc_edges=True)
    if len(mesh.polygons) != len(mb.faces):
        raise ValueError("Polygon count mismatch after from_pydata")

    uv_layer = mesh.uv_layers.new(name="UVMap")
    for pi, poly in enumerate(mesh.polygons):
        poly.material_index = mb.mats[pi]
        poly.use_smooth = mb.smooth[pi]
        for li, uvco in zip(poly.loop_indices, mb.uvs[pi]):
            uv_layer.data[li].uv = uvco
    for m in mats:
        mesh.materials.append(m)

    fixed = mesh.validate(verbose=False)
    if fixed:
        print("[warn] mesh.validate made minor corrections")

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update(calc_edges=True)

    mesh.calc_loop_triangles()
    tri_count = len(mesh.loop_triangles)
    if tri_count >= 40000:
        raise ValueError("Triangle budget exceeded: %d" % tri_count)
    areas = [t.area for t in mesh.loop_triangles]
    print("[mesh] verts=%d faces=%d tris=%d  min_tri_area=%.3e"
          % (len(mesh.vertices), len(mesh.polygons), tri_count, min(areas)))

    asset = bpy.data.objects.new("SM_CampHide", mesh)
    scene.collection.objects.link(asset)
    asset.location = (0.0, 0.0, 0.0)
    asset.rotation_euler = (0.0, 0.0, 0.0)
    asset.scale = (1.0, 1.0, 1.0)
    asset["asset_type"] = "ancient_hide_tent"
    asset["triangles"] = tri_count
    asset["uv_scale"] = "1 UV unit ~ 1 metre (tiling)"
    bpy.context.view_layer.update()
    asset.select_set(True)
    bpy.context.view_layer.objects.active = asset
    return asset, tri_count


def look_at(obj, target):
    d = Vector(target) - obj.location
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def add_area_light(collection, name, loc, target, energy, size, color):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = energy
    ld.color = color
    try:
        ld.shape = "DISK"
    except Exception:
        pass
    ld.size = size
    ob = bpy.data.objects.new(name, ld)
    collection.objects.link(ob)
    ob.location = loc
    look_at(ob, target)
    return ob


def setup_studio(scene):
    col = bpy.data.collections.new("Studio")
    scene.collection.children.link(col)

    for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "CYCLES"):
        try:
            scene.render.engine = eng
            break
        except Exception:
            continue

    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False

    try:
        scene.view_settings.view_transform = "AgX"
    except Exception:
        try:
            scene.view_settings.view_transform = "Filmic"
        except Exception:
            pass
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    try:
        scene.view_settings.exposure = 0.35
    except Exception:
        pass

    world = bpy.data.worlds.new("CampWorld")
    world.use_nodes = True
    scene.world = world
    bg = world.node_tree.nodes.get("Background")
    if bg is not None:
        bg.inputs[0].default_value = (0.060, 0.078, 0.105, 1.0)
        bg.inputs[1].default_value = 0.65

    cam_data = bpy.data.cameras.new("CampCamera")
    cam_data.lens = 52.0
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.05
    cam_data.clip_end = 200.0
    cam = bpy.data.objects.new("CampCamera", cam_data)
    col.objects.link(cam)
    cam.location = (7.7, 6.0, 3.15)
    look_at(cam, (0.0, 0.0, 1.12))
    scene.camera = cam

    add_area_light(col, "Key_Warm", (5.0, 4.8, 6.2), (0.0, 0.0, 1.0), 1600.0, 5.0,
                   (1.0, 0.84, 0.68))
    add_area_light(col, "Fill_Cool", (5.4, -4.6, 3.1), (0.0, 0.0, 1.0), 720.0, 4.5,
                   (0.64, 0.78, 1.0))
    add_area_light(col, "Rim_Low_Sun", (-4.5, 2.6, 5.0), (0.0, 0.0, 1.25), 1100.0, 4.0,
                   (1.0, 0.72, 0.48))
    add_area_light(col, "Entrance_Softbox", (6.0, 0.6, 1.7), (1.2, 0.0, 0.55), 320.0, 2.2,
                   (1.0, 0.80, 0.62))


def export_fbx(asset, path):
    bpy.ops.object.select_all(action="DESELECT")
    asset.select_set(True)
    bpy.context.view_layer.objects.active = asset
    bpy.context.view_layer.update()

    try:
        props = set(bpy.ops.export_scene.fbx.get_rna_type().properties.keys())
    except Exception:
        # FBX ships as a bundled add-on in Blender; enable it if a factory profile left it off.
        try:
            bpy.ops.preferences.addon_enable(module="io_scene_fbx")
        except Exception:
            pass
        props = set(bpy.ops.export_scene.fbx.get_rna_type().properties.keys())
    opts = {
        "filepath": path,
        "use_selection": True,
        "object_types": {"MESH"},
        "global_scale": 1.0,
        "apply_unit_scale": True,
        "apply_scale_options": "FBX_SCALE_UNITS",
        "axis_forward": "-Z",
        "axis_up": "Y",
        "mesh_smooth_type": "FACE",
        "use_mesh_modifiers": True,
        "use_tspace": True,
        "bake_anim": False,
        "path_mode": "AUTO",
        "embed_textures": False,
        "add_leaf_bones": False,
    }
    kwargs = {k: v for k, v in opts.items() if k == "filepath" or k in props}
    try:
        bpy.ops.export_scene.fbx(**kwargs)
    except Exception as exc:
        print("[fbx] full options failed (%s); retrying minimal options" % exc)
        mini = {k: v for k, v in {"filepath": path, "use_selection": True,
                                  "object_types": {"MESH"}, "axis_forward": "-Z",
                                  "axis_up": "Y"}.items()
                if k == "filepath" or k in props}
        bpy.ops.export_scene.fbx(**mini)
    if not os.path.isfile(path) or os.path.getsize(path) < 1024:
        raise RuntimeError("FBX export failed: " + path)


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
    fbx_path = os.path.join(base_dir, "SM_CampHide.fbx")
    blend_path = os.path.join(base_dir, "Camp.blend")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "Camp"
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    try:
        scene.unit_settings.length_unit = "METERS"
    except Exception:
        pass

    mb = MeshBuilder()
    print("[build] roof ...")
    build_roof_sheet(mb)
    build_roof_details(mb)
    print("[build] rear gable ...")
    build_gable(mb)
    print("[build] entrance curtains and tiebacks ...")
    build_curtains(mb)
    print("[build] poles and lashings ...")
    build_frame(mb)
    print("[build] pegs and ropes ...")
    build_pegs(mb)
    print("[build] interior bedding ...")
    build_interior(mb)

    finalize_bounds(mb)
    asset, tri_count = build_mesh_object(mb, scene)
    setup_studio(scene)

    # exact-object mesh only, origin at ground centre, transforms already identity
    bpy.context.view_layer.update()
    dims = asset.dimensions
    bb = [Vector(c) for c in asset.bound_box]
    bb_min = Vector((min(p.x for p in bb), min(p.y for p in bb), min(p.z for p in bb)))
    bb_max = Vector((max(p.x for p in bb), max(p.y for p in bb), max(p.z for p in bb)))
    print("[asset] name=%s verts=%d tris=%d slots=%s"
          % (asset.name, len(asset.data.vertices), tri_count,
             [m.name for m in asset.data.materials]))
    print("[asset] dims=(%.4f, %.4f, %.4f)  bbox_min=(%.4f, %.4f, %.4f)  bbox_max=(%.4f, %.4f, %.4f)"
          % (dims.x, dims.y, dims.z, bb_min.x, bb_min.y, bb_min.z,
             bb_max.x, bb_max.y, bb_max.z))
    print("[asset] location=%s rotation=%s scale=%s  uv_layers=%s"
          % (tuple(round(v, 6) for v in asset.location),
             tuple(round(v, 6) for v in asset.rotation_euler),
             tuple(round(v, 6) for v in asset.scale),
             [l.name for l in asset.data.uv_layers]))

    if [m.name for m in asset.data.materials] != list(MAT_NAMES):
        raise RuntimeError("Material slot order mismatch")
    if len(asset.data.uv_layers) != 1:
        raise RuntimeError("Expected a single UV map")
    if any(abs(v) > 1e-6 for v in asset.location) or any(abs(v) > 1e-6 for v in asset.rotation_euler) \
            or any(abs(v - 1.0) > 1e-6 for v in asset.scale):
        raise RuntimeError("Asset transform is not identity")

    scene.render.filepath = os.path.join(base_dir, "Camp_preview.png")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    export_fbx(asset, fbx_path)
    print("[done] blend=%s (%d bytes)" % (blend_path, os.path.getsize(blend_path)))
    print("[done] fbx=%s (%d bytes)" % (fbx_path, os.path.getsize(fbx_path)))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
