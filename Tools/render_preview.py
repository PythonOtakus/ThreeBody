#!/usr/bin/env python3
"""由 Content/Data/chaoge-world.json 生成可审图的地形预览 PNG 与路线 SVG（仅标准库，无联网）。"""
from __future__ import annotations
import json
import math
import pathlib
import struct
import zlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "Content" / "Data" / "chaoge-world.json").read_text(encoding="utf-8"))
OUT = ROOT / "docs" / "UE5"
OUT.mkdir(parents=True, exist_ok=True)
W, H = 1536, 768
buf = bytearray(W * H * 3)


def clamp(v, a, b):
    return a if v < a else b if v > b else v


def bilinear_map(u, v):
    cols, rows = DATA["terrain"]["mapCols"], DATA["terrain"]["mapRows"]
    colors = DATA["terrain"]["mapColors"]
    u = clamp(u, 0, cols - 1.001)
    v = clamp(v, 0, rows - 1.001)
    x0, y0 = int(u), int(v)
    fx, fy = u - x0, v - y0
    acc = [0.0, 0.0, 0.0]
    for dy, wy in ((0, 1 - fy), (1, fy)):
        for dx, wx in ((0, 1 - fx), (1, fx)):
            i = ((y0 + dy) * cols + (x0 + dx)) * 3
            w = wx * wy
            acc[0] += colors[i] * w
            acc[1] += colors[i + 1] * w
            acc[2] += colors[i + 2] * w
    return acc


for py in range(H):
    v = (py + 0.5) / H * DATA["terrain"]["mapRows"] - 0.5
    for px in range(W):
        u = (px + 0.5) / W * DATA["terrain"]["mapCols"] - 0.5
        r, g, b = bilinear_map(u, v)
        # 轻微等高线明暗，便于审阅地形趋势
        i = (py * W + px) * 3
        buf[i] = int(clamp(r, 0, 255))
        buf[i + 1] = int(clamp(g, 0, 255))
        buf[i + 2] = int(clamp(b, 0, 255))


def px(x, z):
    return (x + 768.0) / 1536.0 * W, (z + 384.0) / 768.0 * H


def blend(ix, iy, r, g, b, a):
    if ix < 0 or iy < 0 or ix >= W or iy >= H:
        return
    i = (iy * W + ix) * 3
    buf[i] = int(buf[i] * (1 - a) + r * a)
    buf[i + 1] = int(buf[i + 1] * (1 - a) + g * a)
    buf[i + 2] = int(buf[i + 2] * (1 - a) + b * a)


def fill_polygon(pts, color, alpha=1.0):
    ys = [p[1] for p in pts]
    for y in range(max(0, int(min(ys))), min(H - 1, int(max(ys))) + 1):
        nodes = []
        j = len(pts) - 1
        for i in range(len(pts)):
            yi, yj = pts[i][1], pts[j][1]
            if (yi < y + 0.5 <= yj) or (yj < y + 0.5 <= yi):
                nodes.append(pts[i][0] + (y + 0.5 - yi) / (yj - yi) * (pts[j][0] - pts[i][0]))
            j = i
        nodes.sort()
        for k in range(0, len(nodes) - 1, 2):
            a, b = int(nodes[k] + 0.5), int(nodes[k + 1] + 0.5)
            for x in range(max(0, a), min(W, b)):
                blend(x, y, color[0], color[1], color[2], alpha)


def line(p0, p1, color, width=2, alpha=1.0, dash=None, gap=None):
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return
    if dash:
        period = dash + (gap or dash)
        steps = int(length / period) + 1
        for k in range(steps):
            a = k * period / length
            b = min(1.0, (k * period + dash) / length)
            line((x0 + dx * a, y0 + dy * a), (x0 + dx * b, y0 + dy * b), color, width, alpha)
        return
    nx, ny = -dy / length, dx / length
    n = int(math.ceil(length * 1.5)) + 1
    rad = width / 2.0
    for i in range(n + 1):
        t = i / n
        cx, cy = x0 + dx * t, y0 + dy * t
        for ox in range(int(-rad - 1), int(rad + 2)):
            for oy in range(int(-rad - 1), int(rad + 2)):
                if ox * ox + oy * oy <= rad * rad + 0.3:
                    blend(int(cx + ox), int(cy + oy), color[0], color[1], color[2], alpha)


