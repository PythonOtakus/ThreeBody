# -*- coding: utf-8 -*-
"""
HUDNext 离线版面模型（仅离线自检/示意图用，不是 UE 运行时，也不冒充实机截图）。

- 版面公式逐项镜像 Stage/Interface/HUDNext/Overlay/Source/ThreeBody/ThreeBodyHUDLook.inl 与 ThreeBodyHUD.cpp 的
  普通 HUD 排布；文字度量使用 Windows 自带微软雅黑（与当前 HUD 运行时实际加载的 msyh.ttc / msyhbd.ttc 同源），
  按 14.0 px × 画布 Scale 近似 UE Canvas 字形宽度、13.7 × Scale 近似行高。实际 UE 仍以 GetTextSize/FitScale/
  WrapLines 实时测量为准，本模型保留 4% 安全余量用于离线审计。
- 可选依赖 Pillow：仅绘制示意图与做真实字形宽度需要；缺 Pillow 时 check_hud_next.py 会明确跳过版面审计。
"""
import io
import json
import math
import os
import re

try:
    from PIL import Image, ImageDraw, ImageFont
    HAS_PIL = True
except Exception:  # pragma: no cover
    HAS_PIL = False

FONT_DIR = os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts')
FONT_REG = os.path.join(FONT_DIR, 'msyh.ttc')
FONT_BOLD = os.path.join(FONT_DIR, 'msyhbd.ttc')

# ---- 与 C++ 调色板一致（sRGB 十六进制） ----
COL_INK_DEEP = 0x04090A
COL_INK = 0x0A1516
COL_OUTLINE = 0x050D0D
COL_IVORY = 0xF7F2E7
COL_IVORY_DIM = 0xE6E0D4
COL_GOLD = 0xC9A15F
COL_GOLD_BRIGHT = 0xF0D496
COL_GOLD_TEXT = 0xF6DFAE
COL_CYAN = 0x9FDDE2
COL_CYAN_DEEP = 0x4D959C
COL_PATINA = 0x7FB5AB
COL_GOOD = 0xB4E3C4
COL_WARN = 0xF2B566
COL_DANGER = 0xFF8E74
COL_WARM_BRONZE = 0x8B6A3E

TOAST_CROSS_SECONDS = 0.18
TOAST_IN_SECONDS = 0.24
HUD_SIDE_MARGIN = 24.0
HUD_TOP_MARGIN = 16.0
HUD_BOTTOM_MARGIN = 14.0

RESOLUTIONS = [
    (1024, 576), (1280, 720), (1280, 772), (1366, 768), (1600, 900), (1920, 1080), (2560, 1080),
]

_FONT_CACHE = {}


def hexc(h, a=1.0):
    return (h >> 16 & 255, h >> 8 & 255, h & 255, int(round(255 * max(0.0, min(1.0, a)))))


def mix(c1, c2, t):
    t = max(0.0, min(1.0, t))
    r1, g1, b1 = c1 >> 16 & 255, c1 >> 8 & 255, c1 & 255
    r2, g2, b2 = c2 >> 16 & 255, c2 >> 8 & 255, c2 & 255
    return (int(r1 + (r2 - r1) * t) << 16) | (int(g1 + (g2 - g1) * t) << 8) | int(b1 + (b2 - b1) * t)


def clamp(v, a, b):
    return max(a, min(b, v))


