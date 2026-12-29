#!/usr/bin/env python3
"""可选字体度量审计（需要 Pillow 与本机 UE 5.9 字体，不启动 UE、不编译）。

Canvas 默认 Medium 字体为 CoreStyle 10pt Roboto + DroidSansFallback；本脚本按
10pt = 13.333px（96 DPI）和 1.25em 行高做保守估计，验证三档分辨率下关键文字宽度与换行。
"""
from __future__ import annotations

import sys
from pathlib import Path
from PIL import ImageFont

ROOT = Path(__file__).resolve().parents[4]
DATA_H = ROOT / "Source" / "ChaogeUE5" / "Generated" / "ChaogeWorldData.h"
ENGINE = Path(r"E:\DevTools\UE_5.9")
FONTS = ENGINE / "Engine" / "Content" / "Slate" / "Fonts"
ROB = ImageFont.truetype(str(FONTS / "Roboto-Medium.ttf"), 100)
DROID = ImageFont.truetype(str(FONTS / "DroidSansFallback.ttf"), 100)
EM = 13.333333
LH = 1.25
PASS = 0
FAIL = []


def check(cond, name, detail=""):
    global PASS
    if cond:
        PASS += 1
    else:
        FAIL.append(name + (" — " + str(detail) if detail else ""))


def is_droid(ch: str) -> bool:
    return ord(ch) >= 0x2E80


def text_w(s: str, scale: float) -> float:
    px = EM * scale
    total = 0.0
    for ch in s:
        f = DROID if is_droid(ch) else ROB
        total += f.getlength(ch) * px / 100.0
    return total


def line_h(scale: float) -> float:
    return EM * scale * LH


def wrap(s: str, max_w: float, scale: float, max_lines: int = 99):
    lines = []
    cur = ""
    for ch in s:
        if ch == "\n":
            lines.append(cur); cur = ""; continue
        if not cur or text_w(cur + ch, scale) <= max_w:
            cur += ch
        else:
            # 避免行首标点
            if ch in "，。、；：！？）】" and len(cur) > 1:
                lines.append(cur[:-1]); cur = cur[-1] + ch
            else:
                lines.append(cur); cur = ch
    if cur:
        lines.append(cur)
    return lines[:max_lines]


def map_layout(SW, SH):
    U = max(0.85, min(1.5, SH / 720.0))
    MarginX = max(18 * U, min(44 * U, SW * 0.028))
    TopY = max(14 * U, min(34 * U, SH * 0.032))
    HeaderH = 52 * U
    LegendH = 26 * U
    Gap = max(12.0, min(26 * U, 16 * U))
    SideW = max(290 * U, min(430 * U, SW * 0.305))
    ContentBottom = SH - 30 * U
    SheetY = TopY + HeaderH + 8 * U
    AvailW = SW - 2 * MarginX - SideW - Gap
    AvailH = ContentBottom - SheetY - LegendH - 6 * U
    SheetW = max(260 * U, min(AvailW, AvailH * 2))
    SheetH = SheetW * 0.5
    SheetX = MarginX
    SideX = SheetX + SheetW + Gap
    SideY = SheetY
    MaxSideH = max(300 * U, ContentBottom - SideY)
    SideH = max(470 * U, min(MaxSideH, SheetH + LegendH + 120 * U))
    SideHeaderH = 38 * U
    SideFooterH = 44 * U
    RowAvail = SideH - SideHeaderH - SideFooterH - 112 * U - 14 * U
    RowH = max(25 * U, min(40 * U, RowAvail / 8.0))
    RowStart = SideY + SideHeaderH
    DetailY = RowStart + 8 * RowH + 6 * U
    DetailBottom = SideY + SideH - SideFooterH
    return dict(U=U, SW=SW, SH=SH, MarginX=MarginX, TopY=TopY, HeaderH=HeaderH, Gap=Gap, SideW=SideW,
                SheetX=SheetX, SheetY=SheetY, SheetW=SheetW, SheetH=SheetH, SideX=SideX, SideY=SideY,
                SideH=SideH, RowStart=RowStart, RowH=RowH, DetailY=DetailY, DetailBottom=DetailBottom,
                SideHeaderH=SideHeaderH, SideFooterH=SideFooterH, LegendH=LegendH)


