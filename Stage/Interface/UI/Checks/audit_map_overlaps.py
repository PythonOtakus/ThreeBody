#!/usr/bin/env python3
"""舆图标签 / 圆标碰撞审计（可选，依赖 Pillow、本机 UE 5.9 字体）。只读，不启动 UE。"""
from __future__ import annotations
import sys
from pathlib import Path
from PIL import ImageFont

ROOT = Path(__file__).resolve().parents[4]
ENGINE = Path(r"E:\DevTools\UE_5.9")
FONTS = ENGINE / "Engine" / "Content" / "Slate" / "Fonts"
ROB = ImageFont.truetype(str(FONTS / "Roboto-Medium.ttf"), 100)
DROID = ImageFont.truetype(str(FONTS / "DroidSansFallback.ttf"), 100)
EM = 13.333333
LH = 1.25
FAIL = []
PASS = 0


def check(c, n, d=""):
    global PASS
    if c:
        PASS += 1
    else:
        FAIL.append(n + (" — " + str(d) if d else ""))


def tw(s, scale):
    px = EM * scale
    return sum((DROID if ord(ch) >= 0x2E80 else ROB).getlength(ch) * px / 100.0 for ch in s)


def lh(scale):
    return EM * scale * LH


def layout(SW, SH):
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
    return dict(U=U, SW=SW, SH=SH, Mx=SheetX, My=SheetY, Mw=SheetW, Mh=SheetH, R=14 * U)


REG = {
    "A": (-704, 204, "灰白曙光", 12), "B": (-496, 92, "枯树火场", 24), "C": (-284, 156, "缩影岩", 7),
    "D": (-56, 24, "石窗营地", 31), "E": (220, -102, "双星台地", 62), "F": (452, -54, "巨摆外环", 26),
    "G": (662, -154, "王宫洞门", 38), "H": (512, -272, "干仓湖岸", 16),
}


def mp(x, z, L):
    return (L["Mx"] + (x + 768.0) / 1536.0 * L["Mw"], L["My"] + (z + 384.0) / 768.0 * L["Mh"])


def overlap(a, b, pad=1.0):
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