def ease_in_out(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def ease_out_cubic(t):
    t = clamp(t, 0.0, 1.0)
    q = 1.0 - t
    return 1.0 - q * q * q


def get_font(px, bold=False):
    px = max(4, int(round(px)))
    key = (px, bold)
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = ImageFont.truetype(FONT_BOLD if bold else FONT_REG, px)
    return _FONT_CACHE[key]


def load_regions(root):
    """从工程数据解析 8 个地标；失败时回退到内置最小集合。返回 list[dict]。"""
    path = os.path.join(root, 'Source', 'ThreeBody', 'Generated', 'ThreeBodyWorldData.cpp')
    fallback = [
        {'id': 'A', 'name': '灰白曙光', 'sub': '初生石坡 · 两人剪影', 'elev': 12.0, 'x': -704.0, 'z': 204.0, 'radius': 52.0,
         'desc': '顺着冻土上的脚印与两道剪影，追上周文王与追随者。风里只有薄薄的天光和远处的雷声。'},
        {'id': 'B', 'name': '枯树火场', 'sub': '枯树 · 熄灭的火塘', 'elev': 24.0, 'x': -496.0, 'z': 92.0, 'radius': 48.0,
         'desc': '半人高的木箱里，细沙正一层层漏过五层方格。枯树下还剩一捧余烬，拾柴、打火，暖一暖冻僵的手。'},
    ]
    try:
        s = io.open(path, encoding='utf-8-sig').read()
        i = s.find('Regions[NumRegions]')
        j = s.find('};', i)
        seg = s[i:j]
        pat = re.compile(
            r"\{\s*TEXT\('(.)'\),\s*TEXT\(\"([^\"]*)\"\),\s*TEXT\(\"([^\"]*)\"\),\s*TEXT\(\"([^\"]*)\"\),\s*"
            r"TEXT\(\"([^\"]*)\"\),\s*([-0-9.]+)f,\s*([-0-9.]+)f,\s*([-0-9.]+)f,\s*([-0-9.]+)f,\s*([-0-9.]+)f,\s*([-0-9.]+)f")
        rows = []
        for m in pat.finditer(seg):
            rows.append({
                'id': m.group(1), 'key': m.group(2), 'name': m.group(3), 'sub': m.group(4), 'desc': m.group(5),
                'elev': float(m.group(10)), 'x': float(m.group(8)), 'z': float(m.group(9)), 'radius': float(m.group(11)),
            })
        if len(rows) == 8:
            return rows
    except Exception:
        pass
    return fallback


class UIM:
    def __init__(self, sw, sh):
        self.SW = float(sw)
        self.SH = float(sh)
        self.U = clamp(self.SH / 720.0, 0.85, 1.5)

    def measure(self, t, scale, bold=False):
        if not t:
            return 0.0
        if not HAS_PIL:
            # 无 Pillow 时的粗略回退（审计仍会标记为 skipped）
            return len(t) * 13.33 * scale
        return get_font(14.0 * scale, bold).getlength(t)

    def lh(self, scale):
        # UE 运行时复合字体经 FreeType 行高测量：约 1.32em，保守按 17.6 px / Scale（实机截图反推约 17.2）
        return 17.6 * scale

    def kc_h(self, scale):
        return self.lh(scale) + 3.5 * self.U

    def kc_w(self, key, scale):
        return max(19.0 * self.U, self.measure(key, scale) + 11.0 * self.U)

    def tracked_w(self, t, scale, tracking, bold=False):
        return sum(self.measure(ch, scale, bold) for ch in t) + max(0, len(t) - 1) * tracking


# ---- 行内键帽分词（镜像 BuildPromptRuns） ----
KEYS = set('ECVRMTH')


def build_prompt_runs(s):
    s = s.strip()
    trailing = False
    if s.endswith('（E）') or s.endswith('(E)'):
        s = s[:-3].strip()
        trailing = True
    runs = []
    buf = ''
    for i, ch in enumerate(s):
        prev = s[i - 1] if i > 0 else ' '
        nxt = s[i + 1] if i + 1 < len(s) else ' '
        prev_a = prev.isascii() and prev.isalpha()
        next_a = nxt.isascii() and nxt.isalpha()
        if ch in KEYS and not prev_a and not next_a:
            if buf:
                runs.append([buf, False])
                buf = ''
            runs.append([ch, True])
        else:
            buf += ch
    if buf:
        runs.append([buf, False])
    if trailing and not (runs and runs[-1][1] and runs[-1][0] == 'E'):
        runs.append(['E', True])
    for i, r in enumerate(runs):
        if not r[1]:
            if i > 0 and runs[i - 1][1]:
                r[0] = r[0].lstrip(' \t')
            if i + 1 < len(runs) and runs[i + 1][1]:
                r[0] = r[0].rstrip(' \t')
    return [r for r in runs if r[1] or r[0]]


def rich_width(ui, runs, scale, key_scale):
    w = 0.0
    any_ = False
    prev_key = False
    gap = 4.0 * ui.U
    for txt, is_key in runs:
        if any_ and (is_key or prev_key):
            w += gap
        w += ui.kc_w(txt, key_scale) if is_key else ui.measure(txt, scale)
        any_ = True
        prev_key = is_key
    return w


def extract_objective_progress(s):
    """镜像 ExtractObjectiveProgress；返回 (found, n, m)。"""
    found = False
    out_n = out_m = 0
    for i, ch in enumerate(s):
        if ch not in '（(':
            continue
        j = i + 1
        n = 0
        d1 = 0
        while j < len(s) and '0' <= s[j] <= '9' and d1 < 4:
            n = n * 10 + int(s[j])
            j += 1
            d1 += 1
        if d1 == 0 or j >= len(s) or s[j] != '/':
            continue
        j += 1
        m = 0
        d2 = 0
        while j < len(s) and '0' <= s[j] <= '9' and d2 < 4:
            m = m * 10 + int(s[j])
            j += 1
            d2 += 1
        if d2 == 0:
            continue
        k = j
        closed = False
        while k < len(s) and k - j <= 8:
            if s[k] in '）)':
                closed = True
                break
            if s[k] in '（(':
                break
            k += 1
        if closed and 2 <= m <= 10 and 0 <= n <= m:
            out_n, out_m, found = n, m, True
    return found, out_n, out_m


def wrap_lines(ui, text, max_w, scale, max_lines=8):
    """近似 Ui.WrapLines（中文逐字、ASCII 词不拆、右引号/句读随前行、最多 max_lines 行）。"""
    if not text:
        return []
    lines = []
    for para in text.split('\n'):
        if not para:
            lines.append('')
            continue
        tokens = []
        word = ''
        for ch in para:
            if ch == ' ':
                if word:
                    tokens.append(word)
                    word = ''
                tokens.append(' ')
            elif (ch.isascii() and (ch.isalnum() or ch in '+-/.:%_')):
                word += ch
            else:
                if word:
                    tokens.append(word)
                    word = ''
                tokens.append(ch)
        if word:
            tokens.append(word)
        cur = ''
        for tok in tokens:
            if tok == ' ':
                if not cur:
                    continue
                if ui.measure(cur + ' ', scale) <= max_w:
                    cur += ' '
                else:
                    lines.append(cur.strip())
                    cur = ''
                continue
            if not cur:
                cur = tok
                if ui.measure(cur, scale) > max_w:
                    part = ''
                    for ch in tok:
                        if part and ui.measure(part + ch, scale) > max_w:
                            lines.append(part)
                            part = ch
                        else:
                            part += ch
                    cur = part
                continue
            cand = cur + tok
            if ui.measure(cand, scale) <= max_w:
                cur = cand
                continue
            if len(tok) == 1 and tok in '，。、；：！？）】》”' and len(cur) > 1:
                last = cur[-1]
                lines.append(cur[:-1].strip())
                cur = last + tok
                if ui.measure(cur, scale) > max_w:
                    lines.append(cur.strip())
                    cur = ''
            else:
                lines.append(cur.strip())
                cur = tok
                if ui.measure(cur, scale) > max_w:
                    part = ''
                    for ch in tok:
                        if part and ui.measure(part + ch, scale) > max_w:
                            lines.append(part)
                            part = ch
                        else:
                            part += ch
                    cur = part
        if cur:
            lines.append(cur.strip())
    if not lines:
        lines = ['']
    out = []
    for ln in lines:
        if ln and ui.measure(ln, scale) > max_w + 0.5:
            out.append(ellipsize(ui, ln, max_w, scale))
        else:
            out.append(ln)
    if max_lines and len(out) > max_lines:
        out = out[:max_lines]
        out[-1] = ellipsize(ui, out[-1], max_w, scale)
    return out


def ellipsize(ui, text, max_w, scale):
    if ui.measure(text, scale) <= max_w or len(text) <= 1:
        return text
    out = text
    while len(out) > 1:
        out = out[:-1]
        if ui.measure(out + '...', scale) <= max_w:
            return out.strip() + '...'
    return out


def fit_scale(ui, text, scale, max_w, min_scale, bold=False, notes=None, label=''):
    w = ui.measure(text, scale, bold)
    if w <= max_w or w <= 1.0:
        return scale
    s = max(min_scale, scale * max_w / w)
    if notes is not None and ui.measure(text, s, bold) > max_w + 0.75:
        notes.append('overflow:%s width=%.1f>max=%.1f at minscale=%.2f' % (label or text[:12], ui.measure(text, s, bold), max_w, s))
    return s


def wrap_subtitle_balanced(ui, text, scale, max_w):
    lines = wrap_lines(ui, text, max_w, scale, 3)
    if len(lines) == 2:
        last_w = ui.measure(lines[1], scale)
        if last_w < max_w * 0.33:
            narrow_w = max(96.0 * ui.U, max_w * 0.74)
            re_lines = wrap_lines(ui, text, narrow_w, scale, 3)
            if len(re_lines) == 2 and ui.measure(re_lines[1], scale) > last_w + 1.0:
                lines = re_lines
    return lines


# ---- 预览画布（仅在 --preview 时创建；离线示意，不是 UE 截图） ----
class Canvas:
    def __init__(self, sw, sh, bg='snow'):
        self.sw = int(sw)
        self.sh = int(sh)
        self.im = Image.new('RGBA', (self.sw, self.sh), (0, 0, 0, 255))
        self.d = ImageDraw.Draw(self.im, 'RGBA')
        if bg == 'snow':
            for y in range(self.sh):
                t = y / max(1, self.sh - 1)
                if t < 0.46:
                    k = t / 0.46
                    r, g, b = int(158 + 34 * k), int(168 + 20 * k), int(184 + 16 * k)
                else:
                    k = (t - 0.46) / 0.54
                    r, g, b = int(196 + 36 * k), int(188 + 30 * k), int(192 + 30 * k)
                self.d.line([(0, y), (self.sw, y)], fill=(r, g, b, 255))
            self._mock_character()
        elif bg == 'ground':
            for y in range(self.sh):
                t = y / max(1, self.sh - 1)
                r, g, b = int(142 + 46 * t), int(92 + 34 * t), int(58 + 24 * t)
                self.d.line([(0, y), (self.sw, y)], fill=(r, g, b, 255))
            self._mock_character()
        elif bg == 'canyon':
            for y in range(self.sh):
                t = y / max(1, self.sh - 1)
                r, g, b = int(64 + 54 * t), int(74 + 40 * t), int(86 + 34 * t)
                self.d.line([(0, y), (self.sw, y)], fill=(r, g, b, 255))
            self._mock_character()
        else:
            self.d.rectangle([0, 0, self.sw, self.sh], fill=(24, 32, 36, 255))

    def _mock_character(self):
        cx = self.sw // 2
        cy = int(self.sh * 0.70)
        u = self.sh / 720.0
        self.d.ellipse([cx - 22 * u, cy - 165 * u, cx + 22 * u, cy - 118 * u], fill=(40, 34, 30, 255))
        self.d.rounded_rectangle([cx - 30 * u, cy - 122 * u, cx + 30 * u, cy - 18 * u], radius=int(18 * u), fill=(188, 92, 42, 255))
        self.d.rounded_rectangle([cx - 27 * u, cy - 30 * u, cx + 27 * u, cy + 58 * u], radius=int(12 * u), fill=(34, 88, 82, 255))

    def overlay(self):
        ov = Image.new('RGBA', (self.sw, self.sh), (0, 0, 0, 0))
        return ov, ImageDraw.Draw(ov, 'RGBA')

    def commit(self, ov):
        self.im = Image.alpha_composite(self.im, ov)
        self.d = ImageDraw.Draw(self.im, 'RGBA')


class Painter:
    """计算版面矩形；若传入 Canvas 则同时绘制近似示意。"""

    def __init__(self, ui, cv=None, regions=None):
        self.ui = ui
        self.cv = cv
        self.regions = regions or []
        self.rects = {}
        self.notes = []
        self.metrics = {}

    def note_rect(self, name, x0, y0, x1, y1):
        if name in self.rects:
            a = self.rects[name]
            self.rects[name] = (min(a[0], x0), min(a[1], y0), max(a[2], x1), max(a[3], y1))
        else:
            self.rects[name] = (x0, y0, x1, y1)

    # ---- primitives ----
    def text(self, x, y, s, scale, col, bold=False, alpha=1.0, align=0):
        ui = self.ui
        w = ui.measure(s, scale, bold)
        if self.cv is None or alpha <= 0.004 or not s:
            return w
        px = 14.0 * scale
        f = get_font(px, bold)
        tx = x
        if align == 1:
            tx = x - w / 2
        elif align == 2:
            tx = x - w
        # dark outline + shadow approximation
        ov, od = self.cv.overlay()
        edge = hexc(COL_OUTLINE, 0.85 * alpha)
        for dx, dy in ((0, 1.25 * ui.U), (0.9 * ui.U, 0), (-0.9 * ui.U, 0), (0, -0.6 * ui.U)):
            od.text((tx + dx, y + dy), s, font=f, fill=edge)
        od.text((tx, y), s, font=f, fill=hexc(col, alpha))
        self.cv.commit(ov)
        return w

    def tracked(self, x, y, s, scale, tracking, col, bold=False, alpha=1.0, align=0):
        ui = self.ui
        widths = [ui.measure(ch, scale, bold) for ch in s]
        total = sum(widths) + max(0, len(s) - 1) * tracking
        cur = x
        if align == 1:
            cur -= total / 2
        elif align == 2:
            cur -= total
        if self.cv is not None:
            for ch, w in zip(s, widths):
                self.text(cur, y, ch, scale, col, bold, alpha, 0)
                cur += w + tracking
        return total

    def line(self, x1, y1, x2, y2, col, thick=1.0, alpha=1.0):
        if self.cv is None or alpha <= 0.004:
            return
        self.cv.d.line([(x1, y1), (x2, y2)], fill=hexc(col, alpha), width=max(1, int(round(max(0.75, thick * self.ui.U)))))

    def hairline(self, x1, y1, x2, y2, col, alpha):
        self.line(x1, y1, x2, y2, COL_OUTLINE, 2.5, 0.26 * alpha)
        self.line(x1, y1, x2, y2, col, 0.9, 0.84 * alpha)

    def arc(self, cx, cy, r, a0, a1, col, thick=1.2, alpha=1.0, segments=0):
        if self.cv is None or alpha <= 0.004 or r <= 0:
            return
        span = abs(a1 - a0)
        n = segments if segments > 0 else clamp(int(math.ceil(span / (2 * math.pi) * 32)), 4, 48)
        prev = (cx + math.cos(a0) * r, cy + math.sin(a0) * r)
        for i in range(1, n + 1):
            a = a0 + (a1 - a0) * i / n
            q = (cx + math.cos(a) * r, cy + math.sin(a) * r)
            self.line(prev[0], prev[1], q[0], q[1], col, thick, alpha)
            prev = q

    def ring(self, cx, cy, r, col, thick=1.2, alpha=1.0, segments=30):
        self.arc(cx, cy, r, 0, 2 * math.pi, col, thick, alpha, segments)

    def disc(self, cx, cy, r, col, alpha=1.0):
        if self.cv is None or alpha <= 0.004 or r <= 0.2:
            return
        ov, od = self.cv.overlay()
        od.ellipse([cx - r, cy - r, cx + r, cy + r], fill=hexc(col, alpha))
        self.cv.commit(ov)

    def diamond(self, cx, cy, r, col, alpha=1.0, filled=False, thick=0.9):
        if self.cv is None or alpha <= 0.004:
            return
        pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
        if filled:
            ov, od = self.cv.overlay()
            od.polygon(pts, fill=hexc(col, alpha))
            self.cv.commit(ov)
        else:
            for i in range(4):
                a, b = pts[i], pts[(i + 1) % 4]
                self.line(a[0], a[1], b[0], b[1], col, thick, alpha)

    def dashed(self, x1, y1, x2, y2, col, thick, dash_px, gap_px, alpha=1.0):
        if self.cv is None or alpha <= 0.004:
            return
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        if length < 0.5:
            return
        dash = max(0.6, dash_px)
        gap = max(0.6, gap_px)
        ix, iy = dx / length, dy / length
        s = 0.0
        while s < length:
            e = min(length, s + dash)
            self.line(x1 + ix * s, y1 + iy * s, x1 + ix * e, y1 + iy * e, col, thick, alpha)
            s += dash + gap

    def glow(self, cx, cy, w, h, strength, col=COL_INK_DEEP, alpha=1.0):
        if self.cv is None or strength * alpha <= 0.004 or w <= 0.5 or h <= 0.5:
            return
        # approximate 64x64 radial Glow texture
        layers = 6
        ov, od = self.cv.overlay()
        for i in range(layers, 0, -1):
            k = i / layers
            s = strength * alpha * (1.0 - k * 0.78) * 0.30
            od.ellipse([cx - w * 0.5 * k, cy - h * 0.5 * k, cx + w * 0.5 * k, cy + h * 0.5 * k], fill=hexc(col, s))
        self.cv.commit(ov)

    def softbox(self, x, y, w, h, corner, col, alpha=1.0):
        if self.cv is None or alpha <= 0.004 or w <= 0.1 or h <= 0.1:
            return
        ov, od = self.cv.overlay()
        r = max(2.0, min(corner, min(w, h) * 0.5))
        od.rounded_rectangle([x, y, x + w, y + h], radius=r, fill=hexc(col, alpha))
        self.cv.commit(ov)

    def scrim(self, x, y, w, h, corner, alpha=1.0):
        if self.cv is None:
            return
        self.glow(x + w * 0.5, y + h * 0.5, w * 1.32, h * 2.15, 0.26, COL_INK_DEEP, alpha)
        self.softbox(x, y, w, h, corner, COL_INK_DEEP, 0.42 * alpha)

    def keycap(self, x, y, key, scale, tone=COL_GOLD_TEXT, alpha=1.0, box_h=None):
        ui = self.ui
        w = ui.kc_w(key, scale)
        h = box_h if (box_h and box_h > 1.0) else ui.kc_h(scale)
        self.softbox(x, y, w, h, min(8.0 * ui.U, h * 0.46), COL_INK_DEEP, 0.74 * alpha)
        self.line(x + w * 0.26, y + 0.9 * ui.U, x + w * 0.74, y + 0.9 * ui.U, tone, 0.8, 0.55 * alpha)
        tw = ui.measure(key, scale)
        self.text(x + (w - tw) * 0.5, y + (h - ui.lh(scale)) * 0.5, key, scale, tone, False, 0.98 * alpha, 0)
        return w

    def rich(self, runs, x, y, scale, key_scale, text_col, e_col, other_col, alpha=1.0, align=0):
        ui = self.ui
        total = rich_width(ui, runs, scale, key_scale)
        cur = x
        if align == 1:
            cur -= total / 2
        elif align == 2:
            cur -= total
        lh = ui.lh(scale)
        kh = ui.kc_h(key_scale)
        gap = 4.0 * ui.U
        any_ = False
        prev_key = False
        for txt, is_key in runs:
            if any_ and (is_key or prev_key):
                cur += gap
            if is_key:
                self.keycap(cur, y + (lh - kh) * 0.5 + 0.4 * ui.U, txt, key_scale, e_col if txt == 'E' else other_col, alpha)
                cur += ui.kc_w(txt, key_scale)
            else:
                self.text(cur, y, txt, scale, text_col, False, alpha, 0)
                cur += ui.measure(txt, scale)
            any_ = True
            prev_key = is_key
        return total

    # ---- icons (simplified schematic) ----
    def icon_flame(self, cx, cy, r, col, alpha=1.0):
        if self.cv is None:
            return
        self.diamond(cx, cy, r, col, alpha, filled=False, thick=1.1)

    def icon_sun(self, cx, cy, r, col, alpha=1.0):
        self.ring(cx, cy, r * 0.5, col, 1.0, alpha, 12)
        for i in range(8):
            a = i * math.pi / 4
            self.line(cx + math.cos(a) * r * 0.82, cy + math.sin(a) * r * 0.82,
                      cx + math.cos(a) * r * (1.28 if i % 2 == 0 else 1.1), cy + math.sin(a) * r * (1.28 if i % 2 == 0 else 1.1), col, 0.9, alpha)

    def icon_star4(self, cx, cy, r, col, alpha=1.0):
        self.line(cx - r, cy, cx + r, cy, col, 0.95, alpha)
        self.line(cx, cy - r, cx, cy + r, col, 0.95, alpha)
        self.diamond(cx, cy, r * 0.4, col, alpha * 0.7, filled=True)

    def icon_crescent(self, cx, cy, r, col, alpha=1.0):
        self.arc(cx, cy, r, math.radians(-70), math.radians(125), col, 1.15, alpha, 14)
        self.arc(cx + r * 0.34, cy - r * 0.12, r * 0.72, math.radians(-55), math.radians(110), col, 0.95, alpha * 0.8, 10)


def hud_left_column_w(sw, u):
    return clamp(sw * 0.33, 304.0 * u, 392.0 * u)


def key_hints_width(ui):
    u = ui.U
    k1 = ui.kc_w('M', 0.76 * u)
    l1 = ui.measure('舆图', 0.84 * u)
    k2 = ui.kc_w('H', 0.70 * u)
    l2 = ui.measure('隐界', 0.76 * u)
    return k1 + 4 * u + l1 + 12 * u + k2 + 4 * u + l2


# ============================================================================
# 版面镜像（普通 HUD）
# ============================================================================
def layout_scene(p, st):
    """计算（并可选绘制）整套普通 HUD；返回 p.rects。st 为 SceneState。"""
    ui = p.ui
    SW, SH, U = ui.SW, ui.SH, ui.U
    regions = p.regions
    reg = regions[st.region % len(regions)] if regions else {'id': 'A', 'name': '灰白曙光', 'sub': '初生石坡 · 两人剪影', 'desc': '', 'elev': 12}

    # ---- 危机边缘氛围（低透明四角暗涌） ----
    strength = 0.0
    ccol = COL_DANGER
    if st.rescue:
        strength = 0.20 * (0.82 + 0.18 * math.sin(st.t * 6.2))
    elif st.warmth < 25.0:
        strength = 0.12 * clamp((25.0 - st.warmth) / 25.0, 0, 1) * (0.78 + 0.22 * math.sin(st.t * 4.4))
    elif st.heat > 65.0:
        ccol = COL_WARN
        strength = 0.14 * clamp((st.heat - 65.0) / 35.0, 0, 1) * (0.80 + 0.20 * math.sin(st.t * 5.0))
    if strength > 0.004 and p.cv is not None:
        p.glow(0, 0, SW * 0.52, SH * 0.62, strength, ccol)
        p.glow(SW, 0, SW * 0.52, SH * 0.62, strength, ccol)
        p.glow(0, SH, SW * 0.44, SH * 0.50, strength * 0.82, ccol)
        p.glow(SW, SH, SW * 0.44, SH * 0.50, strength * 0.82, ccol)
        p.glow(SW * 0.5, SH * 1.02, SW * 0.88, SH * 0.30, strength * 0.58, ccol)

    # ---- Vitals ----
    VX = HUD_SIDE_MARGIN * U
    VBottom = SH - HUD_BOTTOM_MARGIN * U
    VW = clamp(SW * 0.29, 272.0 * U, 372.0 * U)
    Row1S, StateS, SupS0 = 0.98 * U, 0.94 * U, 0.96 * U
    LH1, LHS, LHSup = ui.lh(Row1S), ui.lh(StateS), ui.lh(SupS0)
    PadTop = 6.0 * U
    VH = PadTop + LH1 + 6.5 * U + 8.0 * U + LHS + 7.5 * U + LHSup + 6.5 * U
    VTop = VBottom - VH
    R = 21.5 * U
    Cx = VX + R + 3.0 * U
    Cy = VTop + PadTop + 21.0 * U
    ColX = Cx + R + 13.0 * U
    VRX = VX + VW
    ColW = max(80.0 * U, VRX - ColX)
    p.scrim(VX - 9.0 * U, VTop - 4.0 * U, VW + 14.0 * U, VH + 11.0 * U, 17.0 * U, 0.94)
    p.note_rect('vitals', VX - 9.0 * U, VTop - 4.0 * U, VX + VW + 5.0 * U, VBottom + 7.0 * U)
    p.line(VX - U, VTop - 2.0 * U, VX + 46.0 * U, VTop - 2.0 * U, COL_GOLD, 1.0, 0.46)
    wfrac = clamp(st.warmth / 100.0, 0, 1)
    wt_tone = COL_DANGER if st.warmth < 25 else (COL_WARN if st.warmth < 55 else COL_GOLD_BRIGHT)
    low_pulse = 0.72 + 0.28 * math.sin(st.t * 4.6)
    if st.warmth < 25:
        p.glow(Cx, Cy, R * 3.6, R * 3.6, 0.20 * low_pulse, COL_DANGER)
    # dial
    a0 = math.radians(135.0)
    sweep = math.radians(270.0)
    ta = a0 + sweep * 0.25
    p.line(Cx + math.cos(ta) * R * 1.04, Cy + math.sin(ta) * R * 1.04, Cx + math.cos(ta) * R * 1.23, Cy + math.sin(ta) * R * 1.23, COL_DANGER, 1.1, 0.86)
    for i in range(13):
        a = a0 + sweep * i / 12.0
        r0 = R * 1.12
        r1 = r0 + (3.0 if i % 3 == 0 else 1.7) * U
        p.line(Cx + math.cos(a) * r0, Cy + math.sin(a) * r0, Cx + math.cos(a) * r1, Cy + math.sin(a) * r1, COL_IVORY_DIM, 0.8, 0.62)
    p.arc(Cx, Cy, R, a0, a0 + sweep, COL_IVORY_DIM, 2.3, 0.28, 30)
    fill_span = sweep * clamp(wfrac, 0.008, 1.0)
    p.arc(Cx, Cy, R, a0, a0 + fill_span, wt_tone, 2.8, low_pulse if st.warmth < 25 else 1.0, 30)
    ea = a0 + fill_span
    ex, ey = Cx + math.cos(ea) * R, Cy + math.sin(ea) * R
    p.disc(ex, ey, 3.6 * U, COL_INK_DEEP, 0.88)
    p.disc(ex, ey, 2.1 * U, wt_tone, 0.99)
    wv = int(round(st.warmth))
    vscale = (1.04 if wv >= 100 else 1.22) * U
    p.text(Cx, Cy - ui.lh(vscale) * 0.5 + 0.5 * U, str(wv), vscale, COL_IVORY if st.warmth >= 25 else mix(COL_DANGER, COL_IVORY, 0.3 * low_pulse), True, 1.0, 1)
    cap_s = 0.86 * U
    cap_y = Cy + R * 1.12 + 4.5 * U
    cap_w = ui.measure('体温', cap_s)
    cap_group = cap_w + 13 * U
    p.icon_flame(Cx - cap_group * 0.5 + 3.5 * U, cap_y + ui.lh(cap_s) * 0.5, 4.0 * U, wt_tone, 0.98)
    p.text(Cx - cap_group * 0.5 + 11 * U, cap_y, '体温', cap_s, COL_IVORY_DIM, False, 0.94)
    # heat
    htone = COL_DANGER if st.heat > 65 else (COL_WARN if st.heat > 30 else COL_CYAN)
    Row1Y = VTop + PadTop
    p.icon_sun(ColX + 5.5 * U, Row1Y + LH1 * 0.5, 5.2 * U, htone, 0.98)
    p.text(ColX + 14 * U, Row1Y, '热暴露', Row1S, COL_IVORY_DIM, False, 0.94)
    p.text(VRX, Row1Y + (LH1 - ui.lh(Row1S)) * 0.5, '%02d / 100' % int(round(st.heat)), Row1S, htone if st.heat > 30 else COL_IVORY, True, 0.98, 2)
    GY = Row1Y + LH1 + 6.5 * U
    p.line(ColX, GY, VRX, GY, COL_IVORY_DIM, 2.2, 0.30)
    for i, tf in enumerate((0.30, 0.65, 1.0)):
        tx = ColX + ColW * tf
        p.line(tx, GY - 2.6 * U, tx, GY + 2.6 * U, COL_WARN if i == 0 else (COL_DANGER if i == 1 else COL_IVORY_DIM), 1.0, 0.88)
    if st.heat / 100.0 > 0.004:
        fx = ColX + ColW * st.heat / 100.0
        hot_pulse = 0.72 + 0.28 * math.sin(st.t * 5.0)
        if st.heat > 65:
            p.glow(fx, GY, 22 * U, 22 * U, 0.30 * hot_pulse, htone)
        p.line(ColX, GY, fx, GY, htone, 2.7, 0.98)
        p.disc(fx, GY, 4.2 * U, COL_INK_DEEP, 0.90)
        p.disc(fx, GY, 2.4 * U, htone, 0.99)
    # state line
    StateY = GY + 8.0 * U
    danger_state = st.state_col == COL_DANGER
    dot_pulse = (0.65 + 0.35 * math.sin(st.t * 5.4)) if danger_state else 1.0
    if danger_state:
        p.glow(ColX + 3 * U, StateY + LHS * 0.5, 18 * U, 18 * U, 0.22 * dot_pulse, st.state_col)
    p.disc(ColX + 3 * U, StateY + LHS * 0.5, 2.7 * U, st.state_col, 0.94 * dot_pulse)
    st_fit = fit_scale(ui, st.state_line, StateS, ColW - 11 * U, 0.68 * U, False, p.notes, 'vitals.state')
    p.text(ColX + 11 * U, StateY, st.state_line, st_fit, st.state_col, False, 0.97)
    # supplies
    RowTop = StateY + LHS + 7.5 * U
    RowCy = RowTop + LHSup * 0.5
    fish = '鱼干 %d' % st.ration
    wood = '碎柴 %d/%d' % (st.wood, st.wood_target)
    scroll = '皮卷 搬运中' if st.carry else '皮卷 未持'
    SS, KS, Gap = SupS0, 0.70 * U, 10.0 * U
    def supply_w(lbl, has_key):
        return 13.0 * U + ui.measure(lbl, SS) + ((4.0 * U + ui.kc_w('R', KS)) if has_key else 0.0)
    raw = supply_w(fish, True) + supply_w(wood, False) + supply_w(scroll, False)
    if raw + Gap * 2 > ColW:
        if raw + 8.0 * U <= ColW:
            Gap = max(4.0 * U, (ColW - raw) * 0.5)
        else:
            shrink = ColW / (raw + 8.0 * U)
            SS *= shrink
            KS *= shrink
            Gap = 4.0 * U
            p.notes.append('vitals.supplies shrunk to %.2f' % SS)
    curx = ColX
    for kind, lbl, key, tone, alpha, has_key in (
        (0, fish, 'R', COL_IVORY if st.ration > 0 else COL_IVORY_DIM, 0.98 if st.ration > 0 else 0.72, True),
        (1, wood, '', COL_GOLD_TEXT if st.wood > 0 else COL_IVORY_DIM, 0.98, False),
        (2, scroll, '', COL_GOLD_BRIGHT if st.carry else COL_IVORY_DIM, 0.99 if st.carry else 0.82, False),
    ):
        if kind == 0:
            p.icon_flame(curx + 5.5 * U, RowCy, 3.2 * U, tone, alpha)  # fish icon placeholder
        elif kind == 1:
            p.diamond(curx + 5.5 * U, RowCy, 3.0 * U, tone, alpha, filled=False)
        else:
            p.ring(curx + 5.5 * U, RowCy, 2.8 * U, tone, 0.9, alpha, 10)
        p.text(curx + 13 * U, RowCy - ui.lh(SS) * 0.5, lbl, SS, tone, False, alpha)
        nx = curx + 13 * U + ui.measure(lbl, SS)
        if has_key:
            nx += 4 * U
            p.keycap(nx, RowCy - ui.kc_h(KS) * 0.5, key, KS, COL_GOLD_TEXT, alpha * 0.96)
            nx += ui.kc_w(key, KS)
        curx = nx + Gap
    if curx - Gap - 2.0 * U > VRX + 0.5:
        p.notes.append('vitals.supplies overflow right=%.1f>%.1f' % (curx - Gap, VRX))

    # ---- Chronicle（行记） ----
    CH_X = HUD_SIDE_MARGIN * U
    CH_W = min(SW * 0.27, 420.0 * U)
    CH_S = 0.86 * U
    Indent = 14.0 * U
    CH_LH = ui.lh(CH_S)
    CH_Step = CH_LH + 1.8 * U
    P = clamp(st.chronicle_pulse, 0, 1)
    has_prev = bool(st.chronicle_prev) and st.chronicle
    CH_Bottom = VTop - 10.0 * U
    if st.chronicle:
        lines = wrap_lines(ui, st.chronicle, CH_W - Indent, CH_S, 2)
        CurH = len(lines) * CH_Step - 1.8 * U if lines else 0.0
        EchoS = 0.80 * U
        EchoStep = ui.lh(EchoS) + 3.0 * U
        CurTop = CH_Bottom - CurH
        BlkTop = CurTop - ((EchoStep + 4.0 * U) if has_prev else 0.0)
        NewA = clamp((1.0 - P) / 0.24, 0, 1) if has_prev else 1.0
        EchoA = P * 0.46 if has_prev else 0.0
        scrim_top = BlkTop if (has_prev and EchoA > 0.01) else CurTop
        scrim_h = (CurTop + CurH) - scrim_top
        p.glow(CH_X + CH_W * 0.45, scrim_top + scrim_h * 0.5, CH_W * 1.14, max(40.0 * U, scrim_h * 2.5 + 12.0 * U), 0.20, COL_INK_DEEP)
        p.softbox(CH_X - 10.0 * U, scrim_top - 4.0 * U, CH_W + 14.0 * U, scrim_h + 8.0 * U, 12.0 * U, COL_INK_DEEP, 0.26)
        LineX = CH_X + 3.0 * U
        p.line(LineX, scrim_top + 2.0 * U, LineX, CurTop - 2.0 * U, COL_CYAN, 0.85, (0.30 + 0.30 * P))
        p.line(LineX, CurTop + 2.0 * U, LineX, CurTop + max(CurH - 2.0 * U, CH_LH * 0.5 + 2.0 * U), COL_GOLD, 0.95, 0.42 + 0.30 * P)
        p.diamond(LineX, CurTop + CH_LH * 0.5, 3.0 * U, COL_CYAN, (0.78 + 0.20 * P) * max(NewA, 0.25), filled=True)
        p.disc(LineX, CurTop + CH_LH * 0.5, 1.3 * U, COL_CYAN, 0.92 * max(NewA, 0.25))
        if has_prev and EchoA > 0.01:
            echo = ellipsize(ui, st.chronicle_prev, CH_W - Indent, EchoS)
            slide = (1.0 - P) * 4.0 * U
            p.text(CH_X + Indent, CurTop - EchoStep - slide, echo, EchoS, COL_IVORY_DIM, False, EchoA)
        if NewA > 0.01:
            slide_in = (clamp((P - 0.76) / 0.24, 0, 1) * 5.0 * U) if has_prev else 0.0
            for i, ln in enumerate(lines):
                p.text(CH_X + Indent, CurTop + i * CH_Step + slide_in, ln, CH_S, COL_IVORY, False, 0.94 * NewA)
        rect_top = CurTop - ((EchoStep if has_prev else 0.0))
        rect_top = min(rect_top, CurTop - (EchoStep + 4.0 * U if (has_prev and EchoA > 0.01) else 0.0)) - 4.0 * U
        p.note_rect('chronicle', CH_X - 10.0 * U, rect_top, CH_X + CH_W + 4.0 * U, min(CH_Bottom + 4.0 * U, VTop - 6.0 * U))

    # ---- Key hints ----
    KH_bottom = SH - 12.0 * U
    KeyScale, LblScale = 0.76 * U, 0.84 * U
    KH = ui.kc_h(KeyScale)
    RowTopK = KH_bottom - KH
    K1W = ui.kc_w('M', KeyScale)
    L1W = ui.measure('舆图', LblScale)
    Key2Scale, Lbl2Scale = 0.70 * U, 0.76 * U
    K2W = ui.kc_w('H', Key2Scale)
    K2H = ui.kc_h(Key2Scale)
    L2W = ui.measure('隐界', Lbl2Scale)
    GapKL, GapGroup = 4.0 * U, 12.0 * U
    W1 = K1W + GapKL + L1W
    W2 = K2W + GapKL + L2W
    TotalW = W1 + GapGroup + W2
    KX0 = SW - HUD_SIDE_MARGIN * U - TotalW
    p.glow(SW - HUD_SIDE_MARGIN * U - TotalW * 0.5 + 2.0 * U, RowTopK + KH * 0.5, TotalW + 64.0 * U, 56.0 * U, 0.42, COL_INK_DEEP)
    p.keycap(KX0, RowTopK, 'M', KeyScale, COL_GOLD_TEXT, 0.98)
    p.text(KX0 + K1W + GapKL, RowTopK + (KH - ui.lh(LblScale)) * 0.5, '舆图', LblScale, COL_IVORY, False, 0.96)
    p.disc(KX0 + W1 + GapGroup * 0.5, RowTopK + KH * 0.5, 1.2 * U, COL_IVORY_DIM, 0.45)
    X2 = KX0 + W1 + GapGroup
    p.keycap(X2, RowTopK + (KH - K2H) * 0.5, 'H', Key2Scale, COL_IVORY_DIM, 0.86)
    p.text(X2 + K2W + GapKL, RowTopK + (KH - ui.lh(Lbl2Scale)) * 0.5, '隐界', Lbl2Scale, COL_IVORY_DIM, False, 0.82)
    p.note_rect('keyhints', KX0 - 6.0 * U, RowTopK - 3.0 * U, SW - HUD_SIDE_MARGIN * U + 4.0 * U, KH_bottom + 4.0 * U)

    # ---- Objective ----
    OX_R = SW - HUD_SIDE_MARGIN * U
    OTop = HUD_TOP_MARGIN * U
    OPadX = 15.0 * U
    OW = clamp(SW * 0.30, 286.0 * U, 398.0 * U)
    OX = OX_R - OW
    OCX = OX + OPadX
    OCW = OW - OPadX * 2
    full = st.objective
    if '：' in full:
        tag, body = full.split('：', 1)
    elif ':' in full:
        tag, body = full.split(':', 1)
    else:
        tag, body = '', full
    body = body.strip().rstrip('。')
    HeadScale, HeadTrack = 0.80 * U, 1.8 * U
    HeadH = ui.lh(HeadScale)
    TagScale0, BodyScale, BodyGap = 1.06 * U, 1.0 * U, 2.4 * U
    cury = OTop
    HeadY = cury
    cury += HeadH + 2.5 * U
    tag_y = None
    tag_scale = TagScale0
    tag_w = 0.0
    if tag:
        tag_y = cury
        tag_scale = fit_scale(ui, tag, TagScale0, OCW - 14.0 * U, 0.82 * U, True, p.notes, 'objective.tag')
        tag_w = ui.measure(tag, tag_scale, True)
        cury += ui.lh(tag_scale) + 1.5 * U
    body_lines = wrap_lines(ui, body, OCW, BodyScale, 3)
    if len(body_lines) >= 3 and ui.measure(body, BodyScale) > sum(ui.measure(l, BodyScale) for l in body_lines) + 1.0:
        p.notes.append('objective.body truncated>%d lines' % len(body_lines))
    body_y = cury
    body_step = ui.lh(BodyScale) + BodyGap
    body_h = len(body_lines) * body_step - BodyGap
    cury = body_y + body_h
    found_prog, prog_n, prog_m = extract_objective_progress(full)
    pips_y = None
    if found_prog:
        pips_y = cury + 5.5 * U
        cury = pips_y + 3.2 * U
    end_y = None
    end_scale = 0.80 * U
    end_text = '长夜纪事 · 第 137 号文明 · 四十八年'
    if st.ending:
        end_y = cury + 7.0 * U
        end_scale = fit_scale(ui, end_text, 0.80 * U, OCW - 28.0 * U, 0.66 * U, False, p.notes, 'objective.ending')
        cury = end_y + ui.lh(end_scale)
    content_bottom = cury
    PlateX, PlateY = OX - 6.0 * U, OTop - 3.0 * U
    PlateW, PlateH = OW + 12.0 * U, (content_bottom + 12.0 * U) - PlateY
    pulse = clamp(st.obj_pulse, 0, 1)
    p.scrim(PlateX, PlateY, PlateW, PlateH, 16.0 * U, 0.92 + 0.08 * pulse)
    p.line(PlateX + 6.0 * U, PlateY + 1.0 * U, PlateX + PlateW - 8.0 * U, PlateY + 1.0 * U, COL_GOLD, 0.85, 0.34 + 0.36 * pulse)
    p.note_rect('objective', PlateX, PlateY, PlateX + PlateW, PlateY + PlateH)
    head_w = ui.tracked_w('当前目标', HeadScale, HeadTrack)
    p.tracked(OX_R - OPadX, HeadY, '当前目标', HeadScale, HeadTrack, COL_GOLD_TEXT, True, 0.90 + 0.10 * pulse, 2)
    head_mid = HeadY + HeadH * 0.5
    line_r = OX_R - OPadX - head_w - 9.0 * U
    line_l = OCX + 12.0 * U
    if line_r > line_l + 8.0 * U:
        p.hairline(line_l, head_mid, line_r, head_mid, COL_GOLD, 0.56 + 0.32 * pulse)
        p.diamond(line_l - 7.5 * U, head_mid, 2.4 * U, COL_GOLD_BRIGHT, 0.75 + 0.25 * pulse)
        p.disc(line_l - 7.5 * U, head_mid, 1.1 * U, COL_GOLD_BRIGHT, 0.86)
    if tag:
        tag_mid = tag_y + ui.lh(tag_scale) * 0.5
        p.disc(OCX + 3.5 * U, tag_mid, 3.8 * U, COL_GOLD_BRIGHT, 0.94)
        p.disc(OCX + 3.5 * U, tag_mid, 1.4 * U, COL_INK_DEEP, 0.96)
        p.text(OCX + 13.0 * U, tag_y, tag, tag_scale, mix(COL_GOLD_TEXT, COL_IVORY, 0.22 * pulse), True, 0.99)
        if OCX + 13.0 * U + tag_w > OX + OW - OPadX + 1.0:
            p.notes.append('objective.tag overflow')
    for i, ln in enumerate(body_lines):
        p.text(OCX, body_y + i * body_step, ln, BodyScale, COL_IVORY, False, 0.96 + 0.04 * pulse)
        if ui.measure(ln, BodyScale) > OCW + 1.0:
            p.notes.append('objective.body line overflow: %s' % ln[:10])
    if found_prog:
        seg_gap = 3.5 * U
        seg_w = min(18.0 * U, (OCW - (prog_m - 1) * seg_gap) / prog_m)
        seg_h = 3.0 * U
        for i in range(prog_m):
            sx = OCX + i * (seg_w + seg_gap)
            if i < prog_n:
                p.softbox(sx, pips_y, seg_w, seg_h, seg_h * 0.5, COL_GOLD_BRIGHT, 0.97)
            else:
                p.softbox(sx, pips_y, seg_w, seg_h, seg_h * 0.5, COL_INK_DEEP, 0.70)
                p.line(sx + 2.0 * U, pips_y + seg_h * 0.5, sx + seg_w - 2.0 * U, pips_y + seg_h * 0.5, COL_IVORY_DIM, 0.8, 0.34)
    if end_y is not None:
        mid_y = end_y + ui.lh(end_scale) * 0.5
        for i in range(3):
            p.icon_star4(OCX + 5.0 * U + i * 7.0 * U, mid_y, 3.0 * U, COL_GOLD_BRIGHT if i == 1 else COL_CYAN, 0.92)
        p.text(OCX + 28.0 * U, end_y, end_text, end_scale, COL_GOLD_TEXT, False, 0.96)
    if pulse > 0.02:
        bar_h = (content_bottom - OTop + 8.0 * U) * ease_out_cubic(pulse)
        p.line(PlateX + 6.5 * U, OTop + 1.0 * U, PlateX + 6.5 * U, OTop + 1.0 * U + bar_h, COL_GOLD_BRIGHT, 1.8, 0.72 * pulse)

    # ---- Identity (compact / banner) ----
    IX, IY = HUD_SIDE_MARGIN * U, HUD_TOP_MARGIN * U
    MaxColW = hud_left_column_w(SW, U)
    IMR = 14.5 * U
    ICx, ICy = IX + IMR + 4.0 * U, IY + IMR + 2.0 * U
    ITX = IX + IMR * 2.0 + 14.0 * U
    Name = reg['name']
    NameScale0 = 1.24 * U
    NameFit = fit_scale(ui, Name, NameScale0, min(MaxColW - (ITX - IX) - 4.0 * U, 250.0 * U), 0.86 * U, True, p.notes, 'identity.compact.name')
    NameY = IY + 1.0 * U
    NameH = ui.lh(NameFit)
    Meta = '已访 %d/%d · 海拔 +%.0f m' % (st.visited_count, st.num_regions, reg['elev'])
    if st.follow:
        Meta += ' · 同伴同行'
    MetaScale = 0.80 * U
    MetaFit = fit_scale(ui, Meta, MetaScale, min(MaxColW - (ITX - IX) - 2.0 * U, 270.0 * U), 0.68 * U, False, p.notes, 'identity.compact.meta')
    MetaY = NameY + NameH + 0.5 * U
    CompactBottom = max(ICy + IMR, MetaY + ui.lh(MetaFit)) + 2.0 * U
    BannerAlpha = 0.0
    if st.banner:
        In_ = ease_out_cubic(clamp(st.banner_age / 0.42, 0, 1))
        Out_ = 1.0 - ease_in_out(clamp((st.banner_age - 4.0) / 0.95, 0, 1))
        BannerAlpha = min(In_, Out_)
    CompactA = (1.0 - clamp(BannerAlpha * 1.45, 0, 1)) if st.region >= 0 else 1.0
    if CompactA > 0.004:
        NameW = ui.measure(Name, NameFit, True)
        MetaW = ui.measure(Meta, MetaFit)
        PlateX = IX - 10.0 * U
        PlateY = IY - 5.0 * U
        PlateW = (ITX - PlateX) + max(max(NameW, MetaW), IMR * 2.0) + 12.0 * U
        PlateH = (CompactBottom + 3.0 * U) - PlateY
        p.scrim(PlateX, PlateY, PlateW, PlateH, 16.0 * U, CompactA * 0.92)
        p.note_rect('identity_compact', PlateX, PlateY, PlateX + PlateW, PlateY + PlateH)
        p.line(IX - 3.0 * U, ICy - IMR - 1.0 * U, IX - 3.0 * U, ICy + IMR + 1.0 * U, COL_GOLD, 1.25, 0.72 * CompactA)
        p.disc(ICx, ICy, IMR, COL_INK_DEEP, 0.72 * CompactA)
        p.ring(ICx, ICy, IMR, COL_GOLD, 1.3, 0.96 * CompactA, 26)
        p.arc(ICx, ICy, IMR + 3.0 * U, math.radians(204), math.radians(248), COL_CYAN, 1.0, (0.5 + 0.3 * (0.5 + 0.5 * math.sin(st.t * 1.7))) * CompactA, 8)
        p.text(ICx, ICy - ui.lh(1.0 * U) * 0.5 + 0.5 * U, reg['id'], 1.0 * U, COL_GOLD_BRIGHT, True, 0.99 * CompactA, 1)
        p.text(ITX, NameY, Name, NameFit, COL_IVORY, True, CompactA)
        p.text(ITX, MetaY, Meta, MetaFit, COL_IVORY_DIM, False, 0.94 * CompactA)

    IdentityBottom = CompactBottom
    if st.banner and BannerAlpha > 0.004:
        W = MaxColW
        age = st.banner_age
        In_ = ease_out_cubic(clamp(age / 0.42, 0, 1))
        BX = IX - (1.0 - In_) * 8.0 * U
        PadX = 15.0 * U
        EyS = 0.80 * U
        EyY = IY + 11.0 * U
        EyLH = ui.lh(EyS)
        MainTop = EyY + EyLH + 5.0 * U
        TitleScale0, SubScale, DescScale, MetaScaleB = 1.78 * U, 0.92 * U, 0.88 * U, 0.80 * U
        MedR = 21.0 * U
        NameH2 = ui.lh(TitleScale0)
        SubH = ui.lh(SubScale)
        MainH = max(MedR * 2.0, NameH2 + SubH - 2.0 * U)
        DescY = MainTop + MainH + 7.0 * U
        DescLines = wrap_lines(ui, reg['desc'], W - PadX * 2.0, DescScale, 2)
        if len(DescLines) == 2 and len(reg['desc']) > 0 and sum(len(x) for x in DescLines) < len(reg['desc']) - 1:
            p.notes.append('identity.desc truncated')
        DescStep = ui.lh(DescScale) + 1.8 * U
        DescBottom = DescY + len(DescLines) * DescStep - 1.8 * U
        MetaY2 = DescBottom + 6.0 * U
        MetaLH = ui.lh(MetaScaleB)
        MetaLineY = MetaY2 + MetaLH * 0.5
        CardH = (MetaY2 + MetaLH + 11.0 * U) - IY
        BannerBottom = IY + CardH + 2.0 * U
        p.scrim(BX - 6.0 * U, IY - 3.0 * U, W + 12.0 * U, CardH + 9.0 * U, 16.0 * U, BannerAlpha * 0.96)
        p.line(IX - 10.0 * U, IY + 3.0 * U, IX - 10.0 * U, IY + CardH - 1.0 * U, COL_GOLD, 1.35, 0.72 * BannerAlpha)
        p.note_rect('identity_banner', BX - 10.0 * U, IY - 4.0 * U, BX + W + 6.0 * U, min(IY + CardH + 6.0 * U, CompactBottom + 40.0 * U))
        E1 = ease_out_cubic(clamp((age - 0.04) / 0.34, 0, 1))
        E2 = ease_out_cubic(clamp((age - 0.12) / 0.38, 0, 1))
        E4 = ease_out_cubic(clamp((age - 0.32) / 0.42, 0, 1))
        Eyebrow = '朝歌之路 · 地标 %d / %d' % (st.region + 1, st.num_regions)
        EyebrowW = ui.measure(Eyebrow, EyS, True)
        p.text(BX + PadX, EyY + (1.0 - E1) * 3.0 * U, Eyebrow, EyS, COL_GOLD_TEXT, True, BannerAlpha * 0.95 * E1)
        LineX0 = BX + PadX + EyebrowW + 10.0 * U
        LineX1 = BX + W - PadX
        if LineX1 > LineX0 + 12.0 * U:
            p.line(LineX0, EyY + EyLH * 0.52, LineX1, EyY + EyLH * 0.52, COL_GOLD, 0.85, 0.52 * BannerAlpha)
        MedCx = BX + PadX + MedR
        MedCy = MainTop + MainH * 0.5
        p.glow(MedCx, MedCy, MedR * 4.2, MedR * 4.2, 0.22 * BannerAlpha * E2, COL_CYAN_DEEP)
        p.disc(MedCx, MedCy, MedR, COL_INK_DEEP, 0.60 * BannerAlpha * E2)
        p.ring(MedCx, MedCy, MedR, COL_GOLD, 1.45, 0.96 * BannerAlpha * E2, 28)
        p.arc(MedCx, MedCy, MedR + 3.4 * U, math.radians(202), math.radians(250), COL_CYAN, 1.05, (0.55 + 0.3 * (0.5 + 0.5 * math.sin(st.t * 1.8))) * BannerAlpha * E2, 10)
        p.text(MedCx, MedCy - ui.lh(1.70 * U) * 0.5 + 0.5 * U, reg['id'], 1.70 * U, COL_GOLD_BRIGHT, True, 0.99 * BannerAlpha * E2, 1)
        TX2 = MedCx + MedR + 12.0 * U
        MaxTW = BX + W - PadX - TX2
        TitleScale = fit_scale(ui, reg['name'], TitleScale0, MaxTW, 1.12 * U, True, p.notes, 'identity.banner.title')
        p.text(TX2, MainTop - 1.0 * U + (1.0 - E2) * 5.0 * U, reg['name'], TitleScale, COL_IVORY, True, 0.99 * BannerAlpha * E2)
        SubFit = fit_scale(ui, reg['sub'], SubScale, MaxTW, 0.76 * U, False, p.notes, 'identity.banner.sub')
        p.text(TX2, MainTop + NameH2 - 3.0 * U + (1.0 - E2) * 5.0 * U, reg['sub'], SubFit, COL_CYAN, False, 0.97 * BannerAlpha * E2)
        for i, ln in enumerate(DescLines):
            LE = ease_out_cubic(clamp((age - 0.22 - i * 0.06) / 0.36, 0, 1))
            p.text(BX + PadX, DescY + i * DescStep + (1.0 - LE) * 4.0 * U, ln, DescScale, COL_IVORY_DIM, False, 0.96 * BannerAlpha * LE)
            if ui.measure(ln, DescScale) > W - PadX * 2.0 + 1.0:
                p.notes.append('identity.banner.desc line overflow')
        EM = BannerAlpha * E4
        p.line(BX + PadX, MetaLineY, BX + PadX + 26.0 * U, MetaLineY, COL_GOLD_BRIGHT, 1.1, 0.82 * EM)
        p.diamond(BX + PadX - 0.5 * U, MetaLineY, 1.8 * U, COL_GOLD_BRIGHT, 0.88 * EM)
        BannerMeta = '海拔 +%.0f m · 已访 %d / %d' % (reg['elev'], st.visited_count, st.num_regions)
        if st.follow:
            BannerMeta += ' · 同伴同行'
        BannerMetaS = fit_scale(ui, BannerMeta, MetaScaleB, W - PadX * 2.0 - 32.0 * U, 0.66 * U, False, p.notes, 'identity.banner.meta')
        p.text(BX + PadX + 32.0 * U, MetaY2, BannerMeta, BannerMetaS, COL_GOLD_TEXT, False, 0.96 * EM)
        IdentityBottom = IY + CardH + 2.0 * U

    # ---- Fire panel ----
    if st.fire_panel:
        FX = HUD_SIDE_MARGIN * U
        FW = MaxColW
        FY = IdentityBottom + 10.0 * U
        FPX = 14.0 * U
        InnerW = FW - FPX * 2.0
        TitleS = 0.98 * U
        TitleLH = ui.lh(TitleS)
        RowBS = 0.88 * U
        RowBLH = ui.lh(RowBS)
        RowCS = 0.84 * U
        RowCLH = ui.lh(RowCS)
        HintS = 0.86 * U
        HintLH = ui.lh(HintS)
        TopPad, GapA, GapB, GapC = 10.0 * U, 6.0 * U, 5.5 * U, 5.0 * U
        bShowBar = st.fire_busy
        BottomPad = (12.0 if bShowBar else 9.0) * U
        RowAY = FY + TopPad
        RowBY = RowAY + TitleLH + GapA
        RowCY = RowBY + RowBLH + GapB
        ChipH = RowCLH + 4.0 * U
        RowCH = max(RowCLH, ChipH)
        HintY = RowCY + RowCH + GapC
        FH = (HintY + HintLH + BottomPad) - FY
        p.scrim(FX - 5.0 * U, FY - 2.0 * U, FW + 10.0 * U, FH + 6.0 * U, 16.0 * U, 1.0)
        tone_c = COL_GOLD_BRIGHT if st.fire_lit else (COL_WARN if st.fire_busy else COL_GOLD)
        p.line(FX - U, FY + 3.0 * U, FX - U, FY + FH - 3.0 * U, tone_c, 1.3, 0.70)
        p.note_rect('fire', FX - 5.0 * U, FY - 2.0 * U, FX + FW + 5.0 * U, FY + FH + 4.0 * U)
        p.icon_flame(FX + FPX + 5.0 * U, RowAY + TitleLH * 0.5, 5.2 * U, tone_c, 0.98)
        Title = 'B 枯树火塘' if st.fire_title_b else '枯树火塘'
        p.text(FX + FPX + 15.0 * U, RowAY, Title, TitleS, COL_GOLD_TEXT, True, 0.98)
        TitleW = ui.measure(Title, TitleS, True)
        if st.fire_lit:
            head_text = '营火已燃 · 火势渐旺' if st.fire_igniting else '营火已燃 · 回暖中'
            head_col = COL_GOOD
        elif st.fire_busy:
            head_text = '火星刚溅起 · 引火物未燃'
            head_col = COL_WARN
        elif st.fire_strikes > 0:
            head_text = '火星已起 · 引火物未燃'
            head_col = COL_WARN
        else:
            head_text = '引火物未燃'
            head_col = COL_IVORY_DIM
        HeadS = fit_scale(ui, head_text, 0.84 * U, max(60.0 * U, FW - FPX * 2.0 - TitleW - 34.0 * U), 0.64 * U, False, p.notes, 'fire.head')
        p.text(FX + FW - FPX, RowAY + (TitleLH - ui.lh(HeadS)) * 0.5, head_text, HeadS, head_col, False, 0.97, 2)
        # Row B
        PipW, PipH, PipGap = 22.0 * U, 5.4 * U, 3.6 * U
        Needed = st.fire_needed
        PipsW = Needed * (PipW + PipGap) - PipGap
        PipsY = RowBY + (RowBLH - PipH) * 0.5
        for i in range(Needed):
            px0 = FX + FPX + i * (PipW + PipGap)
            p.softbox(px0, PipsY, PipW, PipH, PipH * 0.5, COL_INK_DEEP, 0.78)
            p.line(px0 + PipH * 0.5, PipsY + 0.5 * U, px0 + PipW - PipH * 0.5, PipsY + 0.5 * U, COL_IVORY_DIM, 0.75, 0.32)
            frac = 0.0
            fill = COL_WARN
            if st.fire_lit:
                frac = 1.0
                fill = COL_GOLD_BRIGHT if i == Needed - 1 else COL_WARN
            elif i < st.fire_strikes:
                frac = 1.0
                fill = COL_WARN
            elif i == st.fire_strikes and st.fire_spark > 0:
                frac = st.fire_spark
            if frac > 0.02:
                p.softbox(px0, PipsY, max(PipH, PipW * clamp(frac, 0, 1)), PipH, PipH * 0.5, fill, 0.97)
        strike_lbl = '打火 %d/%d' % (st.fire_strikes, Needed)
        LabelW = ui.measure(strike_lbl, RowBS)
        LabelX = FX + FPX + PipsW + 7.5 * U
        p.text(LabelX, RowBY + (RowBLH - ui.lh(RowBS)) * 0.5, strike_lbl, RowBS, COL_IVORY, False, 0.97)
        if st.fire_lit:
            main_text = st.fire_main or '仅胸口暖 +3.0/s'
            main_col = COL_WARN if '胸口' in main_text else COL_GOOD
        elif st.wood < 3:
            main_text = '碎柴不足 · 先拾满 3 捆'
            main_col = COL_WARN
        elif st.fire_busy:
            main_text = '火星未落 · 稍候再打'
            main_col = COL_WARN
        else:
            main_text = '按 E 打火 · 第 3 次点燃'
            main_col = COL_IVORY
        MainAvail = max(64.0 * U, (FX + FW - FPX) - (LabelX + LabelW + 8.0 * U))
        MainS = fit_scale(ui, main_text, 0.86 * U, MainAvail, 0.60 * U, False, p.notes, 'fire.main')
        p.text(FX + FW - FPX, RowBY + (RowBLH - ui.lh(MainS)) * 0.5, main_text, MainS, main_col, False, 0.97, 2)
        if LabelX + LabelW > FX + FW - FPX - ui.measure(main_text, MainS) - 4.0 * U:
            p.notes.append('fire.rowB label/main crowded')
        # Row C
        wind = '西北风 → 东南'
        WindS = fit_scale(ui, wind, 0.78 * U, FW * 0.34, 0.62 * U, False, p.notes, 'fire.wind')
        WindW = ui.measure(wind, WindS)
        WindX = FX + FW - FPX - WindW
        p.text(WindX, RowCY + (RowCH - ui.lh(WindS)) * 0.5, wind, WindS, COL_CYAN, False, 0.94)
        p.diamond(WindX - 6.0 * U, RowCY + RowCH * 0.5, 1.6 * U, COL_CYAN, 0.55)
        LeftAvail = max(80.0 * U, WindX - 10.0 * U - (FX + FPX))
        if st.fire_lit:
            flags = [('背火', st.flags[0]), ('蹲下', st.flags[1]), ('背风', st.flags[2])]
            FlagS0 = 0.80 * U
            def chip_w(S_, idx):
                val = '是' if flags[idx][1] else '否'
                return 13.7 * U + ui.measure(flags[idx][0], S_) + 4.0 * U + ui.measure(val, S_) + 7.0 * U
            ChipGap = 5.0 * U
            FlagS = FlagS0
            chips_w0 = chip_w(FlagS0, 0) + chip_w(FlagS0, 1) + chip_w(FlagS0, 2) + ChipGap * 2
            if chips_w0 > LeftAvail:
                FlagS = max(0.62 * U, FlagS0 * LeftAvail / chips_w0)
            fx = FX + FPX
            ChipY = RowCY + (RowCH - ChipH) * 0.5
            for i in range(3):
                cw = chip_w(FlagS, i)
                on = flags[i][1]
                p.softbox(fx, ChipY, cw, ChipH, ChipH * 0.5, mix(COL_GOOD, COL_INK_DEEP, 0.78) if on else COL_INK_DEEP, (0.72 if on else 0.50))
                if on:
                    p.disc(fx + 9.2 * U, ChipY + ChipH * 0.5, 2.3 * U, COL_GOOD, 0.98)
                else:
                    p.ring(fx + 9.2 * U, ChipY + ChipH * 0.5, 2.0 * U, COL_IVORY_DIM, 0.8, 0.55, 10)
                val = '是' if on else '否'
                ty = ChipY + (ChipH - ui.lh(FlagS)) * 0.5
                nx = fx + 13.7 * U
                p.text(nx, ty, flags[i][0], FlagS, COL_IVORY_DIM, False, 0.95)
                p.text(nx + ui.measure(flags[i][0], FlagS, False) + 4.0 * U, ty, val, FlagS, COL_GOOD if on else COL_IVORY_DIM, False, 0.98 if on else 0.72)
                fx += cw + ChipGap
            if fx - ChipGap > WindX - 8.0 * U:
                p.notes.append('fire.chips overlap wind')
            if st.next_hint:
                next_hint = st.next_hint
            elif not st.flags[0]:
                next_hint = '再加速：挪步转身背对火堆'
            elif not st.flags[1]:
                next_hint = '再加速：按 C 蹲下'
            elif not st.flags[2]:
                next_hint = '再加速：移到火堆东南侧背风'
            else:
                next_hint = '已达最佳回暖：背火 + 蹲下 + 背风'
            best = all(st.flags)
            NextS = fit_scale(ui, next_hint, HintS, InnerW, 0.64 * U, False, p.notes, 'fire.hint')
            p.text(FX + FPX, HintY, next_hint, NextS, COL_GOLD_TEXT if (best or st.fire_igniting) else COL_IVORY, False, 0.96)
        else:
            rule = '前两次只溅火星，第 3 次点燃'
            RuleS = fit_scale(ui, rule, RowCS, LeftAvail, 0.62 * U, False, p.notes, 'fire.rule')
            p.text(FX + FPX, RowCY + (RowCH - ui.lh(RuleS)) * 0.5, rule, RuleS, COL_IVORY_DIM, False, 0.95)
            need_wood = st.wood < 3
            tip = '碎柴不足：先在枯树下按 E 拾柴（需 3 捆）' if need_wood else '打火后：背火 / 蹲下 / 背风可叠加回暖 · 背风面在东南侧'
            TipS = fit_scale(ui, tip, HintS, InnerW, 0.62 * U, False, p.notes, 'fire.tip')
            p.text(FX + FPX, HintY, tip, TipS, COL_WARN if need_wood else COL_CYAN, False, 0.95)
        if bShowBar:
            BarY = FY + FH - 6.5 * U
            bar_frac = st.fire_bar
            p.line(FX + FPX, BarY, FX + FW - FPX, BarY, COL_IVORY_DIM, 2.0, 0.26)
            if bar_frac > 0.005:
                fx1 = FX + FPX + InnerW * clamp(bar_frac, 0, 1)
                p.line(FX + FPX, BarY, fx1, BarY, COL_WARN, 2.6, 0.98)
                p.disc(fx1, BarY, 3.3 * U, COL_INK_DEEP, 0.88)
                p.disc(fx1, BarY, 1.9 * U, COL_WARN, 0.99)

    # ---- Sundial + wayfinder ----
    SD_Cx = SW * 0.5
    SD_Top = 13.0 * U
    SD_R = 20.0 * U
    SD_Cy = SD_Top + SD_R
    p.glow(SD_Cx, SD_Top + 21.0 * U, SD_R * 6.4, 76.0 * U, 0.30, COL_INK_DEEP)
    sky_c = COL_CYAN if st.sky == 'night' else (COL_WARN if st.sky == 'heat' else (mix(COL_CYAN, COL_IVORY, 0.35) if st.sky == 'blue' else COL_GOLD_BRIGHT))
    p.arc(SD_Cx, SD_Cy, SD_R * 1.42, math.radians(190), math.radians(238), COL_CYAN_DEEP, 0.9, 0.58, 12)
    p.arc(SD_Cx, SD_Cy, SD_R * 1.42, math.radians(302), math.radians(350), COL_CYAN_DEEP, 0.9, 0.58, 12)
    for i, ang in enumerate((202, 224, 316, 338)):
        tw = 0.62 + 0.38 * math.sin(st.t * 0.9 + i * 1.6)
        p.disc(SD_Cx + math.cos(math.radians(ang)) * SD_R * 1.42, SD_Cy + math.sin(math.radians(ang)) * SD_R * 1.42, (2.0 if i % 2 == 0 else 1.5) * U, COL_GOLD_BRIGHT if i % 2 == 0 else COL_CYAN, 0.8 * tw)
    p.line(SD_Cx - SD_R * 1.26, SD_Cy, SD_Cx + SD_R * 1.26, SD_Cy, COL_GOLD, 1.25, 0.90)
    p.diamond(SD_Cx - SD_R * 1.40, SD_Cy, 2.1 * U, COL_GOLD_BRIGHT, 0.82)
    p.diamond(SD_Cx + SD_R * 1.40, SD_Cy, 2.1 * U, COL_GOLD_BRIGHT, 0.82)
    p.arc(SD_Cx, SD_Cy, SD_R, math.pi, 2 * math.pi, COL_GOLD, 1.7, 0.95, 24)
    p.arc(SD_Cx, SD_Cy, SD_R * 0.78, math.pi + math.radians(10), 2 * math.pi - math.radians(10), COL_PATINA, 1.0, 0.62, 18)
    for i in range(13):
        a = math.pi + math.pi * i / 12.0
        major = 1.0 if i % 3 == 0 else 0.55
        r0 = SD_R * 0.88
        r1 = r0 + (3.0 + 2.4 * major) * U
        p.line(SD_Cx + math.cos(a) * r0, SD_Cy + math.sin(a) * r0, SD_Cx + math.cos(a) * r1, SD_Cy + math.sin(a) * r1, COL_GOLD_BRIGHT if i % 3 == 0 else COL_GOLD, 0.95, 0.55 + 0.4 * major)
    phase = (st.game_time * 0.045 + 0.16 * {'dusk': 0, 'night': 1, 'heat': 2, 'blue': 3}.get(st.sky, 0)) % 1.0
    ang = math.pi + phase * math.pi
    px, py = SD_Cx + math.cos(ang) * SD_R * 0.72, SD_Cy + math.sin(ang) * SD_R * 0.72
    p.line(SD_Cx, SD_Cy, px, py, COL_IVORY, 1.4, 0.94)
    p.disc(SD_Cx, SD_Cy, 3.4 * U, COL_GOLD_BRIGHT, 0.96)
    p.disc(px, py, 2.6 * U, sky_c, 0.98)
    p.ring(px, py, 5.6 * U, sky_c, 0.9, 0.55, 16)
    LabelScale = 0.94 * U
    label = '天象 · ' + st.sky_label
    LW = ui.measure(label, LabelScale, True)
    LH = ui.lh(LabelScale)
    LY = SD_Cy + 10.5 * U
    IconW = 13.0 * U
    PillW = LW + IconW + 20.0 * U
    PillX = SD_Cx - PillW * 0.5
    p.softbox(PillX, LY - 3.5 * U, PillW, LH + 7.0 * U, 11.0 * U, COL_INK_DEEP, 0.38)
    if st.sky == 'night':
        p.icon_crescent(PillX + 10.0 * U + 4.8 * U, LY + LH * 0.5, 5.0 * U, sky_c, 0.96)
    else:
        p.icon_sun(PillX + 10.0 * U + 4.8 * U, LY + LH * 0.5, 5.0 * U, sky_c, 0.96)
    p.text(PillX + 10.0 * U + IconW, LY, label, LabelScale, COL_IVORY, True, 0.98)
    p.line(SD_Cx - LW * 0.28, LY + LH + 3.4 * U, SD_Cx + LW * 0.28, LY + LH + 3.4 * U, sky_c, 0.9, 0.46)
    Bottom = LY + LH + 4.5 * U
    if st.flying:
        FS, KS = 0.84 * U, 0.78 * U
        runs = build_prompt_runs('飞行观景 · 按 V 落地')
        FW_ = rich_width(ui, runs, FS, KS)
        FH_ = ui.lh(FS)
        FY_ = Bottom + 3.0 * U
        p.softbox(SD_Cx - (FW_ + 22.0 * U) * 0.5, FY_ - 2.5 * U, FW_ + 22.0 * U, FH_ + 5.0 * U, 10.0 * U, COL_INK_DEEP, 0.38)
        p.rich(runs, SD_Cx, FY_, FS, KS, COL_CYAN, COL_CYAN, COL_CYAN, 0.98, 1)
        Bottom = FY_ + FH_ + 3.5 * U
    p.note_rect('topcenter', SD_Cx - max(PillW * 0.5, SD_R * 1.42), SD_Top - 3.0 * U, SD_Cx + max(PillW * 0.5, SD_R * 1.42), Bottom + 1.0 * U)
    WY = Bottom + 3.5 * U
    HalfW = 98.0 * U
    BaseY = WY + 9.0 * U
    if st.waypoint:
        letter, tname, dist = st.waypoint
        P1 = '下一处 · '
        P2 = '%s %s' % (letter, tname)
        P3 = '  %.0f m' % dist
        S1, S2, S3 = 0.80 * U, 0.88 * U, 0.82 * U
        W1_, W2_, W3_ = ui.measure(P1, S1), ui.measure(P2, S2, True), ui.measure(P3, S3)
        MaxW = min(SW * 0.34, 420.0 * U)
        Fit = 1.0 if W1_ + W2_ + W3_ <= MaxW else max(0.72, MaxW / (W1_ + W2_ + W3_))
        TX = SD_Cx - (W1_ + W2_ + W3_) * Fit * 0.5
        TY = BaseY + 8.0 * U
        k_ = 0.92
        p.line(SD_Cx - HalfW, BaseY, SD_Cx - HalfW * 0.36, BaseY, COL_GOLD, 0.85, 0.36 * k_)
        p.line(SD_Cx - HalfW * 0.36, BaseY, SD_Cx + HalfW * 0.36, BaseY, COL_GOLD_BRIGHT, 0.95, 0.62 * k_)
        p.line(SD_Cx + HalfW * 0.36, BaseY, SD_Cx + HalfW, BaseY, COL_GOLD, 0.85, 0.36 * k_)
        for ang_ in (-60.0, -30.0, 0.0, 30.0, 60.0):
            tx_ = SD_Cx + (ang_ / 72.0) * HalfW
            th_ = (4.2 if ang_ == 0 else 2.6) * U
            p.line(tx_, BaseY - th_ * 0.5, tx_, BaseY + th_ * 0.5, COL_GOLD_BRIGHT if ang_ == 0 else COL_GOLD, 0.8, 0.64 if ang_ == 0 else 0.44)
        rel = st.bearing
        if rel > 72.0:
            ax, s_ = SD_Cx + HalfW + 6.5 * U, 1.0
            p.line(ax - s_ * 3.6 * U, BaseY - 3.4 * U, ax + s_ * U, BaseY, COL_GOLD_BRIGHT, 1.1, 0.82)
            p.line(ax - s_ * 3.6 * U, BaseY + 3.4 * U, ax + s_ * U, BaseY, COL_GOLD_BRIGHT, 1.1, 0.82)
        elif rel < -72.0:
            ax, s_ = SD_Cx - HalfW - 6.5 * U, -1.0
            p.line(ax - s_ * 3.6 * U, BaseY - 3.4 * U, ax + s_ * U, BaseY, COL_GOLD_BRIGHT, 1.1, 0.82)
            p.line(ax - s_ * 3.6 * U, BaseY + 3.4 * U, ax + s_ * U, BaseY, COL_GOLD_BRIGHT, 1.1, 0.82)
        clamped = clamp(rel / 72.0, -1.0, 1.0)
        nx = SD_Cx + clamped * HalfW
        ahead = 1.0 - clamp(abs(rel) / 72.0, 0, 1)
        near_pulse = 0.72 + 0.28 * math.sin(st.t * 3.6)
        p.glow(nx, BaseY, 24.0 * U, 24.0 * U, 0.22 + 0.18 * ahead, COL_GOLD_BRIGHT)
        p.disc(nx, BaseY, 3.6 * U, COL_INK_DEEP, 0.86)
        p.disc(nx, BaseY, 2.2 * U, COL_GOLD_BRIGHT, 0.98)
        p.line(nx, BaseY, nx, BaseY + 4.6 * U, COL_GOLD_BRIGHT, 1.0, 0.86)
        if ahead > 0.82:
            p.ring(nx, BaseY, 6.2 * U, COL_GOLD_BRIGHT, 0.9, (0.45 + 0.35 * near_pulse) * ahead, 14)
        p.text(TX, TY + (ui.lh(S2 * Fit) - ui.lh(S1 * Fit)) * 0.5, P1, S1 * Fit, COL_GOLD_TEXT, False, 0.88)
        p.text(TX + W1_ * Fit, TY, P2, S2 * Fit, COL_IVORY, True, 0.98)
        p.text(TX + (W1_ + W2_) * Fit, TY + (ui.lh(S2 * Fit) - ui.lh(S3 * Fit)) * 0.5, P3, S3 * Fit, COL_CYAN, False, 0.94)
        p.metrics['wayfinder_fit'] = Fit
        p.note_rect('topcenter', SD_Cx - HalfW - 12.0 * U, WY - 4.0 * U, SD_Cx + HalfW + 12.0 * U, TY + ui.lh(S2 * Fit) + 2.0 * U)
        if (W1_ + W2_ + W3_) * Fit > SW * 0.40 + 1.0:
            p.notes.append('wayfinder text wider than 40% screen')
    else:
        S_ = 0.82 * U
        p.text(SD_Cx, WY + 1.0 * U, '八处已访 · 自由探索', S_, COL_GOLD_TEXT, False, 0.86, 1)
        p.note_rect('topcenter', SD_Cx - 90.0 * U, WY - 2.0 * U, SD_Cx + 90.0 * U, WY + ui.lh(S_) + 2.0 * U)

    # ---- Center stack from bottom: observe -> prompt -> toast -> pendulum -> rescue ----
    BottomAnchor = SH - HUD_BOTTOM_MARGIN * U
    stack_top = BottomAnchor
    observe_at_bottom = False
    if st.observe_alpha > 0.01:
        OScale = 0.96 * U
        Label_ = '观星定盘 · 保持伫立'
        Pct_ = '%d%%' % int(round(st.observe_frac * 100.0))
        PadX_ = 18.0 * U
        PadY_ = 9.0 * U
        IconW_ = 14.0 * U
        LW_ = ui.measure(Label_, OScale, True)
        PW_ = ui.measure(Pct_, OScale, True)
        InnerW_ = max(clamp(SW * 0.26, 190.0 * U, 300.0 * U), LW_ + PW_ + IconW_ + 18.0 * U)
        PillW_ = InnerW_ + PadX_ * 2
        LabelH_ = ui.lh(OScale)
        PillH_ = PadY_ + LabelH_ + 8.0 * U + 6.0 * U + PadY_
        In_ = ease_out_cubic(clamp(st.observe_alpha, 0, 1))
        PillY_ = BottomAnchor - PillH_ - (1.0 - In_) * 5.0 * U
        PillX_ = SD_Cx - PillW_ * 0.5
        oa = st.observe_alpha
        p.scrim(PillX_, PillY_, PillW_, PillH_, min(16.0 * U, PillH_ * 0.5), oa * 0.95)
        p.line(SD_Cx - InnerW_ * 0.28, PillY_ - 2.6 * U, SD_Cx - 8.0 * U, PillY_ - 2.6 * U, COL_CYAN, 0.9, 0.42 * oa)
        p.line(SD_Cx + 8.0 * U, PillY_ - 2.6 * U, SD_Cx + InnerW_ * 0.28, PillY_ - 2.6 * U, COL_CYAN, 0.9, 0.42 * oa)
        p.diamond(SD_Cx, PillY_ - 2.6 * U, 2.2 * U, COL_GOLD_BRIGHT, 0.90 * oa, filled=True)
        RowY_ = PillY_ + PadY_
        p.icon_star4(PillX_ + PadX_ + 5.0 * U, RowY_ + LabelH_ * 0.5, 4.2 * U, COL_GOLD_BRIGHT, 0.94 * oa)
        p.text(PillX_ + PadX_ + IconW_, RowY_, Label_, OScale, COL_CYAN, True, 0.98 * oa)
        p.text(PillX_ + PillW_ - PadX_, RowY_ + (LabelH_ - ui.lh(OScale)) * 0.5, Pct_, OScale, COL_GOLD_TEXT, True, 0.98 * oa, 2)
        BX0_ = SD_Cx - InnerW_ * 0.5
        BX1_ = SD_Cx + InnerW_ * 0.5
        BY_ = RowY_ + LabelH_ + 8.0 * U
        p.line(BX0_, BY_, BX1_, BY_, COL_IVORY_DIM, 2.2, 0.28 * oa)
        for i in range(1, 4):
            tx_ = BX0_ + InnerW_ * i / 4.0
            p.line(tx_, BY_ - 2.2 * U, tx_, BY_ + 2.2 * U, COL_CYAN_DEEP, 0.85, 0.72 * oa)
        frac_ = clamp(st.observe_frac, 0, 1)
        if frac_ > 0.005:
            p.line(BX0_, BY_, BX0_ + InnerW_ * frac_, BY_, COL_CYAN, 2.6, 0.98 * oa)
        kx = BX0_ + InnerW_ * frac_
        p.disc(kx, BY_, 4.8 * U, COL_INK_DEEP, 0.88 * oa)
        p.icon_star4(kx, BY_, 3.8 * U, COL_GOLD_BRIGHT, oa)
        p.note_rect('observe', PillX_, PillY_ - 3.0 * U, PillX_ + PillW_, PillY_ + PillH_ + 2.0 * U)
        stack_top = PillY_ - 5.0 * U
        observe_at_bottom = True
    prompt_is_obs = '观测中' in st.prompt
    prompt_a = st.prompt_alpha * (0.0 if (observe_at_bottom and prompt_is_obs) else 1.0)
    if prompt_a > 0.01 and st.prompt:
        runs = build_prompt_runs(st.prompt)
        has_key = any(r[1] for r in runs)
        PS, KS = 1.03 * U, 0.90 * U
        VitalsW = clamp(SW * 0.29, 272.0 * U, 372.0 * U)
        LeftSafe = HUD_SIDE_MARGIN * U + VitalsW + 5.0 * U + 10.0 * U
        RightSafe = SW - HUD_SIDE_MARGIN * U - key_hints_width(ui) - 10.0 * U
        CentreHalf = max(110.0 * U, min(SD_Cx - LeftSafe, RightSafe - SD_Cx))
        MaxPillW = min(min(SW * 0.54, 580.0 * U), CentreHalf * 2.0)
        PadX_, PadY_ = 15.0 * U, 8.0 * U
        OrnW = 11.0 * U
        MaxContentW = MaxPillW - PadX_ * 2.0 - OrnW
        cw = rich_width(ui, runs, PS, KS)
        if cw > MaxContentW:
            fit = max(0.70, MaxContentW / max(1.0, cw))
            PS *= fit
            KS *= fit
            cw = rich_width(ui, runs, PS, KS)
            p.metrics['prompt_fit'] = fit
        if cw > MaxContentW + 2.0:
            p.notes.append('prompt overflow cw=%.1f>max=%.1f text=%s' % (cw, MaxContentW, st.prompt[:10]))
        TextLH = ui.lh(PS)
        KeyLH = ui.kc_h(KS)
        RowH = max(TextLH, KeyLH)
        PillW_ = cw + OrnW + PadX_ * 2.0
        PillH_ = RowH + PadY_ * 2.0
        In_ = ease_out_cubic(clamp(prompt_a, 0, 1))
        PromptBottomY = (stack_top - 4.0 * U) if observe_at_bottom else BottomAnchor
        PillY_ = PromptBottomY - PillH_ + (1.0 - In_) * 5.0 * U
        PillX_ = SD_Cx - PillW_ * 0.5
        edge = COL_WARN if st.fire_busy else (COL_GOLD_BRIGHT if has_key else COL_CYAN)
        p.scrim(PillX_, PillY_, PillW_, PillH_, min(17.0 * U, PillH_ * 0.5), prompt_a)
        OrnY_ = PillY_ - 2.2 * U
        HalfGap = 7.0 * U
        p.line(PillX_ + PillW_ * 0.30, OrnY_, SD_Cx - HalfGap, OrnY_, edge, 0.9, 0.58 * prompt_a)
        p.line(SD_Cx + HalfGap, OrnY_, PillX_ + PillW_ * 0.70, OrnY_, edge, 0.9, 0.58 * prompt_a)
        p.diamond(SD_Cx, OrnY_, 2.2 * U, edge, 0.90 * prompt_a, filled=True)
        OrnCx = PillX_ + PadX_ + 3.0 * U
        OrnCy = PillY_ + PillH_ * 0.5
        if has_key:
            p.disc(OrnCx, OrnCy, 3.2 * U, edge, 0.94 * prompt_a)
            p.disc(OrnCx, OrnCy, 1.3 * U, COL_INK_DEEP, 0.96 * prompt_a)
        else:
            p.diamond(OrnCx, OrnCy, 3.4 * U, edge, 0.86 * prompt_a)
            p.disc(OrnCx, OrnCy, 1.4 * U, edge, 0.86 * prompt_a)
        TX_ = OrnCx + 8.0 * U
        TY_ = PillY_ + (PillH_ - TextLH) * 0.5
        p.rich(runs, TX_, TY_, PS, KS, COL_IVORY, edge, COL_CYAN, prompt_a, 0)
        p.note_rect('prompt', PillX_, PillY_ - 3.0 * U, PillX_ + PillW_, PillY_ + PillH_ + 1.0 * U)
        if has_key and all(r[1] or r[0].strip() for r in runs):
            pass
        stack_top = PillY_ - 4.5 * U
    if st.toast_alpha > 0.01 and st.toast:
        TS_base = 1.04 * U
        VitalsW = clamp(SW * 0.29, 272.0 * U, 372.0 * U)
        LeftEdge = HUD_SIDE_MARGIN * U + VitalsW + 9.0 * U + 12.0 * U
        RightEdge = SW - HUD_SIDE_MARGIN * U - key_hints_width(ui) - 12.0 * U
        SafeHalf = max(140.0 * U, min(SD_Cx - LeftEdge, RightEdge - SD_Cx))
        BandPadX = 18.0 * U
        MaxBandW = SafeHalf * 2.0
        MaxW = min(max(160.0 * U, MaxBandW - BandPadX * 2.0 - 4.0 * U), 640.0 * U)
        bTrans = st.toast_out is not None
        out_text = st.toast_out or ''
        main_text = st.toast
        TS = TS_base
        MinS = TS_base * 0.86
        main_base_w = ui.measure(main_text, TS_base)
        out_fits = (not bTrans) or ui.measure(out_text, MinS) <= MaxW
        if main_base_w > 0 and ui.measure(main_text, MinS) <= MaxW and out_fits:
            denom = max(main_base_w, (ui.measure(out_text, TS_base) if bTrans else 0.0))
            TS = clamp(TS_base * MaxW / denom, MinS, TS_base)
        out_lines = wrap_subtitle_balanced(ui, out_text, TS, MaxW) if bTrans else []
        in_lines = wrap_subtitle_balanced(ui, main_text if bTrans else main_text, TS, MaxW)
        tlh = ui.lh(TS)
        step = tlh + 2.2 * U
        gapy = 2.2 * U
        h_out = (len(out_lines) * step - gapy) if bTrans else 0.0
        h_in = len(in_lines) * step - gapy if in_lines else 0.0
        block_h = max(h_out, h_in)
        if block_h > 0:
            lw = max([ui.measure(s, TS) for s in in_lines] + ([ui.measure(s, TS) for s in out_lines] if bTrans else [0.0]))
            OrnH = 9.0 * U
            BandW = min(max(lw + BandPadX * 2.0, 200.0 * U), MaxBandW)
            Top = stack_top - 8.0 * U - block_h
            BandX = SD_Cx - BandW * 0.5
            BandY = Top - 5.0 * U
            BandH = block_h + 10.0 * U
            if bTrans:
                PanelA = 1.0
            else:
                PanelA = ease_in_out(clamp(max(0.0, st.toast_age) / TOAST_IN_SECONDS, 0, 1)) * clamp(st.toast_remaining / 0.45, 0, 1)
            p.glow(SD_Cx, BandY + BandH * 0.5, BandW * 1.22, BandH * 2.3, 0.28 * PanelA, COL_INK_DEEP)
            p.softbox(BandX, BandY, BandW, BandH, 14.0 * U, COL_INK_DEEP, 0.34 * PanelA)
            OrnY_ = Top - 7.0 * U
            p.line(SD_Cx - 32.0 * U, OrnY_, SD_Cx - 9.0 * U, OrnY_, COL_GOLD, 1.0, 0.72 * PanelA)
            p.line(SD_Cx + 9.0 * U, OrnY_, SD_Cx + 32.0 * U, OrnY_, COL_GOLD, 1.0, 0.72 * PanelA)
            p.diamond(SD_Cx, OrnY_, 2.4 * U, COL_GOLD_BRIGHT, 0.92 * PanelA, filled=True)
            if bTrans:
                T_ = clamp(-st.toast_age / TOAST_CROSS_SECONDS, 0, 1)
                a_out = (1.0 - ease_in_out(T_)) * 0.98
                a_in = ease_in_out(T_) * 0.98
                y_out = Top - 4.0 * U * ease_in_out(T_)
                y_in = Top + 5.0 * U * (1.0 - ease_out_cubic(T_))
                for i, ln in enumerate(out_lines):
                    p.text(SD_Cx, y_out + i * step, ln, TS, COL_IVORY, False, a_out, 1)
                for i, ln in enumerate(in_lines):
                    p.text(SD_Cx, y_in + i * step, ln, TS, COL_IVORY, False, a_in, 1)
            else:
                age = max(0.0, st.toast_age)
                y_in = Top + (1.0 - ease_out_cubic(clamp(age / TOAST_IN_SECONDS, 0, 1))) * 5.0 * U
                for i, ln in enumerate(in_lines):
                    p.text(SD_Cx, y_in + i * step, ln, TS, COL_IVORY, False, 0.98 * PanelA, 1)
            p.note_rect('toast', BandX, Top - OrnH, BandX + BandW, BandY + BandH)
            p.metrics['toast_lines'] = len(in_lines)
            p.metrics['toast_scale'] = TS / U
            if BandX < LeftEdge - 1.0 or BandX + BandW > RightEdge + 1.0:
                p.notes.append('toast band outside safe edges: %.1f..%.1f vs %.1f..%.1f' % (BandX, BandX + BandW, LeftEdge, RightEdge))
            stack_top = Top - OrnH
    if st.pendulum_alpha > 0.01:
        PW_ = min(440.0 * U, SW * 0.46)
        PadX_ = 16.0 * U
        TitleS, Row3S = 0.92 * U, 0.88 * U
        TitleLH, Row3LH = ui.lh(TitleS), ui.lh(Row3S)
        TopPad, PlotH, BottomPad = 8.0 * U, 28.0 * U, 8.0 * U
        PH = TopPad + TitleLH + 5.0 * U + PlotH + 5.0 * U + Row3LH + BottomPad
        PX = SD_Cx - PW_ * 0.5
        PTop = stack_top - 8.0 * U - PH
        pa = st.pendulum_alpha
        danger = st.pendulum_danger > 0.55
        dc = COL_DANGER if danger else COL_CYAN
        danger_pulse = 0.72 + 0.28 * math.sin(st.t * 6.0)
        p.scrim(PX, PTop, PW_, PH, 16.0 * U, pa * 0.96)
        if danger:
            p.line(PX + PadX_, PTop + 1.0 * U, PX + PW_ - PadX_, PTop + 1.0 * U, COL_DANGER, 1.1, 0.62 * danger_pulse * pa)
        Row1Y = PTop + TopPad
        p.diamond(PX + PadX_ + 3.5 * U, Row1Y + TitleLH * 0.5, 2.2 * U, dc, 0.90 * pa, filled=True)
        p.text(PX + PadX_ + 11.0 * U, Row1Y, '巨摆律 · 十三座同相', TitleS, COL_GOLD_TEXT, True, 0.96 * pa)
        p.text(PX + PW_ - PadX_, Row1Y + (TitleLH - ui.lh(0.90 * U)) * 0.5, '距中线 %.1f 秒' % st.ttc, 0.90 * U, dc if danger else COL_IVORY, True, 0.97 * pa, 2)
        X0 = PX + PadX_ + 2.0 * U
        X1 = PX + PW_ - PadX_ - 2.0 * U
        PlotW = X1 - X0
        BaseY = Row1Y + TitleLH + 5.0 * U + PlotH * 0.5
        Amp = 8.4 * U
        p.line(X0, BaseY, X1, BaseY, COL_IVORY_DIM, 1.0, 0.32 * pa)
        for i in range(1, 24):
            tx_ = X0 + PlotW * i / 24.0
            p.line(tx_, BaseY - 1.5 * U, tx_, BaseY + 1.5 * U, COL_IVORY_DIM, 0.75, 0.28 * pa)
        p.dashed(X0, BaseY - Amp * 0.45, X1, BaseY - Amp * 0.45, COL_DANGER, 0.8, 4.0 * U, 4.0 * U, 0.36 * pa)
        p.dashed(X0, BaseY + Amp * 0.45, X1, BaseY + Amp * 0.45, COL_DANGER, 0.8, 4.0 * U, 4.0 * U, 0.30 * pa)
        prev = (X0, BaseY)
        for i in range(1, 49):
            pp = i / 48.0
            q = (X0 + PlotW * pp, BaseY - math.sin(pp * 2 * math.pi) * Amp)
            p.line(prev[0], prev[1], q[0], q[1], COL_OUTLINE, 3.0, 0.28 * pa)
            prev = q
        prev = (X0, BaseY)
        for i in range(1, 49):
            pp = i / 48.0
            pm = (i - 0.5) / 48.0
            sm = abs(math.sin(pm * 2 * math.pi))
            ld = 1.0 - min(1.0, sm / 0.60)
            segc = COL_DANGER if ld > 0.55 else (COL_WARN if ld > 0.05 else COL_CYAN)
            q = (X0 + PlotW * pp, BaseY - math.sin(pp * 2 * math.pi) * Amp)
            p.line(prev[0], prev[1], q[0], q[1], segc, 1.55, (0.96 if danger else 0.84) * pa)
            prev = q
        phase = st.pendulum_phase
        MX = X0 + PlotW * phase
        MY = BaseY - math.sin(phase * 2 * math.pi) * Amp
        p.line(MX, BaseY - Amp - 3.5 * U, MX, BaseY + Amp + 3.5 * U, dc, 1.1, 0.78 * pa)
        p.disc(MX, MY, 6.0 * U, COL_INK_DEEP, 0.92 * pa)
        p.ring(MX, MY, 4.6 * U, dc, 1.4, 0.99 * pa, 16)
        p.disc(MX, MY, 1.8 * U, dc, 0.99 * pa)
        Row3Y = Row1Y + TitleLH + 5.0 * U + PlotH + 5.0 * U
        if danger:
            p.glow(PX + PadX_ + 4.0 * U, Row3Y + Row3LH * 0.5, 18.0 * U, 18.0 * U, 0.24 * danger_pulse * pa, dc)
        p.disc(PX + PadX_ + 4.0 * U, Row3Y + Row3LH * 0.5, 2.7 * U, dc, (danger_pulse if danger else 1.0) * 0.96 * pa)
        state = '危险 · 摆球过中线，退至巡道' if danger else '安全间隙 · 目标至少 2.2 秒'
        StateS = fit_scale(ui, state, Row3S, PW_ - PadX_ * 2.0 - 14.0 * U, 0.68 * U, False, p.notes, 'pendulum.state')
        p.text(PX + PadX_ + 13.0 * U, Row3Y, state, StateS, dc, False, 0.97 * pa)
        p.note_rect('pendulum', PX, PTop, PX + PW_, PTop + PH)
        stack_top = PTop
    if st.rescue_alpha > 0.01:
        RW = min(SW * 0.46, 560.0 * U)
        RX_ = SD_Cx - RW * 0.5
        PadX_, PadY_ = 16.0 * U, 10.0 * U
        TitleS, ActionS, KeyS = 1.14 * U, 0.88 * U, 0.78 * U
        TitleLH, ActionLH = ui.lh(TitleS), ui.lh(ActionS)
        MedR = 17.0 * U
        BodyH = max(MedR * 2.0, TitleLH + 2.0 * U + ActionLH)
        BarH = 4.2 * U
        BarGap = 8.0 * U
        RH = PadY_ + BodyH + BarGap + BarH + PadY_
        RTop = stack_top - 8.0 * U - RH
        ra = st.rescue_alpha
        Pulse_ = 0.72 + 0.28 * math.sin(st.t * 5.4)
        p.scrim(RX_, RTop, RW, RH, 16.0 * U, ra)
        p.glow(SD_Cx, RTop + RH * 0.5, RW * 1.22, RH * 2.4, (0.20 + 0.10 * Pulse_) * ra, COL_DANGER)
        p.line(RX_ + PadX_, RTop - 2.5 * U, RX_ + RW - PadX_, RTop - 2.5 * U, COL_DANGER, 1.2, (0.72 + 0.28 * Pulse_) * ra)
        p.diamond(SD_Cx, RTop - 2.5 * U, 2.4 * U, COL_GOLD_BRIGHT, ra * Pulse_, filled=True)
        BodyY_ = RTop + PadY_
        MedCx = RX_ + PadX_ + MedR
        MedCy = BodyY_ + BodyH * 0.5
        p.disc(MedCx, MedCy, MedR, COL_INK_DEEP, 0.74 * ra)
        p.ring(MedCx, MedCy, MedR, COL_DANGER, 1.4, 0.92 * ra, 24)
        p.arc(MedCx, MedCy, MedR + 3.0 * U, math.radians(198), math.radians(262), COL_GOLD_BRIGHT, 1.0, (0.5 + 0.4 * Pulse_) * ra, 10)
        p.icon_flame(MedCx, MedCy, 6.6 * U, mix(COL_GOLD_BRIGHT, COL_DANGER, 0.30), 0.96 * ra)
        Count = '%.1f' % max(0.0, st.rescue_rem)
        NumS, UnitS = 1.74 * U, 0.80 * U
        NumW = ui.measure(Count, NumS, True)
        UnitW = ui.measure('秒', UnitS)
        RightX0 = RX_ + RW - PadX_ - NumW - 3.0 * U - UnitW
        NumY = BodyY_ + (BodyH - ui.lh(NumS)) * 0.5
        p.text(RX_ + RW - PadX_ - UnitW - 3.0 * U, NumY, Count, NumS, mix(COL_DANGER, COL_IVORY, 0.20 + 0.16 * Pulse_), True, ra, 2)
        p.text(RX_ + RW - PadX_, NumY + ui.lh(NumS) - ui.lh(UnitS) - 2.0 * U, '秒', UnitS, COL_DANGER, False, 0.94 * ra, 2)
        TX_ = MedCx + MedR + 11.0 * U
        MidW = max(80.0 * U, RightX0 - 12.0 * U - TX_)
        p.text(TX_, BodyY_, '失温求援', TitleS, mix(COL_DANGER, COL_IVORY, 0.24 + 0.12 * Pulse_), True, ra)
        runs = build_prompt_runs('近火源取暖，或按 R 进食')
        AS, KS = ActionS, KeyS
        aw0 = rich_width(ui, runs, AS, KS)
        if aw0 > MidW:
            fit = max(0.68, MidW / max(1.0, aw0))
            AS *= fit
            KS *= fit
            if rich_width(ui, runs, AS, KS) > MidW + 2.0:
                p.notes.append('rescue.action overflow')
        p.rich(runs, TX_, BodyY_ + TitleLH + 2.0 * U, AS, KS, COL_IVORY_DIM, COL_GOLD_TEXT, COL_GOLD_TEXT, ra * 0.97, 0)
        BX0_ = RX_ + PadX_
        BX1_ = RX_ + RW - PadX_
        BW_ = BX1_ - BX0_
        BY_ = BodyY_ + BodyH + BarGap
        frac = clamp(st.rescue_rem / 6.0, 0, 1)
        p.line(BX0_, BY_, BX1_, BY_, COL_IVORY_DIM, 2.0, 0.26 * ra)
        for i in range(1, 6):
            tx_ = BX0_ + BW_ * i / 6.0
            p.line(tx_, BY_ - 2.4 * U, tx_, BY_ + 2.4 * U, COL_IVORY_DIM, 0.8, 0.32 * ra)
        if frac > 0.004:
            fx1 = BX0_ + BW_ * frac
            p.line(BX0_, BY_, fx1, BY_, mix(COL_DANGER, COL_GOLD_BRIGHT, 0.3 * Pulse_), 2.8, 0.98 * ra)
            p.disc(fx1, BY_, 3.6 * U, COL_INK_DEEP, 0.88 * ra)
            p.disc(fx1, BY_, 2.1 * U, mix(COL_DANGER, COL_IVORY, 0.3), 0.99 * ra)
        p.note_rect('rescue', RX_, RTop - 5.0 * U, RX_ + RW, RTop + RH)
        stack_top = RTop - 5.0 * U
    p.metrics['stack_top'] = stack_top
    return p.rects


class SceneState:
    def __init__(self, regions=None):
        self.regions = regions or []
        self.region = 0
        self.num_regions = 8
        self.visited_count = 2
        self.follow = True
        self.sky = 'dusk'
        self.sky_label = '乱纪元 · 暮'
        self.game_time = 5.0
        self.t = 0.7
        self.objective = 'B 枯树火场：到营火旁按 E 打火（前两次只溅火星，第 3 次点燃；已打火 0/3）'
        self.obj_pulse = 0.0
        self.ending = False
        self.warmth = 94.0
        self.heat = 0.0
        self.state_line = '暮色 · 气候平稳'
        self.state_col = COL_GOLD_TEXT
        self.ration = 2
        self.wood = 0
        self.wood_target = 3
        self.carry = False
        self.prompt = '与周文王交谈并同行（E）'
        self.prompt_alpha = 1.0
        self.observe_alpha = 0.0
        self.observe_frac = 0.0
        self.toast = '朝歌之路 · 沿金线前往 B 枯树火场。M 地图 / T 天象 / V 飞行 / E 交互'
        self.toast_out = None
        self.toast_th = 0.0
        self.toast_age = 0.5
        self.toast_remaining = 3.0
        self.toast_alpha = 1.0
        self.fire_panel = False
        self.fire_title_b = True
        self.fire_lit = False
        self.fire_strikes = 0
        self.fire_needed = 3
        self.fire_busy = False
        self.fire_igniting = False
        self.fire_spark = 0.0
        self.fire_bar = 0.0
        self.fire_main = ''
        self.flags = [False, False, False]
        self.next_hint = ''
        self.banner = False
        self.banner_age = 0.9
        self.chronicle = 'A 灰白曙光：周文王身旁立着半人高的五层流沙木箱，走近按 E 可逐步卸带开箱。'
        self.chronicle_prev = 'A 灰白曙光：两串脚印伸向东北方的枯树，远处有雷声。'
        self.chronicle_pulse = 0.0
        self.pendulum_alpha = 0.0
        self.pendulum_danger = 0.0
        self.pendulum_phase = 0.25
        self.ttc = 1.9
        self.rescue = False
        self.rescue_alpha = 0.0
        self.rescue_rem = 5.0
        self.flying = False
        self.waypoint = ('B', '枯树火场', 214.0)
        self.bearing = 28.0


def find_overlaps(rects, pad=0.0):
    out = []
    names = list(rects.keys())
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = rects[names[i]], rects[names[j]]
            if a[0] < b[2] - pad and b[0] < a[2] - pad and a[1] < b[3] - pad and b[1] < a[3] - pad:
                out.append((names[i], names[j], min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])))
    return out


def render_preview(ui, st, regions, out_path, bg='snow', title=''):
    """渲染离线示意图并加底部“非 UE 实机截图”说明条。"""
    cv = Canvas(ui.SW, ui.SH, bg)
    p = Painter(ui, cv, regions)
    layout_scene(p, st)
    # caption strip below canvas
    strip_h = 26
    im = Image.new('RGBA', (int(ui.SW), int(ui.SH) + strip_h), (10, 16, 18, 255))
    im.paste(cv.im, (0, 0))
    d = ImageDraw.Draw(im, 'RGBA')
    cap = 'OFFLINE LAYOUT PREVIEW (NOT A UE SCREENSHOT)  ·  Stage/Interface/HUDNext 离线版面示意  ·  %s' % title
    d.text((12, int(ui.SH) + 6), cap, font=get_font(12.5, False), fill=(190, 196, 190, 255))
    im.convert('RGB').save(out_path)
    return p
