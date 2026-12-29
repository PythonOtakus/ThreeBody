#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline mock of the small subset of `unreal` used by ue_stride_sync.py.

Used ONLY by Stage/Animation/StridePhase offline self-tests to rehearse ledger, marker,
rollback and copy-mode logic without starting UE. It does not emulate UE
animation evaluation, blending or compression; it only models the official
AnimationLibrary / EditorAssetLibrary / BlendSpaceScriptingLibrary call
signatures and the UE5.9 marker-pattern validation rule.
"""
from __future__ import annotations

import copy
import sys
import pathlib
from typing import Any, Dict, List, Optional

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

try:
    import gait_metrics as _gm
except Exception:  # pragma: no cover
    _gm = None


class FakeObj:
    def __init__(self, path: str):
        self._path = path

    def get_path_name(self) -> str:
        return self._path


class FakeClass:
    def __init__(self, name: str):
        self._name = name

    def get_name(self) -> str:
        return self._name


class FakeMarker:
    def __init__(self, marker_name: str, time: float):
        self.marker_name = str(marker_name)
        self.time = float(time)


class FakeTrackData:
    def __init__(self, pos_keys, rot_keys, scale_keys):
        self.pos_keys = list(pos_keys)
        self.rot_keys = list(rot_keys)
        self.scale_keys = list(scale_keys)


class FakeBoneTrack:
    def __init__(self, name, internal_track_data):
        self.name = str(name)
        self.internal_track_data = internal_track_data


class FakeModel:
    def __init__(self, seq):
        self.seq = seq

    def get_number_of_frames(self) -> int:
        return int(self.seq.frames)

    def get_bone_animation_tracks(self):
        return [FakeBoneTrack(name, FakeTrackData(t["pos"], t["rot"], t["scale"]))
                for name, t in self.seq._tracks.items()]


class FakeController:
    def __init__(self, seq):
        self.seq = seq

    def resize_number_of_frames(self, new_len, t0, t1):
        n = int(getattr(new_len, "value", new_len))
        self.seq.frames = n
        self.seq.length = n / float(self.seq.fps)

    def set_bone_track_keys(self, name, pos, rot, *rest):
        if name not in self.seq._tracks:
            raise RuntimeError(f"unknown track {name}")
        scale = rest[0] if (len(rest) == 4 and isinstance(rest[0], (list, tuple))) else None
        self.seq._tracks[name]["pos"] = list(pos)
        self.seq._tracks[name]["rot"] = list(rot)
        if scale is not None:
            self.seq._tracks[name]["scale"] = list(scale)


class FakeSeq:
    def __init__(self, package: str, length: float, frames: int, curves: Optional[List[str]] = None,
                 skeleton: str = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin.SK_Mannequin",
                 fps: float = 30.0, with_model: bool = True):
        self.package = package
        self.length = float(length)
        self.frames = int(frames)
        self.fps = float(fps)
        self.skeleton = FakeObj(skeleton)
        self.notify_tracks = ["1"]
        self.markers: List[FakeMarker] = []
        self.root_motion_enabled = False
        self.lock_forced = True
        self.lock_type = "<RootMotionRootLock.ZERO: 2>"
        self.curves: Dict[str, Dict[str, List[float]]] = {}
        for c in curves or []:
            # simple keys at t=0 and t=length
            self.curves[str(c)] = {"times": [0.0, self.length], "values": [0.0, 1.0]}
        self._tracks: Dict[str, Dict[str, List[Any]]] = {}
        if with_model:
            for b in ("root", "pelvis", "foot_l", "foot_r"):
                n = self.frames + 1
                self._tracks[b] = {
                    "pos": [[float(i), 0.0, 0.0] for i in range(n)],
                    "rot": [[0.0, 0.0, 0.0, 1.0] for _ in range(n)],
                    "scale": [[1.0, 1.0, 1.0] for _ in range(n)],
                }
        self._model = FakeModel(self) if with_model else None
        self._controller = FakeController(self) if with_model else None
        self.saved_count = 0

    def get_class(self):
        return FakeClass("AnimSequence")

    def get_path_name(self) -> str:
        return self.package + "." + self.package.rsplit("/", 1)[-1]

    def get_play_length(self) -> float:
        return float(self.length)

    def get_editor_property(self, name: str):
        mapping = {
            "skeleton": self.skeleton,
            "data_model_interface": self._model,
            "dataModelInterface": self._model,
            "data_model": self._model,
            "dataModel": self._model,
            "controller": self._controller,
            "Controller": self._controller,
        }
        if name in mapping:
            return mapping[name]
        raise KeyError(name)

    def get_skeleton(self):
        return self.skeleton

    def clone(self, new_package: str):
        new = FakeSeq.__new__(FakeSeq)
        new.package = new_package
        new.length = self.length
        new.frames = self.frames
        new.fps = self.fps
        new.skeleton = FakeObj(self.skeleton.get_path_name())
        new.notify_tracks = list(self.notify_tracks)
        new.markers = [FakeMarker(m.marker_name, m.time) for m in self.markers]
        new.root_motion_enabled = self.root_motion_enabled
        new.lock_forced = self.lock_forced
        new.lock_type = self.lock_type
        new.curves = copy.deepcopy(self.curves)
        new._tracks = copy.deepcopy(self._tracks)
        new._model = FakeModel(new)
        new._controller = FakeController(new)
        new.saved_count = 0
        return new


class FakeBlendSpace:
    def __init__(self, package: str):
        self.package = package
        self.samples: List[Any] = []
        self.axes: List[Any] = []
        self.allow_marker_based_sync = True
        self.loop = True
        self.sample_index_with_markers = -1
        self.saved_count = 0

    def get_class(self):
        return FakeClass("BlendSpace")

    def get_path_name(self) -> str:
        return self.package + "." + self.package.rsplit("/", 1)[-1]

    def get_number_of_blend_samples(self) -> int:
        return len(self.samples)

    def get_sample_index_with_markers(self) -> int:
        return int(self.sample_index_with_markers)

    def get_controller(self):
        return FakeBSController(self)

    def get_editor_property(self, name: str):
        mapping = {
            "allow_marker_based_sync": self.allow_marker_based_sync,
            "bAllowMarkerBasedSync": self.allow_marker_based_sync,
            "loop": self.loop,
            "looping": self.loop,
            "bLooping": self.loop,
            "sample_index_with_markers": self.sample_index_with_markers,
        }
        if name in mapping:
            return mapping[name]
        raise KeyError(name)

    def set_editor_property(self, name: str, value: Any):
        if name in ("allow_marker_based_sync", "bAllowMarkerBasedSync"):
            self.allow_marker_based_sync = bool(value)
        elif name in ("loop", "looping", "bLooping"):
            self.loop = bool(value)
        else:
            raise KeyError(name)

    def clone(self, new_package: str):
        new = FakeBlendSpace(new_package)
        new.samples = list(self.samples)
        new.axes = list(self.axes)
        new.allow_marker_based_sync = self.allow_marker_based_sync
        new.loop = self.loop
        new.sample_index_with_markers = self.sample_index_with_markers
        return new


class FakeVector:
    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x = float(x)
        self.y = float(y)
        self.z = float(z)


class FakeLinearColor:
    def __init__(self, r=1.0, g=1.0, b=1.0, a=1.0):
        self.r, self.g, self.b, self.a = r, g, b, a


class FakeBlendParameter:
    def __init__(self, display_name="", min=0.0, max=0.0, grid_num=0, snap_to_grid=False, wrap_input=False):
        self.display_name = display_name
        self.min = min
        self.max = max
        self.grid_num = grid_num
        self.snap_to_grid = snap_to_grid
        self.wrap_input = wrap_input


class FakeBlendSample:
    def __init__(self, animation=None, sample_value=None, rate_scale=1.0, mirror=False,
                 use_single_frame_for_blending=False, frame_index_to_sample=0):
        self.animation = animation
        self.sample_value = sample_value or FakeVector()
        self.rate_scale = float(rate_scale)
        self.mirror = bool(mirror)
        self.use_single_frame_for_blending = bool(use_single_frame_for_blending)
        self.frame_index_to_sample = int(frame_index_to_sample)


class FakeRawCurveTrackTypes:
    RCT_FLOAT = "RCT_FLOAT"


class FakeFrameNumber:
    def __init__(self, value=0):
        self.value = int(value)


class FakeBSController:
    def __init__(self, bs):
        self.bs = bs


def _validate_bs_samples(bs: "FakeBlendSpace") -> int:
    patterns = []
    for s in bs.samples:
        anim = s.animation if hasattr(s, "animation") else s.get("animation")
        ms = sorted(getattr(anim, "markers", []), key=lambda m: m.time)
        patterns.append([str(m.marker_name) for m in ms])
    if _gm is not None:
        idx = _gm.expected_sample_index_with_markers(patterns)
    else:
        idx = None
    bs.sample_index_with_markers = -1 if idx is None else int(idx)
    return bs.sample_index_with_markers


class FakeAnimationLibrary:
    _ue = None

    @staticmethod
    def _refresh_blendspaces():
        ue = FakeAnimationLibrary._ue
        if ue is None:
            return
        for obj in list(ue._registry.values()):
            if isinstance(obj, FakeBlendSpace):
                _validate_bs_samples(obj)

    @staticmethod
    def get_animation_notify_track_names(seq):
        return list(seq.notify_tracks)

    @staticmethod
    def add_animation_notify_track(seq, name, *args):
        if str(name) not in seq.notify_tracks:
            seq.notify_tracks.append(str(name))

    @staticmethod
    def get_animation_sync_markers(seq):
        return [FakeMarker(m.marker_name, m.time) for m in seq.markers]

    @staticmethod
    def add_animation_sync_marker(seq, marker_name, time, track_name):
        if str(track_name) not in seq.notify_tracks:
            raise RuntimeError(f"notify track {track_name} missing")
        t = float(time)
        if t < 0.0 or t > seq.length + 1e-6:
            raise RuntimeError(f"marker time {t} outside [0,{seq.length}]")
        seq.markers.append(FakeMarker(marker_name, t))
        seq.markers.sort(key=lambda m: m.time)
        FakeAnimationLibrary._refresh_blendspaces()

    @staticmethod
    def remove_all_animation_sync_markers(seq):
        seq.markers.clear()
        FakeAnimationLibrary._refresh_blendspaces()

    @staticmethod
    def get_animation_curve_names(seq, *args):
        return sorted(seq.curves.keys())

    @staticmethod
    def get_float_keys(seq, name):
        c = seq.curves.get(name)
        if not c:
            return [], []
        return list(c["times"]), list(c["values"])

    @staticmethod
    def remove_all_curve_data(seq):
        seq.curves.clear()

    @staticmethod
    def add_curve(seq, name, *args):
        if str(name) not in seq.curves:
            seq.curves[str(name)] = {"times": [], "values": []}

    @staticmethod
    def add_float_curve_keys(seq, name, times, values):
        c = seq.curves.setdefault(str(name), {"times": [], "values": []})
        for t, v in zip(times, values):
            c["times"].append(float(t))
            c["values"].append(float(v))
        pairs = sorted(zip(c["times"], c["values"]), key=lambda kv: kv[0])
        c["times"] = [p[0] for p in pairs]
        c["values"] = [p[1] for p in pairs]

    @staticmethod
    def is_root_motion_enabled(seq):
        return bool(seq.root_motion_enabled)

    @staticmethod
    def is_root_motion_lock_forced(seq):
        return bool(seq.lock_forced)

    @staticmethod
    def get_root_motion_lock_type(seq):
        return seq.lock_type


class FakeBlendSpaceScriptingLibrary:
    @staticmethod
    def get_controller(bs):
        return FakeBSController(bs)

    @staticmethod
    def setup(bs, axes, samples):
        bs.axes = list(axes)
        bs.samples = list(samples)
        return len(samples) if _validate_bs_samples(bs) is not None else len(samples)


class FakeEditorAssetLibrary:
    def __init__(self, ue):
        self.ue = ue

    @staticmethod
    def _root(pkg: str) -> str:
        pkg = str(pkg)
        leaf = pkg.rsplit("/", 1)[-1]
        if "." in leaf:
            pkg = pkg.rsplit(".", 1)[0]
        return pkg

    def does_asset_exist(self, pkg: str) -> bool:
        return self._root(pkg) in self.ue._registry

    def load_asset(self, pkg: str):
        return self.ue._registry.get(self._root(pkg))

    def save_loaded_asset(self, asset, *args) -> bool:
        asset.saved_count = getattr(asset, "saved_count", 0) + 1
        return True

    def save_asset(self, pkg: str, *args) -> bool:
        a = self.load_asset(pkg)
        if a is None:
            return False
        a.saved_count = getattr(a, "saved_count", 0) + 1
        return True

    def delete_asset(self, pkg: str) -> bool:
        r = self._root(pkg)
        if r in self.ue._registry:
            del self.ue._registry[r]
            return True
        return False

    def duplicate_asset(self, src: str, dst: str):
        s = self.load_asset(src)
        if s is None:
            return None
        d_root = self._root(dst)
        if d_root in self.ue._registry:
            return self.ue._registry[d_root]
        new = s.clone(d_root)
        self.ue._registry[d_root] = new
        return new

    def make_directory(self, pkg: str) -> bool:
        return True


class FakeUnreal:
    """Minimal stand-in for the `unreal` module in offline rehearsals."""

    def __init__(self):
        self._registry: Dict[str, Any] = {}
        FakeAnimationLibrary._ue = self
        self.AnimationLibrary = FakeAnimationLibrary
        self.AnimationBlueprintLibrary = None
        self.EditorAssetLibrary = FakeEditorAssetLibrary(self)
        self.BlendSpaceScriptingLibrary = FakeBlendSpaceScriptingLibrary
        self.RawCurveTrackTypes = FakeRawCurveTrackTypes
        self.FrameNumber = FakeFrameNumber
        self.LinearColor = FakeLinearColor
        self.Vector = FakeVector
        self.BlendParameter = FakeBlendParameter
        self.BlendSample = FakeBlendSample

    def register(self, asset):
        self._registry[asset.package] = asset
        return asset

    def load_asset(self, path: str):
        return self.EditorAssetLibrary.load_asset(path)

    def log(self, msg):
        pass

    def log_warning(self, msg):
        pass

    def log_error(self, msg):
        pass


def _register_plan_sample_clips(ue: FakeUnreal, plan: Dict[str, Any]) -> None:
    for key in ("blendspace_current", "blendspace_recommended"):
        for s in (plan.get(key) or {}).get("samples") or []:
            pkg = s.get("package")
            if pkg and pkg not in ue._registry:
                length = 11.666667 if "idle_loop" in pkg else 3.333333
                frames = int(round(length * 30.0))
                ue.register(FakeSeq(pkg, length, frames, curves=[]))


def init_blendspace_from_plan(ue: FakeUnreal, plan: Dict[str, Any], plan_key: str = "blendspace_recommended",
                              mapping: Optional[Dict[str, str]] = None) -> FakeBlendSpace:
    _register_plan_sample_clips(ue, plan)
    bs_pkg = "/Game/Guard/GaitStudio/BS_GuardGaitStand"
    bs = ue._registry.get(bs_pkg)
    if bs is None:
        bs = FakeBlendSpace(bs_pkg)
        ue.register(bs)
    mapping = mapping or {}
    axes = [FakeBlendParameter(display_name=a["name"], min=a["min"], max=a["max"], grid_num=a["grid"],
                               snap_to_grid=a["snap"], wrap_input=False)
            for a in ((plan.get(plan_key) or {}).get("axes") or [])]
    samples = []
    for s in (plan.get(plan_key) or {}).get("samples") or []:
        pkg = mapping.get(s["clip_id"], s["package"]) if s.get("speed", 0) > 0 else s["package"]
        anim = ue.load_asset(pkg)
        samples.append(FakeBlendSample(animation=anim, sample_value=FakeVector(s["direction"], s["speed"], 0.0),
                                       rate_scale=s["rate_scale"]))
    FakeBlendSpaceScriptingLibrary.setup(bs, axes, samples)
    bs.loop = True
    bs.allow_marker_based_sync = True
    return bs


def populate_from_plan(ue: FakeUnreal, plan: Dict[str, Any], mark_bs: bool = True) -> None:
    """Register fake MT_* AnimSequences for every marker_target in the real plan."""
    for t in plan.get("marker_targets") or []:
        seq = FakeSeq(t["package"], t["length_sec"], int(t["frames"]), curves=t.get("curves") or [])
        ue.register(seq)
    if mark_bs:
        init_blendspace_from_plan(ue, plan, "blendspace_recommended")
