#!/usr/bin/env python3
"""Preview-only equirectangular night sky backdrop (never part of the game asset).
Writes Exports/Previews/Sky_Night_Equirect.png inside Stage/World/PalaceArt.
"""
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "Exports" / "Previews" / "Sky_Night_Equirect.png"
OUT.parent.mkdir(parents=True, exist_ok=True)
W, H = 2048, 1024
rng = np.random.default_rng(20261222)
img = np.zeros((H, W, 3), dtype=np.float32)
v = np.linspace(0, 1, H, dtype=np.float32)[:, None]
horizon = 0.50
# zenith -> horizon gradient (sRGB-ish values 0..1)
t = np.clip(v / horizon, 0, 1)
zen = np.array([0.010, 0.018, 0.045], dtype=np.float32)
hor = np.array([0.070, 0.105, 0.175], dtype=np.float32)
grad = zen[None, None, :] * (1 - t[..., None] ** 1.3) + hor[None, None, :] * (t[..., None] ** 1.3)
img[:] = grad
below = (v[:, 0] > horizon)
img[below, :] = np.array([0.018, 0.024, 0.038], dtype=np.float32)

# sparse stars, mostly small and faint with a few brighter ones
n_stars = 520
for _ in range(n_stars):
    u = rng.random(); vv = rng.uniform(0.015, 0.495)
    x = int(u * W); y = int(vv * H)
    mag = min(1.0, rng.random() ** 2.6 + rng.uniform(0, 0.10))
    if rng.random() < 0.10:
        mag = min(1.4, 0.55 + 0.55 * rng.random())
    col = np.array([1.0, 0.96 + 0.04 * rng.random(), 0.92 + 0.10 * rng.random()], dtype=np.float32)
    rad = 1 if mag < 0.55 else 2
    for dy in range(-rad, rad + 1):
        for dx in range(-rad, rad + 1):
            d2 = dx * dx + dy * dy
            if d2 > rad * rad:
                continue
            wgt = np.exp(-d2 / max(0.55, rad * rad * 0.42)) * (0.55 + 0.75 * mag)
            xx = (x + dx) % W; yy = y + dy
            if 0 <= yy < H:
                img[yy, xx] += col * (wgt * (0.45 if mag < 0.55 else 0.95))

img = np.clip(img, 0, 1)
Image.fromarray((img * 255 + 0.5).astype(np.uint8), "RGB").save(OUT, optimize=True)
print("wrote", OUT, OUT.stat().st_size)
