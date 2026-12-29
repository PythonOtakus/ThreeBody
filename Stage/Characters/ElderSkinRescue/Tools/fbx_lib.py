# -*- coding: utf-8 -*-
"""Minimal FBX binary 7x00 reader/writer (no external deps). Used for read-only probing and building rescue FBX."""
import struct
import zlib
import numpy as np

MAGIC = b"Kaydara FBX Binary  \x00\x1a\x00"


class FNode:
    __slots__ = ("name", "props", "children", "start", "end", "version", "raw_size")

    def __init__(self, name, props=None, children=None):
        self.name = name
        self.props = props if props is not None else []   # list of (type_char, value)
        self.children = children if children is not None else []

    def find(self, name):
        for c in self.children:
            if c.name == name:
                return c
        return None

    def find_all(self, name):
        return [c for c in self.children if c.name == name]

    def p(self, i, default=None):
        if i < len(self.props):
            return self.props[i][1]
        return default

    def ptype(self, i):
        return self.props[i][0] if i < len(self.props) else None

    def setp(self, i, value, typ=None):
        t = typ or self.props[i][0]
        self.props[i] = (t, value)

    def __repr__(self):
        return f"<FNode {self.name} props={len(self.props)} children={len(self.children)}>"


def _read_prop(data, pos):
    t = chr(data[pos]); pos += 1
    if t == "Y": v = struct.unpack_from("<h", data, pos)[0]; pos += 2
    elif t == "C": v = bool(data[pos]); pos += 1
    elif t == "I": v = struct.unpack_from("<i", data, pos)[0]; pos += 4
    elif t == "F": v = struct.unpack_from("<f", data, pos)[0]; pos += 4
    elif t == "D": v = struct.unpack_from("<d", data, pos)[0]; pos += 8
    elif t == "L": v = struct.unpack_from("<q", data, pos)[0]; pos += 8
    elif t == "S":
        n = struct.unpack_from("<I", data, pos)[0]; pos += 4
        v = data[pos:pos + n]; pos += n
    elif t == "R":
        n = struct.unpack_from("<I", data, pos)[0]; pos += 4
        v = data[pos:pos + n]; pos += n
    elif t in "fdlib":
        arrlen, enc, clen = struct.unpack_from("<III", data, pos); pos += 12
        raw = data[pos:pos + clen]; pos += clen
        if enc == 1:
            raw = zlib.decompress(raw)
        if t == "f": v = np.frombuffer(raw, dtype="<f4").copy()
        elif t == "d": v = np.frombuffer(raw, dtype="<f8").copy()
        elif t == "l": v = np.frombuffer(raw, dtype="<i8").copy()
        elif t == "i": v = np.frombuffer(raw, dtype="<i4").copy()
        elif t == "b": v = np.frombuffer(raw, dtype=np.uint8).copy()
    else:
        raise ValueError(f"unknown prop type {t!r} at {pos-1}")
    return (t, v), pos


def _read_node(data, pos, version):
    if version >= 7500:
        end, nprops, plen = struct.unpack_from("<QQQ", data, pos); pos += 24
    else:
        end, nprops, plen = struct.unpack_from("<III", data, pos); pos += 12
    name_len = data[pos]; pos += 1
    if end == 0:
        return None, pos
    name = data[pos:pos + name_len].decode("ascii", "replace"); pos += name_len
    node = FNode(name)
    node.start = pos - (25 if version >= 7500 else 13) - name_len
    for _ in range(nprops):
        pr, pos = _read_prop(data, pos)
        node.props.append(pr)
    # nested nodes until end offset
    while pos < end:
        if version >= 7500:
            if pos + 25 > end:
                break
        else:
            if pos + 13 > end:
                break
        child, pos = _read_node(data, pos, version)
        if child is None:
            break
        node.children.append(child)
    node.end = end
    pos = end
    return node, pos


def parse(path_or_bytes):
    data = path_or_bytes if isinstance(path_or_bytes, (bytes, bytearray)) else open(path_or_bytes, "rb").read()
    if data[:23] != MAGIC:
        raise ValueError("not a binary FBX 7x file")
    version = struct.unpack_from("<I", data, 23)[0]
    pos = 27
    nodes = []
    while pos < len(data) - 13:
        n, pos = _read_node(data, pos, version)
        if n is None:
            break
        nodes.append(n)
    root = FNode("ROOT", [], nodes)
    root.version = version
    root.raw_size = len(data)
    return root


