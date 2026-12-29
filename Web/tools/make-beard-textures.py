# -*- coding: utf-8 -*-
"""Procedural beard textures (RGBA PNG) for the MPFB head builder.
Usage: python tools/make-beard-textures.py <outdir>

Outputs per colour (dark / white):
  beard_mask_<c>.png  1024x1024  "beard growth mask" mapped onto the lower face shell:
                                 u = (angle_deg + 72) / 144  (angle around head axis, 0 = front)
                                 v = (z - (eye_y - 0.140*k)) / (0.170*k)  (Blender UV, v up)
                                 Contains wavy strands masked by a natural beard outline
                                 (cheek line, sideburns, bare lips, nostrils, under-chin).
  beard_fall_<c>.png   512x1024  root-to-tip strand curtain for hanging beard cards / moustache tips.
"""
import sys, os, math, random
from PIL import Image, ImageDraw
import numpy as np

OUT = sys.argv[1] if len(sys.argv) > 1 else '.'
os.makedirs(OUT, exist_ok=True)
PALETTES = {
    'dark': [('#0f0c0a', 6), ('#15110e', 6), ('#1c1612', 5), ('#241b15', 4), ('#2d2119', 2), ('#3c2c21', 1)],
    'white': [('#8b8478', 1), ('#a59e90', 3), ('#b9b2a4', 4), ('#cbc5b8', 5), ('#dad4c8', 4), ('#e9e5db', 2)],
}


def palette_list(name):
    out = []
    for col, w in PALETTES[name]:
        rgb = tuple(int(col[i:i + 2], 16) for i in (1, 3, 5))
        out += [rgb] * w
    return out


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def sstep(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)