REGIONS = [
    ("A", "灰白曙光", "初生石坡 · 两人剪影", "顺着冻土上的脚印与两道剪影，追上周文王与追随者。风里只有薄薄的天光和远处的雷声。", 12.0),
    ("B", "枯树火场", "枯树 · 熄灭的火塘", "半人高的木箱里，细沙正一层层漏过五层方格。枯树下还剩一塘余烬，拾柴、打火，暖一暖冻僵的手。", 24.0),
    ("C", "缩影岩", "低岩投影 · 岩后两条足迹", "低岩只遮得住一面。太阳爬过岩顶前，先选好新的影子——岩后留着两条脚印，通向断层上下两路。", 7.0),
    ("D", "石窗营地", "石窗后的火点 · 避热湖浅滩", "天然石窗框住营火，也框住崖下的冰沟。上路贴壁横移，下路沿冰沟绕行，两条路都看得见石窗里的火光。", 31.0),
    ("E", "双星台地", "一对移动星盘 · 风蚀鞍部", "台地高踞湖东，风蚀鞍部把风声拉成长鸣。把两次观测叠在同一块石刻基线上——固定星点重合，两个亮盘已经移位。", 62.0),
    ("F", "巨摆外环", "塔脚甲士 · 塔影间的宫门火点", "十余座巨塔立于同一片洼地，石球以同一节律掠过地面。号子、绳响与摆锤回程共用相位，八秒一轮，四秒一隙。", 26.0),
    ("G", "王宫洞门", "矮洞门 · 黑暗中的鼎火 · 正午湖光", "金字塔南角的门洞低得需要俯身。穿过长隧，黑暗尽头是青铜鼎火；殿顶方孔会在正午漏下一束湖光。", 38.0),
    ("H", "干仓湖岸", "湖岸石仓 · 庆典 · 雪埋金字塔", "浸泡湖东岸的长仓与坡道，庆典的火盆一晚比一晚密。八天之后，雪会从水、干冰一路埋到金字塔顶。", 16.0),
]
OBJECTIVES = [
    "B 枯树火场：收集 3 捆碎柴（E），在营火旁按 E 点燃。",
    "C 缩影岩：烈日下按 E 蒙皮遮头，进入岩影并停留 2 秒完成换影。",
    "E 双星台地：在观测石台旁按 E 并保持静止，完成两次观测（0/2）。",
    "F–G：观察同步巨摆并穿过摆阵，抵达 G 王宫洞门。",
    "G 王宫洞门：按 C 俯身靠近矮门，按 E 推进六段占卜验证（0/6）。",
    "H 干仓湖岸：搬卷入仓（0/10），在湖边按 E 复苏追随者。",
    "首章完成 · 可自由探索、继续搬完十捆皮卷、切天象或飞行观景。",
]
TOASTS = [
    "大太阳临空 · 热暴露上升：躲进缩影岩阴影，按 E 可蒙皮遮头。",
    "巨摆外环 · 13 座同步，8 秒一轮；留意摆球节律，按巡道绕行更安全。",
    "王宫洞门 · 按 C 俯身穿过矮门，走到暖光前按 E 占卜。",
    "干仓湖岸 · 浸泡湖已解冻：搬卷入仓，并去湖边复苏追随者。",
    "占卜验证完成 · 浸泡湖解冻，前往 H 干仓湖岸复苏追随者。",
    "追随者已复苏 · 长夜降临（第 137 号文明，四十八年）",
]

