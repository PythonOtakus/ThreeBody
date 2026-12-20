# -*- coding: utf-8 -*-
"""Derive tangent-space normal maps and packed ORM maps (AO/Roughness/Metallic)
from the embedded WebP/PNG albedo atlases in the asset bundles, and emit assets/pbr.js.

Run from the project root:  python tools/build-pbr.py
Outputs assets/pbr.js with embedded JPEG data URLs (file:// safe, no external loader needed).
Character atlases get normal + ORM maps; world-tiled textures (shale/masonry/mineral)
get normal maps only, consumed by the world-space relief shader in js/materials.js.
"""
import base64, io, os, sys
import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, 'assets')
TMP = os.path.join(os.environ.get('TEMP', '.'), 'opencode', 'pbr-qa')
os.makedirs(TMP, exist_ok=True)

BUNDLES = ['materials-bundle.js', 'outfit.js', 'regalia.js', 'mineral.js']
NEEDED = ['mantle', 'bronze', 'portraits', 'armour', 'regalia', 'shale', 'masonry', 'mineral']


def read_atlases():
    found = {}
    markers = [('data:image/webp;base64,', len('data:image/webp;base64,')),
               ('data:image/png;base64,', len('data:image/png;base64,'))]
    for fn in BUNDLES:
        s = open(os.path.join(ASSETS, fn), encoding='utf-8').read()
        i = 0
        while True:
            hits = [(s.find(m, i), l) for m, l in markers if s.find(m, i) >= 0]
            if not hits:
                break
            i, prefix_len = min(hits)
            j = s.find('"', i)
            k = s.find("'", i)
            if k >= 0 and (j < 0 or k < j):
                j = k
            pre = s[max(0, i - 48):i]
            key = None
            for cand in NEEDED:
                if cand in pre:
                    key = cand
            if key and key not in found:
                raw = base64.b64decode(s[i + prefix_len:j])
                found[key] = np.asarray(Image.open(io.BytesIO(raw)).convert('RGB'), dtype=np.float32) / 255.0
            i = j
    missing = [k for k in NEEDED if k not in found]
    if missing:
        sys.exit('missing atlases: %s' % missing)
    return found


def blur(a, sigma):
    im = Image.fromarray(np.uint8(np.clip(a, 0, 1) * 255 + .5))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(sigma)), dtype=np.float32) / 255.0


def clamp01(x):
    return np.clip(x, 0.0, 1.0)


def smooth(x, a, b):
    t = clamp01((x - a) / (b - a))
    return t * t * (3.0 - 2.0 * t)


def make_normal(lum, strength, fine=0.35):
    """Multi-scale tangent-space normal. +Y points to the top of the image (OpenGL/three.js)."""
    coarse = blur(lum, 2.2)
    detail = lum - blur(lum, 1.0)
    h = (1.0 - fine) * coarse + fine * detail
    gy, gx = np.gradient(h)
    # Gradient is in pixel units. Sobel-like smoothing keeps JPEG noise from turning into sparkle.
    gx = blur(gx * 0.5 + 0.5, 0.7) * 2.0 - 1.0
    gy = blur(gy * 0.5 + 0.5, 0.7) * 2.0 - 1.0
    nx = -gx * strength * 14.0
    ny = gy * strength * 14.0
    nz = np.ones_like(nx)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    return nx / ln, ny / ln, nz / ln


def make_ao(lum, strength, radius=7.0):
    cavity = blur(lum, radius) - blur(lum, 1.1)
    ao = 1.0 - clamp01(cavity * strength * 6.5)
    return np.clip(ao, 0.42, 1.0)


def quad(h, w, x0, y0, x1, y1):
    m = np.zeros((h, w), dtype=np.float32)
    m[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)] = 1.0
    return m


