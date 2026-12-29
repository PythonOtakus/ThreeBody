"""Real MetaHuman body reference + Bo skeleton calibration helpers.

Pure numpy/Python (no bpy) so the same code can run under system Python and
Blender's bundled Python.

Coordinate spaces
-----------------
DNA mesh space: X = character-left, Y = up, Z = front (centimetres, CCW faces).
UE bind space : X = character-left, Y = front, Z = up (centimetres).
Model space   : Blender world, X = character-right, Y = front, Z = up (metres).
                model = (-ue.x, ue.y, ue.z) / 100

The UE conversion is the official MetaHuman UDNA axis mapping (Left, Front, Up)
and the model mirror keeps Blender's right-handed winding intuitive.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple

import numpy as np

import dna_v25

DNA_FIXED_MALE_OVW = Path(
    r"E:\DevTools\UE_5.9\Engine\Plugins\MetaHuman\MetaHumanCharacter\Content\Optional\Body\FixedCompatibility\m_med_ovw.dna")
DNA_FIXED_MALE_NRW = DNA_FIXED_MALE_OVW.with_name("m_med_nrw.dna")
LANDMARKS_JSON = Path(__file__).resolve().parent.parent / "Docs" / "bo_skeleton_landmarks.json"


def euler_xyz_matrix(rot: Sequence[float]) -> np.ndarray:
    x, y, z = np.radians(rot)
    cx, sx = math.cos(x), math.sin(x)
    cy, sy = math.cos(y), math.sin(y)
    cz, sz = math.cos(z), math.sin(z)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]], float)
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], float)
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], float)
    return rz @ ry @ rx


def dna_to_ue(p: np.ndarray) -> np.ndarray:
    """(x=left, y=up, z=front) cm -> (x=left, y=front, z=up) cm."""
    p = np.asarray(p, float)
    return np.stack([p[..., 0], p[..., 2], p[..., 1]], axis=-1)


def ue_to_model(p_ue_cm: np.ndarray) -> np.ndarray:
    """UE bind space cm -> Blender model space metres (mirrors X)."""
    p = np.asarray(p_ue_cm, float) * 0.01
    return np.stack([-p[..., 0], p[..., 1], p[..., 2]], axis=-1)


def model_to_ue_cm(p_model_m: np.ndarray) -> np.ndarray:
    p = np.asarray(p_model_m, float) * 100.0
    return np.stack([-p[..., 0], p[..., 1], p[..., 2]], axis=-1)


@dataclass
class BodyReference:
    name: str
    positions_dna: np.ndarray       # (N,3) cm, DNA mesh space
    uv: np.ndarray                  # (N,2)
    faces: List[np.ndarray]         # quads (4,) / triangles (3,)
    weights: List[Tuple[np.ndarray, np.ndarray]]  # per vertex (joints u16, weights f32)
    joint_names: List[str]
    joint_parent: np.ndarray
    joint_local_t: np.ndarray
    joint_world_dna: np.ndarray     # (J,3) cm in DNA mesh space axes (left, up, front)

    def joint_index(self, name: str) -> int:
        return self.joint_names.index(name)

    def local_matrices(self) -> np.ndarray:
        return np.asarray(self.weights, dtype=object)


def load_body_reference(path: str | Path = DNA_FIXED_MALE_OVW, name: str | None = None) -> BodyReference:
    dna = dna_v25.load_dna(path)
    d = dna.definition
    names = list(d["joint_names"])
    parent = np.asarray(d["joint_hierarchy"], dtype=np.int32)
    lt = np.asarray(d["neutral_joint_translations"], float)
    lr = np.asarray(d["neutral_joint_rotations"], float)
    n_j = len(names)
    wpos = np.zeros((n_j, 3))
    wrot = np.zeros((n_j, 3, 3))
    for i in range(n_j):
        par = int(parent[i])
        r = euler_xyz_matrix(lr[i])
        if par == i or par >= i:
            wpos[i] = lt[i]
            wrot[i] = r
        else:
            wpos[i] = wpos[par] + wrot[par] @ lt[i]
            wrot[i] = wrot[par] @ r
    m = dna.meshes[0]
    weights: List[Tuple[np.ndarray, np.ndarray]] = []
    for v in range(len(m.positions)):
        j = np.asarray(m.joint_indices[v], dtype=np.int32)
        w = np.asarray(m.weights[v], dtype=np.float64)
        if len(j) != len(w):
            # Robustness for malformed records: take min length.
            n = min(len(j), len(w))
            j, w = j[:n], w[:n]
        s = float(w.sum())
        if s > 1e-8:
            w = w / s
        weights.append((j, w))
    # DNA faces index the vertex-layout table; map layout -> position vertex.
    layout_positions = np.asarray(m.layouts[0], dtype=np.int32)
    if layout_positions.size and int(layout_positions.max()) < len(m.positions):
        faces = [layout_positions[np.asarray(f, dtype=np.int32)] for f in m.faces]
    else:
        faces = [np.asarray(f, dtype=np.int32) for f in m.faces]
    return BodyReference(
        name=name or Path(path).stem,
        positions_dna=np.asarray(m.positions, float),
        uv=np.asarray(m.uvs, float),
        faces=faces,
        weights=weights,
        joint_names=names,
        joint_parent=parent,
        joint_local_t=lt,
        joint_world_dna=wpos,
    )


def load_bo_landmarks(path: str | Path = LANDMARKS_JSON) -> Dict[str, np.ndarray]:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    out = {}
    for k, v in d["bones"].items():
        out[k] = np.asarray(v["loc"], float)  # UE component space cm
    return out


def _rbf_warp_fit(src: np.ndarray, dst: np.ndarray, sigma: float = 0.16, reg: float = 1e-5):
    """Gaussian RBF + affine displacement fit: x -> x + f(x)."""
    n = len(src)
    d2 = ((src[:, None, :] - src[None, :, :]) ** 2).sum(-1)
    phi = np.exp(-d2 / (2 * sigma * sigma))
    pmat = np.hstack([np.ones((n, 1)), src])  # n x 4
    amat = np.zeros((n + 4, n + 4))
    amat[:n, :n] = phi + reg * np.eye(n)
    amat[:n, n:] = pmat
    amat[n:, :n] = pmat.T
    disp = dst - src
    bmat = np.vstack([disp, np.zeros((4, 3))])
    sol = np.linalg.solve(amat, bmat)
    c, a = sol[:n], sol[n:]

    def evaluate(x: np.ndarray) -> np.ndarray:
        x = np.atleast_2d(x)
        dd = ((x[:, None, :] - src[None, :, :]) ** 2).sum(-1)
        ph = np.exp(-dd / (2 * sigma * sigma))
        f = ph @ c + a[0] + x @ a[1:]
        return x + f

    return evaluate


def build_bo_calibration(body: BodyReference, landmarks: Dict[str, np.ndarray]):
    """Return landmark pairs (model space metres) for proxy -> Bo warping.

    Source = fixed compatibility male-overweight skeleton positions in model
    space. Target = measured component-space transforms of the assembled Bo
    skeleton (left side mirrored to right). Lower body is kept from the proxy,
    with a virtual foot ground pair resolving the extra pelvis height.
    """
    smap: Dict[str, np.ndarray] = {}
    for nm in body.joint_names:
        w = dna_to_ue(body.joint_world_dna[body.joint_index(nm)])
        smap[nm] = ue_to_model(w)
    # Mirror helper for right side (model X is negated UE X, so mirror x).
    def target(nm: str) -> np.ndarray | None:
        if nm in landmarks:
            return ue_to_model(landmarks[nm])
        if nm.endswith("_r"):
            ln = nm[:-2] + "_l"
            if ln in landmarks:
                p = ue_to_model(landmarks[ln])
                return np.array([-p[0], p[1], p[2]])
        return None

    src, dst = [], []
    for nm in ("pelvis", "spine_01", "spine_02", "spine_03", "spine_04", "spine_05",
               "neck_01", "neck_02", "head",
               "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r",
               "lowerarm_l", "lowerarm_r", "hand_l", "hand_r"):
        if nm not in body.joint_names:
            continue
        t = target(nm)
        if t is None:
            continue
        src.append(smap[nm])
        dst.append(t)
    # Keep foot ground pinned. Proxy foot/ball joints are real template joints.
    for nm in ("ball_l", "ball_r", "foot_l", "foot_r"):
        if nm in smap:
            src.append(smap[nm] * np.array([1.0, 1.0, 1.0]))
            dst.append(smap[nm])
    src = np.asarray(src)
    dst = np.asarray(dst)
    # Softly widen hips slightly toward Bo's measured shoulder breadth: no direct hip sample.
    return src, dst, smap, target


def _smoothstep(a: float, b: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _piecewise_linear(x: np.ndarray, xp: Sequence[float], fp: Sequence[float]) -> np.ndarray:
    xp = np.asarray(xp, float)
    fp = np.asarray(fp, float)
    order = np.argsort(xp)
    xp, fp = xp[order], fp[order]
    out = np.interp(x, xp, fp)
    # Extrapolate smoothly above/below the outermost samples with end slopes.
    lo_slope = (fp[1] - fp[0]) / max(1e-6, xp[1] - xp[0])
    hi_slope = (fp[-1] - fp[-2]) / max(1e-6, xp[-1] - xp[-2])
    low = x < xp[0]
    high = x > xp[-1]
    out[low] = fp[0] + (x[low] - xp[0]) * lo_slope
    out[high] = fp[-1] + (x[high] - xp[-1]) * hi_slope
    return out


def warp_body_to_bo(body: BodyReference, landmarks: Dict[str, np.ndarray],
                    sigma: float = 0.17, reg: float = 2e-5):
    """Calibrate the real MetaHuman overweight male body to Bo's frame.

    Stable axial warp (no landmark inversion): the spine chain / neck / head
    heights follow Bo's measured component transforms, the legs extend to
    Bo's pelvis height, and lateral scale widens toward the measured shoulder,
    elbow and hand positions. Face and body topology/weights are untouched.

    Returns (model_positions Nx3 metres, landmark_source, landmark_target).
    """
    src, dst, smap, target = build_bo_calibration(body, landmarks)
    model = ue_to_model(dna_to_ue(body.positions_dna))
    center_names = ["pelvis", "spine_01", "spine_02", "spine_03", "spine_04", "spine_05",
                    "neck_01", "neck_02", "head"]
    sz, dz = [0.0], [0.0]
    for nm in center_names:
        if nm in smap and target(nm) is not None:
            s = smap[nm]
            d = target(nm)
            sz.append(float(s[2]))
            dz.append(float(d[2]))
    # Extend past the head joint by keeping the measured upper-body scale.
    zmax_src = float(model[:, 2].max())
    torso_scale = (dz[-1] - dz[-2]) / max(1e-5, sz[-1] - sz[-2])
    sz.append(max(sz[-1] + 0.01, zmax_src))
    dz.append(dz[-1] + (sz[-1] - sz[-1]) * 0.0 + (zmax_src - sz[-2]) * torso_scale)
    # Keep exact zero at ground even if tiny numeric offsets exist.
    sz = np.asarray(sz)
    dz = np.asarray(dz)
    out = np.empty_like(model)
    z = model[:, 2]
    zn = _piecewise_linear(z, sz, dz)
    # Lateral scale: shoulder +3% -> elbow +5.5% -> hand +7%, fading toward legs.
    arm_t = 1.0 - _smoothstep(0.72, 1.34, z)  # 0 at shoulder+, 1 at legs
    sx = (1.036 * (1.0 - arm_t) + 1.012 * arm_t)
    # Extra arm widening that grows distally (from elbow height down toward hand).
    dist_t = _smoothstep(1.34, 0.98, z) * _smoothstep(0.20, 0.36, np.abs(model[:, 0]))
    sx = sx + 0.038 * dist_t
    out[:, 0] = model[:, 0] * sx
    # Front/back depth: Bo's measured pelvis / spine depth is slightly forward.
    y = model[:, 1]
    depth_scale = 1.035 * (1.0 - arm_t) + 1.0 * arm_t
    out[:, 1] = y * depth_scale + (0.004 * (1.0 - arm_t))
    out[:, 2] = zn
    # Pin feet to the ground plane exactly.
    foot_mask = _smoothstep(0.04, 0.0, z)
    out[:, 2] = out[:, 2] * (1.0 - foot_mask)
    return out, src, dst


def body_triangles(faces: Iterable[np.ndarray]) -> np.ndarray:
    tris = []
    for f in faces:
        if len(f) == 4:
            tris.append((f[0], f[1], f[2]))
            tris.append((f[0], f[2], f[3]))
        elif len(f) == 3:
            tris.append((f[0], f[1], f[2]))
        else:
            for k in range(1, len(f) - 1):
                tris.append((f[0], f[k], f[k + 1]))
    return np.asarray(tris, dtype=np.int32)


def weights_dense(w: Tuple[np.ndarray, np.ndarray], joint_count: int) -> np.ndarray:
    out = np.zeros(joint_count)
    out[w[0]] = w[1]
    return out
