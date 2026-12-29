# -*- coding: utf-8 -*-
"""Pack MPFB/Blender head GLBs into assets/heads.js (embedded typed arrays + WebP textures).

Usage: python tools/glb-to-heads.py <pack-config.json>

pack-config.json:
{
  "out": "E:/Projects/ThreeBody/assets/heads.js",
  "heads": [{"style": 0, "name": "hero", "glb": ".../hero.glb"}, ...]
}

Each GLB is expected to contain one node per part (Skin, Eyes, Brows, Lashes, Hair,
BeardFill, BeardFall, Mustache, ...), each with a single textured material.
The runtime loader in js/portraits.js rebuilds BufferGeometry + MeshStandardMaterial
from the packed base64 typed arrays, so the game stays file:// friendly (no fetch).
"""
import base64, io, json, os, struct, sys
import numpy as np
from PIL import Image

# part key -> texture / material parameters
RULES = {
    'skin':      dict(size=1024, q=86, alpha=False, rough=0.58, metal=0.0, side=0, at=0.0),
    'eyes':      dict(size=256,  q=90, alpha=False, rough=0.10, metal=0.0, side=0, at=0.0),
    'brows':     dict(size=256,  q=84, alpha=True,  rough=0.62, metal=0.0, side=2, at=0.22),
    'lashes':    dict(size=128,  q=82, alpha=True,  rough=0.62, metal=0.0, side=2, at=0.20),
    'hair':      dict(size=512,  q=82, alpha=True,  rough=0.56, metal=0.0, side=2, at=0.26),
    'beardfill': dict(size=1024, q=84, alpha=True,  rough=0.66, metal=0.0, side=0, at=0.24),
    'beardfall': dict(size=512,  q=82, alpha=True,  rough=0.64, metal=0.0, side=2, at=0.22),
    'mustache':  dict(size=512,  q=82, alpha=True,  rough=0.64, metal=0.0, side=2, at=0.22),
    'default':   dict(size=512,  q=82, alpha=True,  rough=0.6,  metal=0.0, side=2, at=0.3),
}
DTYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NCOMP = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}


def read_glb(path):
    b = open(path, 'rb').read()
    assert b[:4] == b'glTF', 'not a GLB: ' + path
    off = 12; js = None; bin_ = None
    while off < len(b):
        ln, ty = struct.unpack_from('<II', b, off)
        chunk = b[off + 8:off + 8 + ln]; off += 8 + ln
        if ty == 0x4E4F534A: js = json.loads(chunk.decode('utf8'))
        elif ty == 0x004E4942: bin_ = chunk
    return js, bin_


def accessor(g, bin_, idx):
    a = g['accessors'][idx]; bv = g['bufferViews'][a['bufferView']]
    dtype = DTYPES[a['componentType']]; ncomp = NCOMP[a['type']]
    count = a['count']; off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    itemsize = np.dtype(dtype).itemsize * ncomp
    stride = bv.get('byteStride', 0)
    if stride and stride != itemsize:
        raw = np.frombuffer(bin_, dtype=np.uint8, count=stride * count, offset=off).reshape(count, stride)[:, :itemsize]
        arr = np.frombuffer(raw.tobytes(), dtype=dtype).reshape(count, ncomp)
    else:
        arr = np.frombuffer(bin_, dtype=dtype, count=count * ncomp, offset=off).reshape(count, ncomp)
    return arr.copy()