def _write_prop(t, v, out):
    out.append(t.encode("ascii"))
    if t == "Y": out.append(struct.pack("<h", int(v)))
    elif t == "C": out.append(struct.pack("<B", 1 if v else 0))
    elif t == "I": out.append(struct.pack("<i", int(v)))
    elif t == "F": out.append(struct.pack("<f", float(v)))
    elif t == "D": out.append(struct.pack("<d", float(v)))
    elif t == "L": out.append(struct.pack("<q", int(v)))
    elif t == "S":
        b = v if isinstance(v, (bytes, bytearray)) else str(v).encode("utf-8")
        out.append(struct.pack("<I", len(b))); out.append(b)
    elif t == "R":
        b = bytes(v)
        out.append(struct.pack("<I", len(b))); out.append(b)
    elif t in "fdlib":
        if t == "f": arr = np.asarray(v, dtype="<f4")
        elif t == "d": arr = np.asarray(v, dtype="<f8")
        elif t == "l": arr = np.asarray(v, dtype="<i8")
        elif t == "i": arr = np.asarray(v, dtype="<i4")
        else: arr = np.asarray(v, dtype=np.uint8)
        raw = arr.tobytes()
        comp = zlib.compress(raw, 6)
        if len(comp) < len(raw):
            enc = 1; payload = comp; clen = len(comp)
        else:
            enc = 0; payload = raw; clen = len(raw)
        out.append(struct.pack("<III", len(arr), enc, clen)); out.append(payload)
    else:
        raise ValueError("write prop unknown " + t)


def _emit_node(node, version, buf):
    head_len = 25 if version >= 7500 else 13
    start = len(buf)
    pb = []
    for t, v in node.props:
        _write_prop(t, v, pb)
    props = b"".join(pb)
    name = node.name.encode("ascii")
    if version >= 7500:
        buf.extend(struct.pack("<QQQB", 0, len(node.props), len(props), len(name)))
    else:
        buf.extend(struct.pack("<IIIB", 0, len(node.props), len(props), len(name)))
    buf.extend(name)
    buf.extend(props)
    for c in node.children:
        _emit_node(c, version, buf)
    if node.children:
        buf.extend(b"\x00" * head_len)
    end = len(buf)
    if version >= 7500:
        buf[start:start + 24] = struct.pack("<QQQ", end, len(node.props), len(props))
    else:
        buf[start:start + 12] = struct.pack("<III", end, len(node.props), len(props))


def serialize(root, orig_data=None):
    version = getattr(root, "version", 7400)
    buf = bytearray(MAGIC + struct.pack("<I", version))
    for n in root.children:
        _emit_node(n, version, buf)
    buf.extend(b"\x00" * (25 if version >= 7500 else 13))
    if orig_data is not None:
        # FBX binary footer for 7x00 files is 160 bytes (ends with 16-byte magic); copy from the template verbatim
        if len(orig_data) >= 176:
            tail = orig_data[-160:]
            if tail[-16:] == bytes.fromhex("f85a8c6adef5d97eece90ce3758f290b"):
                buf.extend(tail)
    return bytes(buf)


# ---------------- FBX helpers ----------------
def prop70(node, name, default=None):
    """Read a Property70 block: P: "Name", "type", "label", flags, value..."""
    pr = node.find("Properties70")
    if pr:
        for p in pr.children:
            if p.name == "P" and len(p.props) >= 5 and p.props[0][1] in (name.encode(), name):
                return [x[1] for x in p.props[4:]]
    return default


def set_prop70(node, name, values):
    pr = node.find("Properties70")
    if not pr:
        return False
    nb = name.encode("utf-8") if isinstance(name, str) else name
    for p in pr.children:
        if p.name == "P" and len(p.props) >= 4 and p.props[0][1] in (nb, name):
            p.props = p.props[:4] + [(t, v) for (t, v) in values]
            return True
    return False


def mat_from_values(vals):
    if len(vals) == 16:
        return np.array(vals, dtype=float)
    raise ValueError("expected 16 matrix values")


def global_settings(root):
    gs = root.find("GlobalSettings")
    out = {}
    if gs:
        for p in (gs.find("Properties70").children if gs.find("Properties70") else []):
            if p.name == "P" and p.props:
                k = p.props[0][1]
                k = k.decode() if isinstance(k, bytes) else k
                vals = [x[1] for x in p.props[4:]]
                if len(vals) == 1:
                    out[k] = vals[0]
                elif len(vals) > 1:
                    out[k] = vals
    return out
