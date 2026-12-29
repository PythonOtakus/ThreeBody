#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only GaitStudio asset readback via official resident-editor MCP.

Loads (never saves) /Game/Guard/GaitStudio/ABP_GuardGaitSource and
BS_GuardGaitStand, plus native MM_Idle/MT idle metadata, and records a strict
machine-readable snapshot for before/after comparison. Host-side SHA-256 of the
relevant files is included. Only uses Tools/ResidentReview/resident_mcp.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys
import time

REPO = pathlib.Path(r"E:/Projects/ThreeBody")
sys.path.insert(0, str(REPO / "Tools" / "ResidentReview"))
import resident_mcp as rm  # noqa: E402

EDITOR_CODE = r'''
import unreal, json
ABP_PKG = "/Game/Guard/GaitStudio/ABP_GuardGaitSource"
BS_PKG = "/Game/Guard/GaitStudio/BS_GuardGaitStand"
NATIVE_IDLE_PKG = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle"
MT_IDLE_PKG = "/Game/Guard/MotionTransfer/Anims/MT_LookAtPOI_test_relaxed_idle_loop"

def pn(o):
    if o is None:
        return None
    try:
        return str(o.get_path_name())
    except Exception:
        try:
            return str(o.get_name())
        except Exception:
            return None

def pkg(p):
    p = (p or "").strip()
    leaf = p.rsplit("/", 1)[-1]
    return p.split(".", 1)[0] if "." in leaf else p

def cn(o):
    try:
        return str(o.get_class().get_name())
    except Exception:
        return None

def get(o, names, default=None):
    if o is None:
        return default
    for n in names:
        try:
            return o.get_editor_property(n)
        except Exception:
            pass
        try:
            return getattr(o, n)
        except Exception:
            pass
    return default

def s(v):
    try:
        if isinstance(v, (bool, int, float, str)) or v is None:
            return v
        return str(v)
    except Exception:
        return None

def load_asset(p):
    for fn in (lambda: unreal.load_asset(p + "." + p.rsplit("/", 1)[-1]),
               lambda: unreal.load_asset(p),
               lambda: unreal.EditorAssetLibrary.load_asset(p + "." + p.rsplit("/", 1)[-1]),
               lambda: unreal.EditorAssetLibrary.load_asset(p)):
        try:
            a = fn()
            if a is not None:
                return a
        except Exception:
            pass
    return None

lib = getattr(unreal, "AnimationLibrary", None) or getattr(unreal, "AnimationBlueprintLibrary", None)
bp_lib = getattr(unreal, "BlueprintEditorLibrary", None)
out = {"utc": __import__("time").strftime("%Y-%m-%dT%H:%M:%SZ"), "unreal_api": {}}
for attr in ("AnimationLibrary", "AnimationBlueprintLibrary", "BlueprintEditorLibrary", "AnimGraphNode_SequencePlayer", "AnimGraphNode_ControlRig", "AnimGraphNode_BlendSpacePlayer", "BlendSpaceScriptingLibrary"):
    out["unreal_api"][attr] = hasattr(unreal, attr)
out["exists"] = {}
for k, p in (("abp", ABP_PKG), ("bs", BS_PKG), ("native_idle", NATIVE_IDLE_PKG), ("mt_idle", MT_IDLE_PKG)):
    try:
        out["exists"][k] = bool(unreal.EditorAssetLibrary.does_asset_exist(p) or unreal.EditorAssetLibrary.does_asset_exist(p + "." + p.rsplit("/", 1)[-1]))
    except Exception as e:
        out["exists"][k] = "ERR:" + repr(e)

# ---- ABP
abp = load_asset(ABP_PKG)
out["abp"] = {"path": pn(abp), "class": cn(abp), "sequence_players": [], "controlrig_nodes": [], "blendspace_nodes": []}
if abp is not None and lib is not None:
    for cls_name, key in (("AnimGraphNode_SequencePlayer", "sequence_players"),
                          ("AnimGraphNode_ControlRig", "controlrig_nodes"),
                          ("AnimGraphNode_BlendSpacePlayer", "blendspace_nodes")):
        cls = getattr(unreal, cls_name, None)
        if cls is None:
            continue
        try:
            nodes = lib.get_nodes_of_class(abp, cls) or []
        except Exception as e:
            out["abp"][key + "_error"] = repr(e)
            nodes = []
        for i, n in enumerate(nodes):
            rec = {"index": i, "node_name": pn(n), "node_class": cn(n)}
            try:
                st = n.get_editor_property("node")
            except Exception as e:
                rec["node_struct_error"] = repr(e)
                st = None
            try:
                rec["node_struct_class"] = cn(st)
            except Exception:
                pass
            if cls_name == "AnimGraphNode_SequencePlayer":
                seq = get(st, ["sequence"])
                rec["sequence"] = pn(seq)
                rec["sequence_pkg"] = pkg(pn(seq)) if seq is not None else None
                rec["sequence_class"] = cn(seq)
                for prop in ("play_rate", "start_position", "b_loop_animation", "loop_count"):
                    try:
                        rec[prop] = s(st.get_editor_property(prop))
                    except Exception:
                        pass
            elif cls_name == "AnimGraphNode_BlendSpacePlayer":
                bs_ref = get(st, ["blend_space"])
                rec["blend_space"] = pn(bs_ref)
                rec["blend_space_pkg"] = pkg(pn(bs_ref)) if bs_ref is not None else None
                rec["blend_space_class"] = cn(bs_ref)
                for prop in ("play_rate", "start_position", "b_loop_animation", "x", "y"):
                    try:
                        rec[prop] = s(st.get_editor_property(prop))
                    except Exception:
                        pass
            else:
                for prop in ("alpha", "alpha_input_type", "b_alpha_bool_enabled", "control_rig_asset_reference", "control_rig_class", "b_apply_override_setting", "override_settings"):
                    try:
                        rec[prop] = s(st.get_editor_property(prop))
                    except Exception:
                        pass
                pins = []
                if bp_lib is not None:
                    try:
                        for pin in bp_lib.list_all_pins(n) or []:
                            try:
                                pins.append({"name": str(pin.get_pin_name()), "value": str(pin.get_pin_value())})
                            except Exception:
                                pass
                    except Exception as e:
                        rec["pins_error"] = repr(e)
                rec["pins"] = pins
            out["abp"][key].append(rec)

# ---- BlendSpace
bs = load_asset(BS_PKG)
out["bs"] = {"path": pn(bs), "class": cn(bs)}
if bs is not None:
    for key, fn in (("num_samples", "get_num_samples"), ("sample_index_with_markers", "get_sample_index_with_markers")):
        try:
            out["bs"][key] = int(getattr(bs, fn)())
        except Exception as e:
            out["bs"][key] = None
            out["bs"][key + "_error"] = repr(e)
    for key, names in (("marker_based_sync", ["allow_marker_based_sync", "b_allow_marker_based_sync"]),
                       ("loop", ["loop", "b_loop"]),
                       ("runtime_ok_method", None)):
        if names is not None:
            out["bs"][key] = s(get(bs, names))
    try:
        out["bs"]["runtime_data_valid"] = bool(bs.is_runtime_data_valid_for_sample_count())
    except Exception as e:
        out["bs"]["runtime_data_valid"] = None
        out["bs"]["runtime_data_valid_error"] = repr(e)
    axes = []
    for i in range(2):
        try:
            ax = bs.get_axis_parameter(i)
            axes.append({
                "index": i,
                "display_name": s(get(ax, ["display_name"])),
                "min": s(get(ax, ["min"])),
                "max": s(get(ax, ["max"])),
                "grid_num": s(get(ax, ["grid_num"])),
                "snap_to_grid": s(get(ax, ["snap_to_grid"])),
                "wrap_input": s(get(ax, ["wrap_input"])),
            })
        except Exception as e:
            axes.append({"index": i, "error": repr(e)})
    out["bs"]["axes"] = axes
    samples = []
    for i in range(int(out["bs"].get("num_samples") or 0)):
        try:
            smp = bs.get_sample(i)
            anim = get(smp, ["animation"])
            val = get(smp, ["sample_value"])
            vx = float(get(val, ["x"], 0.0)) if val is not None else 0.0
            vy = float(get(val, ["y"], 0.0)) if val is not None else 0.0
            vz = float(get(val, ["z"], 0.0)) if val is not None else 0.0
            samples.append({
                "index": i,
                "animation": pn(anim),
                "animation_pkg": pkg(pn(anim)) if anim is not None else None,
                "dir": round(vx, 4), "speed": round(vy, 4), "z": round(vz, 4),
                "rate_scale": round(float(get(smp, ["rate_scale"], 1.0)), 6),
                "mirror": bool(get(smp, ["mirror"], False)),
                "single_frame": bool(get(smp, ["use_single_frame_for_blending"], False)),
                "frame_index_to_sample": int(get(smp, ["frame_index_to_sample"], 0)),
            })
        except Exception as e:
            samples.append({"index": i, "error": repr(e)})
    out["bs"]["samples"] = samples
    out["bs"]["idle_indices"] = [x["index"] for x in samples if "error" not in x and abs(float(x.get("speed", 9.0))) <= 0.01]
    out["bs"]["non_idle_indices"] = [x["index"] for x in samples if x["index"] not in out["bs"]["idle_indices"]]

# ---- source/reference anim metadata (read-only)
def anim_info(p):
    a = load_asset(p)
    rec = {"path": pn(a), "class": cn(a)}
    if a is not None:
        try:
            rec["skeleton"] = pn(a.get_skeleton())
        except Exception as e:
            rec["skeleton_error"] = repr(e)
        try:
            rec["play_length"] = round(float(a.get_play_length()), 4)
        except Exception as e:
            rec["play_length_error"] = repr(e)
        try:
            rec["has_root_motion"] = bool(a.has_root_motion()) if hasattr(a, "has_root_motion") else None
        except Exception:
            pass
    return rec
out["native_idle"] = anim_info(NATIVE_IDLE_PKG)
out["mt_idle"] = anim_info(MT_IDLE_PKG)
json.dumps(out, ensure_ascii=False)
'''