def beard_mask(color, size=1024):
    """Growth mask in (angle_deg, zz) space where zz = (z - eye_y) / k."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    a_deg = -72.0 + (xx + 0.5) / size * 144.0          # -72..72, 0 = front centre
    zz = 0.030 - (yy + 0.5) / size * 0.170              # top = +0.030 (above eyes), bottom = -0.140
    A = np.abs(a_deg)

    NOSE_BASE = -0.0486
    MOUTH = -0.0710
    CHIN = -0.1028
    EYE = 0.0

    # upper boundary (cheek line) -------------------------------------------------
    z_must = NOSE_BASE - 0.0045                         # moustache top (under nose)
    z_mouth = MOUTH + 0.0105                            # beside the mouth corner
    z_side = EYE - 0.007                                # in front of the ear
    seg1 = np.clip((A - 15.0) / 12.0, 0, 1); seg1 = seg1 * seg1 * (3 - 2 * seg1)
    seg2 = np.clip((A - 27.0) / 33.0, 0, 1); seg2 = seg2 * seg2 * (3 - 2 * seg2)
    z_top = np.where(A <= 15.0, z_must,
            np.where(A <= 27.0, z_must + (z_mouth - z_must) * seg1,
                     z_mouth + (z_side - z_mouth) * np.power(seg2, 1.45)))
    # irregular hairline
    n = (0.0032 * np.sin(A * 0.37 + zz * 95.0) + 0.0019 * np.sin(A * 1.21 - zz * 190.0 + 1.3)
         + 0.0013 * np.sin(A * 2.45 + zz * 310.0 + 0.7) + 0.0009 * np.sin(A * 4.9 - zz * 420.0))
    edge = 1.0 - smoothstep(z_top + n - 0.0045, z_top + n + 0.0055, zz)   # 1 below, 0 above

    # density: slightly thinner on the cheeks, thick on chin & moustache
    cheek = smoothstep(18.0, 52.0, A)
    dens = 0.90 - 0.17 * cheek

    # side taper before the ears
    side = 1.0 - smoothstep(57.0, 64.0, A)

    # lower boundary: stays on the jaw from chin to the jaw angle, then rises toward the ears
    z_low = (CHIN - 0.032) + 0.060 * smoothstep(40.0, 70.0, A)
    low = smoothstep(z_low - 0.010, z_low + 0.009, zz)

    # bare lips ellipse (angle half-width ~16°, height ~0.0114k)
    rl = np.sqrt((a_deg / 15.8) ** 2 + ((zz - MOUTH) / 0.0114) ** 2)
    lip_noise = 0.05 * np.sin(A * 0.9 + zz * 280.0)
    lips = smoothstep(0.94, 1.16, rl + lip_noise)

    # nostrils: small exclusion discs
    for cx in (-9.5, 9.5):
        rn = np.sqrt(((a_deg - cx) / 6.5) ** 2 + ((zz - (NOSE_BASE + 0.0005)) / 0.0062) ** 2)
        lips = lips * smoothstep(0.85, 1.08, rn)

    mask = edge * side * low * lips * dens
    return np.clip(mask, 0.0, 1.0).astype(np.float32)


def render_strands_mask(color, size=1024, S=2):
    """Dense wavy vertical strands filling a supersampled canvas, then masked by beard_mask."""
    rng = random.Random(101 if color == 'dark' else 131)
    pal = palette_list(color)
    W = size * S
    im = Image.new('RGBA', (W, W), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    n = 450 if color == 'dark' else 390
    for i in range(n):
        x0 = rng.uniform(-0.03 * W, 1.03 * W)
        y0 = rng.uniform(-0.02 * W, 0.02 * W)
        y1 = rng.uniform(0.86 * W, 1.04 * W)
        amp = rng.uniform(1.6, 5.2) * S
        freq = rng.uniform(1.5, 3.0)
        ph = rng.uniform(0, math.tau)
        drift = rng.uniform(-0.012, 0.012) * W
        w0 = rng.choice([1.2, 1.6, 1.8, 2.2, 2.6, 3.2]) * S
        col = rng.choice(pal)
        steps = 58
        prev = None
        for j in range(steps + 1):
            t = j / steps
            y = y0 + (y1 - y0) * t
            wave = amp * math.sin(t * math.tau * freq + ph) * (0.45 + 0.55 * t) + 0.32 * amp * math.sin(t * math.tau * freq * 2.2 + ph * 1.4) * t
            x = x0 + drift * t + wave
            taper = 1.0 - 0.70 * sstep(0.68, 1.0, t)
            w = max(1.0, w0 * taper)
            if prev is not None:
                px, py, pw = prev
                dr.line([(px, py), (x, y)], fill=col + (255,), width=int(round((w + pw) * 0.5)), joint='curve')
            prev = (x, y, w)
    im = im.resize((size, size), Image.LANCZOS)
    arr = np.asarray(im).astype(np.float32) / 255.0
    mask = beard_mask(color, size)
    arr[..., 3] *= mask
    out = Image.fromarray(np.clip(arr * 255.0 + 0.5, 0, 255).astype(np.uint8))
    return out


def make_fall(color, tw=512, th=1024, S=2):
    rng = random.Random(53 if color == 'dark' else 77)
    pal = palette_list(color)
    W, H = tw * S, th * S
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    n = 200 if color == 'dark' else 180
    for i in range(n):
        x0 = rng.uniform(0.08 * W, 0.92 * W)
        y0 = rng.uniform(-0.03 * H, 0.04 * H)
        y1 = rng.uniform(0.60 * H, 0.99 * H)
        amp = rng.uniform(2.0, 8.0) * S
        freq = rng.uniform(1.5, 3.0)
        ph = rng.uniform(0, math.tau)
        drift = rng.uniform(-0.03, 0.03) * W
        w0 = rng.choice([1.1, 1.4, 1.7, 2.1, 2.5]) * S
        col = rng.choice(pal)
        steps = 70
        prev = None
        for j in range(steps + 1):
            t = j / steps
            y = y0 + (y1 - y0) * t
            wave = amp * math.sin(t * math.tau * freq + ph) * (0.35 + 0.65 * t) + 0.35 * amp * math.sin(t * math.tau * freq * 2.3 + ph * 1.3) * t
            x = x0 + drift * t + wave
            taper = 1.0 - 0.86 * sstep(0.58, 1.0, t)
            w = max(1.0, w0 * taper)
            if prev is not None:
                px, py, pw = prev
                dr.line([(px, py), (x, y)], fill=col + (255,), width=int(round((w + pw) * 0.5)), joint='curve')
            prev = (x, y, w)
    im = im.resize((tw, th), Image.LANCZOS)
    arr = np.asarray(im).astype(np.float32)
    xs = np.arange(tw)[None, :]
    fade = np.clip((xs - tw * 0.06) / (tw * 0.10), 0, 1) * np.clip((tw * 0.94 - xs) / (tw * 0.10), 0, 1)
    arr[..., 3] *= fade
    ys = np.arange(th)[:, None]
    arr[..., 3] *= np.clip((th * 0.995 - ys) / (th * 0.035), 0, 1)
    arr[..., 3] *= np.clip((ys - th * 0.0) / (th * 0.012), 0, 1) * 0.25 + 0.75
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


for color in ('dark', 'white'):
    m = render_strands_mask(color)
    p = os.path.join(OUT, 'beard_mask_%s.png' % color)
    m.save(p); print('wrote', p, m.size)
    g = make_fall(color)
    p = os.path.join(OUT, 'beard_fall_%s.png' % color)
    g.save(p); print('wrote', p, g.size)
