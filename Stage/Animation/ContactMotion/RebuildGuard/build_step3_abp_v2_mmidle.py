# -*- coding: utf-8 -*-
"""ContactMotion RebuildGuard copy of Saved/GaitStudio/Tools/build_step3_abp_v2.py.

Idle SequencePlayer is forced to native MM_Idle (never old MT_LookAtPOI_test_relaxed_idle_loop).
Reads RebuildGuard/asset_plan.MM_Idle.json; writes report only under Stage/Animation/ContactMotion/Runs/RebuildGuard.
Original Saved/GaitStudio scripts/assets are untouched unless the integration session explicitly runs this copy.
"""
import json
import pathlib
import sys
import traceback

sys.path.insert(0, r"E:/Projects/ThreeBody/Saved/GaitStudio/Tools")
import gait_asset_lib as lib
import unreal

REPO = pathlib.Path(r"E:/Projects/ThreeBody")
PLAN_PATH = REPO / "Stage/Animation/ContactMotion/RebuildGuard/asset_plan.MM_Idle.json"
OUT_DIR = REPO / "Stage/Animation/ContactMotion/Runs/RebuildGuard"
OUT_DIR.mkdir(parents=True, exist_ok=True)
plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
new_abp = plan["new_assets"]["anim_blueprint"]
new_abp_cls = plan["new_assets"]["anim_blueprint_class"]
template_abp = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed"
bs_new = plan["new_assets"]["blendspace"] + ".BS_GuardGaitStand"
idle_new = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle.MM_Idle"
fall_new = plan["clips"]["M_Relaxed_Jump_Loop_Fall"]["obj"]
report = {"kind": "build_step3_abp_v2_full_duplicate", "utc": lib.utc_iso(), "ok": False, "errors": [], "anim_blueprint": new_abp}
try:
    lib.refresh_registry([lib.GAIT_DIR, lib.ANIM_DIR, "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins"])
    lib.make_dir(lib.GAIT_DIR)
    # delete previous derived ABP (owned asset created this session)
    if lib.asset_exists(new_abp):
        dr = lib.delete_asset(new_abp)
        report["deleted_previous"] = dr
        if not dr.get("deleted"):
            raise RuntimeError("could not delete previous owned ABP: %r" % (dr,))
    if not lib.asset_exists(template_abp):
        raise RuntimeError("ABP_Unarmed template missing")
    new_bs = lib.load_asset(bs_new)
    new_idle = lib.load_asset(idle_new)
    new_fall = lib.load_asset(fall_new)
    if new_bs is None or new_idle is None or new_fall is None:
        raise RuntimeError("override assets missing")
    abp = lib.duplicate_asset(template_abp, new_abp)
    if abp is None or lib.class_name(abp) != "AnimBlueprint":
        raise RuntimeError("duplicate did not produce AnimBlueprint")
    abp = lib.load_asset(new_abp)
    anim_lib = lib.anim_lib()
    bp_lib = unreal.BlueprintEditorLibrary
    # 1) ControlRig Alpha -> 0 (struct + pin)
    cr_nodes = anim_lib.get_nodes_of_class(abp, unreal.AnimGraphNode_ControlRig) or []
    report["controlrig_nodes"] = len(cr_nodes)
    if len(cr_nodes) != 1:
        raise RuntimeError("expected 1 ControlRig node, found %d" % len(cr_nodes))
    cr = cr_nodes[0]
    cr_struct = cr.get_editor_property("node")
    report["controlrig_alpha_before"] = str(cr_struct.get_editor_property("alpha"))
    cr_struct.set_editor_property("alpha", 0.0)
    cr.set_editor_property("node", cr_struct)
    pin_changed = None
    for pin in bp_lib.list_all_pins(cr) or []:
        try:
            if str(pin.get_pin_name()) == "Alpha":
                report["controlrig_alpha_pin_before"] = str(pin.get_pin_value())
                pin_changed = bool(pin.set_pin_value("0.0"))
                report["controlrig_alpha_pin_after"] = str(pin.get_pin_value())
        except Exception:
            pass
    report["controlrig_alpha_pin_changed"] = pin_changed
    report["controlrig_alpha_after"] = str(cr.get_editor_property("node").get_editor_property("alpha"))
    # 2) BlendSpacePlayer -> BS_GuardGaitStand
    bs_nodes = anim_lib.get_nodes_of_class(abp, unreal.AnimGraphNode_BlendSpacePlayer) or []
    report["blendspace_nodes"] = len(bs_nodes)
    if len(bs_nodes) != 1:
        raise RuntimeError("expected 1 BlendSpacePlayer node, found %d" % len(bs_nodes))
    bs_node = bs_nodes[0]
    bs_struct = bs_node.get_editor_property("node")
    report["blendspace_before"] = str(bs_struct.get_editor_property("blend_space"))
    bs_struct.set_editor_property("blend_space", new_bs)
    bs_node.set_editor_property("node", bs_struct)
    report["blendspace_after"] = str(bs_node.get_editor_property("node").get_editor_property("blend_space"))
    # 3) SequencePlayers: MM_Idle -> new idle, MM_Fall_Loop -> new fall; keep MM_Jump / MM_Land
    seq_nodes = anim_lib.get_nodes_of_class(abp, unreal.AnimGraphNode_SequencePlayer) or []
    report["sequence_nodes"] = len(seq_nodes)
    seq_report = []
    for n in seq_nodes:
        st = n.get_editor_property("node")
        sq = st.get_editor_property("sequence")
        pn = sq.get_path_name() if sq else ""
        rec = {"before": pn}
        if "MM_Idle" in pn:
            st.set_editor_property("sequence", new_idle)
            n.set_editor_property("node", st)
            rec["action"] = "replaced_with_idle"
        elif "MM_Fall_Loop" in pn:
            st.set_editor_property("sequence", new_fall)
            n.set_editor_property("node", st)
            rec["action"] = "replaced_with_fall"
        else:
            rec["action"] = "kept_native"
        sq2 = n.get_editor_property("node").get_editor_property("sequence")
        rec["after"] = sq2.get_path_name() if sq2 else None
        seq_report.append(rec)
    report["sequence_players"] = seq_report
    if not any(r.get("action") == "replaced_with_idle" for r in seq_report):
        raise RuntimeError("MM_Idle sequence player not found/replaced")
    if not any(r.get("action") == "replaced_with_fall" for r in seq_report):
        raise RuntimeError("MM_Fall_Loop sequence player not found/replaced")
    # 4) compile + save
    compiled = bool(bp_lib.compile_blueprint(abp))
    report["compile_ok"] = compiled
    if not compiled:
        raise RuntimeError("compile_blueprint returned False")
    if not lib.save_loaded(abp):
        raise RuntimeError("save_loaded_asset returned False")
    lib.refresh_registry([lib.GAIT_DIR])
    reloaded = lib.load_asset(new_abp)
    gen_cls = lib.load_class(new_abp_cls)
    if reloaded is None or gen_cls is None:
        raise RuntimeError("reloaded ABP/class unavailable after save")
    report["generated_class"] = gen_cls.get_path_name()
    # readback after reload
    cr2 = (anim_lib.get_nodes_of_class(reloaded, unreal.AnimGraphNode_ControlRig) or [None])[0]
    bs2 = (anim_lib.get_nodes_of_class(reloaded, unreal.AnimGraphNode_BlendSpacePlayer) or [None])[0]
    seq2 = anim_lib.get_nodes_of_class(reloaded, unreal.AnimGraphNode_SequencePlayer) or []
    report["readback"] = {
        "controlrig_alpha": str(cr2.get_editor_property("node").get_editor_property("alpha")) if cr2 else None,
        "blendspace": str(bs2.get_editor_property("node").get_editor_property("blend_space")) if bs2 else None,
        "sequences": [str(n.get_editor_property("node").get_editor_property("sequence")) for n in seq2],
    }
    if abs(float(cr2.get_editor_property("node").get_editor_property("alpha"))) > 1e-6:
        raise RuntimeError("ControlRig alpha readback not zero")
    if "BS_GuardGaitStand" not in (report["readback"]["blendspace"] or ""):
        raise RuntimeError("BlendSpace readback mismatch")
    readback_seqs = [str(n.get_editor_property("node").get_editor_property("sequence")) for n in seq2]
    report["idle_mm_idle_ok"] = any("MM_Idle" in s for s in readback_seqs) and not any("LookAtPOI_test_relaxed_idle_loop" in s for s in readback_seqs)
    if not report["idle_mm_idle_ok"]:
        raise RuntimeError("idle anti-regression failed: %r" % (readback_seqs,))
    file_info = lib.file_info(new_abp)
    report["file"] = file_info
    # no Saved/GaitStudio ledger mutation in RebuildGuard copy; report goes under Stage/Animation/ContactMotion/Runs/RebuildGuard
    # log tail
    try:
        log_path = lib.REPO / "Saved/Logs/ThreeBody.log"
        tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-300:]
        report["log_tail"] = [ln for ln in tail if any(k in ln for k in ("ABP_GuardGaitSource", "GaitStudio", "Compiling Blueprint", "LogBlueprint", "Error", "error"))][-80:]
    except Exception as e:
        report["log_tail_error"] = repr(e)
    report["ok"] = True
    lib.log("step3v2mmidle ABP rebuilt %s compile=%s alpha=%s idle_mm_idle_ok=%s sha=%s" % (new_abp, compiled, report["readback"]["controlrig_alpha"], report["idle_mm_idle_ok"], file_info.get("sha256")))
except Exception as e:
    report["errors"].append("fatal: %r" % (e,))
    report["traceback"] = traceback.format_exc()
lib.write_json(OUT_DIR / "build_step3_abp_v2_mmidle.json", report)
lib.log("step3v2mmidle done ok=%s errors=%d" % (report["ok"], len(report["errors"])))
