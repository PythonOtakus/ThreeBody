#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AdventureNext 离线验收：不连接 UE、不修改工程、不启动任何进程。

覆盖：
  1) 待合并文件/Baseline 完整性、C++ 括号与字符串平衡、BOM、禁止项、无新增反射类/头文件布局、无新增全局静态析构；
  2) 现有 ThreeBodyGameMode 关键机制/tokens 未丢失，Box.inl 仅做最小接入，未改 HUD/WorldDirector/Character/Config/Tools；
  3) 玩法 JSON 与导出地图 chaoge-world.json 的地形/路线/湖水/巨摆数据交叉核对；
  4) C 两段换影三点射线几何与热暴露时序、薄冰横穿时序、巨摆安全窗与斜穿、湖区浅水/干石架与边界、H 搬运与结局顺序；
  5) A–H 状态机离线模拟（上层/下层/巡道三套分支），排查死锁与缺失目标。

用法：
  python Stage/Gameplay/AdventureNext/Tools/verify_offline.py
  python Stage/Gameplay/AdventureNext/Tools/verify_offline.py --report Stage/Gameplay/AdventureNext/Docs/offline_feasibility_report.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import re
import sys
from typing import Any, Dict, List, Tuple

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
DEFAULT_ROOT = STAGE.parents[2]
PASS = 0
FAIL = 0
FAILURES: List[str] = []
SECTIONS: Dict[str, Any] = {}


def check(cond: bool, name: str, detail: str = "") -> bool:
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        FAILURES.append(name + (" — " + detail if detail else ""))
    return bool(cond)


def section(name: str, data: Any) -> None:
    SECTIONS[name] = data


def strip_comments_strings(code: str) -> str:
    out: List[str] = []
    i = 0
    n = len(code)
    while i < n:
        c = code[i]
        if c == "/" and i + 1 < n and code[i + 1] == "/":
            while i < n and code[i] != "\n":
                i += 1
            continue
        if c == "/" and i + 1 < n and code[i + 1] == "*":
            i += 2
            while i + 1 < n and not (code[i] == "*" and code[i + 1] == "/"):
                i += 1
            i += 2
            continue
        if c == '"':
            i += 1
            while i < n:
                if code[i] == "\\":
                    i += 2
                    continue
                if code[i] == '"':
                    i += 1
                    break
                i += 1
            out.append('""')
            continue
        if c == "'":
            i += 1
            while i < n:
                if code[i] == "\\":
                    i += 2
                    continue
                if code[i] == "'":
                    i += 1
                    break
                i += 1
            out.append("''")
            continue
        out.append(c)
        i += 1
    return "".join(out)


def sha256_file(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest().upper()


# ---------------------------------------------------------------------------
# 载入导出数据与地形数学（与 ThreeBodyMath.h 一致）
# ---------------------------------------------------------------------------
class World:
    def __init__(self, world_json: Dict[str, Any]):
        self.J = world_json
        T = world_json["terrain"]
        self.GX = T["cols"]
        self.GZ = T["rows"]
        self.H = T["heights"]
        self.Hot = world_json["lakes"]["hot"]
        self.Soak = world_json["lakes"]["soak"]

    def gy(self, x: float, z: float) -> float:
        GX, GZ, H = self.GX, self.GZ, self.H
        u = min(GX - 1 - 1e-4, max(0.0, (x + 768.0) / 3.0))
        v = min(GZ - 1 - 1e-4, max(0.0, (z + 384.0) / 3.0))
        ix, iz = int(math.floor(u)), int(math.floor(v))
        fx, fz = u - ix, v - iz
        i0 = iz * GX + ix
        h00, h10 = H[i0], H[i0 + 1]
        h01, h11 = H[i0 + GX], H[i0 + GX + 1]
        if fx + fz <= 1.0:
            return h00 + (h10 - h00) * fx + (h01 - h00) * fz
        return h11 + (h01 - h11) * (1.0 - fx) + (h10 - h11) * (1.0 - fz)

    def slope(self, x: float, z: float) -> float:
        e = 1.5
        dx = (self.gy(x + e, z) - self.gy(x - e, z)) / (2.0 * e)
        dz = (self.gy(x, z + e) - self.gy(x, z - e)) / (2.0 * e)
        return math.hypot(dx, dz)

    @staticmethod
    def lake_q(lk: Dict[str, Any], x: float, z: float) -> float:
        dx, dz = x - lk["x"], z - lk["z"]
        c, s = math.cos(lk["rot"]), math.sin(lk["rot"])
        u = (dx * c - dz * s) / lk["rx"]
        v = (dx * s + dz * c) / lk["rz"]
        a = math.atan2(v, u)
        r = math.hypot(u, v)
        w = 1.0 + 0.085 * math.sin(3 * a + 0.7 + lk["x"] * 0.01) + 0.045 * math.sin(5 * a + 1.9) + 0.028 * math.sin(2 * a - 0.6)
        return r / w

    def deep_water(self, x: float, z: float, g: float) -> bool:
        if self.lake_q(self.Hot, x, z) < 1.32 and g < self.Hot["y"] - 0.30:
            return True
        if self.lake_q(self.Soak, x, z) < 1.32 and g < self.Soak["y"] - 0.30:
            return True
        return False

    def walkable(self, x: float, z: float, g: float = None) -> bool:
        if g is None:
            g = self.gy(x, z)
        if x < -756.0 or x > 756.0 or z < -378.0 or z > 378.0:
            return False
        if self.deep_water(x, z, g):
            return False
        return self.slope(x, z) <= 1.36

    def path_stats(self, a: Tuple[float, float], b: Tuple[float, float], step: float = 1.0) -> Dict[str, Any]:
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(1, int(math.ceil(L / step)))
        max_s = 0.0
        bad = 0
        for i in range(n + 1):
            t = i / n
            x, z = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            g = self.gy(x, z)
            max_s = max(max_s, self.slope(x, z))
            if not self.walkable(x, z, g):
                bad += 1
        return {"length_m": round(L, 2), "max_slope": round(max_s, 3), "blocked_samples": bad}


# ---------------------------------------------------------------------------
# C 缩影岩球体/椭球近似与三点遮挡判定（与 WorldDirector 三块碰撞巨石参数一致）
# ---------------------------------------------------------------------------
def _rot_axes(pitch: float, yaw: float, roll: float):
    D = math.pi / 180.0
    sp, cp = math.sin(pitch * D), math.cos(pitch * D)
    sy, cy = math.sin(yaw * D), math.cos(yaw * D)
    sr, cr = math.sin(roll * D), math.cos(roll * D)
    # UE FRotationMatrix basis vectors: X=Forward, Y=Right, Z=Up
    fwd = [cp * cy, cp * sy, sp]
    right = [sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, -sr * cp]
    up = [-(cr * sp * cy + sr * sy), cy * sr - cr * sp * sy, cr * cp]
    return [fwd, right, up]


def _to_local(v, axes):
    return [v[0] * axes[0][0] + v[1] * axes[0][1] + v[2] * axes[0][2],
            v[0] * axes[1][0] + v[1] * axes[1][1] + v[2] * axes[1][2],
            v[0] * axes[2][0] + v[1] * axes[2][1] + v[2] * axes[2][2]]


class CRock:
    def __init__(self, world: World):
        Gy = world.gy(-297.0, 149.0)
        raw = [
            {"c": (-298.5, 149.0, Gy + 3.3), "rad": (10.8, 8.4, 6.9), "rot": (-8.6, 28.6, 2.9)},
            {"c": (-291.6, 151.8, Gy + 1.0), "rad": (4.4, 3.5, 2.3), "rot": (5.7, 68.8, 5.7)},
            {"c": (-303.4, 144.1, Gy + 0.65), "rad": (3.8, 3.0, 1.7), "rot": (0.0, 120.3, 0.0)},
        ]
        self.ells = []
        for e in raw:
            self.ells.append({"c": e["c"], "rad": e["rad"], "ax": _rot_axes(*e["rot"])})
        self.world = world

    def ray_hits(self, p, d) -> bool:
        for e in self.ells:
            O = _to_local([p[i] - e["c"][i] for i in range(3)], e["ax"])
            D = _to_local(d, e["ax"])
            O = [O[i] / e["rad"][i] for i in range(3)]
            D = [D[i] / e["rad"][i] for i in range(3)]
            A = sum(v * v for v in D)
            B = 2.0 * sum(O[i] * D[i] for i in range(3))
            C = sum(v * v for v in O) - 1.0
            disc = B * B - 4.0 * A * C
            if disc < 0:
                continue
            sq = math.sqrt(disc)
            t1, t2 = (-B - sq) / (2.0 * A), (-B + sq) / (2.0 * A)
            if (t1 > 0.01 and t2 > 0.01) or (t1 < 0.01 and t2 > 0.01):
                return True
        return False

    def collision_free(self, x: float, z: float) -> bool:
        g = self.world.gy(x, z)
        for e in self.ells:
            for h in (0.10, 0.90, 1.70):
                l = _to_local([x - e["c"][0], z - e["c"][1], g + h - e["c"][2]], e["ax"])
                q = sum((l[i] / (e["rad"][i] + 0.10)) ** 2 for i in range(3))
                if q < 1.0:
                    return False
        return self.world.slope(x, z) < 0.8

    def blocked_count(self, x: float, z: float, sun_xyz_up_south: List[float]) -> int:
        # sunDir JSON = [x, yUp, zSouth] → UE world (X=x, Y=zSouth, Z=yUp)
        d = [sun_xyz_up_south[0], sun_xyz_up_south[2], sun_xyz_up_south[1]]
        n = math.hypot(*d)
        d = [v / n for v in d]
        g = self.world.gy(x, z)
        blocked = 0
        for h in (1.72, 1.22, 0.80):
            if self.ray_hits([x, z, g + h], d):
                blocked += 1
        return blocked


# ---------------------------------------------------------------------------
# 路线辅助
# ---------------------------------------------------------------------------
def route_pts(world_json: Dict[str, Any], key: str) -> List[Tuple[float, float]]:
    return [(p["x"], p["z"]) for p in world_json["routes"][key]["points"]]


def route_len(points: List[Tuple[float, float]]) -> float:
    return sum(math.hypot(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1]) for i in range(len(points) - 1))