def node_local(n):
    if 'matrix' in n:
        return np.array(n['matrix'], dtype=np.float64).reshape(4, 4).T
    M = np.eye(4)
    if 'rotation' in n:
        x, y, z, w = n['rotation']
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                      [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        M[:3, :3] = R
    if 'scale' in n:
        M[:3, :3] = M[:3, :3] @ np.diag(n['scale'])
    if 'translation' in n:
        M[:3, 3] = n['translation']
    return M


def mesh_nodes(g):
    out = []

    def walk(ni, parent):
        n = g['nodes'][ni]
        M = parent @ node_local(n)
        if 'mesh' in n:
            out.append((n.get('name') or g['meshes'][n['mesh']].get('name') or ('mesh%d' % n['mesh']), n['mesh'], M))
        for c in n.get('children', []):
            walk(c, M)
    for sc in g.get('scenes', []):
        for r in sc.get('nodes', []):
            walk(r, np.eye(4))
    if not out:
        for i, n in enumerate(g.get('nodes', [])):
            if 'mesh' in n:
                out.append((n.get('name', 'mesh%d' % i), n['mesh'], node_local(n)))
    return out


def image_bytes(g, bin_, mat, key):
    pbr = mat.get('pbrMetallicRoughness', {})
    if 'baseColorTexture' not in pbr:
        return None
    ti = pbr['baseColorTexture']['index']
    src = g['textures'][ti].get('source')
    if src is None:
        return None
    im = g['images'][src]
    if 'bufferView' in im:
        bv = g['bufferViews'][im['bufferView']]
        o = bv.get('byteOffset', 0)
        return bin_[o:o + bv['byteLength']]
    uri = im.get('uri', '')
    if uri.startswith('data:'):
        return base64.b64decode(uri.split(',', 1)[1])
    raise RuntimeError('external image uri in %s/%s' % (key, uri))


def pack_texture(raw, rule, tag):
    im = Image.open(io.BytesIO(raw))
    has_alpha = rule['alpha'] or (im.mode in ('RGBA', 'LA') and np.asarray(im.convert('RGBA'))[..., 3].min() < 250)
    if rule['alpha']:
        im = im.convert('RGBA')
        if not has_alpha:
            a = np.asarray(im).copy(); a[..., 3] = 255; im = Image.fromarray(a)
    else:
        im = im.convert('RGB')
    w, h = im.size
    mx = rule['size']
    if max(w, h) > mx:
        k = mx / float(max(w, h))
        im = im.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
    alpha_arr = None
    if rule['alpha']:
        alpha_arr = np.asarray(im, dtype=np.uint8)[..., 3].astype(np.float32) / 255.0
    buf = io.BytesIO()
    if rule['alpha']:
        im.save(buf, 'WEBP', quality=rule['q'], method=5, alpha_quality=90)
    else:
        im.save(buf, 'WEBP', quality=rule['q'], method=6)
    data = buf.getvalue()
    return 'data:image/webp;base64,' + base64.b64encode(data).decode('ascii'), len(data), im.size, alpha_arr


def b64arr(arr, dtype):
    return base64.b64encode(np.ascontiguousarray(arr, dtype=dtype).tobytes()).decode('ascii')


def pack_head(job, verbose=True):
    g, bin_ = read_glb(job['glb'])
    parts = {}
    order = []
    for node_name, mesh_idx, M in mesh_nodes(g):
        low = node_name.lower()
        # strip the '<headname>_' prefix
        pref = job['name'].lower() + '_'
        part = low[len(pref):] if low.startswith(pref) else low
        part = part.replace(' ', '').replace('-', '')
        rule = RULES.get(part, RULES['default'])
        mesh = g['meshes'][mesh_idx]
        for prim in mesh['primitives']:
            attrs = prim['attributes']
            pos = accessor(g, bin_, attrs['POSITION']).astype(np.float64)
            nrm = accessor(g, bin_, attrs['NORMAL']).astype(np.float64) if 'NORMAL' in attrs else None
            uv = accessor(g, bin_, attrs['TEXCOORD_0']).astype(np.float64) if 'TEXCOORD_0' in attrs else np.zeros((len(pos), 2))
            if prim.get('indices') is not None:
                idx = accessor(g, bin_, prim['indices']).astype(np.int64).reshape(-1)
            else:
                idx = np.arange(len(pos), dtype=np.int64)
            # node transform
            R = M[:3, :3]; t = M[:3, 3]
            P = pos @ R.T + t
            if nrm is not None:
                N = nrm @ np.linalg.inv(R)
                ln = np.linalg.norm(N, axis=1, keepdims=True); ln[ln < 1e-12] = 1.0
                N = N / ln
            else:
                N = np.zeros_like(P); N[:, 1] = 1.0
            mat = g['materials'][prim['material']] if 'material' in prim else {}
            raw = image_bytes(g, bin_, mat, part)
            map_url, tbytes, tsize, alpha_arr = (None, 0, (0, 0), None)
            if raw:
                map_url, tbytes, tsize, alpha_arr = pack_texture(raw, rule, part)
            # drop triangles that sit completely in transparent texture regions (beard shells etc.)
            if alpha_arr is not None and len(idx) >= 3 and len(idx) % 3 == 0:
                H, W = alpha_arr.shape
                uu = np.clip(uv[:, 0], 0.0, 1.0) * (W - 1); vv = np.clip(uv[:, 1], 0.0, 1.0) * (H - 1)
                tri = idx.reshape(-1, 3)

                def samp(x, y):
                    return alpha_arr[np.clip(np.rint(y).astype(np.int32), 0, H - 1), np.clip(np.rint(x).astype(np.int32), 0, W - 1)]
                # samples: 3 corners + 3 edge midpoints + centroid
                pts = [(uu[tri[:, 0]], vv[tri[:, 0]]), (uu[tri[:, 1]], vv[tri[:, 1]]), (uu[tri[:, 2]], vv[tri[:, 2]]),
                       ((uu[tri[:, 0]] + uu[tri[:, 1]]) * 0.5, (vv[tri[:, 0]] + vv[tri[:, 1]]) * 0.5),
                       ((uu[tri[:, 1]] + uu[tri[:, 2]]) * 0.5, (vv[tri[:, 1]] + vv[tri[:, 2]]) * 0.5),
                       ((uu[tri[:, 2]] + uu[tri[:, 0]]) * 0.5, (vv[tri[:, 2]] + vv[tri[:, 0]]) * 0.5),
                       ((uu[tri[:, 0]] + uu[tri[:, 1]] + uu[tri[:, 2]]) / 3.0, (vv[tri[:, 0]] + vv[tri[:, 1]] + vv[tri[:, 2]]) / 3.0)]
                keep = None
                for px, py in pts:
                    a = samp(px, py) > 0.035
                    keep = a if keep is None else (keep | a)
                dropped = int((~keep).sum())
                tri = tri[keep]
                idx = tri.reshape(-1)
                used, inv = np.unique(idx, return_inverse=True)
                P = P[used]; N = N[used]; uv = uv[used]; idx = inv.astype(np.int64)
                if verbose and dropped:
                    print('    (pruned %d transparent tris -> %d verts, %d tris)' % (dropped, len(P), len(idx) // 3))
            key = part
            if key in parts:
                key = part + str(len(order))
            nv = int(len(P)); use32 = nv > 65535
            d = {
                'v': nv, 't': int(len(idx) // 3), 'idx32': 1 if use32 else 0,
                'p': b64arr(P.astype('<f4'), '<f4'), 'n': b64arr(N.astype('<f4'), '<f4'), 'u': b64arr(uv.astype('<f4'), '<f4'),
                'x': b64arr(idx.astype('<u4' if use32 else '<u2'), '<u4' if use32 else '<u2'),
                'm': map_url, 'r': rule['rough'], 'mt': rule['metal'], 'a': rule['at'], 's': rule['side'],
            }
            parts[key] = d; order.append(key)
            if verbose:
                print('  %-9s verts %5d tris %5d  tex %s %4dx%-4d webp %3d KB  js %4.0f KB' % (
                    key, nv, len(idx) // 3, ('ok' if map_url else '--'), tsize[0], tsize[1], tbytes // 1024,
                    (len(d['p']) + len(d['n']) + len(d['u']) + len(d['x']) + (len(map_url) if map_url else 0)) / 1024.0))
    return parts, order


def main():
    cfg = json.load(open(sys.argv[1], encoding='utf-8-sig'))
    out_path = cfg['out']; os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    heads = []
    tindex = {}; tlist = []
    for job in cfg['heads']:
        print('packing style %s (%s) from %s' % (job['style'], job['name'], os.path.basename(job['glb'])))
        parts, order = pack_head(job)
        for k in order:
            url = parts[k].get('m')
            if url:
                if url not in tindex:
                    tindex[url] = 't%d' % len(tlist); tlist.append(url)
                parts[k]['m'] = tindex[url]
        pref = ['skin', 'eyes', 'brows', 'lashes', 'hair', 'beardfill', 'beardfall', 'mustache']
        order.sort(key=lambda k: (pref.index(k) if k in pref else 99, k))
        part_objs = []
        for k in order:
            d = dict(parts[k]); d['k'] = k
            part_objs.append(json.dumps(d, separators=(',', ':')))
        heads.append('%s:{name:%s,parts:[%s]}' % (job['style'], json.dumps(job['name']), ','.join(part_objs)))
    tex_js = ','.join('t%d:%s' % (i, json.dumps(u)) for i, u in enumerate(tlist))
    banner = ('// 3D character heads generated with MakeHuman/MPFB2 + Blender 5.2 (tools/mpfb-build-heads.py),\n'
              '// packed by tools/glb-to-heads.py. Geometry: base64 little-endian typed arrays (p=position,\n'
              '// n=normal, u=uv, x=index); m = HEADTEX texture id; a=alphaTest, s=side, r=roughness.\n')
    text = banner + 'const HEADTEX={' + tex_js + '};\nconst HEADS={' + ','.join(heads) + '};\n'
    open(out_path, 'w', encoding='utf-8', newline='\n').write(text)
    total = os.path.getsize(out_path)
    print('wrote %s  %.2f MB  (%d textures)' % (out_path, total / 1048576.0, len(tlist)))


if __name__ == '__main__':
    main()
