#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared helpers for LocomotionQA (official resident editor MCP only).

Read-only with respect to the game project: this module only defines constants,
geometry/statistics helpers and JSON/CSV convenience functions used by the
capture (locomotion_qa.py) and offline analysis (qa_analysis.py) stages.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

TOOL_VERSION = "1.0.0"

SCRIPT_PATH = Path(__file__).resolve()
PROJECT_ROOT = next((p for p in SCRIPT_PATH.parents if (p / "ThreeBody.uproject").exists()), SCRIPT_PATH.parents[2])
OUT_ROOT = PROJECT_ROOT / "Saved" / "LocomotionQA"
LOG_PATH = PROJECT_ROOT / "Saved" / "Logs" / "ThreeBody.log"
CONFIG_PATH = PROJECT_ROOT / "Content" / "Data" / "threebody-hero-next.json"
DEFAULT_INPUT_PATH = PROJECT_ROOT / "Config" / "DefaultInput.ini"

# Official UE 5.9 editor MCP toolsets (same endpoint used by Tools/ResidentReview).
TS_PY = "editor_toolset.toolsets.python_scripting.PythonScriptingTools"
TS_CAPTURE = "SceneCaptureToolset.SceneCaptureToolset"
TS_APP = "EditorToolset.EditorAppToolset"

# Default open, gently sloped ground spot used for all baseline passes (world cm, X east / Y south / Z up).
# Chosen from read-only terrain traces around spawn A: smallest 4-direction 10 m path grade near spawn.
QA_CENTER = (-68800.0, 21200.0)

# Camera framing presets. Only runtime values are used; nothing is written to Config/Assets.
# Default game follow camera: SpringArm target arm 740 cm, FOV 55, SocketOffset (0,42,0), TargetOffset (0,0,58).
# Close QA view: same hero SpringArm / Camera / control rotation / game FOV & lag, zoomed by REAL game wheel
# input (2 x MouseScrollUp => TargetZoomCm 490 cm) with a temporary TargetOffset Z=18 cm (restored to 58).
DEFAULT_TARGET_Z = 58.0
CLOSE_TARGET_Z = 18.0
CLOSE_SCROLL_STEPS = 2
QA_PITCH_DEG = -8.0

# Skeleton bones sampled per snapshot (verified present on /Game/Guard SK_Guard, 152 bones).
BONES_CORE = [
    "root", "pelvis", "spine_03", "spine_04", "spine_05", "neck_01", "head",
    "clavicle_l", "upperarm_l", "lowerarm_l", "hand_l",
    "clavicle_r", "upperarm_r", "lowerarm_r", "hand_r",
    "thigh_l", "calf_l", "foot_l", "ball_l",
    "thigh_r", "calf_r", "foot_r", "ball_r",
    "skirt_main",
]
# Hem-tip bones (lowest point of each 4-bone skirt chain + two front flap tips), verified by idle probe.
BONES_HEM = [
    "skirt_4", "skirt_8", "skirt_12", "skirt_16", "skirt_20", "skirt_24", "skirt_28", "skirt_32",
    "skirt_36", "skirt_40", "skirt_44", "skirt_48", "skirt_52", "skirt_56", "front_l_5", "front_r_5",
]
BONE_ORDER = BONES_CORE + BONES_HEM

