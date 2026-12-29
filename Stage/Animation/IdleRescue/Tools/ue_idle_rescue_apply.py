# -*- coding: utf-8 -*-
"""UE 5.9 resident-editor asset patch for the idle half-squat rescue (official MCP Python).

Modes (via injected global IDLE_RESCUE_MODE before exec):
  probe    : read-only readback of BS_GuardGaitStand + ABP_GuardGaitSource (default)
  apply    : restore native MM_Idle into (1) ABP Idle SequencePlayer and (2) BS zero-speed samples;
             compile+save+cold readback. Refuses if a PIE world is active.
  rollback : restore the exact before snapshot from Runs/<run_id>/ledger.json; refuses if the
             GaitStudio assets changed after the recorded apply (unless IDLE_RESCUE_FORCE_ROLLBACK=1).

Only mutates the two already-new GaitStudio assets:
  /Game/Guard/GaitStudio/ABP_GuardGaitSource
  /Game/Guard/GaitStudio/BS_GuardGaitStand
Never modifies ABP_Unarmed, BS_Idle_Walk_Run, MM_Idle, any MT_* clip, Source/, Config/, Tools/,
Content/Data or runtime_tuning.json. Never creates/deletes assets, never touches UI/processes.
Reports/ledgers are written only under Stage/Animation/IdleRescue/.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import pathlib
import time
import traceback

try:
    import unreal  # type: ignore
except Exception:  # host-side import for syntax/offline checks
    unreal = None  # type: ignore

G = globals()
REPO = pathlib.Path(G.get("IDLE_RESCUE_REPO", r"E:/Projects/ThreeBody"))
STAGE = REPO / "Stage" / "Animation" / "IdleRescue"
REPORTS = STAGE / "Reports"
RUNS = STAGE / "Runs"
MODE = str(G.get("IDLE_RESCUE_MODE", "probe")).strip().lower()
RUN_ID = G.get("IDLE_RESCUE_RUN_ID") or (time.strftime("%Y%m%d-%H%M%S") + "_" + MODE)
FORCE_ROLLBACK = str(G.get("IDLE_RESCUE_FORCE_ROLLBACK", "0")).strip().lower() in ("1", "true", "yes")

GAIT_DIR = "/Game/Guard/GaitStudio"
ABP_PKG = GAIT_DIR + "/ABP_GuardGaitSource"
BS_PKG = GAIT_DIR + "/BS_GuardGaitStand"
NATIVE_IDLE_PKG = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle"
MT_IDLE_PKG = "/Game/Guard/MotionTransfer/Anims/MT_LookAtPOI_test_relaxed_idle_loop"
EXPECTED_NATIVE_SKELETON = "SK_Mannequin"
EXPECTED_BS_SAMPLES = 22
EXPECTED_IDLE_SAMPLES = 9
EXPECTED_MARKER_INDEX = 9

RESULT = {}


def _utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _log(msg):
    line = "IdleRescue: " + str(msg)
    try:
        if unreal is not None:
            unreal.log(line)
    except Exception:
        pass
    print(line)


def _write_json(path, obj):
    p = pathlib.Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)


def _load_json(path, default=None):
    try:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def _pkg_root(p):
    p = (p or "").strip()
    leaf = p.rsplit("/", 1)[-1]
    if "." in leaf:
        return p.split(".", 1)[0]
    return p


def _obj_path(p):
    p = (p or "").strip()
    leaf = p.rsplit("/", 1)[-1]
    if "." in leaf:
        return p
    return p + "." + leaf


def _norm(p):
    return str(p or "").strip().replace("\\", "/").lower()


def _get(obj, names, default=None):
    if obj is None:
        return default
    for n in names:
        try:
            return obj.get_editor_property(n)
        except Exception:
            pass
        try:
            return getattr(obj, n)
        except Exception:
            pass
    return default


def _class_name(obj):
    try:
        return str(obj.get_class().get_name())
    except Exception:
        return ""


def _path_name(obj):
    if obj is None:
        return None
    try:
        return str(obj.get_path_name())
    except Exception:
        try:
            return str(obj.get_name())
        except Exception:
            return None


def _anim_lib():
    return getattr(unreal, "AnimationLibrary", None) or getattr(unreal, "AnimationBlueprintLibrary", None)


def _bp_lib():
    return getattr(unreal, "BlueprintEditorLibrary", None)


def _asset_exists(pkg):
    for cand in (_obj_path(pkg), _pkg_root(pkg)):
        try:
            if bool(unreal.EditorAssetLibrary.does_asset_exist(cand)):
                return True
        except Exception:
            pass
    return False


def _load_asset(pkg):
    last = None
    for fn in (lambda: unreal.load_asset(_obj_path(pkg)),
               lambda: unreal.EditorAssetLibrary.load_asset(_obj_path(pkg)),
               lambda: unreal.EditorAssetLibrary.load_asset(_pkg_root(pkg))):
        try:
            a = fn()
            if a is not None:
                return a
        except Exception as e:
            last = e
    if last is not None:
        raise RuntimeError("load_asset failed %s: %r" % (pkg, last))
    return None


def _save_loaded(asset):
    last = None
    for fn in (lambda: unreal.EditorAssetLibrary.save_loaded_asset(asset, False),
               lambda: unreal.EditorAssetLibrary.save_loaded_asset(asset),
               lambda: unreal.EditorAssetLibrary.save_asset(asset.get_path_name().split(".")[0], False)):
        try:
            if bool(fn()):
                return True
        except Exception as e:
            last = e
    if last is not None:
        raise RuntimeError("save failed: %r" % (last,))
    return False


def _refresh(paths):
    try:
        ar = unreal.AssetRegistryHelpers.get_asset_registry()
        if ar is None:
            return False
        for args in ((paths, False, True), (paths, False), (paths,)):
            try:
                ar.scan_paths_synchronous(*args)
                return True
            except TypeError:
                continue
            except Exception:
                continue
    except Exception:
        pass
    return False


def _file_path(pkg):
    root = _pkg_root(pkg)
    if not root.startswith("/Game/"):
        return None
    return REPO / "Content" / (root[len("/Game/"):] + ".uasset")


def _file_info(pkg):
    p = _file_path(pkg)
    if p is None or not p.exists():
        return {"package": pkg, "path": str(p) if p else None, "exists": False, "bytes": None, "sha256": None, "mtime_ns": None}
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    st = p.stat()
    return {"package": pkg, "path": str(p), "rel": p.relative_to(REPO).as_posix(), "exists": True,
            "bytes": st.st_size, "sha256": h.hexdigest(), "mtime_ns": st.st_mtime_ns}


def _pie_world_present():
    try:
        w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
        return w is not None
    except Exception:
        return None


# --------------------------------------------------------------------------- readback helpers
def _seq_role(path):
    p = _norm(path)
    if "/jump/mm_jump" in p:
        return "jump"
    if "/jump/mm_land" in p:
        return "land"
    if "mt_m_relaxed_jump_loop_fall" in p or "/jump/mm_fall_loop" in p:
        return "fall"
    if "lookatpoi_test_relaxed_idle_loop" in p or p.endswith("/unarmed/mm_idle") or "/unarmed/mm_idle" in p:
        return "idle"
    return "other"


def _read_bs(bs):
    out = {"path": _path_name(bs), "class": _class_name(bs)}
    try:
        out["num_samples"] = int(bs.get_num_samples())
    except Exception as e:
        out["num_samples_error"] = repr(e)
        out["num_samples"] = None
    try:
        out["sample_index_with_markers"] = int(bs.get_sample_index_with_markers())
    except Exception as e:
        out["sample_index_with_markers"] = None
        out["marker_index_error"] = repr(e)
    out["marker_based_sync"] = _get(bs, ["allow_marker_based_sync", "b_allow_marker_based_sync"])
    out["loop"] = _get(bs, ["loop", "b_loop"])
    try:
        out["runtime_data_valid"] = bool(bs.is_runtime_data_valid_for_sample_count())
    except Exception as e:
        out["runtime_data_valid"] = None
        out["runtime_data_valid_error"] = repr(e)
    axes = []
    for i in range(2):
        try:
            ax = bs.get_axis_parameter(i)
            axes.append({"index": i,
                         "display_name": str(_get(ax, ["display_name"])),
                         "min": float(_get(ax, ["min"])), "max": float(_get(ax, ["max"])),
                         "grid_num": int(_get(ax, ["grid_num"])),
                         "snap_to_grid": bool(_get(ax, ["snap_to_grid"])),
                         "wrap_input": bool(_get(ax, ["wrap_input"]))})
        except Exception as e:
            axes.append({"index": i, "error": repr(e)})
    out["axes"] = axes
    samples = []
    n = out.get("num_samples") or 0
    for i in range(n):
        try:
            smp = bs.get_sample(i)
            anim = _get(smp, ["animation"])
            val = _get(smp, ["sample_value"])
            vx = float(_get(val, ["x"], 0.0)) if val is not None else 0.0
            vy = float(_get(val, ["y"], 0.0)) if val is not None else 0.0
            vz = float(_get(val, ["z"], 0.0)) if val is not None else 0.0
            samples.append({
                "index": i,
                "animation": _path_name(anim),
                "animation_pkg": _pkg_root(_path_name(anim)) if anim is not None else None,
                "dir": round(vx, 4), "speed": round(vy, 4), "z": round(vz, 4),
                "rate_scale": round(float(_get(smp, ["rate_scale"], 1.0)), 5),
                "mirror": bool(_get(smp, ["mirror"], False)),
                "single_frame": bool(_get(smp, ["use_single_frame_for_blending"], False)),
                "frame_index_to_sample": int(_get(smp, ["frame_index_to_sample"], 0)),
            })
        except Exception as e:
            samples.append({"index": i, "error": repr(e)})
    out["samples"] = samples
    out["idle_indices"] = [s["index"] for s in samples if "error" not in s and abs(float(s.get("speed", 9.0))) <= 0.01]
    out["idle_animations"] = [s.get("animation") for s in samples if s["index"] in out["idle_indices"]]
    out["non_idle_indices"] = [s["index"] for s in samples if s["index"] not in out["idle_indices"]]
    return out


def _read_abp(abp):
    out = {"path": _path_name(abp), "class": _class_name(abp), "sequence_players": []}
    lib = _anim_lib()
    for cls_name, key in (("AnimGraphNode_SequencePlayer", "sequence_players"),
                          ("AnimGraphNode_ControlRig", "controlrig_nodes"),
                          ("AnimGraphNode_BlendSpacePlayer", "blendspace_nodes")):
        cls = getattr(unreal, cls_name, None)
        nodes = []
        if cls is not None and lib is not None:
            try:
                got = lib.get_nodes_of_class(abp, cls) or []
                for i, n in enumerate(got):
                    st = n.get_editor_property("node")
                    rec = {"index": i, "node_name": _path_name(n)}
                    if cls_name == "AnimGraphNode_SequencePlayer":
                        seq = st.get_editor_property("sequence")
                        rec["sequence"] = _path_name(seq)
                        rec["sequence_pkg"] = _pkg_root(_path_name(seq)) if seq is not None else None
                        rec["role"] = _seq_role(rec["sequence"])
                    elif cls_name == "AnimGraphNode_BlendSpacePlayer":
                        b = _get(st, ["blend_space"])
                        rec["blend_space"] = _path_name(b)
                        rec["blend_space_pkg"] = _pkg_root(_path_name(b)) if b is not None else None
                    else:
                        try:
                            rec["alpha"] = float(_get(st, ["alpha"], 0.0))
                        except Exception:
                            rec["alpha"] = str(_get(st, ["alpha"]))
                    nodes.append(rec)
            except Exception as e:
                out[key + "_error"] = repr(e)
        out[key] = nodes
    out["idle_nodes"] = [n for n in out.get("sequence_players", []) if n.get("role") == "idle"]
    out["role_counts"] = {}
    for n in out.get("sequence_players", []):
        r = n.get("role", "?")
        out["role_counts"][r] = out["role_counts"].get(r, 0) + 1
    return out


def _snapshot(abp, bs):
    return {
        "bs": _read_bs(bs),
        "abp": _read_abp(abp),
        "files": {"bs": _file_info(BS_PKG), "abp": _file_info(ABP_PKG)},
    }


# --------------------------------------------------------------------------- preflight
def _preflight(errors, warnings):
    checks = {}
    if unreal is None:
        errors.append("unreal module unavailable; run inside the resident UE editor via official MCP")
        return checks, None, None, None
    if _anim_lib() is None:
        errors.append("AnimationLibrary/AnimationBlueprintLibrary unavailable")
    if _bp_lib() is None or not hasattr(_bp_lib(), "compile_blueprint"):
        errors.append("BlueprintEditorLibrary.compile_blueprint unavailable")
    if not hasattr(unreal, "BlendSpaceScriptingLibrary"):
        errors.append("BlendSpaceScriptingLibrary unavailable")
    _refresh([GAIT_DIR, "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed"])
    for pkg, label in ((ABP_PKG, "abp"), (BS_PKG, "bs"), (NATIVE_IDLE_PKG, "native_idle"), (MT_IDLE_PKG, "mt_idle")):
        ex = _asset_exists(pkg)
        checks[label + "_exists"] = ex
        if not ex and label in ("abp", "bs", "native_idle"):
            errors.append("missing required asset: %s" % pkg)
    if errors:
        return checks, None, None, None
    abp = _load_asset(ABP_PKG)
    bs = _load_asset(BS_PKG)
    native = _load_asset(NATIVE_IDLE_PKG)
    if _class_name(abp) != "AnimBlueprint":
        errors.append("ABP_GuardGaitSource is not AnimBlueprint: %r" % _class_name(abp))
    if _class_name(bs) != "BlendSpace":
        errors.append("BS_GuardGaitStand is not BlendSpace: %r" % _class_name(bs))
    if _class_name(native) != "AnimSequence":
        errors.append("MM_Idle is not AnimSequence: %r" % _class_name(native))
    if native is not None and _class_name(native) == "AnimSequence":
        try:
            sk = native.get_skeleton()
            checks["native_idle_skeleton"] = _path_name(sk)
            if EXPECTED_NATIVE_SKELETON not in (_path_name(sk) or ""):
                errors.append("MM_Idle skeleton is not SK_Mannequin: %r" % checks["native_idle_skeleton"])
        except Exception as e:
            warnings.append("could not read MM_Idle skeleton: %r" % (e,))
        try:
            checks["native_idle_length_sec"] = round(float(native.get_play_length()), 4)
        except Exception:
            pass
    pie = _pie_world_present()
    checks["pie_world_present"] = pie
    if pie is True and MODE in ("apply", "rollback"):
        errors.append("PIE world is active in the resident editor; exit PIE before applying/rolling back assets")
    return checks, abp, bs, native


# --------------------------------------------------------------------------- mutation helpers
def _bs_controller(bs):
    ctrl = None
    try:
        if hasattr(bs, "get_controller"):
            ctrl = bs.get_controller()
    except Exception:
        ctrl = None
    if ctrl is None:
        try:
            ctrl = unreal.BlendSpaceScriptingLibrary.get_controller(bs)
        except Exception as e:
            raise RuntimeError("get BlendSpaceController failed: %r" % (e,))
    if ctrl is None:
        raise RuntimeError("BlendSpaceController is None")
    return ctrl


def _replace_bs_sample(ctrl, idx, anim):
    last = None
    calls = (
        lambda: ctrl.replace_sample_animation(int(idx), anim, False, False),
        lambda: ctrl.replace_sample_animation(int(idx), anim),
        lambda: ctrl.replace_sample_animation(sample_index=int(idx), animation=anim),
    )
    for fn in calls:
        try:
            return bool(fn())
        except TypeError as e:
            last = e
            continue
    if last is not None:
        raise RuntimeError("replace_sample_animation failed idx=%d: %r" % (idx, last))
    return False


def _set_abp_idle_sequence(abp, target_asset, errors):
    lib = _anim_lib()
    cls = getattr(unreal, "AnimGraphNode_SequencePlayer", None)
    nodes = lib.get_nodes_of_class(abp, cls) or []
    matches = []
    for n in nodes:
        st = n.get_editor_property("node")
        seq = st.get_editor_property("sequence")
        if _seq_role(_path_name(seq)) == "idle":
            matches.append((n, st, seq))
    if len(matches) != 1:
        errors.append("expected exactly 1 idle SequencePlayer node, found %d" % len(matches))
        return None, None
    n, st, old_seq = matches[0]
    old_path = _path_name(old_seq)
    target_pkg = _pkg_root(_path_name(target_asset)) if target_asset is not None else ""
    if not target_pkg:
        errors.append("target idle asset is None/invalid; cannot set ABP idle SequencePlayer")
        return old_path, old_path
    if _norm(_pkg_root(old_path)) != _norm(target_pkg):
        st.set_editor_property("sequence", target_asset)
        n.set_editor_property("node", st)
    return old_path, _path_name(n.get_editor_property("node").get_editor_property("sequence"))


def _compare_bs_structure(before, after):
    diffs = []
    for k in ("num_samples", "sample_index_with_markers", "marker_based_sync", "loop", "runtime_data_valid", "axes"):
        if before.get(k) != after.get(k):
            diffs.append("bs.%s changed: %r -> %r" % (k, before.get(k), after.get(k)))
    b_s = before.get("samples") or []
    a_s = after.get("samples") or []
    if len(b_s) != len(a_s):
        diffs.append("bs.sample count changed: %d -> %d" % (len(b_s), len(a_s)))
        return diffs
    for b, a in zip(b_s, a_s):
        for k in ("dir", "speed", "z", "rate_scale", "mirror", "single_frame", "frame_index_to_sample", "index"):
            if b.get(k) != a.get(k):
                diffs.append("bs.sample[%s].%s changed: %r -> %r" % (b.get("index"), k, b.get(k), a.get(k)))
        if b.get("index") not in before.get("idle_indices", []):
            if _norm(b.get("animation_pkg")) != _norm(a.get("animation_pkg")):
                diffs.append("bs.non-idle sample[%s] animation changed: %s -> %s" % (b.get("index"), b.get("animation_pkg"), a.get("animation_pkg")))
    return diffs


def _compare_abp_expected(before, after):
    diffs = []
    bmap = {n["role"]: n.get("sequence_pkg") for n in before.get("sequence_players", []) if n.get("role") != "other"}
    amap = {n["role"]: n.get("sequence_pkg") for n in after.get("sequence_players", []) if n.get("role") != "other"}
    if bmap.get("jump") != amap.get("jump"):
        diffs.append("abp.jump changed: %r -> %r" % (bmap.get("jump"), amap.get("jump")))
    if bmap.get("land") != amap.get("land"):
        diffs.append("abp.land changed: %r -> %r" % (bmap.get("land"), amap.get("land")))
    if bmap.get("fall") != amap.get("fall"):
        diffs.append("abp.fall changed: %r -> %r" % (bmap.get("fall"), amap.get("fall")))
    if len(before.get("controlrig_nodes") or []) != len(after.get("controlrig_nodes") or []):
        diffs.append("abp.controlrig_nodes count changed")
    elif (before.get("controlrig_nodes") or []) and (after.get("controlrig_nodes") or []):
        if before["controlrig_nodes"][0].get("alpha") != after["controlrig_nodes"][0].get("alpha"):
            diffs.append("abp.controlrig alpha changed: %r -> %r" % (before["controlrig_nodes"][0].get("alpha"), after["controlrig_nodes"][0].get("alpha")))
    if (before.get("blendspace_nodes") or []) or (after.get("blendspace_nodes") or []):
        b_bs = [n.get("blend_space_pkg") for n in before.get("blendspace_nodes") or []]
        a_bs = [n.get("blend_space_pkg") for n in after.get("blendspace_nodes") or []]
        if b_bs != a_bs:
            diffs.append("abp.blendspace node changed: %r -> %r" % (b_bs, a_bs))
    return diffs


def _verify_after(after, before_bs=None):
    errs = []
    bs = after["bs"]
    abp = after["abp"]
    exp_n = before_bs.get("num_samples") if before_bs else EXPECTED_BS_SAMPLES
    exp_marker = before_bs.get("sample_index_with_markers") if before_bs else EXPECTED_MARKER_INDEX
    exp_idle = len(before_bs.get("idle_indices", [])) if before_bs else EXPECTED_IDLE_SAMPLES
    if bs.get("num_samples") != exp_n:
        errs.append("BS sample count %r != expected %r" % (bs.get("num_samples"), exp_n))
    if bs.get("sample_index_with_markers") != exp_marker:
        errs.append("BS marker index %r != expected %r" % (bs.get("sample_index_with_markers"), exp_marker))
    if len(bs.get("idle_indices", [])) != exp_idle or exp_idle < 1:
        errs.append("BS idle sample count %d != expected %d" % (len(bs.get("idle_indices", [])), exp_idle))
    for s in bs.get("samples", []):
        if s.get("index") in bs.get("idle_indices", []):
            if _norm(s.get("animation_pkg")) != _norm(NATIVE_IDLE_PKG):
                errs.append("BS idle sample[%s] is %r, expected native MM_Idle" % (s.get("index"), s.get("animation")))
    if bs.get("runtime_data_valid") is not True:
        errs.append("BS runtime_data_valid=%r" % (bs.get("runtime_data_valid"),))
    idle_nodes = abp.get("idle_nodes") or []
    if len(idle_nodes) != 1:
        errs.append("ABP idle sequence player count %d != 1" % len(idle_nodes))
    elif _norm(idle_nodes[0].get("sequence_pkg")) != _norm(NATIVE_IDLE_PKG):
        errs.append("ABP idle sequence player is %r, expected native MM_Idle" % (idle_nodes[0].get("sequence")))
    # Expected preserved nodes
    roles = {(n.get("role"), _norm(n.get("sequence_pkg"))) for n in abp.get("sequence_players", [])}
    for must in (("/unarmed/jump/mm_jump", "jump"), ("/unarmed/jump/mm_land", "land")):
        if not any(r == must[1] and p.endswith(must[0]) for r, p in roles):
            errs.append("ABP expected native %s player missing" % must[1])
    return errs


# --------------------------------------------------------------------------- modes
def _run_probe():
    errors, warnings, checks = [], [], {}
    checks, abp, bs, native = _preflight(errors, warnings)
    RESULT.update({"mode": "probe", "run_id": RUN_ID, "utc": _utc(), "ok": False, "errors": errors,
                   "warnings": warnings, "checks": checks, "offline_only": False})
    if errors:
        RESULT["ok"] = False
        return RESULT
    before = _snapshot(abp, bs)
    RESULT["snapshot"] = before
    RESULT["would_change"] = {
        "bs_idle_samples_not_native": [s["index"] for s in before["bs"]["samples"]
                                        if s["index"] in before["bs"]["idle_indices"]
                                        and _norm(s.get("animation_pkg")) != _norm(NATIVE_IDLE_PKG)],
        "abp_idle_player_not_native": [n.get("sequence") for n in before["abp"].get("idle_nodes", [])
                                        if _norm(n.get("sequence_pkg")) != _norm(NATIVE_IDLE_PKG)],
    }
    RESULT["ok"] = len(errors) == 0
    return RESULT


def _restore_in_memory(after_snapshot, before_snapshot, errors):
    """Best-effort restore of unsaved in-memory edits back to the before snapshot."""
    try:
        bs = _load_asset(BS_PKG)
        ctrl = _bs_controller(bs)
        before_s = {s["index"]: s for s in before_snapshot["bs"]["samples"]}
        current = _read_bs(bs)
        for s in current.get("samples", []):
            if s["index"] in before_snapshot["bs"]["idle_indices"]:
                old_pkg = before_s[s["index"]].get("animation_pkg")
                if _norm(s.get("animation_pkg")) != _norm(old_pkg) and old_pkg:
                    old_anim = _load_asset(old_pkg)
                    ok = _replace_bs_sample(ctrl, s["index"], old_anim)
                    if not ok:
                        errors.append("restore_bs_sample[%d] returned false" % s["index"])
    except Exception as e:
        errors.append("restore BS in memory failed: %r" % (e,))
    try:
        abp = _load_asset(ABP_PKG)
        old_idle = None
        for n in before_snapshot["abp"].get("idle_nodes", []):
            old_idle = n.get("sequence")
            break
        if old_idle:
            old_asset = _load_asset(old_idle)
            _, now = _set_abp_idle_sequence(abp, old_asset, errors)
            if _norm(_pkg_root(now)) != _norm(_pkg_root(old_idle)):
                errors.append("restore ABP idle node failed: %r" % (now,))
        okc = bool(_bp_lib().compile_blueprint(abp))
        if not okc:
            errors.append("restore compile_blueprint returned False")
    except Exception as e:
        errors.append("restore ABP in memory failed: %r" % (e,))


def _run_apply():
    errors, warnings = [], []
    checks, abp, bs, native = _preflight(errors, warnings)
    RESULT.update({"mode": "apply", "run_id": RUN_ID, "utc": _utc(), "ok": False, "errors": errors,
                   "warnings": warnings, "checks": checks})
    if errors:
        return RESULT
    before = _snapshot(abp, bs)
    RESULT["before"] = before
    idle_indices = list(before["bs"]["idle_indices"])
    if not idle_indices:
        errors.append("no zero-speed samples found in BS_GuardGaitStand")
        return RESULT
    needs_bs = any(_norm(s.get("animation_pkg")) != _norm(NATIVE_IDLE_PKG)
                   for s in before["bs"]["samples"] if s["index"] in idle_indices)
    idle_nodes = before["abp"].get("idle_nodes") or []
    if len(idle_nodes) != 1:
        errors.append("expected exactly 1 idle SequencePlayer node in ABP, found %d" % len(idle_nodes))
        return RESULT
    needs_abp = _norm(idle_nodes[0].get("sequence_pkg")) != _norm(NATIVE_IDLE_PKG)
    RESULT["needs_change"] = {"bs": needs_bs, "abp": needs_abp}
    if not needs_bs and not needs_abp:
        after = before
        errs = _verify_after(after)
        RESULT.update({"ok": len(errs) == 0, "errors": errs, "already_applied": True, "after": after,
                       "changed": {"bs": False, "abp": False}})
        _write_json(REPORTS / ("idle_rescue_apply_%s.json" % RUN_ID), RESULT)
        _log("already applied; no-op ok=%s" % RESULT["ok"])
        return RESULT

    ledger_path = RUNS / RUN_ID / "ledger.json"
    after = None
    try:
        ctrl = _bs_controller(bs)
        replaced = []
        if needs_bs:
            for idx in idle_indices:
                cur = [s for s in before["bs"]["samples"] if s["index"] == idx][0]
                if _norm(cur.get("animation_pkg")) == _norm(NATIVE_IDLE_PKG):
                    continue
                ok = _replace_bs_sample(ctrl, idx, native)
                if not ok:
                    raise RuntimeError("replace_sample_animation[%d] returned False" % idx)
                replaced.append({"index": idx, "from": cur.get("animation"), "to": _path_name(native)})
            after_bs_mem = _read_bs(bs)
            for s in after_bs_mem["samples"]:
                if s["index"] in idle_indices and _norm(s.get("animation_pkg")) != _norm(NATIVE_IDLE_PKG):
                    raise RuntimeError("BS readback after replace: sample[%d]=%r" % (s["index"], s.get("animation")))
        if needs_abp:
            abp_fresh = _load_asset(ABP_PKG)
            old_path, new_path = _set_abp_idle_sequence(abp_fresh, native, errors)
            if errors or _norm(_pkg_root(new_path)) != _norm(NATIVE_IDLE_PKG):
                raise RuntimeError("ABP idle sequence set failed: old=%r new=%r errors=%r" % (old_path, new_path, errors))
        # compile before any save
        if needs_abp:
            okc = bool(_bp_lib().compile_blueprint(abp_fresh))
            if not okc:
                raise RuntimeError("compile_blueprint(ABP_GuardGaitSource) returned False")
        # save changed assets (BS then ABP)
        if needs_bs:
            if not _save_loaded(bs):
                raise RuntimeError("save BS_GuardGaitStand returned False")
        if needs_abp:
            if not _save_loaded(abp_fresh):
                raise RuntimeError("save ABP_GuardGaitSource returned False")
    except Exception as e:
        errors.append("apply failed: %r" % (e,))
        _restore_in_memory(None, before, errors)
        RESULT.update({"ok": False, "errors": errors, "traceback": traceback.format_exc(), "after": None})
        _write_json(REPORTS / ("idle_rescue_apply_%s.json" % RUN_ID), RESULT)
        _write_json(ledger_path, {"schema": 1, "run_id": RUN_ID, "utc": _utc(), "status": "failed_restored",
                                  "before": before, "after": None, "errors": errors})
        return RESULT

    _refresh([GAIT_DIR])
    abp2 = _load_asset(ABP_PKG)
    bs2 = _load_asset(BS_PKG)
    after = _snapshot(abp2, bs2)
    errs = _verify_after(after, before["bs"])
    errs.extend(_compare_bs_structure(before["bs"], after["bs"]))
    abp_expected_before = dict(before["abp"])
    # expected idle becomes native; other players must be unchanged
    abp_errs = _compare_abp_expected(abp_expected_before, after["abp"])
    errs.extend(abp_errs)
    files = after["files"]
    for label, pkg in (("bs", BS_PKG), ("abp", ABP_PKG)):
        if needs_bs and label == "bs" and files["bs"].get("sha256") == before["files"]["bs"].get("sha256"):
            errs.append("BS file sha256 unchanged after save")
        if needs_abp and label == "abp" and files["abp"].get("sha256") == before["files"]["abp"].get("sha256"):
            errs.append("ABP file sha256 unchanged after save")
        if not files[label].get("exists"):
            errs.append("%s asset file missing after save" % label)
    RESULT.update({
        "ok": len(errs) == 0,
        "errors": errors + errs,
        "after": after,
        "changed": {"bs": needs_bs, "abp": needs_abp},
        "applied_changes": {"bs_idle_samples": idle_indices if needs_bs else [],
                            "abp_idle_player": {"from": idle_nodes[0].get("sequence"), "to": _path_name(native)} if needs_abp else None},
        "already_applied": False,
    })
    ledger = {
        "schema": 1, "run_id": RUN_ID, "utc": _utc(), "status": "applied" if RESULT["ok"] else "applied_with_errors",
        "before": before, "after": after,
        "applied_changes": RESULT["applied_changes"],
        "errors": RESULT["errors"],
        "rollback_hint": "run_ue_idle_rescue.py --mode rollback --run-id %s" % RUN_ID,
    }
    _write_json(ledger_path, ledger)
    _write_json(REPORTS / ("idle_rescue_apply_%s.json" % RUN_ID), RESULT)
    _log("apply ok=%s errors=%d run_id=%s" % (RESULT["ok"], len(RESULT["errors"]), RUN_ID))
    return RESULT


def _run_rollback():
    errors, warnings = [], []
    run_id = G.get("IDLE_RESCUE_ROLLBACK_RUN_ID") or RUN_ID
    ledger_path = RUNS / run_id / "ledger.json"
    RESULT.update({"mode": "rollback", "run_id": run_id, "utc": _utc(), "ok": False, "errors": errors, "warnings": warnings})
    if not ledger_path.exists():
        errors.append("ledger not found: %s" % ledger_path)
        return RESULT
    ledger = _load_json(ledger_path, {}) or {}
    before = ledger.get("before")
    after_recorded = ledger.get("after")
    if not before or not after_recorded:
        errors.append("ledger missing before/after snapshot (apply did not complete)")
        return RESULT
    checks, abp, bs, native = _preflight(errors, warnings)
    RESULT["checks"] = checks
    if errors:
        return RESULT
    current_files = {"bs": _file_info(BS_PKG), "abp": _file_info(ABP_PKG)}
    RESULT["current_files_before_rollback"] = current_files
    if not FORCE_ROLLBACK:
        for label in ("bs", "abp"):
            cur = current_files[label].get("sha256")
            rec = (after_recorded.get("files") or {}).get(label, {}).get("sha256")
            if cur != rec:
                errors.append("concurrent modification: %s sha256 %s != ledger after %s; refusing rollback (set IDLE_RESCUE_FORCE_ROLLBACK=1 to override)" % (label, cur, rec))
    if errors:
        return RESULT
    try:
        ctrl = _bs_controller(bs)
        before_s = {s["index"]: s for s in before["bs"]["samples"]}
        for idx in before["bs"]["idle_indices"]:
            old_pkg = before_s[idx].get("animation_pkg")
            if not old_pkg:
                raise RuntimeError("before snapshot idle sample[%d] animation missing" % idx)
            cur = bs.get_sample(idx)
            cur_path = _path_name(_get(cur, ["animation"]))
            if _norm(_pkg_root(cur_path)) != _norm(old_pkg):
                old_anim = _load_asset(old_pkg)
                if old_anim is None:
                    raise RuntimeError("could not load before idle animation: %s" % old_pkg)
                ok = _replace_bs_sample(ctrl, idx, old_anim)
                if not ok:
                    raise RuntimeError("rollback replace_sample_animation[%d] returned False" % idx)
        old_abp_idle = None
        for n in before["abp"].get("idle_nodes", []):
            old_abp_idle = n.get("sequence")
            break
        abp_fresh = _load_asset(ABP_PKG)
        if old_abp_idle:
            old_idle_asset = _load_asset(old_abp_idle)
            _, now = _set_abp_idle_sequence(abp_fresh, old_idle_asset, errors)
            if errors or _norm(_pkg_root(now)) != _norm(_pkg_root(old_abp_idle)):
                raise RuntimeError("ABP rollback sequence failed: now=%r expected=%r errors=%r" % (now, old_abp_idle, errors))
        okc = bool(_bp_lib().compile_blueprint(abp_fresh))
        if not okc:
            raise RuntimeError("rollback compile_blueprint returned False")
        if not _save_loaded(bs):
            raise RuntimeError("rollback save BS returned False")
        if not _save_loaded(abp_fresh):
            raise RuntimeError("rollback save ABP returned False")
    except Exception as e:
        errors.append("rollback failed: %r" % (e,))
        _restore_in_memory(None, after_recorded, errors)
        RESULT.update({"ok": False, "errors": errors, "traceback": traceback.format_exc()})
        _write_json(REPORTS / ("idle_rescue_rollback_%s.json" % run_id), RESULT)
        return RESULT
    _refresh([GAIT_DIR])
    after = _snapshot(_load_asset(ABP_PKG), _load_asset(BS_PKG))
    errs = []
    # readback must match the before snapshot (animations/roles/values), ignoring file hash/mtime
    if after["bs"].get("num_samples") != before["bs"].get("num_samples"):
        errs.append("rollback BS sample count mismatch")
    if after["bs"].get("sample_index_with_markers") != before["bs"].get("sample_index_with_markers"):
        errs.append("rollback BS marker index mismatch")
    b_by_idx = {s["index"]: s for s in before["bs"]["samples"]}
    for s in after["bs"]["samples"]:
        b = b_by_idx.get(s["index"], {})
        if _norm(s.get("animation_pkg")) != _norm(b.get("animation_pkg")) or s.get("dir") != b.get("dir") or s.get("speed") != b.get("speed"):
            errs.append("rollback BS sample[%s] mismatch: %r vs before %r" % (s.get("index"), s.get("animation"), b.get("animation")))
    for n in after["abp"].get("sequence_players", []):
        if n.get("role") != "other":
            bn = [x for x in before["abp"].get("sequence_players", []) if x.get("role") != "other"]
            if _norm(n.get("sequence_pkg")) not in {_norm(x.get("sequence_pkg")) for x in bn}:
                errs.append("rollback ABP role %s has unexpected sequence %r" % (n.get("role"), n.get("sequence")))
    RESULT.update({"ok": len(errs) == 0, "errors": errors + errs, "after": after,
                   "restored_from": str(ledger_path)})
    _write_json(REPORTS / ("idle_rescue_rollback_%s.json" % run_id), RESULT)
    _write_json(RUNS / run_id / "rollback_report.json", RESULT)
    _log("rollback ok=%s errors=%d run_id=%s" % (RESULT["ok"], len(RESULT["errors"]), run_id))
    return RESULT


def _main():
    try:
        if MODE == "probe":
            _run_probe()
        elif MODE == "apply":
            _run_apply()
        elif MODE == "rollback":
            _run_rollback()
        else:
            RESULT.update({"mode": MODE, "ok": False, "errors": ["unknown mode: %s (expected probe|apply|rollback)" % MODE]})
    except Exception as e:
        RESULT.update({"mode": MODE, "run_id": RUN_ID, "utc": _utc(), "ok": False,
                       "errors": (RESULT.get("errors") or []) + ["fatal: %r" % (e,)],
                       "traceback": traceback.format_exc()})
        _log("fatal %r" % (e,))
    try:
        _write_json(REPORTS / ("idle_rescue_%s_%s.json" % (MODE, RUN_ID)), RESULT)
    except Exception:
        pass
    return RESULT


_main()
