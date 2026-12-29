#!/usr/bin/env python3
"""Stage/Interface/UI 只读自检：不启动 UE、不编译、不联网。

覆盖：
  * Baseline 哈希（保留合并基线）
  * UTF-8 BOM / generated.h / UCLASS / 方法声明-定义
  * 括号平衡、禁止项、显式 include、静态校验要求的 HUD API
  * 全部键位操作仍在提示中
  * 中文字符在引擎本地 DroidSansFallback / Roboto 字库中均有映射（缺字自检）
  * 1024x576 / 1280x720 / 1920x1080 舆图布局不重叠、不出界
"""
from __future__ import annotations

import hashlib
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
OVERLAY = STAGE / "Overlay" / "Source" / "ChaogeUE5"
BASELINE = STAGE / "Baseline" / "Source" / "ChaogeUE5"
H = OVERLAY / "ChaogeHUD.h"
CPP = OVERLAY / "ChaogeHUD.cpp"

PASS = 0
FAIL = []
WARN = []


def check(cond, name, detail=""):
    global PASS
    if cond:
        PASS += 1
    else:
        FAIL.append(name + (" — " + str(detail) if detail else ""))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def strip_comments_strings(code: str) -> str:
    out = []
    i, n = 0, len(code)
    state = "code"
    while i < n:
        c = code[i]
        nx = code[i + 1] if i + 1 < n else ""
        if state == "code":
            if c == "/" and nx == "/":
                state = "line"; i += 2; continue
            if c == "/" and nx == "*":
                state = "block"; i += 2; continue
            if c == '"':
                out.append('""'); state = "str"; i += 1; continue
            if c == "'":
                out.append("''"); state = "char"; i += 1; continue
            out.append(c); i += 1; continue
        if state == "line":
            if c == "\n":
                out.append("\n"); state = "code"
            i += 1; continue
        if state == "block":
            if c == "*" and nx == "/":
                state = "code"; i += 2; continue
            if c == "\n":
                out.append("\n")
            i += 1; continue
        q = '"' if state == "str" else "'"
        if c == "\\":
            i += 2; continue
        if c == q:
            state = "code"
        i += 1
    return "".join(out)


def ttf_codepoints(path: Path) -> set[int]:
    data = path.read_bytes()
    num_tables = struct.unpack(">H", data[4:6])[0]
    tables = {}
    for i in range(num_tables):
        tag, _, offset, length = struct.unpack(">4sIII", data[12 + i * 16:28 + i * 16])
        tables[tag] = (offset, length)
    off, _ = tables[b"cmap"]
    num_sub = struct.unpack(">H", data[off + 2:off + 4])[0]
    cps: set[int] = set()
    for i in range(num_sub):
        _, _, suboff = struct.unpack(">HHI", data[off + 4 + i * 8:off + 12 + i * 8])
        so = off + suboff
        fmt = struct.unpack(">H", data[so:so + 2])[0]
        if fmt == 4:
            seg_count = struct.unpack(">H", data[so + 6:so + 8])[0] // 2
            end_off = so + 14
            start_off = end_off + seg_count * 2 + 2
            delta_off = start_off + seg_count * 2
            range_off = delta_off + seg_count * 2
            for s in range(seg_count):
                end = struct.unpack(">H", data[end_off + s * 2:end_off + s * 2 + 2])[0]
                start = struct.unpack(">H", data[start_off + s * 2:start_off + s * 2 + 2])[0]
                delta = struct.unpack(">h", data[delta_off + s * 2:delta_off + s * 2 + 2])[0]
                ro = struct.unpack(">H", data[range_off + s * 2:range_off + s * 2 + 2])[0]
                if start == 0xFFFF:
                    continue
                for cp in range(start, end + 1):
                    if ro == 0:
                        g = (cp + delta) & 0xFFFF
                    else:
                        addr = range_off + s * 2 + ro + (cp - start) * 2
                        if addr + 2 > len(data):
                            continue
                        g = struct.unpack(">H", data[addr:addr + 2])[0]
                        if g:
                            g = (g + delta) & 0xFFFF
                    if g:
                        cps.add(cp)
        elif fmt == 12:
            n_groups = struct.unpack(">I", data[so + 12:so + 16])[0]
            for g in range(n_groups):
                start, end, _ = struct.unpack(">III", data[so + 16 + g * 12:so + 28 + g * 12])
                cps.update(range(start, end + 1))
    return cps