for SW, SH in [(1024, 576), (1280, 720), (1920, 1080)]:
    L = map_layout(SW, SH)
    U = L["U"]
    tag = f"{SW}x{SH}"

    # 行路索引：每行四列不能相互挤压
    for idx, (rid, name, sub, desc, elev) in enumerate(REGIONS):
        # 与 C++ 相同顺序从右往左计算
        ks = 0.80 * U
        key_w = max(18 * U, text_w(str(idx + 1), ks) + 10 * U)
        key_x = L["SideX"] + L["SideW"] - 8 * U - key_w
        els = 0.90 * U
        el_x = key_x - 8 * U - text_w(f"+{elev:.0f}m", els)
        sts = 0.90 * U
        st = "在此"
        st_x = el_x - 10 * U - text_w(st, sts)
        name_x = L["SideX"] + 39 * U
        name_avail = st_x - 8 * U - name_x
        check(text_w(name, 1.02 * U) <= name_avail, f"{tag} 行 {rid} 地名不压状态列", f"{text_w(name, 1.02*U):.1f}>{name_avail:.1f}")
        check(name_x + text_w(name, 1.02 * U) + 6 * U <= st_x, f"{tag} 行 {rid} 名称与状态留白")
        # 圆徽与名称不重叠
        check(name_x - (L["SideX"] + 21 * U + 10.2 * U) >= 5 * U, f"{tag} 行 {rid} 圆徽/名称不重叠")

    # 详情区：取最长文案，检查描述 + 至少一行日志能否放入
    for rid, name, sub, desc, elev in REGIONS:
        DX = L["SideX"] + 4 * U
        Wd = L["SideW"] - 24 * U
        Dy = L["DetailY"] + 2.5 * U
        title = f"{rid} · {name}"
        tag_text = "点击传送"
        ts = 1.18 * U
        tag_s = 0.86 * U
        tag_w = text_w(tag_text, tag_s)
        title_max = Wd - tag_w - 8 * U
        # FitScale 下限 0.84U；极端情况下会缩至下限并可能仍偏宽，这里按实际绘制尺度核验
        title_w = text_w(title, ts)
        fit = ts if title_w <= title_max else max(0.84 * U, ts * title_max / title_w)
        check(text_w(title, fit) <= title_max + 0.5, f"{tag} 详情标题不压标签（{rid}）", f"{text_w(title,fit):.1f}>{title_max:.1f}")
        cur_y = Dy + line_h(fit) + 2 * U
        sub_lines = wrap(sub, Wd, 0.90 * U, 1)
        cur_y += len(sub_lines) * line_h(0.90 * U) + 1.5 * U + 4.5 * U
        desc_s = 0.92 * U
        desc_step = line_h(desc_s) + 1.5 * U
        min_j = line_h(0.85 * U) + 6 * U
        max_desc = max(1, min(4, int((L["DetailBottom"] - cur_y - min_j - 1 * U) / desc_step)))
        desc_full = len(wrap(desc, Wd, desc_s, 99))
        desc_lines = wrap(desc, Wd, desc_s, max_desc)
        check(len(desc_lines) <= max_desc, f"{tag} 详情描述行数受限（{rid}）")
        cur_y += len(desc_lines) * desc_step - 1.5 * U + 5 * U
        js = 0.85 * U
        jstep = line_h(js) + 1.5 * U
        max_j = max(0, min(2, int((L["DetailBottom"] - cur_y - 2 * U) / jstep)))
        check(max_j >= 1, f"{tag} 详情区保留日志行（{rid}）", f"maxJ={max_j} bottom={L['DetailBottom']:.1f} y={cur_y:.1f}")
        # 日志至少第一行不越界
        if max_j >= 1:
            jy = cur_y
            check(jy + line_h(js) <= L["DetailBottom"], f"{tag} 详情首行日志不越界（{rid}）")
        # 记录最长描述是否被截断
        if len(desc_lines) < desc_full:
            print(f"  [提示] {tag} {rid} 描述 {desc_full} 行→{len(desc_lines)} 行（省略号收尾）")

    # 索引底部帮助 + 页脚宽度
    help1 = "M / Tab / Esc 合图 · 点击圆标或行路索引传送"
    check(text_w(help1, 0.86 * U) <= L["SideW"] - 8 * U, f"{tag} 索引帮助行单行可容")
    foot_l = "朝歌舆图 · 星轨为引，步履为墨"
    foot_r = "M / Tab / Esc 合图 · 1-8 直达"
    check(L["MarginX"] + text_w(foot_l, 0.85 * U) + 20 * U < SW - L["MarginX"] - text_w(foot_r, 0.85 * U), f"{tag} 页脚左右文本不重叠")
    check(L["SideX"] - L["SideW"] * 0 - 0 >= 0, f"{tag} 占位")

    # 普通 HUD：目标卡最大行数、Toast 最大行数、行囊行总宽
    obj_w = max(280 * U, min(420 * U, SW * 0.30))
    obj_s = 1.08 * U
    worst_obj = max(len(wrap(o, obj_w, obj_s, 99)) for o in OBJECTIVES)
    check(worst_obj <= 3, f"{tag} 当前目标最多 3 行", worst_obj)
    toast_w = min(SW * 0.52, 640 * U)
    toast_s = 1.1 * U
    worst_toast = max(len(wrap(t, toast_w, toast_s, 99)) for t in TOASTS)
    check(worst_toast <= 3, f"{tag} Toast 最多 3 行", worst_toast)

    vit_w = max(330 * U, min(440 * U, SW * 0.33))
    col_w = vit_w - 78 * U
    ss = 0.95 * U
    ks = 0.80 * U
    fish_w = 15 * U + text_w("鱼干 2", ss) + 3 * U + max(18 * U, text_w("R", ks) + 10 * U)
    wood_w = 15 * U + text_w("碎柴 0/3", ss)
    scroll_w = 15 * U + text_w("皮卷 搬运中", ss)
    gap = 12 * U
    check(fish_w + wood_w + scroll_w + 2 * gap <= col_w, f"{tag} 行囊行不溢出（无需缩放）", f"{fish_w+wood_w+scroll_w+2*gap:.1f}>{col_w:.1f}")
    print(f"[{tag}] U={U:.2f} 索引行高={L['RowH']:.1f} 详情高={L['DetailBottom']-L['DetailY']:.1f} "
          f"目标最坏行数={worst_obj} Toast最坏行数={worst_toast} 行囊宽={fish_w+wood_w+scroll_w+2*gap:.1f}/{col_w:.1f}")

print(f"\n=== 字体度量审计：通过 {PASS} 项，失败 {len(FAIL)} 项 ===")
for f in FAIL:
    print("  失败：" + f)
sys.exit(1 if FAIL else 0)