def circle(cx, cy, r, color, width=2, alpha=1.0, fill=None, fill_alpha=0.9):
    if fill is not None:
        for y in range(int(cy - r), int(cy + r) + 1):
            for x in range(int(cx - r), int(cx + r) + 1):
                if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                    blend(x, y, fill[0], fill[1], fill[2], fill_alpha)
    steps = max(24, int(r * 4))
    prev = None
    for i in range(steps + 1):
        a = i / steps * math.tau
        p = (cx + math.cos(a) * r, cy + math.sin(a) * r)
        if prev:
            line(prev, p, color, width, alpha, dash=4, gap=3)
        prev = p


# 双湖
for key, col in (("hot", (46, 130, 156)), ("soak", (56, 142, 170))):
    poly = [px(p["x"], p["z"]) for p in DATA["lakes"][key]["mapOutline"]]
    fill_polygon(poly, (24, 62, 80), 0.82)
    fill_polygon(poly, (36, 102, 126), 0.35)
    for i in range(len(poly)):
        line(poly[i], poly[(i + 1) % len(poly)], col, 2.4, 0.95)

# 裂谷线
rift = [px(p["x"], p["z"]) for p in DATA["riftLine"]]
for i in range(len(rift) - 1):
    line(rift[i], rift[i + 1], (18, 22, 28), 8, 0.85)
    line(rift[i], rift[i + 1], (124, 163, 180), 2, 0.9, dash=10, gap=7)

# 路线
style = {
    "alt": ((131, 213, 229), 3.2, 12, 8, 1.0),
    "unlock": ((242, 236, 220), 2.4, 3, 6, 0.95),
    "main": ((246, 191, 102), 4.2, None, None, 1.0),
}
for rt in DATA["routes"].values():
    pts = [px(p["x"], p["z"]) for p in rt["points"]]
    col, w, dash, gap, alpha = style[rt["role"]]
    for i in range(len(pts) - 1):
        line(pts[i], pts[i + 1], (15, 25, 34), w + 2.2, 0.45, dash=dash, gap=gap)
        line(pts[i], pts[i + 1], col, w, alpha, dash=dash, gap=gap)

# 金字塔
pyr = DATA["pyramid"]
pp = [px(c[0], c[1]) for c in pyr["corners"]]
fill_polygon(pp, (15, 20, 27), 0.95)
for i in range(4):
    line(pp[i], pp[(i + 1) % 4], (152, 166, 174), 2.2, 1.0)
pc = px(pyr["x"], pyr["z"])
for c in pp:
    line(pc, c, (124, 138, 146), 1.3, 0.9)
for lv in (1.0, .865, .735, .61, .49, .375, .265, .07):
    # 示意性层级：沿高度收分
    pts = [(pc[0] + (c[0] - pc[0]) * lv, pc[1] + (c[1] - pc[1]) * lv) for c in pp]
    for i in range(4):
        line(pts[i], pts[(i + 1) % 4], (90, 102, 112), 1.1, 0.65)

# 巨摆
for p in DATA["pendulums"]:
    cx, cy = px(p["x"], p["z"])
    circle(cx, cy, 5.0, (214, 225, 232), 1.4, 0.95, fill=(16, 27, 38), fill_alpha=0.9)
    line((cx, cy - 9), (cx, cy + 5), (222, 232, 238), 1.4, 0.9)

# 地标
for r in DATA["regions"]:
    cx, cy = px(r["x"], r["z"])
    circle(cx, cy, 10.0, (249, 206, 135), 2.2, 1.0, fill=(16, 32, 43), fill_alpha=0.92)
    circle(cx, cy, 3.0, (249, 206, 135), 2.0, 1.0)

# 指北与比例尺
nx, ny = W - 44, 46
line((nx, ny + 22), (nx, ny - 12), (246, 231, 196), 3, 1.0)
line((nx, ny - 12), (nx - 6, ny - 1), (246, 231, 196), 3, 1.0)
line((nx, ny - 12), (nx + 6, ny - 1), (246, 231, 196), 3, 1.0)
sx, sy = 26, H - 26
line((sx, sy), (sx + 128, sy), (245, 242, 230), 3, 1.0)
for k in (0, 64, 128):
    line((sx + k, sy - 5), (sx + k, sy + 5), (245, 242, 230), 2, 1.0)


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw.extend(rgb[y * stride:(y + 1) * stride])

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 8)) + chunk(b"IEND", b"")
    path.write_bytes(png)


write_png(OUT / "terrain-preview.png", buf)

# 矢量路线图（嵌入位图底图 + 重绘路线/标注）
def svg_points(points):
    return " ".join(f"{px(p['x'], p['z'])[0]:.1f},{px(p['x'], p['z'])[1]:.1f}" for p in points)