def build(name, rgb, cfg):
    h, w, _ = rgb.shape
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    L = .299 * r + .587 * g + .114 * b
    gr = g / np.maximum(r, 0.02)
    bg = b / np.maximum(g, 0.02)

    nx, ny, nz = make_normal(L, cfg['normal'], cfg.get('fine', 0.35))
    # Micro breakup so large flat cloth/bronze areas are not perfectly uniform.
    rng = np.random.default_rng(7)
    grain = blur(rng.random((h, w), dtype=np.float32), 1.3) - 0.5

    ao = make_ao(L, cfg['ao'], cfg.get('aoRadius', 7.0))
    metal = np.zeros((h, w), dtype=np.float32)
    rough = np.full((h, w), cfg['rough'], dtype=np.float32)

    def gold_mask(gr0, gr1, bg0, bg1, l0, l1):
        return smooth(gr, gr0, gr1) * (1.0 - smooth(bg, bg0, bg1)) * smooth(L, l0, l1)

    if name == 'mantle':
        # Red woven ground with a gilded emblem: gold threads are metallic, cloth stays rough.
        gold = gold_mask(.46, .60, .70, .92, .18, .34)
        metal = .86 * gold
        rough = (0.90 - 0.10 * (L - .12)) * (1 - gold) + (0.40 - 0.12 * (L - .35)) * gold + grain * .05
        ao = np.clip(ao * (1 - .10 * gold), .45, 1)
    elif name == 'bronze':
        gold = smooth(gr, .52, .66) * (1 - smooth(bg, .80, .95))
        metal = .30 + .62 * smooth(L, .14, .46) * gold
        rough = 0.66 - 0.28 * smooth(L, .22, .58) * gold + grain * .07
        ao = np.clip(ao, .42, 1)
    elif name == 'portraits':
        # Skin: oilier highlights (forehead/nose/cheek) get lower roughness, brows/beards rougher.
        rough = 0.72 - 0.17 * smooth(L, .28, .62) - 0.06 * smooth(g, .45, .62) + grain * .04
        metal[:] = 0.0
    elif name == 'armour':
        q0 = quad(h, w, 0, 0, .5, .5)     # gilt dragon relief on dark ground
        q1 = quad(h, w, .5, 0, 1, .5)     # gold scales on crimson backing
        q2 = quad(h, w, 0, .5, .5, 1)     # brown leather
        q3 = quad(h, w, .5, .5, 1, 1)     # gilt ornament
        gold = gold_mask(.56, .68, .80, .95, .20, .40)
        gold = np.maximum(gold, (q1 * smooth(gr, .50, .62) * (1 - smooth(bg, .82, .96)) * smooth(L, .20, .36)))
        gold *= (1 - q2)                  # leather quadrant stays dielectric
        metal = .88 * gold + .02 * (1 - q2)
        rough = (0.84 - 0.08 * (L - .2)) * (1 - gold) + (0.42 - 0.14 * (L - .4)) * gold + grain * .05
        rough = rough * (1 - q2) + (0.78 - 0.06 * (L - .2)) * q2
        metal *= (1 - q2)
    elif name == 'regalia':
        q0 = quad(h, w, 0, 0, .5, .5)     # fur pelt
        q1 = quad(h, w, .5, 0, 1, .5)     # dark woven cloth
        q2 = quad(h, w, 0, .5, .5, 1)     # bronze breastplate + crimson cords
        q3 = quad(h, w, .5, .5, 1, 1)     # red silk sash + jade ring
        gold = gold_mask(.52, .66, .80, .95, .18, .36) * q2
        jade = q3 * smooth(g - r, -.025, .03) * smooth(L, .26, .46) * (1 - smooth(bg, .95, 1.1))
        metal = .86 * gold
        rough = (0.95 - .03 * (L - .1)) * q0 + (0.90 - .08 * (L - .12)) * q1 \
              + ((0.82 - .08 * (L - .2)) * (1 - gold) + (0.44 - .12 * (L - .4)) * gold) * q2 \
              + (0.62 - .10 * (L - .12)) * q3
        rough = rough * (1 - jade) + 0.26 * jade + grain * .05
        ao = np.clip(ao * (1 - .25 * gold), .45, 1)
    rough = np.clip(rough, 0.16, 0.98)

    n_img = np.stack([nx * .5 + .5, ny * .5 + .5, nz * .5 + .5], -1)
    o_img = np.stack([ao, rough, metal], -1)
    return n_img, o_img


def to_data_url(arr, size, quality):
    im = Image.fromarray(np.uint8(np.clip(arr, 0, 1) * 255 + .5), 'RGB').resize((size, size), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=quality, subsampling=0)
    raw = buf.getvalue()
    return 'data:image/jpeg;base64,' + base64.b64encode(raw).decode('ascii'), len(raw)