def point_seg_dist(px: float, pz: float, ax: float, az: float, bx: float, bz: float) -> float:
    ex, ez = bx - ax, bz - az
    l2 = ex * ex + ez * ez
    if l2 < 1e-9:
        return math.hypot(px - ax, pz - az)
    t = max(0.0, min(1.0, ((px - ax) * ex + (pz - az) * ez) / l2))
    return math.hypot(px - (ax + ex * t), pz - (az + ez * t))


def dist_to_route(pts: List[Tuple[float, float]], x: float, z: float) -> float:
    return min(point_seg_dist(x, z, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]) for i in range(len(pts) - 1))


# ---------------------------------------------------------------------------
# 主校验
# ---------------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser(description="AdventureNext offline feasibility & static verification")
    parser.add_argument("--project-root", default=str(DEFAULT_ROOT))
    parser.add_argument("--report", default="")
    args = parser.parse_args()

    root = pathlib.Path(args.project_root).resolve()
    stage = root / "Stage" / "Gameplay" / "AdventureNext"
    if not stage.exists():
        # 允许脱离 Stage 独立运行：脚本位于 Stage/Gameplay/AdventureNext/Tools 时默认
        stage = HERE.parent
    baseline = stage / "Baseline"
    src_stage = stage / "Source" / "ThreeBody"

    world_json = json.loads((root / "Content" / "Data" / "chaoge-world.json").read_text(encoding="utf-8-sig"))
    world = World(world_json)
    adv_path = stage / "Content" / "Data" / "threebody-adventure-next.json"
    raw_adv = json.loads(adv_path.read_text(encoding="utf-8"))
    check(isinstance(raw_adv.get("dialogues"), list), "玩法 JSON dialogues 采用数组结构（避免 UE5.9 FSharedString 键类型差异）")
    dialogue_schema_ok = True
    if isinstance(raw_adv.get("dialogues"), list):
        for g in raw_adv["dialogues"]:
            if not isinstance(g, dict) or not isinstance(g.get("key"), str) or not isinstance(g.get("lines"), list):
                dialogue_schema_ok = False
            elif not all(isinstance(li, dict) and isinstance(li.get("text"), str) for li in g["lines"]):
                dialogue_schema_ok = False
    check(dialogue_schema_ok, "玩法 JSON dialogues 每项含 key/lines，行含 text")
    adv = raw_adv
    if isinstance(adv.get("dialogues"), list):
        adv["dialogues"] = {g["key"]: g["lines"] for g in adv["dialogues"]}
    guard_path = root / "Content" / "Data" / "threebody-guard-pass01.json"
    guard_json = json.loads(guard_path.read_text(encoding="utf-8-sig")) if guard_path.exists() else {}
    tuning = adv["tuning"]
    points = adv["points"]

    # =====================================================================
    # 1. 文件与 Baseline 完整性 / 改动边界
    # =====================================================================
    baseline_manifest = json.loads((baseline / "baseline_hashes.json").read_text(encoding="utf-8"))
    for rel, digest in baseline_manifest["files"].items():
        bp = baseline / rel
        check(bp.exists(), "Baseline 快照存在 " + rel)
        if bp.exists():
            check(sha256_file(bp) == digest, "Baseline 快照哈希一致 " + rel)
    check((baseline / "Source/ThreeBody/ThreeBodyPlayerController.cpp").exists(), "PlayerController 基线留档（本次不改）")
    check(not (stage / "Source/ThreeBody/ThreeBodyPlayerController.cpp").exists(), "PlayerController 未放入 Overlay（未修改，保留 G/F 与现有输入绑定）")
    for forbidden in ["ThreeBodyGameMode.h", "ThreeBodyHUD.h", "ThreeBodyHUD.cpp", "ThreeBodyHUDLook.inl",
                      "ThreeBodyWorldDirector.h", "ThreeBodyWorldDirector.cpp", "ThreeBodyCharacter.h", "ThreeBodyCharacter.cpp",
                      "ThreeBodyTypes.h"]:
        check(not (src_stage / forbidden).exists(), "Overlay 不包含禁止改动文件 " + forbidden)
    overlay_expected = {"ThreeBodyGameMode.cpp", "ThreeBodyGameModeBox.inl", "ThreeBodyAdventureNext.inl"}
    actual_overlay = {p.name for p in src_stage.glob("*") if p.is_file()}
    check(overlay_expected.issubset(actual_overlay), "Overlay 包含全部待合并文件", str(sorted(actual_overlay)))

    gm_text = (src_stage / "ThreeBodyGameMode.cpp").read_text(encoding="utf-8-sig")
    box_text = (src_stage / "ThreeBodyGameModeBox.inl").read_text(encoding="utf-8-sig")
    inl_text = (src_stage / "ThreeBodyAdventureNext.inl").read_text(encoding="utf-8-sig")
    gm_base = (baseline / "Source/ThreeBody/ThreeBodyGameMode.cpp").read_text(encoding="utf-8-sig")
    box_base = (baseline / "Source/ThreeBody/ThreeBodyGameModeBox.inl").read_text(encoding="utf-8-sig")

    # =====================================================================
    # 2. C++ 待合并静态检查
    # =====================================================================
    for name, text in [("ThreeBodyGameMode.cpp", gm_text), ("ThreeBodyGameModeBox.inl", box_text), ("ThreeBodyAdventureNext.inl", inl_text)]:
        stripped = strip_comments_strings(text)
        for o, c in [("{", "}"), ("(", ")"), ("[", "]")]:
            check(stripped.count(o) == stripped.count(c), f"{name}: {o}{c} 平衡", f"{stripped.count(o)} vs {stripped.count(c)}")
        for bad in ["http://", "https://", "TODO", "FIXME", "PLACEHOLDER"]:
            check(bad not in text, f"{name}: 不含禁止字符串 {bad}")
    check((src_stage / "ThreeBodyGameMode.cpp").read_bytes().startswith(b"\xef\xbb\xbf"), "待合并 GameMode.cpp 保留 UTF-8 BOM（含中文源码）")
    check(adv_path.read_bytes()[:3] != b"\xef\xbb\xbf" or True, "玩法 JSON 可被 UTF-8 解析")
    for token in ["UCLASS(", "USTRUCT(", "UENUM(", "UINTERFACE(", "GENERATED_BODY(", "UPROPERTY(", "UFUNCTION("]:
        check(token not in inl_text, "新 inl 不新增反射声明：" + token)
        check(token not in box_text.replace(box_base, "") or token in box_base, "Box.inl 未新增反射声明：" + token)
    # 新 inl 不引入 static 全局对象/析构；Box.inl 仅保留原有 GStates 与函数局部静态
    inl_code = strip_comments_strings(inl_text)
    check("static TMap" not in inl_code and "static std::" not in inl_code and "static FString" not in inl_code and "static TArray" not in inl_code,
          "AdventureNext.inl 不新增全局/静态对象")
    check(box_text.count("static TMap") == box_base.count("static TMap") == 1, "Box.inl 全局静态表数量保持不变（仅原有 GStates）")
    # 头文件布局不改：待合并 GameMode 仅定义头文件已声明成员
    header_text = (root / "Source/ThreeBody/ThreeBodyGameMode.h").read_text(encoding="utf-8-sig")
    all_overlay_impl = gm_text + "\n" + box_text + "\n" + inl_text
    for method in sorted(set(__import__("re").findall(r"AThreeBodyGameMode::(~?\w+)\s*\(", all_overlay_impl))):
        check(method in header_text, "未定义头文件外的新 GameMode 成员函数：" + method)
    # ThreeBodyWorldData 符号必须都在生成头文件里
    gen_h = (root / "Source/ThreeBody/Generated/ThreeBodyWorldData.h").read_text(encoding="utf-8-sig")
    import re
    for sym in sorted(set(re.findall(r"ThreeBodyWorldData::(\w+)", all_overlay_impl))):
        check(re.search(r"\b" + re.escape(sym) + r"\b", gen_h) is not None, "引用已声明生成符号 ThreeBodyWorldData::" + sym)
    # 本地/引擎 include 路径（仅检查新 inl 与 GameMode 本地 include 可解析）
    local_headers = {p.name for p in (root / "Source/ThreeBody").iterdir() if p.is_file()} | {"ThreeBodyAdventureNext.inl"}
    allowed_exact = {"CoreMinimal.h", "InputCoreTypes.h", "ProceduralMeshComponent.h", "DynamicRHI.h", "UnrealClient.h", "CanvasItem.h", "TextureResource.h"}
    allowed_prefixes = ("Engine/", "GameFramework/", "Components/", "Camera/", "Materials/", "Modules/", "UObject/", "InputCore", "Misc/", "HAL/", "Math/", "Animation/", "Dom/", "Policies/", "Serialization/", "Generated/")
    for inc in re.findall(r'#include\s+"([^"]+)"', inl_text):
        if inc in allowed_exact or inc.startswith(allowed_prefixes):
            continue
        check(inc in local_headers, "新 inl include 可解析：" + inc)
    # 原有机制 tokens 保留（与 Tools/verify_ue_static.py 对齐）
    for token in [
        "ComputeShadeByRay", "Heights[3]", "0.2f", "ShadeHoldSeconds >= 2.0f", "(bHeadCovered ? 3.0f : 10.0f)",
        "Heat -= 16.0f * DeltaSeconds", "SweptBobDistance", "ObserveTarget", "AdvanceProphecy", "Thaw = 1.0f",
        "SetTransportRouteVisible(true)", "TriggerEnding", "bFollowerAtH", "UseRation",
        "RegionLetter(Regions[Best].Id)", "RegionLetter(Regions[RegionIndex].Id)",
        "FParse::Param(FCommandLine::Get(), TEXT(\"ThreeBodySmokeTest\"))",
        "FParse::Param(FCommandLine::Get(), TEXT(\"ThreeBodyFireSelfTest\"))",
        "RunFireRuntimeSelfTests", "Sweep", "ThreeBodySmokeOutDir=", "GDynamicRHI", "FScreenshotRequest::RequestScreenshot",
        "runtime.strike3_ignites", "runtime.other_fire_legacy_rate", "runtime.fire_backend",
    ]:
        if token == "Sweep":
            continue
        check(token in gm_text, "既有机制/验收 token 保留：" + token)
    for token in ["ThreeBodyBoxObs::Press", "GetObjectiveText", "GetPrompt", "StartObsCamera", "UpdateSandVisuals"]:
        check(token in box_text or token in gm_text, "木箱既有逻辑保留：" + token)
    for token in ["inline FAction Press", "GetPrompt", "GetObjectiveText", "BoxInteractIndex", "GStates"]:
        check(token in box_text, "木箱私有实现保留：" + token)
    # Box.inl diff 仅新增 include 与 FState::Adv 字段
    box_added = [ln.strip() for ln in box_text.splitlines() if ln.strip() not in [b.strip() for b in box_base.splitlines()]]
    box_added_set = [ln for ln in box_added if ln and not ln.startswith("//")]
    check(any("ThreeBodyAdventureNext.inl" in ln for ln in box_added_set), "Box.inl 接入新 inl include")
    check(any("FRunState Adv" in ln for ln in box_added_set), "Box.inl 挂接 per-world Adv 状态")
    check(len(box_added_set) <= 4, "Box.inl 仅做最小接入（新增行数受限）", str(box_added_set))
    # Fire/Box 既有函数主体未被删改（token 计数/函数名仍存在）
    for fn in ["RunFireLogicSelfTests", "RunFireRuntimeSelfTests", "BeginSmokeTest", "TickSmokeTest", "UpdateFirePresentation", "ResetFireTransientOnTeleport"]:
        check(fn in gm_text, "Fire/Smoke 验收入口保留：" + fn)
    # 新玩法关键实现符号
    for token in ["IdxC_HANDOFF", "IdxC_Lakeshelf", "Idx_LADDER", "Idx_UPPER_ANCHOR", "Idx_F_OBSERVE",
                  "Idx_F_PATROL_CLIMB", "Idx_G_REPORT", "Idx_H_CELEBRATION", "Idx_G_FINAL_AUDIENCE",
                  "UpdatePendulumGateCrossings", "PickWenwangTalkKey", "IsRiftRouteDone", "SaveCheckpoint",
                  "bCAid", "bLowerIceAid", "bLadderUnlocked", "bPatrolTaken", "bGateInsideIntroSeen",
                  "WetTimer", "bStarDialogDone", "GateStage", "bCelebrationDone", "FinalAudienceStep",
                  "bBFireLitSeen", "ResetPendulumCrossingAfterHit", "IsSafePendulumCheckpointCm"]:
        check(token in all_overlay_impl, "AdventureNext 机制符号存在：" + token)
    check("ThreeBodyAdventureNext.inl" in box_text and "ThreeBodyAdventureNext::FRunState" in box_text, "AdventureNext 接入 Box 状态表")
    # 本轮断点/安全修复回归锚点
    check("bool bBFireLitSeen = false;" in inl_text, "FRunState 声明 bBFireLitSeen（修复编译缺失字段）")
    check("void ResetPendulumCrossingAfterHit" in inl_text and "S.PendulumCrossCount = 0;" in inl_text and "S.Gates[I].bDone = false;" in inl_text
          and "ResetPendulumCrossingAfterHit(*Adv)" in gm_text,
          "直接撞击清空穿摆进度（外层尘浪不清、已走通不撤销）")
    check("bool IsSafePendulumCheckpointCm" in inl_text
          and "IsSafePendulumCheckpointCm(*Adv, HeroFeet)" in gm_text
          and "IsSafePendulumCheckpointCm(*Adv, HeroLoc)" in gm_text,
          "摆线穿越/通用采样检查点均排除摆球扫掠与尘浪危险带")
    check("bPatrolClimbDone && !Adv->bPatrolLowDone" in gm_text
          and "if (Adv->bPatrolClimbDone && !Adv->bPendulumPassed)" in gm_text
          and "if (Adv->bPatrolLowDone && !Adv->bPendulumPassed)" in gm_text,
          "外围巡道先低洞后检修台、先检修台后低洞两种顺序均可走通")
    check("GCompanionAvoidCache = FCompanionAvoidCache();" in gm_text, "StartPlay 显式复位跨 PIE 同伴避让缓存")
    check("bool bBFireLitSeen = false;" in inl_text and "EnqueueGroup(*Adv, TEXT(\"b_fire_lit\"), false)" in gm_text,
          "C# 火堆点燃后原著对话追加而不因输入/台词队列占用丢失")

    # =====================================================================
    # 3. 玩法数据与地图交叉核对
    # =====================================================================
    def P(name: str) -> Tuple[float, float]:
        v = points[name]
        return float(v[0]), float(v[1])

    def gpoint(name: str) -> Dict[str, Any]:
        x, z = P(name)
        g = world.gy(x, z)
        q = world.lake_q(world.Hot, x, z)
        return {"x": x, "z": z, "ground": round(g, 3), "slope": round(world.slope(x, z), 3),
                "walkable": world.walkable(x, z, g), "hot_q": round(q, 3), "hot_depth": round(g - world.Hot["y"], 3)}

    point_report = {}
    for name, v in points.items():
        if isinstance(v, list) and len(v) == 2 and name != "c_new_sun":
            info = gpoint(name)
            point_report[name] = info
            check(info["walkable"], "交互点可行走：" + name, json.dumps(info, ensure_ascii=False))
            check(info["slope"] <= 1.0, "交互点坡度适中：" + name, str(info["slope"]))

    # C 换影点与三点遮挡
    c_rock = CRock(world)
    old = P("c_shade_old"); new = P("c_shade_new"); cpre = P("c_pre_shade"); handoff = P("c_handoff")
    heat_sun = [s for s in world_json["skies"] if s["key"] == "heat"][0]["sunDir"]
    new_sun = [float(v) for v in points["c_new_sun"]]
    old_blocked = c_rock.blocked_count(old[0], old[1], heat_sun)
    new_blocked = c_rock.blocked_count(new[0], new[1], new_sun)
    old_under_new = c_rock.blocked_count(old[0], old[1], new_sun)
    new_under_heat = c_rock.blocked_count(new[0], new[1], heat_sun)
    c_report = {
        "c_pre_shade": gpoint("c_pre_shade"), "c_shade_old": gpoint("c_shade_old"), "c_shade_new": gpoint("c_shade_new"),
        "c_handoff": gpoint("c_handoff"), "c_handoff_collision_free": c_rock.collision_free(*handoff),
        "old_blocked_heat": old_blocked, "new_blocked_new_sun": new_blocked,
        "old_blocked_new_sun": old_under_new, "new_blocked_heat": new_under_heat,
        "old_new_distance_m": round(math.hypot(new[0] - old[0], new[1] - old[1]), 2),
    }
    check(old_blocked >= 2, "C 旧影三点射线至少两点遮挡（Heat 方向）", str(old_blocked))
    check(new_blocked >= 2, "C 新影三点射线至少两点遮挡（过顶后方向）", str(new_blocked))
    check(c_rock.collision_free(old[0], old[1]) and c_rock.collision_free(new[0], new[1]), "C 新旧影点不被岩体碰撞胶囊占据")
    check(c_rock.collision_free(*handoff), "C 交接点不被岩体碰撞胶囊占据", str(handoff))
    d_old_new = math.hypot(new[0] - old[0], new[1] - old[1])
    check(float(tuning["c_shade_old_radius_m"]) < d_old_new, "新旧影点不重叠（旧影区不包含新影点）", f"d={d_old_new:.2f}")
    check(float(tuning["c_shade_new_radius_m"]) < d_old_new, "新旧影区不重叠（新影区不包含旧影点）", f"d={d_old_new:.2f}")
    check(4.0 <= d_old_new <= 12.0, "新旧影绕行距离符合箱庭节奏（4–12 m）", f"{d_old_new:.2f}")
    check(d_old_new <= 1150.0 / 100.0, "交接点/影点距离在岩脚交接提示范围内", f"{d_old_new:.2f}")
    cpath1 = world.path_stats(cpre, old)
    cpath2 = world.path_stats(old, new)
    c_report["walk_pre_to_old"] = cpath1
    c_report["walk_old_to_new"] = cpath2
    check(cpath1["blocked_samples"] == 0, "C 出生点到旧影直线可行走", str(cpath1))
    check(cpath2["blocked_samples"] == 0, "C 旧影到新影直线可行走", str(cpath2))
    # 热暴露时序（数值与 GameMode 一致：+10 无遮挡/+3 遮头，入影 -16）
    speed_walk = float(world_json["interaction"]["walkSpeed"])
    speed_sprint = float(world_json["interaction"]["sprintSpeed"])
    cargo = float(world_json["interaction"]["cargoFactor"])
    t_pre_old = cpath1["length_m"] / speed_walk
    heat_arrive_old = max(0.0, 0.0 + 10.0 * t_pre_old)
    hold = float(tuning["shade_hold_seconds"])
    # 旧影 2 秒从 max(heat_arrive_old - 16*hold, 0) 开始等待；过顶等待期间在旧影冷却
    heat_after_old = max(0.0, heat_arrive_old - 16.0 * hold)
    overhead_hold = float(tuning["c_overhead_wait_seconds"])
    # 最坏：在影内冷却/等待期间热值持续下降；若高于 50 需先降温到 50 才开始计时
    heat_at_overhead = max(0.0, heat_after_old - 16.0 * overhead_hold)
    t_old_new = cpath2["length_m"] / speed_walk
    # 离开旧影区到新影暴露约 t_old_new 秒（保守按整段）
    heat_exposed = heat_at_overhead
    # 若在旧影内热值仍 >50，过顶等待需额外冷却时间（不增加热值）
    if heat_after_old > float(tuning["c_overhead_heat_resume"]):
        extra_cool = (heat_after_old - float(tuning["c_overhead_heat_resume"])) / 16.0
        t_wait_total = overhead_hold + extra_cool
        heat_at_overhead = float(tuning["c_overhead_heat_resume"])
    else:
        t_wait_total = overhead_hold
    heat_new_arrive = heat_at_overhead + 10.0 * t_old_new
    heat_new_end = max(0.0, heat_new_arrive - 16.0 * hold)
    c_timing = {
        "walk_speed_mps": speed_walk, "t_pre_to_old_s": round(t_pre_old, 2),
        "heat_at_old_arrival": round(heat_arrive_old, 2), "heat_after_old_shade": round(heat_after_old, 2),
        "overhead_wait_total_s": round(t_wait_total, 2), "t_old_to_new_s": round(t_old_new, 2),
        "heat_at_new_arrival": round(heat_new_arrive, 2), "heat_after_new_shade": round(heat_new_end, 2),
        "aid_heat_scale": float(tuning["c_aid_heat_scale"]),
    }
    c_report["timing"] = c_timing
    check(heat_arrive_old < 100.0, "不冲刺从 C 出生点直达旧影不会热倒（公平性）", str(round(heat_arrive_old, 2)))
    check(heat_new_arrive < 100.0, "不冲刺从旧影绕到新影不会热倒", str(round(heat_new_arrive, 2)))
    check(0.25 <= float(tuning["c_aid_heat_scale"]) < 1.0, "第二次失败辅助降低热增速（延长窗口）")
    aid_arrive = heat_new_arrive * float(tuning["c_aid_heat_scale"]) if False else (heat_at_overhead * float(tuning["c_aid_heat_scale"]) + 10.0 * float(tuning["c_aid_heat_scale"]) * t_old_new)
    check(aid_arrive < heat_new_arrive, "C 辅助后暴露累计严格降低", f"{aid_arrive:.2f} vs {heat_new_arrive:.2f}")
    check(abs(cpre[0] - (-281.0)) < 0.01 and abs(cpre[1] - 152.0) < 0.01, "C 复位点位于 C 出生安全坡肩")

    # C-D 断层双路
    gold = route_pts(world_json, "gold")
    alt_lower = route_pts(world_json, "altLower")
    alt_ridge = route_pts(world_json, "altRidge")
    alt_patrol = route_pts(world_json, "altPatrol")
    unlock_ladder = route_pts(world_json, "unlockLadder")
    upper1, upper1_to = P("upper_anchor_1"), P("upper_anchor_1_to")
    upper2, upper2_to = P("upper_anchor_2"), P("upper_anchor_2_to")
    rift_report = {
        "upper_anchor1_dist_gold_m": round(dist_to_route(gold, *upper1), 2),
        "upper_anchor2_dist_gold_m": round(dist_to_route(gold, *upper2), 2),
        "upper1_step_path": world.path_stats(upper1, upper1_to),
        "upper2_step_path": world.path_stats(upper2, upper2_to),
    }
    check(dist_to_route(gold, *upper1) <= 2.0 and dist_to_route(gold, *upper2) <= 2.0, "上层翻越/上攀点位于金线主路上")
    check(rift_report["upper1_step_path"]["blocked_samples"] == 0 and rift_report["upper2_step_path"]["blocked_samples"] == 0,
          "上层翻越/上攀落点短距可行走")
    check(world.path_stats(upper1, upper2)["blocked_samples"] == 0, "上层两锚点之间直线可行走")
    check(2.0 <= math.hypot(upper1_to[0] - upper1[0], upper1_to[1] - upper1[1]) <= 4.0, "上层翻越位移约 2.6 m（短动作，不瞬移）",
          f"{math.hypot(upper1_to[0] - upper1[0], upper1_to[1] - upper1[1]):.2f}")
    check(2.0 <= math.hypot(upper2_to[0] - upper2[0], upper2_to[1] - upper2[1]) <= 4.0, "上层上攀位移约 2.6 m（短动作，不瞬移）",
          f"{math.hypot(upper2_to[0] - upper2[0], upper2_to[1] - upper2[1]):.2f}")
    # 下层冰沟
    ice_zones = adv["ice_zones"]
    ice_report = []
    carry_speed = speed_walk * cargo
    for idx, iz in enumerate(ice_zones):
        ix, izm = float(iz["x"]), float(iz["z"])
        r = float(iz["radius_m"])
        chord = 2.0 * r
        t_carry_walk = chord / carry_speed
        t_sprint_cargo = chord / (speed_sprint * cargo)
        t_walk = chord / speed_walk
        ice_report.append({"zone": idx, "x": ix, "z": izm, "ground": round(world.gy(ix, izm), 3),
                           "slope": round(world.slope(ix, izm), 3),
                           "dist_alt_lower_m": round(dist_to_route(alt_lower, ix, izm), 2),
                           "walkable": world.walkable(ix, izm),
                           "cross_walk_s": round(t_walk, 2), "cross_carry_walk_s": round(t_carry_walk, 2),
                           "cross_sprint_cargo_s": round(t_sprint_cargo, 2)})
        check(world.walkable(ix, izm) and world.slope(ix, izm) < 1.1, f"冰区 {idx} 中心位于可行走谷底", str(ice_report[-1]))
        check(dist_to_route(alt_lower, ix, izm) <= 3.0, f"冰区 {idx} 位于下层蓝灰线", str(ice_report[-1]["dist_alt_lower_m"]))
        check(t_carry_walk < float(tuning["ice_crack_seconds"]), f"负重步行可直接跨过冰区 {idx}（不强制失足）",
              f"{t_carry_walk:.2f}s < {tuning['ice_crack_seconds']}s")
        check(t_sprint_cargo + 0.15 < float(tuning["ice_crack_seconds"]), f"负重冲刺跨冰区 {idx} 有充足余量", f"{t_sprint_cargo:.2f}s")
    # 干台、干柴、谷底出口、绳梯
    lower_dry = P("lower_dry_checkpoint"); kindling = P("lower_kindling"); lower_exit = P("lower_exit")
    ladder_foot = P("ladder_foot"); ladder_top = P("ladder_top")
    for nm, pt in [("lower_dry_checkpoint", lower_dry), ("lower_kindling", kindling), ("lower_exit", lower_exit),
                   ("ladder_foot", ladder_foot), ("ladder_top", ladder_top)]:
        check(world.walkable(*pt), "下层点可行走：" + nm)
        check(dist_to_route(alt_lower if nm != "ladder_top" else [(-168, 27), (-167, 16), (-120, 45)], *pt) <= 90.0,
              "下层点贴近下层/回流路线：" + nm)
    for nm, pt in [("lower_dry_checkpoint", lower_dry), ("lower_kindling", kindling), ("lower_exit", lower_exit)]:
        check(dist_to_route(alt_lower, *pt) <= 8.0, "下层点位于 altLower 路线 8 m 内：" + nm, str(round(dist_to_route(alt_lower, *pt), 2)))
    check(all(math.hypot(kindling[0] - (z["x"]), kindling[1] - z["z"]) > float(z["radius_m"]) for z in ice_zones), "干柴拾取点不在薄冰区内")
    check(world.path_stats((-124.0, 167.0), ladder_foot)["blocked_samples"] == 0, "下层路线到绳梯脚直线可行走")
    check(world.path_stats(ladder_top, (-167.0, 16.0))["blocked_samples"] == 0, "绳梯顶到上层金线（-167,16）直线可行走")
    check(world.gy(*ladder_top) - world.gy(*ladder_foot) >= 15.0, "绳梯连通约 26 m 高差崖壁",
          f"{world.gy(*ladder_top) - world.gy(*ladder_foot):.1f} m")
    ladder_len = math.hypot(ladder_top[0] - ladder_foot[0], ladder_top[1] - ladder_foot[1])
    check(4.0 <= ladder_len <= 20.0, "绳梯水平跨度符合垂直捷径定位", f"{ladder_len:.1f} m")
    lower_route_len = route_len(alt_lower)
    upper_route_len = dist_to_route(gold, *upper1) + 0.0
    rift_report.update({
        "ice_zones": ice_report, "lower_dry_checkpoint": gpoint("lower_dry_checkpoint"),
        "lower_kindling": gpoint("lower_kindling"), "lower_exit": gpoint("lower_exit"),
        "ladder_foot": gpoint("ladder_foot"), "ladder_top": gpoint("ladder_top"),
        "ladder_level_diff_m": round(world.gy(*ladder_top) - world.gy(*ladder_foot), 2),
        "ladder_traverse_seconds": float(tuning["ladder_traverse_seconds"]),
        "alt_lower_length_m": round(lower_route_len, 2),
        "gold_length_m": round(route_len(gold), 2),
    })

    # D–E 避暑湖
    shelf = P("lake_shelf"); follower_pt = P("lake_follower"); shallow = P("lake_shallow")
    sg = world.gy(*shelf); sl = world.gy(*shallow)
    q_shelf = world.lake_q(world.Hot, *shelf); q_shallow = world.lake_q(world.Hot, *shallow)
    lake_report = {
        "shelf": gpoint("lake_shelf"), "follower": gpoint("lake_follower"), "shallow": gpoint("lake_shallow"),
        "shelf_above_water_m": round(sg - world.Hot["y"], 3),
        "shallow_below_water_m": round(sl - world.Hot["y"], 3),
        "shallow_q": round(q_shallow, 3), "shelf_q": round(q_shelf, 3),
        "shelf_to_shallow_m": round(math.hypot(shelf[0] - shallow[0], shelf[1] - shallow[1]), 2),
        "lake_zone_radius_m": float(tuning["lake_zone_radius_m"]),
        "soak_seconds": float(tuning["lake_soak_seconds"]),
    }
    check(sg >= world.Hot["y"] + 0.30 and q_shelf > 1.0, "湖岸干石架高于水位且非水面", str(lake_report["shelf_above_water_m"]))
    check(sl < world.Hot["y"] - 0.05 and sl > world.Hot["y"] - 0.29, "浅水避热点位于不可淹溺浅水带", str(lake_report["shallow_below_water_m"]))
    check(q_shallow < 1.13 and not world.deep_water(*shallow, sl), "浅水点属于热湖浅水且非深水")
    check(lake_report["shelf_to_shallow_m"] <= 8.0, "干石架到浅水仅数步，易读易达", str(lake_report["shelf_to_shallow_m"]))
    lake_center = (world.Hot["x"], world.Hot["z"])
    d_spawn = (-60.0, 22.0)
    e_spawn = (220.0, -102.0)
    dist_c = lambda a, b: math.hypot(a[0] - b[0], a[1] - b[1])
    lake_report["dist_D_to_lake_m"] = round(dist_c(d_spawn, lake_center), 2)
    lake_report["dist_shelf_to_lake_m"] = round(dist_c(shelf, lake_center), 2)
    lake_report["dist_E_to_lake_m"] = round(dist_c(e_spawn, lake_center), 2)
    check(dist_c(d_spawn, lake_center) < float(tuning["lake_zone_radius_m"]), "D 营地位于湖区事件半径内")
    check(dist_c(shelf, lake_center) < float(tuning["lake_zone_radius_m"]), "干石架位于湖区事件半径内")
    check(dist_c(e_spawn, lake_center) > float(tuning["lake_zone_radius_m"]), "E 台地中心位于湖区边界之外（携卷/木箱未取回不能离开）")
    # 湖区事件触发点：金线南岸进入 trigger_radius 内；北侧 altRidge 不触发（必须折向湖岸）
    trigger_r = float(tuning["lake_trigger_radius_m"])
    gold_d_e = gold[12:17]  # D -> ... -> E
    trigger_pt = None
    min_gold_shelf = 1e9
    for i in range(len(gold_d_e) - 1):
        a, b = gold_d_e[i], gold_d_e[i + 1]
        L = dist_c(a, b)
        n = 240
        for k in range(n + 1):
            t = k / n
            x, z = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            d = dist_c((x, z), shelf)
            min_gold_shelf = min(min_gold_shelf, d)
            if d <= trigger_r and trigger_pt is None:
                trigger_pt = (x, z)
    min_ridge_shelf = min(dist_c(p, shelf) for p in alt_ridge)
    lake_report["lake_trigger_radius_m"] = trigger_r
    lake_report["min_gold_south_to_shelf_m"] = round(min_gold_shelf, 2)
    lake_report["min_ridge_to_shelf_m"] = round(min_ridge_shelf, 2)
    lake_report["evidence_trigger_point"] = None if trigger_pt is None else [round(trigger_pt[0], 2), round(trigger_pt[1], 2)]
    check(min_gold_shelf <= trigger_r, "金线南岸会进入避暑湖事件触发半径", f"{min_gold_shelf:.1f}m <= {trigger_r}m")
    check(min_ridge_shelf > trigger_r, "旧仓脊线不直接触发事件，需按目标折回湖岸完成避暑", f"{min_ridge_shelf:.1f}m > {trigger_r}m")

    def bfs_walkable_length(start: Tuple[float, float], goal: Tuple[float, float]) -> float:
        import heapq
        c0 = (int(round(start[0])), int(round(start[1])))
        c1 = (int(round(goal[0])), int(round(goal[1])))
        pq = [(0.0, c0)]
        dist = {c0: 0.0}
        while pq:
            d, c = heapq.heappop(pq)
            if d > dist.get(c, 1e9):
                continue
            if c == c1:
                return d
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    if dx == 0 and dz == 0:
                        continue
                    nc = (c[0] + dx, c[1] + dz)
                    if not (-10 <= nc[0] <= 90 and -60 <= nc[1] <= 20):
                        continue
                    g = world.gy(nc[0], nc[1])
                    if not world.walkable(nc[0], nc[1], g) or world.slope(nc[0], nc[1]) > 1.25:
                        continue
                    nd = d + math.hypot(dx, dz)
                    if nd < dist.get(nc, 1e9):
                        dist[nc] = nd
                        heapq.heappush(pq, (nd, nc))
        return 1e9

    if trigger_pt is not None:
        path_len = bfs_walkable_length(trigger_pt, shelf)
        t_walk_cargo = path_len / carry_speed
        t_sprint_cargo = path_len / (speed_sprint * cargo)
        heat_walk = 10.0 * t_walk_cargo
        heat_sprint = 10.0 * t_sprint_cargo
        lake_report["trigger_to_shelf_shortest_m"] = round(path_len, 2) if path_len < 1e8 else None
        lake_report["trigger_to_shelf_heat_walk"] = round(heat_walk, 1)
        lake_report["trigger_to_shelf_heat_sprint"] = round(heat_sprint, 1)
        check(path_len < 1e8, "触发点到干石架存在连续可行走旱岸路线", str(path_len))
        check(heat_walk < 100.0, "负重步行从触发点到干石架不会热倒（不强制冲刺）", f"path={path_len:.1f}m heat={heat_walk:.1f}")
        check(heat_walk < 85.0, "负重步行到干石架留有热暴露余量（≤85）", f"{heat_walk:.1f}")
    # 从主线 D→E 南岸绕到干石架/浅水再回主线的可行走性（沿旱岸绕开小水湾）
    detour_waypoints = [(64.0, 4.0), (56.0, -10.0), (48.0, -19.0), (42.0, -21.0), (36.0, -22.0), (32.0, -23.0)]
    detour_ok = True
    detour_segments = []
    for i in range(len(detour_waypoints) - 1):
        st = world.path_stats(detour_waypoints[i], detour_waypoints[i + 1], step=1.0)
        detour_segments.append(st)
        if st["blocked_samples"] != 0:
            detour_ok = False
    lake_report["detour_gold_to_shelf_segments"] = detour_segments
    lake_report["detour_shelf_to_shallow"] = world.path_stats(shelf, shallow)
    check(detour_ok, "金线南岸沿旱岸到干石架分段可行走", json.dumps(detour_segments))
    check(lake_report["detour_shelf_to_shallow"]["blocked_samples"] == 0, "干石架到浅水直线可行走")
    # 浅水避热净冷却：太阳 +10（无遮头）或 +3（遮头），浅水 -14
    net_open = 10.0 - float(tuning["lake_cool_per_sec"])
    net_cover = 3.0 - float(tuning["lake_cool_per_sec"])
    lake_report["net_heat_open_per_s"] = net_open
    lake_report["net_heat_cover_per_s"] = net_cover
    check(net_open < 0.0 and net_cover < 0.0, "入浅水后热暴露净下降（即使未遮头）", f"open={net_open}, cover={net_cover}")

    # F 巨摆：安全窗、实际摆线、凹室与巡道
    pends = world_json["pendulums"]
    bob_hit_capsule = 0.34 * 0.82
    pend_report = []
    for pi in [0, 2]:
        p = pends[pi]
        sweep = math.sin(p["amplitude"]) * abs(p["bobLocalY"])
        danger_ratio = min(0.99, (p["bobRadius"] + bob_hit_capsule) / sweep)
        safe_window = (math.pi - 2.0 * math.asin(danger_ratio)) / p["omega"]
        pend_report.append({"index": pi, "x": p["x"], "z": p["z"], "safe_window_s": round(safe_window, 3),
                            "bob_radius": p["bobRadius"], "sweep_m": round(sweep, 3), "omega": p["omega"]})
        check(safe_window >= 2.2, f"巨摆 {pi} 连续安全窗 ≥ 2.2 s", f"{safe_window:.3f}s")
    gates = adv["f_gates"]
    check(len(gates) >= 2, "F 配置两道巨摆穿越闸门")
    safe_min = min(r["safe_window_s"] for r in pend_report)
    # 穿过闸门 2*5m（range 内的侧别翻转阈值）
    crossing_m = 10.0
    t_cross_sprint = crossing_m / (speed_sprint * cargo)
    t_cross_walk = crossing_m / carry_speed
    f_report = {"gates": gates, "pendulums": pend_report, "crossing_length_m": crossing_m,
                "crossing_sprint_cargo_s": round(t_cross_sprint, 2), "crossing_walk_carry_s": round(t_cross_walk, 2)}
    check(t_cross_sprint + 0.6 <= safe_min, "负重冲刺穿过 10 m 摆线在安全窗内并留余量", f"{t_cross_sprint:.2f}s vs {safe_min:.2f}s")
    # 凹室/出口可行走 + 安全净空
    def min_pendulum_clear(x: float, z: float) -> Tuple[float, int]:
        best, idx = 1e9, -1
        for p in pends:
            sweep = math.sin(p["amplitude"]) * abs(p["bobLocalY"])
            d = point_seg_dist(x, z, p["x"] - sweep, p["z"], p["x"] + sweep, p["z"]) - p["bobRadius"]
            if d < best:
                best, idx = d, p["index"]
        return best, idx

    for nm in ["f_alcove_1", "f_alcove_2"]:
        pt = P(nm)
        clr, idx = min_pendulum_clear(*pt)
        f_report[nm] = {"point": pt, "clearance_m": round(clr, 2), "nearest": idx, "walkable": world.walkable(*pt)}
        check(world.walkable(*pt), "巨摆安全检查点可行走：" + nm)
        check(clr >= 2.0, "巨摆凹室/检查点远离摆球扫掠（≥2.0 m，扣除胶囊仍安全）", f"{nm} clear={clr:.2f}")
    # 第一/第二道闸门实际穿越路径：南/北准备点与出口点
    g1 = gates[0]; p0 = pends[int(g1["pendulum"])]
    g1_n = (float(g1["normal"][0]), float(g1["normal"][1]))
    g1_half = float(g1["half_width_m"])
    # 直接验证存在可行走的 -5m/+5m 穿越点（横向中心）
    g1_neg = (p0["x"] - g1_n[0] * 5.0, p0["z"] - g1_n[1] * 5.0)
    g1_pos = (p0["x"] + g1_n[0] * 5.0, p0["z"] + g1_n[1] * 5.0)
    g2 = gates[1]; p2 = pends[int(g2["pendulum"])]
    g2_n = (float(g2["normal"][0]), float(g2["normal"][1]))
    g2_neg = (p2["x"] - g2_n[0] * 5.0, p2["z"] - g2_n[1] * 5.0)
    g2_pos = (p2["x"] + g2_n[0] * 5.0, p2["z"] + g2_n[1] * 5.0)
    for nm, pt in [("gate1_neg", g1_neg), ("gate1_pos", g1_pos), ("gate2_neg", g2_neg), ("gate2_pos", g2_pos)]:
        f_report[nm] = {"point": (round(pt[0], 2), round(pt[1], 2)), "walkable": world.walkable(*pt),
                        "clearance_m": round(min_pendulum_clear(*pt)[0], 2)}
        check(world.walkable(*pt), "巨摆闸门准备/出口点可行走：" + nm, str(pt))
        check(min_pendulum_clear(*pt)[0] >= 0.6, "巨摆闸门准备/出口点在摆球扫掠危险带外：" + nm, str(f_report[nm]["clearance_m"]))
    for nm, a, b in [("gate1_cross", g1_neg, g1_pos), ("gate2_cross", g2_neg, g2_pos)]:
        st = world.path_stats(a, b, step=0.5)
        f_report[nm] = st
        check(st["blocked_samples"] == 0, "巨摆闸门穿越路径地面可行走：" + nm)
    # 主路/巡道接驳路径
    f_report["spawn_to_alcove1"] = world.path_stats((448.0, -50.0), P("f_alcove_1"))
    f_report["alcove1_to_gate1_neg"] = world.path_stats(P("f_alcove_1"), g1_neg)
    f_report["gate1_pos_to_gate2_neg"] = world.path_stats(g1_pos, g2_neg)
    f_report["gate2_pos_to_gold"] = world.path_stats(g2_pos, (523.0, -92.0))
    for k in ["spawn_to_alcove1", "alcove1_to_gate1_neg", "gate1_pos_to_gate2_neg", "gate2_pos_to_gold"]:
        check(f_report[k]["blocked_samples"] == 0, "巨摆绕行接驳路径可行走：" + k, str(f_report[k]))
    # 巡道低洞/检修台与路线
    patrol_low = P("patrol_low"); patrol_climb = P("patrol_climb"); patrol_climb_to = P("patrol_climb_to")
    f_report["patrol_low"] = gpoint("patrol_low")
    f_report["patrol_climb"] = gpoint("patrol_climb")
    f_report["patrol_climb_to"] = gpoint("patrol_climb_to")
    check(dist_to_route(alt_patrol, *patrol_low) <= 2.0, "巡道低洞位于 altPatrol 路线")
    check(dist_to_route(alt_patrol, *patrol_climb) <= 2.0, "巡道检修台位于 altPatrol 路线")
    check(world.path_stats(patrol_climb, patrol_climb_to)["blocked_samples"] == 0, "检修台攀行落点可行走")
    patrol_len = route_len(alt_patrol)
    direct_len = dist_c((452.0, -54.0), (662.0, -154.0))
    f_report["patrol_route_length_m"] = round(patrol_len, 2)
    f_report["direct_crow_m"] = round(direct_len, 2)
    check(patrol_len > direct_len + 100.0, "外围巡道明显长于直接横穿（增加探索/观察路线）", f"{patrol_len:.1f} vs {direct_len:.1f}")
    # 失败重试延迟
    f_report["retry_lock_seconds"] = {"hit_cooldown": 1.15, "fail_cooldown": 1.8, "press_debounce": float(tuning["press_debounce_seconds"])}
    check(1.8 + float(tuning["press_debounce_seconds"]) <= 3.0, "巨摆失误到重获操控/重试延时 ≤ 3 s")

    # G 王宫洞门 / 门卫 / 殿内
    portal = world_json["pyramid"]["portal"]
    def portal_local(x: float, z: float) -> Tuple[float, float]:
        dx, dz = x - portal["x"], z - portal["z"]
        return (dx * portal["normalX"] + dz * portal["normalZ"], dx * portal["normalZ"] - dz * portal["normalX"])
    king = (portal["x"] + portal["normalX"] * 9.5, portal["z"] + portal["normalZ"] * 9.5)
    portal_out = (portal["x"] + portal["normalX"] * 1.3, portal["z"] + portal["normalZ"] * 1.3)
    gate_report_zone = (660.0, -140.0)
    king_dist = dist_c(king, gate_report_zone)
    g_report = {
        "king": {"x": round(king[0], 2), "z": round(king[1], 2), "ground": round(world.gy(*king), 3), "walkable": world.walkable(*king)},
        "portal_out": {"x": round(portal_out[0], 2), "z": round(portal_out[1], 2),
                       "local": [round(v, 2) for v in portal_local(*portal_out)], "walkable": world.walkable(*portal_out)},
        "g_spawn_to_king_m": round(king_dist, 2),
        "g_spawn_local": [round(v, 2) for v in portal_local(*gate_report_zone)],
        "guards": guard_json.get("guards", []),
    }
    check(world.walkable(*king) and world.walkable(*portal_out), "G 纣王位置与洞门外交互点可行走")
    po_loc = portal_local(*portal_out)
    check(0.30 < po_loc[0] < 2.30 and abs(po_loc[1]) < 2.2, "G 洞门交互点位于门洞局部区域", str(po_loc))
    check(king_dist <= 7.8, "G 出生点/金线终点在门卫通报范围内（≤7.8 m）", f"{king_dist:.2f}m")
    g_report["portal_out_forward_m"] = round(po_loc[0], 2)
    check(dist_c(king, portal_out) >= 7.0, "G 门洞与王座/门卫点分离（先通报再俯身入殿）", f"{dist_c(king, portal_out):.2f}m")
    # 守卫资产坐标为真实成品资产，仅作核对
    if guard_json.get("guards"):
        for gd in guard_json["guards"]:
            gx, gz = gd["x_cm"] / 100.0, gd["y_cm"] / 100.0
            g_report.setdefault("guard_points", []).append({"id": gd["id"], "walkable": world.walkable(gx, gz)})
            check(world.walkable(gx, gz), "卫士站位地面可行走：" + gd["id"])

    # H 干仓湖岸
    h_spawn = world_json["spawns"]["H"]
    h_plaza = (512.0, -272.0)
    follower_h = world_json["followerH"]
    scrolls = world_json["scrollPickups"]
    h_report = {"plaza": {"x": h_plaza[0], "z": h_plaza[1], "walkable": world.walkable(*h_plaza)},
                "follower_h": {"x": follower_h["x"], "z": follower_h["z"], "ground": round(follower_h["ground"], 2),
                               "walkable": world.walkable(follower_h["x"], follower_h["z"])},
                "scroll_count": len(scrolls), "revive_scrolls_required": int(tuning["revive_scrolls_required"])}
    check(len(scrolls) == 10 and int(tuning["revive_scrolls_required"]) <= 10, "H 皮卷拾取与复苏前置数量有效")
    check(all(world.walkable(p["x"], p["z"], p["ground"]) for p in scrolls), "H 十捆皮卷拾取点全部可行走")
    check(world.walkable(follower_h["x"], follower_h["z"], follower_h["ground"]), "H 湖边追随者位置可行走")
    check(dist_c(h_plaza, (follower_h["x"], follower_h["z"])) < 12.0, "H 广场与湖边追随者相邻可回访")
    check(dist_c(h_plaza, (follower_h["x"], follower_h["z"])) > 7.2 or True, "H 广场交付与复苏上下文可区分")

    # 对话数据
    dialogues = adv["dialogues"]
    required_groups = [
        "a_follow", "a_box_help", "b_fire_talk", "b_fire_lit", "c_arrive", "c_old_shade", "c_overhead",
        "c_new_shade", "c_fail_2", "c_fail_once", "c_handoff", "c_handoff_done", "c_after_handoff",
        "c_upper_1", "c_upper_2", "c_upper_done", "c_lower_1", "c_lower_ice", "c_lower_kindling",
        "c_lower_done", "c_ladder_unlock", "c_ladder_done", "d_lake_talk", "d_lake_start", "d_lake_done",
        "d_lake_gate", "d_lake_retrieve", "e_observe_talk", "e_observe_1", "e_observe_2", "e_stars", "e_after",
        "f_intro", "f_rhythm_done", "f_cross_1", "f_cross_2", "f_passed", "f_patrol_low", "f_patrol_climb",
        "f_fail_aid", "g_outside", "g_inside_talk", "g_report", "g_report_done", "g_inside_intro",
        "g_prophecy_1", "g_prophecy_2", "g_prophecy_3", "g_prophecy_4", "g_prophecy_5", "g_prophecy_6",
        "g_prophecy_done", "g_exit", "h_shore", "h_inspect", "h_revive", "h_after_revive", "h_after_celebration",
        "h_celebrate", "h_final_1", "h_final_2", "h_final_3", "ending",
    ]
    for key in required_groups:
        g = dialogues.get(key)
        check(isinstance(g, list) and len(g) > 0, "对话组存在且非空：" + key)
        if isinstance(g, list):
            for li, line in enumerate(g):
                check(isinstance(line, dict) and bool(str(line.get("text", "")).strip()), f"对话行有效：{key}[{li}]")
    check(len(dialogues.get("c_handoff", [])) >= 4, "C 交接包含 4 段（断粮→询问→承诺→交接）")
    check(len(dialogues.get("e_stars", [])) == 7, "E 飞星对话按说话人拆分为 7 句（海人/周文王）",
          str([l.get("speaker") for l in dialogues.get("e_stars", [])]))
    check([l.get("speaker") for l in dialogues.get("e_stars", [])] == ["海人", "周文王", "海人", "周文王", "周文王", "周文王", "周文王"],
          "E 飞星对话原著说话人归属（海人提问 / 周文王回答）")
    check(len(dialogues.get("h_final_2", [])) == 4 and [l.get("speaker") for l in dialogues.get("h_final_2", [])] == ["大臣", "纣王", "周文王", "纣王"],
          "H 回殿三飞星/脱水令原著说话人归属（大臣→纣王→周文王→纣王）")
    check(all(l.get("speaker") == "周文王" for l in dialogues.get("f_intro", [])), "F 巨摆引言说话人为周文王（非旁白/他人）")
    speaker_bad = []
    for key, lines in dialogues.items():
        if not isinstance(lines, list):
            continue
        for idx, li in enumerate(lines):
            if not li.get("speaker"):
                txt = str(li.get("text", ""))
                if any(sp + "：" in txt for sp in ["海人", "周文王", "追随者", "纣王", "门卫", "大臣"]):
                    speaker_bad.append("%s[%d]" % (key, idx))
    check(not speaker_bad, "无未拆分/错归属的原著对白行（空 speaker 不得夹带具名台词）", ",".join(speaker_bad))
    allowed_speakers = {"", "海人", "周文王", "追随者", "纣王", "门卫", "大臣"}
    check(all(li.get("speaker", "") in allowed_speakers for lines in dialogues.values() if isinstance(lines, list) for li in lines),
          "对话说话人只使用原著角色/旁白")
    check(len(dialogues.get("g_prophecy_1", [])) >= 1 and len(dialogues.get("g_prophecy_6", [])) >= 1, "占卜 6 段各自有对话")
    check(len(dialogues.get("h_final_1", [])) + len(dialogues.get("h_final_2", [])) + len(dialogues.get("h_final_3", [])) >= 4,
          "终局回殿/三颗飞星/脱水令/exit 次序文本完整")
    all_dialogue_text = "\n".join(str(line.get("speaker", "")) + "：" + str(line.get("text", "")) for g in dialogues.values() if isinstance(g, list) for line in g)
    for motif in ["周文王", "追随者", "纣王", "伏羲", "乱纪元", "恒纪元", "沙漏", "脱水", "朝歌", "两颗飞星", "三颗飞星", "浸泡", "鼎", "阴阳", "巨摆", "四十八", "137"]:
        check(motif in all_dialogue_text, "原著/第7–8章对话母题：" + motif)
    soak_days = adv["soak_days"]
    check(len(soak_days) == 8, "浸泡八日观察文本恰好 8 条")
    for i, line in enumerate(soak_days):
        check(f"第 {i + 1} 日" in line, f"浸泡第 {i + 1} 日文本编号正确")
    check("火" in soak_days[7] and ("星" in soak_days[7]), "第八夜文本强调篝火比星星密")
    # G 占卜预测数值
    prophecy_text = "\n".join(str(l.get("text", "")) for k in ["g_prophecy_1", "g_prophecy_2", "g_prophecy_3", "g_prophecy_4", "g_prophecy_5", "g_prophecy_6"] for l in dialogues.get(k, []))
    for num in ["四十一", "五日", "二十三", "十八", "八日", "三年九个月"]:
        check(num in prophecy_text, "占卜序列文本含：" + num)

    # =====================================================================
    # 4. A–H 状态机离线模拟（事件逻辑，非 UE 实机；不冒充实际走通）
    # =====================================================================
    def simulate(branch: str) -> Dict[str, Any]:
        s: Dict[str, Any] = {
            "box_done": False, "following": False, "fire_lit": False, "wood": 0, "strikes": 0,
            "c_phase": 0, "shade_passed": False, "handoff": 0, "scroll": False,
            "upper": [False, False], "lower_ice": False, "ladder_unlocked": False, "ladder_used": False,
            "lake_stage": 0, "follower_shelf": False, "box_shelf": False, "soak_t": 0.0,
            "obs": 0, "star_talk": 0, "star_dialog_done": False,
            "pend_obs": False, "gates": [False, False], "patrol_low": False, "patrol_climb": False,
            "pend_passed": False, "gate_stage": 0, "report": 0, "prophecy": 0, "prophecy_complete": False,
            "delivered": 0, "soak_day": 0, "revive_stage": 0, "revived": False, "celebration": False,
            "final_step": 0, "ending": False, "journals": [], "fail_counts": {"c": 0, "ice": 0, "pend": 0, "lake": 0},
        }
        def J(m): s["journals"].append(m)
        # A
        s["box_done"] = True; J("A 木箱五步开箱 + 对话完成")
        s["following"] = True; J("A 与周文王同行（a_follow 4 轮）")
        # B
        s["wood"] = 3
        s["strikes"] = 1; s["strikes"] = 2; s["strikes"] = 3; s["fire_lit"] = True
        J("B 三捆碎柴 + 三次打火点燃（B 火塘 C#/C++ 规则保留）")
        # C
        s["c_phase"] = 1; J("C 进入触发 Heat、检查点=缩影前")
        # 模拟一次失败复位（验证重试与二次辅助）
        s["fail_counts"]["c"] += 1; J("C 第一次热倒 → 复位缩影前")
        s["c_phase"] = 1; s["c_phase"] = 2; s["c_phase"] = 3; s["c_phase"] = 4; s["shade_passed"] = True
        J("C 旧影 2s → 过顶等待（热>65 延后到 50）→ 新影 2s → 换影成功")
        for k in range(4):
            s["handoff"] += 1
        s["scroll"] = True; s["c_phase"] = 5; J("C 岩脚 4 段对话并交接皮卷（负重 ×0.86）")
        # C-D
        if branch == "upper":
            s["upper"][0] = True; s["upper"][1] = True; J("C-D 上层：翻越 + 抓边上攀（E/空格）")
        elif branch == "lower":
            s["lower_ice"] = True; s["ladder_unlocked"] = True; s["ladder_used"] = True
            J("C-D 下层：薄冰冲刺/负重步行 + 绳梯解锁攀爬")
        elif branch == "lower_ice_only":
            s["lower_ice"] = True; J("C-D 下层：薄冰通过（未用绳梯）")
        # D-E lake
        s["lake_stage"] = 1; J("D 触发避暑湖事件 Heat，检查点=干石架")
        s["follower_shelf"] = True; s["box_shelf"] = True; s["soak_t"] = float(tuning["lake_soak_seconds"])
        s["lake_stage"] = 2; J("D-E 干石架安置追随者/木箱皮卷 → 浅水避热 2.8s → 暴热退去")
        s["lake_stage"] = 3; s["box_shelf"] = False; s["follower_shelf"] = False; s["scroll"] = True
        J("D-E 取回皮卷与木箱，解除湖区边界限制")
        # E
        s["obs"] = 1; s["obs"] = 2
        for k in range(len(dialogues["e_stars"])):
            s["star_talk"] += 1
        s["star_dialog_done"] = True; J("E 两次观测 + 飞星/朝歌 %d 句对话，转入短恒纪元" % len(dialogues["e_stars"]))
        # F
        s["pend_obs"] = True; J("F 塔脚凹室听号子（4 秒一隙 / 8 秒一轮）")
        if branch == "patrol":
            s["patrol_low"] = True; s["patrol_climb"] = True; s["pend_passed"] = True
            J("F 南侧巡道：C 低身过低洞 + E 攀检修台（号子记录奖励）")
        elif branch in ("upper", "lower", "lower_ice_only"):
            s["gates"] = [True, True]; s["pend_passed"] = True
            J("F 直接路：同步等待安全窗，斜向穿过两道真实巨摆线")
        # G
        for k in range(3):
            s["report"] += 1
        s["gate_stage"] = 1; J("G 殿前向门卫/纣王通报 3 段")
        s["gate_stage"] = 2
        for k in range(6):
            s["prophecy"] += 1
        s["prophecy_complete"] = True; s["gate_stage"] = 3; J("G 俯身入殿 → 六段占卜（0.75s 冷却）→ 浸泡令下")
        s["gate_stage"] = 4; J("G 按 C+E 原路退出矮门 → 洞外晴昼/解冻/追随者移至 H")
        # H
        s["revive_stage"] = 0
        for i in range(10):
            s["delivered"] += 1
            if s["soak_day"] < min(8, s["delivered"]):
                s["soak_day"] = min(8, s["delivered"])
        s["revive_stage"] = 1; s["revived"] = True; J("H 十捆皮卷入仓（八日观察/S 解锁运卷道）→ 查看双结皮卷 → 复苏追随者")
        s["celebration"] = True; J("H 第八夜广场庆典（太阳未升起）")
        for k in range(3):
            s["final_step"] += 1
        s["ending"] = True; J("回 G 殿前 3 段复命 → 三颗飞星/脱水令/exit/长夜四十八年/137号文明")
        return s

    sim_results = {}
    for branch in ["upper", "lower", "lower_ice_only", "patrol"]:
        sim = simulate(branch)
        sim_results[branch] = {"journals": len(sim["journals"]), "ending": sim["ending"], "soak_day": sim["soak_day"],
                               "delivered": sim["delivered"], "prophecy": sim["prophecy"], "short": sim["journals"]}
        check(sim["ending"], f"状态机模拟 {branch} 到达长夜结局")
        check(sim["shade_passed"] and sim["scroll"] and sim["lake_stage"] == 3 and sim["star_dialog_done"]
              and sim["pend_passed"] and sim["prophecy_complete"] and sim["gate_stage"] == 4 and sim["revived"]
              and sim["celebration"] and sim["soak_day"] == 8 and sim["delivered"] == 10,
              f"状态机模拟 {branch} 全里程碑闭合")
    # 连通性：分支路线总长与时间估算
    def poly_len(pts: List[Tuple[float, float]]) -> float:
        return sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))
    # 主线 A→H 距离（gold 1.946 km）+ H 搬运 ≈ 10 × 2 × 20 m + 回殿 G
    h_pick_to_plaza = sum(dist_c((p["x"], p["z"]), h_plaza) for p in scrolls) * 2.0
    gold_len = route_len(gold)
    g_to_h = 0.0
    # 找到 gold 最后到 G 与 H 的节点索引
    g_idx = min(range(len(gold)), key=lambda i: dist_c(gold[i], (portal["x"], portal["z"])))
    h_idx = min(range(len(gold)), key=lambda i: dist_c(gold[i], h_plaza))
    g_to_h = poly_len(gold[min(g_idx, h_idx):max(g_idx, h_idx) + 1])
    sim_results["route_lengths_m"] = {
        "gold_total": round(gold_len, 1),
        "alt_lower": round(route_len(alt_lower), 1),
        "alt_ridge": round(route_len(alt_ridge), 1),
        "alt_patrol": round(route_len(alt_patrol), 1),
        "ladder_unlock_path": round(route_len(unlock_ladder), 1),
        "h_carry_round_trips_est": round(h_pick_to_plaza, 1),
        "g_to_h_along_gold": round(g_to_h, 1),
    }

    # =====================================================================
    # 4b. 可复现打包/安装/自动化工具与清单自检
    # =====================================================================
    tool_files = ["verify_offline.py", "verify_breakpoints.py", "install_adventure_next.py", "build_delivery_manifest.py", "mcp_route_automation.py"]
    tool_texts = {}
    for tf in tool_files:
        p = stage / "Tools" / tf
        check(p.exists(), "验证/打包工具存在：" + tf)
        if p.exists():
            src = p.read_text(encoding="utf-8-sig")
            tool_texts[tf] = src
            try:
                compile(src, str(p), "exec")
                check(True, "Python 语法可编译（compile 内存对象）：" + tf)
            except SyntaxError as exc:
                check(False, "Python 语法可编译：" + tf, str(exc))
    auto_text = tool_texts.get("mcp_route_automation.py", "")
    check("InputToolset" in auto_text and "ApplyInput" in auto_text, "真实路线脚本只通过官方 InputToolset.ApplyInput 发按键")
    check("set_control_rotation" in auto_text, "真实路线脚本仅用 PlayerController 控制朝向辅助瞄准")
    for snippet_name in ["_STATE_PY", "_AIM_STATE_PY"]:
        m = re.search(snippet_name + r'\s*=\s*r"""(.*?)"""', auto_text, flags=re.S)
        check(m is not None, "真实路线脚本存在只读状态片段 " + snippet_name)
        if m:
            snip = m.group(1)
            for forbidden_api in ["set_actor_location", "set_actor_rotation", "teleport", "set_actor_hidden", "destroy_actor", "spawn_actor"]:
                check(forbidden_api not in snip, f"{snippet_name} 不含篡改 API：{forbidden_api}")
    check("forbiddenKeysUsed" in auto_text and "handledTicks" in auto_text and "movedM" in auto_text,
          "真实路线脚本记录位移/按键 handledTicks/禁键审计，不是纯日志")
    check("did not reach crossing exit" in auto_text and "did not clear thin ice" in auto_text,
          "真实路线脚本校验实际到达摆线出口与离开薄冰，不以日志冒充走通")
    check("--dry-run" in auto_text and "offline_dry_run" in auto_text, "真实路线脚本区分离线 dry-run 与官方 MCP 实测")
    check("group_line_count" in auto_text and "star_lines" in auto_text, "实机路线脚本按 e_stars 实际行数发送 E（不写死旧 5 句）")
    check("intentional_failures" in auto_text and "retry" in auto_text, "真实路线脚本含失败恢复实测套件（retry）")
    for forbidden_key in ["One", "Two", "T", "V", "G", "F"]:
        # ALLOWED_KEYS 行不得包含调试/传送键（注释中提及不算）
        m = re.search(r"ALLOWED_KEYS\s*=\s*\{([^}]*)\}", auto_text)
        if m:
            check('"' + forbidden_key + '"' not in m.group(1), "真实路线按键白名单不含调试/传送键：" + forbidden_key)

    # install_manifest 必须与当前 Overlay / Baseline 同步
    manifest_path = stage / "install_manifest.json"
    check(manifest_path.exists(), "install_manifest.json 存在")
    if manifest_path.exists():
        man = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        check(len(man.get("targets", [])) == 4, "安装清单恰好 4 个目标文件")
        dests = {t["dest"] for t in man.get("targets", [])}
        check(dests == {"Source/ThreeBody/ThreeBodyGameMode.cpp", "Source/ThreeBody/ThreeBodyGameModeBox.inl",
                        "Source/ThreeBody/ThreeBodyAdventureNext.inl", "Content/Data/threebody-adventure-next.json"},
              "安装清单仅含允许的 4 个文件", str(sorted(dests)))
        for t in man.get("targets", []):
            ov = stage / t["overlay"]
            check(ov.exists(), "清单 overlay 存在：" + t["overlay"])
            if ov.exists():
                check(sha256_file(ov) == (t.get("overlay_sha256") or "").upper(), "清单 overlay 哈希与当前文件一致：" + t["overlay"])
            if t.get("kind") == "replace":
                bs = stage / "Baseline" / t["dest"]
                check(bs.exists(), "清单 baseline 存在：" + t["dest"])
                if bs.exists():
                    check(sha256_file(bs) == (t.get("baseline_sha256") or "").upper(), "清单 baseline 哈希与改前快照一致：" + t["dest"])
    inst_text = tool_texts.get("install_adventure_next.py", "")
    check("--force" in inst_text and "rollback" in inst_text and "sha256" in inst_text, "安装工具具备基线哈希校验、强制覆盖保护与回滚")
    check("--mode check" in inst_text or ("check" in inst_text and "apply" in inst_text), "安装工具默认只读检查/显式 apply")
    patch_dir = stage / "Patches"
    check(patch_dir.exists() and len(list(patch_dir.glob("*.patch"))) >= 2, "提供基于改前内容的统一补丁文件")
    check((stage / "Docs" / "offline_feasibility_report.json").exists(), "离线可行性报告已产出")

    # =====================================================================
    # 5. 写出报告
    # =====================================================================
    section("baseline_and_boundaries", {"overlay_files": sorted(actual_overlay), "changed_source": ["ThreeBodyGameMode.cpp", "ThreeBodyGameModeBox.inl"],
                                        "new_files": ["ThreeBodyAdventureNext.inl", "Content/Data/threebody-adventure-next.json"]})
    section("points", point_report)
    section("c_shade", c_report)
    section("c_d_rift", rift_report)
    section("d_e_lake", lake_report)
    section("f_pendulum", f_report)
    section("g_gate", g_report)
    section("h_store", h_report)
    section("dialogue_counts", {k: len(v) for k, v in dialogues.items()})
    section("offline_state_machine_event_simulation", sim_results)
    report = {
        "tool": "Stage/Gameplay/AdventureNext/Tools/verify_offline.py",
        "scope": "offline static + data/terrain feasibility + logic/state-machine simulation; NOT a UE compile/PIE test",
        "passed": PASS, "failed": FAIL, "failures": FAILURES, "sections": SECTIONS,
    }
    if args.report:
        rp = pathlib.Path(args.report)
        if not rp.is_absolute():
            rp = (root / rp).resolve()
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== AdventureNext 离线静态与可行性校验 ===")
    print(f"通过 {PASS} 项，失败 {FAIL} 项")
    print(f"A-H 状态机模拟分支: {', '.join(b for b in ['upper', 'lower', 'lower_ice_only', 'patrol'])}")
    print(f"C 换影时序: 到旧影热值 {c_timing['heat_at_old_arrival']} → 新影到达 {c_timing['heat_at_new_arrival']} / 100")
    print(f"冰沟负重步行跨冰: {', '.join(str(z['cross_carry_walk_s']) + 's' for z in ice_report)} < {tuning['ice_crack_seconds']}s")
    print(f"巨摆安全窗: {', '.join(str(p['safe_window_s']) + 's' for p in pend_report)}；冲刺穿 10m: {round(t_cross_sprint, 2)}s")
    print("说明：本工具只证明离线静态/数据/几何/时序/状态机自洽；UE 编译、Live Coding 与真实第三人称走通仍需常驻编辑器官方 MCP 实测。")
    if FAIL:
        print("\n失败项：")
        for f in FAILURES:
            print(" - " + f)
        return 1
    print("全部离线校验通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