# Gait / visual sequences: keys, labels and default timing.
# "W" = MoveForward +1, "S" = MoveForward -1, "A" = MoveRight -1, "D" = MoveRight +1 (Config/DefaultInput.ini).
# Default travel (W/S): MaxWalkSpeed 435 cm/s (jog anim). Shift+W/S: 810 cm/s (sprint jog). C+W: 230 cm/s (crouch walk).
GAIT_SCENARIOS = [
    {
        "id": "jog_back", "label": "Normal travel / jog - BACK view (W 3.0s)",
        "keys": ["W"], "hold": 3.0, "view": "back", "res": 960, "win_start": 0.55, "win_max": 11,
        "post_shots": [0.35, 0.9], "hem": True, "clip": True,
    },
    {
        "id": "jog_front", "label": "Normal travel / jog - FRONT view (S 3.0s)",
        "keys": ["S"], "hold": 3.0, "view": "front", "res": 960, "win_start": 0.12, "win_max": 11,
        "post_shots": [0.30, 0.9], "hem": True, "clip": True,
    },
    {
        "id": "jog_side_L", "label": "Normal travel / jog - LEFT side view (A 2.8s)",
        "keys": ["A"], "hold": 2.8, "view": "side_L", "res": 960, "win_start": 0.50, "win_max": 9,
        "post_shots": [0.6], "hem": True, "clip": True,
    },
    {
        "id": "jog_side_R", "label": "Normal travel / jog - RIGHT side view (D 2.8s)",
        "keys": ["D"], "hold": 2.8, "view": "side_R", "res": 960, "win_start": 0.50, "win_max": 9,
        "post_shots": [0.6], "hem": True, "clip": True,
    },
    {
        "id": "sprint_back", "label": "Sprint - BACK view (LeftShift+W 2.4s)",
        "keys": ["LeftShift", "W"], "hold": 2.4, "view": "back", "res": 960, "win_start": 0.45, "win_max": 8,
        "post_shots": [], "hem": True, "clip": True,
    },
    {
        "id": "sprint_front", "label": "Sprint - FRONT view (LeftShift+S 2.4s)",
        "keys": ["LeftShift", "S"], "hold": 2.4, "view": "front", "res": 960, "win_start": 0.12, "win_max": 8,
        "post_shots": [], "hem": True, "clip": False,
    },
    {
        "id": "crouch_walk_back", "label": "Crouch-walk - BACK view (C + W 2.8s)",
        "keys": ["W"], "hold": 2.8, "view": "back", "res": 960, "win_start": 0.45, "win_max": 9,
        "post_shots": [0.5], "hem": True, "clip": True, "crouch": True,
    },
]

# Log keys expected in the current PIE session for baseline evidence.
EXPECTED_LOG_ANIM_KEYS = ("idle", "walk", "jog", "jump", "fall", "land")


# --------------------------------------------------------------------------- io helpers
def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def iso_now() -> str:
    import time
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def png_dimensions(data: bytes) -> Optional[Tuple[int, int]]:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    w, h = struct.unpack(">II", data[16:24])
    return int(w), int(h)


def unwrap_py_result(value: Any) -> Any:
    """Unwrap official PythonScriptingTools returnValue (stringified JSON)."""
    if isinstance(value, dict) and set(value.keys()) == {"returnValue"}:
        value = value["returnValue"]
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        try:
            return json.loads(s)
        except Exception:
            return value
    return value


