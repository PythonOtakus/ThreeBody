#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Minimal offline mock of the official unreal API surface used by
ue_rebuild_retarget.py.  This is ONLY an executable syntax/control-flow test
double for the offline stage; it is NOT Unreal Engine and does not validate real
editor behavior, compression, retargeting quality or saving.
"""
from __future__ import annotations

import copy
import json
import pathlib
import math
from typing import Any, Dict, List, Optional


class Vector:
    def __init__(self, x: float = 0.0, y: float = 0.0, z: float = 0.0, **kw: Any) -> None:
        self.x = float(kw.get("x", x)); self.y = float(kw.get("y", y)); self.z = float(kw.get("z", z))

    def __repr__(self) -> str:
        return f"Vector({self.x},{self.y},{self.z})"


class Quat:
    def __init__(self, x: float = 0.0, y: float = 0.0, z: float = 0.0, w: float = 1.0, **kw: Any) -> None:
        self.x = float(kw.get("x", x)); self.y = float(kw.get("y", y)); self.z = float(kw.get("z", z)); self.w = float(kw.get("w", w))


class Rotator:
    def __init__(self) -> None:
        self.pitch = 0.0; self.yaw = 0.0; self.roll = 0.0


class Transform:
    def __init__(self, loc: Optional[Vector] = None, rot: Optional[Quat] = None) -> None:
        self.translation = loc or Vector()
        self.rotation = rot or Quat()
        self.scale3d = Vector(1.0, 1.0, 1.0)


class FrameRate:
    def __init__(self, numerator: int = 30, denominator: int = 1, **kw: Any) -> None:
        self.numerator = int(kw.get("numerator", numerator)); self.denominator = int(kw.get("denominator", denominator))


class FrameNumber:
    def __init__(self, value: int = 0, **kw: Any) -> None:
        self.value = int(kw.get("value", value))


class _Obj:
    def __init__(self, cls_name: str, path: str) -> None:
        self._cls_name = cls_name
        self.path = path

    def get_class(self) -> Any:
        return _ClassObj(self._cls_name)

    def get_name(self) -> str:
        return self.path.rsplit("/", 1)[-1]

    def get_path_name(self) -> str:
        return self.path

    def get_editor_property(self, name: str) -> Any:
        if hasattr(self, name):
            return getattr(self, name)
        raise KeyError(name)

    def set_editor_property(self, name: str, value: Any) -> None:
        setattr(self, name, value)


class _ClassObj:
    def __init__(self, name: str) -> None:
        self._name = name

    def get_name(self) -> str:
        return self._name


class Props:
    """Stand-in for UE Python struct/result objects exposing get_editor_property."""
    def __init__(self, **kw: Any) -> None:
        self.__dict__.update(kw)

    def get_editor_property(self, n: str) -> Any:
        if n in self.__dict__:
            return self.__dict__[n]
        raise KeyError(n)


class _Enums:
    class RootMotionRootLock:
        REF_POSE = "RootMotionRootLock.REF_POSE"
        ZERO = "RootMotionRootLock.ZERO"
        ANIM_FIRST_FRAME = "RootMotionRootLock.ANIM_FIRST_FRAME"

    class RawCurveTrackTypes:
        RCT_FLOAT = "RCT_FLOAT"

    class AnimDataEvalType:
        COMPRESSED = "COMPRESSED"
        RAW = "RAW"

    class AnimPoseSpaces:
        WORLD = "WORLD"


class AnimPoseEvaluationOptions:
    def __init__(self) -> None:
        self.evaluation_type = None
        self.should_retarget = False
        self.extract_root_motion = False
        self.incorporate_root_motion_into_pose = False
        self.evaluate_curves = True

    def set_editor_property(self, name: str, value: Any) -> None:
        setattr(self, name, value)


class AnimSequenceFactory:
    def __init__(self) -> None:
        self.target_skeleton = None
        self.preview_skeletal_mesh = None

    def set_editor_property(self, name: str, value: Any) -> None:
        setattr(self, name, value)


class AnimSequencerController:
    def __init__(self, seq: "AnimSequence") -> None:
        self.seq = seq
        self.bracket = 0

    def open_bracket(self, title: str, transact: bool = True) -> None:
        self.bracket += 1

    def close_bracket(self, transact: bool = True) -> None:
        self.bracket -= 1

    def set_frame_rate(self, fr: Any, transact: bool = True) -> None:
        self.seq.fps = float(fr.numerator) / float(fr.denominator)
        self.seq.frame_rate_raw = (int(fr.numerator), int(fr.denominator))
        self.seq.length = self.seq.nframes / self.seq.fps

    def set_number_of_frames(self, fn: Any, transact: bool = True) -> None:
        self.seq.nframes = int(fn.value)
        self.seq.nkeys = self.seq.nframes + 1
        self.seq.length = self.seq.nframes / self.seq.fps

    def add_bone_curve(self, name: str, transact: bool = True) -> bool:
        self.seq.tracks.setdefault(str(name), {})
        return True

    def set_bone_track_keys(self, name: str, pos: List[Any], rot: List[Any], scl: List[Any], transact: bool = True) -> bool:
        name = str(name)
        if name not in self.seq.tracks:
            raise RuntimeError(f"SetBoneTrackKeys for unknown track {name}")
        if not (len(pos) == len(rot) == len(scl) == self.seq.nkeys):
            raise RuntimeError(f"key count mismatch {len(pos)},{len(rot)},{len(scl)} != {self.seq.nkeys}")
        self.seq.tracks[name] = {"pos": [Vector(v.x, v.y, v.z) for v in pos],
                                 "rot": [Quat(q.x, q.y, q.z, q.w) for q in rot],
                                 "scl": [Vector(v.x, v.y, v.z) for v in scl]}
        return True


class AnimSequence(_Obj):
    def __init__(self, name: str, pkg: str, skeleton: Any, bundle: Optional[Dict[str, Any]] = None) -> None:
        super().__init__("AnimSequence", pkg + "." + name)
        self.package = pkg
        self.name = name
        self.skeleton = skeleton
        self.fps = 30.0; self.frame_rate_raw = (30, 1); self.nframes = 0; self.nkeys = 1; self.length = 0.0
        self.tracks: Dict[str, Dict[str, Any]] = {}
        self.curves: Dict[str, List[Any]] = {}
        self.notify_tracks: List[str] = []
        self.notify_events: List[str] = []
        self.enable_root_motion = False; self.force_root_lock = False; self.root_motion_lock = "RootMotionRootLock.REF_POSE"
        self.root_removed = False
        self._bundle = bundle
        self.controller = AnimSequencerController(self)
        self.saved = False

    def get_play_length(self) -> float:
        return float(self.length)

    def modify(self) -> None:
        pass


class Skeleton(_Obj):
    pass


class SkeletalMesh(_Obj):
    pass


class IKRetargeter(_Obj):
    pass


class AssetData:
    def __init__(self, name: str, pkg: str) -> None:
        self.asset_name = name
        self.package_name = pkg

    def get_editor_property(self, n: str) -> Any:
        return getattr(self, n)


class _Registry:
    assets: Dict[str, Any] = {}
    load_log: List[str] = []
    bundle_by_source_name: Dict[str, Dict[str, Any]] = {}
    bundle_by_output_name: Dict[str, Dict[str, Any]] = {}


def _norm(p: str) -> str:
    p = str(p).strip()
    last = p.rsplit("/", 1)[-1]
    if "." in last:
        p = p.rsplit("/", 1)[0] + "/" + last.split(".", 1)[0]
    return p


class EditorAssetLibrary:
    @staticmethod
    def does_asset_exist(pkg: str) -> bool:
        return _norm(pkg) in _Registry.assets

    @staticmethod
    def load_asset(pkg: str) -> Any:
        p = _norm(pkg)
        _Registry.load_log.append(p)
        return _Registry.assets.get(p)

    @staticmethod
    def save_loaded_asset(asset: Any, only_dirty: bool = False) -> bool:
        if hasattr(asset, "saved"):
            asset.saved = True
        return True

    @staticmethod
    def save_asset(pkg: str, only_dirty: bool = False) -> bool:
        return True

    @staticmethod
    def delete_asset(pkg: str) -> bool:
        p = _norm(pkg)
        if p in _Registry.assets:
            del _Registry.assets[p]
            return True
        return False

    @staticmethod
    def duplicate_asset(src: str, dst: str) -> Any:
        sp = _norm(src); dp = _norm(dst)
        a = _Registry.assets.get(sp)
        if a is None or dp in _Registry.assets:
            return None
        name = dp.rsplit("/", 1)[-1]
        b = AnimSequence(name, dp, a.skeleton, a._bundle)
        b.nframes = a.nframes; b.nkeys = a.nkeys; b.fps = a.fps; b.length = a.length
        b.tracks = copy.deepcopy(a.tracks); b.curves = copy.deepcopy(a.curves)
        b.notify_tracks = list(a.notify_tracks); b.notify_events = list(a.notify_events)
        b.enable_root_motion = a.enable_root_motion; b.force_root_lock = a.force_root_lock
        b.root_motion_lock = a.root_motion_lock; b.root_removed = a.root_removed
        _Registry.assets[dp] = b
        return b

    @staticmethod
    def find_asset_data(pkg: str) -> Any:
        p = _norm(pkg)
        if p in _Registry.assets:
            return AssetData(p.rsplit("/", 1)[-1], p)
        return None


class AssetTools:
    @staticmethod
    def create_asset(name: str, path: str, cls: Any, factory: Any) -> Any:
        pkg = path.rstrip("/") + "/" + name
        if pkg in _Registry.assets:
            return None
        b = _Registry.bundle_by_source_name.get(name)
        seq = AnimSequence(name, pkg, getattr(factory, "target_skeleton", None), b)
        _Registry.assets[pkg] = seq
        return seq


class AssetToolsHelpers:
    @staticmethod
    def get_asset_tools() -> Any:
        return AssetTools()


class AssetRegistry:
    def scan_paths_synchronous(self, *args: Any, **kw: Any) -> bool:
        return True


class AssetRegistryHelpers:
    @staticmethod
    def get_asset_registry() -> Any:
        return AssetRegistry()


class AnimationLibrary:
    @staticmethod
    def add_curve(seq: AnimSequence, name: str, curve_type: Any = None, meta: bool = False) -> None:
        seq.curves.setdefault(str(name), [[], []])

    @staticmethod
    def add_float_curve_keys(seq: AnimSequence, name: str, times: List[float], values: List[float]) -> None:
        if str(name) not in seq.curves:
            raise RuntimeError(f"curve {name} does not exist")
        if len(times) != len(values):
            raise RuntimeError("curve key length mismatch")
        seq.curves[str(name)] = [[float(t) for t in times], [float(v) for v in values]]

    @staticmethod
    def remove_all_animation_notify_tracks(seq: AnimSequence) -> None:
        seq.notify_tracks = ["1"]  # UE 5.9 keeps one empty default track
        seq.notify_events = []

    @staticmethod
    def remove_bone_animation(seq: AnimSequence, bone: str, include_children: bool = False, finalize: bool = True) -> None:
        seq.tracks.pop(str(bone), None)
        if str(bone) == "root":
            seq.root_removed = True

    @staticmethod
    def set_root_motion_enabled(seq: AnimSequence, val: bool) -> None:
        seq.enable_root_motion = bool(val)

    @staticmethod
    def is_root_motion_enabled(seq: AnimSequence) -> bool:
        return bool(seq.enable_root_motion)

    @staticmethod
    def set_is_root_motion_lock_forced(seq: AnimSequence, val: bool) -> None:
        seq.force_root_lock = bool(val)

    @staticmethod
    def is_root_motion_lock_forced(seq: AnimSequence) -> bool:
        return bool(seq.force_root_lock)

    @staticmethod
    def set_root_motion_lock_type(seq: AnimSequence, val: Any) -> None:
        seq.root_motion_lock = str(val)

    @staticmethod
    def get_root_motion_lock_type(seq: AnimSequence) -> Any:
        return seq.root_motion_lock

    @staticmethod
    def get_num_frames(seq: AnimSequence) -> int:
        return int(seq.nframes)

    @staticmethod
    def get_animation_curve_names(seq: AnimSequence, curve_type: Any = None) -> List[str]:
        return list(seq.curves.keys())

    @staticmethod
    def get_float_keys(seq: AnimSequence, name: str) -> Any:
        c = seq.curves.get(str(name))
        if c is None:
            return ([], [])
        return (list(c[0]), list(c[1]))

    @staticmethod
    def get_animation_notify_track_names(seq: AnimSequence) -> List[str]:
        return list(seq.notify_tracks)

    @staticmethod
    def get_animation_notify_events(seq: AnimSequence) -> List[str]:
        return list(seq.notify_events)

    @staticmethod
    def get_animation_notify_event_names(seq: AnimSequence) -> List[str]:
        return list(seq.notify_events)

    @staticmethod
    def get_animation_track_names(seq: AnimSequence) -> List[str]:
        return list(seq.tracks.keys())

    @staticmethod
    def extract_root_track_transform(seq: AnimSequence, t: float) -> Transform:
        tr = seq.tracks.get("root")
        if not tr or not tr.get("pos"):
            return Transform()
        pos_list = tr["pos"]; rot_list = tr["rot"]
        idx = int(round(float(t) * seq.fps))
        idx = max(0, min(len(pos_list) - 1, idx))
        return Transform(pos_list[idx], rot_list[idx])

    @staticmethod
    def get_bone_pose_for_frame(seq: AnimSequence, bone: str, frame: int, extract_root_motion: bool = False) -> Transform:
        tr = seq.tracks.get(str(bone))
        if not tr or not tr.get("pos"):
            return Transform()
        idx = max(0, min(len(tr["pos"]) - 1, int(frame)))
        return Transform(tr["pos"][idx], tr["rot"][idx])


class Pose:
    def __init__(self, seq: AnimSequence, frame: int) -> None:
        self.seq = seq
        self.frame = int(frame)
        self.positions: Dict[str, List[float]] = {}
        b = seq._bundle
        if b is not None and b.get("output_pose_checks"):
            pc = b["output_pose_checks"]
            frames = pc["frames"]
            if self.frame in frames:
                idx = frames.index(self.frame)
                for bn, arr in pc["bones"].items():
                    self.positions[bn] = list(arr[idx])
        self.positions.setdefault("root", [0.0, 0.0, 0.0])


class AnimPoseExtensions:
    @staticmethod
    def get_anim_pose_at_frame(seq: AnimSequence, frame: int, opt: Any = None) -> Pose:
        return Pose(seq, frame)

    @staticmethod
    def is_valid(pose: Any) -> bool:
        return isinstance(pose, Pose)

    @staticmethod
    def get_bone_pose(pose: Pose, bone: str, space: Any = None) -> Transform:
        p = pose.positions.get(str(bone), [0.0, 0.0, 0.0])
        return Transform(Vector(p[0], p[1], p[2]), Quat())


class IKRetargeterController:
    @staticmethod
    def get_controller(rtg: Any) -> Any:
        return IKRetargeterController()

    def validate_retargeter(self, src: Any, tgt: Any) -> Any:
        return Props(is_ready=True, ops_that_cannot_run=[], errors=[], warnings=[])


class IKRetargetBatchOperationInputs:
    def __init__(self) -> None:
        self.assets_to_retarget = None; self.source_mesh = None; self.target_mesh = None; self.ik_retarget_asset = None
        self.target_path = ""; self.prefix = ""; self.suffix = ""; self.search = ""; self.replace = ""
        self.use_source_path = False; self.include_referenced_assets = False; self.overwrite_existing_files = False

    def set_editor_property(self, n: str, v: Any) -> None:
        setattr(self, n, v)


class IKRetargetBatchOperation:
    batch_calls: List[Any] = []

    @staticmethod
    def run_batch_retarget_with_results(inputs: Any) -> List[Any]:
        IKRetargetBatchOperation.batch_calls.append(inputs)
        out = []
        for ad in inputs.assets_to_retarget:
            src_pkg = _norm(ad.package_name)
            src = _Registry.assets.get(src_pkg)
            if src is None:
                raise RuntimeError(f"mock source missing {src_pkg}")
            target_pkg = inputs.target_path.rstrip("/") + "/" + inputs.prefix + src.name
            if target_pkg in _Registry.assets and not inputs.overwrite_existing_files:
                out.append(Props(source_asset=ad, retargeted_asset=None, retargeted_asset_path="", status="FailedExisting", reason="exists"))
                continue
            tgt = AnimSequence(inputs.prefix + src.name, target_pkg, _Registry.assets.get("/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin"), src._bundle)
            tgt.nframes = src.nframes; tgt.nkeys = src.nkeys; tgt.fps = src.fps; tgt.length = src.length
            tgt.tracks = copy.deepcopy(src.tracks); tgt.curves = copy.deepcopy(src.curves)
            tgt.enable_root_motion = src.enable_root_motion; tgt.force_root_lock = src.force_root_lock; tgt.root_motion_lock = src.root_motion_lock
            _Registry.assets[target_pkg] = tgt
            out.append(Props(source_asset=ad, retargeted_asset=AssetData(tgt.name, target_pkg),
                             retargeted_asset_path=target_pkg, status="Retargeted", reason=""))
        return out


class MockUnrealModule:
    pass


def make_mock(manifest: Dict[str, Any], index: Dict[str, Any], repo: pathlib.Path) -> MockUnrealModule:
    _Registry.assets = {}
    _Registry.load_log = []
    _Registry.bundle_by_source_name = {}
    _Registry.bundle_by_output_name = {}
    IKRetargetBatchOperation.batch_calls = []
    u = MockUnrealModule()
    for n, v in (("Vector", Vector), ("Quat", Quat), ("Transform", Transform), ("FrameRate", FrameRate), ("FrameNumber", FrameNumber),
                 ("AnimPoseEvaluationOptions", AnimPoseEvaluationOptions), ("AnimSequenceFactory", AnimSequenceFactory),
                 ("AnimSequence", AnimSequence), ("EditorAssetLibrary", EditorAssetLibrary), ("AssetToolsHelpers", AssetToolsHelpers),
                 ("AssetRegistryHelpers", AssetRegistryHelpers), ("AnimationLibrary", AnimationLibrary),
                 ("AnimPoseExtensions", AnimPoseExtensions), ("IKRetargeterController", IKRetargeterController),
                 ("IKRetargetBatchOperationInputs", IKRetargetBatchOperationInputs),
                 ("IKRetargetBatchOperation", IKRetargetBatchOperation)):
        setattr(u, n, v)
    for e in ("RootMotionRootLock", "RawCurveTrackTypes", "AnimDataEvalType", "AnimPoseSpaces"):
        setattr(u, e, getattr(_Enums, e))
    p = manifest["paths"]
    sk = Skeleton("Skeleton", p["source_skeleton_asset"] + ".SK_UEFN_Mannequin")
    _Registry.assets[_norm(p["source_skeleton_asset"])] = sk
    _Registry.assets[_norm(p["source_mesh"])] = SkeletalMesh("SkeletalMesh", p["source_mesh"] + ".SKM_UEFN_Mannequin")
    _Registry.assets[_norm(p["target_mesh"])] = SkeletalMesh("SkeletalMesh", p["target_mesh"] + ".SKM_Manny_Simple")
    tsk = Skeleton("Skeleton", p["target_skeleton"] + ".SK_Mannequin")
    _Registry.assets[_norm(p["target_skeleton"])] = tsk
    _Registry.assets[_norm(p["retargeter"])] = IKRetargeter("IKRetargeter", p["retargeter"] + ".RTG_UEFN_to_Manny")
    for entry in index["clips"]:
        b = json.loads((repo / entry["bundle_file"]).read_text(encoding="utf-8"))
        _Registry.bundle_by_source_name[entry["source_asset"]] = b
        _Registry.bundle_by_output_name[entry["output_asset_name"]] = b
    # load_asset module-level function logs access
    def load_asset(obj_path: str) -> Any:
        p = _norm(obj_path)
        _Registry.load_log.append(p)
        return _Registry.assets.get(p)
    u.load_asset = load_asset
    return u
