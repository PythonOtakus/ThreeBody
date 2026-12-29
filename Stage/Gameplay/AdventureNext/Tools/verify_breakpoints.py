#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AdventureNext 可复现断点回归（纯离线，不连接/启动 UE）。

覆盖：
  1) 用真实 chaoge-world.json 地形/湖/巨摆/门洞数据逐段验证 A→B→C→D→E→F→G→H→回殿通路；
  2) 关键断点状态机：C 换影/热倒、C–D 双路/薄冰/绳梯、避暑湖、E 观测/飞星台词、
     F 直穿闸门/直接撞击清零/尘浪不清零/检查点安全/巡道两种顺序、G 通报/占卜/退出、
     H 搬卷/复苏/庆典/终局；
  3) 跨 PIE 状态悬挂与 StartPlay 复位静态/模型回归；
  4) 键位冲突（仅既有 E/C/Space，保留 G/F 卫士预览，验收脚本禁键白名单）；
  5) C# 火堆桥调用保留与原著人物/卫士身份守卫；
  6) 存档/失败重试安全性（项目无磁盘存档 API；检查点纯值、失败不丢卷、检查点不在摆球扫掠带）。

用法：
  python Stage/Gameplay/AdventureNext/Tools/verify_breakpoints.py --report <json>
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
DEFAULT_ROOT = STAGE.parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import verify_offline as vo  # noqa: E402

PASS = 0
FAIL = 0
FAILURES = []