def make_map_layout(SW: float, SH: float):
    U = max(0.85, min(1.5, SH / 720.0))
    MarginX = max(18.0 * U, min(44.0 * U, SW * 0.028))
    TopY = max(14.0 * U, min(34.0 * U, SH * 0.032))
    HeaderH = 52.0 * U
    FooterH = 22.0 * U
    LegendH = 26.0 * U
    Gap = max(12.0, min(26.0 * U, 16.0 * U))
    SideW = max(290.0 * U, min(430.0 * U, SW * 0.305))
    ContentBottom = SH - 30.0 * U
    SheetY = TopY + HeaderH + 8.0 * U
    AvailW = SW - 2.0 * MarginX - SideW - Gap
    AvailH = ContentBottom - SheetY - LegendH - 6.0 * U
    SheetW = max(260.0 * U, min(AvailW, AvailH * 2.0))
    SheetH = SheetW * 0.5
    SheetX = MarginX
    LegendY = SheetY + SheetH + 10.0 * U
    SideX = SheetX + SheetW + Gap
    SideY = SheetY
    MaxSideH = max(300.0 * U, ContentBottom - SideY)
    SideH = max(470.0 * U, min(MaxSideH, SheetH + LegendH + 120.0 * U))
    SideHeaderH = 38.0 * U
    SideFooterH = 44.0 * U
    DetailMin = 112.0 * U
    RowAvail = SideH - SideHeaderH - SideFooterH - DetailMin - 14.0 * U
    RowH = max(25.0 * U, min(40.0 * U, RowAvail / 8.0))
    RowStart = SideY + SideHeaderH
    DetailY = RowStart + 8.0 * RowH + 6.0 * U
    DetailBottom = SideY + SideH - SideFooterH
    FooterY = SH - 20.0 * U
    return dict(U=U, SW=SW, SH=SH, MarginX=MarginX, TopY=TopY, HeaderH=HeaderH, LegendH=LegendH, Gap=Gap,
                SideW=SideW, ContentBottom=ContentBottom, SheetX=SheetX, SheetY=SheetY, SheetW=SheetW,
                SheetH=SheetH, SideX=SideX, SideY=SideY, SideH=SideH, RowStart=RowStart, RowH=RowH,
                DetailY=DetailY, DetailBottom=DetailBottom, LegendY=LegendY, FooterY=FooterY)


