#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline strict comparison of two readback snapshots from asset_readback.py.

Verifies the intended minimal mutation and preservation invariants without touching UE.
Exit code 0 only when all strict checks pass.
"""
from __future__ import annotations

import argparse
import json
import pathlib

NATIVE_IDLE_PKG = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle"
EXPECTED_IDLE_ANIM = NATIVE_IDLE_PKG + ".MM_Idle"


def norm(p):
    return str(p or "").strip().replace("\\", "/").lower()


def is_idle_role(rec):
    p = norm(rec.get("sequence"))
    return "lookatpoi_test_relaxed_idle_loop" in p or p.endswith("/unarmed/mm_idle") or "/unarmed/mm_idle." in p


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--expect-metadata-idle-clip", default="", help="optional expected assets.idle_clip value in after snapshot host? checked separately offline")
    args = ap.parse_args()
    b = json.loads(pathlib.Path(args.before).read_text(encoding="utf-8"))
    a = json.loads(pathlib.Path(args.after).read_text(encoding="utf-8"))
    checks = []

    def add(name, ok, detail=None):
        checks.append({"name": name, "pass": bool(ok), "detail": detail})

    # basic validity
    add("readback_class_valid", b.get("abp", {}).get("class") == "AnimBlueprint" and a.get("abp", {}).get("class") == "AnimBlueprint"
        and b.get("bs", {}).get("class") == "BlendSpace" and a.get("bs", {}).get("class") == "BlendSpace",
        {"abp_b": b.get("abp", {}).get("class"), "abp_a": a.get("abp", {}).get("class"), "bs_b": b.get("bs", {}).get("class"), "bs_a": a.get("bs", {}).get("class")})
    add("native_mm_idle_valid", a.get("native_idle", {}).get("class") == "AnimSequence"
        and "SK_Mannequin" in (a.get("native_idle", {}).get("skeleton") or ""), a.get("native_idle"))

    # files
    fb = (b.get("host") or {}).get("files") or {}
    fa = (a.get("host") or {}).get("files") or {}
    add("abp_file_sha_changed", fb.get("abp", {}).get("sha256") != fa.get("abp", {}).get("sha256"),
        {"before": fb.get("abp", {}).get("sha256"), "after": fa.get("abp", {}).get("sha256"), "bytes_after": fa.get("abp", {}).get("bytes")})
    add("bs_file_sha_changed", fb.get("bs", {}).get("sha256") != fa.get("bs", {}).get("sha256"),
        {"before": fb.get("bs", {}).get("sha256"), "after": fa.get("bs", {}).get("sha256"), "bytes_after": fa.get("bs", {}).get("bytes")})
    add("native_mm_idle_file_unchanged", fb.get("native_idle", {}).get("sha256") == fa.get("native_idle", {}).get("sha256"),
        {"before": fb.get("native_idle", {}).get("sha256"), "after": fa.get("native_idle", {}).get("sha256")})
    add("mt_idle_file_unchanged", fb.get("mt_idle", {}).get("sha256") == fa.get("mt_idle", {}).get("sha256"),
        {"before": fb.get("mt_idle", {}).get("sha256"), "after": fa.get("mt_idle", {}).get("sha256")})

    # BS strict invariants
    bbs, abs_ = b.get("bs", {}), a.get("bs", {})
    for k in ("num_samples", "sample_index_with_markers", "marker_based_sync", "loop",
              "runtime_data_valid", "axes", "idle_indices", "non_idle_indices"):
        add("bs_%s_preserved" % k, bbs.get(k) == abs_.get(k), {"before": bbs.get(k), "after": abs_.get(k)})
    add("bs_structure_22_9_9", abs_.get("num_samples") == 22 and len(abs_.get("idle_indices", [])) == 9
        and abs_.get("idle_indices") == list(range(9)) and len(abs_.get("non_idle_indices", [])) == 13
        and abs_.get("sample_index_with_markers") == 9 and abs_.get("runtime_data_valid") is True,
        {"num_samples": abs_.get("num_samples"), "idle_indices": abs_.get("idle_indices"),
         "non_idle_count": len(abs_.get("non_idle_indices", [])), "marker_index": abs_.get("sample_index_with_markers"),
         "runtime_data_valid": abs_.get("runtime_data_valid")})
    a_samples = {s["index"]: s for s in abs_.get("samples", []) if "index" in s}
    b_samples = {s["index"]: s for s in bbs.get("samples", []) if "index" in s}
    idle_ok = True
    idle_detail = []
    for i in abs_.get("idle_indices", []):
        s = a_samples.get(i, {})
        ok = (norm(s.get("animation_pkg")) == norm(NATIVE_IDLE_PKG)
              and norm(s.get("animation")) == norm(EXPECTED_IDLE_ANIM))
        idle_ok = idle_ok and ok
        idle_detail.append({"index": i, "animation": s.get("animation"), "ok": ok})
    add("bs_all_9_idle_samples_are_native_MM_Idle", idle_ok, idle_detail)
    fields = ["dir", "speed", "z", "rate_scale", "mirror", "single_frame", "frame_index_to_sample", "animation", "animation_pkg"]
    kept_fields = ["dir", "speed", "z", "rate_scale", "mirror", "single_frame", "frame_index_to_sample"]
    idle_fields_preserved = all(all(b_samples.get(i, {}).get(f) == a_samples.get(i, {}).get(f) for f in kept_fields)
                               for i in bbs.get("idle_indices", []))
    add("bs_idle_sample_fields_except_animation_preserved", idle_fields_preserved,
        [{"index": i, "before": {f: b_samples.get(i, {}).get(f) for f in kept_fields}, "after": {f: a_samples.get(i, {}).get(f) for f in kept_fields}}
         for i in bbs.get("idle_indices", [])[:3]])
    non_idle_diffs = []
    for i in bbs.get("non_idle_indices", []):
        for f in fields:
            if b_samples.get(i, {}).get(f) != a_samples.get(i, {}).get(f):
                non_idle_diffs.append({"index": i, "field": f, "before": b_samples.get(i, {}).get(f), "after": a_samples.get(i, {}).get(f)})
    add("bs_13_non_idle_samples_all_fields_unchanged", not non_idle_diffs and len(bbs.get("non_idle_indices", [])) == 13, non_idle_diffs[:20])

    # ABP strict invariants
    babp, aabp = b.get("abp", {}), a.get("abp", {})
    for k in ("sequence_players", "controlrig_nodes", "blendspace_nodes"):
        add("abp_%s_count_preserved" % k, len(babp.get(k, [])) == len(aabp.get(k, [])),
            {"before": len(babp.get(k, [])), "after": len(aabp.get(k, []))})
    b_idle = [n for n in babp.get("sequence_players", []) if is_idle_role(n)]
    a_idle = [n for n in aabp.get("sequence_players", []) if is_idle_role(n)]
    add("abp_exactly_one_idle_player", len(a_idle) == 1, {"before_count": len(b_idle), "after_count": len(a_idle)})
    add("abp_idle_player_is_native_MM_Idle", len(a_idle) == 1 and norm(a_idle[0].get("sequence_pkg")) == norm(NATIVE_IDLE_PKG)
        and norm(a_idle[0].get("sequence")) == norm(EXPECTED_IDLE_ANIM),
        {"before": b_idle[0].get("sequence") if b_idle else None, "after": a_idle[0].get("sequence") if a_idle else None})
    if len(a_idle) == 1:
        add("abp_idle_player_node_identity_preserved",
            a_idle[0].get("node_name") == b_idle[0].get("node_name") if len(b_idle) == 1 else False,
            {"before": b_idle[0].get("node_name") if b_idle else None, "after": a_idle[0].get("node_name")})
    # every non-idle sequence player preserved in full list
    b_other = [n for n in babp.get("sequence_players", []) if not is_idle_role(n)]
    a_other = [n for n in aabp.get("sequence_players", []) if not is_idle_role(n)]
    other_match = [(x.get("node_name"), x.get("sequence"), x.get("sequence_pkg"), x.get("sequence_class"))
                   for x in b_other] == [(x.get("node_name"), x.get("sequence"), x.get("sequence_pkg"), x.get("sequence_class"))
                                        for x in a_other]
    add("abp_all_non_idle_sequence_players_unchanged", other_match,
        {"before": [(x.get("node_name"), x.get("sequence")) for x in b_other],
         "after": [(x.get("node_name"), x.get("sequence")) for x in a_other]})
    b_roles = {n.get("sequence_pkg") for n in b_other}
    required = [
        "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/Jump/MM_Jump",
        "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/Jump/MM_Land",
        "/Game/Guard/MotionTransfer/Anims/MT_M_Relaxed_Jump_Loop_Fall",
    ]
    ar_other_pkgs = {n.get("sequence_pkg") for n in a_other}
    add("abp_jump_land_fall_preserved", all(r in ar_other_pkgs for r in required), sorted(ar_other_pkgs))
    # ControlRig full node record (alpha, pin, rig refs, overrides...) unchanged from before to after AND alpha=0
    cr_b = babp.get("controlrig_nodes", [])
    cr_a = aabp.get("controlrig_nodes", [])
    cr_same = len(cr_b) == len(cr_a) and all(
        {k: v for k, v in xb.items() if k != "index"} == {k: v for k, v in xa.items() if k != "index"}
        for xb, xa in zip(cr_b, cr_a))
    add("abp_controlrig_nodes_unchanged", cr_same,
        {"before": [{k: x.get(k) for k in ("node_name", "alpha", "alpha_input_type", "pins")} for x in cr_b],
         "after": [{k: x.get(k) for k in ("node_name", "alpha", "alpha_input_type", "pins")} for x in cr_a]})
    alpha_ok = len(cr_a) == 1 and cr_a[0].get("alpha") in (0.0, "0.0", "0")
    pins_a = cr_a[0].get("pins", []) if cr_a else []
    alpha_pins = [p for p in pins_a if p.get("name", "").lower() == "alpha"]
    add("abp_controlrig_alpha_zero", alpha_ok and all(float(p.get("value", "nan")) == 0.0 for p in alpha_pins),
        {"alpha": cr_a[0].get("alpha") if cr_a else None, "alpha_pins": alpha_pins})
    bs_nodes_same = [(n.get("node_name"), n.get("blend_space"), n.get("blend_space_pkg"), n.get("play_rate"))
                     for n in babp.get("blendspace_nodes", [])] == [
                        (n.get("node_name"), n.get("blend_space"), n.get("blend_space_pkg"), n.get("play_rate"))
                        for n in aabp.get("blendspace_nodes", [])]
    add("abp_blendspace_nodes_unchanged", bs_nodes_same,
        {"before": [n.get("blend_space") for n in babp.get("blendspace_nodes", [])],
         "after": [n.get("blend_space") for n in aabp.get("blendspace_nodes", [])]})

    failed = [c["name"] for c in checks if not c["pass"]]
    result = {
        "schema": 1,
        "tool": "Stage/Animation/IdleRescue/Work/compare_readback.py",
        "offline_only": True,
        "before": args.before,
        "after": args.after,
        "ok": len(failed) == 0,
        "passed": sum(1 for c in checks if c["pass"]),
        "total": len(checks),
        "failed": failed,
        "checks": checks,
    }
    if args.out:
        p = pathlib.Path(args.out)
        if not p.is_absolute():
            p = pathlib.Path(r"E:/Projects/ThreeBody") / p
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": result["ok"], "passed": result["passed"], "total": result["total"], "failed": failed}, ensure_ascii=False))
    for c in checks:
        if not c["pass"]:
            print("FAIL:", c["name"], json.dumps(c["detail"], ensure_ascii=False)[:400])
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