def sha256_file(path: pathlib.Path):
    if not path.exists():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def file_info(rel: str):
    p = REPO / rel
    if not p.exists():
        return {"rel": rel, "exists": False}
    st = p.stat()
    return {
        "rel": rel,
        "exists": True,
        "bytes": st.st_size,
        "sha256": sha256_file(p),
        "mtime": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(st.st_mtime)),
    }


def unwrap(v):
    if isinstance(v, dict) and set(v.keys()) == {"returnValue"}:
        v = v["returnValue"]
    if isinstance(v, str):
        s = v.strip()
        if s:
            try:
                return json.loads(s)
            except Exception:
                pass
    return v


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--expected-pid", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--url", default=rm.DEFAULT_URL)
    ap.add_argument("--timeout", type=float, default=120.0)
    args = ap.parse_args()
    out_path = pathlib.Path(args.out)
    if not out_path.is_absolute():
        out_path = REPO / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        client = rm.ResidentMcpClient(args.url, args.expected_pid, args.timeout).connect()
        pie = bool(client.is_pie_running())
        raw = client.execute_python(EDITOR_CODE)
        data = unwrap(raw)
        if not isinstance(data, dict):
            raise RuntimeError("bad readback result: %r" % (str(data)[:300],))
        data["host"] = {
            "editor_pid": args.expected_pid,
            "project": client.instance_meta.get("projectDirectory"),
            "engine": client.instance_meta.get("engineVersion"),
            "pie_running_at_readback": pie,
            "readback_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
            "files": {
                "abp": file_info("Content/Guard/GaitStudio/ABP_GuardGaitSource.uasset"),
                "bs": file_info("Content/Guard/GaitStudio/BS_GuardGaitStand.uasset"),
                "runtime_tuning": file_info("Saved/GaitStudio/runtime_tuning.json"),
                "native_idle": file_info("Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle.uasset"),
                "mt_idle": file_info("Content/Guard/MotionTransfer/Anims/MT_LookAtPOI_test_relaxed_idle_loop.uasset"),
            },
        }
        out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({
            "ok": True,
            "out": str(out_path),
            "pie_running": pie,
            "abp_idle": [n.get("sequence") for n in data.get("abp", {}).get("sequence_players", [])
                         if "lookatpoi" in (n.get("sequence") or "").lower() or (n.get("sequence_pkg") or "").lower().endswith("/unarmed/mm_idle")],
            "abp_seq_count": len(data.get("abp", {}).get("sequence_players", [])),
            "abp_controlrig_alpha": [n.get("alpha") for n in data.get("abp", {}).get("controlrig_nodes", [])],
            "bs_samples": data.get("bs", {}).get("num_samples"),
            "bs_idle_indices": data.get("bs", {}).get("idle_indices"),
            "bs_idle_anims": [data.get("bs", {}).get("samples", [])[i].get("animation_pkg") for i in data.get("bs", {}).get("idle_indices", [])],
            "files": {k: v.get("sha256") for k, v in data.get("host", {}).get("files", {}).items()},
        }, ensure_ascii=False, indent=1))
        return 0
    except Exception as e:
        out_path.write_text(json.dumps({"ok": False, "error": repr(e)}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("READBACK FAILED: %r" % (e,), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