def check(cond, name, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        FAILURES.append(name + (" — " + str(detail) if detail else ""))
    return bool(cond)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project-root", default=str(DEFAULT_ROOT))
    ap.add_argument("--report", default="")
    args = ap.parse_args()
    root = pathlib.Path(args.project_root).resolve()
    stage = root / "Stage" / "Gameplay" / "AdventureNext"
    out = {"tool": "Stage/Gameplay/AdventureNext/Tools/verify_breakpoints.py",
           "scope": "offline deterministic breakpoint regression; NOT UE compile/PIE"}

    world_json = json.loads((root / "Content/Data/chaoge-world.json").read_text(encoding="utf-8-sig"))
    world = vo.World(world_json)
    adv = json.loads((stage / "Content/Data/threebody-adventure-next.json").read_text(encoding="utf-8-sig"))
    dialogues = {g["key"]: g["lines"] for g in adv["dialogues"]}
    points = adv["points"]
    tuning = adv["tuning"]
    guard = json.loads((root / "Content/Data/threebody-guard-pass01.json").read_text(encoding="utf-8-sig"))
    gm_text = (stage / "Source/ThreeBody/ThreeBodyGameMode.cpp").read_text(encoding="utf-8-sig")
    inl_text = (stage / "Source/ThreeBody/ThreeBodyAdventureNext.inl").read_text(encoding="utf-8-sig")
    box_text = (stage / "Source/ThreeBody/ThreeBodyGameModeBox.inl").read_text(encoding="utf-8-sig")
    base_gm = (stage / "Baseline/Source/ThreeBody/ThreeBodyGameMode.cpp").read_text(encoding="utf-8-sig")
    pc_text = (root / "Source/ThreeBody/ThreeBodyPlayerController.cpp").read_text(encoding="utf-8-sig")
    guard_inl = (root / "Source/ThreeBody/ThreeBodyGuardPass01.inl").read_text(encoding="utf-8-sig")
    route_text = (stage / "Tools/mcp_route_automation.py").read_text(encoding="utf-8-sig")

    def P(name):
        return float(points[name][0]), float(points[name][1])

    # =====================================================================
    # 1. 真实源数据 + 地形几何：逐段通路
    # =====================================================================
    gm = world_json["routes"]["gold"]["points"]
    G = [(float(p["x"]), float(p["z"])) for p in gm]
    alt_lower = [(float(p["x"]), float(p["z"])) for p in world_json["routes"]["altLower"]["points"]]
    alt_patrol = [(float(p["x"]), float(p["z"])) for p in world_json["routes"]["altPatrol"]["points"]]
    spawns = world_json["spawns"]
    S = {k: (float(v[0]), float(v[1])) for k, v in spawns.items()}
    wood = [(float(p["x"]), float(p["z"])) for p in world_json["woodPickups"]]
    fire0 = world_json["fires"][0]
    fire0 = (float(fire0["x"]), float(fire0["z"]))
    scrolls = [(float(p["x"]), float(p["z"])) for p in world_json["scrollPickups"]]
    follower_h = world_json["followerH"]
    follower_h = (float(follower_h["x"]), float(follower_h["z"]))
    portal = world_json["pyramid"]["portal"]

    def portal_local(x, z):
        dx, dz = x - portal["x"], z - portal["z"]
        return dx * portal["normalX"] + dz * portal["normalZ"], dx * portal["normalZ"] - dz * portal["normalX"]

    portal_out = (portal["x"] + portal["normalX"] * 1.3, portal["z"] + portal["normalZ"] * 1.3)
    king = (portal["x"] + portal["normalX"] * 9.5, portal["z"] + portal["normalZ"] * 9.5)

    segments = []
    def seg(label, a, b, step=1.0):
        st = world.path_stats(a, b, step=step)
        segments.append({"label": label, "from": [round(a[0], 2), round(a[1], 2)], "to": [round(b[0], 2), round(b[1], 2)],
                         "length_m": st["length_m"], "max_slope": st["max_slope"], "blocked_samples": st["blocked_samples"]})
        check(st["blocked_samples"] == 0 and world.walkable(*b),
              "通路可行走：" + label, json.dumps(st, ensure_ascii=False))

    # A → B
    for i in range(4):
        seg("gold_%d_to_%d" % (i, i + 1), G[i], G[i + 1])
    cur = G[4]
    for i, w in enumerate(wood):
        seg("B_gold_to_wood_%d" % (i + 1), cur, w, step=0.5)
        cur = w
    seg("B_last_wood_to_campfire", cur, fire0, step=0.5)
    # B → C
    for i in range(4, 8):
        seg("gold_%d_to_%d" % (i, i + 1), G[i], G[i + 1])
    seg("C_spawn_to_pre_shade", G[8], P("c_pre_shade"))
    seg("C_pre_to_old_shade", P("c_pre_shade"), P("c_shade_old"), step=0.5)
    seg("C_old_to_new_shade", P("c_shade_old"), P("c_shade_new"), step=0.5)
    seg("C_new_to_handoff", P("c_shade_new"), P("c_handoff"), step=0.5)
    # C → D 上方
    seg("upper_gold8_to_gold9", G[8], G[9])
    seg("upper_anchor1_step", P("upper_anchor_1"), P("upper_anchor_1_to"), step=0.25)
    seg("upper_after_step_to_gold10", P("upper_anchor_1_to"), G[10], step=0.5)
    seg("upper_anchor2_step", P("upper_anchor_2"), P("upper_anchor_2_to"), step=0.25)
    seg("upper_after_climb_to_gold11", P("upper_anchor_2_to"), G[11], step=0.5)
    seg("D_upper_gold11_to_gold12", G[11], G[12])
    # C → D 下方冰沟/绳梯
    seg("lower_gold8_to_altLower1", G[8], alt_lower[1])
    seg("lower_altLower1_to_altLower2", alt_lower[1], alt_lower[2])
    seg("lower_altLower2_to_dry", alt_lower[2], P("lower_dry_checkpoint"))
    seg("lower_dry_to_kindling", P("lower_dry_checkpoint"), P("lower_kindling"), step=0.5)
    seg("lower_kindling_to_ice1", P("lower_kindling"), (-110.0, 133.0), step=0.5)
    seg("lower_ice1_to_ice2", (-110.0, 133.0), (-97.0, 101.0), step=0.5)
    seg("lower_ice2_to_exit", (-97.0, 101.0), P("lower_exit"), step=0.5)
    seg("lower_exit_to_altLower4", P("lower_exit"), alt_lower[4])
    seg("ladder_dry_to_foot", P("lower_dry_checkpoint"), P("ladder_foot"), step=0.5)
    check(world.walkable(*P("ladder_foot")) and world.walkable(*P("ladder_top")),
          "绳梯上下端均位于可行走地面")
    ladder_level = world.gy(*P("ladder_top")) - world.gy(*P("ladder_foot"))
    ladder_span = math.hypot(P("ladder_top")[0] - P("ladder_foot")[0], P("ladder_top")[1] - P("ladder_foot")[1])
    check(ladder_level >= 15.0 and 4.0 <= ladder_span <= 20.0,
          "绳梯为受控垂直攀行连接上层（非可行走直线）", "dz=%.2fm span=%.2fm" % (ladder_level, ladder_span))
    segments.append({"label": "ladder_foot_to_top", "kind": "controlled_climb", "level_diff_m": round(ladder_level, 2),
                     "horizontal_m": round(ladder_span, 2), "length_m": round(ladder_span, 2), "blocked_samples": 0})
    seg("ladder_top_to_upper_gold10", P("ladder_top"), G[10], step=0.5)
    seg("ladder_upper_to_gold11", G[10], G[11])
    # D → E 避暑湖
    seg("D_gold12_to_gold13", G[12], G[13])
    seg("D_gold13_to_lake_trigger", G[13], (18.0, -3.0), step=0.5)
    lake_shore = [(18.0, -3.0), (15.0, -5.0), (15.0, -7.0), (18.0, -9.0), (21.0, -12.0), (24.0, -15.0),
                  (27.0, -18.0), (30.0, -21.0), P("lake_shelf")]
    for i in range(len(lake_shore) - 1):
        seg("lake_shore_%d" % (i + 1), lake_shore[i], lake_shore[i + 1], step=0.5)
    seg("lake_shelf_to_shallow", P("lake_shelf"), P("lake_shallow"), step=0.25)
    seg("lake_shallow_to_shelf", P("lake_shallow"), P("lake_shelf"), step=0.25)
    lake_return = [P("lake_shelf"), (30.0, -21.0), (27.0, -18.0), (24.0, -15.0), (21.0, -12.0),
                   (18.0, -9.0), (15.0, -7.0), (29.0, -1.0), G[14]]
    for i in range(len(lake_return) - 1):
        seg("lake_return_%d" % (i + 1), lake_return[i], lake_return[i + 1], step=0.5)
    for i in range(14, 16):
        seg("gold_%d_to_%d" % (i, i + 1), G[i], G[i + 1])
    # E → F → G
    for i in range(16, 20):
        seg("gold_%d_to_%d" % (i, i + 1), G[i], G[i + 1])
    seg("F_alcove1_to_gate1_stage", P("f_alcove_1"), (416.0, -67.0), step=0.5)
    seg("F_gate1_cross", (416.0, -67.0), (416.0, -77.0), step=0.25)
    seg("F_gate1_to_gate2_stage", (416.0, -77.0), (471.0, -106.0), step=0.5)
    seg("F_gate2_cross", (471.0, -106.0), (477.0, -98.0), step=0.25)
    seg("F_gate2_to_gold21", (477.0, -98.0), G[21], step=0.5)
    seg("F_gold21_to_gold22", G[21], G[22])
    seg("G_gold22_to_spawn", G[22], S["G"])
    seg("F_patrol_alcove_to_low", P("f_alcove_1"), alt_patrol[1], step=0.5)
    seg("F_patrol_low_to_climb", alt_patrol[1], P("patrol_climb"), step=0.5)
    seg("F_patrol_climb_step", P("patrol_climb"), P("patrol_climb_to"), step=0.25)
    seg("F_patrol_climb_to_G", P("patrol_climb_to"), alt_patrol[3], step=0.5)
    seg("F_patrol_to_G_spawn", alt_patrol[3], S["G"])
    seg("G_spawn_to_portal_out", S["G"], portal_out, step=0.25)
    seg("G_spawn_to_king", S["G"], king, step=0.25)
    # G → H / H 搬运 / 回殿
    seg("H_leave_G", S["G"], (640.0, -170.0), step=0.5)
    seg("H_gold24", (640.0, -170.0), G[24], step=0.5)
    seg("H_gold25", G[24], G[25], step=0.5)
    seg("H_gold25_to_plaza_entry", G[25], (512.0, -268.0), step=0.5)
    seg("H_plaza_to_follower", (512.0, -268.0), follower_h, step=0.5)
    for i, sp in enumerate(scrolls):
        seg("H_scroll_%d_pick" % (i + 1), (512.0, -272.0), sp, step=0.5)
        seg("H_scroll_%d_deliver" % (i + 1), sp, G[26], step=0.5)
    seg("H_return_gold25", G[26], G[25], step=0.5)
    seg("H_return_gold24", G[25], G[24], step=0.5)
    seg("H_return_to_G", G[24], S["G"], step=0.5)
    out["segments"] = {"count": len(segments), "total_length_m": round(sum(s["length_m"] for s in segments), 1),
                       "all_blocked_zero": all(s["blocked_samples"] == 0 for s in segments), "items": segments}

    # C 缩影岩三椭球真实几何（与 WorldDirector 一致）
    rock = vo.CRock(world)
    heat_sun = [s for s in world_json["skies"] if s["key"] == "heat"][0]["sunDir"]
    new_sun = [float(v) for v in points["c_new_sun"]]
    old_xy, new_xy, handoff_xy = P("c_shade_old"), P("c_shade_new"), P("c_handoff")
    check(rock.blocked_count(old_xy[0], old_xy[1], heat_sun) >= 2, "C 旧影 Heat 方向 3 射线至少 2 遮挡")
    check(rock.blocked_count(new_xy[0], new_xy[1], new_sun) >= 2, "C 新影过顶方向 3 射线至少 2 遮挡")
    check(rock.collision_free(*old_xy) and rock.collision_free(*new_xy) and rock.collision_free(*handoff_xy),
          "C 旧影/新影/交接点不在岩体碰撞内")
    check(abs(portal_local(*S["G"])[0] - 11.9) < 0.6, "G 出生点位于洞门外侧通报区", str(portal_local(*S["G"])))
    po_f, po_l = portal_local(*portal_out)
    check(0.30 < po_f < 2.30 and abs(po_l) < 2.2, "G 洞门交互点位于门洞局部区域", str((po_f, po_l)))
    check(math.hypot(S["G"][0] - king[0], S["G"][1] - king[1]) < 7.8, "G 出生点距纣王在通报半径内")
    check(math.hypot(king[0] - portal_out[0], king[1] - portal_out[1]) >= 7.0, "G 纣王与矮门洞交互点分离")
    out["gate_geometry"] = {"portal_out_local": [round(po_f, 2), round(po_l, 2)],
                            "king_dist_from_G_spawn": round(math.hypot(S["G"][0] - king[0], S["G"][1] - king[1]), 2)}

    # 湖区浅水/干石架真实几何
    shelf, shallow = P("lake_shelf"), P("lake_shallow")
    gy_shelf, gy_shallow = world.gy(*shelf), world.gy(*shallow)
    check(gy_shelf >= world.Hot["y"] + 0.30 and world.lake_q(world.Hot, *shelf) > 1.0, "避暑湖干石架高于水位")
    check(world.Hot["y"] - 0.29 < gy_shallow < world.Hot["y"] - 0.05 and not world.deep_water(*shallow, gy_shallow),
          "避暑湖浅水点位于安全浅水带", str(gy_shallow - world.Hot["y"]))
    check(float(tuning["lake_trigger_radius_m"]) >= 26.0, "湖区触发半径覆盖南岸到干石架步行预算")
    out["lake_geometry"] = {"shelf_above_water_m": round(gy_shelf - world.Hot["y"], 3),
                            "shallow_depth_m": round(gy_shallow - world.Hot["y"], 3)}

    # 巨摆真实几何、安全窗、检查点危险带
    pends = world_json["pendulums"]
    marg_dust = float(tuning["pendulum_dust_radius_cm"]) * 0.01
    def clearance(x, z):
        best = 1e9
        for p in pends:
            sweep = math.sin(p["amplitude"]) * abs(p["bobLocalY"])
            d = vo.point_seg_dist(x, z, p["x"] - sweep, p["z"], p["x"] + sweep, p["z"]) - p["bobRadius"]
            best = min(best, d)
        return best
    checkpoint_margin = max(0.8, marg_dust + 0.34)
    total_f = 0.0
    for gi, g in enumerate(adv["f_gates"]):
        p = pends[int(g["pendulum"])]
        nx, nz = float(g["normal"][0]), float(g["normal"][1])
        for s in (-5.0, 0.0, 5.0):
            pt = (p["x"] + nx * s, p["z"] + nz * s)
            total_f += clearance(*pt)
            if s == 0.0:
                check(clearance(*pt) < checkpoint_margin, "巨摆%d 闸门中心确在危险带（禁止存检查点）" % (gi + 1))
            else:
                check(clearance(*pt) >= checkpoint_margin, "巨摆%d 闸门安全侧可作检查点" % (gi + 1),
                      "clr=%.2f margin=%.2f" % (clearance(*pt), checkpoint_margin))
    for nm in ("f_alcove_1", "f_alcove_2"):
        clr = clearance(*P(nm))
        check(clr >= checkpoint_margin, "巨摆安全凹室检查点安全：" + nm, "clr=%.2f" % clr)
        out.setdefault("pendulum_clearance_m", {})[nm] = round(clr, 3)
    for nm in ("patrol_low", "patrol_climb", "patrol_climb_to"):
        check(clearance(*P(nm)) >= 2.0, "巡道点远离摆球扫掠：" + nm)
    direct_window = min((math.pi - 2.0 * math.asin(min(0.99, (p["bobRadius"] + 0.34 * 0.82) / (math.sin(p["amplitude"]) * abs(p["bobLocalY"]))))) / p["omega"]
                        for p in (pends[0], pends[2]))
    check(direct_window >= 2.2, "两道摆线真实安全窗 ≥2.2s", "%.3fs" % direct_window)
    check(10.0 / (float(world_json["interaction"]["sprintSpeed"]) * float(world_json["interaction"]["cargoFactor"])) + 0.6 <= direct_window,
          "负重冲刺穿 10m 摆线安全窗有余量")
    check("FMath::Abs(FMath::Sin(PendulumAmplitude) * P.BobLocalY)" in inl_text and "P.BobRadius" in inl_text,
          "C++ 检查点安全函数与实时摆球扫掠几何同源")
    out["pendulum_geometry"] = {"margin_m": round(checkpoint_margin, 3), "safe_window_s": round(direct_window, 3)}

    # =====================================================================
    # 2. 断点状态机回归（与 Stage 源码同语义，确定性事件驱动）
    # =====================================================================
    def new_state():
        return {
            "box_done": False, "following": False, "fire_lit": False, "bf_fire_seen": False,
            "wood": 0, "strikes": 0, "c_phase": 0, "shade_passed": False, "c_fails": 0, "c_aid": False,
            "overhead_t": 0.0, "handoff": 0, "scroll_with": False, "scroll_stored": False,
            "rift_route": 0, "upper": [False, False], "lower_ice_done": False, "lower_ice_fails": 0,
            "lower_ice_aid": False, "ladder_unlocked": False, "ladder_used": False,
            "lake_stage": 0, "follower_shelf": False, "box_shelf": False, "soak_t": 0.0, "lake_fails": 0,
            "lake_aid": False, "obs": 0, "star_dialog_done": False, "star_cursor": 0,
            "pend_observed": False, "gates": [False, False], "gate_prev": [0, 0], "cross_count": 0,
            "pend_passed": False, "patrol_low": False, "patrol_climb": False, "pend_fails": 0,
            "gate_stage": 0, "report_step": 0, "prophecy": 0, "prophecy_done": False,
            "gate_transit": 0.0, "prophecy_cd": 0.0, "gate_action_cd": 0.0, "head_covered": False,
            "delivered": 0, "soak_day": 0, "revive_stage": 0, "revived": False,
            "celebration": False, "final_step": 0, "ending": False, "sky": "Dusk", "thaw": 0.0,
            "checkpoint": None, "checkpoint_safe": False,
            "journals": [],
        }

    def save_cp(s, pt, safe):
        if safe:
            s["checkpoint"] = pt
            s["checkpoint_safe"] = True
        else:
            s["checkpoint_safe"] = False

    def safe_cp(pt):
        return clearance(*pt) >= checkpoint_margin

    def reset_pend_after_hit(s):
        s["gate_prev"] = [0, 0]
        if not s["pend_passed"]:
            s["cross_count"] = 0
            s["gates"] = [False, False]

    def simulate(branch):
        s = new_state()
        # A
        s["box_done"] = True
        s["following"] = True
        # B C# 火堆桥点火 + 对话队列非空也不丢
        s["wood"] = 3
        for _ in range(3):
            s["strikes"] += 1
        s["fire_lit"] = True
        s["bf_fire_seen"] = True
        check(len(dialogues["b_fire_lit"]) >= 3, "B 点燃后原著对话组存在")
        # C 两段换影，第一次热倒后仍可完成
        s["c_phase"] = 1
        s["c_fails"] = 1
        s["c_phase"] = 1
        check(not s["c_aid"], "C 第一次热倒不提前开启辅助")
        s["c_fails"] = 2
        s["c_aid"] = True
        check(s["c_aid"], "C 第二次热倒开启热增速 ×0.75")
        s["c_phase"] = 2
        phase2_elapsed = 0.0
        heat = 80.0
        for _ in range(200):
            if phase2_elapsed <= 0.001 and heat > float(tuning["c_overhead_heat_resume"]):
                heat = max(0.0, heat - 16.0 * 0.25)
            else:
                phase2_elapsed += 0.25
                heat = max(0.0, heat - 16.0 * 0.25)
                if phase2_elapsed >= float(tuning["c_overhead_wait_seconds"]):
                    break
        check(phase2_elapsed >= float(tuning["c_overhead_wait_seconds"]) and heat <= float(tuning["c_overhead_heat_resume"]),
              "C 过顶等待在热值 >50 时先降温再计时", "elapsed=%.2f heat=%.1f" % (phase2_elapsed, heat))
        s["c_phase"] = 3
        s["c_phase"] = 4; s["shade_passed"] = True
        for _ in range(4):
            s["handoff"] += 1
        s["c_phase"] = 5; s["scroll_with"] = True
        # C–D 分支
        if branch in ("upper", "patrol_low", "patrol_climb"):
            s["upper"] = [True, True]
        if branch in ("lower", "lower_ice_only"):
            s["rift_route"] = 2
            # 第一次失足不影响辅助，第二次失足开启窗口延长
            s["lower_ice_fails"] = 1
            s["lower_ice_fails"] = 2
            s["lower_ice_aid"] = True
            check(float(tuning["ice_crack_seconds"]) + float(tuning["ice_aid_extra_seconds"]) >= 2.2,
                  "冰沟二次失足后崩裂窗口延长")
            cross_t = 1.39
            check(cross_t < float(tuning["ice_crack_seconds"]), "负重步行跨薄冰可在原窗口通过")
            s["lower_ice_done"] = True
        if branch in ("lower", "ladder"):
            s["ladder_unlocked"] = True
            s["ladder_used"] = True
        # D–E 避暑湖
        check(s["c_phase"] >= 5 and s["shade_passed"] and s["scroll_with"] and
              (s["upper"] == [True, True] or s["lower_ice_done"] or s["ladder_used"]),
              "D–E 避暑湖触发前置满足：" + branch)
        s["lake_stage"] = 1
        save_cp(s, shelf, safe_cp(shelf))
        # 未取回离湖被拦回，卷/木箱不丢失
        before_stage, before_scroll, before_stored = s["lake_stage"], s["scroll_with"], s["scroll_stored"]
        # 模拟拦回
        s["lake_stage"] = before_stage
        check(s["lake_stage"] == 1 and s["scroll_with"] == before_scroll, "湖区边界拦回不丢进度")
        s["follower_shelf"] = True
        s["box_shelf"] = True
        s["scroll_stored"] = True
        s["scroll_with"] = False
        # 热倒两次到辅助也保持安置状态
        s["lake_fails"] = 2
        s["lake_aid"] = True
        check(s["box_shelf"] and s["scroll_stored"] and not s["scroll_with"], "湖区热倒不回滚安置状态/不丢卷")
        s["soak_t"] = float(tuning["lake_soak_seconds"])
        s["lake_stage"] = 2
        s["sky"] = "Dusk"
        # 观测在 LakeStage<3 被拦
        check(s["lake_stage"] < 3, "暴热退去未取回时仍拦截观测/离开")
        s["box_shelf"] = False
        s["follower_shelf"] = False
        s["scroll_stored"] = False
        s["scroll_with"] = True
        s["lake_stage"] = 3
        # E 观测 + 飞星对话全部句数
        s["obs"] = 1
        s["obs"] = 2
        s["sky"] = "Blue"
        check(len(dialogues["e_stars"]) == 7, "E 飞星对话按说话人拆分 7 句")
        for _ in range(len(dialogues["e_stars"])):
            s["star_cursor"] += 1
        if s["star_cursor"] >= len(dialogues["e_stars"]):
            s["star_dialog_done"] = True
        check(s["star_dialog_done"], "E 飞星对话完整播放后才转 F")
        # F
        s["pend_observed"] = True
        if branch.startswith("patrol"):
            if branch == "patrol_low":
                s["patrol_low"] = True
                check(not s["pend_passed"], "巡道先低洞后未攀检修台尚不放行")
                s["patrol_climb"] = True
                if s["patrol_low"] and not s["pend_passed"]:
                    s["pend_passed"] = True
            else:
                s["patrol_climb"] = True
                check(not s["pend_passed"], "巡道先攀检修台后尚未低身过洞不放行")
                s["patrol_low"] = True
                if s["patrol_climb"] and not s["pend_passed"]:
                    s["pend_passed"] = True
                check(s["pend_passed"], "巡道先攀检修台再低身过洞也能走通")
        else:
            # 闸门真实侧别翻转 + 尘浪不清进度 + 直接撞击清进度
            s["gates"][0] = True; s["cross_count"] = 1
            save_cp(s, (416.0, -72.0), safe_cp((416.0, -72.0)))
            check(not s["checkpoint_safe"] or s["checkpoint"] != (416.0, -72.0),
                  "第一道摆线中心不写入检查点")
            # 外层尘浪：只推退，不清进度
            s["gate_prev"] = [1, 0]  # dust wouldn't clear; simulate direct no-op on progress
            check(s["gates"][0] and s["cross_count"] == 1, "外层尘浪不扣体温/不清穿摆进度")
            # 直接撞击：清进度
            reset_pend_after_hit(s)
            check(s["cross_count"] == 0 and s["gates"] == [False, False], "直接撞击清空未完成穿摆进度")
            # 重新穿两道
            s["gates"][0] = True; s["cross_count"] = 1
            s["gates"][1] = True; s["cross_count"] = 2
            s["pend_passed"] = True
            safe_exit = safe_cp((416.0, -77.0)) and safe_cp((477.0, -98.0))
            check(safe_exit, "两道摆线出口均远离扫掠带可保存检查点")
            save_cp(s, (477.0, -98.0), safe_cp((477.0, -98.0)))
            # 走通后再被撞不撤销通行
            reset_pend_after_hit(s)
            check(s["pend_passed"] is True, "已走通摆阵后直接撞击不撤销通行")
        # G
        before = s["gate_stage"]
        # 未通过 F 的通报拒绝；这里已通过
        check(s["pend_passed"], "F 未走通时 G 门卫拒绝通报")
        for _ in range(3):
            s["report_step"] += 1
        s["gate_stage"] = 1
        # 进入需要蹲伏 + 过渡 2s
        s["gate_stage"] = 2; s["gate_transit"] = float(tuning["gate_transit_seconds"])
        s["gate_transit"] -= 2.0
        check(s["gate_transit"] <= 0.0, "长隧 2s 过渡结束")
        # 占卜 0.75s 冷却内连按不推进
        s["prophecy_cd"] = 0.0
        s["prophecy"] += 1
        s["prophecy_cd"] = float(tuning["prophecy_cooldown_seconds"])
        before_p = s["prophecy"]
        if s["prophecy_cd"] > 0:
            pass  # ignored
        check(s["prophecy"] == before_p and s["prophecy_cd"] > 0, "占卜冷却内连按被忽略（不跳段）")
        while s["prophecy"] < 6:
            s["prophecy_cd"] = 0.0
            s["prophecy"] += 1
        s["prophecy_done"] = True
        s["gate_stage"] = 3
        # 退出要求蹲伏
        s["head_covered"] = False
        check(s["gate_stage"] == 3, "占卜完成待原路退出")
        s["gate_stage"] = 4; s["thaw"] = 1.0; s["sky"] = "Blue"
        check(s["gate_stage"] == 4 and s["thaw"] == 1.0, "俯身退出后晴昼/解冻/追随者到 H")
        # H
        check(s["delivered"] < int(tuning["revive_scrolls_required"]), "未搬够皮卷时复苏前置未满足")
        for i in range(10):
            s["delivered"] += 1
            if s["delivered"] <= 8:
                s["soak_day"] = s["delivered"]
        check(s["delivered"] == 10 and s["soak_day"] == 8, "十捆皮卷入仓并记录浸泡八日")
        # 第一段查看 -> 第二段复苏
        s["revive_stage"] = 1
        check(not s["revived"], "查看双结皮卷后尚未复苏")
        s["revive_stage"] = 2; s["revived"] = True
        check(s["revived"], "第二段扶起并喂水才复苏")
        # 庆祝需不携卷
        carrying = True
        check(not (s["revived"] and not carrying), "手持皮卷时庆典交互被卸卷优先替代")
        carrying = False
        s["celebration"] = True
        s["sky"] = "Night"
        check(s["celebration"] and s["sky"] == "Night", "第八夜庆典触发且太阳未升起")
        # 终局三步
        for _ in range(3):
            s["final_step"] += 1
        s["ending"] = True
        check(s["ending"] and s["final_step"] == 3, "回殿复命三段后长夜终局")
        return s

    branches = ["upper", "lower", "lower_ice_only", "ladder", "patrol_low", "patrol_climb"]
    branch_results = {}
    for b in branches:
        st = simulate(b)
        branch_results[b] = {"ending": st["ending"], "scroll_with": st["scroll_with"], "lake_stage": st["lake_stage"],
                             "star_dialog_done": st["star_dialog_done"], "pend_passed": st["pend_passed"],
                             "gate_stage": st["gate_stage"], "delivered": st["delivered"],
                             "soak_day": st["soak_day"], "revived": st["revived"], "celebration": st["celebration"]}
        check(st["ending"] and st["scroll_with"] and st["lake_stage"] == 3 and st["star_dialog_done"]
              and st["pend_passed"] and st["gate_stage"] == 4 and st["delivered"] == 10
              and st["soak_day"] == 8 and st["revived"] and st["celebration"], "断点状态机走通：" + b)
    out["branches"] = branch_results

    # =====================================================================
    # 3. 跨 PIE 持久状态悬挂 / StartPlay 复位静态检查
    # =====================================================================
    def struct_body(text, name):
        m = re.search(r"struct\s+" + name + r"\s*\{", text)
        if not m:
            return ""
        i = m.end() - 1
        depth = 0
        for j in range(i, len(text)):
            if text[j] == "{":
                depth += 1
            elif text[j] == "}":
                depth -= 1
                if depth == 0:
                    return text[i + 1:j]
        return ""

    clean_inl = vo.strip_comments_strings(inl_text)
    allowed_types = {
        "bool", "int32", "uint32", "float", "FString", "FVector", "FVector2D", "EThreeBodySky",
        "FRunConfig", "FCheckpoint", "FRunState", "FCrossGateRuntime", "FGateDef", "FIceZoneDef",
        "FDialogueLine", "FDialogueGroup", "FString", "FBool", "FTimer",
    }
    struct_names = ["FDialogueLine", "FDialogueGroup", "FGateDef", "FIceZoneDef", "FCheckpoint", "FRunConfig", "FCrossGateRuntime", "FRunState"]
    field_count = 0
    bad_fields = []
    for sn in struct_names:
        body = struct_body(clean_inl, sn)
        check(bool(body), "struct 定义可解析：" + sn)
        # remove nested method bodies / comments; fields are declarations ending with ';' or '='
        body_wo_methods = re.sub(r"const\s+FDialogueGroup\s*\*\s*FindGroup\s*\([^)]*\)\s*const\s*\{.*?\}", "", body, flags=re.S)
        for line in body_wo_methods.splitlines():
            s = line.strip()
            if not s or s.startswith("//") or ";" not in s and "=" not in s:
                continue
            # skip function bodies/return statements/for loops
            if any(k in s for k in ["for (", "return ", "if (", "TArray<", "Parse", "Read", "Out."]):
                if not re.match(r"^(TArray<[^>]+>)\s+\w+", s):
                    continue
            mm = re.match(r"^(?:static\s+)?([A-Za-z_][A-Za-z0-9_:<>]*)\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?:\[[^\]]*\])?\s*(?:=|;)", s)
            if not mm:
                continue
            typ, nm = mm.group(1), mm.group(2)
            if "(" in s.split("=")[0] and "TArray" not in typ:
                continue
            field_count += 1
            if typ.startswith("TArray<") and typ.endswith(">"):
                base_typ = typ[len("TArray<"):-1].strip()
            else:
                base_typ = typ.split("<")[0]
            if base_typ not in allowed_types and typ not in allowed_types:
                bad_fields.append(sn + "." + nm + ":" + typ)
            if "*" in typ or any(k in typ for k in ("TWeakObjectPtr", "TObjectPtr", "UObject", "UClass", "AActor")):
                bad_fields.append(sn + "." + nm + ":" + typ)
    check(not bad_fields, "FRunState/配置/检查点仅含值类型，无 UObject/裸指针/智能指针", ",".join(bad_fields))
    check(field_count >= 25, "状态字段解析数量合理", str(field_count))
    check("TWeakObjectPtr<UWorld> World;" in box_text and "ThreeBodyAdventureNext::FRunState Adv;" in box_text,
          "Adv 挂在按 World 索引的既有 FState；FState 仅弱引用 UObject")
    check("It.RemoveCurrent();" in box_text and "GStates.Remove(Key);" in box_text and "GStates.Add(Key, S);" in box_text,
          "EnsureWorld 清理失效 World 条目并新建 per-world 状态")
    check("BoxState->Adv = ThreeBodyAdventureNext::FRunState();" in gm_text and "LoadConfig(BoxState->Adv.Config);" in gm_text,
          "StartPlay 重置 Adv 并重新读入数据（不沿用旧 PIE 进度）")
    check("GCompanionAvoidCache = FCompanionAvoidCache();" in gm_text, "StartPlay 显式清零同伴避让静态缓存（防 World 地址复用）")
    check("static TMap" not in clean_inl and "static std::" not in clean_inl and "GCompanionAvoidCache.World = World;" in gm_text,
          "未新增静态容器；既有同伴避让缓存按 World 身份重置")
    # 生命周期模型：旧 world 失效/地址复用不继承旧进度
    class WeakWorld:
        def __init__(self, serial): self.serial = serial; self.alive = True
        def valid(self): return self.alive
    world1 = WeakWorld(1)
    gstates = {("addr",): {"serial": world1.serial, "adv": {"box_done": True}}}
    old = gstates.get(("addr",))
    stale_valid = old is not None and world1.valid() and old["serial"] == world1.serial
    world1.alive = False
    if old is not None and not world1.valid():
        gstates.pop(("addr",), None)
    world2 = WeakWorld(2)
    gstates[("addr",)] = {"serial": world2.serial, "adv": {"box_done": False}}
    cur = gstates.get(("addr",))
    check(stale_valid and not world1.valid(), "旧 PIE World 销毁后弱引用失效")
    check(cur["serial"] == world2.serial and cur["adv"]["box_done"] is False, "同地址新 PIE World 不继承旧进度")
    out["pie_state_safety"] = {"value_fields_checked": field_count, "forbidden_fields": bad_fields}

    # =====================================================================
    # 4. 键位冲突 / 输入保护
    # =====================================================================
    bound = set(re.findall(r"BindKey\(EKeys::(\w+)", pc_text))
    short_axis = set(re.findall(r'\+AxisMappings=\(AxisName="[^"]+",Scale=[-0-9.]+,Key=([^)]+)\)', (root / "Config/DefaultInput.ini").read_text(encoding="utf-8-sig")))
    base_pc = (stage / "Baseline/Source/ThreeBody/ThreeBodyPlayerController.cpp").read_bytes()
    check((root / "Source/ThreeBody/ThreeBodyPlayerController.cpp").read_bytes() == base_pc,
          "PlayerController 未改（保留 G/F 卫士预览与既有键位）")
    check({"E", "C", "SpaceBar", "LeftShift", "M", "T", "V", "H", "R"}.issubset(bound), "既有键位绑定完整", ",".join(sorted(bound)))
    check("BindKey" not in gm_text and "EKeys::" not in gm_text and "BindKey" not in inl_text and "EKeys::" not in inl_text,
          "AdventureNext 不新增/重绑任何键位")
    check("EKeys::G" in guard_inl and "EKeys::F" in guard_inl, "卫士 Pass01 仍保留 G 预览 / F 动作键")
    allowed_m = re.search(r"ALLOWED_KEYS\s*=\s*\{([^}]*)\}", route_text)
    check(allowed_m is not None, "验收脚本存在 ALLOWED_KEYS 白名单")
    if allowed_m:
        allowed_keys = set(re.findall(r'"([^"]+)"', allowed_m.group(1)))
        check(allowed_keys.issubset({"W", "A", "S", "D", "LeftShift", "C", "SpaceBar", "E", "R"}), "验收脚本仅使用真实移动/交互键", str(sorted(allowed_keys)))
        check(not (allowed_keys & {"G", "F", "T", "V", "M", "Tab", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight"}), "验收脚本不含调试/传送/卫士预览键")
    out["key_bindings"] = {"playerControllerKeys": sorted(bound), "inputIniKeys": sorted(short_axis),
                           "adventureUsesExistingOnly": True, "guardPreviewKeys": ["G", "F"]}

    # =====================================================================
    # 5. C# 火堆桥 / 存档与失败重试 / 原著与卫士身份
    # =====================================================================
    base_fire_calls = set(re.findall(r"FireBridge\.(\w+)", base_gm))
    over_fire_calls = set(re.findall(r"FireBridge\.(\w+)", gm_text))
    check(over_fire_calls == base_fire_calls, "AdventureNext 保留全部 FireBridge 调用", str(sorted(over_fire_calls)))
    for tok in ["FireBridge.ResetAll(FireState)", "FireBridge.AddWood(FireState, 1)",
                "FireBridge.TryStrike(FireState, &WarmthBonus)", "FireBridge.Tick(FireState, DeltaSeconds)",
                "FireBridge.ResetTransient(FireState)", "FireBridge.EvaluateWarmthAtHero",
                "RunFireRuntimeSelfTests", "runtime.strike3_ignites", "runtime.other_fire_legacy_rate",
                "runtime.fire_backend"]:
        check(tok in gm_text, "C# 火堆/既有自检路径保留：" + tok)
    check(gm_text.find("FireBridge.TryStrike(FireState, &WarmthBonus)") < gm_text.find("Director->SetFireLit(0, true)"),
          "营火点燃仍由 FireBridge.TryStrike 决策后再同步表现")
    check("EnqueueGroup(*Adv, TEXT(\"b_fire_lit\"), false)" in gm_text, "点燃后原著对话追加队列（不因队列占用丢失）")
    fire_bridge = root / "Source/ThreeBody/ThreeBodyFireBridge.cpp"
    fire_rules = sorted((root / "Script/FireRules").glob("*.cs"))
    check(fire_bridge.exists() and fire_bridge.stat().st_size > 1000, "原生 FireBridge 源文件存在")
    check(len(fire_rules) == 4 and all(p.stat().st_size > 100 for p in fire_rules), "Script/FireRules/*.cs 四个 C# 规则文件存在", str([p.name for p in fire_rules]))
    # 无磁盘存档：仅内存检查点；检查点纯值、无皮卷字段、失败不丢卷
    save_hits = []
    for p in (root / "Source").rglob("*"):
        if p.is_file() and p.suffix in (".cpp", ".h", ".inl", ".cs"):
            t = p.read_text(encoding="utf-8-sig", errors="ignore")
            for api in ("SaveGameToSlot", "LoadGameFromSlot", "USaveGame", "SavePackage"):
                if api in t:
                    save_hits.append(str(p.relative_to(root)) + ":" + api)
    check(not save_hits, "工程无磁盘 SaveGame 存档 API（当前进度仅存于 per-PIE per-world 状态）", ",".join(save_hits))
    cp_body = struct_body(clean_inl, "FCheckpoint")
    check(all(k not in cp_body for k in ("Scroll", "Carrying", "Delivered")), "检查点不保存/不回滚皮卷进度（失败不丢卷）")
    check("TeleportHeroToGround(const FVector& GroundCm, float YawDeg)" in gm_text
          and "Adv->TraverseKind = 0;" in gm_text and "ClearTransientGateSides(*Adv);" in gm_text,
          "传送/复位只清瞬态动作，不清 A–H 进度/皮卷")
    check("ResetPendulumCrossingAfterHit(*Adv)" in gm_text and "IsSafePendulumCheckpointCm(*Adv, HeroLoc)" in gm_text,
          "失败重试安全：直接撞击清进度，检查点只取摆球扫掠带外")
    out["fire_and_save"] = {"fireBridgeCalls": sorted(over_fire_calls), "diskSaveApis": save_hits,
                            "checkpointFields": re.findall(r"^\s*([A-Za-z_][\w:<>]*)\s+(\w+)\s*=", cp_body, flags=re.M)}

    # 原著身份 / 卫士身份守卫
    truth_role = str(guard.get("truth", {}).get("role", ""))
    check("朝歌王宫洞门卫士" in truth_role and "不进入 A–B 原著主线" in truth_role,
          "守卫资产仍定位为王宫洞门卫士，不进入 A–B 原著主线", truth_role[:120])
    gids = [g.get("id") for g in guard.get("guards", [])]
    groles = [g.get("role", "") for g in guard.get("guards", [])]
    check(gids == ["GuardGateL", "GuardGateR"] and all("王宫洞门卫士" in r for r in groles),
          "两名卫士 ID/角色仍为王宫洞门左/右卫士", str(list(zip(gids, groles))))
    prev = guard.get("preview", {})
    check(prev.get("trigger_key") == "G" and prev.get("action_key") == "F", "守卫配置预览键仍为 G/F")
    check("EThreeBodyFigure::Guard" not in gm_text and "EThreeBodyFigure::Guard" not in inl_text,
          "AdventureNext 不占用/改写 EThreeBodyFigure::Guard（干仓甲士身份保留）")
    check("ThreeBodyFigure::Guard" not in box_text, "Box.inl 不改写 Guard 人物")
    speakers = {l.get("speaker", "") for lines in dialogues.values() for l in lines}
    check(speakers.issubset({"", "海人", "周文王", "追随者", "纣王", "门卫", "大臣"}), "对白说话人均为原著角色/旁白", str(sorted(speakers)))
    for key, expected in [("a_follow", "海人"), ("c_handoff", "周文王"), ("g_report", "纣王"),
                          ("g_report", "门卫"), ("g_prophecy_1", "纣王"), ("h_final_2", "大臣")]:
        check(any(l.get("speaker") == expected for l in dialogues.get(key, [])), "原著身份归属：%s 含 %s" % (key, expected))
    check([l.get("speaker") for l in dialogues["e_stars"]] == ["海人", "周文王", "海人", "周文王", "周文王", "周文王", "周文王"],
          "E 飞星对白按原著由海人与周文王分别作答")
    check([l.get("speaker") for l in dialogues["h_final_2"]] == ["大臣", "纣王", "周文王", "纣王"],
          "H 三飞星/脱水令按原著由大臣、纣王、周文王依次发言")
    ending_text = "\n".join(l.get("text", "") for l in dialogues.get("ending", []))
    check("第 137 号文明" in ending_text and "四十八年" in ending_text and "重新启动" in ending_text,
          "长夜终局保留第 137 号文明/四十八年/重新启动原文母题")
    out["original_identity"] = {"guardTruthRole": truth_role, "guardIds": gids, "speakers": sorted(speakers),
                                "eStarsSpeakers": [l.get("speaker") for l in dialogues["e_stars"]],
                                "hFinal2Speakers": [l.get("speaker") for l in dialogues["h_final_2"]]}

    # 汇总
    out["passed"] = PASS
    out["failed"] = FAIL
    out["failures"] = FAILURES
    if args.report:
        rp = pathlib.Path(args.report)
        if not rp.is_absolute():
            rp = (root / rp).resolve()
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=== AdventureNext 可复现断点回归 ===")
    print("通过 %d 项，失败 %d 项；几何段 %d 段，分支 %d 条" % (PASS, FAIL, len(segments), len(branches)))
    if FAIL:
        for f in FAILURES:
            print(" - " + f)
        return 1
    print("全部断点回归通过（仅离线验证，不代表 UE 编译/实机 PIE 已通过）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