def json_dump(path: Path, obj: Any) -> None:
    ensure_dir(Path(path).parent)
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def json_load(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


# --------------------------------------------------------------------------- statistics
def mean(vals: Sequence[float]) -> Optional[float]:
    vals = [float(v) for v in vals if v is not None and math.isfinite(float(v))]
    return (sum(vals) / len(vals)) if vals else None


def stdev(vals: Sequence[float]) -> Optional[float]:
    vals = [float(v) for v in vals if v is not None and math.isfinite(float(v))]
    if len(vals) < 2:
        return 0.0 if vals else None
    m = sum(vals) / len(vals)
    return math.sqrt(sum((v - m) ** 2 for v in vals) / (len(vals) - 1))


def percentile(vals: Sequence[float], pct: float) -> Optional[float]:
    vals = sorted(float(v) for v in vals if v is not None and math.isfinite(float(v)))
    if not vals:
        return None
    n = len(vals)
    idx = int(math.ceil(pct * n)) - 1
    idx = max(0, min(n - 1, idx))
    return vals[idx]


def median(vals: Sequence[float]) -> float:
    v = sorted(float(x) for x in vals if x is not None and math.isfinite(float(x)))
    if not v:
        return 0.0
    n = len(v)
    return v[n // 2] if n % 2 == 1 else 0.5 * (v[n // 2 - 1] + v[n // 2])


def summary_stats(vals: Iterable[Optional[float]]) -> Dict[str, Any]:
    clean = [float(v) for v in vals if v is not None]
    out: Dict[str, Any] = {"n": len(clean)}
    if not clean:
        return out
    out.update({
        "mean": round(mean(clean), 4),
        "min": round(min(clean), 4),
        "max": round(max(clean), 4),
        "p50": round(percentile(clean, 0.50), 4),
        "p95": round(percentile(clean, 0.95), 4),
        "std": round(stdev(clean), 4),
    })
    return out


def rnd(v: Optional[float], nd: int = 3) -> Optional[float]:
    if v is None:
        return None
    try:
        v = float(v)
        return round(v, nd) if math.isfinite(v) else None
    except Exception:
        return None


# --------------------------------------------------------------------------- 3D math
def vsub(a: Sequence[float], b: Sequence[float]) -> Tuple[float, float, float]:
    return (float(a[0]) - float(b[0]), float(a[1]) - float(b[1]), float(a[2]) - float(b[2]))


def vadd(a: Sequence[float], b: Sequence[float]) -> Tuple[float, float, float]:
    return (float(a[0]) + float(b[0]), float(a[1]) + float(b[1]), float(a[2]) + float(b[2]))


def vmul(a: Sequence[float], s: float) -> Tuple[float, float, float]:
    return (float(a[0]) * s, float(a[1]) * s, float(a[2]) * s)


def vdot(a: Sequence[float], b: Sequence[float]) -> float:
    return float(a[0]) * float(b[0]) + float(a[1]) * float(b[1]) + float(a[2]) * float(b[2])


def vcross(a: Sequence[float], b: Sequence[float]) -> Tuple[float, float, float]:
    return (
        float(a[1]) * float(b[2]) - float(a[2]) * float(b[1]),
        float(a[2]) * float(b[0]) - float(a[0]) * float(b[2]),
        float(a[0]) * float(b[1]) - float(a[1]) * float(b[0]),
    )


def vlen(a: Sequence[float]) -> float:
    return math.sqrt(vdot(a, a))


def vnorm(a: Sequence[float]) -> Tuple[float, float, float]:
    l = vlen(a)
    return (float(a[0]) / l, float(a[1]) / l, float(a[2]) / l) if l > 1e-9 else (0.0, 0.0, 0.0)


def vdist(a: Sequence[float], b: Sequence[float]) -> float:
    return vlen(vsub(a, b))


def xy_dist(a: Sequence[float], b: Sequence[float]) -> float:
    return math.hypot(float(a[0]) - float(b[0]), float(a[1]) - float(b[1]))


def angle_deg(a: Sequence[float], b: Sequence[float]) -> float:
    na, nb = vnorm(a), vnorm(b)
    d = max(-1.0, min(1.0, vdot(na, nb)))
    return math.degrees(math.acos(d))


def wrap_deg(a: float) -> float:
    while a > 180.0:
        a -= 360.0
    while a <= -180.0:
        a += 360.0
    return a


def yaw_forward(yaw_deg: float) -> Tuple[float, float, float]:
    r = math.radians(yaw_deg)
    return (math.cos(r), math.sin(r), 0.0)


def yaw_right(yaw_deg: float) -> Tuple[float, float, float]:
    r = math.radians(yaw_deg)
    return (-math.sin(r), math.cos(r), 0.0)


def point_segment_distance(p: Sequence[float], a: Sequence[float], b: Sequence[float]) -> float:
    ab = vsub(b, a)
    denom = vdot(ab, ab)
    if denom < 1e-9:
        return vdist(p, a)
    t = max(0.0, min(1.0, vdot(vsub(p, a), ab) / denom))
    proj = vadd(a, vmul(ab, t))
    return vdist(p, proj)


def rotator_axes(pitch_deg: float, yaw_deg: float) -> Tuple[Tuple[float, float, float], Tuple[float, float, float], Tuple[float, float, float]]:
    """UE FRotationMatrix axes (X forward, Y right, Z up) for zero roll."""
    p = math.radians(float(pitch_deg))
    y = math.radians(float(yaw_deg))
    cp, sp, cy, sy = math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    fwd = (cp * cy, cp * sy, sp)
    right = (-sy, cy, 0.0)
    up = (-sp * cy, -sp * sy, cp)
    return fwd, right, up


def project_point(world: Sequence[float], cam_loc: Sequence[float], cam_pitch: float, cam_yaw: float,
                  fov_h_deg: float, width: int, height: int) -> Optional[Tuple[float, float, float]]:
    """Project a world point into a 16:9/any-aspect viewport pixel. Returns (px, py, depth_cm) or None."""
    if cam_loc is None or cam_pitch is None or cam_yaw is None or not fov_h_deg:
        return None
    fwd, right, up = rotator_axes(cam_pitch, cam_yaw)
    d = vsub(world, cam_loc)
    xc = vdot(d, fwd)
    if xc <= 1.0:
        return None
    yc = vdot(d, right)
    zc = vdot(d, up)
    tan_h = math.tan(math.radians(float(fov_h_deg) * 0.5))
    tan_v = tan_h * (float(height) / float(width))
    px = (0.5 + 0.5 * (yc / (xc * tan_h))) * float(width)
    py = (0.5 - 0.5 * (zc / (xc * tan_v))) * float(height)
    return px, py, xc