svg = []
svg.append('<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="900" viewBox="0 0 1600 900">')
svg.append('<rect width="1600" height="900" fill="#0c1520"/>')
svg.append('<text x="36" y="46" fill="#f2dfbd" font-family="Microsoft YaHei,Noto Sans SC,sans-serif" font-size="26" font-weight="700">朝歌之路 · 首章地形与路线总览</text>')
svg.append('<text x="1560" y="44" text-anchor="end" fill="#9bb8c4" font-family="Microsoft YaHei,Noto Sans SC,sans-serif" font-size="14">1536 × 768 m · 3 m 高程网格 · 数据源 Web/js/chaoge-data.js</text>')
svg.append('<image href="terrain-preview.png" x="32" y="72" width="1536" height="768"/>')
svg.append('<rect x="32" y="72" width="1536" height="768" fill="none" stroke="#d6b272" stroke-opacity=".55" stroke-width="1.5"/>')
for rt in DATA["routes"].values():
    pts = svg_points(rt["points"])
    if rt["role"] == "main":
        svg.append(f'<polyline points="{pts}" fill="none" stroke="#f6bf66" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round"/>')
    elif rt["role"] == "alt":
        svg.append(f'<polyline points="{pts}" fill="none" stroke="#83d5e5" stroke-width="3" stroke-dasharray="8 7" stroke-linecap="round"/>')
    else:
        svg.append(f'<polyline points="{pts}" fill="none" stroke="#f2ecdc" stroke-width="2.4" stroke-dasharray="2 6" stroke-linecap="round"/>')
for key in ("hot", "soak"):
    pts = svg_points(DATA["lakes"][key]["mapOutline"])
    svg.append(f'<polygon points="{pts}" fill="none" stroke="#9fd0df" stroke-width="2.2"/>')
for r in DATA["regions"]:
    x, y = px(r["x"], r["z"])
    svg.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="13" fill="#10202b" fill-opacity=".94" stroke="#f9ce87" stroke-width="2.2"/>')
    svg.append(f'<text x="{x:.1f}" y="{y + 5:.1f}" text-anchor="middle" fill="#f8ce84" font-family="Arial,sans-serif" font-weight="700" font-size="15">{r["id"]}</text>')
    ly = y + (-24 if r["z"] < -250 else 30)
    svg.append(f'<text x="{x:.1f}" y="{ly:.1f}" text-anchor="middle" fill="#f2eee0" font-family="Microsoft YaHei,Noto Sans SC,sans-serif" font-size="14" stroke="#0b131c" stroke-width="3" paint-order="stroke">{r["name"]} +{r["elev"]}m</text>')
labels = [(40, -128, "避热湖"), (360, -315, "浸泡湖"), (440, -175, "巨摆阵"), (700, -300, "王宫金字塔"), (95, -238, "上层 · 贴壁"), (-245, 236, "下层 · 冰沟"), (-160, 26, "旧仓脊线"), (-150, 122, "绳梯"), (505, -150, "运卷道")]
for wx, wz, t in labels:
    x, y = px(wx, wz)
    svg.append(f'<text x="{x:.1f}" y="{y:.1f}" fill="#bfe2ea" font-family="Microsoft YaHei,Noto Sans SC,sans-serif" font-size="13" stroke="#0b131c" stroke-width="3" paint-order="stroke">{t}</text>')
svg.append('<g font-family="Microsoft YaHei,Noto Sans SC,sans-serif" font-size="13" fill="#d7e4e9">'
           '<line x1="48" y1="868" x2="92" y2="868" stroke="#f6bf66" stroke-width="4.2"/><text x="100" y="872">建议首通 1946 m</text>'
           '<line x1="238" y1="868" x2="282" y2="868" stroke="#83d5e5" stroke-width="3" stroke-dasharray="8 7"/><text x="290" y="872">替代路线</text>'
           '<line x1="388" y1="868" x2="432" y2="868" stroke="#f2ecdc" stroke-width="2.4" stroke-dasharray="2 6"/><text x="440" y="872">解锁捷径（绳梯为垂直崖梯）</text>'
           '<text x="760" y="872" fill="#93aeb9">按 1–8 地标跳转 · 地图随地形数据自动生成</text></g>')
svg.append('</svg>')
(OUT / "route-map.svg").write_text("\n".join(svg), encoding="utf-8")
print("WROTE docs/UE5/terrain-preview.png, docs/UE5/route-map.svg")