for SW, SH in [(1024, 576), (1280, 720), (1920, 1080)]:
    L = layout(SW, SH)
    U, R = L["U"], L["R"]
    tag = f"{SW}x{SH}"
    labels = []  # (name, x0,y0,x1,y1, kind)
    markers = []
    for rid, (x, z, name, elev) in REG.items():
        px, py = mp(x, z, L)
        markers.append((rid, px, py, R))
        s = 0.95 * U
        txt = f"{name} +{elev:.0f}m"
        w = tw(txt, s)
        h = lh(s)
        if rid == "G":
            right = px - R - 10 * U
            labels.append((f"{rid}标", right - w, py - h / 2, right, py + h / 2, "text"))
        else:
            cx = max(L["Mx"] + w / 2 + 6 * U, min(L["Mx"] + L["Mw"] - w / 2 - 6 * U, px))
            ty = py + R + 4.5 * U
            labels.append((f"{rid}标", cx - w / 2, ty, cx + w / 2, ty + h, "text"))
            if rid == "F":
                t2 = "十三座同相"
                w2 = tw(t2, 0.8 * U); h2 = lh(0.8 * U)
                labels.append(("F副标", cx - w2 / 2, ty + h + 0.6 * U, cx + w2 / 2, ty + h + 0.6 * U + h2, "text"))
    # 裂谷
    rx, ry = mp(-198, 110, L)
    rt = "裂谷 · 上层贴壁 / 下层冰沟"; rs = 0.84 * U; rw = tw(rt, rs); rh = lh(rs)
    labels.append(("裂谷标", rx - rw / 2, ry - rh / 2, rx + rw / 2, ry + rh / 2, "text"))
    # 双湖
    hx, hy = mp(34, -66, L); hs = 0.96 * U; ht = "避热湖"
    hg = tw(ht, hs) + 16 * U; hlh = lh(hs)
    labels.append(("避热湖标", hx - hg / 2, hy - hlh / 2, hx + hg / 2, hy + hlh / 2, "text"))
    sx, sy = mp(404, -291, L); st = "浸泡湖"; sg = tw(st, hs) + 16 * U; y2 = sy - 5 * U
    labels.append(("浸泡湖标", sx - sg / 2, y2 - hlh / 2, sx + sg / 2, y2 + hlh / 2, "text"))
    stt = "已解冻"; sw = tw(stt, 0.78 * U); sh = lh(0.78 * U)
    labels.append(("浸泡湖态", sx - sw / 2, y2 + hlh / 2 + U, sx + sw / 2, y2 + hlh / 2 + U + sh, "text"))
    # 金字塔标
    py_center = mp(676, -208, L)
    corners = [mp(cx, cz, L) for cx, cz in [(661.5, -151.9), (619.9, -222.5), (690.5, -264.1), (732.1, -193.5)]]
    min_cy = min(c[1] for c in corners)
    ptxt = "王宫金字塔"; ps = 0.9 * U; pw = tw(ptxt, ps); ph = lh(ps)
    pcx = max(L["Mx"] + pw / 2 + 6 * U, min(L["Mx"] + L["Mw"] - pw / 2 - 6 * U, py_center[0]))
    ply = max(L["My"] + 5 * U, min_cy - ph - 7 * U)
    labels.append(("金字塔标", pcx - pw / 2, ply, pcx + pw / 2, ply + ph, "text"))
    # 指北与比例尺
    nx, ny = L["Mx"] + L["Mw"] - 25 * U, L["My"] + L["Mh"] - 26 * U
    nw = max(tw("北", 0.82 * U), 22 * U); nh = lh(0.82 * U)
    north_y = ny - 11 * U - nh - 1.5 * U
    labels.append(("指北", nx - nw / 2, north_y, nx + nw / 2, nh + 12 * U + ny - nh, "text"))  # 文本+环范围
    labels.append(("指北环", nx - 11 * U, ny - 11 * U, nx + 11 * U, ny + 11 * U, "ui"))
    sx0, sy0 = L["Mx"] + 16 * U, L["My"] + L["Mh"] - 15 * U
    ln = L["Mw"] * (128.0 / 1536.0)
    slw = tw("128 m", 0.82 * U); slh = lh(0.82 * U)
    labels.append(("比例尺", sx0 + ln / 2 - slw / 2, sy0 - slh - 3.5 * U, sx0 + ln / 2 + slw / 2, sy0 + 4 * U, "ui"))

    # 纸面边界
    for name, x0, y0, x1, y1, kind in labels:
        check(x0 >= L["Mx"] + 1 and y0 >= L["My"] + 1 and x1 <= L["Mx"] + L["Mw"] - 1 and y1 <= L["My"] + L["Mh"] - 1,
              f"{tag} {name} 在图面内", f"({x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f}) vs ({L['Mx']:.1f},{L['My']:.1f},{L['Mx']+L['Mw']:.1f},{L['My']+L['Mh']:.1f})")
    # 标签互撞
    for i in range(len(labels)):
        for j in range(i + 1, len(labels)):
            if overlap(labels[i][1:5], labels[j][1:5], 0.5):
                # 指北文本与指北环属同一组，忽略
                if {labels[i][0], labels[j][0]} == {"指北", "指北环"}:
                    continue
                check(False, f"{tag} 标签不重叠：{labels[i][0]} / {labels[j][0]}",
                      f"{tuple(round(v,1) for v in labels[i][1:5])} vs {tuple(round(v,1) for v in labels[j][1:5])}")
    # 标签压到非自身圆标
    for name, x0, y0, x1, y1, kind in labels:
        for rid, mx, my, mr in markers:
            if name.startswith(rid + "标"):
                continue
            cx = max(x0, min(mx, x1)); cy = max(y0, min(my, y1))
            if (cx - mx) ** 2 + (cy - my) ** 2 < (mr + 1.5 * U) ** 2:
                # 允许金字塔标靠近 H 标？记录为失败
                check(False, f"{tag} {name} 不压圆标 {rid}", f"label=({x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f}) marker=({mx:.1f},{my:.1f})")
    # 圆标互不重叠
    for i in range(len(markers)):
        for j in range(i + 1, len(markers)):
            a, b = markers[i], markers[j]
            d = ((a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5
            check(d > 2 * R + 3 * U, f"{tag} 圆标 {a[0]}/{b[0]} 不重叠", round(d, 1))
    print(f"[{tag}] 标签 {len(labels)} 个，圆标 {len(markers)} 个已检查")
    for name, x0, y0, x1, y1, kind in labels:
        if not (x0 >= L["Mx"] and y0 >= L["My"] and x1 <= L["Mx"] + L["Mw"] and y1 <= L["My"] + L["Mh"]):
            print("  越界：", name, round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1))

print(f"\n=== 舆图碰撞审计：通过 {PASS} 项，失败 {len(FAIL)} 项 ===")
for f in FAIL:
    print("  失败：" + f)
sys.exit(1 if FAIL else 0)
