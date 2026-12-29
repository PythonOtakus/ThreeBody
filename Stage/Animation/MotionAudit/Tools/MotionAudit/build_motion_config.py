#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deterministic builder for the MotionAudit runtime motion config.

Usage:
  python build_motion_config.py --check
  python build_motion_config.py --write
Only writes Stage/Animation/MotionAudit/Candidate/Content/Data/threebody-hero-motion.json.
"""
from __future__ import annotations

import argparse
import json
import pathlib
from typing import Any, Dict

HERE = pathlib.Path(__file__).resolve()
PROJECT = next(p for p in HERE.parents if (p / "ThreeBody.uproject").exists())
STAGE = HERE.parents[2] if (HERE.parents[2] / "Candidate").exists() else (PROJECT / "Stage" / "Animation" / "MotionAudit")
ENGINE_ROOT = pathlib.Path("E:/DevTools/UE_5.9")
TARGET = STAGE / "Candidate" / "Content" / "Data" / "threebody-hero-motion.json"


def build_config() -> Dict[str, Any]:
    guard_anims = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed"
    rigs = "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Rigs"
    return {
        "schema": 1,
        "pass": "HERO_NEXT_MOTION",
        "generated_by": "Stage/Animation/MotionAudit/Tools/MotionAudit/build_motion_config.py",
        "naming": "ThreeBody",
        "truth": {
            "scope": "仅玩家行旅者动作驱动：原生 ABP 状态机 + 原生 BlendSpace + ABP_Guard 序列重定向；不改外观/材质/配件/表情/布料/灯光/输入",
            "source_pack": "/Game/Guard Chinese Ancient Guard Demo 示例动作（Epic UE5 模板资源，SK_Mannequin 89 骨，经 ABP_Guard/RTG_Guard 重定向到 SKEL_Guard 152 骨）",
            "primary_driver": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed（2D BS_Idle_Walk_Run + Idle/Jump/Fall/Land 状态机 + DefaultSlot + CR_Mannequin_FootIK）",
            "fallback_driver": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/BS_Idle_Walk_Run 直接作为 AnimationSingleNode 原生 BlendSpace 播放，自控方向/速度阻尼与相位恢复；再回退 threebody-hero-next.json 的 6 条单序列",
            "actions": "strike 映射现成 MM_Attack_01 经 DynamicMontage/DefaultSlot 原样叠加；pickup/bow/cover 暂无匹配现成序列，保留原只读状态、计时与表情，候选数组留空供后续替换资产",
            "missing_assets": "当前项目无 turn-in-place / start-stop / crouch / pickup / bow / cover 专属序列；蹲行保持既有胶囊半高安全降级，不用代码姿态或伪造动作",
            "measured": "本配置文件仅通过离线 uasset 解析与静态校验准备；未启动或操作 UE，未编译，未进入 PIE，实机多帧足锁/滑步/跳帧/转向/重复触发需后续调度 measure_motion.py 验收",
        },
        "driver": "auto",
        "prefer": ["native_abp", "single_node_blendspace", "legacy"],
        "drivers": {
            "native_abp": {
                "asset": guard_anims + "/ABP_Unarmed.ABP_Unarmed",
                "class": guard_anims + "/ABP_Unarmed.ABP_Unarmed_C",
                "control_rig_asset": rigs + "/CR_Mannequin_FootIK.CR_Mannequin_FootIK",
                "control_rig_class": rigs + "/CR_Mannequin_FootIK.CR_Mannequin_FootIK_C",
                "slot": "DefaultSlot",
            },
            "single_node_blendspace": {
                "asset": guard_anims + "/BS_Idle_Walk_Run.BS_Idle_Walk_Run",
                "direction_axis": 0,
                "speed_axis": 1,
                "direction_min": -180.0,
                "direction_max": 180.0,
                "speed_min": 0.0,
                "speed_max": 600.0,
            },
        },
        "input": {
            "direction_damp_rate": 14.0,
            "speed_damp_rate": 10.0,
        },
        "actions": {
            "pickup": [],
            "strike": [
                {
                    "anim": guard_anims + "/Attack/MM_Attack_01.MM_Attack_01",
                    "slot": "DefaultSlot",
                    "blend_in": 0.12,
                    "blend_out": 0.18,
                    "play_rate": 1.0,
                }
            ],
            "bow": [],
            "cover": [],
        },
    }


def dump_config() -> str:
    return json.dumps(build_config(), ensure_ascii=False, indent=2) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Build/check threebody-hero-motion.json")
    ap.add_argument("--write", action="store_true", help="write canonical candidate JSON under Stage/Animation/MotionAudit")
    ap.add_argument("--check", action="store_true", help="verify candidate JSON equals builder output")
    args = ap.parse_args()
    text = dump_config()
    if args.write:
        TARGET.write_text(text, encoding="utf-8", newline="\n")
        print(f"WROTE {TARGET} ({len(text.encode('utf-8'))} B)")
        return 0
    if args.check:
        if not TARGET.exists():
            print(f"FAIL missing {TARGET}")
            return 1
        cur = TARGET.read_text(encoding="utf-8")
        if cur == text:
            print("OK candidate motion config matches builder output")
            return 0
        print("FAIL candidate motion config differs from builder output")
        return 1
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