CFG = {
    'mantle':    dict(normal=2.4, fine=.30, ao=.85, aoRadius=7, rough=.88),
    'bronze':    dict(normal=5.0, fine=.45, ao=1.05, aoRadius=7, rough=.60),
    'portraits': dict(normal=1.25, fine=.30, ao=.55, aoRadius=9, rough=.66),
    'armour':    dict(normal=4.2, fine=.40, ao=1.0, aoRadius=7, rough=.80),
    'regalia':   dict(normal=3.1, fine=.40, ao=.95, aoRadius=7, rough=.86),
    # World-tiled surfaces: normals only (ORM is handled procedurally in the relief shader).
    'shale':     dict(normal=4.8, fine=.50, ao=1.0, aoRadius=7, rough=.86, orm=False),
    'masonry':   dict(normal=4.6, fine=.45, ao=1.0, aoRadius=7, rough=.84, orm=False),
    'mineral':   dict(normal=4.0, fine=.45, ao=1.0, aoRadius=7, rough=.80, orm=False),
}


def shade_preview(n_img, o_img, rgb):
    nx, ny, nz = n_img[..., 0] * 2 - 1, n_img[..., 1] * 2 - 1, n_img[..., 2] * 2 - 1
    L = np.array([-.45, .5, .74], dtype=np.float32)
    L /= np.linalg.norm(L)
    d = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, 1)
    ao, rough, metal = o_img[..., 0], o_img[..., 1], o_img[..., 2]
    alb = rgb * (1 - metal[..., None])
    spec = (1 - rough[..., None]) ** 2 * .9 * metal[..., None]
    col = alb * (.3 + .85 * d[..., None]) * ao[..., None] + spec * (.2 + d[..., None])
    return np.clip(col, 0, 1)


def main():
    atlases = read_atlases()
    out = []
    qa = []
    total = 0
    for name in NEEDED:
        rgb = atlases[name]
        cfg = CFG[name]
        n_img, o_img = build(name, rgb, cfg)

        # 768 px normals keep feature-scale relief at gameplay distance; ORM is low-frequency.
        n_url, n_bytes = to_data_url(n_img, 768, 84)
        total += n_bytes
        if cfg.get('orm', True):
            o_url, o_bytes = to_data_url(o_img, 384, 84)
            total += o_bytes
            out.append('%s:{n:"%s",o:"%s"}' % (name, n_url, o_url))
            print('%-10s normal %4d KB   orm %3d KB' % (name, n_bytes // 1024, o_bytes // 1024))
        else:
            out.append('%s:{n:"%s"}' % (name, n_url))
            print('%-10s normal %4d KB   (normal only)' % (name, n_bytes // 1024))
            o_img = np.stack([np.ones_like(o_img[..., 0]), np.full_like(o_img[..., 0], .78), np.zeros_like(o_img[..., 0])], -1)

        # QA sheet: albedo | normal-lit | roughness | metal | ao
        tile = 250
        row = []
        def tile_of(arr):
            return Image.fromarray(np.uint8(np.clip(arr, 0, 1) * 255 + .5), 'RGB').resize((tile, tile), Image.LANCZOS)
        row.append(tile_of(rgb))
        row.append(tile_of(shade_preview(n_img, o_img, rgb)))
        rough_rgb = np.stack([o_img[..., 1]] * 3, -1)
        metal_rgb = np.stack([o_img[..., 2]] * 3, -1)
        ao_rgb = np.stack([o_img[..., 0]] * 3, -1)
        row += [tile_of(rough_rgb), tile_of(metal_rgb), tile_of(ao_rgb), tile_of(n_img)]
        qa.append(row)

    banner = ('// Derived PBR maps generated by tools/build-pbr.py; embedded JPEG data URLs keep file:// offline play.\n'
              '// n = tangent-space normal (OpenGL +Y), o = ORM (R AO, G roughness, B metallic) when present.\n')
    with open(os.path.join(ASSETS, 'pbr.js'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(banner + 'const PBR={' + ','.join(out) + '};\n')
    print('assets/pbr.js %.2f MB (base64 incl.), derived maps %.2f MB raw' % (os.path.getsize(os.path.join(ASSETS, 'pbr.js')) / 1048576.0, total / 1048576.0))

    cols, rows = 6, len(qa)
    sheet = Image.new('RGB', (cols * 254, rows * 254), (18, 18, 18))
    for r, row in enumerate(qa):
        for c, im in enumerate(row):
            sheet.paste(im, (c * 254 + 2, r * 254 + 2))
    sheet.save(os.path.join(TMP, 'qa.jpg'), quality=86)
    print('QA sheet:', os.path.join(TMP, 'qa.jpg'))


if __name__ == '__main__':
    main()