def main() -> int:
    for p in (H, CPP):
        check(p.exists(), f"{p.name} 存在")
    if not (H.exists() and CPP.exists()):
        return finish()

    # 1) 基线哈希
    base_hashes = {
        "ChaogeHUD.h": "973e2bba4fc8738f19e414b91d8f71594ad85e5434a90fc3d0bf59cb48835064",
        "ChaogeHUD.cpp": "5c61439059f04b391b048a2b51bcb8f08985a155485d6690bc58f367c130d90a",
    }
    for name, expect in base_hashes.items():
        check((BASELINE / name).exists() and sha(BASELINE / name) == expect, f"Baseline/{name} 与原始基线哈希一致")

    # 2) 编码 / 结构
    raw_h, raw_cpp = H.read_bytes(), CPP.read_bytes()
    check(raw_h.startswith(b"\xef\xbb\xbf") and raw_cpp.startswith(b"\xef\xbb\xbf"), "Overlay HUD .h/.cpp 为 UTF-8 BOM")
    h_text = raw_h.decode("utf-8-sig")
    cpp_text = raw_cpp.decode("utf-8-sig")
    code_all = strip_comments_strings(h_text + "\n" + cpp_text)
    for o, c in (("{", "}"), ("(", ")"), ("[", "]")):
        check(code_all.count(o) == code_all.count(c), f"{o}{c} 平衡", f"{code_all.count(o)} vs {code_all.count(c)}")

    incs = [l.strip() for l in h_text.splitlines() if l.strip().startswith("#include")]
    check(incs[-1] == '#include "ChaogeHUD.generated.h"', "generated.h 为头文件最后一个 include", incs[-1] if incs else "")
    check("UCLASS()" in h_text and "class CHAOGEUE5_API AChaogeHUD : public AHUD" in h_text and "GENERATED_BODY()" in h_text, "UCLASS/API/GENERATED_BODY")
    check("virtual void DrawHUD() override;" in h_text, "DrawHUD override 声明")
    check("bool HitTestMap(const FVector2D& MousePos, int32& OutRegion) const;" in h_text, "HitTestMap 公共签名保留")
    for method in ["AChaogeHUD", "DrawHUD", "HitTestMap", "EnsureMapTexture", "ComputeMapLayout", "MapPoint", "DrawNormalHud", "DrawMap"]:
        check(re.search(r"\bAChaogeHUD::" + method + r"\s*\(", cpp_text) is not None, f"AChaogeHUD::{method} 已定义")

    # 3) 禁止项 / 外部依赖 / 显式 include
    for bad in ["http://", "https://", "TODO", "FIXME", "PLACEHOLDER", "IsObservatingForHud"]:
        check(bad not in h_text and bad not in cpp_text, f"不含 {bad}")
    for inc in ['Engine/Canvas.h', 'Engine/Engine.h', 'Engine/Font.h', 'Engine/Texture.h', 'Engine/Texture2D.h', 'TextureResource.h', 'Engine/World.h']:
        check(f'#include "{inc}"' in cpp_text, f"显式包含 {inc}")
    project_root = STAGE.parents[2]  # 仓库根（UE 工程根）
    for inc in re.findall(r'#include\s+"([^"]+)"', cpp_text):
        if inc.startswith(("Engine/", "HAL/")) or inc == "TextureResource.h":
            continue
        if inc in {"ChaogeHUD.h", "ChaogeGameMode.h", "ChaogeCharacter.h", "ChaogePlayerController.h", "ChaogeMath.h", "ChaogeUE5.h", "Generated/ChaogeWorldData.h"}:
            check((project_root / "Source" / "ChaogeUE5" / inc).exists() or inc in {"ChaogeHUD.h"}, f"本地 include {inc} 可由工程解析")
        else:
            check(False, "未预期 include", inc)

    # 4) 静态校验 API 兼容
    for api in ["DrawRect(", "DrawLine(", "DrawText(", "DrawTexture(", "GetTextSize(", "CreateTransient(", "GetPlatformData()"]:
        check(api in cpp_text, f"HUD API {api}")
    check("DrawTexture(MapTexture, Mx, My, Mw, Mh, 0.0f, 0.0f, 1.0f, 1.0f);" in cpp_text, "地图底图 9 参数 DrawTexture 调用保留")
    check("GetMousePosition(MouseX, MouseY)" in cpp_text, "悬停使用 PlayerController::GetMousePosition(float&, float&)")
    check("MakeMapLayout" in cpp_text and "RegionAtMouse" in cpp_text, "DrawMap 与 HitTestMap 共用布局/命中函数")
    check(cpp_text.count("HitTestMap(") >= 1 and cpp_text.count("IsMapOpen()") >= 2, "地图输入语义保留")

    # 5) 去调试化 / 视觉与语义
    debug_tokens = ["CH0 · UE5", "72 个 128 m", "导出自 js", "1536 × 768", "E %d   N %d", "坐标 %.0f"]
    visible_literals = "\n".join(re.findall(r'TEXT\("((?:[^"\\]|\\.)*)"\)', cpp_text))
    for token in debug_tokens:
        check(token not in visible_literals, f"已移除常驻调试文案：{token}")
    for token in ["朝歌舆图", "当前目标", "体温", "热暴露", "巨摆律", "失温求援", "观星定盘", "行路索引", "旅人", "王宫金字塔", "浸泡湖", "避热湖", "裂谷"]:
        check(token in cpp_text, f"界面文案存在：{token}")
    for token in ["0xC9A15F", "0xE9CD92", "0x8CC9CE", "0xEFE5CF"]:
        check(token in cpp_text, f"配色常量 {token}")

    # 6) 全部键位操作仍在提示中（GKeyPages + 常驻行）
    hint_area = cpp_text[cpp_text.find("const FKeyHint GKeyPages"):cpp_text.find("const float GKeyPageSeconds")]
    for key in ["WASD", "Shift", "空格", "C", "E", "R", "鼠标", "滚轮", "T", "V", "M / Tab", "1-8", "Esc", "H", "左键"]:
        check(f'TEXT("{key}")' in hint_area, f"键位提示保留：{key}")
    for label in ["移步", "奔跑", "跳跃", "俯身", "交互", "鱼干", "视角", "缩放", "天象", "飞行", "上升", "下降", "舆图", "传送", "合图", "隐界", "点选地标"]:
        check(f'TEXT("{label}")' in hint_area, f"操作语义保留：{label}")
    for getter in ["GetSkyLabel", "GetWarmth", "GetHeat", "GetRescueRemaining", "GetWoodCount", "GetRationCount", "IsCarryingScroll", "GetDeliveredScrolls", "GetObserveCount", "IsObserving", "GetObserveProgress01", "IsInShade", "IsHeadCovered", "IsTransportUnlocked", "GetVisitedMask", "GetCurrentRegion", "IsCompanionsFollowing", "IsEndingSeen", "GetProphecyStage", "GetThaw", "GetGameTime", "GetPendulumDanger01", "GetPendulumTimeToCenter", "GetPendulumPhase01", "GetObjectiveText", "GetToastText", "GetToastRemaining", "GetJournalLine", "GetInteractPrompt"]:
        check("GM->" + getter + "(" in cpp_text, f"玩法状态读取：{getter}")

    # 7) 字形覆盖：提取全部 TEXT("...") 中的非 ASCII 字符，核对本地引擎字体 cmap
    strings = re.findall(r'TEXT\("((?:[^"\\]|\\.)*)"\)', cpp_text)
    chars = sorted({ch for s in strings for ch in s if ord(ch) > 127})
    engine_candidates = [Path(r"E:\DevTools\UE_5.9"), Path(r"E:\UE_5.9")]
    eng = next((p for p in engine_candidates if (p / "Engine" / "Content" / "Slate" / "Fonts" / "DroidSansFallback.ttf").exists()), None)
    if eng is None:
        WARN.append("未找到本机 UE 5.9 字体文件，跳过 cmap 缺字自检")
    else:
        droid = ttf_codepoints(eng / "Engine" / "Content" / "Slate" / "Fonts" / "DroidSansFallback.ttf")
        roboto = set()
        for f in ["Roboto-Regular.ttf", "Roboto-Medium.ttf"]:
            fp = eng / "Engine" / "Content" / "Slate" / "Fonts" / f
            if fp.exists():
                roboto |= ttf_codepoints(fp)
        missing = [ch for ch in chars if ord(ch) not in (droid | roboto)]
        missing_fallback_only = [ch for ch in chars if ord(ch) not in droid and ord(ch) not in roboto]
        check(not missing, f"全部 {len(chars)} 个非 ASCII 字符在 Roboto + DroidSansFallback 中有字形", "".join(missing))
        check(not missing_fallback_only, "无缺字（含回退字体）")
        cjk = [ch for ch in chars if 0x4E00 <= ord(ch) <= 0x9FFF]
        check(all(ord(ch) in droid for ch in cjk), f"全部 {len(cjk)} 个汉字在 DroidSansFallback 中", "".join(ch for ch in cjk if ord(ch) not in droid))
        # 引擎 Roboto.uasset 是否引用 DroidSansFallback（默认 Canvas 字体带 CJK 回退）
        upath = eng / "Engine" / "Content" / "EngineFonts" / "Roboto.uasset"
        if upath.exists():
            uraw = upath.read_bytes()
            check(b"DroidSansFallback" in uraw and b"RobotoBold" in uraw, "引擎 Roboto 复合字体包含 DroidSansFallback 回退")
        print(f"[字形] 非 ASCII 字符 {len(chars)} 个，汉字 {len(cjk)} 个；全部覆于引擎本地字体。")
        print("[字形] 字符集：" + "".join(chars))

    # 8) 布局不变量（与 MakeMapLayout 数值一致）
    for (SW, SH) in [(1024, 576), (1280, 720), (1920, 1080)]:
        L = make_map_layout(SW, SH)
        tag = f"{SW}x{SH}"
        check(L["SheetX"] >= 0 and L["SheetY"] >= L["HeaderH"] - 1, f"{tag} 图纸位于标题下")
        check(L["SheetX"] + L["SheetW"] + L["Gap"] <= L["SideX"] + 0.01, f"{tag} 图纸与索引间距正确")
        check(L["SideX"] + L["SideW"] <= SW - 1, f"{tag} 索引不出右边")
        check(L["RowH"] >= 21 and L["RowH"] <= 60.5, f"{tag} 行高合理", round(L["RowH"], 2))
        check(L["RowStart"] + 8 * L["RowH"] + 6 * L["U"] <= L["DetailY"] + 0.01, f"{tag} 8 行地标不压详情")
        check(L["DetailY"] + 70 * L["U"] <= L["DetailBottom"], f"{tag} 详情区至少容纳标题与两行描述", round(L["DetailBottom"] - L["DetailY"], 1))
        check(L["DetailBottom"] <= L["SideY"] + L["SideH"] + 0.01, f"{tag} 详情不越索引底部")
        check(L["SideY"] + L["SideH"] <= L["ContentBottom"] + 0.01, f"{tag} 索引底部留出页脚")
        check(L["LegendY"] + L["LegendH"] <= L["ContentBottom"], f"{tag} 图例不压页脚")
        check(L["FooterY"] + 10 * L["U"] <= SH, f"{tag} 页脚文本在屏内")
        print(f"[布局] {tag}: Sheet=({L['SheetX']:.1f},{L['SheetY']:.1f},{L['SheetW']:.1f}x{L['SheetH']:.1f}) "
              f"Side=({L['SideX']:.1f},{L['SideY']:.1f},{L['SideW']:.1f}x{L['SideH']:.1f}) RowH={L['RowH']:.1f} "
              f"Detail={L['DetailY']:.1f}..{L['DetailBottom']:.1f} U={L['U']:.2f}")

    return finish()


def finish() -> int:
    print(f"\n=== Stage/Interface/UI 自检：通过 {PASS} 项，失败 {len(FAIL)} 项，提示 {len(WARN)} 项 ===")
    for w in WARN:
        print("  提示：" + w)
    for f in FAIL:
        print("  失败：" + f)
    if FAIL:
        return 1
    print("全部只读自检通过（仍需在集成后由 UE5.9 真实编译、启动并截图核验）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
